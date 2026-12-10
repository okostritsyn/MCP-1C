from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers
from starlette.requests import Request
from starlette.responses import JSONResponse, FileResponse, Response
from starlette.concurrency import run_in_threadpool
import hmac
import json
import requests
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, Prefetch, FusionQuery, Fusion, FieldCondition, MatchValue, MatchAny, HasIdCondition
from typing import Dict, Any, List, Literal, Optional, Tuple
import xml.etree.ElementTree as ET
from pydantic import BaseModel, Field
from datetime import datetime, timezone
import functools
import inspect
import logging
import math
import re
import threading
import time

from config import (
    QDRANT_HOST, QDRANT_PORT, EMBEDDING_SERVICE_URL,
    SERVER_HOST, SERVER_PORT, DEFAULT_SEARCH_LIMIT, MAX_SEARCH_LIMIT,
    MIN_SEARCH_LIMIT, SERVER_NAME,
    EMBEDDING_REQUEST_TIMEOUT, HEALTH_CHECK_TIMEOUT,
    COLLECTION_PROCEDURES, MAX_FULL_CODE_SIZE, MAX_RESPONSE_CHARS, NAME_INDEX_TTL, CODE_CACHE_TTL, COLLECTION_META,
    COLLECTION_SYNTAX, COLLECTION_OBJECTS, COLLECTION_MODULES, COLLECTION_CHUNKS, FILES_TOKEN,
    SQL_PROC_WRAPPERS, COLLECTION_SQL, HELP_MAX_CHARS, QDRANT_WAIT_TIMEOUT, SQL_TABLE_NAME_PATTERN,
    COLLECTION_STORAGE
)

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

mcp = FastMCP(name=SERVER_NAME)

def wait_for_qdrant(timeout: int = QDRANT_WAIT_TIMEOUT) -> bool:
    """Дождаться готовности Qdrant (/readyz = 200). После перезапуска Docker контейнеры стартуют одновременно
    (depends_on не действует), а Qdrant открывает HTTP только после загрузки коллекций. Без ожидания
    SQL_ENABLED/HELP_ENABLED при старте становятся False, и SQL-инструменты и справка пропадают до перезапуска MCP."""
    url = f"http://{QDRANT_HOST}:{QDRANT_PORT}/readyz"
    deadline = time.monotonic() + max(timeout, 0)
    attempt = 0
    while True:
        attempt += 1
        try:
            if requests.get(url, timeout=5).status_code == 200:
                if attempt > 1:
                    logger.info("Qdrant готов (попытка %d)", attempt)
                return True
        except requests.RequestException:
            pass
        if time.monotonic() >= deadline:
            logger.error("Qdrant не готов за %d с (%s) - SQL и справка будут определены как недоступные", timeout, url)
            return False
        if attempt == 1:
            logger.info("Ожидание готовности Qdrant (%s, до %d с)...", url, timeout)
        time.sleep(2)


# Подключение к Qdrant
wait_for_qdrant()
qdrant_client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)


# ========================================
# Ограничение размера ответа инструментов
# ========================================
def cap_response(text: str, limit: int = MAX_RESPONSE_CHARS) -> str:
    """Обрезать ответ инструмента до limit символов с явной подсказкой, как сузить запрос."""
    if not isinstance(text, str) or len(text) <= limit:
        return text
    cut = text.rfind("\n", 0, limit)
    if cut < limit // 2:
        cut = limit
    return (text[:cut]
            + f"\n\n⚠️ обрезано: показано {cut} из {len(text)} символов. Сузьте запрос: "
              "фильтры object_type/object_name, меньший limit; для модулей - get_module_outline, "
              "затем get_module_full_code(procedures=[...]) или from_line/to_line.")


def tool(fn):
    """Регистрация MCP-инструмента с ограничением размера ответа (MAX_RESPONSE_CHARS) и нормализацией фильтров
    вида объекта и модуля (_normalize_filters)."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        args, kwargs, error = _normalize_filters(fn, args, kwargs)
        return error if error else cap_response(fn(*args, **kwargs))
    return mcp.tool(wrapper)


_TYPE_FILTER_PARAMS = ("object_type",)
_MODULE_FILTER_PARAMS = ("module_type", "module_name")


def _index_modules() -> List[Dict[str, Any]]:
    """Модули индекса (вид, объект, имя) для проверки фильтра; индекс недоступен - пусто (без проверки)."""
    try:
        return _name_index(COLLECTION_MODULES, ["object_type", "object_name", "module_name"])
    except Exception:
        return []


def _module_filter(module: str, object_type: str | None, object_name: str | None) -> tuple:
    """(имя модуля в написании индекса, ошибка или None). Сравнение без учета регистра (как в search_code_text).
    Задан объект (имя - без учета регистра) - модуль ищется среди его модулей, ошибка - с их перечнем; объекта нет
    в индексе модулей или он не задан - модуль ищется у всех объектов."""
    modules = [m for m in _index_modules() if m.get("module_name")]
    key = names.module_key(module)
    if object_type and object_name:
        own = {m["module_name"] for m in modules if m.get("object_type") == object_type
               and (m.get("object_name") or "").casefold() == object_name.casefold()}
        if own:
            found = next((m for m in own if names.module_key(m) == key), None)
            if found:
                return found, None
            shown = next(m.get("object_name") for m in modules if m["module_name"] in own
                         and m.get("object_type") == object_type
                         and (m.get("object_name") or "").casefold() == object_name.casefold())
            return module, (f"❌ Модуль '{module}' не найден в {object_type}.{shown}. "
                            f"Доступные модули: {', '.join(sorted(own))}")
    known = {m["module_name"] for m in modules}
    found = next((m for m in known if names.module_key(m) == key), None)
    return (found, None) if found else (module, names.module_name_error(module, known))


def _normalize_filters(fn, args: tuple, kwargs: dict) -> tuple:
    """Аудит API 09.12, п.1: синонимы вида объекта («Справочники», «Catalog», «Отчёт») и модуля («ManagerModule»)
    -> имена из индекса; неизвестное значение -> текст ошибки с допустимыми вместо пустой выдачи «не найден»,
    неотличимой от «объекта нет». Возвращает (args, kwargs, ошибка или None)."""
    try:
        bound = inspect.signature(fn).bind_partial(*args, **kwargs)
    except TypeError:
        return args, kwargs, None   # ошибку параметров покажет сам вызов
    values = bound.arguments
    for param in _TYPE_FILTER_PARAMS:
        value = values.get(param)
        if isinstance(value, str) and value.strip():
            canon = names.normalize_object_type(value)
            if canon is None:
                return args, kwargs, names.object_type_error(value)
            values[param] = canon
    for param in _MODULE_FILTER_PARAMS:
        value = values.get(param)
        if isinstance(value, str) and value.strip():
            module = names.normalize_module_name(value)
            if values.get("scope") != "sql":   # к SQL module_name не применяется - скажет сам инструмент
                module, error = _module_filter(module, values.get("object_type"), values.get("object_name"))
                if error:
                    return args, kwargs, error
            values[param] = module
    return bound.args, bound.kwargs, None


# ========================================
# Кеш имён для точного (не векторного) поиска
# ========================================
_name_index_cache: Dict[str, Dict[str, Any]] = {}


def _scroll_all(collection: str, fields: List[str] | bool, scroll_filter: Filter | None = None,
                page: int = 1000) -> List[Any]:
    """Все точки коллекции (fields - список полей payload или True для всего payload)."""
    points, offset = [], None
    while True:
        batch, offset = qdrant_client.scroll(
            collection_name=collection, scroll_filter=scroll_filter, limit=page,
            offset=offset, with_payload=fields, with_vectors=False)
        points.extend(batch)
        if offset is None:
            return points


_loaded_at_cache: Dict[str, Any] = {}


def _index_loaded_at() -> str | None:
    """1c_meta.loaded_at - время окончания последней загрузки (пишет загрузчик в конце); проверка раз в 5 с."""
    if time.time() - _loaded_at_cache.get("time", 0) > 5:
        try:
            points = qdrant_client.retrieve(COLLECTION_META, ids=[1], with_payload=["loaded_at"])
            value = (points[0].payload or {}).get("loaded_at") if points else None
        except Exception:
            value = None
        _loaded_at_cache.update({"time": time.time(), "value": value})
    return _loaded_at_cache.get("value")


def _cache_fresh(cached: Dict[str, Any] | None, loaded_at: str | None, count: Any, ttl: int) -> bool:
    """Г4: кеш по коллекциям индекса годен, пока не сменилась 1c_meta.loaded_at (новая загрузка закончилась,
    в том числе инкрементальная с тем же числом точек) и не истёк ttl. Число точек при этом не важно: во время
    загрузки оно растёт с каждым батчем - отдаётся кеш прошлой загрузки, а не перечитывается коллекция на
    каждый запрос. Без loaded_at (старый загрузчик) - как раньше: число точек + ttl."""
    if not cached or time.time() - cached["time"] >= ttl:
        return False
    if loaded_at is None:
        return cached["count"] == count
    return cached.get("loaded_at") == loaded_at


def _name_index(collection: str, fields: List[str]) -> List[Dict[str, Any]]:
    """Payload-поля всех точек коллекции; кешируется до новой загрузки (1c_meta.loaded_at) или на
    NAME_INDEX_TTL секунд."""
    try:
        count = qdrant_client.get_collection(collection).points_count
    except Exception:
        count = None
    loaded_at = _index_loaded_at()
    key = f"{collection}|{','.join(sorted(fields))}"
    cached = _name_index_cache.get(key)
    if _cache_fresh(cached, loaded_at, count, NAME_INDEX_TTL):
        return cached["items"]
    items = []
    for point in _scroll_all(collection, fields):
        payload = dict(point.payload or {})
        payload["_id"] = point.id
        items.append(payload)
    _name_index_cache[key] = {"count": count, "loaded_at": loaded_at, "time": time.time(), "items": items}
    return items


def find_procedures_by_name(name: str, object_type: str | None = None, object_name: str | None = None,
                            module_name: str | None = None, is_export_only: bool = False,
                            partial: bool = False) -> List[Dict[str, Any]]:
    """Процедуры с точным (без учёта регистра) именем; partial=True - имя содержит подстроку.
    Возвращает элементы кеша: object_type, object_name, module_name, procedure_name, _id."""
    needle = (name or "").strip().lower()
    if not needle:
        return []
    found = []
    for p in _name_index(COLLECTION_PROCEDURES,
                         ["object_type", "object_name", "module_name", "procedure_name", "is_export"]):
        pname = (p.get("procedure_name") or "").lower()
        if not (pname == needle or (partial and needle in pname)):
            continue
        if object_type and p.get("object_type") != object_type:
            continue
        if object_name and p.get("object_name") != object_name:
            continue
        if module_name and p.get("module_name") != module_name:
            continue
        if is_export_only and not p.get("is_export"):
            continue
        found.append(p)
    # точные совпадения раньше частичных, короткие имена раньше длинных
    found.sort(key=lambda p: ((p.get("procedure_name") or "").lower() != needle,
                              len(p.get("procedure_name") or "")))
    return found


# ---------------------------------------------------------------- 7Е-2: поиск процедур по словам в названии
# Семантика не находит процедуру, если её код не похож на описание (СлужебныйВносВыносДенег на «служебный внос или
# вынос наличных»), а название - похоже. Основы слов запроса сравниваются со словами имени процедуры (CamelCase) и
# её комментария; редкие основы весят больше (IDF), результат сливается с семантикой (Reciprocal Rank Fusion).
_NAME_WORD_RE = re.compile(r"[А-ЯЁA-Z]+(?=[А-ЯЁA-Z][а-яёa-z]|\b|_|\d)|[А-ЯЁA-Z]?[а-яёa-z]+|\d+")
_LEX_STOP_STEMS = {"проце", "функц", "котор", "чтобы", "также", "нужно", "найти", "должн", "какой", "какая",
                   "этого", "через", "когда", "сдела", "место", "реали"}
_lex_index_cache: Dict[str, Any] = {}
# Сборка ленивых кешей (корпус кода, лексика, граф вызовов): прогрев и запросы не собирают одно и то же дважды.
# Кеш собирается в новый словарь и подменяется одним присваиванием - читатель старого не видит его пустым.
_CACHE_BUILD_LOCK = threading.RLock()
LEX_RRF_K = 60


def _name_words(name: str) -> List[str]:
    """«СлужебныйВносВыносДенег» -> [служебный, внос, вынос, денег]; «Выполнить_Z_Отчет» -> [выполнить, z, отчет]."""
    return [w.lower() for w in _NAME_WORD_RE.findall(name or "")]


def _lex_index() -> Dict[str, Any]:
    """Слова имён и комментариев процедур; пересобирается вместе с индексом имён."""
    fields = ["object_type", "object_name", "module_name", "procedure_name", "is_export", "comments"]
    items = _name_index(COLLECTION_PROCEDURES, fields)
    cache = _lex_index_cache
    if cache.get("items") is items:
        return cache
    with _CACHE_BUILD_LOCK:
        items = _name_index(COLLECTION_PROCEDURES, fields)   # пока ждали, индекс имён мог обновиться
        return _lex_index_cache if _lex_index_cache.get("items") is items else _lex_index_build(items)


def _lex_index_build(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    global _lex_index_cache
    entries = []
    for p in items:
        comment = (p.get("comments") or "").split("\n")[0].lower()
        # Слова вида и имени объекта: одноимённые процедуры разных объектов (ПриЗаписи у каждого документа)
        # различаются по объекту из запроса («при записи документа Волна»)
        entries.append((p, set(_name_words(p.get("procedure_name"))),
                        {w for w in re.split(r"[^\wА-Яа-яЁё]+", comment) if len(w) >= 3},
                        set(_name_words(p.get("object_name"))) | set(_name_words(p.get("object_type")))))
    _lex_index_cache = {"items": items, "entries": entries, "df": {}}
    return _lex_index_cache


def _stem_df(index: Dict[str, Any], stem: str) -> int:
    df = index["df"].get(stem)
    if df is None:
        df = sum(1 for _, words, _, _ in index["entries"] if any(w.startswith(stem) for w in words))
        index["df"][stem] = df
    return df


def lexical_procedure_search(query: str, object_type: str | None = None, object_name: str | None = None,
                             is_export_only: bool = False, limit: int = 10) -> List[tuple]:
    """Процедуры, в имени (или первой строке комментария, имени объекта) которых есть основы слов запроса.

    [(элемент индекса имён, оценка, [совпавшие основы])] по убыванию оценки. Оценка - сумма IDF основ, совпавших
    со словами имени (совпавшие только в комментарии - вполовину). Отбор: две основы и больше или одна редкая
    (не больше 10 имён с ней), если в запросе одна-две основы."""
    words = [w for w in re.split(r"[^\wА-Яа-яЁё]+", (query or "").lower()) if w]
    stems = [st for st in _query_stems([w for w in words if len(w) >= 4]) if st not in _LEX_STOP_STEMS]
    if not stems:
        return []
    index = _lex_index()
    total = len(index["entries"]) or 1
    idf = {st: math.log((total + 1) / (_stem_df(index, st) + 1)) for st in stems}
    rare = {st for st in stems if _stem_df(index, st) <= 10}
    scored = []
    for p, name_words, comment_words, object_words in index["entries"]:
        if object_type and p.get("object_type") != object_type:
            continue
        if object_name and p.get("object_name") != object_name:  # как фильтр векторного поиска - точно
            continue
        if is_export_only and not p.get("is_export"):
            continue
        in_name =[st for st in stems if any(w.startswith(st) for w in name_words)]
        in_comment = [st for st in stems if st not in in_name and any(w.startswith(st) for w in comment_words)]
        in_object = [st for st in stems if st not in in_name and st not in in_comment
                     and any(w.startswith(st) for w in object_words)]
        matched = in_name + in_comment + in_object
        if not in_name:
            continue  # хотя бы одна основа - в имени самой процедуры
        if len(matched) < 2 and not (len(stems) <= 2 and set(in_name) & rare):
            continue
        score = (sum(idf[st] for st in in_name) + 0.5 * sum(idf[st] for st in in_comment)
                 + 0.3 * sum(idf[st] for st in in_object))  # объект - лишь различает одноимённые процедуры
        scored.append((p, score, in_name + in_comment + [f"объект: {st}" for st in in_object]))
    scored.sort(key=lambda x: (-x[1], len(x[0].get("procedure_name") or "")))
    return scored[:limit]


# Оформление и интерфейс без данных и кода: в search_1c_objects - только при явном object_type
SEARCH_EXCLUDED_TYPES = ("ОбщаяКартинка", "Интерфейс", "Стиль", "ЭлементСтиля", "Язык", "ЦветПалитры")


# Слова, которые не несут смысла при поиске объекта по словам запроса
_STOP_WORDS = {"от", "для", "по", "на", "из", "в", "во", "и", "с", "со", "к", "ко", "о", "об", "у", "при", "без",
               "до", "за", "под", "над", "или", "не", "что", "как", "все", "всех", "это", "the", "of", "for", "and",
               "to", "in", "by"}


def _stem(word: str) -> str:
    """Грубая основа слова: первые 5 букв (4 - для слова из 5 букв); короткие слова - целиком."""
    if len(word) >= 6:
        return word[:5]
    if len(word) == 5:
        return word[:4]
    return word


def _query_stems(words: List[str]) -> List[str]:
    stems = []
    for w in words:
        if w in _STOP_WORDS or len(w) < 3:
            continue
        s = _stem(w)
        if s not in stems:
            stems.append(s)
    return stems


def find_objects_by_name(query: str, object_type: str | None = None, exclude_types=()) -> List[tuple]:
    """Объекты, у которых имя или синоним совпадает с запросом (без учёта регистра).
    Возвращает [(ранг, payload-элемент кеша, пояснение)], ранг: 0 - имя целиком, 1 - синоним целиком,
    2 - имя/синоним начинается с запроса, 3 - содержит запрос, 4 - содержит все слова запроса,
    5 - содержит основы большинства слов запроса («возврат товара от клиента» -> «Возврат от клиента»)."""
    q = (query or "").strip().lower()
    if not q:
        return []
    words = [w for w in re.split(r"\W+", q) if w]
    q_compact = re.sub(r"\s+", "", q)
    stems = _query_stems(words)
    # основ меньше двух - ранг 5 не нужен (одно слово уже проверено рангами 2-4)
    need = max(2, -(-len(stems) * 2 // 3)) if len(stems) >= 2 else None
    hits = []
    for o in _name_index(COLLECTION_OBJECTS, ["object_type", "object_name", "friendly_name"]):
        if object_type and o.get("object_type") != object_type:
            continue
        if not object_type and o.get("object_type") in exclude_types:
            continue
        name = (o.get("object_name") or "").lower()
        syn = (o.get("friendly_name") or "").lower()
        info, score = "", 0.0
        if name == q or name == q_compact:
            rank = 0
        elif syn == q:
            rank = 1
        elif name.startswith(q_compact) or syn.startswith(q):
            rank = 2
        elif q_compact in name or q in syn:
            rank = 3
        elif words and all(w in name or w in syn for w in words):
            rank = 4
        elif need:
            text = f"{name} {syn}"
            matched = sum(1 for s in stems if s in text)
            if matched < need:
                continue
            rank, score = 5, matched / len(stems)
            info = f"{matched} из {len(stems)}"
        else:
            continue
        hits.append((rank, o, info, score))
    hits.sort(key=lambda h: (h[0], -h[3], len(h[1].get("object_name") or "")))
    return [(rank, o, info) for rank, o, info, _ in hits]


# Копия объекта: имя другого объекта того же вида + суффикс (Обработка1, X_old, X_Прод, X_1330, X_2025_01_07)
_COPY_TAIL_RE = re.compile(
    r"(?:_\d{4}(?:_\d{2}){1,2}|_?\d{1,4}|_?(?:дубль|копия|old|new|test|тест|прод|bak|backup|стар|старая|"
    r"v\d+|tmp|temp))$", re.IGNORECASE)
_copies_cache: Dict[str, Any] = {}


def _copies_index() -> Dict[tuple, str]:
    """(вид, имя копии) -> имя оригинала. Копии не скрываются: копия может быть рабочей версией."""
    items = _name_index(COLLECTION_OBJECTS, ["object_type", "object_name"])
    if _copies_cache.get("items") is items:
        return _copies_cache["copies"]
    names: Dict[tuple, str] = {}
    for o in items:
        names[(o.get("object_type"), (o.get("object_name") or "").lower())] = o.get("object_name") or ""
    copies = {}
    for (otype, lname), name in names.items():
        m = _COPY_TAIL_RE.search(name)
        if not m or m.start() == 0:
            continue
        base = names.get((otype, name[:m.start()].lower()))
        if base and base != name:
            copies[(otype, name)] = base
    _copies_cache.update({"items": items, "copies": copies})
    return copies


def _copy_of(object_type: str, object_name: str) -> str | None:
    return _copies_index().get((object_type, object_name))


def _copies_after_originals(items: List[Any], key, keep=None) -> List[Any]:
    """Переставить копии сразу после оригинала, если он есть в списке (порядок остального не меняется).
    keep(it) - истина для элементов, которые остаются на месте (точное совпадение имени копии)."""
    keys = [key(it) for it in items]
    originals = {}
    for it, k in zip(items, keys):
        base = _copy_of(*k)
        if base and (k[0], base) in keys and not (keep and keep(it)):
            originals.setdefault((k[0], base), []).append(it)
    moved = {id(it) for group in originals.values() for it in group}
    result = []
    for it, k in zip(items, keys):
        if id(it) in moved:
            continue
        result.append(it)
        result.extend(originals.get(k, []))
    return result


from tools import bsl_syntax_tools
from tools import bsl_check_tools
from tools import metadata_tools
from tools import standards_tools
from tools import spec_tools
from tools import config_files
from tools import sql_tools
from tools import names
from tools import template_tools

# SQL-объекты базы (коллекция COLLECTION_SQL от INIT/sql_loader): SQL_INDEX=auto - если коллекция есть и не пуста.
# Состояние определяется при запуске: после первой загрузки коллекции MCP нужно перезапустить.
SQL_ENABLED = sql_tools.enabled(qdrant_client)

# Структура хранения базы 1С (COLLECTION_STORAGE от INIT/sql_loader load_storage.py): объект 1С <-> таблица,
# реквизит <-> колонка. Не зависит от снимка SQL (база без собственного SQL - только она). Определяется при
# запуске: после первой загрузки структуры MCP нужно перезапустить; обновления подхватываются сами.
from tools import storage_tools
STORAGE_ENABLED = storage_tools.enabled(qdrant_client)
# Виды объектов, у которых есть таблицы в базе
STORAGE_TABLE_TYPES = ("Справочник", "Документ", "Перечисление", "РегистрСведений", "РегистрНакопления",
                       "РегистрБухгалтерии", "РегистрРасчета", "ПланВидовХарактеристик", "ПланСчетов",
                       "ПланВидовРасчета", "ПланОбмена", "БизнесПроцесс", "Задача", "Константа",
                       "Последовательность")

# Встроенная справка конфигурации (этап 5Б, коллекция COLLECTION_HELP): HELP_INDEX=auto - если коллекция есть
# и не пуста. Определяется при запуске: после первой загрузки справки MCP нужно перезапустить.
# Без справки get_object_help/search_help не регистрируются, а отметки 📖 и подсказки не выводятся.
from tools import help_tools
from tools import interface_tools
HELP_ENABLED = help_tools.enabled(qdrant_client)

# Регистрация инструментов синтакс-помощника через декораторы
@tool
def bslsyntax_search_global_function(query: str, limit: int = DEFAULT_SEARCH_LIMIT) -> str:
    """
    Поиск глобальных функций 1С.
    
    Используйте для поиска встроенных функций платформы 1С:Предприятие.
    
    Args:
        query: Описание или название функции (например: "длина строки", "формат даты", "округление числа")
        limit: Количество результатов (по умолчанию 5)
    
    Returns:
        Список функций с синтаксисом, параметрами и примерами
    
    Examples:
        bslsyntax_search_global_function("длина строки")
        bslsyntax_search_global_function("округление числа")
        bslsyntax_search_global_function("текущая дата")
    """
    return bsl_syntax_tools.search_1c_global_function(query, limit)

@tool
def bslsyntax_search_method(object_name: str | None = None, method_query: str = "", limit: int = DEFAULT_SEARCH_LIMIT) -> str:
    """
    Поиск методов объектов 1С.
    
    Args:
        object_name: Имя объекта (ТаблицаЗначений, Запрос, СписокЗначений, Файл и т.д.)
        method_query: Описание метода (например: "добавить строку", "выполнить запрос")
        limit: Количество результатов (по умолчанию 5)
    
    Returns:
        Список методов с синтаксисом и примерами
    
    Examples:
        bslsyntax_search_method("ТаблицаЗначений", "добавить")
        bslsyntax_search_method("Запрос", "выполнить")
        bslsyntax_search_method(method_query="получить элемент по индексу")
    """
    return bsl_syntax_tools.search_1c_object_method(object_name, method_query, limit)

@tool
def bslsyntax_search_property(query: str, object_name: str | None = None, limit: int = DEFAULT_SEARCH_LIMIT) -> str:
    """
    Поиск свойств объектов 1С.
    
    Args:
        query: Описание свойства (например: "колонки", "количество элементов")
        object_name: Имя объекта (опционально, для уточнения поиска)
        limit: Количество результатов (по умолчанию 5)
    
    Returns:
        Список свойств с описанием и типами
    
    Examples:
        bslsyntax_search_property("колонки", "ТаблицаЗначений")
        bslsyntax_search_property("количество элементов")
        bslsyntax_search_property("имя файла", "Файл")
    """
    return bsl_syntax_tools.search_1c_property(query, object_name, limit)

@tool
def bslsyntax_get_details(item_name: str, item_type: str = "function", object_name: str | None = None) -> str:
    """
    Получить детальную информацию о синтаксисе.

    Используйте когда знаете точное имя функции/метода/свойства. Имя и объект сравниваются без учёта регистра.
    Метод или свойство есть у нескольких объектов («Добавить») - укажите object_name, иначе в ответе список
    объектов и первые три описания. Точного имени нет - ответ начинается с «⚠️ Точного совпадения … нет» и
    показывает ближайшие по имени ДРУГИЕ элементы.

    Args:
        item_name: Точное имя (СтрДлина, Добавить, Колонки и т.д.)
        item_type: Тип элемента:
            - "function" или "global_function" - глобальная функция
            - "method" или "object_method" - метод объекта
            - "property" - свойство объекта
        object_name: Объект для метода / свойства (ТаблицаЗначений, Массив, Запрос …)

    Returns:
        Полное описание с примерами, параметрами, замечаниями

    Examples:
        bslsyntax_get_details("СтрДлина", "function")
        bslsyntax_get_details("Добавить", "method", "ТаблицаЗначений")
        bslsyntax_get_details("Колонки", "property", "ТаблицаЗначений")
    """
    return bsl_syntax_tools.get_1c_syntax_details(item_name, item_type, object_name)


# Регистрация инструментов проверки кода (BSL Language Server + стандарты)
@tool
def bslcheck_code(code: str) -> str:
    """
    Проверка кода 1С (BSL), переданного текстом. ИСПОЛЬЗУЙ после каждого изменения кода.

    Запускает BSL Language Server (синтаксис, ошибки, производительность, стиль) и проверки
    по стандартам 1С (ПолучитьОбъект() ради реквизита, Сообщить(), ТекущаяДата(), НайтиПоНаименованию).
    Возвращает построчный список замечаний: «строка:колонка [правило] сообщение» и строку кода.

    Args:
        code: Текст модуля или фрагмента (процедуры/функции целиком)

    Returns:
        Список замечаний (❌ ошибки, ⚠️ предупреждения) или «Замечаний нет»

    Examples:
        bslcheck_code("Процедура Тест()\\n    Сообщить(Ссылка.ПолучитьОбъект().Наименование);\\nКонецПроцедуры")
    """
    return bsl_check_tools.bslcheck_code(code)


@tool
def bslcheck_analyze(file_path: str) -> str:
    """
    Проверка .bsl файла из папки проектов (примонтирована в docker-compose.yml как /workspaces).

    То же, что bslcheck_code, но код читается из файла. Файл не изменяется.

    Args:
        file_path: Путь к .bsl файлу (например: /workspaces/МойПроект/Module.bsl или ./projects/МойПроект/Module.bsl)

    Returns:
        Список замечаний BSL Language Server и проверок по стандартам
    """
    return bsl_check_tools.bslcheck_analyze(file_path)


@tool
def bslcheck_format(code: str | None = None, file_path: str | None = None) -> str:
    """
    Форматирование кода BSL Language Server (отступы, пробелы, регистр ключевых слов).

    Исходный файл НЕ изменяется - отформатированный код возвращается текстом.

    Args:
        code: Текст кода для форматирования
        file_path: Или путь к .bsl файлу в папке проектов (/workspaces/...)

    Returns:
        Отформатированный код
    """
    return bsl_check_tools.bslcheck_format(code, file_path)


@tool
def get_dev_standards(topic: str | None = None) -> str:
    """
    Стандарты и правила разработки 1С (правила проекта + стандарты команды из папки standards/).

    Используй ПЕРЕД написанием кода по теме задачи, чтобы следовать принятым практикам.

    Args:
        topic: Тема (например: "запросы", "транзакции", "реквизиты", "маркеры изменений", "форматирование").
               Без темы - оглавление всех стандартов.

    Returns:
        Разделы стандартов по теме или оглавление

    Examples:
        get_dev_standards()
        get_dev_standards("запросы")
        get_dev_standards("маркеры изменений")
    """
    return standards_tools.get_dev_standards(topic)


@mcp.resource("standards://{name}", mime_type="text/markdown")
def dev_standard_resource(name: str) -> str:
    """Файл стандартов разработки (правила проекта или стандарт команды из standards/)."""
    content = standards_tools.read_standard_file(name)
    if content is None:
        available = ", ".join(file_name for file_name, _ in standards_tools.list_standard_files())
        raise ValueError(f"Стандарт {name} не найден. Доступны: {available}")
    return content


@tool
def get_format_spec(topic: str | None = None, file: str | None = None, section: str | None = None) -> str:
    """
    Спецификации XML-формата выгрузки 1С (папка specs/): что означает элемент/атрибут XML, допустимые значения,
    где лежит файл. Используй, когда читаешь сырой XML (get_object_xml) или пишешь/правишь файлы выгрузки:
    объекты метаданных, Configuration.xml, формы (Form.xml, Form.bin), СКД, табличный документ (макеты),
    роли (Rights.xml), подсистемы и командный интерфейс, справка, расширения, внешние обработки/отчёты.

    Args:
        topic: Поиск по разделам всех спецификаций (имя тега/атрибута или слова): "dataSetLink", "Rights",
            "ChoiceParameterLinks", "условное оформление". Без параметров - оглавление всех файлов
        file: Файл спецификации: полное имя или короткое - "dcs", "form", "form-ordinary", "spreadsheet", "role",
            "config-objects", "configuration", "subsystem", "extension", "epf", "erf", "help", "support-state",
            "xdto", "specs-index".
            Без section - оглавление файла; с topic - поиск только в этом файле
        section: Раздел файла (с подразделами): номер ("4.4") или часть заголовка ("Вычисляемые поля")

    Examples:
        get_format_spec()
        get_format_spec("dataSetLink")
        get_format_spec(file="dcs")
        get_format_spec(file="dcs", section="11.3")
        get_format_spec(file="specs-index")
    """
    return spec_tools.get_format_spec(topic, file, section)


@mcp.resource("specs://{name}", mime_type="text/markdown")
def format_spec_resource(name: str) -> str:
    """Файл спецификации XML-формата выгрузки 1С из specs/ (1c-specs-index.md - сводный индекс)."""
    content = spec_tools.read_spec_file(name)
    if content is None:
        available = ", ".join(file_name for file_name, _ in spec_tools.list_spec_files())
        raise ValueError(f"Спецификация {name} не найдена. Доступны: {available}")
    return content


@mcp.prompt
def develop_1c(task: str) -> str:
    """Задача по доработке конфигурации 1С с учётом стандартов и проверкой кода."""
    return (
        f"Задача по доработке конфигурации 1С: {task}\n\n"
        "Порядок работы:\n"
        "1. Найди затрагиваемые объекты (search_1c_objects, get_object_metadata) и существующий код "
        "(search_procedures_direct, find_procedure_code). Не придумывай объекты и реквизиты.\n"
        "2. Прочитай стандарты по теме задачи: get_dev_standards(\"<тема>\").\n"
        "3. Для встроенных функций и методов сверяйся с синтакс-помощником (bslsyntax_*).\n"
        "4. После написания кода проверь его через bslcheck_code и исправь все ❌ и по возможности ⚠️.\n"
        "5. Покажи итоговый код и перечисли, какие замечания проверки исправлены."
    )


class SearchRequest(BaseModel):
    """Модель запроса для поиска"""
    query: str = Field(
        description="Текст запроса для поиска",
        min_length=1,
        max_length=1000
    )
    search_mode: Literal["objects", "code", "procedures", "all"] = Field(
        default="all",
        description="Режим поиска"
    )
    object_type: str | None = Field(default=None, description="Фильтр по типу объекта")
    module_type: str | None = Field(default=None, description="Фильтр по типу модуля")
    limit: int = Field(default=DEFAULT_SEARCH_LIMIT, ge=MIN_SEARCH_LIMIT, le=MAX_SEARCH_LIMIT)


def get_query_embedding(query: str) -> List[float]:
    """Получение эмбеддинга для запроса"""
    payload = json.dumps({"texts": [query], "task": "retrieval.query"})
    headers = {'Content-Type': 'application/json'}
    try:
        response = requests.post(
            f"{EMBEDDING_SERVICE_URL}/embed",
            headers=headers,
            data=payload,
            timeout=EMBEDDING_REQUEST_TIMEOUT
        )
        response.raise_for_status()
        data = response.json()
        
        if "embeddings" not in data or not data["embeddings"]:
            raise Exception("Сервис эмбеддингов вернул пустой ответ")
        
        return data["embeddings"][0]
    except requests.RequestException as e:
        raise Exception(f"Ошибка получения эмбеддинга: {str(e)}")


def _semantic_unavailable(tool_name: str, e: Exception,
                          hint: str = "search_code_text / find_procedure_code") -> str:
    """Строка ответа, когда семантическая часть поиска упала (сервис эмбеддингов занят загрузкой или недоступен):
    совпадения по имени остаются в выдаче, а пустая выдача не выглядит как «не найдено»."""
    logger.warning(f"{tool_name}: поиск по смыслу недоступен: {e}")
    return (f"⚠️ Поиск по смыслу недоступен ({e}) - показаны только совпадения по имени. "
            f"Пустая выдача сейчас не значит «нет»: повторите позже или ищите через {hint}.")


def _chunks_filter(object_type: str | None, object_name: str | None, module_type: str | None,
                   chunk_types: List[str] | None) -> Filter | None:
    conditions = []
    if object_type:
        conditions.append(FieldCondition(key="object_type", match=MatchValue(value=object_type)))
    if object_name:
        conditions.append(FieldCondition(key="object_name", match=MatchValue(value=object_name)))
    if module_type:
        conditions.append(FieldCondition(key="module_type", match=MatchValue(value=module_type)))
    if chunk_types:
        conditions.append(FieldCondition(key="chunk_type", match=MatchAny(any=chunk_types)))
    return Filter(must=conditions) if conditions else None


def search_in_chunks(query: str, object_type: str = None, object_name: str = None, module_type: str = None, limit: int = 20,
                     chunk_types: List[str] | None = None):
    """Поиск в чанках кода; chunk_types - только чанки этих типов (procedure_part, full ...)"""
    try:
        results = qdrant_client.query_points(
            collection_name=COLLECTION_CHUNKS,
            query=get_query_embedding(query),
            using="code",
            query_filter=_chunks_filter(object_type, object_name, module_type, chunk_types),
            limit=limit,
            with_payload=True
        )
        return results.points
    except Exception as e:
        logger.error(f"Ошибка поиска в чанках: {e}")
        raise


_payload_index_cache: Dict[str, Any] = {}


def _has_payload_index(collection: str, field: str) -> bool:
    """Есть ли payload-индекс поля (кеш NAME_INDEX_TTL; индексы создаёт загрузчик в конце загрузки)."""
    cached = _payload_index_cache.get(collection)
    if not cached or time.time() - cached["time"] > NAME_INDEX_TTL:
        try:
            schema = set((qdrant_client.get_collection(collection).payload_schema or {}).keys())
        except Exception:
            schema = set()
        cached = _payload_index_cache[collection] = {"time": time.time(), "fields": schema}
    return field in cached["fields"]


def _chunk_group_key(pl: Dict[str, Any]) -> tuple:
    """Ключ группы без поля procedure_key (старый индекс): процедура окна, у чанка модуля - модуль."""
    return (pl.get("object_type"), pl.get("object_name"), pl.get("module_name"), pl.get("procedure_name") or None)


def search_chunk_groups(query: str, object_type: str | None = None, object_name: str | None = None,
                        module_type: str | None = None, limit: int = 20, chunk_types: List[str] | None = None,
                        group_size: int = 1) -> List[list]:
    """Г1: чанки, сгруппированные по процедуре (окна одной процедуры, у чанков модуля - модуль): limit групп по
    лучшей оценке, в каждой до group_size чанков по убыванию оценки. Длинная процедура с десятками окон не
    занимает всю выдачу. С полем procedure_key (индекс после A5) - query_points_groups; без него - надвыборка
    limit * 5 и свёртка."""
    if _has_payload_index(COLLECTION_CHUNKS, "procedure_key"):
        try:
            res = qdrant_client.query_points_groups(
                collection_name=COLLECTION_CHUNKS, query=get_query_embedding(query), using="code",
                query_filter=_chunks_filter(object_type, object_name, module_type, chunk_types),
                group_by="procedure_key", limit=limit, group_size=group_size, with_payload=True)
            return [list(g.hits) for g in res.groups if g.hits]
        except Exception as e:
            logger.warning(f"query_points_groups: {e} - свёртка надвыборки")
    groups: Dict[tuple, list] = {}
    for r in search_in_chunks(query, object_type, object_name, module_type, limit * 5, chunk_types):
        group = groups.setdefault(_chunk_group_key(r.payload or {}), [])
        if len(group) < group_size:
            group.append(r)
    return list(groups.values())[:limit]


def search_in_objects(query: str, object_type: str = None, limit: int = 10, exclude_types=()):
    """Поиск в объектах с использованием мультивекторного поиска"""
    try:
        query_embedding = get_query_embedding(query)
        
        query_filter = None
        if object_type:
            query_filter = Filter(must=[
                FieldCondition(key="object_type", match=MatchValue(value=object_type))
            ])
        elif exclude_types:
            query_filter = Filter(must_not=[
                FieldCondition(key="object_type", match=MatchAny(any=list(exclude_types)))
            ])
        
        prefetch_list = [
            Prefetch(query=query_embedding, using="object_name", filter=query_filter, limit=limit * 2),
            Prefetch(query=query_embedding, using="friendly_name", filter=query_filter, limit=limit * 2),
            Prefetch(query=query_embedding, using="description", filter=query_filter, limit=limit * 2),
            Prefetch(query=query_embedding, using="structure", filter=query_filter, limit=limit * 2),
            Prefetch(query=query_embedding, using="relationships", filter=query_filter, limit=limit * 2)
        ]
        
        results = qdrant_client.query_points(
            collection_name=COLLECTION_OBJECTS,
            prefetch=prefetch_list,
            query=FusionQuery(fusion=Fusion.RRF),
            limit=limit,
            with_payload=True
        )
        
        return results.points
    except Exception as e:
        logger.error(f"Ошибка поиска в объектах: {e}")
        raise


def search_in_procedures(query: str, object_type: str = None, object_name: str = None,
                        is_export_only: bool = False, limit: int = 10):
    """Поиск в коллекции процедур"""
    try:
        query_embedding = get_query_embedding(query)
        
        filter_conditions = []
        if object_type:
            filter_conditions.append(FieldCondition(key="object_type", match=MatchValue(value=object_type)))
        if object_name:
            filter_conditions.append(FieldCondition(key="object_name", match=MatchValue(value=object_name)))
        if is_export_only:
            filter_conditions.append(FieldCondition(key="is_export", match=MatchValue(value=True)))
        
        query_filter = Filter(must=filter_conditions) if filter_conditions else None
        
        results = qdrant_client.query_points(
            collection_name=COLLECTION_PROCEDURES,
            query=query_embedding,
            using="code",
            query_filter=query_filter,
            limit=limit,
            with_payload=True
        )
        
        return results.points
    except Exception as e:
        logger.error(f"Ошибка поиска в процедурах: {e}")
        raise


# 5В-B: окна хвостов длинных процедур (procedure_window; в старом индексе - procedure_part)
WINDOW_CHUNK_TYPES = ["procedure_window", "procedure_part"]


def semantic_procedure_hits(query: str, object_type: str | None = None, object_name: str | None = None,
                            is_export_only: bool = False, limit: int = 10) -> List[Dict[str, Any]]:
    """Процедуры по смыслу: векторы процедур (начало кода) + окна их хвостов (5В-B), одна процедура - одна
    запись в порядке лучшей оценки. [{key, score, payload (точка процедуры или None), window: (с, по) | None}]."""
    hits: Dict[tuple, Dict[str, Any]] = {}
    for r in search_in_procedures(query, object_type, object_name, is_export_only, limit):
        key = _proc_key(r.payload)
        if key not in hits:
            hits[key] = {"key": key, "score": r.score, "payload": r.payload, "window": None}
    try:  # лучшее окно каждой процедуры (Г1: без группировки одна длинная процедура забирала все места)
        windows = [g[0] for g in search_chunk_groups(query, object_type, object_name, None, limit,
                                                     chunk_types=WINDOW_CHUNK_TYPES)]
    except Exception:
        windows = []
    for r in windows:
        pl = r.payload
        if not pl.get('procedure_name'):
            continue
        if is_export_only and not any(x.get('is_export') for x in
                                      (pl.get('procedures_in_chunk') or []) + (pl.get('functions_in_chunk') or [])):
            continue
        key = _proc_key(pl)
        entry = hits.get(key)
        if entry is None:
            hits[key] = {"key": key, "score": r.score, "payload": None,
                         "window": (pl.get('start_line'), pl.get('end_line'))}
        elif r.score > entry["score"]:
            entry["score"] = r.score
            entry["window"] = (pl.get('start_line'), pl.get('end_line'))
    return sorted(hits.values(), key=lambda h: -h["score"])[:limit]


def procedure_payload(key: tuple) -> Dict[str, Any] | None:
    """Точка процедуры по ключу (вид, объект, модуль, процедура)."""
    found = find_procedures_by_name(key[3], key[0], key[1], module_name=key[2])
    return get_procedure_by_id(found[0]['_id']) if found else None


def _procedure_modules(query: str, object_type: str | None, object_name: str | None, module_name: str | None,
                       limit: int) -> List[Dict[str, Any]]:
    """search_1c_procedures (5В-A): модули с найденными по смыслу процедурами в порядке лучшего ранга.
    [{key: (вид, объект, модуль), score, found: {имя: оценка}, windows: {имя: (с, по)} - совпадение в окне хвоста,
    module: payload модуля (перечни процедур)}]."""
    modules: Dict[tuple, Dict[str, Any]] = {}
    for h in semantic_procedure_hits(query, object_type, object_name, False, max(limit * 6, 30)):
        if module_name and h["key"][2] != module_name:
            continue
        key = h["key"][:3]
        if key not in modules and len(modules) >= limit:
            continue  # модулей уже достаточно - дальше только найденные процедуры в них
        mod = modules.setdefault(key, {"key": key, "score": h["score"], "found": {}, "windows": {}})
        mod["found"].setdefault(h["key"][3], h["score"])
        if h.get("window") and h["key"][3] not in mod["windows"]:
            mod["windows"][h["key"][3]] = h["window"]
    if not modules:
        return []
    index = {(m.get('object_type'), m.get('object_name'), m.get('module_name')): m
             for m in _name_index(COLLECTION_MODULES, ["object_type", "object_name", "module_name", "lines_count",
                                                       "procedures", "functions"])}
    result = []
    for key, mod in list(modules.items())[:limit]:
        mod["module"] = index.get(key, {})
        result.append(mod)
    return result


def get_module_by_id(module_id: int) -> Dict[str, Any]:
    """Получение модуля по ID"""
    try:
        result = qdrant_client.retrieve(
            collection_name=COLLECTION_MODULES,
            ids=[module_id],
            with_payload=True
        )
        return result[0].payload if result else None
    except Exception as e:
        logger.error(f"Ошибка получения модуля {module_id}: {e}")
        return None


def get_procedure_by_id(procedure_id: int) -> Dict[str, Any]:
    """Получение процедуры по ID"""
    try:
        result = qdrant_client.retrieve(
            collection_name=COLLECTION_PROCEDURES,
            ids=[procedure_id],
            with_payload=True
        )
        return result[0].payload if result else None
    except Exception as e:
        logger.error(f"Ошибка получения процедуры {procedure_id}: {e}")
        return None


def get_module_procedures(object_type: str, object_name: str, module_name: str) -> List[Dict[str, Any]]:
    """Все процедуры/функции одного модуля из COLLECTION_PROCEDURES, по возрастанию start_line."""
    try:
        points = _scroll_all(COLLECTION_PROCEDURES, True, Filter(must=[
            FieldCondition(key="object_type", match=MatchValue(value=object_type)),
            FieldCondition(key="object_name", match=MatchValue(value=object_name)),
            FieldCondition(key="module_name", match=MatchValue(value=module_name)),
        ]), page=500)
        return sorted((p.payload for p in points), key=lambda x: x.get("start_line") or 0)
    except Exception as e:
        logger.error(f"Ошибка получения процедур модуля {object_type}.{object_name}.{module_name}: {e}")
        return []


def get_procedure_from_collection(object_type: str, object_name: str,
                                  procedure_name: str, module_name: str | None = None) -> Dict[str, Any] | None:
    """Получить процедуру из COLLECTION_PROCEDURES по имени (и модулю, если указан).
    Без module_name при одинаковых именах в разных модулях объекта вернётся любая из них."""
    try:
        conditions = [
            FieldCondition(key="object_type", match=MatchValue(value=object_type)),
            FieldCondition(key="object_name", match=MatchValue(value=object_name)),
            FieldCondition(key="procedure_name", match=MatchValue(value=procedure_name))
        ]
        if module_name:
            conditions.append(FieldCondition(key="module_name", match=MatchValue(value=module_name)))
        results = qdrant_client.scroll(
            collection_name=COLLECTION_PROCEDURES,
            scroll_filter=Filter(must=conditions),
            limit=1,
            with_payload=True,
            with_vectors=False  # Векторы не нужны
        )
        return results[0][0].payload if results[0] else None
    except Exception as e:
        logger.error(f"Ошибка получения процедуры {object_type}.{object_name}.{procedure_name}: {e}")
        return None


OBJECT_XML_MAX_LINES = 400


@tool
def get_object_xml(object_type: str, object_name: str, section: str | None = None, file: str | None = None,
                   start_line: int | None = None, end_line: int | None = None) -> str:
    """Исходный XML объекта из выгрузки конфигурации - первоисточник, когда сводки других инструментов мало или
    нужно проверить её: источники подписки (<v8:Type> или набор типов <v8:TypeSet>), свойства регламентного
    задания, типы реквизитов, параметры макета. Строки пронумерованы как в файле.

    Args:
        object_type: Тип объекта (Справочник, Документ, ПодпискаНаСобытие, РегламентноеЗадание ...)
        object_name: Имя объекта
        section: Только этот элемент XML (имя тега без префикса): Source, Properties, Attribute, TabularSection,
            Command, Form ... - первое вхождение; нет такого тега - список тегов верхнего уровня
        file: Другой XML-файл внутри папки объекта: "Forms/ФормаЭлемента/Ext/Form.xml",
            "Templates/Макет/Ext/Template.xml" (по умолчанию - описание объекта <Тип>/<Имя>.xml)
        start_line: Первая строка диапазона (страницы по 400 строк; следующая - из маркера «далее: start_line=N»)
        end_line: Последняя строка диапазона (не меньше start_line)

    Examples:
        get_object_xml("ПодпискаНаСобытие", "ПроверкаПередЗаписью", section="Source")
        get_object_xml("Справочник", "Номенклатура", section="Attribute")
        get_object_xml("Отчет", "АнализПродаж", file="Templates/ОсновнаяСхема/Ext/Template.xml", start_line=1)

    Значение элементов и атрибутов XML - get_format_spec("<тег>").
    """
    try:
        display, paths = config_files.object_paths(f"{object_type}.{object_name}")
        rel = paths[0]
        if file:
            sub = file.replace("\\", "/").strip("/")
            if not sub.lower().endswith(".xml"):
                return "❌ file: ожидается XML-файл внутри папки объекта (…/Ext/Form.xml, …/Ext/Template.xml)"
            rel = f"{paths[1]}/{sub}"
            folder = config_files.safe_path(paths[1]).resolve()
            if folder not in config_files.safe_path(rel).resolve().parents:
                return "❌ file: путь должен быть внутри папки объекта (без ..)"
        path = config_files.safe_path(rel)
        if not path.is_file():
            listing = ""
            folder = config_files.safe_path(paths[1])
            if folder.is_dir():
                xmls = sorted(p.resolve().relative_to(folder.resolve()).as_posix() for p in folder.rglob("*.xml"))
                listing = "\nXML-файлы объекта: " + ", ".join(xmls[:60]) + (" …" if len(xmls) > 60 else "")
            return f"❌ Файла {rel} нет в выгрузке.{listing}"
        lines = path.read_text(encoding="utf-8-sig", errors="replace").split("\n")
        total = len(lines)
        lo, hi, sec_note = 1, total, ""
        if section:
            tag = re.escape(section.strip().strip("<>"))
            open_re = re.compile(rf"<(?:[\w.-]+:)?{tag}(?=[\s>/])")
            start = next((i for i, l in enumerate(lines) if open_re.search(l)), None)
            if start is None:
                top = sorted({m.group(1) for l in lines for m in re.finditer(r"^\s{0,8}<(?:[\w.-]+:)?([A-Za-z]\w*)[\s>]", l)})
                return (f"Тега <{section}> в {rel} нет. Теги верхних уровней: {', '.join(top[:80])}")
            close_re = re.compile(rf"</(?:[\w.-]+:)?{tag}>")
            self_close_re = re.compile(rf"<(?:[\w.-]+:)?{tag}(?=[\s>/])[^>]*/>")
            # Глубина: элемент с тем же именем бывает вложен (ChildItems в ChildItems)
            depth, end = 0, total - 1
            for i in range(start, total):
                depth += (len(open_re.findall(lines[i])) - len(self_close_re.findall(lines[i]))
                          - len(close_re.findall(lines[i])))
                if depth <= 0:
                    end = i
                    break
            lo, hi = start + 1, end + 1
            sec_note = f", элемент <{section}> (строки {lo}-{hi})"
        if start_line or end_line:
            want_lo, want_hi = int(start_line or lo), int(end_line or hi)
            if start_line and end_line and want_lo > want_hi:
                return f"❌ start_line ({want_lo}) больше end_line ({want_hi})"
            if want_hi < lo or want_lo > hi:
                asked = f"Строки {want_lo}-{want_hi}" if start_line and end_line else \
                    (f"start_line={want_lo}" if start_line else f"end_line={want_hi}")
                return f"❌ {asked} вне {'элемента <' + section + '>' if section else 'файла'}: строки {lo}-{hi}"
            lo, hi = max(lo, want_lo), min(hi, want_hi)
        cut_hi = min(hi, lo + OBJECT_XML_MAX_LINES - 1)
        width = len(str(cut_hi))
        out = [f"# XML {display}", f"Файл: {rel}, строк {total}{sec_note}", "", "```xml"]
        out += [f"{i:>{width}}: {lines[i - 1].rstrip()}" for i in range(lo, cut_hi + 1)]
        out.append("```")
        if cut_hi < hi:
            out.append(f"⚠️ обрезано: показаны строки {lo}-{cut_hi} из {lo}-{hi}; далее: start_line={cut_hi + 1}")
        return "\n".join(out)
    except config_files.ConfigFilesError as e:
        return f"❌ {e.ru}"
    except Exception as e:
        logger.exception("get_object_xml")
        return f"❌ Ошибка чтения XML: {e}"


def _code_refs(pattern: "re.Pattern", object_type: str | None, object_name: str | None,
               limit: int = 3, procs: set | None = None) -> Tuple[int, List[str]]:
    """Обращения в коде: (число строк, ["Модуль:строка Процедура", ...] первые limit), без комментариев.
    procs - только в этих процедурах ((модуль, процедура)), если там есть совпадения."""
    hits = [h for h in _code_search(pattern, object_type, object_name) if not h["text"].strip().startswith("//")]
    if procs:
        own = [h for h in hits if (h["module_name"], h["proc"]) in procs]
        hits = own or hits
    refs = [f"{h['module_name']}:{h['line']}" + (f" {h['proc']}" if h["proc"] else "")
            + ("" if object_name else f" ({h['object_type']}.{h['object_name']})") for h in hits[:limit]]
    return len(hits), refs


def _refs_text(count: int, refs: List[str]) -> str:
    return (", ".join(refs) + (f" … всего {count}" if count > len(refs) else "")) if count else "в коде не найдено"


@tool
def get_template_structure(object_type: str, object_name: str, template: str | None = None,
                           section: str | None = None) -> str:
    """Структура макета объекта из выгрузки: табличного документа (MXL) или схемы компоновки данных (СКД),
    с местами в коде, где макет используется. Замена чтению Template.xml вручную.

    Без template - список макетов объекта (вид, синоним, где в коде ПолучитьМакет).
    Табличный документ: именованные области (строки/колонки), параметры ячеек, параметры расшифровки
    (detailParameter - что передаётся при клике по ячейке), шаблоны «Текст [Параметр]», тексты заголовков;
    в коде - ПолучитьОбласть("Область"), заполнение Параметры.<Имя> для параметров расшифровки, обработчики
    расшифровки (процедуры *Расшифровк*).
    СКД: наборы данных (поля, роли, ограничения; текст запроса - модуль СКД_<Макет>), вычисляемые поля,
    ресурсы (итоговые поля), параметры (тип, значение, выражение, видимость), макеты областей и параметры
    расшифровки, варианты настроек (поля, отборы, параметры данных, структура группировок).
    Текстовый макет: код - модуль Макет_<Макет>.

    Args:
        object_type: Тип объекта (Отчет, Обработка, Документ, ОбщийМакет ...)
        object_name: Имя объекта
        template: Имя макета (для ОбщийМакет не нужно)
        section: СКД - datasets / fields / parameters / templates / variants; табличный документ - имя области

    Examples:
        get_template_structure("Отчет", "АнализПродаж")
        get_template_structure("Отчет", "АнализПродаж", "ОсновнаяСхемаКомпоновкиДанных", section="variants")
        get_template_structure("Документ", "Счет", "ПечатнаяФорма")
    """
    try:
        display, paths = config_files.object_paths(f"{object_type}.{object_name}")
        common = object_type in ("ОбщийМакет", "CommonTemplate", "CommonTemplates")
        owner_type, owner_name = (None, None) if common else (object_type, display.split(".", 1)[1])
        if common:
            meta, name = config_files.safe_path(paths[0]), display.split(".", 1)[1]
            body = config_files.safe_path(paths[1]) / "Ext" / "Template.xml"
            get_re = re.compile(rf'ПолучитьОбщийМакет\(\s*"{re.escape(name)}"', re.IGNORECASE)
        else:
            tdir = config_files.safe_path(paths[1]) / "Templates"
            items = template_tools.list_templates(tdir)
            if not template:
                if not items:
                    return f"У {display} макетов нет."
                out = [f"# Макеты {display} ({len(items)})", ""]
                for t in items:
                    count, refs = _code_refs(re.compile(rf'ПолучитьМакет\(\s*"{re.escape(t["name"])}"', re.IGNORECASE),
                                             owner_type, owner_name, 2)
                    out.append(f"- **{t['name']}** - {template_tools.TEMPLATE_TYPES.get(t['type'], t['type'])}"
                               + (f" «{t['synonym']}»" if t["synonym"] and t["synonym"] != t["name"] else "")
                               + f"; ПолучитьМакет: {_refs_text(count, refs)}")
                out += ["", f"💡 Структура: get_template_structure(\"{object_type}\", \"{object_name}\", \"<Макет>\")"]
                return "\n".join(out)
            match = next((t for t in items if t["name"].lower() == template.strip().lower()), None)
            if not match:
                return (f"❌ Макета «{template}» у {display} нет. Макеты: "
                        + (", ".join(t["name"] for t in items) or "нет"))
            name = match["name"]
            meta, body = tdir / f"{name}.xml", tdir / name / "Ext" / "Template.xml"
            get_re = re.compile(rf'ПолучитьМакет\(\s*"{re.escape(name)}"', re.IGNORECASE)
        kind = template_tools.template_type(meta)
        label = template_tools.TEMPLATE_TYPES.get(kind, kind or "?")
        out = [f"# Макет {display}" + ("" if common else f".{name}") + f" ({label})",
               f"Файл: {body.relative_to(config_files.config_dir()).as_posix() if body.exists() else '-'}"]
        count, refs = _code_refs(get_re, owner_type, owner_name)
        out += [f"Получение макета в коде: {_refs_text(count, refs)}", ""]
        # Области и параметры с тем же именем бывают в нескольких макетах объекта - сначала процедуры этого макета
        tprocs = {(h["module_name"], h["proc"]) for h in _code_search(get_re, owner_type, owner_name) if h["proc"]}
        scope = "модулях объекта" if owner_name else "коде конфигурации"
        if kind == "TextDocument":
            out.append(f"Текстовый макет: код - модуль Макет_{name} "
                       f"(get_module_full_code(\"{object_type}\", \"{object_name}\", \"Макет_{name}\")).")
            return "\n".join(out)
        if not body.is_file():
            # Тело не XML (Template.bin, Template.htm ...) или его нет
            files = sorted(p.name for p in body.parent.glob("Template.*")) if body.parent.is_dir() else []
            if files:
                out.append(f"Тело макета: {', '.join(files)} - не XML, структура не разбирается"
                           + (f" (вид: {label})" if kind else "") + ".")
            elif kind == "SpreadsheetDocument":
                # Пустой табличный документ выгружается одним дескриптором, без папки Templates/<Имя>/
                out.append("Пустой табличный документ: тела макета в выгрузке нет (только описание).")
            else:
                out.append("Тела макета в выгрузке нет" + (f" (вид: {label})" if kind else "") + ".")
            return "\n".join(out)
        if kind == "SpreadsheetDocument":
            data = template_tools.parse_spreadsheet(body)
            if section:
                all_areas = [a["name"] for a in data["areas"]]
                data["areas"] = [a for a in data["areas"] if a["name"].lower() == section.strip().lower()]
                data["outside"] = []
                if not data["areas"]:
                    return (f"❌ Области «{section}» в макете нет. Области макета: "
                            + (", ".join(all_areas) if all_areas else "именованных областей нет"))
            out += template_tools.format_spreadsheet(data)
            areas, params, details = template_tools.spreadsheet_names(data)
            out += ["", f"## В коде (поиск по именам в {scope}; сначала процедуры, получающие этот макет)"]
            for a in areas:
                count, refs = _code_refs(re.compile(rf'ПолучитьОбласть\(\s*"(?:[^"]*\|)?{re.escape(a)}(?:\|[^"]*)?"',
                                                    re.IGNORECASE), owner_type, owner_name, procs=tprocs)
                out.append(f"- область {a}: {_refs_text(count, refs)}")
            for d in details:
                count, refs = _code_refs(re.compile(rf'Параметры\.{re.escape(d)}(?![\wА-Яа-яЁё])', re.IGNORECASE),
                                         owner_type, owner_name, procs=tprocs)
                out.append(f"- расшифровка {d} (заполнение Параметры.{d}): {_refs_text(count, refs)}")
        elif kind == "DataCompositionSchema":
            data = template_tools.parse_dcs(body)
            if section and section not in ("datasets", "fields", "parameters", "templates", "variants"):
                return "❌ section для СКД: datasets / fields / parameters / templates / variants"
            dcs_lines = template_tools.format_dcs(data, name, section)
            if section and not any(l.strip() for l in dcs_lines):
                dcs_lines = [f"Раздел «{section}» в схеме пуст (нет элементов)."]
            out += dcs_lines
            def ds_objects(d):
                return ([ds["object"] for ds in d["datasets"] if ds["object"]]
                        + [o for n in d.get("nested") or [] for o in ds_objects(n["schema"])])
            objects = ds_objects(data)
            if objects and not section:
                out.append(f"## В коде (поиск в {scope})")
                for obj in objects:
                    count, refs = _code_refs(re.compile(rf'"{re.escape(obj)}"'), owner_type, owner_name)
                    out.append(f"- набор-объект «{obj}» (ВнешниеНаборыДанных): {_refs_text(count, refs)}")
        else:
            # Тело общего макета - CommonTemplates/<Имя>/Ext/Template.xml (без Templates/<Имя>/)
            rel = "Ext/Template.xml" if common else f"Templates/{name}/Ext/Template.xml"
            out.append(f"Разбор макета вида «{label}» не поддерживается - XML: get_object_xml("
                       f"\"{object_type}\", \"{object_name}\", file=\"{rel}\")."
                       + (" Формат: get_format_spec(file=\"dcs\", section=\"Макет оформления\")."
                          if kind == "DataCompositionAppearanceTemplate" else ""))
            return "\n".join(out)
        if owner_name and not section:
            handlers = sorted({f"{h['module_name']}.{h['proc']}" for h in
                               _code_search(re.compile(r"(Процедура|Функция)\s+\w*Расшифровк\w*\s*\(", re.IGNORECASE),
                                            owner_type, owner_name) if h["proc"]})
            if handlers:
                out.append("- обработчики расшифровки: " + ", ".join(handlers[:10]))
        return "\n".join(out)
    except config_files.ConfigFilesError as e:
        return f"❌ {e.ru}"
    except ET.ParseError as e:
        return f"❌ Template.xml не разбирается: {e}"
    except Exception as e:
        logger.exception("get_template_structure")
        return f"❌ Ошибка разбора макета: {e}"


@tool
def get_object_metadata(
    object_type: str,
    object_name: str
) -> str:
    """
    Получить полную структуру объекта конфигурации 1С.
    
    Возвращает детальную информацию:
    - Базовые данные (синоним, комментарий)
    - Связи с другими объектами (владельцы, основания, движения)
    - Стандартные реквизиты
    - Реквизиты (с типами и комментариями)
    - Табличные части (со всеми реквизитами)
    - Для регистров: ресурсы, измерения, периодичность
    - Для перечислений: значения с номером _EnumOrder (для расшифровки результата SQL)
    - Информация о модулях и коде
    - Для интерфейса (обычное приложение): пункты меню и панелей с путём и действием
    
    Args:
        object_type: Тип объекта (Справочник, Документ, РегистрСведений и т.д.)
        object_name: Имя объекта (Контрагенты, Заказ и т.д.)
    
    Returns:
        Отформатированное markdown-описание структуры объекта
    
    Examples:
        get_object_metadata("Справочник", "Контрагенты")
        get_object_metadata("Документ", "Заказ")
        get_object_metadata("РегистрСведений", "ЦеныНоменклатуры")
        get_object_metadata("Перечисление", "СтатусыЗаказов")
    """
    try:
        # Получаем объект из Qdrant
        obj = get_object_by_name(object_type, object_name)
        
        if not obj:
            return f"❌ Объект {object_type}.{object_name} не найден в базе данных"

        # Структура хранения: таблицы объекта и колонки реквизитов (`_Fld338`) - если загружена
        storage_tabs, storage_cols, storage_parts = [], {}, {}
        if STORAGE_ENABLED:
            try:
                storage_tabs = storage_tools.object_tables(qdrant_client, object_type, object_name)
                storage_cols = storage_tools.columns_by_metadata(storage_tabs)
                storage_parts = {t["part"]: t["db_table"] for t in storage_tabs if t.get("part")}
            except Exception:
                logger.exception("storage tables")

        def _storage_col(kind: str, name: str, ts: str | None = None) -> str:
            path = f"{object_type}.{object_name}" + (f".ТабличнаяЧасть.{ts}" if ts else "") + f".{kind}.{name}"
            label = storage_tools.column_label(storage_cols.get(path, []))
            return f" · {label}" if label else ""
        
        output = []
        
        # ====================================================================
        # ЗАГОЛОВОК
        # ====================================================================
        emoji_map = {
            "Справочник": "📁",
            "Документ": "📄",
            "РегистрСведений": "📊",
            "РегистрНакопления": "📈",
            "Обработка": "⚙️",
            "Отчет": "📋",
            "ОбщийМодуль": "🔧",
            "Перечисление": "📑",
            "Константа": "🔢"
        }
        
        emoji = emoji_map.get(object_type, "📦")
        output.append(f"# {emoji} {object_type}.{object_name}")
        output.append("")
        
        # ====================================================================
        # БАЗОВАЯ ИНФОРМАЦИЯ
        # ====================================================================
        friendly_name = obj.get('friendly_name', object_name)
        comment = obj.get('comment', '')
        
        if friendly_name and friendly_name != object_name:
            output.append(f"**Синоним:** {friendly_name}")
        
        if comment:
            output.append(f"**Комментарий:** {comment}")

        original = _copy_of(object_type, object_name)
        if original:
            output.append(f"**Копия:** {object_type}.{original} (имя с суффиксом; может быть и рабочей "
                          f"версией - сверьте, какая используется)")

        if friendly_name or comment or original:
            output.append("")

        # Встроенная справка (этап 5Б): объём, языки, формы со справкой, назначение
        if HELP_ENABLED:
            try:
                help_lines = help_tools.metadata_line(qdrant_client, object_type, object_name)
            except Exception:
                logger.exception("help metadata line")
                help_lines = []
            if help_lines:
                output += help_lines + [""]

        # ====================================================================
        # ПОДПИСКИ НА СОБЫТИЯ И РЕГЛАМЕНТНЫЕ ЗАДАНИЯ
        # ====================================================================
        event = obj.get('event', '')
        sources = obj.get('sources') or []
        handler = obj.get('handler', '')
        properties = obj.get('properties') or {}

        if event or sources or handler or properties:
            output.append("## ⚡ Параметры")
            output.append("")
            if event:
                output.append(f"**Событие:** {event}")
            if handler:
                output.append(f"**Обработчик:** {handler}")
            if sources:
                output.append(f"**Источники ({len(sources)}):**")
                for src in sources:
                    output.append(f"- {_source_label(src)}{_all_of_kind_suffix(src)}")
                output.append(f"💡 Источники в XML: get_object_xml(\"{object_type}\", \"{object_name}\", section=\"Source\")")
            shown = {"Событие", "Обработчик", "Источники", "Метод"}
            for key, value in properties.items():
                if key in shown or value in ("", None, []):
                    continue
                if isinstance(value, list):
                    output.append(f"**{key} ({len(value)}):**")
                    output.extend(f"- {v}" for v in value[:PROPERTY_LIST_SHOWN])
                    if len(value) > PROPERTY_LIST_SHOWN:
                        output.append(f"- … ещё {len(value) - PROPERTY_LIST_SHOWN}")
                else:
                    output.append(f"**{key}:** {value}")
            if object_type == "РегламентноеЗадание":
                predefined = str(properties.get("Предопределенное", "")).lower() in ("да", "true")
                output.append("ℹ️ Расписание и фактическое включение хранятся в информационной базе, в выгрузке - только "
                              "начальные значения" + ("" if predefined else
                                                     "; задание не предопределённое - экземпляры создаются в коде"))
                count, refs = _code_refs(re.compile(rf"РегламентныеЗадания\.{re.escape(object_name)}(?![\wА-Яа-яЁё])",
                                                    re.IGNORECASE), None, None)
                output.append(f"Обращения в коде (РегламентныеЗадания.{object_name}): {_refs_text(count, refs)}")
            output.append("")

        # ====================================================================
        # СВЯЗИ
        # ====================================================================
        relationships = obj.get('relationships', {})
        owners = relationships.get('owners', [])
        based_on = relationships.get('based_on', [])
        register_records = relationships.get('register_records', [])
        
        if owners or based_on or register_records:
            output.append("## 🔗 Связи")
            output.append("")
            
            if owners:
                output.append(f"**Владельцы:** {', '.join(owners)}")
            
            if based_on:
                output.append(f"**Основан на:** {', '.join(based_on)}")
            
            if register_records:
                output.append(f"**Движения регистров:** {', '.join(register_records)}")
            
            output.append("")
        
        # ====================================================================
        # СПЕЦИФИКА РЕГИСТРОВ (периодичность, режим записи)
        # ====================================================================
        register_info = obj.get('register_info', {})
        periodicity = register_info.get('periodicity', '')
        write_mode = register_info.get('write_mode', '')
        register_type = register_info.get('register_type', '')
        
        if periodicity or write_mode or register_type:
            output.append("## ⚙️ Параметры регистра")
            output.append("")
            
            if periodicity:
                output.append(f"**Периодичность:** {periodicity}")
            
            if write_mode:
                output.append(f"**Режим записи:** {write_mode}")
            
            if register_type:
                output.append(f"**Тип регистра:** {register_type}")
            
            output.append("")
        
        # ====================================================================
        # ХРАНЕНИЕ В SQL (структура хранения базы)
        # ====================================================================
        if storage_tabs:
            output.append("## 🗄️ Хранение в SQL")
            output.append("")
            for t in storage_tabs:
                what = "основная" if t.get("purpose") == "Основная" else (t.get("part") or t.get("purpose"))
                code = f", код типа {t['ref_type_code']}" if t.get("ref_type_code") else ""
                output.append(f"- `{t['db_table']}` — {what}{code}")
            common = {}
            for t in storage_tabs:
                for f in t.get("fields") or []:
                    if f.get("attr_kind") == "ОбщийРеквизит":
                        common.setdefault(f.get("name"), []).append(f)
            if common:
                output.append("- Общие реквизиты: " + ", ".join(
                    f"{n} {storage_tools.column_label(cols)}" for n, cols in common.items()))
            output.append(f"Колонки реквизитов - после типа (` · _Fld…`); все колонки, стандартные поля, индексы и "
                          f"угоды 1С для запроса (ссылка и GUID, `_TYPE`, булево, даты +2000): "
                          f"get_db_table(\"{object_type}.{object_name}\")")
            output.append("")
        elif STORAGE_ENABLED and object_type in STORAGE_TABLE_TYPES:
            output.append("ℹ️ В структуре хранения таблиц объекта нет - объект добавлен после её выгрузки? "
                          "Обновите storage.json (INIT/sql_loader).")
            output.append("")

        # ====================================================================
        # СТАНДАРТНЫЕ РЕКВИЗИТЫ
        # ====================================================================
        standard_attributes = obj.get('standard_attributes', [])
        
        if standard_attributes:
            output.append(f"## ⚙️ Стандартные реквизиты ({len(standard_attributes)})")
            output.append("")
            
            for std_attr in standard_attributes:
                output.append(f"- {std_attr}")
            
            output.append("")
        
        # ====================================================================
        # ИЗМЕРЕНИЯ (для регистров)
        # ====================================================================
        dimensions = register_info.get('dimensions', [])
        
        if dimensions:
            output.append(f"## 📐 Измерения ({len(dimensions)})")
            output.append("")
            
            for idx, dim in enumerate(dimensions, 1):
                dim_name = dim.get('Имя', dim.get('name', ''))
                dim_synonym = dim.get('Синоним', dim.get('synonym', dim_name))
                dim_type = dim.get('Тип', dim.get('type', ''))
                dim_comment = dim.get('Комментарий', dim.get('comment', ''))
                
                output.append(f"{idx}. **{dim_name}** ({dim_synonym}) — {dim_type}{_field_flags(dim)}"
                              f"{_storage_col('Измерение', dim_name)}")
                
                if dim_comment:
                    output.append(f"   {dim_comment}")
                
                output.append("")
        
        # ====================================================================
        # РЕСУРСЫ (для регистров)
        # ====================================================================
        resources = register_info.get('resources', [])
        
        if resources:
            output.append(f"## 📈 Ресурсы ({len(resources)})")
            output.append("")
            
            for idx, res in enumerate(resources, 1):
                res_name = res.get('Имя', res.get('name', ''))
                res_synonym = res.get('Синоним', res.get('synonym', res_name))
                res_type = res.get('Тип', res.get('type', ''))
                res_comment = res.get('Комментарий', res.get('comment', ''))
                
                output.append(f"{idx}. **{res_name}** ({res_synonym}) — {res_type}{_field_flags(res)}"
                              f"{_storage_col('Ресурс', res_name)}")
                
                if res_comment:
                    output.append(f"   {res_comment}")
                
                output.append("")
        
        # ====================================================================
        # ЗНАЧЕНИЯ ПЕРЕЧИСЛЕНИЯ (порядок = _EnumOrder в базе)
        # ====================================================================
        enum_values = obj.get('enum_values')
        if enum_values:
            output.append(f"## 🔢 Значения ({len(enum_values)})")
            output.append("")
            output.append("| _EnumOrder | Имя | Синоним | Комментарий |")
            output.append("|---|---|---|---|")
            for order, val in enumerate(enum_values):
                val_name = val.get('Имя', val.get('name', ''))
                val_synonym = val.get('Синоним', val.get('synonym', '')) or val_name
                val_comment = val.get('Комментарий', val.get('comment', ''))
                cells = [str(c).replace("|", "\\|").replace("\n", " ") for c in (val_name, val_synonym, val_comment)]
                output.append(f"| {order} | " + " | ".join(cells) + " |")
            output.append("")
            output.append("ℹ️ В SQL поле-ссылка хранит `_IDRRef` значения; номер значения - `_EnumOrder` в таблице "
                          "перечисления `_EnumNNN` (порядок как в конфигурации, с 0).")
            output.append("")
        elif object_type == "Перечисление" and enum_values is None:
            output.append("ℹ️ Значений перечисления нет в индексе (загружен до их добавления) - "
                          "нужен backfill_index.py или перезагрузка объектов.")
            output.append("")

        # ====================================================================
        # РЕКВИЗИТЫ
        # ====================================================================
        attributes = obj.get('attributes', [])

        if attributes:
            output.append(f"## 📝 Реквизиты ({len(attributes)})")
            output.append("")
            
            for idx, attr in enumerate(attributes, 1):
                attr_name = attr.get('Имя', attr.get('name', ''))
                attr_synonym = attr.get('Синоним', attr.get('synonym', attr_name))
                attr_type = attr.get('Тип', attr.get('type', ''))
                attr_comment = attr.get('Комментарий', attr.get('comment', ''))
                
                output.append(f"{idx}. **{attr_name}** ({attr_synonym}) — {attr_type}{_field_flags(attr)}"
                              f"{_storage_col('Реквизит', attr_name)}")
                
                if attr_comment:
                    output.append(f"   {attr_comment}")
                
                output.append("")
        
        # ====================================================================
        # ТАБЛИЧНЫЕ ЧАСТИ (ПОЛНАЯ ДЕТАЛИЗАЦИЯ)
        # ====================================================================
        tabular_sections = obj.get('tabular_sections', [])
        
        if tabular_sections:
            output.append(f"## 📊 Табличные части ({len(tabular_sections)})")
            output.append("")
            
            for ts_idx, ts in enumerate(tabular_sections, 1):
                ts_name = ts.get('Имя', ts.get('name', ''))
                ts_synonym = ts.get('Синоним', ts.get('synonym', ts_name))
                ts_comment = ts.get('Комментарий', ts.get('comment', ''))
                ts_attributes = ts.get('Реквизиты', ts.get('attributes', []))
                
                # Заголовок табличной части
                ts_table = storage_parts.get(f"ТабличнаяЧасть.{ts_name}")
                output.append(f"### {ts_idx}. {ts_name}" + (f" · `{ts_table}`" if ts_table else ""))
                
                if ts_synonym and ts_synonym != ts_name:
                    output.append(f"**Синоним:** {ts_synonym}")
                
                if ts_comment:
                    output.append(f"**Комментарий:** {ts_comment}")
                
                output.append("")
                
                # Реквизиты табличной части
                if ts_attributes:
                    output.append(f"**Реквизиты табличной части ({len(ts_attributes)}):**")
                    output.append("")
                    
                    for attr_idx, ts_attr in enumerate(ts_attributes, 1):
                        ts_attr_name = ts_attr.get('Имя', ts_attr.get('name', ''))
                        ts_attr_synonym = ts_attr.get('Синоним', ts_attr.get('synonym', ts_attr_name))
                        ts_attr_type = ts_attr.get('Тип', ts_attr.get('type', ''))
                        ts_attr_comment = ts_attr.get('Комментарий', ts_attr.get('comment', ''))
                        
                        output.append(f"{attr_idx}. **{ts_attr_name}** ({ts_attr_synonym}) — {ts_attr_type}"
                                      f"{_field_flags(ts_attr)}{_storage_col('Реквизит', ts_attr_name, ts_name)}")
                        
                        if ts_attr_comment:
                            output.append(f"   {ts_attr_comment}")
                        
                        output.append("")
                else:
                    output.append("_Реквизиты отсутствуют_")
                    output.append("")
        
        # ====================================================================
        # ИНФОРМАЦИЯ О КОДЕ
        # ====================================================================
        has_modules = obj.get('has_modules', False)
        modules_count = obj.get('modules_count', 0)
        total_code_lines = obj.get('total_code_lines', 0)
        modules = obj.get('modules', [])
        
        if has_modules and modules_count > 0:
            output.append("## 💻 Код")
            output.append("")
            output.append(f"**Модулей:** {modules_count}")
            output.append(f"**Всего строк кода:** {total_code_lines}")
            output.append("")
            
            if modules:
                output.append("**Модули:**")
                for module in modules:
                    module_name = module.get('name', module.get('type', 'Unknown'))
                    module_lines = module.get('lines', 0)
                    output.append(f"- {module_name} ({module_lines} строк)")
                
                output.append("")
                output.append("💡 _Используйте `get_module_full_code()` или `list_object_modules()` для просмотра кода_")
        
        # ====================================================================
        # МЕТАДАННЫЕ ДЛЯ СТАТИСТИКИ
        # ====================================================================
        metadata = obj.get('metadata', {})
        
        if metadata:
            flags = []
            
            if metadata.get('is_hierarchical'):
                flags.append("🌳 Иерархический")
            
            if metadata.get('has_owner'):
                flags.append("👤 Подчинён владельцу")
            
            if metadata.get('has_tabular_sections'):
                ts_count = metadata.get('tabular_sections_count', 0)
                flags.append(f"📊 Табличных частей: {ts_count}")
            
            if flags:
                output.append("")
                output.append("---")
                output.append("")
                output.append(" • ".join(flags))

        # Макеты - из выгрузки (структура: get_template_structure)
        try:
            _, obj_paths = config_files.object_paths(f"{object_type}.{object_name}")
            templates = template_tools.list_templates(config_files.safe_path(obj_paths[1]) / "Templates")
        except Exception:
            templates = []
        if templates:
            output += ["", f"## 🧾 Макеты ({len(templates)})", ""]
            output += [f"- {t['name']} ({template_tools.TEMPLATE_TYPES.get(t['type'], t['type'])})" for t in templates]
            output += ["", f"💡 Структура макета (области, параметры, расшифровка, СКД): "
                           f"get_template_structure(\"{object_type}\", \"{object_name}\", \"<Макет>\")"]

        if object_type == "Интерфейс":
            output += [""] + _interface_menu_lines(object_name)

        return "\n".join(output)

    except Exception as e:
        logger.error(f"Ошибка получения метаданных объекта {object_type}.{object_name}: {e}")
        import traceback
        return f"❌ Ошибка получения метаданных: {str(e)}\n\n```\n{traceback.format_exc()}\n```"

# Обработчики событий модулей объектов/менеджеров/наборов записей - вызываются платформой
PLATFORM_EVENT_HANDLERS = {
    "ПередЗаписью", "ПриЗаписи", "ПередУдалением", "ПриКопировании", "ОбработкаЗаполнения",
    "ОбработкаПроверкиЗаполнения", "ОбработкаПроведения", "ОбработкаУдаленияПроведения",
    "ПриУстановкеНовогоНомера", "ПриУстановкеНовогоКода", "ОбработкаПолученияДанныхВыбора",
    "ОбработкаПолученияПредставления", "ОбработкаПолученияПолейПредставления",
    "ОбработкаПолученияФормы", "ОбработкаПолученияДанныхВыбораНаСервере", "ПриЧтенииПредставленийНаСервере",
    "ПриСозданииНаСервере", "ПриОткрытии", "ПередЗакрытием", "ПриЗакрытии", "ОбработкаОповещения",
    "ПередЗаписьюНаСервере", "ПриЗаписиНаСервере", "ПослеЗаписиНаСервере", "ПослеЗаписи",
    "ПриЧтенииНаСервере", "ОбработкаВыбора", "ОбработкаКоманды", "ПриНачалеРаботыСистемы",
    "ПриЗавершенииРаботыСистемы", "ПередНачаломРаботыСистемы", "ПередЗавершениемРаботыСистемы",
    "ПриКомпоновкеРезультата", "ПриЗагрузкеДанныхИзНастроекНаСервере", "ПередЗагрузкойДанныхИзНастроекНаСервере",
    # модули сеанса, приложения, внешнего соединения
    "УстановкаПараметровСеанса", "ОбработкаВнешнегоСобытия", "ОбработкаОтображенияОшибки",
    "ОбработкаЗапускаКлиентскогоПриложения", "ОбработкаОшибкиВыполненияНаСервере",
    # модуль менеджера
    "ОбработкаПолученияСпискаПредставлений", "ПриПолученииДанныхВыбораИзСписка",
    # модули объектов прочих видов: планы обмена, бизнес-процессы, задачи, план счетов, регистры
    "ПриОтправкеДанныхПодчиненному", "ПриОтправкеДанныхГлавному", "ПриПолученииДанныхОтПодчиненного",
    "ПриПолученииДанныхОтГлавного", "ПриКонфликтеДанных",
    "ПередСтартом", "ПриСтарте", "ПриЗавершении", "ПередСозданиемЗадач", "ПриСозданииЗадач",
    "ПередВыполнением", "ПриВыполнении", "ПередВыполнениемИнтерактивно", "ПриВыполненииИнтерактивно",
    "ПередСтартомИнтерактивно", "ПриСтартеИнтерактивно", "ОбработкаПроверкиУсловия",
    "ПриФормированииОтложенногоПроведения",
    # события форм (управляемых и обычных), которые не совпадают с событиями объектов
    "ОбработкаПроверкиЗаполненияНаСервере", "ПриСохраненииДанныхВНастройкахНаСервере",
    "ОбработкаАктивизацииОбъекта", "ВнешнееСобытие", "ОбработкаЗаписиНового", "ОбработкаЗаписиНовогоОбъекта",
    "ПриИзмененииПараметров", "ОбработкаНавигационнойСсылки", "ПриПовторномОткрытии", "ПередОткрытием",
    "ОбновлениеОтображения",
}

INDEXED_VALUES = ("Индексировать", "Индексировать с доп. упорядочиванием", "Index", "IndexWithAdditionalOrder")


def _is_indexed_field(field: Dict[str, Any]) -> bool:
    """Поле (реквизит/измерение/ресурс) с включённым свойством «Индексирование»."""
    return field.get('Индексирование', field.get('indexing')) in INDEXED_VALUES


def _field_flags(field: Dict[str, Any]) -> str:
    """Краткие признаки поля для вывода: индексирование, проверка заполнения, ведущее, основной отбор."""
    flags = []
    indexing = field.get('Индексирование', field.get('indexing'))
    if indexing in INDEXED_VALUES:
        flags.append("индекс" + (" с доп. упорядочиванием" if "упорядоч" in indexing or "Additional" in indexing else ""))
    if field.get('ПроверкаЗаполнения', field.get('fill_checking')) in ("Выдавать ошибку", "ShowError"):
        flags.append("обязательное")
    if field.get('Ведущее', field.get('master')):
        flags.append("ведущее")
    if field.get('ОсновнойОтбор', field.get('main_filter')):
        flags.append("основной отбор")
    return f" [{'; '.join(flags)}]" if flags else ""


def get_object_by_name(object_type: str, object_name: str) -> Dict[str, Any]:
    """Получение объекта по типу и имени"""
    try:
        results = qdrant_client.scroll(
            collection_name=COLLECTION_OBJECTS,
            scroll_filter=Filter(must=[
                FieldCondition(key="object_type", match=MatchValue(value=object_type)),
                FieldCondition(key="object_name", match=MatchValue(value=object_name))
            ]),
            limit=1,
            with_payload=True,
            with_vectors=False  # Не запрашиваем векторы
        )
        
        return results[0][0].payload if results[0] else None
    except Exception as e:
        logger.error(f"Ошибка получения объекта {object_type}.{object_name}: {e}")
        return None


def get_modules_by_object(object_type: str, object_name: str) -> List[Dict[str, Any]]:
    """Получение всех модулей объекта"""
    try:
        results = qdrant_client.scroll(
            collection_name=COLLECTION_MODULES,
            scroll_filter=Filter(must=[
                FieldCondition(key="object_type", match=MatchValue(value=object_type)),
                FieldCondition(key="object_name", match=MatchValue(value=object_name))
            ]),
            limit=100,
            with_payload=True,
            with_vectors=False  # Не запрашиваем векторы
        )
        
        return [point.payload for point in results[0]] if results[0] else []
    except Exception as e:
        logger.error(f"Ошибка получения модулей для {object_type}.{object_name}: {e}")
        return []

@tool
def search_by_structure(
    attribute_name: str | None = None,
    attribute_type: str | None = None,
    tabular_section_name: str | None = None,
    object_type: str | None = None,
    search_in: Literal["attributes", "tabular_sections", "resources", "dimensions", "all"] = "all",
    limit: int = 20,
    indexed: bool | None = None
) -> str:
    """
    Поиск объектов конфигурации по структуре (реквизиты, табличные части, типы данных, индексирование).

    Позволяет найти объекты, которые:
    - Содержат реквизит с определённым именем или типом
    - Имеют табличную часть с определённым именем
    - Используют определённый тип данных
    - Имеют ресурсы или измерения (для регистров)
    - Имеют индексируемые поля (свойство «Индексирование»)

    Args:
        attribute_name: Имя реквизита/ресурса/измерения (частичное совпадение, case-insensitive)
        attribute_type: Тип данных (точное совпадение одного из типов, например "Справочник.Контрагенты")
        tabular_section_name: Имя табличной части (частичное совпадение); с ним реквизиты ищутся только в таких ТЧ
        object_type: Фильтр по типу объекта (Справочник, Документ, РегистрСведений и т.д.)
        search_in: Где искать (attributes, tabular_sections, resources, dimensions, all)
        limit: Максимальное количество результатов
        indexed: True - только индексируемые поля (результат сортируется по их количеству, по убыванию),
                 False - только неиндексируемые. Можно использовать без других критериев.
    
    Returns:
        Отформатированный список найденных объектов с указанием найденных элементов
    
    Examples:
        # Найти все объекты с реквизитом "ИНН"
        search_by_structure(attribute_name="ИНН")
        
        # Найти справочники с реквизитом типа "Справочник.Контрагенты"
        search_by_structure(attribute_type="Справочник.Контрагенты", object_type="Справочник")
        
        # Найти объекты с табличной частью "Товары"
        search_by_structure(tabular_section_name="Товары")
        
        # Найти документы с реквизитом "Контрагент" типа "Справочник.Контрагенты"
        search_by_structure(
            attribute_name="Контрагент",
            attribute_type="Справочник.Контрагенты",
            object_type="Документ"
        )

        # Топ-5 регистров сведений по количеству индексируемых полей
        search_by_structure(object_type="РегистрСведений", indexed=True, limit=5)
    """
    try:
        # Проверка входных параметров
        if not attribute_name and not attribute_type and not tabular_section_name and indexed is None:
            return ("❌ Укажите хотя бы один критерий поиска: attribute_name, attribute_type, "
                    "tabular_section_name или indexed")

        # Подготовка фильтра по типу объекта
        scroll_filter_conditions = []
        if object_type:
            scroll_filter_conditions.append(
                FieldCondition(key="object_type", match=MatchValue(value=object_type))
            )

        scroll_filter = Filter(must=scroll_filter_conditions) if scroll_filter_conditions else None

        def iter_objects():
            """Постраничный обход объектов (без загрузки всей коллекции в память)."""
            offset = None
            while True:
                points, next_offset = qdrant_client.scroll(
                    collection_name=COLLECTION_OBJECTS,
                    scroll_filter=scroll_filter,
                    limit=200,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False
                )
                yield from points
                if not points or next_offset is None:
                    break
                offset = next_offset

        def type_matches(field_type: str) -> bool:
            # Составной тип хранится строкой "Тип1, Тип2" - сравниваем каждый тип отдельно
            return not attribute_type or attribute_type in [t.strip() for t in field_type.split(",")]

        def indexing_matches(field: Dict[str, Any]) -> bool:
            return indexed is None or _is_indexed_field(field) == indexed


        # Фильтрация объектов по критериям
        matched_objects = []

        for point in iter_objects():
            obj = point.payload
            matches = []  # Список найденных совпадений в этом объекте
            
            # Нормализация имён для поиска (case-insensitive)
            search_attr_name = attribute_name.lower() if attribute_name else None
            search_ts_name = tabular_section_name.lower() if tabular_section_name else None
            
            # ================================================================
            # ПОИСК В РЕКВИЗИТАХ
            # ================================================================
            # Задано имя табличной части - ищем только в ней (реквизиты шапки, ресурсы и измерения не подходят)
            if search_in in ["attributes", "all"] and not search_ts_name:
                attributes = obj.get('attributes', [])
                
                for attr in attributes:
                    attr_name = attr.get('Имя', attr.get('name', ''))
                    attr_synonym = attr.get('Синоним', attr.get('synonym', attr_name))
                    attr_type = attr.get('Тип', attr.get('type', ''))
                    attr_comment = attr.get('Комментарий', attr.get('comment', ''))
                    
                    # Проверка совпадения по имени (частичное, case-insensitive)
                    name_match = (not search_attr_name or 
                                 search_attr_name in attr_name.lower())
                    
                    # Проверка совпадения по типу (точное)
                    type_match = type_matches(attr_type)
                    
                    # Логика AND: оба условия должны выполняться
                    if name_match and type_match and indexing_matches(attr):
                        matches.append({
                            "location": "Реквизит",
                            "name": attr_name,
                            "synonym": attr_synonym,
                            "type": attr_type,
                            "comment": attr_comment,
                            "flags": _field_flags(attr)
                        })
            
            # ================================================================
            # ПОИСК В ТАБЛИЧНЫХ ЧАСТЯХ
            # ================================================================
            if search_in in ["tabular_sections", "all"]:
                tabular_sections = obj.get('tabular_sections', [])
                
                for ts in tabular_sections:
                    ts_name = ts.get('Имя', ts.get('name', ''))
                    ts_synonym = ts.get('Синоним', ts.get('synonym', ts_name))
                    
                    if search_ts_name and search_ts_name not in ts_name.lower():
                        continue

                    # Сама табличная часть по имени - если других критериев нет
                    attr_criteria = attribute_name or attribute_type or indexed is not None
                    if search_ts_name and not attr_criteria:
                        matches.append({
                            "location": "Табличная часть",
                            "name": ts_name,
                            "synonym": ts_synonym,
                            "type": "",
                            "comment": ""
                        })
                    
                    # Поиск реквизитов внутри табличной части
                    if attr_criteria:
                        ts_attributes = ts.get('Реквизиты', ts.get('attributes', []))
                        
                        for ts_attr in ts_attributes:
                            ts_attr_name = ts_attr.get('Имя', ts_attr.get('name', ''))
                            ts_attr_synonym = ts_attr.get('Синоним', ts_attr.get('synonym', ts_attr_name))
                            ts_attr_type = ts_attr.get('Тип', ts_attr.get('type', ''))
                            
                            name_match = (not search_attr_name or 
                                         search_attr_name in ts_attr_name.lower())
                            type_match = type_matches(ts_attr_type)
                            
                            if name_match and type_match and indexing_matches(ts_attr):
                                matches.append({
                                    "location": f"ТЧ {ts_name} → Реквизит",
                                    "name": ts_attr_name,
                                    "synonym": ts_attr_synonym,
                                    "type": ts_attr_type,
                                    "comment": "",
                                    "flags": _field_flags(ts_attr)
                                })
            
            # ================================================================
            # ПОИСК В РЕСУРСАХ (для регистров)
            # ================================================================
            if search_in in ["resources", "all"] and not search_ts_name:
                register_info = obj.get('register_info', {})
                resources = register_info.get('resources', [])
                
                for res in resources:
                    res_name = res.get('Имя', res.get('name', ''))
                    res_synonym = res.get('Синоним', res.get('synonym', res_name))
                    res_type = res.get('Тип', res.get('type', ''))
                    res_comment = res.get('Комментарий', res.get('comment', ''))
                    
                    name_match = (not search_attr_name or 
                                 search_attr_name in res_name.lower())
                    type_match = type_matches(res_type)
                    
                    if name_match and type_match and indexing_matches(res):
                        matches.append({
                            "location": "Ресурс",
                            "name": res_name,
                            "synonym": res_synonym,
                            "type": res_type,
                            "comment": res_comment,
                            "flags": _field_flags(res)
                        })
            
            # ================================================================
            # ПОИСК В ИЗМЕРЕНИЯХ (для регистров)
            # ================================================================
            if search_in in ["dimensions", "all"] and not search_ts_name:
                register_info = obj.get('register_info', {})
                dimensions = register_info.get('dimensions', [])
                
                for dim in dimensions:
                    dim_name = dim.get('Имя', dim.get('name', ''))
                    dim_synonym = dim.get('Синоним', dim.get('synonym', dim_name))
                    dim_type = dim.get('Тип', dim.get('type', ''))
                    dim_comment = dim.get('Комментарий', dim.get('comment', ''))
                    
                    name_match = (not search_attr_name or 
                                 search_attr_name in dim_name.lower())
                    type_match = type_matches(dim_type)
                    
                    if name_match and type_match and indexing_matches(dim):
                        matches.append({
                            "location": "Измерение",
                            "name": dim_name,
                            "synonym": dim_synonym,
                            "type": dim_type,
                            "comment": dim_comment,
                            "flags": _field_flags(dim)
                        })
            
            # Если нашли совпадения - добавляем объект в результаты
            if matches:
                matched_objects.append({
                    "object": obj,
                    "matches": matches
                })
        
        # Для поиска по индексированию - сначала объекты с наибольшим числом совпадений
        if indexed:
            matched_objects.sort(key=lambda item: len(item["matches"]), reverse=True)
        
        total_matched = len(matched_objects)
        
        # Ограничиваем количество результатов
        matched_objects = matched_objects[:limit]
        
        # ====================================================================
        # ФОРМИРОВАНИЕ ВЫВОДА
        # ====================================================================
        if not matched_objects:
            search_criteria = []
            if attribute_name:
                search_criteria.append(f'имя содержит "{attribute_name}"')
            if attribute_type:
                search_criteria.append(f'тип "{attribute_type}"')
            if tabular_section_name:
                search_criteria.append(f'табличная часть "{tabular_section_name}"')
            if indexed is not None:
                search_criteria.append("индексируемые поля" if indexed else "неиндексируемые поля")
            
            criteria_text = ", ".join(search_criteria)
            
            return f"❌ Объекты не найдены по критериям: {criteria_text}\n\n💡 Попробуйте:\n- Проверить написание\n- Использовать более общие критерии\n- Убрать фильтр по типу объекта"
        
        output = []
        
        # Заголовок
        search_desc = []
        if attribute_name:
            search_desc.append(f'имя содержит "{attribute_name}"')
        if attribute_type:
            search_desc.append(f'тип "{attribute_type}"')
        if tabular_section_name:
            search_desc.append(f'табличная часть "{tabular_section_name}"')
        if indexed is not None:
            search_desc.append("индексируемые поля" if indexed else "неиндексируемые поля")
        
        search_text = ", ".join(search_desc)
        
        output.append(f"Найдено {total_matched} объект(ов) по критериям: {search_text}"
                      + (f" (показано {len(matched_objects)})" if total_matched > len(matched_objects) else ""))
        output.append("")
        
        # Эмодзи для типов
        emoji_map = {
            "Справочник": "📁",
            "Документ": "📄",
            "РегистрСведений": "📊",
            "РегистрНакопления": "📈",
            "Обработка": "⚙️",
            "Отчет": "📋",
            "ОбщийМодуль": "🔧",
            "Перечисление": "📑"
        }
        
        # Вывод результатов
        for idx, item in enumerate(matched_objects, 1):
            obj = item["object"]
            matches = item["matches"]
            
            obj_type = obj.get('object_type', '')
            obj_name = obj.get('object_name', '')
            friendly_name = obj.get('friendly_name', obj_name)
            
            emoji = emoji_map.get(obj_type, "📦")
            
            output.append(f"{idx}. {emoji} **{obj_type}.{obj_name}**"
                          + (f" — индексируемых полей: {len(matches)}" if indexed else ""))

            if friendly_name and friendly_name != obj_name:
                output.append(f"   _Синоним: {friendly_name}_")
            
            output.append("")
            output.append("   **Найденные элементы:**")
            
            # Группируем совпадения по location для красивого вывода
            for match in matches[:10]:  # Ограничиваем 10 элементами на объект
                location = match["location"]
                name = match["name"]
                synonym = match["synonym"]
                match_type = match["type"]
                comment = match["comment"]
                flags = match.get("flags", "")
                
                # Формируем строку вывода
                if synonym and synonym != name:
                    name_display = f"{name} ({synonym})"
                else:
                    name_display = name
                
                if match_type:
                    output.append(f"   - {location}: **{name_display}** — {match_type}{flags}")
                else:
                    output.append(f"   - {location}: **{name_display}**{flags}")
                
                if comment:
                    output.append(f"     _{comment}_")
            
            # Если совпадений больше 10 - показываем количество
            if len(matches) > 10:
                output.append(f"   - ... и ещё {len(matches) - 10} элемент(ов)")
            
            output.append("")
            
            # Дополнительная статистика
            metadata = obj.get('metadata', {})
            stats = []
            
            attrs_count = metadata.get('attributes_count', 0)
            if attrs_count:
                stats.append(f"Реквизитов: {attrs_count}")
            
            ts_count = metadata.get('tabular_sections_count', 0)
            if ts_count:
                stats.append(f"ТЧ: {ts_count}")
            
            modules_count = obj.get('modules_count', 0)
            if modules_count:
                stats.append(f"Модулей: {modules_count}")
            
            if stats:
                output.append(f"   _{', '.join(stats)}_")
                output.append("")
        
        # Подсказка
        output.append("---")
        output.append("")
        
        output.append("💡 **Подсказки:**")
        output.append("- Используйте `get_object_metadata(тип, имя)` для просмотра полной структуры")
        output.append("- Для просмотра кода: `list_object_modules(тип, имя)`")
        
        return "\n".join(output)
        
    except Exception as e:
        logger.error(f"Ошибка поиска по структуре: {e}")
        import traceback
        return f"❌ Ошибка поиска: {str(e)}\n\n```\n{traceback.format_exc()}\n```"

@tool
def search_by_relationship(
    relationship_type: Literal["owners", "based_on", "register_records", "any"],
    target_object: str,
    object_type: str | None = None,
    limit: int = 20
) -> str:
    """
    Поиск объектов конфигурации по связям с другими объектами.
    
    Позволяет найти объекты, которые:
    - Имеют определённого владельца (owners)
    - Основаны на определённом объекте (based_on)
    - Создают движения по определённому регистру (register_records)
    - Имеют любую связь с указанным объектом (any)
    
    Args:
        relationship_type: Тип связи для поиска
            - "owners": владельцы справочников
            - "based_on": документы/справочники, на основе которых создаётся объект
            - "register_records": регистры, по которым создаются движения
            - "any": любой тип связи
        target_object: Искомый объект (можно указать с типом или без)
            Примеры: "Контрагенты", "Справочник.Контрагенты", "ОстаткиТоваров"
        object_type: Фильтр по типу искомых объектов (Справочник, Документ и т.д.)
        limit: Максимальное количество результатов
    
    Returns:
        Отформатированный список объектов с указанием их связей
    
    Examples:
        # Найти документы, создающие движения по регистру "ОстаткиТоваров"
        search_by_relationship("register_records", "ОстаткиТоваров")
        
        # Найти справочники с владельцем "Организации"
        search_by_relationship("owners", "Справочник.Организации", object_type="Справочник")
        
        # Найти что основано на документе "Заказ"
        search_by_relationship("based_on", "Документ.Заказ")
        
        # Найти все объекты, связанные с "Контрагенты"
        search_by_relationship("any", "Контрагенты")
    """
    limit = max(1, int(limit or 20))
    try:
        # Подготовка фильтра по типу объекта
        scroll_filter_conditions = []
        if object_type:
            scroll_filter_conditions.append(
                FieldCondition(key="object_type", match=MatchValue(value=object_type))
            )
        
        scroll_filter = Filter(must=scroll_filter_conditions) if scroll_filter_conditions else None
        
        # Все объекты (без лимита: связи не индексированы, неполный обход давал ложное «не найдено»);
        # только лёгкие поля - полный payload берётся лишь для показанных объектов
        all_objects = _scroll_all(COLLECTION_OBJECTS, ["object_type", "object_name", "relationships"],
                                  scroll_filter)

        # ================================================================
        # НОРМАЛИЗАЦИЯ ЦЕЛЕВОГО ОБЪЕКТА
        # ================================================================
        # Поддержка гибкого поиска: "Контрагенты" → "Справочник.Контрагенты"
        target_normalized = target_object.strip()
        target_lower = target_normalized.lower()
        
        # Функция проверки совпадения (гибкая)
        def matches_target(value: str) -> bool:
            """Проверяет, совпадает ли значение с целевым объектом"""
            if not value:
                return False
            
            value_lower = value.lower()
            
            # Точное совпадение
            if value_lower == target_lower:
                return True
            
            # Совпадение без типа (если в target не указан тип)
            # "Контрагенты" совпадает с "Справочник.Контрагенты"
            if '.' not in target_normalized:
                if value_lower.endswith('.' + target_lower):
                    return True
                # Частичное совпадение в имени после точки
                if '.' in value_lower:
                    name_part = value_lower.split('.')[-1]
                    if target_lower in name_part:
                        return True
            
            # Частичное совпадение
            if target_lower in value_lower:
                return True
            
            return False
        
        # ================================================================
        # ФИЛЬТРАЦИЯ ОБЪЕКТОВ ПО СВЯЗЯМ
        # ================================================================
        matched_objects = []
        
        for point in all_objects:
            obj = point.payload
            relationships = obj.get('relationships', {})
            
            # Получаем все связи
            owners = relationships.get('owners', [])
            based_on = relationships.get('based_on', [])
            register_records = relationships.get('register_records', [])
            
            # Проверяем совпадение по типу связи
            found = False
            
            if relationship_type == "owners" or relationship_type == "any":
                for owner in owners:
                    if matches_target(owner):
                        found = True
                        break
            
            if relationship_type == "based_on" or relationship_type == "any":
                for base in based_on:
                    if matches_target(base):
                        found = True
                        break
            
            if relationship_type == "register_records" or relationship_type == "any":
                for register in register_records:
                    if matches_target(register):
                        found = True
                        break
            
            if found:
                matched_objects.append({
                    "object": obj,
                    "relationships": {
                        "owners": owners,
                        "based_on": based_on,
                        "register_records": register_records
                    }
                })
        
        # Ограничиваем количество результатов (полный счёт - в заголовке и маркере обрезки)
        total_matched = len(matched_objects)
        matched_objects = matched_objects[:limit]
        for item in matched_objects:
            item["object"] = get_object_by_name(item["object"].get("object_type"),
                                                item["object"].get("object_name")) or item["object"]

        # ====================================================================
        # ФОРМИРОВАНИЕ ВЫВОДА
        # ====================================================================
        if not matched_objects:
            type_name_map = {
                "owners": "владельцем",
                "based_on": "основанием",
                "register_records": "движениями по регистру",
                "any": "связями с"
            }
            
            type_text = type_name_map.get(relationship_type, "связями")
            
            return f'❌ Объекты не найдены с {type_text} "{target_object}"\n\n💡 Попробуйте:\n- Проверить написание объекта\n- Указать полное имя с типом (например, "Справочник.Контрагенты")\n- Использовать relationship_type="any" для поиска любых связей'
        
        output = []
        
        # Заголовок
        type_description_map = {
            "owners": f'владельцем "{target_object}"',
            "based_on": f'основанием "{target_object}"',
            "register_records": f'движениями по регистру "{target_object}"',
            "any": f'связями с "{target_object}"'
        }
        
        header_text = type_description_map.get(relationship_type, f'связями с "{target_object}"')
        output.append(f"Найдено {total_matched} объект(ов) с {header_text}"
                      + (f", показано {len(matched_objects)}" if total_matched > len(matched_objects) else "")
                      + ":")
        output.append("")
        
        # Эмодзи для типов
        emoji_map = {
            "Справочник": "📁",
            "Документ": "📄",
            "РегистрСведений": "📊",
            "РегистрНакопления": "📈",
            "Обработка": "⚙️",
            "Отчет": "📋",
            "ОбщийМодуль": "🔧",
            "Перечисление": "📑"
        }
        
        # Вывод результатов
        for idx, item in enumerate(matched_objects, 1):
            obj = item["object"]
            rels = item["relationships"]
            
            obj_type = obj.get('object_type', '')
            obj_name = obj.get('object_name', '')
            friendly_name = obj.get('friendly_name', obj_name)
            
            emoji = emoji_map.get(obj_type, "📦")
            
            output.append(f"{idx}. {emoji} **{obj_type}.{obj_name}**")
            
            if friendly_name and friendly_name != obj_name:
                output.append(f"   _Синоним: {friendly_name}_")
            
            output.append("")
            
            # Показываем ВСЕ связи объекта (для контекста)
            output.append("   **Связи:**")
            
            if rels["owners"]:
                output.append(f"   - **Владельцы:** {', '.join(rels['owners'])}")
            
            if rels["based_on"]:
                output.append(f"   - **Основан на:** {', '.join(rels['based_on'])}")
            
            if rels["register_records"]:
                # Если много регистров - ограничиваем вывод
                registers = rels["register_records"]
                if len(registers) <= 5:
                    output.append(f"   - **Движения:** {', '.join(registers)}")
                else:
                    first_five = ', '.join(registers[:5])
                    output.append(f"   - **Движения:** {first_five}, ... и ещё {len(registers) - 5}")
            
            # Если нет связей вообще
            if not rels["owners"] and not rels["based_on"] and not rels["register_records"]:
                output.append("   - _Связи не указаны_")
            
            output.append("")
            
            # Дополнительная информация
            stats = []
            
            # Количество реквизитов и ТЧ
            metadata = obj.get('metadata', {})
            attrs_count = metadata.get('attributes_count', 0)
            ts_count = metadata.get('tabular_sections_count', 0)
            
            if attrs_count:
                stats.append(f"Реквизитов: {attrs_count}")
            if ts_count:
                stats.append(f"ТЧ: {ts_count}")
            
            # Информация о коде
            modules_count = obj.get('modules_count', 0)
            total_lines = obj.get('total_code_lines', 0)
            
            if modules_count:
                stats.append(f"Модулей: {modules_count}")
            if total_lines:
                stats.append(f"Строк кода: {total_lines}")
            
            if stats:
                output.append(f"   _{', '.join(stats)}_")
                output.append("")
        
        # Подсказки
        output.append("---")
        output.append("")
        
        if total_matched > len(matched_objects):
            output.append(f"⚠️ обрезано: показано {len(matched_objects)} из {total_matched} - увеличьте limit "
                          f"или сузьте object_type / target_object")
            output.append("")
        
        output.append("💡 **Подсказки:**")
        output.append("- Используйте `get_object_metadata(тип, имя)` для просмотра полной структуры")
        output.append("- Для просмотра кода: `list_object_modules(тип, имя)`")
        
        # Дополнительная подсказка в зависимости от типа связи
        if relationship_type == "register_records":
            output.append("- Для просмотра структуры регистра: `get_object_metadata('РегистрНакопления', 'имя')` или `get_object_metadata('РегистрСведений', 'имя')`")
        
        return "\n".join(output)
        
    except Exception as e:
        logger.error(f"Ошибка поиска по связям: {e}")
        import traceback
        return f"❌ Ошибка поиска: {str(e)}\n\n```\n{traceback.format_exc()}\n```"


# НОВЫЙ ИНСТРУМЕНТ: Диагностика базы данных
def _index_meta_lines() -> List[str]:
    """Версия конфигурации и даты из служебной коллекции 1c_meta (этап C5) + покрытие полным текстом."""
    out = []
    try:
        if qdrant_client.collection_exists(COLLECTION_META):
            points = qdrant_client.retrieve(COLLECTION_META, ids=[1], with_payload=True)
            meta = points[0].payload if points else {}
            if meta:
                out.append(f"  Конфигурация: {meta.get('config_name') or '?'}"
                           f", версия {meta.get('config_version') or '(не задана в Configuration.xml)'}")
                for key, label in (("parsed_at", "Разбор выгрузки (парсер)"), ("loaded_at", "Загрузка в индекс"),
                                   ("code_backfilled_at", "Полный текст модулей добавлен"),
                                   ("load_mode", "Режим загрузки"), ("archive_md5", "md5 архива парсера"),
                                   ("modules_code_md5", "Отпечаток кода модулей"),
                                   ("help_pages", "Страниц справки"), ("help_languages", "Языки справки"),
                                   ("help_loaded_at", "Справка загружена")):
                    if meta.get(key):
                        out.append(f"  {label}: {meta[key]}")
        else:
            out.append(f"  ✗ {COLLECTION_META}: версия конфигурации в индексе не записана (нужен новый loader "
                       "или INIT/loader/backfill_index.py)")
        if qdrant_client.collection_exists(COLLECTION_MODULES):
            from qdrant_client.models import IsEmptyCondition, PayloadField
            total = qdrant_client.count(COLLECTION_MODULES).count
            empty = qdrant_client.count(COLLECTION_MODULES, count_filter=Filter(
                must=[IsEmptyCondition(is_empty=PayloadField(key="code"))])).count
            out.append(f"  Полный текст модулей: {total - empty} из {total}"
                       + ("" if empty == 0 else " (у остальных Перем и код вне процедур не видны)"))
    except Exception as e:
        out.append(f"  Метаданные индекса: ошибка чтения ({e})")
    out.append("  ℹ️ Сравните с configuration\\Configuration.xml и датой выгрузки.")
    return out


@tool
def diagnose_database(object_name_pattern: str | None = None) -> str:
    """Диагностика базы данных - проверка наличия данных.
    
    Используйте для проверки, что данные загружены корректно.
    
    Args:
        object_name_pattern: Паттерн для фильтрации объектов (например: "ЕУЗ")
    
    Returns:
        Статистика по базе данных и список объектов.
    """
    try:
        output = ["=== ДИАГНОСТИКА БАЗЫ ДАННЫХ ===\n"]
        
        # Статистика коллекций
        for coll_name in [COLLECTION_OBJECTS, COLLECTION_MODULES, COLLECTION_CHUNKS, COLLECTION_PROCEDURES,
                          COLLECTION_SYNTAX, COLLECTION_SQL] + ([help_tools.COLLECTION_HELP] if HELP_ENABLED else []):
            if qdrant_client.collection_exists(coll_name):
                info = qdrant_client.get_collection(coll_name)
                output.append(f"✓ {coll_name}: {info.points_count} точек")
            else:
                output.append(f"✗ {coll_name}: НЕ СУЩЕСТВУЕТ")

        # Дата загрузки индекса = максимальный last_updated (пишет лоадер в каждую точку)
        output.append("\n=== АКТУАЛЬНОСТЬ ИНДЕКСА ===\n")
        for coll_name in [COLLECTION_OBJECTS, COLLECTION_MODULES, COLLECTION_PROCEDURES]:
            try:
                if not qdrant_client.collection_exists(coll_name):
                    continue
                stamps = [p.payload.get('last_updated') for p in _scroll_all(coll_name, ['last_updated'])
                          if p.payload and p.payload.get('last_updated')]
                if stamps:
                    newest = datetime.fromtimestamp(max(stamps), tz=timezone.utc)
                    oldest = datetime.fromtimestamp(min(stamps), tz=timezone.utc)
                    output.append(f"  {coll_name}: последняя загрузка {newest:%Y-%m-%d %H:%M} UTC"
                                  + (f" (самая старая точка {oldest:%Y-%m-%d})" if oldest.date() != newest.date() else ""))
                else:
                    output.append(f"  {coll_name}: дата загрузки не записана (старый формат лоадера)")
            except Exception as e:
                output.append(f"  {coll_name}: не удалось определить дату ({e})")
        output += _index_meta_lines()
        if STORAGE_ENABLED:
            output += storage_tools.status_lines(qdrant_client)
        else:
            output.append(f"  Структуры хранения ({COLLECTION_STORAGE}) нет - объекты 1С сопоставляются с таблицами "
                          "базы только по представлениям снимка SQL (INIT/sql_loader, load_storage.py).")

        output.append("\n=== СПИСОК ОБЪЕКТОВ ===\n")

        if object_name_pattern:
            # Все объекты (постранично), фильтр по имени и синониму
            results = (_scroll_all(COLLECTION_OBJECTS,
                                   ['object_type', 'object_name', 'friendly_name', 'modules_count']),)

            # Фильтруем по паттерну (по имени объекта и по синониму)
            filtered = []
            pattern_lower = object_name_pattern.lower()
            for point in results[0]:
                payload = point.payload
                obj_name = payload.get('object_name', '')
                friendly_name = payload.get('friendly_name', '')
                
                # Ищем по имени объекта или по синониму
                if pattern_lower in obj_name.lower() or pattern_lower in friendly_name.lower():
                    filtered.append(point)
            
            if filtered:
                output.append(f"Найдено объектов с '{object_name_pattern}': {len(filtered)}\n")
                for point in filtered[:20]:
                    payload = point.payload
                    output.append(f"  • {payload['object_type']}.{payload['object_name']}")
                    output.append(f"    Синоним: {payload.get('friendly_name', 'нет')}")
                    output.append(f"    Модулей: {payload.get('modules_count', 0)}")
                    output.append("")
            else:
                output.append(f"❌ Объекты с '{object_name_pattern}' НЕ НАЙДЕНЫ")
        else:
            # Показываем первые 20 объектов
            results = qdrant_client.scroll(
                collection_name=COLLECTION_OBJECTS,
                limit=20,
                with_payload=True,
                with_vectors=False
            )
            
            total = qdrant_client.count(collection_name=COLLECTION_OBJECTS, exact=True).count
            output.append(f"Всего объектов: {total}"
                          + (f" (показаны первые {len(results[0])}; фильтр - object_name_pattern)"
                             if total > len(results[0]) else "") + "\n")
            for point in results[0]:
                payload = point.payload
                output.append(f"  • {payload['object_type']}.{payload['object_name']}")
                output.append(f"    Синоним: {payload.get('friendly_name', 'нет')}")
                output.append("")
        
        return "\n".join(output)
        
    except Exception as e:
        return f"Ошибка диагностики: {str(e)}"


@tool
def search_1c_objects(query: str, object_type: str | None = None, limit: int = DEFAULT_SEARCH_LIMIT,
                      exclude_copies: bool = False) -> str:
    """Поиск объектов конфигурации 1С по именам и описаниям.

    Используйте для поиска объектов конфигурации по их именам, синонимам или описанию.

    Args:
        query: Текст запроса для поиска объекта
        object_type: Фильтр по типу объекта (Справочник, Документ, РегистрСведений и т.д.).
            Без него не ищутся картинки, стили, интерфейсы и языки - для них укажите тип явно
        limit: Максимальное количество результатов (по умолчанию 5)
        exclude_copies: не показывать копии объектов (имя другого объекта + суффикс: X1, X_old, X_Прод,
            X_1330). По умолчанию копии показываются с пометкой «копия X» сразу после оригинала -
            копия бывает рабочей версией.
    
    Returns:
        Список найденных объектов с их модулями.
        Для получения полного кода модуля используйте get_module_full_code().
    """
    if not (query or "").strip():
        return ("❌ Пустой запрос: укажите имя, синоним или описание объекта. "
                "Перечень объектов по типам - list_metadata_objects()")
    limit = max(1, int(limit or DEFAULT_SEARCH_LIMIT))
    try:
        rank_names = {0: "точное совпадение имени", 1: "точное совпадение синонима",
                      2: "имя/синоним начинается с запроса", 3: "имя/синоним содержит запрос",
                      4: "имя/синоним содержит все слова запроса", 5: "имя/синоним содержит основы слов запроса"}

        def is_copy(otype, oname):
            return exclude_copies and _copy_of(otype, oname)

        # 1. Совпадение по имени/синониму (без учёта регистра); по основам слов - не больше половины выдачи,
        #    чтобы осталось место семантике
        name_hits, stem_hits = [], 0
        for rank, hit, info in find_objects_by_name(query, object_type, SEARCH_EXCLUDED_TYPES):
            if len(name_hits) >= limit:
                break
            if is_copy(hit['object_type'], hit['object_name']):
                continue
            if rank == 5:
                if stem_hits >= max(2, (limit + 1) // 2):
                    continue
                stem_hits += 1
            payload = get_object_by_name(hit['object_type'], hit['object_name'])
            if payload:
                name_hits.append((payload, rank_names[rank] + (f" ({info})" if info else "")))

        # 2. Семантический поиск (RRF по векторам) - добираем до limit, без дублей
        results, sem_error = [], None
        if len(name_hits) < limit:
            seen = {(p['object_type'], p['object_name']) for p, _ in name_hits}
            try:
                semantic = search_in_objects(query, object_type, limit * 2 if exclude_copies else limit,
                                             SEARCH_EXCLUDED_TYPES)
            except Exception as e:  # совпадения по имени не теряем
                semantic, sem_error = [], _semantic_unavailable("search_1c_objects", e,
                                                                "diagnose_database / search_code_text")
            for r in semantic:
                key = (r.payload.get('object_type'), r.payload.get('object_name'))
                if key not in seen and not is_copy(*key):
                    results.append((r.payload, f"семантика, ранг RRF: {r.score:.3f}"))
                    seen.add(key)
        combined = _copies_after_originals((name_hits + results)[:limit],
                                           key=lambda it: (it[0]['object_type'], it[0]['object_name']),
                                           keep=lambda it: it[1].startswith(rank_names[0]))

        if not combined and sem_error:
            return f"По имени/синониму '{query}' совпадений нет.\n{sem_error}"
        if not combined:
            return (f"По запросу '{query}' ничего не найдено.\n\n💡 Попробуйте:\n  1. Использовать diagnose_database('{query}') для проверки наличия объекта\n  2. Изменить запрос (использовать английское или русское название)\n  3. Уменьшить длину запроса"
                    + (f"\n  4. Бизнес-описание в справке конфигурации: search_help(\"{query}\")" if HELP_ENABLED else ""))

        output = [f"Найдено объектов: {len(combined)}"
                  + (f" (по имени/синониму: {len(name_hits)})" if name_hits else "") + "\n"]
        if sem_error:
            output.append(sem_error)

        for i, (payload, match_info) in enumerate(combined, 1):
            output.append(f"\n{'=' * 60}")
            output.append(f"Результат {i} ({match_info})")
            output.append(f"Объект: {payload['object_type']}.{payload['object_name']}")
            output.append(f"Синоним: {payload.get('friendly_name', '')}")
            original = _copy_of(payload['object_type'], payload['object_name'])
            if original:
                output.append(f"Копия: {payload['object_type']}.{original} (имя с суффиксом; "
                              f"может быть и рабочей версией - сверьте, какая используется)")
            if HELP_ENABLED:  # В1: назначение из справки - порядок и состав выдачи не меняются
                mark = help_tools.search_mark(qdrant_client, payload['object_type'], payload['object_name'])
                if mark:
                    output.append(mark)

            if payload.get('has_modules'):
                output.append(f"Модулей: {payload.get('modules_count', 0)}")
                output.append(f"Всего строк кода: {payload.get('total_code_lines', 0)}")
                
                modules = payload.get('modules', [])
                if modules:
                    output.append("\nМодули:")
                    for mod in modules:
                        mod_name = mod.get('name', mod.get('type', 'Unknown'))
                        output.append(f"  - {mod_name} ({mod['lines']} строк)")
        
        output.append(f"\n{'=' * 60}")
        output.append("💡 Список процедур модуля: get_module_outline(object_type, object_name, 'имя_модуля')")
        output.append("   Код модуля: get_module_full_code(object_type, object_name, 'имя_модуля')")
        first = combined[0][0] if combined else {}
        first_modules = first.get('modules') or []
        if first_modules:
            first_module = first_modules[0].get('name', first_modules[0].get('type', 'МодульОбъекта'))
            output.append(f"   Например: get_module_full_code('{first.get('object_type', '')}', "
                          f"'{first.get('object_name', '')}', '{first_module}')")
        if HELP_ENABLED and not name_hits:  # В2: совпадений по имени нет - объект ищут по бизнес-описанию
            output.append(f"📖 Совпадений по имени/синониму нет - бизнес-описание ищите в справке: "
                          f"search_help(\"{query}\")")

        return "\n".join(output)
    except Exception as e:
        return f"Ошибка поиска: {str(e)}\n\n💡 Попробуйте:\n  - diagnose_database() для проверки состояния БД\n  - Проверьте, что эмбеддинг-сервис запущен"


@tool
def search_1c_code(query: str, object_type: str | None = None, object_name: str | None = None, 
                   module_type: str | None = None, limit: int = DEFAULT_SEARCH_LIMIT) -> str:
    """Поиск в коде модулей конфигурации 1С: процедуры целиком (по их векторам) и части длинных процедур / код
    модулей без процедур; одна процедура - один результат.

    Используйте для поиска конкретных функций, процедур или фрагментов кода.

    Args:
        query: Текст для поиска в коде
        object_type: Фильтр по типу объекта (Справочник, Документ, ОбщийМодуль ...; синонимы Справочники,
            Catalog, Отчёт приводятся к имени из индекса, неизвестный тип - ошибка с перечнем допустимых)
        object_name: Фильтр по имени объекта
        module_type: Фильтр по имени модуля: МодульОбъекта, МодульМенеджера, Модуль (общий модуль),
            МодульНабораЗаписей, МодульФормы_<ИмяФормы> ... (ManagerModule, ObjectModule тоже принимаются)
        limit: Максимальное количество результатов
    
    Returns:
        Фрагменты кода с контекстом.
    """
    try:
        # 5В-A: процедуры целиком - из 1c_procedures; из 1c_code_chunks - лишь свои фрагменты (части длинных
        # процедур, модули без процедур): чанк «процедура целиком» дублирует вектор процедуры
        hits = []
        for r in search_in_procedures(query, object_type, object_name, False, limit * 3):
            if module_type and r.payload.get('module_name') != module_type:
                continue
            hits.append(("procedure", r, []))
        # Г1: части одной процедуры (окна) и одного модуля (чанки full, они перекрываются) - одной группой:
        # показывается лучшая часть, остальные - строками
        for group in search_chunk_groups(query, object_type, object_name, module_type, limit * 3,
                                         chunk_types=["procedure_window", "procedure_part", "full"], group_size=4):
            hits.append(("chunk", group[0], group[1:]))
        hits.sort(key=lambda h: -h[1].score)
        shown, seen = [], set()
        for kind, r, more in hits:
            pl = r.payload
            proc = pl.get('procedure_name')
            key = (pl.get('object_type'), pl.get('object_name'), pl.get('module_name'), proc)
            if key in seen:
                continue  # та же процедура (модуль) уже показана - целиком или другой частью
            seen.add(key)
            shown.append((kind, r, more))
            if len(shown) >= limit:
                break

        if not shown:
            return f"По запросу '{query}' в коде ничего не найдено"

        output = [f"Найдено фрагментов кода: {len(shown)}\n"]

        for i, (kind, result, more) in enumerate(shown, 1):
            payload = result.payload

            output.append(f"\n{'=' * 60}")
            output.append(f"Результат {i} (релевантность: {result.score:.3f})")
            output.append(f"Объект: {payload.get('object_type')}.{payload.get('object_name')}")
            module_display = payload.get('module_name', payload.get('module_type', 'Unknown'))
            output.append(f"Модуль: {module_display}")
            if kind == "procedure":
                output.append("Фрагмент: процедура целиком")
                procedures, functions = [], []
                entry = {"name": payload.get('procedure_name'), "is_export": payload.get('is_export')}
                (functions if payload.get('procedure_type') == "Функция" else procedures).append(entry)
                code = payload.get('full_code') or ''
            else:
                total_chunks = payload.get('total_chunks')
                chunk_number = payload.get('chunk_index', 0) + 1
                if payload.get('chunk_type') in WINDOW_CHUNK_TYPES:
                    output.append(f"Процедура: {payload.get('procedure_name')} — фрагмент: строки "
                                  f"{payload.get('start_line', 0)}-{payload.get('end_line', 0)} (часть длинной "
                                  f"процедуры; целиком — find_procedure_code)")
                else:
                    output.append(f"Чанк: {chunk_number}/{total_chunks} (модуль)" if total_chunks
                                  else f"Чанк: {chunk_number} (модуль)")
                procedures = payload.get('procedures_in_chunk', [])
                functions = payload.get('functions_in_chunk', [])
                # Лоадер пишет текст фрагмента в 'code'; 'code_chunk' - старый формат
                code = payload.get('code') or payload.get('code_chunk') or ''
            if payload.get('chunk_type') not in WINDOW_CHUNK_TYPES:
                # процедура целиком - с шапкой: рядом строка объявления; чанк модуля - только диапазон
                decl = declaration_line(code, payload.get('start_line')) if kind == "procedure" else None
                output.append(f"Строки: {payload.get('start_line', 0)}-{payload.get('end_line', 0)}"
                              + (f" (объявление - {decl})" if decl else ""))
            if more:
                ranges = sorted({(m.payload.get('start_line') or 0, m.payload.get('end_line') or 0) for m in more})
                output.append("Ещё совпадения в " + ("этой процедуре" if payload.get('procedure_name') else "этом модуле")
                              + ": строки " + ", ".join(f"{a}-{b}" for a, b in ranges))

            if procedures:
                output.append(f"\nПроцедуры ({len(procedures)}):")
                for proc in procedures:
                    export_mark = " [ЭКСПОРТ]" if proc.get('is_export') else ""
                    output.append(f"  - {proc.get('name', 'Unknown')}{export_mark}")

            if functions:
                output.append(f"\nФункции ({len(functions)}):")
                for func in functions:
                    export_mark = " [ЭКСПОРТ]" if func.get('is_export') else ""
                    output.append(f"  - {func.get('name', 'Unknown')}{export_mark}")

            if code:
                code_lines = code.split('\n')
                output.append(f"\nКод:")
                output.append("```bsl")
                output.append('\n'.join(code_lines[:40]))
                output.append("```")
                if len(code_lines) > 40:
                    first = (payload.get('start_line') or 1) + 40
                    last = (payload.get('start_line') or 1) + len(code_lines) - 1
                    output.append(f"⚠️ обрезано: показано 40 из {len(code_lines)} строк; дальше — "
                                  f"get_module_full_code('{payload.get('object_type')}', "
                                  f"'{payload.get('object_name')}', '{payload.get('module_name')}', "
                                  f"from_line={first}, to_line={last})")

        return "\n".join(output)
    except Exception as e:
        return f"Ошибка поиска: {str(e)}"


@tool
def search_1c_procedures(query: str, object_type: str | None = None, object_name: str | None = None,
                        module_type: str | None = None, limit: int = DEFAULT_SEARCH_LIMIT) -> str:
    """Поиск процедур и функций по их названию или назначению (блок «Совпадение по названию» - основы слов
    запроса в имени процедуры, далее модули по смыслу).

    Используйте для поиска конкретных процедур/функций.
    
    Этот инструмент возвращает только СПИСОК процедур и их сигнатуры.
    Для получения ПОЛНОГО КОДА используйте get_module_full_code() или find_procedure_code().

    Args:
        query: Описание или название процедуры/функции
        object_type: Фильтр по типу объекта (Справочник, Документ, ОбщийМодуль ...; синонимы Справочники,
            Catalog, Отчёт приводятся к имени из индекса, неизвестный тип - ошибка с перечнем допустимых)
        object_name: Фильтр по имени объекта
        module_type: Фильтр по имени модуля: МодульОбъекта, МодульМенеджера, Модуль (общий модуль),
            МодульНабораЗаписей, МодульФормы_<ИмяФормы> ... (ManagerModule, ObjectModule тоже принимаются)
        limit: Максимальное количество результатов
    
    Returns:
        Список модулей с процедурами, их сигнатуры и инструкции для получения кода.
    """
    try:
        # Точное совпадение имени процедуры - отдельным блоком перед семантикой
        exact_block = []
        candidate = query.strip()
        if candidate and re.fullmatch(r"[\w.]+", candidate):
            hits = find_procedures_by_name(candidate.split('.')[-1], object_type, object_name,
                                           module_name=module_type)
            if hits:
                exact_block.append(f"🎯 Точное совпадение имени ({len(hits)}):")
                for h in hits[:20]:
                    exact_block.append(f"  - {h['object_type']}.{h['object_name']} → {h['module_name']} → "
                                       f"{h['procedure_name']}")
                if len(hits) > 20:
                    exact_block.append(f"  ⚠️ обрезано: ещё {len(hits) - 20} — уточните object_type / object_name")
                exact_block.append("")

        # Слова запроса в названии процедуры (7Е-2) - отдельным блоком перед семантикой
        if not exact_block:
            lexical = lexical_procedure_search(query, object_type, object_name, limit=5)
            if module_type:
                lexical = [x for x in lexical if x[0].get("module_name") == module_type]
            if lexical:
                exact_block.append(f"🔤 Совпадение по названию ({len(lexical)}):")
                for item, _, matched in lexical:
                    exact_block.append(f"  - {item['object_type']}.{item['object_name']} → {item['module_name']} → "
                                       f"{item['procedure_name']}  ({', '.join(matched)})")
                exact_block.append("")

        # 5В-A: поиск по векторам процедур (а не по среднему вектору модуля), группировка по модулю в порядке
        # ранга; в модуле сначала найденные процедуры, потом остальные - всего до 15
        try:
            modules = _procedure_modules(query, object_type, object_name, module_type, limit)
        except Exception as e:  # блоки совпадений по имени не теряем
            sem_error = _semantic_unavailable("search_1c_procedures", e)
            return "\n".join(exact_block + [sem_error] if exact_block
                             else [f"Совпадений по имени процедуры для '{query}' нет.", sem_error])

        if not modules:
            if exact_block:
                return "\n".join(exact_block)
            return f"По запросу '{query}' процедуры не найдены"

        output = exact_block + [f"Найдено модулей с подходящими процедурами: {len(modules)}\n"]

        for i, mod in enumerate(modules, 1):
            payload = mod["module"]
            output.append(f"\n{'=' * 60}")
            output.append(f"Результат {i} (релевантность: {mod['score']:.3f})")
            output.append(f"Объект: {mod['key'][0]}.{mod['key'][1]}")
            output.append(f"Модуль: {mod['key'][2]}")
            output.append(f"Строк кода: {payload.get('lines_count', 0)}")
            for label, items in (("Процедуры", payload.get('procedures') or []),
                                 ("Функции", payload.get('functions') or [])):
                if not items:
                    continue
                ordered = ([x for x in items if x.get('name') in mod["found"]]
                           + [x for x in items if x.get('name') not in mod["found"]])
                output.append(f"\n{label} ({len(items)}):")
                for item in ordered[:15]:
                    export_mark = " [ЭКСПОРТ]" if item.get('is_export') else ""
                    window = mod.get("windows", {}).get(item.get('name'))
                    hit = (f"  ← найдено ({mod['found'][item['name']]:.3f}"
                           + (f"; фрагмент: строки {window[0]}-{window[1]}" if window else "") + ")"
                           if item.get('name') in mod["found"] else "")
                    output.append(f"  - {item.get('signature') or item.get('name')}{export_mark}{hit}")
                if len(items) > 15:
                    output.append(f"  ⚠️ обрезано: ещё {len(items) - 15} — get_module_outline('{mod['key'][0]}', "
                                  f"'{mod['key'][1]}', '{mod['key'][2]}')")

        output.append(f"\n{'=' * 60}")
        output.append("💡 Для получения полного кода процедуры используйте:")
        first = modules[0]["key"]
        output.append(f"   get_module_full_code('{first[0]}', '{first[1]}', '{first[2]}')")
        output.append("   или")
        output.append(f"   find_procedure_code('{first[0]}', '{first[1]}', 'имя_процедуры')")

        return "\n".join(output)
    except Exception as e:
        return f"Ошибка поиска: {str(e)}"


FIND_PROC_LIST_LIMIT = 20   # find_procedure_code без объекта: сколько мест показать списком


@tool
def find_procedure_code(object_type: str | None = None, object_name: str | None = None,
                        procedure_name: str | None = None, module_name: str | None = None) -> str:
    """Найти конкретную процедуру/функцию и получить её код.

    Это комбинированный инструмент для прямого получения кода процедуры.
    Используйте его когда знаете точное имя процедуры.
    Сначала ищется точное имя (без учёта регистра); если его нет - имена, содержащие подстроку.
    Объект можно не указывать: процедура ищется по имени во всей конфигурации; одно место - сразу код,
    несколько - список мест с готовыми вызовами.

    Args:
        object_type: Тип объекта (Справочник, Документ и т.д.); без него - поиск по всей конфигурации
            (если задан без object_name - только среди объектов этого вида)
        object_name: Имя объекта (Номенклатура, ЗаказПокупателя и т.д.)
        procedure_name: Название процедуры/функции (например: ПриЗаписи, ПередЗаписью) - обязательно
        module_name: Имя модуля (МодульОбъекта, МодульФормы_ФормаДокумента и т.д.) - если процедура
            с таким именем есть в нескольких модулях объекта (например, ПриОткрытии в разных формах)

    Examples:
        find_procedure_code(procedure_name="ЗаполнитьДокументПоСчету")
        find_procedure_code(object_type="Документ", object_name="Волна", procedure_name="ОбработкаПроведения")

    Returns:
        Код найденной процедуры с контекстом.
    """
    if not (procedure_name or "").strip():
        return "❌ Укажите procedure_name - имя процедуры или функции"
    if object_type and object_name:
        return _procedure_code(object_type, object_name, procedure_name, module_name)
    return _procedure_code_anywhere(procedure_name.strip(), object_type, object_name, module_name)


def _procedure_code_anywhere(procedure_name: str, object_type: str | None, object_name: str | None,
                             module_name: str | None) -> str:
    """find_procedure_code без объекта: точное имя по всей конфигурации (иначе - содержащие подстроку).
    Одно место (или один оригинал, остальные - его копии) - код; несколько - список с готовыми вызовами."""
    try:
        hits = find_procedures_by_name(procedure_name, object_type, object_name, module_name)
        partial = not hits
        if partial:
            hits = find_procedures_by_name(procedure_name, object_type, object_name, module_name, partial=True)
        scope = f" среди {object_type}" if object_type else (f" в объектах {object_name}" if object_name else "")
        if not hits:
            return (f"Процедура/функция '{procedure_name}' не найдена{scope or ' в конфигурации'}.\n"
                    f"💡 По смыслу: search_1c_procedures(\"описание\"); по тексту: "
                    f"search_code_text(\"{procedure_name}\")")
        places = list({(h["object_type"], h["object_name"], h.get("module_name") or ""): h for h in hits}.values())
        originals = [h for h in places if not _copy_of(h["object_type"], h["object_name"])]
        copies = [h for h in places if _copy_of(h["object_type"], h["object_name"])]
        exact_names = {(h.get("procedure_name") or "").lower() for h in originals}
        if len(originals) == 1 and len(exact_names) == 1:
            h = originals[0]
            out = _procedure_code(h["object_type"], h["object_name"], h["procedure_name"],
                                  h.get("module_name") or None)
            notes = []
            if partial:
                notes.append(f"⚠️ Точного совпадения для '{procedure_name}' нет - найдено имя "
                             f"{h['procedure_name']}.")
            if copies:
                notes.append("ℹ️ Та же процедура в копиях объекта: " + ", ".join(
                    f"{c['object_type']}.{c['object_name']}" for c in copies[:10])
                    + (f" … ещё {len(copies) - 10}" if len(copies) > 10 else ""))
            return "\n".join(notes + [out]) if notes else out
        shown = (originals + copies)[:FIND_PROC_LIST_LIMIT]
        head = (f"Точного совпадения для '{procedure_name}' нет; имена, содержащие подстроку"
                if partial else f"Процедура/функция '{procedure_name}'")
        out = [f"{head}{scope} - мест: {len(places)}"
               + (f" (из них в копиях объектов: {len(copies)})" if copies else "")
               + " - укажите объект и модуль:", ""]
        for h in shown:
            mark = f"  [копия {h['object_type']}.{_copy_of(h['object_type'], h['object_name'])}]" \
                if _copy_of(h["object_type"], h["object_name"]) else ""
            export = " Экспорт" if h.get("is_export") else ""
            out.append(f"- {h['object_type']}.{h['object_name']} / {h.get('module_name') or '?'}: "
                       f"{h['procedure_name']}{export}{mark}")
            out.append(f"    find_procedure_code(object_type=\"{h['object_type']}\", "
                       f"object_name=\"{h['object_name']}\", procedure_name=\"{h['procedure_name']}\""
                       + (f", module_name=\"{h['module_name']}\"" if h.get("module_name") else "") + ")")
        if len(places) > len(shown):
            out.append(f"⚠️ обрезано: показано {len(shown)} из {len(places)} - уточните object_type")
        return "\n".join(out)
    except Exception as e:
        logger.exception("find_procedure_code")
        return f"Ошибка поиска процедуры: {str(e)}"


def _procedure_code(object_type: str, object_name: str, procedure_name: str,
                    module_name: str | None = None) -> str:
    """find_procedure_code с указанным объектом."""
    try:
        modules = get_modules_by_object(object_type, object_name)

        if not modules:
            return f"Объект {object_type}.{object_name} не найден или не имеет модулей"

        if module_name:
            selected = [m for m in modules
                        if module_name in (m.get('module_name', ''), m.get('module_type', ''))]
            if not selected:
                available = ', '.join(m.get('module_name', m.get('module_type', '?')) for m in modules)
                return f"Модуль '{module_name}' не найден в {object_type}.{object_name}. Доступные модули: {available}"
            modules = selected

        needle = procedure_name.strip().lower()
        exact_items, partial_items = [], []

        for module in modules:
            for item_type, items in (('Процедура', module.get('procedures', [])),
                                     ('Функция', module.get('functions', []))):
                for proc in items:
                    proc_name = (proc.get('name') or '').lower()
                    entry = {'module': module, 'item': proc, 'type': item_type}
                    if proc_name == needle:
                        exact_items.append(entry)
                    elif needle in proc_name or (proc_name and proc_name in needle):
                        partial_items.append(entry)

        found_items = exact_items or partial_items
        partial_note = None
        if not exact_items and len(partial_items) > 3:
            # Много частичных совпадений - только список, без кода
            lines = [f"Точного совпадения для '{procedure_name}' нет. Имена, содержащие подстроку "
                     f"({len(partial_items)}):"]
            for entry in partial_items[:50]:
                m_name = entry['module'].get('module_name', entry['module'].get('module_type', '?'))
                lines.append(f"  - {m_name}: {entry['item'].get('signature') or entry['item'].get('name')}")
            lines.append("\n💡 Уточните имя процедуры.")
            return "\n".join(lines)
        if not exact_items and partial_items:
            partial_note = f"⚠️ Точного совпадения нет, показаны имена, содержащие '{procedure_name}'."

        if not found_items:
            available_procs = []
            for module in modules:
                module_display = module.get('module_name', module.get('module_type', 'Unknown'))
                for proc in module.get('procedures', []):
                    available_procs.append(f"{module_display}: {proc.get('name')}")
                for func in module.get('functions', []):
                    available_procs.append(f"{module_display}: {func.get('name')}")
            
            output = [f"Процедура/функция '{procedure_name}' не найдена в {object_type}.{object_name}"]
            if available_procs:
                output.append("\nДоступные процедуры и функции:")
                for proc in available_procs[:20]:
                    output.append(f"  - {proc}")
                if len(available_procs) > 20:
                    output.append(f"  ... и ещё {len(available_procs) - 20}")
            return "\n".join(output)
        
        output = [f"Найдено: {len(found_items)} совпадений для '{procedure_name}'\n"]
        if partial_note:
            output.append(partial_note)
        if len({id(it['module']) for it in found_items}) > 1 and not module_name:
            output.append("ℹ️ Имя встречается в нескольких модулях - для одного модуля передайте module_name.")

        for i, item in enumerate(found_items, 1):
            module = item['module']
            proc = item['item']
            
            module_display = module.get('module_name', module.get('module_type', 'Unknown'))
            
            output.append(f"\n{'=' * 60}")
            output.append(f"Результат {i}")
            output.append(f"Объект: {object_type}.{object_name}")
            output.append(f"Модуль: {module_display}")
            file_line = config_files.module_file_line(object_type, object_name, module.get('module_name') or '',
                                                      proc.get('start_line'), proc.get('end_line'))
            if file_line:
                output.append(file_line)
            output.append(f"Тип: {item['type']}")
            output.append(f"Название: {proc.get('name')}")
            output.append(f"Сигнатура: {proc.get('signature')}")
            
            if proc.get('is_export'):
                output.append("Экспортная: ДА")
            
            proc_data = get_procedure_from_collection(
                object_type, object_name, proc['name'],
                module.get('module_name') or module.get('module_type'))

            if proc_data and proc_data.get('full_code'):
                proc_code = proc_data['full_code']
                start_line = proc.get('start_line')
                end_line = proc.get('end_line')
                
                decl = declaration_line(proc_code, start_line)
                output.append(f"\nКод (строки {start_line}-{end_line}"
                              + (f", объявление - строка {decl}" if decl else "") + "):")
                output.append("```bsl")
                output.append(proc_code)
                output.append("```")
            else:
                # Процедура не найдена в COLLECTION_PROCEDURES
                output.append("\n⚠️ Код процедуры не найден в базе данных.")
                output.append("Возможно, база данных была создана старой версией загрузчика.")
                output.append("Попробуйте использовать search_procedures_direct() для поиска процедуры.")
        
        return "\n".join(output)
        
    except Exception as e:
        return f"Ошибка поиска процедуры: {str(e)}"


def _resolve_module(object_type: str, object_name: str, module_name: str):
    """Найти модуль объекта по module_name (или module_type). Возвращает (модуль, текст ошибки)."""
    modules = get_modules_by_object(object_type, object_name)
    if not modules:
        return None, f"Объект {object_type}.{object_name} не найден или не имеет модулей"
    for module in modules:
        if module_name in (module.get('module_name', ''), module.get('module_type', '')):
            return module, None
    available = ', '.join(m.get('module_name', m.get('module_type', 'Unknown')) for m in modules)
    return None, f"Модуль '{module_name}' не найден. Доступные модули: {available}"


def _module_items(module: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Процедуры и функции модуля (из payload модуля), по возрастанию start_line."""
    return sorted((module.get('procedures') or []) + (module.get('functions') or []),
                  key=lambda x: x.get('start_line') or 0)


def _format_outline(object_type: str, object_name: str, module: Dict[str, Any]) -> List[str]:
    items = _module_items(module)
    module_display = module.get('module_name', module.get('module_type', 'Unknown'))
    out = [f"Объект: {object_type}.{object_name}",
           f"Модуль: {module_display}",
           f"Строк: {module.get('lines_count', 0)}, процедур: {module.get('procedures_count', 0)}, "
           f"функций: {module.get('functions_count', 0)}"]
    file_line = config_files.module_file_line(object_type, object_name, module.get('module_name') or '')
    if file_line:
        out.insert(2, file_line)
    out += ["", "Строки | Тип | Сигнатура | Вызовов"]
    code_lines = (module.get('code') or '').split("\n") if module.get('code') else []
    for it in items:
        export_mark = " Экспорт" if it.get('is_export') else ""
        kind = "Ф" if it.get('type') == 'Функция' else "П"
        decl = declaration_line("\n".join(code_lines[(it.get('start_line') or 1) - 1:it.get('end_line') or 0]),
                                it.get('start_line')) if code_lines else None
        span = f"{it.get('start_line')}-{it.get('end_line')}" + (f" (объявл. {decl})" if decl else "")
        out.append(f"{span} | {kind} | "
                   f"{it.get('signature') or it.get('name')}{export_mark} | {len(it.get('calls_to') or [])}")
    if not items:
        out.append("(процедур и функций нет)")
    code = module.get('code')
    if code:
        outside = _outside_procedures(code.split("\n"), items)
        decl = [(n, l.strip()) for n, l in outside if re.match(r"\s*(Перем|Var)\b", l, re.I)]
        body = [(n, l) for n, l in outside if l.strip() and not l.strip().startswith(("//", "&", "#"))
                and not re.match(r"\s*(Перем|Var)\b", l, re.I)]
        if decl:
            out.append("")
            out.append(f"Переменные модуля ({len(decl)}):")
            out += [f"{n} | {text[:200]}" for n, text in decl]
        if body:
            out.append(f"Код вне процедур (основная программа): {len(body)} строк, "
                       f"строки {body[0][0]}-{body[-1][0]}")
    else:
        out.append("")
        out.append("ℹ️ Полного текста модуля в индексе нет (Перем и код вне процедур не видны) - нужна переиндексация.")
    return out


def _outside_procedures(lines: List[str], items: List[Dict[str, Any]]) -> List[tuple]:
    """[(номер строки, текст)] строк модуля вне процедур и функций."""
    inside = set()
    for it in items:
        inside.update(range(it.get('start_line') or 0, (it.get('end_line') or 0) + 1))
    return [(i, l) for i, l in enumerate(lines, 1) if i not in inside]


def _with_leading_comments(lines: List[str], start: int) -> int:
    """Номер первой строки процедуры вместе с комментарием-шапкой и директивами (&НаСервере) над ней."""
    i = start - 1
    while i - 1 >= 0 and lines[i - 1].strip().startswith(("//", "&")):
        i -= 1
    return i + 1


def declaration_line(code: str, start_line: int | None) -> int | None:
    """Номер строки объявления процедуры, если её код (с start_line) начинается с комментария-шапки, директив
    (&НаСервере) или пустых строк; иначе None. start_line и код не меняются - шапка (описание, задача,
    «Параметры:») остаётся в коде и в поиске, рядом с диапазоном только указывается строка объявления."""
    if not code or not start_line:
        return None
    for i, line in enumerate(code.split("\n")):
        s = line.strip()
        if s and not s.startswith(("//", "&")):
            return start_line + i if i else None
    return None


def _lines_label(lo, hi, code: str) -> str:
    """«строки X-Y» для пометки в коде модуля; у процедуры с шапкой - и строка объявления."""
    decl = declaration_line(code, lo)
    return f"строки {lo}-{hi}" + (f", объявление - строка {decl}" if decl else "")


def _module_text_response(object_type: str, object_name: str, module: Dict[str, Any],
                          procedures: List[str] | None, from_line: int | None, to_line: int | None) -> str:
    """get_module_full_code по полному тексту модуля (payload code): номера строк совпадают с файлом."""
    module_display = module.get('module_name', module.get('module_type', 'Unknown'))
    lines = module['code'].split("\n")
    items = _module_items(module)
    parts, selection, not_found = [], [], []
    proc_los: set = set()   # начала выбранных процедур (с шапкой) - в пометке строка объявления
    if procedures:
        if isinstance(procedures, str):
            procedures = [p.strip() for p in re.split(r"[,;]", procedures) if p.strip()]
        wanted = {p.strip().lower() for p in procedures}
        chosen = [it for it in items if (it.get('name') or '').lower() in wanted]
        found_names = {(it.get('name') or '').lower() for it in chosen}
        not_found = [p for p in procedures if p.strip().lower() not in found_names]
        for it in chosen:
            lo = _with_leading_comments(lines, it.get('start_line') or 1)
            hi = it.get('end_line') or lo
            parts.append((lo, hi, "\n".join(lines[lo - 1:hi])))
            proc_los.add(lo)
        selection.append(f"процедуры: {', '.join(procedures)}")
    if from_line is not None or to_line is not None:
        lo = max(1, from_line or 1)
        hi = min(len(lines), to_line or len(lines))
        parts.append((lo, hi, "\n".join(lines[lo - 1:hi])))
        selection.append(f"строки {lo}-{hi}")
    if not procedures and from_line is None and to_line is None:
        parts.append((1, len(lines), module['code']))

    out_head = [f"Объект: {object_type}.{object_name}", f"Модуль: {module_display}",
                f"Строк: {len(lines)} (номера строк совпадают с файлом модуля)"]
    file_line = config_files.module_file_line(object_type, object_name, module.get('module_name') or '')
    if file_line:
        out_head.insert(2, file_line)
    if not_found:
        out_head.append(f"⚠️ Нет в модуле: {', '.join(not_found)}")
    if not parts:
        return "\n".join(out_head + ["По выборке ничего не найдено.", ""] +
                         _format_outline(object_type, object_name, module))
    text = "\n\n".join(f"// [{_lines_label(lo, hi, code if lo in proc_los else '')}]\n{code}" if selection else code
                       for lo, hi, code in parts)
    if len(text) > MAX_FULL_CODE_SIZE:
        out = [f"⚠️ Код ({'; '.join(selection) or 'модуль целиком'}) занимает {len(text)} символов - "
               f"больше лимита ответа {MAX_FULL_CODE_SIZE}.",
               "Запросите часть: procedures=['Имя', ...] или from_line/to_line (см. строки в оглавлении).", ""]
        return "\n".join(out + _format_outline(object_type, object_name, module))
    head = "Код модуля, выборка (" + "; ".join(selection) + ")" if selection else "Полный текст модуля (как в файле):"
    tail = []
    if from_line is not None or to_line is not None:
        tail = _range_cut_notes(items, max(1, from_line or 1), min(len(lines), to_line or len(lines)))
    return "\n".join([head] + out_head + ["", "```bsl", text, "```"] + tail)


def _range_cut_notes(items: List[Dict[str, Any]], lo: int, hi: int) -> List[str]:
    """Заданный диапазон строк режет процедуру: где она на самом деле начинается или заканчивается.
    Это не обрезка ответа (агент получил ровно запрошенные строки) - поэтому ℹ️, а не «⚠️ обрезано» (9.4)."""
    notes = []
    for it in items:
        s, e = it.get('start_line') or 0, it.get('end_line') or 0
        if not s or not e:
            continue
        if s < lo <= e:
            notes.append(f"ℹ️ процедура шире выборки: {it.get('name')} начинается раньше - строки {s}-{e} "
                         f"(from_line={s} или procedures=['{it.get('name')}'])")
        if s <= hi < e:
            notes.append(f"ℹ️ процедура шире выборки: {it.get('name')} продолжается до строки {e} "
                         f"(to_line={e} или procedures=['{it.get('name')}'])")
    return notes


@tool
def get_module_outline(object_type: str, object_name: str, module_name: str | None = None) -> str:
    """Оглавление модуля: все процедуры и функции с сигнатурами, номерами строк, признаком Экспорт
    и количеством вызовов. Без кода - компактно даже для модулей на тысячи строк.

    Используйте ПЕРЕД get_module_full_code для больших модулей, затем берите код нужных процедур
    через get_module_full_code(procedures=[...]) / from_line-to_line или find_procedure_code.

    Args:
        object_type: Тип объекта (Справочник, Документ, ОбщийМодуль и т.д.)
        object_name: Имя объекта
        module_name: Имя модуля (МодульОбъекта, МодульМенеджера, Модуль, МодульФормы_<Форма>); без него -
            оглавление единственного модуля объекта или список модулей

    Examples:
        get_module_outline("ОбщийМодуль", "ОбщегоНазначения")
        get_module_outline("Отчет", "ОстаткиТоваров", "МодульФормы_ФормаОтчета")
    """
    try:
        if not module_name:
            modules = get_modules_by_object(object_type, object_name)
            if not modules:
                return f"Объект {object_type}.{object_name} не найден или не имеет модулей"
            if len(modules) > 1:
                out = [f"Объект {object_type}.{object_name}: модулей {len(modules)} - укажите module_name:", "",
                       "Модуль | Строк | Процедур и функций"]
                for m in sorted(modules, key=lambda m: m.get('module_name') or m.get('module_type') or ''):
                    name = m.get('module_name') or m.get('module_type') or '?'
                    procs = (m.get('procedures_count') or 0) + (m.get('functions_count') or 0)
                    out.append(f"{name} | {m.get('lines_count', '?')} | {procs}")
                first = modules[0].get('module_name') or modules[0].get('module_type')
                out += ["", f"💡 get_module_outline(\"{object_type}\", \"{object_name}\", \"{first}\")"]
                return "\n".join(out)
            module_name = modules[0].get('module_name') or modules[0].get('module_type')
        module, error = _resolve_module(object_type, object_name, module_name)
        if error:
            return error
        out = _format_outline(object_type, object_name, module)
        out.append("")
        out.append("💡 Код: get_module_full_code(..., procedures=['Имя1','Имя2']) или from_line/to_line")
        return "\n".join(out)
    except Exception as e:
        return f"Ошибка получения оглавления: {str(e)}"


@tool
def get_module_full_code(object_type: str, object_name: str, module_name: str,
                         procedures: List[str] | None = None,
                         from_line: int | None = None, to_line: int | None = None,
                         form_name: str | None = None) -> str:
    """Получить код модуля объекта конфигурации - целиком или частично.

    Код берётся из полного текста модуля в индексе - как в файле: с `Перем` модуля, кодом вне процедур и
    комментариями; номера строк совпадают с файлом. (Старый индекс без полного текста: код собирается из
    процедур, код вне процедур не виден - об этом пишет diagnose_database.)
    Если ответ не помещается (MAX_FULL_CODE_SIZE), вместо кода возвращается оглавление модуля с подсказкой -
    запросите нужные процедуры или диапазон строк.

    Args:
        object_type: Тип объекта (Справочник, Документ и т.д.)
        object_name: Имя объекта (Номенклатура, ЗаказПокупателя и т.д.)
        module_name: Имя модуля (МодульОбъекта, МодульФормы_ФормаСпискаWEB и т.д.)
        procedures: Только эти процедуры/функции (имена без учёта регистра) - вместе с комментарием над ними
        from_line: Начало диапазона строк модуля - отдаются ровно строки from_line..to_line; если диапазон
            режет процедуру, внизу `ℹ️ процедура шире выборки: <процедура> начинается раньше - строки X-Y`
            или `… продолжается до строки N` (выборка отдана полностью - это подсказка, не потеря текста)
        to_line: Конец диапазона строк модуля (не меньше from_line)
        form_name: [УСТАРЕЛО] Оставлен для обратной совместимости

    Returns:
        Код модуля (или выбранных процедур) со статистикой.

    Examples:
        get_module_full_code("Обработка", "ЗагрузкаДанных", "МодульОбъекта")
        get_module_full_code("ОбщийМодуль", "ОбщегоНазначения", "Модуль", procedures=["ЗначениеРеквизитаОбъекта"])
        get_module_full_code("ОбщийМодуль", "ОбщегоНазначения", "Модуль", from_line=2300, to_line=2381)
    """
    try:
        if from_line is not None and to_line is not None and from_line > to_line:
            return f"❌ from_line ({from_line}) больше to_line ({to_line}) - укажите диапазон по возрастанию"
        target_module, error = _resolve_module(object_type, object_name, module_name)
        if error:
            return error
        module_display = target_module.get('module_name', target_module.get('module_type', 'Unknown'))

        # Полный текст модуля в индексе (этап C1) - отдаём как в файле, с Перем и кодом вне процедур
        if target_module.get('code'):
            return _module_text_response(object_type, object_name, target_module, procedures, from_line, to_line)

        all_items = _module_items(target_module)
        if not all_items:
            return f"Модуль {module_display} не содержит процедур и функций"

        # Выборка процедур
        selection_desc = None
        selected = all_items
        not_found = []
        if procedures:
            if isinstance(procedures, str):
                procedures = [p.strip() for p in re.split(r"[,;]", procedures) if p.strip()]
            wanted = {p.strip().lower() for p in procedures}
            selected = [it for it in all_items if (it.get('name') or '').lower() in wanted]
            found_names = {(it.get('name') or '').lower() for it in selected}
            not_found = [p for p in procedures if p.strip().lower() not in found_names]
            selection_desc = f"процедуры: {', '.join(procedures)}"
        if from_line is not None or to_line is not None:
            lo = from_line if from_line is not None else 1
            hi = to_line if to_line is not None else 10 ** 9
            selected = [it for it in selected
                        if (it.get('end_line') or 0) >= lo and (it.get('start_line') or 0) <= hi]
            selection_desc = ((selection_desc + "; ") if selection_desc else "") + f"строки {lo}-{to_line or 'конец'}"

        if not selected:
            out = [f"По выборке ({selection_desc}) процедуры не найдены."]
            if not_found:
                out.append(f"Нет в модуле: {', '.join(not_found)}")
            out.append("")
            out += _format_outline(object_type, object_name, target_module)
            return "\n".join(out)

        # Код одной выборкой по модулю (а не отдельным запросом на каждую процедуру)
        code_by_key = {}
        for p in get_module_procedures(object_type, object_name, module_display):
            name_l = (p.get('procedure_name') or '').lower()
            code_by_key[(name_l, p.get('start_line'))] = p.get('full_code') or ''
            code_by_key.setdefault((name_l, None), p.get('full_code') or '')

        code_parts, missing_procedures = [], []
        for item in selected:
            name_l = (item.get('name') or '').lower()
            code = code_by_key.get((name_l, item.get('start_line'))) or code_by_key.get((name_l, None))
            if code:
                code_parts.append(f"// [{_lines_label(item.get('start_line'), item.get('end_line'), code)}]\n{code}")
            else:
                missing_procedures.append(item.get('name'))

        if not code_parts:
            return f"❌ Не удалось восстановить код модуля {module_display}. Процедуры не найдены в базе."

        full_code = '\n\n'.join(code_parts)

        # Слишком большой результат: вместо обрезки - оглавление и подсказка
        if len(full_code) > MAX_FULL_CODE_SIZE:
            out = [f"⚠️ Код ({'выборка' if selection_desc else 'модуль целиком'}) занимает {len(full_code)} символов - "
                   f"больше лимита ответа {MAX_FULL_CODE_SIZE}.",
                   "Запросите часть: procedures=['Имя', ...] или from_line/to_line (см. строки в оглавлении).",
                   ""]
            out += _format_outline(object_type, object_name, target_module)
            return "\n".join(out)

        output = []
        if selection_desc:
            output.append(f"Код модуля, выборка ({selection_desc}): {len(code_parts)} из {len(all_items)} процедур/функций")
        else:
            output.append(f"Полный код модуля (восстановлен из {len(code_parts)} процедур/функций):")
        output.append(f"Объект: {object_type}.{object_name}")
        output.append(f"Модуль: {module_display}")
        output.append(f"Строк кода: {target_module.get('lines_count', 0)}")
        output.append(f"Процедур: {target_module.get('procedures_count', 0)}")
        output.append(f"Функций: {target_module.get('functions_count', 0)}")
        output.append("ℹ️ Код вне процедур (Перем модуля, основная программа) в индексе не хранится.")

        if not_found:
            output.append(f"⚠️ Нет в модуле: {', '.join(not_found)}")
        if missing_procedures:
            output.append("")
            output.append(f"⚠️ **ВНИМАНИЕ:** Не найдены {len(missing_procedures)} процедур: {', '.join(missing_procedures[:5])}")

        output.append("")
        output.append("```bsl")
        output.append(full_code)
        output.append("```")

        return "\n".join(output)
    except Exception as e:
        return f"Ошибка получения кода: {str(e)}"


@tool
def list_metadata_objects(object_type: str | None = None, name_filter: str | None = None, limit: int = 200) -> str:
    """
    Список объектов конфигурации.
    
    Без object_type - сводка: сколько объектов каждого типа есть в конфигурации.
    С object_type - перечень объектов этого типа (имя, синоним, количество модулей).
    
    Args:
        object_type: Тип объекта (Справочник, Документ, РегистрСведений, ОбщийМодуль и т.д.)
        name_filter: Фильтр по подстроке имени или синонима (без учёта регистра)
        limit: Максимум объектов в перечне (по умолчанию 200, до 2000)
    
    Examples:
        list_metadata_objects()
        list_metadata_objects("РегистрСведений")
        list_metadata_objects("Справочник", name_filter="номенклатур")
    """
    return metadata_tools.list_metadata_objects(object_type, name_filter, limit)


@tool
def find_object_references(object_type: str, object_name: str, include_code: bool = True,
                           limit: int = 200, offset: int = 0) -> str:
    """
    Где используется объект конфигурации (для рефакторинга и анализа влияния изменений).

    Ищет:
    - в метаданных: реквизиты/измерения/ресурсы с типом объекта, владельцы, ввод на основании, движения,
      реквизиты форм (управляемых и обычных), поля и параметры СКД, источники подписок на события,
      обработчики регламентных заданий и подписок (для общего модуля);
    - в меню обычных интерфейсов (Interface.bin): пункт «Главное меню / Раздел / Пункт» → команда объекта
      (открыть обработку, отчёт, список, форму) или процедура общего модуля - откуда объект открывает пользователь;
    - в коде (include_code=True): точный поиск по тексту всех модулей, без учёта регистра:
      «Справочники.Имя», «Справочник.Имя» (код и тексты запросов), английские имена (Catalogs.Имя),
      имя таблицы SQL «Справочник_Имя» (тексты прямых SQL-запросов, с таблицами табличных частей);
      для общего модуля - «ИмяМодуля.». Ответ: процедуры по модулям с номерами строк, всего строк/процедур.

    Args:
        object_type: Тип объекта (Справочник, Документ, РегистрНакопления, ОбщийМодуль и т.д.)
        object_name: Имя объекта
        include_code: Искать обращения в коде
        limit: сколько процедур показать (полный счёт - всегда)
        offset: пропустить столько процедур (следующая страница)

    Examples:
        find_object_references("Справочник", "Номенклатура")
        find_object_references("РегистрНакопления", "ТоварыНаСкладах", include_code=False)
        find_object_references("ОбщийМодуль", "ОбщегоНазначения", limit=50, offset=50)
    """
    text = metadata_tools.find_object_references(
        object_type, object_name, include_code,
        code_search=lambda pattern: _code_search(pattern),
        code_source=_code_corpus()["source"] if include_code else "",
        limit=limit, offset=offset)
    if not text.startswith("❌"):
        # Меню интерфейсов - точка входа пользователя: сразу после заголовка
        menu = _menu_section(object_type, object_name)
        if menu:
            head, sep, tail = text.partition("\n\n")
            text = head + sep + "\n".join(menu) + "\n" + tail
    if include_code and not text.startswith("❌"):
        try:
            sql_part = _sql_object_section(object_type, object_name)
        except Exception as e:
            logger.exception("find_object_references: SQL")
            sql_part = [f"⚠️ SQL-объекты: ошибка {e}", ""]
        if sql_part:
            head, sep, tail = text.rpartition("\n💡 Код процедуры")
            text = (head + "\n" + "\n".join(sql_part) + sep + tail) if sep else text + "\n" + "\n".join(sql_part)
    return text


@tool
def list_object_modules(object_type: str, object_name: str) -> str:
    """Получить список всех модулей объекта конфигурации.

    Args:
        object_type: Тип объекта (Справочник, Документ и т.д.)
        object_name: Имя объекта
    
    Returns:
        Список модулей с их характеристиками.
    """
    try:
        obj = get_object_by_name(object_type, object_name)
        
        if not obj:
            return f"Объект {object_type}.{object_name} не найден"
        
        modules = get_modules_by_object(object_type, object_name)
        
        output = []
        output.append(f"Объект: {object_type}.{object_name}")
        output.append(f"Синоним: {obj.get('friendly_name', '')}")
        output.append(f"Всего модулей: {len(modules)}")
        output.append(f"Всего строк кода: {obj.get('total_code_lines', 0)}")
        output.append("")
        
        if not modules:
            output.append("Модули не найдены")
        else:
            for i, module in enumerate(modules, 1):
                module_display = module.get('module_name', module.get('module_type', 'Unknown'))
                output.append(f"{i}. {module_display}")
                output.append(f"   Строк: {module.get('lines_count', 0)}")
                output.append(f"   Процедур: {module.get('procedures_count', 0)}")
                output.append(f"   Функций: {module.get('functions_count', 0)}")
                
                export_methods = module.get('export_methods', [])
                if export_methods:
                    output.append(f"   Экспортных методов: {len(export_methods)}")
                
                output.append("")
        
        output.append("💡 Для получения кода модуля используйте:")
        output.append("   get_module_full_code(object_type, object_name, 'имя_модуля')")
        if modules:
            first_module = modules[0].get('module_name', modules[0].get('module_type', 'Unknown'))
            output.append(f"   Например: get_module_full_code('{object_type}', '{object_name}', '{first_module}')")
        
        return "\n".join(output)
    except Exception as e:
        return f"Ошибка: {str(e)}"


PROC_EXCERPT_LINES = 30     # search_procedures_direct: строк кода длинной процедуры
WINDOW_EXCERPT_LINES = 60   # ... и найденного фрагмента (окно ~512 токенов - обычно 20-50 строк)


def _procedure_code_excerpt(payload: Dict[str, Any], window: tuple | None = None) -> tuple:
    """Код процедуры для выдачи поиска: (текст, пометка). Короткая процедура - целиком; длинная - первые
    PROC_EXCERPT_LINES строк, а при совпадении в окне - заголовок процедуры и строки окна. Пропуски помечаются
    комментарием `// ... строки A-B пропущены`, неполный код - `⚠️ обрезано` с вызовом find_procedure_code."""
    lines = (payload.get('full_code') or '').split('\n')
    start = payload.get('start_line') or 1
    total = len(lines)
    fetch = (f"find_procedure_code('{payload.get('object_type')}', '{payload.get('object_name')}', "
             f"'{payload.get('procedure_name')}', module_name='{payload.get('module_name')}')")
    if window and window[0] and window[1]:
        a = max(window[0] - start, 0)
        b = min(window[1] - start + 1, total, a + WINDOW_EXCERPT_LINES)
        if a < b and (a > 0 or b < total):
            if a <= 1:  # окно с начала процедуры - подряд
                parts, shown = lines[:b], f"{start}-{start + b - 1}"
            else:       # строка объявления + пропуск + окно
                parts = [lines[0], f"// ... строки {start + 1}-{start + a - 1} пропущены"] + lines[a:b]
                shown = f"{start}, {start + a}-{start + b - 1}"
            if b < total:
                parts.append(f"// ... строки {start + b}-{start + total - 1} пропущены")
            return "\n".join(parts), (f"⚠️ обрезано: показаны строки {shown} из {start}-{start + total - 1} "
                                      f"(найденный фрагмент); процедура целиком — {fetch}")
    if total <= PROC_EXCERPT_LINES:
        return "\n".join(lines), ""
    text = "\n".join(lines[:PROC_EXCERPT_LINES] +
                     [f"// ... строки {start + PROC_EXCERPT_LINES}-{start + total - 1} пропущены"])
    return text, (f"⚠️ обрезано: показаны строки {start}-{start + PROC_EXCERPT_LINES - 1} из "
                  f"{start}-{start + total - 1}; процедура целиком — {fetch}")


SQL_HINT_LIMIT = 3


def _sql_objects_hint(query: str) -> List[str]:
    """9.6: SQL-объекты базы, в имени которых (или в именах таблиц, которые они пишут) есть слова запроса - внизу
    поиска процедур 1С: логика часто в SQL (выгрузка, обмен), а агент ищет только в 1С. Берутся объекты с двумя
    основами запроса и больше или с основой в имени; копии - нет. Без SQL-индекса - пусто."""
    try:
        if not sql_tools.enabled(qdrant_client):
            return []
        hits = []
        for o, _, why in lexical_sql_search(query, None, 20):
            if sql_tools.is_secondary(qdrant_client, o):
                continue
            # Читаемые таблицы не в счёт: читают «счет», «задание» сотни процедур - это шум
            stems = sum(len(part.split(":", 1)[1].split(",")) for part in why.split(";")
                        if ":" in part and not part.strip().startswith("читает"))
            if stems >= 2 or why.startswith("имя:"):
                hits.append((o, why))
            if len(hits) >= SQL_HINT_LIMIT:
                break
        if not hits:
            return []
        out = ["", f"🗄️ SQL-объекты базы по словам запроса ({len(hits)}; логика может быть в SQL):"]
        for o, why in hits:
            out.append(f"- {sql_tools.kind_label(o)} **{o['name']}** (совпадение: {why})")
        out.append(f"💡 Подробнее: search_sql_objects(\"{query}\"); текст: get_sql_object_code(\"Имя\")")
        return out
    except Exception:
        logger.exception("_sql_objects_hint")
        return []


@tool
def search_procedures_direct(
    query: str,
    object_type: str | None = None,
    object_name: str | None = None,
    is_export_only: bool = False,
    limit: int = DEFAULT_SEARCH_LIMIT
) -> str:
    """
    Прямой поиск процедур/функций в специализированной коллекции: по смыслу и по словам в названии процедуры
    (основы слов запроса ↔ слова имени, напр. «служебный внос вынос» → СлужебныйВносВыносДенег).
    
    **ПРЕИМУЩЕСТВА:**
    - ⚡ В 5-10 раз быстрее обычного поиска
    - 🎯 Каждая процедура - отдельная точка (метаданные и код)
    - 📍 Совпадение в хвосте длинной процедуры - `фрагмент: строки X-Y` и код именно этих строк
    - 🔍 Точнее старого search_1c_procedures()
    
    **Используйте этот инструмент когда:**
    - Ищете процедуру по её назначению: "процедура расчета остатков"
    - Нужны только экспортные методы
    - Хотите быстро найти реализацию функционала
    
    Args:
        query: Описание искомой процедуры (например: "процедура проверки реквизитов")
        object_type: Фильтр по типу объекта (Справочник, Документ и т.д.)
        object_name: Фильтр по имени объекта
        is_export_only: Искать только экспортные процедуры (True/False)
        limit: Количество результатов (по умолчанию 5)
    
    Returns:
        Список процедур с метаданными и кодом: короткая - целиком; длинная - первые 30 строк или найденный
        фрагмент (с заголовком процедуры); неполный код помечен `⚠️ обрезано` и вызовом find_procedure_code
    
    Examples:
        search_procedures_direct("процедура расчета остатков")
        search_procedures_direct("проверка реквизитов", object_type="Справочник")
        search_procedures_direct("обработка события", is_export_only=True)
    """
    try:
        # 1. Точное / частичное совпадение имени (запрос похож на идентификатор)
        name_hits = []
        candidate = query.strip()
        if candidate and re.fullmatch(r"[\w.]+", candidate):
            ident = candidate.split('.')[-1]
            hits = find_procedures_by_name(ident, object_type, object_name,
                                           is_export_only=is_export_only, partial=len(ident) >= 4)
            for hit in hits[:limit]:
                proc_point = get_procedure_by_id(hit['_id'])
                if proc_point:
                    exact = (proc_point.get('procedure_name') or '').lower() == ident.lower()
                    name_hits.append((proc_point, "точное совпадение имени" if exact else "имя содержит запрос"))

        # 2. Семантический поиск + слова запроса в названии процедуры (7Е-2), слияние по рангам (RRF)
        results, sem_error = [], None
        if len(name_hits) < limit:
            seen = {_proc_key(p) for p, _ in name_hits}
            try:
                semantic = [h for h in semantic_procedure_hits(query, object_type, object_name, is_export_only,
                                                               limit * 2)
                            if h["key"] not in seen]
            except Exception as e:  # точные и лексические совпадения не теряем
                semantic, sem_error = [], _semantic_unavailable("search_procedures_direct", e)
            lexical = [] if name_hits else [
                x for x in lexical_procedure_search(query, object_type, object_name, is_export_only, limit * 2)
                if _proc_key(x[0]) not in seen]
            fused: Dict[tuple, Dict[str, Any]] = {}
            for rank, h in enumerate(semantic, 1):
                fused.setdefault(h["key"], {"rrf": 0.0, "payload": h["payload"], "sem": h["score"], "lex": None,
                                             "window": h["window"]})["rrf"] += 1 / (LEX_RRF_K + rank)
            for rank, (item, _, matched) in enumerate(lexical, 1):
                entry = fused.setdefault(_proc_key(item), {"rrf": 0.0, "payload": None, "sem": None, "id": item["_id"]})
                entry["rrf"] += 1 / (LEX_RRF_K + rank)
                entry["lex"] = matched
            for key, entry in sorted(fused.items(), key=lambda kv: -kv[1]["rrf"]):
                if len(name_hits) + len(results) >= limit:
                    break
                payload = entry["payload"] or (get_procedure_by_id(entry["id"]) if entry.get("id")
                                                 else procedure_payload(key))
                if not payload:
                    continue
                info = []
                if entry["sem"] is not None:
                    info.append(f"релевантность: {entry['sem']:.3f}")
                if entry.get("lex"):
                    info.append("совпадение по названию: " + ", ".join(entry["lex"]))
                if entry.get("window"):
                    info.append(f"фрагмент: строки {entry['window'][0]}-{entry['window'][1]}")
                results.append((payload, "; ".join(info)))
        combined = (name_hits + results)[:limit]

        sql_hint = [] if object_type or object_name else _sql_objects_hint(query)
        if not combined and sem_error:
            return "\n".join([f"Совпадений по имени процедуры для '{query}' нет.", sem_error] + sql_hint)
        if not combined:
            return "\n".join([f"Процедуры по запросу '{query}' не найдены"] + sql_hint)

        output = []
        output.append(f"🔍 Найдено процедур: {len(combined)}"
                      + (f" (по имени: {len(name_hits)})" if name_hits else "") + "\n")
        if sem_error:
            output.append(sem_error + "\n")

        for i, (payload, match_info) in enumerate(combined, 1):
            output.append(f"{'=' * 70}")
            output.append(f"Результат {i} ({match_info})")
            output.append(f"{'=' * 70}")
            output.append(f"📦 Объект: {payload.get('object_type')}.{payload.get('object_name')}")
            output.append(f"📄 Модуль: {payload.get('module_name', 'Unknown')}")
            output.append(f"🔧 {payload.get('procedure_type', 'Процедура')}: {payload.get('procedure_name')}")
            output.append(f"📝 Сигнатура: {payload.get('signature', '')}")
            
            if payload.get('is_export'):
                output.append("🌐 Экспортная: ДА")
            
            params = payload.get('params', [])
            if params:
                output.append(f"📋 Параметры ({len(params)}):")
                for param in params:
                    # params может быть списком строк или списком словарей
                    if isinstance(param, dict):
                        param_str = f"   - {param.get('name', '')}"
                        if param.get('default'):
                            param_str += f" = {param.get('default')}"
                        output.append(param_str)
                    else:
                        # param - это строка
                        output.append(f"   - {param}")
            
            calls_to = payload.get('calls_to', [])
            if calls_to:
                output.append(f"🔗 Вызывает ({len(calls_to)}): {', '.join(calls_to[:5])}")
                if len(calls_to) > 5:
                    output.append(f"   ... и еще {len(calls_to) - 5}")
            
            comments = payload.get('comments', '')
            if comments:
                output.append(f"💬 Комментарии:")
                for line in comments.split('\n')[:3]:
                    output.append(f"   {line}")
            
            decl = declaration_line(payload.get('full_code') or '', payload.get('start_line'))
            output.append(f"\n📍 Строки: {payload.get('start_line')}-{payload.get('end_line')}"
                          + (f" (объявление - {decl})" if decl else ""))
            
            # Код: короткая процедура - целиком; длинная - начало или найденный фрагмент (окно)
            full_code = payload.get('full_code', '')
            if full_code:
                window = None
                m = re.search(r"фрагмент: строки (\d+)-(\d+)", match_info)
                if m:
                    window = (int(m.group(1)), int(m.group(2)))
                text, note = _procedure_code_excerpt(payload, window)
                output.append(f"\n💻 Код процедуры:")
                output.append("```bsl")
                output.append(text)
                output.append("```")
                if note:
                    output.append(note)
            
            output.append("")

        return "\n".join(output + sql_hint)

    except Exception as e:
        return f"❌ Ошибка поиска процедур: {str(e)}"


# ========================================
# Граф вызовов (этап B): обратный поиск по всей конфигурации
# ========================================
_CALL_FIELDS = ["object_type", "object_name", "module_name", "procedure_name", "procedure_type",
                "signature", "is_export", "start_line", "end_line", "calls_to"]
_call_graph_cache: Dict[str, Any] = {}


def _proc_key(p: Dict[str, Any]) -> tuple:
    return (p.get("object_type"), p.get("object_name"), p.get("module_name"), p.get("procedure_name"))


def _call_graph() -> Dict[str, Any]:
    """Индексы для обхода вызовов. calls_to парсера: "Модуль.Метод" (общий модуль, модуль менеджера
    через Документы.X.Метод) или "Метод" (вызов без точки). Сравнение без учёта регистра."""
    items = _name_index(COLLECTION_PROCEDURES, _CALL_FIELDS)
    cache = _call_graph_cache
    if cache.get("items") is items:
        return cache
    with _CACHE_BUILD_LOCK:
        items = _name_index(COLLECTION_PROCEDURES, _CALL_FIELDS)   # пока ждали, индекс имён мог обновиться
        return _call_graph_cache if _call_graph_cache.get("items") is items else _call_graph_build(items)


def _declaration_lines() -> Dict[Any, int]:
    """{id точки 1c_procedures: строка объявления} для процедур с шапкой (комментарий / директивы над
    объявлением). Текст процедур читается один раз при сборке графа и не хранится - в кеше только номер."""
    result: Dict[Any, int] = {}
    try:
        for pt in _scroll_all(COLLECTION_PROCEDURES, ["start_line", "full_code"], page=500):
            p = pt.payload or {}
            decl = declaration_line(p.get("full_code") or "", p.get("start_line"))
            if decl:
                result[pt.id] = decl
    except Exception as e:   # без номеров граф работает как раньше - только диапазоны
        logger.warning(f"Граф вызовов: строки объявления не прочитаны: {e}")
    return result


def _call_graph_build(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    global _call_graph_cache
    by_call: Dict[str, List[Dict[str, Any]]] = {}      # строка вызова -> кто так вызывает
    by_obj_proc: Dict[tuple, List[Dict[str, Any]]] = {}  # (объект, процедура) -> процедуры
    by_module: Dict[tuple, set] = {}                    # (тип, объект, модуль) -> имена процедур
    globals_: Dict[str, List[Dict[str, Any]]] = {}       # экспортные процедуры модулей приложения (D5)
    global_common = _global_common_modules()             # и глобальных общих модулей
    decl_by_id = _declaration_lines()
    for p in items:
        if p.get("_id") in decl_by_id:
            p["decl_line"] = decl_by_id[p["_id"]]
        if _is_global_method(p, global_common):
            globals_.setdefault((p.get("procedure_name") or "").lower(), []).append(p)
        for call in p.get("calls_to") or []:
            by_call.setdefault(call.lower(), []).append(p)
        obj, name = (p.get("object_name") or "").lower(), (p.get("procedure_name") or "").lower()
        by_obj_proc.setdefault((obj, name), []).append(p)
        by_module.setdefault((p.get("object_type"), p.get("object_name"), p.get("module_name")), set()).add(name)
    _call_graph_cache = {"items": items, "by_call": by_call, "by_obj_proc": by_obj_proc,
                         "by_module": by_module, "globals": globals_, "global_common": global_common}
    return _call_graph_cache


_MODULE_PRIORITY = {"Модуль": 0, "МодульМенеджера": 1, "МодульОбъекта": 2}
# Экспортные процедуры этих модулей конфигурации доступны без имени модуля из любого места
_GLOBAL_MODULES = ("МодульОбычногоПриложения", "МодульУправляемогоПриложения", "МодульВнешнегоСоединения")


def _global_common_modules() -> set:
    """Общие модули со свойством «Глобальный»: их экспортные методы вызываются без имени модуля."""
    result = set()
    for o in _name_index(COLLECTION_OBJECTS, ["object_type", "object_name", "properties"]):
        if o.get("object_type") != "ОбщийМодуль":
            continue
        value = str((o.get("properties") or {}).get("Глобальный", "")).strip().lower()
        if value in ("true", "истина", "да"):
            result.add(o.get("object_name"))
    return result


def _is_global_method(p: Dict[str, Any], global_common: set) -> bool:
    if not p.get("is_export"):
        return False
    if p.get("object_type") == "Конфигурация":
        return p.get("module_name") in _GLOBAL_MODULES
    return p.get("object_type") == "ОбщийМодуль" and p.get("object_name") in global_common


def _resolve_callees(proc: Dict[str, Any]) -> List[tuple]:
    """[(строка вызова, [процедуры-цели])] для calls_to процедуры; пустой список целей - не разрешено."""
    g = _call_graph()
    own = g["by_module"].get((proc.get("object_type"), proc.get("object_name"), proc.get("module_name")), set())
    result = []
    for call in proc.get("calls_to") or []:
        if "." in call:
            obj, name = call.split(".", 1)
            targets = sorted(g["by_obj_proc"].get((obj.lower(), name.lower()), []),
                             key=lambda t: _MODULE_PRIORITY.get(t.get("module_name"), 3))
            if targets:  # вызов модуля: сначала общий модуль, затем менеджер
                best = _MODULE_PRIORITY.get(targets[0].get("module_name"), 3)
                targets = [t for t in targets if _MODULE_PRIORITY.get(t.get("module_name"), 3) == best]
        else:
            same_obj = [t for t in g["by_obj_proc"].get(((proc.get("object_name") or "").lower(), call.lower()), [])
                        if t.get("object_type") == proc.get("object_type")]
            if call.lower() in own:
                targets = [t for t in same_obj if t.get("module_name") == proc.get("module_name")]
            elif (proc.get("module_name") or "").startswith("МодульФормы"):
                # модуль обычной формы видит процедуры модуля объекта
                targets = [t for t in same_obj if t.get("module_name") == "МодульОбъекта"]
            else:
                targets = []
            if not targets:
                targets = list(g["globals"].get(call.lower(), []))  # глобальный метод модуля приложения
        result.append((call, targets))
    return result


def _find_callers(target: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Процедуры всей конфигурации, которые вызывают target."""
    g = _call_graph()
    obj, name = target.get("object_name") or "", target.get("procedure_name") or ""
    t_type, t_module = target.get("object_type"), target.get("module_name") or ""
    callers = {}
    # 1. Вызов через имя модуля/объекта: ОбщийМодуль.Метод, Документы.X.Метод
    #    (если метод с таким именем есть в нескольких модулях объекта - адресат общий модуль/менеджер)
    same_name = g["by_obj_proc"].get((obj.lower(), name.lower()), [])
    best = min((_MODULE_PRIORITY.get(t.get("module_name"), 3) for t in same_name), default=3)
    if _MODULE_PRIORITY.get(t_module, 3) == best:
        for p in g["by_call"].get(f"{obj}.{name}".lower(), []):
            callers[_proc_key(p)] = p
    # 2. Вызов без точки внутри того же объекта
    for p in g["by_call"].get(name.lower(), []):
        if p.get("object_type") != t_type or p.get("object_name") != obj:
            continue
        p_module = p.get("module_name") or ""
        if p_module == t_module:
            callers[_proc_key(p)] = p
        elif (t_module == "МодульОбъекта" and p_module.startswith("МодульФормы")
              and name.lower() not in g["by_module"].get((t_type, obj, p_module), set())):
            callers[_proc_key(p)] = p
    # 3. Экспортная процедура модуля приложения или глобального общего модуля - глобальный метод:
    #    вызов без точки из любого модуля, в котором нет своей процедуры с таким именем
    if _is_global_method(target, g["global_common"]):
        for p in g["by_call"].get(name.lower(), []):
            own = g["by_module"].get((p.get("object_type"), p.get("object_name"), p.get("module_name")), set())
            if name.lower() not in own:
                callers[_proc_key(p)] = p
    return sorted(callers.values(), key=lambda p: (p.get("object_type") or "", p.get("object_name") or "",
                                                   p.get("module_name") or "", p.get("start_line") or 0))


ALL_OF_KIND = " (все)"
ALL_OF_KIND_SHOWN = 300
PROPERTY_LIST_SHOWN = 50


def _defined_type_name(source: str) -> str | None:
    """Источник подписки - определяемый тип (<v8:TypeSet>cfg:DefinedType.X</v8:TypeSet>): имя X или None."""
    for prefix in ("ОпределяемыйТип.", "DefinedType."):
        if source.startswith(prefix):
            return source[len(prefix):]
    return None


def _source_label(source: str) -> str:
    """Источник подписки для вывода: набор типов («Документ (все)») - явно «все объекты вида», а не перечень;
    определяемый тип - «все типы определяемого типа»."""
    if source.endswith(ALL_OF_KIND):
        return f"{source[:-len(ALL_OF_KIND)]} - ВСЕ объекты вида (набор типов TypeSet)"
    if _defined_type_name(source):
        return f"ОпределяемыйТип.{_defined_type_name(source)} - все типы, входящие в определяемый тип (TypeSet)"
    return source


def _all_of_kind_suffix(source: str) -> str:
    """Источник «Документ (все)» (подписка на набор типов): что это значит и какие объекты вида сейчас в индексе.
    Источник - определяемый тип: его текущий состав.

    Перечень - справочный: подписка срабатывает для любого объекта вида, в т.ч. добавленного позже."""
    dt = _defined_type_name(source)
    if dt:
        obj = next((o for o in _name_index(COLLECTION_OBJECTS, ["object_type", "object_name", "properties"])
                    if o.get("object_type") == "ОпределяемыйТип" and o.get("object_name") == dt), None)
        types = (obj.get("properties") or {}).get("Тип") if obj else None
        if isinstance(types, list):
            types = ", ".join(str(t) for t in types)
        return ("\n  Подписка срабатывает для каждого типа из определяемого типа; состав меняется в его свойствах, "
                "а не в подписке." + (f"\n  Сейчас в определяемом типе: {types}" if types else
                                      f"\n  Состав: get_object_metadata(\"ОпределяемыйТип\", \"{dt}\")"))
    if not source.endswith(ALL_OF_KIND):
        return ""
    kind = source[:-len(ALL_OF_KIND)]
    names = sorted(o.get("object_name") or "" for o in _name_index(COLLECTION_OBJECTS, ["object_type", "object_name"])
                   if o.get("object_type") == kind)
    note = (f"\n  Подписка срабатывает для ЛЮБОГО объекта вида «{kind}», включая добавленные позже: в XML "
            f"задан набор типов (TypeSet), а не перечень объектов.")
    if not names:
        return note
    shown = ", ".join(names[:ALL_OF_KIND_SHOWN])
    rest = f" и ещё {len(names) - ALL_OF_KIND_SHOWN}" if len(names) > ALL_OF_KIND_SHOWN else ""
    return f"{note}\n  Сейчас объектов этого вида в конфигурации: {len(names)} - {shown}{rest}"


def _platform_callers(target: Dict[str, Any]) -> List[str]:
    """Регламентные задания и подписки на события, у которых обработчик - эта процедура общего модуля."""
    if target.get("object_type") != "ОбщийМодуль":
        return []
    handler = f"ОбщийМодуль.{target.get('object_name')}.{target.get('procedure_name')}".lower()
    result = []
    for o in _name_index(COLLECTION_OBJECTS, ["object_type", "object_name", "friendly_name", "handler",
                                              "event", "sources", "properties"]):
        if (o.get("handler") or "").lower() != handler:
            continue
        if o.get("object_type") == "РегламентноеЗадание":
            use = (o.get("properties") or {}).get("Использование", "?")
            result.append(f"⏰ Регламентное задание {o.get('object_name')} ({o.get('friendly_name', '')}), "
                          f"Использование в метаданных: {use} (расписание хранится в базе)")
        else:
            result.append(f"📨 Подписка {o.get('object_name')}: событие {o.get('event', '')}, "
                          f"источники: {', '.join(_source_label(s) for s in o.get('sources') or [])}")
    return result


def _proc_label(p: Dict[str, Any], with_lines: bool = True) -> str:
    label = f"{p.get('object_type')}.{p.get('object_name')}.{p.get('module_name')}.{p.get('procedure_name')}"
    if p.get("is_export"):
        label += " Экспорт"
    if with_lines:
        decl = p.get("decl_line") or declaration_line(p.get("full_code") or "", p.get("start_line"))
        label += f" (стр. {p.get('start_line')}-{p.get('end_line')}" + (f", объявл. {decl}" if decl else "") + ")"
    return label


def _walk_calls(root: Dict[str, Any], direction: str, depth: int, limit: int,
                caller_filter: str | None = None) -> List[str]:
    """Дерево вызовов в глубину depth. Каждый узел раскрывается один раз (повтор помечается ↺)."""
    lines: List[str] = []
    seen = {_proc_key(root)}
    shown = 0
    arrow = "←" if direction == "callers" else "→"

    def walk(node: Dict[str, Any], level: int):
        nonlocal shown
        indent = "   " * level
        if direction == "callers":
            children = [(None, c) for c in _find_callers(node)
                        if level > 1 or not caller_filter
                        or caller_filter.lower() in f"{c.get('object_type')}.{c.get('object_name')}".lower()]
        else:
            children = []
            for call, targets in _resolve_callees(node):
                if not targets:
                    children.append((call, None))
                for t in targets:
                    children.append((call, t))
        if level == 1 and not children:
            lines.append(f"{indent}(нет)")
        # при большом числе вызывающих на первом уровне - группировка по модулям
        if direction == "callers" and level == 1 and len(children) > limit:
            groups: Dict[str, List[Dict[str, Any]]] = {}
            for _, c in children:
                groups.setdefault(f"{c.get('object_type')}.{c.get('object_name')}.{c.get('module_name')}", []).append(c)
            lines.append(f"{indent}Вызывающих {len(children)} в {len(groups)} модулях (сгруппировано, "
                         f"глубина не раскрывается; сузьте limit/depth или смотрите модуль):")
            for mod, procs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
                # строка объявления, а не начало шапки над процедурой
                names = ", ".join(f"{c.get('procedure_name')}:{c.get('decl_line') or c.get('start_line')}"
                                  for c in procs)
                lines.append(f"{indent}{arrow} {mod} [{len(procs)}]: {names}")
            return
        for call, child in children:
            if shown >= limit:
                lines.append(f"{indent}⚠️ обрезано: ещё есть, увеличьте limit")
                return
            shown += 1
            if child is None:
                lines.append(f"{indent}{arrow} {call}  (не разрешено: вызов через переменную/другой модуль)")
                continue
            key = _proc_key(child)
            if key in seen:
                lines.append(f"{indent}{arrow} {_proc_label(child)} ↺")
                continue
            seen.add(key)
            lines.append(f"{indent}{arrow} {_proc_label(child)}")
            if level < depth:
                walk(child, level + 1)

    walk(root, 1)
    return lines


# ========================================
# Точный поиск по тексту кода (этап C3)
# ========================================
_code_corpus_cache: Dict[str, Any] = {}


def _code_corpus() -> Dict[str, Any]:
    """Тексты для поиска: полный текст модуля (payload code, этап C1), а для модулей без него -
    код процедур (full_code совпадает со строками start_line..end_line файла).
    Элемент: (object_type, object_name, module_name, первая строка, текст, [(start, end, имя)])."""
    def stamp() -> Tuple[Any, str | None]:
        try:
            counts = (qdrant_client.get_collection(COLLECTION_MODULES).points_count,
                      qdrant_client.get_collection(COLLECTION_PROCEDURES).points_count)
        except Exception:
            counts = None
        return counts, _index_loaded_at()

    def fresh(c: Dict[str, Any], counts: Any, loaded_at: str | None) -> bool:
        return _cache_fresh({**c, "count": c["counts"]} if c else None, loaded_at, counts, CODE_CACHE_TTL)
    counts, loaded_at = stamp()
    c = _code_corpus_cache
    if fresh(c, counts, loaded_at):
        return c
    with _CACHE_BUILD_LOCK:
        # Пока ждали, корпус мог собрать другой поток - уже по новой загрузке: сверяем с текущим штампом
        counts, loaded_at = stamp()
        c = _code_corpus_cache
        return c if fresh(c, counts, loaded_at) else _code_corpus_build(counts, loaded_at)


def _code_corpus_build(counts: Any, loaded_at: str | None) -> Dict[str, Any]:
    global _code_corpus_cache
    entries, with_code = [], set()
    for m in _scroll_all(COLLECTION_MODULES, ["object_type", "object_name", "module_name", "code",
                                              "procedures", "functions"], page=100):
        p = m.payload or {}
        if not p.get("code"):
            continue
        key = (p.get("object_type"), p.get("object_name"), p.get("module_name"))
        with_code.add(key)
        items = [(it.get("start_line") or 0, it.get("end_line") or 0, it.get("name"))
                 for it in _module_items(p)]
        entries.append(key + (1, p["code"], items))
    procs_used = 0
    for pt in _scroll_all(COLLECTION_PROCEDURES, ["object_type", "object_name", "module_name", "procedure_name",
                                                  "start_line", "end_line", "full_code"], page=500):
        p = pt.payload or {}
        key = (p.get("object_type"), p.get("object_name"), p.get("module_name"))
        if key in with_code or not p.get("full_code"):
            continue
        procs_used += 1
        start = p.get("start_line") or 1
        entries.append(key + (start, p["full_code"], [(start, p.get("end_line") or start, p.get("procedure_name"))]))
    if not with_code:
        source = "код процедур (полного текста модулей в индексе нет: Перем и код вне процедур не ищутся)"
    elif procs_used:
        source = f"полный текст {len(with_code)} модулей + код процедур остальных модулей"
    else:
        source = f"полный текст {len(with_code)} модулей"
    _code_corpus_cache = {"counts": counts, "loaded_at": loaded_at, "time": time.time(), "entries": entries,
                          "source": source}
    return _code_corpus_cache


def _code_search(pattern: "re.Pattern", object_type: str | None = None, object_name: str | None = None,
                 module_name: str | None = None, extra_words: List[str] | None = None) -> List[Dict[str, Any]]:
    """Совпадения шаблона по строкам: [{object_type, object_name, module_name, line, text, proc, lines, first}]."""
    corpus = _code_corpus()
    hits = []
    for (otype, oname, mname, first, text, items) in corpus["entries"]:
        if object_type and otype != object_type:
            continue
        if object_name and (oname or "").lower() != object_name.lower():
            continue
        if module_name and (mname or "").lower() != module_name.lower():
            continue
        matches = list(pattern.finditer(text))
        if not matches:
            continue
        lines = text.split("\n")
        seen_lines = set()
        idx, last = 0, 0
        for m in matches:
            # Строка совпадения - по первому непробельному символу: '^\s*Функция' захватывает и
            # пустые строки перед функцией (\s включает перевод строки)
            start, found = m.start(), m.group(0)
            lead = len(found) - len(found.lstrip())
            if "\n" in found[:lead]:
                start += found.rfind("\n", 0, lead) + 1
            idx += text.count("\n", last, start)
            last = start
            if idx in seen_lines:
                continue
            seen_lines.add(idx)
            line_text = lines[idx]
            if extra_words and not all(w in line_text.lower() for w in extra_words):
                continue
            line_no = first + idx
            proc = next((name for s, e, name in items if s <= line_no <= e), None)
            hits.append({"object_type": otype, "object_name": oname, "module_name": mname, "line": line_no,
                         "text": line_text, "proc": proc, "lines": lines, "first": first})
    hits.sort(key=lambda h: (h["object_type"] or "", h["object_name"] or "", h["module_name"] or "", h["line"]))
    return hits


@tool
def search_code_text(text: str | None = None, object_type: str | None = None, object_name: str | None = None,
                     module_name: str | None = None, mode: Literal["substring", "words", "regex"] = "substring",
                     limit: int = 30, context: int = 1, exclude_copies: bool = False,
                     scope: Literal["all", "1c", "sql"] = "all", offset: int = 0,
                     query: str | None = None) -> str:
    """Точный поиск по тексту кода всей конфигурации (не семантический) - замена Grep.
    Без учёта регистра. Ответ: объект, модуль, процедура, номер строки (как в файле), строка ±context.

    mode:
      "substring" - точная подстрока: 'exec [dbo].[ИмяПроцедуры', 'ЦенаНоменклатуры';
      "words"     - строка содержит все слова (в любом порядке): 'принятым товарам';
      "regex"     - регулярное выражение Python: 'Перем\\s+ОбъектВК'; ^ и $ - начало и конец строки кода.

    Используйте вместо search_1c_code, когда известна точная строка: имя реквизита, текст сообщения,
    имя хранимой процедуры SQL, вызов через переменную (.ИмяМетода().

    Args:
        text: Что искать: строка, слова (mode="words") или регулярное выражение (mode="regex")
        object_type: Сузить поиск по типу объекта 1С (Документ, ОбщийМодуль, Обработка ...)
        object_name: Сузить поиск по имени объекта 1С; при scope="sql" - имя SQL-объекта ("ИмяПроцедуры" или
            префикс "Префикс*")
        module_name: Сузить поиск по модулю объекта (МодульОбъекта, МодульМенеджера, МодульФормы_Форма ...)
        mode: substring | words | regex
        limit: сколько строк показать (полный счёт - всегда, разбивка по модулям - на первой странице)
        offset: сколько совпадений 1С пропустить - следующая страница (в маркере обрезки: «далее: offset=N»)
        context: строк контекста до и после (0-3)
        exclude_copies: пропустить копии объектов (X1, X_old, X_Прод, X_1330 при наличии X); по умолчанию
            копии ищутся, в разбивке по модулям помечены «копия». В SQL-объектах пропускаются неиспользуемые
            версии (никто не вызывает, а другую версию X / X3 / X_old - вызывают): вызываемая копия ищется, а
            невызываемый оригинал - нет
        scope: "all" - код 1С и тексты SQL-объектов базы (если загружены; отдельным блоком после 1С),
            "1c" - только 1С, "sql" - только SQL
        query: То же, что text (синоним для единообразия с другими инструментами поиска); нужен один из двух

    Examples:
        search_code_text("exec [dbo].[ИмяПроцедуры")
        search_code_text("ЦенаНоменклатуры", object_name="ЦенообразованиеСервер")
        search_code_text("по принятым товарам", mode="words")
    """
    try:
        # query - синоним text: остальные инструменты поиска принимают query, агенты переносят привычку
        text = text or query
        if not text or not text.strip():
            return "❌ Укажите text - строку для поиска"
        limit = max(1, min(int(limit or 30), 300))
        offset = max(0, int(offset or 0))
        context = max(0, min(int(context or 0), 3))
        extra = None
        if mode == "regex":
            try:
                # Поиск идёт по тексту модуля целиком: ^ / $ - границы строк, как в grep
                pattern = re.compile(text, re.IGNORECASE | re.MULTILINE)
            except re.error as e:
                return f"❌ Ошибка в регулярном выражении: {e}"
        elif mode == "words":
            words = [w.lower() for w in text.split() if w]
            pattern = re.compile(re.escape(words[0]), re.IGNORECASE)
            extra = words[1:]
        else:
            pattern = re.compile(re.escape(text), re.IGNORECASE)

        sql_block = []
        # SQL-объекты: без фильтров; при scope="sql" object_name - имя SQL-объекта ("X" или префикс "X*");
        # при scope="all" с одним object_name - если такой SQL-объект есть (иначе это фильтр по объекту 1С)
        sql_names, run_sql = None, False
        if SQL_ENABLED and scope != "1c":
            if scope == "sql":
                run_sql, sql_names = True, ([object_name] if object_name else None)
            elif not (object_type or object_name or module_name):
                run_sql = True
            elif object_name and not object_type and not module_name \
                    and sql_tools.names_exist(qdrant_client, [object_name]):
                run_sql, sql_names = True, [object_name]
        if run_sql and offset and scope == "all":
            # Следующие страницы - только строки 1С; SQL-блок целиком был на первой
            run_sql, sql_block = False, ["", "🗄️ SQL-объекты базы - в ответе с offset=0."]
        if run_sql:
            sql_pattern = pattern if not extra else re.compile(
                "".join(f"(?=.*{re.escape(w)})" for w in [words[0]] + extra), re.IGNORECASE)
            sql_lines, sql_total, sql_objs = sql_tools.search_text(qdrant_client, sql_pattern, limit, context,
                                                                   names=sql_names, exclude_copies=exclude_copies)
            where = f" в «{object_name}»" if sql_names else ""
            if sql_total:
                sql_block = ["", f"🗄️ SQL-объекты базы{where}: {sql_total} строк в {sql_objs} объектах "
                                 f"({sql_tools.snapshot_line(qdrant_client)})"] + sql_lines
                sql_block.append("💡 Текст объекта: get_sql_object_code(\"Имя\")")
            elif sql_names and not sql_tools.names_exist(qdrant_client, sql_names):
                sql_block = ["", f"🗄️ SQL-объекта «{object_name}» в снимке нет - проверьте имя "
                                 f"(search_sql_objects) или уберите object_name."]
            else:
                sql_block = ["", f"🗄️ SQL-объекты базы{where}: совпадений нет."]
            if scope == "sql" and (object_type or module_name):
                sql_block.append("(object_type и module_name для SQL не применяются)")
            if scope == "sql" and offset:
                sql_block.append("(offset для SQL не применяется: строки делятся между объектами - сузьте "
                                 "object_name=\"Имя\" или увеличьте limit)")
        if scope == "sql":
            if not SQL_ENABLED:
                return "SQL-объекты базы не загружены (INIT/sql_loader) - поиск по SQL недоступен."
            return f"🔎 «{text}» ({mode})" + "\n".join(sql_block)

        hits = _code_search(pattern, object_type, object_name, module_name, extra)
        skipped = 0
        if exclude_copies:
            kept = [h for h in hits if not _copy_of(h["object_type"], h["object_name"])]
            skipped, hits = len(hits) - len(kept), kept
        corpus = _code_corpus()
        scope = ".".join(x for x in (object_type, object_name, module_name) if x) or "вся конфигурация"
        modules: Dict[str, int] = {}
        for h in hits:
            key = f"{h['object_type']}.{h['object_name']}.{h['module_name']}"
            modules[key] = modules.get(key, 0) + 1
        page = hits[offset:offset + limit]
        if offset:
            shown = f", показано {offset + 1}-{offset + len(page)}" if page else ""
        else:
            shown = f", показано {min(limit, len(hits))}" if len(hits) > limit else ""
        out = [f"🔎 «{text}» ({mode}, {scope}): {len(hits)} строк в {len(modules)} модулях" + shown,
               f"Источник: {corpus['source']}"
               + (f"; копии объектов пропущены: {skipped} строк" if skipped else ""), ""]
        if not hits:
            out.append("Совпадений нет.")
            return "\n".join(out + sql_block)
        if not page:
            out.append(f"❌ offset={offset}: совпадений всего {len(hits)}; первая страница - offset=0.")
            return "\n".join(out)
        current = None
        for h in page:
            key = f"{h['object_type']}.{h['object_name']}.{h['module_name']}"
            if key != current:
                rel, note = config_files.module_file(h['object_type'], h['object_name'], h['module_name'] or '')
                out.append(f"📄 {key}" + (f"  →  {rel}" if rel else "") + (f" ({note})" if note else ""))
                current = key
            idx = h["line"] - h["first"]
            lo, hi = max(0, idx - context), min(len(h["lines"]) - 1, idx + context)
            proc = f" [{h['proc']}]" if h["proc"] else ""
            for i in range(lo, hi + 1):
                mark = ">" if i == idx else " "
                label = proc if i == idx else ""
                out.append(f"  {mark}{h['first'] + i}{label}: {h['lines'][i].rstrip()[:220]}")
            if context:
                out.append("")
        if offset:
            out += ["", "Разбивка по модулям - в ответе с offset=0."]
        elif len(hits) > limit or len(modules) > 1:
            out.append("")
            out.append("Совпадений по модулям:")
            for key, n in sorted(modules.items(), key=lambda kv: -kv[1])[:100]:
                otype, oname = key.split(".")[:2]
                original = _copy_of(otype, oname)
                out.append(f"  {n:4d}  {key}" + (f"  (копия {otype}.{original})" if original else ""))
            if len(modules) > 100:
                out.append(f"⚠️ обрезано: ещё {len(modules) - 100} модулей - сузьте object_type / object_name")
        if offset + limit < len(hits):
            out.append(f"⚠️ обрезано: строки кода показаны для {offset + 1}-{offset + len(page)} из {len(hits)} "
                       f"совпадений; далее: offset={offset + limit}")
        return "\n".join(out + sql_block)
    except Exception as e:
        logger.exception("search_code_text")
        return f"❌ Ошибка поиска: {str(e)}"


def _text_callers(target: Dict[str, Any], known: List[Dict[str, Any]], limit: int = 40) -> List[Dict[str, Any]]:
    """Вызовы через переменную (Отчет.Метод(), ЭтотОбъект.Метод()), которых нет в calls_to:
    поиск '.Имя(' по тексту кода, без строк-комментариев и уже найденных вызывающих."""
    name = target.get("procedure_name") or ""
    pattern = re.compile(r"\.\s*" + re.escape(name) + r"\s*\(", re.IGNORECASE)
    known_ranges = {(p.get("object_type"), p.get("object_name"), p.get("module_name")): [] for p in known}
    for p in known:
        known_ranges[(p.get("object_type"), p.get("object_name"), p.get("module_name"))].append(
            (p.get("start_line") or 0, p.get("end_line") or 0))
    result = []
    for h in _code_search(pattern):
        if h["text"].strip().startswith("//"):
            continue
        ranges = known_ranges.get((h["object_type"], h["object_name"], h["module_name"]), [])
        if any(s <= h["line"] <= e for s, e in ranges):
            continue
        result.append(h)
    return result


# ========================================
# Вызовы SQL из 1С (этап E2)
# ========================================
_IDENT_END = r"(?![\wА-Яа-яЁё])"
SQL_KIND_ORDER = {"proc": 0, "func": 1, "table": 2}
SQL_KIND_LABELS = {"proc": "процедура", "func": "функция", "table": "таблица", "": "?"}
SQL_DYNAMIC_SUFFIX = "*"


def _wrapper_names() -> str:
    return "|".join(re.escape(w) for w in SQL_PROC_WRAPPERS)


def _sql_call_pattern(name) -> "re.Pattern":
    """exec X, dbo.X(, from/join/into/update/delete/insert/merge [dbo.]X и Обёртка("X" (SQL_PROC_WRAPPERS).
    name - имя или список имён (представление объекта и таблицы его табличных частей)."""
    names = [name] if isinstance(name, str) else list(name)
    n = "(?:" + "|".join(re.escape(sql_tools.object_name(x) or x.strip()) for x in names) + ")"
    # exec [база].[схема].X, exec @rc = X - как в парсере (config_extras._SQL_EXEC_RE)
    parts = [rf"\b(?:exec|execute)\s+(?:@\w+\s*=\s*)?(?:\[?[A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё]*\]?\s*\.\s*){{0,2}}"
             rf"\[?{n}\]?{_IDENT_END}",
             rf"\[?dbo\]?\s*\.\s*\[?{n}\]?\s*\(",
             # в текстах запросов ADO схему часто не пишут: from Документ_Счет
             rf"\b(?:from|join|into|update|delete|insert|merge)\s+{_SQL_TOP}(?:\[?dbo\]?\s*\.\s*)?\[?{n}\]?{_IDENT_END}"]
    if SQL_PROC_WRAPPERS:
        parts.append(rf"(?<![\wА-Яа-яЁё])(?:{_wrapper_names()})\s*\(\s*\"(?:\[?dbo\]?\.)?\[?{n}\]?\"")
    return re.compile("|".join(parts), re.IGNORECASE)


_SQL_TOP = r"(?:top\s*(?:\([^()]*\)|\d+)\s*(?:percent\s+)?)?"


def _sql_access_kind(text: str, names: List[str], before: List[str] | None = None) -> str:
    """Что делает строка кода 1С с объектом SQL: «пишет» (insert/update/delete/merge), «читает» (from/join)
    или «вызывает» (exec, функция, обёртка). before - предыдущие строки того же запроса: update/delete через
    псевдоним (update TZ ... join X as TZ) и глагол на строке выше (|DELETE / |FROM X) - тоже «пишет»."""
    n = "(?:" + "|".join(re.escape(sql_tools.object_name(x) or x.strip()) for x in names) + ")"
    target = rf"(?:\[?dbo\]?\s*\.\s*)?\[?{n}\]?{_IDENT_END}"
    if re.search(rf"\b(?:insert|update|delete|merge|truncate\s+table)\s+{_SQL_TOP}(?:into\s+|from\s+)?{target}",
                 text, re.IGNORECASE) or re.search(rf"\binto\s+{target}", text, re.IGNORECASE):
        return "пишет"
    m = re.search(rf"\b(?:from|join)\s+{target}(?:\s+with\s*\([^)]*\))?(?:\s+as)?\s+\[?([\wА-Яа-яЁё]+)\]?",
                  text, re.IGNORECASE)
    if before:
        # Строки запроса выше: без «|», без закомментированных (// в 1С, -- в SQL)
        prev = [re.sub(r"--.*$", "", re.sub(r"^\s*\|", "", l)).strip() for l in before
                if not l.strip().startswith("//")]
        prev = [l for l in prev if l]
        # Только текущий оператор: вверх до ближайшего update/delete или до начала другого оператора
        boundary = re.compile(r"^(?:select|insert|exec|execute|declare|begin|end|if|while|go|return|drop|create|"
                              r"truncate|merge)\b|;$", re.IGNORECASE)
        for k in range(len(prev) - 1, -1, -1):
            if re.match(r"(?:update|delete)\b", prev[k], re.IGNORECASE):
                prev = prev[k:]
                break
            if boundary.search(prev[k]):
                prev = prev[k + 1:]
                break
        verb = rf"\b(?:update|delete)\s+{_SQL_TOP}"
        alias = m.group(1) if m and m.group(1).lower() not in ("with", "where", "on", "inner", "left", "join",
                                                              "set", "order", "group") else None
        if alias and any(re.search(rf"{verb}\[?{re.escape(alias)}\]?(?![\wА-Яа-яЁё])", l, re.IGNORECASE)
                         for l in prev[-12:]):
            return "пишет"
        if prev and re.fullmatch(rf"(?:delete|update)\s*{_SQL_TOP}(?:from)?", prev[-1], re.IGNORECASE) and \
                re.search(rf"\bfrom\s+{target}", text, re.IGNORECASE):
            return "пишет"
    if re.search(rf"\b(?:from|join)\s+{target}", text, re.IGNORECASE):
        return "читает"
    return "вызывает"


def _sql_dynamic_hits(name: str, object_name: str | None) -> List[Dict[str, Any]]:
    """Обёртка("Префикс" + ...): имя собирается в коде. Подходит, если имя начинается с префикса
    (для name="Префикс*" - если префикс совпадает)."""
    if not SQL_PROC_WRAPPERS:
        return []
    pattern = re.compile(rf"(?<![\wА-Яа-яЁё])(?:{_wrapper_names()})\s*\(\s*\"([^\"]+)\"\s*\+", re.IGNORECASE)
    target = name.strip().strip("[]").lower()
    exact_prefix = target.endswith(SQL_DYNAMIC_SUFFIX)
    target = target.rstrip(SQL_DYNAMIC_SUFFIX)
    hits = []
    for h in _code_search(pattern, object_name=object_name):
        for m in pattern.finditer(h["text"]):
            prefix = m.group(1).lower()
            if (prefix == target) if exact_prefix else target.startswith(prefix):
                hits.append({**h, "dynamic": m.group(1) + SQL_DYNAMIC_SUFFIX})
                break
    return hits


def _sql_call_entries(calls) -> List[Dict[str, str]]:
    """sql_calls: [{name, kind}]; индекс старого парсера хранит список имён (вид неизвестен)."""
    return [c if isinstance(c, dict) else {"name": str(c), "kind": ""} for c in calls or []]


def _hit_key(h: Dict[str, Any]) -> tuple:
    return (h["object_type"], h["object_name"], h["module_name"], h["line"])


@tool
def find_sql_usage(name: str | None = None, object_name: str | None = None, limit: int = 60) -> str:
    """Где в 1С используются объекты SQL: хранимые процедуры (exec [dbo].[X], EXEC X), функции (dbo.X(...)),
    таблицы и представления (from/join/into/update dbo.X). Если в настройках сервера заданы обёртки
    (процедуры 1С, вызывающие хранимую процедуру по имени: Обёртка("X", ...)), находятся и такие вызовы,
    в том числе с именем, собранным в коде (Обёртка("Префикс_" + ...) - помечается «имя частично»).

    С name - все места обращения: объект, модуль, процедура 1С, номер строки, строка.
    Экспортные процедуры общих модулей и менеджеров среди них помечаются как обёртки - для них
    показывается, сколько у обёртки вызывающих (их список - analyze_procedure_calls(direction="callers")).
    Без name - сводка: какие объекты SQL используются в 1С (вид, из скольких процедур).
    Текст самой процедуры SQL здесь не показывается.

    Args:
        name: имя объекта SQL без схемы (ИмяПроцедуры, udf_ИмяФункции, ИмяТаблицы) - ищется как есть;
              "Префикс_*" - вызовы с именем, собранным из этого префикса. Можно имя объекта 1С (Номенклатура,
              Справочник.Номенклатура) или таблицы базы (_Reference12): ищутся таблицы объекта в базе
              (_Reference12 и таблицы ТЧ - по структуре хранения) и его представления, таблицы ТЧ и архивы
              из снимка SQL. Для представления над таблицей 1С ищется и сама таблица.
        object_name: только в этом объекте 1С (Имя или Тип.Имя)
        limit: сколько строк (или объектов SQL в сводке) показать

    Examples:
        find_sql_usage("ИмяПроцедуры")
        find_sql_usage()
    """
    try:
        limit = max(1, min(int(limit or 60), 500))
        if object_name and "." in object_name:  # «ОбщийМодуль.РаботаСSQL» - как короткое имя
            object_name = object_name.split(".", 1)[1].strip()
        note, extra = "", []
        if name and not name.strip().endswith(SQL_DYNAMIC_SUFFIX):
            # Имя объекта 1С (ТоварРезерв, РегистрСведений.ТоварРезерв) или таблицы базы (_InfoRg345) ->
            # представление объекта в снимке SQL и таблицы его табличных частей
            names, note = _resolve_sql_name(name)
            if names is None:
                return note
            name, extra = names[0], names[1:]
            if not SQL_ENABLED and "Снимка SQL нет" not in note:  # режим В: и для имени без объекта 1С
                note = (note + "\n" if note else "") + ("ℹ️ Снимка SQL нет: обращения из процедур и представлений "
                                                         "базы не проверены.")
        result = _find_sql_usage(name, extra, object_name, limit)
        return (note + "\n\n" + result) if note else result
    except Exception as e:
        logger.exception("find_sql_usage")
        return f"❌ Ошибка поиска вызовов SQL: {str(e)}"


def _find_sql_usage(name: str | None, extra: List[str], object_name: str | None, limit: int) -> str:
    """find_sql_usage после сопоставления имени: name - основное имя SQL, extra - таблицы табличных частей
    и архивные таблицы того же объекта 1С (ищутся вместе с name)."""
    if name:  # "[dbo].[X]", "dbo.X", "msdb.dbo.X" -> "X"
        name = sql_tools.object_name(name) or name
    if not name:
        # (тип, объект, модуль, процедура) -> {имя: вид}: sql_calls парсера + вызовы обёрток по тексту кода
        # (обёртки задаются только серверу; парсер о них может не знать)
        per_proc: Dict[tuple, Dict[str, Dict[str, str]]] = {}
        for p in _name_index(COLLECTION_PROCEDURES, ["object_type", "object_name", "module_name",
                                                     "procedure_name", "sql_calls"]):
            if object_name and (p.get("object_name") or "").lower() != object_name.lower():
                continue
            calls = per_proc.setdefault(_proc_key(p), {})
            for call in _sql_call_entries(p.get("sql_calls")):
                calls.setdefault(call["name"].lower(), call)
        if SQL_PROC_WRAPPERS:
            pattern = re.compile(rf"(?<![\wА-Яа-яЁё])(?:{_wrapper_names()})\s*\(\s*\"(?:\[?dbo\]?\.)?\[?"
                                 rf"([^\"\]]+)\]?\"\s*(\+)?", re.IGNORECASE)
            for h in _code_search(pattern, object_name=object_name):
                if h["text"].strip().startswith("//") or not h["proc"]:
                    continue
                for m in pattern.finditer(h["text"]):
                    call_name = m.group(1).strip() + (SQL_DYNAMIC_SUFFIX if m.group(2) else "")
                    key = (h["object_type"], h["object_name"], h["module_name"], h["proc"])
                    per_proc.setdefault(key, {}).setdefault(call_name.lower(),
                                                            {"name": call_name, "kind": "proc"})
        counts: Dict[str, Dict[str, Any]] = {}
        for key, calls in per_proc.items():
            for call in calls.values():
                c = counts.setdefault(call["name"].lower(), {"name": call["name"], "kinds": {},
                                                             "procs": 0, "objects": set()})
                if call["kind"]:  # вид, под которым объект встречается чаще всего
                    c["kinds"][call["kind"]] = c["kinds"].get(call["kind"], 0) + 1
                c["procs"] += 1
                c["objects"].add(f"{key[0]}.{key[1]}")
        if not counts:
            return ("Сводка недоступна: в индексе нет поля sql_calls (нужна переиндексация новым парсером). "
                    "Места вызова конкретной процедуры: find_sql_usage(\"Имя\").")
        for c in counts.values():
            c["kind"] = max(c["kinds"], key=lambda k: (c["kinds"][k], -SQL_KIND_ORDER.get(k, 3))) if c["kinds"] else ""
            c["label"] = SQL_KIND_LABELS.get(c["kind"], c["kind"])
            # Вид по коду 1С («from dbo.X» - таблица) уточняется снимком SQL: X бывает представлением
            snap = sql_tools.find(qdrant_client, c["name"]) if SQL_ENABLED and not c["name"].endswith(
                SQL_DYNAMIC_SUFFIX) else None
            if snap and snap.get("kind") in sql_tools.KIND_LABELS:
                c["label"] = sql_tools.KIND_LABELS[snap["kind"]]
                c["kind"] = c["kind"] or "?"
        rows = sorted(counts.values(), key=lambda c: (-c["procs"], c["name"].lower()))
        label_order = {SQL_KIND_LABELS[k]: o for k, o in SQL_KIND_ORDER.items()}
        by_kind: Dict[str, int] = {}
        for c in rows:
            by_kind[c["label"]] = by_kind.get(c["label"], 0) + 1
        kinds = ", ".join(f"{k}: {n}" for k, n in
                          sorted(by_kind.items(), key=lambda kv: (label_order.get(kv[0], 3), kv[0])))
        out = [f"Объекты SQL, используемые в 1С: {len(rows)} ({kinds})"
               + (f" (в {object_name})" if object_name else ""),
               "", "Процедур 1С | Объектов 1С | Вид           | Объект SQL"]
        out += [f"{c['procs']:11d} | {len(c['objects']):11d} | "
                f"{c['label']:13s} | {c['name']}" for c in rows[:limit]]
        if len(rows) > limit:
            out.append(f"⚠️ обрезано: показано {limit} из {len(rows)}, увеличьте limit")
        if any(not c["kind"] for c in rows):
            out.append("«?» - вид не определён: индекс разобран парсером, который не различал процедуры, "
                       "функции и таблицы (нужна переиндексация).")
        if any(c["name"].endswith(SQL_DYNAMIC_SUFFIX) for c in rows):
            out.append(f"«Имя{SQL_DYNAMIC_SUFFIX}» - имя собирается в коде, известно начало.")
        out.append("")
        out.append("💡 Места вызова: find_sql_usage(\"Имя\").")
        return "\n".join(out)

    hits = []
    if not name.endswith(SQL_DYNAMIC_SUFFIX):
        hits = _code_search(_sql_call_pattern([name] + extra), object_name=object_name)
    known = {_hit_key(h) for h in hits}
    hits += [h for h in _sql_dynamic_hits(name, object_name) if _hit_key(h) not in known]
    call_re = None if name.endswith(SQL_DYNAMIC_SUFFIX) else _sql_call_pattern([name] + extra)
    hits = [h for h in hits if not h["text"].strip().startswith("//")
            and not (call_re and not h.get("dynamic") and _in_sql_comment(h["text"], call_re))]
    hits.sort(key=lambda h: tuple(x or "" for x in _hit_key(h)[:3]) + (h["line"],))
    corpus = _code_corpus()
    sql_part = _sql_usage_section(name, extra)
    what = f"«{name}»" + (f" и таблицам объекта ({len(extra)}, перечислены выше)" if extra else "")
    if not hits:
        hint = ("" if SQL_PROC_WRAPPERS else
                "\nВызовы через процедуру-обёртку (Обёртка(\"Имя\", ...)) так находятся, только если обёртка "
                "задана в настройке сервера SQL_PROC_WRAPPERS; иначе ищите имя в кавычках через search_code_text.")
        return (f"Обращений к объекту SQL {what} в коде 1С не найдено (источник: {corpus['source']}).\n"
                "Проверьте имя; динамический SQL (exec(@sql), имя в переменной) так не находится." + hint
                + ("\n" + "\n".join(sql_part) if sql_part else ""))
    g = _call_graph()
    by_key = {_proc_key(p): p for p in g["items"]}
    groups: Dict[tuple, List[Dict[str, Any]]] = {}
    for h in hits:
        groups.setdefault((h["object_type"], h["object_name"], h["module_name"], h["proc"]), []).append(h)
    all_names = [name] + extra
    for h in hits:
        idx = h["line"] - h["first"] if h.get("lines") else 0
        before = h["lines"][max(0, idx - 15):idx] if h.get("lines") else None
        h["access"] = ("вызывает" if h.get("dynamic") or name.endswith(SQL_DYNAMIC_SUFFIX)
                       else _sql_access_kind(h["text"], all_names, before))
    by_access: Dict[str, set] = {}
    for key, lines in groups.items():
        for h in lines:
            by_access.setdefault(h["access"], set()).add(key)
    access = ", ".join(f"{a}: {len(by_access[a])}" for a in ("пишет", "читает", "вызывает") if a in by_access)
    out = [f"🗄️ Обращения к объекту SQL {what}: {len(hits)} строк в {len(groups)} процедурах 1С ({access})",
           f"Источник: {corpus['source']}", ""]
    wrappers = []
    shown = 0
    for key, lines in sorted(groups.items(), key=lambda kv: tuple(x or "" for x in kv[0])):
        proc = by_key.get(key)
        label = f"{key[0]}.{key[1]}.{key[2]}" + (f".{key[3]}" if key[3] else " (вне процедур)")
        mark = ""
        if proc and proc.get("is_export") and key[0] == "ОбщийМодуль" or (
                proc and proc.get("is_export") and key[2] == "МодульМенеджера"):
            callers = _find_callers(proc)
            mark = f"  ← обёртка, вызывающих: {len(callers)}"
            wrappers.append((label, len(callers)))
        out.append(f"📄 {label}{mark}")
        for h in lines:
            if shown >= limit:
                break
            dyn = f"  [имя частично: {h['dynamic']}]" if h.get("dynamic") else ""
            out.append(f"   {h['line']} [{h['access']}]: {h['text'].strip()[:200]}{dyn}")
            shown += 1
        if shown >= limit and shown < len(hits):
            out.append(f"⚠️ обрезано: показано {limit} из {len(hits)} строк, увеличьте limit")
            break
    if wrappers:
        out.append("")
        out.append("Обёртки (экспортные процедуры, через которые SQL вызывается косвенно):")
        out += [f"   {w} - вызывающих {n}: analyze_procedure_calls(..., direction=\"callers\")" for w, n in wrappers]
    out += sql_part
    out.append("")
    if SQL_ENABLED and name.endswith(SQL_DYNAMIC_SUFFIX):
        prefix = name.rstrip(SQL_DYNAMIC_SUFFIX).lower()
        matches = sorted(o["name"] for o in sql_tools.objects(qdrant_client)["items"]
                         if o["name"].lower().startswith(prefix) and o.get("kind") == "procedure")
        out.append(f"🗄️ Процедуры снимка с таким началом ({len(matches)}): " + ", ".join(matches[:40])
                   if matches else "🗄️ Процедур с таким началом в снимке SQL нет.")
        out.append("💡 Текст: get_sql_object_code(\"Имя\")")
    else:
        if not SQL_ENABLED:
            out.append(f"💡 Объект SQL: dbo.{name}")
        elif sql_tools.find(qdrant_client, name):  # нет в снимке - подсказка вела бы в пустоту
            out.append(f"💡 Текст: get_sql_object_code(\"{name}\")")
    return "\n".join(out)


def _resolve_sql_name(raw: str) -> tuple:
    """find_sql_usage: имена в SQL для имени объекта 1С, таблицы базы или представления.

    Источники: структура хранения (таблицы объекта: _InfoRg326, таблицы ТЧ) и снимок SQL (представления
    объекта по шаблону SQL_TABLE_NAME_PATTERN, архивы, производные представления). ([имена], "") - искать имя
    как есть; ([основное, ...остальные], пояснение) - сопоставлено; (None, список вариантов) - несколько объектов."""
    raw = (raw or "").strip()
    if not (SQL_ENABLED or STORAGE_ENABLED):
        return [raw], ""
    candidates, prefix = [], "объект 1С "
    head, _, tail = raw.partition(".")
    if tail and head in sql_tools.SQL_KIND_PREFIXES:  # РегистрСведений.ТоварРезерв
        in_storage = STORAGE_ENABLED and bool(storage_tools.index(qdrant_client)["by_object"].get(raw))
        if not (_object_exists(head, tail) or in_storage):
            return [tail], f"ℹ️ Объекта 1С {head}.{tail} в конфигурации нет - ниже поиск по имени «{tail}» как есть."
        candidates = [(head, tail)]
    else:
        name = sql_tools.object_name(raw) or raw
        snap = sql_tools.find(qdrant_client, name) if SQL_ENABLED else None
        if snap:  # объект снимка: представление над таблицей 1С - ещё и сама таблица
            return _resolve_snapshot_view(raw, snap)
        if re.match(r"^_[A-Za-z]+\d+", name):  # _InfoRg326 -> объект 1С
            info = storage_tools.table_info(qdrant_client, name) if STORAGE_ENABLED else None
            if info and info.get("object_type") and info.get("object_name"):
                candidates = [(info["object_type"], info["object_name"])]
                prefix = "таблица в базе объекта 1С "
            elif SQL_ENABLED and SQL_TABLE_NAME_PATTERN:  # без структуры - по представлению над таблицей
                views = [o["name"] for o in sql_tools.objects(qdrant_client)["items"]
                         if ((o.get("table_1c") or {}).get("db_table") or "").lower() == name.lower()
                         and not o.get("copy_of")]
                mapped = {m[:2] for m in (sql_tools.object_for_view(v, _object_exists) for v in views)
                          if m and not m[2] and _object_exists(m[0], m[1])}
                if len(mapped) != 1:
                    if len(views) == 1:
                        return views, f"ℹ️ «{name}» - таблица 1С в базе; представление над ней в снимке SQL: «{views[0]}»."
                    return [raw], ""
                candidates = list(mapped)
                prefix = "таблица в базе объекта 1С "
            else:
                return [raw], ("" if not STORAGE_ENABLED else
                               f"ℹ️ Таблицы «{name}» в структуре хранения нет - ищется имя как есть.")
        else:
            candidates = [(o.get("object_type"), o.get("object_name"))
                          for o in _name_index(COLLECTION_OBJECTS, ["object_type", "object_name"])
                          if (o.get("object_name") or "").lower() == name.lower()
                          and o.get("object_type") in sql_tools.SQL_KIND_PREFIXES]
    if not candidates:
        return [raw], ""
    found = []
    for t, n in candidates:
        tables = (sql_tools.object_tables(qdrant_client, t, n, _object_exists) if SQL_ENABLED
                  else {"main": None, "parts": [], "archive": [], "other": [], "db_table": None, "db_tables": [],
                        "derived": []})
        db = ([x["db_table"] for x in storage_tools.object_tables(qdrant_client, t, n, with_fields=False)]
              if STORAGE_ENABLED else [])
        names = sql_tools.object_table_names(tables)
        names += [x for x in db if x.lower() not in {y.lower() for y in names}]
        found.append((t, n, tables, db, names))
    with_names = [f for f in found if f[4]]
    if not with_names:
        objs = ", ".join(f"{t}.{n}" for t, n, *_ in found)
        return [raw], (f"ℹ️ «{raw}» - {prefix}{objs}; ни таблиц в структуре хранения, ни представлений в снимке "
                       f"SQL у него нет - ниже поиск по имени «{raw}» как есть.")
    if len(with_names) > 1:
        return None, (f"«{raw}» - несколько объектов 1С; укажите имя:\n"
                      + "\n".join(f"   {t}.{n} → find_sql_usage(\"{t}.{n}\")" for t, n, *_ in with_names))
    t, n, tables, db, names = with_names[0]
    where = []
    if SQL_ENABLED and sql_tools.object_table_names(tables):
        where.append("в снимке SQL: " + ("" if tables["main"] else "представления объекта нет; ")
                     + "; ".join(sql_tools.describe_object_tables(tables)))
    if db:
        where.append("таблицы в базе: " + ", ".join(db))
    note = f"ℹ️ «{raw}» - {prefix}{t}.{n}; " + "; ".join(where) + ". Ищутся все эти имена."
    if tables["derived"]:
        note += (f"\n   Производные представления над теми же данными (ищите отдельно): "
                 f"{', '.join(tables['derived'])}.")
    if not SQL_ENABLED:
        note += "\n   Снимка SQL нет: обращения из процедур и представлений базы не проверены."
    note += f"\n   Все обращения к объекту из 1С и SQL: find_object_references; колонки: get_db_table(\"{t}.{n}\")." \
        if STORAGE_ENABLED else "\n   Все обращения к объекту из 1С и SQL: find_object_references."
    return names, note


def _resolve_snapshot_view(raw: str, snap: Dict[str, Any]) -> tuple:
    """Имя - объект снимка SQL. Для представления над таблицей 1С ищется и сама таблица (её читают и другие
    представления мимо этого); объект 1С и остальные его имена - в пояснении, без расширения поиска."""
    db_table = (snap.get("table_1c") or {}).get("db_table")
    if not db_table or snap.get("kind") != "view":
        return [raw], ""
    obj = None
    if STORAGE_ENABLED:
        info = storage_tools.table_info(qdrant_client, db_table)
        if info and info.get("object_type"):
            obj = (info["object_type"], info["object_name"], info.get("part") or "")
    if not obj:
        mapped = sql_tools.object_for_view(snap["name"], _object_exists)
        if mapped and _object_exists(mapped[0], mapped[1]):
            obj = (mapped[0], mapped[1], f"ТабличнаяЧасть.{mapped[2]}" if mapped[2] else "")
    what = f"{obj[0]}.{obj[1]}" + (f" ({obj[2]})" if obj and obj[2] else "") if obj else "объект 1С не определён"
    note = f"ℹ️ «{snap['name']}» - представление над таблицей {db_table} ({what}); ищутся оба имени."
    if obj:
        others = []
        if SQL_TABLE_NAME_PATTERN:
            tables = sql_tools.object_tables(qdrant_client, obj[0], obj[1], _object_exists)
            others = [x for x in sql_tools.object_table_names(tables) + tables["derived"]
                      if x.lower() not in (snap["name"].lower(), db_table.lower())]
        if others:
            note += f"\n   Другие представления и таблицы объекта в снимке SQL: {', '.join(others)}."
        note += f"\n   Все обращения к объекту: find_sql_usage(\"{obj[0]}.{obj[1]}\")."
    return [raw, db_table], note


def _sql_usage_section(name: str, extra: List[str] | None = None) -> List[str]:
    """find_sql_usage: какие SQL-объекты базы обращаются к name (и к таблицам extra), есть ли name в снимке."""
    if not SQL_ENABLED or name.endswith(SQL_DYNAMIC_SUFFIX):
        return []
    obj = sql_tools.find(qdrant_client, name)
    users = sql_tools.users_of(qdrant_client, name)
    out = ["", f"🗄️ В SQL ({sql_tools.snapshot_line(qdrant_client)}):"]
    if obj:
        out.append(f"   {sql_tools.kind_label(obj)} {obj['name']}" + sql_tools.version_mark(qdrant_client, obj)
                   + f" - текст: get_sql_object_code(\"{obj['name']}\")")
    elif re.match(r"^_[A-Za-z]+\d+", name):
        out.append(f"   {name} - таблица 1С (в снимок не входит, ищутся обращения к ней).")
    elif sql_tools.external_location(users, name):
        out.append(f"   «{name}» - объект другой базы (в снимок не входит): "
                   + ", ".join(sql_tools.external_location(users, name)[:5]))
    else:
        out.append(f"   ⚠️ Объекта «{name}» в снимке нет (другая база, удалён или переименован).")
    if users:
        out.append(f"   Обращаются из SQL ({len(users)}):")
        out += sql_tools._format_users(users, name, client=qdrant_client)
        writers = [o["name"] for o, rel in users
                   if rel == sql_tools.EXT_WRITE and not sql_tools.is_secondary(qdrant_client, o)]
        if writers and not obj:
            out.append(f"   💡 Кто и когда запускает {writers[0]}: get_sql_object_code(\"{writers[0]}\") - «Кто использует»")
    for t in extra or []:
        t_users = sql_tools.users_of(qdrant_client, t)
        if t_users:
            out.append(f"   {t} - обращаются из SQL ({len(t_users)}):")
            out += ["   " + line for line in sql_tools._format_users(t_users, t, limit=15, client=qdrant_client)]
    return out


def _in_sql_comment(text: str, pattern: "re.Pattern") -> bool:
    """Строка кода 1С, где все совпадения стоят после «--» - комментарий внутри текста SQL-запроса
    (|--exec [dbo].[X]), а не обращение."""
    matches = list(pattern.finditer(text))
    return bool(matches) and all("--" in text[:m.start()] for m in matches)


def _sql_callers_1c(name: str) -> List[str]:
    labels = []
    pattern = _sql_call_pattern(name)
    hits = [h for h in _code_search(pattern) if not _in_sql_comment(h["text"], pattern)]
    hits += _sql_dynamic_hits(name, None)  # Обёртка("Префикс_" + ...) - имя собирается в коде
    for h in hits:
        if h["text"].strip().startswith("//"):
            continue
        label = f"{h['object_type']}.{h['object_name']}.{h['module_name']}" + (f".{h['proc']}" if h["proc"] else "")
        if label not in labels:
            labels.append(label)
    return labels


def _trie_pattern(words: List[str]) -> str:
    """Альтернатива слов в виде префиксного дерева: (?:абв|абг) -> аб(?:в|г). Для сотен имён на корпусе
    кода 1С (17 млн символов) - секунды вместо десятков секунд у плоской «a|b|c» (re перебирает её подряд)."""
    trie: Dict[str, Any] = {}
    for w in words:
        node = trie
        for ch in w:
            node = node.setdefault(ch, {})
        node[""] = {}

    def build(node: Dict[str, Any]) -> str:
        alts = [re.escape(ch) + build(child) for ch, child in sorted(node.items()) if ch]
        if not alts:
            return ""
        body = alts[0] if len(alts) == 1 and "" not in node else "(?:" + "|".join(alts) + ")"
        return body + ("?" if "" in node else "")
    return build(trie)


def _bsl_ref_commented(prefix: str) -> bool:
    """Упоминание закомментировано: в строке перед ним // (BSL и язык запросов) или -- (SQL в тексте запроса).
    // внутри строкового литерала («http://») тоже считается комментарием - редкий пропуск, зато хвост
    «Выполнить(...); // было usp_X» не засчитывается вызовом старой версии."""
    return "//" in prefix or "--" in prefix


def _sql_refs_1c(names: List[str]) -> Optional[Dict[str, List[str]]]:
    """Какие объекты 1С упоминают имена SQL (версии процедур и таблицы, которые они пишут) - для
    sql_tools.versions: {имя в нижнем регистре: ["Тип.Имя"]}. Один проход по корпусу кода одним шаблоном;
    закомментированное (//, -- в тексте запроса) не в счёт. Копии объектов 1С по имени не отбрасываются:
    Отчет.СтатистикаУпаковки3 - «копия» по имени, а на деле отчёт действующей процедуры.
    None - корпус кода 1С пуст (индекс ещё грузится): «никто не вызывает» сказать нельзя."""
    entries = _code_corpus()["entries"]
    if not entries:
        return None
    wanted = sorted({n.lower() for n in names if n})
    if not wanted:
        return {}
    rx = re.compile(r"(?<!\w)(?:" + _trie_pattern(wanted) + r")(?!\w)")
    found: Dict[str, List[str]] = {}
    for (otype, oname, _mname, _first, text, _items) in entries:
        label = f"{otype}.{oname}"
        low = text.lower()
        for m in rx.finditer(low):
            prefix = low[low.rfind("\n", 0, m.start()) + 1:m.start()]
            if _bsl_ref_commented(prefix):
                continue
            labels = found.setdefault(m.group(), [])
            if label not in labels:
                labels.append(label)
    return found


def _refs_1c_stamp() -> Any:
    """Штамп данных 1С для кеша версий SQL: 1c_meta.loaded_at; без него (старый загрузчик) - время сборки
    корпуса кода 1С (корпус пересобирается при смене числа точек), иначе перезагрузка 1С кеш не сбросит."""
    loaded_at = _index_loaded_at()
    return loaded_at if loaded_at is not None else ("corpus", _code_corpus_cache.get("time"))


sql_tools.set_refs_1c(_sql_refs_1c, _refs_1c_stamp)


def _object_exists(object_type: str, object_name: str) -> bool:
    return any(o.get("object_type") == object_type and o.get("object_name") == object_name
               for o in _name_index(COLLECTION_OBJECTS, ["object_type", "object_name"]))


def get_sql_object_code(name: str, start_line: int | None = None, end_line: int | None = None) -> str:
    """Текст и связи объекта SQL базы: хранимой процедуры, представления, функции, триггера, таблицы.

    Ответ: вид, база и дата снимка, параметры, описание (комментарий в начале), что объект вызывает, читает,
    изменяет (insert/update/delete/merge), внешние объекты (другие базы, linked server), кто его использует
    (код 1С и другие SQL-объекты), для представления - таблица и поля 1С, для таблицы - колонки и индексы,
    версии (X, X3, X_old, X_2024_01_01) - по порядку использования (вызовы из SQL и 1С, чтение результата, дата
    изменения) - и текст с номерами строк как в файле скрипта (шапка SSMS в текст не входит, номера её учитывают).
    Таблица другой базы (linked server, база обмена) в снимок не входит - для неё ответ: полное имя и какие
    объекты снимка в неё пишут / читают (например, процедура выгрузки, которую запускает задание SQL Agent).

    Args:
        name: имя объекта без схемы (ИмяПроцедуры) или dbo.ИмяПроцедуры; для объекта другой базы - имя таблицы
            (СтатистикаСотрудников) или полное (Сервер.База.dbo.Таблица)
        start_line: Номер строки файла, с которой начать (как в выводе). Без диапазона длинный текст - первые 600 строк, а текст
            длиннее 200 строк начинается со «Структуры текста» (строки → операции и разделы): по ней выбирайте
            диапазон; следующая часть - из маркера «далее … start_line=N»
        end_line: Номер последней строки файла (без неё при заданном start_line - до конца текста)

    Examples:
        get_sql_object_code("ИмяПроцедуры")
        get_sql_object_code("ИмяПроцедуры", start_line=600, end_line=900)
    """
    try:
        obj = sql_tools.find(qdrant_client, name)
        if not obj:
            users = sql_tools.users_of(qdrant_client, name)
            where = sql_tools.external_location(users, name)
            if where:
                # Таблица другой базы (linked server, база обмена): текста нет, но видно, кто в неё пишет
                return "\n".join(
                    [f"# 🗄️ «{name}» - объект другой базы, в снимок не входит ({sql_tools.snapshot_line(qdrant_client)})",
                     "Полное имя: " + ", ".join(where[:5]), "", f"**Обращаются из SQL ({len(users)}):**"]
                    + sql_tools._format_users(users, name, client=qdrant_client)
                    + ["", "💡 Текст обращающегося объекта: get_sql_object_code(\""
                       + next((o["name"] for o, _ in users if not sql_tools.is_secondary(qdrant_client, o)),
                              users[0][0]["name"])
                       + "\"); обращения из 1С: find_sql_usage(\"" + name + "\")"])
            similar = sorted(o["name"] for o in sql_tools.objects(qdrant_client)["items"]
                             if sql_tools.object_name(name).lower() in o["name"].lower())[:20]
            return (f"❌ Объекта SQL «{name}» в снимке нет ({sql_tools.snapshot_line(qdrant_client)})."
                    + (f"\nПохожие: {', '.join(similar)}" if similar else "")
                    + "\n💡 Поиск: search_sql_objects(\"описание\") или search_code_text(\"текст\", scope=\"sql\")")
        return sql_tools.format_object(qdrant_client, obj, start_line, end_line, _sql_callers_1c, _object_exists)
    except Exception as e:
        logger.exception("get_sql_object_code")
        return f"❌ Ошибка: {e}"


_sql_lex_cache: Dict[str, Any] = {}


_SQL_WRITE_OPS = {"insert", "update", "delete", "merge", "truncate", "select into"}
# 9.5: при равных совпадениях процедура / функция (там логика) важнее представления или таблицы с похожим именем
_SQL_KIND_WEIGHT = {"procedure": 1.0, "function": 0.9, "trigger": 0.9, "view": 0.75, "table": 0.75}


def _sql_lex_index() -> Dict[str, Any]:
    """Слова имён SQL-объектов и имён таблиц, которые они пишут / читают (и в других базах);
    пересобирается вместе с кешем объектов снимка. Запись: [(объект, слова имени, пишет, читает)]."""
    items = sql_tools.objects(qdrant_client)["items"]
    cache = _sql_lex_cache
    if cache.get("items") is items:
        return cache
    with _CACHE_BUILD_LOCK:
        # Пока ждали, снимок мог обновиться. objects() под этой блокировкой берёт _objects_lock - обратного
        # порядка нет: под _objects_lock код mcp_server не вызывается
        items = sql_tools.objects(qdrant_client)["items"]
        return _sql_lex_cache if _sql_lex_cache.get("items") is items else _sql_lex_build(items)


def _sql_lex_build(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    global _sql_lex_cache
    entries = []
    for o in items:
        written = list(o.get("writes") or [])
        read = list(o.get("reads") or [])
        for ref, ops in (o.get("external_ops") or {}).items():
            (written if set(ops or []) & _SQL_WRITE_OPS else read).append(sql_tools.object_name(ref).rstrip("*"))
        entries.append((o, set(_name_words(o.get("name"))), {w for t in written for w in _name_words(t)},
                        {w for t in read for w in _name_words(t)}))
    _sql_lex_cache = {"items": items, "entries": entries, "df": {}}
    return _sql_lex_cache


def _strong_sql_match(o: Dict[str, Any], why: str) -> bool:
    """Сильное совпадение lexical_sql_search (9.5): две основы запроса в имени и в изменяемых таблицах (читаемые
    не в счёт) или код (не представление / таблица), который пишет таблицу со словом запроса."""
    parts = {p.split(":", 1)[0].strip(): p.split(":", 1)[1].split(",") for p in why.split(";") if ":" in p}
    stems = len(parts.get("имя", [])) + len(parts.get("пишет", []))
    return stems >= 2 or (bool(parts.get("пишет")) and o.get("kind") not in ("view", "table"))


def lexical_sql_search(query: str, kind: str | None = None, limit: int = 20) -> List[tuple]:
    """SQL-объекты, в имени которых (или в именах таблиц, которые они пишут / читают) есть основы слов запроса.
    [(объект, оценка, "имя: основы; пишет: основы; читает: основы")] по убыванию оценки; копии - после оригиналов.
    Кандидат: основа в имени объекта или в имени таблицы, которую он изменяет (в т.ч. в другой базе: процедура
    выгрузки ЭкспортСтатистики → СтатистикаСотрудников); только в читаемых таблицах - две основы или одна редкая.
    Оценка: IDF основ (имя и изменяемые таблицы - полный вес, читаемые - треть) × вес вида (процедура выше
    представления с тем же словом в имени)."""
    words = [w for w in re.split(r"[^\wА-Яа-яЁё]+", (query or "").lower()) if w]
    stems = [st for st in _query_stems([w for w in words if len(w) >= 4]) if st not in _LEX_STOP_STEMS]
    if not stems:
        return []
    index = _sql_lex_index()
    total = len(index["entries"]) or 1

    def df(st: str) -> int:
        if st not in index["df"]:
            index["df"][st] = sum(1 for _, nw, ww, rw in index["entries"]
                                  if any(w.startswith(st) for w in nw | ww | rw))
        return index["df"][st]

    idf = {st: math.log((total + 1) / (df(st) + 1)) for st in stems}
    rare = {st for st in stems if df(st) <= 10}
    scored = []
    for o, name_words, write_words, read_words in index["entries"]:
        if kind and o.get("kind") != kind:
            continue
        in_name = [st for st in stems if any(w.startswith(st) for w in name_words)]
        in_writes = [st for st in stems if st not in in_name and any(w.startswith(st) for w in write_words)]
        in_reads = [st for st in stems if st not in in_name and st not in in_writes
                    and any(w.startswith(st) for w in read_words)]
        matched = in_name + in_writes + in_reads
        if not matched:
            continue
        if not (in_name or in_writes) and len(matched) < 2 and not (len(stems) <= 2 and set(matched) & rare):
            continue
        score = (sum(idf[st] for st in in_name + in_writes) + sum(idf[st] for st in in_reads) / 3)             * _SQL_KIND_WEIGHT.get(o.get("kind"), 0.75)
        why = "; ".join(x for x in (("имя: " + ", ".join(in_name)) if in_name else "",
                                    ("пишет: " + ", ".join(in_writes)) if in_writes else "",
                                    ("читает: " + ", ".join(in_reads)) if in_reads else "") if x)
        scored.append((o, score, why))
    scored.sort(key=lambda x: (sql_tools.is_secondary(qdrant_client, x[0]), -x[1], len(x[0]["name"])))
    return scored[:limit]


def _with_active_versions(found: List[Dict[str, Any]], kind: Optional[str], limit: int) -> List[Dict[str, Any]]:
    """Устаревшая версия в выдаче, а действующей нет (она хуже совпала с запросом: ЭкспортСтатистикаУпаковки3
    уходила за limit) - действующую ставим сразу после устаревшей. Не больше limit: с конца снимаются сначала
    одиночные объекты, затем пары «устаревшая + действующая» целиком (пара не разрывается); одна пара больше
    limit (limit=1) - остаётся устаревшая.
    Версия, которую тоже вызывают (used), но не действующая, стоит на своём месте (не уходит в конец, как
    устаревшая) - действующую ставим перед ней, даже если в выдаче она ниже: иначе ЭкспортСтатистикаУпаковки
    (имя короче) шла выше действующей ЭкспортСтатистикаУпаковки3."""
    names = {o["name"] for o in found}
    placed: set = set()
    groups: List[List[Dict[str, Any]]] = []
    for o in found:
        if o["name"] in placed:   # действующая уже поставлена перед своей used-версией
            continue
        group = [o]
        info = sql_tools.version_of(qdrant_client, o)
        if info and info["active"] and info["active"] != o["name"] and info["active"] not in placed \
                and (not kind or o.get("kind") == kind):
            if info["status"] == sql_tools.VERSION_STALE and info["active"] not in names:
                active = sql_tools.find(qdrant_client, info["active"], kind=o.get("kind"))
                if active:
                    group.append(active)
            elif info["status"] == sql_tools.VERSION_USED:
                active = next((x for x in found if x["name"] == info["active"] and x.get("kind") == o.get("kind")),
                              None) or sql_tools.find(qdrant_client, info["active"], kind=o.get("kind"))
                if active:
                    group.insert(0, active)
        for x in group:
            names.add(x["name"])
            placed.add(x["name"])
        groups.append(group)
    while sum(len(g) for g in groups) > limit and len(groups) > 1:
        singles = [i for i, g in enumerate(groups) if len(g) == 1]
        del groups[singles[-1] if singles else -1]
    return [o for g in groups for o in g][:limit]


def search_sql_objects(query: str, kind: Literal["procedure", "view", "function", "trigger", "table"] | None = None,
                       limit: int = 10) -> str:
    """Поиск объектов SQL базы по имени и смыслу (описание, параметры, какие таблицы изменяет).

    Сначала совпадения имени (подстрока), затем вместе - слова запроса в имени объекта и в именах таблиц, которые он
    пишет / читает (в том числе в других базах; «совпадение: …» в строке), и семантический поиск. Копии
    (X_2024_01_01) помечены, если версии не рассчитаны. Версии одного объекта (X, X3, X_old) упорядочены по
    использованию (вызовы и чтение результата): используемая - на месте, остальные - после; рядом с менее
    используемой - самая используемая, даже если запросу она не совпала.

    Args:
        query: часть имени или описание задачи ("резерв товара в адресе", "статистика сборки")
        kind: procedure | view | function | trigger | table
        limit: сколько показать

    Examples:
        search_sql_objects("резерв")
        search_sql_objects("импорт перемещений", kind="procedure")
    """
    try:
        limit = max(1, min(int(limit or 10), 50))
        q = query.strip().lower()
        items = sql_tools.objects(qdrant_client)["items"]
        secondary = lambda o: sql_tools.is_secondary(qdrant_client, o)  # noqa: E731
        by_name = [o for o in items if q and q in o["name"].lower() and (not kind or o.get("kind") == kind)]
        by_name.sort(key=lambda o: (secondary(o), len(o["name"])))
        found = by_name[:limit]
        seen = {o["name"] for o in found}
        sem_error = None
        why: Dict[str, str] = {}
        if len(found) < limit:
            # Основы слов запроса ↔ слова имени и таблиц, которые объект пишет / читает (запрос из нескольких
            # слов как подстрока имени не совпадает никогда), слитые с семантикой (RRF)
            lexical = lexical_sql_search(query, kind, limit * 2)
            try:
                semantic = sql_tools.semantic_search(qdrant_client, get_query_embedding(query), kind, limit * 2)
            except Exception as e:  # совпадения по имени и словам не теряем
                semantic, sem_error = [], _semantic_unavailable("search_sql_objects", e,
                                                                'search_code_text(..., scope="sql")')
            fused: Dict[str, Dict[str, Any]] = {}
            for rank, (o, _, matched) in enumerate(lexical, 1):
                fused.setdefault(o["name"], {"o": o, "rrf": 0.0})["rrf"] += 1 / (LEX_RRF_K + rank)
                why[o["name"]] = matched
            by_lower = sql_tools.objects(qdrant_client)["by_name"]
            for rank, o in enumerate(semantic, 1):
                full = (by_lower.get(o["name"].lower()) or [o])[0]  # в семантике payload урезан
                fused.setdefault(o["name"], {"o": full, "rrf": 0.0})["rrf"] += 1 / (LEX_RRF_K + rank)
            # 9.5: сначала сильные лексические совпадения - по их оценке (IDF × вид): две основы запроса в имени /
            # в изменяемых таблицах или процедура, которая пишет таблицу со словом запроса; затем остальное по RRF.
            # Иначе представления с одним частым словом в имени, найденные и словами, и семантикой, вытесняют
            # процедуру, которая пишет нужную таблицу (ЭкспортСтатистики → СтатистикаСотрудников)
            strong = {o["name"]: score for o, score, matched in lexical if _strong_sql_match(o, matched)}
            for entry in sorted(fused.values(), key=lambda x: (secondary(x["o"]),
                                                              x["o"]["name"] not in strong,
                                                              -strong.get(x["o"]["name"], 0), -x["rrf"])):
                o = entry["o"]
                if o["name"] not in seen and len(found) < limit:
                    found.append(o)
                    seen.add(o["name"])
        found = _with_active_versions(found, kind, limit)
        if not found and sem_error:
            return f"SQL-объектов с «{query}» в имени нет.\n{sem_error}"
        if not found:
            return f"По запросу «{query}» SQL-объектов не найдено ({sql_tools.snapshot_line(qdrant_client)})."
        out = [f"🗄️ SQL-объекты по запросу «{query}»: {len(found)} ({sql_tools.snapshot_line(qdrant_client)})", ""]
        if sem_error:
            out += [sem_error, ""]
        for o in found:
            line = f"- {sql_tools.kind_label(o)} **{o['name']}**" + sql_tools.version_mark(qdrant_client, o)
            if o.get("writes"):
                line += f"; изменяет: {', '.join(o['writes'][:6])}"
            ext_writes = [n for n, ops in (o.get("external_ops") or {}).items()
                          if set(ops or []) & {"insert", "update", "delete", "merge"}]
            if ext_writes:
                line += f"; пишет во внешние базы: {', '.join(ext_writes[:3])}"
            if o.get("comment"):
                line += f" - {o['comment'].splitlines()[0][:120]}"
            if why.get(o["name"]):
                line += f" (совпадение: {why[o['name']]})"
            out.append(line)
        out += ["", "💡 Текст и связи: get_sql_object_code(\"Имя\")"]
        return "\n".join(out)
    except Exception as e:
        logger.exception("search_sql_objects")
        return f"❌ Ошибка поиска: {e}"


if SQL_ENABLED:
    tool(get_sql_object_code)
    tool(search_sql_objects)


def _storage_header() -> List[str]:
    src = storage_tools.source(qdrant_client)
    label = " ".join(x for x in (src.get("config_name"), src.get("config_version")) if x) or "?"
    out = [f"🗄️ Структура хранения базы ({label}, выгружена {src.get('generated_at') or '?'} UTC)"]
    out += [f"⚠️ {w}" for w in storage_tools.warnings(src)]
    return out + [""]


def _storage_types(tables: List[Dict[str, Any]]) -> Dict[str, str]:
    """Типы реквизитов для простых колонок `_FldNNN` (вид значения в колонках и подсказках get_db_table)."""
    try:
        return storage_tools.metadata_types(get_object_by_name, tables)
    except Exception:
        logger.exception("storage types")
        return {}


def _storage_view_target(raw: str) -> tuple | None:
    """get_db_table: имя представления SQL -> (object_key, табличная часть, пояснение) или None.
    Представление из снимка SQL - по его таблице 1С; иначе - по шаблону имени «Вид_Имя[_ТабличнаяЧасть]»."""
    by_object = storage_tools.index(qdrant_client)["by_object"]
    snap = sql_tools.find(qdrant_client, raw) if SQL_ENABLED else None
    db_table = (snap.get("table_1c") or {}).get("db_table") if snap else None
    if db_table:
        info = storage_tools.table_info(qdrant_client, db_table) or {}
        if info.get("object_key") in by_object:
            return (info["object_key"], info.get("part") or "",
                    f"ℹ️ «{raw}» - представление SQL над таблицей {info['db_table']} ({info['object_key']}).")
    mapped = sql_tools.object_for_view(raw, _object_exists)
    if mapped and f"{mapped[0]}.{mapped[1]}" in by_object:
        key = f"{mapped[0]}.{mapped[1]}"
        return key, mapped[2], f"ℹ️ «{raw}» - по имени представления: {key}" + (f", ТЧ {mapped[2]}." if mapped[2] else ".")
    return None


def get_db_table(name: str, include_service: bool = False) -> str:
    """Таблицы и колонки базы 1С (структура хранения): как объект 1С хранится в SQL и что значит колонка.
    Используйте перед запросом к данным базы, чтобы взять точные имена таблиц и колонок (не угадывать
    `_InfoRgNNN` / `_FldNNN`), и чтобы расшифровать результат или текст SQL с такими именами.

    Ответ: таблица (основная, табличные части), колонки с именами 1С (реквизит, измерение, ресурс, общий
    реквизит, стандартное поле), части составного типа (`_TYPE`, `_RTRef`, `_RRRef`), индексы, код типа для
    `_RTRef`, вид значения простых колонок, подсказки для запросов по угодам платформы (ссылка и GUID,
    коды `_TYPE`, булево `binary(1)`, даты +2000, строки, связь ТЧ с шапкой, перечисления).

    Args:
        name: объект 1С ("РегистрСведений.Товары", "Справочник.ТипыТоваров", просто "Товары"),
              табличная часть ("Справочник.ТипыТоваров.ФирмыЗакупки"), таблица базы ("_InfoRg326",
              "_Reference21_VT203", "_AccumRgT12"), колонка ("_Fld338", "_Fld344" - все её части), код типа
              из `_RTRef` ("0x00000025") или представление SQL над таблицей 1С ("РегистрСведений_Товары")
        include_service: показать и служебные таблицы объекта (настройки, предопределённые данные...)

    Examples:
        get_db_table("РегистрСведений.Товары")
        get_db_table("_InfoRg326")
        get_db_table("_Fld338")
    """
    try:
        raw = (name or "").strip()
        if not raw:
            return "Укажите объект 1С, таблицу (_InfoRg326), колонку (_Fld338) или код типа (0x00000025)."
        if re.match(r"^\[?dbo\]?\s*\.", raw, re.IGNORECASE):
            raw = sql_tools.object_name(raw) or raw
        raw = raw.strip("[]")
        out = _storage_header()

        if re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", raw):  # код типа из _RTRef
            t = storage_tools.table_by_ref_code(qdrant_client, int(raw, 16))
            if not t:
                return "\n".join(out + [f"Таблицы с кодом типа {raw} ({int(raw, 16)}) в структуре хранения нет."])
            types = _storage_types([t])
            out += storage_tools.format_table(t, types=types) + [""] + storage_tools.query_hints([t], types)
            return "\n".join(out)

        if storage_tools.FIELD_RE.match(raw):  # колонка (_Fld338 похоже и на имя таблицы - проверяется первой)
            tables = storage_tools.tables_with_field(qdrant_client, raw)
            if not tables:
                return "\n".join(out + [f"Колонки {raw} в структуре хранения нет (другая база или реквизит удалён)."])
            base = raw.lower()
            hl = {f["db"].lower() for t in tables for f in t.get("fields") or []
                  if re.fullmatch(re.escape(base) + r"(dt|ct)?(rref|tref|_\w+)?", f["db"].lower())}
            if len(tables) <= 3:
                types = _storage_types(tables)
                for t in tables:
                    out += storage_tools.format_table(t, hl, types) + [""]
                return "\n".join(out + storage_tools.query_hints(tables, types))
            first = next(f for f in tables[0]["fields"] if f["db"].lower() in hl)
            out.append(f"Колонка {raw}: {first.get('name') or '—'} ({first.get('attr_kind') or 'служебное'}; "
                       f"{first.get('metadata') or ''}) - в {len(tables)} таблицах:")
            out += [f"- `{t['db_table']}` — {t.get('table_name') or t.get('metadata')}" for t in tables]
            out.append("Колонки таблицы: get_db_table(\"_ИмяТаблицы\")")
            return "\n".join(out)

        # таблица базы: _InfoRg326, _AccumRgT12; служебная без номера (_CommonSettings) - если есть в структуре
        t = storage_tools.table(qdrant_client, raw) if raw.startswith("_") else None
        if t or storage_tools.TABLE_RE.match(raw):
            if not t:
                hint = (f" В снимке SQL: get_sql_object_code(\"{raw}\")." if SQL_ENABLED and
                        sql_tools.find(qdrant_client, raw) else "")
                return "\n".join(out + [f"Таблицы {raw} в структуре хранения нет (другая база, объект удалён "
                                         f"или это не таблица 1С).{hint}"])
            types = _storage_types([t])
            out += storage_tools.format_table(t, types=types) + [""] + storage_tools.query_hints([t], types)
            if t.get("object_key"):
                out.append(f"Все таблицы объекта: get_db_table(\"{t['object_key']}\")")
            return "\n".join(out)

        # объект 1С: Вид.Имя[.ТабличнаяЧасть] или просто Имя
        parts = raw.split(".")
        if len(parts) >= 2 and (parts[0] in STORAGE_TABLE_TYPES or  # и служебные: РегламентноеЗадание.Имя
                                storage_tools.index(qdrant_client)["by_object"].get(f"{parts[0]}.{parts[1]}")):
            keys, ts = [f"{parts[0]}.{parts[1]}"], ".".join(parts[2:])
        else:
            keys, ts = storage_tools.object_keys_by_name(qdrant_client, parts[0]), ".".join(parts[1:])
        if not keys or not storage_tools.index(qdrant_client)["by_object"].get(keys[0]):
            view = _storage_view_target(raw)  # имя представления из текста SQL: РегистрСведений_Товары
            if view:
                key, ts, note = view
                keys = [key]
                out.append(note)
        if not keys:
            return "\n".join(out + [f"Объекта «{raw}» в структуре хранения нет. Имя объекта - "
                                     f"search_1c_objects; таблицы базы называются _InfoRgNNN, _ReferenceNNN..."])
        if len(keys) > 1:
            return "\n".join(out + [f"«{raw}» - несколько объектов, уточните:"]
                             + [f"- get_db_table(\"{k}\")" for k in keys])
        object_type, object_name = keys[0].split(".", 1)
        tables = storage_tools.object_tables(qdrant_client, object_type, object_name, include_service)
        if not tables and not include_service and not ts:  # только служебные (регламентное задание...)
            tables = storage_tools.object_tables(qdrant_client, object_type, object_name, True)
            if tables:
                out.append(f"У {keys[0]} только служебные таблицы:")
                include_service = True
        if ts:
            ts_part = ts if ts.startswith("ТабличнаяЧасть.") else f"ТабличнаяЧасть.{ts}"
            tables = [t for t in tables if t.get("part") == ts_part]
        if not tables:
            return "\n".join(out + [f"Таблиц «{raw}» в структуре хранения нет."])
        types = _storage_types(tables)
        for t in tables:
            out += storage_tools.format_table(t, types=types) + [""]
        if not include_service:
            service = [t for t in storage_tools.object_tables(qdrant_client, object_type, object_name, True, False)
                       if t.get("service")]
            if service:
                out.append("Служебные таблицы (include_service=True): "
                           + ", ".join(f"`{t['db_table']}` ({t.get('purpose')})" for t in service))
        out += storage_tools.query_hints(tables, types)
        return "\n".join(out)
    except Exception as e:
        logger.exception("get_db_table")
        return f"❌ Ошибка чтения структуры хранения: {e}"


if STORAGE_ENABLED:
    tool(get_db_table)


# ========================================
# Встроенная справка конфигурации (этап 5Б)
# ========================================
def get_object_help(object_type: str, object_name: str, form_name: str | None = None, lang: str | None = None,
                    section: str | None = None) -> str:
    """Встроенная справка объекта конфигурации (Ext/Help) в markdown: назначение, порядок заполнения,
    бизнес-правила. Используйте, когда вопрос о назначении объекта, его реквизитов и табличных частей или о порядке
    работы пользователя, а не о коде. Справка может устареть: при расхождении с кодом верен код.

    Args:
        object_type: Вид объекта (Справочник, Документ, Отчет, Обработка, Подсистема, Конфигурация ...)
        object_name: Имя объекта; для вложенной подсистемы - имя верхней подсистемы
        form_name: Форма со своей справкой (без него - справка объекта и перечень форм со справкой)
        lang: Код языка (ru, uk ...); по умолчанию - основной язык конфигурации
        section: Часть названия раздела (для больших страниц: сначала оглавление, затем раздел)

    Examples:
        get_object_help("Справочник", "Номенклатура")
        get_object_help("Отчет", "ВаловаяПрибыль", form_name="ФормаНастройки")
        get_object_help("Документ", "РеализацияТоваровУслуг", section="Закладка")
    """
    try:
        return help_tools.format_help(qdrant_client, object_type, object_name, form_name, lang, section,
                                      HELP_MAX_CHARS)
    except Exception as e:
        logger.exception("get_object_help")
        if not qdrant_client.collection_exists(help_tools.COLLECTION_HELP):
            return "❌ Справка конфигурации не загружена"
        return f"❌ Ошибка чтения справки: {e}"


def search_help(query: str, object_type: str | None = None, lang: str | None = None, limit: int = 8) -> str:
    """Поиск объектов по бизнес-описанию во встроенной справке конфигурации (семантика по разделам справки +
    совпадение слов). Результат сгруппирован по объекту: лучший раздел и 2-3 строки текста. Используйте, когда
    объект ищут по смыслу («как оформить возврат от покупателя»), а search_1c_objects не нашёл совпадений по имени.

    Args:
        query: Описание на естественном языке
        object_type: Фильтр по виду объекта (Документ, Справочник, Отчет ...)
        lang: Код языка (ru, uk ...); по умолчанию - основной язык конфигурации
        limit: Сколько объектов вернуть (по умолчанию 8)
    """
    if not (query or "").strip():
        return "❌ Пустой запрос: опишите, что ищете (например, «возврат товара от покупателя»)"
    try:
        limit = max(1, min(int(limit or 8), 30))
        return help_tools.search(qdrant_client, get_query_embedding(query), query, object_type, lang, limit)
    except Exception as e:
        logger.exception("search_help")
        if not qdrant_client.collection_exists(help_tools.COLLECTION_HELP):
            return "❌ Справка конфигурации не загружена"
        return f"❌ Ошибка поиска в справке: {e}"


if HELP_ENABLED:
    tool(get_object_help)
    tool(search_help)


def _sql_object_section(object_type: str, object_name: str) -> List[str]:
    """find_object_references: SQL-объекты, которые читают/изменяют таблицы объекта 1С."""
    if not SQL_ENABLED:
        return []
    tables = sql_tools.object_tables(qdrant_client, object_type, object_name, _object_exists)
    own = sql_tools.object_table_names(tables)
    # Таблицы объекта в базе (структура хранения) - процедуры без представлений обращаются к ним напрямую
    db = ([t["db_table"] for t in storage_tools.object_tables(qdrant_client, object_type, object_name,
                                                              with_fields=False)] if STORAGE_ENABLED else [])
    if not own and not db:
        return []
    out = [f"## SQL-объекты базы ({sql_tools.snapshot_line(qdrant_client)})", ""]
    if own:
        out.append("Объект в снимке SQL: " + "; ".join(sql_tools.describe_object_tables(tables)))
    if db:
        out.append("Таблицы объекта в базе: " + ", ".join(db))
    out.append("")
    if tables["derived"]:
        out += ["Производные представления над теми же данными: " + ", ".join(tables["derived"]), ""]
    any_users = False
    own_lower = {t.lower() for t in own}
    targets = []
    # Таблицы 1С (_InfoRg345) - процедуры и представления, обращающиеся к ним мимо представления объекта
    for t in own + tables["derived"] + tables["db_tables"] + db:
        if t.lower() not in {x.lower() for x in targets}:
            targets.append(t)
    for t in targets:
        users = [(o, rel) for o, rel in sql_tools.users_of(qdrant_client, t)
                 if o["name"].lower() not in own_lower and o["name"] not in tables["derived"]]
        if users:
            any_users = True
            out.append(f"- **{t}**")
            out += sql_tools._format_users(users, t, limit=15)
    if not any_users:
        out.append("Обращений из SQL-объектов нет.")
    out += ["", "💡 Текст: get_sql_object_code(\"Имя\")", ""]
    return out


def _sql_called_from(target: Dict[str, Any]) -> List[str]:
    """analyze_procedure_calls: какие объекты SQL вызывает процедура 1С (exec, dbo.f(), обёртки)."""
    names = []
    for p in _name_index(COLLECTION_PROCEDURES, ["object_type", "object_name", "module_name", "procedure_name",
                                                 "sql_calls"]):
        if _proc_key(p) == _proc_key(target):
            names += [c["name"] for c in _sql_call_entries(p.get("sql_calls"))]
    if SQL_PROC_WRAPPERS:
        pattern = re.compile(rf"(?<![\wА-Яа-яЁё])(?:{_wrapper_names()})\s*\(\s*\"(?:\[?dbo\]?\.)?\[?"
                             rf"([^\"\]]+)\]?\"\s*(\+)?", re.IGNORECASE)
        for h in _code_search(pattern, target.get("object_type"), target.get("object_name"),
                              target.get("module_name")):
            if h["proc"] == target.get("procedure_name") and not h["text"].strip().startswith("//"):
                for m in pattern.finditer(h["text"]):
                    names.append(m.group(1).strip() + (SQL_DYNAMIC_SUFFIX if m.group(2) else ""))
    result = []
    for n in names:
        if n.lower() not in {r.lower() for r in result}:
            result.append(n)
    if not result:
        return []
    out = [f"🗄️ Вызывает SQL ({len(result)}):"]
    for n in result:
        obj = sql_tools.find(qdrant_client, n) if SQL_ENABLED else None
        if obj:
            extra = f"; изменяет: {', '.join(obj['writes'][:6])}" if obj.get("writes") else ""
            out.append(f"   → {sql_tools.kind_label(obj)} {obj['name']}{extra}")
        else:
            out.append(f"   → {n}" + (" (нет в снимке SQL)" if SQL_ENABLED and not n.endswith(SQL_DYNAMIC_SUFFIX)
                                      else ""))
    if SQL_ENABLED:
        out.append("   💡 Текст: get_sql_object_code(\"Имя\")")
    out.append("")
    return out


# ========================================
# Формы: структура (этап 5), привязки обработчиков, откуда открывается
# ========================================
def form_module_name(form: str) -> str:
    """Имя модуля формы в индексе по имени формы из структуры (как form_module_name в INIT/parser/parse_1c_conf.py):
    "ФормаЭлемента" -> "МодульФормы_ФормаЭлемента"; форма таблицы внешнего источника "T.ФормаСписка" ->
    "T.МодульФормы_ФормаСписка" (префикс вложенного объекта, как у модулей таблицы)."""
    nested, _, name = form.rpartition(".")
    return f"{nested}.МодульФормы_{name}" if nested else f"МодульФормы_{name}"


def _form_name_for_module(object_type: str, object_name: str, module_name: str) -> str | None:
    """Обратное к form_module_name: "T.МодульФормы_ФормаСписка" -> "T.ФормаСписка"; общая форма - её имя."""
    if object_type == "ОбщаяФорма":
        return object_name if module_name == "МодульФормы" else None
    m = re.fullmatch(r"(?:(.+)\.)?МодульФормы_(.+)", module_name or "")
    if not m:
        return None
    return f"{m.group(1)}.{m.group(2)}" if m.group(1) else m.group(2)


def _form_structure(object_type: str, object_name: str, form_name: str):
    obj = get_object_by_name(object_type, object_name) or {}
    structures = obj.get("form_structures")
    if structures is None:
        return None, None
    st = next((f for f in structures if (f.get("form") or "").lower() == (form_name or "").lower()), None)
    return obj, st


def _menus() -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, str]]:
    """Меню всех интерфейсов из выгрузки (Interface.bin); выгрузки нет - пусто."""
    try:
        return interface_tools.load_menus(config_files.config_dir())
    except config_files.ConfigFilesError:
        return {}, {}
    except Exception:
        logger.exception("Interface.bin")
        return {}, {}


def _menu_section(object_type: str, object_name: str) -> List[str]:
    menus, _ = _menus()
    return interface_tools.menu_section(menus, object_type, object_name)


def _interface_menu_lines(name: str) -> List[str]:
    """Пункты меню и панелей интерфейса - для get_object_metadata("Интерфейс", ...)."""
    menus, errors = _menus()
    if name in errors:
        return [f"⚠️ Меню: Interface.bin не разобран ({errors[name]})"]
    items = menus.get(name)
    if items is None:
        return ["## 🧭 Меню: Interface.bin в выгрузке не найден"]
    out = [f"## 🧭 Меню и панели ({len(items)} пунктов)", ""]
    out += [f"- {interface_tools.item_line(it)}" for it in items[:INTERFACE_MENU_SHOWN]]
    if len(items) > INTERFACE_MENU_SHOWN:
        out.append(f"- … ещё {len(items) - INTERFACE_MENU_SHOWN}")
    return out


def _form_menu_lines(object_type: str, object_name: str, st: Dict[str, Any]) -> List[str]:
    """«Открывается из меню» для формы: пункты с этой формой или (для основной формы) без указания формы."""
    menus, _ = _menus()
    form = (st.get("form") or "").lower()
    refs = [(i, it) for i, it in interface_tools.menu_references(menus, object_type, object_name)
            if (it.get("form") or "").lower() == form or (not it.get("form") and st.get("default_for"))]
    if not refs:
        return []
    shown = [f"Интерфейс.{i}: {' / '.join(it.get('path') or [])}" for i, it in refs[:FORM_MENU_SHOWN]]
    more = f"; … ещё {len(refs) - FORM_MENU_SHOWN}" if len(refs) > FORM_MENU_SHOWN else ""
    return ["Открывается из меню: " + "; ".join(shown) + more]


def _form_bindings(st: Dict[str, Any], procedure: str) -> List[str]:
    """Где в форме процедура привязана: события формы и основного реквизита, события элементов, команды."""
    p = procedure.lower()
    out = []
    for e in st.get("events", []):
        if e.get("handler", "").lower() == p:
            src = e.get("source") or "форма"
            out.append(f"событие «{e['event']}» ({src})" + (f", расширение: {e['call_type']}" if e.get("call_type") else ""))
    for el in st.get("elements", []):
        for e in el.get("events", []):
            if e.get("handler", "").lower() == p:
                label = f"«{el['title']}» ({el['name']})" if el.get("title") else el["name"]
                out.append(f"{el.get('type', 'элемент')} {label}: событие «{e['event']}»"
                           + (f", расширение: {e['call_type']}" if e.get("call_type") else ""))
    for c in st.get("commands", []):
        if (c.get("handler") or "").lower() == p:
            buttons = ", ".join((f"«{b['title']}» ({b['name']})" if b.get("title") else b["name"])
                                + (f" на {b['panel']}" if b.get("panel") else "") for b in c.get("buttons", []))
            name = c.get("name") or c.get("panel") or ""
            out.append(f"команда {name}".strip() + (f" «{c['title']}»" if c.get("title") else "")
                       + (f": кнопки {buttons}" if buttons else " (кнопок нет)"))
    return out


def _form_opened_from(object_type: str, object_name: str, form_name: str, limit: int = 40) -> List[str]:
    """Места кода, где форма открывается/получается по имени (динамические имена не находятся)."""
    eng = metadata_tools.ENGLISH_NAMES.get(object_type, ("", ""))[0]
    f = re.escape(form_name)
    patterns = []
    if object_type == "ОбщаяФорма":
        patterns.append(rf'"(?:ОбщаяФорма|CommonForm)\.{f}"')
        patterns.append(rf'(?:ПолучитьОбщуюФорму|GetCommonForm)\s*\(\s*"{f}"')
    else:
        kinds = "|".join(re.escape(k) for k in (object_type, eng) if k)
        patterns.append(rf'"(?:{kinds})\.{re.escape(object_name)}\.(?:Форма|Form)\.{f}"')
    full = re.compile("|".join(patterns), re.IGNORECASE)
    hits = [h for h in _code_search(full) if not h["text"].strip().startswith("//")]
    if object_type != "ОбщаяФорма":
        own = re.compile(rf'(?:ПолучитьФорму|GetForm|ОткрытьФорму|OpenForm|ОткрытьФормуМодально)\s*\(\s*"{f}"',
                         re.IGNORECASE)
        hits += [h for h in _code_search(own, object_type, object_name) if not h["text"].strip().startswith("//")]
    result = []
    for h in hits:
        label = (f"{h['object_type']}.{h['object_name']}.{h['module_name']}" + (f".{h['proc']}" if h["proc"] else "")
                 + f" стр. {h['line']}")
        if label not in result:
            result.append(label)
    return result[:limit] + ([f"… ещё {len(result) - limit}"] if len(result) > limit else [])


@tool
def get_form_structure(object_type: str, object_name: str, form_name: str | None = None,
                       section: Literal["all", "events", "elements", "commands", "attributes"] = "all") -> str:
    """Структура формы (управляемой или обычной): события формы, элементы с обработчиками, команды и кнопки,
    реквизиты, параметры, страницы, обработчики без процедуры в модуле, откуда форма открывается в коде и
    из меню интерфейсов, для чего форма основная (DefaultObjectForm и т.п.).

    Без form_name - список форм объекта: вид (управляемая/обычная), заголовок, назначение по умолчанию.
    Для обычных форм (Form.bin) - то, что хранится в форме: имена событий восстановлены по кодам; колонки
    табличных полей (имя, заголовок; с section="elements" - тип и элемент редактирования).

    Args:
        object_type: Тип объекта (Документ, Обработка, ОбщаяФорма, ...)
        object_name: Имя объекта
        form_name: Имя формы (для ОбщаяФорма - не нужно)
        section: all | events (события и обработчики) | elements | commands | attributes

    Examples:
        get_form_structure("Документ", "РеализацияТоваровУслуг")
        get_form_structure("Документ", "РеализацияТоваровУслуг", "ФормаДокумента", section="events")
    """
    try:
        obj = get_object_by_name(object_type, object_name)
        if not obj:
            return f"❌ Объект {object_type}.{object_name} не найден"
        structures = obj.get("form_structures")
        if structures is None:
            return ("Структуры форм в индексе нет: конфигурация загружена старым парсером "
                    "(нужна переиндексация). Модули форм: list_object_modules.")
        if object_type == "ОбщаяФорма" and not form_name:
            form_name = object_name
        defaults = obj.get("default_forms") or {}
        if not form_name:
            out = [f"# Формы {object_type}.{object_name}: {len(structures)}", ""]
            for st in structures:
                handlers = len(st.get("events", [])) + sum(len(e.get("events", [])) for e in st.get("elements", [])) \
                    + sum(1 for c in st.get("commands", []) if c.get("handler"))
                line = (f"- **{st['form']}** ({'управляемая' if st.get('kind') == 'managed' else 'обычная'})"
                        + (f" «{st['title']}»" if st.get("title") else "")
                        + (f", основная: {', '.join(st['default_for'])}" if st.get("default_for") else "")
                        + f"; элементов {len(st.get('elements', []))}, обработчиков {handlers}"
                        + (f", нет в модуле: {len(st['missing_handlers'])}" if st.get("missing_handlers") else ""))
                out.append(line)
            other = {k: v for k, v in defaults.items() if v.startswith("ОбщаяФорма.")}
            if other:
                out.append("")
                out.append("Общие формы по умолчанию: " + ", ".join(f"{k} - {v}" for k, v in other.items()))
            out += ["", "💡 Структура формы: get_form_structure(тип, имя, \"ИмяФормы\")"]
            return "\n".join(out)

        st = next((f for f in structures if (f.get("form") or "").lower() == form_name.lower()), None)
        if not st:
            return (f"❌ Формы «{form_name}» у {object_type}.{object_name} нет. Формы: "
                    + ", ".join(f["form"] for f in structures))
        kind = "управляемая (Form.xml)" if st.get("kind") == "managed" else "обычная (Form.bin)"
        out = [f"# 🖼️ Форма {object_type}.{object_name}.{st['form']} - {kind}"]
        if st.get("title"):
            out.append(f"Заголовок: {st['title']}")
        if st.get("form_kind"):
            out.append(f"Вид: {st['form_kind']}")
        out.append("Основная форма объекта: " + (", ".join(st["default_for"]) if st.get("default_for") else "нет"))
        out += _form_menu_lines(object_type, object_name, st)
        module = form_module_name(st["form"]) if object_type != "ОбщаяФорма" else "МодульФормы"
        out.append(f"Модуль: {module}")
        if st.get("missing_handlers"):
            out.append(f"⚠️ Обработчики без процедуры в модуле ({len(st['missing_handlers'])}): "
                       + ", ".join(st["missing_handlers"]))
        out.append("")
        if section in ("all", "events"):
            out.append(f"## События формы ({len(st.get('events', []))})")
            out += [f"- {e['event']} → {e['handler']}" + (f" ({e['source']})" if e.get("source") else "")
                    + (f" [расширение: {e['call_type']}]" if e.get("call_type") else "") for e in st.get("events", [])]
            out.append("")
        if section in ("all", "events", "elements"):
            elements = st.get("elements", [])
            # Обычная форма: кнопки командных панелей лежат в commands (panel), а не среди элементов -
            # показываются в строке панели (в управляемой кнопки - отдельные элементы с parent)
            panel_buttons = _form_panel_buttons(st) if st.get("kind") != "managed" else {}
            # Колонки ТабличногоПоля обычной формы (в управляемой колонки - отдельные элементы с parent)
            shown = elements if section == "elements" else [
                e for e in elements if e.get("events") or e.get("pages") or e.get("columns")
                or any(b["active"] for b in panel_buttons.get(e.get("name"), []))]
            out.append(f"## Элементы ({len(elements)}" + ("" if section == "elements" else ", с обработчиками")
                       + f": {len(shown)})")
            for el in shown[:300]:
                out.append(_form_element_line(el, panel_buttons.get(el.get("name")), full=section == "elements"))
            if len(shown) > 300:
                out.append(f"⚠️ обрезано: ещё {len(shown) - 300} элементов")
            out.append("")
        if section in ("all", "commands"):
            cmds = [c for c in st.get("commands", []) if section == "commands" or c.get("handler")]
            out.append(f"## Команды ({len(cmds)})" if section == "commands" else
                       f"## Команды ({len(st.get('commands', []))}, с обработчиками: {len(cmds)})")
            for c in cmds[:200]:
                line = f"- {c.get('name') or c.get('panel', '')}" + (f" «{c['title']}»" if c.get("title") else "")
                if c.get("handler"):
                    line += f" → {c['handler']}"
                elif c.get("standard_action"):
                    line += f" → стандартное действие «{c['standard_action']}»"
                elif c.get("kind"):
                    line += f" ({c['kind']})"
                if c.get("buttons"):
                    line += "; кнопки: " + ", ".join((f"«{b['title']}»" if b.get("title") else b["name"])
                                                     for b in c["buttons"])
                out.append(line)
            if len(cmds) > 200:
                out.append(f"⚠️ обрезано: ещё {len(cmds) - 200} команд")
            out.append("")
        if section in ("all", "attributes"):
            out.append(f"## Реквизиты ({len(st.get('attributes', []))})")
            out += [f"- {a['name']}: {a.get('type', '')}" + (" (основной)" if a.get("main") else "")
                    + (f"; колонки: {', '.join(a['columns'][:20])}" if a.get("columns") else "")
                    for a in st.get("attributes", [])]
            if st.get("parameters"):
                out.append(f"## Параметры ({len(st['parameters'])})")
                out += [f"- {p['name']}: {p.get('type', '')}" + (" (ключевой)" if p.get("key") else "")
                        for p in st["parameters"]]
            out.append("")
        if section == "all":
            opened = _form_opened_from(object_type, object_name, st["form"])
            out.append(f"## Где открывается в коде ({len(opened)})")
            out += [f"- {o}" for o in opened] or ["- по имени формы в коде не найдено (динамическое имя или "
                                                  "открытие по умолчанию)"]
        return "\n".join(out)
    except Exception as e:
        logger.exception("get_form_structure")
        return f"❌ Ошибка: {e}"


def _form_element_line(el: Dict[str, Any], buttons: Optional[List[Dict[str, Any]]] = None,
                       full: bool = False) -> str:
    """Строка элемента формы для get_form_structure: вид, имя, подпись, данные, родитель, обработчики, страницы,
    колонки ТабличногоПоля (full - с типом и элементом редактирования и без ограничения числа), кнопки панели."""
    line = f"- {el.get('type', '')} **{el['name']}**" + (f" «{el['title']}»" if el.get("title") else "")
    if el.get("data_path"):
        line += f" [{el['data_path']}]"
    if el.get("parent"):
        line += f" в {el['parent']}"
    if el.get("events"):
        line += ": " + ", ".join(f"{e['event']} → {e['handler']}" for e in el["events"])
    if el.get("pages"):
        line += "; страницы: " + ", ".join(p["name"] + (f" «{p['title']}»" if p.get("title") and
                                                        p["title"] != p["name"] else "")
                                           for p in el["pages"])
    columns = el.get("columns") or []
    if columns:
        shown = columns if full else columns[:FORM_COLUMNS_SHOWN]

        def col_text(c: Dict[str, str]) -> str:
            text = c["name"] + (f" «{c['title']}»" if c.get("title") and c["title"] != c["name"] else "")
            if full:
                details = ", ".join(x for x in (c.get("type"), c.get("edit")) if x)
                text += f" ({details})" if details else ""
            return text

        line += f"; колонки ({len(columns)}): " + ", ".join(col_text(c) for c in shown)
        if len(columns) > len(shown):
            line += f" … ещё {len(columns) - len(shown)} - section=\"elements\""
    if buttons:
        line += "; кнопки: " + ", ".join(b["text"] for b in buttons[:FORM_PANEL_BUTTONS])
        if len(buttons) > FORM_PANEL_BUTTONS:
            line += f" … ещё {len(buttons) - FORM_PANEL_BUTTONS} - section=\"commands\""
    return line


FORM_PANEL_BUTTONS = 10   # get_form_structure: кнопок в строке командной панели
FORM_COLUMNS_SHOWN = 20   # get_form_structure: колонок ТабличногоПоля в строке (section="elements" - все)
FORM_MENU_SHOWN = 5        # get_form_structure: пунктов «Открывается из меню»
INTERFACE_MENU_SHOWN = 300  # get_object_metadata("Интерфейс"): пунктов меню


def _form_panel_buttons(st: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Кнопки обычной формы по командным панелям (из commands, поле panel): {панель: [{text, active}]},
    text - «Заголовок» → обработчик / стандартное действие / (Подменю); кнопка в панели - один раз."""
    result: Dict[str, List[Dict[str, Any]]] = {}
    seen = set()
    for c in st.get("commands", []):
        panel = c.get("panel")
        if not panel:
            continue
        if c.get("handler"):
            action = f" → {c['handler']}"
        elif c.get("standard_action"):
            action = f" → стандартное «{c['standard_action']}»"
        elif c.get("kind"):
            action = f" ({c['kind']})"
        else:
            action = ""
        for b in c.get("buttons") or []:
            key = (panel, b.get("name"))
            if key in seen:
                continue
            seen.add(key)
            label = f"«{b['title']}»" if b.get("title") else (b.get("name") or "?")
            result.setdefault(panel, []).append({"text": label + action, "active": bool(c.get("handler"))})
    return result


def _single_procedure_place(procedure_name: str, object_type: str | None, object_name: str | None,
                            module_name: str | None) -> Dict[str, Any] | str:
    """Где процедура с точным именем (без учёта регистра) по всей конфигурации: одно место (или один оригинал,
    остальные - его копии) - словарь места; несколько или ни одного - готовый текст ответа analyze_procedure_calls.
    object_type, если задан, сужает поиск; object_name без типа - тоже (если по нему что-то есть)."""
    hits = find_procedures_by_name(procedure_name, object_type, None, module_name)
    if object_name and not object_type:
        hits = [h for h in hits if (h.get("object_name") or "").lower() == object_name.lower()] or hits
    places = list({(h["object_type"], h["object_name"], h.get("module_name") or ""): h for h in hits}.values())
    originals = [h for h in places if not _copy_of(h["object_type"], h["object_name"])]
    listed = originals or places
    if len(listed) == 1:
        return listed[0]
    if not listed:
        where = f" среди {object_type}" if object_type else " в конфигурации"
        return (f"❌ Процедура '{procedure_name}' не найдена{where}.\n"
                f"💡 По смыслу: search_1c_procedures(\"описание\"); по тексту: search_code_text(\"{procedure_name}\")")
    shown = listed[:FIND_PROC_LIST_LIMIT]
    copies = len(places) - len(originals)
    out = [f"Процедура '{procedure_name}' есть в {len(listed)} местах"
           + (f" (ещё в копиях объектов: {copies})" if copies and originals else "")
           + " - укажите объект и модуль:", ""]
    for h in shown:
        out.append(f"- {h['object_type']}.{h['object_name']} / {h.get('module_name') or '?'}: {h['procedure_name']}")
        out.append(f"    analyze_procedure_calls(object_type=\"{h['object_type']}\", "
                   f"object_name=\"{h['object_name']}\", procedure_name=\"{h['procedure_name']}\""
                   + (f", module_name=\"{h['module_name']}\"" if h.get("module_name") else "") + ")")
    if len(listed) > len(shown):
        out.append(f"⚠️ обрезано: показано {len(shown)} из {len(listed)} - уточните object_type")
    return "\n".join(out)


@tool
def analyze_procedure_calls(
    object_type: str | None = None,
    object_name: str | None = None,
    procedure_name: str | None = None,
    module_name: str | None = None,
    direction: Literal["callers", "callees", "both"] = "both",
    depth: int = 1,
    limit: int = 100,
    caller_filter: str | None = None
) -> str:
    """
    Граф вызовов процедуры по ВСЕЙ конфигурации: кто её вызывает и что вызывает она.

    Вызывающие ищутся во всех объектах: ОбщийМодуль.Метод(), Документы.X.Метод() (модуль менеджера),
    вызов без точки внутри объекта (модуль обычной формы -> модуль объекта).
    Не видны вызовы через переменные (ДокОбъект.Метод()), Выполнить(), ОписаниеОповещения,
    подписки и регламентные задания - их проверяйте поиском по тексту.

    Args:
        object_type: Тип объекта (ОбщийМодуль, Обработка, Документ...); можно не указывать
        object_name: Имя объекта; без объекта процедура ищется по точному имени во всей конфигурации:
            одно место - граф, несколько - список мест с готовыми вызовами
        procedure_name: Имя процедуры (без учёта регистра)
        module_name: Модуль, если процедура с таким именем есть в нескольких модулях объекта
        direction: "callers" - кто вызывает, "callees" - что вызывает, "both" - оба списка
        depth: глубина цепочки 1-3 (callers на глубину 2 - вызывающие вызывающих)
        limit: максимум узлов в каждом дереве; при большем числе вызывающих - группировка по модулям
        caller_filter: только вызывающие, у которых "Тип.Объект" содержит подстроку (напр. "ЗаказКлиента")

    Examples:
        analyze_procedure_calls("ОбщийМодуль", "ОбщегоНазначения", "ЗначениеРеквизитаОбъекта", direction="callers")
        analyze_procedure_calls("Документ", "РеализацияТоваровУслуг", "ОбработкаПроведения",
                                direction="callees", depth=3)
        analyze_procedure_calls(procedure_name="ОтменитьДвижениеТовара", direction="callers")
    """
    try:
        if not (procedure_name or "").strip():
            return "❌ Укажите procedure_name (имя процедуры); объект - необязательно"
        depth = max(1, min(int(depth or 1), 3))
        limit = max(1, min(int(limit or 100), 500))
        note = ""
        found = []
        if object_type and object_name:
            found = find_procedures_by_name(procedure_name, object_type=object_type, object_name=object_name,
                                            module_name=module_name)
        if not found:
            place = _single_procedure_place(procedure_name, object_type, object_name, module_name)
            if isinstance(place, str):
                return place
            if object_type and object_name:
                note = (f"ℹ️ В {object_type}.{object_name} процедуры '{procedure_name}' нет - "
                        f"найдена в {place['object_type']}.{place['object_name']}.")
            object_type, object_name = place["object_type"], place["object_name"]
            module_name = place.get("module_name") or module_name
            found = find_procedures_by_name(procedure_name, object_type=object_type, object_name=object_name,
                                            module_name=module_name)
            if not found:
                return f"❌ Процедура '{procedure_name}' не найдена в {object_type}.{object_name}"
        if len({f.get("module_name") for f in found}) > 1 and not module_name:
            modules_list = ", ".join(sorted({f.get("module_name", "?") for f in found}))
            return (f"Процедура '{procedure_name}' есть в нескольких модулях {object_type}.{object_name}: "
                    f"{modules_list}.\n💡 Повторите с module_name.")
        g = _call_graph()
        key = _proc_key(found[0])
        target = next((p for p in g["items"] if _proc_key(p) == key), None)
        if target is None:
            return f"❌ Процедура '{procedure_name}' не найдена в индексе вызовов"

        output = [f"🔍 Граф вызовов: {_proc_label(target)}",
                  f"📝 {target.get('signature', '')}", ""]
        callers_count = None
        form_name, form_st = None, None
        if direction in ("callees", "both"):
            output.append(f"🔗 Вызывает ({len(target.get('calls_to') or [])} вызовов, глубина {depth}):")
            output += _walk_calls(target, "callees", depth, limit)
            output.append("")
            output += _sql_called_from(target)
        if direction in ("callers", "both"):
            direct = _find_callers(target)
            callers_count = len(direct)
            filt = ""
            if caller_filter:
                callers_count = sum(caller_filter.lower() in f"{c.get('object_type')}.{c.get('object_name')}".lower()
                                    for c in direct)
                filt = f", фильтр «{caller_filter}»; всего по конфигурации {len(direct)}"
            shown_direct = callers_count
            form_name = _form_name_for_module(target.get("object_type"), target.get("object_name"),
                                              target.get("module_name"))
            form_obj, form_st = (_form_structure(target.get("object_type"), target.get("object_name"), form_name)
                                 if form_name else (None, None))
            bindings = _form_bindings(form_st, target.get("procedure_name") or "") if form_st else []
            if bindings:
                output.append(f"⚙️ Обработчик формы {form_name} ({len(bindings)}):")
                output += [f"   ← {b}" for b in bindings]
                output.append("")
                callers_count += len(bindings)
            platform = _platform_callers(target)
            if platform:
                output.append(f"⚙️ Вызывает платформа ({len(platform)}):")
                output += [f"   ← {line}" for line in platform]
                output.append("")
                callers_count += len(platform)
            output.append(f"🔙 Вызывают ({shown_direct} напрямую, глубина {depth}{filt}):")
            output += _walk_calls(target, "callers", depth, limit, caller_filter)
            output.append("")
            if target.get("object_type") != "ОбщийМодуль":
                text_hits = _text_callers(target, direct)
                if caller_filter:
                    text_hits = [h for h in text_hits
                                 if caller_filter.lower() in f"{h['object_type']}.{h['object_name']}".lower()]
                if text_hits:
                    callers_count += len(text_hits)
                    output.append(f"🔎 Возможные вызовы через переменную (по тексту '.{target.get('procedure_name')}(', "
                                  f"{len(text_hits)}; проверьте тип переменной - метод с таким именем может быть у другого объекта):")
                    for h in text_hits[:limit]:
                        proc = f".{h['proc']}" if h["proc"] else ""
                        output.append(f"   ← {h['object_type']}.{h['object_name']}.{h['module_name']}{proc} "
                                      f"стр. {h['line']}: {h['text'].strip()[:160]}")
                    if len(text_hits) > limit:
                        output.append(f"   ⚠️ обрезано: ещё {len(text_hits) - limit}, увеличьте limit или задайте caller_filter")
                    output.append("")

        if callers_count == 0:
            module = target.get("module_name") or ""
            name = target.get("procedure_name")
            if name in PLATFORM_EVENT_HANDLERS:
                output.append("ℹ️ Обработчик события объекта - вызывается платформой.")
            elif target.get("object_type") == "WebСервис":
                output.append("ℹ️ Модуль web-сервиса: операции вызываются платформой по запросу к сервису.")
            elif module.startswith(("МодульСеанса", "МодульОбычногоПриложения", "МодульУправляемогоПриложения")):
                output.append("ℹ️ Модуль конфигурации: обработчики событий (УстановкаПараметровСеанса, "
                              "ПриНачалеРаботыСистемы...) вызываются платформой.")
            elif module.startswith("МодульФормы") and direction in ("callers", "both") and form_st is not None:
                output.append(f"⚠️ Процедура не привязана к событиям, элементам и командам формы {form_name} "
                              "и не вызывается из кода. Проверьте вызов по имени: ОписаниеОповещения(\"Имя\", "
                              "ЭтаФорма), ПодключитьОбработчикОжидания(\"Имя\"), Выполнить() - search_code_text.")
            elif module.startswith(("МодульФормы", "МодульКоманды")):
                output.append("ℹ️ Процедура модуля формы или команды: обработчики событий вызываются платформой "
                              "(структура формы: get_form_structure).")
            else:
                output.append("⚠️ Вызовов по коду не найдено. Проверьте то, что граф не видит: вызов через переменную "
                              "(Объект.Метод()), ОписаниеОповещения(\"Имя\"), подписки, регламентные задания, "
                              "Выполнить() - search_code_text.")
        output.append("ℹ️ Граф строится по calls_to парсера; вызовы через переменную ищутся по тексту только на первом уровне.")
        if note:
            output.insert(0, note)
        return "\n".join(output)

    except Exception as e:
        logger.exception("analyze_procedure_calls")
        return f"❌ Ошибка анализа: {str(e)}"


@tool
def find_similar_procedures(
    object_type: str,
    object_name: str,
    procedure_name: str,
    limit: int = 5,
    module_name: str | None = None
) -> str:
    """
    Найти процедуры с похожим кодом по вектору процедуры-образца (без описания словами).

    **Полезно для:** альтернативных реализаций того же (другой модуль, другой объект), образца для доработки,
    одноимённых процедур других модулей с похожей логикой. Текстовые копии (объекты-копии, `_old`, ND74) надёжнее
    искать `search_code_text` по характерной строке тела - он находит все места точно.

    Вектор процедуры - её начало (до ~512 токенов, обычно 30-50 строк): у длинных процедур сходство - сходство
    начала. Имена без учёта регистра; процедура с таким именем в нескольких модулях объекта (ПриОткрытии в разных
    формах) - укажите module_name, иначе в ответе список модулей.

    Args:
        object_type: Тип объекта (Справочник, Документ и т.д.)
        object_name: Имя объекта
        procedure_name: Имя процедуры-образца
        limit: Количество похожих процедур (по умолчанию 5)
        module_name: Модуль процедуры-образца (МодульОбъекта, МодульФормы_ФормаДокумента …)

    Returns:
        Похожие процедуры (кроме самого образца; одноимённые из других модулей - показываются) с оценкой сходства

    Examples:
        find_similar_procedures("ОбщийМодуль", "ФункцииККМ", "СлужебныйВносВыносДенег", limit=3)
        find_similar_procedures("Документ", "ЗаказПокупателя", "ПриОткрытии", module_name="МодульФормы_ФормаДокумента")
    """
    try:
        found = find_procedures_by_name(procedure_name, object_type, object_name, module_name=module_name)
        if not found:
            where = f"{object_type}.{object_name}" + (f" ({module_name})" if module_name else "")
            return (f"❌ Процедура '{procedure_name}' не найдена в {where}. Имена процедур объекта - "
                    f"get_module_outline / list_object_modules")
        modules = sorted({p.get("module_name") for p in found})
        if len(modules) > 1:
            return (f"⚠️ '{procedure_name}' есть в нескольких модулях {object_type}.{object_name}: "
                    f"{', '.join(modules)}. Укажите module_name.")
        sample = found[0]
        points = qdrant_client.retrieve(COLLECTION_PROCEDURES, ids=[sample["_id"]], with_payload=True,
                                        with_vectors=["code"])
        vector = points[0].vector if points else None
        if isinstance(vector, dict):
            vector = vector.get("code")
        if not vector:
            return "❌ Вектор процедуры не найден"
        target_payload = points[0].payload

        # Сам образец - исключаем по id: одноимённые процедуры других модулей остаются
        similar = qdrant_client.query_points(
            collection_name=COLLECTION_PROCEDURES,
            query=vector,
            using="code",
            query_filter=Filter(must_not=[HasIdCondition(has_id=[sample["_id"]])]),
            limit=limit,
            with_payload=True
        ).points

        output = [f"🔍 Процедуры, похожие на '{target_payload.get('procedure_name')}'",
                  f"📦 Образец: {object_type}.{object_name} → {target_payload.get('module_name')}",
                  f"📝 Сигнатура: {target_payload.get('signature', '')}",
                  "",
                  f"Найдено похожих процедур: {len(similar)}",
                  "=" * 70,
                  ""]
        target_calls = set(target_payload.get('calls_to') or [])
        for count, result in enumerate(similar, 1):
            payload = result.payload
            copy = _copy_of(payload.get('object_type'), payload.get('object_name'))
            output.append(f"Результат {count} - Сходство: {result.score * 100:.1f}%")
            output.append("-" * 70)
            output.append(f"📦 Объект: {payload.get('object_type')}.{payload.get('object_name')}"
                          + (f"  (копия {payload.get('object_type')}.{copy})" if copy else ""))
            output.append(f"📄 Модуль: {payload.get('module_name', 'Unknown')}")
            output.append(f"🔧 Процедура: {payload.get('procedure_name')}")
            output.append(f"📝 Сигнатура: {payload.get('signature', '')}")
            if payload.get('is_export'):
                output.append("🌐 Экспортная: ДА")
            full_code = payload.get('full_code', '')
            if full_code:
                code_lines = full_code.split('\n')
                output.append(f"\n💻 Начало кода ({len(code_lines)} строк):")
                output.append("```bsl")
                output.append('\n'.join(code_lines[:10]))
                output.append("```")
                if len(code_lines) > 10:
                    output.append(f"⚠️ обрезано: показано 10 из {len(code_lines)} строк — "
                                  f"find_procedure_code('{payload.get('object_type')}', '{payload.get('object_name')}', "
                                  f"'{payload.get('procedure_name')}', module_name='{payload.get('module_name')}')")
            common_calls = target_calls & set(payload.get('calls_to') or [])
            if common_calls:
                output.append(f"\n🔗 Общие вызовы ({len(common_calls)}): {', '.join(sorted(common_calls)[:5])}")
            output.append("")

        if not similar:
            output.append("Похожие процедуры не найдены")
        output.append("")
        output.append("💡 Высокое сходство (>70%) может указывать на дублирование кода; сравнивается начало процедур")
        return "\n".join(output)

    except Exception as e:
        return f"❌ Ошибка поиска похожих процедур: {str(e)}"


# ========================================
# Файли вивантаження конфігурації (/config/...) - для скриптів скілів, повз контекст моделі
# ========================================
def _config_auth_error(request: Request) -> JSONResponse | None:
    if not FILES_TOKEN:
        return None
    auth = request.headers.get("authorization", "")
    token = request.headers.get("x-files-token") or (auth[7:] if auth.lower().startswith("bearer ") else "")
    if hmac.compare_digest(token, FILES_TOKEN):
        return None
    return JSONResponse({"error": "Потрібен токен: заголовок X-Files-Token"}, status_code=401)


def _config_error(e: Exception) -> JSONResponse:
    if isinstance(e, config_files.ConfigFilesError):
        return JSONResponse({"error": e.message}, status_code=e.status)
    logger.exception("Помилка /config")
    return JSONResponse({"error": str(e)}, status_code=500)


@mcp.custom_route("/config/manifest", methods=["GET"])
async def config_manifest(request: Request) -> Response:
    """Список файлів і відбиток вивантаження. ?summary=1 - лише відбиток; ?object=Тип.Ім'я або ?prefix=шлях."""
    if (err := _config_auth_error(request)):
        return err
    q = request.query_params
    try:
        data = await run_in_threadpool(config_files.manifest_json, q.get("prefix"), q.get("object"),
                                       q.get("summary") in ("1", "true"))
        return JSONResponse(data)
    except Exception as e:
        return _config_error(e)


@mcp.custom_route("/config/file/{path:path}", methods=["GET"])
async def config_file(request: Request) -> Response:
    """Один файл вивантаження як є (bsl, xml, bin, txt) - потоком з диска."""
    if (err := _config_auth_error(request)):
        return err
    try:
        p = config_files.safe_path(request.path_params["path"])
        if not p.is_file():
            return JSONResponse({"error": f"Файл не знайдено: {request.path_params['path']}"}, status_code=404)
        fp = (await run_in_threadpool(config_files.fingerprint))[1]
        return FileResponse(p, headers={"X-Config-Fingerprint": fp})
    except Exception as e:
        return _config_error(e)


@mcp.custom_route("/config/zip", methods=["GET"])
async def config_zip(request: Request) -> Response:
    """ZIP частини вивантаження: ?object=Справочник.Номенклатура (папка + <Ім'я>.xml), ?path=Catalogs/Номенклатура
    або без параметрів - уся конфігурація (кешований архів). Шляхи в архіві - від кореня вивантаження."""
    if (err := _config_auth_error(request)):
        return err
    q = request.query_params
    try:
        fp = (await run_in_threadpool(config_files.fingerprint))[1]
        headers = {"X-Config-Fingerprint": fp}
        if q.get("object") or q.get("path"):
            if q.get("object"):
                label, paths = config_files.object_paths(q["object"])
            else:
                label, paths = q["path"], [q["path"]]
                if not config_files.safe_path(q["path"]).exists():
                    return JSONResponse({"error": f"Не знайдено: {q['path']}"}, status_code=404)
            data = await run_in_threadpool(config_files.zip_bytes, paths)
            headers["Content-Disposition"] = "attachment; filename=part.zip"
            return Response(data, media_type="application/zip", headers=headers)
        target = await run_in_threadpool(config_files.full_zip_path)
        return FileResponse(target, media_type="application/zip", filename=target.name, headers=headers)
    except Exception as e:
        return _config_error(e)


@mcp.custom_route("/", methods=["GET"])
async def root(request: Request) -> JSONResponse:
    # Список інструментів - із зареєстрованих (з урахуванням SQL_INDEX / STORAGE_INDEX / HELP_INDEX), щоб не застарівав
    tools = sorted(await mcp.list_tools(), key=lambda t: t.name)
    names = [t.name for t in tools]
    return JSONResponse({
        "message": "MCP 1C RAG Server - Полнофункциональный RAG для 1С",
        "collections": {
            "objects": COLLECTION_OBJECTS,
            "modules": COLLECTION_MODULES,
            "chunks": COLLECTION_CHUNKS,
            "procedures": COLLECTION_PROCEDURES,
            "syntax": COLLECTION_SYNTAX,
            "meta": COLLECTION_META,
            "sql": COLLECTION_SQL if SQL_ENABLED else None,
            "storage": storage_tools.COLLECTION_STORAGE if STORAGE_ENABLED else None,
            "help": help_tools.COLLECTION_HELP if HELP_ENABLED else None,
        },
        "tools": [f"{t.name} - {(t.description or '').strip().splitlines()[0].strip()}" if t.description else t.name
                  for t in tools],
        "syntax_helper": {
            "enabled": True,
            "collection": COLLECTION_SYNTAX,
            "description": "Поиск по официальной документации 1С",
            "tools": [n for n in names if n.startswith("bslsyntax_")]
        },
        "bsl_syntax_checker": {
            "enabled": True,
            "description": "Проверка и форматирование BSL кода через BSL Language Server",
            "tools": [n for n in names if n.startswith("bslcheck_")]
        },
        "http": ["/mcp", "/health", "/config/manifest", "/config/file/{path}", "/config/zip"]
    })


@mcp.custom_route("/health", methods=["GET"])
async def health_check(request: Request) -> JSONResponse:
    """Проверка работоспособности"""
    try:
        collections_status = {}
        for coll_name in [COLLECTION_OBJECTS, COLLECTION_MODULES, COLLECTION_CHUNKS, COLLECTION_PROCEDURES]:
            if qdrant_client.collection_exists(coll_name):
                info = qdrant_client.get_collection(coll_name)
                collections_status[coll_name] = {
                    "exists": True,
                    "points_count": info.points_count
                }
            else:
                collections_status[coll_name] = {"exists": False}
        
        embedding_status = "OK"
        try:
            test_emb = get_query_embedding("тест")
            embedding_dimension = len(test_emb)
        except Exception as e:
            embedding_status = f"ERROR: {str(e)}"
            embedding_dimension = None
        
        return JSONResponse({
            "status": "healthy",
            "qdrant": "OK",
            "embedding_service": embedding_status,
            "embedding_dimension": embedding_dimension,
            "collections": collections_status
        })
    except Exception as e:
        return JSONResponse({
            "status": "unhealthy",
            "error": str(e)
        })


def _warmup() -> None:
    """Прогрев ленивых кешей при старте (в фоне, сервер принимает запросы сразу): корпус кода 1С, лексический
    индекс, граф вызовов, SQL-объекты и их версии - иначе их собирает первый запрос после перезапуска.
    Ошибка одного шага (Qdrant ещё не готов, коллекции нет) не мешает остальным - кеш соберёт запрос, как раньше."""
    steps = [("корпус кода 1С", _code_corpus), ("лексический индекс", _lex_index), ("граф вызовов", _call_graph),
             ("копии объектов", _copies_index), ("SQL-объекты", lambda: sql_tools.objects(qdrant_client)),
             ("версии SQL", lambda: sql_tools.versions(qdrant_client)), ("лексика SQL", _sql_lex_index)]
    total = time.time()
    for label, fn in steps:
        t = time.time()
        try:
            fn()
            logger.info("Прогрев: %s - %.1f с", label, time.time() - t)
        except Exception as e:
            logger.warning("Прогрев: %s не удался (%s) - соберётся первым запросом", label, e)
    logger.info("Прогрев кешей завершён за %.1f с", time.time() - total)


if __name__ == "__main__":
    import os
    if os.getenv("MCP_WARMUP", "1") != "0":
        import threading
        threading.Thread(target=_warmup, name="warmup", daemon=True).start()
    mcp.run(
        transport="streamable-http",
        host=SERVER_HOST,
        port=SERVER_PORT,
        log_level="info"
    )