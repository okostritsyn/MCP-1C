# -*- coding: utf-8 -*-
"""Структура хранения базы 1С: разбор файла, проверки, изменения между загрузками.

    python -m unittest discover -s tests      (из INIT/sql_loader)

tests/data/storage_sample.json - вырезка из выгрузки WMS: регистр с составным полем, справочник с ТЧ,
перечисление, документ с общими реквизитами, служебная таблица.
"""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from parsers.storage import (StorageFormatError, field_part, normalize, point_id, read_bytes,  # noqa: E402
                             read_file)

SAMPLE = Path(__file__).resolve().parent / "data" / "storage_sample.json"

try:  # проверки и изменения импортируют qdrant_client (есть в контейнере sql-loader)
    from parsers.storage_indexer import check_config, check_sql, diff  # noqa: E402
except ImportError:  # pragma: no cover
    check_config = None


def sample():
    return normalize(read_file(SAMPLE))[0]


def by_table(storage):
    return {t["db_table"]: t for t in storage["tables"]}


class NormalizeTest(unittest.TestCase):
    def test_tables_and_object_keys(self):
        t = by_table(sample())
        self.assertEqual(len(t), 6)
        self.assertEqual(t["_InfoRg337"]["object_key"], "РегистрСведений.ТоварыАрхив")
        vt = t["_Reference21_VT203"]
        self.assertEqual((vt["object_key"], vt["part"], vt["purpose"], vt["service"]),
                         ("Справочник.ТипыТоваров", "ТабличнаяЧасть.ФирмыЗакупки", "ТабличнаяЧасть", False))
        cs = t["_CommonSettings"]
        self.assertEqual((cs["object_key"], cs["service"]), ("", True))

    def test_ref_type_code_only_for_main_ref_tables(self):
        t = by_table(sample())
        self.assertEqual(t["_Reference21"]["ref_type_code"], 21)
        self.assertEqual(t["_Enum37"]["ref_type_code"], 37)
        self.assertEqual(t["_Document30"]["ref_type_code"], 30)
        self.assertNotIn("ref_type_code", t["_Reference21_VT203"])
        self.assertNotIn("ref_type_code", t["_InfoRg337"])

    def test_fields(self):
        t = by_table(sample())
        f = {x["db"]: x for x in t["_InfoRg337"]["fields"]}
        self.assertEqual([f[n]["part"] for n in ("_Fld344_TYPE", "_Fld344_RTRef", "_Fld344_RRRef")],
                         ["type", "ref_type", "ref"])
        self.assertEqual({f[n]["name"] for n in ("_Fld344_TYPE", "_Fld344_RTRef", "_Fld344_RRRef")}, {"Документ"})
        self.assertEqual((f["_Fld338"]["attr_kind"], f["_Fld338"]["part"]), ("Измерение", ""))
        self.assertEqual(f["_Fld342"]["attr_kind"], "Ресурс")
        self.assertEqual(f["_Period"]["attr_kind"], "Стандартный")
        vt = {x["db"]: x for x in t["_Reference21_VT203"]["fields"]}
        self.assertEqual(vt["_LineNo204"]["attr_kind"], "Стандартный")  # метаданные = метаданные ТЧ
        self.assertEqual(vt["_Fld205RRef"]["attr_kind"], "Реквизит")
        self.assertEqual(vt["_KeyField"]["attr_kind"], "")
        doc = {x["db"]: x for x in t["_Document30"]["fields"]}
        self.assertEqual(doc["_Fld261"]["attr_kind"], "ОбщийРеквизит")
        self.assertIn("_fld344_rtref", t["_InfoRg337"]["field_names"])

    def test_field_part(self):
        self.assertEqual(field_part("_Fld339RRef"), "ref")
        self.assertEqual(field_part("_IDRRef"), "ref")
        self.assertEqual(field_part("_Fld10_N"), "number")
        self.assertEqual(field_part("_Fld10_L"), "bool")
        self.assertEqual(field_part("_RecorderTRef"), "ref_type")
        self.assertEqual(field_part("_RecorderRRef"), "ref")
        self.assertEqual(field_part("_Fld10_RTRef"), "ref_type")
        self.assertEqual(field_part("_Date_Time"), "")
        self.assertEqual(field_part("_Fld338"), "")

    def test_indexes_as_names(self):
        idx = by_table(sample())["_InfoRg337"]["indexes"]
        self.assertTrue(idx)
        self.assertTrue(all(isinstance(n, str) for i in idx for n in i["fields"]))

    def test_old_nested_format_gives_same_result(self):
        raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
        nested = copy.deepcopy(raw)
        for t in nested["Таблицы"]:
            for i in t["Индексы"]:
                i["Поля"] = json.dumps(i["Поля"], ensure_ascii=False)
            t["Поля"] = json.dumps(t["Поля"], ensure_ascii=False)
            t["Индексы"] = json.dumps(t["Индексы"], ensure_ascii=False)
        nested["Таблицы"] = json.dumps(nested["Таблицы"], ensure_ascii=False)
        bom = b"\xef\xbb\xbf" + json.dumps(nested, ensure_ascii=False).encode("utf-8")
        self.assertEqual(normalize(read_bytes(bom))[0], normalize(raw)[0])

    def test_source(self):
        src = sample()["source"]
        self.assertEqual(src["config_name"], "WMS")
        self.assertTrue(src["generated_at"])

    def test_format_errors(self):
        for data in ({}, {"Таблицы": []}, {"Таблицы": [{"Поля": []}]},
                     {"Таблицы": [{"ИмяТаблицыХранения": "_X1", "Поля": [{"ИмяПоля": "a"}]}]},
                     {"Таблицы": "[не json"}):
            with self.assertRaises(StorageFormatError, msg=data):
                normalize(data)
        with self.assertRaises(StorageFormatError):
            read_bytes(b"\xff\xfe")

    def test_duplicate_table_warns(self):
        raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
        raw["Таблицы"].append(raw["Таблицы"][0])
        storage, warnings = normalize(raw)
        self.assertEqual(len(storage["tables"]), 6)
        self.assertEqual(len(warnings), 1)

    def test_point_id_stable_and_not_zero(self):
        self.assertEqual(point_id("_InfoRg337"), point_id("_inforg337"))
        self.assertNotEqual(point_id("_InfoRg337"), point_id("_InfoRg338"))
        self.assertGreater(point_id("_InfoRg337"), 0)
        self.assertLess(point_id("_InfoRg337"), 2 ** 63)


@unittest.skipIf(check_config is None, "нет qdrant_client - запускайте в контейнере sql-loader")
class ChecksTest(unittest.TestCase):
    def config(self):
        return [
            {"ТипОбъекта": "РегистрСведений", "ИмяОбъекта": "ТоварыАрхив",
             "Измерения": [{"Имя": n} for n in ("Адрес", "Товар", "СерийныйНомер", "Порядок")],
             "Ресурсы": [{"Имя": "Количество"}],
             "Реквизиты": [{"Имя": n} for n in ("Документ", "ДатаАрхивации")]},  # без Сотрудник
            {"object_type": "Справочник", "object_name": "ТипыТоваров", "attributes": [],
             "tabular_sections": [{"name": "ФирмыЗакупки", "attributes": [{"name": "Фирма"}]}]},
            {"object_type": "Перечисление", "object_name": "Приоритет"},
            {"object_type": "Перечисление", "object_name": "Удалённое"},
            {"object_type": "Отчет", "object_name": "БезТаблиц"},
        ]

    def test_config(self):
        r = check_config(sample()["tables"], self.config())
        self.assertEqual(r["objects_without_tables"], ["Перечисление.Удалённое"])
        self.assertEqual(r["tables_without_object"], ["Документ.ПриходнаяНакладная"])
        self.assertEqual(r["fields_without_column"], ["РегистрСведений.ТоварыАрхив.Реквизит.ДатаАрхивации"])
        self.assertEqual(r["columns_without_field"], ["РегистрСведений.ТоварыАрхив.Реквизит.Сотрудник"])

    def test_constant_has_no_attribute_paths(self):
        """Тип константы парсер подаёт псевдо-реквизитом - колонки «Константа.X.Реквизит.X» в структуре нет."""
        from parsers.storage_indexer import config_paths
        self.assertEqual(config_paths({"object_type": "Константа", "object_name": "ОсновнойСклад",
                                       "attributes": [{"name": "ОсновнойСклад"}]}), [])

    def test_sql(self):
        objs = [
            {"name": "РегистрСведений_ТоварыАрхив", "table_1c": {"db_table": "_InfoRg337"},
             "fields_1c": {"Адрес": "_Fld338", "Старое": "_Fld999"}, "reads": ["_InfoRg337"]},
            {"name": "Справочник_Удалённый", "table_1c": {"db_table": "_Reference5"}, "fields_1c": {"А": "_Fld6"}},
            {"name": "П", "reads": ["_InfoRg337", "_InfoRg337_X", "ПользовательскаяТаблица"]},
            {"name": "Копия", "copy_of": "П", "reads": ["_Reference777"]},
        ]
        r = check_sql(sample()["tables"], objs, 0.9)
        self.assertEqual((r["tables_total"], r["tables_found"]), (2, 1))
        self.assertEqual(r["missing_tables"], [{"table": "_Reference5", "used_by": ["Справочник_Удалённый"]}])
        self.assertEqual(r["missing_columns"],
                         [{"object": "РегистрСведений_ТоварыАрхив", "table": "_InfoRg337", "columns": ["_Fld999"]}])
        self.assertFalse(r["match_ok"])


@unittest.skipIf(check_config is None, "нет qdrant_client - запускайте в контейнере sql-loader")
class DiffTest(unittest.TestCase):
    def test_first_load_and_no_changes(self):
        s = sample()
        self.assertTrue(diff({}, s["tables"])["first_load"])
        same = diff({t["db_table_lower"]: t for t in s["tables"]}, s["tables"])
        self.assertFalse(same["first_load"])
        self.assertFalse(any(v for k, v in same.items() if isinstance(v, list)))

    def test_changes(self):
        old = sample()
        raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
        tables = {t["ИмяТаблицыХранения"]: t for t in raw["Таблицы"]}
        reg = tables["_InfoRg337"]["Поля"]
        reg[:] = [f for f in reg if f["ИмяПоляХранения"] != "_Fld340"]          # реквизит удалён
        for f in reg:
            if f["ИмяПоляХранения"] == "_Fld341":                                # переименован
                f["ИмяПоля"], f["Метаданные"] = "Номер", "РегистрСведений.ТоварыАрхив.Измерение.Номер"
            if f["ИмяПоляХранения"] == "_Fld338":                                # пересоздан в новой колонке
                f["ИмяПоляХранения"] = "_Fld2000"
        raw["Таблицы"] = [t for t in raw["Таблицы"] if t["ИмяТаблицыХранения"] != "_Enum37"]
        raw["Таблицы"].append({"ИмяТаблицыХранения": "_Enum40", "ИмяТаблицы": "Перечисление.Новое",
                               "Метаданные": "Перечисление.Новое", "Назначение": "Основная",
                               "Поля": [{"ИмяПоляХранения": "_IDRRef", "ИмяПоля": "Ссылка", "Метаданные": ""}],
                               "Индексы": []})
        new = normalize(raw)[0]
        d = diff({t["db_table_lower"]: t for t in old["tables"]}, new["tables"])
        self.assertEqual(d["tables_added"], ["_Enum40"])
        self.assertEqual(d["tables_removed"], ["_Enum37"])
        self.assertEqual(d["fields_added"], ["_InfoRg337._Fld2000"])
        self.assertEqual(d["fields_removed"], ["_InfoRg337._Fld338", "_InfoRg337._Fld340"])
        self.assertEqual(len(d["renamed"]), 1)
        self.assertIn("_Fld341", d["renamed"][0])
        self.assertEqual(d["moved"], ["РегистрСведений.ТоварыАрхив.Измерение.Адрес: _InfoRg337._Fld338 -> "
                                      "_InfoRg337._Fld2000"])

    @staticmethod
    def register(order):
        """Регистр накопления: измерение и в основной таблице, и в итогах (_AccumRg / _AccumRgT)."""
        meta = "РегистрНакопления.Остатки.Измерение.Товар"
        tables = {"_AccumRg10": "Основная", "_AccumRgT12": "Итоги"}
        return normalize({"Таблицы": [
            {"ИмяТаблицыХранения": name, "ИмяТаблицы": "РегистрНакопления.Остатки", "Метаданные":
                "РегистрНакопления.Остатки", "Назначение": tables[name],
             "Поля": [{"ИмяПоляХранения": "_Fld11RRef", "ИмяПоля": "Товар", "Метаданные": meta}], "Индексы": []}
            for name in order]})[0]["tables"]

    def test_same_attribute_in_several_tables_is_not_moved(self):
        old = {t["db_table_lower"]: t for t in self.register(["_AccumRgT12", "_AccumRg10"])}
        d = diff(old, self.register(["_AccumRg10", "_AccumRgT12"]))
        self.assertEqual(d["moved"], [])
        self.assertFalse(any(v for k, v in d.items() if isinstance(v, list)))


if __name__ == "__main__":
    unittest.main()
