#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Структура хранения базы 1С из коллекции COLLECTION_STORAGE (алиас; заполняет INIT/sql_loader load_storage.py):
объект 1С <-> таблица (_InfoRg326, _Reference21_VT203), реквизит <-> колонка (_Fld338), части составного типа,
индексы, код ссылочного типа для _RTRef.

Точка на таблицу (kind="table") и служебная точка id=0 (kind="source": конфигурация, даты, проверки).
В памяти - только лёгкий индекс таблица -> объект; колонки читаются запросом по нужным таблицам.
STORAGE_INDEX=auto (по умолчанию) - включено, если коллекция есть и не пуста; on - всегда; off - выключено.
"""
import hashlib
import re
import time
from typing import Any, Dict, List, Optional

from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

from config import COLLECTION_STORAGE, STORAGE_INDEX

SOURCE_CHECK_SECONDS = 60  # как часто сверять source.loaded_at (новая загрузка -> индекс перечитывается)
DATA_PURPOSES = ("Основная", "ТабличнаяЧасть")
PART_LABELS = {"type": "тип значения", "ref_type": "вид ссылки (код типа)", "ref": "ссылка", "number": "число",
               "string": "строка", "date": "дата", "bool": "булево", "binary": "двоичные данные"}
TABLE_RE = re.compile(r"^_[A-Za-z]+\d+(?:_VT\d+)?$")
FIELD_RE = re.compile(r"^_Fld\d+", re.IGNORECASE)
# Суффиксы колонок поля (простое, ссылка, части составного типа) - для поиска по «_Fld344»
FIELD_SUFFIXES = ("", "RRef", "_TYPE", "_RTRef", "_RRRef", "_N", "_S", "_T", "_L", "_B")

_cache: Dict[str, Any] = {}


def enabled(client) -> bool:
    if STORAGE_INDEX == "off":
        return False
    if STORAGE_INDEX == "on":
        return True
    try:  # count понимает и алиас, и обычную коллекцию; нет ни того ни другого - исключение
        return client.count(COLLECTION_STORAGE).count > 0
    except Exception:
        return False


def point_id(db_table: str) -> int:
    """Тот же id, что у sql_loader (parsers/storage.py)."""
    return int(hashlib.sha256(db_table.lower().encode("utf-8")).hexdigest()[:16], 16) >> 1 or 1


def source(client) -> Dict[str, Any]:
    """Точка id=0: конфигурация, даты выгрузки и загрузки, проверки, изменения."""
    now = time.time()
    if _cache.get("source") is not None and now - _cache.get("source_time", 0) < SOURCE_CHECK_SECONDS:
        return _cache["source"]
    try:
        points = client.retrieve(COLLECTION_STORAGE, ids=[0], with_payload=True)
        src = dict(points[0].payload or {}) if points else {}
    except Exception:
        src = {}
    _cache.update({"source": src, "source_time": now})
    return src


def index(client) -> Dict[str, Any]:
    """{by_table: {db_lower: краткое описание}, by_object: {object_key: [db_lower]}, by_name: {object_name_lower:
    {object_key}}}; перечитывается после новой загрузки (source.loaded_at)."""
    loaded_at = source(client).get("loaded_at")
    if _cache.get("index") is not None and _cache.get("loaded_at") == loaded_at:
        return _cache["index"]
    by_table, by_object, by_name = {}, {}, {}
    offset = None
    fields = ["kind", "db_table", "db_table_lower", "object_key", "object_type", "object_name", "part",
              "purpose", "service", "ref_type_code"]
    while True:
        batch, offset = client.scroll(COLLECTION_STORAGE, limit=1000, offset=offset, with_payload=fields,
                                      with_vectors=False)
        for p in batch:
            pl = p.payload or {}
            if pl.get("kind") != "table":
                continue
            key = pl["db_table_lower"]
            by_table[key] = pl
            if pl.get("object_key"):
                by_object.setdefault(pl["object_key"], []).append(key)
                by_name.setdefault((pl.get("object_name") or "").lower(), set()).add(pl["object_key"])
        if offset is None:
            break
    idx = {"by_table": by_table, "by_object": by_object, "by_name": by_name}
    _cache.update({"index": idx, "loaded_at": loaded_at})
    return idx


def _retrieve(client, keys: List[str]) -> List[Dict[str, Any]]:
    if not keys:
        return []
    points = client.retrieve(COLLECTION_STORAGE, ids=[point_id(k) for k in keys], with_payload=True)
    by_key = {(p.payload or {}).get("db_table_lower"): dict(p.payload or {}) for p in points}
    return [by_key[k] for k in keys if k in by_key]


def _order(t: Dict[str, Any]) -> tuple:
    return (t.get("service", False), t.get("purpose") != "Основная", t.get("db_table_lower", ""))


def table_info(client, db_table: str) -> Optional[Dict[str, Any]]:
    """Краткое описание таблицы из индекса (без колонок) или None."""
    return index(client)["by_table"].get((db_table or "").lower())


def table(client, db_table: str) -> Optional[Dict[str, Any]]:
    found = _retrieve(client, [(db_table or "").lower()])
    return found[0] if found else None


def object_tables(client, object_type: str, object_name: str, include_service: bool = False,
                  with_fields: bool = True) -> List[Dict[str, Any]]:
    """Таблицы объекта 1С: основная, табличные части (и служебные - по запросу)."""
    idx = index(client)
    keys = idx["by_object"].get(f"{object_type}.{object_name}", [])
    infos = [idx["by_table"][k] for k in keys if include_service or not idx["by_table"][k].get("service")]
    infos.sort(key=_order)
    if not with_fields:
        return infos
    return sorted(_retrieve(client, [t["db_table_lower"] for t in infos]), key=_order)


def object_keys_by_name(client, object_name: str) -> List[str]:
    return sorted(index(client)["by_name"].get((object_name or "").lower(), set()))


def tables_with_field(client, field: str) -> List[Dict[str, Any]]:
    """Таблицы с колонкой _Fld338 (или любой колонкой поля _Fld344: _TYPE, _RTRef, ...). У общих реквизитов
    одна колонка во многих таблицах."""
    base = field.strip()
    names = [base.lower()]
    if re.fullmatch(r"_Fld\d+", base, re.IGNORECASE):
        names = [(base + s).lower() for s in FIELD_SUFFIXES]
    points, _ = client.scroll(COLLECTION_STORAGE, limit=500, with_payload=True, with_vectors=False,
                              scroll_filter=Filter(must=[FieldCondition(key="field_names", match=MatchAny(any=names))]))
    return sorted((dict(p.payload or {}) for p in points), key=_order)


def table_by_ref_code(client, code: int) -> Optional[Dict[str, Any]]:
    points, _ = client.scroll(COLLECTION_STORAGE, limit=1, with_payload=True, with_vectors=False,
                              scroll_filter=Filter(must=[FieldCondition(key="ref_type_code",
                                                                        match=MatchValue(value=int(code)))]))
    return dict(points[0].payload or {}) if points else None


def columns_by_metadata(tables: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Путь метаданных реквизита -> колонки (у составного типа несколько)."""
    result: Dict[str, List[Dict[str, Any]]] = {}
    for t in tables:
        for f in t.get("fields") or []:
            if f.get("metadata") and f.get("attr_kind") not in ("", "Стандартный"):
                result.setdefault(f["metadata"], []).append(f)
    return result


def column_label(columns: List[Dict[str, Any]]) -> str:
    """`_Fld338` | `_Fld339RRef` | `_Fld344_TYPE/_RTRef/_RRRef` (составной)."""
    if not columns:
        return ""
    if len(columns) == 1:
        return f"`{columns[0]['db']}`"
    m = re.match(r"^(_Fld\d+)_", columns[0]["db"])
    if m and all(c["db"].startswith(m.group(1) + "_") for c in columns):
        return f"`{m.group(1)}` (составной: " + ", ".join(f"`{c['db'][len(m.group(1)):]}`" for c in columns) + ")"
    return ", ".join(f"`{c['db']}`" for c in columns)


def table_title(t: Dict[str, Any]) -> str:
    what = t.get("table_name") or t.get("metadata") or "служебная"
    purpose = t.get("purpose") or ""
    code = f", код типа {t['ref_type_code']} (_RTRef = 0x{t['ref_type_code']:08X})" if t.get("ref_type_code") else ""
    return f"`{t['db_table']}` — {what} ({purpose}{code})"


def format_table(t: Dict[str, Any], highlight: Optional[set] = None) -> List[str]:
    """Колонки таблицы с именами 1С; части составного поля - одной строкой."""
    out = [f"### {table_title(t)}"]
    if t.get("metadata") and t.get("metadata") != t.get("table_name"):
        out.append(f"Метаданные: {t['metadata']}")
    fields = t.get("fields") or []
    groups: List[List[Dict[str, Any]]] = []
    for f in fields:
        m = re.match(r"^(_Fld\d+)_", f["db"])
        if groups and m and groups[-1][0]["db"].startswith(m.group(1) + "_"):
            groups[-1].append(f)
        else:
            groups.append([f])
    out.append(f"Колонки ({len(fields)}):")
    for g in groups:
        f = g[0]
        name = f.get("name") or "—"
        kind = f.get("attr_kind") or "служебное"
        mark = " ⬅" if highlight and any(x["db"].lower() in highlight for x in g) else ""
        if len(g) > 1:
            parts = ", ".join(f"`{x['db']}` {PART_LABELS.get(x.get('part'), x.get('part') or '')}" for x in g)
            out.append(f"- {name} ({kind}, составной тип): {parts}{mark}")
        else:
            part = f" — {PART_LABELS[f['part']]}" if f.get("part") in ("ref",) and f["db"] != "_IDRRef" else ""
            out.append(f"- `{f['db']}` → {name} ({kind}){part}{mark}")
    if t.get("indexes"):
        out.append("Индексы: " + "; ".join(f"{i['name']} ({', '.join(i.get('fields') or [])})"
                                          for i in t["indexes"]))
    return out


def query_hints(tables: List[Dict[str, Any]]) -> List[str]:
    """Подсказки для запросов к таблицам 1С (только относящиеся к показанным таблицам)."""
    hints = []
    names = {f["db"] for t in tables for f in t.get("fields") or []}
    if any(t.get("purpose") == "ТабличнаяЧасть" for t in tables):
        hints.append("строки ТЧ связаны с шапкой: `<таблица ТЧ>.<Основная>_IDRRef = <Основная>._IDRRef`, "
                     "порядок - `_LineNoNNN`")
    if any(n.endswith("_RTRef") for n in names):
        hints.append("составное поле: `_TYPE` = 0x08 - ссылка; `_RTRef` - код типа → таблица "
                     "(get_db_table(\"0x0000NNNN\")), `_RRRef` - ссылка (= `_IDRRef` той таблицы)")
    if "_EnumOrder" in names:
        hints.append("значение перечисления: поле-ссылка = `_IDRRef` таблицы перечисления; номер - `_EnumOrder` "
                     "(порядок значений - get_object_metadata(\"Перечисление\", ...))")
    if names & {"_Marked", "_Posted"}:
        hints.append("`_Marked` - пометка удаления, `_Posted` - проведён (0x01 = Истина)")
    if names & {"_Period", "_Date_Time"} or any(f.get("part") == "date" for t in tables for f in t.get("fields") or []):
        hints.append("даты в базе 1С на MS SQL обычно хранятся со смещением +2000 лет (2026 → 4026), "
                     "пустая дата - 2001-01-01; проверьте по данным")
    return [f"💡 {h}" for h in hints]


def status_lines(client) -> List[str]:
    """diagnose_database: версия структуры, проверки при загрузке."""
    src = source(client)
    if not src:
        return [f"  {COLLECTION_STORAGE}: нет точки source (загрузите через INIT/sql_loader load_storage.py)"]
    label = " ".join(x for x in (src.get("config_name"), src.get("config_version")) if x) or "?"
    out = [f"  Структура хранения: {label}, выгружена {src.get('generated_at') or '?'} UTC, "
           f"загружена {src.get('loaded_at') or '?'}; таблиц {src.get('tables', '?')}, полей {src.get('fields', '?')}"]
    out += [f"  ⚠️ {w}" for w in warnings(src)]
    return out


def warnings(src: Dict[str, Any]) -> List[str]:
    """Расхождения, найденные при загрузке (sql_loader): структура и конфигурация / снимок SQL."""
    out = []
    cfg = (src.get("checks") or {}).get("config") or {}
    if cfg.get("stale"):
        out.append(cfg["stale"])
    n = sum(len(cfg.get(k) or []) for k in ("objects_without_tables", "tables_without_object",
                                            "fields_without_column", "columns_without_field"))
    if n:
        out.append(f"структура хранения расходится с конфигурацией в индексе ({n} расхождений) - "
                   "выгружены из разных версий; колонки могут не совпадать")
    sql = (src.get("checks") or {}).get("sql") or {}
    if "match_ok" in sql and not sql["match_ok"]:
        out.append(f"структура совпадает со снимком SQL на {sql.get('match', 0):.0%} - похоже, другая база")
    elif sql.get("missing_tables") or sql.get("missing_columns"):
        out.append(f"снимок SQL ссылается на то, чего в базе нет: таблиц {len(sql.get('missing_tables') or [])}, "
                   f"объектов с пропавшими колонками {len(sql.get('missing_columns') or [])} (представления над "
                   "удалёнными объектами или реквизитами; список - storage_report.txt в INIT/sql_loader)")
    return out
