# -*- coding: utf-8 -*-
"""Основа інтеграційних тестів етапу 3: інструменти MCP на синтетичній конфігурації TestConf.

Індекс фікстури - окремі колекції test_* у тому ж Qdrant, що й справжній індекс; збирає їх справжній
конвеєр INIT (parser -> loader -> sql_loader):

    python mcp/tests/fixtures/build_fixture.py            (на хості; повторно - пропуск, якщо фікстури не змінилися)

Запуск тестів (з D:\\1C\\Projects\\MCP-1C, Git Bash; ./mcp монтується в /app, тож вивантаження фікстури -
/app/tests/fixtures/conf/TestConf):

    MSYS_NO_PATHCONV=1 docker compose run --rm --no-deps -T -v "$(pwd -W)/mcp:/app" mcp-server python -m unittest discover -s tests/integration -v

Модуль ДО імпорту mcp_server/config перемикає всі COLLECTION_* на test_* (крім COLLECTION_SYNTAX - синтакс-помічник
платформи спільний, даних WMS у ньому немає), вмикає SQL/структуру зберігання/довідку (on) і направляє
/config/... та get_object_xml/get_template_structure на вивантаження фікстури. Без тестових колекцій тести
пропускаються з підказкою запустити build_fixture.py.

Тут немає __init__.py, тому `python -m unittest discover -s tests` (модульні тести) ці тести не підхоплює.

    from integration_base import call, FIXTURE_CONF
    call("get_object_metadata", object_type="Справочник", object_name="Номенклатура") -> str
"""
import asyncio
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

MCP_DIR = Path(__file__).resolve().parents[2]          # /app у контейнері, mcp/ на хості
FIXTURES = MCP_DIR / "tests" / "fixtures"
FIXTURE_CONF_ROOT = FIXTURES / "conf"
FIXTURE_CONF_NAME = "TestConf"
FIXTURE_CONF = FIXTURE_CONF_ROOT / FIXTURE_CONF_NAME

# Колекції тестового індексу (ті самі імена пише build_fixture.py)
TEST_COLLECTIONS = {
    "COLLECTION_OBJECTS": "test_1c_objects_meta",
    "COLLECTION_MODULES": "test_1c_modules_full",
    "COLLECTION_CHUNKS": "test_1c_code_chunks",
    "COLLECTION_PROCEDURES": "test_1c_procedures",
    "COLLECTION_META": "test_1c_meta",
    "COLLECTION_HELP": "test_1c_help",
    "COLLECTION_SQL": "test_1c_sql_objects",
    "COLLECTION_STORAGE": "test_1c_db_storage",
}

# ------------------------------------------------------------------------- середовище ДО імпорту сервера
os.environ.update(TEST_COLLECTIONS)
os.environ["COLLECTION_NAME"] = TEST_COLLECTIONS["COLLECTION_OBJECTS"]  # застаріла назва, = COLLECTION_OBJECTS
os.environ.update({
    "SQL_INDEX": "on",
    "STORAGE_INDEX": "on",
    "HELP_INDEX": "on",
    "CONFIG_FILES_ROOT": str(FIXTURE_CONF_ROOT),
    "CONFIG_NAME": FIXTURE_CONF_NAME,
    "CONFIG_ZIP_CACHE_DIR": os.path.join(tempfile.gettempdir(), "config-zip-test"),
    "SQL_PROC_WRAPPERS": "ВыполнитьПроцедуруSQL",   # як у build_fixture.py (парсер) - інакше sql_calls розійдуться
    "SQL_TABLE_NAME_PATTERN": "{type}_{name}",
    "QDRANT_WAIT_TIMEOUT": os.environ.get("QDRANT_WAIT_TIMEOUT", "15"),
})
assert all(os.environ[k].startswith("test_") for k in TEST_COLLECTIONS), "колекції тестів мають бути test_*"

QDRANT_URL = f"http://{os.environ.get('QDRANT_HOST', 'localhost')}:{os.environ.get('QDRANT_PORT', '6333')}"


def _points(name: str):
    try:
        with urllib.request.urlopen(f"{QDRANT_URL}/collections/{name}", timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))["result"].get("points_count")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def _check_fixture() -> str:
    """Порожньо - індекс фікстури є; інакше причина пропуску."""
    try:
        missing = [n for n in TEST_COLLECTIONS.values() if not _points(n)]
    except Exception as e:
        return f"Qdrant недоступний ({QDRANT_URL}): {e}"
    if missing:
        return (f"немає тестових колекцій {missing} - запустіть на хості "
                f"python mcp/tests/fixtures/build_fixture.py")
    if not (FIXTURE_CONF / "Configuration.xml").exists():
        return f"немає вивантаження фікстури {FIXTURE_CONF}"
    return ""


SKIP_REASON = _check_fixture()
if SKIP_REASON:
    # SkipTest під час імпорту модуля тестів - unittest показує модуль пропущеним, а не помилкою
    raise unittest.SkipTest(SKIP_REASON)

sys.path.insert(0, str(MCP_DIR))
sys.modules.pop("config", None)  # якщо раніше підставили заглушку config - серверу потрібен справжній
import logging  # noqa: E402
logging.getLogger("httpx").setLevel(logging.WARNING)
import config  # noqa: E402
assert config.COLLECTION_OBJECTS == TEST_COLLECTIONS["COLLECTION_OBJECTS"], "config імпортовано до integration_base"
import mcp_server as srv  # noqa: E402
from fastmcp import Client  # noqa: E402

assert srv.SQL_ENABLED and srv.STORAGE_ENABLED and srv.HELP_ENABLED, "SQL/структура/довідка мають бути ввімкнені"


def call(tool: str, **args) -> str:
    """Виклик інструмента через MCP-клієнт у тому ж процесі (з перевіркою аргументів за схемою).
    Помилка інструмента не кидається: текст починається з "[isError] "."""
    async def run():
        async with Client(srv.mcp) as client:
            return await client.call_tool(tool, args, raise_on_error=False)
    result = asyncio.run(run())
    text = "\n".join(c.text for c in result.content if getattr(c, "text", None))
    return f"[isError] {text}" if result.is_error else text


async def _list_tools():
    async with Client(srv.mcp) as client:
        return await client.list_tools()


def tool_names() -> list:
    """Імена всіх зареєстрованих інструментів."""
    return sorted(t.name for t in asyncio.run(_list_tools()))
