# -*- coding: utf-8 -*-
"""SQL-объекты (tools/sql_tools.py): слияние окон контекста (9.3), маркер выборки (9.4).
Запуск: python -m unittest discover -s tests из папки mcp (без Qdrant и сервера)."""
import re
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

# config.py тянет dotenv и переменные окружения - для тестов достаточно заглушки
_config = types.ModuleType("config")
_config.COLLECTION_SQL, _config.SQL_INDEX, _config.SQL_TABLE_NAME_PATTERN, _config.NAME_INDEX_TTL = \
    "1c_sql_objects", "auto", "{type}_{name}", 600
sys.modules.setdefault("config", _config)

import sql_tools as st  # noqa: E402

OBJ = {"name": "P", "kind": "procedure",
       "text": "CREATE PROCEDURE dbo.P\nAS\nselect 1\nCREATE INDEX i\nselect Бонус\nselect 2"}


class FormatObjectTest(unittest.TestCase):
    def setUp(self):
        self._objects, self._copies = st.objects, st.copies_of
        st.objects = lambda client: {"items": [OBJ], "source": {}, "by_name": {}, "users": {}, "user_prefixes": []}
        st.copies_of = lambda client, name: []

    def tearDown(self):
        st.objects, st.copies_of = self._objects, self._copies

    def fmt(self, start=None, end=None):
        return st.format_object(None, OBJ, start, end, lambda name: [], lambda t, n: False)

    def test_whole_text_no_marker(self):
        out = self.fmt()
        self.assertIn("строки 1-6 из 6", out)
        self.assertNotIn("обрезано", out)
        self.assertNotIn("ℹ️", out)

    def test_range_is_not_truncation(self):
        out = self.fmt(2, 4)
        self.assertIn("ℹ️ показаны строки 2-4 из 6, далее ещё 2: get_sql_object_code(\"P\", start_line=5)", out)
        self.assertNotIn("⚠️ обрезано", out)

    def test_start_after_end(self):
        self.assertEqual(self.fmt(5, 2), "❌ start_line (5) больше end_line (2)")

    def test_start_beyond_text(self):
        self.assertIn("❌ start_line=7 за концом текста: в dbo.P 6 строк", self.fmt(7))

    def test_server_cut_is_truncation(self):
        old = st.MAX_TEXT_LINES
        st.MAX_TEXT_LINES = 3
        try:
            self.assertIn("⚠️ обрезано: показаны строки 1-3 из 6", self.fmt())
        finally:
            st.MAX_TEXT_LINES = old


class SearchTextTest(unittest.TestCase):
    def setUp(self):
        self._objects = st.objects
        st.objects = lambda client: {"items": [OBJ]}

    def tearDown(self):
        st.objects = self._objects

    def body(self, lines):
        return [l for l in lines if re.match(r"^\s*[> ]\d+:", l)]

    def test_overlapping_windows_merged(self):
        lines, total, _ = st.search_text(None, re.compile("select", re.I), 10, context=1)
        numbers = [int(re.search(r"(\d+):", l).group(1)) for l in self.body(lines)]
        self.assertEqual(total, 3)
        self.assertEqual(numbers, [2, 3, 4, 5, 6])              # без повторов
        self.assertEqual([l.lstrip()[0] for l in self.body(lines)], ["2", ">", "4", ">", ">"])

    def test_gap_marked(self):
        lines, _, _ = st.search_text(None, re.compile("^(CREATE PROCEDURE dbo.P|select 2)$"), 10, context=1)
        self.assertIn("   …", lines)

    def test_rest_in_object_has_call(self):
        lines, _, _ = st.search_text(None, re.compile("select", re.I), 1)
        self.assertTrue(any('object_name="P"' in l for l in lines), lines)


if __name__ == "__main__":
    unittest.main()
