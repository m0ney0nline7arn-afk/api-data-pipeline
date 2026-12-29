"""Run with python -m demo_api.server."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from demo_api.data import generate

DATA = generate()


class Handler(BaseHTTPRequestHandler):
    """Serve synthetic data with several response and pagination formats."""

    def send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        path = parsed.path.strip("/").split("/")
        if path == ["health"]:
            self.send_json(200, {"status": "ok"})
            return
        scenario = query.get("scenario")
        if scenario in ("429", "500", "503"):
            self.send_json(int(scenario), {"error": "Демонстрационная ошибка"})
            return
        if scenario == "invalid_json":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{")
            return
        prefix = path[0] if path[0] in ("crm", "supplier") else ""
        if prefix:
            path = path[1:]
        if not path or path[0] not in DATA:
            self.send_json(404, {"error": "Не найдено"})
            return
        items = [dict(row) for row in DATA[path[0]]]
        if len(path) == 2:
            found = next((row for row in items if str(row["id"]) == path[1]), None)
            self.send_json(200 if found else 404, found or {"error": "Не найдено"})
            return
        if query.get("updated_since"):
            items = [row for row in items if row.get("updated_at", "") >= query["updated_since"]]
        if query.get("status"):
            items = [row for row in items if row.get("status") == query["status"]]
        if query.get("category"):
            items = [row for row in items if str(row.get("category", {}).get("id")) == query["category"]]
        if scenario == "quality" and items:
            items[0]["id"] = None
            items.append(dict(items[-1]))
        if scenario == "changed" and items:
            for item in items[:10]:
                item["status"] = "changed"
            if path[0] == "products":
                for number in range(1, 6):
                    item = dict(items[number - 1])
                    item.update(id=500 + number, sku=f"NEW-{number}", name=f"Новый товар {number}")
                    items.append(item)
        if scenario == "empty":
            items = []
        try:
            limit = min(1000, max(1, int(query.get("limit", 100))))
            offset = max(0, int(query.get("offset", query.get("cursor",
                         (int(query.get("page", 1)) - 1) * limit))))
        except ValueError:
            self.send_json(400, {"error": "Некорректная пагинация"})
            return
        page = items[offset:offset + limit]
        if prefix == "crm":
            self.send_json(200, {"result": {"items": page}})
        else:
            next_cursor = str(offset + limit) if offset + limit < len(items) else None
            if scenario == "repeat_cursor":
                next_cursor = "0"
            self.send_json(200, {"data": page, "pagination": {
                "page": offset // limit + 1, "limit": limit, "total": len(items),
                "next_cursor": next_cursor}})


def main() -> None:
    parser = argparse.ArgumentParser(description="Локальный Demo API")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Demo API: http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()
