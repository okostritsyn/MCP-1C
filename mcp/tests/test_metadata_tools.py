# -*- coding: utf-8 -*-
"""Огляд метаданих (tools/metadata_tools.py) - чисті функції без Qdrant: поле з російським/англійським
ключем (_field), розбір складеного типу (_split_types), варіанти звернення до об'єкта в коді
(_code_patterns), регулярні вирази для них (_pattern_regex - на реальних рядках коду 1С і SQL),
відбір рядків коду (code_references з підставним пошуком) і секція «Код» відповіді (_format_code_section).

QdrantClient створюється під час імпорту модуля, але не підключається; функції, що звертаються до Qdrant,
тут не викликаються. Запуск (з теки mcp, у контейнері): python -m unittest tests.test_metadata_tools -v"""
import re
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
if not all(hasattr(sys.modules.get("config"), n) for n in ("SQL_TABLE_NAME_PATTERN", "QDRANT_HOST",
                                                          "COLLECTION_OBJECTS")):
    sys.modules.pop("config", None)

from tools import metadata_tools as mt  # noqa: E402


class SqlPatternMixin:
    """Шаблон імені таблиці SQL - фіксований, незалежно від .env."""

    def setUp(self):
        self._pattern = mt.SQL_TABLE_NAME_PATTERN
        mt.SQL_TABLE_NAME_PATTERN = "{type}_{name}"

    def tearDown(self):
        mt.SQL_TABLE_NAME_PATTERN = self._pattern


class FieldSplitTest(unittest.TestCase):
    def test_field(self):
        self.assertEqual(mt._field({"Имя": "Склад", "name": "Warehouse"}, "Имя", "name"), "Склад")
        self.assertEqual(mt._field({"name": "Warehouse"}, "Имя", "name"), "Warehouse")
        self.assertEqual(mt._field({}, "Имя", "name"), "")
        self.assertEqual(mt._field({}, "Поля", "fields", []), [])

    def test_split_types(self):
        self.assertEqual(mt._split_types("Справочник.Номенклатура, Документ.Волна,Число"),
                         ["Справочник.Номенклатура", "Документ.Волна", "Число"])
        self.assertEqual(mt._split_types("Строка"), ["Строка"])
        self.assertEqual(mt._split_types(""), [])
        self.assertEqual(mt._split_types(None), [])
        self.assertEqual(mt._split_types(" , ,"), [])

    def test_split_types_exact_names(self):
        # Справочник.Номенклатура не міститься в Справочник.НоменклатураПоставщиков
        self.assertNotIn("Справочник.Номенклатура", mt._split_types("Справочник.НоменклатураПоставщиков, Число"))


class CodePatternsTest(SqlPatternMixin, unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(mt._code_patterns("Справочник", "Номенклатура"), [
            {"text": "Справочники.Номенклатура", "kind": "code"},
            {"text": "Справочник.Номенклатура", "kind": "code"},
            {"text": "Catalogs.Номенклатура", "kind": "code"},
            {"text": "Catalog.Номенклатура", "kind": "code"},
            {"text": "Метаданные.Справочники.Номенклатура", "kind": "code"},
            {"text": "Metadata.Catalogs.Номенклатура", "kind": "code"},
            {"text": "Справочник_Номенклатура", "kind": "sql"},
        ])

    def test_register(self):
        texts = [p["text"] for p in mt._code_patterns("РегистрСведений", "ЦеныНоменклатуры")]
        self.assertEqual(texts, ["РегистрыСведений.ЦеныНоменклатуры", "РегистрСведений.ЦеныНоменклатуры",
                                 "InformationRegisters.ЦеныНоменклатуры", "InformationRegister.ЦеныНоменклатуры",
                                 "Метаданные.РегистрыСведений.ЦеныНоменклатуры",
                                 "Metadata.InformationRegisters.ЦеныНоменклатуры",
                                 "РегистрСведений_ЦеныНоменклатуры"])

    def test_common_module(self):
        self.assertEqual(mt._code_patterns("ОбщийМодуль", "ОбщегоНазначения"),
                         [{"text": "ОбщегоНазначения.", "kind": "code"},
                          {"text": "Метаданные.ОбщиеМодули.ОбщегоНазначения", "kind": "code"},
                          {"text": "Metadata.CommonModules.ОбщегоНазначения", "kind": "code"}])

    def test_no_sql_table_kind(self):
        # у обробки немає таблиці в базі
        self.assertEqual([p["kind"] for p in mt._code_patterns("Обработка", "ЗагрузкаЗаказов")], ["code"] * 6)
        # вид без менеджера в коді: «Вид.Имя» і звернення до його метаданих
        self.assertEqual([p["text"] for p in mt._code_patterns("ОбщаяКоманда", "Печать")],
                         ["ОбщаяКоманда.Печать", "Метаданные.ОбщиеКоманды.Печать", "Metadata.CommonCommands.Печать"])
        # вид без колекції в Метаданные - лише «Вид.Имя»
        self.assertEqual(mt._code_patterns("НевідомийВид", "Х"), [{"text": "НевідомийВид.Х", "kind": "code"}])

    def test_metadata_collections_from_syntax_help(self):
        # 45 властивостей ОбъектМетаданныхКонфигурация типу КоллекцияОбъектовМетаданных (синтакс-помічник)
        self.assertEqual(len(mt.METADATA_COLLECTIONS), 45)
        ru = [c[0] for c in mt.METADATA_COLLECTIONS.values()]
        en = [c[1] for c in mt.METADATA_COLLECTIONS.values()]
        self.assertEqual(len(set(ru)), 45)
        self.assertEqual(len(set(en)), 45)
        # менеджер у коді (Справочники.X) і колекція метаданих (Метаданные.Справочники.X) - те саме ім'я
        for object_type, manager in mt.MANAGER_NAMES.items():
            with self.subTest(object_type=object_type):
                self.assertEqual(mt.METADATA_COLLECTIONS[object_type][0], manager)

    def test_sql_pattern_disabled_or_custom(self):
        mt.SQL_TABLE_NAME_PATTERN = ""
        self.assertNotIn("sql", [p["kind"] for p in mt._code_patterns("Документ", "Волна")])
        mt.SQL_TABLE_NAME_PATTERN = "v_{name}"
        self.assertEqual(mt._code_patterns("Документ", "Волна")[-1], {"text": "v_Волна", "kind": "sql"})


class PatternRegexTest(SqlPatternMixin, unittest.TestCase):
    def regex(self, object_type, object_name, kind=None):
        """Об'єднаний вираз - як у code_references (без урахування регістру)."""
        patterns = [p for p in mt._code_patterns(object_type, object_name) if kind is None or p["kind"] == kind]
        return re.compile("|".join(f"(?:{mt._pattern_regex(p)})" for p in patterns), re.IGNORECASE)

    def assertMatches(self, rx, lines, expected):
        for line in lines:
            with self.subTest(line=line):
                self.assertEqual(bool(rx.search(line)), expected)

    def test_catalog_code_matches(self):
        rx = self.regex("Справочник", "Номенклатура")
        self.assertMatches(rx, [
            'Товар = Справочники.Номенклатура.НайтиПоКоду("00-001");',
            'Если ТипЗнч(Значение) = Тип("Справочник.Номенклатура") Тогда',
            '|ИЗ Справочник.Номенклатура КАК Номенклатура',
            '|ИЗ справочник.номенклатура КАК Н',
            'Item = Catalogs.Номенклатура.CreateItem();',
            'Ref = Catalog.Номенклатура;',
            'Возврат Справочники.Номенклатура;',
        ], True)

    def test_catalog_code_does_not_match(self):
        rx = self.regex("Справочник", "Номенклатура")
        self.assertMatches(rx, [
            'Справочники.НоменклатураПоставщиков.СоздатьЭлемент();',   # інший об'єкт - довше ім'я
            'Тип("Справочник.Номенклатура_Архив")',
            'МоиСправочники.Номенклатура = 1;',                       # інше ім'я перед крапкою
            'Справочники.Склады.Номенклатура',
            'НоменклатураСправочник = Неопределено;',
        ], False)

    def test_metadata_reference_is_found(self):
        # Метаданные.<Коллекция>.<Имя> - звернення до метаданих об'єкта (реквізити, типи): використання об'єкта
        self.assertMatches(self.regex("Справочник", "Номенклатура"), [
            "МетаданныеОбъекта = Метаданные.Справочники.Номенклатура;",
            'ТЗ.Колонки.Добавить("ТоварID", Метаданные.Справочники.Номенклатура.Реквизиты.ID.Тип);',
            "Если метаданные.справочники.номенклатура.Реквизиты.Найти(Имя) <> Неопределено Тогда",
            "Meta = Metadata.Catalogs.Номенклатура;",
        ], True)
        self.assertMatches(self.regex("РегистрСведений", "РегистрацияОплат"), [
            'Если Метаданные.РегистрыСведений.РегистрацияОплат.Реквизиты.Найти("ДатаИзменения") <> Неопределено Тогда',
        ], True)
        # види без менеджера в коді знаходяться лише так
        self.assertMatches(self.regex("ОбщийМодуль", "ОбщегоНазначения"),
                           ["Модуль = Метаданные.ОбщиеМодули.ОбщегоНазначения;"], True)
        self.assertMatches(self.regex("Роль", "Администратор"),
                           ['Если РольДоступна(Метаданные.Роли.Администратор) Тогда'], True)
        self.assertMatches(self.regex("ОбщаяФорма", "ФормаВыбораПериода"), [
            "ФормаМетаданные = Метаданные.ОбщиеФормы.ФормаВыбораПериода;",
            "Form = Metadata.CommonForms.ФормаВыбораПериода;",
        ], True)

    def test_metadata_reference_other_objects(self):
        self.assertMatches(self.regex("Справочник", "Номенклатура"), [
            "Метаданные.Справочники.НоменклатураПоставщиков.Реквизиты",   # довше ім'я
            "Метаданные.Документы.Номенклатура.Реквизиты",                # інший вид з тим самим ім'ям
            "Метаданные.Справочники[ИмяСправочника]",                     # динамічне - не знаходиться
            "МоиМетаданные.Справочники.Номенклатура",                     # не Метаданные
            "Метаданные.Справочники.Метаданные.Реквизиты",                # довідник з ім'ям «Метаданные»
        ], False)

    def test_object_named_metadata(self):
        # «Метаданные» пропускається лише перед колекцією: довідник з ім'ям Метаданные знаходиться і так,
        # і звичайним зверненням, а чужі звернення до метаданих - ні
        rx = self.regex("Справочник", "Метаданные")
        self.assertMatches(rx, [
            "Реквизиты = Метаданные.Справочники.Метаданные.Реквизиты;",
            "Элемент = Справочники.Метаданные.НайтиПоКоду(1);",
            '|ИЗ Справочник.Метаданные КАК М',
        ], True)
        self.assertMatches(rx, [
            "Реквизиты = Метаданные.Справочники.Номенклатура.Реквизиты;",
            "Реквизиты = Метаданные.Документы.Метаданные.Реквизиты;",
            "МетаданныеОбъекта = Ссылка.Метаданные();",
        ], False)

    def test_sql_table_name(self):
        rx = self.regex("Справочник", "Номенклатура", kind="sql")
        self.assertMatches(rx, [
            "SELECT * FROM dbo.Справочник_Номенклатура AS t",    # схема перед іменем - збіг
            "JOIN [Справочник_Номенклатура] n ON n._IDRRef = t._Fld339RRef",
            "FROM Справочник_Номенклатура_Штрихкоды",            # таблиця табличної частини
        ], True)
        self.assertMatches(rx, [
            "FROM Справочник_НоменклатураПоставщиков",
            "FROM МойСправочник_Номенклатура",
        ], False)

    def test_common_module(self):
        rx = self.regex("ОбщийМодуль", "ОбщегоНазначения")
        self.assertMatches(rx, [
            'ОбщегоНазначения.СообщитьПользователю(ТекстСообщения);',
            'Значение = ОбщегоНазначения.ЗначениеРеквизитаОбъекта(Ссылка, "Код");',
            '	Если ОбщегоНазначения.РазделениеВключено() Тогда',
        ], True)
        self.assertMatches(rx, [
            'ОбщегоНазначенияКлиент.СообщитьПользователю(Текст);',
            'СтандартныеПодсистемы.ОбщегоНазначения.Метод();',
            'МодульОбщегоНазначения.Вызвать();',
            'ОбщегоНазначения = Истина;',
        ], False)


class CodeReferencesTest(SqlPatternMixin, unittest.TestCase):
    def test_hits_commented_sql_own(self):
        lines = [
            {"object_type": "Документ", "object_name": "Волна", "module_name": "МодульОбъекта", "line": 10,
             "text": "\tСклад = Справочники.Склады.Основной;", "proc": "ОбработкаПроведения"},
            {"object_type": "Справочник", "object_name": "Склады", "module_name": "МодульМенеджера", "line": 5,
             "text": "// Справочники.Склады.Основной", "proc": "Получить"},
            {"object_type": "Справочник", "object_name": "Склады", "module_name": "МодульМенеджера", "line": 7,
             "text": 'Т = "SELECT * FROM Справочник_Склады";', "proc": "Получить"},
        ]
        seen = []

        def code_search(rx):
            seen.append(rx)
            return [h for h in lines if rx.search(h["text"])]

        result = mt.code_references("Справочник", "Склады", code_search)
        self.assertEqual([p["text"] for p in result["patterns"]][-1], "Справочник_Склады")
        self.assertEqual([h["line"] for h in result["commented"]], [5])
        self.assertEqual([(h["line"], h["sql"], h["own"]) for h in result["hits"]], [(10, False, False),
                                                                                    (7, True, True)])
        self.assertTrue(seen[0].flags & re.IGNORECASE)


def hit(object_type, object_name, module, line, proc, sql=False, own=False):
    return {"object_type": object_type, "object_name": object_name, "module_name": module, "line": line,
            "proc": proc, "sql": sql, "own": own, "text": ""}


PATTERNS = [{"text": "Справочники.Склады", "kind": "code"}, {"text": "Справочник_Склады", "kind": "sql"}]


class FormatCodeSectionTest(unittest.TestCase):
    def test_grouping(self):
        code = {"patterns": PATTERNS, "commented": [], "hits": [
            hit("Документ", "Волна", "МодульОбъекта", 10, "ОбработкаПроведения"),
            hit("Документ", "Волна", "МодульОбъекта", 15, "ОбработкаПроведения"),
            hit("Документ", "Волна", "МодульОбъекта", 40, None),
            hit("Справочник", "Склады", "МодульМенеджера", 7, "Получить", sql=True, own=True),
        ]}
        self.assertEqual(mt._format_code_section(code, 200, 0, "индекс модулей"), [
            "## Код (4 строк в 3 процедурах, 2 модулях; с именем таблицы SQL: 1 процедур)", "",
            "Поиск: `Справочники.Склады`, `Справочник_Склады` (SQL), без учёта регистра. Источник: индекс модулей", "",
            "- **Документ.Волна / МодульОбъекта**",
            "   - ОбработкаПроведения: стр. 10, 15",
            "   - (вне процедур): стр. 40",
            "- **Справочник.Склады / МодульМенеджера** (сам объект)",
            "   - Получить: стр. 7  [SQL]",
            "",
        ])

    def test_no_hits_with_commented(self):
        commented = [hit("Документ", f"Д{i:02}", "МодульОбъекта", 1, "П" if i == 0 else None) for i in range(12)]
        out = mt._format_code_section({"patterns": PATTERNS[:1], "hits": [], "commented": commented}, 200, 0, "файлы")
        self.assertEqual(out[0], "## Код (0 строк в 0 процедурах, 0 модулях)")
        self.assertEqual(out[4], "В закомментированных строках (не считаются): 12 строк - Документ.Д00.П, "
                                 "Документ.Д01, Документ.Д02, Документ.Д03, Документ.Д04, Документ.Д05, Документ.Д06, "
                                 "Документ.Д07, Документ.Д08, Документ.Д09 и ещё 2")
        self.assertEqual(out[-2:], ["Обращений в коде не найдено.", ""])

    def test_many_lines_in_procedure(self):
        code = {"patterns": PATTERNS, "commented": [],
                "hits": [hit("Документ", "Волна", "МодульОбъекта", n, "Заполнить") for n in range(1, 12)]}
        out = mt._format_code_section(code, 200, 0, "")
        self.assertIn("   - Заполнить: стр. 1, 2, 3, 4, 5, 6, 7, 8 … ещё 3", out)

    def test_paging(self):
        code = {"patterns": PATTERNS, "commented": [], "hits": [
            hit("Документ", "Волна", "МодульОбъекта", 1, "А"),
            hit("Документ", "Волна", "МодульОбъекта", 2, "Б"),
            hit("Документ", "Волна", "МодульМенеджера", 3, "В"),
        ]}
        first = mt._format_code_section(code, 2, 0, "")
        self.assertIn("Показаны процедуры 1-2 из 3.", first)
        self.assertEqual(first[-3:], ["", "… ещё 1 процедур: find_object_references(..., offset=2)", ""])
        self.assertNotIn("   - В: стр. 3", first)
        last = mt._format_code_section(code, 2, 2, "")
        self.assertIn("Показаны процедуры 3-3 из 3.", last)
        self.assertEqual(last[-3:], ["- **Документ.Волна / МодульМенеджера**", "   - В: стр. 3", ""])


if __name__ == "__main__":
    unittest.main()
