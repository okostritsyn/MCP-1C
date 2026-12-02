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
# Структура хранения базы 1С (storage.json): алиас коллекции без векторов, порог совпадения со снимком SQL,
# сколько предыдущих версий коллекции хранить. Для проверок (только чтение) - индекс конфигурации.
COLLECTION_STORAGE = os.getenv("COLLECTION_STORAGE", "1c_db_storage")
STORAGE_MATCH_MIN = float(os.getenv("STORAGE_MATCH_MIN", "0.9"))
STORAGE_KEEP_PREVIOUS = int(os.getenv("STORAGE_KEEP_PREVIOUS", "1"))
STORAGE_FILE = "storage.json"
STORAGE_PROCESSOR = "ПолучениеСтруктуриБДВФайл.epf"  # обработка 1С, формирующая storage.json (в этой папке)
COLLECTION_OBJECTS = os.getenv("COLLECTION_OBJECTS", "1c_objects_meta")
COLLECTION_META = os.getenv("COLLECTION_META", "1c_meta")
# Папки наборов: in_sql/<Набор> - скрипты, выгруженные вручную, out_sql/<Набор>/sql_structure.json - результат
IN_SQL_DIR = os.getenv("IN_SQL_DIR", "in_sql")
OUT_SQL_DIR = os.getenv("OUT_SQL_DIR", "out_sql")
