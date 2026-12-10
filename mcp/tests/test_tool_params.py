# -*- coding: utf-8 -*-
"""Поведінка параметрів, яким додано описи (bslcheck_code.code, start_line/end_line у get_object_xml і
get_sql_object_code, query/object_type/object_name/module_name у search_code_text): робить те, що обіцяє опис.

Виклик - через MCP-клієнт у тому ж процесі (fastmcp.Client(mcp)), тобто з перевіркою аргументів за схемою.
Дані підставлено (тека вивантаження, корпус коду, SQL-об'єкт), тож від індексу WMS тести не залежать.
Потрібен Qdrant (mcp_server підключається під час імпорту); bslcheck_code - ще й Java та BSL LS (є в образі)."""
import asyncio
import os
import shutil
import socket
import sys
import tempfile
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
QDRANT = _qdrant_reachable() and importlib.util.find_spec("fastmcp") is not None
if QDRANT:
    # test_sql_tools підставляє заглушку config (unittest discover імпортує його раніше) - серверу потрібен справжній
    if not hasattr(sys.modules.get("config"), "QDRANT_HOST"):
        sys.modules.pop("config", None)
    import logging
    logging.getLogger("httpx").setLevel(logging.WARNING)  # без журналу кожного запиту до Qdrant
    os.environ.setdefault("QDRANT_WAIT_TIMEOUT", "15")
    import mcp_server as srv  # noqa: E402
    from fastmcp import Client  # noqa: E402
    from fastmcp.exceptions import ToolError  # noqa: E402


def call(tool: str, **args) -> str:
    async def run():
        async with Client(srv.mcp) as client:
            result = await client.call_tool(tool, args)
        return "\n".join(c.text for c in result.content if getattr(c, "text", None))
    return asyncio.run(run())


def body_numbers(text: str) -> list:
    """Номери пронумерованих рядків у блоці коду відповіді ("  3: ...")."""
    import re
    return [int(m.group(1)) for m in re.finditer(r"^\s*>?\s*(\d+)(?:\s\[[^\]]*\])?:", text, re.M)]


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


# ------------------------------------------------------------------------------------------- get_object_xml
XML = """<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject>
\t<Catalog uuid="1">
\t\t<Properties>
\t\t\t<Name>Тест</Name>
\t\t</Properties>
\t\t<ChildObjects>
\t\t\t<Attribute uuid="2">
\t\t\t\t<Name>Реквизит</Name>
\t\t\t</Attribute>
\t\t</ChildObjects>
\t</Catalog>
</MetaDataObject>"""  # 13 рядків; <Attribute> - рядки 8-10


@unittest.skipUnless(QDRANT, "Qdrant недоступний")
class ObjectXmlRangeTest(Patch, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.root = tempfile.mkdtemp()
        conf = Path(self.root, "conf")
        (conf / "Catalogs").mkdir(parents=True)
        (conf / "Configuration.xml").write_text("<x/>", encoding="utf-8")
        (conf / "Catalogs" / "Тест.xml").write_text(XML, encoding="utf-8")
        self.patch(srv.config_files, "CONFIG_FILES_ROOT", self.root)
        self.patch(srv.config_files, "CONFIG_NAME", "conf")

    def tearDown(self):
        super().tearDown()
        shutil.rmtree(self.root, ignore_errors=True)

    def xml(self, **kw):
        return call("get_object_xml", object_type="Справочник", object_name="Тест", **kw)

    def test_whole_file(self):
        self.assertEqual(body_numbers(self.xml()), list(range(1, 14)))

    def test_start_and_end(self):
        out = self.xml(start_line=3, end_line=5)
        self.assertEqual(body_numbers(out), [3, 4, 5])
        self.assertNotIn("обрезано", out)

    def test_only_start_to_end_of_file(self):
        self.assertEqual(body_numbers(self.xml(start_line=11)), [11, 12, 13])

    def test_only_end_from_first_line(self):
        self.assertEqual(body_numbers(self.xml(end_line=2)), [1, 2])

    def test_end_beyond_file_is_clipped(self):
        self.assertEqual(body_numbers(self.xml(start_line=12, end_line=99)), [12, 13])

    def test_start_after_end_is_error(self):
        self.assertIn("❌ start_line (5) больше end_line (2)", self.xml(start_line=5, end_line=2))

    def test_range_outside_file_is_error(self):
        self.assertIn("❌ Строки 20-30 вне файла: строки 1-13", self.xml(start_line=20, end_line=30))

    def test_range_inside_section(self):
        self.assertEqual(body_numbers(self.xml(section="Attribute")), [8, 9, 10])
        self.assertEqual(body_numbers(self.xml(section="Attribute", start_line=9)), [9, 10])
        self.assertIn("вне элемента <Attribute>", self.xml(section="Attribute", start_line=1, end_line=3))

    def test_paging_marker_points_to_next_start_line(self):
        self.patch(srv, "OBJECT_XML_MAX_LINES", 4)
        out = self.xml(start_line=2)
        self.assertEqual(body_numbers(out), [2, 3, 4, 5])
        self.assertIn("далее: start_line=6", out)
        self.assertEqual(body_numbers(self.xml(start_line=6))[0], 6)

    def test_schema_rejects_non_integer(self):
        with self.assertRaises(ToolError):
            self.xml(start_line="перша")


# -------------------------------------------------------------------------------------- get_sql_object_code
SQL_TEXT = "\n".join(["CREATE PROCEDURE dbo.Тест", "AS", "BEGIN"] + [f"  select {i}" for i in range(4, 10)] + ["END"])
SQL_OBJ = {"name": "Тест", "kind": "procedure", "text": SQL_TEXT}  # 10 рядків


@unittest.skipUnless(QDRANT, "Qdrant недоступний")
class SqlCodeRangeTest(Patch, unittest.TestCase):
    def setUp(self):
        super().setUp()
        st = srv.sql_tools
        self.patch(srv, "SQL_ENABLED", True)
        self.patch(st, "find", lambda client, name: SQL_OBJ if name.lower() in ("тест", "dbo.тест") else None)
        self.patch(st, "objects", lambda client: {"items": [SQL_OBJ], "source": {}, "by_name": {}, "users": {},
                                                  "user_prefixes": []})
        self.patch(st, "copies_of", lambda client, name: [])
        self.patch(st, "users_of", lambda client, name: [])
        self.patch(st, "_writes_via_calls", lambda client, o: [])
        self.patch(srv, "_sql_callers_1c", lambda name: [])

    def sql(self, **kw):
        return call("get_sql_object_code", name="Тест", **kw)

    def text_numbers(self, out):
        return body_numbers(out.split("## Текст", 1)[1])

    def test_whole_text(self):
        out = self.sql()
        self.assertIn("строки 1-10 из 10", out)
        self.assertEqual(self.text_numbers(out), list(range(1, 11)))

    def test_start_and_end(self):
        out = self.sql(start_line=3, end_line=5)
        self.assertEqual(self.text_numbers(out), [3, 4, 5])
        self.assertIn('ℹ️ показаны строки 3-5 из 10, далее ещё 5: get_sql_object_code("Тест", start_line=6)', out)

    def test_only_start_to_end_of_text(self):
        out = self.sql(start_line=8)
        self.assertEqual(self.text_numbers(out), [8, 9, 10])
        self.assertNotIn("далее", out)

    def test_only_end_from_first_line(self):
        self.assertEqual(self.text_numbers(self.sql(end_line=2)), [1, 2])

    def test_end_beyond_text_is_clipped(self):
        self.assertEqual(self.text_numbers(self.sql(start_line=9, end_line=500)), [9, 10])

    def test_start_after_end_is_error(self):
        self.assertEqual(self.sql(start_line=5, end_line=2), "❌ start_line (5) больше end_line (2)")

    def test_start_beyond_text_is_error(self):
        msg = '❌ start_line=20 за концом текста: текст dbo.Тест - строки 1-10; весь текст - get_sql_object_code("Тест")'
        self.assertEqual(self.sql(start_line=20), msg)
        self.assertEqual(self.sql(start_line=20, end_line=30), msg)

    def test_last_line_only(self):
        self.assertEqual(self.text_numbers(self.sql(start_line=10)), [10])

    def test_long_text_cut_marker_differs_from_range(self):
        self.patch(srv.sql_tools, "MAX_TEXT_LINES", 4)
        self.assertIn("⚠️ обрезано: показаны строки 1-4 из 10", self.sql())
        self.assertNotIn("⚠️ обрезано", self.sql(start_line=1, end_line=4))


# ----------------------------------------------------------------------------------------- search_code_text
CORPUS = {
    "source": "тестовий корпус",
    "entries": [
        ("Документ", "Заказ", "МодульОбъекта", 1,
         "Процедура ПриЗаписи()\n    Цена = ЦенаНоменклатуры();\nКонецПроцедуры", [(1, 3, "ПриЗаписи")]),
        ("Документ", "Заказ", "МодульМенеджера", 1,
         "Функция Цены()\n    Возврат ЦенаНоменклатуры();\nКонецФункции", [(1, 3, "Цены")]),
        ("Справочник", "Заказ", "МодульОбъекта", 1,
         "// ЦенаНоменклатуры\nПроцедура Х()\nКонецПроцедуры", [(2, 3, "Х")]),
        ("ОбщийМодуль", "Цены", "Модуль", 10,
         "Функция ЦенаНоменклатуры() Экспорт\n    Возврат 0;\nКонецФункции", [(10, 12, "ЦенаНоменклатуры")]),
    ],
}


@unittest.skipUnless(QDRANT, "Qdrant недоступний")
class CodeTextParamsTest(Patch, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.patch(srv, "SQL_ENABLED", False)
        self.patch(srv, "_code_corpus", lambda: CORPUS)
        self.patch(srv, "_copy_of", lambda object_type, object_name: None)
        self.patch(srv.config_files, "module_file", lambda *a: (None, ""))

    def search(self, **kw):
        return call("search_code_text", **{"context": 0, **kw})

    def modules(self, out):
        return [l.split()[1] for l in out.splitlines() if l.startswith("📄 ")]

    def test_query_is_alias_of_text(self):
        self.assertEqual(self.search(query="ЦенаНоменклатуры"), self.search(text="ЦенаНоменклатуры"))
        self.assertIn("4 строк в 4 модулях", self.search(query="ЦенаНоменклатуры"))

    def test_text_wins_over_query(self):
        self.assertIn("«Возврат»", self.search(text="Возврат", query="ЦенаНоменклатуры"))

    def test_neither_text_nor_query(self):
        self.assertIn("❌ Укажите text", self.search())
        self.assertIn("❌ Укажите text", self.search(query="   "))

    def test_object_type(self):
        out = self.search(query="ЦенаНоменклатуры", object_type="Документ")
        self.assertEqual(self.modules(out), ["Документ.Заказ.МодульМенеджера", "Документ.Заказ.МодульОбъекта"])
        self.assertIn("(substring, Документ)", out)

    def test_object_name_case_insensitive_and_across_types(self):
        out = self.search(query="ЦенаНоменклатуры", object_name="заказ")
        self.assertEqual(sorted(self.modules(out)), ["Документ.Заказ.МодульМенеджера",
                                                     "Документ.Заказ.МодульОбъекта", "Справочник.Заказ.МодульОбъекта"])

    def test_object_type_synonyms(self):
        """Аудит API 09.12, п.1: регістр, множина й англійське ім'я типу зводяться до імені з індексу."""
        expected = self.modules(self.search(query="ЦенаНоменклатуры", object_type="Документ"))
        for alias in ("документ", "Документы", "Documents"):
            self.assertEqual(self.modules(self.search(query="ЦенаНоменклатуры", object_type=alias)), expected, alias)

    def test_unknown_object_type_is_error(self):
        """Невідомий тип - помилка з переліком допустимих, а не «Совпадений нет»."""
        out = self.search(query="ЦенаНоменклатуры", object_type="Таблица")
        self.assertIn("❌ Неизвестный тип объекта «Таблица»", out)
        self.assertNotIn("Совпадений нет", out)

    def test_module_name(self):
        out = self.search(query="ЦенаНоменклатуры", module_name="модульобъекта")
        self.assertEqual(self.modules(out), ["Документ.Заказ.МодульОбъекта", "Справочник.Заказ.МодульОбъекта"])

    def test_all_filters_together(self):
        out = self.search(query="ЦенаНоменклатуры", object_type="Документ", object_name="Заказ",
                          module_name="МодульМенеджера")
        self.assertEqual(self.modules(out), ["Документ.Заказ.МодульМенеджера"])
        self.assertIn("(substring, Документ.Заказ.МодульМенеджера): 1 строк в 1 модулях", out)
        self.assertIn(" >2 [Цены]: ", out)

    def test_filter_without_matches(self):
        self.assertIn("Совпадений нет", self.search(query="ЦенаНоменклатуры", object_name="НемаТакого"))

    def test_line_numbers_from_module_start(self):
        out = self.search(query="ЦенаНоменклатуры", object_type="ОбщийМодуль")
        self.assertIn(" >10 [ЦенаНоменклатуры]: Функция ЦенаНоменклатуры() Экспорт", out)


# ------------------------------------------------------------------------------------------- bslcheck_code
JAR = os.environ.get("BSL_LANGUAGE_SERVER_PATH", "/opt/bsl/bsl-language-server.jar")


@unittest.skipUnless(QDRANT, "Qdrant недоступний")
class BslCheckCodeTest(unittest.TestCase):
    def test_empty_code(self):
        self.assertIn("❌ Передайте код", call("bslcheck_code", code=""))
        self.assertIn("❌ Передайте код", call("bslcheck_code", code="  \n "))

    def test_code_is_required_by_schema(self):
        with self.assertRaises(ToolError):
            call("bslcheck_code")

    @unittest.skipUnless(Path(JAR).is_file() and shutil.which("java"), "немає BSL Language Server / Java")
    def test_docstring_example_finds_remarks(self):
        # приклад із опису інструмента: Сообщить() і ПолучитьОбъект() ради реквизита
        out = call("bslcheck_code", code="Процедура Тест()\n    Сообщить(Ссылка.ПолучитьОбъект().Наименование);"
                                         "\nКонецПроцедуры")
        self.assertNotIn("Замечаний нет", out)
        self.assertIn("Сообщить", out)
        self.assertRegex(out, r"\b2:\d+")  # замечание привязано к строке 2


if __name__ == "__main__":
    unittest.main()
