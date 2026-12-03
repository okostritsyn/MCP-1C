# -*- coding: utf-8 -*-
"""Структура хранения -> Qdrant (коллекция без векторов за алиасом 1c_db_storage).

Порядок: разбор файла (storage.py) -> проверки по индексу конфигурации и снимку SQL -> изменения относительно
текущей коллекции -> запись в новую коллекцию <алиас>__<время> -> переключение алиаса одним запросом ->
удаление старых коллекций. Битый файл ничего не меняет; расхождения - предупреждения, загрузку не останавливают.
"""
import re
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional

from qdrant_client import QdrantClient
from qdrant_client.models import (CreateAlias, CreateAliasOperation, DeleteAlias, DeleteAliasOperation,
                                  PayloadSchemaType, PointStruct)

from .names_1c import is_1c_table
from .storage import DATA_PURPOSES, point_id, summary

LIST_LIMIT = 50  # строк каждого вида в точке source (полный список - в storage_report.txt)

# Виды объектов конфигурации, у которых есть таблицы в базе
TABLE_OBJECT_TYPES = ("Справочник", "Документ", "Перечисление", "РегистрСведений", "РегистрНакопления",
                      "РегистрБухгалтерии", "РегистрРасчета", "ПланВидовХарактеристик", "ПланСчетов",
                      "ПланВидовРасчета", "ПланОбмена", "БизнесПроцесс", "Задача", "Константа",
                      "Последовательность")
# Поля, которые сверяются с реквизитами конфигурации
CHECKED_ATTR_KINDS = ("Реквизит", "Измерение", "Ресурс")


# ------------------------------------------------------------------ проверка по индексу конфигурации
def _items(obj: Dict[str, Any], ru: str, en: str) -> List[Dict[str, Any]]:
    return obj.get(ru) or obj.get(en) or []


def _name(item: Dict[str, Any]) -> str:
    return item.get("Имя") or item.get("name") or ""


def config_paths(obj: Dict[str, Any]) -> List[str]:
    """Пути метаданных, у которых должны быть колонка или таблица: реквизиты, измерения, ресурсы, табличные части
    и их реквизиты. obj - payload 1c_objects_meta или JSON парсера (ключи на русском)."""
    base = f"{obj.get('object_type') or obj.get('ТипОбъекта')}.{obj.get('object_name') or obj.get('ИмяОбъекта')}"
    reg = obj.get("register_info") or {}
    paths = [f"{base}.Реквизит.{_name(a)}" for a in _items(obj, "Реквизиты", "attributes")]
    paths += [f"{base}.Измерение.{_name(a)}" for a in (obj.get("Измерения") or reg.get("dimensions") or [])]
    paths += [f"{base}.Ресурс.{_name(a)}" for a in (obj.get("Ресурсы") or reg.get("resources") or [])]
    for ts in _items(obj, "ТабличныеЧасти", "tabular_sections"):
        ts_path = f"{base}.ТабличнаяЧасть.{_name(ts)}"
        paths.append(ts_path)
        paths += [f"{ts_path}.Реквизит.{_name(a)}" for a in _items(ts, "Реквизиты", "attributes")]
    return paths


def check_config(tables: List[Dict[str, Any]], objects: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Объекты и реквизиты конфигурации без таблиц/колонок в структуре и наоборот."""
    config_objects = {}
    for o in objects:
        t, n = o.get("object_type") or o.get("ТипОбъекта"), o.get("object_name") or o.get("ИмяОбъекта")
        if t in TABLE_OBJECT_TYPES and n:
            config_objects[f"{t}.{n}"] = o
    data = [t for t in tables if t["purpose"] in DATA_PURPOSES and t["object_key"]]
    storage_objects = {t["object_key"] for t in data if t["purpose"] == "Основная"}
    storage_paths = set()
    for t in data:
        if t["purpose"] == "ТабличнаяЧасть":
            storage_paths.add(t["metadata"])
        storage_paths.update(f["metadata"] for f in t["fields"] if f["attr_kind"] in CHECKED_ATTR_KINDS)
    expected = set()
    for key in storage_objects & set(config_objects):
        expected.update(config_paths(config_objects[key]))
    own = {p for p in storage_paths if ".".join(p.split(".")[:2]) in config_objects}
    return {
        "objects_in_config": len(config_objects),
        "objects_in_storage": len(storage_objects),
        "objects_without_tables": sorted(set(config_objects) - storage_objects),
        "tables_without_object": sorted(storage_objects - set(config_objects)),
        "fields_without_column": sorted(expected - storage_paths),
        "columns_without_field": sorted(own - expected),
    }


def check_freshness(generated_at: str, parsed_at: Optional[str]) -> Optional[str]:
    """Предупреждение, если структура выгружена раньше, чем разобрана конфигурация в индексе."""
    def norm(value: str) -> str:
        return re.sub(r"[^\d]", "", value or "")[:12]  # YYYYMMDDhhmm
    if not generated_at or not parsed_at:
        return None
    if norm(generated_at) < norm(parsed_at):
        return (f"структура выгружена {generated_at} UTC - раньше, чем разобрана конфигурация в индексе "
                f"({parsed_at}); выгрузите структуру заново")
    return None


# ------------------------------------------------------------------ проверка по снимку SQL
def check_sql(tables: List[Dict[str, Any]], sql_objects: List[Dict[str, Any]],
              match_min: float) -> Dict[str, Any]:
    """Таблицы 1С и колонки, на которые ссылается снимок SQL, - есть ли они в структуре (совпадение баз и версий)."""
    columns_by_table = {t["db_table_lower"]: set(t["field_names"]) for t in tables}
    used_by: Dict[str, List[str]] = {}
    spelled: Dict[str, str] = {}  # имя таблицы как в снимке
    missing_columns, columns_total, columns_found = [], 0, 0
    for o in sql_objects:
        if o.get("copy_of"):
            continue
        refs = set(o.get("reads") or []) | set(o.get("writes") or [])
        base = (o.get("table_1c") or {}).get("db_table")
        if base:
            refs.add(base)
        for r in refs:
            if is_1c_table(r):
                used_by.setdefault(r.lower(), []).append(o["name"])
                spelled.setdefault(r.lower(), r)
        cols = list((o.get("fields_1c") or {}).values())
        if base and cols and base.lower() in columns_by_table:
            have = columns_by_table[base.lower()]
            lost = [c for c in cols if c.lower() not in have]
            columns_total += len(cols)
            columns_found += len(cols) - len(lost)
            if lost:
                missing_columns.append({"object": o["name"], "table": base, "columns": lost})
    missing_tables = [{"table": spelled[t], "used_by": sorted(set(u))} for t, u in sorted(used_by.items())
                      if t not in columns_by_table]
    tables_total = len(used_by)
    tables_found = tables_total - len(missing_tables)
    ratio = min(tables_found / tables_total if tables_total else 1.0,
                columns_found / columns_total if columns_total else 1.0)
    return {"tables_total": tables_total, "tables_found": tables_found, "columns_total": columns_total,
            "columns_found": columns_found, "match": round(ratio, 4), "match_ok": ratio >= match_min,
            "missing_tables": missing_tables, "missing_columns": missing_columns}


# ------------------------------------------------------------------ изменения относительно прошлой загрузки
def diff(old: Dict[str, Dict[str, Any]], new: List[Dict[str, Any]]) -> Dict[str, Any]:
    """old - {db_table_lower: таблица} из текущей коллекции; new - таблицы файла."""
    new_by = {t["db_table_lower"]: t for t in new}
    result = {"first_load": not old, "tables_added": [], "tables_removed": [], "fields_added": [],
              "fields_removed": [], "renamed": [], "moved": []}
    if not old:
        return result
    result["tables_added"] = sorted(new_by[k]["db_table"] for k in set(new_by) - set(old))
    result["tables_removed"] = sorted(old[k]["db_table"] for k in set(old) - set(new_by))
    old_meta, new_meta = {}, {}
    for key in set(old) & set(new_by):
        o, n = old[key], new_by[key]
        if o.get("content_hash") == n["content_hash"]:
            continue
        of = {f["db"]: f for f in o.get("fields") or []}
        nf = {f["db"]: f for f in n["fields"]}
        result["fields_added"] += [f"{n['db_table']}.{f}" for f in sorted(set(nf) - set(of))]
        result["fields_removed"] += [f"{n['db_table']}.{f}" for f in sorted(set(of) - set(nf))]
        for f in sorted(set(of) & set(nf)):
            if (of[f].get("name"), of[f].get("metadata")) != (nf[f]["name"], nf[f]["metadata"]):
                result["renamed"].append(f"{n['db_table']}.{f}: {of[f].get('metadata') or of[f].get('name')} -> "
                                         f"{nf[f]['metadata'] or nf[f]['name']}")
    # Реквизит пересоздан: тот же путь метаданных в той же таблице, другая колонка (SQL-код со старой колонкой
    # сломается). Таблица - часть ключа: реквизит регистра есть и в основной таблице, и в итогах / срезах.
    for t in old.values():
        for f in t.get("fields") or []:
            if f.get("metadata") and f.get("attr_kind") in CHECKED_ATTR_KINDS:
                old_meta[(f["metadata"], f.get("part", ""), t["db_table_lower"])] = f"{t['db_table']}.{f['db']}"
    for t in new:
        for f in t["fields"]:
            if f["metadata"] and f["attr_kind"] in CHECKED_ATTR_KINDS:
                new_meta[(f["metadata"], f["part"], t["db_table_lower"])] = f"{t['db_table']}.{f['db']}"
    for key in sorted(set(old_meta) & set(new_meta)):
        if old_meta[key] != new_meta[key]:
            result["moved"].append(f"{key[0]}{'/' + key[1] if key[1] else ''}: {old_meta[key]} -> {new_meta[key]}")
    return result


def changes_count(changes: Dict[str, Any]) -> int:
    return sum(len(v) for k, v in changes.items() if isinstance(v, list))


# ------------------------------------------------------------------ Qdrant
def _scroll(client: QdrantClient, collection: str, payload: Any) -> Iterable[Any]:
    offset = None
    while True:
        batch, offset = client.scroll(collection, limit=500, offset=offset, with_payload=payload,
                                      with_vectors=False)
        yield from batch
        if offset is None:
            return


def alias_target(client: QdrantClient, alias: str) -> Optional[str]:
    for a in client.get_aliases().aliases:
        if a.alias_name == alias:
            return a.collection_name
    return None


def current_tables(client: QdrantClient, alias: str) -> Dict[str, Dict[str, Any]]:
    target = alias_target(client, alias) or (alias if client.collection_exists(alias) else None)
    if not target:
        return {}
    tables = {}
    for p in _scroll(client, target, ["kind", "db_table", "db_table_lower", "fields", "content_hash"]):
        pl = p.payload or {}
        if pl.get("kind") == "table":
            tables[pl["db_table_lower"]] = pl
    return tables


def config_objects(client: QdrantClient, collection: str) -> List[Dict[str, Any]]:
    if not client.collection_exists(collection):
        return []
    fields = ["object_type", "object_name", "attributes", "tabular_sections", "register_info"]
    return [dict(p.payload or {}) for p in _scroll(client, collection, fields)]


def index_meta(client: QdrantClient, collection: str) -> Dict[str, Any]:
    if not client.collection_exists(collection):
        return {}
    points = client.retrieve(collection, ids=[1], with_payload=True)
    return dict(points[0].payload or {}) if points else {}


def sql_objects(client: QdrantClient, collection: str) -> List[Dict[str, Any]]:
    if not client.collection_exists(collection):
        return []
    fields = ["name", "copy_of", "table_1c", "fields_1c", "reads", "writes", "database", "snapshot_date"]
    return [dict(p.payload or {}) for p in _scroll(client, collection, fields)]


def _now() -> str:
    # С секундами: MCP перечитывает индекс по смене loaded_at / file_md5 (две загрузки за минуту различимы)
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def analyze(storage: Dict[str, Any], client: QdrantClient, alias: str, collection_objects: str,
            collection_meta: str, collection_sql: str, match_min: float) -> Dict[str, Any]:
    """Проверки и изменения без записи («Проверить»)."""
    tables = storage["tables"]
    checks: Dict[str, Any] = {}
    objects = config_objects(client, collection_objects)
    if objects:
        checks["config"] = check_config(tables, objects)
        meta = index_meta(client, collection_meta)
        checks["config"]["index_config"] = f"{meta.get('config_name') or '?'} {meta.get('config_version') or ''}".strip()
        stale = check_freshness(storage["source"]["generated_at"], meta.get("parsed_at"))
        if stale:
            checks["config"]["stale"] = stale
    else:
        checks["config"] = {"skipped": f"индекса конфигурации ({collection_objects}) нет или он пуст"}
    sql = sql_objects(client, collection_sql)
    if sql:
        checks["sql"] = check_sql(tables, sql, match_min)
        first = sql[0]
        checks["sql"]["snapshot"] = f"{first.get('database') or '?'}, {first.get('snapshot_date') or '?'}"
    else:
        checks["sql"] = {"skipped": f"снимка SQL ({collection_sql}) нет - сверка с базой только в mssql-mcp"}
    return {"source": {**storage["source"], **summary(storage)}, "checks": checks,
            "changes": diff(current_tables(client, alias), tables)}


def warnings_of(report: Dict[str, Any]) -> List[str]:
    """Короткие предупреждения для UI / CLI."""
    out = []
    cfg = report["checks"].get("config", {})
    if cfg.get("stale"):
        out.append(cfg["stale"])
    for key, label in (("objects_without_tables", "объектов конфигурации без таблиц"),
                       ("tables_without_object", "таблиц объектов, которых нет в индексе конфигурации"),
                       ("fields_without_column", "реквизитов без колонки"),
                       ("columns_without_field", "колонок реквизитов, которых нет в конфигурации")):
        if cfg.get(key):
            out.append(f"{len(cfg[key])} {label} - структура и конфигурация в индексе с разных версий?")
    sql = report["checks"].get("sql", {})
    if "match" in sql and not sql["match_ok"]:
        out.append(f"совпадение со снимком SQL {sql['match']:.0%} - структура, похоже, из другой базы")
    elif sql.get("missing_tables") or sql.get("missing_columns"):
        out.append(f"снимок SQL ссылается на то, чего в базе нет: таблиц {len(sql['missing_tables'])}, "
                   f"объектов с пропавшими колонками {len(sql['missing_columns'])}")
    return out


def _truncate(value: Any) -> Any:
    if isinstance(value, list):
        return value[:LIST_LIMIT]
    if isinstance(value, dict):
        return {k: _truncate(v) for k, v in value.items()}
    return value


def write(storage: Dict[str, Any], report: Dict[str, Any], client: QdrantClient, alias: str,
          keep_previous: int = 1, file_md5: str = "", batch_size: int = 256,
          log: Callable[[str], None] = print,
          progress: Optional[Callable[[int, int], None]] = None) -> str:
    """Записать новую коллекцию и переключить на неё алиас. Возвращает имя новой коллекции."""
    tables = storage["tables"]
    name = f"{alias}__{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    log(f"Создание коллекции {name}...")
    client.create_collection(name, vectors_config={})
    for field, schema in (("kind", PayloadSchemaType.KEYWORD), ("db_table_lower", PayloadSchemaType.KEYWORD),
                          ("object_key", PayloadSchemaType.KEYWORD), ("field_names", PayloadSchemaType.KEYWORD),
                          ("purpose", PayloadSchemaType.KEYWORD), ("ref_type_code", PayloadSchemaType.INTEGER)):
        client.create_payload_index(name, field, schema)
    loaded_at = _now()
    for start in range(0, len(tables), batch_size):
        batch = tables[start:start + batch_size]
        client.upsert(name, points=[PointStruct(id=point_id(t["db_table"]), vector={}, payload=t) for t in batch],
                      wait=True)
        if progress:
            progress(start + len(batch), len(tables))
    source = {"kind": "source", **report["source"], "file_md5": file_md5, "loaded_at": loaded_at,
              "checks": _truncate(report["checks"]), "changes": _truncate(report["changes"])}
    client.upsert(name, points=[PointStruct(id=0, vector={}, payload=source)], wait=True)
    count = client.count(name, exact=True).count
    if count != len(tables) + 1:
        client.delete_collection(name)
        raise RuntimeError(f"в {name} записано {count} точек вместо {len(tables) + 1} - алиас не переключён")

    old_target = alias_target(client, alias)
    if not old_target and client.collection_exists(alias):
        log(f"Коллекция {alias} без алиаса - удаляется, чтобы занять имя алиасом")
        client.delete_collection(alias)
    ops = []
    if old_target:
        ops.append(DeleteAliasOperation(delete_alias=DeleteAlias(alias_name=alias)))
    ops.append(CreateAliasOperation(create_alias=CreateAlias(collection_name=name, alias_name=alias)))
    client.update_collection_aliases(change_aliases_operations=ops)
    log(f"Алиас {alias} -> {name}")

    versions = sorted(c.name for c in client.get_collections().collections if c.name.startswith(alias + "__"))
    for old in versions[:-(keep_previous + 1)]:
        client.delete_collection(old)
        log(f"Удалена старая коллекция {old}")
    return name


# ------------------------------------------------------------------ отчёт
def format_report(report: Dict[str, Any], warnings: List[str]) -> str:
    src = report["source"]
    lines = [f"Конфигурация: {src.get('config_name')} {src.get('config_version') or ''}".rstrip(),
             f"Выгружено: {src.get('generated_at')} UTC; ИБ: {src.get('ib_connection') or '-'}",
             f"Таблиц: {src['tables']}, полей: {src['fields']}"]
    lines += [f"  {k}: {v}" for k, v in src["tables_by_purpose"].items()]
    lines += ["", "Предупреждения разбора:"] + [f"  {w}" for w in warnings] if warnings else []

    cfg = report["checks"].get("config", {})
    lines += ["", "Сверка с индексом конфигурации:"]
    if cfg.get("skipped"):
        lines.append(f"  пропущена: {cfg['skipped']}")
    else:
        lines.append(f"  индекс: {cfg.get('index_config')}; объектов с таблицами в конфигурации "
                     f"{cfg['objects_in_config']}, в структуре {cfg['objects_in_storage']}")
        if cfg.get("stale"):
            lines.append(f"  ⚠ {cfg['stale']}")
        for key, label in (("objects_without_tables", "объекты конфигурации без таблиц"),
                           ("tables_without_object", "таблицы объектов, которых нет в индексе"),
                           ("fields_without_column", "реквизиты без колонки"),
                           ("columns_without_field", "колонки реквизитов, которых нет в конфигурации")):
            if cfg.get(key):
                lines.append(f"  ⚠ {label} ({len(cfg[key])}):")
                lines += [f"     {x}" for x in cfg[key]]
        if not any(cfg.get(k) for k in ("objects_without_tables", "tables_without_object",
                                         "fields_without_column", "columns_without_field", "stale")):
            lines.append("  расхождений нет")

    sql = report["checks"].get("sql", {})
    lines += ["", "Сверка со снимком SQL:"]
    if sql.get("skipped"):
        lines.append(f"  пропущена: {sql['skipped']}")
    else:
        lines.append(f"  снимок {sql.get('snapshot')}: таблиц 1С {sql['tables_found']}/{sql['tables_total']}, "
                     f"колонок представлений {sql['columns_found']}/{sql['columns_total']} "
                     f"({sql['match']:.1%}{'' if sql['match_ok'] else ' - ниже порога'})")
        for t in sql["missing_tables"]:
            lines.append(f"  ⚠ таблицы {t['table']} нет в базе; обращаются: {', '.join(t['used_by'][:10])}")
        for c in sql["missing_columns"]:
            lines.append(f"  ⚠ {c['object']}: колонок {', '.join(c['columns'])} нет в {c['table']}")

    ch = report["changes"]
    lines += ["", "Изменения относительно текущей коллекции:"]
    if ch["first_load"]:
        lines.append("  первая загрузка")
    elif not changes_count(ch):
        lines.append("  нет")
    for key, label in (("tables_added", "таблицы добавлены"), ("tables_removed", "таблицы удалены"),
                       ("fields_added", "колонки добавлены"), ("fields_removed", "колонки удалены"),
                       ("renamed", "переименованы"),
                       ("moved", "реквизит в новой колонке (SQL со старой колонкой сломается)")):
        if ch.get(key):
            lines.append(f"  {label} ({len(ch[key])}):")
            lines += [f"     {x}" for x in ch[key]]
    return "\n".join(lines) + "\n"

