"""Command-line entry point for the local pipeline."""

import argparse
import json
from pathlib import Path

from src.demo_setup import seed
from src.bundles import import_bundle
from src.demo_init import initialize
from src.logging_config import setup_logging
from src.reports import report
from src.runner import run_pipeline
from src.scheduler import serve
from src.settings import DATABASE_PATH
from src.store import Store


def main() -> None:
    parser = argparse.ArgumentParser(description="API Data Pipeline")
    parser.add_argument("--db", default=str(DATABASE_PATH))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed")
    commands.add_parser("demo-init")
    commands.add_parser("list-sources")
    commands.add_parser("list-pipelines")
    commands.add_parser("history")
    bundle = commands.add_parser("import-config")
    bundle.add_argument("file", type=Path)
    run = commands.add_parser("run")
    run.add_argument("pipeline")
    run.add_argument("--dry-run", action="store_true")
    run.add_argument("--mode", choices=["full", "incremental"])
    run.add_argument("--limit", type=int)
    export = commands.add_parser("export")
    export.add_argument("pipeline")
    export.add_argument("file")
    commands.add_parser("scheduler")
    args = parser.parse_args()
    setup_logging()
    store = Store(args.db)
    if args.command == "seed":
        seed(store)
        print("Демонстрационные конфигурации готовы")
    elif args.command == "demo-init":
        print(json.dumps(initialize(store), ensure_ascii=False, indent=2))
    elif args.command in ("list-sources", "list-pipelines"):
        from src.pipeline_config import to_dict
        kind = "sources" if args.command == "list-sources" else "pipelines"
        print(json.dumps([to_dict(x) for x in store.configs(kind)], ensure_ascii=False, indent=2))
    elif args.command == "history":
        print(json.dumps(store.rows("runs"), ensure_ascii=False, indent=2))
    elif args.command == "import-config":
        import_bundle(store, json.loads(args.file.read_text(encoding="utf-8")))
        print("Конфигурация импортирована")
    elif args.command == "run":
        if args.limit is not None and args.limit < 1:
            parser.error("--limit должен быть положительным")
        result = run_pipeline(store, args.pipeline, dry_run=args.dry_run, mode=args.mode, limit=args.limit)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.command == "export":
        path = Path(args.file)
        if path.exists():
            parser.error("Файл уже существует. Укажите новое имя")
        rows = []
        offset = 0
        while page := store.rows("records", args.pipeline, limit=1000, offset=offset):
            rows.extend(json.loads(row["data"]) for row in page)
            offset += len(page)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(report(rows, path.suffix.lstrip(".").lower(), args.pipeline))
        print(path)
    else:
        try:
            serve(store)
        except KeyboardInterrupt:
            print("Планировщик остановлен")


if __name__ == "__main__":
    main()
