"""SQLite persistence for configurations, runs and synchronized records."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from src.pipeline_config import Endpoint, Pipeline, Source, to_dict


def utc_now() -> str:
    """Return a sortable UTC timestamp."""
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def encode(value: Any) -> str:
    """Serialize normalized values deterministically."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
INSERT INTO schema_version SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM schema_version);
CREATE TABLE IF NOT EXISTS sources (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS endpoints (
    id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id),
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pipelines (
    id TEXT PRIMARY KEY, endpoint_id TEXT NOT NULL REFERENCES endpoints(id),
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, pipeline_id TEXT NOT NULL REFERENCES pipelines(id),
    started TEXT NOT NULL, finished TEXT, status TEXT NOT NULL,
    dry_run INTEGER NOT NULL, stats TEXT NOT NULL DEFAULT '{}'
);
CREATE UNIQUE INDEX IF NOT EXISTS one_running_pipeline
    ON runs(pipeline_id) WHERE status = 'running' AND dry_run = 0;
CREATE INDEX IF NOT EXISTS runs_pipeline_time ON runs(pipeline_id, started);
CREATE TABLE IF NOT EXISTS records (
    pipeline_id TEXT NOT NULL REFERENCES pipelines(id), record_key TEXT NOT NULL,
    data TEXT NOT NULL, raw TEXT NOT NULL, updated TEXT NOT NULL,
    PRIMARY KEY (pipeline_id, record_key)
);
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY, pipeline_id TEXT NOT NULL REFERENCES pipelines(id),
    run_id INTEGER NOT NULL REFERENCES runs(id), record_key TEXT NOT NULL,
    field TEXT NOT NULL, old_value TEXT, new_value TEXT, operation TEXT NOT NULL,
    created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS changes_pipeline_time ON changes(pipeline_id, created);
CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
    row_number INTEGER, field TEXT, reason TEXT NOT NULL, raw TEXT, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkpoints (
    pipeline_id TEXT PRIMARY KEY REFERENCES pipelines(id), value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS exports (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
    path TEXT NOT NULL, format TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schedules (
    pipeline_id TEXT PRIMARY KEY REFERENCES pipelines(id), next_run TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS heartbeat (id INTEGER PRIMARY KEY CHECK(id=1), seen TEXT);
"""


class Store:
    """Open short-lived connections to a persistent local database."""

    def __init__(self, path: str | Path = "data/pipeline.sqlite3"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Commit successful operations and roll back failed ones."""
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def save(self, item: Source | Endpoint | Pipeline) -> None:
        """Insert or update a configuration without removing related data."""
        with self.connection() as db:
            payload = encode(to_dict(item))
            if isinstance(item, Source):
                db.execute("INSERT INTO sources VALUES (?, ?) ON CONFLICT(id) "
                           "DO UPDATE SET payload=excluded.payload", (item.id, payload))
            elif isinstance(item, Endpoint):
                db.execute("INSERT INTO endpoints VALUES (?, ?, ?) ON CONFLICT(id) "
                           "DO UPDATE SET source_id=excluded.source_id, payload=excluded.payload",
                           (item.id, item.source_id, payload))
            else:
                db.execute("INSERT INTO pipelines VALUES (?, ?, ?) ON CONFLICT(id) "
                           "DO UPDATE SET endpoint_id=excluded.endpoint_id, payload=excluded.payload",
                           (item.id, item.endpoint_id, payload))

    def configs(self, kind: str) -> list:
        """Load configurations of a supported type."""
        queries = {
            "sources": ("SELECT payload FROM sources ORDER BY id", Source),
            "endpoints": ("SELECT payload FROM endpoints ORDER BY id", Endpoint),
            "pipelines": ("SELECT payload FROM pipelines ORDER BY id", Pipeline),
        }
        query, cls = queries[kind]
        with self.connection() as db:
            return [cls(**json.loads(row[0])) for row in db.execute(query)]

    def get(self, kind: str, item_id: str):
        """Find a configuration by identifier."""
        return next((item for item in self.configs(kind) if item.id == item_id), None)

    def delete_config(self, kind: str, item_id: str) -> None:
        """Remove an unused configuration. Related records prevent deletion."""
        statements = {"sources": "DELETE FROM sources WHERE id=?",
                      "endpoints": "DELETE FROM endpoints WHERE id=?",
                      "pipelines": "DELETE FROM pipelines WHERE id=?"}
        with self.connection() as db:
            db.execute(statements[kind], (item_id,))

    def rows(self, kind: str, pipeline_id: str | None = None,
             limit: int = 100, offset: int = 0, search: str = "") -> list[dict]:
        """Read a bounded page of records or audit events."""
        queries = {
            "records": ("SELECT * FROM records WHERE (? IS NULL OR pipeline_id=?) "
                        "AND instr(lower(data), lower(?)) > 0 ORDER BY record_key"),
            "runs": ("SELECT * FROM runs WHERE (? IS NULL OR pipeline_id=?) "
                     "AND instr(lower(stats), lower(?)) >= 0 ORDER BY id DESC"),
            "changes": ("SELECT * FROM changes WHERE (? IS NULL OR pipeline_id=?) "
                        "AND instr(lower(field), lower(?)) >= 0 ORDER BY id DESC"),
            "issues": ("SELECT i.*, r.pipeline_id FROM issues i JOIN runs r ON r.id=i.run_id "
                       "WHERE (? IS NULL OR r.pipeline_id=?) AND instr(lower(i.reason), lower(?)) >= 0 "
                       "ORDER BY i.id DESC"),
        }
        query = queries[kind] + " LIMIT ? OFFSET ?"
        with self.connection() as db:
            return [dict(row) for row in db.execute(
                query, (pipeline_id, pipeline_id, search, limit, offset))]

    def count(self, kind: str) -> int:
        """Count rows in a supported table."""
        queries = {name: f"SELECT count(*) FROM {name}" for name in
                   ("sources", "endpoints", "pipelines", "records", "runs", "changes", "issues")}
        with self.connection() as db:
            return db.execute(queries[kind]).fetchone()[0]
