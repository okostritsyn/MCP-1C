# -*- coding: utf-8 -*-
"""Інтеграційні тести етапу 3: інструменти об'єктів конфігурації на фікстурі TestConf.

search_1c_objects, list_metadata_objects, get_object_metadata, search_by_structure, search_by_relationship,
find_object_references, list_object_modules, diagnose_database, get_object_xml, get_template_structure,
get_form_structure, get_object_help, search_help.

Для кожного інструмента - кожен параметр хоча б раз, основний сценарій з конкретними перевірками за файлами
фікстури, «не знайдено» / неправильний тип / неправильний аргумент (зрозуміле повідомлення без винятку) і маркери
обрізання там, де вони є. Порядок семантичної видачі не перевіряється (корпус малий - оцінки шумні): лише блоки
збігу за іменем і наявність/відсутність.

Тести з коментарем «# раніше (виправлено): ...» - регресійні: знайдені недоліки, вже виправлені.
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integration_base import FIXTURE_CONF, call  # noqa: E402

BAD_MARKERS = ("[isError]", "Traceback (most recent call last)", "❌ Ошибка")

# Усі 20 об'єктів фікстури (Configuration.xml)
ALL_OBJECTS = {
    "Справочник.Номенклатура", "Справочник.Номенклатура_old", "Справочник.Контрагенты", "Справочник.Склады",
    "Справочник.ДоговорыКонтрагентов",
    "Документ.ЗаказКлиента", "РегистрСведений.ЦеныНоменклатуры", "РегистрНакопления.ОстаткиТоваров",
    "Перечисление.СтатусыЗаказов", "Константа.ОсновнойСклад", "Константа.СтрокаСоединенияSQL",
    "ОбщийМодуль.ОбщегоНазначения", "ОбщийМодуль.РаботаСSQL", "Отчет.АнализПродаж", "Обработка.ПечатьЭтикеток",
    "ПодпискаНаСобытие.ЗаказКлиентаПередЗаписью", "РегламентноеЗадание.СинхронизацияОстатков", "Язык.Русский",
    "Язык.Украинский", "Интерфейс.Основной",
}


def line_of(lines: list, fragment: str) -> int:
    """Номер (від 1) першого рядка файла фікстури з фрагментом."""
    return next(i for i, l in enumerate(lines, 1) if fragment in l)


def fixture_lines(rel: str) -> list:
    """Рядки файла фікстури так, як їх нумерують інструменти (utf-8-sig, розбиття за \\n)."""
    return (FIXTURE_CONF / rel).read_text(encoding="utf-8-sig").split("\n")


class ToolTestCase(unittest.TestCase):
    """Спільні перевірки відповіді інструмента."""

    def call_ok(self, tool: str, **args) -> str:
        """Виклик без помилки інструмента, traceback і «❌ Ошибка»; відповідь не порожня."""
        text = call(tool, **args)
        self.assertTrue(text.strip(), f"{tool}: порожня відповідь")
        for marker in BAD_MARKERS:
            self.assertNotIn(marker, text, f"{tool}({args}): {text[:800]}")
        return text

    def assertValidationError(self, text: str, param: str):
        """Неправильне значення параметра відхиляє схема MCP: помилка інструмента з іменем параметра, без traceback."""
        self.assertTrue(text.startswith("[isError]"), text[:300])
        self.assertIn(param, text)
        self.assertNotIn("Traceback (most recent call last)", text)


# ============================================================================ search_1c_objects
def search_blocks(text: str) -> list:
    """Блоки видачі search_1c_objects: [(пояснення збігу, "Тип.Имя", текст блоку)] у порядку видачі."""
    out = []
    for m in re.finditer(r"Результат \d+ \(([^\n]*)\)\nОбъект: (\S+)\n(.*?)(?=\n=====|\Z)", text, re.S):
        out.append((m.group(1), m.group(2), m.group(3)))
    return out


class SearchObjectsTest(ToolTestCase):
    """search_1c_objects: збіг за іменем/синонімом, копії, фільтр типу, limit, виключені типи."""

    def test_exact_name_first_copy_marked_after_original(self):
        """Точний збіг імені - перший блок з модулями і позначкою довідки; копія _old - одразу після оригіналу."""
        text = self.call_ok("search_1c_objects", query="Номенклатура")
        self.assertIn("(по имени/синониму: 2)", text)
        blocks = search_blocks(text)
        self.assertEqual(blocks[0][:2], ("точное совпадение имени", "Справочник.Номенклатура"))
        body = blocks[0][2]
        self.assertIn("Всего строк кода: 165", body)
        for module in ("МодульМенеджера (37 строк)", "МодульОбъекта (48 строк)",
                       "МодульФормы_ФормаСписка (33 строк)", "МодульФормы_ФормаЭлемента (47 строк)"):
            self.assertIn(module, body)
        self.assertIn("📖 «Справочник содержит перечень товаров и услуг", body)
        self.assertEqual(blocks[1][:2], ("имя/синоним начинается с запроса", "Справочник.Номенклатура_old"))
        self.assertIn("Копия: Справочник.Номенклатура (", blocks[1][2])
        self.assertNotIn("Совпадений по имени/синониму нет", text)

    def test_exclude_copies(self):
        """exclude_copies=True - копії Номенклатура_old немає ні в збігах за іменем, ні в семантиці."""
        text = self.call_ok("search_1c_objects", query="Номенклатура", exclude_copies=True)
        self.assertIn("(по имени/синониму: 1)", text)
        self.assertNotIn("Номенклатура_old", text)
        self.assertNotIn("Копия:", text)
        self.assertEqual(search_blocks(text)[0][1], "Справочник.Номенклатура")

    def test_object_type_filter(self):
        """object_type - у видачі лише об'єкти цього типу, не більше limit."""
        text = self.call_ok("search_1c_objects", query="номенклатура", object_type="РегистрСведений", limit=2)
        names = [b[1] for b in search_blocks(text)]
        self.assertIn("РегистрСведений.ЦеныНоменклатуры", names)
        self.assertLessEqual(len(names), 2)
        self.assertTrue(all(n.startswith("РегистрСведений.") for n in names), names)

    def test_limit_truncates(self):
        """limit=1 - рівно один результат (збіг синоніма «Цены номенклатуры» за початком)."""
        text = self.call_ok("search_1c_objects", query="Цены", limit=1)
        self.assertIn("Найдено объектов: 1 (по имени/синониму: 1)", text)
        blocks = search_blocks(text)
        self.assertEqual([b[:2] for b in blocks],
                         [("имя/синоним начинается с запроса", "РегистрСведений.ЦеныНоменклатуры")])

    def test_excluded_types_need_explicit_type(self):
        """Мови й інтерфейси без object_type не шукаються; з object_type="Язык" - точний збіг першим, далі лише мови;
        з object_type="Интерфейс" - інтерфейс (за початком імені)."""
        text = self.call_ok("search_1c_objects", query="Русский")
        self.assertNotIn("Язык.", text)
        text = self.call_ok("search_1c_objects", query="Основной")
        self.assertIn("Константа.ОсновнойСклад", text)
        self.assertNotIn("Интерфейс.", text)
        text = self.call_ok("search_1c_objects", query="Основной", object_type="Интерфейс")
        self.assertEqual([b[1] for b in search_blocks(text)], ["Интерфейс.Основной"])
        text = self.call_ok("search_1c_objects", query="Русский", object_type="Язык")
        blocks = search_blocks(text)
        self.assertEqual(blocks[0][:2], ("точное совпадение имени", "Язык.Русский"))
        self.assertEqual({b[1] for b in blocks}, {"Язык.Русский", "Язык.Украинский"})

    def test_no_name_match_hints_search_help(self):
        """Немає збігу за іменем - підказка шукати бізнес-опис у довідці."""
        text = self.call_ok("search_1c_objects", query="ЗзЗнеизвестныйОбъектЖжЖ", object_type="Справочник")
        self.assertNotIn("по имени/синониму:", text)
        self.assertIn('search_help("ЗзЗнеизвестныйОбъектЖжЖ")', text)

    def test_unknown_type_is_error(self):
        """Аудит API 09.12, п.1: неіснуючий тип - помилка з переліком допустимих, а не «ничего не найдено»
        (агент робив висновок «такого немає»); синоніми типу (множина, англійське, «ё») - як канонічне ім'я."""
        text = self.call_ok("search_1c_objects", query="Номенклатура", object_type="НетТакогоТипа")
        self.assertTrue(text.startswith("❌ Неизвестный тип объекта «НетТакогоТипа»"), text)
        self.assertNotIn("ничего не найдено", text)
        for alias in ("Справочники", "Catalog", "catalogs"):
            self.assertIn("Справочник.Номенклатура",
                          self.call_ok("search_1c_objects", query="Номенклатура", object_type=alias), alias)

    def test_exact_name_of_copy_ranked_first(self):
        """Точний збіг імені копії (запит «Номенклатура_old») - перший результат."""
        # раніше (виправлено): «Результат 3 (точное совпадение имени) Справочник.Номенклатура_old» - _copies_after_originals
        # переставляє копію після оригіналу, що прийшов із семантики (перед нею ЦеныНоменклатуры і Номенклатура)
        text = self.call_ok("search_1c_objects", query="Номенклатура_old")
        self.assertEqual(search_blocks(text)[0][:2], ("точное совпадение имени", "Справочник.Номенклатура_old"))

    def test_empty_query_rejected(self):
        """Порожній запит - зрозуміле повідомлення, а не довільні об'єкти."""
        # раніше (виправлено): query="" повертає 5 семантичних «результатів» (ОстаткиТоваров, ОсновнойСклад, ...)
        text = call("search_1c_objects", query="")
        self.assertNotIn("Объект:", text)

    def test_zero_limit_not_reported_as_not_found(self):
        """limit=0 - не «ничего не найдено» (об'єкт існує), а повідомлення про неправильний limit."""
        # раніше (виправлено): «По запросу 'Номенклатура' ничего не найдено ... diagnose_database('Номенклатура')»
        text = call("search_1c_objects", query="Номенклатура", limit=0)
        self.assertNotIn("ничего не найдено", text)


# ============================================================================ list_metadata_objects
class ListMetadataObjectsTest(ToolTestCase):
    """list_metadata_objects: зведення за типами, перелік типу, name_filter, limit."""

    def test_summary_counts_by_type(self):
        """Без параметрів - 20 об'єктів, кількість за кожним типом як у фікстурі."""
        text = self.call_ok("list_metadata_objects")
        self.assertIn("Объектов в конфигурации: 20", text)
        rows = dict((t, int(n)) for t, n in re.findall(r"^\| (\S+) \| (\d+) \|$", text, re.M))
        expected = {}
        for full in ALL_OBJECTS:
            t = full.split(".")[0]
            expected[t] = expected.get(t, 0) + 1
        self.assertEqual(rows, expected)

    def test_objects_of_type(self):
        """object_type - перелік за абеткою з синонімом (якщо відрізняється) і кількістю модулів."""
        text = self.call_ok("list_metadata_objects", object_type="Справочник")
        self.assertIn("Справочник: 5 объект(ов)", text)
        items = re.findall(r"^- (.+)$", text, re.M)
        self.assertEqual(items, ["ДоговорыКонтрагентов — Договоры контрагентов", "Контрагенты (модулей: 1)",
                                 "Номенклатура (модулей: 4)", "Номенклатура_old — Номенклатура (старая) (модулей: 1)",
                                 "Склады (модулей: 1)"])

    def test_name_filter_case_insensitive(self):
        """name_filter без урахування регістру, з типом і без (у зведенні - і за синонімом)."""
        text = self.call_ok("list_metadata_objects", object_type="Справочник", name_filter="НОМЕНКЛАТ")
        self.assertIn("Справочник: 2 объект(ов) (фильтр: «НОМЕНКЛАТ»)", text)
        self.assertNotIn("Контрагенты", text)
        text = self.call_ok("list_metadata_objects", name_filter="номенклатур")
        self.assertIn("Объектов в конфигурации: 3 (фильтр: «номенклатур»)", text)
        self.assertIn("| Справочник | 2 |", text)
        self.assertIn("| РегистрСведений | 1 |", text)

    def test_limit_truncation_marker(self):
        """limit менший за кількість - «показано N» і «ещё M»; від'ємний limit обмежується до 1."""
        text = self.call_ok("list_metadata_objects", object_type="Справочник", limit=2)
        self.assertIn("Справочник: 5 объект(ов), показано 2", text)
        self.assertEqual(len(re.findall(r"^- ", text, re.M)), 2)
        self.assertIn("ещё 3", text)
        text = self.call_ok("list_metadata_objects", object_type="Справочник", limit=-5)
        self.assertIn("показано 1", text)

    def test_not_found(self):
        """Неіснуючий тип / фільтр без збігів - «❌» з поясненням."""
        # аудит API 09.12, п.1: невідомий тип - помилка з допустимими (не «не найдены»)
        text = self.call_ok("list_metadata_objects", object_type="НетТакогоТипа")
        self.assertTrue(text.startswith("❌ Неизвестный тип объекта «НетТакогоТипа»"), text)
        self.assertIn("Справочник", text)
        text = self.call_ok("list_metadata_objects", object_type="Справочник", name_filter="ззз")
        self.assertIn("по фильтру «ззз»", text)
        text = self.call_ok("list_metadata_objects", name_filter="ззз")
        self.assertTrue(text.startswith("❌ Объекты не найдены"), text)


# ============================================================================ get_object_metadata
class GetObjectMetadataTest(ToolTestCase):
    """get_object_metadata: структура об'єктів різних видів за фікстурою."""

    def test_catalog_attributes_from_fixture(self):
        """Справочник.Номенклатура: реквізити в порядку XML, типи, індекс/обов'язковість, ТЧ, модулі, довідка."""
        text = self.call_ok("get_object_metadata", object_type="Справочник", object_name="Номенклатура")
        xml = "\n".join(fixture_lines("Catalogs/Номенклатура.xml"))
        head = xml.split("<TabularSection")[0]
        xml_attrs = re.findall(r"<Attribute uuid[^>]*>\s*<Properties>\s*<Name>(\w+)</Name>", head)
        shown = re.findall(r"^\d+\. \*\*(\w+)\*\* \(", text.split("## 📊")[0], re.M)
        self.assertEqual(shown, xml_attrs)
        for line in ("**Артикул** (Артикул) — Строка [индекс; обязательное]",
                     "**ОсновнойПоставщик** (Основной поставщик) — Справочник.Контрагенты [индекс]",
                     "**Вес** (Вес, кг) — Число", "**Услуга** (Это услуга) — Логический",
                     "## 📝 Реквизиты (5)", "### 1. Штрихкоды", "**Штрихкод** (Штрихкод) — Строка [индекс]",
                     "**Коэффициент** (Коэффициент упаковки) — Число", "Основной справочник товаров",
                     "Уникальный артикул товара", "МодульФормы_ФормаЭлемента (47 строк)", "🌳 Иерархический",
                     'get_object_help("Справочник", "Номенклатура")', "`_Reference10`"):
            self.assertIn(line, text)

    def test_document_register_records_and_refs(self):
        """Документ.ЗаказКлиента: рухи по ОстаткиТоваров, посилання на Контрагенты/Склады/перелік, ТЧ Товары."""
        text = self.call_ok("get_object_metadata", object_type="Документ", object_name="ЗаказКлиента")
        for line in ("**Движения регистров:** РегистрНакопления.ОстаткиТоваров",
                     "**Контрагент** (Контрагент) — Справочник.Контрагенты [индекс; обязательное]",
                     "**Склад** (Склад) — Справочник.Склады [обязательное]",
                     "**Статус** (Статус) — Перечисление.СтатусыЗаказов", "### 1. Товары",
                     "**Номенклатура** (Номенклатура) — Справочник.Номенклатура [обязательное]",
                     "- Проведен", "МодульОбъекта (34 строк)"):
            self.assertIn(line, text)

    def test_registers(self):
        """Регістри: вид, періодичність, виміри/ресурси/реквізити з прапорцями."""
        text = self.call_ok("get_object_metadata", object_type="РегистрНакопления", object_name="ОстаткиТоваров")
        for line in ("**Тип регистра:** Остатки", "## 📐 Измерения (2)",
                     "**Номенклатура** (Номенклатура) — Справочник.Номенклатура [индекс]",
                     "**Склад** (Склад) — Справочник.Склады", "## 📈 Ресурсы (1)", "**Количество** (Количество) — Число"):
            self.assertIn(line, text)
        text = self.call_ok("get_object_metadata", object_type="РегистрСведений", object_name="ЦеныНоменклатуры")
        for line in ("**Периодичность:** День", "**Режим записи:** Независимый",
                     "— Справочник.Номенклатура [индекс; ведущее; основной отбор]", "**Цена** (Цена) — Число",
                     "## 📝 Реквизиты (1)"):
            self.assertIn(line, text)

    def test_enum_values_in_order(self):
        """Перечисление: значення в порядку конфігурації з _EnumOrder від 0."""
        text = self.call_ok("get_object_metadata", object_type="Перечисление", object_name="СтатусыЗаказов")
        self.assertIn("## 🔢 Значения (4)", text)
        rows = re.findall(r"^\| (\d+) \| (\w+) \|", text, re.M)
        self.assertEqual(rows, [("0", "Новый"), ("1", "ВРаботе"), ("2", "Выполнен"), ("3", "Отменен")])

    def test_other_kinds(self):
        """Загальний модуль, підписка, регламентне завдання, константа, звіт."""
        text = self.call_ok("get_object_metadata", object_type="ОбщийМодуль", object_name="ОбщегоНазначения")
        for line in ("**Серверный:** true", "**Глобальный:** false", "- Модуль (174 строк)"):
            self.assertIn(line, text)
        text = self.call_ok("get_object_metadata", object_type="ПодпискаНаСобытие",
                            object_name="ЗаказКлиентаПередЗаписью")
        for line in ("**Событие:** ПередЗаписью",
                     "**Обработчик:** ОбщийМодуль.ОбщегоНазначения.ЗаказКлиентаПередЗаписью",
                     "**Источники (1):**", "- Документ.ЗаказКлиента"):
            self.assertIn(line, text)
        text = self.call_ok("get_object_metadata", object_type="РегламентноеЗадание",
                            object_name="СинхронизацияОстатков")
        self.assertIn("**Обработчик:** ОбщийМодуль.РаботаСSQL.СинхронизацияОстатков", text)
        self.assertIn("**КоличествоПовторовПриАварийномЗавершении:** 3", text)
        text = self.call_ok("get_object_metadata", object_type="Константа", object_name="ОсновнойСклад")
        self.assertIn("**ОсновнойСклад** (Основной склад) — Справочник.Склады", text)
        text = self.call_ok("get_object_metadata", object_type="Отчет", object_name="АнализПродаж")
        self.assertIn("## 🧾 Макеты (1)", text)
        self.assertIn("ОсновнаяСхемаКомпоновкиДанных (схема компоновки данных)", text)

    def test_not_found_and_wrong_type(self):
        """Неіснуюче ім'я або існуюче ім'я з чужим типом - «❌ ... не найден»."""
        text = self.call_ok("get_object_metadata", object_type="Справочник", object_name="Нет")
        self.assertEqual(text.strip(), "❌ Объект Справочник.Нет не найден в базе данных")
        text = self.call_ok("get_object_metadata", object_type="Документ", object_name="Номенклатура")
        self.assertIn("❌ Объект Документ.Номенклатура не найден", text)

    def test_copy_marked_like_in_search(self):
        """Копія Номенклатура_old позначена як копія Справочник.Номенклатура (як у search_1c_objects)."""
        # раніше (виправлено): get_object_metadata("Справочник", "Номенклатура_old") про копію не каже нічого (лише коментар
        # з XML «Копия справочника Номенклатура до переделки»), search_1c_objects - «Копия: Справочник.Номенклатура»
        text = self.call_ok("get_object_metadata", object_type="Справочник", object_name="Номенклатура_old")
        self.assertRegex(text, r"[Кк]опия:?[^\n]*Справочник\.Номенклатура(?!_)")

    def test_help_line_languages_and_forms(self):
        """Рядок довідки: обсяг сторінки основною мовою (ru), усі мови, форми з довідкою; назначение - ru."""
        text = self.call_ok("get_object_metadata", object_type="Справочник", object_name="Номенклатура")
        line = next(l for l in text.split("\n") if l.startswith("**📖 Справка:**"))
        self.assertRegex(line, r"^\*\*📖 Справка:\*\* \d+ символов, языки ru/uk, формы со справкой: ФормаЭлемента → "
                               r'`get_object_help\("Справочник", "Номенклатура"\)`$')
        ru_size = int(re.search(r"(\d+) символов", line).group(1))
        page = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура")
        self.assertIn("**Назначение (справка):** Справочник содержит перечень товаров и услуг", text)
        self.assertLess(ru_size, len(page))  # лише текст ru-сторінки, без uk і форми
        self.assertNotIn("Довідник", text)

    def test_standard_attributes_by_properties(self):
        """Повний блок <StandardAttributes> у XML (з Owner, як вивантажує 1С) - стандартні реквізити за властивостями:
        ієрархія груп - Родитель і ЭтоГруппа, власників немає - без Владелец."""
        text = self.call_ok("get_object_metadata", object_type="Справочник", object_name="Номенклатура")
        std = re.findall(r"^- (\S+)$", text.split("## ⚙️ Стандартные реквизиты")[1].split("\n## ")[0], re.M)
        self.assertIn("Родитель", std)
        self.assertIn("ЭтоГруппа", std)
        self.assertNotIn("Владелец", std)
        self.assertEqual(len(std), 8)

    def test_owned_catalog(self):
        """Підпорядкований довідник: «Владельцы», стандартний реквізит Владелец, колонка SQL, позначка підпорядкування."""
        text = self.call_ok("get_object_metadata", object_type="Справочник", object_name="ДоговорыКонтрагентов")
        self.assertIn("**Комментарий:** Договоры с покупателями и поставщиками", text)
        self.assertIn("## 🔗 Связи\n\n**Владельцы:** Справочник.Контрагенты", text)
        self.assertIn("- `_Reference90` — основная, код типа 90", text)
        std = text.split("## ⚙️ Стандартные реквизиты (7)")[1].split("##")[0]
        self.assertIn("- Владелец", std)
        self.assertNotIn("- Родитель", std)  # неієрархічний
        self.assertIn("1. **ДатаДоговора** (Дата договора) — Дата/Время · `_Fld91`", text)
        self.assertIn("👤 Подчинён владельцу", text)
        # у довідника-власника немає ні владельців, ні позначки підпорядкування
        text = self.call_ok("get_object_metadata", object_type="Справочник", object_name="Контрагенты")
        self.assertNotIn("**Владельцы:**", text)
        self.assertNotIn("Подчинён владельцу", text)

    def test_based_on(self):
        """Документ з BasedOn: «Основан на» поряд з рухами регістрів."""
        text = self.call_ok("get_object_metadata", object_type="Документ", object_name="ЗаказКлиента")
        self.assertIn("**Основан на:** Справочник.Контрагенты\n**Движения регистров:** РегистрНакопления.ОстаткиТоваров",
                      text)


    def test_interface_menu_items(self):
        """Интерфейс.Основной: пункти меню з Interface.bin - шлях «панель / підменю / пункт» і ціль (команда об'єкта,
        конкретна форма, процедура загального модуля); роздільник пропущено; заголовок порожній - синонім команди,
        у процедури - з перевизначення елемента."""
        text = self.call_ok("get_object_metadata", object_type="Интерфейс", object_name="Основной")
        self.assertTrue(text.startswith("# 📦 Интерфейс.Основной\n\n**Синоним:** Основной интерфейс\n"), text)
        menu = text.split("## 🧭 Меню и панели (3 пунктов)\n\n")[1]
        self.assertEqual(re.findall(r"^- (.+)$", menu, re.M), [
            "Главное меню / Сервис / Печать этикеток → Обработка.ПечатьЭтикеток: Открыть обработку",
            "Главное меню / Сервис / Номенклатура → Справочник.Номенклатура: Открыть список (форма ФормаСписка)",
            "Главное меню / Сервис / Проверка сообщений → процедура СообщитьПользователю "
            "(ОбщийМодуль.ОбщегоНазначения)"])
        # процедура з меню є в модулі (ім'я - з Interface.bin, модуль - за uuid з ConfigDumpInfo)
        self.assertTrue(any(l.startswith("Процедура СообщитьПользователю(")
                            for l in fixture_lines("CommonModules/ОбщегоНазначения/Ext/Module.bsl")))

    def test_menu_only_for_interface(self):
        """Розділ меню - лише в об'єкта виду Интерфейс."""
        text = self.call_ok("get_object_metadata", object_type="Обработка", object_name="ПечатьЭтикеток")
        self.assertNotIn("🧭 Меню", text)


# ============================================================================ search_by_structure
def structure_objects(text: str) -> list:
    """«Тип.Имя» знайдених об'єктів search_by_structure / search_by_relationship у порядку видачі."""
    return re.findall(r"^\d+\. \S+ \*\*([^*]+)\*\*", text, re.M)


def structure_block(text: str, name: str) -> str:
    """Блок одного об'єкта у видачі search_by_structure."""
    m = re.search(rf"^\d+\. \S+ \*\*{re.escape(name)}\*\*.*?(?=^\d+\. |\Z)", text, re.M | re.S)
    return m.group(0) if m else ""


class SearchByStructureTest(ToolTestCase):
    """search_by_structure: ім'я/тип реквізиту, ТЧ, індексування, search_in, object_type, limit."""

    def test_attribute_name(self):
        """«Артикул» - Номенклатура (індекс, обов'язкове) і копія _old (без індексу)."""
        text = self.call_ok("search_by_structure", attribute_name="Артикул")
        self.assertIn('Найдено 2 объект(ов) по критериям: имя содержит "Артикул"', text)
        self.assertEqual(set(structure_objects(text)), {"Справочник.Номенклатура", "Справочник.Номенклатура_old"})
        self.assertIn("Реквизит: **Артикул** — Строка [индекс; обязательное]",
                      structure_block(text, "Справочник.Номенклатура"))
        old = structure_block(text, "Справочник.Номенклатура_old")
        self.assertIn("Реквизит: **Артикул** — Строка", old)
        self.assertNotIn("[индекс", old)

    def test_attribute_type_and_object_type(self):
        """Тип «Справочник.Контрагенты» - ЗаказКлиента.Контрагент і Номенклатура.ОсновнойПоставщик; object_type."""
        text = self.call_ok("search_by_structure", attribute_type="Справочник.Контрагенты")
        self.assertEqual(set(structure_objects(text)), {"Документ.ЗаказКлиента", "Справочник.Номенклатура"})
        self.assertIn("Реквизит: **Контрагент** — Справочник.Контрагенты",
                      structure_block(text, "Документ.ЗаказКлиента"))
        self.assertIn("**ОсновнойПоставщик (Основной поставщик)** — Справочник.Контрагенты",
                      structure_block(text, "Справочник.Номенклатура"))
        text = self.call_ok("search_by_structure", attribute_type="Справочник.Контрагенты", object_type="Документ")
        self.assertEqual(structure_objects(text), ["Документ.ЗаказКлиента"])

    def test_indexed_sorted_by_count(self):
        """indexed=True без інших критеріїв - 5 об'єктів, першою Номенклатура з 3 індексованими полями (з ТЧ)."""
        text = self.call_ok("search_by_structure", indexed=True)
        names = structure_objects(text)
        self.assertEqual(set(names), {"Справочник.Номенклатура", "РегистрНакопления.ОстаткиТоваров",
                                      "Документ.ЗаказКлиента", "Справочник.Контрагенты",
                                      "РегистрСведений.ЦеныНоменклатуры"})
        self.assertEqual(names[0], "Справочник.Номенклатура")
        block = structure_block(text, "Справочник.Номенклатура")
        self.assertIn("индексируемых полей: 3", block)
        self.assertIn("ТЧ Штрихкоды → Реквизит: **Штрихкод** — Строка [индекс]", block)
        self.assertNotIn("Вес", block)

    def test_indexed_limit_marker(self):
        """limit менший за кількість - «(показано N)» і рівно N об'єктів."""
        text = self.call_ok("search_by_structure", indexed=True, limit=2)
        self.assertIn("Найдено 5 объект(ов) по критериям: индексируемые поля (показано 2)", text)
        self.assertEqual(len(structure_objects(text)), 2)
        text = self.call_ok("search_by_structure", attribute_name="Номенклатура", limit=1)
        self.assertIn("(показано 1)", text)
        self.assertEqual(len(structure_objects(text)), 1)

    def test_not_indexed(self):
        """indexed=False - лише неіндексовані поля; разом з attribute_name - тільки копія _old."""
        text = self.call_ok("search_by_structure", indexed=False, object_type="Справочник")
        self.assertEqual(len(structure_objects(text)), 5)
        self.assertIn("**ДатаДоговора (Дата договора)** — Дата/Время",
                      structure_block(text, "Справочник.ДоговорыКонтрагентов"))
        block = structure_block(text, "Справочник.Номенклатура")
        self.assertIn("**Вес (Вес, кг)** — Число", block)
        self.assertNotIn("Артикул", block)
        text = self.call_ok("search_by_structure", attribute_name="артикул", indexed=False)
        self.assertEqual(structure_objects(text), ["Справочник.Номенклатура_old"])

    def test_search_in(self):
        """search_in обмежує місце пошуку: виміри, ресурси, реквізити ТЧ, реквізити шапки."""
        text = self.call_ok("search_by_structure", attribute_name="Номенклатура", search_in="dimensions")
        self.assertEqual(set(structure_objects(text)),
                         {"РегистрНакопления.ОстаткиТоваров", "РегистрСведений.ЦеныНоменклатуры"})
        text = self.call_ok("search_by_structure", attribute_name="Количество", search_in="resources")
        self.assertEqual(structure_objects(text), ["РегистрНакопления.ОстаткиТоваров"])
        self.assertIn("Ресурс: **Количество** — Число", text)
        text = self.call_ok("search_by_structure", attribute_name="Штрихкод", search_in="tabular_sections")
        self.assertEqual(structure_objects(text), ["Справочник.Номенклатура"])
        self.assertIn("ТЧ Штрихкоды → Реквизит: **Штрихкод**", text)
        text = self.call_ok("search_by_structure", attribute_name="Штрихкод", search_in="attributes")
        self.assertTrue(text.startswith("❌ Объекты не найдены"), text)
        text = self.call_ok("search_by_structure", attribute_name="Номенклатура", search_in="attributes")
        self.assertEqual(structure_objects(text), ["Обработка.ПечатьЭтикеток"])

    def test_no_criteria_and_not_found(self):
        """Без критеріїв - підказка, які критерії є; без збігів - «❌ Объекты не найдены»."""
        text = self.call_ok("search_by_structure")
        self.assertIn("❌ Укажите хотя бы один критерий поиска", text)
        text = self.call_ok("search_by_structure", attribute_name="ЗззНет")
        self.assertIn('❌ Объекты не найдены по критериям: имя содержит "ЗззНет"', text)

    def test_invalid_search_in(self):
        """Неправильний search_in відхиляє схема."""
        self.assertValidationError(call("search_by_structure", attribute_name="Артикул", search_in="bogus"),
                                   "search_in")

    def test_tabular_section_name_alone(self):
        """tabular_section_name без інших критеріїв - лише об'єкти з такою ТЧ (Штрихкоды є тільки в Номенклатуре)."""
        # раніше (виправлено): «Найдено 10 объект(ов) по критериям: табличная часть "Штрих"» - без attribute_name усі
        # реквізити/виміри/ресурси всіх об'єктів підходять (фільтр ТЧ не обмежує видачу)
        text = self.call_ok("search_by_structure", tabular_section_name="Штрих")
        self.assertEqual(structure_objects(text), ["Справочник.Номенклатура"])

    def test_tabular_section_name_with_attribute(self):
        """ТЧ «Товары» + реквізит «Номенклатура» - лише ЗаказКлиента (реквізит у ТЧ Товары)."""
        # раніше (виправлено): 4 об'єкти - ще ОстаткиТоваров/ЦеныНоменклатуры (вимір) і ПечатьЭтикеток (реквізит шапки),
        # у яких ТЧ «Товары» немає
        text = self.call_ok("search_by_structure", tabular_section_name="Товары", attribute_name="Номенклатура")
        self.assertEqual(structure_objects(text), ["Документ.ЗаказКлиента"])


# ============================================================================ search_by_relationship
class SearchByRelationshipTest(ToolTestCase):
    """search_by_relationship: рухи регістрів, any, object_type, limit, власники/підстави (у фікстурі немає)."""

    def test_register_records_short_and_full_name(self):
        """Рухи по ОстаткиТоваров робить лише ЗаказКлиента - і за коротким, і за повним ім'ям."""
        for target in ("ОстаткиТоваров", "РегистрНакопления.ОстаткиТоваров"):
            text = self.call_ok("search_by_relationship", relationship_type="register_records", target_object=target)
            self.assertIn(f'Найдено 1 объект(ов) с движениями по регистру "{target}"', text)
            self.assertEqual(structure_objects(text), ["Документ.ЗаказКлиента"])
            self.assertIn("**Движения:** РегистрНакопления.ОстаткиТоваров", text)
            self.assertIn("Строк кода: 34", text)

    def test_any_and_object_type_filter(self):
        """any - той самий документ; object_type=Документ + limit=1 - знайдено; object_type=Справочник - ні."""
        text = self.call_ok("search_by_relationship", relationship_type="any", target_object="ОстаткиТоваров")
        self.assertEqual(structure_objects(text), ["Документ.ЗаказКлиента"])
        text = self.call_ok("search_by_relationship", relationship_type="register_records",
                            target_object="ОстаткиТоваров", object_type="Документ", limit=1)
        self.assertEqual(structure_objects(text), ["Документ.ЗаказКлиента"])
        text = self.call_ok("search_by_relationship", relationship_type="any", target_object="ОстаткиТоваров",
                            object_type="Справочник")
        self.assertTrue(text.startswith("❌ Объекты не найдены"), text)

    def test_owners(self):
        """owners - підпорядкований довідник (Owners у XML); коротке і повне ім'я власника; object_type обмежує."""
        for target in ("Контрагенты", "Справочник.Контрагенты"):
            text = self.call_ok("search_by_relationship", relationship_type="owners", target_object=target)
            self.assertIn(f'Найдено 1 объект(ов) с владельцем "{target}"', text)
            self.assertEqual(structure_objects(text), ["Справочник.ДоговорыКонтрагентов"])
            self.assertIn("- **Владельцы:** Справочник.Контрагенты", text)
        text = self.call_ok("search_by_relationship", relationship_type="owners", target_object="Контрагенты",
                            object_type="Документ")
        self.assertIn('❌ Объекты не найдены с владельцем "Контрагенты"', text)
        # власником ДоговорыКонтрагентов є лише Контрагенты
        text = self.call_ok("search_by_relationship", relationship_type="owners", target_object="Номенклатура")
        self.assertIn('❌ Объекты не найдены с владельцем "Номенклатура"', text)

    def test_based_on(self):
        """based_on - документ з BasedOn (ввод на основании) - зі своїми рухами в блоці зв'язків."""
        text = self.call_ok("search_by_relationship", relationship_type="based_on", target_object="Контрагенты")
        self.assertIn('Найдено 1 объект(ов) с основанием "Контрагенты"', text)
        self.assertEqual(structure_objects(text), ["Документ.ЗаказКлиента"])
        self.assertIn("- **Основан на:** Справочник.Контрагенты", text)
        self.assertIn("- **Движения:** РегистрНакопления.ОстаткиТоваров", text)
        text = self.call_ok("search_by_relationship", relationship_type="based_on", target_object="Склады")
        self.assertIn('❌ Объекты не найдены с основанием "Склады"', text)

    def test_any_combines_owner_and_based_on(self):
        """any - і підпорядкований довідник, і документ на основании, кожен зі своїм видом зв'язку."""
        text = self.call_ok("search_by_relationship", relationship_type="any", target_object="Контрагенты")
        self.assertIn('Найдено 2 объект(ов) с связями с "Контрагенты"', text)
        self.assertEqual(sorted(structure_objects(text)),
                         ["Документ.ЗаказКлиента", "Справочник.ДоговорыКонтрагентов"])

    def test_unknown_target_and_invalid_type(self):
        """Неіснуючий регістр - «❌» з підказками; неправильний relationship_type відхиляє схема."""
        text = self.call_ok("search_by_relationship", relationship_type="register_records", target_object="ЗззНет")
        self.assertIn('❌ Объекты не найдены с движениями по регистру "ЗззНет"', text)
        self.assertValidationError(call("search_by_relationship", relationship_type="wrong",
                                        target_object="ОстаткиТоваров"), "relationship_type")

    def test_zero_limit_not_reported_as_not_found(self):
        """limit=0 - не «не найдены» (ЗаказКлиента рухи робить), а повідомлення про limit."""
        # раніше (виправлено): «❌ Объекты не найдены с движениями по регистру "ОстаткиТоваров"» з порадою перевірити написання
        text = call("search_by_relationship", relationship_type="register_records", target_object="ОстаткиТоваров",
                    limit=0)
        self.assertNotIn("не найдены", text)


# ============================================================================ find_object_references
REF_RE = r"(?:Справочники?|Catalogs?)\.Номенклатура\b"


class FindObjectReferencesTest(ToolTestCase):
    """find_object_references: метадані, код з номерами рядків, SQL, include_code, limit/offset."""

    META_NOMENKLATURA = [
        "- **Документ.ЗаказКлиента**: ТЧ Товары → реквизит Номенклатура",
        # Звичайна форма ФормаОбычная (Form.bin): тип зв'язаного значення ТабличногоПоля Товары
        # (ім'я - із запису {14,"Товары"} елемента, а не заголовок вікна «Форма») і колонка Товар
        "- **Обработка.ПечатьЭтикеток**: Форма ФормаОбычная → реквизит/поле Товары, "
        "Форма ФормаОбычная → реквизит/поле Товар, Реквизит Номенклатура",
        "- **Отчет.АнализПродаж**: СКД ОсновнаяСхемаКомпоновкиДанных → поле Номенклатура",
        "- **РегистрНакопления.ОстаткиТоваров**: Измерение Номенклатура",
        "- **РегистрСведений.ЦеныНоменклатуры**: Измерение Номенклатура",
        "- **Справочник.Номенклатура**: Форма ФормаЭлемента → реквизит/поле Объект",
    ]

    def test_metadata_code_and_sql(self):
        """Справочник.Номенклатура: 8 посилань у метаданих, 6 рядків коду з номерами, як у файлах фікстури, SQL."""
        text = self.call_ok("find_object_references", object_type="Справочник", object_name="Номенклатура")
        self.assertIn("## Метаданные (8 ссылок в 6 объектах)", text)
        meta = re.findall(r"^- \*\*.+$", text.split("## Метаданные")[1].split("## Код")[0], re.M)
        self.assertEqual(meta, self.META_NOMENKLATURA)
        self.assertIn("## Код (6 строк в 5 процедурах, 4 модулях)", text)
        refs = {  # процедура -> (файл фікстури, рядки)
            "СформироватьЭтикетки": ("DataProcessors/ПечатьЭтикеток/Ext/ObjectModule.bsl", (14, 18)),
            "НоменклатураНачалоВыбора": ("DataProcessors/ПечатьЭтикеток/Forms/Форма/Ext/Form/Module.bsl", (16,)),
            "ПроверитьУникальностьАртикула": ("Catalogs/Номенклатура/Ext/ObjectModule.bsl", (33,)),
            "ПриСозданииНаСервере": ("Catalogs/Номенклатура/Forms/ФормаЭлемента/Ext/Form/Module.bsl", (5,)),
            "ЗаполнитьЦенуНаСервере": ("Catalogs/Номенклатура/Forms/ФормаЭлемента/Ext/Form/Module.bsl", (38,)),
        }
        for proc, (rel, nums) in refs.items():
            self.assertIn(f"   - {proc}: стр. {', '.join(map(str, nums))}", text)
            lines = fixture_lines(rel)
            for n in nums:
                self.assertRegex(lines[n - 1], re.compile(REF_RE, re.I), f"{rel}:{n}")
        self.assertIn("**Справочник.Номенклатура / МодульОбъекта** (сам объект)", text)
        self.assertIn("представление Справочник_Номенклатура (над таблицей _Reference10)", text)
        self.assertIn("читает (2): usp_SyncStock, usp_UpdateStock", text)

    def test_include_code_false(self):
        """include_code=False - лише метадані, без коду і SQL."""
        text = self.call_ok("find_object_references", object_type="Справочник", object_name="Номенклатура",
                            include_code=False)
        self.assertEqual(re.findall(r"^- \*\*.+$", text.split("## Метаданные")[1], re.M), self.META_NOMENKLATURA)
        self.assertNotIn("## Код", text)
        self.assertNotIn("SQL-объекты", text)

    def test_limit_offset_paging(self):
        """limit/offset - сторінки процедур з маркером наступної сторінки; повний лічильник завжди."""
        text = self.call_ok("find_object_references", object_type="Справочник", object_name="Номенклатура", limit=2)
        self.assertIn("## Код (6 строк в 5 процедурах, 4 модулях)", text)
        self.assertIn("Показаны процедуры 1-2 из 5.", text)
        self.assertIn("СформироватьЭтикетки: стр. 14, 18", text)
        self.assertNotIn("ПроверитьУникальностьАртикула", text)
        self.assertIn("… ещё 3 процедур: find_object_references(..., offset=2)", text)
        text = self.call_ok("find_object_references", object_type="Справочник", object_name="Номенклатура",
                            limit=2, offset=2)
        self.assertIn("Показаны процедуры 3-4 из 5.", text)
        self.assertIn("ПроверитьУникальностьАртикула: стр. 33", text)
        self.assertIn("ПриСозданииНаСервере: стр. 5", text)
        self.assertNotIn("СформироватьЭтикетки", text)
        self.assertIn("offset=4", text)

    def test_other_kinds(self):
        """Контрагенты (реквізити), загальний модуль (обробник підписки, виклики), регістр (рухи, SQL у коді)."""
        text = self.call_ok("find_object_references", object_type="Справочник", object_name="Контрагенты")
        self.assertIn("## Метаданные (5 ссылок в 4 объектах)", text)
        # реквізит і ввод на основании - в одному рядку об'єкта; власник підпорядкованого довідника
        self.assertIn("- **Документ.ЗаказКлиента**: Реквизит Контрагент, Ввод на основании", text)
        self.assertIn("- **Справочник.ДоговорыКонтрагентов**: Владелец", text)
        self.assertIn("- **Справочник.Номенклатура**: Реквизит ОсновнойПоставщик", text)
        self.assertIn("НайтиПоИНН: стр. 11", text)
        self.assertIn("Обращений из SQL-объектов нет.", text)
        text = self.call_ok("find_object_references", object_type="ОбщийМодуль", object_name="ОбщегоНазначения")
        self.assertIn("- **ПодпискаНаСобытие.ЗаказКлиентаПередЗаписью**: Обработчик "
                      "ОбщийМодуль.ОбщегоНазначения.ЗаказКлиентаПередЗаписью", text)
        self.assertIn("## Код (6 строк в 6 процедурах, 4 модулях)", text)
        self.assertIn("ОбработкаПроведения: стр. 28", text)
        self.assertIn("ОбщегоНазначения.", fixture_lines("Documents/ЗаказКлиента/Ext/ObjectModule.bsl")[27])
        text = self.call_ok("find_object_references", object_type="РегистрНакопления", object_name="ОстаткиТоваров")
        self.assertIn("- **Документ.ЗаказКлиента**: Движения", text)
        self.assertIn("ПрочитатьОстаткиSQL: стр. 52  [SQL]", text)
        self.assertIn("РегистрНакопления_ОстаткиТоваров",
                      fixture_lines("CommonModules/РаботаСSQL/Ext/Module.bsl")[51])

    def test_menu_section(self):
        """Розділ «Меню интерфейсов» перед метаданими: обробка (команда без форми), загальний модуль (процедура),
        довідник (конкретна форма); об'єкт без пунктів меню - розділу немає."""
        head = "## Меню интерфейсов (1 пунктов в 1 интерфейсах) - откуда открывает пользователь\n\n- **Интерфейс.Основной**: "
        cases = {
            ("Обработка", "ПечатьЭтикеток"): "Печать этикеток → Обработка.ПечатьЭтикеток: Открыть обработку",
            ("ОбщийМодуль", "ОбщегоНазначения"):
                "Проверка сообщений → процедура СообщитьПользователю (ОбщийМодуль.ОбщегоНазначения)",
            ("Справочник", "Номенклатура"):
                "Номенклатура → Справочник.Номенклатура: Открыть список (форма ФормаСписка)",
        }
        for (t, n), tail in cases.items():
            text = self.call_ok("find_object_references", object_type=t, object_name=n)
            self.assertIn(head + "Главное меню / Сервис / " + tail + "\n", text)
            self.assertLess(text.index("## Меню интерфейсов"), text.index("## Метаданные"))
        text = self.call_ok("find_object_references", object_type="Справочник", object_name="Контрагенты")
        self.assertNotIn("Меню интерфейсов", text)
        text = self.call_ok("find_object_references", object_type="Справочник", object_name="Номенклатура",
                            include_code=False)
        self.assertIn("## Меню интерфейсов (1 пунктов", text)

    def test_object_without_references(self):
        """Об'єкт, на який ніщо не посилається - окремі «нет» для коду й метаданих, таблиця в базі."""
        text = self.call_ok("find_object_references", object_type="Справочник", object_name="ДоговорыКонтрагентов")
        self.assertIn("## Код (0 строк в 0 процедурах, 0 модулях)", text)
        self.assertIn("Обращений в коде не найдено.", text)
        self.assertIn("## Метаданные: ссылок в типах реквизитов, владельцах, основаниях, подписках нет", text)
        self.assertIn("Таблицы объекта в базе: _Reference90", text)

    def test_offset_beyond_total(self):
        """offset за межею - зрозуміле повідомлення, а не неможливий діапазон."""
        # раніше (виправлено): «Показаны процедуры 101-100 из 5.» і жодної процедури
        text = self.call_ok("find_object_references", object_type="Справочник", object_name="Номенклатура",
                            offset=100)
        self.assertNotIn("101-100", text)

    def test_unknown_object_reported(self):
        """Неіснуючий об'єкт - «не найден» (як get_object_metadata), а не порожній звіт про використання."""
        # раніше (виправлено): «# Использование Справочник.Нет ... Обращений в коде не найдено. ## Метаданные: ссылок ... нет» -
        # не видно, що такого об'єкта в конфігурації немає (те саме для типу «НетТипа»)
        text = self.call_ok("find_object_references", object_type="Справочник", object_name="Нет")
        self.assertIn("не найден в", text)


# ============================================================================ list_object_modules
class ListObjectModulesTest(ToolTestCase):
    """list_object_modules: модулі з рядками і кількістю процедур/функцій за фікстурою."""

    def module_block(self, text: str, module: str) -> str:
        m = re.search(rf"^\d+\. {module}\n(.*?)(?=\n\n)", text, re.M | re.S)
        self.assertTrue(m, f"немає модуля {module}: {text}")
        return m.group(1)

    def test_catalog_modules_match_fixture(self):
        """Номенклатура: 4 модулі; рядки і процедури/функції пораховано з файлів фікстури."""
        text = self.call_ok("list_object_modules", object_type="Справочник", object_name="Номенклатура")
        self.assertIn("Всего модулей: 4", text)
        self.assertIn("Всего строк кода: 165", text)
        files = {"МодульОбъекта": "Catalogs/Номенклатура/Ext/ObjectModule.bsl",
                 "МодульФормы_ФормаЭлемента": "Catalogs/Номенклатура/Forms/ФормаЭлемента/Ext/Form/Module.bsl",
                 "МодульФормы_ФормаСписка": "Catalogs/Номенклатура/Forms/ФормаСписка/Ext/Form/Module.bsl",
                 "МодульМенеджера": "Catalogs/Номенклатура/Ext/ManagerModule.bsl"}
        for module, rel in files.items():
            lines = fixture_lines(rel)
            procs = sum(1 for l in lines if re.match(r"\s*Процедура\s", l))
            funcs = sum(1 for l in lines if re.match(r"\s*Функция\s", l))
            block = self.module_block(text, module)
            self.assertIn(f"Строк: {len(lines)}", block)
            self.assertIn(f"Процедур: {procs}", block)
            self.assertIn(f"Функций: {funcs}", block)
        self.assertIn("Экспортных методов: 2", self.module_block(text, "МодульМенеджера"))
        self.assertNotIn("Экспортных", self.module_block(text, "МодульОбъекта"))

    def test_document_and_common_module(self):
        """ЗаказКлиента - 1 модуль 34 рядки; РаботаСSQL - 4 процедури, 4 функції, 7 експортних."""
        text = self.call_ok("list_object_modules", object_type="Документ", object_name="ЗаказКлиента")
        self.assertIn("Всего модулей: 1", text)
        self.assertIn("Строк: 34", self.module_block(text, "МодульОбъекта"))
        self.assertIn("get_module_full_code('Документ', 'ЗаказКлиента', 'МодульОбъекта')", text)
        text = self.call_ok("list_object_modules", object_type="ОбщийМодуль", object_name="РаботаСSQL")
        block = self.module_block(text, "Модуль")
        for line in ("Процедур: 4", "Функций: 4", "Экспортных методов: 7"):
            self.assertIn(line, block)

    def test_object_without_modules(self):
        """Перечисление без модулів - «Модули не найдены», без прикладу виклику з неіснуючим модулем."""
        text = self.call_ok("list_object_modules", object_type="Перечисление", object_name="СтатусыЗаказов")
        self.assertIn("Всего модулей: 0", text)
        self.assertIn("Модули не найдены", text)
        self.assertNotIn("Например:", text)

    def test_not_found(self):
        """Неіснуючий об'єкт / чужий тип - «не найден»."""
        text = self.call_ok("list_object_modules", object_type="Справочник", object_name="Нет")
        self.assertEqual(text.strip(), "Объект Справочник.Нет не найден")
        text = self.call_ok("list_object_modules", object_type="Документ", object_name="Номенклатура")
        self.assertIn("не найден", text)


# ============================================================================ diagnose_database
class DiagnoseDatabaseTest(ToolTestCase):
    """diagnose_database: колекції test_*, метадані індексу, перелік об'єктів, object_name_pattern."""

    def test_default(self):
        """Без шаблону: колекції з кількістю точок, версія конфігурації, усі 20 об'єктів."""
        text = self.call_ok("diagnose_database")
        self.assertIn("✓ test_1c_objects_meta: 20 точек", text)
        self.assertIn("✓ test_1c_modules_full: 14 точек", text)
        self.assertNotIn("✗", text)
        for line in ("Конфигурация: TestConf, версия 1.0.0.1", "Полный текст модулей: 14 из 14",
                     "Языки справки: ru, uk", "Страниц справки: 4", "Структура хранения: TestConf 1.0.0.1"):
            self.assertIn(line, text)
        listed = set(re.findall(r"^  • (\S+)$", text, re.M))
        self.assertEqual(listed, ALL_OBJECTS)

    def test_pattern_by_name_and_synonym(self):
        """Шаблон за іменем і синонімом (без регістру), з кількістю модулів."""
        text = self.call_ok("diagnose_database", object_name_pattern="номенклатур")
        self.assertIn("Найдено объектов с 'номенклатур': 3", text)
        self.assertEqual(set(re.findall(r"^  • (\S+)$", text, re.M)),
                         {"Справочник.Номенклатура", "Справочник.Номенклатура_old", "РегистрСведений.ЦеныНоменклатуры"})
        self.assertRegex(text, r"• Справочник\.Номенклатура\n\s+Синоним: Номенклатура\n\s+Модулей: 4")
        text = self.call_ok("diagnose_database", object_name_pattern="Цены номенклатуры")
        self.assertEqual(re.findall(r"^  • (\S+)$", text, re.M), ["РегистрСведений.ЦеныНоменклатуры"])

    def test_pattern_not_found(self):
        text = self.call_ok("diagnose_database", object_name_pattern="ЗззНет")
        self.assertIn("❌ Объекты с 'ЗззНет' НЕ НАЙДЕНЫ", text)

    def test_object_count_not_misleading(self):
        """Заголовок переліку - справжня кількість об'єктів (20), а не «показаны первые 20»."""
        # раніше (виправлено): «Всего объектов: показаны первые 20» при 17 об'єктах (загальної кількості не видно)
        text = self.call_ok("diagnose_database")
        self.assertNotIn("показаны первые 20", text)
        self.assertRegex(text, r"Всего объектов: 20")


# ============================================================================ get_object_xml
class GetObjectXmlTest(ToolTestCase):
    """get_object_xml: файл опису, section, діапазон рядків, file, помилки шляху/об'єкта."""

    REL = "Catalogs/Номенклатура.xml"

    def test_first_page_numbered_as_in_fixture(self):
        """Без параметрів - перші 400 рядків файла (понад 400), пронумеровані як у фікстурі, і маркер наступної сторінки."""
        lines = fixture_lines(self.REL)
        self.assertGreater(len(lines), 400)
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура")
        self.assertIn(f"Файл: {self.REL}, строк {len(lines)}", text)
        for n in (1, 27, line_of(lines, "<Name>Артикул</Name>"), 400):
            self.assertIn(f"{n:>3}: {lines[n - 1].rstrip()}", text)
        numbers = [int(n) for n in re.findall(r"^\s*(\d+): ", text, re.M)]
        self.assertEqual(numbers, list(range(1, 401)))
        self.assertTrue(text.rstrip().endswith(
            f"⚠️ обрезано: показаны строки 1-400 из 1-{len(lines)}; далее: start_line=401"), text[-300:])

    def test_next_page_from_marker(self):
        """Друга сторінка за маркером «далее: start_line=401» - до кінця файла, без маркера."""
        lines = fixture_lines(self.REL)
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура", start_line=401)
        numbers = [int(n) for n in re.findall(r"^\s*(\d+): ", text, re.M)]
        self.assertEqual(numbers, list(range(401, len(lines) + 1)))
        self.assertIn(f"{len(lines)}: </MetaDataObject>", text)
        self.assertNotIn("обрезано", text)

    def test_section_across_page_boundary(self):
        """Елемент довший за сторінку (<Catalog>) - обрізаний з маркером у межах елемента; друга сторінка - до його кінця."""
        lines = fixture_lines(self.REL)
        lo, hi = line_of(lines, "<Catalog uuid="), line_of(lines, "</Catalog>")
        self.assertGreater(hi - lo + 1, 400)
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура", section="Catalog")
        self.assertIn(f"элемент <Catalog> (строки {lo}-{hi})", text)
        numbers = [int(n) for n in re.findall(r"^\s*(\d+): ", text, re.M)]
        self.assertEqual(numbers, list(range(lo, lo + 400)))
        self.assertIn(f"⚠️ обрезано: показаны строки {lo}-{lo + 399} из {lo}-{hi}; далее: start_line={lo + 400}", text)
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура", section="Catalog",
                            start_line=lo + 400)
        numbers = [int(n) for n in re.findall(r"^\s*(\d+): ", text, re.M)]
        self.assertEqual(numbers, list(range(lo + 400, hi + 1)))  # без </MetaDataObject> - він поза елементом
        self.assertNotIn("обрезано", text)

    def test_standard_attributes_block(self):
        """Блок <StandardAttributes> (як у реальній вивантаженні) - section показує його цілком, у межах сторінки."""
        lines = fixture_lines(self.REL)
        lo, hi = line_of(lines, "<StandardAttributes>"), line_of(lines, "</StandardAttributes>")
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            section="StandardAttributes")
        self.assertIn(f"элемент <StandardAttributes> (строки {lo}-{hi})", text)
        self.assertEqual(text.count("<xr:StandardAttribute name="), 9)
        self.assertIn('<xr:StandardAttribute name="Owner">', text)
        self.assertNotIn("обрезано", text)

    def test_section(self):
        """section - перше входження тегу з межами; Properties і TabularSection."""
        lines = fixture_lines(self.REL)
        lo = next(i for i, l in enumerate(lines, 1) if l.strip() == "<Properties>")
        hi = next(i for i, l in enumerate(lines, 1) if l.strip() == "</Properties>")
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            section="Properties")
        self.assertIn(f"элемент <Properties> (строки {lo}-{hi})", text)
        self.assertIn("<Comment>Основной справочник товаров тестовой конфигурации</Comment>", text)
        self.assertNotIn("<Name>Артикул</Name>", text)
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            section="TabularSection")
        ts_lo, ts_hi = line_of(lines, "<TabularSection uuid="), line_of(lines, "</TabularSection>")
        self.assertIn(f"элемент <TabularSection> (строки {ts_lo}-{ts_hi})", text)
        self.assertIn("<Name>Штрихкоды</Name>", text)
        self.assertNotIn("<Name>Артикул</Name>", text)

    def test_section_missing_lists_tags(self):
        """Немає тегу - перелік тегів верхніх рівнів."""
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            section="НетТакого")
        self.assertIn(f"Тега <НетТакого> в {self.REL} нет. Теги верхних уровней:", text)
        self.assertIn("TabularSection", text)

    def test_line_range(self):
        """start_line/end_line - лише цей діапазон; лише start_line - до кінця файлу."""
        lines = fixture_lines(self.REL)
        n = line_of(lines, "<Name>Артикул</Name>")
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            start_line=n - 2, end_line=n + 18)
        numbers = [int(n) for n in re.findall(r"^\s*(\d+): ", text, re.M)]
        self.assertEqual(numbers, list(range(n - 2, n + 19)))
        self.assertIn(f"{n}: \t\t\t\t\t<Name>Артикул</Name>", text)
        total = len(lines)
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура", start_line=190)
        numbers = [int(n) for n in re.findall(r"^\s*(\d+): ", text, re.M)]
        self.assertEqual(numbers, list(range(190, total + 1)))

    def test_invalid_ranges(self):
        """start_line > end_line; діапазон поза елементом section."""
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            start_line=60, end_line=50)
        self.assertEqual(text.strip(), "❌ start_line (60) больше end_line (50)")
        lines = fixture_lines(self.REL)
        hi = line_of(lines, "</Properties>")
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            section="Properties", start_line=hi + 20, end_line=hi + 40)
        self.assertIn(f"❌ Строки {hi + 20}-{hi + 40} вне элемента <Properties>: строки 26-{hi}", text)

    def test_file_param(self):
        """file - XML форми; разом із section."""
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            file="Forms/ФормаЭлемента/Ext/Form.xml", section="Events")
        rel = "Catalogs/Номенклатура/Forms/ФормаЭлемента/Ext/Form.xml"
        self.assertIn(f"Файл: {rel}, строк {len(fixture_lines(rel))}, элемент <Events>", text)
        self.assertIn('<Event name="BeforeWrite">ПередЗаписью</Event>', text)

    def test_file_errors(self):
        """Неіснуючий файл (з переліком XML об'єкта), вихід за папку, не XML."""
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            file="Forms/Нет/Ext/Form.xml")
        self.assertIn("❌ Файла Catalogs/Номенклатура/Forms/Нет/Ext/Form.xml нет в выгрузке.", text)
        self.assertIn("Forms/ФормаЭлемента/Ext/Form.xml", text)
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            file="../Контрагенты.xml")
        self.assertIn("❌ file: путь должен быть внутри папки объекта", text)
        self.assertNotIn("ИНН", text)
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура",
                            file="Ext/ObjectModule.bsl")
        self.assertIn("❌ file: ожидается XML-файл", text)

    def test_object_not_found_and_unknown_type(self):
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Нет")
        self.assertTrue(text.startswith("❌") and "Справочник.Нет" in text, text)
        text = self.call_ok("get_object_xml", object_type="НетТипа", object_name="Номенклатура")
        self.assertTrue(text.startswith("❌") and "НетТипа" in text, text)

    def test_event_subscription_source(self):
        """Джерело підписки - тип об'єкта документа."""
        text = self.call_ok("get_object_xml", object_type="ПодпискаНаСобытие", object_name="ЗаказКлиентаПередЗаписью",
                            section="Source")
        self.assertIn("<v8:Type>cfg:DocumentObject.ЗаказКлиента</v8:Type>", text)

    def test_start_line_beyond_file(self):
        """start_line за кінцем файлу - «вне файла: строки 1-N», а не порівняння з end_line, якого не задавали."""
        # раніше (виправлено): «❌ start_line (500) больше end_line (194)» - end_line не передавали, це кінець файлу
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Номенклатура", start_line=500)
        self.assertIn("вне файла", text)

    def test_not_found_message_language(self):
        """Повідомлення «не знайдено» російською, як решта відповідей інструмента (і get_template_structure)."""
        # раніше (виправлено): «❌ Об'єкт Справочник.Нет не знайдено у вивантаженні (Catalogs/Нет)» і
        # «❌ Невідомий тип метаданих: НетТипа» - українською (з config_files), решта виводу - російською
        text = self.call_ok("get_object_xml", object_type="Справочник", object_name="Нет")
        self.assertIn("не найден", text)


# ============================================================================ get_template_structure
class GetTemplateStructureTest(ToolTestCase):
    """get_template_structure: табличний документ (області, параметри, код), СКД (розділи), помилки."""

    def test_spreadsheet_areas_params_and_code(self):
        """Этикетка: області Шапка/Строка/Подвал, параметри з адресами клітинок, отримання в коді (рядки фікстури)."""
        text = self.call_ok("get_template_structure", object_type="Обработка", object_name="ПечатьЭтикеток",
                            template="Этикетка")
        for line in ("(табличный документ)", "Строк: 4, областей: 3", "- **Шапка** (строка 1)",
                     "Тексты: Этикетка товара", "- **Строка** (строки 2-3)",
                     "Наименование [расшифровка: Номенклатура] (R2C1)", "Артикул (R2C2)",
                     "шаблон «Цена: [Цена] руб.» (R3C1)", "Штрихкод (R3C2)", "- **Подвал** (строка 4)",
                     "шаблон «Напечатано: [ДатаПечати]» (R4C1)",
                     "Получение макета в коде: МодульОбъекта:9 СформироватьЭтикетки",
                     "- область Шапка: МодульОбъекта:10", "- область Строка: МодульОбъекта:11",
                     "- область Подвал: МодульОбъекта:12",
                     "расшифровка Номенклатура (заполнение Параметры.Номенклатура): МодульОбъекта:19"):
            self.assertIn(line, text)
        module = fixture_lines("DataProcessors/ПечатьЭтикеток/Ext/ObjectModule.bsl")
        self.assertIn('ПолучитьМакет("Этикетка")', module[8])
        for n, area in ((10, "Шапка"), (11, "Строка"), (12, "Подвал")):
            self.assertIn(f'ПолучитьОбласть("{area}")', module[n - 1])
        self.assertIn("Параметры.Номенклатура", module[18])
        self.assertLess(text.index("**Шапка**"), text.index("**Строка**"))
        self.assertLess(text.index("**Строка**"), text.index("**Подвал**"))

    def test_spreadsheet_area_section(self):
        """section = ім'я області - лише вона."""
        text = self.call_ok("get_template_structure", object_type="Обработка", object_name="ПечатьЭтикеток",
                            template="Этикетка", section="Строка")
        self.assertIn("областей: 1", text)
        self.assertIn("- **Строка** (строки 2-3)", text)
        self.assertNotIn("**Шапка**", text)
        self.assertNotIn("область Подвал", text)

    def test_dcs_full(self):
        """СКД АнализПродаж: набір Продажи з полями, ресурси, параметри, варіант."""
        text = self.call_ok("get_template_structure", object_type="Отчет", object_name="АнализПродаж",
                            template="ОсновнаяСхемаКомпоновкиДанных")
        for line in ("(схема компоновки данных)", "## Наборы данных", "- **Продажи** (запрос",
                     "Номенклатура - СправочникСсылка.Номенклатура", "Контрагент - СправочникСсылка.Контрагенты",
                     "Количество - Число", "## Ресурсы (итоговые поля)", "- Количество = Сумма(Количество)",
                     "- Сумма = Сумма(Сумма)", "## Параметры", "- НачалоПериода - «Начало периода»; Дата",
                     "- КонецПериода - «Конец периода»; Дата", "## Варианты настроек",
                     "- **Основной** «Продажи по номенклатуре»", "Поля: Номенклатура, Количество, Сумма",
                     "Отбор: Контрагент Equal (выключен)", "Сортировка: Сумма ↓", "- группировка: Номенклатура"):
            self.assertIn(line, text)

    def test_dcs_sections(self):
        """Кожен розділ СКД - лише свій заголовок."""
        headings = {"datasets": "## Наборы данных", "fields": "## Ресурсы (итоговые поля)",
                    "parameters": "## Параметры", "variants": "## Варианты настроек"}
        for section, heading in headings.items():
            text = self.call_ok("get_template_structure", object_type="Отчет", object_name="АнализПродаж",
                                template="ОсновнаяСхемаКомпоновкиДанных", section=section)
            self.assertEqual(re.findall(r"^## .+$", text, re.M), [heading], section)
        text = self.call_ok("get_template_structure", object_type="Отчет", object_name="АнализПродаж",
                            template="ОсновнаяСхемаКомпоновкиДанных", section="templates")
        self.assertEqual(re.findall(r"^## .+$", text, re.M), [])
        text = self.call_ok("get_template_structure", object_type="Отчет", object_name="АнализПродаж",
                            template="ОсновнаяСхемаКомпоновкиДанных", section="bogus")
        self.assertIn("❌ section для СКД: datasets / fields / parameters / templates / variants", text)

    def test_template_list(self):
        """Без template - перелік макетів з видом і місцем отримання в коді."""
        text = self.call_ok("get_template_structure", object_type="Обработка", object_name="ПечатьЭтикеток")
        self.assertIn("# Макеты Обработка.ПечатьЭтикеток (1)", text)
        self.assertIn("- **Этикетка** - табличный документ «Этикетка товара»; ПолучитьМакет: МодульОбъекта:9", text)
        text = self.call_ok("get_template_structure", object_type="Отчет", object_name="АнализПродаж")
        self.assertIn("- **ОсновнаяСхемаКомпоновкиДанных** - схема компоновки данных", text)

    def test_errors(self):
        """Немає області / макета / макетів / об'єкта - зрозумілі повідомлення."""
        text = self.call_ok("get_template_structure", object_type="Обработка", object_name="ПечатьЭтикеток",
                            template="Этикетка", section="НетОбласти")
        self.assertIn("❌ Области «НетОбласти» в макете нет.", text)
        text = self.call_ok("get_template_structure", object_type="Обработка", object_name="ПечатьЭтикеток",
                            template="НетМакета")
        self.assertIn("❌ Макета «НетМакета» у Обработка.ПечатьЭтикеток нет. Макеты: Этикетка", text)
        text = self.call_ok("get_template_structure", object_type="Справочник", object_name="Номенклатура")
        self.assertIn("У Справочник.Номенклатура макетов нет.", text)
        text = self.call_ok("get_template_structure", object_type="Обработка", object_name="Нет", template="Этикетка")
        self.assertTrue(text.startswith("❌") and "Обработка.Нет" in text, text)

    def test_missing_area_lists_areas(self):
        """Немає області - перелік наявних областей (як перелік макетів для неіснуючого макета)."""
        # раніше (виправлено): «❌ Области «НетОбласти» в макете нет.» - без Шапка, Строка, Подвал
        text = self.call_ok("get_template_structure", object_type="Обработка", object_name="ПечатьЭтикеток",
                            template="Этикетка", section="НетОбласти")
        for area in ("Шапка", "Строка", "Подвал"):
            self.assertIn(area, text)

    def test_dcs_empty_section_says_absent(self):
        """Порожній розділ СКД (templates) - явне «нет», а не лише заголовок файлу."""
        # раніше (виправлено): section="templates" - тільки 3 рядки шапки (Макет/Файл/Получение макета), про розділ - нічого
        text = self.call_ok("get_template_structure", object_type="Отчет", object_name="АнализПродаж",
                            template="ОсновнаяСхемаКомпоновкиДанных", section="templates")
        self.assertGreater(len(text.strip().splitlines()), 3)


# ============================================================================ get_form_structure
class GetFormStructureTest(ToolTestCase):
    """get_form_structure: події, елементи, команди, реквізити, відсутній обробник, section, список форм."""

    def test_all_sections(self):
        """ФормаЭлемента: події, обробник елемента, команда з кнопкою, реквізити, звідки відкривається."""
        text = self.call_ok("get_form_structure", object_type="Справочник", object_name="Номенклатура",
                            form_name="ФормаЭлемента")
        for line in ("- управляемая (Form.xml)", "Модуль: МодульФормы_ФормаЭлемента", "## События формы (3)",
                     "- ПриСозданииНаСервере → ПриСозданииНаСервере", "- ПриОткрытии → ПриОткрытии",
                     "- ПередЗаписью → ПередЗаписью", "## Элементы (9, с обработчиками: 1)",
                     "- ПолеВвода **Артикул** [Объект.Артикул]: ПриИзменении → АртикулПриИзменении",
                     "## Команды (2, с обработчиками: 1)",
                     "- ЗаполнитьЦену «Заполнить цену» → ЗаполнитьЦену; кнопки: ФормаЗаполнитьЦену",
                     "## Реквизиты (2)", "- Объект: СправочникОбъект.Номенклатура (основной)", "- Цена: Число",
                     "## Где открывается в коде (1)",
                     "Обработка.ПечатьЭтикеток.МодульФормы_Форма.НоменклатураНачалоВыбора стр. 16"):
            self.assertIn(line, text)

    def test_opened_from_menu(self):
        """«Открывается из меню»: пункт з конкретною формою - лише в неї; пункт без форми - в основної форми;
        інша форма об'єкта - без рядка."""
        text = self.call_ok("get_form_structure", object_type="Справочник", object_name="Номенклатура",
                            form_name="ФормаСписка")
        self.assertIn("Открывается из меню: Интерфейс.Основной: Главное меню / Сервис / Номенклатура\n", text)
        text = self.call_ok("get_form_structure", object_type="Справочник", object_name="Номенклатура",
                            form_name="ФормаЭлемента")
        self.assertNotIn("Открывается из меню", text)
        text = self.call_ok("get_form_structure", object_type="Обработка", object_name="ПечатьЭтикеток",
                            form_name="Форма")
        self.assertIn("Основная форма объекта: Основная\n"
                      "Открывается из меню: Интерфейс.Основной: Главное меню / Сервис / Печать этикеток\n", text)

    def test_missing_handler_matches_fixture(self):
        """Обробник без процедури: різниця між обробниками Form.xml і процедурами модуля фікстури = ПередЗаписью."""
        base = "Catalogs/Номенклатура/Forms/ФормаЭлемента/Ext/"
        form = "\n".join(fixture_lines(base + "Form.xml"))
        handlers = set(re.findall(r"<Event name=\"\w+\">(\w+)</Event>", form)) | \
            set(re.findall(r"<Action>(\w+)</Action>", form))
        procs = {m.group(1) for l in fixture_lines(base + "Form/Module.bsl")
                 for m in [re.match(r"\s*(?:Процедура|Функция)\s+(\w+)", l)] if m}
        self.assertEqual(handlers - procs, {"ПередЗаписью"})
        text = self.call_ok("get_form_structure", object_type="Справочник", object_name="Номенклатура",
                            form_name="ФормаЭлемента", section="attributes")
        self.assertIn("⚠️ Обработчики без процедуры в модуле (1): ПередЗаписью", text)

    def test_section_filters(self):
        """section - лише відповідні розділи."""
        cases = {
            "events": (["## События формы (3)", "## Элементы (9, с обработчиками: 1)"],
                       ["## Команды", "## Реквизиты", "## Где открывается"]),
            "elements": (["## Элементы (9: 9)", "- ПолеВвода **Наименование** [Объект.Description]",
                          "- Группа **ГруппаЦена** «Цена»", "- ПолеВвода **Цена** [Цена] в ГруппаЦена",
                          "- Таблица **Штрихкоды** [Объект.Штрихкоды]",
                          "- ПолеВвода **ШтрихкодыШтрихкод** [Объект.Штрихкоды.Штрихкод] в Штрихкоды",
                          "- Кнопка **ФормаЗаписатьИЗакрыть** в ФормаКоманднаяПанель"],
                         ["## События", "## Команды", "## Реквизиты"]),
            "commands": (["## Команды (2)", "Form.StandardCommand.WriteAndClose",
                          "кнопки: ФормаЗаписатьИЗакрыть"], ["## События", "## Элементы", "## Реквизиты"]),
            "attributes": (["## Реквизиты (2)"], ["## События", "## Элементы", "## Команды", "## Где открывается"]),
        }
        for section, (present, absent) in cases.items():
            text = self.call_ok("get_form_structure", object_type="Справочник", object_name="Номенклатура",
                                form_name="ФормаЭлемента", section=section)
            for s in present:
                self.assertIn(s, text, section)
            for s in absent:
                self.assertNotIn(s, text, section)

    def test_form_list(self):
        """Без form_name - список форм з кількістю елементів/обробників і відсутніх у модулі."""
        text = self.call_ok("get_form_structure", object_type="Справочник", object_name="Номенклатура")
        self.assertIn("# Формы Справочник.Номенклатура: 2", text)
        self.assertIn("- **ФормаЭлемента** (управляемая), основная: Объект; элементов 9, обработчиков 5, "
                      "нет в модуле: 1", text)
        text = self.call_ok("get_form_structure", object_type="Справочник", object_name="Склады")
        self.assertIn("# Формы Справочник.Склады: 0", text)

    def test_data_processor_form(self):
        """Форма обробки: НачалоВыбора, команда Печать; усі обробники є в модулі."""
        text = self.call_ok("get_form_structure", object_type="Обработка", object_name="ПечатьЭтикеток",
                            form_name="Форма")
        self.assertIn("- ПолеВвода **Номенклатура** [Объект.Номенклатура]: НачалоВыбора → НоменклатураНачалоВыбора",
                      text)
        self.assertIn("- Печать «Печать» → Печать; кнопки: ФормаПечать", text)
        self.assertNotIn("Обработчики без процедуры", text)

    def test_ordinary_form_columns(self):
        """Звичайна форма (Form.bin): колонки ТабличногоПоля - імена й заголовки; з section="elements" - тип і
        елемент редагування (spec 1c-form-ordinary-spec §7.1). Фікстура - fixtures/make_form_bin.py."""
        text = self.call_ok("get_form_structure", object_type="Обработка", object_name="ПечатьЭтикеток",
                            form_name="ФормаОбычная")
        self.assertIn("ТабличноеПоле **Товары**", text)
        self.assertIn("колонки (3): НомерСтроки «N», Товар, Количество «Кол-во»", text)
        text = self.call_ok("get_form_structure", object_type="Обработка", object_name="ПечатьЭтикеток",
                            form_name="ФормаОбычная", section="elements")
        self.assertIn("Товар (Справочник.Номенклатура, ПолеВвода)", text)
        self.assertIn("Количество «Кол-во» (Число(7,0), ПолеВвода)", text)

    def test_errors(self):
        """Немає форми (з переліком), немає об'єкта, неправильний section."""
        text = self.call_ok("get_form_structure", object_type="Справочник", object_name="Номенклатура",
                            form_name="НетФормы")
        self.assertIn("❌ Формы «НетФормы» у Справочник.Номенклатура нет. Формы: ФормаСписка, ФормаЭлемента", text)
        text = self.call_ok("get_form_structure", object_type="Справочник", object_name="Нет", form_name="Форма")
        self.assertIn("❌ Объект Справочник.Нет не найден", text)
        self.assertValidationError(call("get_form_structure", object_type="Справочник", object_name="Номенклатура",
                                        form_name="ФормаЭлемента", section="bogus"), "section")


# ============================================================================ get_object_help
class GetObjectHelpTest(ToolTestCase):
    """get_object_help: текст довідки, розділи, мова, форма, об'єкт без довідки."""

    HTML = "Catalogs/Номенклатура/Ext/Help/ru.html"

    def test_full_page(self):
        """Уся сторінка: заголовок, розділи h2 у порядку фікстури, посилання на Контрагенты, попередження."""
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура")
        self.assertIn("# 📖 Справка: Справочник.Номенклатура [ru]", text)
        self.assertIn("# Номенклатура", text)
        h2 = re.findall(r"<h2>(.+?)</h2>", "\n".join(fixture_lines(self.HTML)))
        self.assertEqual(re.findall(r"^## (.+)$", text, re.M), h2)
        self.assertIn("Справочник содержит перечень товаров и услуг", text)
        self.assertIn("Контрагенты [Справочник.Контрагенты]", text)
        self.assertIn("Ссылки справки (get_object_metadata / get_object_help): Справочник.Контрагенты", text)
        self.assertIn("⚠️ Справка конфигурации может устареть", text)
        text = self.call_ok("get_object_help", object_type="Документ", object_name="ЗаказКлиента")
        self.assertIn("## Статусы", text)
        self.assertIn("Отменённые заказы не проводятся.", text)

    def test_section(self):
        """section - частина назви розділу; немає розділу - перелік розділів."""
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура",
                            section="Штрихкод")
        self.assertIn("## Штрихкоды", text)
        self.assertIn("коэффициентом пересчёта", text)
        self.assertNotIn("## Порядок заполнения", text)
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура",
                            section="НетРаздела")
        self.assertIn("Раздел 'НетРаздела' не найден. Разделы: Порядок заполнения; Штрихкоды", text)

    def test_default_language_is_main_configuration_language(self):
        """Без lang - основна мова конфігурації (DefaultLanguage → Язык.Русский, код ru), інші мови названо;
        lang=ru - та сама сторінка."""
        default = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура")
        self.assertTrue(default.startswith("# 📖 Справка: Справочник.Номенклатура [ru]\n_другие языки: uk_"), default)
        self.assertNotIn("Довідник", default)
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура", lang="ru")
        self.assertEqual(text, default)

    def test_second_language(self):
        """lang=uk - українська сторінка з її розділами (h2 з uk.html), section - за назвою розділу цією мовою;
        мова без довідки - перелік мов."""
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура", lang="uk")
        self.assertTrue(text.startswith("# 📖 Справка: Справочник.Номенклатура [uk]\n_другие языки: ru_"), text)
        h2 = re.findall(r"<h2>(.+?)</h2>", "\n".join(fixture_lines("Catalogs/Номенклатура/Ext/Help/uk.html")))
        self.assertEqual(re.findall(r"^## (.+)$", text, re.M), h2)
        self.assertIn("Довідник містить перелік товарів і послуг", text)
        self.assertIn("Контрагенти [Справочник.Контрагенты]", text)  # посилання з uk-сторінки - той самий об'єкт
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура", lang="uk",
                            section="Штрихкоди")
        self.assertIn("## Штрихкоди\n\nНа закладці штрихкодів", text)
        self.assertNotIn("## Порядок заповнення", text)
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура", lang="en")
        self.assertIn("Справки на языке 'en' нет; языки: ru, uk", text)

    def test_form_help(self):
        """form_name (без урахування регістру) - довідка форми з позначкою «не в общем оглавлении»
        (IncludeHelpInContents=false у метаданих форми); без form_name - сторінка об'єкта з переліком форм."""
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура",
                            form_name="формаэлемента")
        self.assertTrue(text.startswith("# 📖 Справка: Справочник.Номенклатура, форма ФормаЭлемента [ru]\n"
                                        "_не в общем оглавлении_"), text)
        self.assertIn("## Поле Артикул", text)
        self.assertIn("При изменении артикула форма подсказывает", text)
        self.assertNotIn("Справочник содержит перечень", text)
        self.assertNotIn("Формы со своей справкой", text)
        self.assertIn("<IncludeHelpInContents>false</IncludeHelpInContents>",
                      "\n".join(fixture_lines("Catalogs/Номенклатура/Forms/ФормаЭлемента.xml")))
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура")
        self.assertIn('Формы со своей справкой: ФормаЭлемента → get_object_help(..., form_name="<форма>")', text)
        self.assertNotIn("При изменении артикула", text)

    def test_form_help_errors(self):
        """Форма без довідки - перелік форм з довідкою; мова, якої в довідки форми немає, - мови форми."""
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура",
                            form_name="ФормаСписка")
        self.assertIn("У формы ФормаСписка нет справки. Формы со справкой: ФормаЭлемента", text)
        text = self.call_ok("get_object_help", object_type="Справочник", object_name="Номенклатура",
                            form_name="ФормаЭлемента", lang="uk")
        self.assertIn("Справки на языке 'uk' нет; языки: ru", text)

    def test_object_without_help(self):
        """Об'єкт без довідки / неіснуючий - зрозуміле повідомлення з підказкою."""
        for name in ("Контрагенты", "Номенклатура_old", "Нет"):
            text = self.call_ok("get_object_help", object_type="Справочник", object_name=name)
            self.assertIn(f"У Справочник.{name} нет встроенной справки", text)
            self.assertIn(f'get_object_metadata("Справочник", "{name}")', text)


# ============================================================================ search_help
def help_hits(text: str) -> list:
    """[(«Тип.Имя», розділ)] видачі search_help."""
    return re.findall(r"^\d+\. (\S+) — (.+?) \(оценка", text, re.M)


class SearchHelpTest(ToolTestCase):
    """search_help: пошук у довідці, object_type, limit, lang."""

    def test_default(self):
        """Запит про заказ покупателя - знаходить ЗаказКлиента з першим абзацом довідки."""
        text = self.call_ok("search_help", query="заказ покупателя на поставку товаров")
        self.assertIn("язык ru", text)
        self.assertIn(("Документ.ЗаказКлиента", "Заказ клиента"), help_hits(text))
        self.assertIn("Документ фиксирует заказ покупателя на поставку товаров со склада.", text)
        self.assertIn("get_object_help(вид, имя[, form_name])", text)

    def test_object_type_filter_section_hit(self):
        """object_type - лише цей вид; збіг у розділі показує назву розділу."""
        text = self.call_ok("search_help", query="штрихкоды упаковок", object_type="Справочник")
        self.assertEqual(help_hits(text), [("Справочник.Номенклатура", "Штрихкоды")])
        text = self.call_ok("search_help", query="заказ покупателя", object_type="РегистрСведений")
        self.assertIn("ничего не найдено (язык ru)", text)

    def test_limit(self):
        """limit=1 - один об'єкт (з типом і без)."""
        text = self.call_ok("search_help", query="заказ покупателя", object_type="Документ", limit=1)
        self.assertEqual(help_hits(text), [("Документ.ЗаказКлиента", "Заказ клиента")])
        text = self.call_ok("search_help", query="заказ покупателя", limit=1)
        self.assertIn("найдено объектов 1", text)
        self.assertEqual(len(help_hits(text)), 1)

    def test_lang(self):
        """Без lang - основна мова (ru): українські слова знаходять лише російський розділ; lang=uk - українська
        сторінка з її розділом; теми, якої в uk-довідці немає, - «нет, язык uk»; мова без довідки - «ничего»."""
        text = self.call_ok("search_help", query="штрихкоди пакувань")
        self.assertIn("язык ru", text)
        self.assertEqual(help_hits(text)[0], ("Справочник.Номенклатура", "Штрихкоды"))
        self.assertNotIn("пакувань із", text)
        text = self.call_ok("search_help", query="штрихкоди пакувань", lang="uk")
        self.assertIn("Справка: найдено объектов 1 по запросу 'штрихкоди пакувань', язык uk", text)
        self.assertEqual(help_hits(text), [("Справочник.Номенклатура", "Штрихкоди")])
        self.assertIn("На закладці штрихкодів перелічуються штрихкоди пакувань", text)
        text = self.call_ok("search_help", query="заказ покупателя", lang="ru")
        self.assertIn("Документ.ЗаказКлиента", [h[0] for h in help_hits(text)])
        text = self.call_ok("search_help", query="заказ покупателя", lang="uk")
        self.assertIn("фрагментов со словами запроса 'заказ покупателя' нет, язык uk", text)
        self.assertNotIn("Документ.ЗаказКлиента", text)   # у ЗаказКлиента довідки uk немає
        text = self.call_ok("search_help", query="заказ покупателя", lang="en")
        self.assertIn("В справке по запросу 'заказ покупателя' ничего не найдено (язык en)", text)

    def test_form_help_hit(self):
        """Збіг у довідці форми - підпис «Тип.Имя, форма Ф» з розділом."""
        text = self.call_ok("search_help", query="подсказка артикул уже есть у другого товара")
        self.assertRegex(text, r"(?m)^1\. Справочник\.Номенклатура, форма ФормаЭлемента — Поле Артикул \(оценка")
        self.assertIn("При изменении артикула форма подсказывает", text)

    def test_empty_query_rejected(self):
        """Порожній запит - зрозуміле повідомлення, а не довільні розділи."""
        # раніше (виправлено): query="" - «найдено объектов 2» (Номенклатура — Штрихкоды, ЗаказКлиента — Статусы)
        text = call("search_help", query="")
        self.assertEqual(help_hits(text), [])


if __name__ == "__main__":
    unittest.main()
