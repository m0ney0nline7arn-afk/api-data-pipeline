"""Join synchronized store data for product sales analytics."""

import json
from decimal import Decimal

from src.store import Store


def sales_dataset(store: Store, sources: dict[str, str]) -> list[dict]:
    """Aggregate order lines using locally synchronized business records."""
    datasets = {}
    with store.connection() as db:
        for name, pipeline_id in sources.items():
            rows = [json.loads(row[0]) for row in db.execute(
                "SELECT data FROM records WHERE pipeline_id=?", (pipeline_id,))]
            if not rows:
                raise ValueError(f"Сначала синхронизируйте данные {name}")
            datasets[name] = {str(row["id"]): row for row in rows}
    totals = {}
    for line in datasets["items"].values():
        order = datasets["orders"].get(str(line["order_id"]))
        product = datasets["products"].get(str(line["product_id"]))
        if not order or not product or order["status"] == "cancelled":
            continue
        customer = datasets["customers"].get(str(order["customer_id"]))
        key = product["id"]
        item = totals.setdefault(key, {"product_id": key, "product_name": product["name"],
                                      "category": product["category"]["name"], "quantity": 0,
                                      "revenue": Decimal(0), "orders": set(), "customers": set()})
        item["quantity"] += line["quantity"]
        item["revenue"] += Decimal(line["total_price"])
        item["orders"].add(order["id"])
        if customer:
            item["customers"].add(customer["id"])
    return [{**item, "revenue": str(item["revenue"]), "orders": len(item["orders"]),
             "customers": len(item["customers"])} for item in totals.values()]
