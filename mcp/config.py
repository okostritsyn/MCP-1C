# Конфигурация для MCP сервера 1С RAG

import os
from dotenv import load_dotenv

load_dotenv()

# ========================================
# Qdrant settings
# ========================================
QDRANT_HOST = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", "6333"))
# Сколько секунд при старте ждать готовности Qdrant (/readyz), прежде чем определять SQL_ENABLED/HELP_ENABLED.
# После перезапуска Docker Qdrant открывает HTTP только после загрузки всех коллекций.
QDRANT_WAIT_TIMEOUT = int(os.getenv("QDRANT_WAIT_TIMEOUT", "300"))

# Имена коллекций
COLLECTION_OBJECTS = os.getenv("COLLECTION_OBJECTS", "1c_objects_meta")
COLLECTION_MODULES = os.getenv("COLLECTION_MODULES", "1c_modules_full")
COLLECTION_CHUNKS = os.getenv("COLLECTION_CHUNKS", "1c_code_chunks")
COLLECTION_PROCEDURES = os.getenv("COLLECTION_PROCEDURES", "1c_procedures")

# Старая переменная (deprecated, оставлена для обратной совместимости)
COLLECTION_NAME = os.getenv("COLLECTION_NAME", COLLECTION_OBJECTS)

# ========================================
# Embedding service settings
# ========================================
EMBEDDING_SERVICE_URL = os.getenv(
    "EMBEDDING_SERVICE_URL", "http://localhost:5000"
)

# ========================================
# Server settings
# ========================================
SERVER_NAME = os.getenv("SERVER_NAME", "MCP 1C RAG Server")
SERVER_HOST = os.getenv("SERVER_HOST", "0.0.0.0")
SERVER_PORT = int(os.getenv("SERVER_PORT", "9000"))

# ========================================
# RAG settings
# ========================================
DEFAULT_SEARCH_LIMIT = int(os.getenv("DEFAULT_SEARCH_LIMIT", "5"))
MAX_SEARCH_LIMIT = int(os.getenv("MAX_SEARCH_LIMIT", "20"))
MIN_SEARCH_LIMIT = int(os.getenv("MIN_SEARCH_LIMIT", "1"))

# ========================================
# Request timeout settings
# ========================================
EMBEDDING_REQUEST_TIMEOUT = int(os.getenv("EMBEDDING_REQUEST_TIMEOUT", "30"))
HEALTH_CHECK_TIMEOUT = int(os.getenv("HEALTH_CHECK_TIMEOUT", "5"))
SSE_PING_INTERVAL = float(os.getenv("SSE_PING_INTERVAL", "30.0"))

# ========================================
# Vector search settings
# ========================================
# Имена векторов в коллекции COLLECTION_OBJECTS
VECTOR_OBJECT_NAME = "object_name"
VECTOR_FRIENDLY_NAME = "friendly_name"
VECTOR_DESCRIPTION = "description"

# Имя вектора в коллекциях COLLECTION_MODULES и COLLECTION_CHUNKS
VECTOR_CODE = "code"

# Множитель для prefetch лимита в мультивекторном поиске
PREFETCH_LIMIT_MULTIPLIER = int(os.getenv("PREFETCH_LIMIT_MULTIPLIER", "3"))

# ========================================
# Code chunking settings
# ========================================
# Размер чанка кода (строк)
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))

# Минимальное количество строк для разбиения на чанки
MIN_LINES_FOR_CHUNKING = int(os.getenv("MIN_LINES_FOR_CHUNKING", "800"))

# ========================================
# Module types (типы модулей 1С)
# ========================================
MODULE_TYPES = [
    "ObjectModule",           # Модуль объекта
    "ManagerModule",          # Модуль менеджера
    "RecordSetModule",        # Модуль набора записей
    "ValueManagerModule",     # Модуль менеджера значения
    "FormModule",             # Модуль формы
    "CommandModule",          # Модуль команды
    "CommonModule",           # Общий модуль
    "SessionModule",          # Модуль сеанса
    "ExternalConnectionModule", # Модуль внешнего соединения
    "ManagedApplicationModule", # Модуль управляемого приложения
    "OrdinaryApplicationModule" # Модуль обычного приложения
]

# ========================================
# Object types (типы объектов 1С)
# ========================================
OBJECT_TYPES = [
    "Справочник",
    "Документ",
    "РегистрСведений",
    "РегистрНакопления",
    "РегистрБухгалтерии",
    "Константа",
    "Перечисление",
    "ПланВидовХарактеристик",
    "ПланСчетов",
    "ПланВидовРасчета",
    "ПланОбмена",
    "БизнесПроцесс",
    "Задача",
    "Отчет",
    "Обработка",
    "ОбщийМодуль",
    "ОбщаяФорма",
    "ОбщаяКоманда",
    "ГруппаКоманд",
    "ПараметрСеанса",
    "Роль",
    "ОбщийРеквизит",
    "ОбщаяКартинка",
    "Подписка",
    "ПланировщикРегламентныхЗаданий",
    "ФункциональнаяОпция",
    "ПараметрФункциональныхОпций",
    "ОпределяемыйТип",
    "ХранилищеНастроек",
    "WebСервис",
    "HTTPСервис",
    "WSСсылка",
    "Интерфейс",
    "СтильЭлемента",
    "Язык"
]

# ========================================
# Logging settings
# ========================================
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# ========================================
# Feature flags
# ========================================
# Включить детальное логирование поиска
ENABLE_SEARCH_LOGGING = os.getenv("ENABLE_SEARCH_LOGGING", "false").lower() == "true"

# Включить кэширование результатов поиска
ENABLE_SEARCH_CACHE = os.getenv("ENABLE_SEARCH_CACHE", "false").lower() == "true"

# Максимальный размер полного кода модуля для возврата (символов).
# Больше ~60 тыс. символов клиент (Claude Code) не принимает: «exceeds maximum allowed tokens».
MAX_FULL_CODE_SIZE = int(os.getenv("MAX_FULL_CODE_SIZE", "40000"))

# Максимальный размер ответа любого инструмента (символов); длиннее - обрезается с подсказкой
MAX_RESPONSE_CHARS = int(os.getenv("MAX_RESPONSE_CHARS", "40000"))

# Сколько секунд держать в памяти кеш имён процедур/объектов для точного поиска
# (кеш также сбрасывается, если изменилось количество точек в коллекции)
NAME_INDEX_TTL = int(os.getenv("NAME_INDEX_TTL", "600"))

# Сколько секунд держать в памяти тексты кода для search_code_text (~30 МБ на конфигурацию;
# кеш сбрасывается и при изменении количества модулей/процедур)
CODE_CACHE_TTL = int(os.getenv("CODE_CACHE_TTL", "3600"))

# Служебная коллекция: версия конфигурации, дата разбора и загрузки индекса (заполняет loader)
COLLECTION_META = os.getenv("COLLECTION_META", "1c_meta")

# ========================================
# Синтакс-помощник 1С
# ========================================
COLLECTION_SYNTAX = os.getenv("COLLECTION_SYNTAX", "1c_syntax_help")

# ========================================
# BSL Language Server (проверка синтаксиса)
# ========================================
# Версия BSL Language Server для скачивания
BSL_LANGUAGE_SERVER_VERSION = os.getenv("BSL_LANGUAGE_SERVER_VERSION", "0.29.0")

# Путь к JAR файлу BSL Language Server
BSL_LANGUAGE_SERVER_PATH = os.getenv(
    "BSL_LANGUAGE_SERVER_PATH",
    "/opt/bsl/bsl-language-server.jar"
)

# Файл настроек BSL Language Server (язык сообщений, параметры диагностик)
BSL_CONFIGURATION_PATH = os.getenv(
    "BSL_CONFIGURATION_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".bsl-language-server.json")
)

# Таймаут выполнения команд BSL Language Server (в секундах)
BSL_COMMAND_TIMEOUT = int(os.getenv("BSL_COMMAND_TIMEOUT", "120"))  # 2 минуты

# ========================================
# Workspaces mount paths (для конвертации путей в Docker)
# ========================================
# Пути монтирования проектов 1С (из docker-compose.yml)
# Формат: "host_path1:container_path1,host_path2:container_path2"
# Пример: "./projects:/workspaces,d:/Projects:/workspaces"
# Если не задано, будет использоваться автоматическое определение
WORKSPACES_MOUNT_PATHS = os.getenv("WORKSPACES_MOUNT_PATHS", "")

# ========================================
# Віддача файлів вивантаження (/config/...)
# ========================================
# Папка, змонтована з CONFIG_ROOT (docker-compose.yml): у ній папка(и) вивантаження з Configuration.xml
CONFIG_FILES_ROOT = os.getenv("CONFIG_FILES_ROOT", "/workspaces")
# Ім'я папки конфігурації всередині CONFIG_FILES_ROOT; порожньо - перша папка з Configuration.xml
CONFIG_NAME = os.getenv("CONFIG_NAME", "")
# Токен для /config/... (заголовок X-Files-Token або Authorization: Bearer). Порожньо - без перевірки
FILES_TOKEN = os.getenv("FILES_TOKEN", "")
# Куди кешувати архів усієї конфігурації (перебудовується, коли змінюється відбиток файлів)
CONFIG_ZIP_CACHE_DIR = os.getenv("CONFIG_ZIP_CACHE_DIR", "/tmp/config-zip")
# Скільки секунд тримати список файлів, перш ніж знову обійти папку
CONFIG_MANIFEST_TTL = int(os.getenv("CONFIG_MANIFEST_TTL", "30"))

# ========================================
# Вызовы SQL (find_sql_usage)
# ========================================
# Процедуры 1С, которые вызывают хранимую процедуру SQL по имени из первого параметра-строки
# (Обёртка("Имя", ...)), через запятую. Пусто - только exec [dbo].[X] и dbo.X(...).
# То же значение задаётся парсеру, чтобы такие вызовы попали в sql_calls (сводка find_sql_usage()).
SQL_PROC_WRAPPERS = [w.strip() for w in os.getenv("SQL_PROC_WRAPPERS", "").replace(";", ",").split(",") if w.strip()]
# Имя таблицы/представления объекта 1С в SQL ({type} - вид по-русски, {name} - имя объекта), которое ищет
# find_object_references в тексте кода: Документ_Счет, РегистрСведений_Товары. Пусто - не искать.
SQL_TABLE_NAME_PATTERN = os.getenv("SQL_TABLE_NAME_PATTERN", "{type}_{name}")

# SQL-объекты базы (процедуры, представления, функции, триггеры, таблицы) - коллекцию заполняет INIT/sql_loader
# из скриптов, выгруженных вручную. SQL_INDEX: auto - включено, если коллекция есть и не пуста; on; off.
COLLECTION_SQL = os.getenv("COLLECTION_SQL", "1c_sql_objects")
SQL_INDEX = os.getenv("SQL_INDEX", "auto").lower()

# Структура хранения базы 1С (ПолучитьСтруктуруХраненияБазыДанных) - алиас коллекции без векторов от
# INIT/sql_loader (load_storage.py): объект 1С <-> таблица, реквизит <-> колонка. Не зависит от снимка SQL.
# STORAGE_INDEX: auto - включено, если коллекция есть и не пуста (при старте MCP); on; off.
COLLECTION_STORAGE = os.getenv("COLLECTION_STORAGE", "1c_db_storage")
STORAGE_INDEX = os.getenv("STORAGE_INDEX", "auto").lower()

# Встроенная справка конфигурации (этап 5Б): коллекция от loader (help.json парсера).
# HELP_INDEX: auto - включено, если коллекция есть и не пуста (при старте MCP); on; off.
COLLECTION_HELP = os.getenv("COLLECTION_HELP", "1c_help")
HELP_INDEX = os.getenv("HELP_INDEX", "auto").lower()
HELP_MAX_CHARS = int(os.getenv("HELP_MAX_CHARS", "12000"))  # get_object_help: дальше - по разделам

# ========================================
# Стандарты разработки (инструмент get_dev_standards)
# ========================================
# Правила проекта (лежат в папке standards/, в выдаче идут первыми)
DEV_RULES_PATH = os.getenv("DEV_RULES_PATH", "/standards/1C_DEVELOPMENT_RULES.md")
# Папка с собственными стандартами команды (*.md)
STANDARDS_DIR = os.getenv("STANDARDS_DIR", "/standards")

# ========================================
# Спецификации XML-формата выгрузки 1С (инструмент get_format_spec, папка specs/)
# ========================================
SPECS_DIR = os.getenv("SPECS_DIR", "/specs")
