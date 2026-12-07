# -*- coding: utf-8 -*-
"""Обычные формы и справка (Ж2, Ж3 PLAN-fixes):

* обработчики 7-членных элементов (Диаграмма, ПолеГрафическойСхемы: свойства на [3], а не на [2]);
* обработчики и страницы корневой панели окна - псевдоэлемент «(панель формы)»;
* событие формы 70011 - ОбработкаПроверкиЗаполнения;
* справка: жирный конец одного абзаца и жирное начало следующего не склеиваются.

    python -m unittest discover -s tests      (из INIT/parser)

Если рядом есть выгрузка WMS (projects/WMS), проверяются и формы, на которых ошибки нашлись.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from form_bin_parser import ROOT_PANEL_NAME, parse_ordinary_form  # noqa: E402
from form_codes import HANDLER_GUID as H  # noqa: E402
from help_parser import html_to_markdown  # noqa: E402

PANEL = "09ccdc77-ea1a-4a6d-ab1c-3435eada2433"
DIAGRAM = "a8b97779-1a4b-4059-b09c-807f86d2a461"
SCHEMA = "ad37194e-555e-4305-b718-5dca84baf145"
BUTTON = "6ff79819-710e-4145-97cd-1618da79e3e2"


def handler(code: int, proc: str) -> str:
    return f'{{{code},{H},{{3,"{proc}"}}}}'


def form_text() -> str:
    """Поток form: корневая панель со страницей и ПриСменеСтраницы, Диаграмма и ПолеГрафическойСхемы
    (7 членов, блок данных на [2]), обычная Кнопка (6 членов), событие формы 70011."""
    diagram = (f'{{{DIAGRAM},47,{{11}},{{47,{{1,1,{{"ru","Серия 1"}}}},{handler(1, "ДиаграммаОбработкаРасшифровки")}}},'
               f'{{8,0}},{{14,"Диаграмма",0}},{{0}}}}')
    schema = (f'{{{SCHEMA},3,{{16,1,{{7,3,0,1,100}}}},{{2,2,{{1,{handler(0, "КартаВыбор")}}}}},'
              f'{{8,0}},{{14,"Карта",0}},{{0}}}}')
    button = (f'{{{BUTTON},1,{{1,{{1,1,{{"ru","Сформировать"}}}},{handler(0, "КнопкаНажатие")}}},'
              f'{{8,0}},{{14,"Кнопка1",0}},{{0}}}}')
    pages = ('{4,{1,1,{"ru","Основная"}},{0},-1,1,1,"Страница1"},'
             '{4,{1,1,{"ru","Дополнительно"}},{0},-1,1,1,"Страница2"}')
    panel = f'{{{PANEL},{{1,{pages},{handler(0, "ПриСменеСтраницы")}}},{{3,{diagram},{schema},{button}}}}}'
    window = f'{{0,{{{{1,1,{{"ru","Форма"}}}}}},{panel}}}'
    events = f'{{1,{handler(70001, "ПриОткрытии")},{handler(70011, "ОбработкаПроверкиЗаполнения")}}}'
    return f'{{2,{window},{{}},{{0}},{events}}}'


class OrdinaryFormTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = parse_ordinary_form(form_text())
        cls.elements = {e["name"]: e for e in cls.st["elements"]}

    def test_seven_member_elements(self):
        self.assertEqual(self.elements["Диаграмма"]["type"], "Диаграмма")
        self.assertEqual(self.elements["Диаграмма"].get("events"),
                         [{"event": "ОбработкаРасшифровки", "handler": "ДиаграммаОбработкаРасшифровки"}])
        self.assertNotIn("title", self.elements["Диаграмма"])  # строка свойств Диаграммы - имя серии
        self.assertEqual(self.elements["Карта"]["type"], "ПолеГрафическойСхемы")
        self.assertEqual(self.elements["Карта"].get("events"), [{"event": "Выбор", "handler": "КартаВыбор"}])

    def test_six_member_element_unchanged(self):
        el = self.elements["Кнопка1"]
        self.assertEqual(el["events"], [{"event": "Нажатие", "handler": "КнопкаНажатие"}])
        self.assertEqual(el.get("title"), "Сформировать")

    def test_root_panel(self):
        panel = self.elements[ROOT_PANEL_NAME]
        self.assertEqual(panel["type"], "Панель")
        self.assertEqual(panel["events"], [{"event": "ПриСменеСтраницы", "handler": "ПриСменеСтраницы"}])
        self.assertEqual(panel["pages"], [{"name": "Страница1", "title": "Основная"},
                                          {"name": "Страница2", "title": "Дополнительно"}])

    def test_root_panel_single_page_hidden(self):
        """Одна страница без обработчиков - у каждой формы: псевдоэлемента нет."""
        text = form_text().replace(',{4,{1,1,{"ru","Дополнительно"}},{0},-1,1,1,"Страница2"}', "")
        text = text.replace(handler(0, "ПриСменеСтраницы"), "{0}")
        names = [e["name"] for e in parse_ordinary_form(text)["elements"]]
        self.assertNotIn(ROOT_PANEL_NAME, names)
        self.assertIn("Диаграмма", names)

    def test_form_event_70011(self):
        self.assertIn({"event": "ОбработкаПроверкиЗаполнения", "handler": "ОбработкаПроверкиЗаполнения"},
                      self.st["events"])
        self.assertEqual(self.st["unknown"], [])


WMS = Path(__file__).resolve().parents[3] / "projects" / "WMS"


@unittest.skipUnless(WMS.is_dir(), "нет выгрузки WMS")
class WmsFormsTest(unittest.TestCase):
    def structure(self, rel: str):
        from form_bin_reader import read_form_description
        return parse_ordinary_form(read_form_description(next((WMS / rel).rglob("Form.bin"))))

    def handlers(self, st):
        return {(el["name"], e["handler"]) for el in st["elements"] for e in el.get("events", [])}

    def test_graphical_schema(self):
        st = self.structure("Catalogs/Адреса/Forms/ФормаУправленияСтеллажамиНеупр")
        self.assertIn(("КартаСтеллажей", "КартаСтеллажейВыбор"), self.handlers(st))

    def test_root_panel_page_change(self):
        st = self.structure("DataProcessors/ПосылкиСортировщика/Forms/Форма")
        self.assertIn((ROOT_PANEL_NAME, "ПриСменеСтраницы"), self.handlers(st))

    def test_70011(self):
        st = self.structure("InformationRegisters/ДопРеквизиты/Forms/ФормаСписка")
        self.assertIn("ОбработкаПроверкиЗаполнения", [e["event"] for e in st["events"]])


class HelpBoldTest(unittest.TestCase):
    def md(self, html: str) -> str:
        return html_to_markdown(html, lambda href: None)[0]

    def test_bold_paragraphs_not_glued(self):
        md = self.md("<p><b>1. Грузоотправитель</b></p><p><b>1.1 Грузоотправитель:</b> текст</p>")
        self.assertNotIn("Грузоотправитель1.1", md)
        self.assertIn("**1. Грузоотправитель**", md)
        self.assertIn("**1.1 Грузоотправитель:**", md)

    def test_bold_end_and_start(self):
        md = self.md("<p>Текст <b>жирный</b></p><p><b>Примечание</b>: x</p>")
        self.assertNotIn("жирныйПримечание", md)

    def test_adjacent_bold_in_line_merged(self):
        self.assertEqual(self.md("<p><b>Один</b><b>Два</b></p>"), "**ОдинДва**")
        self.assertEqual(self.md("<p><b>Один</b> <b>Два</b></p>"), "**Один Два**")


if __name__ == "__main__":
    unittest.main()
