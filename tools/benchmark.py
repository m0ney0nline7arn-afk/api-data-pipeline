"""Measure processing and synchronization of 10,000 synthetic records."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from src.pipeline_config import Endpoint, Pipeline, Source
from src.processing import prepare
from src.runner import synchronize
from src.store import Store, utc_now


def main() -> None:
    with TemporaryDirectory() as folder:
        store = Store(Path(folder) / "benchmark.sqlite3")
        store.save(Source("s", "Synthetic", "http://localhost"))
        store.save(Endpoint("e", "s", "Synthetic", "/records"))
        pipeline = Pipeline("p", "Synthetic", "e", "records")
        store.save(pipeline)
        with store.connection() as db:
            run_id = db.execute("INSERT INTO runs (pipeline_id, started, status, dry_run) "
                                "VALUES (?, ?, 'running', 0)", ("p", utc_now())).lastrowid
        records = [{"id": i, "name": f"Товар {i}", "price": str(i)} for i in range(10000)]
        start = perf_counter()
        prepared, issues, duplicates = prepare(records, pipeline)
        processed = perf_counter()
        first = synchronize(store, pipeline, prepared, run_id, False)
        written = perf_counter()
        repeat = synchronize(store, pipeline, prepared, run_id, False)
        finished = perf_counter()
        print(json.dumps({"records": len(records), "processing_seconds": round(processed - start, 3),
                          "write_seconds": round(written - processed, 3),
                          "repeat_seconds": round(finished - written, 3), "first": first,
                          "repeat": repeat, "issues": len(issues), "duplicates": duplicates},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
