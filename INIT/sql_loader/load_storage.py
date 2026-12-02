#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Загрузка структуры хранения базы 1С (storage.json) в Qdrant - то же, что вкладка «Структура хранения» в UI.

    python load_storage.py in_sql/WMS/storage.json            проверить и загрузить
    python load_storage.py in_sql/WMS/storage.json --check    только проверить (ничего не записывается)

Отчёт - out_sql/<Набор>/storage_report.txt (набор - имя папки файла). Коллекция пишется заново и
подключается алиасом COLLECTION_STORAGE (1c_db_storage) одним запросом; эмбеддинги не нужны.
"""
import argparse
import hashlib
import sys
from pathlib import Path

from qdrant_client import QdrantClient

import config
from parsers.storage import StorageFormatError, normalize, read_bytes
from parsers.storage_indexer import analyze, changes_count, format_report, warnings_of, write


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", help="storage.json, выгруженный из 1С")
    ap.add_argument("--check", action="store_true", help="только проверки и изменения, без записи")
    args = ap.parse_args()

    path = Path(args.file)
    data = path.read_bytes()
    try:
        storage, parse_warnings = normalize(read_bytes(data))
    except StorageFormatError as e:
        print(f"❌ {path}: {e} - коллекция не изменена")
        return 1

    client = QdrantClient(host=config.QDRANT_HOST, port=config.QDRANT_PORT, timeout=300)
    report = analyze(storage, client, config.COLLECTION_STORAGE, config.COLLECTION_OBJECTS,
                     config.COLLECTION_META, config.COLLECTION_SQL, config.STORAGE_MATCH_MIN)
    text = format_report(report, parse_warnings)
    out_dir = Path(config.OUT_SQL_DIR) / path.resolve().parent.name
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "storage_report.txt").write_text(text, encoding="utf-8")
    print(text)
    for w in warnings_of(report):
        print(f"⚠️ {w}")
    print(f"Отчёт: {out_dir / 'storage_report.txt'}")
    if args.check:
        print(f"--check: ничего не записано (изменений: {changes_count(report['changes'])})")
        return 0

    name = write(storage, report, client, config.COLLECTION_STORAGE, config.STORAGE_KEEP_PREVIOUS,
                 file_md5=hashlib.md5(data).hexdigest(),
                 progress=lambda done, total: print(f"  {done}/{total}", flush=True))
    print(f"✅ {config.COLLECTION_STORAGE} -> {name}: таблиц {report['source']['tables']}, "
          f"полей {report['source']['fields']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
