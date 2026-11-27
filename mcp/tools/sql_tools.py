#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SQL-объекты базы (процедуры, представления, функции, триггеры, таблицы) из коллекции COLLECTION_SQL.

Коллекцию заполняет INIT/sql_loader (снимок базы: дамп или скрипты SSMS). Модуль опциональный:
SQL_INDEX=auto (по умолчанию) - включён, если коллекция есть и не пуста; on - всегда; off - выключен.
MCP к SQL Server не подключается - только к Qdrant.
"""
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from config import COLLECTION_SQL, SQL_INDEX, SQL_TABLE_NAME_PATTERN, NAME_INDEX_TTL

KIND_LABELS = {"procedure": "процедура", "view": "представление", "function": "функция", "trigger": "триггер",
               "table": "таблица"}
SUBKIND_LABELS = {"scalar": "скалярная", "inline": "табличная (inline)", "table": "табличная", "clr": "CLR"}
MAX_TEXT_LINES = 600

_cache: Dict[str, Any] = {}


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
    """Все объекты снимка (с текстами) и индексы по имени; кеш до изменения числа точек / NAME_INDEX_TTL."""
    try:
        count = client.get_collection(COLLECTION_SQL).points_count
    except Exception:
        return {"items": [], "by_name": {}, "source": {}, "users": {}}
    if _cache.get("count") == count and time.time() - _cache.get("time", 0) < NAME_INDEX_TTL:
        return _cache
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
    _cache.clear()
    _cache.update({"count": count, "time": time.time(), "items": items, "by_name": by_name, "source": source,
                   "users": users})
    return _cache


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


def find(client, name: str) -> Optional[Dict[str, Any]]:
    n = object_name(name)
    found = objects(client)["by_name"].get(n.lower())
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


def users_of(client, name: str) -> List[Tuple[Dict[str, Any], str]]:
    """SQL-объекты, которые обращаются к name: [(объект, отношение)]."""
    seen, result = set(), []
    for o, rel in objects(client)["users"].get(name.lower(), []):
        key = (o["name"], rel)
        if key not in seen:
            seen.add(key)
            result.append((o, rel))
    return sorted(result, key=lambda x: (x[1], x[0]["name"].lower()))


def _format_users(users: List[Tuple[Dict[str, Any], str]], target: str, limit: int = 30) -> List[str]:
    """Пользователи объекта по отношениям; копии (X_2024_01_01 при наличии X) свёрнуты в счётчик."""
    out = []
    by_rel: Dict[str, List[Dict[str, Any]]] = {}
    for o, rel in users:
        by_rel.setdefault(rel, []).append(o)
    for rel in ("изменяет", "вызывает", "функция", "читает", "триггер"):
        objs = by_rel.get(rel)
        if not objs:
            continue
        originals = [o for o in objs if not o.get("copy_of")]
        copies = len(objs) - len(originals)
        items = []
        for o in originals[:limit]:
            ops = (o.get("write_ops") or {}).get(target) if rel == "изменяет" else None
            items.append(o["name"] + (f" ({', '.join(ops)})" if ops else ""))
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


def table_names_for_object(client, object_type: str, object_name: str) -> Dict[str, List[str]]:
    """Имена в SQL, под которыми встречается объект 1С: представление по шаблону (Документ_Счет), таблицы
    табличных частей (Документ_Счет_Товары), таблицы 1С из определений этих представлений (_Document123)."""
    if not SQL_TABLE_NAME_PATTERN:
        return {"views": [], "db_tables": []}
    base = SQL_TABLE_NAME_PATTERN.format(type=object_type, name=object_name).lower()
    data = objects(client)
    # Имя из выгрузки важнее варианта написания в чужом тексте (Документ_Счет и Документ_счет - одно и то же)
    names: Dict[str, str] = {}
    for n in _referenced_names(data):
        if n.lower() == base or n.lower().startswith(base + "_"):
            names.setdefault(n.lower(), n)
    for o in data["items"]:
        if o["name"].lower() == base or o["name"].lower().startswith(base + "_"):
            names[o["name"].lower()] = o["name"]
    views = sorted(names.values())
    db_tables = sorted({(o.get("table_1c") or {}).get("db_table") for o in data["items"]
                        if o["name"] in views and (o.get("table_1c") or {}).get("db_table")})
    return {"views": views, "db_tables": db_tables}


def _referenced_names(data: Dict[str, Any]) -> List[str]:
    names = set()
    for o in data["items"]:
        for key in ("reads", "writes", "functions", "calls"):
            names.update(o.get(key) or [])
    return sorted(names)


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
def format_object(client, o: Dict[str, Any], start_line: Optional[int], end_line: Optional[int],
                  callers_1c: Callable[[str], List[str]], object_exists: Callable[[str, str], bool]) -> str:
    src = objects(client)["source"]
    out = [f"# 🗄️ {kind_label(o)} {o.get('schema', 'dbo')}.{o['name']}",
           f"База: {o.get('database') or src.get('database', '?')}, снимок {o.get('snapshot_date') or src.get('snapshot_date', '?')}"
           + (f", изменено на сервере {o['modify_date']}" if o.get("modify_date") else "")
           + (f", файл {o['file']}" if o.get("file") else "")]
    if o.get("copy_of"):
        out.append(f"⚠️ Копия {o['copy_of']} (имя с суффиксом) - сверьте, какая версия вызывается.")
    copies = copies_of(client, o["name"])
    if copies:
        out.append(f"Копии: {', '.join(copies)}")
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
    if o.get("external_refs"):
        deps.append("**Внешние объекты** (другие базы/серверы, в снимке нет): " + ", ".join(o["external_refs"]))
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
        out += _format_users(users, o["name"])

    if o.get("columns"):
        out += ["", f"**Колонки ({len(o['columns'])}):** " + ", ".join(
            f"{c['name']} {c.get('type', '')}" + ("" if c.get("nullable", True) else " NOT NULL")
            for c in o["columns"])]
    if o.get("indexes"):
        out.append("**Индексы:** " + "; ".join(f"{i['name']} ({i.get('kind', '')}: {', '.join(i.get('columns', []))})"
                                               for i in o["indexes"]))

    lines = (o.get("text") or "").split("\n")
    total = len(lines)
    lo = max(1, int(start_line or 1))
    hi = min(total, int(end_line or total))
    if not start_line and not end_line and total > MAX_TEXT_LINES:
        hi = MAX_TEXT_LINES
    out += ["", f"## Текст (строки {lo}-{hi} из {total})", "```sql"]
    width = len(str(hi))
    out += [f"{i:>{width}}: {lines[i - 1]}" for i in range(lo, hi + 1)]
    out.append("```")
    if hi < total:
        out.append(f"… ещё {total - hi} строк: get_sql_object_code(\"{o['name']}\", start_line={hi + 1})")
    return "\n".join(out)


def search_text(client, pattern: "re.Pattern", limit: int, context: int = 0) -> Tuple[List[str], int, int]:
    """Строки текстов SQL-объектов по шаблону: (строки ответа, всего совпадений, объектов).
    Показывается не больше limit совпадений; счёт - полный."""
    out, total, objs, shown = [], 0, 0, 0
    for o in sorted(objects(client)["items"], key=lambda x: (x.get("kind", ""), x["name"].lower())):
        lines = (o.get("text") or "").split("\n")
        hits = [i for i, l in enumerate(lines) if pattern.search(l)]
        if not hits:
            continue
        objs += 1
        total += len(hits)
        if shown >= limit:
            continue
        out.append(f"🗄️ {kind_label(o)} {o['name']}" + (f" [копия {o['copy_of']}]" if o.get("copy_of") else ""))
        for i in hits:
            if shown >= limit:
                out.append(f"  … ещё {len(hits) - hits.index(i)} в этом объекте")
                break
            for j in range(max(0, i - context), min(len(lines), i + context + 1)):
                mark = ">" if j == i else " "
                out.append(f"  {mark}{j + 1}: {lines[j].rstrip()[:220]}")
            shown += 1
    if total > shown:
        out.append(f"… показано {shown} из {total} строк, увеличьте limit")
    return out, total, objs


def semantic_search(client, vector: List[float], kind: Optional[str], limit: int):
    from qdrant_client.models import FieldCondition, Filter, Fusion, FusionQuery, MatchValue, Prefetch
    flt = Filter(must=[FieldCondition(key="kind", match=MatchValue(value=kind))]) if kind else None
    res = client.query_points(COLLECTION_SQL, prefetch=[
        Prefetch(query=vector, using="name", filter=flt, limit=limit * 3),
        Prefetch(query=vector, using="description", filter=flt, limit=limit * 3)],
        query=FusionQuery(fusion=Fusion.RRF), limit=limit, with_payload=[
            "name", "kind", "subkind", "comment", "writes", "copy_of", "params"])
    return [p.payload for p in res.points]
