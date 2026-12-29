"""Execute pipelines and synchronize records with the local store."""

import json
import logging
from typing import Callable
from datetime import datetime, timedelta
from time import monotonic

from src.extraction import extract
from src.analytics import sales_dataset
from src.pipeline_config import Pipeline
from src.processing import prepare
from src.reports import report
from src.settings import EXPORT_DIR
from src.store import Store, encode, utc_now

logger = logging.getLogger(__name__)


def synchronize(store: Store, pipeline: Pipeline, prepared: dict, run_id: int,
                dry_run: bool) -> dict:
    """Compare normalized records and atomically write changes when requested."""
    counts = dict(inserted=0, updated=0, unchanged=0)
    now = utc_now()
    with store.connection() as db:
        existing = {row["record_key"]: json.loads(row["data"]) for row in db.execute(
            "SELECT record_key, data FROM records WHERE pipeline_id=?", (pipeline.id,))}
        writes = []
        events = []
        for key, (data, raw) in prepared.items():
            old = existing.get(key)
            if old == data:
                counts["unchanged"] += 1
                continue
            operation = "created" if old is None else "updated"
            counts["inserted" if old is None else "updated"] += 1
            if dry_run:
                continue
            writes.append((pipeline.id, key, encode(data), encode(raw), now))
            for field in sorted(set(data) | set(old or {})):
                before = (old or {}).get(field)
                after = data.get(field)
                if before != after or old is None:
                    events.append((pipeline.id, run_id, key, field, encode(before),
                                   encode(after), operation, now))
        if writes:
            db.executemany("INSERT INTO records VALUES (?, ?, ?, ?, ?) "
                           "ON CONFLICT(pipeline_id, record_key) DO UPDATE SET "
                           "data=excluded.data, raw=excluded.raw, updated=excluded.updated", writes)
            db.executemany("INSERT INTO changes "
                           "(pipeline_id, run_id, record_key, field, old_value, new_value, operation, created) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", events)
    return counts


def run_pipeline(store: Store, pipeline_id: str, *, dry_run: bool = False,
                 mode: str | None = None, limit: int | None = None,
                 progress: Callable[[dict], None] | None = None) -> dict:
    """Run one configured pipeline. Checkpoints advance only on complete success."""
    pipeline = store.get("pipelines", pipeline_id)
    if not pipeline or not pipeline.active:
        raise ValueError("Конвейер отсутствует или выключен")
    endpoint = store.get("endpoints", pipeline.endpoint_id)
    source = store.get("sources", endpoint.source_id) if endpoint else None
    if not endpoint or not endpoint.active or not source or not source.active:
        raise ValueError("Источник или endpoint недоступен")
    started = utc_now()
    timer = monotonic()
    with store.connection() as db:
        cursor = db.execute("INSERT INTO runs (pipeline_id, started, status, dry_run) "
                            "VALUES (?, ?, 'running', ?)", (pipeline_id, started, int(dry_run)))
        run_id = cursor.lastrowid
        row = db.execute("SELECT value FROM checkpoints WHERE pipeline_id=?", (pipeline_id,)).fetchone()
        checkpoint = row[0] if row else None
    stats = {"run_id": run_id}
    try:
        selected_mode = mode or pipeline.mode
        if selected_mode not in ("full", "incremental"):
            raise ValueError("Неизвестный режим синхронизации")
        extra = {}
        if selected_mode == "incremental" and checkpoint:
            overlap = datetime.fromisoformat(checkpoint) - timedelta(seconds=1)
            extra[pipeline.incremental_param] = overlap.isoformat()
        if pipeline.join:
            from src.extraction import Extracted
            rows = sales_dataset(store, pipeline.join)
            cap = limit or (20 if dry_run else len(rows))
            result = Extracted(rows[:cap], 0, 0, len(rows) <= cap)
        else:
            args = (source, endpoint, extra, limit or (20 if dry_run else None))
            result = extract(*args, progress=progress) if progress else extract(*args)
        if progress:
            progress({"stage": "Проверка и синхронизация", "received": len(result.records),
                      "pages": result.pages, "requests": result.requests})
        prepared, issues, duplicates = prepare(result.records, pipeline)
        invalid_rows = len({issue["row_number"] for issue in issues})
        if pipeline.error_policy == "threshold" and invalid_rows / max(1, len(result.records)) > pipeline.error_threshold:
            raise ValueError("Превышен допустимый процент ошибок данных")
        counts = synchronize(store, pipeline, prepared, run_id, dry_run)
        stats.update(counts, received=len(result.records), pages=result.pages,
                     requests=result.requests, invalid=invalid_rows, duplicates=duplicates,
                     complete=result.complete)
        status = "success" if result.complete and not issues else "partial"
        stats["duration_seconds"] = round(monotonic() - timer, 3)
        if pipeline.export_format and not dry_run:
            if pipeline.export_format not in ("xlsx", "csv", "json"):
                raise ValueError("Неизвестный формат экспорта")
            rows = []
            while page := store.rows("records", pipeline.id, 1000, len(rows)):
                rows.extend(json.loads(row["data"]) for row in page)
            EXPORT_DIR.mkdir(parents=True, exist_ok=True)
            from uuid import uuid4
            path = EXPORT_DIR / f"{pipeline.id}-{run_id}-{uuid4().hex[:8]}.{pipeline.export_format}"
            with path.open("xb") as output:
                output.write(report(rows, pipeline.export_format, pipeline.name))
            stats["export"] = str(path)
            with store.connection() as db:
                db.execute("INSERT INTO exports (run_id, path, format, created) VALUES (?, ?, ?, ?)",
                           (run_id, str(path), pipeline.export_format, utc_now()))
        with store.connection() as db:
            db.executemany("INSERT INTO issues (run_id, row_number, field, reason, raw, created) "
                           "VALUES (?, ?, ?, ?, ?, ?)",
                           [(run_id, e["row_number"], e["field"], e["reason"], encode(e["raw"]), utc_now())
                            for e in issues])
            db.execute("UPDATE runs SET finished=?, status=?, stats=? WHERE id=?",
                       (utc_now(), status, encode(stats), run_id))
            if not dry_run and status == "success":
                db.execute("INSERT INTO checkpoints VALUES (?, ?) ON CONFLICT(pipeline_id) "
                           "DO UPDATE SET value=excluded.value", (pipeline_id, started))
        if dry_run:
            stats["preview"] = [{"raw": raw, "transformed": data}
                                for data, raw in list(prepared.values())[:10]]
            stats["issues"] = issues[:20]
        logger.info("Pipeline %s run %s: %s", pipeline_id, run_id, status)
        return {**stats, "status": status}
    except Exception as exc:
        stats["duration_seconds"] = round(monotonic() - timer, 3)
        with store.connection() as db:
            db.execute("UPDATE runs SET finished=?, status='failed', stats=? WHERE id=?",
                       (utc_now(), encode(stats), run_id))
            db.execute("INSERT INTO issues (run_id, reason, created) VALUES (?, ?, ?)",
                       (run_id, str(exc) if isinstance(exc, ValueError) else type(exc).__name__, utc_now()))
        logger.exception("Pipeline %s run %s failed", pipeline_id, run_id)
        raise
