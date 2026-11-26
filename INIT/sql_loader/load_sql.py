#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Загрузка sql_structure.json в Qdrant из командной строки (то же, что кнопка в sql_loader.py).

    python load_sql.py out_sql/WMS/sql_structure.json

Коллекция COLLECTION_SQL (1c_sql_objects) пересоздаётся полностью - после проверки файла и сервисов.
"""
import json
import sys
from pathlib import Path

import config
from parsers.sql_indexer import load_structure


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    structure = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    stats = load_structure(structure, config.QDRANT_HOST, config.QDRANT_PORT, config.EMBEDDING_SERVICE_URL,
                           config.COLLECTION_SQL, config.EMBEDDING_BATCH_SIZE,
                           progress=lambda done, total: print(f"  {done}/{total}", flush=True))
    print(f"✅ {config.COLLECTION_SQL}: {stats['objects']} объектов, база {stats['database']}, "
          f"снимок {stats['snapshot_date']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
