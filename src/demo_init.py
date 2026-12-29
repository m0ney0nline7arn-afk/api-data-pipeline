"""Populate a local database with a complete demonstration run."""

import json
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import requests

from demo_api.server import Handler
from src.demo_setup import seed
from src.reports import report
from src.runner import run_pipeline
from src.settings import EXPORT_DIR
from src.store import Store


def initialize(store: Store) -> dict:
    """Run demo pipelines against a local API and create example reports."""
    seed(store)
    server = None
    thread = None
    try:
        try:
            server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
        except OSError:
            response = requests.get("http://127.0.0.1:8765/health", timeout=3)
            response.raise_for_status()
            if response.json().get("status") != "ok":
                raise RuntimeError("Порт 8765 занят")
        if server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
        results = {}
        for pipeline in ("products", "orders", "customers", "items", "analytics", "quality", "supplier"):
            results[pipeline] = run_pipeline(store, pipeline, mode="full")
        folder = EXPORT_DIR / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        folder.mkdir(parents=True, exist_ok=False)
        for pipeline in ("products", "orders", "customers", "analytics", "quality"):
            rows = []
            while page := store.rows("records", pipeline, 1000, len(rows)):
                rows.extend(json.loads(row["data"]) for row in page)
            (folder / f"{pipeline}.xlsx").write_bytes(report(rows, "xlsx", pipeline))
        return {"results": results, "reports": str(folder)}
    finally:
        if server:
            server.shutdown()
            server.server_close()
        if thread:
            thread.join()
