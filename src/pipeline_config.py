"""Configuration and defaults for locally stored pipelines."""

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Source:
    id: str
    name: str
    base_url: str
    description: str = ""
    active: bool = True
    timeout: float = 15
    retries: int = 3
    interval: float = 0

    def __post_init__(self) -> None:
        if not self.id or not self.name or not self.base_url:
            raise ValueError("Укажите ID, название и URL источника")
        if self.timeout <= 0 or self.retries < 1 or self.interval < 0:
            raise ValueError("Неверные параметры запроса")


@dataclass
class Endpoint:
    id: str
    source_id: str
    name: str
    path: str
    records_path: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    pagination: dict[str, Any] = field(default_factory=lambda: {"type": "none"})
    active: bool = True

    def __post_init__(self) -> None:
        if not self.id or not self.source_id or not self.path:
            raise ValueError("Укажите источник и путь endpoint")
        if self.pagination.get("type", "none") not in ("none", "page", "offset", "cursor", "next"):
            raise ValueError("Неизвестный тип пагинации")


@dataclass
class Pipeline:
    id: str
    name: str
    endpoint_id: str
    entity: str
    unique_key: str = "id"
    mapping: dict[str, Any] = field(default_factory=dict)
    rules: dict[str, Any] = field(default_factory=dict)
    mode: str = "full"
    incremental_param: str = "updated_since"
    timestamp_field: str = "updated_at"
    error_policy: str = "skip"
    error_threshold: float = 0.1
    active: bool = True
    interval_minutes: int = 0
    join: dict[str, str] = field(default_factory=dict)
    export_format: str = ""

    def __post_init__(self) -> None:
        if not self.id or not self.name or not self.unique_key:
            raise ValueError("Укажите ID, название и уникальный ключ")
        if self.mode not in ("full", "incremental"):
            raise ValueError("Неизвестный режим синхронизации")
        if self.error_policy not in ("skip", "stop", "threshold"):
            raise ValueError("Неизвестная политика ошибок")
        if not 0 <= self.error_threshold <= 1 or self.interval_minutes < 0:
            raise ValueError("Неверный порог ошибок или интервал")
        if self.export_format not in ("", "xlsx", "csv", "json"):
            raise ValueError("Неизвестный формат экспорта")
        if any(not isinstance(spec, (str, dict)) for spec in self.mapping.values()):
            raise ValueError("Неверное описание сопоставления")


def to_dict(value: Source | Endpoint | Pipeline) -> dict[str, Any]:
    """Convert a configuration to a JSON-compatible dictionary."""
    return asdict(value)
