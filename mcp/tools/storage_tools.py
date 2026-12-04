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

# Как часто сверять точку source (loaded_at, file_md5): новая загрузка -> индекс перечитывается. Короче
# NAME_INDEX_TTL: проверка - одна точка по id, а устаревший индекс даёт неверные имена колонок.
SOURCE_CHECK_SECONDS = 60
DATA_PURPOSES = ("Основная", "ТабличнаяЧасть")
PART_LABELS = {"type": "тип значения", "ref_type": "вид ссылки (код типа)", "ref": "ссылка", "number": "число",
               "string": "строка", "date": "дата", "bool": "булево", "binary": "двоичные данные",
               "storage": "хранилище значения", "uuid": "уникальный идентификатор"}
# Части составного поля -> код `_TYPE` (`0x01` Неопределено - всегда)
TYPE_CODES = (("_L", "`0x02` Булево (`_L`)"), ("_N", "`0x03` Число (`_N`)"), ("_T", "`0x04` Дата (`_T`)"),
              ("_S", "`0x05` Строка (`_S`)"), ("_RTRef", "`0x08` Ссылка (`_RTRef` + `_RRRef`)"))
# Стандартные поля, вид которых известен без метаданных
STANDARD_KINDS = {"_marked": "bool", "_posted": "bool", "_folder": "bool", "_active": "bool",
                  "_period": "date", "_date_time": "date"}
# Имя таблицы 1С (то же определение, что в INIT/sql_loader/parsers/names_1c.py): вид объекта, суффикс
# служебной таблицы (T, SL, ChngR, Opt...), номер, части _VT123: _InfoRg326, _AccumRgT12, _Reference21_VT203
TABLE_RE = re.compile(r"^_(?:InfoRg|AccumRg|AccRg|CRg|Document|DocumentJournal|Reference|RefSInf|Enum|Chrc|Acc|"
                      r"CKinds|Node|BPr|BPrPoints|Task|Const|Seq|ExtDim|ScheduledJobs)[A-Za-z]*\d+(?:_[A-Za-z]+\d+)*$",
                      re.IGNORECASE)
FIELD_RE = re.compile(r"^_Fld\d+", re.IGNORECASE)
# Суффиксы колонок поля (простое, ссылка, части составного типа) - для поиска по «_Fld344»; у регистра
# бухгалтерии поле может быть с дебетом / кредитом: _Fld344Dt, _Fld344CtRRef
FIELD_SIDES = ("", "Dt", "Ct")
FIELD_SUFFIXES = ("", "RRef", "TRef", "_TYPE", "_RTRef", "_RRRef", "_N", "_S", "_T", "_L", "_B")
# Части одного поля: _Fld344_TYPE / _RTRef / _RRRef, _RecorderTRef + _RecorderRRef, _OwnerID_TYPE ...
_PART_RE = re.compile(r"^(_\w+?)(_TYPE|_RTRef|_RRRef|_N|_S|_T|_L|_B|TRef|RRef)$")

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
    {object_key}}}; перечитывается после новой загрузки (source.loaded_at / file_md5)."""
    src = source(client)
    loaded_at = (src.get("loaded_at"), src.get("file_md5"))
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
        names = [(base + side + s).lower() for side in FIELD_SIDES for s in FIELD_SUFFIXES]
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


def field_base(db: str) -> str:
    """Общая часть колонок одного поля: _Fld344_RTRef -> _Fld344, _RecorderTRef -> _Recorder; иначе - имя."""
    m = _PART_RE.match(db or "")
    return m.group(1) if m else db


def column_label(columns: List[Dict[str, Any]]) -> str:
    """`_Fld338` | `_Fld339RRef` | `_Fld344_TYPE/_RTRef/_RRRef` (составной). Одна колонка в нескольких таблицах
    (общий реквизит, итоги регистра) - один раз."""
    names = list(dict.fromkeys(c["db"] for c in columns))
    if not names:
        return ""
    if len(names) == 1:
        return f"`{names[0]}`"
    base = field_base(names[0])
    if base != names[0] and all(field_base(n) == base for n in names):
        return f"`{base}` (составной: " + ", ".join(f"`{n[len(base):]}`" for n in names) + ")"
    return ", ".join(f"`{n}`" for n in names)


def table_title(t: Dict[str, Any]) -> str:
    what = t.get("table_name") or t.get("metadata") or "служебная"
    purpose = t.get("purpose") or ""
    code = f", код типа {t['ref_type_code']} (_RTRef = 0x{t['ref_type_code']:08X})" if t.get("ref_type_code") else ""
    return f"`{t['db_table']}` — {what} ({purpose}{code})"


def format_table(t: Dict[str, Any], highlight: Optional[set] = None,
                 types: Optional[Dict[str, str]] = None) -> List[str]:
    """Колонки таблицы с именами 1С; части составного поля - одной строкой; у простых - вид значения
    (по metadata_types)."""
    out = [f"### {table_title(t)}"]
    if t.get("metadata") and t.get("metadata") != t.get("table_name"):
        out.append(f"Метаданные: {t['metadata']}")
    fields = t.get("fields") or []
    groups: List[List[Dict[str, Any]]] = []
    for f in fields:  # части одного поля идут подряд: _Fld344_TYPE, _Fld344_RTRef, _Fld344_RRRef
        base = field_base(f["db"])
        if groups and base != f["db"] and field_base(groups[-1][0]["db"]) == base:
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
            value = field_kind(f, types) if f["db"] != "_IDRRef" else ""
            part = f" — {PART_LABELS[value]}" if value in PART_LABELS else ""
            out.append(f"- `{f['db']}` → {name} ({kind}){part}{mark}")
    if t.get("indexes"):
        out.append("Индексы: " + "; ".join(f"{i['name']} ({', '.join(i.get('fields') or [])})"
                                          for i in t["indexes"]))
    return out


def value_kind(type_1c: Any) -> str:
    """Вид значения по типу реквизита из метаданных ("Логический", "Дата/Время", "Справочник.X", "Строка, Число")."""
    t = str(type_1c or "").strip()
    if not t:
        return ""
    if "," in t:
        return "composite"
    if t in ("Логический", "Булево"):
        return "bool"
    if t.startswith(("Дата", "Время")):
        return "date"
    if t == "Число":
        return "number"
    if t == "Строка":
        return "string"
    if t == "ХранилищеЗначения":
        return "storage"
    if t == "УникальныйИдентификатор":
        return "uuid"
    return "ref" if "." in t or t.endswith("Ref") else ""


def metadata_types(get_object, tables: List[Dict[str, Any]]) -> Dict[str, str]:
    """Путь метаданных колонки (`Документ.Волна.Реквизит.КвоКонт`) -> тип реквизита из описания объекта.

    get_object(object_type, object_name) -> payload коллекции объектов (attributes, tabular_sections,
    register_info, properties). Нужен для простых колонок `_FldNNN`: по имени колонки вид не виден.
    """
    result: Dict[str, str] = {}
    objects = {tuple(f["metadata"].split(".")[:2]) for t in tables for f in t.get("fields") or []
               if f.get("metadata") and not f.get("part") and f["metadata"].count(".") >= 1}
    for key in objects:
        obj = get_object(*key) or {}
        base = ".".join(key)

        def add(path: str, items: Any) -> None:
            for a in items or []:
                if isinstance(a, dict) and a.get("Имя"):
                    result[f"{path}.{a['Имя']}"] = a.get("Тип", "")

        add(f"{base}.Реквизит", obj.get("attributes"))
        reg = obj.get("register_info") if isinstance(obj.get("register_info"), dict) else {}
        add(f"{base}.Измерение", reg.get("dimensions"))
        add(f"{base}.Ресурс", reg.get("resources"))
        for ts in obj.get("tabular_sections") or []:
            if isinstance(ts, dict) and ts.get("Имя"):
                add(f"{base}.ТабличнаяЧасть.{ts['Имя']}.Реквизит", ts.get("Реквизиты") or ts.get("attributes"))
        props = obj.get("properties") if isinstance(obj.get("properties"), dict) else {}
        if props.get("Тип"):  # общий реквизит, константа: тип - свойство самого объекта
            result[base] = props["Тип"]
    return result


def field_kind(f: Dict[str, Any], types: Optional[Dict[str, str]] = None) -> str:
    """Вид значения колонки: часть составного / ссылка (по суффиксу), стандартное поле, тип из метаданных."""
    if f.get("part"):
        return f["part"]
    kind = STANDARD_KINDS.get(f["db"].lower())
    if kind:
        return kind
    kind = value_kind((types or {}).get(f.get("metadata") or ""))
    return "" if kind in ("composite", "ref") else kind


def _cols(names: List[str], limit: int = 6) -> str:
    shown = ", ".join(f"`{n}`" for n in names[:limit])
    return shown + (f" и ещё {len(names) - limit}" if len(names) > limit else "")


def query_hints(tables: List[Dict[str, Any]], types: Optional[Dict[str, str]] = None) -> List[str]:
    """Подсказки для запросов к таблицам 1С - угоды платформы, только относящиеся к показанным таблицам.

    types - результат metadata_types (вид простых колонок `_FldNNN`); без него булево и даты в простых
    реквизитах не распознаются.
    """
    hints = []
    fields = [f for t in tables for f in t.get("fields") or []]
    names = {f["db"] for f in fields}
    by_kind: Dict[str, List[str]] = {}
    for f in fields:
        kind = field_kind(f, types)
        if kind and f["db"] not in by_kind.setdefault(kind, []):
            by_kind[kind].append(f["db"])

    if any(t.get("purpose") == "ТабличнаяЧасть" for t in tables):
        hints.append("строки ТЧ связаны с шапкой: `<таблица ТЧ>.<Основная>_IDRRef = <Основная>._IDRRef`, "
                     "порядок - `_LineNoNNN`")
    if any(n == "_IDRRef" or n.endswith("RRef") for n in names):
        hints.append("ссылка - `binary(16)`. Навигационная ссылка `e1cib/data/...?ref=<32 hex>` - это `_IDRRef` "
                     "как есть: `WHERE _IDRRef = 0x<hex>`, вывод - `CONVERT(char(32), _IDRRef, 2)`. "
                     "GUID (`Ссылка.УникальныйИдентификатор()`, логи, обмен) - байты переставлены: при "
                     "`h = CONVERT(char(32), _IDRRef, 2)` GUID = `LOWER(SUBSTRING(h,25,8)+'-'+SUBSTRING(h,21,4)+'-'"
                     "+SUBSTRING(h,17,4)+'-'+SUBSTRING(h,1,4)+'-'+SUBSTRING(h,5,12))`; обратно (GUID `g` → ссылка) - "
                     "`CONVERT(binary(16), SUBSTRING(g,20,4)+SUBSTRING(g,25,12)+SUBSTRING(g,15,4)+SUBSTRING(g,10,4)"
                     "+SUBSTRING(g,1,8), 2)`. Пустая ссылка - `0x00000000000000000000000000000000`")
    prefixes = {n[:-len("_TYPE")] for n in names if n.endswith("_TYPE")}
    if prefixes:
        present = {n[len(p):] for p in prefixes for n in names if n.startswith(p + "_")}
        codes = ["`0x01` Неопределено"] + [label for suffix, label in TYPE_CODES if suffix in present]
        hint = "составное поле: `_TYPE` - вид значения: " + ", ".join(codes) + "; значение - в колонке своей части"
        if "_RTRef" in present:
            hint += ("; `_RTRef` - код типа → таблица (get_db_table(\"0x0000NNNN\")), `_RRRef` - ссылка "
                     "(= `_IDRRef` той таблицы); `_TYPE = 0x00` при заполненном `_RTRef` - смотрите `_RTRef`")
        hints.append(hint)
    trefs = sorted(n for n in names if n.endswith("TRef") and not n.endswith("_RTRef"))
    if trefs:
        hints.append(f"ссылка на несколько типов без `_TYPE` ({_cols(trefs)}): `<поле>TRef` - код типа (как "
                     "`_RTRef`: get_db_table(\"0x0000NNNN\")), `<поле>RRef` - ссылка")
    if any(re.search(r"(\d|Account)(Dt|Ct)(RRef|_\w+)?$", n) for n in names):
        hints.append("регистр бухгалтерии: `...Dt` - сторона дебета, `...Ct` - кредита (`_AccountDtRRef`, "
                     "`_Fld344CtRRef`); поле без суффикса - общее для обеих сторон")
    if "_EnumOrder" in names:
        hints.append("значение перечисления: поле-ссылка = `_IDRRef` таблицы перечисления; номер - `_EnumOrder` "
                     "(порядок значений - get_object_metadata(\"Перечисление\", ...))")
    if by_kind.get("bool"):
        hint = f"булево - `binary(1)`: `0x01` Истина, `0x00` Ложь ({_cols(by_kind['bool'])})"
        if "_Marked" in names:
            hint += "; `_Marked` - пометка удаления"
        if "_Posted" in names:
            hint += "; `_Posted` - проведён"
        if "_Folder" in names:
            hint += "; `_Folder` наоборот: `0x00` - группа, `0x01` - элемент"
        hints.append(hint)
    if by_kind.get("date"):
        hints.append(f"даты ({_cols(by_kind['date'])}): в базе со смещением дат год = реальный + 2000 "
                     "(2026 → 4026), пустая дата - `2001-01-01`; есть ли смещение - по данным "
                     "(`SELECT TOP 1` даты: год > 3000 - есть). Фильтр - `>= DATEADD(year, 2000, '2026-10-01')`, "
                     "вывод - `DATEADD(year, -2000, <дата>)`; без смещения пустая дата - минимальное значение колонки")
    if by_kind.get("string"):
        hints.append(f"строки ({_cols(by_kind['string'])}) - `nvarchar` или `nchar` (дополнен пробелами: `RTRIM`, "
                     "`LIKE`); литералы с кириллицей - `N'...'`")
    if by_kind.get("storage"):
        hints.append(f"хранилище значения ({_cols(by_kind['storage'])}) - сжатые данные платформы, в SQL не читаются")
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
    out += [f"  {n}" for n in notes(src)]
    return out


def warnings(src: Dict[str, Any]) -> List[str]:
    """Расхождения, найденные при загрузке (sql_loader): структура и конфигурация / снимок SQL.
    Даты выгрузки структуры и разбора конфигурации не сравниваются (в старых индексах есть checks.config.stale -
    не показывается): структуру не перезагружают, если она не менялась; разные версии видны по содержимому."""
    out = []
    cfg = (src.get("checks") or {}).get("config") or {}
    n = sum(len(cfg.get(k) or []) for k in ("objects_without_tables", "tables_without_object",
                                            "fields_without_column", "columns_without_field"))
    if n:
        out.append(f"структура хранения расходится с конфигурацией в индексе ({n} расхождений) - "
                   "выгружены из разных версий; колонки могут не совпадать")
    sql = (src.get("checks") or {}).get("sql") or {}
    if "match_ok" in sql and not sql["match_ok"]:
        out.append(f"структура совпадает со снимком SQL на {sql.get('match', 0):.0%} - похоже, другая база")
    return out


def notes(src: Dict[str, Any]) -> List[str]:
    """Сведения без предупреждения (только diagnose_database): ссылки снимка SQL на то, чего в базе нет, -
    обычно представления над удалёнными объектами или реквизитами, при совпадении баз это не ошибка."""
    sql = (src.get("checks") or {}).get("sql") or {}
    if not sql.get("match_ok", True):
        return []
    tables, columns = len(sql.get("missing_tables") or []), len(sql.get("missing_columns") or [])
    if not (tables or columns):
        return []
    return [f"Снимок SQL ссылается на то, чего в базе нет: таблиц {tables}, объектов с пропавшими колонками "
            f"{columns} - обычно представления над удалёнными объектами или реквизитами "
            "(список - storage_report.txt в INIT/sql_loader)"]
