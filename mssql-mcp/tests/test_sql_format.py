"""python -m unittest discover -s tests   (from mssql-mcp; needs no database or pyodbc)"""
import datetime
import decimal
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sql_format import (cap_text, clean_message, error_lines, format_result_set, format_value,  # noqa: E402
                        like_pattern, split_batches)


class BatchTest(unittest.TestCase):
    def test_go(self):
        text = "declare @a int = 1\nselect @a\nGO\n\nselect 2\n  go 3 \nselect 'GO'\ngo;"
        self.assertEqual(split_batches(text), ["declare @a int = 1\nselect @a", "select 2", "select 'GO'"])

    def test_no_go_inside_word(self):
        self.assertEqual(split_batches("select gogo = 1\nfrom t -- GO here"), ["select gogo = 1\nfrom t -- GO here"])

    def test_empty(self):
        self.assertEqual(split_batches("\nGO\n  \n"), [])


class ErrorTest(unittest.TestCase):
    def test_clean(self):
        raw = ("[42S22] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Invalid column name 'x'. (207) "
               "(SQLExecDirectW)")
        self.assertEqual(clean_message(raw), (207, "Invalid column name 'x'."))

    def test_several_messages(self):
        args = ("42000", "[42000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]The UPDATE permission "
                         "was denied on the object 'T'. (229) (SQLExecDirectW); [42000] [Microsoft][ODBC Driver 18 "
                         "for SQL Server][SQL Server]Statement(s) could not be prepared. (8180)")
        self.assertEqual(error_lines(args), ["Msg 229: The UPDATE permission was denied on the object 'T'.",
                                             "Msg 8180: Statement(s) could not be prepared."])

    def test_timeout_hint(self):
        lines = error_lines(("HYT00", "[HYT00] [Microsoft][ODBC Driver 18 for SQL Server]Query timeout expired (0) "
                                      "(SQLExecDirectW)"))
        self.assertTrue(any("MSSQL_QUERY_TIMEOUT" in x for x in lines), lines)


class ValueTest(unittest.TestCase):
    def test_values(self):
        self.assertEqual(format_value(None), "NULL")
        self.assertEqual(format_value(b"\x01"), "0x01")
        self.assertEqual(format_value(bytes(range(16))), "0x000102030405060708090A0B0C0D0E0F")
        self.assertTrue(format_value(bytes(100)).endswith("(100 bytes)"))
        self.assertEqual(format_value(datetime.datetime(4026, 12, 2, 10, 5)), "4026-12-02 10:05:00")
        self.assertEqual(format_value(decimal.Decimal("1E+2")), "100")
        self.assertEqual(format_value(True), "1")
        self.assertEqual(format_value(""), "")

    def test_result_set(self):
        text = format_result_set(1, ["a", "b"], [(1, None), (2, "x,y")], True, 2)
        self.assertEqual(text.splitlines()[1:], ["a,b", "1,NULL", '2,"x,y"'])
        self.assertIn("truncated", text.splitlines()[0])
        self.assertIn("1 row", format_result_set(2, ["a"], [(1,)], False, 5).splitlines()[0])

    def test_cap(self):
        text = "\n".join(f"line {i}" for i in range(100))
        capped = cap_text(text, 50)
        self.assertLessEqual(len(capped.splitlines()[0]), 50)
        self.assertIn("truncated", capped.splitlines()[-1])
        self.assertEqual(cap_text("short", 50), "short")


class LikeTest(unittest.TestCase):
    def test_like(self):
        self.assertEqual(like_pattern("_InfoRg*"), "\\_InfoRg%")
        self.assertEqual(like_pattern("_InfoRg%"), "\\_InfoRg%")
        self.assertEqual(like_pattern("Товары"), "%Товары%")
        self.assertEqual(like_pattern("a[b"), "%a\\[b%")


if __name__ == "__main__":
    unittest.main()
