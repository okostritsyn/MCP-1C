"""Дополнить уже загруженный индекс без пересчёта векторов (этап C плана доработки 1c-rag):

  * полный текст модуля в payload 1c_modules_full ("code") - только если код и разбор в архиве
    совпадают с проиндексированными (проверка по content_hash модуля);
  * значения перечислений в payload 1c_objects_meta ("enum_values", порядок = _EnumOrder) - только
    если метаданные в архиве совпадают с проиндексированными (проверка по content_hash объекта);
  * keyword payload-индексы (object_type, object_name, module_name, procedure_name, calls_to);
  * служебная точка 1c_meta: имя/версия конфигурации, md5 архива, отпечаток кода, даты.

Векторы не трогаются: новый текст эмбеддинга процедур (C4) и префиксы E5 применятся только
при полной переиндексации.

Запуск (с хоста, Qdrant на localhost:6333):
    python backfill_index.py <parsed WMS.zip> [--configuration-xml <путь к Configuration.xml>] [--dry-run]
Из контейнера loader-1c:
    docker exec loader-1c python backfill_index.py /data/out_conf/.../WMS.zip
"""
import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import SetPayloadOperation, SetPayload, Filter, FieldCondition, MatchValue

from config import QDRANT_HOST, QDRANT_PORT, COLLECTION_MODULES, COLLECTION_OBJECTS
from rag_extras import (ensure_payload_indexes, read_configuration_xml, modules_code_md5, write_index_meta,
                        now_utc)


def module_hash(code: str, payload: dict) -> str:
    """Тот же хеш, что calculate_module_hash в loader.py, но разбор берётся из payload модуля."""
    items = [[it.get('name'), it.get('start_line'), it.get('end_line'), it.get('params'),
              it.get('is_export'), it.get('calls_to')]
             for key in ('procedures', 'functions') for it in (payload.get(key) or [])]
    return hashlib.sha256((code + json.dumps(items, ensure_ascii=False, sort_keys=True)).encode('utf-8')).hexdigest()


def object_hash(metadata: dict) -> str:
    """Тот же хеш, что calculate_object_hash в loader.py."""
    text = json.dumps(metadata, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def backfill_enum_values(client: QdrantClient, z: zipfile.ZipFile, prefix: str) -> list:
    """Операции записи enum_values (значения перечисления в порядке _EnumOrder) в payload объектов.

    Хеш объекта уже учитывает «Значения», поэтому инкрементальная загрузка loader-а поле не допишет.
    Пишется только если метаданные в архиве совпадают с проиндексированными (content_hash объекта)."""
    points, offset = [], None
    flt = Filter(must=[FieldCondition(key="object_type", match=MatchValue(value="Перечисление"))])
    while True:
        batch, offset = client.scroll(COLLECTION_OBJECTS, scroll_filter=flt, limit=200, offset=offset,
                                      with_vectors=False,
                                      with_payload=["object_name", "content_hash", "enum_values"])
        points += batch
        if offset is None:
            break

    ops, stats, problems = [], {"ok": 0, "already": 0, "missing": 0, "changed": 0}, []
    names = set(z.namelist())
    for pt in points:
        p = pt.payload or {}
        rel = f"{prefix}metadata/Перечисление/{p.get('object_name')}.json"
        if rel not in names:
            stats["missing"] += 1
            problems.append(f"нет в архиве: {rel}")
            continue
        # как load_object_metadata в loader.py: json.load(encoding='utf-8')
        metadata = json.loads(z.read(rel).decode("utf-8"))
        if p.get("content_hash") and object_hash(metadata) != p["content_hash"]:
            stats["changed"] += 1
            problems.append(f"метаданные отличаются от индекса: {rel}")
            continue
        values = metadata.get("Значения", metadata.get("enum_values", []))
        if p.get("enum_values") == values:
            stats["already"] += 1
            continue
        stats["ok"] += 1
        ops.append(SetPayloadOperation(set_payload=SetPayload(payload={"enum_values": values}, points=[pt.id])))

    print(f"Перечислений в индексе: {len(points)}; записать значения: {stats['ok']}, уже есть: "
          f"{stats['already']}, нет в архиве: {stats['missing']}, отличается: {stats['changed']}")
    for line in problems[:20]:
        print("  ⚠", line)
    return ops


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archive", help="архив парсера (parsed_<имя>/<имя>.zip), из которого загружен индекс")
    ap.add_argument("--configuration-xml", help="Configuration.xml выгрузки - имя и версия, если в архиве "
                                                "нет build_info.json")
    ap.add_argument("--host", default=QDRANT_HOST)
    ap.add_argument("--port", type=int, default=QDRANT_PORT)
    ap.add_argument("--dry-run", action="store_true", help="только проверить, ничего не записывать")
    args = ap.parse_args()

    archive = Path(args.archive)
    z = zipfile.ZipFile(archive)
    names = z.namelist()
    prefix = next((n[:-len("objects.csv")] for n in names if n.endswith("objects.csv")), "")

    def read_text(name: str) -> str:
        # как loader: read_text(encoding='utf-8-sig') - BOM убирается, переводы строк -> \n
        return io.TextIOWrapper(z.open(name), encoding="utf-8-sig").read()

    codes = {}
    for n in names:
        if n.startswith(prefix + "modules/") and n.endswith(".bsl"):
            codes[n[len(prefix + "modules/"):]] = read_text(n)
    print(f"Архив: {archive} ({len(codes)} модулей)")

    client = QdrantClient(host=args.host, port=args.port, timeout=120)
    points, offset = [], None
    while True:
        batch, offset = client.scroll(COLLECTION_MODULES, limit=200, offset=offset, with_vectors=False,
                                      with_payload=["object_type", "object_name", "module_name", "file_path",
                                                    "procedures", "functions", "content_hash", "code"])
        points += batch
        if offset is None:
            break

    ops, stats = [], {"ok": 0, "already": 0, "missing": 0, "changed": 0}
    problems = []
    for pt in points:
        p = pt.payload or {}
        rel = f"{p.get('object_type')}/{p.get('object_name')}/{p.get('module_name')}.bsl"
        code = codes.get(rel)
        if code is None:
            stats["missing"] += 1
            problems.append(f"нет в архиве: {rel}")
            continue
        if p.get("content_hash") and module_hash(code, p) != p["content_hash"]:
            stats["changed"] += 1
            problems.append(f"код/разбор отличается от индекса: {rel}")
            continue
        if p.get("code") == code:
            stats["already"] += 1
            continue
        stats["ok"] += 1
        ops.append(SetPayloadOperation(set_payload=SetPayload(payload={"code": code}, points=[pt.id])))

    print(f"Модулей в индексе: {len(points)}; записать текст: {stats['ok']}, уже есть: {stats['already']}, "
          f"нет в архиве: {stats['missing']}, отличается: {stats['changed']}")
    for line in problems[:20]:
        print("  ⚠", line)
    if stats["changed"]:
        print("  Архив не тот, из которого загружен индекс (или индекс обновлялся позже): для этих модулей "
              "текст не записан. Нужна загрузка loader-ом.")

    enum_ops = backfill_enum_values(client, z, prefix)

    build_info = {}
    if prefix + "build_info.json" in names:
        build_info = json.loads(read_text(prefix + "build_info.json"))
    if args.configuration_xml:
        build_info = {**read_configuration_xml(Path(args.configuration_xml)), **build_info}

    if args.dry_run:
        print("dry-run: ничего не записано")
        return 0

    for i in range(0, len(ops), 50):
        client.batch_update_points(COLLECTION_MODULES, update_operations=ops[i:i + 50], wait=True)
    print(f"Текст модулей записан: {len(ops)}")

    for i in range(0, len(enum_ops), 50):
        client.batch_update_points(COLLECTION_OBJECTS, update_operations=enum_ops[i:i + 50], wait=True)
    print(f"Значения перечислений записаны: {len(enum_ops)}")

    ensure_payload_indexes(client)

    meta = write_index_meta(client, {
        "config_name": build_info.get("config_name"),
        "config_version": build_info.get("config_version"),
        "parsed_at": build_info.get("parsed_at"),
        "archive_md5": hashlib.md5(archive.read_bytes()).hexdigest(),
        "modules_code_md5": build_info.get("modules_code_md5") or modules_code_md5(codes.items()),
        "code_backfilled_at": now_utc(),
    })
    print("1c_meta:", json.dumps(meta, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
