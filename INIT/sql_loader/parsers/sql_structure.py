# -*- coding: utf-8 -*-
"""Сборка sql_structure.json из разобранных объектов (parse_sql.py).

Формат не зависит от СУБД:
  {source: {dbms, database, snapshot_date, mode, objects_by_kind},
   objects: [{schema, name, kind, subkind, text, params, comment, calls, functions, reads, writes, write_ops,
              external_refs, external_ops, table_1c, fields_1c, replaces_1c_table, trigger, columns, indexes, clr,
              copy_of, content_hash, modify_date}]}
"""
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from .names_1c import table_1c_head
from .sql_text import mark_copies

FORMAT_VERSION = 1
# Служебные таблицы и процедуры 1С / SSMS - не пользовательские объекты
_SKIP_NAME_RE = re.compile(r'^(?:_[A-Za-z]+\d+.*|Config(?:Save|CAS|CASSave)?|Params|Files|DBSchema|IBVersion|'
                           r'v8users|sysdiagrams|sp_\w*diagram\w*|fn_diagramobjects|_YearOffset|DBSchemaCopy)$',
                           re.IGNORECASE)
DEPENDENCY_KEYS = ("calls", "functions", "reads", "writes")


def is_service_object(name: str) -> bool:
    """Таблицы и служебные объекты 1С, диаграммы SSMS - не выгружаются."""
    return bool(_SKIP_NAME_RE.match(name))


def finalize(objects: List[Dict[str, Any]], source: Dict[str, Any]) -> Dict[str, Any]:
    """Отбросить служебные объекты, почистить зависимости, отметить копии, посчитать статистику."""
    skipped = Counter()
    kept = []
    for o in objects:
        if is_service_object(o["name"]):
            skipped[o["kind"]] += 1
        else:
            kept.append(o)
    objects = sorted(kept, key=lambda o: (o["kind"], o["name"].lower()))

    known = {o["name"].lower() for o in objects}
    for o in objects:
        string_only = {x.lower() for x in o.pop("string_only", [])}
        own = o["name"].lower()
        for key in DEPENDENCY_KEYS:
            values = []
            for v in o.get(key) or []:
                lv = v.lower()
                if lv == own:
                    continue
                # Найдено только в строке (динамический SQL, сообщение): оставляем существующие объекты
                if lv in string_only and lv not in known and not table_1c_head(v):  # таблицы 1С - всегда
                    continue
                values.append(v)
            if key in o:
                o[key] = values
        if o.get("write_ops"):
            o["write_ops"] = {k: v for k, v in o["write_ops"].items() if k in o.get("writes", [])}
    copies = mark_copies(objects)

    by_kind = Counter(o["kind"] if o["kind"] != "function" else f"function_{o.get('subkind', '')}"
                      for o in objects)
    src = dict(source)
    src.setdefault("dbms", "mssql")
    src.setdefault("snapshot_date", date.today().isoformat())
    src["objects_by_kind"] = dict(sorted(by_kind.items()))
    src["copies"] = copies
    if skipped:
        src["skipped_service_objects"] = dict(skipped)
    return {"format_version": FORMAT_VERSION, "source": src, "objects": objects}


DATES_FILE = "_object_dates.tsv"
_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}(?::\d{2})?))?")


def _norm_date(raw: str) -> Optional[str]:
    """«2025-01-07 13:45:12.123» / «2025-01-07T13:45:12» -> «2025-01-07T13:45:12»; иначе None."""
    m = _DATE_RE.match((raw or "").strip())
    if not m:
        return None
    time = m.group(2) or ""
    if len(time) == 5:
        time += ":00"
    return m.group(1) + ("T" + time if time else "")


def read_object_dates(folder: Path) -> Dict[tuple, Dict[str, str]]:
    """_object_dates.tsv (export_sql_modules.ps1 или результат запроса к sys.objects, сохранённый из SSMS):
    колонки schema, name, [type], create_date, modify_date; разделитель - табуляция, «;» или «,».
    -> {(схема, имя) в нижнем регистре: {create_date, modify_date}}. Нет файла - {}."""
    path = folder / DATES_FILE
    if not path.is_file():
        return {}
    raw = path.read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        return {}
    sep = "\t" if "\t" in lines[0] else (";" if ";" in lines[0] else ",")
    header = [h.strip().lower() for h in lines[0].split(sep)]
    if "name" not in header:
        return {}
    col = {h: i for i, h in enumerate(header)}
    result = {}
    for line in lines[1:]:
        cells = [c.strip() for c in line.split(sep)]
        get = lambda key: cells[col[key]] if key in col and col[key] < len(cells) else ""  # noqa: E731
        dates = {k: d for k in ("create_date", "modify_date") if (d := _norm_date(get(k)))}
        if get("name") and dates:
            result[((get("schema") or "dbo").lower(), get("name").lower())] = dates
    return result


def apply_object_dates(objects: List[Dict[str, Any]], dates: Dict[tuple, Dict[str, str]]) -> int:
    """create_date / modify_date объектам из read_object_dates; -> сколько объектов получили даты."""
    by_name: Dict[str, List[Dict[str, str]]] = {}
    for (_, name), d in dates.items():
        by_name.setdefault(name, []).append(d)
    applied = 0
    for o in objects:
        d = dates.get(((o.get("schema") or "dbo").lower(), o["name"].lower()))
        if d is None and len(by_name.get(o["name"].lower(), [])) == 1:  # схема в файле другая / не указана
            d = by_name[o["name"].lower()][0]
        if d:
            o.update(d)
            applied += 1
    return applied


def validate(structure: Dict[str, Any]) -> Optional[str]:
    """Ошибка формата или None. Проверяется до того, как loader очистит коллекцию."""
    if not isinstance(structure, dict) or not isinstance(structure.get("objects"), list):
        return "нет списка objects"
    if not isinstance(structure.get("source"), dict) or not structure["source"].get("database"):
        return "нет source.database"
    if not structure["objects"]:
        return "objects пуст - пользовательских SQL-объектов нет"
    for i, o in enumerate(structure["objects"]):
        if not isinstance(o, dict) or not o.get("name") or not o.get("kind") or not isinstance(o.get("text"), str):
            return f"объект №{i + 1}: нет name, kind или text"
    return None


def write_output(structure: Dict[str, Any], out_dir: Path, warnings: List[str]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "sql_structure.json"
    path.write_text(json.dumps(structure, ensure_ascii=False, indent=1), encoding="utf-8")
    src = structure["source"]
    lines = [f"База: {src.get('database')} ({src.get('dbms')}), снимок: {src.get('snapshot_date')}, "
             f"режим: {src.get('mode')}",
             f"Объектов: {len(structure['objects'])}"]
    lines += [f"  {k}: {v}" for k, v in src.get("objects_by_kind", {}).items()]
    lines.append(f"Копий (copy_of): {src.get('copies', 0)}")
    dated = sum(1 for o in structure["objects"] if o.get("modify_date"))
    lines.append(f"Дата изменения (modify_date): {dated} из {len(structure['objects'])}"
                 + ("" if dated else f" - нет {DATES_FILE}: действующая версия X / X3 / X_old - только по использованию"))
    if src.get("skipped_service_objects"):
        lines.append(f"Пропущены служебные объекты 1С/SSMS: {src['skipped_service_objects']}")
    external = Counter(x for o in structure["objects"] for x in o.get("external_refs") or [])
    if external:
        lines.append(f"Внешние объекты (другие базы, linked server): {len(external)}")
        lines += [f"  {n:4d}  {name}" for name, n in external.most_common(30)]
    if warnings:
        lines.append(f"Предупреждения: {len(warnings)}")
        lines += [f"  {w}" for w in warnings[:200]]
    (out_dir / "dump_report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
