# -*- coding: utf-8 -*-
"""Перевірка коду 1С (tools/bsl_check_tools.py) - частини без Java/BSL LS: перетворення шляху хоста на шлях
у контейнері (_convert_host_path_to_container), перевірки за стандартами 1С, яких немає в BSL LS
(_check_standards: ПолучитьОбъект() заради реквізиту, НайтиПоНаименованию, Сообщить(), ТекущаяДата() -
спрацювання і відсутність спрацювань, коментарі, рядки), звіт для агента (_format_report).

Ознака запуску в Docker (/.dockerenv) і WORKSPACES_MOUNT_PATHS підміняються.
Запуск (з теки mcp, у контейнері, де є залежності): python -m unittest tests.test_bsl_check_tools -v"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Залежності сервера (qdrant_client, dotenv) є в образі mcp-server; локально без них - пропуск модуля
try:
    import dotenv, qdrant_client  # noqa: F401
except ImportError as e:
    raise unittest.SkipTest(f"немає залежності сервера {e.name} - запуск у контейнері (mcp/README.md)")

# test_sql_tools підставляє заглушку config (unittest discover імпортує його раніше) - потрібен справжній
if not all(hasattr(sys.modules.get("config"), n) for n in ("WORKSPACES_MOUNT_PATHS", "BSL_LANGUAGE_SERVER_PATH",
                                                          "QDRANT_HOST")):
    sys.modules.pop("config", None)

from tools import bsl_check_tools as bc  # noqa: E402


class ConvertPathTest(unittest.TestCase):
    def setUp(self):
        self._mounts = bc.WORKSPACES_MOUNT_PATHS
        self.existing = {"/.dockerenv"}
        patcher = mock.patch.object(bc.os.path, "exists", side_effect=lambda p: p in self.existing)
        patcher.start()
        self.addCleanup(patcher.stop)
        # «Не найден маппинг» - очікуване попередження, у вивід тестів не потрібне
        quiet = mock.patch.object(bc.logger, "disabled", True)
        quiet.start()
        self.addCleanup(quiet.stop)

    def tearDown(self):
        bc.WORKSPACES_MOUNT_PATHS = self._mounts

    def convert(self, path, mounts=""):
        bc.WORKSPACES_MOUNT_PATHS = mounts
        return bc._convert_host_path_to_container(path)

    def test_outside_docker_unchanged(self):
        self.existing = set()
        self.assertEqual(self.convert("D:\\Projects\\WMS\\Module.bsl", "/home/user/projects:/workspaces"),
                         "D:\\Projects\\WMS\\Module.bsl")

    def test_container_path_as_is(self):
        self.assertEqual(self.convert("/workspaces/WMS/Module.bsl"), "/workspaces/WMS/Module.bsl")
        self.assertEqual(self.convert("\\workspaces\\WMS\\Module.bsl"), "/workspaces/WMS/Module.bsl")

    def test_env_mapping(self):
        mounts = "/srv/other:/data, /home/user/projects : /workspaces"
        self.assertEqual(self.convert("/home/user/projects/WMS/CommonModules/Модуль.bsl", mounts),
                         "/workspaces/WMS/CommonModules/Модуль.bsl")
        self.assertEqual(self.convert("/srv/other/a.bsl", mounts), "/data/a.bsl")
        # регістр префікса не важливий
        self.assertEqual(self.convert("/HOME/User/Projects/WMS/a.bsl", mounts), "/workspaces/WMS/a.bsl")

    def test_auto_mapping_projects(self):
        self.existing = {"/.dockerenv", "/workspaces"}
        self.assertEqual(self.convert("./projects/WMS/Module.bsl"), "/workspaces/WMS/Module.bsl")
        self.assertEqual(self.convert(".\\projects\\WMS\\Module.bsl"), "/workspaces/WMS/Module.bsl")

    def test_no_mapping_unchanged(self):
        self.assertEqual(self.convert("./projects/WMS/Module.bsl"), "./projects/WMS/Module.bsl")  # немає /workspaces
        self.assertEqual(self.convert("/opt/code/a.bsl", "/home/user/projects:/workspaces"), "/opt/code/a.bsl")

    def test_windows_drive_in_mapping(self):
        # Хост - Windows: префікс із буквою диска, мапінг ділиться за останньою двокрапкою
        self.assertEqual(self.convert("D:\\1C\\Projects\\WMS\\Module.bsl", "D:/1C/Projects:/workspaces"),
                         "/workspaces/WMS/Module.bsl")
        self.assertEqual(self.convert("d:/1c/projects/WMS/Module.bsl", "D:\\1C\\Projects\\:/workspaces"),
                         "/workspaces/WMS/Module.bsl")

    def test_prefix_must_end_at_path_boundary(self):
        # /home/user/projects2 - інша тека, не /home/user/projects
        self.assertEqual(self.convert("/home/user/projects2/WMS/a.bsl", "/home/user/projects:/workspaces"),
                         "/home/user/projects2/WMS/a.bsl")
        self.assertEqual(self.convert("/home/user/projects", "/home/user/projects/:/workspaces"), "/workspaces/")

    def test_longest_prefix_wins(self):
        mounts = "/home/user:/home_ws, /home/user/projects:/workspaces"
        self.assertEqual(self.convert("/home/user/projects/WMS/a.bsl", mounts), "/workspaces/WMS/a.bsl")
        self.assertEqual(self.convert("/home/user/other/a.bsl", mounts), "/home_ws/other/a.bsl")


class CheckStandardsTest(unittest.TestCase):
    def codes(self, code):
        return [(d["line"], d["code"]) for d in bc._check_standards(code)]

    def test_get_object_for_attribute(self):
        line = "Наименование = Ссылка.ПолучитьОбъект().Наименование;"
        self.assertEqual(bc._check_standards(line), [{
            "line": 1, "column": line.index(".ПолучитьОбъект") + 1, "severity": "Warning",
            "code": "std:GetObjectForAttribute", "message": bc.STANDARD_CHECKS[0][2]}])
        self.assertEqual(self.codes("Код = Документ.Склад.ПолучитьОбъект( ) . Код;"),
                         [(1, "std:GetObjectForAttribute")])

    def test_get_object_space_before_parenthesis(self):
        # пробіл перед дужками допустимий у 1С, як і в інших перевірках (\s*\()
        self.assertEqual(self.codes("Код = Ссылка.ПолучитьОбъект ().Код;"), [(1, "std:GetObjectForAttribute")])

    def test_get_object_then_method_call_is_allowed(self):
        # ПолучитьОбъект() відкриває об'єкт для читання й запису - виклик його методу (Записать, Удалить ...)
        # коректний; правило - лише про читання реквізиту
        for line in ("Ссылка.ПолучитьОбъект().Записать();",
                     "Ссылка.ПолучитьОбъект().Удалить();",
                     "Ссылка.ПолучитьОбъект().Записать(РежимЗаписиДокумента.Проведение);",
                     "Ссылка.ПолучитьОбъект().УстановитьПометкуУдаления(Истина);",
                     "Ссылка.ПолучитьОбъект() . Заблокировать ();"):
            with self.subTest(line=line):
                self.assertEqual(self.codes(line), [])

    def test_attribute_read_still_flagged_next_to_method_call(self):
        # ім'я реквізиту, що починається як метод, і реквізит у виразі - лишаються зауваженням
        self.assertEqual(self.codes("Если Ссылка.ПолучитьОбъект().Записан Тогда"), [(1, "std:GetObjectForAttribute")])
        self.assertEqual(self.codes("Сумма = Ссылка.ПолучитьОбъект().СуммаДокумента * 2;"),
                         [(1, "std:GetObjectForAttribute")])

    def test_get_object_without_attribute(self):
        self.assertEqual(self.codes("Объект = Ссылка.ПолучитьОбъект();\nОбъект.Записать();"), [])
        self.assertEqual(self.codes("Объект = ПолучитьОбъект();"), [])

    def test_find_by_description(self):
        self.assertEqual(self.codes('Склад = Справочники.Склады.НайтиПоНаименованию("Основной");'),
                         [(1, "std:FindByDescription")])
        self.assertEqual(self.codes('Склад = Справочники.Склады.найтипонаименованию ("Основной");'),
                         [(1, "std:FindByDescription")])
        self.assertEqual(self.codes('Склад = Справочники.Склады.НайтиПоКоду("001");'), [])

    def test_message(self):
        self.assertEqual(bc._check_standards('\tСообщить("Готово");')[0]["column"], 2)
        self.assertEqual(self.codes('сообщить("Готово");'), [(1, "std:MessageUsage")])
        self.assertEqual(self.codes('Если Ошибка Тогда Сообщить ("Ошибка"); КонецЕсли;'), [(1, "std:MessageUsage")])

    def test_message_not_triggered(self):
        for line in ('ОбщегоНазначения.СообщитьПользователю("Готово");', 'Модуль.Сообщить("Готово");',
                     'ОбщегоНазначенияКлиент.Сообщить("Готово");', 'МоёСообщить("x");', 'Сообщение.Сообщить();',
                     'Сообщить = Истина;'):
            with self.subTest(line=line):
                self.assertEqual(self.codes(line), [])

    def test_current_date(self):
        self.assertEqual(self.codes("Дата = ТекущаяДата();"), [(1, "std:CurrentDate")])
        for line in ("Дата = ТекущаяДатаСеанса();", "Дата = МояТекущаяДата();", "Дата = Модуль.ТекущаяДата();",
                     "ТекущаяДата = Дата(2026, 1, 1);"):
            with self.subTest(line=line):
                self.assertEqual(self.codes(line), [])

    def test_comments_ignored(self):
        code = ('// Сообщить("отладка");\n'
                '\t//ТекущаяДата()\n'
                'Х = 1; // было Ссылка.ПолучитьОбъект().Код и НайтиПоНаименованию(""), Сообщить(Х)\n')
        self.assertEqual(self.codes(code), [])

    def test_lines_and_several_checks(self):
        code = ("Процедура Тест()\n"
                "\n"
                "\tСообщить(Формат(ТекущаяДата(), \"ДФ=dd.MM.yyyy\"));\n"
                "\tИмя = Справочники.Склады.НайтиПоНаименованию(\"Основной\").ПолучитьОбъект().Наименование;\n"
                "КонецПроцедуры")
        self.assertEqual(self.codes(code), [(3, "std:MessageUsage"), (3, "std:CurrentDate"),
                                            (4, "std:GetObjectForAttribute"), (4, "std:FindByDescription")])
        self.assertTrue(all(d["severity"] == "Warning" for d in bc._check_standards(code)))

    def test_one_diagnostic_per_rule_and_line(self):
        self.assertEqual(self.codes('Сообщить("1"); Сообщить("2");'), [(1, "std:MessageUsage")])

    def test_url_in_string_is_not_comment(self):
        # «//» усередині рядкового літерала - не коментар
        line = 'Адрес = "http://сервер/api"; Дата = ТекущаяДата();'
        diags = bc._check_standards(line)
        self.assertEqual([(d["line"], d["code"]) for d in diags], [(1, "std:CurrentDate")])
        self.assertEqual(diags[0]["column"], line.index("ТекущаяДата") + 1)   # колонки не зсуваються

    def test_call_inside_string_literal_ignored(self):
        # текст у лапках - не виклик
        self.assertEqual(self.codes('Подсказка = "Не используйте Сообщить(), см. стандарт";'), [])
        # подвоєні лапки всередині рядка - не кінець рядка
        self.assertEqual(self.codes('Т = "Код ""Сообщить()"" и ТекущаяДата()"; Х = 1;'), [])
        self.assertEqual(self.codes('Т = """"; Сообщить(Т);'), [(1, "std:MessageUsage")])
        # літерал дати
        self.assertEqual(self.codes("Д = '20240101'; Х = ТекущаяДата();"), [(1, "std:CurrentDate")])

    def test_multiline_string_literal(self):
        # багаторядковий рядок (текст запиту): продовження з «|», виклики в ньому - не код
        code = ('Запрос.Текст = "ВЫБРАТЬ\n'
                '\t|\tТекущаяДата() КАК Дата, // не коментар, а текст\n'
                '\t|\tСообщить() КАК Х\n'
                '\t|ИЗ Справочник.Номенклатура";\n'
                'Сообщить(Запрос.Текст);')
        self.assertEqual(self.codes(code), [(5, "std:MessageUsage")])

    def test_commented_line_inside_multiline_string(self):
        # закоментований рядок усередині тексту запиту (з WMS: Справочник.Адреса) - лапки в ньому стан не змінюють
        code = ('ТекстЗапроса = "select count(*) from [dbo].[Справочник_Адреса_ШтрихКода] with(nolock)\n'
                "//|where [ШтрихКод] = '\"+ЭтотОбъект.ШтрихКода[0].ШтрихКод+\"'\"\n"
                '|where [ШтрихКод] = @_ШК";\n'
                'Если Не ЭтотОбъект.ЭтоНовый() Тогда\n'
                '\tСообщить("Новый");\n'
                'КонецЕсли;')
        self.assertEqual(self.codes(code), [(5, "std:MessageUsage")])

    def test_unclosed_string_does_not_swallow_module(self):
        # незакритий рядок без продовження «|» - далі знову код
        self.assertEqual(self.codes('Т = "без кінця\nСообщить(Т);'), [(2, "std:MessageUsage")])

    def test_comment_after_string(self):
        self.assertEqual(self.codes('Т = "а"; // Сообщить(Т)'), [])
        self.assertEqual(self.codes('Т = "//"; Сообщить(Т); // ТекущаяДата()'), [(1, "std:MessageUsage")])


class FormatReportTest(unittest.TestCase):
    CODE = "Процедура Тест()\n\tСообщить(\"x\");\n\tА = ;\nКонецПроцедуры"

    def diag(self, line, column, severity, code, message="m"):
        return {"line": line, "column": column, "severity": severity, "code": code, "message": message}

    def test_no_diagnostics(self):
        self.assertEqual(bc._format_report([], self.CODE, "Проверка кода BSL"),
                         "# Проверка кода BSL\n\nЗамечаний: 0\n\n✅ Замечаний нет.")
        out = bc._format_report([], self.CODE, "Проверка кода BSL", bsl_error="java не найдена")
        self.assertEqual(out, "# Проверка кода BSL\n\nЗамечаний: 0\n"
                              "⚠️ BSL Language Server недоступен, выполнены только проверки по стандартам: "
                              "java не найдена\n\n✅ Замечаний нет.")

    def test_sorted_with_code_lines(self):
        diags = [self.diag(2, 2, "Warning", "std:MessageUsage", "Вместо Сообщить()"),
                 self.diag(3, 6, "Error", "ParseError", "Ошибка разбора"),
                 self.diag(1, 1, "Information", "Typo", "Опечатка"),
                 self.diag(9, 1, "Hint", "Far", "Строки нет"),
                 self.diag(1, 1, "Custom", "X", "Неизвестная важность")]
        out = bc._format_report(diags, self.CODE, "Проверка Module.bsl").splitlines()
        self.assertEqual(out[:3], ["# Проверка Module.bsl", "",
                                   "Замечаний: 5 (❌ Error: 1, ⚠️ Warning: 1, ℹ️ Information: 1, 💡 Hint: 1)"])
        self.assertEqual(out[4:13], [
            "❌ 3:6 [ParseError] Ошибка разбора", "    > А = ;",
            "⚠️ 2:2 [std:MessageUsage] Вместо Сообщить()", "    > Сообщить(\"x\");",
            "ℹ️ 1:1 [Typo] Опечатка", "    > Процедура Тест()",
            "💡 9:1 [Far] Строки нет",                       # рядка 9 немає - без коду
            "• 1:1 [X] Неизвестная важность", "    > Процедура Тест()"])
        self.assertTrue(out[-1].startswith("💡 Исправьте ошибки (❌) обязательно"))

    def test_same_severity_by_line_then_column(self):
        diags = [self.diag(3, 5, "Warning", "B"), self.diag(2, 9, "Warning", "A"), self.diag(3, 1, "Warning", "C")]
        out = bc._format_report(diags, self.CODE, "T")
        self.assertLess(out.index("[A]"), out.index("[C]"))
        self.assertLess(out.index("[C]"), out.index("[B]"))

    def test_long_code_line_truncated(self):
        code = "А = \"" + "я" * 300 + "\";"
        out = bc._format_report([self.diag(1, 1, "Warning", "LineLength")], code, "T").splitlines()
        self.assertEqual(out[5], "    > " + code[:200])

    def test_limit(self):
        saved = bc.MAX_DIAGNOSTICS
        try:
            bc.MAX_DIAGNOSTICS = 2
            diags = [self.diag(1, i, "Warning", f"W{i}") for i in range(1, 6)]
            out = bc._format_report(diags, self.CODE, "T")
            self.assertIn("Замечаний: 5 (⚠️ Warning: 5)", out)
            self.assertIn("[W2]", out)
            self.assertNotIn("[W3]", out)
            self.assertIn("... и ещё 3 замечаний", out)
        finally:
            bc.MAX_DIAGNOSTICS = saved

    def test_check_standards_feed_report(self):
        code = "Дата = ТекущаяДата();"
        out = bc._format_report(bc._check_standards(code), code, "Проверка кода BSL")
        self.assertIn("⚠️ 1:8 [std:CurrentDate] ТекущаяДата() возвращает время компьютера", out)
        self.assertIn("    > Дата = ТекущаяДата();", out)


if __name__ == "__main__":
    unittest.main()
