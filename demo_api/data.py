"""Generate consistent, reproducible synthetic store data."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from random import Random


def generate() -> dict[str, list[dict]]:
    """Generate related products, customers, orders and order lines."""
    rng = Random(42)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    categories = [{"id": i + 1, "name": name} for i, name in enumerate(
        ["Ноутбуки", "Мониторы", "Клавиатуры", "Мыши", "Кабели", "Роутеры",
         "Наушники", "Камеры", "Диски", "Принтеры", "Планшеты", "Адаптеры",
         "Светильники", "Колонки", "Зарядки"])]
    products = []
    for i in range(500):
        category = categories[i % len(categories)]
        products.append({
            "id": i + 1, "sku": f"SKU-{i + 1:05}", "name": f"{category['name']} Model {i + 1}",
            "category": category, "price": f"{rng.randint(500, 90000)}.00",
            "currency": "RUB", "stock_quantity": rng.randint(0, 80), "status": "active",
            "created_at": start.isoformat(), "updated_at": (start + timedelta(days=i % 30)).isoformat(),
        })
    customers = []
    for i in range(300):
        customers.append({
            "id": i + 1, "full_name": f"Тестовый клиент {i + 1:03}",
            "email": f"customer{i + 1}@example.test", "phone": f"+7000{i + 1:07}",
            "city": ["Москва", "Казань", "Пермь", "Томск"][i % 4],
            "created_at": start.isoformat(), "updated_at": (start + timedelta(days=i % 30)).isoformat(),
        })
    orders, lines = [], []
    for i in range(1500):
        total = Decimal(0)
        for j in range(2):
            product = rng.choice(products)
            quantity = rng.randint(1, 3)
            amount = Decimal(product["price"]) * quantity
            total += amount
            lines.append({"id": i * 2 + j + 1, "order_id": i + 1, "product_id": product["id"],
                          "quantity": quantity, "unit_price": product["price"], "total_price": str(amount)})
        stamp = (start + timedelta(days=i % 30, minutes=i % 1440)).isoformat()
        orders.append({"id": i + 1, "customer_id": i % 300 + 1, "order_number": f"ORD-{i + 1:05}",
                       "order_date": stamp, "status": ["paid", "shipped", "cancelled"][i % 3],
                       "total_amount": str(total), "currency": "RUB",
                       "payment_status": "unpaid" if i % 3 == 2 else "paid", "updated_at": stamp})
    return {"products": products, "categories": categories, "customers": customers,
            "orders": orders, "order-items": lines}
