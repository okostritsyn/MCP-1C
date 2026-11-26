# -*- coding: utf-8 -*-
"""Загрузка sql_structure.json в Qdrant: полная перезапись коллекции (как в syntax_loader).

Порядок: проверить структуру -> проверить Qdrant и сервис эмбеддингов -> удалить и создать коллекцию ->
загрузить все объекты. Битый или пустой файл коллекцию не трогает.
Точка - объект; векторы "name" (имя) и "description" (вид, имя, параметры, комментарий, что вызывает/меняет).
"""
from typing import Any, Callable, Dict, List, Optional

import requests
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PayloadSchemaType, PointStruct, VectorParams

from .sql_structure import validate

KIND_NAMES = {"procedure": "хранимая процедура", "view": "представление", "function": "функция",
              "trigger": "триггер", "table": "таблица"}


def get_embeddings(texts: List[str], url: str, task: str = "retrieval.passage") -> List[List[float]]:
    response = requests.post(f"{url}/embed", json={"texts": texts, "task": task}, timeout=300)
    response.raise_for_status()
    return response.json()["embeddings"]


def name_text(o: Dict[str, Any]) -> str:
    return f"{KIND_NAMES.get(o['kind'], o['kind'])} {o['name']}"


def description_text(o: Dict[str, Any]) -> str:
    parts = [name_text(o)]
    if o.get("params"):
        parts.append("параметры: " + ", ".join(p["name"].lstrip("@") for p in o["params"]))
    if o.get("comment"):
        parts.append(o["comment"])
    if o.get("writes"):
        parts.append("изменяет: " + ", ".join(o["writes"][:15]))
    if o.get("calls"):
        parts.append("вызывает: " + ", ".join(o["calls"][:15]))
    if o.get("reads"):
        parts.append("читает: " + ", ".join(o["reads"][:15]))
    if o.get("columns"):
        parts.append("колонки: " + ", ".join(c["name"] for c in o["columns"][:30]))
    if o.get("trigger"):
        t = o["trigger"]
        parts.append(f"триггер {t.get('timing', '')} {', '.join(t.get('events', []))} на {t.get('table') or t.get('scope')}")
    return "\n".join(parts)[:2000]


def load_structure(structure: Dict[str, Any], qdrant_host: str, qdrant_port: int, embedding_url: str,
                   collection: str, batch_size: int = 50,
                   log: Callable[[str], None] = print,
                   progress: Optional[Callable[[int, int], None]] = None) -> Dict[str, Any]:
    error = validate(structure)
    if error:
        raise ValueError(f"sql_structure.json: {error} - коллекция не изменена")
    objects = structure["objects"]
    source = structure["source"]

    log("Проверка Qdrant и сервиса эмбеддингов...")
    client = QdrantClient(host=qdrant_host, port=qdrant_port, timeout=300)
    client.get_collections()
    vector_size = len(get_embeddings(["тест"], embedding_url)[0])

    log(f"Пересоздание коллекции {collection} (вектор {vector_size})...")
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(collection_name=collection, vectors_config={
        "name": VectorParams(size=vector_size, distance=Distance.COSINE),
        "description": VectorParams(size=vector_size, distance=Distance.COSINE)})
    for field in ("name_lower", "kind"):
        client.create_payload_index(collection, field, PayloadSchemaType.KEYWORD)

    common = {"database": source.get("database"), "snapshot_date": source.get("snapshot_date"),
              "dbms": source.get("dbms", "mssql")}
    total, done = len(objects), 0
    for start in range(0, total, batch_size):
        batch = objects[start:start + batch_size]
        texts = []
        for o in batch:
            texts += [name_text(o), description_text(o)]
        vectors = get_embeddings(texts, embedding_url)
        points = []
        for i, o in enumerate(batch):
            payload = {**o, **common, "name_lower": o["name"].lower()}
            if start + i == 0:
                payload["source"] = source  # описание снимка - в первой точке
            points.append(PointStruct(id=start + i + 1, payload=payload,
                                      vector={"name": vectors[2 * i], "description": vectors[2 * i + 1]}))
        client.upsert(collection_name=collection, points=points, wait=True)
        done += len(batch)
        if progress:
            progress(done, total)
    log(f"Загружено объектов: {done}")
    return {"objects": done, "database": source.get("database"), "snapshot_date": source.get("snapshot_date"),
            "by_kind": source.get("objects_by_kind", {})}
