#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SQL-объекты базы (процедуры, представления, функции, триггеры, таблицы) из коллекции COLLECTION_SQL.

Коллекцию заполняет INIT/sql_loader (снимок базы: дамп или скрипты SSMS). Модуль опциональный:
SQL_INDEX=auto (по умолчанию) - включён, если коллекция есть и не пуста; on - всегда; off - выключен.
MCP к SQL Server не подключается - только к Qdrant.
"""
import bisect
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from config import COLLECTION_SQL, SQL_INDEX, SQL_TABLE_NAME_PATTERN, NAME_INDEX_TTL

KIND_LABELS = {"procedure": "процедура", "view": "представление", "function": "функция", "trigger": "триггер",
               "table": "таблица"}
SUBKIND_LABELS = {"scalar": "скалярная", "inline": "табличная (inline)", "table": "табличная", "clr": "CLR"}
MAX_TEXT_LINES = 600
COUNT_CHECK_SEC = 5      # objects(): как часто сверять число точек коллекции с Qdrant
MAP_MIN_LINES = 200     # get_sql_object_code: карта текста (строки → операции) для текстов длиннее
MAP_MAX_ENTRIES = 80

_cache: Dict[str, Any] = {}
_objects_lock = threading.Lock()   # только сборка objects(); versions() под ней не вызывает код mcp_server
_versions_lock = threading.Lock()  # расчёт versions(); берётся после objects(), не внутри _objects_lock


# ------------------------------------------------------------------ карта длинного текста
_MAP_NAME = r"((?:\[[^\]]+\]|[#@\w]+)(?:\s*\.\s*(?:\[[^\]]+\]|[#\w]+))*)"
_MAP_TOP = r"(?:top\s*(?:\([^()]*\)|\d+)\s*(?:percent\s+)?)?"
_MAP_STMT_RE = re.compile(
    r"^\s*(?:;\s*)?(?:begin\s+)?(?P<verb>insert\s+" + _MAP_TOP + r"(?:into\s+)?|update\s+" + _MAP_TOP
    + r"|delete\s+" + _MAP_TOP + r"(?:from\s+)?|merge\s+" + _MAP_TOP + r"(?:into\s+)?|truncate\s+table\s+"
    r"|create\s+table\s+|exec(?:ute)?\s+(?:@\w+\s*=\s*)?)" + _MAP_NAME, re.IGNORECASE)
_MAP_DYNAMIC_RE = re.compile(r"^\s*exec(?:ute)?\s*\(", re.IGNORECASE)
_MAP_INNER_RE = re.compile(r"\b(insert\s+(?:into\s+)?|update\s+|delete\s+(?:from\s+)?|merge\s+(?:into\s+)?)"
                           + _MAP_NAME, re.IGNORECASE)
_MAP_INTO_RE = re.compile(r"(?:^|\s)into\s+(#[#\w]+)", re.IGNORECASE)
_MAP_TRAN_RE = re.compile(r"^\s*(begin\s+tran(?:saction)?|commit(?:\s+tran(?:saction)?)?|"
                          r"rollback(?:\s+tran(?:saction)?)?)\b", re.IGNORECASE)
# Закомментированный код, а не заголовок раздела
_MAP_CODE_COMMENT_RE = re.compile(
    r"^[,(]|\b(select|from|where|join|insert|update|delete|set|and|or|declare|create|drop|exec|union|group\s+by|"
    r"order\s+by|return|begin|end|case|when|then|else|iif|isnull|left|inner|on|with|tran|commit|rollback|print|"
    r"raiserror|fetch|open|close|deallocate|go)\b|[=<>]\s*[@\w'(]|"
    r"[A-Za-zА-Яа-яЁё_]\w*\.(?:\w+|\*)|[,;]\s*$",
    re.IGNORECASE)


def _map_target(raw: str) -> str:
    """[WMS_MAIN_RW].[wms_exchange].[dbo].[X] -> WMS_MAIN_RW.wms_exchange.dbo.X; dbo. убирается; имя,
    собранное в строке (X_' + @База + '), -> X_*."""
    parts = [p.strip().strip("[]") for p in re.split(r"\s*\.\s*(?![^\[]*\])", raw)]
    name = ".".join(p for p in parts if p)
    if "'" in name:
        name = name.split("'")[0] + "*"
    return name[4:] if name.lower().startswith("dbo.") else name


def _strip_line_comment(line: str) -> Tuple[str, str]:
    """(код, текст комментария «--») без учёта «--» внутри строковых литералов."""
    in_str = False
    for i, ch in enumerate(line):
        if ch == "'":
            in_str = not in_str
        elif not in_str and line.startswith("--", i):
            return line[:i], line[i + 2:]
    return line, ""


# Индекс без line_map (старый sql_loader): номера от CREATE, не как в файле
OLD_NUMBERING_NOTE = "ℹ️ номера строк от CREATE: шапка SSMS не считается - с файлом не совпадают"


def line_numbers(o: Dict[str, Any]) -> List[int]:
    """Номер строки файла-скрипта для каждой строки o["text"]: по карте line_map парсера (отрезки
    [строка текста, строка файла]); без карты (старый индекс) - 1..n, как в тексте."""
    count = len((o.get("text") or "").split("\n"))
    segs = o.get("line_map") or [[1, 1]]
    out, k = [], 0
    for i in range(1, count + 1):
        while k + 1 < len(segs) and segs[k + 1][0] <= i:
            k += 1
        out.append(segs[k][1] + i - segs[k][0])
    return out


def text_map(text: str, numbers: Optional[List[int]] = None) -> List[str]:
    """Карта текста SQL: строки → операции (insert / update / delete / merge / select into #t / create table /
    exec, динамический exec('insert …'), транзакции) и заголовки разделов из комментариев «--».
    Подряд идущие одинаковые операции над одной таблицей - одним диапазоном строк.
    numbers - номера строк файла для строк текста (line_numbers); без них - номера строк текста."""
    entries: List[List[Any]] = []   # [первая строка, последняя, текст]
    in_block = False
    for no, raw in enumerate((text or "").split("\n"), 1):
        line = raw
        if in_block:
            if "*/" not in line:
                continue
            line, in_block = line.split("*/", 1)[1], False
        while "/*" in line:
            head, tail = line.split("/*", 1)
            if "*/" in tail:
                line = head + " " + tail.split("*/", 1)[1]
            else:
                line, in_block = head, True
        code, comment = _strip_line_comment(line)
        item = None
        if code.strip():
            m = _MAP_STMT_RE.match(code)
            if m:
                verb = re.sub(r"\s+", " ", m.group("verb")).strip().lower()
                verb = re.sub(r"\s*(top\s*\(.*?\)|top \d+)\s*", " ", verb).strip()
                verb = {"insert into": "insert", "delete from": "delete", "merge into": "merge",
                        "truncate table": "truncate", "create table": "create table", "execute": "exec"}.get(
                    verb.split(" @")[0], verb.split(" @")[0].split(" ")[0])
                item = f"{verb} {_map_target(m.group(2))}"
            elif _MAP_DYNAMIC_RE.match(code):
                inner = _MAP_INNER_RE.search(code)
                item = (f"{inner.group(1).split()[0].lower()} {_map_target(inner.group(2))} (динамический SQL)"
                        if inner else "exec (динамический SQL)")
            elif _MAP_TRAN_RE.match(code):
                item = _MAP_TRAN_RE.match(code).group(1).lower()
            else:
                into = _MAP_INTO_RE.search(code)
                if into and not re.search(r"\binsert\b", code, re.IGNORECASE):
                    item = f"select into {into.group(1)}"
        elif comment:
            label = comment.strip().lstrip("-<>=* ").strip()
            if len(label) >= 4 and re.search(r"[A-Za-zА-Яа-яЁё]{3}", label) \
                    and not _MAP_CODE_COMMENT_RE.search(label):
                item = f"-- {label[:100]}"
        if not item:
            continue
        # Подряд одинаковые операции - диапазоном; заголовки и транзакции (две разные begin tran) - нет
        if entries and entries[-1][2] == item and not item.startswith("--") and not _MAP_TRAN_RE.match(item):
            entries[-1][1] = no
        else:
            entries.append([no, no, item])
    if not entries:
        return []
    if numbers:
        entries = [[numbers[lo - 1], numbers[hi - 1], item] for lo, hi, item in entries]
    width = len(str(entries[-1][1])) * 2 + 1
    out = []
    for lo, hi, item in entries[:MAP_MAX_ENTRIES]:
        rng = f"{lo}-{hi}" if hi != lo else str(lo)
        out.append(f"{rng:>{width}}  {item}")
    if len(entries) > MAP_MAX_ENTRIES:
        out.append(f"… ещё {len(entries) - MAP_MAX_ENTRIES} - дальше по start_line / end_line")
    return out


def enabled(client) -> bool:
    if SQL_INDEX == "off":
        return False
    try:
        if not client.collection_exists(COLLECTION_SQL):
            return SQL_INDEX == "on"
        return SQL_INDEX == "on" or client.get_collection(COLLECTION_SQL).points_count > 0
    except Exception:
        return False


def objects(client) -> Dict[str, Any]:
    """Все объекты снимка (с текстами) и индексы по имени; кеш до изменения числа точек / NAME_INDEX_TTL.
    Число точек спрашивается у Qdrant не чаще раза в COUNT_CHECK_SEC: в одном ответе objects() зовут сотни раз
    (is_secondary при сортировке выдачи), и каждый запрос к Qdrant - десятки миллисекунд."""
    now = time.time()
    cache = _cache
    if cache.get("items") is not None and now - cache.get("checked", 0) < COUNT_CHECK_SEC \
            and now - cache.get("time", 0) < NAME_INDEX_TTL:
        return cache
    try:
        count = client.get_collection(COLLECTION_SQL).points_count
    except Exception:
        return {"items": [], "by_name": {}, "source": {}, "users": {}, "user_prefixes": []}
    if cache.get("count") == count and time.time() - cache.get("time", 0) < NAME_INDEX_TTL:
        cache["checked"] = now   # ключ добавляется, не удаляется - читателю безопасно
        return cache
    # Сборка - в новый словарь под блокировкой: поток, держащий старый кеш, не видит его пустым,
    # а прогрев и запрос не собирают снимок дважды
    with _objects_lock:
        cache = _cache
        if cache.get("count") == count and time.time() - cache.get("time", 0) < NAME_INDEX_TTL:
            return cache
        return _objects_build(client, count)


def _objects_build(client, count: int) -> Dict[str, Any]:
    global _cache
    items, offset = [], None
    while True:
        batch, offset = client.scroll(COLLECTION_SQL, limit=500, offset=offset, with_payload=True,
                                      with_vectors=False)
        items += [dict(p.payload or {}) for p in batch]
        if offset is None:
            break
    source = next((o["source"] for o in items if o.get("source")), {})
    by_name: Dict[str, List[Dict[str, Any]]] = {}
    users: Dict[str, List[Tuple[Dict[str, Any], str]]] = {}
    prefixes: List[Tuple[str, Dict[str, Any], str]] = []
    for o in items:
        by_name.setdefault(o["name"].lower(), []).append(o)
        if o.get("schema") and o["schema"].lower() != "dbo":
            by_name.setdefault(f"{o['schema']}.{o['name']}".lower(), []).append(o)
        for rel, key in (("вызывает", "calls"), ("функция", "functions"), ("читает", "reads"),
                         ("изменяет", "writes")):
            for target in o.get(key) or []:
                users.setdefault(target.lower(), []).append((o, rel))
        trg = o.get("trigger") or {}
        if trg.get("table"):
            users.setdefault(trg["table"].lower(), []).append((o, "триггер"))
        # Объекты других баз / linked server: под полным именем и под последней частью
        # (WMS_MAIN_RW.wms_exchange.dbo.СтатистикаСотрудников -> СтатистикаСотрудников); имя с «*» в конце
        # (собрано в коде: ..._' + @База) - по префиксу
        for ref, ops in (o.get("external_ops") or {}).items():
            short = object_name(ref).lower()
            for rel in _external_rels(ops):
                if short.endswith("*"):
                    if len(short) > 1:
                        prefixes.append((short[:-1], o, rel))
                    continue
                for key in {ref.lower(), short}:
                    users.setdefault(key, []).append((o, rel))
    now = time.time()
    _cache = {"count": count, "time": now, "checked": now, "items": items, "by_name": by_name, "source": source,
              "users": users, "user_prefixes": prefixes}
    return _cache


EXT_WRITE, EXT_EXEC, EXT_READ = "изменяет (внешняя база)", "вызывает (внешняя база)", "читает (внешняя база)"
EXTERNAL_RELS = (EXT_WRITE, EXT_EXEC, EXT_READ)


def _external_rels(ops: List[str] | None) -> List[str]:
    ops = set(ops or ["read"])
    rels = []
    if ops & _WRITE_OP_NAMES:
        rels.append(EXT_WRITE)
    if ops & {"exec", "function"}:
        rels.append(EXT_EXEC)
    if "read" in ops:
        rels.append(EXT_READ)
    return rels


def external_refs_for(o: Dict[str, Any], target: str) -> List[Tuple[str, List[str]]]:
    """Внешние объекты o, которые соответствуют target (полное имя, последняя часть или шаблон с «*»):
    [(полное имя, операции)]."""
    t_full, t_short = target.lower(), object_name(target).lower()
    out = []
    for ref, ops in (o.get("external_ops") or {}).items():
        short = object_name(ref).lower()
        if ref.lower() == t_full or short == t_short or (
                short.endswith("*") and len(short) > 1 and t_short.startswith(short[:-1])):
            out.append((ref, list(ops or [])))
    return out


def object_name(raw: str) -> str:
    """Имя объекта SQL без базы и схемы (как в парсере, config_extras.sql_object_name):
    "[dbo].[X]", "dbo.X", "[X]", "msdb.dbo.X" -> "X"; "[a.b]" -> "a.b"; суффикс "*" сохраняется."""
    raw = (raw or "").strip()
    star = "*" if raw.endswith("*") else ""
    raw = raw.rstrip("*").strip()
    if raw.endswith(("[", ".")):
        return star
    parts = re.findall(r"\[([^\]]*)\]?|([^.\[\]]+)", raw)
    names = [(a or b).strip() for a, b in parts if (a or b).strip()]
    return (names[-1] if names else "") + star


def find(client, name: str, kind: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Объект снимка по имени; kind - только этого вида (процедура X и функция X - разные объекты)."""
    n = object_name(name)
    found = [o for o in objects(client)["by_name"].get(n.lower()) or [] if not kind or o.get("kind") == kind]
    return found[0] if found else None


def snapshot_line(client) -> str:
    src = objects(client)["source"]
    return f"Снимок SQL: {src.get('database', '?')}, {src.get('snapshot_date', '?')}"


def kind_label(o: Dict[str, Any]) -> str:
    label = KIND_LABELS.get(o.get("kind"), o.get("kind", ""))
    if o.get("subkind"):
        label += f" ({SUBKIND_LABELS.get(o['subkind'], o['subkind'])})"
    return label


def copies_of(client, name: str) -> List[str]:
    return sorted(o["name"] for o in objects(client)["items"] if (o.get("copy_of") or "").lower() == name.lower())


# ------------------------------------------------------------------ версии (X, X2, X3, X_old, X_2024_01_01)
# copy_of (sql_loader) - только родство по имени: «X + суффикс». Какая из версий действующая, имя не говорит:
# ЭкспортСтатистикаУпаковки3 - замена ЭкспортСтатистикаУпаковки, а не её копия. Действующую определяет
# versions() по использованию: вызовы из SQL и 1С и чтение результата (таблиц, которые пишет только эта
# версия семейства); при равенстве - по дате изменения на сервере (modify_date, если есть в снимке).
VERSION_ACTIVE, VERSION_USED, VERSION_STALE, VERSION_UNKNOWN = "active", "used", "stale", "unknown"
_READ_RELS =("читает", "читает (внешняя база)")

# Обращения к именам из кода 1С: {имя в нижнем регистре: ["Тип.Имя" объектов 1С]}. Задаёт mcp_server
# (set_refs_1c) - корпус кода 1С живёт там; без него версии определяются только по SQL.
# None (или исключение) - данных 1С пока нет (индекс грузится): результат неполный и кешируется ненадолго.
_refs_1c: Callable[[List[str]], Optional[Dict[str, List[str]]]] = lambda names: {}
# Штамп индекса 1С (1c_meta.loaded_at): сменился - новая загрузка 1С, версии пересчитываются
_refs_stamp: Callable[[], Any] = lambda: None
VERSIONS_RETRY_SEC = 30  # versions(): через сколько пересчитать неполный результат (без данных 1С)


def set_refs_1c(fn: Callable[[List[str]], Optional[Dict[str, List[str]]]],
                stamp: Callable[[], Any] = lambda: None) -> None:
    global _refs_1c, _refs_stamp
    _refs_1c, _refs_stamp = fn, stamp


def _vkey(o: Dict[str, Any]) -> Tuple[Any, str]:
    """Ключ объекта в versions(): (вид, имя в нижнем регистре) - процедура X и функция X различаются."""
    return o.get("kind"), o["name"].lower()


def _version_families(items: List[Dict[str, Any]]) -> Dict[Tuple[Any, str], List[Dict[str, Any]]]:
    """{(вид, корень в нижнем регистре): [объекты семейства]} - корень и все объекты с copy_of, ведущим к нему.
    Вид в ключе: процедура X и функция X - разные семейства."""
    by_lower = {}
    for o in items:
        by_lower.setdefault((o.get("kind"), o["name"].lower()), o)
    families: Dict[Tuple[Any, str], List[Dict[str, Any]]] = {}
    for o in items:
        if not o.get("copy_of"):
            continue
        root, path = o["copy_of"], []
        while True:  # цепочка X_2022_old -> X_2022 -> X
            parent = by_lower.get((o.get("kind"), root.lower()))
            if not parent or not parent.get("copy_of"):
                break
            if root.lower() in path:
                # Цикл (A -> B -> A): корень - наименьшее имя самого цикла (без ведущей к нему цепочки) -
                # одно для всех объектов, с какого ни начни
                root = min(path[path.index(root.lower()):])
                break
            path.append(root.lower())
            root = parent["copy_of"]
        families.setdefault((o.get("kind"), root.lower()), []).append(o)
    for key, members in families.items():
        root = by_lower.get(key)
        if root is not None and root not in members:
            members.insert(0, root)
    return families


def _outputs(o: Dict[str, Any]) -> set:
    """Таблицы-результат: что объект пишет, кроме таблиц объектов 1С (Документ_X, РегистрСведений_X, _InfoRg -
    их читают сотни объектов по своим причинам, это не потребители версии) и временных (#T)."""
    outs = {object_name(w) for w in o.get("writes") or []}
    outs |= {object_name(ref) for ref, ops in (o.get("external_ops") or {}).items()
             if set(ops or []) & _WRITE_OP_NAMES}
    return {x for x in outs if x and not x.endswith("*") and not x.startswith(("#", "_", "@"))
            and not x.startswith(tuple(p + "_" for p in SQL_KIND_PREFIXES))}


def versions(client) -> Dict[Tuple[Any, str], Dict[str, Any]]:
    """Семейства версий: {(вид, имя объекта в нижнем регистре): {family, members, active, status, reason, evidence}}.

    evidence[имя] - {sql_callers, callers_1c, consumers [(таблица, кто читает)], outputs, modify_date, score}.
    score - сколько разных объектов использует версию: вызывают (SQL, 1С) или читают её результат (таблицы,
    которые в семействе пишет только она; свои вызывающие не в счёт - отчёт читает таблицу своей процедуры).
    Действующая (active) - единственная лучшая по key = (прямых вызывающих, читателей результата): сначала
    вызовы, чтение - при равенстве; при полном равенстве - с самой поздней modify_date.
    Остальные: used - тоже используется (прямые вызовы, но не действующая, или действующую не выбрать),
    stale - вероятно устарела (прямых вызовов нет),
    unknown - ни использования, ни дат. Кеш - вместе с objects() и до смены штампа индекса 1С; без данных 1С
    (индекс грузится) - не дольше VERSIONS_RETRY_SEC."""
    data = objects(client)   # до блокировки версий: objects() берёт свою (порядок блокировок - см. _objects_lock)
    try:
        stamp = _refs_stamp()
    except Exception:
        stamp = None

    def fresh(entry) -> bool:
        return entry is not None and entry[1] == stamp \
            and (entry[2] or time.time() - entry[3] < VERSIONS_RETRY_SEC)
    entry = data.get("versions_entry")   # (результат, штамп 1С, полный ли, время) - читается одним значением
    if fresh(entry):
        return entry[0]
    # Расчёт сканирует весь корпус кода 1С: одновременные запросы ждут один расчёт, а не повторяют его.
    # Под _versions_lock вызывается код mcp_server (_refs_1c) - сам он versions() под своей блокировкой не зовёт
    with _versions_lock:
        entry = data.get("versions_entry")
        if fresh(entry):
            return entry[0]
        result, complete = _versions_compute(data)
        data["versions_entry"] = (result, stamp, complete, time.time())
        return result


def _versions_compute(data: Dict[str, Any]) -> Tuple[Dict[Tuple[Any, str], Dict[str, Any]], bool]:
    """versions() без кеша: (результат, полный ли - были ли данные 1С)."""
    families = _version_families(data.get("items") or [])
    result: Dict[Tuple[Any, str], Dict[str, Any]] = {}
    if not families:
        return result, True

    outputs: Dict[Tuple[Any, str], List[str]] = {}
    for members in families.values():
        own = {m["name"].lower() for m in members}
        per = {m["name"]: _outputs(m) for m in members}
        written: Dict[str, int] = {}
        for outs in per.values():
            for x in {x.lower() for x in outs}:
                written[x] = written.get(x, 0) + 1
        for m in members:
            outputs[_vkey(m)] = sorted(x for x in per[m["name"]] if written[x.lower()] == 1 and x.lower() not in own)
    names = [m["name"] for ms in families.values() for m in ms] + [t for ts in outputs.values() for t in ts]
    try:
        refs = _refs_1c(names)
    except Exception:
        refs = None
    complete = refs is not None
    refs = refs or {}
    for (_kind, root), members in families.items():
        own = {m["name"].lower() for m in members}
        evidence: Dict[str, Dict[str, Any]] = {}
        for m in members:
            sql_callers = sorted({u["name"] for u, _ in _users_in(data, m["name"])
                                  if u["name"].lower() not in own and not u.get("copy_of")}, key=str.lower)
            callers_1c = list(dict.fromkeys(refs.get(m["name"].lower(), [])))
            consumers: List[Tuple[str, str]] = []
            for t in outputs[_vkey(m)]:
                readers = [u["name"] for u, rel in _users_in(data, t)
                           if rel in _READ_RELS and u["name"].lower() not in own and not u.get("copy_of")]
                readers += [x for x in refs.get(t.lower(), []) if x not in callers_1c]
                consumers += [(t, r) for r in dict.fromkeys(readers) if (t, r) not in consumers]
            callers = set(sql_callers) | set(callers_1c)
            readers = {r for _, r in consumers} - callers
            evidence[m["name"]] = {"sql_callers": sql_callers, "callers_1c": callers_1c, "consumers": consumers,
                                   "outputs": outputs[_vkey(m)], "modify_date": m.get("modify_date"),
                                   "score": len(callers) + len(readers),
                                   # прямой вызов весомее чтения результата: таблицу с общим именем
                                   # (РасходныеНакладные) читают и без этой версии
                                   "key": (len(callers), len(readers))}
        top = max(e["key"] for e in evidence.values())
        leaders = [m["name"] for m in members if evidence[m["name"]]["key"] == top]
        top = sum(top)
        active, reason = None, ""
        if top > 0 and len(leaders) == 1:
            active, reason = leaders[0], "usage"
        else:
            dates = {n: str(evidence[n]["modify_date"]) for n in leaders if evidence[n]["modify_date"]}
            if len(dates) == len(leaders) and len(set(dates.values())) == len(dates):
                active, reason = max(dates, key=dates.get), "date"
        for m in members:
            n = m["name"]
            if n == active:
                status = VERSION_ACTIVE
            elif evidence[n]["key"][0] > 0:
                # Прямо вызывают (SQL или 1С) - используется, даже если действующей выбрана другая версия:
                # не прячется в «+ копий» и не пропускается поиском без копий
                status = VERSION_USED
            elif active:
                status = VERSION_STALE
            elif evidence[n]["score"] > 0:
                status = VERSION_USED
            else:
                status = VERSION_STALE if top > 0 else VERSION_UNKNOWN
            evidence[n]["status"] = status
        rank = {VERSION_ACTIVE: 0, VERSION_USED: 1, VERSION_STALE: 2, VERSION_UNKNOWN: 2}
        # Порядок: статус, использование, позже изменённые, имя (сортировки устойчивые - от младшего ключа)
        order = sorted((m["name"] for m in members), key=str.lower)
        order.sort(key=lambda n: str(evidence[n]["modify_date"] or ""), reverse=True)
        order.sort(key=lambda n: (rank[evidence[n]["status"]], tuple(-x for x in evidence[n]["key"])))
        family = {"family": root, "members": order, "active": active, "reason": reason, "evidence": evidence}
        for m in members:
            result[_vkey(m)] = {**family, "status": evidence[m["name"]]["status"]}
    return result, complete


def version_of(client, o: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Сведения о семействе версий объекта или None (у объекта нет версий)."""
    if not o or not o.get("name"):
        return None
    try:
        return versions(client).get(_vkey(o))
    except Exception:
        return None


def is_secondary(client, o: Dict[str, Any]) -> bool:
    """Не основная версия: вероятно устарела, а без сведений об использовании - копия по имени (как раньше).
    Такие объекты идут в выдаче после остальных и сворачиваются к основной версии."""
    info = version_of(client, o)
    if not info:
        return bool(o.get("copy_of"))
    if info["status"] == VERSION_UNKNOWN:
        return bool(o.get("copy_of"))
    return info["status"] == VERSION_STALE


def primary_of(client, o: Dict[str, Any]) -> str:
    """Имя основной версии, к которой сворачивается o: действующая, иначе корень семейства (copy_of)."""
    info = version_of(client, o)
    if info and info["active"]:
        return info["active"]
    return o.get("copy_of") or o["name"]


def version_mark(client, o: Dict[str, Any]) -> str:
    """Пометка в списках: « [копия X]» по имени (copy_of) - только если версии семейства не рассчитаны (нет
    семейства или статус unknown). Рассчитанные версии без пометки: действующая ЭкспортСтатистикаУпаковки3 по
    имени - «копия» v1; порядок и строка «Версии» в get_sql_object_code уже показывают, какая используется."""
    if not o.get("copy_of"):
        return ""
    info = version_of(client, o)
    if info and info["status"] != VERSION_UNKNOWN:
        return ""
    return f" [копия {o['copy_of']}]"


def version_lines(client, o: Dict[str, Any]) -> List[str]:
    """Строка «Версии» для get_sql_object_code: все версии семейства по порядку использования (versions().members),
    без оценок - порядок и есть результат расчёта."""
    info = version_of(client, o)
    if not info:
        return []
    return ["Версии: " + ", ".join(n + (" (этот объект)" if n == o["name"] else "") for n in info["members"])]


def users_of(client, name: str) -> List[Tuple[Dict[str, Any], str]]:
    """SQL-объекты, которые обращаются к name: [(объект, отношение)]. Объекты других баз находятся и по
    полному имени (База.Схема.Имя), и по последней части, и по шаблону имени с «*» у обращающегося."""
    return _users_in(objects(client), name)


def _users_in(data: Dict[str, Any], name: str) -> List[Tuple[Dict[str, Any], str]]:
    """users_of по уже полученным objects() - без запроса числа точек к Qdrant на каждое имя."""
    full, short = name.lower(), object_name(name).lower()
    found = list((data.get("users") or {}).get(full, []))
    # Объект есть в снимке - одноимённая таблица другой базы (Документ_Счет в базе-копии) - это другой объект:
    # по короткому имени и по шаблону с «*» обращения к другим базам не подмешиваются (по полному - да)
    local = bool(data["by_name"].get(short))
    if local:
        found = [(o, rel) for o, rel in found if rel not in EXTERNAL_RELS or "." in full]
    else:
        if short and short != full:
            found += [(o, rel) for o, rel in data["users"].get(short, []) if rel in EXTERNAL_RELS]
        found += [(o, rel) for prefix, o, rel in data.get("user_prefixes") or [] if short.startswith(prefix)]
    seen, result = set(), []
    for o, rel in found:
        key = (o["name"], rel)
        if key not in seen:
            seen.add(key)
            result.append((o, rel))
    return sorted(result, key=lambda x: (x[1], x[0]["name"].lower()))


def external_location(users: List[Tuple[Dict[str, Any], str]], target: str) -> List[str]:
    """Полные имена объекта target в других базах по обращениям к нему (для «в снимке нет»)."""
    refs = []
    for o, rel in users:
        if rel in EXTERNAL_RELS:
            for ref, _ in external_refs_for(o, target):
                if ref not in refs:
                    refs.append(ref)
    return refs


def _format_users(users: List[Tuple[Dict[str, Any], str]], target: str, limit: int = 30,
                  client=None) -> List[str]:
    """Пользователи объекта по отношениям; неосновные версии (X_2024_01_01 при наличии X, устаревшая X при
    действующей X3) свёрнуты в счётчик «+ копий». Без client - по copy_of."""
    out = []
    by_rel: Dict[str, List[Dict[str, Any]]] = {}
    for o, rel in users:
        by_rel.setdefault(rel, []).append(o)
    secondary = (lambda o: is_secondary(client, o)) if client is not None else (lambda o: bool(o.get("copy_of")))
    for rel in ("изменяет", "вызывает", "функция", "читает", "триггер") + EXTERNAL_RELS:
        objs = by_rel.get(rel)
        if not objs:
            continue
        originals = [o for o in objs if not secondary(o)]
        copies = len(objs) - len(originals)
        items = []
        for o in originals[:limit]:
            if rel == EXT_WRITE:
                # Операции и полное имя в другой базе: ЭкспортСтатистики (insert → WMS_MAIN_RW.wms_exchange.dbo.X)
                refs = external_refs_for(o, target)
                ops = sorted({x for _, r_ops in refs for x in r_ops if x in _WRITE_OP_NAMES})
                where = ", ".join(ref for ref, _ in refs)
                items.append(o["name"] + (f" ({', '.join(ops)} → {where})" if refs else ""))
                continue
            if rel in (EXT_EXEC, EXT_READ):
                where = ", ".join(ref for ref, _ in external_refs_for(o, target))
                items.append(o["name"] + (f" ({where})" if where else ""))
                continue
            ops = (o.get("write_ops") or {}).get(target) if rel == "изменяет" else None
            items.append(o["name"] + (f" ({', '.join(ops)})" if ops else ""))
        if not items:
            out.append(f"   {rel} ({len(objs)}): только копии - " + ", ".join(o["name"] for o in objs[:5])
                       + (f" … ещё {len(objs) - 5}" if len(objs) > 5 else ""))
            continue
        line = f"   {rel} ({len(objs)}): " + ", ".join(items)
        if len(originals) > limit:
            line += f" … ещё {len(originals) - limit}"
        if copies:
            line += f" (+ копий: {copies})"
        out.append(line)
    return out


# ------------------------------------------------------------------ соответствие таблицам 1С
SQL_KIND_PREFIXES = ("РегистрСведений", "РегистрНакопления", "РегистрБухгалтерии", "РегистрРасчета",
                     "ПланВидовХарактеристик", "ПланСчетов", "ПланВидовРасчета", "ПланОбмена", "БизнесПроцесс",
                     "Справочник", "Документ", "Перечисление", "Задача", "Константа", "Последовательность",
                     "ЖурналДокументов")


ARCHIVE_SUFFIX = "_АРХ"


def object_tables(client, object_type: str, object_name: str,
                  object_exists: Callable[[str, str], bool]) -> Dict[str, Any]:
    """Объекты снимка SQL, через которые SQL-код работает с объектом 1С. Только то, что реально есть в снимке:
    имя по шаблону SQL_TABLE_NAME_PATTERN - лишь кандидат, он проверяется по списку объектов снимка.

    main - представление объекта (Документ_Счет) или None; parts - представления табличных частей
    (Документ_Счет_Товары); archive - архивные таблицы (Документ_Счет_АРХ, Документ_Счет_Товары_АРХ);
    other - прочие таблицы с именем объекта (созданные вручную копии); db_table - таблица 1С под main
    (_Document123); db_tables - таблицы 1С всех представлений объекта (с таблицами ТЧ _Document123_VT45);
    derived - прочие представления над теми же таблицами 1С или над представлением объекта (ТоварВАдресеОстаток)."""
    empty = {"main": None, "parts": [], "archive": [], "other": [], "db_table": None, "db_tables": [],
             "derived": []}
    if not SQL_TABLE_NAME_PATTERN:
        return empty
    base = SQL_TABLE_NAME_PATTERN.format(type=object_type, name=object_name).lower()
    items = objects(client)["items"]
    own = []
    for o in items:
        n = o["name"].lower()
        if o.get("copy_of") or not (n == base or n.startswith(base + "_")):
            continue
        # Документ_Счет_Old_Товары может быть табличной частью объекта Счет_Old, а не Счет
        mapped = object_for_view(o["name"], object_exists)
        if mapped and (mapped[0], mapped[1].lower()) != (object_type, object_name.lower()):
            continue
        own.append(o)
    if not own:
        return empty
    result = {k: (list(v) if isinstance(v, list) else v) for k, v in empty.items()}
    for o in sorted(own, key=lambda x: x["name"].lower()):
        if o["name"].lower() == base:
            result["main"] = o["name"]
            result["db_table"] = (o.get("table_1c") or {}).get("db_table")
        elif o["name"].upper().endswith(ARCHIVE_SUFFIX):
            result["archive"].append(o["name"])
        elif o.get("kind") == "view":
            result["parts"].append(o["name"])
        else:
            result["other"].append(o["name"])
    own_names = {o["name"].lower() for o in own}
    db_tables = {(o.get("table_1c") or {}).get("db_table") for o in own}
    db_tables.discard(None)
    db_lower = {t.lower() for t in db_tables}
    derived = set()
    for o in items:
        if o.get("kind") != "view" or o.get("copy_of") or o["name"].lower() in own_names:
            continue
        if o.get("replaces_1c_table") or object_for_view(o["name"], object_exists):
            continue  # «обратное» представление с именем таблицы 1С или представление другого объекта
        t1c = ((o.get("table_1c") or {}).get("db_table") or "").lower()
        reads = {r.lower() for r in o.get("reads") or []}
        if (t1c and t1c in db_lower) or (result["main"] and result["main"].lower() in reads):
            derived.add(o["name"])
    result["db_tables"] = sorted(db_tables)
    result["derived"] = sorted(derived)
    return result


def object_table_names(tables: Dict[str, Any]) -> List[str]:
    """Имена SQL из object_tables, по которым ищутся обращения: представление, табличные части, архивы,
    прочие таблицы с именем объекта."""
    return ([tables["main"]] if tables["main"] else []) + tables["parts"] + tables["archive"] + tables["other"]


def describe_object_tables(tables: Dict[str, Any]) -> List[str]:
    """object_tables для ответа: ["представление X (над таблицей _Y)", "табличные части: ...", ...]."""
    desc = []
    if tables["main"]:
        desc.append(f"представление {tables['main']}"
                    + (f" (над таблицей {tables['db_table']})" if tables["db_table"] else ""))
    for key, label in (("parts", "табличные части"), ("archive", "архивные таблицы"),
                       ("other", "другие таблицы с именем объекта")):
        if tables[key]:
            desc.append(f"{label}: " + ", ".join(tables[key]))
    return desc


def object_for_view(view_name: str, object_exists: Callable[[str, str], bool]) -> Optional[Tuple[str, str, str]]:
    """Документ_Счет_Товары -> (Документ, Счет, Товары): вид, объект 1С, табличная часть (или "")."""
    for kind in SQL_KIND_PREFIXES:
        if not view_name.startswith(kind + "_"):
            continue
        rest = view_name[len(kind) + 1:]
        parts = rest.split("_")
        for i in range(len(parts), 0, -1):
            candidate = "_".join(parts[:i])
            if object_exists(kind, candidate):
                return kind, candidate, "_".join(parts[i:])
        return kind, rest, ""
    return None


# ------------------------------------------------------------------ ответы
_WRITE_OP_NAMES = {"insert", "update", "delete", "merge", "truncate", "select into"}


def _external_lines(o: Dict[str, Any]) -> List[str]:
    """Внешние объекты (другие базы, linked server) по операции: пишет / вызывает / читает.
    external_ops нет (снимок разобран старым парсером) - одной строкой, как раньше."""
    refs = o.get("external_refs") or []
    if not refs:
        return []
    ops = o.get("external_ops")
    if not ops:
        return ["**Внешние объекты** (другие базы/серверы, в снимке нет): " + ", ".join(refs)]
    groups: Dict[str, List[str]] = {"write": [], "exec": [], "read": []}
    for name in refs:
        name_ops = ops.get(name) or ["read"]
        writes = [x for x in name_ops if x in _WRITE_OP_NAMES]
        if writes:
            groups["write"].append(f"{name} ({', '.join(writes)})")
        if set(name_ops) & {"exec", "function"}:
            groups["exec"].append(name)
        if "read" in name_ops:
            groups["read"].append(name)
    out = []
    for key, label in (("write", "**Пишет во внешние базы**"), ("exec", "**Вызывает во внешних базах**"),
                       ("read", "**Читает из внешних баз**")):
        if groups[key]:
            out.append(f"{label} (в снимке нет): " + ", ".join(groups[key]))
    return out


def _writes_via_calls(client, o: Dict[str, Any], limit: int = 8) -> List[str]:
    """Что изменяют процедуры, которые вызывает объект (1 уровень): ["B → T1 (insert), T2", ...]."""
    result = []
    for name in o.get("calls") or []:
        callee = find(client, name)
        if not callee or callee["name"].lower() == o["name"].lower():
            continue
        targets = [w + (f" ({', '.join((callee.get('write_ops') or {}).get(w, []))})"
                        if (callee.get("write_ops") or {}).get(w) else "")
                   for w in callee.get("writes") or []]
        targets += [f"{n} (внешняя база)" for n, ops in (callee.get("external_ops") or {}).items()
                    if set(ops) & _WRITE_OP_NAMES]
        if targets:
            result.append(f"{callee['name']} → " + ", ".join(targets[:6])
                          + (f" … ещё {len(targets) - 6}" if len(targets) > 6 else ""))
        if len(result) >= limit:
            break
    return result


def format_object(client, o: Dict[str, Any], start_line: Optional[int], end_line: Optional[int],
                  callers_1c: Callable[[str], List[str]], object_exists: Callable[[str, str], bool]) -> str:
    # Неверный диапазон - явная ошибка, как в get_object_xml (а не заголовок «строки 5-2» и пустой текст)
    if start_line and end_line and int(start_line) > int(end_line):
        return f"❌ start_line ({start_line}) больше end_line ({end_line})"
    # Номера строк - как в файле-скрипте (line_map); start_line / end_line - тоже номера файла
    lines = (o.get("text") or "").split("\n")
    nums = line_numbers(o)
    first, last = nums[0], nums[-1]
    full_name = f"{o.get('schema', 'dbo')}.{o['name']}"
    if start_line and int(start_line) > last:
        return (f"❌ start_line={start_line} за концом текста: текст {full_name} - строки {first}-{last}; "
                f"весь текст - get_sql_object_code(\"{o['name']}\")")
    lo_i = bisect.bisect_left(nums, int(start_line)) if start_line else 0
    hi_i = bisect.bisect_right(nums, int(end_line)) - 1 if end_line else len(nums) - 1
    if lo_i > hi_i:
        return (f"❌ в строках {start_line or 1}-{end_line or last} текста нет (шапка SSMS / GO): "
                f"текст {full_name} - строки {first}-{last}")
    src = objects(client)["source"]
    out = [f"# 🗄️ {kind_label(o)} {o.get('schema', 'dbo')}.{o['name']}",
           f"База: {o.get('database') or src.get('database', '?')}, снимок {o.get('snapshot_date') or src.get('snapshot_date', '?')}"
           + (f", изменено на сервере {o['modify_date']}" if o.get("modify_date") else "")
           + (f", файл {o['file']}" if o.get("file") else "")]
    out += version_lines(client, o)
    if o.get("comment"):
        out += ["", "**Описание:** " + o["comment"].replace("\n", " ")[:600]]
    if o.get("params"):
        out += ["", "**Параметры:** " + ", ".join(
            p["name"] + " " + p.get("type", "") + (f" = {p['default']}" if "default" in p else "")
            + (" OUTPUT" if p.get("output") else "") for p in o["params"])]
    if o.get("clr"):
        out.append(f"**CLR:** {o['clr']} (текста нет - код в сборке)")
    if o.get("trigger"):
        t = o["trigger"]
        out.append(f"**Триггер:** {t.get('timing', '')} {', '.join(t.get('events', []))} на "
                   f"{t.get('table') or t.get('scope')}")
    if o["kind"] == "view":
        mapped = object_for_view(o["name"], object_exists)
        t1c = o.get("table_1c") or {}
        if mapped or t1c:
            line = "**Таблица 1С:** "
            if mapped:
                line += f"{mapped[0]}.{mapped[1]}" + (f", табличная часть {mapped[2]}" if mapped[2] else "")
            if t1c.get("db_table"):
                line += f" (в базе {t1c['db_table']})"
            out.append(line)
        if o.get("fields_1c"):
            fields = list(o["fields_1c"].items())
            out.append("**Поля:** " + ", ".join(f"{k} = {v}" for k, v in fields[:40])
                       + (f" … ещё {len(fields) - 40}" if len(fields) > 40 else ""))
    if o.get("replaces_1c_table"):
        out.append(f"⚠️ Представление с именем таблицы 1С {o['replaces_1c_table']}: 1С читает его вместо таблицы.")

    deps = []
    for key, label in (("calls", "Вызывает"), ("functions", "Функции"), ("reads", "Читает")):
        if o.get(key):
            deps.append(f"**{label}:** " + ", ".join(o[key]))
    if o.get("writes"):
        deps.append("**Изменяет:** " + ", ".join(
            w + (f" ({', '.join((o.get('write_ops') or {}).get(w, []))})" if (o.get('write_ops') or {}).get(w) else "")
            for w in o["writes"]))
    deps += _external_lines(o)
    via = _writes_via_calls(client, o)
    if via:
        deps.append("**Изменяет через вызовы:** " + "; ".join(via))
    if deps:
        out += [""] + deps

    users = users_of(client, o["name"])
    callers = callers_1c(o["name"]) if o["kind"] in ("procedure", "function") else []
    if users or callers:
        out += ["", "**Кто использует:**"]
        if callers:
            out.append(f"   из 1С ({len(callers)}): " + ", ".join(callers[:30])
                       + (f" … ещё {len(callers) - 30}" if len(callers) > 30 else "")
                       + "  (подробно: find_sql_usage)")
        out += _format_users(users, o["name"], client=client)
    elif o["kind"] == "procedure":
        # Ни 1С, ни SQL-объекты снимка процедуру не вызывают: задания SQL Agent в снимок не входят
        hint = ["", "**Кто использует:** вызывающих в 1С и в SQL-объектах снимка нет - вероятно, запускается "
                    "заданием SQL Agent или внешней системой (задания SQL Agent в снимок не входят)."]
        signs = []
        ext_writes = [n for n, ops in (o.get("external_ops") or {}).items() if set(ops) & _WRITE_OP_NAMES]
        if ext_writes:
            signs.append("пишет во внешние базы: " + ", ".join(ext_writes[:5]))
        if o.get("comment"):
            signs.append("описание: " + o["comment"].replace("\n", " ")[:150])
        if signs:
            hint.append("   Косвенные признаки назначения - " + "; ".join(signs))
        out += hint

    if o.get("columns"):
        out += ["", f"**Колонки ({len(o['columns'])}):** " + ", ".join(
            f"{c['name']} {c.get('type', '')}" + ("" if c.get("nullable", True) else " NOT NULL")
            for c in o["columns"])]
    if o.get("indexes"):
        out.append("**Индексы:** " + "; ".join(f"{i['name']} ({i.get('kind', '')}: {', '.join(i.get('columns', []))})"
                                               for i in o["indexes"]))

    total = len(lines)
    if not start_line and not end_line and total > MAX_TEXT_LINES:
        hi_i = MAX_TEXT_LINES - 1
    if not start_line and not end_line and total > MAP_MIN_LINES:
        # Длинный текст: где что делается - чтобы дочитывать нужный диапазон, а не наугад
        text_lines = text_map(o.get("text") or "", nums)
        if text_lines:
            out += ["", f"## Структура текста (строки → операции и разделы; {total} строк)", "```"]
            out += text_lines + ["```", "Нужная часть: get_sql_object_code(\"" + o["name"]
                                 + "\", start_line=N, end_line=M)"]
    lo, hi = nums[lo_i], nums[hi_i]
    out += ["", f"## Текст (строки {lo}-{hi} из {last})"]
    if not o.get("line_map") and o.get("file"):
        out.append(OLD_NUMBERING_NOTE)
    out.append("```sql")
    width = len(str(hi))
    out += [f"{nums[i]:>{width}}: {lines[i]}" for i in range(lo_i, hi_i + 1)]
    out.append("```")
    if hi_i < total - 1:
        rest = f"ещё {total - 1 - hi_i}: get_sql_object_code(\"{o['name']}\", start_line={nums[hi_i + 1]})"
        if start_line or end_line:
            # Агент сам задал диапазон - это не потеря текста (9.4)
            out.append(f"ℹ️ показаны строки {lo}-{hi} из {last}, далее {rest}")
        else:
            out.append(f"⚠️ обрезано: показаны строки {lo}-{hi} из {last}, {rest}")
    return "\n".join(out)


def search_text(client, pattern: "re.Pattern", limit: int, context: int = 0, names: Optional[List[str]] = None,
                exclude_copies: bool = False) -> Tuple[List[str], int, int]:
    """Строки текстов SQL-объектов по шаблону: (строки ответа, всего совпадений, объектов).

    Разбивка «объект - число строк» - всегда по всем объектам с совпадениями (неосновные версии свёрнуты к
    основной: is_secondary / primary_of). Строки кода (не больше limit) делятся между объектами: сначала
    основные, поровну, затем остальные версии - чтобы один объект с копиями не занял весь limit.
    names - только объекты с этими именами ("X" или префикс "X*");
    exclude_copies - неосновные версии (X_2024_01_01 при наличии X) не ищутся вовсе."""
    hits_by_obj: List[Tuple[Dict[str, Any], List[str], List[int]]] = []
    skipped_copies = 0
    for o in sorted(objects(client)["items"], key=lambda x: (x.get("kind", ""), x["name"].lower())):
        if names and not _name_matches(o, names):
            continue
        lines = (o.get("text") or "").split("\n")
        hits = [i for i, l in enumerate(lines) if pattern.search(l)]
        if not hits:
            continue
        if exclude_copies and is_secondary(client, o):
            skipped_copies += len(hits)
            continue
        hits_by_obj.append((o, lines, hits))
    total = sum(len(h) for _, _, h in hits_by_obj)
    if not hits_by_obj:
        return [], 0, 0

    originals = [x for x in hits_by_obj if not is_secondary(client, x[0])]
    copies = [x for x in hits_by_obj if is_secondary(client, x[0])]
    # Квота строк: поровну между оригиналами (не меньше 2), остаток - по порядку, копии - в последнюю очередь
    quota: Dict[str, int] = {}
    budget = limit
    per_obj = max(1, limit // max(1, len(originals)))
    for o, _, hits in originals:
        take = min(len(hits), per_obj, budget)
        quota[o["name"]] = take
        budget -= take
    for o, _, hits in originals + copies:
        if budget <= 0:
            break
        extra = min(len(hits) - quota.get(o["name"], 0), budget)
        if extra > 0:
            quota[o["name"]] = quota.get(o["name"], 0) + extra
            budget -= extra
    shown = sum(quota.values())

    # Разбивка по объектам: оригинал и его копии - одной строкой
    copies_by_orig: Dict[str, List[Tuple[Dict[str, Any], List[int]]]] = {}
    for o, _, hits in copies:
        copies_by_orig.setdefault(primary_of(client, o).lower(), []).append((o, hits))
    out = [f"Объекты ({len(hits_by_obj)}" + (f", из них копий {len(copies)}" if copies else "") + "):"]
    listed_orig = set()
    for o, _, hits in originals:
        listed_orig.add(o["name"].lower())
        line = f"   {o['name']} ({kind_label(o)}) - {len(hits)}"
        cps = copies_by_orig.get(o["name"].lower())
        if cps:
            line += f"; + копий {len(cps)}: {sum(len(h) for _, h in cps)} строк ({', '.join(c['name'] for c, _ in cps)})"
        out.append(line)
    for orig, cps in copies_by_orig.items():
        if orig in listed_orig:
            continue
        for c, h in cps:
            out.append(f"   {c['name']} ({kind_label(c)}){version_mark(client, c)} - {len(h)}")
    if skipped_copies:
        out.append(f"   копии объектов пропущены: {skipped_copies} строк")
    out.append("")

    for o, lines, hits in originals + copies:
        q = quota.get(o["name"], 0)
        if not q:
            continue
        nums = line_numbers(o)
        out.append(f"🗄️ {kind_label(o)} {o['name']}{version_mark(client, o)}")
        if not o.get("line_map") and o.get("file"):
            out.append(f"  {OLD_NUMBERING_NOTE}")
        # Закомментированные строки (--) - в последнюю очередь: в квоту сначала попадает рабочий код
        code_hits = [i for i in hits if not lines[i].lstrip().startswith("--")]
        picked = sorted((code_hits + [i for i in hits if i not in code_hits])[:q])
        # Окна контекста соседних совпадений сливаются: строка печатается один раз, между окнами - «…» (9.3)
        marked, prev = set(picked), -1
        for i in picked:
            start = max(0, i - context, prev + 1)
            if context and prev >= 0 and start > prev + 1:
                out.append("   …")
            for j in range(start, min(len(lines), i + context + 1)):
                mark = ">" if j in marked else " "
                out.append(f"  {mark}{nums[j]}: {lines[j].rstrip()[:220]}")
                prev = j
        if len(hits) > q:
            out.append(f"  … ещё {len(hits) - q} в этом объекте: search_code_text(…, scope=\"sql\", "
                       f"object_name=\"{o['name']}\")")
    if total > shown:
        out.append(f"⚠️ обрезано: показано {shown} из {total} строк (увеличьте limit или сузьте object_name)")
    return out, total, len(hits_by_obj)


def names_exist(client, names: List[str]) -> bool:
    """Есть ли в снимке объект с одним из имён ("X" или префикс "X*")."""
    return any(_name_matches(o, names) for o in objects(client)["items"])


def _name_matches(o: Dict[str, Any], names: List[str]) -> bool:
    n = o["name"].lower()
    for raw in names:
        want = object_name(raw).lower()
        if want.endswith("*") and n.startswith(want[:-1]):
            return True
        if n == want:
            return True
    return False


def semantic_search(client, vector: List[float], kind: Optional[str], limit: int):
    from qdrant_client.models import FieldCondition, Filter, Fusion, FusionQuery, MatchValue, Prefetch
    flt = Filter(must=[FieldCondition(key="kind", match=MatchValue(value=kind))]) if kind else None
    res = client.query_points(COLLECTION_SQL, prefetch=[
        Prefetch(query=vector, using="name", filter=flt, limit=limit * 3),
        Prefetch(query=vector, using="description", filter=flt, limit=limit * 3)],
        query=FusionQuery(fusion=Fusion.RRF), limit=limit, with_payload=[
            "name", "kind", "subkind", "comment", "writes", "copy_of", "params"])
    return [p.payload for p in res.points]
