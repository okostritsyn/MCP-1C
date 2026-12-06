# -*- coding: utf-8 -*-
"""Вбудована довідка конфігурації (tools/help_tools.py) - чисті функції без Qdrant: вибір мови сторінок
(_pick_lang), розбивка тексту сторінки на розділи (_sections), підпис сторінки (page_label).

Запуск (з теки mcp, у контейнері, де є залежності): python -m unittest tests.test_help_tools -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Залежності сервера (qdrant_client, dotenv) є в образі mcp-server; локально без них - пропуск модуля
try:
    import dotenv, qdrant_client  # noqa: F401
except ImportError as e:
    raise unittest.SkipTest(f"немає залежності сервера {e.name} - запуск у контейнері (mcp/README.md)")

# test_sql_tools підставляє заглушку config (unittest discover імпортує його раніше) - потрібен справжній
if not all(hasattr(sys.modules.get("config"), n) for n in ("COLLECTION_HELP", "HELP_INDEX", "QDRANT_HOST")):
    sys.modules.pop("config", None)

from tools import help_tools as ht  # noqa: E402

RU = {"page_key": "Документ.Волна/ru", "lang": "ru"}
UK = {"page_key": "Документ.Волна/uk", "lang": "uk"}
EN = {"page_key": "Документ.Волна/en", "lang": "en"}


class PickLangTest(unittest.TestCase):
    def test_explicit_lang(self):
        self.assertEqual(ht._pick_lang([RU, UK, EN], "uk", "ru"), [UK])
        # явна мова без сторінок - порожньо, без підміни мовою за замовчуванням
        self.assertEqual(ht._pick_lang([RU, EN], "uk", "ru"), [])

    def test_default_lang(self):
        self.assertEqual(ht._pick_lang([UK, RU, EN], None, "ru"), [RU])
        self.assertEqual(ht._pick_lang([UK, RU, dict(RU, page_key="Подсистема.Склад/ru")], "", "ru"),
                         [RU, dict(RU, page_key="Подсистема.Склад/ru")])

    def test_default_missing_returns_all(self):
        self.assertEqual(ht._pick_lang([UK, EN], None, "ru"), [UK, EN])
        self.assertEqual(ht._pick_lang([UK, EN], None, ""), [UK, EN])
        self.assertEqual(ht._pick_lang([], None, "ru"), [])


class SectionsTest(unittest.TestCase):
    def test_sections(self):
        text = ("Документ предназначен для сборки волны.\n"
                "## Назначение\nОтбор товаров по ячейкам.\n"
                "### Порядок работы\n1. Создать волну.\n2. Провести.\n"
                "#### Ограничения\nНе более 100 заказов.\n"
                "## Пусто")
        self.assertEqual(ht._sections(text), [
            {"title": "", "text": "Документ предназначен для сборки волны."},
            {"title": "Назначение", "text": "## Назначение\nОтбор товаров по ячейкам."},
            {"title": "Порядок работы", "text": "### Порядок работы\n1. Создать волну.\n2. Провести."},
            {"title": "Ограничения", "text": "#### Ограничения\nНе более 100 заказов."},
            {"title": "Пусто", "text": "## Пусто"},
        ])

    def test_no_intro_and_non_headings(self):
        text = "\n\n## Назначение  \n# Не раздел\n##### Пятый уровень\n##Без пробела"
        self.assertEqual(ht._sections(text), [
            {"title": "Назначение", "text": "## Назначение  \n# Не раздел\n##### Пятый уровень\n##Без пробела"}])

    def test_empty(self):
        self.assertEqual(ht._sections(""), [])


class PageLabelTest(unittest.TestCase):
    def test_object(self):
        self.assertEqual(ht.page_label({"scope": "object", "object_type": "Документ", "object_name": "Волна"}),
                         "Документ.Волна")

    def test_form_wins_over_part(self):
        page = {"scope": "object", "object_type": "Документ", "object_name": "Волна", "form": "ФормаДокумента",
                "part": "Описание"}
        self.assertEqual(ht.page_label(page), "Документ.Волна, форма ФормаДокумента")

    def test_part(self):
        page = {"scope": "object", "object_type": "Справочник", "object_name": "Номенклатура", "part": "Описание"}
        self.assertEqual(ht.page_label(page), "Справочник.Номенклатура (Описание)")

    def test_subsystem(self):
        self.assertEqual(ht.page_label({"scope": "subsystem", "subsystem": "Склад.Отгрузка", "object_name": "Отгрузка"}),
                         "Подсистема.Склад.Отгрузка")
        self.assertEqual(ht.page_label({"scope": "subsystem", "object_name": "Склад"}), "Подсистема.Склад")

    def test_configuration(self):
        self.assertEqual(ht.page_label({"scope": "configuration", "object_name": "WMS", "object_type": "Конфигурация"}),
                         "Конфигурация WMS")


if __name__ == "__main__":
    unittest.main()
