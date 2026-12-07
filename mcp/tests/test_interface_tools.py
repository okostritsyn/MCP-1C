# -*- coding: utf-8 -*-
"""Меню обычного интерфейса из Interface.bin (tools/interface_tools.py). Запуск: python -m unittest discover -s tests
из папки mcp (без Qdrant и сервера)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import interface_tools as it  # noqa: E402

TREE = "11111111-0000-0000-0000-000000000001"
SUB = "22222222-0000-0000-0000-000000000002"
E_SUB, E_CMD, E_FORM, E_PROC, E_SEP, E_GONE = (f"aaaaaaaa-0000-0000-0000-00000000000{i}" for i in range(1, 7))
OBJ = "bbbbbbbb-0000-0000-0000-000000000001"
FORM = "cccccccc-0000-0000-0000-000000000001"
MOD = "dddddddd-0000-0000-0000-000000000001"


def _props(name, title, num):
    t = f'{{1,1,{{"ru","{title}"}}}}' if title else "{1,0}"
    return f'{{8,"{name}",0,1,{t},0,{TREE},{num},11,1,0,1,0,1,0,0}}'


def _cmd(elem, desc, form='{"U"}', kind=it.KIND_COMMAND, cls="203562fd-7bf3-46fb-8604-c3cc5a1bd885"):
    return (f'{{6,{elem},1,{kind},{{6,{OBJ},{cls},1,0,1,{form},{{1,0,{SUB},2,1}},1,'
            f'{{1,"{desc}",{{1,1,{{"ru","Синоним"}}}},{{1,0}},{{1,0}},{{0}},{{0,0,0}}}}}},0}}')


SAMPLE = "﻿" + (
    f"{{3,{{5,{TREE},20,0,6,"
    f'{{6,{E_SUB},1,{it.KIND_SUBMENU},{{4,{SUB},2,{{1,0,x,1,0}},0,1}},0}},'
    + _cmd(E_CMD, "Обработка.ОбработкаВозврата: Открыть обработку") + ","
    + _cmd(E_FORM, "Документ.Волна: Открыть список документов",
           form=f'{{"#",157fa490-4ce9-11d4-9415-008048da11f9,{{1,{FORM}}}}}') + ","
    + f'{{6,{E_PROC},1,{it.KIND_PROCEDURE},{{1,"ФормаЗоны",{MOD}}},2,{{1,1,{{"ru","Зоны, ""склад"""}}}}}},'
    + f'{{6,{E_SEP},1,{it.KIND_NODE_REF},{{1,9d0a2e40-b978-11d4-84b6-008048da06df,0}},0}},'
    + _cmd(E_GONE, "", cls="c29f8840-2b63-11d6-a3c7-0050bae0a776") + ","
    + "2,"
    + f"{{5,{SUB},2,0,5,{E_CMD},{_props('', 'Возврат от клиента', 3)},{E_FORM},{_props('', '', 4)},"
      f"{E_SEP},{_props('', '', 5)},{E_PROC},{_props('', '', 6)},{E_GONE},{_props('', 'Старый', 7)},{{-1,0,{{0}}}}}},"
    + f"{{5,{TREE},1,0,1,{E_SUB},{_props('Подменю1', 'Обработки', 2)},{{-1,0,{{0}}}}}}}},"
    + f'1,9ca116f6-d116-470b-9612-4ecb6e69aa9c,{{3,{TREE},1,eeeeeeee-0000-0000-0000-000000000001,0,'
      f'{{1,1,{{"ru","Главное меню"}}}},0,1,0}}}}'
)


class ParseTest(unittest.TestCase):
    def test_brackets(self):
        tree = it.parse_brackets('{1,"a ""b""",{2,x},{#base64:AAA=}}')
        self.assertEqual(tree, ["1", 'a "b"', ["2", "x"], ["#base64:AAA="]])
        self.assertIsInstance(tree[1], it.Q)
        with self.assertRaises(ValueError):
            it.parse_brackets("{1,{2}")

    def test_menu(self):
        items = it.parse_interface(SAMPLE, forms={FORM: "ФормаСписка"}, modules={MOD: "ОбщийМодуль.Функции"})
        lines = [it.item_line(x) for x in items]
        self.assertEqual(lines[0], "Главное меню / Обработки / Возврат от клиента → "
                                   "Обработка.ОбработкаВозврата: Открыть обработку")
        # пустой заголовок пункта -> синоним команды; конкретная форма -> её имя
        self.assertEqual(lines[1], "Главное меню / Обработки / Синоним → Документ.Волна: Открыть список документов "
                                   "(форма ФормаСписка)")
        # разделитель пропущен; заголовок процедуры - из переопределения элемента (маска 2)
        self.assertEqual(lines[2], 'Главное меню / Обработки / Зоны, "склад" → процедура ФормаЗоны '
                                   '(ОбщийМодуль.Функции)')
        self.assertIn("Отчет, которого нет в выгрузке", lines[3])
        self.assertEqual(len(items), 4)

    def test_references(self):
        menus = {"Обработки": it.parse_interface(SAMPLE, modules={MOD: "ОбщийМодуль.Функции"})}
        self.assertEqual(len(it.menu_references(menus, "Обработка", "ОбработкаВозврата")), 1)
        self.assertEqual(len(it.menu_references(menus, "ОбщийМодуль", "Функции")), 1)
        self.assertEqual(it.menu_section(menus, "Обработка", "Нет"), [])
        section = "\n".join(it.menu_section(menus, "Обработка", "ОбработкаВозврата"))
        self.assertIn("**Интерфейс.Обработки**: Главное меню / Обработки / Возврат от клиента", section)


class DumpTest(unittest.TestCase):
    def test_dump_names(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            Path(d, "ConfigDumpInfo.xml").write_text(
                f'<a><Metadata name="DataProcessor.X.Form.Ф" id="{FORM}"/>'
                f'<Metadata name="CommonModule.Функции" id="{MOD}"/></a>', encoding="utf-8")
            forms, modules = it.dump_names(Path(d))
        self.assertEqual(forms, {FORM: "Ф"})
        self.assertEqual(modules, {MOD: "ОбщийМодуль.Функции"})


if __name__ == "__main__":
    unittest.main()
