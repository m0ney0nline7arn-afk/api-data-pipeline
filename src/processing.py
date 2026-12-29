"""Configurable field mapping, type conversion and data quality checks."""

import json
import math
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from src.extraction import at_path
from src.pipeline_config import Pipeline
from src.store import encode


def convert(value: Any, kind: str) -> Any:
    """Convert a value to a JSON-compatible type without losing decimal precision."""
    if value is None or value == "":
        return None
    if kind == "string":
        return str(value)
    if kind == "integer":
        number = Decimal(str(value))
        if number != number.to_integral_value():
            raise ValueError("Ожидалось целое число")
        return int(number)
    if kind == "decimal":
        number = Decimal(str(value))
        if not number.is_finite():
            raise ValueError("Ожидалось конечное число")
        return str(number)
    if kind == "float":
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Ожидалось конечное число")
        return number
    if kind == "boolean":
        if value in (True, 1, "true", "1", "yes"):
            return True
        if value in (False, 0, "false", "0", "no"):
            return False
        raise ValueError("Ожидалось логическое значение")
    if kind == "date":
        return date.fromisoformat(str(value)[:10]).isoformat()
    if kind == "datetime":
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).isoformat()
    if kind == "json":
        return json.loads(value) if isinstance(value, str) else value
    if kind == "auto":
        return value
    raise ValueError("Неизвестный тип")


def transform(raw: dict, pipeline: Pipeline) -> tuple[dict, list[dict]]:
    """Map one record and return field-level quality issues."""
    output = {}
    issues = []
    mapping = pipeline.mapping or {key: key for key in raw}
    for path, spec in mapping.items():
        spec = {"target": spec} if isinstance(spec, str) else spec
        target = spec.get("target", path.replace(".", "_"))
        try:
            value = at_path(raw, path)
        except (KeyError, IndexError, TypeError, ValueError):
            value = None
        if isinstance(value, str) and spec.get("trim", True):
            value = value.strip()
        if value in (None, ""):
            value = spec.get("default")
        if isinstance(value, str):
            operation = spec.get("transform")
            if operation == "lower":
                value = value.lower()
            elif operation == "upper":
                value = value.upper()
        try:
            value = convert(value, spec.get("type", "auto"))
        except (ValueError, TypeError, InvalidOperation, OverflowError):
            issues.append({"field": target, "reason": "Неверный тип данных"})
            continue
        if spec.get("required") and value is None:
            issues.append({"field": target, "reason": "Обязательное поле отсутствует"})
        output[target] = value
    if output.get(pipeline.unique_key) in (None, ""):
        issues.append({"field": pipeline.unique_key, "reason": "Отсутствует уникальный ключ"})
    for field, rule in pipeline.rules.items():
        value = output.get(field)
        if value is None:
            if rule.get("required"):
                issues.append({"field": field, "reason": "Обязательное поле отсутствует"})
            continue
        try:
            number = Decimal(str(value)) if "min" in rule or "max" in rule else None
            invalid = (("min" in rule and number < Decimal(str(rule["min"]))) or
                       ("max" in rule and number > Decimal(str(rule["max"]))) or
                       ("min_length" in rule and len(str(value)) < rule["min_length"]) or
                       ("max_length" in rule and len(str(value)) > rule["max_length"]) or
                       ("allowed" in rule and value not in rule["allowed"]) or
                       (rule.get("email") and ("@" not in str(value) or "." not in str(value).split("@")[-1])))
            if invalid:
                issues.append({"field": field, "reason": "Значение не соответствует правилу"})
        except (ValueError, TypeError, InvalidOperation):
            issues.append({"field": field, "reason": "Не удалось проверить значение"})
    return output, issues


def prepare(records: list[dict], pipeline: Pipeline) -> tuple[dict[str, tuple[dict, dict]], list[dict], int]:
    """Validate records and retain the first occurrence of each business key."""
    unique = {}
    issues = []
    duplicates = 0
    for index, raw in enumerate(records, 1):
        data, errors = transform(raw, pipeline)
        if errors:
            issues.extend({**error, "row_number": index, "raw": raw} for error in errors)
            if pipeline.error_policy == "stop":
                raise ValueError(f"Ошибка качества данных в строке {index}")
            continue
        key = encode(data[pipeline.unique_key])
        if key in unique:
            duplicates += 1
            continue
        unique[key] = (data, raw)
    return unique, issues, duplicates
