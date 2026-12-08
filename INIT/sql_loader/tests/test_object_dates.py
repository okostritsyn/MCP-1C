# -*- coding: utf-8 -*-
"""_object_dates.tsv -> create_date / modify_date объектов (parse_sql.py).
Запуск: python -m unittest discover -s tests из INIT/sql_loader."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from parsers.sql_structure import DATES_FILE, apply_object_dates, read_object_dates  # noqa: E402


class ObjectDatesTest(unittest.TestCase):
    def read(self, text: str, encoding: str = "utf-8"):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / DATES_FILE).write_bytes(text.encode(encoding))
            return read_object_dates(Path(d))

    def test_tsv_from_export_script(self):
        dates = self.read("schema\tname\ttype\tcreate_date\tmodify_date\n"
                          "dbo\tЭкспортСтатистикаУпаковки3\tSQL_STORED_PROCEDURE\t2021-03-01T09:00:00\t2024-11-05T17:20:31\n")
        self.assertEqual(dates[("dbo", "экспортстатистикаупаковки3")],
                         {"create_date": "2021-03-01T09:00:00", "modify_date": "2024-11-05T17:20:31"})

    def test_ssms_csv_with_millis_and_utf16(self):
        dates = self.read("schema;name;type;create_date;modify_date\r\n"
                          "dbo;P;SQL_STORED_PROCEDURE;2020-01-02 03:04:05.123;2022-06-07 08:09\r\n", "utf-16")
        self.assertEqual(dates[("dbo", "p")], {"create_date": "2020-01-02T03:04:05", "modify_date": "2022-06-07T08:09:00"})

    def test_no_file_or_no_name_column(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(read_object_dates(Path(d)), {})
        self.assertEqual(self.read("a\tb\n1\t2\n"), {})

    def test_apply_by_schema_and_by_unique_name(self):
        objs = [{"name": "P", "schema": "dbo"}, {"name": "Q", "schema": "wms"}, {"name": "R"}]
        dates = {("dbo", "p"): {"modify_date": "2024-01-01T00:00:00"},
                 ("dbo", "q"): {"modify_date": "2023-01-01T00:00:00"}}
        self.assertEqual(apply_object_dates(objs, dates), 2)
        self.assertEqual(objs[0]["modify_date"], "2024-01-01T00:00:00")
        self.assertEqual(objs[1]["modify_date"], "2023-01-01T00:00:00")  # схема другая, имя одно
        self.assertNotIn("modify_date", objs[2])


if __name__ == "__main__":
    unittest.main()
