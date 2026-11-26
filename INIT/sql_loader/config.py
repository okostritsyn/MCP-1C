# -*- coding: utf-8 -*-
"""Настройки sql_loader (переменные окружения). К SQL Server loader не подключается."""
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

QDRANT_HOST = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", "6333"))
EMBEDDING_SERVICE_URL = os.getenv("EMBEDDING_SERVICE_URL", "http://localhost:5000")
COLLECTION_SQL = os.getenv("COLLECTION_SQL", "1c_sql_objects")
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "50"))
# Папки наборов: in_sql/<Набор> - скрипты, выгруженные вручную, out_sql/<Набор>/sql_structure.json - результат
IN_SQL_DIR = os.getenv("IN_SQL_DIR", "in_sql")
OUT_SQL_DIR = os.getenv("OUT_SQL_DIR", "out_sql")
