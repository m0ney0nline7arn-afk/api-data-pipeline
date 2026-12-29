"""Install the local demonstration configurations without replacing user settings."""

from src.pipeline_config import Endpoint, Pipeline, Source
from src.store import Store


def seed(store: Store) -> None:
    """Create missing demonstration configurations."""
    sources = [
        Source("demo_store", "Интернет-магазин", "http://127.0.0.1:8765"),
        Source("demo_crm", "CRM", "http://127.0.0.1:8765/crm"),
        Source("demo_supplier", "Поставщик", "http://127.0.0.1:8765/supplier"),
    ]
    for source in sources:
        if not store.get("sources", source.id):
            store.save(source)
    page = {"type": "page", "page_size": 100}
    endpoints = [
        Endpoint("products", "demo_store", "Товары", "/products", "data", pagination=page),
        Endpoint("orders", "demo_store", "Заказы", "/orders", "data", pagination=page),
        Endpoint("customers", "demo_crm", "Клиенты", "/customers", "result.items", pagination=page),
        Endpoint("items", "demo_store", "Позиции заказов", "/order-items", "data", pagination=page),
        Endpoint("quality", "demo_supplier", "Проверка качества", "/products", "data",
                 params={"scenario": "quality"},
                 pagination={"type": "cursor", "page_size": 100}),
        Endpoint("supplier_products", "demo_supplier", "Товары поставщика", "/products", "data",
                 pagination={"type": "cursor", "page_size": 100}),
    ]
    for endpoint in endpoints:
        if not store.get("endpoints", endpoint.id):
            store.save(endpoint)
    pipelines = [
        Pipeline("products", "Синхронизация товаров", "products", "products",
                 rules={"price": {"min": 0}, "stock_quantity": {"min": 0}}),
        Pipeline("orders", "Синхронизация заказов", "orders", "orders", mode="incremental"),
        Pipeline("customers", "Синхронизация клиентов", "customers", "customers",
                 mapping={"id": "id", "full_name": "full_name", "email": {
                     "target": "email", "transform": "lower"}, "phone": "phone",
                     "city": "city", "updated_at": "updated_at"},
                 rules={"email": {"required": True, "email": True}}),
        Pipeline("items", "Позиции заказов", "items", "order-items"),
        Pipeline("analytics", "Аналитика продаж", "items", "analytics",
                 unique_key="product_id", join={"products": "products", "orders": "orders",
                                                "customers": "customers", "items": "items"}),
        Pipeline("quality", "Контроль качества товаров", "quality", "quality",
                 rules={"price": {"min": 0}, "name": {"required": True}}),
        Pipeline("supplier", "Каталог поставщика", "supplier_products", "supplier"),
    ]
    for pipeline in pipelines:
        if not store.get("pipelines", pipeline.id):
            store.save(pipeline)
