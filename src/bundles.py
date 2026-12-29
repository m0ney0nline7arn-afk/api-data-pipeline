"""Import complete source, endpoint and pipeline configuration bundles."""

from src.pipeline_config import Endpoint, Pipeline, Source
from src.store import Store


def import_bundle(store: Store, bundle: dict) -> None:
    """Import new configurations, preserving any existing configurations."""
    groups = [("sources", Source), ("endpoints", Endpoint), ("pipelines", Pipeline)]
    prepared = []
    known = {kind: {item.id for item in store.configs(kind)} for kind, _ in groups}
    for kind, cls in groups:
        for payload in bundle.get(kind, []):
            item = cls(**payload)
            if item.id in known[kind]:
                raise ValueError(f"Идентификатор уже существует: {kind}/{item.id}")
            if isinstance(item, Endpoint) and item.source_id not in known["sources"]:
                raise ValueError("Источник endpoint отсутствует")
            if isinstance(item, Pipeline) and item.endpoint_id not in known["endpoints"]:
                raise ValueError("Endpoint конвейера отсутствует")
            known[kind].add(item.id)
            prepared.append(item)
    for item in prepared:
        store.save(item)
