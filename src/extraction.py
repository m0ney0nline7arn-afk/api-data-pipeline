"""REST extraction and bounded pagination."""

import logging
import time
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urljoin

import requests

from src.pipeline_config import Endpoint, Source

logger = logging.getLogger(__name__)


def at_path(value: Any, path: str) -> Any:
    """Resolve a dotted JSON path. An empty path selects the root."""
    for part in path.split(".") if path else ():
        if isinstance(value, list):
            value = value[int(part)]
        else:
            value = value[part]
    return value


@dataclass
class Extracted:
    records: list[dict]
    pages: int
    requests: int
    complete: bool


class ExtractionError(ValueError):
    """An API response could not be used for data extraction."""


def request_page(url: str, params: dict, source: Source) -> tuple[Any, dict, int]:
    """Fetch a JSON page, retrying temporary transport and server failures."""
    attempts = max(1, min(source.retries, 8))
    for attempt in range(attempts):
        if source.interval:
            time.sleep(source.interval)
        try:
            with requests.get(url, params=params, timeout=source.timeout) as response:
                logger.info("HTTP %s, %.3fs", response.status_code,
                            response.elapsed.total_seconds())
                if response.status_code in (408, 429, 500, 502, 503, 504) and attempt + 1 < attempts:
                    delay = response.headers.get("Retry-After", "")
                    time.sleep(min(60, float(delay) if delay.isdigit() else 2 ** attempt))
                    continue
                if response.status_code >= 400:
                    descriptions = {400: "Некорректные параметры", 401: "Требуется авторизация",
                                    403: "Доступ запрещён", 404: "Endpoint не найден",
                                    408: "Истекло время ожидания", 429: "Превышен лимит запросов",
                                    500: "Ошибка сервера", 502: "Ошибка шлюза",
                                    503: "Сервис недоступен", 504: "Истекло время ожидания шлюза"}
                    raise ExtractionError(f"HTTP {response.status_code}. "
                                          f"{descriptions.get(response.status_code, 'Ошибка запроса')}")
                try:
                    return response.json(), dict(response.links), attempt + 1
                except ValueError as exc:
                    raise ExtractionError("Ответ API не содержит корректный JSON") from exc
        except (requests.Timeout, requests.ConnectionError) as exc:
            if attempt + 1 == attempts:
                raise ExtractionError("Не удалось соединиться с API") from exc
            time.sleep(2 ** attempt)
    raise RuntimeError("Запрос не выполнен")


def extract(source: Source, endpoint: Endpoint, extra: dict | None = None,
            record_limit: int | None = None,
            progress: Callable[[dict], None] | None = None) -> Extracted:
    """Collect pages until exhausted or a configured limit is reached."""
    config = endpoint.pagination
    kind = config.get("type", "none")
    if kind not in {"none", "page", "offset", "cursor", "next"}:
        raise ValueError("Неизвестный тип пагинации")
    size = max(1, int(config.get("page_size", 100)))
    max_pages = max(1, int(config.get("max_pages", 100)))
    max_records = max(1, int(config.get("max_records", 100000)))
    if record_limit is not None:
        max_records = min(max_records, max(1, record_limit))
    base = urljoin(source.base_url.rstrip("/") + "/", endpoint.path.lstrip("/"))
    params = {**endpoint.params, **(extra or {})}
    page = int(config.get("start_page", 1))
    offset = 0
    cursor = None
    url = base
    seen = set()
    records = []
    requests_count = 0
    for index in range(max_pages):
        query = dict(params)
        if kind == "page":
            query[config.get("page_param", "page")] = page
        if kind == "offset":
            query[config.get("offset_param", "offset")] = offset
        if kind in ("page", "offset"):
            query[config.get("limit_param", "limit")] = size
        if kind == "cursor" and cursor is not None:
            query[config.get("cursor_param", "cursor")] = cursor
        marker = (url, repr(sorted(query.items())))
        if marker in seen:
            raise ValueError("Повторяющаяся страница пагинации")
        seen.add(marker)
        body, links, attempts = request_page(url, query, source)
        requests_count += attempts
        try:
            items = at_path(body, endpoint.records_path)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ValueError("Путь к записям отсутствует в JSON") from exc
        if not isinstance(items, list) or any(not isinstance(x, dict) for x in items):
            raise ValueError("Ожидался массив объектов JSON")
        remaining = max_records - len(records)
        records.extend(items[:remaining])
        if progress:
            progress({"stage": "Загрузка", "pages": index + 1,
                      "requests": requests_count, "received": len(records)})
        if len(items) > remaining:
            return Extracted(records, index + 1, requests_count, False)
        if kind == "none" or not items:
            return Extracted(records, index + 1, requests_count, True)
        if kind in ("page", "offset"):
            if len(items) < size:
                return Extracted(records, index + 1, requests_count, True)
            page += 1
            offset += size
        elif kind == "cursor":
            try:
                cursor = at_path(body, config.get("next_path", "pagination.next_cursor"))
            except (KeyError, TypeError, IndexError):
                cursor = None
            if cursor is None or cursor == "":
                return Extracted(records, index + 1, requests_count, True)
        else:
            try:
                next_url = at_path(body, config["next_path"]) if config.get("next_path") else links.get("next", {}).get("url")
            except (KeyError, TypeError, IndexError):
                next_url = None
            if not next_url:
                return Extracted(records, index + 1, requests_count, True)
            url = urljoin(url, next_url)
        if len(records) >= max_records:
            return Extracted(records, index + 1, requests_count, False)
    return Extracted(records, max_pages, requests_count, False)
