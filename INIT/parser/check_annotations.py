#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка перехватов событий форм расширения (callType в Form.xml).

    python check_annotations.py <выгрузка расширения> <разбор расширения> [<merged>]

Проверяет:
1. события с callType в Form.xml форм расширения (события формы, элементов, команд) и их цели;
2. в разборе расширения (modules_metadata.json) у обработчиков есть annotation_type/annotation_target;
3. в объединённом коде (merged/modules) есть метки «РАСШИРЕНИЕ [<имя>]: &...("<цель>")».

Аннотации в код модуля расширения не вставляются (номера строк совпадают с выгрузкой) - они хранятся
в метаданных процедур и применяются при объединении.
"""
import json
import sys
from pathlib import Path

from config_extras import form_event_handlers


def form_module_path(rel_form_xml: Path) -> str:
    """Documents/X/Forms/Ф/Ext/Form.xml -> modules/Документ/X/МодульФормы_Ф.bsl"""
    from parse_1c_conf import Config1CParser
    parts = rel_form_xml.parts
    kind = Config1CParser.OBJECT_TYPES.get(parts[0], parts[0])
    if parts[0] == "CommonForms":
        return f"modules/{kind}/{parts[1]}/МодульФормы.bsl"
    return f"modules/{kind}/{parts[1]}/МодульФормы_{parts[3]}.bsl"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    ext_dir, parsed_dir = Path(sys.argv[1]), Path(sys.argv[2])
    merged_dir = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    ext_name = parsed_dir.name

    modules = json.loads((parsed_dir / "modules_metadata.json").read_text(encoding="utf-8"))
    procs = {}
    for m in modules:
        for p in (m.get("procedures") or []) + (m.get("functions") or []):
            procs[(m["file_path"].replace("\\", "/"), p["name"])] = p

    total = ok = merged_ok = 0
    for form_xml in sorted(ext_dir.rglob("Form.xml")):
        if form_xml.parent.name != "Ext":
            continue
        info = form_event_handlers(form_xml)
        if not info["intercepts"]:
            continue
        rel = form_xml.relative_to(ext_dir)
        module = form_module_path(rel)
        merged_code = ""
        if merged_dir and (merged_dir / module).exists():
            merged_code = (merged_dir / module).read_text(encoding="utf-8")
        print(f"\n[FORM] {rel}" + ("  (BaseForm есть)" if info["base"] is not None else ""))
        for it in info["intercepts"]:
            total += 1
            p = procs.get((module, it["handler"]))
            target = p.get("annotation_target") if p else ""
            good = bool(p and p.get("annotation_type") == it["annotation_type"])
            ok += good
            line = (f"   {'OK  ' if good else 'FAIL'} {it['key']} [{it['call_type']}] {it['handler']} -> "
                    f"{target or '(цель уточняется при объединении)'}")
            if merged_code:
                # Цель в merged могла уточниться по Form.xml основной конфигурации - проверяем вид перехвата
                # и что процедура расширения не осталась отдельной («не найдена»)
                mark = f"РАСШИРЕНИЕ [{ext_name}]: &{it['annotation_type']}("
                found = mark in merged_code and f"Процедура {it['handler']}(" not in merged_code
                merged_ok += found
                line += "  | merged: " + ("есть" if found else "НЕТ")
            print(line)
            if not p:
                print(f"        процедура {it['handler']} не найдена в {module}")

    print(f"\nПерехватов с callType: {total}, с аннотацией в разборе: {ok}"
          + (f", с меткой в merged: {merged_ok}" if merged_dir else ""))
    return 0 if ok == total else 2


if __name__ == "__main__":
    sys.exit(main())
