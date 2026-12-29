"""Additional checks for configuration, pagination and synchronization."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from src.bundles import import_bundle
from src.demo_setup import seed
from src.extraction import Extracted, extract, request_page
from src.pipeline_config import Endpoint, Pipeline, Source
from src.runner import run_pipeline
from src.store import Store


@pytest.fixture
def store(tmp_path):
    db = Store(tmp_path / "local.sqlite3")
    seed(db)
    return db


@pytest.mark.parametrize("filename", ["store", "crm", "supplier"])
def test_example_bundles(tmp_path, filename):
    store = Store(tmp_path / "bundle.sqlite3")
    bundle = json.loads(Path(f"config/examples/{filename}.json").read_text(encoding="utf-8"))
    import_bundle(store, bundle)
    assert store.count("sources") == 1
    assert store.count("pipelines") == 1
    with pytest.raises(ValueError, match="уже существует"):
        import_bundle(store, bundle)


def test_configuration_validation():
    with pytest.raises(ValueError):
        Pipeline("p", "P", "e", "items", mode="unknown")
    with pytest.raises(ValueError):
        Endpoint("e", "s", "E", "/items", pagination={"type": "unknown"})
    with pytest.raises(ValueError):
        Source("s", "S", "http://localhost", timeout=0)


@pytest.mark.parametrize("kind", ["page", "offset", "cursor", "next", "none"])
def test_pagination_modes(monkeypatch, kind):
    calls = []
    def page(url, params, source):
        calls.append((url, params))
        index = len(calls)
        body = {"data": [{"id": index}], "next": "/second" if index == 1 else None,
                "cursor": "two" if index == 1 else None}
        return body, {}, 1
    monkeypatch.setattr("src.extraction.request_page", page)
    endpoint = Endpoint("e", "s", "E", "/items", "data",
                        pagination={"type": kind, "page_size": 1, "next_path": "cursor" if kind == "cursor" else "next",
                                    "max_pages": 2})
    if kind in ("page", "offset"):
        result = extract(Source("s", "S", "http://localhost"), endpoint, record_limit=1)
        assert not result.complete
    else:
        result = extract(Source("s", "S", "http://localhost"), endpoint)
        assert result.complete
        assert len(result.records) == (1 if kind == "none" else 2)


def test_rate_limit_retry(monkeypatch):
    class Response:
        status_code = 429
        headers = {"Retry-After": "2"}
        elapsed = SimpleNamespace(total_seconds=lambda: 0.1)
        links = {}
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def raise_for_status(self):
            if self.status_code == 429:
                raise requests.HTTPError("429")
        def json(self):
            return [{"id": 1}]
    responses = [Response(), Response()]
    responses[1].status_code = 200
    waits = []
    monkeypatch.setattr("src.extraction.requests.get", lambda *a, **kw: responses.pop(0))
    monkeypatch.setattr("src.extraction.time.sleep", waits.append)
    data, _, attempts = request_page("http://localhost", {}, Source("s", "S", "http://localhost"))
    assert data == [{"id": 1}] and attempts == 2 and waits == [2]


def test_exact_change_counts_and_export(store, monkeypatch, tmp_path):
    original = [{"id": i, "name": f"Товар {i}"} for i in range(100)]
    monkeypatch.setattr("src.runner.extract", lambda *args: Extracted(original, 1, 1, True))
    assert run_pipeline(store, "products")["inserted"] == 100
    changed = [{**row, "name": "Изменён"} if row["id"] < 10 else row for row in original]
    changed.extend({"id": i, "name": "Новый"} for i in range(100, 105))
    monkeypatch.setattr("src.runner.extract", lambda *args: Extracted(changed, 1, 1, True))
    monkeypatch.setattr("src.runner.EXPORT_DIR", tmp_path / "reports")
    pipeline = store.get("pipelines", "products")
    pipeline.export_format = "xlsx"
    store.save(pipeline)
    result = run_pipeline(store, "products")
    assert (result["inserted"], result["updated"], result["unchanged"]) == (5, 10, 90)
    assert Path(result["export"]).exists()


def test_partial_and_dry_run_keep_checkpoint(store, monkeypatch):
    rows = [{"id": 1, "name": "Товар"}]
    monkeypatch.setattr("src.runner.extract", lambda *args: Extracted(rows, 1, 1, True))
    run_pipeline(store, "products")
    with store.connection() as db:
        original = db.execute("SELECT value FROM checkpoints WHERE pipeline_id='products'").fetchone()[0]
    monkeypatch.setattr("src.runner.extract", lambda *args: Extracted(rows, 1, 1, False))
    assert run_pipeline(store, "products")["status"] == "partial"
    run_pipeline(store, "products", dry_run=True)
    with store.connection() as db:
        assert db.execute("SELECT value FROM checkpoints WHERE pipeline_id='products'").fetchone()[0] == original
