# -*- coding: utf-8 -*-
"""Модульні тести чистих допоміжних функцій mcp_server.py (без звернень до даних Qdrant і сервісу ембедингів).

Покрито: cap_response (обрізка по межі рядка, позначка, межа), _cache_fresh, _name_words, _stem, _query_stems,
_copies_index / _copy_of / _copies_after_originals, _outside_procedures, _with_leading_comments, _range_cut_notes,
_module_items, _format_outline, _procedure_code_excerpt, _sql_call_pattern (у т.ч. обгортки SQL_PROC_WRAPPERS),
_in_sql_comment, _sql_access_kind, _sql_call_entries, _hit_key, _defined_type_name, _source_label,
_all_of_kind_suffix, _proc_label, _proc_key, _is_global_method, form_module_name, _form_name_for_module,
_chunk_group_key, _is_indexed_field, _field_flags, _refs_text, _form_element_line.

Функції, що читають індекс (_name_index, _copies_index, config_files.module_file_line), підмінено малими
підробками - тести не залежать від вмісту індексу WMS. Потрібен лише fastmcp (є в контейнері mcp-server); Qdrant
не потрібен - без нього імпорт mcp_server не чекає його готовності (QDRANT_WAIT_TIMEOUT=0). Без fastmcp - пропуск.

Запуск (з кореня репозиторію):
  MSYS_NO_PATHCONV=1 docker compose run --rm --no-deps -T -v "$(pwd -W)/mcp:/app" mcp-server \
      python -m unittest tests.test_server_helpers -v
"""
import os
import re
import socket
import sys
import time
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _qdrant_reachable() -> bool:
    try:
        with socket.create_connection((os.environ.get("QDRANT_HOST", "localhost"),
                                       int(os.environ.get("QDRANT_PORT", "6333"))), timeout=3):
            return True
    except OSError:
        return False


# Локально без залежностей сервера (fastmcp) - пропуск, а не помилка імпорту
import importlib.util  # noqa: E402
SERVER = importlib.util.find_spec("fastmcp") is not None   # mcp_server імпортується (без даних Qdrant)
QDRANT = SERVER and _qdrant_reachable()
if SERVER:
    # test_sql_tools підставляє заглушку config (unittest discover імпортує його раніше) - серверу потрібен справжній
    if not hasattr(sys.modules.get("config"), "QDRANT_HOST"):
        sys.modules.pop("config", None)
    if not QDRANT:
        # Імпорт не чекає /readyz недоступного Qdrant. Змінна оточення не допоможе, якщо config уже імпортовано
        # іншим тестовим модулем (unittest discover) - тому й значення в самому модулі
        os.environ["QDRANT_WAIT_TIMEOUT"] = "0"
        import config  # noqa: E402
        config.QDRANT_WAIT_TIMEOUT = 0
    import logging
    logging.getLogger("httpx").setLevel(logging.WARNING)  # без журналу кожного запиту до Qdrant
    os.environ.setdefault("QDRANT_WAIT_TIMEOUT", "15")
    import mcp_server as srv  # noqa: E402


class Patch:
    """Тимчасова заміна атрибутів модулів; відновлення в tearDown."""
    def setUp(self):
        self._saved = []

    def patch(self, obj, name, value):
        self._saved.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def tearDown(self):
        for obj, name, value in reversed(self._saved):
            setattr(obj, name, value)


def fake_name_index(objects):
    """Підробка _name_index: для колекції об'єктів - заданий список (той самий об'єкт списку при кожному
    виклику, як справжній кеш), для інших колекцій - порожньо."""
    def _name_index(collection, fields):
        return objects if collection == srv.COLLECTION_OBJECTS else []
    return _name_index


# ------------------------------------------------------------------------------------------- cap_response
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestCapResponse(unittest.TestCase):
    def test_short_text_unchanged(self):
        self.assertEqual(srv.cap_response("Справочник.Номенклатура", limit=100), "Справочник.Номенклатура")

    def test_text_exactly_at_limit_unchanged(self):
        text = "х" * 50
        self.assertEqual(srv.cap_response(text, limit=50), text)

    def test_non_string_passthrough(self):
        self.assertIsNone(srv.cap_response(None, limit=5))
        self.assertEqual(srv.cap_response(["a"] * 10, limit=1), ["a"] * 10)

    def test_cut_at_line_boundary_with_marker(self):
        text = "".join(f"Строка{i:03d}\n" for i in range(5))  # 5 рядків по 10 символів = 50
        out = srv.cap_response(text, limit=25)
        # Останній \n до межі 25 - позиція 19: два цілі рядки, без половини третього
        self.assertTrue(out.startswith("Строка000\nСтрока001\n\n⚠️ обрезано"), out)
        self.assertNotIn("Строка002", out)
        self.assertIn("показано 19 из 50 символов", out)
        self.assertIn("get_module_outline", out)

    def test_hard_cut_when_no_newline(self):
        text = "Ж" * 100
        out = srv.cap_response(text, limit=40)
        self.assertTrue(out.startswith("Ж" * 40 + "\n\n⚠️ обрезано: показано 40 из 100"), out[:80])

    def test_hard_cut_when_newline_too_early(self):
        # Перенос рядка ближче до початку, ніж limit//2 - ріжемо по межі, а не втрачаємо більшу частину
        text = "Шапка\n" + "Т" * 100
        out = srv.cap_response(text, limit=40)
        self.assertIn("показано 40 из 106", out)
        self.assertTrue(out.startswith("Шапка\n" + "Т" * 34 + "\n\n⚠️"))


# ------------------------------------------------------------------------------------------- _cache_fresh
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestCacheFresh(unittest.TestCase):
    def test_empty_cache_not_fresh(self):
        self.assertFalse(srv._cache_fresh(None, "2026-12-04T10:00", 10, 60))
        self.assertFalse(srv._cache_fresh({}, "2026-12-04T10:00", 10, 60))

    def test_expired_ttl(self):
        cached = {"time": time.time() - 120, "count": 10, "loaded_at": "L1"}
        self.assertFalse(srv._cache_fresh(cached, "L1", 10, 60))

    def test_loaded_at_decides_count_ignored(self):
        cached = {"time": time.time(), "count": 10, "loaded_at": "L1"}
        # Під час загрузки число точок росте - кеш однаково годен, поки loaded_at той самий
        self.assertTrue(srv._cache_fresh(cached, "L1", 999, 60))
        # Нова загрузка (навіть з тим самим числом точок) - кеш застарів
        self.assertFalse(srv._cache_fresh(cached, "L2", 10, 60))

    def test_without_loaded_at_count_decides(self):
        cached = {"time": time.time(), "count": 10}
        self.assertTrue(srv._cache_fresh(cached, None, 10, 60))
        self.assertFalse(srv._cache_fresh(cached, None, 11, 60))


# ------------------------------------------------------------------------------------------- слова і основи
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestNameWordsAndStems(unittest.TestCase):
    def test_camel_case_split(self):
        self.assertEqual(srv._name_words("СлужебныйВносВыносДенег"), ["служебный", "внос", "вынос", "денег"])

    def test_underscore_and_single_letter(self):
        self.assertEqual(srv._name_words("Выполнить_Z_Отчет"), ["выполнить", "z", "отчет"])

    def test_abbreviation_and_digits(self):
        self.assertEqual(srv._name_words("ПолучитьHTTPЗапрос"), ["получить", "http", "запрос"])
        self.assertEqual(srv._name_words("XMLСтрока"), ["xml", "строка"])
        self.assertEqual(srv._name_words("ОбработкаЗаполнения2"), ["обработка", "заполнения", "2"])

    def test_empty(self):
        self.assertEqual(srv._name_words(""), [])
        self.assertEqual(srv._name_words(None), [])

    def test_stem_lengths(self):
        self.assertEqual(srv._stem("номенклатура"), "номен")
        self.assertEqual(srv._stem("склад"), "скла")    # 5 букв - 4
        self.assertEqual(srv._stem("цена"), "цена")     # коротке - ціле

    def test_query_stems_skip_stop_and_short_dedupe(self):
        words = ["номенклатура", "для", "по", "номенклатуры", "цена", "ок", "склады"]
        self.assertEqual(srv._query_stems(words), ["номен", "цена", "склад"])


# ------------------------------------------------------------------------------------------- копії об'єктів
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestCopies(Patch, unittest.TestCase):
    OBJECTS = [
        {"object_type": "Справочник", "object_name": "Номенклатура"},
        {"object_type": "Справочник", "object_name": "Номенклатура_old"},
        {"object_type": "Справочник", "object_name": "Номенклатура1"},
        {"object_type": "Справочник", "object_name": "Склады"},
        {"object_type": "Обработка", "object_name": "ЗагрузкаЗаказов"},
        {"object_type": "Обработка", "object_name": "ЗагрузкаЗаказов_2025_01_07"},
        {"object_type": "Документ", "object_name": "Номенклатура_old"},  # оригіналу цього виду немає
        {"object_type": "Обработка", "object_name": "Тест"},              # суфікс з початку імені - не копія
    ]

    def setUp(self):
        super().setUp()
        self.patch(srv, "_name_index", fake_name_index(self.OBJECTS))
        self.patch(srv, "_copies_cache", {})

    def test_copies_index(self):
        self.assertEqual(srv._copies_index(), {
            ("Справочник", "Номенклатура_old"): "Номенклатура",
            ("Справочник", "Номенклатура1"): "Номенклатура",
            ("Обработка", "ЗагрузкаЗаказов_2025_01_07"): "ЗагрузкаЗаказов",
        })

    def test_copy_of(self):
        self.assertEqual(srv._copy_of("Справочник", "Номенклатура_old"), "Номенклатура")
        self.assertIsNone(srv._copy_of("Справочник", "Номенклатура"))
        self.assertIsNone(srv._copy_of("Документ", "Номенклатура_old"))

    def test_copies_after_originals(self):
        items = [("Справочник", "Номенклатура_old"), ("Справочник", "Склады"),
                 ("Справочник", "Номенклатура"), ("Документ", "Номенклатура_old"),
                 ("Справочник", "Номенклатура1")]
        self.assertEqual(srv._copies_after_originals(items, key=lambda it: it), [
            ("Справочник", "Склады"),
            ("Справочник", "Номенклатура"), ("Справочник", "Номенклатура_old"), ("Справочник", "Номенклатура1"),
            ("Документ", "Номенклатура_old"),
        ])

    def test_copy_stays_when_original_absent(self):
        items = [{"t": "Справочник", "n": "Номенклатура_old"}, {"t": "Справочник", "n": "Склады"}]
        self.assertEqual(srv._copies_after_originals(items, key=lambda it: (it["t"], it["n"])), items)


# ------------------------------------------------------------------------------------------- модуль: оглавлення, діапазони
MODULE_CODE = "\n".join([
    "Перем мКэшНоменклатуры Экспорт;",          # 1
    "",                                         # 2
    "// Заполняет табличную часть",             # 3
    "&НаСервере",                               # 4
    "Процедура ЗаполнитьТовары() Экспорт",      # 5
    "\tТовары.Очистить();",                     # 6
    "КонецПроцедуры",                           # 7
    "",                                         # 8
    "Функция ПолучитьЦену(Номенклатура)",       # 9
    "\tВозврат 0;",                             # 10
    "КонецФункции",                             # 11
    "",                                         # 12
    "мКэшНоменклатуры = Новый Соответствие;",   # 13
])
MODULE = {
    "module_name": "МодульОбъекта", "lines_count": 13, "procedures_count": 1, "functions_count": 1,
    "procedures": [{"name": "ЗаполнитьТовары", "type": "Процедура", "signature": "Процедура ЗаполнитьТовары()",
                    "is_export": True, "start_line": 5, "end_line": 7, "calls_to": ["Товары.Очистить"]}],
    "functions": [{"name": "ПолучитьЦену", "type": "Функция", "signature": "Функция ПолучитьЦену(Номенклатура)",
                   "start_line": 9, "end_line": 11}],
    "code": MODULE_CODE,
}


@unittest.skipUnless(SERVER, "нет fastmcp")
class TestModuleHelpers(Patch, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.patch(srv.config_files, "module_file_line", lambda *a, **k: "")  # без вивантаження

    def test_module_items_sorted(self):
        module = {"procedures": [{"name": "Б", "start_line": 30}], "functions": [{"name": "А", "start_line": 10}]}
        self.assertEqual([it["name"] for it in srv._module_items(module)], ["А", "Б"])
        self.assertEqual(srv._module_items({"procedures": None}), [])

    def test_outside_procedures(self):
        lines = MODULE_CODE.split("\n")
        out = srv._outside_procedures(lines, srv._module_items(MODULE))
        self.assertEqual([n for n, _ in out], [1, 2, 3, 4, 8, 12, 13])
        self.assertEqual(out[-1], (13, "мКэшНоменклатуры = Новый Соответствие;"))

    def test_with_leading_comments(self):
        lines = MODULE_CODE.split("\n")
        self.assertEqual(srv._with_leading_comments(lines, 5), 3)  # коментар + &НаСервере
        self.assertEqual(srv._with_leading_comments(lines, 9), 9)  # над функцією порожній рядок
        self.assertEqual(srv._with_leading_comments(lines, 1), 1)

    def test_range_cut_notes(self):
        items = [{"name": "ЗаполнитьТовары", "start_line": 10, "end_line": 20},
                 {"name": "ПолучитьЦену", "start_line": 25, "end_line": 40},
                 {"name": "БезСтрок"}]
        notes = srv._range_cut_notes(items, 15, 30)
        self.assertEqual(len(notes), 2, notes)
        self.assertIn("ЗаполнитьТовары начинается раньше - строки 10-20 (from_line=10", notes[0])
        self.assertIn("ПолучитьЦену продолжается до строки 40 (to_line=40", notes[1])
        self.assertTrue(all(n.startswith("ℹ️") for n in notes))

    def test_range_cut_notes_exact_bounds(self):
        items = [{"name": "ЗаполнитьТовары", "start_line": 10, "end_line": 20}]
        self.assertEqual(srv._range_cut_notes(items, 10, 20), [])
        self.assertEqual(srv._range_cut_notes(items, 1, 100), [])

    def test_format_outline(self):
        out = srv._format_outline("Документ", "ЗаказКлиента", MODULE)
        self.assertEqual(out[:3], ["Объект: Документ.ЗаказКлиента", "Модуль: МодульОбъекта",
                                   "Строк: 13, процедур: 1, функций: 1"])
        self.assertIn("5-7 | П | Процедура ЗаполнитьТовары() Экспорт | 1", out)
        self.assertIn("9-11 | Ф | Функция ПолучитьЦену(Номенклатура) | 0", out)
        self.assertIn("Переменные модуля (1):", out)
        self.assertIn("1 | Перем мКэшНоменклатуры Экспорт;", out)
        # Коментар і директива над процедурою - не «код вне процедур»
        self.assertIn("Код вне процедур (основная программа): 1 строк, строки 13-13", out)

    def test_format_outline_file_line_and_no_code(self):
        self.patch(srv.config_files, "module_file_line",
                   lambda *a, **k: "Файл: Documents/ЗаказКлиента/Ext/ObjectModule.bsl")
        module = {k: v for k, v in MODULE.items() if k != "code"}
        out = srv._format_outline("Документ", "ЗаказКлиента", module)
        self.assertEqual(out[2], "Файл: Documents/ЗаказКлиента/Ext/ObjectModule.bsl")
        self.assertTrue(out[-1].startswith("ℹ️ Полного текста модуля в индексе нет"))

    def test_format_outline_empty_module(self):
        out = srv._format_outline("ОбщийМодуль", "ОбщегоНазначения", {"module_name": "Модуль", "code": "// пусто"})
        self.assertIn("(процедур и функций нет)", out)
        self.assertFalse(any(l.startswith("Код вне процедур") for l in out))


# ------------------------------------------------------------------------------------------- фрагмент коду процедури
def long_proc(n_body: int = 48) -> dict:
    lines = ["Процедура ПровестиДокумент(Отказ)"] + [f"\tДействие{i}();" for i in range(n_body)] + ["КонецПроцедуры"]
    return {"object_type": "Документ", "object_name": "РеализацияТоваров", "module_name": "МодульОбъекта",
            "procedure_name": "ПровестиДокумент", "start_line": 100, "full_code": "\n".join(lines)}


@unittest.skipUnless(SERVER, "нет fastmcp")
class TestProcedureCodeExcerpt(unittest.TestCase):
    def test_short_procedure_whole(self):
        p = {"full_code": "Процедура А()\n\tБ();\nКонецПроцедуры", "start_line": 5}
        self.assertEqual(srv._procedure_code_excerpt(p), ("Процедура А()\n\tБ();\nКонецПроцедуры", ""))
        # Вікно на всю коротку процедуру - теж ціла, без позначки
        self.assertEqual(srv._procedure_code_excerpt(p, (5, 7))[1], "")

    def test_long_procedure_head(self):
        text, note = srv._procedure_code_excerpt(long_proc())   # 50 рядків: 100-149
        lines = text.split("\n")
        self.assertEqual(len(lines), srv.PROC_EXCERPT_LINES + 1)
        self.assertEqual(lines[0], "Процедура ПровестиДокумент(Отказ)")
        self.assertEqual(lines[-1], "// ... строки 130-149 пропущены")
        self.assertIn("показаны строки 100-129 из 100-149", note)
        self.assertIn("find_procedure_code('Документ', 'РеализацияТоваров', 'ПровестиДокумент', "
                      "module_name='МодульОбъекта')", note)

    def test_window_in_middle(self):
        text, note = srv._procedure_code_excerpt(long_proc(), (120, 125))
        lines = text.split("\n")
        self.assertEqual(lines[0], "Процедура ПровестиДокумент(Отказ)")
        self.assertEqual(lines[1], "// ... строки 101-119 пропущены")
        self.assertEqual(lines[2:8], [f"\tДействие{i}();" for i in range(19, 25)])  # рядки 120-125
        self.assertEqual(lines[8:], ["// ... строки 126-149 пропущены"])
        self.assertIn("показаны строки 100, 120-125 из 100-149 (найденный фрагмент)", note)

    def test_window_at_start_contiguous(self):
        text, note = srv._procedure_code_excerpt(long_proc(), (101, 105))
        lines = text.split("\n")
        self.assertEqual(lines[0], "Процедура ПровестиДокумент(Отказ)")
        self.assertEqual(lines[1], "\tДействие0();")
        self.assertEqual(lines[-1], "// ... строки 106-149 пропущены")
        self.assertEqual(len(lines), 7)
        self.assertIn("показаны строки 100-105 из 100-149", note)

    def test_window_limited_to_window_excerpt_lines(self):
        text, note = srv._procedure_code_excerpt(long_proc(200), (110, 290))
        lines = text.split("\n")
        # оголошення + пропуск + WINDOW_EXCERPT_LINES рядків вікна + пропуск у кінці
        self.assertEqual(len(lines), srv.WINDOW_EXCERPT_LINES + 3)
        self.assertIn(f"110-{110 + srv.WINDOW_EXCERPT_LINES - 1}", note)

    def test_window_outside_procedure_falls_back_to_head(self):
        text, note = srv._procedure_code_excerpt(long_proc(), (500, 510))
        self.assertIn("показаны строки 100-129 из 100-149", note)


# ------------------------------------------------------------------------------------------- виклики SQL з 1С
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestSqlCallPattern(Patch, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.patch(srv, "SQL_PROC_WRAPPERS", ["ВыполнитьПроцедуруSQL"])
        self.p = srv._sql_call_pattern("ВыгрузитьОстатки")

    def assertMatches(self, text):
        self.assertTrue(self.p.search(text), text)

    def assertNoMatch(self, text):
        self.assertIsNone(self.p.search(text), text)

    def test_exec_forms(self):
        self.assertMatches('Команда.CommandText = "exec [dbo].[ВыгрузитьОстатки] @Склад";')
        self.assertMatches('Текст = "EXEC @rc = ВыгрузитьОстатки 1";')
        self.assertMatches('|execute WMS.dbo.ВыгрузитьОстатки')

    def test_function_and_table_forms(self):
        self.assertMatches('|select * from dbo.ВыгрузитьОстатки(&Дата)')
        self.assertMatches('|from ВыгрузитьОстатки')
        self.assertMatches('|select top 10 * from [dbo].[ВыгрузитьОстатки] t')
        self.assertMatches('|INNER JOIN dbo.ВыгрузитьОстатки AS О ON О.Ид = Т.Ид')

    def test_wrapper_call(self):
        self.assertMatches('Результат = ВыполнитьПроцедуруSQL("ВыгрузитьОстатки", Параметры);')
        self.assertMatches('ОбщегоНазначенияSQL.ВыполнитьПроцедуруSQL("[dbo].ВыгрузитьОстатки")')

    def test_no_match(self):
        self.assertNoMatch('exec ВыгрузитьОстаткиНовые')           # інше ім'я з тим самим початком
        self.assertNoMatch('ВыгрузитьОстатки();')                   # процедура 1С з тим самим ім'ям
        self.assertNoMatch('Сообщить("ВыгрузитьОстатки")')
        self.assertNoMatch('МояВыполнитьПроцедуруSQL("ВыгрузитьОстатки")')  # не обгортка, а інше ім'я

    def test_wrapper_ignored_without_setting(self):
        self.patch(srv, "SQL_PROC_WRAPPERS", [])
        p = srv._sql_call_pattern("ВыгрузитьОстатки")
        self.assertIsNone(p.search('ВыполнитьПроцедуруSQL("ВыгрузитьОстатки", Параметры)'))
        self.assertTrue(p.search('exec ВыгрузитьОстатки'))

    def test_name_with_schema_and_list(self):
        p = srv._sql_call_pattern(["[dbo].[Документ_Счет]", "Документ_Счет_Товары"])
        self.assertTrue(p.search('|from Документ_Счет as С'))
        self.assertTrue(p.search('|left join dbo.Документ_Счет_Товары Т on 1=1'))
        self.assertIsNone(p.search('|from Документ_СчетФактура'))

    def test_in_sql_comment(self):
        self.assertTrue(srv._in_sql_comment('|--exec [dbo].[ВыгрузитьОстатки]', self.p))
        self.assertFalse(srv._in_sql_comment('|exec [dbo].[ВыгрузитьОстатки] -- выгрузка', self.p))
        self.assertFalse(srv._in_sql_comment('|-- старое\n', self.p))  # совпадений нет - не комментарий


@unittest.skipUnless(SERVER, "нет fastmcp")
class TestSqlAccessKind(unittest.TestCase):
    NAMES = ["[dbo].[Остатки]"]

    def kind(self, text, before=None):
        return srv._sql_access_kind(text, self.NAMES, before)

    def test_write(self):
        self.assertEqual(self.kind('|insert into dbo.Остатки (Ид) values (1)'), "пишет")
        self.assertEqual(self.kind('|update top (5) Остатки set Кол = 0'), "пишет")
        self.assertEqual(self.kind('|delete from [dbo].[Остатки] where Ид = 1'), "пишет")
        self.assertEqual(self.kind('|truncate table Остатки'), "пишет")
        self.assertEqual(self.kind('|select * into Остатки from #т'), "пишет")

    def test_read(self):
        self.assertEqual(self.kind('|from dbo.Остатки with (nolock)'), "читает")
        self.assertEqual(self.kind('|inner join Остатки О on О.Ид = Т.Ид'), "читает")
        self.assertEqual(self.kind('|select * into #т from Остатки'), "читает")

    def test_call(self):
        self.assertEqual(self.kind('exec Остатки'), "вызывает")

    def test_update_through_alias_above(self):
        before = ['|update О set Кол = 0', '|']
        self.assertEqual(self.kind('|from dbo.Остатки as О', before), "пишет")

    def test_delete_verb_on_line_above(self):
        self.assertEqual(self.kind('|from Остатки', ['|DELETE']), "пишет")

    def test_other_statement_above_stops_search(self):
        # update другої таблиці вище, потім новий оператор select - читання
        before = ['|update О set Кол = 0 from Т as О;', '|select *']
        self.assertEqual(self.kind('|from Остатки as О', before), "читает")

    def test_commented_lines_above_ignored(self):
        self.assertEqual(self.kind('|from Остатки', ['//|DELETE']), "читает")


@unittest.skipUnless(SERVER, "нет fastmcp")
class TestSmallSqlHelpers(unittest.TestCase):
    def test_sql_call_entries(self):
        self.assertEqual(srv._sql_call_entries(["ВыгрузитьОстатки", {"name": "udf_Цена", "kind": "func"}]),
                         [{"name": "ВыгрузитьОстатки", "kind": ""}, {"name": "udf_Цена", "kind": "func"}])
        self.assertEqual(srv._sql_call_entries(None), [])

    def test_hit_key(self):
        h = {"object_type": "ОбщийМодуль", "object_name": "ОбменSQL", "module_name": "Модуль", "line": 42,
             "text": "exec X", "proc": "Выгрузить"}
        self.assertEqual(srv._hit_key(h), ("ОбщийМодуль", "ОбменSQL", "Модуль", 42))


# ------------------------------------------------------------------------------------------- підписки на події
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestSubscriptionSources(Patch, unittest.TestCase):
    OBJECTS = [
        {"object_type": "Документ", "object_name": "ЗаказКлиента"},
        {"object_type": "Документ", "object_name": "АктСверки"},
        {"object_type": "Справочник", "object_name": "Номенклатура"},
        {"object_type": "ОпределяемыйТип", "object_name": "ВладелецФайлов",
         "properties": {"Тип": ["СправочникСсылка.Номенклатура", "ДокументСсылка.ЗаказКлиента"]}},
    ]

    def setUp(self):
        super().setUp()
        self.patch(srv, "_name_index", fake_name_index(self.OBJECTS))

    def test_defined_type_name(self):
        self.assertEqual(srv._defined_type_name("ОпределяемыйТип.ВладелецФайлов"), "ВладелецФайлов")
        self.assertEqual(srv._defined_type_name("DefinedType.ВладелецФайлов"), "ВладелецФайлов")
        self.assertIsNone(srv._defined_type_name("ДокументОбъект.ЗаказКлиента"))

    def test_source_label(self):
        self.assertEqual(srv._source_label("Документ (все)"),
                         "Документ - ВСЕ объекты вида (набор типов TypeSet)")
        self.assertEqual(srv._source_label("DefinedType.ВладелецФайлов"),
                         "ОпределяемыйТип.ВладелецФайлов - все типы, входящие в определяемый тип (TypeSet)")
        self.assertEqual(srv._source_label("ДокументОбъект.ЗаказКлиента"), "ДокументОбъект.ЗаказКлиента")

    def test_all_of_kind_suffix_lists_objects_sorted(self):
        out = srv._all_of_kind_suffix("Документ (все)")
        self.assertIn("ЛЮБОГО объекта вида «Документ»", out)
        self.assertIn("Сейчас объектов этого вида в конфигурации: 2 - АктСверки, ЗаказКлиента", out)
        self.assertNotIn("Номенклатура", out)

    def test_all_of_kind_suffix_no_objects(self):
        out = srv._all_of_kind_suffix("БизнесПроцесс (все)")
        self.assertIn("ЛЮБОГО объекта вида «БизнесПроцесс»", out)
        self.assertNotIn("Сейчас объектов", out)

    def test_all_of_kind_suffix_truncates(self):
        self.patch(srv, "ALL_OF_KIND_SHOWN", 1)
        self.assertIn(": 2 - АктСверки и ещё 1", srv._all_of_kind_suffix("Документ (все)"))

    def test_all_of_kind_suffix_defined_type(self):
        out = srv._all_of_kind_suffix("ОпределяемыйТип.ВладелецФайлов")
        self.assertIn("Сейчас в определяемом типе: СправочникСсылка.Номенклатура, ДокументСсылка.ЗаказКлиента", out)
        out = srv._all_of_kind_suffix("ОпределяемыйТип.Неизвестный")
        self.assertIn('get_object_metadata("ОпределяемыйТип", "Неизвестный")', out)

    def test_all_of_kind_suffix_plain_source(self):
        self.assertEqual(srv._all_of_kind_suffix("ДокументОбъект.ЗаказКлиента"), "")


# ------------------------------------------------------------------------------------------- процедури: ключі, мітки, глобальні
PROC = {"object_type": "ОбщийМодуль", "object_name": "ОбщегоНазначения", "module_name": "Модуль",
        "procedure_name": "СообщитьПользователю", "is_export": True, "start_line": 10, "end_line": 25}


@unittest.skipUnless(SERVER, "нет fastmcp")
class TestProcedureLabels(unittest.TestCase):
    def test_proc_key(self):
        self.assertEqual(srv._proc_key(PROC),
                         ("ОбщийМодуль", "ОбщегоНазначения", "Модуль", "СообщитьПользователю"))

    def test_proc_label(self):
        self.assertEqual(srv._proc_label(PROC),
                         "ОбщийМодуль.ОбщегоНазначения.Модуль.СообщитьПользователю Экспорт (стр. 10-25)")
        self.assertEqual(srv._proc_label({**PROC, "decl_line": 14}),
                         "ОбщийМодуль.ОбщегоНазначения.Модуль.СообщитьПользователю Экспорт (стр. 10-25, объявл. 14)")
        p = {**PROC, "is_export": False}
        self.assertEqual(srv._proc_label(p, with_lines=False),
                         "ОбщийМодуль.ОбщегоНазначения.Модуль.СообщитьПользователю")

    def test_is_global_method(self):
        self.assertTrue(srv._is_global_method(PROC, {"ОбщегоНазначения"}))
        self.assertFalse(srv._is_global_method(PROC, {"ОбщегоНазначенияКлиент"}))
        self.assertFalse(srv._is_global_method({**PROC, "is_export": False}, {"ОбщегоНазначения"}))
        app = {"object_type": "Конфигурация", "object_name": "Конфигурация", "is_export": True,
               "module_name": "МодульУправляемогоПриложения"}
        self.assertTrue(srv._is_global_method(app, set()))
        self.assertFalse(srv._is_global_method({**app, "module_name": "МодульСеанса"}, set()))
        # Експортна процедура модуля об'єкта - не глобальна, навіть якщо ім'я об'єкта збігається
        self.assertFalse(srv._is_global_method({**PROC, "object_type": "Справочник"}, {"ОбщегоНазначения"}))

    def test_chunk_group_key(self):
        pl = {"object_type": "Документ", "object_name": "ЗаказКлиента", "module_name": "МодульОбъекта",
              "procedure_name": "ОбработкаПроведения", "chunk_index": 3}
        self.assertEqual(srv._chunk_group_key(pl),
                         ("Документ", "ЗаказКлиента", "МодульОбъекта", "ОбработкаПроведения"))
        # Чанк модуля (поза процедурами): порожнє ім'я процедури - None, групуються разом
        self.assertEqual(srv._chunk_group_key({**pl, "procedure_name": ""}),
                         srv._chunk_group_key({**pl, "procedure_name": None}))
        self.assertIsNone(srv._chunk_group_key({**pl, "procedure_name": ""})[3])


# ------------------------------------------------------------------------------------------- форми
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestFormModuleNames(unittest.TestCase):
    def test_form_module_name(self):
        self.assertEqual(srv.form_module_name("ФормаЭлемента"), "МодульФормы_ФормаЭлемента")
        self.assertEqual(srv.form_module_name("Остатки.ФормаСписка"), "Остатки.МодульФормы_ФормаСписка")

    def test_form_name_for_module(self):
        self.assertEqual(srv._form_name_for_module("Справочник", "Номенклатура", "МодульФормы_ФормаЭлемента"),
                         "ФормаЭлемента")
        self.assertEqual(srv._form_name_for_module("ВнешнийИсточникДанных", "WMS", "Остатки.МодульФормы_ФормаСписка"),
                         "Остатки.ФормаСписка")
        self.assertIsNone(srv._form_name_for_module("Справочник", "Номенклатура", "МодульОбъекта"))
        self.assertIsNone(srv._form_name_for_module("Справочник", "Номенклатура", None))

    def test_common_form(self):
        self.assertEqual(srv._form_name_for_module("ОбщаяФорма", "ФормаВыбораПериода", "МодульФормы"),
                         "ФормаВыбораПериода")
        self.assertIsNone(srv._form_name_for_module("ОбщаяФорма", "ФормаВыбораПериода", "МодульОбъекта"))

    def test_round_trip(self):
        for form in ("ФормаДокумента", "Т.ФормаЗаписи"):
            self.assertEqual(srv._form_name_for_module("Документ", "Х", srv.form_module_name(form)), form)


@unittest.skipUnless(SERVER, "нет fastmcp")
class TestFormElementLine(unittest.TestCase):
    """Рядок елемента get_form_structure: колонки ТабличногоПоля звичайної форми."""
    TF = {"name": "Товары", "type": "ТабличноеПоле",
          "events": [{"event": "Выбор", "handler": "ТоварыВыбор"}],
          "columns": [{"name": "НомерСтроки", "title": "N"},
                      {"name": "Товар", "title": "Товар", "type": "Справочник.Товары", "edit": "ПолеВвода"},
                      {"name": "Количество", "type": "Число(7,0)", "edit": "ПолеВвода"}]}

    def test_columns_short(self):
        """Без full - імена, заголовок лише відмінний від імені; без типу."""
        self.assertEqual(srv._form_element_line(self.TF),
                         "- ТабличноеПоле **Товары**: Выбор → ТоварыВыбор; колонки (3): НомерСтроки «N», Товар, "
                         "Количество")

    def test_columns_full(self):
        self.assertEqual(srv._form_element_line(self.TF, full=True),
                         "- ТабличноеПоле **Товары**: Выбор → ТоварыВыбор; колонки (3): НомерСтроки «N», "
                         "Товар (Справочник.Товары, ПолеВвода), Количество (Число(7,0), ПолеВвода)")

    def test_columns_cut(self):
        el = {"name": "Т", "type": "ТабличноеПоле",
              "columns": [{"name": f"К{i}"} for i in range(srv.FORM_COLUMNS_SHOWN + 3)]}
        line = srv._form_element_line(el)
        self.assertIn(f"колонки ({srv.FORM_COLUMNS_SHOWN + 3}): К0, ", line)
        self.assertTrue(line.endswith(f"К{srv.FORM_COLUMNS_SHOWN - 1} … ещё 3 - section=\"elements\""), line)
        self.assertNotIn("…", srv._form_element_line(el, full=True))

    def test_pages_and_buttons_unchanged(self):
        el = {"name": "Панель1", "type": "Панель", "pages": [{"name": "Стр1", "title": "Основная"},
                                                             {"name": "Стр2", "title": "Стр2"}]}
        self.assertEqual(srv._form_element_line(el), "- Панель **Панель1**; страницы: Стр1 «Основная», Стр2")
        line = srv._form_element_line({"name": "П", "type": "КоманднаяПанель"}, [{"text": "OK"}])
        self.assertEqual(line, "- КоманднаяПанель **П**; кнопки: OK")


# ------------------------------------------------------------------------------------------- поля і посилання
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestFieldFlagsAndRefs(unittest.TestCase):
    def test_is_indexed_field(self):
        self.assertTrue(srv._is_indexed_field({"Индексирование": "Индексировать"}))
        self.assertTrue(srv._is_indexed_field({"indexing": "IndexWithAdditionalOrder"}))
        self.assertFalse(srv._is_indexed_field({"Индексирование": "НеИндексировать"}))
        self.assertFalse(srv._is_indexed_field({}))

    def test_field_flags(self):
        self.assertEqual(srv._field_flags({"Индексирование": "Индексировать", "ПроверкаЗаполнения": "Выдавать ошибку"}),
                         " [индекс; обязательное]")
        self.assertEqual(srv._field_flags({"indexing": "IndexWithAdditionalOrder", "master": True,
                                           "main_filter": True}),
                         " [индекс с доп. упорядочиванием; ведущее; основной отбор]")
        self.assertEqual(srv._field_flags({"Индексирование": "Индексировать с доп. упорядочиванием"}),
                         " [индекс с доп. упорядочиванием]")
        self.assertEqual(srv._field_flags({"ПроверкаЗаполнения": "НеПроверять", "Ведущее": False}), "")

    def test_refs_text(self):
        self.assertEqual(srv._refs_text(0, []), "в коде не найдено")
        self.assertEqual(srv._refs_text(2, ["МодульОбъекта:10 ПриЗаписи", "МодульФормы_ФормаЭлемента:5"]),
                         "МодульОбъекта:10 ПриЗаписи, МодульФормы_ФормаЭлемента:5")
        self.assertEqual(srv._refs_text(7, ["МодульОбъекта:10"]), "МодульОбъекта:10 … всего 7")



# ------------------------------------------------------------------------------------------- кеші і прогрів
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestCacheRebuild(Patch, unittest.TestCase):
    """Кеш перебудовується в новий словник: потік, що тримає старий, не бачить його порожнім."""

    def setUp(self):
        super().setUp()
        # збирання підміняє глобальні словники - повернути справжні
        self._corpus, self._lex = srv._code_corpus_cache, srv._lex_index_cache

    def tearDown(self):
        srv._code_corpus_cache, srv._lex_index_cache = self._corpus, self._lex
        super().tearDown()

    def test_code_corpus_waiter_rechecks_current_stamp(self):
        """Поки потік чекав блокування, інший зібрав корпус нового завантаження - повторно не збирається."""
        stamps = iter(["old", "new", "new"])
        self.patch(srv, "_index_loaded_at", lambda: next(stamps))
        built = []
        self.patch(srv, "_code_corpus_build", lambda counts, loaded_at: built.append(loaded_at) or {})
        newer = {"counts": None, "loaded_at": "new", "time": time.time(), "entries": [], "source": ""}
        srv._code_corpus_cache = newer
        self.assertIs(srv._code_corpus(), newer)
        self.assertEqual(built, [])

    def test_lex_index_waiter_rechecks_current_items(self):
        old_items, new_items = [], []
        seq = iter([old_items, new_items, new_items])
        self.patch(srv, "_name_index", lambda coll, fields: next(seq))
        built = []
        self.patch(srv, "_lex_index_build", lambda items: built.append(items) or {})
        newer = {"items": new_items, "entries": [], "df": {}}
        srv._lex_index_cache = newer
        self.assertIs(srv._lex_index(), newer)
        self.assertEqual(built, [])

    def test_code_corpus_rebuild_keeps_old_dict(self):
        pts = [types.SimpleNamespace(payload={"object_type": "ОбщийМодуль", "object_name": "М",
                                              "module_name": "Модуль", "code": "А = 1;"})]
        self.patch(srv, "_scroll_all", lambda coll, fields, page=0: pts if coll == srv.COLLECTION_MODULES else [])
        self.patch(srv, "_cache_fresh", lambda *a: False)
        c1 = srv._code_corpus()
        c2 = srv._code_corpus()
        self.assertIsNot(c1, c2)
        self.assertEqual(len(c1["entries"]), 1)        # старий словник цілий

    def test_warmup_step_failure_does_not_stop_others(self):
        called = []

        def boom():
            raise RuntimeError("qdrant")
        self.patch(srv, "_code_corpus", boom)
        for name in ("_lex_index", "_call_graph", "_copies_index", "_sql_lex_index"):
            self.patch(srv, name, lambda n=name: called.append(n))
        self.patch(srv.sql_tools, "objects", lambda c: called.append("objects"))
        self.patch(srv.sql_tools, "versions", lambda c: called.append("versions"))
        srv._warmup()
        self.assertEqual(called, ["_lex_index", "_call_graph", "_copies_index", "objects", "versions",
                                  "_sql_lex_index"])



# ------------------------------------------------------------------------------------- SQL-імена в коді 1С
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestSqlRefs1c(Patch, unittest.TestCase):
    """_sql_refs_1c: які об'єкти 1С згадують імена SQL (для sql_tools.versions); _trie_pattern."""

    def test_trie_pattern(self):
        rx = re.compile(srv._trie_pattern(["ab", "abc", "b"]))
        for w in ("ab", "abc", "b"):
            self.assertTrue(rx.fullmatch(w), w)
        for w in ("a", "abcd", "c"):
            self.assertIsNone(rx.fullmatch(w), w)

    def corpus(self, *lines):
        entries = [("ОбщийМодуль", "М", "Модуль", 1, "\n".join(lines), [])]
        self.patch(srv, "_code_corpus", lambda: {"entries": entries})

    def test_refs_skip_comments(self):
        """Закоментоване - і рядок цілком, і хвіст після коду (// у BSL, -- у тексті запиту) - не виклик."""
        self.corpus('Выполнить("EXEC usp_X3"); // было usp_X',
                    '// usp_Y',
                    '|-- usp_Z',
                    '|EXEC usp_W')
        refs = srv._sql_refs_1c(["usp_X", "usp_X3", "usp_Y", "usp_Z", "usp_W"])
        self.assertEqual(refs, {"usp_x3": ["ОбщийМодуль.М"], "usp_w": ["ОбщийМодуль.М"]})

    def test_refs_word_boundary(self):
        self.corpus('EXEC usp_X3')
        self.assertEqual(srv._sql_refs_1c(["usp_X"]), {})

    def test_refs_url_before_name_is_skipped(self):
        """// усередині рядкового літерала перед іменем вважається коментарем - свідомий хибно-негативний випадок."""
        self.corpus('Адрес = "http://h"; Выполнить("EXEC usp_X")')
        self.assertEqual(srv._sql_refs_1c(["usp_X"]), {})

    def test_refs_none_without_corpus(self):
        """Корпус коду 1С порожній (індекс ще вантажиться) - None, а не «ніхто не викликає»."""
        self.patch(srv, "_code_corpus", lambda: {"entries": []})
        self.assertIsNone(srv._sql_refs_1c(["usp_X"]))

    def test_registered_with_1c_stamp(self):
        self.assertIs(srv.sql_tools._refs_stamp, srv._refs_1c_stamp)

    def test_stamp_is_loaded_at(self):
        self.patch(srv, "_index_loaded_at", lambda: "2026-12-09 10:00 UTC")
        self.assertEqual(srv._refs_1c_stamp(), "2026-12-09 10:00 UTC")

    def test_stamp_without_loaded_at_follows_corpus_rebuild(self):
        """Старий завантажувач (без 1c_meta.loaded_at): штамп - час збирання корпусу коду 1С."""
        self.patch(srv, "_index_loaded_at", lambda: None)
        saved = srv._code_corpus_cache
        try:
            srv._code_corpus_cache = {"time": 1.0}
            first = srv._refs_1c_stamp()
            srv._code_corpus_cache = {"time": 2.0}
            self.assertNotEqual(srv._refs_1c_stamp(), first)
        finally:
            srv._code_corpus_cache = saved



@unittest.skipUnless(SERVER, "нет fastmcp")
class TestWithActiveVersions(Patch, unittest.TestCase):
    """search_sql_objects: після застарілої версії - її діюча, у межах limit."""

    def setUp(self):
        super().setUp()
        objs = {n: {"name": n, "kind": "procedure"} for n in ("A", "A3", "B", "C", "D", "D3", "E", "E3")}
        self.objs = objs
        stale = srv.sql_tools.VERSION_STALE
        self.info = {"A": {"status": stale, "active": "A3"}}
        self.patch(srv.sql_tools, "version_of", lambda c, o: self.info.get(o["name"]))
        self.funcs = {}   # однойменні функції: find без kind повертає їх першими (як by_name[0])

        def find(c, n, kind=None):
            if kind is None and n in self.funcs:
                return self.funcs[n]
            return objs.get(n) if kind in (None, "procedure") else self.funcs.get(n)
        self.patch(srv.sql_tools, "find", find)

    def test_active_found_despite_same_name_function(self):
        """Функція A3 стоїть першою серед однойменних - вставляється процедура A3 (вид застарілої)."""
        self.funcs["A3"] = {"name": "A3", "kind": "function"}
        out = srv._with_active_versions([self.objs["A"]], None, 10)
        self.assertEqual([(o["name"], o["kind"]) for o in out], [("A", "procedure"), ("A3", "procedure")])

    def test_limit_keeps_pairs_whole(self):
        """Усі застарілі з діючими не влазять у limit - пара знімається цілою, а не розривається."""
        stale = srv.sql_tools.VERSION_STALE
        self.info.update({"D": {"status": stale, "active": "D3"}, "E": {"status": stale, "active": "E3"}})
        self.assertEqual(self.names(["A", "D", "E"], limit=3), ["A", "A3"])

    def names(self, found, kind=None, limit=10):
        return [o["name"] for o in srv._with_active_versions([self.objs[n] for n in found], kind, limit)]

    def test_active_after_stale(self):
        self.assertEqual(self.names(["A", "B"]), ["A", "A3", "B"])

    def test_limit_kept(self):
        self.assertEqual(self.names(["A", "B", "C"], limit=3), ["A", "A3", "B"])

    def test_active_already_present(self):
        self.assertEqual(self.names(["A3", "A"]), ["A3", "A"])

    def test_kind_mismatch_not_inserted(self):
        self.assertEqual(self.names(["A"], kind="view"), ["A"])

    def test_limit_one(self):
        self.assertEqual(self.names(["A"], limit=1), ["A"])

    def test_active_before_used_version(self):
        """Версія, яку теж викликають (used), але не діюча, - діюча перед нею, навіть якщо в видачі вона нижче
        (ЭкспортСтатистикаУпаковки вище Упаковки3, бо ім'я коротше) або її нема."""
        used = srv.sql_tools.VERSION_USED
        self.info = {"A": {"status": used, "active": "A3"}, "A3": {"status": srv.sql_tools.VERSION_ACTIVE,
                                                                     "active": "A3"}}
        self.assertEqual(self.names(["A", "B", "A3"]), ["A3", "A", "B"])
        self.assertEqual(self.names(["A", "B"]), ["A3", "A", "B"])
        self.assertEqual(self.names(["A3", "A", "B"]), ["A3", "A", "B"])
        self.assertEqual(self.names(["B", "A", "C"], limit=3), ["B", "A3", "A"])


# ------------------------------------------------------------- аудит API 09.12, п.1: фільтри типу й модуля
@unittest.skipUnless(SERVER, "нет fastmcp")
class TestNormalizeFilters(Patch, unittest.TestCase):
    """Декоратор tool зводить object_type / module_type / module_name до імен з індексу, а невідоме значення
    повертає помилкою з переліком допустимих замість порожньої видачі «не найден»."""
    MODULES = [{"object_type": "Справочник", "object_name": "Номенклатура", "module_name": m}
               for m in ("МодульОбъекта", "МодульМенеджера", "МодульФормы_ФормаЭлемента")]

    def setUp(self):
        super().setUp()
        self.patch(srv, "_name_index",
                   lambda collection, fields: self.MODULES if collection == srv.COLLECTION_MODULES else [])

    @staticmethod
    def fn(query, object_type=None, object_name=None, module_type=None, module_name=None):
        return {"object_type": object_type, "module_type": module_type, "module_name": module_name}

    def run_filters(self, *args, **kwargs):
        """(значення параметрів, з якими викликано б інструмент; помилка)."""
        args, kwargs, err = srv._normalize_filters(self.fn, args, kwargs)
        return self.fn(*args, **kwargs), err

    def test_synonyms_normalized(self):
        got, err = self.run_filters("q", "Справочники", module_type="ManagerModule")
        self.assertIsNone(err)
        self.assertEqual(got, {"object_type": "Справочник", "module_type": "МодульМенеджера", "module_name": None})

    def test_english_and_yo(self):
        got, err = self.run_filters("q", object_type="Отчёт")
        self.assertIsNone(err)
        self.assertEqual(got["object_type"], "Отчет")
        got, _ = self.run_filters("q", object_type="Catalog", module_name="objectmodule")
        self.assertEqual((got["object_type"], got["module_name"]), ("Справочник", "МодульОбъекта"))

    def test_unknown_type_error(self):
        _, err = self.run_filters("q", object_type="Таблица")
        self.assertTrue(err.startswith("❌ Неизвестный тип объекта «Таблица»"), err)

    def test_unknown_module_error(self):
        _, err = self.run_filters("q", module_type="МодульФормы")
        self.assertIn("❌ Модуля «МодульФормы» нет", err)
        self.assertIn("МодульФормы_ФормаЭлемента", err)

    def test_module_checked_against_object(self):
        """Задано об'єкт - модуль перевіряється серед модулів саме цього об'єкта, з їх переліком."""
        _, err = self.run_filters("q", "Справочник", "Номенклатура", module_name="МодульНабораЗаписей")
        self.assertEqual(err, "❌ Модуль 'МодульНабораЗаписей' не найден в Справочник.Номенклатура. Доступные модули: "
                              "МодульМенеджера, МодульОбъекта, МодульФормы_ФормаЭлемента")
        got, err = self.run_filters("q", "Catalog", "Номенклатура", module_name="ManagerModule")
        self.assertIsNone(err)
        self.assertEqual(got["module_name"], "МодульМенеджера")

    def test_object_without_modules_left_to_tool(self):
        """Об'єкта немає в індексі модулів, а модуль відомий - «не найден» скаже сам інструмент."""
        _, err = self.run_filters("q", "Документ", "НетТакого", module_name="МодульОбъекта")
        self.assertIsNone(err)

    def test_module_case_insensitive_to_index_spelling(self):
        """Рев'ю: search_code_text порівнював модуль без урахування регістру - ім'я зводиться до написання з індексу."""
        got, err = self.run_filters("q", module_name="модульформы_формаэлемента")
        self.assertIsNone(err)
        self.assertEqual(got["module_name"], "МодульФормы_ФормаЭлемента")
        got, err = self.run_filters("q", "Справочник", "Номенклатура", module_name="модульформы_формаэлемента")
        self.assertIsNone(err)
        self.assertEqual(got["module_name"], "МодульФормы_ФормаЭлемента")

    def test_object_name_case_insensitive_in_module_check(self):
        """Рев'ю: ім'я об'єкта в іншому регістрі - модуль усе одно перевіряється серед модулів об'єкта."""
        _, err = self.run_filters("q", "Справочник", "номенклатура", module_name="НетТакого")
        self.assertIn("❌ Модуль 'НетТакого' не найден в Справочник.Номенклатура", err)

    def test_unknown_object_falls_back_to_global_check(self):
        _, err = self.run_filters("q", "Документ", "НетТакого", module_name="НетТакогоМодуля")
        self.assertIn("❌ Модуля «НетТакогоМодуля» нет ни у одного объекта", err)

    def test_sql_scope_skips_module_check(self):
        """Рев'ю: scope="sql" - module_name до SQL не застосовується, інструмент сам про це скаже."""
        def fn(text, module_name=None, scope="1c"):
            return module_name
        args, kwargs, err = srv._normalize_filters(fn, ("x",), {"module_name": "НетТакого", "scope": "sql"})
        self.assertIsNone(err)

    def test_empty_values_untouched(self):
        got, err = self.run_filters("q", None, "", module_name="")
        self.assertIsNone(err)
        self.assertEqual(got, {"object_type": None, "module_type": None, "module_name": ""})

    def test_index_unavailable_module_passes(self):
        def broken(collection, fields):
            raise RuntimeError("qdrant down")
        self.patch(srv, "_name_index", broken)
        got, err = self.run_filters("q", module_name="Будь-що")
        self.assertIsNone(err)
        self.assertEqual(got["module_name"], "Будь-що")



@unittest.skipUnless(SERVER, "нет fastmcp")
class TestDeclarationLine(unittest.TestCase):
    """declaration_line: перший рядок після шапки-коментаря, директив і порожніх рядків."""

    def test_header_comment(self):
        code = "// Описание\n//\n// Параметры:\n//  Х - Число\nФункция Ф(Х)\nКонецФункции"
        self.assertEqual(srv.declaration_line(code, 1047), 1051)

    def test_directive_and_blank_inside_header(self):
        code = "// Описание\n\n\t// ещё\n&НаСервере\nПроцедура П()\nКонецПроцедуры"
        self.assertEqual(srv.declaration_line(code, 10), 14)

    def test_no_header(self):
        self.assertIsNone(srv.declaration_line("Процедура П()\nКонецПроцедуры", 36))

    def test_no_code_or_start(self):
        self.assertIsNone(srv.declaration_line("", 5))
        self.assertIsNone(srv.declaration_line("// x\nПроцедура П()", None))

if __name__ == "__main__":
    unittest.main()
