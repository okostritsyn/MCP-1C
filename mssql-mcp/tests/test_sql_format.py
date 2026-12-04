"""python -m unittest discover -s tests   (from mssql-mcp; needs no database or pyodbc)"""
import datetime
import decimal
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sql_format import (cap_text, clean_message, csv_cell, datetimeoffset_value, error_lines,  # noqa: E402
                        format_result_set, format_value, like_pattern, message_line, source_line,
                        split_batches)


class BatchTest(unittest.TestCase):
    def test_go(self):
        text = "declare @a int = 1\nselect @a\nGO\n\nselect 2\n  go 1 \nselect 'GO'\ngo;"
        self.assertEqual(split_batches(text), ["declare @a int = 1\nselect @a", "select 2", "select 'GO'"])

    def test_go_crlf(self):
        self.assertEqual(split_batches("select 1\r\nGO\r\nselect 2\r\n"), ["select 1", "select 2"])

    def test_go_comment(self):
        self.assertEqual(split_batches("select 1\nGO -- next\nselect 2\ngo--x"), ["select 1", "select 2"])

    def test_go_count_refused(self):
        with self.assertRaises(ValueError) as ctx:
            split_batches("insert #t values (1)\nGO 5\nselect 1")
        self.assertIn("GO 5", str(ctx.exception))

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

    def test_brackets_in_text_kept(self):
        raw = ("[42S02] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Invalid object name "
               "'[dbo].[T]'. (208) (SQLExecDirectW)")
        self.assertEqual(clean_message(raw), (208, "Invalid object name '[dbo].[T]'."))

    def test_message_first(self):  # HY106: pyodbc puts the message first
        lines = error_lines(("ODBC SQL type -155 is not yet supported.  column-index=0  type=-155", "HY106"))
        self.assertEqual(lines[0], "ODBC SQL type -155 is not yet supported.  column-index=0  type=-155")
        lines = error_lines(("ODBC SQL type -16 is not yet supported.  column-index=0  type=-16", "HY106"))
        self.assertTrue(any("sql_variant" in x and "CAST" in x for x in lines), lines)

    def test_timeout_hint(self):
        lines = error_lines(("HYT00", "[HYT00] [Microsoft][ODBC Driver 18 for SQL Server]Query timeout expired (0) "
                                      "(SQLExecDirectW)"))
        self.assertTrue(any("MSSQL_QUERY_TIMEOUT" in x for x in lines), lines)


class MessageTest(unittest.TestCase):
    PREFIX = "[Microsoft][ODBC Driver 18 for SQL Server][SQL Server]"

    def test_print_kept_as_is(self):
        self.assertEqual(message_line(("[01000] (0)", self.PREFIX + "see [dbo].[T]\n  line 2 (123)")),
                         "see [dbo].[T]\n  line 2 (123)")

    def test_raiserror_code(self):
        self.assertEqual(message_line(("[01000] (50000)", self.PREFIX + "note")), "Msg 50000: note")


class ValueTest(unittest.TestCase):
    def test_datetimeoffset(self):
        raw = struct.pack("<6hI2h", 2026, 12, 3, 10, 5, 7, 123000000, 2, 0)
        self.assertEqual(datetimeoffset_value(raw), "2026-12-03 10:05:07.123 +02:00")
        raw = struct.pack("<6hI2h", 2026, 1, 2, 0, 0, 0, 0, -5, -30)
        self.assertEqual(datetimeoffset_value(raw), "2026-01-02 00:00:00 -05:30")
        self.assertIsNone(datetimeoffset_value(None))

    def test_csv_cell(self):
        self.assertEqual(csv_cell(None), "")
        self.assertEqual(csv_cell(""), '""')
        self.assertEqual(csv_cell("NULL"), "NULL")
        self.assertEqual(csv_cell('a"b'), '"a""b"')
        self.assertEqual(csv_cell("a\nb"), '"a\nb"')
        self.assertEqual(csv_cell(5), "5")

    def test_values(self):
        self.assertEqual(format_value(b"\x01"), "0x01")
        self.assertEqual(format_value(bytes(range(16))), "0x000102030405060708090A0B0C0D0E0F")
        self.assertTrue(format_value(bytes(100)).endswith("(100 bytes)"))
        self.assertEqual(format_value(datetime.datetime(4026, 12, 2, 10, 5)), "4026-12-02 10:05:00")
        self.assertEqual(format_value(decimal.Decimal("1E+2")), "100")
        self.assertEqual(format_value(True), "1")
        self.assertEqual(format_value(""), "")

    def test_result_set(self):
        text = format_result_set(1, ["a", "b"], [(1, None), (2, "x,y")], True, 2)
        self.assertEqual(text.splitlines()[1:], ["a,b", "1,", '2,"x,y"'])
        self.assertIn("truncated", text.splitlines()[0])
        self.assertIn("raise max_rows", text.splitlines()[0])
        self.assertIn("raise limit", format_result_set(1, ["a"], [(1,)], True, 1, limit_name="limit"))
        text = format_result_set(1, ["a"], [(None,), ("",), ("NULL",)], False, 5)
        self.assertEqual(text.splitlines()[1:], ["a", "", '""', "NULL"])
        self.assertIn("1 row", format_result_set(2, ["a"], [(1,)], False, 5).splitlines()[0])

    def test_cap(self):
        text = "\n".join(f"line {i}" for i in range(100))
        capped = cap_text(text, 50)
        self.assertLessEqual(len(capped.splitlines()[0]), 50)
        self.assertIn("truncated", capped.splitlines()[-1])
        self.assertEqual(cap_text("short", 50), "short")


class LikeTest(unittest.TestCase):
    def test_like(self):
        self.assertEqual(like_pattern("_tmp*"), "\\_tmp%")
        self.assertEqual(like_pattern("_tmp%"), "\\_tmp%")
        self.assertEqual(like_pattern("Товары"), "%Товары%")
        self.assertEqual(like_pattern("a[b"), "%a\\[b%")


class SourceTest(unittest.TestCase):
    def test_source_line(self):
        self.assertEqual(source_line("SRV01", "wms"), "-- source: server SRV01, database wms")
        self.assertEqual(source_line(None, ""), "-- source: server ?, database ?")


if __name__ == "__main__":
    unittest.main()
