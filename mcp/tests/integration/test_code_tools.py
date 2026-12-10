# -*- coding: utf-8 -*-
"""Етап 3: інтеграційні тести інструментів коду на фікстурі TestConf.

search_1c_code, search_1c_procedures, search_procedures_direct, find_procedure_code, get_module_outline,
get_module_full_code, search_code_text, analyze_procedure_calls, find_similar_procedures.

Очікування взято з файлів фікстури (tests/fixtures/conf/TestConf/**/*.bsl): імена процедур, номери рядків
(як у файлі; діапазон процедури в індексі починається з коментаря-шапки над нею), ознака Экспорт, ланцюжок
ЗаказКлиента.ОбработкаПроведения → ОбщегоНазначения.ЗарегистрироватьИзменениеОстатков →
РаботаСSQL.ОбновитьОстаткиВSQL → ВыполнитьПроцедуруSQL → ПолучитьСоединение, дві майже однакові функції
РассчитатьСуммуТоваров / РассчитатьСуммуТоваровСоСкидкой, копія Справочник.Номенклатура_old.
Пакет A: довга функція ОбщегоНазначения.ТаблицаВТекстCSV (хвіст - вікнами в 1c_code_chunks), «Перем» і код поза
процедурами в Справочник.Склады.МодульОбъекта, обробник ПриОткрытии у двох формах Номенклатуры
(ФормаЭлемента і ФормаСписка).

Ранжування семантичного пошуку на крихітному корпусі шумне (неспоріднені процедури мають ~0.77) - його не
перевіряємо: лише блоки збігу за назвою / лексичні, фільтри, наявність, ліміти й маркери обрізання.

Запуск лише цього файлу (з D:\\1C\\Projects\\MCP-1C):
    MSYS_NO_PATHCONV=1 docker compose run --rm --no-deps -T -v "$(pwd -W)/mcp:/app" mcp-server \\
        python -m unittest discover -s tests/integration -p "test_code_tools.py" -v
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integration_base import FIXTURE_CONF, call  # noqa: E402

BAD_MARKERS = ("[isError]", "Traceback (most recent call last)", "❌ Ошибка поиска", "Ошибка поиска:",
               "❌ Ошибка анализа", "Ошибка поиска процедуры", "Ошибка получения оглавления")

# Файли модулів фікстури
F_COMMON = "CommonModules/ОбщегоНазначения/Ext/Module.bsl"
F_SQL = "CommonModules/РаботаСSQL/Ext/Module.bsl"
F_ORDER = "Documents/ЗаказКлиента/Ext/ObjectModule.bsl"
F_ITEM_MANAGER = "Catalogs/Номенклатура/Ext/ManagerModule.bsl"
F_ITEM_OBJECT = "Catalogs/Номенклатура/Ext/ObjectModule.bsl"
F_ITEM_FORM = "Catalogs/Номенклатура/Forms/ФормаЭлемента/Ext/Form/Module.bsl"


def file_lines(rel: str) -> list:
    """Рядки файлу модуля фікстури (без BOM), нумерація з 1 - lines[n - 1]."""
    return (FIXTURE_CONF / rel).read_text(encoding="utf-8-sig").split("\n")


def file_range(rel: str, lo: int, hi: int) -> str:
    """Рядки lo..hi файлу як один текст."""
    return "\n".join(file_lines(rel)[lo - 1:hi])


def code_block(text: str) -> str:
    """Вміст першого блоку ```bsl ... ``` відповіді."""
    m = re.search(r"```bsl\n(.*?)\n```", text, re.S)
    assert m, f"у відповіді немає блоку коду:\n{text[:800]}"
    return m.group(1)


def blocks(text: str, sep: str) -> list:
    """Відповідь, розбита на блоки результатів за роздільником (перший шматок - заголовок - відкинуто)."""
    return text.split(sep)[1:]


def field_values(text: str, label: str) -> list:
    """Значення рядків виду «<label> <значення>» (напр. «Объект:»)."""
    return re.findall(rf"^{re.escape(label)}\s*(.+?)\s*$", text, re.M)


class _Base(unittest.TestCase):
    maxDiff = None

    def run_tool(self, tool: str, **args) -> str:
        """Виклик інструмента; відповідь не порожня, без помилки інструмента і traceback."""
        text = call(tool, **args)
        self.assertTrue(text.strip(), f"{tool}: порожня відповідь")
        for marker in BAD_MARKERS:
            self.assertNotIn(marker, text, f"{tool}({args}): {text[:800]}")
        return text


# ============================================================================ search_1c_code
class SearchCodeTest(_Base):
    """search_1c_code: процедури цілком, фільтри object_type/object_name/module_type, limit."""

    def test_object_filter_whole_procedures(self):
        """Фільтр за об'єктом: усі результати - Документ.ЗаказКлиента; процедура цілком із рядками як у файлі;
        кожна процедура - один раз."""
        text = self.run_tool("search_1c_code", query="движения по остаткам товаров",
                             object_type="Документ", object_name="ЗаказКлиента")
        objects = field_values(text, "Объект:")
        self.assertTrue(objects)
        self.assertEqual(set(objects), {"Документ.ЗаказКлиента"})
        res = blocks(text, "=" * 60)
        posting = [b for b in res if "  - ОбработкаПроведения" in b]
        self.assertEqual(len(posting), 1, text)
        b = posting[0]
        self.assertIn("Фрагмент: процедура целиком", b)
        self.assertIn("Строки: 18-29 (объявление - 19)", b)   # шапка (18) + процедура 19-29
        self.assertIn("Процедуры (1):", b)
        self.assertIn(file_range(F_ORDER, 18, 29), code_block(b))
        # одна процедура - один результат
        names = re.findall(r"^  - (\S+)", text, re.M)
        self.assertEqual(len(names), len(set(names)), names)

    def test_module_type_filter_and_export_flag(self):
        """module_type=МодульМенеджера: лише функції модуля менеджера Номенклатуры, з позначкою [ЭКСПОРТ]."""
        text = self.run_tool("search_1c_code", query="цена номенклатуры", object_name="Номенклатура",
                             module_type="МодульМенеджера", limit=10)
        self.assertEqual(set(field_values(text, "Модуль:")), {"МодульМенеджера"})
        self.assertEqual(set(field_values(text, "Объект:")), {"Справочник.Номенклатура"})
        self.assertEqual(set(re.findall(r"^  - (\S+)", text, re.M)), {"ПолучитьЦену", "НайтиПоАртикулу"})
        self.assertIn("Функции (1):\n  - ПолучитьЦену [ЭКСПОРТ]", text)
        self.assertIn("Строки: 5-27 (объявление - 13)", text)

    def test_limit(self):
        """limit=2 - рівно два результати."""
        text = self.run_tool("search_1c_code", query="остатки товаров", limit=2)
        self.assertIn("Найдено фрагментов кода: 2", text)
        self.assertIn("Результат 2 ", text)
        self.assertNotIn("Результат 3 ", text)

    def test_not_found(self):
        """Неіснуючий об'єкт у фільтрі - зрозуміле «ничего не найдено»."""
        text = self.run_tool("search_1c_code", query="соединение", object_name="НетТакогоОбъекта")
        self.assertIn("По запросу 'соединение' в коде ничего не найдено", text)


# ============================================================================ search_1c_procedures
class SearchProceduresTest(_Base):
    """search_1c_procedures: блок точного імені, блок «Совпадение по названию», фільтри, limit."""

    def test_exact_name_block(self):
        """Запит-ідентифікатор - блок «🎯 Точное совпадение имени» з місцем процедури."""
        text = self.run_tool("search_1c_procedures", query="ПолучитьЦену")
        self.assertIn("🎯 Точное совпадение имени (1):\n"
                      "  - Справочник.Номенклатура → МодульМенеджера → ПолучитьЦену", text)
        self.assertNotIn("🔤 Совпадение по названию", text)

    def test_lexical_name_block(self):
        """Слова запиту в назві: обидві функції розрахунку суми."""
        text = self.run_tool("search_1c_procedures", query="рассчитать сумму товаров")
        head = text.split("Найдено модулей")[0]
        self.assertIn("🔤 Совпадение по названию (2):", head)
        self.assertIn("ОбщийМодуль.ОбщегоНазначения → Модуль → РассчитатьСуммуТоваров  (", head)
        self.assertIn("ОбщийМодуль.ОбщегоНазначения → Модуль → РассчитатьСуммуТоваровСоСкидкой  (", head)

    def test_filters_and_limit(self):
        """object_type/object_name/module_type + limit=1: один модуль, сигнатури й [ЭКСПОРТ], підказка коду."""
        text = self.run_tool("search_1c_procedures", query="рассчитать сумму", object_type="ОбщийМодуль",
                             object_name="ОбщегоНазначения", module_type="Модуль", limit=1)
        self.assertIn("🔤 Совпадение по названию (2):", text)
        self.assertIn("Найдено модулей с подходящими процедурами: 1", text)
        self.assertNotIn("Результат 2 ", text)
        self.assertEqual(set(field_values(text, "Объект:")), {"ОбщийМодуль.ОбщегоНазначения"})
        self.assertIn("Строк кода:", text)
        self.assertIn("  - РассчитатьСуммуТоваров(Товары) [ЭКСПОРТ]", text)
        self.assertIn("  - РассчитатьСуммуТоваровСоСкидкой(Товары, ПроцентСкидки) [ЭКСПОРТ]", text)
        self.assertIn("Процедуры (3):", text)
        self.assertIn("Функции (5):", text)
        self.assertIn("find_procedure_code('ОбщийМодуль', 'ОбщегоНазначения', 'имя_процедуры')", text)

    def test_module_type_filter(self):
        """module_type=МодульОбъекта: лише модулі об'єктів; ПолучитьЦену (модуль менеджера) - не точний збіг."""
        text = self.run_tool("search_1c_procedures", query="ПолучитьЦену", module_type="МодульОбъекта")
        self.assertEqual(set(field_values(text, "Модуль:")), {"МодульОбъекта"})
        self.assertNotIn("🎯 Точное совпадение имени", text)

    def test_not_found(self):
        """Неіснуючий об'єкт - «процедуры не найдены»."""
        text = self.run_tool("search_1c_procedures", query="цена", object_name="НетТакогоОбъекта")
        self.assertIn("По запросу 'цена' процедуры не найдены", text)


# ============================================================================ search_procedures_direct
class SearchProceduresDirectTest(_Base):
    """search_procedures_direct: точне/часткове ім'я, лексичний збіг, is_export_only, фільтри, limit."""

    @staticmethod
    def results(text: str) -> list:
        return blocks(text, "=" * 70 + "\nРезультат ")

    def test_exact_name_first(self):
        """Точне ім'я - перший результат з метаданими та кодом як у файлі."""
        text = self.run_tool("search_procedures_direct", query="ПолучитьЦену")
        self.assertIn("(по имени: 1)", text)
        first = self.results(text)[0]
        self.assertTrue(first.startswith("1 (точное совпадение имени)"), first[:100])
        self.assertIn("📦 Объект: Справочник.Номенклатура", first)
        self.assertIn("📄 Модуль: МодульМенеджера", first)
        self.assertIn("🔧 Функция: ПолучитьЦену", first)
        self.assertIn("📝 Сигнатура: ПолучитьЦену(Номенклатура, Знач Дата", first)
        self.assertIn("🌐 Экспортная: ДА", first)
        self.assertIn("📋 Параметры (2):", first)
        self.assertIn("🔗 Вызывает (1): ОбщегоНазначения.ДатаСеанса", first)
        self.assertIn("💬 Комментарии:", first)
        self.assertIn("📍 Строки: 5-27 (объявление - 13)", first)
        self.assertEqual(code_block(first), file_range(F_ITEM_MANAGER, 5, 27))

    def test_partial_name(self):
        """Частина імені (≥4 символи) - «имя содержит запрос»; неекспортна - без «Экспортная»."""
        text = self.run_tool("search_procedures_direct", query="ЦенуНаСервере")
        first = self.results(text)[0]
        self.assertTrue(first.startswith("1 (имя содержит запрос)"), first[:100])
        self.assertIn("🔧 Процедура: ЗаполнитьЦенуНаСервере", first)
        self.assertIn("📄 Модуль: МодульФормы_ФормаЭлемента", first)
        self.assertIn("📍 Строки: 36-39", first)
        self.assertNotIn("Экспортная", first)
        self.assertEqual(code_block(first), file_range(F_ITEM_FORM, 36, 39))

    def test_export_only(self):
        """is_export_only=True: неекспортна ЗаполнитьЦенуНаСервере не потрапляє; усі результати експортні."""
        text = self.run_tool("search_procedures_direct", query="ЗаполнитьЦенуНаСервере", is_export_only=True,
                             limit=3)
        self.assertNotIn("🔧 Процедура: ЗаполнитьЦенуНаСервере", text)
        self.assertIn("🔍 Найдено процедур: 3", text)
        self.assertEqual(text.count("🔧 "), 3)
        self.assertEqual(text.count("🌐 Экспортная: ДА"), 3)

    def test_export_only_exact_name(self):
        """is_export_only=True не відкидає експортну процедуру з точним іменем."""
        text = self.run_tool("search_procedures_direct", query="ДатаСеанса", is_export_only=True)
        first = self.results(text)[0]
        self.assertTrue(first.startswith("1 (точное совпадение имени)"), first[:100])
        self.assertIn("🔧 Функция: ДатаСеанса", first)
        self.assertIn("📍 Строки: 3-9", first)

    def test_lexical_with_object_filter(self):
        """Слова в назві + фільтр об'єкта + limit=2: обидві функції розрахунку суми, позначені збігом назви."""
        text = self.run_tool("search_procedures_direct", query="рассчитать сумму товаров",
                             object_type="ОбщийМодуль", object_name="ОбщегоНазначения", limit=2)
        self.assertIn("🔍 Найдено процедур: 2", text)
        res = self.results(text)
        self.assertEqual(len(res), 2)
        self.assertEqual({re.search(r"🔧 Функция: (\S+)", r).group(1) for r in res},
                         {"РассчитатьСуммуТоваров", "РассчитатьСуммуТоваровСоСкидкой"})
        for r in res:
            self.assertIn("совпадение по названию: ", r.split("\n", 1)[0])
            self.assertIn("📦 Объект: ОбщийМодуль.ОбщегоНазначения", r)
        self.assertIn("📍 Строки: 52-67", text)

    def test_limit_one(self):
        """limit=1 - один результат."""
        text = self.run_tool("search_procedures_direct", query="СуммуТоваров", limit=1)
        self.assertIn("🔍 Найдено процедур: 1", text)
        self.assertEqual(len(self.results(text)), 1)

    def test_not_found(self):
        """Неіснуючий об'єкт - «не найдены»."""
        text = self.run_tool("search_procedures_direct", query="остаток", object_name="НетТакогоОбъекта")
        self.assertIn("Процедуры по запросу 'остаток' не найдены", text)


# ============================================================================ find_procedure_code
class FindProcedureCodeTest(_Base):
    """find_procedure_code: з об'єктом і без, module_name, часткове ім'я, копії, помилки."""

    def test_exact_with_object(self):
        """Точне ім'я в об'єкті: файл і рядки, тип, сигнатура, Экспорт, код - рядки 36-50 файлу."""
        text = self.run_tool("find_procedure_code", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                             procedure_name="РассчитатьСуммуТоваров")
        self.assertIn("Найдено: 1 совпадений для 'РассчитатьСуммуТоваров'", text)
        self.assertIn(f"Файл: {F_COMMON}, строки 36-50", text)
        self.assertIn("Тип: Функция", text)
        self.assertIn("Сигнатура: РассчитатьСуммуТоваров(Товары)", text)
        self.assertIn("Экспортная: ДА", text)
        self.assertIn("Код (строки 36-50, объявление - строка 43):", text)
        self.assertEqual(code_block(text), file_range(F_COMMON, 36, 50))
        self.assertNotIn("РассчитатьСуммуТоваровСоСкидкой", text)

    def test_case_insensitive_object_name_only(self):
        """Ім'я без урахування регістру, лише object_name (без типу) - знаходить у модулі менеджера."""
        text = self.run_tool("find_procedure_code", object_name="Номенклатура", procedure_name="получитьцену")
        self.assertIn("Модуль: МодульМенеджера", text)
        self.assertIn(f"Файл: {F_ITEM_MANAGER}, строки 5-27", text)
        self.assertEqual(code_block(text), file_range(F_ITEM_MANAGER, 5, 27))

    def test_module_name(self):
        """module_name: правильний модуль - код; інший модуль - «не найдена» зі списком процедур цього модуля;
        неіснуючий модуль - список доступних модулів."""
        ok = self.run_tool("find_procedure_code", object_type="Справочник", object_name="Номенклатура",
                           procedure_name="ПолучитьЦену", module_name="МодульМенеджера")
        self.assertIn("Модуль: МодульМенеджера", ok)
        self.assertIn("Код (строки 5-27, объявление - строка 13):", ok)

        other = self.run_tool("find_procedure_code", object_type="Справочник", object_name="Номенклатура",
                              procedure_name="ПолучитьЦену", module_name="МодульОбъекта")
        self.assertIn("Процедура/функция 'ПолучитьЦену' не найдена в Справочник.Номенклатура", other)
        self.assertIn("  - МодульОбъекта: ПроверитьУникальностьАртикула", other)
        self.assertNotIn("```bsl", other)

        bad = self.run_tool("find_procedure_code", object_type="Справочник", object_name="Номенклатура",
                            procedure_name="ПолучитьЦену", module_name="НетТакогоМодуля")
        self.assertIn("Модуль 'НетТакогоМодуля' не найден в Справочник.Номенклатура. Доступные модули:", bad)
        self.assertIn("МодульМенеджера", bad)

    def test_anywhere_lists_places_and_marks_copy(self):
        """Без об'єкта, ім'я в кількох місцях - список місць з готовими викликами; копія позначена."""
        text = self.run_tool("find_procedure_code", procedure_name="ПередЗаписью")
        self.assertIn("Процедура/функция 'ПередЗаписью' - мест: 3 (из них в копиях объектов: 1)", text)
        self.assertIn("- Справочник.Номенклатура / МодульОбъекта: ПередЗаписью\n", text)
        self.assertIn("- Документ.ЗаказКлиента / МодульОбъекта: ПередЗаписью\n", text)
        self.assertIn("- Справочник.Номенклатура_old / МодульОбъекта: ПередЗаписью  [копия Справочник.Номенклатура]",
                      text)
        self.assertIn('find_procedure_code(object_type="Документ", object_name="ЗаказКлиента", '
                      'procedure_name="ПередЗаписью", module_name="МодульОбъекта")', text)
        self.assertNotIn("```bsl", text)

    def test_type_only_original_with_copy_note(self):
        """Лише object_type: оригінал + копія - код оригіналу і примітка про копію."""
        text = self.run_tool("find_procedure_code", object_type="Справочник", procedure_name="ПередЗаписью")
        self.assertIn("ℹ️ Та же процедура в копиях объекта: Справочник.Номенклатура_old", text)
        self.assertIn("Объект: Справочник.Номенклатура\n", text)
        self.assertIn(f"Файл: {F_ITEM_OBJECT}, строки 5-11", text)
        self.assertEqual(code_block(text), file_range(F_ITEM_OBJECT, 5, 11))
        self.assertNotIn("Документ.ЗаказКлиента", text)

    def test_partial_name_anywhere(self):
        """Без об'єкта, точного імені немає - єдине ім'я з підрядком: попередження і код."""
        text = self.run_tool("find_procedure_code", procedure_name="СуммуТоваровСо")
        self.assertIn("⚠️ Точного совпадения для 'СуммуТоваровСо' нет - найдено имя РассчитатьСуммуТоваровСоСкидкой",
                      text)
        self.assertIn(f"Файл: {F_COMMON}, строки 52-67", text)
        self.assertEqual(code_block(text), file_range(F_COMMON, 52, 67))

    def test_partial_name_in_object(self):
        """В об'єкті, точного немає, два імені з підрядком - обидва з кодом і попередженням."""
        text = self.run_tool("find_procedure_code", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                             procedure_name="СуммуТоваров")
        self.assertIn("Найдено: 2 совпадений для 'СуммуТоваров'", text)
        self.assertIn("⚠️ Точного совпадения нет, показаны имена, содержащие 'СуммуТоваров'.", text)
        self.assertIn("Название: РассчитатьСуммуТоваров\n", text)
        self.assertIn("Название: РассчитатьСуммуТоваровСоСкидкой\n", text)
        self.assertEqual(text.count("```bsl"), 2)

    def test_many_partial_names_list_only(self):
        """Більше 3 імен з підрядком - лише список сигнатур без коду."""
        text = self.run_tool("find_procedure_code", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                             procedure_name="SQL")
        self.assertIn("Точного совпадения для 'SQL' нет. Имена, содержащие подстроку (5):", text)
        self.assertIn("  - Модуль: ВыполнитьПроцедуруSQL(", text)
        self.assertNotIn("СинхронизацияОстатков", text)
        self.assertNotIn("ПолучитьСоединение", text)
        self.assertNotIn("```bsl", text)

    def test_not_found_in_object_lists_available(self):
        """Немає в об'єкті - список доступних процедур модуля."""
        text = self.run_tool("find_procedure_code", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                             procedure_name="НетТакойПроцедуры")
        self.assertIn("Процедура/функция 'НетТакойПроцедуры' не найдена в ОбщийМодуль.РаботаСSQL", text)
        self.assertIn("Доступные процедуры и функции:", text)
        self.assertIn("  - Модуль: ПолучитьСоединение", text)

    def test_not_found_anywhere(self):
        """Немає ніде - підказка search_1c_procedures / search_code_text."""
        text = self.run_tool("find_procedure_code", procedure_name="НетТакойПроцедуры")
        self.assertIn("Процедура/функция 'НетТакойПроцедуры' не найдена в конфигурации.", text)
        self.assertIn('search_code_text("НетТакойПроцедуры")', text)

    def test_invalid_arguments(self):
        """Порожнє procedure_name і неіснуючий об'єкт - зрозумілі повідомлення."""
        self.assertIn("❌ Укажите procedure_name", self.run_tool("find_procedure_code", object_type="ОбщийМодуль",
                                                                 object_name="РаботаСSQL", procedure_name="  "))
        self.assertIn("Объект Справочник.НетТакогоОбъекта не найден или не имеет модулей",
                      self.run_tool("find_procedure_code", object_type="Справочник",
                                    object_name="НетТакогоОбъекта", procedure_name="ПередЗаписью"))


# ============================================================================ get_module_outline
class ModuleOutlineTest(_Base):
    """get_module_outline: оглавлення з рядками/типом/Экспорт/кількістю викликів, список модулів, помилки."""

    def outline_rows(self, text: str) -> list:
        """[(start, end, тип, сигнатура з Экспорт, викликів)]."""
        return [(int(a), int(b), k, s, int(n))
                for a, b, k, s, n in re.findall(r"^(\d+)-(\d+)(?: \(объявл\. \d+\))? \| ([ПФ]) \| (.+?) \| (\d+)$",
                                                text, re.M)]

    def test_outline_declaration_line(self):
        """Процедура з шапкою - рядок оголошення поруч із діапазоном (шапка 5-12, Функция на 13)."""
        text = self.run_tool("get_module_outline", object_type="Справочник", object_name="Номенклатура",
                             module_name="МодульМенеджера")
        self.assertIn("\n5-27 (объявл. 13) | Ф | ПолучитьЦену(", text)

    def test_single_module_without_module_name(self):
        """Єдиний модуль об'єкта (ОбщийМодуль) - оглавлення без module_name; рядки збігаються з файлом."""
        text = self.run_tool("get_module_outline", object_type="ОбщийМодуль", object_name="РаботаСSQL")
        self.assertIn("Объект: ОбщийМодуль.РаботаСSQL\nМодуль: Модуль\n", text)
        self.assertIn(f"Файл: {F_SQL}", text)
        self.assertIn("процедур: 4, функций: 4", text)
        rows = self.outline_rows(text)
        names = [re.match(r"\w+", s).group(0) for _, _, _, s, _ in rows]
        self.assertEqual(names, ["ВыполнитьПроцедуруSQL", "ОбновитьОстаткиВSQL", "ПересчитатьЦеныSQL",
                                 "ОстатокТовараSQL", "ПрочитатьОстаткиSQL", "СинхронизацияОстатков",
                                 "СинхронизироватьВид", "ПолучитьСоединение"])
        by_name = {re.match(r"\w+", s).group(0): (a, b, k, s, n) for a, b, k, s, n in rows}
        self.assertEqual(by_name["ОбновитьОстаткиВSQL"], (22, 28, "П", "ОбновитьОстаткиВSQL(ДокументСсылка) Экспорт", 1))
        self.assertEqual(by_name["СинхронизацияОстатков"], (55, 59, "П", "СинхронизацияОстатков() Экспорт", 2))
        self.assertEqual(by_name["СинхронизироватьВид"], (61, 67, "П", "СинхронизироватьВид(ВидДанных) Экспорт", 1))
        self.assertEqual(by_name["ПолучитьСоединение"], (73, 77, "Ф", "ПолучитьСоединение()", 0))
        a, b, k, s, n = by_name["ВыполнитьПроцедуруSQL"]
        self.assertEqual((a, b, k, n), (3, 20, "Ф", 1))
        self.assertTrue(s.endswith(" Экспорт"))
        # кінець кожного діапазону - КонецПроцедуры/КонецФункции у файлі, а ключове слово - всередині діапазону
        lines = file_lines(F_SQL)
        for a, b, k, s, _ in rows:
            name = re.match(r"\w+", s).group(0)
            self.assertTrue(lines[b - 1].startswith("КонецФункции" if k == "Ф" else "КонецПроцедуры"), (name, b))
            header = next(i for i in range(a, b + 1) if re.match(r"(Процедура|Функция)\s+" + name, lines[i - 1]))
            self.assertTrue(lines[header - 1].startswith("Функция" if k == "Ф" else "Процедура"))
        self.assertIn("💡 Код: get_module_full_code(", text)

    def test_several_modules_require_module_name(self):
        """Кілька модулів, module_name не задано - список модулів з кількістю процедур."""
        text = self.run_tool("get_module_outline", object_type="Справочник", object_name="Номенклатура")
        self.assertIn("Объект Справочник.Номенклатура: модулей 4 - укажите module_name:", text)
        self.assertRegex(text, r"(?m)^МодульМенеджера \| \d+ \| 2$")
        self.assertRegex(text, r"(?m)^МодульОбъекта \| \d+ \| 3$")
        self.assertRegex(text, r"(?m)^МодульФормы_ФормаСписка \| \d+ \| 3$")
        self.assertRegex(text, r"(?m)^МодульФормы_ФормаЭлемента \| \d+ \| 6$")
        self.assertEqual(self.outline_rows(text), [])

    def test_form_module(self):
        """module_name форми: процедури форми з рядками (з директивою &НаКлиенте/&НаСервере) і викликами."""
        text = self.run_tool("get_module_outline", object_type="Справочник", object_name="Номенклатура",
                             module_name="МодульФормы_ФормаЭлемента")
        self.assertIn(f"Файл: {F_ITEM_FORM}", text)
        self.assertIn("процедур: 6, функций: 0", text)
        rows = self.outline_rows(text)
        self.assertIn((36, 39, "П", "ЗаполнитьЦенуНаСервере()", 2), rows)
        self.assertIn((41, 44, "П", "ОбновитьЗаголовок()", 0), rows)
        self.assertIn((3, 6, "П", "ПриСозданииНаСервере(Отказ, СтандартнаяОбработка)", 1), rows)
        self.assertEqual(len(rows), 6)

    def test_errors(self):
        """Неіснуючий модуль - список доступних; неіснуючий об'єкт - «не найден»."""
        text = self.run_tool("get_module_outline", object_type="Справочник", object_name="Номенклатура",
                             module_name="НетТакогоМодуля")
        # аудит API 09.12, п.1: модуль перевіряє декоратор tool (у т.ч. для пошукових інструментів) - з об'єктом
        self.assertIn("Модуль 'НетТакогоМодуля' не найден в Справочник.Номенклатура. Доступные модули:", text)
        self.assertIn("МодульФормы_ФормаЭлемента", text)
        self.assertIn("МодульОбъекта", self.run_tool("get_module_outline", object_type="Справочники",
                                                     object_name="Номенклатура", module_name="ObjectModule"))
        self.assertIn("Объект Справочник.НетТакогоОбъекта не найден или не имеет модулей",
                      self.run_tool("get_module_outline", object_type="Справочник", object_name="НетТакогоОбъекта"))

    def test_signature_keeps_default_values(self):
        """Сигнатура в оглавленні - як у коді, зі значеннями за замовчуванням: без них агент вважає
        необов'язковий параметр обов'язковим (оглавлення читають без коду)."""
        # раніше (виправлено): «3-20 | Ф | ВыполнитьПроцедуруSQL(ИмяПроцедуры, Параметр) Экспорт | 1» - «= Неопределено» загублено
        # (так само ПолучитьЦену(Номенклатура, Знач Дата) у всіх інструментах; сигнатуру формує парсер INIT)
        text = self.run_tool("get_module_outline", object_type="ОбщийМодуль", object_name="РаботаСSQL")
        self.assertIn("ВыполнитьПроцедуруSQL(ИмяПроцедуры, Параметр = Неопределено) Экспорт", text)


# ============================================================================ get_module_full_code
class ModuleFullCodeTest(_Base):
    """get_module_full_code: модуль цілком, procedures=[...], from_line/to_line, помилки, form_name."""

    def test_full_module_as_in_file(self):
        """Без вибірки - текст модуля як у файлі (з #Если/#Область і рядками поза процедурами)."""
        text = self.run_tool("get_module_full_code", object_type="Документ", object_name="ЗаказКлиента",
                             module_name="МодульОбъекта")
        self.assertTrue(text.startswith("Полный текст модуля (как в файле):"), text[:200])
        self.assertIn(f"Файл: {F_ORDER}", text)
        full = (FIXTURE_CONF / F_ORDER).read_text(encoding="utf-8-sig")
        self.assertEqual(code_block(text).rstrip("\n"), full.rstrip("\n"))

    def test_procedures_selection(self):
        """procedures=[...]: лише ці процедури з коментарем над ними, у порядку файлу; відсутні - перелічено."""
        text = self.run_tool("get_module_full_code", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                             module_name="Модуль",
                             procedures=["ПолучитьСоединение", "обновитьостаткивsql", "НетТакойПроцедуры"])
        self.assertTrue(text.startswith("Код модуля, выборка (процедуры: "), text[:200])
        self.assertIn("⚠️ Нет в модуле: НетТакойПроцедуры", text)
        code = code_block(text)
        expected = ("// [строки 22-28, объявление - строка 26]\n" + file_range(F_SQL, 22, 28) + "\n\n"
                    "// [строки 73-77]\n" + file_range(F_SQL, 73, 77))
        self.assertEqual(code, expected)
        self.assertNotIn("Функция ВыполнитьПроцедуруSQL", code)

    def test_line_range_cuts_procedure(self):
        """from_line/to_line: ровно рядки 26-27 файлу + підказки, що процедура ширша за вибірку."""
        text = self.run_tool("get_module_full_code", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                             module_name="Модуль", from_line=26, to_line=27)
        self.assertTrue(text.startswith("Код модуля, выборка (строки 26-27)"), text[:200])
        self.assertEqual(code_block(text), "// [строки 26-27]\n" + file_range(F_SQL, 26, 27))
        self.assertIn("ℹ️ процедура шире выборки: ОбновитьОстаткиВSQL начинается раньше - строки 22-28", text)
        self.assertIn("ℹ️ процедура шире выборки: ОбновитьОстаткиВSQL продолжается до строки 28", text)
        self.assertNotIn("⚠️ обрезано", text)

    def test_line_range_whole_procedure_no_notes(self):
        """Діапазон точно по процедурі - без підказок «шире выборки»."""
        text = self.run_tool("get_module_full_code", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                             module_name="Модуль", from_line=22, to_line=28)
        self.assertEqual(code_block(text), "// [строки 22-28]\n" + file_range(F_SQL, 22, 28))
        self.assertNotIn("шире выборки", text)

    def test_open_ended_ranges(self):
        """Лише from_line - до кінця модуля; лише to_line - від початку."""
        tail = self.run_tool("get_module_full_code", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                             module_name="Модуль", from_line=65)
        code = code_block(tail)
        self.assertTrue(code.startswith("// [строки 65-"), code[:50])
        self.assertIn(file_range(F_SQL, 65, 71), code)
        self.assertNotIn("ОстатокТовараSQL", code)
        head = self.run_tool("get_module_full_code", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                             module_name="Модуль", to_line=3)
        self.assertEqual(code_block(head), "// [строки 1-3]\n" + file_range(F_SQL, 1, 3))
        self.assertIn("ℹ️ процедура шире выборки: ВыполнитьПроцедуруSQL продолжается до строки 20", head)

    def test_from_greater_than_to(self):
        """from_line > to_line - помилка аргументу, без коду."""
        text = self.run_tool("get_module_full_code", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                             module_name="Модуль", from_line=30, to_line=20)
        self.assertIn("❌ from_line (30) больше to_line (20)", text)
        self.assertNotIn("```", text)

    def test_unknown_procedure_falls_back_to_outline(self):
        """procedures лише з відсутніх - «ничего не найдено» + оглавлення; застарілий form_name ігнорується."""
        text = self.run_tool("get_module_full_code", object_type="Справочник", object_name="Номенклатура",
                             module_name="МодульФормы_ФормаЭлемента", form_name="ФормаЭлемента",
                             procedures=["НетТакойПроцедуры"])
        self.assertIn("⚠️ Нет в модуле: НетТакойПроцедуры", text)
        self.assertIn("По выборке ничего не найдено.", text)
        self.assertIn("36-39 (объявл. 37) | П | ЗаполнитьЦенуНаСервере() | 2", text)
        self.assertNotIn("```", text)

    def test_wrong_module_and_object(self):
        """Неіснуючий модуль - список доступних; неіснуючий об'єкт - «не найден»."""
        text = self.run_tool("get_module_full_code", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                             module_name="МодульОбъекта")
        self.assertIn("Модуль 'МодульОбъекта' не найден в ОбщийМодуль.РаботаСSQL. Доступные модули: Модуль", text)
        self.assertIn("Объект Документ.НетТакогоОбъекта не найден",
                      self.run_tool("get_module_full_code", object_type="Документ", object_name="НетТакогоОбъекта",
                                    module_name="МодульОбъекта"))


# ============================================================================ search_code_text
class SearchCodeTextTest(_Base):
    """search_code_text: режими substring/words/regex, scope 1c/sql/all, фільтри, копії, context, offset/limit."""

    @staticmethod
    def hit_lines(text: str) -> list:
        """[(номер рядка, процедура)] рядків-збігів («  >N [Процедура]: ...») блоку 1С."""
        part = text.split("\n🗄️")[0]
        return [(int(n), p) for n, p in re.findall(r"^  >(\d+)(?: \[(\w+)\])?:", part, re.M)]

    def test_substring_default(self):
        """substring за замовчуванням: рядки з номерами як у файлі, процедура, контекст ±1, блок SQL (scope=all)."""
        text = self.run_tool("search_code_text", text="ВыполнитьПроцедуруSQL")
        self.assertIn("«ВыполнитьПроцедуруSQL» (substring, вся конфигурация): 4 строк в 1 модулях", text)
        self.assertIn(f"📄 ОбщийМодуль.РаботаСSQL.Модуль  →  {F_SQL}", text)
        self.assertEqual(self.hit_lines(text), [(11, "ВыполнитьПроцедуруSQL"), (27, "ОбновитьОстаткиВSQL"),
                                                (57, "СинхронизацияОстатков"), (66, "СинхронизироватьВид")])
        lines = file_lines(F_SQL)
        self.assertIn(f"  >27 [ОбновитьОстаткиВSQL]: {lines[26]}", text)
        self.assertIn(f"   26: {lines[25]}", text)    # контекст до
        self.assertIn(f"   28: {lines[27]}", text)    # контекст після
        self.assertIn("🗄️ SQL-объекты базы: 1 строк в 1 объектах", text)
        self.assertIn("usp_UpdateStock (процедура) - 1", text)

    def test_query_synonym_context_limit_and_paging(self):
        """query - синонім text; context=0 без контексту; limit/offset - сторінки з маркером «далее: offset=N»."""
        p1 = self.run_tool("search_code_text", query="ОбщегоНазначения.", limit=2, context=0)
        self.assertIn("«ОбщегоНазначения.» (substring, вся конфигурация): 6 строк в 4 модулях, показано 2", p1)
        self.assertEqual(self.hit_lines(p1), [(8, "ОбработкаЗаполнения"), (15, "ПередЗаписью")])
        self.assertNotRegex(p1, r"(?m)^   \d+: ")    # context=0 - лише рядки-збіги
        self.assertIn("Совпадений по модулям:", p1)
        self.assertIn("     3  Документ.ЗаказКлиента.МодульОбъекта", p1)
        self.assertIn("⚠️ обрезано: строки кода показаны для 1-2 из 6 совпадений; далее: offset=2", p1)
        self.assertIn("🗄️ SQL-объекты базы: совпадений нет.", p1)

        p2 = self.run_tool("search_code_text", text="ОбщегоНазначения.", limit=2, offset=2)
        self.assertIn("6 строк в 4 модулях, показано 3-4", p2)
        self.assertEqual(self.hit_lines(p2), [(28, "ОбработкаПроведения"), (15, "ПолучитьЦену")])
        self.assertIn("Разбивка по модулям - в ответе с offset=0.", p2)
        self.assertIn("🗄️ SQL-объекты базы - в ответе с offset=0.", p2)
        self.assertIn("далее: offset=4", p2)

        p3 = self.run_tool("search_code_text", text="ОбщегоНазначения.", limit=2, offset=4)
        self.assertIn("показано 5-6", p3)
        self.assertEqual(self.hit_lines(p3), [(40, "ПроверитьУникальностьАртикула"), (38, "ЗаполнитьЦенуНаСервере")])
        self.assertNotIn("⚠️ обрезано", p3)

        beyond = self.run_tool("search_code_text", text="ОбщегоНазначения.", offset=100)
        self.assertIn("❌ offset=100: совпадений всего 6; первая страница - offset=0.", beyond)

    def test_words_mode(self):
        """words: усі слова в рядку в будь-якому порядку; scope=1c - без блоку SQL."""
        text = self.run_tool("search_code_text", text="Количество Движение", mode="words", scope="1c")
        self.assertIn("(words, вся конфигурация): 1 строк в 1 модулях", text)
        self.assertEqual(self.hit_lines(text), [(26, "ОбработкаПроведения")])
        self.assertNotIn("🗄️", text)

    def test_regex_mode_anchors_and_context_clamp(self):
        """regex: ^ - початок рядка коду; context>3 обрізається до 3."""
        text = self.run_tool("search_code_text", text=r"^Функция\s+\w+SQL\(", mode="regex", context=5)
        self.assertIn("(regex, вся конфигурация): 3 строк в 1 модулях", text)
        self.assertEqual([n for n, _ in self.hit_lines(text)], [11, 43, 50])
        self.assertIn("   8: //", text)            # 11 - 3
        self.assertNotRegex(text, r"(?m)^   7: ")  # не 11 - 5
        # ^ - початок рядка коду: виклики (з відступом) - так, оголошення «Функция ВыполнитьПроцедуруSQL(» - ні
        anchored = self.run_tool("search_code_text", text=r"^[ \t]*ВыполнитьПроцедуруSQL\(", mode="regex",
                                 scope="1c")
        self.assertEqual([n for n, _ in self.hit_lines(anchored)], [27, 57, 66])

    def test_invalid_regex(self):
        """Неправильний regex - зрозуміла помилка, без exception."""
        text = call("search_code_text", text="(", mode="regex")
        self.assertIn("❌ Ошибка в регулярном выражении", text)
        self.assertNotIn("[isError]", text)

    def test_copies_marked_and_excluded(self):
        """Копія об'єкта (Номенклатура_old) за замовчуванням шукається і позначена; exclude_copies - пропущена."""
        text = self.run_tool("search_code_text", text="Артикул = СокрЛП(Артикул)", scope="1c")
        self.assertIn("2 строк в 2 модулях", text)
        self.assertIn("     1  Справочник.Номенклатура_old.МодульОбъекта  (копия Справочник.Номенклатура)", text)
        self.assertIn("  >7 [ПередЗаписью]:", text)
        excl = self.run_tool("search_code_text", text="Артикул = СокрЛП(Артикул)", scope="1c", exclude_copies=True)
        self.assertIn("1 строк в 1 модулях", excl)
        self.assertIn("копии объектов пропущены: 1 строк", excl)
        self.assertNotIn("Номенклатура_old", excl)
        self.assertEqual(self.hit_lines(excl), [(9, "ПередЗаписью")])

    def test_object_and_module_filters(self):
        """object_type/object_name/module_name звужують пошук; SQL з фільтрами 1С не шукається."""
        text = self.run_tool("search_code_text", text="ДатаСеанса", object_type="Документ",
                             object_name="ЗаказКлиента", module_name="МодульОбъекта")
        self.assertIn("«ДатаСеанса» (substring, Документ.ЗаказКлиента.МодульОбъекта): 1 строк в 1 модулях", text)
        self.assertEqual(self.hit_lines(text), [(8, "ОбработкаЗаполнения")])
        self.assertNotIn("🗄️", text)
        everywhere = self.run_tool("search_code_text", text="ДатаСеанса", scope="1c")
        self.assertGreater(len(self.hit_lines(everywhere)), 1)

    def test_scope_sql(self):
        """scope=sql: лише SQL; object_name - ім'я SQL-об'єкта; object_type/offset для SQL - примітки."""
        text = self.run_tool("search_code_text", text="usp_UpdateStock", scope="sql", object_name="usp_UpdateStock")
        self.assertIn("🗄️ SQL-объекты базы в «usp_UpdateStock»: 1 строк в 1 объектах", text)
        self.assertIn("  >9: CREATE PROCEDURE [dbo].[usp_UpdateStock]", text)
        self.assertNotIn("📄 ", text)               # без блоку 1С
        self.assertNotIn("usp_SyncStock", text)

        notes = self.run_tool("search_code_text", text="usp_UpdateStock", scope="sql", object_type="Документ",
                              offset=1)
        self.assertIn("usp_SyncStock (процедура) - 1", notes)   # EXEC dbo.usp_UpdateStock у usp_SyncStock
        self.assertIn("(object_type и module_name для SQL не применяются)", notes)
        self.assertIn("(offset для SQL не применяется", notes)

        missing = self.run_tool("search_code_text", text="Stock", scope="sql", object_name="usp_НетТакого")
        self.assertIn("SQL-объекта «usp_НетТакого» в снимке нет", missing)

    def test_scope_all_with_sql_object_name(self):
        """scope=all з object_name = ім'я SQL-об'єкта: 1С нічого, SQL - лише в цьому об'єкті."""
        text = self.run_tool("search_code_text", text="usp_", object_name="usp_UpdateStock")
        self.assertIn("Совпадений нет.", text)
        self.assertIn("🗄️ SQL-объекты базы в «usp_UpdateStock»: 2 строк в 1 объектах", text)

    def test_empty_and_no_match(self):
        """Порожній текст - помилка аргументу; немає збігів - «Совпадений нет.»."""
        self.assertIn("❌ Укажите text", call("search_code_text", text="   "))
        self.assertIn("❌ Укажите text", call("search_code_text"))
        text = self.run_tool("search_code_text", text="НетТакогоТекстаНигде")
        self.assertIn("0 строк в 0 модулях", text)
        self.assertIn("Совпадений нет.", text)


# ============================================================================ analyze_procedure_calls
class AnalyzeProcedureCallsTest(_Base):
    """analyze_procedure_calls: callers/callees/both, depth, limit, caller_filter, module_name, пошук без об'єкта,
    виклики SQL, платформа (регламентне завдання, підписка), виклики через змінну."""

    CHAIN = ["ОбщийМодуль.ОбщегоНазначения.Модуль.ЗарегистрироватьИзменениеОстатков Экспорт (стр. 69-78, объявл. 73)",
             "ОбщийМодуль.РаботаСSQL.Модуль.ОбновитьОстаткиВSQL Экспорт (стр. 22-28, объявл. 26)",
             "ОбщийМодуль.РаботаСSQL.Модуль.ВыполнитьПроцедуруSQL Экспорт (стр. 3-20, объявл. 11)",
             "ОбщийМодуль.РаботаСSQL.Модуль.ПолучитьСоединение (стр. 73-77)"]

    def test_callees_depth_tree(self):
        """callees: рівні дерева з відступом; depth обмежено 3 (4 → 3, ПолучитьСоединение - рівень 4 - не видно)."""
        text = self.run_tool("analyze_procedure_calls", object_type="Документ", object_name="ЗаказКлиента",
                             procedure_name="ОбработкаПроведения", direction="callees", depth=4)
        self.assertIn("🔍 Граф вызовов: Документ.ЗаказКлиента.МодульОбъекта.ОбработкаПроведения (стр. 18-29, объявл. 19)", text)
        self.assertIn("📝 ОбработкаПроведения(Отказ, РежимПроведения)", text)
        self.assertIn("🔗 Вызывает (1 вызовов, глубина 3):", text)
        self.assertIn("\n   → " + self.CHAIN[0] + "\n", text)
        self.assertIn("\n      → " + self.CHAIN[1] + "\n", text)
        self.assertIn("\n         → " + self.CHAIN[2] + "\n", text)
        self.assertNotIn("ПолучитьСоединение", text)
        self.assertNotIn("🔙 Вызывают", text)

    def test_callees_depth_two_and_three(self):
        """depth=2 - лише два рівні; depth=3 від ЗарегистрироватьИзменениеОстатков - ПолучитьСоединение на 3-му рівні."""
        d2 = self.run_tool("analyze_procedure_calls", object_type="Документ", object_name="ЗаказКлиента",
                           procedure_name="ОбработкаПроведения", direction="callees", depth=2)
        self.assertIn("      → " + self.CHAIN[1], d2)
        self.assertNotIn("ВыполнитьПроцедуруSQL", d2)
        d3 = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                           procedure_name="ЗарегистрироватьИзменениеОстатков", direction="callees", depth=3)
        self.assertIn("\n         → " + self.CHAIN[3], d3)

    def test_both_depth_one_platform_handler(self):
        """both, depth=1: перший рівень callees; викликаючих немає - обробник події об'єкта (платформа)."""
        text = self.run_tool("analyze_procedure_calls", object_type="Документ", object_name="ЗаказКлиента",
                             procedure_name="ОбработкаПроведения", depth=1)
        self.assertIn("🔗 Вызывает (1 вызовов, глубина 1):\n   → " + self.CHAIN[0], text)
        self.assertNotIn("ОбновитьОстаткиВSQL", text)
        self.assertIn("🔙 Вызывают (0 напрямую, глубина 1):\n   (нет)", text)
        self.assertIn("ℹ️ Обработчик события объекта - вызывается платформой.", text)

    def test_callers_depth(self):
        """callers: depth=1 - прямі; depth=2 - викликаючі викликаючих з відступом."""
        d1 = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                           procedure_name="ВыполнитьПроцедуруSQL", direction="callers")
        self.assertIn("🔙 Вызывают (3 напрямую, глубина 1):", d1)
        self.assertIn("   ← ОбщийМодуль.РаботаСSQL.Модуль.СинхронизироватьВид Экспорт (стр. 61-67, объявл. 65)", d1)
        self.assertIn("   ← " + self.CHAIN[1], d1)
        self.assertIn("   ← ОбщийМодуль.РаботаСSQL.Модуль.СинхронизацияОстатков Экспорт (стр. 55-59, объявл. 56)", d1)
        self.assertNotIn("ЗарегистрироватьИзменениеОстатков", d1)
        self.assertNotIn("🔗 Вызывает (", d1)
        d2 = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                           procedure_name="ВыполнитьПроцедуруSQL", direction="callers", depth=2)
        self.assertIn("   ← " + self.CHAIN[1] + "\n      ← " + self.CHAIN[0], d2)

    def test_sql_called_by_wrapper_and_exec(self):
        """Блок «🗄️ Вызывает SQL»: через обгортку ВыполнитьПроцедуруSQL("usp_..."), через exec у тексті,
        динамічне ім'я обгортки («usp_Sync*»)."""
        wrapper = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                                procedure_name="ОбновитьОстаткиВSQL", direction="both")
        self.assertIn("🗄️ Вызывает SQL (1):\n   → процедура usp_UpdateStock", wrapper)
        self.assertIn("🔙 Вызывают (1 напрямую", wrapper)
        exec_ = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                              procedure_name="ПересчитатьЦеныSQL", direction="callees")
        self.assertIn("🗄️ Вызывает SQL (1):\n   → процедура usp_RecalcPrices", exec_)
        self.assertIn("   → " + self.CHAIN[3], exec_)
        dynamic = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                                procedure_name="СинхронизироватьВид", direction="callees")
        # динамічне ім'я - як є, без «(нет в снимке SQL)»
        self.assertIn("🗄️ Вызывает SQL (1):\n   → usp_Sync*\n", dynamic)
        # Рішення щодо «SQL лише для кореня»: docstring обіцяє граф «что вызывает она» (сама процедура), а
        # _sql_called_from - «какие объекты SQL вызывает процедура 1С»; SQL глибших рівнів не обіцяно - не баг,
        # тому тут не перевіряємо ні наявність, ні відсутність SQL на глибших рівнях.

    def test_platform_callers(self):
        """Регламентне завдання і підписка на подію - «⚙️ Вызывает платформа»."""
        job = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                            procedure_name="СинхронизацияОстатков")
        self.assertIn("⚙️ Вызывает платформа (1):\n   ← ⏰ Регламентное задание СинхронизацияОстатков", job)
        self.assertIn("→ процедура usp_SyncStock", job)
        sub = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                            procedure_name="ЗаказКлиентаПередЗаписью", direction="callers")
        self.assertIn("   ← 📨 Подписка ЗаказКлиентаПередЗаписью: событие ПередЗаписью, источники: Документ.ЗаказКлиента",
                      sub)
        self.assertNotIn("Вызовов по коду не найдено", sub)

    def test_limit(self):
        """limit: callees - «⚠️ обрезано»; callers більше limit - групування за модулями."""
        callees = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="РаботаСSQL",
                                procedure_name="СинхронизацияОстатков", direction="callees", limit=1)
        self.assertIn("🔗 Вызывает (2 вызовов, глубина 1):\n   → " + self.CHAIN[2]
                      + "\n   ⚠️ обрезано: ещё есть, увеличьте limit", callees)
        self.assertNotIn("ПересчитатьЦеныSQL Экспорт", callees)
        callers = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                                procedure_name="ДатаСеанса", direction="callers", limit=1)
        self.assertIn("Вызывающих 3 в 3 модулях (сгруппировано", callers)
        self.assertIn("   ← Справочник.Номенклатура.МодульМенеджера [1]: ПолучитьЦену:13", callers)
        full = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                             procedure_name="ДатаСеанса", direction="callers")
        self.assertNotIn("сгруппировано", full)
        self.assertEqual(full.count("\n   ← "), 3)

    def test_caller_filter(self):
        """caller_filter: лише викликаючі, у яких «Тип.Объект» містить підрядок; загальна кількість - у заголовку."""
        text = self.run_tool("analyze_procedure_calls", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                             procedure_name="ДатаСеанса", direction="callers", caller_filter="ЗаказКлиента")
        self.assertIn("🔙 Вызывают (1 напрямую, глубина 1, фильтр «ЗаказКлиента»; всего по конфигурации 3):", text)
        self.assertIn("   ← Документ.ЗаказКлиента.МодульОбъекта.ОбработкаЗаполнения (стр. 5-9)", text)
        self.assertNotIn("Номенклатура", text)

    def test_without_object(self):
        """Без об'єкта: одне місце - граф; кілька - список місць з готовими викликами (копії - окремо)."""
        one = self.run_tool("analyze_procedure_calls", procedure_name="ОбновитьЗаголовок", direction="callers")
        self.assertIn("🔍 Граф вызовов: Справочник.Номенклатура.МодульФормы_ФормаЭлемента.ОбновитьЗаголовок", one)
        self.assertIn("   ← Справочник.Номенклатура.МодульФормы_ФормаЭлемента.ПриОткрытии (стр. 8-11, объявл. 9)", one)
        self.assertIn("   ← Справочник.Номенклатура.МодульФормы_ФормаЭлемента.АртикулПриИзменении (стр. 17-21, объявл. 18)", one)
        many = self.run_tool("analyze_procedure_calls", procedure_name="ПередЗаписью")
        self.assertIn("Процедура 'ПередЗаписью' есть в 2 местах (ещё в копиях объектов: 1) - укажите объект и модуль:",
                      many)
        self.assertIn('analyze_procedure_calls(object_type="Документ", object_name="ЗаказКлиента", '
                      'procedure_name="ПередЗаписью", module_name="МодульОбъекта")', many)
        self.assertNotIn("Номенклатура_old", many)
        self.assertNotIn("🔍 Граф вызовов", many)

    def test_module_name_and_repeat_marker(self):
        """module_name; повтор вузла в дереві позначено ↺ і не розкривається."""
        text = self.run_tool("analyze_procedure_calls", object_type="Справочник", object_name="Номенклатура",
                             procedure_name="ЗаполнитьЦену", module_name="МодульФормы_ФормаЭлемента",
                             direction="callees", depth=3)
        self.assertIn("   → Справочник.Номенклатура.МодульФормы_ФормаЭлемента.ЗаполнитьЦенуНаСервере (стр. 36-39, объявл. 37)\n"
                      "      → Справочник.Номенклатура.МодульМенеджера.ПолучитьЦену Экспорт (стр. 5-27, объявл. 13)\n"
                      "         → ОбщийМодуль.ОбщегоНазначения.Модуль.ДатаСеанса Экспорт (стр. 3-9, объявл. 7)\n"
                      "      → ОбщийМодуль.ОбщегоНазначения.Модуль.ДатаСеанса Экспорт (стр. 3-9, объявл. 7) ↺", text)

    def test_callers_through_variable(self):
        """Виклик через змінну (Обработка.СформироватьЭтикетки()) - окремим блоком «по тексту»."""
        text = self.run_tool("analyze_procedure_calls", object_type="Обработка", object_name="ПечатьЭтикеток",
                             procedure_name="СформироватьЭтикетки", direction="callers")
        self.assertIn("🔎 Возможные вызовы через переменную (по тексту '.СформироватьЭтикетки(', 1;", text)
        self.assertIn("   ← Обработка.ПечатьЭтикеток.МодульФормы_Форма.ПечатьНаСервере стр. 10: "
                      "Возврат Обработка.СформироватьЭтикетки();", text)

    def test_callers_from_other_objects(self):
        """Виклик модуля менеджера (Справочники.Номенклатура.ПолучитьЦену) з форми й обробки."""
        text = self.run_tool("analyze_procedure_calls", object_type="Справочник", object_name="Номенклатура",
                             procedure_name="ПолучитьЦену", direction="callers")
        self.assertIn("🔙 Вызывают (3 напрямую", text)
        self.assertIn("   ← Обработка.ПечатьЭтикеток.МодульОбъекта.СформироватьЭтикетки Экспорт (стр. 3-25, объявл. 7)", text)
        self.assertIn("   ← Справочник.Номенклатура.МодульФормы_ФормаЭлемента.ПриСозданииНаСервере (стр. 3-6, объявл. 4)", text)

    def test_errors(self):
        """Порожнє ім'я, неіснуюча процедура - зрозумілі повідомлення."""
        self.assertIn("❌ Укажите procedure_name", self.run_tool("analyze_procedure_calls", procedure_name=""))
        self.assertIn("❌ Укажите procedure_name", self.run_tool("analyze_procedure_calls", object_type="Документ"))
        text = self.run_tool("analyze_procedure_calls", procedure_name="НетТакойПроцедуры")
        self.assertIn("❌ Процедура 'НетТакойПроцедуры' не найдена в конфигурации.", text)
        self.assertIn('search_code_text("НетТакойПроцедуры")', text)


# ============================================================================ find_similar_procedures
class FindSimilarProceduresTest(_Base):
    """find_similar_procedures: майже однакова функція - перша з високою схожістю, образець виключено,
    копії позначено, limit, module_name, спільні виклики, обрізання коду, помилки."""

    @staticmethod
    def results(text: str) -> list:
        """[(схожість %, об'єкт, модуль, процедура, блок)]."""
        out = []
        for b in blocks(text, "\nРезультат ")[0:]:
            m = re.match(r"\d+ - Сходство: ([\d.]+)%", b)
            if not m:
                continue
            obj = re.search(r"📦 Объект: (\S+)", b).group(1)
            mod = re.search(r"📄 Модуль: (\S+)", b).group(1)
            proc = re.search(r"🔧 Процедура: (\S+)", b).group(1)
            out.append((float(m.group(1)), obj, mod, proc, b))
        return out

    def test_near_identical_function_first(self):
        """РассчитатьСуммуТоваров → першою РассчитатьСуммуТоваровСоСкидкой (>90%); сам образець - ні."""
        text = self.run_tool("find_similar_procedures", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                             procedure_name="РассчитатьСуммуТоваров")
        self.assertIn("📦 Образец: ОбщийМодуль.ОбщегоНазначения → Модуль", text)
        self.assertIn("📝 Сигнатура: РассчитатьСуммуТоваров(Товары)", text)
        self.assertIn("Найдено похожих процедур: 5", text)
        res = self.results(text)
        self.assertEqual(len(res), 5)
        score, obj, mod, proc, block = res[0]
        self.assertEqual((obj, mod, proc), ("ОбщийМодуль.ОбщегоНазначения", "Модуль", "РассчитатьСуммуТоваровСоСкидкой"))
        self.assertGreaterEqual(score, 90.0)
        self.assertIn("🌐 Экспортная: ДА", block)
        self.assertIn("⚠️ обрезано: показано 10 из 16 строк — find_procedure_code('ОбщийМодуль', 'ОбщегоНазначения', "
                      "'РассчитатьСуммуТоваровСоСкидкой', module_name='Модуль')", block)
        self.assertEqual(code_block(block), file_range(F_COMMON, 52, 61))
        self.assertNotIn("РассчитатьСуммуТоваров", [p for _, _, _, p, _ in res])
        self.assertEqual([s for s, *_ in res], sorted([s for s, *_ in res], reverse=True))

    def test_copy_marked_and_same_name_kept(self):
        """Копія (Номенклатура_old) позначена; образець виключено, одноіменна процедура іншого об'єкта лишається."""
        text = self.run_tool("find_similar_procedures", object_type="Справочник", object_name="Номенклатура",
                             procedure_name="ПередЗаписью", limit=3)
        self.assertIn("Найдено похожих процедур: 3", text)
        res = self.results(text)
        self.assertEqual(len(res), 3)
        self.assertNotIn(("Справочник.Номенклатура", "МодульОбъекта", "ПередЗаписью"),
                         [(o, m, p) for _, o, m, p, _ in res])
        copies = [r for r in res if r[1] == "Справочник.Номенклатура_old"]
        self.assertEqual(len(copies), 1, text)
        self.assertIn("📦 Объект: Справочник.Номенклатура_old  (копия Справочник.Номенклатура)", copies[0][4])
        self.assertEqual(copies[0][3], "ПередЗаписью")
        self.assertGreaterEqual(copies[0][0], 90.0)
        self.assertEqual(code_block(copies[0][4]),
                         file_range("Catalogs/Номенклатура_old/Ext/ObjectModule.bsl", 3, 8))

    def test_module_name_and_common_calls(self):
        """module_name образця (форма); спільні виклики з образцем - «🔗 Общие вызовы»."""
        text = self.run_tool("find_similar_procedures", object_type="Справочник", object_name="Номенклатура",
                             procedure_name="ЗаполнитьЦенуНаСервере", module_name="МодульФормы_ФормаЭлемента")
        self.assertIn("📦 Образец: Справочник.Номенклатура → МодульФормы_ФормаЭлемента", text)
        res = self.results(text)
        self.assertNotIn("ЗаполнитьЦенуНаСервере", [p for _, _, _, p, _ in res])
        twin = [r for r in res if r[3] == "ПриСозданииНаСервере"]
        self.assertEqual(len(twin), 1, text)
        self.assertIn("🔗 Общие вызовы (1): Номенклатура.ПолучитьЦену", twin[0][4])

    def test_limit(self):
        """limit=2 - два результати."""
        text = self.run_tool("find_similar_procedures", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                             procedure_name="РассчитатьСуммуТоваров", limit=2)
        self.assertIn("Найдено похожих процедур: 2", text)
        self.assertEqual(len(self.results(text)), 2)

    def test_not_found(self):
        """Немає процедури / не той модуль - «❌ ... не найдена» з підказкою."""
        text = self.run_tool("find_similar_procedures", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                             procedure_name="НетТакойПроцедуры")
        self.assertIn("❌ Процедура 'НетТакойПроцедуры' не найдена в ОбщийМодуль.ОбщегоНазначения", text)
        self.assertIn("get_module_outline", text)
        text = self.run_tool("find_similar_procedures", object_type="Справочник", object_name="Номенклатура",
                             procedure_name="ПолучитьЦену", module_name="МодульОбъекта")
        self.assertIn("❌ Процедура 'ПолучитьЦену' не найдена в Справочник.Номенклатура (МодульОбъекта)", text)


# ============================================================================ пакет A: довга процедура
F_WAREHOUSE = "Catalogs/Склады/Ext/ObjectModule.bsl"
F_ITEM_LIST_FORM = "Catalogs/Номенклатура/Forms/ФормаСписка/Ext/Form/Module.bsl"
CSV_RANGE = (98, 171)   # ОбщегоНазначения.ТаблицаВТекстCSV: коментар-шапка 98, оголошення 108, кінець 171


def outline_rows(text: str) -> list:
    """[(start, end, тип, сигнатура з Экспорт, викликів)] оглавлення get_module_outline."""
    return [(int(a), int(b), k, s, int(n))
            for a, b, k, s, n in re.findall(r"^(\d+)-(\d+)(?: \(объявл\. \d+\))? \| ([ПФ]) \| (.+?) \| (\d+)$",
                                            text, re.M)]


def lines_with(rel: str, needle: str) -> list:
    """Номери рядків файлу фікстури, що містять needle."""
    return [i for i, line in enumerate(file_lines(rel), 1) if needle in line]


class LongProcedureTest(_Base):
    """Процедура довша за вектор (ТаблицаВТекстCSV, 74 рядки): хвіст - вікнами в 1c_code_chunks, пошук групує
    частини однієї процедури, показ коду - завжди цілком."""

    @classmethod
    def setUpClass(cls):
        lines = file_lines(F_COMMON)
        assert lines[CSV_RANGE[0] - 1].startswith("// Преобразует таблицу значений"), "фікстура змінилась"
        assert lines[CSV_RANGE[1] - 1] == "КонецФункции", "фікстура змінилась"

    def test_outline_and_whole_code(self):
        """Оглавлення: діапазон із шапкою і сигнатура зі значенням за замовчуванням; find_procedure_code і
        get_module_full_code(procedures=...) - процедура цілком, як у файлі (не частина вікна)."""
        outline = self.run_tool("get_module_outline", object_type="ОбщийМодуль", object_name="ОбщегоНазначения")
        self.assertIn((*CSV_RANGE, "Ф", 'ТаблицаВТекстCSV(Таблица, Разделитель = ";") Экспорт', 0),
                      outline_rows(outline))
        found = self.run_tool("find_procedure_code", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                              procedure_name="ТаблицаВТекстCSV")
        self.assertIn(f"Файл: {F_COMMON}, строки {CSV_RANGE[0]}-{CSV_RANGE[1]}", found)
        self.assertIn('Сигнатура: ТаблицаВТекстCSV(Таблица, Разделитель = ";")', found)
        self.assertEqual(code_block(found), file_range(F_COMMON, *CSV_RANGE))
        full = self.run_tool("get_module_full_code", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                             module_name="Модуль", procedures=["ТаблицаВТекстCSV"])
        self.assertIn(f"{CSV_RANGE[0]}-{CSV_RANGE[1]} (объявл. 108) | Ф | ТаблицаВТекстCSV(", outline)   # шапка 98-107
        self.assertEqual(code_block(full), f"// [строки {CSV_RANGE[0]}-{CSV_RANGE[1]}, объявление - строка 108]\n"
                         + file_range(F_COMMON, *CSV_RANGE))

    def test_search_code_finds_tail_once(self):
        """search_1c_code: хвіст процедури знаходиться (вікно), процедура - один результат; фрагмент - рядки
        файлу всередині процедури, код фрагмента - як у файлі; решта частин - рядком «Ещё совпадения»."""
        text = self.run_tool("search_1c_code", query="контрольная строка CSV с количеством значений и длиной текста",
                             object_name="ОбщегоНазначения", limit=10)
        # будь-який блок цієї процедури: фрагмент («Процедура: X — фрагмент») чи процедура цілком («  - X»)
        parts = [b for b in blocks(text, "=" * 60) if re.search(r"^  - ТаблицаВТекстCSV\b", b, re.M)]
        self.assertEqual(len(parts), 1, text)
        self.assertIn("Процедура: ТаблицаВТекстCSV", parts[0])
        m = re.search(r"Процедура: ТаблицаВТекстCSV — фрагмент: строки (\d+)-(\d+) \(часть длинной процедуры; "
                      r"целиком — find_procedure_code\)", parts[0])
        self.assertTrue(m, parts[0])
        lo, hi = int(m.group(1)), int(m.group(2))
        self.assertTrue(CSV_RANGE[0] < lo < hi <= CSV_RANGE[1], (lo, hi))
        self.assertEqual(code_block(parts[0]), file_range(F_COMMON, lo, hi))
        self.assertRegex(parts[0], r"Ещё совпадения в этой процедуре: строки \d+-\d+")

    def test_search_procedures_marks_fragment(self):
        """search_1c_procedures: процедура, знайдена вікном хвоста, позначена «фрагмент: строки N-M»."""
        text = self.run_tool("search_1c_procedures", query="выгрузка таблицы в CSV с контрольной строкой",
                             object_name="ОбщегоНазначения", limit=1)
        self.assertIn("  - ОбщийМодуль.ОбщегоНазначения → Модуль → ТаблицаВТекстCSV", text)
        self.assertRegex(text, r'  - ТаблицаВТекстCSV\(Таблица, Разделитель = ";"\) \[ЭКСПОРТ\]  ← найдено '
                               r'\(\d\.\d+; фрагмент: строки \d+-\d+\)')

    def test_text_search_in_tail(self):
        """search_code_text: слово з кінця процедури - рядки файлу з ім'ям процедури (не «поза процедурами»)."""
        text = self.run_tool("search_code_text", text="КонтрольнаяСуммаCSV", scope="1c")
        expected = lines_with(F_COMMON, "КонтрольнаяСуммаCSV")
        self.assertEqual(len(expected), 2)
        self.assertIn("«КонтрольнаяСуммаCSV» (substring, вся конфигурация): 2 строк в 1 модулях", text)
        self.assertEqual(SearchCodeTextTest.hit_lines(text), [(n, "ТаблицаВТекстCSV") for n in expected])

    def test_line_range_inside_procedure(self):
        """from_line/to_line всередині довгої процедури - рядки файлу і підказки, де процедура починається і
        закінчується."""
        text = self.run_tool("get_module_full_code", object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                             module_name="Модуль", from_line=140, to_line=150)
        self.assertEqual(code_block(text), "// [строки 140-150]\n" + file_range(F_COMMON, 140, 150))
        self.assertIn(f"ТаблицаВТекстCSV начинается раньше - строки {CSV_RANGE[0]}-{CSV_RANGE[1]}", text)
        self.assertIn(f"ТаблицаВТекстCSV продолжается до строки {CSV_RANGE[1]}", text)

    def test_chunks_collection_has_windows(self):
        """Вікна хвоста потрапили в колекцію фрагментів (до пакета A там був 1 фрагмент)."""
        text = self.run_tool("diagnose_database")
        m = re.search(r"✓ test_1c_code_chunks: (\d+) точек", text)
        self.assertTrue(m, text[:600])
        self.assertGreaterEqual(int(m.group(1)), 3)


# ============================================================================ пакет A: Перем і код поза процедурами
class ModuleLevelCodeTest(_Base):
    """Справочник.Склады.МодульОбъекта: «Перем» на початку і код поза процедурами наприкінці модуля."""

    def test_full_code_as_in_file(self):
        """get_module_full_code - увесь модуль, разом із Перем і основною програмою."""
        text = self.run_tool("get_module_full_code", object_type="Справочник", object_name="Склады",
                             module_name="МодульОбъекта")
        lines = file_lines(F_WAREHOUSE)
        self.assertTrue(lines[0].startswith("Перем КэшОтветственныхСклада Экспорт;"))
        self.assertEqual(code_block(text).rstrip("\n"), "\n".join(lines).rstrip("\n"))

    def test_outline_lists_variables_and_main_program(self):
        """Оглавлення: одна процедура; змінні модуля з номерами рядків; основна програма - її рядки."""
        text = self.run_tool("get_module_outline", object_type="Справочник", object_name="Склады")
        self.assertEqual(outline_rows(text),
                         [(6, 13, "П", "ОбработкаПроверкиЗаполнения(Отказ, ПроверяемыеРеквизиты)", 0)])
        lines = file_lines(F_WAREHOUSE)
        self.assertIn("Переменные модуля (2):", text)
        self.assertIn(f"1 | {lines[0]}", text)
        self.assertIn(f"2 | {lines[1]}", text)
        self.assertTrue(lines[19].startswith("КэшОтветственныхСклада =") and lines[20].startswith("ПроверкаАдреса"))
        self.assertIn("Код вне процедур (основная программа): 2 строк, строки 20-21", text)

    def test_text_search_outside_procedures(self):
        """search_code_text: рядки з Перем і основної програми - без імені процедури."""
        text = self.run_tool("search_code_text", text="КэшОтветственныхСклада", scope="1c")
        self.assertEqual(lines_with(F_WAREHOUSE, "КэшОтветственныхСклада"), [1, 20])
        self.assertEqual(SearchCodeTextTest.hit_lines(text), [(1, ""), (20, "")])

    def test_procedure_code_without_module_level_lines(self):
        """find_procedure_code - лише процедура, без Перем і основної програми."""
        text = self.run_tool("find_procedure_code", object_type="Справочник", object_name="Склады",
                             procedure_name="ОбработкаПроверкиЗаполнения")
        self.assertEqual(code_block(text), file_range(F_WAREHOUSE, 6, 13))
        self.assertNotIn("КэшОтветственныхСклада", code_block(text))

    def test_object_references_outside_procedures(self):
        """find_object_references: звертання до константи з основної програми - «(вне процедур)» з рядком."""
        self.assertEqual(lines_with(F_WAREHOUSE, "Константы.ОсновнойСклад"), [21])
        text = self.run_tool("find_object_references", object_type="Константа", object_name="ОсновнойСклад")
        self.assertIn("## Код (2 строк в 2 процедурах, 2 модулях)", text)
        self.assertIn("- **Справочник.Склады / МодульОбъекта**\n   - (вне процедур): стр. 21", text)
        line = lines_with(F_ORDER, "Константы.ОсновнойСклад")[0]
        self.assertIn(f"- **Документ.ЗаказКлиента / МодульОбъекта**\n   - ОбработкаЗаполнения: стр. {line}", text)


# ============================================================================ пакет A: один обробник у двох формах
class SameHandlerTwoFormsTest(_Base):
    """ПриОткрытии є і в ФормаЭлемента, і в ФормаСписка Справочник.Номенклатура: інструменти не зливають їх."""

    ELEM = ("МодульФормы_ФормаЭлемента", F_ITEM_FORM, 8, 11)
    LIST = ("МодульФормы_ФормаСписка", F_ITEM_LIST_FORM, 3, 6)

    def test_find_in_object_shows_both(self):
        """З об'єктом без module_name - обидві процедури, кожна зі своїм файлом, рядками і кодом."""
        text = self.run_tool("find_procedure_code", object_type="Справочник", object_name="Номенклатура",
                             procedure_name="ПриОткрытии")
        self.assertIn("Найдено: 2 совпадений для 'ПриОткрытии'", text)
        self.assertIn("Имя встречается в нескольких модулях - для одного модуля передайте module_name.", text)
        res = blocks(text, "=" * 60)
        self.assertEqual(len(res), 2)
        by_module = {re.search(r"Модуль: (\S+)", b).group(1): b for b in res}
        for module, rel, lo, hi in (self.ELEM, self.LIST):
            self.assertIn(f"Файл: {rel}, строки {lo}-{hi}", by_module[module])
            self.assertEqual(code_block(by_module[module]), file_range(rel, lo, hi))

    def test_module_name_selects_one(self):
        """module_name форми списку - лише її процедура."""
        module, rel, lo, hi = self.LIST
        text = self.run_tool("find_procedure_code", object_type="Справочник", object_name="Номенклатура",
                             procedure_name="ПриОткрытии", module_name=module)
        self.assertIn("Найдено: 1 совпадений", text)
        self.assertEqual(code_block(text), file_range(rel, lo, hi))
        self.assertNotIn("ОбновитьЗаголовок", text)

    def test_find_anywhere_lists_both_places(self):
        """Без об'єкта - два місця з готовими викликами з module_name."""
        text = self.run_tool("find_procedure_code", procedure_name="ПриОткрытии")
        self.assertIn("Процедура/функция 'ПриОткрытии' - мест: 2 - укажите объект и модуль:", text)
        for module, *_ in (self.ELEM, self.LIST):
            self.assertIn(f'find_procedure_code(object_type="Справочник", object_name="Номенклатура", '
                          f'procedure_name="ПриОткрытии", module_name="{module}")', text)

    def test_search_procedures_direct_two_exact(self):
        """search_procedures_direct: два точні збіги - з різних модулів форм, із власними рядками."""
        text = self.run_tool("search_procedures_direct", query="ПриОткрытии")
        self.assertIn("(по имени: 2)", text)
        exact = re.findall(r"Результат \d+ \(точное совпадение имени\)\n=+\n📦 Объект: Справочник\.Номенклатура\n"
                           r"📄 Модуль: (\S+)\n[\s\S]*?📍 Строки: (\d+)-(\d+)", text)
        self.assertEqual(sorted(exact), sorted((m, str(lo), str(hi)) for m, _, lo, hi in (self.ELEM, self.LIST)))

    def test_calls_per_form_module(self):
        """analyze_procedure_calls: без module_name - просить уточнити (обидва модулі); з module_name - граф
        саме цієї процедури (ФормаЭлемента викликає ОбновитьЗаголовок, ФормаСписка - нічого з модуля)."""
        ask = self.run_tool("analyze_procedure_calls", object_type="Справочник", object_name="Номенклатура",
                            procedure_name="ПриОткрытии", direction="callees")
        self.assertIn("Процедура 'ПриОткрытии' есть в нескольких модулях Справочник.Номенклатура: "
                      "МодульФормы_ФормаСписка, МодульФормы_ФормаЭлемента.", ask)
        elem = self.run_tool("analyze_procedure_calls", object_type="Справочник", object_name="Номенклатура",
                             procedure_name="ПриОткрытии", direction="callees", module_name=self.ELEM[0])
        self.assertIn("Справочник.Номенклатура.МодульФормы_ФормаЭлемента.ПриОткрытии (стр. 8-11, объявл. 9)", elem)
        self.assertIn("→ Справочник.Номенклатура.МодульФормы_ФормаЭлемента.ОбновитьЗаголовок", elem)
        lst = self.run_tool("analyze_procedure_calls", object_type="Справочник", object_name="Номенклатура",
                            procedure_name="ПриОткрытии", direction="callees", module_name=self.LIST[0])
        self.assertIn("Справочник.Номенклатура.МодульФормы_ФормаСписка.ПриОткрытии (стр. 3-6, объявл. 4)", lst)
        self.assertIn("Вызывает (0 вызовов, глубина 1)", lst)

    def test_form_structure_of_list_form(self):
        """get_form_structure ФормаСписка: подія ПриОткрытии, обробник елемента, реквізити, модуль форми."""
        text = self.run_tool("get_form_structure", object_type="Справочник", object_name="Номенклатура",
                             form_name="ФормаСписка")
        self.assertIn("Модуль: МодульФормы_ФормаСписка", text)
        self.assertIn("## События формы (1)\n- ПриОткрытии → ПриОткрытии", text)
        self.assertIn("- ПолеВвода **ОтборАртикул** [ОтборАртикул]: ПриИзменении → ОтборАртикулПриИзменении", text)
        self.assertIn("- Список: DynamicList (основной)", text)
        self.assertNotIn("нет в модуле", text)


if __name__ == "__main__":
    unittest.main()
