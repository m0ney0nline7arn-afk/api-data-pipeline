"""Tests for the configurable pipeline and local demonstration API."""

import json
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

from demo_api.data import generate
from demo_api.server import Handler
from src.demo_setup import seed
from src.extraction import extract
from src.pipeline_config import Endpoint, Pipeline, Source
from src.processing import prepare, transform
from src.reports import report
from src.runner import run_pipeline
from src.scheduler import tick
from src.store import Store


@pytest.fixture
def api():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.fixture
def store(tmp_path, api):
    db = Store(tmp_path / "test.sqlite3")
    seed(db)
    for source in db.configs("sources"):
        source.base_url = api + ("/crm" if source.id == "demo_crm" else
                                 "/supplier" if source.id == "demo_supplier" else "")
        db.save(source)
    return db


def test_demo_data_consistency():
    data = generate()
    assert [len(data[k]) for k in ("products", "categories", "customers", "orders", "order-items")] == [
        500, 15, 300, 1500, 3000]
    from decimal import Decimal
    totals = {}
    for line in data["order-items"]:
        totals[line["order_id"]] = totals.get(line["order_id"], Decimal(0)) + Decimal(line["total_price"])
    assert all(totals[o["id"]] == Decimal(o["total_amount"]) for o in data["orders"])


def test_full_repeat_update_and_dry_run(store):
    endpoint = store.get("endpoints", "products")
    endpoint.pagination["page_size"] = 100
    store.save(endpoint)
    first = run_pipeline(store, "products", limit=100)
    assert (first["inserted"], first["updated"], first["unchanged"]) == (100, 0, 0)
    again = run_pipeline(store, "products", limit=100)
    assert (again["inserted"], again["updated"], again["unchanged"]) == (0, 0, 100)
    before = store.count("changes")
    dry = run_pipeline(store, "products", dry_run=True, limit=10)
    assert dry["unchanged"] == 10
    assert store.count("changes") == before
    assert store.count("records") == 100
    endpoint.params = {"scenario": "changed"}
    store.save(endpoint)
    changed = run_pipeline(store, "products")
    assert (changed["inserted"], changed["updated"], changed["unchanged"]) == (405, 10, 90)
    assert store.count("records") == 505
    assert store.count("changes") > before


def test_incremental_checkpoint_and_failure(store, monkeypatch):
    first = run_pipeline(store, "orders")
    assert first["inserted"] == 1500
    second = run_pipeline(store, "orders")
    assert second["received"] == 0
    with store.connection() as db:
        checkpoint = db.execute("SELECT value FROM checkpoints WHERE pipeline_id='orders'").fetchone()[0]
    def fail(*args, **kwargs):
        raise ValueError("Ошибка загрузки")
    monkeypatch.setattr("src.runner.extract", fail)
    with pytest.raises(ValueError):
        run_pipeline(store, "orders")
    with store.connection() as db:
        assert db.execute("SELECT value FROM checkpoints WHERE pipeline_id='orders'").fetchone()[0] == checkpoint
    assert store.rows("runs", "orders")[0]["status"] == "failed"


def test_quality_and_pagination(store):
    result = run_pipeline(store, "quality")
    assert result["status"] == "partial"
    assert result["invalid"] > 0
    assert result["duplicates"] > 0
    assert store.count("issues") > 0
    result = run_pipeline(store, "customers")
    assert result["inserted"] == 300
    result = run_pipeline(store, "supplier")
    assert result["inserted"] == 500


def test_mapping_and_validation():
    pipeline = Pipeline("p", "Test", "e", "test", unique_key="key",
                        mapping={"id": {"target": "key", "type": "integer", "required": True},
                                 "nested.price": {"target": "price", "type": "decimal"},
                                 "name": {"target": "name", "transform": "upper"}},
                        rules={"price": {"min": 0}})
    data, issues = transform({"id": "1", "nested": {"price": "12.30"}, "name": " test "}, pipeline)
    assert data == {"key": 1, "price": "12.30", "name": "TEST"}
    assert not issues
    unique, issues, duplicates = prepare([
        {"id": 1, "nested": {"price": "-1"}}, {"id": 2, "nested": {"price": "2"}},
        {"id": 2, "nested": {"price": "2"}}], pipeline)
    assert len(unique) == 1 and len(issues) == 1 and duplicates == 1


def test_reports_and_scheduler(store):
    from io import BytesIO
    from openpyxl import load_workbook
    rows = [{"id": 1, "name": "Товар"}]
    assert json.loads(report(rows, "json")) == rows
    assert "Товар" in report(rows, "csv").decode("utf-8-sig")
    book = load_workbook(BytesIO(report(rows, "xlsx")))
    assert book["Data"]["B2"].value == "Товар"
    item = store.get("pipelines", "products")
    item.interval_minutes = 15
    store.save(item)
    tick(store)
    count = store.count("runs")
    tick(store)
    assert store.count("runs") == count


def test_join(store):
    for pipeline in ("products", "orders", "customers", "items"):
        run_pipeline(store, pipeline, mode="full")
    result = run_pipeline(store, "analytics")
    assert result["inserted"] > 0
    assert result["requests"] == 0


def test_repeated_cursor(api):
    source = Source("s", "Test", api)
    endpoint = Endpoint("e", "s", "Test", "/products", "data",
                        params={"scenario": "repeat_cursor"}, pagination={"type": "cursor"})
    with pytest.raises(ValueError, match="Повторяющаяся"):
        extract(source, endpoint)
