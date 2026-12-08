#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Папка скриптов SQL-объектов -> sql_structure.json (к SQL Server не подключается).

    python parse_sql.py in_sql/WMS --name WMS [--database wms_preprod] [--out-root out_sql]

Вход - скрипты SSMS «Generate Scripts → один файл на объект» или export_sql_modules.ps1 (UTF-16/UTF-8,
подпапки читаются рекурсивно). Вид объекта берётся из текста CREATE, имя файла не важно.
Таблицы и служебные объекты 1С (_InfoRg…, Config…), диаграммы SSMS пропускаются.
_object_dates.tsv в папке (export_sql_modules.ps1 или запрос к sys.objects) - даты создания и изменения объектов.
Результат: <out-root>/<name>/sql_structure.json и dump_report.txt.
"""
import argparse
import os
import sys
from pathlib import Path

from parsers.sql_structure import apply_object_dates, finalize, read_object_dates, validate, write_output
from parsers.sql_text import parse_object, read_script, script_meta


def parse_folder(folder: Path):
    objects, warnings, meta = [], [], {}
    seen = {}
    for path in sorted(folder.rglob("*.sql")):
        try:
            text = read_script(path)
        except Exception as e:
            warnings.append(f"{path.name}: не прочитан ({e})")
            continue
        for k, v in script_meta(text).items():
            if k == "script_date":
                meta[k] = max(meta.get(k, v), v)
            else:
                meta.setdefault(k, v)
        try:
            obj = parse_object(text)
        except Exception as e:
            warnings.append(f"{path.name}: ошибка разбора ({e})")
            continue
        if obj is None:
            warnings.append(f"{path.name}: нет CREATE PROCEDURE/VIEW/FUNCTION/TRIGGER/TABLE")
            continue
        key = (obj["kind"], obj["name"].lower())
        if key in seen:
            warnings.append(f"{path.name}: {obj['kind']} {obj['name']} уже есть в {seen[key]} - взят последний")
            objects = [o for o in objects if (o["kind"], o["name"].lower()) != key]
        seen[key] = path.name
        obj["file"] = str(path.relative_to(folder)).replace("\\", "/")
        objects.append(obj)
    return objects, warnings, meta


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="папка со скриптами *.sql")
    ap.add_argument("--name", required=True, help="имя набора (папка в out_sql), напр. WMS")
    ap.add_argument("--database", help="имя базы (по умолчанию - из USE [...] в скриптах)")
    ap.add_argument("--snapshot-date", help="дата снимка ГГГГ-ММ-ДД (по умолчанию - Script Date из шапки SSMS)")
    ap.add_argument("--out-root", default=os.getenv("OUT_SQL_DIR", "out_sql"),
                    help="куда писать результат (по умолчанию OUT_SQL_DIR или out_sql)")
    args = ap.parse_args()

    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"❌ Папка не найдена: {folder}")
        return 1
    objects, warnings, meta = parse_folder(folder)
    dates = read_object_dates(folder)
    if dates:
        apply_object_dates(objects, dates)
    source = {"mode": "scripts", "database": args.database or meta.get("database") or args.name,
              "snapshot_date": args.snapshot_date or meta.get("script_date")}
    if not source["snapshot_date"]:
        source.pop("snapshot_date")
    structure = finalize(objects, source)
    error = validate(structure)
    if error:
        print(f"❌ {error}. sql_structure.json не записан.")
        for w in warnings[:20]:
            print(f"   {w}")
        return 2
    path = write_output(structure, Path(args.out_root) / args.name, warnings)
    print((Path(args.out_root) / args.name / "dump_report.txt").read_text(encoding="utf-8"))
    print(f"✅ {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
