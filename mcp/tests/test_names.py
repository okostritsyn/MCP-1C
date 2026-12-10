# -*- coding: utf-8 -*-
"""Аудит API 09.12, п.1: нормалізація типу об'єкта й імені модуля (tools/names.py).

Хибний фільтр (`Справочники`, `Catalog`, `Отчёт`, `ManagerModule`) давав голе «не найден», і агент робив
упевнений хибний висновок «такого немає». Тепер синонім зводиться до імені з індексу, а невідоме значення
дає помилку з переліком допустимих.
Запуск: python -m unittest discover -s tests з теки mcp (без Qdrant і сервера)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import names  # noqa: E402


class NormalizeObjectTypeTest(unittest.TestCase):
    def test_canonical_kept(self):
        for t in ("Справочник", "Документ", "ОбщийМодуль", "Конфигурация", "HTTPСервис", "РегламентноеЗадание"):
            self.assertEqual(names.normalize_object_type(t), t)

    def test_plural_ru(self):
        self.assertEqual(names.normalize_object_type("Справочники"), "Справочник")
        self.assertEqual(names.normalize_object_type("РегистрыСведений"), "РегистрСведений")
        self.assertEqual(names.normalize_object_type("ОбщиеМодули"), "ОбщийМодуль")

    def test_english_singular_and_plural(self):
        self.assertEqual(names.normalize_object_type("Catalog"), "Справочник")
        self.assertEqual(names.normalize_object_type("Catalogs"), "Справочник")
        self.assertEqual(names.normalize_object_type("CommonModule"), "ОбщийМодуль")
        self.assertEqual(names.normalize_object_type("DataProcessor"), "Обработка")
        self.assertEqual(names.normalize_object_type("ScheduledJobs"), "РегламентноеЗадание")

    def test_yo_case_and_spaces(self):
        self.assertEqual(names.normalize_object_type("Отчёт"), "Отчет")
        self.assertEqual(names.normalize_object_type("Отчёты"), "Отчет")
        self.assertEqual(names.normalize_object_type(" справочник "), "Справочник")
        self.assertEqual(names.normalize_object_type("CATALOG"), "Справочник")

    def test_unknown_is_none(self):
        self.assertIsNone(names.normalize_object_type("Справка"))
        self.assertIsNone(names.normalize_object_type("Таблица"))

    def test_error_lists_types_and_suggestion(self):
        msg = names.object_type_error("Спраовчник")
        self.assertTrue(msg.startswith("❌"))
        self.assertIn("«Спраовчник»", msg)
        self.assertIn("Справочник", msg)
        self.assertIn("ОбщийМодуль", msg)
        self.assertIn("Возможно, «Справочник»", msg)


class NormalizeModuleNameTest(unittest.TestCase):
    def test_english_types(self):
        self.assertEqual(names.normalize_module_name("ManagerModule"), "МодульМенеджера")
        self.assertEqual(names.normalize_module_name("ObjectModule"), "МодульОбъекта")
        self.assertEqual(names.normalize_module_name("RecordSetModule"), "МодульНабораЗаписей")
        self.assertEqual(names.normalize_module_name("ValueManagerModule"), "МодульМенеджераЗначения")
        self.assertEqual(names.normalize_module_name("CommonModule"), "Модуль")
        self.assertEqual(names.normalize_module_name("SessionModule"), "МодульСеанса")

    def test_case_and_spaces(self):
        self.assertEqual(names.normalize_module_name(" модульменеджера "), "МодульМенеджера")
        self.assertEqual(names.normalize_module_name("managermodule"), "МодульМенеджера")

    def test_form_module_kept(self):
        self.assertEqual(names.normalize_module_name("МодульФормы_ФормаЭлемента"), "МодульФормы_ФормаЭлемента")

    def test_known_module_no_error(self):
        known = {"МодульОбъекта", "МодульМенеджера", "МодульФормы_ФормаЭлемента"}
        self.assertIsNone(names.module_name_error("МодульМенеджера", known))

    def test_unknown_module_error(self):
        known = {"МодульОбъекта", "МодульМенеджера", "МодульФормы_ФормаЭлемента", "МодульФормы_ФормаСписка"}
        msg = names.module_name_error("FormModule", known)
        self.assertTrue(msg.startswith("❌"))
        self.assertIn("«FormModule»", msg)
        self.assertIn("МодульМенеджера", msg)
        self.assertIn("МодульФормы_<ИмяФормы>", msg)

    def test_form_prefix_suggests_forms(self):
        known = {"МодульОбъекта", "МодульФормы_ФормаЭлемента", "МодульФормы_ФормаСписка"}
        msg = names.module_name_error("МодульФормы", known)
        self.assertIn("МодульФормы_ФормаЭлемента", msg)

    def test_empty_index_no_error(self):
        """Індекс недоступний (порожній перелік) - не блокуємо запит."""
        self.assertIsNone(names.module_name_error("Будь-що", set()))


if __name__ == "__main__":
    unittest.main()
