# -*- coding: utf-8 -*-
"""config_extras.ordinary_form_references: имя поля обычной формы со ссылочным типом.

    python -m unittest discover -s tests      (из INIT/parser)
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config_extras import ordinary_form_references  # noqa: E402

TABLE_FIELD = "ea83fe3a-ac3c-4cce-8045-3dddf35b28b1"
TS_COLUMN = "c2cf1953-2796-4fe2-b78c-ff84140b124e"
PANEL = "09ccdc77-ea1a-4a6d-ab1c-3435eada2433"
REF = "7c699d7e-7093-5ea0-9181-204655b3856d"
TYPES = {REF: "Справочник.Номенклатура"}
PATTERN = f'{{"Pattern",{{"#",{REF}}}}}'


def form(element: str) -> str:
    """Окно с заголовком «Форма» и одним элементом на корневой панели (spec 1c-form-ordinary-spec §4-§7)."""
    return f'{{2,{{0,{{{{1,1,{{"ru","Форма"}}}}}},{{{PANEL},{{1,{{0}}}},{{1,{element}}}}}}},{{}},{{0}},{{0}}}}'


class OrdinaryFormRefsTest(unittest.TestCase):
    def test_table_field_named_by_element_record(self):
        """Тип связанного значения ТабличногоПоля - имя из записи {14,"Имя"} элемента, а не заголовок окна."""
        column = f'{{{TS_COLUMN},{{1,{{8,{{17,{{1,1,{{"ru","Товар"}}}},1,0,"Товар",{{}},13,0,{PATTERN},0}}}}}}}}'
        tf = (f'{{{TABLE_FIELD},5,{{5,{PATTERN},{{{{10,0}},{{17,0,{{1,{column}}}}}}},{{"}}"}},{{0}}}},'
              f'{{8,0}},{{14,"Товары",0}},{{0}}}}')
        refs = ordinary_form_references(form(tf), TYPES)
        self.assertEqual([r["name"] for r in refs], ["Товары", "Товар"])
        self.assertTrue(all(r["type"] == "Справочник.Номенклатура" for r in refs))

    def test_attribute_name_before_pattern(self):
        """Не свойство элемента (реквизит формы) - по-прежнему последняя строка в кавычках перед Pattern."""
        text = f'{{2,{{"Контрагент",{PATTERN}}}}}'
        self.assertEqual(ordinary_form_references(text, TYPES), [{"name": "Контрагент",
                                                                  "type": "Справочник.Номенклатура"}])


if __name__ == "__main__":
    unittest.main()
