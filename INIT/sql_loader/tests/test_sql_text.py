# -*- coding: utf-8 -*-
"""Зависимости SQL-объекта: чтение, запись (с top, через псевдоним и CTE), внешние базы с операцией.

    python -m unittest discover -s tests      (из INIT/sql_loader)
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from parsers.names_1c import is_1c_table, table_1c_head  # noqa: E402
from parsers.sql_text import (clean_script, clean_script_map, cte_targets, dependencies,  # noqa: E402
                              parse_object, view_mapping)

SCRIPT = ("USE [Db]\nGO\n/****** Object:  StoredProcedure [dbo].[P]    Script Date: 01.12.2026 10:00:00 ******/\n"
          "SET ANSI_NULLS ON\nGO\nSET QUOTED_IDENTIFIER ON\nGO\n-- описание\nCREATE PROCEDURE dbo.P\nAS\n"
          "select 1\nGO\nselect 2\nGO\n")


class LineMapTest(unittest.TestCase):
    """Карта рядків очищеного тексту до рядків файлу-скрипта (шапка SSMS і GO посередині вирізані)."""

    def test_header_and_inner_go(self):
        text, line_map = clean_script_map(SCRIPT)
        self.assertEqual(text.split("\n"), ["-- описание", "CREATE PROCEDURE dbo.P", "AS", "select 1", "select 2"])
        self.assertEqual(line_map, [[1, 8], [5, 13]])

    def test_no_header(self):
        self.assertEqual(clean_script_map("CREATE PROCEDURE dbo.P\nAS\nselect 1")[1], [[1, 1]])

    def test_blank_after_header(self):
        self.assertEqual(clean_script_map("USE [Db]\nGO\n\n\nCREATE PROCEDURE dbo.P\nAS\nselect 1")[1], [[1, 5]])

    def test_clean_script_unchanged(self):
        self.assertEqual(clean_script(SCRIPT), clean_script_map(SCRIPT)[0])

    def test_parse_object_has_map(self):
        self.assertEqual(parse_object(SCRIPT)["line_map"], [[1, 8], [5, 13]])


def deps(body: str):
    return dependencies("create procedure dbo.P as\nbegin\n" + body + "\nend")


class WriteTest(unittest.TestCase):
    def assertWrites(self, body, table, op):
        d = deps(body)
        self.assertIn(table, d["writes"], d)
        self.assertEqual(d["write_ops"][table], [op], d)

    def test_plain(self):
        self.assertWrites("update dbo.T set a = 1", "T", "update")
        self.assertWrites("delete from dbo.T where a = 1", "T", "delete")
        self.assertWrites("insert into dbo.T (a) values (1)", "T", "insert")
        self.assertWrites("merge into dbo.T as t using dbo.U as u on 1 = 1 when matched then delete;", "T", "merge")

    def test_top(self):
        self.assertWrites("update top (1) [dbo].[РегистрСведений_Товары] set Документ_TYPE = 0x00",
                          "РегистрСведений_Товары", "update")
        self.assertWrites("update top 5 dbo.T set a = 1", "T", "update")
        self.assertWrites("update top (@n) percent dbo.T set a = 1", "T", "update")
        self.assertWrites("delete top (100) from dbo.T where a = 1", "T", "delete")
        self.assertWrites("delete top (100) dbo.T where a = 1", "T", "delete")

    def test_delete_from_is_not_a_read(self):
        d = deps("delete from dbo.T where a = 1; delete top (5) from dbo.T; insert into dbo.T select a from dbo.U")
        self.assertEqual(d["reads"], ["U"], d)
        d = deps("delete from OtherDb.dbo.T where a = 1")
        self.assertEqual(d["external_ops"], {"OtherDb.dbo.T": ["delete"]}, d)
        d = deps("delete t from dbo.T as t join dbo.U u on u.id = t.id")  # from здесь - чтение
        self.assertIn("U", d["reads"], d)

    def test_insert_top_is_insert_not_select_into(self):
        self.assertWrites("insert top (10) into dbo.T (a) select a from dbo.U", "T", "insert")

    def test_select_into(self):
        self.assertWrites("select a into dbo.T from dbo.U", "T", "select into")

    def test_alias(self):
        self.assertWrites("update t set a = 1 from dbo.T t join dbo.U u on u.id = t.id", "T", "update")
        self.assertWrites("delete t from dbo.T as t join dbo.U u on u.id = t.id", "T", "delete")
        self.assertWrites("update top (1) t set a = 1 from dbo.T t with (nolock)", "T", "update")

    def test_cte_single_table(self):
        d = deps(";with c as (select * from dbo.T (nolock) where a = 1)\nupdate c set a = 2")
        self.assertEqual(d["writes"], ["T"], d)
        self.assertEqual(d["write_ops"]["T"], ["update"])
        self.assertNotIn("c", d["reads"])

    def test_cte_chain_and_several(self):
        body = (";with a as (select * from dbo.T), b as (select * from a where x = 1),\n"
                "m as (select * from dbo.T join dbo.U on U.id = T.id)\n"
                "delete from b; update m set x = 1")
        self.assertEqual(cte_targets(body), {"a": "T", "b": "T", "m": None})
        d = deps(body)
        self.assertEqual(d["writes"], ["T"], d)  # m - над двумя таблицами, цель неизвестна
        for cte in ("a", "b", "m"):
            self.assertNotIn(cte, d["reads"])

    def test_cte_with_columns_and_hint_not_cte(self):
        self.assertEqual(cte_targets("with c (x, y) as (select x, y from dbo.T) select * from c"), {"c": "T"})
        self.assertEqual(cte_targets("select * from dbo.T with (nolock)"), {})


class ExternalTest(unittest.TestCase):
    def test_ops(self):
        d = deps("insert into wms_exchange.wms.ПриходнаяВозвратКлиента (a) select a from dbo.T\n"
                 "update top (1) srv.db.dbo.X set a = 1\n"
                 "select * from other_db.dbo.Y\n"
                 "exec other_db.dbo.Proc 1\n"
                 "select a into other_db.dbo.Z from dbo.T")
        ops = d["external_ops"]
        self.assertEqual(ops["wms_exchange.wms.ПриходнаяВозвратКлиента"], ["insert"])
        self.assertEqual(ops["srv.db.dbo.X"], ["update"])
        self.assertEqual(ops["other_db.dbo.Y"], ["read"])
        self.assertEqual(ops["other_db.dbo.Proc"], ["exec"])
        self.assertEqual(ops["other_db.dbo.Z"], ["select into"])
        self.assertEqual(sorted(d["external_refs"]), sorted(ops))
        self.assertEqual(d["writes"], [])

    def test_alias_update_of_external_table(self):
        d = deps("update x set a = 1 from OtherDb.dbo.T x")
        self.assertIn("update", d["external_ops"]["OtherDb.dbo.T"])
        self.assertNotIn("x", d["writes"])

    def test_delete_from_openquery(self):
        d = deps("delete from openquery(LS, 'select * from t')")
        self.assertEqual(d["external_ops"]["OPENQUERY LS"], ["delete"])

    def test_cte_over_unknown_cte_is_unknown(self):
        body = ("with a as (select * from dbo.T join dbo.U on 1 = 1), b as (select * from a join dbo.V on 1 = 1)\n"
                "delete b")
        self.assertEqual(cte_targets(body)["b"], None)
        self.assertEqual(deps(body)["writes"], [])

    def test_openquery(self):
        d = deps("select * from openquery(LNK, 'select 1')\ninsert into openquery(LNK2, 'select a from t') select 1")
        self.assertEqual(d["external_ops"]["OPENQUERY LNK"], ["read"])
        self.assertEqual(d["external_ops"]["OPENQUERY LNK2"], ["insert"])


class ViewMappingTest(unittest.TestCase):
    def test_totals_table(self):  # итоги регистра накопления - тоже таблица 1С
        text = ("CREATE VIEW dbo.Остатки AS SELECT T._Period AS Период, T._Fld11RRef AS Товар, T._Fld12 AS Количество "
                "FROM dbo._AccumRgT123 T")
        m = view_mapping(text, "Остатки", ["_AccumRgT123"])
        self.assertEqual(m["table_1c"], {"db_table": "_AccumRgT123"})
        self.assertEqual(m["fields_1c"]["Товар"], "_Fld11RRef")
        self.assertNotIn("replaces_1c_table", m)

    def test_replaces_and_not_1c(self):
        m = view_mapping("CREATE VIEW dbo._InfoRgSL15 AS SELECT * FROM dbo._InfoRgSL15_X", "_InfoRgSL15",
                         ["_InfoRgSL15_X"])
        self.assertEqual((m["replaces_1c_table"], m["table_1c"]["db_table"]), ("_InfoRgSL15", "_InfoRgSL15_X"))
        self.assertEqual(view_mapping("CREATE VIEW dbo.V AS SELECT _Fld1 AS A FROM dbo._Fld1", "V", ["_Fld1"]), {})


class Names1CTest(unittest.TestCase):
    def test_tables(self):
        for name in ("_InfoRg326", "_Reference21_VT203", "_AccumRgT123", "_AccumRgTn5", "_AccumRgOpt7",
                     "_InfoRgSL15", "_InfoRgSF16", "_ReferenceChngR17", "_AccRgED18", "_AccRgAT019", "_ExtDim20",
                     "_RefSInf230", "_ScheduledJobs470", "_DocumentJournal5", "_Seq3", "_ConstChngR9"):
            self.assertTrue(is_1c_table(name), name)
        for name in ("_Fld338", "_CommonSettings", "_YearOffset", "_InfoRg1725_X", "_Document21_IDRRef", "Orders"):
            self.assertFalse(is_1c_table(name), name)
        self.assertEqual(table_1c_head("_InfoRg1725_X"), "_InfoRg1725")
        self.assertIsNone(table_1c_head("_Fld338"))


if __name__ == "__main__":
    unittest.main()
