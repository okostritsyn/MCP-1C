# -*- coding: utf-8 -*-
"""Структура хранения базы 1С (ПолучитьСтруктуруХраненияБазыДанных) -> таблицы для коллекции 1c_db_storage.

Вход - storage.json, выгруженный из 1С:
  {ИмяКонфигурации, ВерсияКонфигурации, ДатаГенерацииUTC, СтрокаСоединенияИнформационнойБазы,
   Таблицы: [{ИмяТаблицыХранения, ИмяТаблицы, Метаданные, Назначение,
              Поля: [{ИмяПоляХранения, ИмяПоля, Метаданные}],
              Индексы: [{ИмяИндексаХранения, Поля: [поле как выше | "_Fld338"]}]}]}
Таблицы / Поля / Индексы могут быть JSON-строками (ранний формат выгрузки) - разворачиваются.

Выход - {"source": {...}, "tables": [таблица, ...]}; поля таблицы описаны в docs/PLAN-db-storage.md.
"""
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Назначение таблиц, которые описывают данные объекта; остальные - служебные (настройки, итоги, регистрация...)
DATA_PURPOSES = ("Основная", "ТабличнаяЧасть")

# Основные таблицы ссылочных типов: число в имени - код типа в _RTRef составного поля
_REF_TABLE_RE = re.compile(r"^_(?:Reference|Document|Enum|Chrc|Acc|BPr|Task|Node|CKinds)(\d+)$", re.IGNORECASE)

# Части составного типа и ссылки - по суффиксу имени колонки (порядок важен: _RTRef раньше TRef, _RRRef раньше
# RRef). TRef - код типа ссылки на несколько типов без _TYPE: _RecorderTRef + _RecorderRRef, _NodeTRef + _NodeRRef
_FIELD_PARTS = (("_TYPE", "type"), ("_RTRef", "ref_type"), ("TRef", "ref_type"), ("_RRRef", "ref"), ("RRef", "ref"),
                ("_N", "number"), ("_S", "string"), ("_T", "date"), ("_L", "bool"), ("_B", "binary"))


class StorageFormatError(ValueError):
    """Файл не похож на структуру хранения - коллекция не трогается."""


def _unwrap(value: Any, what: str) -> Any:
    """Ранний формат: вложенный массив записан JSON-строкой."""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise StorageFormatError(f"{what}: строка не является JSON ({e})") from e
    return value


def read_file(path: Path) -> Dict[str, Any]:
    """storage.json (UTF-8, с BOM или без)."""
    return read_bytes(Path(path).read_bytes())


def read_bytes(data: bytes) -> Dict[str, Any]:
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise StorageFormatError(f"не JSON в UTF-8: {e}") from e


def field_part(db_name: str) -> str:
    """_Fld559_RTRef -> ref_type, _Fld339RRef -> ref, _Fld338 -> "" (простое поле)."""
    for suffix, part in _FIELD_PARTS:
        if db_name.endswith(suffix) and len(db_name) > len(suffix):
            return part
    return ""


def ref_type_code(db_table: str) -> Optional[int]:
    m = _REF_TABLE_RE.match(db_table)
    return int(m.group(1)) if m else None


def split_metadata(path: str) -> Tuple[str, str, str]:
    """Справочник.ТипыТоваров.ТабличнаяЧасть.ФирмыЗакупки -> (Справочник, ТипыТоваров, ТабличнаяЧасть.ФирмыЗакупки)."""
    parts = (path or "").split(".")
    if len(parts) < 2:
        return (parts[0] if parts and parts[0] else ""), "", ""
    return parts[0], parts[1], ".".join(parts[2:])


def attr_kind(field_metadata: str, name: str, table_metadata: str = "") -> str:
    """Вид поля по его метаданным: Реквизит, Измерение, Ресурс, ОбщийРеквизит...; Стандартный - есть имя, нет
    метаданных или они совпадают с метаданными таблицы (Ссылка, Код, Период, НомерСтроки ТЧ); "" - служебное
    поле без имени 1С."""
    parts = (field_metadata or "").split(".")
    if len(parts) >= 2 and field_metadata != table_metadata:
        return parts[-2]
    return "Стандартный" if name else ""


def _field(raw: Dict[str, Any], where: str, table_metadata: str) -> Dict[str, Any]:
    if not isinstance(raw, dict) or not raw.get("ИмяПоляХранения"):
        raise StorageFormatError(f"{where}: поле без ИмяПоляХранения")
    db = raw["ИмяПоляХранения"]
    name = raw.get("ИмяПоля") or ""
    metadata = raw.get("Метаданные") or ""
    return {"db": db, "name": name, "metadata": metadata, "attr_kind": attr_kind(metadata, name, table_metadata),
            "part": field_part(db)}


def _index(raw: Dict[str, Any], where: str) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise StorageFormatError(f"{where}: индекс не объект")
    fields = _unwrap(raw.get("Поля") or [], f"{where}.Поля")
    names = [f if isinstance(f, str) else (f or {}).get("ИмяПоляХранения", "") for f in fields]
    return {"name": raw.get("ИмяИндексаХранения") or "", "fields": [n for n in names if n]}


def content_hash(table: Dict[str, Any]) -> str:
    keys = ("db_table", "table_name", "metadata", "purpose", "fields", "indexes")
    text = json.dumps({k: table.get(k) for k in keys}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_table(raw: Dict[str, Any], i: int) -> Dict[str, Any]:
    if not isinstance(raw, dict) or not raw.get("ИмяТаблицыХранения"):
        raise StorageFormatError(f"таблица №{i + 1}: нет ИмяТаблицыХранения")
    db_table = raw["ИмяТаблицыХранения"]
    where = f"таблица {db_table}"
    raw_fields = _unwrap(raw.get("Поля"), f"{where}.Поля")
    if not isinstance(raw_fields, list):
        raise StorageFormatError(f"{where}: Поля не массив")
    raw_indexes = _unwrap(raw.get("Индексы") or [], f"{where}.Индексы")
    metadata = raw.get("Метаданные") or ""
    purpose = raw.get("Назначение") or ""
    object_type, object_name, part = split_metadata(metadata)
    fields = [_field(f, where, metadata) for f in raw_fields]
    table = {
        "kind": "table",
        "db_table": db_table,
        "db_table_lower": db_table.lower(),
        "table_name": raw.get("ИмяТаблицы") or "",
        "metadata": metadata,
        "object_type": object_type,
        "object_name": object_name,
        "object_key": f"{object_type}.{object_name}" if object_name else "",
        "part": part,
        "purpose": purpose,
        "service": purpose not in DATA_PURPOSES or not metadata,
        "fields": fields,
        "field_names": [f["db"].lower() for f in fields],
        "indexes": [_index(x, where) for x in raw_indexes or []],
    }
    code = ref_type_code(db_table) if purpose == "Основная" else None
    if code is not None:
        table["ref_type_code"] = code
    table["content_hash"] = content_hash(table)
    return table


def normalize(data: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """Файл -> ({source, tables}, предупреждения). StorageFormatError - если файл не структура хранения."""
    if not isinstance(data, dict):
        raise StorageFormatError("корень файла не объект")
    raw_tables = _unwrap(data.get("Таблицы"), "Таблицы")
    if not isinstance(raw_tables, list) or not raw_tables:
        raise StorageFormatError("нет массива Таблицы или он пуст")
    warnings, tables, seen = [], [], set()
    for i, raw in enumerate(raw_tables):
        t = normalize_table(raw, i)
        if t["db_table_lower"] in seen:
            warnings.append(f"таблица {t['db_table']} повторяется - взята первая")
            continue
        seen.add(t["db_table_lower"])
        tables.append(t)
    source = {
        "config_name": data.get("ИмяКонфигурации") or "",
        "config_version": data.get("ВерсияКонфигурации") or "",
        "generated_at": data.get("ДатаГенерацииUTC") or "",
        "ib_connection": data.get("СтрокаСоединенияИнформационнойБазы") or "",
    }
    return {"source": source, "tables": tables}, warnings


def point_id(db_table: str) -> int:
    """Детерминированный id точки (63 бита SHA-256 имени таблицы); 0 занят точкой source."""
    return int(hashlib.sha256(db_table.lower().encode("utf-8")).hexdigest()[:16], 16) >> 1 or 1


def summary(storage: Dict[str, Any]) -> Dict[str, Any]:
    tables = storage["tables"]
    by_purpose: Dict[str, int] = {}
    for t in tables:
        by_purpose[t["purpose"] or "-"] = by_purpose.get(t["purpose"] or "-", 0) + 1
    return {"tables": len(tables), "fields": sum(len(t["fields"]) for t in tables),
            "tables_by_purpose": dict(sorted(by_purpose.items(), key=lambda kv: -kv[1]))}
