"""Russian-language Streamlit workspace for API Data Pipeline."""

import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from uuid import uuid4

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

from src.demo_setup import seed
from src.pipeline_config import Endpoint, Pipeline, Source, to_dict
from src.processing import transform
from src.reports import report
from src.runner import run_pipeline
from src.settings import DATABASE_PATH
from src.store import Store

st.set_page_config(page_title="API Data Pipeline", page_icon="📊", layout="wide")
st.title("API Data Pipeline")

if "db_path" not in st.session_state:
    st.session_state.db_path = str(DATABASE_PATH)
new_database = not Path(st.session_state.db_path).exists()
store = Store(st.session_state.db_path)
if new_database:
    seed(store)

pages = ["Панель управления", "Аналитика продаж", "Источники данных", "Endpoints", "Конвейеры данных",
         "Сопоставление полей", "Просмотр данных", "Запуск синхронизации",
         "История запусков", "Изменения данных", "Ошибки и качество данных",
         "Отчёты", "Расписание", "Настройки"]
page = st.sidebar.radio("Навигация", pages)
sources = store.configs("sources")
endpoints = store.configs("endpoints")
pipelines = store.configs("pipelines")


def choose_pipeline(label: str = "Конвейер") -> Pipeline | None:
    if not pipelines:
        st.info("Создайте конвейер на соответствующей странице.")
        return None
    return st.selectbox(label, pipelines, format_func=lambda p: p.name)


def parse_json(value: str, expected: type = dict):
    parsed = json.loads(value)
    if not isinstance(parsed, expected):
        raise ValueError("Неверная структура JSON")
    return parsed


def saved(item) -> None:
    store.save(item)
    st.success("Настройки сохранены.")


def config_actions(item, kind: str) -> None:
    """Offer explicit deletion of unused configuration and duplication."""
    if st.button("Дублировать конфигурацию", key="copy_" + kind):
        data = to_dict(item)
        data.update(id=uuid4().hex, name=item.name + " (копия)")
        saved(type(item)(**data))
    confirmed = st.checkbox("Подтверждаю удаление конфигурации", key="confirm_" + kind)
    if st.button("Удалить конфигурацию", disabled=not confirmed, key="delete_" + kind):
        try:
            store.delete_config(kind, item.id)
            st.rerun()
        except sqlite3.IntegrityError:
            st.error("Конфигурация используется. Сначала отключите связанные элементы или деактивируйте её.")


def data_rows(pipeline_id: str, search: str = "") -> list[dict]:
    result, offset = [], 0
    while batch := store.rows("records", pipeline_id, 1000, offset, search):
        result.extend(json.loads(row["data"]) for row in batch)
        offset += len(batch)
    return result


def demo_status() -> bool:
    try:
        return requests.get("http://127.0.0.1:8765/health", timeout=1).ok
    except requests.RequestException:
        return False


st.sidebar.caption("Локальная рабочая область")
if st.sidebar.button("Запустить Demo API", disabled=demo_status()):
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    st.session_state.demo_process = subprocess.Popen(
        [sys.executable, "-m", "demo_api.server"], stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, **options)
    import time
    for _ in range(20):
        if demo_status():
            break
        time.sleep(0.1)
    st.rerun()
st.sidebar.caption("Demo API: " + ("работает" if demo_status() else "остановлен"))
if "demo_process" in st.session_state and st.sidebar.button("Остановить Demo API"):
    st.session_state.demo_process.terminate()
    del st.session_state.demo_process
    st.rerun()

st.header(page)

if page == "Панель управления":
    runs = store.rows("runs", limit=10000)
    filters = st.columns(3)
    days = filters[0].selectbox("Период", ["Все", "Сегодня", "7 дней", "30 дней"])
    selected = filters[1].selectbox("Источник", ["Все"] + [s.id for s in sources])
    pipeline_filter = filters[2].selectbox("Конвейер", ["Все"] + [p.id for p in pipelines])
    endpoint_sources = {e.id: e.source_id for e in endpoints}
    pipeline_sources = {p.id: endpoint_sources.get(p.endpoint_id) for p in pipelines}
    now = datetime.now(timezone.utc)
    for_days = {"Сегодня": 1, "7 дней": 7, "30 дней": 30}
    runs = [r for r in runs if (selected == "Все" or pipeline_sources.get(r["pipeline_id"]) == selected)
            and (pipeline_filter == "Все" or r["pipeline_id"] == pipeline_filter)
            and (days == "Все" or (now - datetime.fromisoformat(r["started"])).total_seconds()
                 < for_days[days] * 86400)]
    stats = [json.loads(r["stats"]) for r in runs if not r["dry_run"]]
    cols = st.columns(4)
    for col, label, value in zip(cols, ["Источники", "Активные конвейеры", "Записи", "Запуски"],
                                 [len(sources), sum(p.active for p in pipelines), store.count("records"), len(runs)]):
        col.metric(label, value)
    cols = st.columns(4)
    for col, label, value in zip(cols, ["Успешные", "Неудачные", "Добавлено", "Обновлено"],
                                 [sum(r["status"] == "success" for r in runs),
                                  sum(r["status"] == "failed" for r in runs),
                                  sum(s.get("inserted", 0) for s in stats),
                                  sum(s.get("updated", 0) for s in stats)]):
        col.metric(label, value)
    st.caption(f"Ошибок качества в базе: {store.count('issues')}")
    if runs:
        chart = pd.DataFrame([{"Дата": r["started"][:10], "Статус": r["status"],
                               "Добавлено": json.loads(r["stats"]).get("inserted", 0),
                               "Обновлено": json.loads(r["stats"]).get("updated", 0)}
                              for r in runs])
        st.plotly_chart(px.histogram(chart, x="Дата", color="Статус", title="Запуски по дням"))
        st.line_chart(chart.groupby("Дата")[["Добавлено", "Обновлено"]].sum())
    else:
        st.info("Запустите синхронизацию, чтобы увидеть показатели.")

elif page == "Аналитика продаж":
    orders = data_rows("orders")
    products = data_rows("products")
    items = data_rows("items")
    customers = data_rows("customers")
    if not orders or not products or not items:
        st.info("Для аналитики синхронизируйте товары, заказы, клиентов и позиции заказов.")
    else:
        from decimal import Decimal
        valid_orders = [o for o in orders if o["status"] != "cancelled"]
        revenue = sum((Decimal(o["total_amount"]) for o in valid_orders), Decimal(0))
        metrics = st.columns(4)
        for col, label, value in zip(metrics, ["Выручка, RUB", "Заказы", "Средний чек", "Клиенты"],
                                     [f"{revenue:,.2f}", len(valid_orders),
                                      f"{revenue / max(1, len(valid_orders)):,.2f}", len(customers)]):
            col.metric(label, value)
        st.caption("Отменённые заказы исключены из выручки и среднего чека.")
        frame = pd.DataFrame(valid_orders)
        frame["Дата"] = frame["order_date"].str[:10]
        frame["Выручка"] = pd.to_numeric(frame["total_amount"])
        st.line_chart(frame.groupby("Дата")[["Выручка"]].sum())
        st.bar_chart(pd.DataFrame(orders).groupby("status").size())
        analytics = pd.DataFrame(data_rows("analytics"))
        if not analytics.empty:
            analytics["revenue"] = pd.to_numeric(analytics["revenue"])
            st.subheader("Продажи по категориям")
            st.bar_chart(analytics.groupby("category")[["revenue"]].sum())
            st.subheader("Топ товаров")
            st.dataframe(analytics.nlargest(10, "revenue")[["product_name", "quantity", "revenue"]])

elif page == "Источники данных":
    st.dataframe([to_dict(s) for s in sources], use_container_width=True)
    choice = st.selectbox("Источник", ["Создать"] + [s.id for s in sources])
    item = store.get("sources", choice) if choice != "Создать" else None
    with st.form("source"):
        name = st.text_input("Название", item.name if item else "")
        url = st.text_input("Base URL", item.base_url if item else "")
        description = st.text_area("Описание", item.description if item else "")
        active = st.checkbox("Активен", item.active if item else True)
        timeout = st.number_input("Timeout, секунд", 1.0, 120.0, float(item.timeout if item else 15))
        retries = st.number_input("Попыток", 1, 8, item.retries if item else 3)
        interval = st.number_input("Интервал между запросами", 0.0, 60.0, float(item.interval if item else 0))
        submit = st.form_submit_button("Сохранить")
    if submit:
        if name and url:
            saved(Source(item.id if item else uuid4().hex, name, url, description, active,
                         timeout, retries, interval))
        else:
            st.error("Укажите название и URL.")
    if item:
        config_actions(item, "sources")
        related = [e for e in endpoints if e.source_id == item.id]
        st.write("Endpoints", [e.name for e in related])
        if related:
            endpoint = st.selectbox("Endpoint для проверки", related, format_func=lambda e: e.name)
            if st.button("Проверить подключение"):
                try:
                    start = monotonic()
                    response = requests.get(item.base_url.rstrip("/") + "/" + endpoint.path.lstrip("/"),
                                            params=endpoint.params, timeout=item.timeout)
                    st.write({"HTTP": response.status_code, "секунды": round(monotonic() - start, 3),
                              "байт": len(response.content), "тип": response.headers.get("Content-Type")})
                    st.code(response.text[:2000], language="json")
                except requests.RequestException as exc:
                    st.error(str(exc))

elif page == "Endpoints":
    st.dataframe([to_dict(e) for e in endpoints], use_container_width=True)
    choice = st.selectbox("Endpoint", ["Создать"] + [e.id for e in endpoints])
    item = store.get("endpoints", choice) if choice != "Создать" else None
    if not sources:
        st.info("Сначала создайте источник.")
        st.stop()
    with st.form("endpoint"):
        source_id = st.selectbox("Источник", [s.id for s in sources],
                                 index=next((i for i, s in enumerate(sources) if item and s.id == item.source_id), 0))
        name = st.text_input("Название", item.name if item else "")
        path = st.text_input("Путь", item.path if item else "/")
        records_path = st.text_input("Путь к массиву JSON", item.records_path if item else "data")
        params = st.text_area("Query parameters (JSON)", json.dumps(item.params if item else {}, ensure_ascii=False))
        pagination = st.text_area("Пагинация (JSON)", json.dumps(item.pagination if item else
                                  {"type": "page", "page_size": 100}, ensure_ascii=False, indent=2))
        active = st.checkbox("Активен", item.active if item else True)
        submit = st.form_submit_button("Сохранить")
    if submit:
        try:
            if not name or not path:
                raise ValueError("Укажите название и путь")
            saved(Endpoint(item.id if item else uuid4().hex, source_id, name, path, records_path,
                           parse_json(params), parse_json(pagination), active))
        except (ValueError, TypeError) as exc:
            st.error(str(exc))
    if item and st.button("Просмотреть ответ"):
        source = store.get("sources", item.source_id)
        try:
            response = requests.get(source.base_url.rstrip("/") + "/" + item.path.lstrip("/"),
                                    params=item.params, timeout=source.timeout)
            st.code(response.text[:5000], language="json")
        except requests.RequestException as exc:
            st.error(str(exc))
    if item:
        config_actions(item, "endpoints")

elif page == "Конвейеры данных":
    st.dataframe([{"id": p.id, "Название": p.name, "Endpoint": p.endpoint_id,
                   "Тип": p.entity, "Режим": p.mode, "Активен": p.active} for p in pipelines])
    choice = st.selectbox("Конвейер", ["Создать"] + [p.id for p in pipelines])
    item = store.get("pipelines", choice) if choice != "Создать" else None
    if item:
        config_actions(item, "pipelines")
        st.download_button("Экспорт конфигурации", json.dumps(to_dict(item), ensure_ascii=False, indent=2),
                           file_name=f"{item.id}.json")
    uploaded = st.file_uploader("Импорт конфигурации", type=["json"])
    if uploaded and st.button("Импортировать как новый"):
        try:
            data = parse_json(uploaded.getvalue().decode("utf-8"))
            data["id"] = uuid4().hex
            if data.get("endpoint_id") not in [e.id for e in endpoints]:
                raise ValueError("Endpoint отсутствует в текущей базе")
            saved(Pipeline(**data))
            st.rerun()
        except (ValueError, TypeError) as exc:
            st.error(str(exc))
    if not endpoints:
        st.info("Создайте Endpoint.")
        st.stop()
    with st.form("pipeline"):
        name = st.text_input("Название", item.name if item else "")
        endpoint_id = st.selectbox("Endpoint", [e.id for e in endpoints],
                                   index=next((i for i, e in enumerate(endpoints) if item and e.id == item.endpoint_id), 0))
        entity = st.text_input("Тип данных", item.entity if item else "records")
        key = st.text_input("Уникальный ключ результата", item.unique_key if item else "id")
        mode = st.selectbox("Режим", ["full", "incremental"], index=int(bool(item and item.mode == "incremental")))
        export_options = ["", "xlsx", "csv", "json"]
        export_format = st.selectbox("Автоэкспорт", export_options,
                                     format_func=lambda x: x or "Выключен",
                                     index=export_options.index(item.export_format) if item and item.export_format in export_options else 0)
        incremental_param = st.text_input("Параметр времени API", item.incremental_param if item else "updated_since")
        mapping = st.text_area("Mapping (JSON)", json.dumps(item.mapping if item else {}, ensure_ascii=False, indent=2))
        rules = st.text_area("Правила проверки (JSON)", json.dumps(item.rules if item else {}, ensure_ascii=False, indent=2))
        join = st.text_area("Объединение локальных данных (JSON)", json.dumps(item.join if item else {}, ensure_ascii=False))
        policy = st.selectbox("Политика ошибок", ["skip", "stop", "threshold"],
                              index=["skip", "stop", "threshold"].index(item.error_policy) if item else 0)
        threshold = st.number_input("Допустимая доля ошибок", 0.0, 1.0, float(item.error_threshold if item else 0.1))
        active = st.checkbox("Активен", item.active if item else True)
        submit = st.form_submit_button("Сохранить конвейер")
    if submit:
        try:
            if not name or not key:
                raise ValueError("Укажите название и ключ")
            saved(Pipeline(item.id if item else uuid4().hex, name, endpoint_id, entity, key,
                           parse_json(mapping), parse_json(rules), mode=mode, error_policy=policy,
                           error_threshold=threshold, active=active,
                           incremental_param=incremental_param, export_format=export_format,
                           interval_minutes=item.interval_minutes if item else 0, join=parse_json(join)))
        except (ValueError, TypeError) as exc:
            st.error(str(exc))

elif page == "Сопоставление полей":
    item = choose_pipeline()
    if item:
        mapping = item.mapping
        rows = [{"source": k, "target": v if isinstance(v, str) else v.get("target", k),
                 "type": "auto" if isinstance(v, str) else v.get("type", "auto"),
                 "required": False if isinstance(v, str) else v.get("required", False),
                 "transform": "" if isinstance(v, str) else v.get("transform", "")}
                for k, v in mapping.items()]
        suggestion_key = "suggested_" + item.id
        if st.button("Предложить поля из сохранённых данных"):
            samples = store.rows("records", item.id, 1)
            sample = json.loads(samples[0]["data"]) if samples else {}
            st.session_state[suggestion_key] = [{"source": k, "target": k, "type": "auto",
                                                "required": False, "transform": ""} for k in sample]
        rows = st.session_state.get(suggestion_key, rows)
        edited = st.data_editor(pd.DataFrame(rows, columns=["source", "target", "type", "required", "transform"]),
                                num_rows="dynamic", use_container_width=True)
        if st.button("Сохранить сопоставление"):
            item.mapping = {r["source"]: {k: r[k] for k in ("target", "type", "required", "transform")
                                        if pd.notna(r[k]) and r[k] != ""} for r in edited.to_dict("records")
                            if r["source"]}
            saved(item)
            st.session_state.pop(suggestion_key, None)
        sample = st.text_area("Пример исходной записи (JSON)", '{"id": 1, "name": "Товар"}')
        try:
            data, issues = transform(parse_json(sample), item)
            st.json({"result": data, "issues": issues})
        except (ValueError, TypeError) as exc:
            st.error(str(exc))

elif page == "Запуск синхронизации":
    item = choose_pipeline()
    if item:
        mode = st.selectbox("Режим", ["full", "incremental"], index=int(item.mode == "incremental"))
        limit = st.number_input("Лимит записей (0 — без ограничения)", min_value=0, value=0)
        dry = st.checkbox("Dry Run", value=True)
        if st.button("Запустить"):
            try:
                status = st.empty()
                with st.spinner("Получение и обработка данных…"):
                    result = run_pipeline(store, item.id, dry_run=dry, mode=mode, limit=int(limit) or None,
                                          progress=lambda counters: status.write(counters))
                status.empty()
                st.json(result)
            except Exception as exc:
                st.error(f"Запуск не завершён: {exc}")

elif page == "Просмотр данных":
    item = choose_pipeline()
    if item:
        search = st.text_input("Поиск")
        number = st.number_input("Страница", min_value=1, value=1)
        rows = store.rows("records", item.id, 100, (number - 1) * 100, search)
        frame = pd.DataFrame([json.loads(r["data"]) for r in rows])
        if not frame.empty:
            columns = st.multiselect("Столбцы", list(frame.columns), default=list(frame.columns))
            st.dataframe(frame[columns].sort_index(), use_container_width=True)
            with st.expander("Исходная запись"):
                st.json(json.loads(rows[0]["raw"]))
        else:
            st.info("Нет записей на этой странице.")

elif page in ("История запусков", "Изменения данных", "Ошибки и качество данных"):
    kind = {"История запусков": "runs", "Изменения данных": "changes",
            "Ошибки и качество данных": "issues"}[page]
    selected = st.selectbox("Конвейер", ["Все"] + [p.id for p in pipelines])
    number = st.number_input("Страница", min_value=1, value=1)
    rows = store.rows(kind, None if selected == "Все" else selected, 100, (number - 1) * 100)
    st.dataframe(rows, use_container_width=True)
    if kind == "changes" and rows:
        frame = pd.DataFrame(rows)
        st.bar_chart(frame.groupby(frame["created"].str[:10]).size())
    if rows:
        st.download_button("Скачать страницу Excel", report(rows, "xlsx", page), "history.xlsx")

elif page == "Отчёты":
    item = choose_pipeline()
    if item:
        fmt = st.selectbox("Формат", ["xlsx", "csv", "json"])
        filename = st.text_input("Имя отчёта", item.id)
        search = st.text_input("Поиск")
        sample = store.rows("records", item.id, 1, search=search)
        fields = list(json.loads(sample[0]["data"])) if sample else []
        columns = st.multiselect("Столбцы", fields, default=fields)
        if st.button("Сформировать"):
            rows = data_rows(item.id, search)
            rows = [{key: row.get(key) for key in columns} for row in rows]
            st.session_state.report_data = (report(rows, fmt, item.name), filename, fmt)
        if "report_data" in st.session_state:
            content, filename, fmt = st.session_state.report_data
            st.download_button("Скачать отчёт", content, f"{filename}.{fmt}")

elif page == "Расписание":
    item = choose_pipeline()
    if item:
        options = [0, 15, 30, 60, 360, 1440, 10080]
        interval = st.selectbox("Интервал, минут", options,
                                index=options.index(item.interval_minutes) if item.interval_minutes in options else 0)
        if st.button("Сохранить расписание"):
            item.interval_minutes = interval
            saved(item)
        with store.connection() as db:
            heartbeat = db.execute("SELECT seen FROM heartbeat WHERE id=1").fetchone()
            next_run = db.execute("SELECT next_run FROM schedules WHERE pipeline_id=?", (item.id,)).fetchone()
        running = heartbeat and (datetime.now(timezone.utc) - datetime.fromisoformat(heartbeat[0])).total_seconds() < 60
        st.write("Планировщик:", "активен" if running else "не запущен")
        st.write("Следующий запуск (UTC):", next_run[0] if next_run else "после запуска планировщика")
        st.code("python cli.py scheduler")

else:
    st.write("Текущая база:", str(store.path.resolve()))
    with st.form("settings"):
        path = st.text_input("Путь к базе данных", st.session_state.db_path)
        submit = st.form_submit_button("Открыть базу")
    if submit:
        if path.strip():
            st.session_state.db_path = path.strip()
            st.rerun()
        else:
            st.error("Укажите путь.")
    st.caption("При переключении существующая база остаётся на диске.")
