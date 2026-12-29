"""Create downloadable reports in Excel, CSV and JSON formats."""

import csv
import io
import json
from datetime import datetime, timezone

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def report(rows: list[dict], format_name: str, title: str = "Отчёт") -> bytes:
    """Serialize a dataset without changing its values."""
    if format_name == "json":
        return json.dumps(rows, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    columns = list(dict.fromkeys(key for row in rows for key in row))
    if format_name == "csv":
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
        return output.getvalue().encode("utf-8-sig")
    if format_name != "xlsx":
        raise ValueError("Неизвестный формат отчёта")
    book = Workbook()
    summary = book.active
    summary.title = "Summary"
    summary.append(["Отчёт", title])
    summary.append(["Создан", datetime.now(timezone.utc).isoformat()])
    summary.append(["Записей", len(rows)])
    summary.column_dimensions["A"].width = 20
    summary.column_dimensions["B"].width = 40
    sheet = book.create_sheet("Data")
    sheet.append(columns)
    for row in rows:
        sheet.append([json.dumps(row.get(col), ensure_ascii=False)
                      if isinstance(row.get(col), (dict, list)) else row.get(col) for col in columns])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1E293B")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for index, col in enumerate(columns, 1):
        width = max([len(col)] + [len(str(row.get(col, ""))) for row in rows[:200]])
        sheet.column_dimensions[get_column_letter(index)].width = min(55, width + 2)
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()
