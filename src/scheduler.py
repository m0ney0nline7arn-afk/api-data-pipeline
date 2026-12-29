"""Run scheduled pipelines in a separate local process."""

import logging
import time
from datetime import datetime, timedelta, timezone

from src.runner import run_pipeline
from src.store import Store, utc_now

logger = logging.getLogger(__name__)


def tick(store: Store) -> None:
    """Claim due schedules and run them once."""
    now = datetime.now(timezone.utc)
    due = []
    with store.connection() as db:
        db.execute("INSERT INTO heartbeat VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET seen=excluded.seen",
                   (utc_now(),))
        db.execute("BEGIN IMMEDIATE") if not db.in_transaction else None
        for pipeline in store.configs("pipelines"):
            if not pipeline.active or pipeline.interval_minutes <= 0:
                continue
            row = db.execute("SELECT next_run FROM schedules WHERE pipeline_id=?", (pipeline.id,)).fetchone()
            next_run = datetime.fromisoformat(row[0]) if row else now
            if next_run <= now:
                due.append(pipeline.id)
                next_run = now + timedelta(minutes=pipeline.interval_minutes)
                db.execute("INSERT INTO schedules VALUES (?, ?) ON CONFLICT(pipeline_id) "
                           "DO UPDATE SET next_run=excluded.next_run", (pipeline.id, next_run.isoformat()))
    for pipeline_id in due:
        try:
            run_pipeline(store, pipeline_id)
        except Exception:
            logger.exception("Scheduled pipeline %s failed", pipeline_id)


def serve(store: Store) -> None:
    """Poll schedules while this process remains running."""
    while True:
        tick(store)
        time.sleep(15)
