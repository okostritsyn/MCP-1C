# -*- coding: utf-8 -*-
"""Генерує фікстуру звичайної форми Ext/Form.bin обробки ПечатьЭтикеток (форма ФормаОбычная).

    python mcp/tests/fixtures/make_form_bin.py

Запускається вручну (потрібен v8unpack==1.2.15, як у INIT/parser/requirements.txt); результат комітиться.
Форма: ТабличноеПоле «Товары» з колонками (spec specs/1c-form-ordinary-spec.md §7.1) - НомерСтроки (без типу і
елемента редагування), Товар (СправочникСсылка.Номенклатура, ПолеВвода), Количество (Число, версія блоку
властивостей 19 - трапляється у WMS); подія Выбор -> ТоварыВыбор. Текст форми - як у
INIT/parser/tests/test_forms_help.py (table_form_text).
"""
import tempfile
from pathlib import Path

from v8unpack.container import Container

OUT = (Path(__file__).resolve().parent / "conf" / "TestConf" / "DataProcessors" / "ПечатьЭтикеток" / "Forms"
       / "ФормаОбычная" / "Ext" / "Form.bin")

HANDLER = "e1692cc2-605b-4535-84dd-28440238746c"         # вызов процедуры модуля (form_codes.HANDLER_GUID)
PANEL = "09ccdc77-ea1a-4a6d-ab1c-3435eada2433"
TABLE_FIELD = "ea83fe3a-ac3c-4cce-8045-3dddf35b28b1"
TS_COLUMN = "c2cf1953-2796-4fe2-b78c-ff84140b124e"
INPUT_FIELD = "381ed624-9217-4e63-85db-c4c3cb87daae"
NO_EDIT = "00000000-0000-0000-0000-000000000000"
NOMENCLATURE_REF = "7c699d7e-7093-5ea0-9181-204655b3856d"  # TypeId CatalogRef.Номенклатура (Catalogs/Номенклатура.xml)

MODULE = ("Процедура ТоварыВыбор(Элемент, ВыбраннаяСтрока, Колонка, СтандартнаяОбработка)\n"
          "\tСтандартнаяОбработка = Ложь;\n"
          "КонецПроцедуры\n")


def handler(code: int, proc: str) -> str:
    return f'{{{code},{HANDLER},{{3,"{proc}"}}}}'


def column(title: str, name: str, pattern: str, edit: str, version: int = 17) -> str:
    fmt = '{4,0,{0},"",-1,-1,1,0,""}'
    return (f'{{{TS_COLUMN},{{1,{{8,{{{version},{{1,1,{{"ru","{title}"}}}},{{1,0}},{{1,0}},6e1,1,0,-1,-1,12590592,'
            f'{fmt},{fmt},{fmt},16,16,d2314b5d-8da4-4e0f-822b-45e7500eae09,{{3,4,{{0}}}},{{7,3,0,1,100}},'
            f'1,0,0,4,0,"{name}",{{}},13,0,{{1,0}},{pattern},0,1,{edit},{{#base64:AAA=}},0,0,0}},'
            f'{{0,c748d982-2298-412a-8aee-53e8ba8a8308}},{{-1}},{{-1}}}},0,0}}}}')


def form_text() -> str:
    cols = [column("N", "НомерСтроки", '{"Pattern"}', NO_EDIT),
            column("Товар", "Товар", f'{{"Pattern",{{"#",{NOMENCLATURE_REF}}}}}', INPUT_FIELD),
            column("Кол-во", "Количество", '{"Pattern",{"N",7,0,0}}', INPUT_FIELD, version=19)]
    tf = (f'{{{TABLE_FIELD},5,{{5,{{"Pattern",{{"#",{NOMENCLATURE_REF}}}}},{{{{10,0}},{{17,0,'
          f'{{{len(cols)},{",".join(cols)}}}}}}},{{1,{handler(34, "ТоварыВыбор")}}}}},'
          f'{{8,0}},{{14,"Товары",0}},{{0}}}}')
    panel = f'{{{PANEL},{{1,{{0}}}},{{1,{tf}}}}}'
    window = f'{{0,{{{{1,1,{{"ru","Форма"}}}}}},{panel}}}'
    return f'{{2,{window},{{}},{{0}},{{0}}}}'


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "form").write_bytes(form_text().encode("utf-8-sig"))
        (Path(tmp) / "module").write_bytes(MODULE.encode("utf-8-sig"))
        OUT.parent.mkdir(parents=True, exist_ok=True)
        with open(OUT, "wb") as fh:
            Container().build(fh, tmp, nested=True)   # записи без сжатия - как в Form.bin выгрузки
    print(f"{OUT} ({OUT.stat().st_size} байт)")


if __name__ == "__main__":
    main()
