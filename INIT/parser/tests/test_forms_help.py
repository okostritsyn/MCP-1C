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


TABLE_FIELD = "ea83fe3a-ac3c-4cce-8045-3dddf35b28b1"
TS_COLUMN = "c2cf1953-2796-4fe2-b78c-ff84140b124e"
INPUT_FIELD = "381ed624-9217-4e63-85db-c4c3cb87daae"
NO_EDIT = "00000000-0000-0000-0000-000000000000"
CATALOG_GUID = "2f1d19c9-5b03-4842-837b-9a9a6ececaa6"


def column(title: str, name: str, pattern: str, edit: str, version: int = 17) -> str:
    """Колонка ТабличногоПоля (spec §7.1) в виде, как в Form.bin WMS."""
    fmt = '{4,0,{0},"",-1,-1,1,0,""}'
    return (f'{{{TS_COLUMN},{{1,{{8,{{{version},{{1,1,{{"ru","{title}"}}}},{{1,0}},{{1,0}},6e1,1,0,-1,-1,12590592,'
            f'{fmt},{fmt},{fmt},16,16,d2314b5d-8da4-4e0f-822b-45e7500eae09,{{3,4,{{0}}}},{{7,3,0,1,100}},'
            f'1,0,0,4,0,"{name}",{{}},13,0,{{1,0}},{pattern},0,1,{edit},{{#base64:AAA=}},0,0,0}},'
            f'{{0,c748d982-2298-412a-8aee-53e8ba8a8308}},{{-1}},{{-1}}}},0,0}}}}')


def table_form_text() -> str:
    """Форма с ТабличнымПолем «Товары»: колонки НомерСтроки (без типа и элемента редактирования),
    Товар (Справочник, ПолеВвода), Количество (Число, версия блока свойств 19 - встречается в WMS)."""
    cols = [column("N", "НомерСтроки", '{"Pattern"}', NO_EDIT),
            column("Товар", "Товар", f'{{"Pattern",{{"#",{CATALOG_GUID}}}}}', INPUT_FIELD),
            column("Кол-во", "Количество", '{"Pattern",{"N",7,0,0}}', INPUT_FIELD, version=19)]
    tf = (f'{{{TABLE_FIELD},5,{{5,{{"Pattern",{{"#",{CATALOG_GUID}}}}},{{{{10,0}},{{17,0,'
          f'{{{len(cols)},{",".join(cols)}}}}}}},{{1,{handler(34, "ТоварыВыбор")}}}}},'
          f'{{8,0}},{{14,"Товары",0}},{{0}}}}')
    panel = f'{{{PANEL},{{1,{{0}}}},{{1,{tf}}}}}'
    window = f'{{0,{{{{1,1,{{"ru","Форма"}}}}}},{panel}}}'
    return f'{{2,{window},{{}},{{0}},{{0}}}}'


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


class TableFieldColumnsTest(unittest.TestCase):
    """Колонки ТабличногоПоля (spec §7.1): имя, заголовок, тип, элемент редактирования."""

    @classmethod
    def setUpClass(cls):
        st = parse_ordinary_form(table_form_text(), {CATALOG_GUID: "Справочник.Товары"})
        cls.tf = next(e for e in st["elements"] if e["name"] == "Товары")
        cls.unknown = st["unknown"]

    def test_columns(self):
        self.assertEqual(self.tf["type"], "ТабличноеПоле")
        self.assertEqual(self.tf["columns"], [
            {"name": "НомерСтроки", "title": "N"},
            {"name": "Товар", "title": "Товар", "type": "Справочник.Товары", "edit": "ПолеВвода"},
            {"name": "Количество", "title": "Кол-во", "type": "Число(7,0)", "edit": "ПолеВвода"},
        ])
        self.assertEqual(self.unknown, [])

    def test_events_kept(self):
        self.assertEqual(self.tf["events"], [{"event": "Выбор", "handler": "ТоварыВыбор"}])

    def test_empty_title_not_written(self):
        """Колонка без заголовка ({1,0}) - без ключа title."""
        text = table_form_text().replace('{"ru","Товар"}', '{1,0}').replace('{1,1,{1,0}}', '{1,0}')
        st = parse_ordinary_form(text, {CATALOG_GUID: "Справочник.Товары"})
        tf = next(e for e in st["elements"] if e["name"] == "Товары")
        self.assertNotIn("title", tf["columns"][1])


# раніше (виправлено): parents[3] падав у контейнері (/app/tests - лише 2 рівні вище), модуль не імпортувався
_PARENTS = Path(__file__).resolve().parents
WMS = (_PARENTS[3] / "projects" / "WMS") if len(_PARENTS) > 3 else Path("/nonexistent")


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
