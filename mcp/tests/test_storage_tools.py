# -*- coding: utf-8 -*-
"""Структура зберігання бази 1С (tools/storage_tools.py) - чисті функції без Qdrant: id точки, частини
складеного поля, підписи колонок і таблиць, вивід таблиці, вид значення колонки, підказки для SQL-запитів,
шляхи метаданих -> колонки, типи реквізитів з опису об'єкта (get_object підміняється), попередження і
відомості для diagnose_database.

Дані - як у реальній базі: _Document45 (Документ.Волна), _Reference21 (Справочник.Номенклатура),
_InfoRg326, _Fld338 / _Fld339RRef / _Fld344_TYPE+_RTRef+_RRRef.
Запуск (з теки mcp, у контейнері, де є залежності): python -m unittest tests.test_storage_tools -v"""
import hashlib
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
if not all(hasattr(sys.modules.get("config"), n) for n in ("COLLECTION_STORAGE", "STORAGE_INDEX", "QDRANT_HOST")):
    sys.modules.pop("config", None)

from tools import storage_tools as sto  # noqa: E402

WAVE = "Документ.Волна"


def fld(db, name=None, kind="Реквизит", metadata=None, part=None):
    f = {"db": db}
    if name:
        f["name"] = name
    if kind is not None:
        f["attr_kind"] = kind
    if metadata:
        f["metadata"] = metadata
    if part:
        f["part"] = part
    return f


def wave_table():
    """Основна таблиця документа Волна."""
    return {
        "db_table": "_Document45", "db_table_lower": "_document45", "table_name": WAVE, "metadata": WAVE,
        "purpose": "Основная", "ref_type_code": 45,
        "fields": [
            fld("_IDRRef", "Ссылка", "Стандартный"),
            fld("_Marked", "ПометкаУдаления", "Стандартный"),
            fld("_Posted", "Проведен", "Стандартный"),
            fld("_Date_Time", "Дата", "Стандартный"),
            fld("_Fld338", "КвоКонт", metadata=f"{WAVE}.Реквизит.КвоКонт"),
            fld("_Fld344_TYPE", "Основание", metadata=f"{WAVE}.Реквизит.Основание", part="type"),
            fld("_Fld344_RTRef", "Основание", metadata=f"{WAVE}.Реквизит.Основание", part="ref_type"),
            fld("_Fld344_RRRef", "Основание", metadata=f"{WAVE}.Реквизит.Основание", part="ref"),
            fld("_Fld339RRef", "Склад", metadata=f"{WAVE}.Реквизит.Склад"),
            fld("_Fld340", "Комментарий", metadata=f"{WAVE}.Реквизит.Комментарий"),
            fld("_Version", kind=None),
        ],
        "indexes": [{"name": "_Document45_ByDocDate", "fields": ["_Date_Time", "_IDRRef"]}],
    }


def goods_table():
    """Табличная часть Товары документа Волна."""
    return {
        "db_table": "_Document45_VT203", "db_table_lower": "_document45_vt203", "table_name": "Волна.Товары",
        "metadata": f"{WAVE}.ТабличнаяЧасть.Товары", "purpose": "ТабличнаяЧасть",
        "fields": [
            fld("_Document45_IDRRef", "Ссылка", "Стандартный"),
            fld("_LineNo204", "НомерСтроки", "Стандартный"),
            fld("_Fld205", "Количество", metadata=f"{WAVE}.ТабличнаяЧасть.Товары.Реквизит.Количество"),
            fld("_Fld206", "Упакован", metadata=f"{WAVE}.ТабличнаяЧасть.Товары.Реквизит.Упакован"),
        ],
    }


TYPES = {f"{WAVE}.Реквизит.КвоКонт": "Число", f"{WAVE}.Реквизит.Склад": "Справочник.Склады",
         f"{WAVE}.Реквизит.Комментарий": "Строка", f"{WAVE}.Реквизит.Основание": "Документ.Заказ, Число",
         f"{WAVE}.ТабличнаяЧасть.Товары.Реквизит.Количество": "Число",
         f"{WAVE}.ТабличнаяЧасть.Товары.Реквизит.Упакован": "Булево"}


class PointIdTest(unittest.TestCase):
    def test_same_as_loader_formula(self):
        expected = int(hashlib.sha256(b"_reference21").hexdigest()[:16], 16) >> 1
        self.assertEqual(sto.point_id("_Reference21"), expected)

    def test_case_insensitive_and_distinct(self):
        self.assertEqual(sto.point_id("_InfoRg326"), sto.point_id("_inforg326"))
        self.assertNotEqual(sto.point_id("_Reference21"), sto.point_id("_Reference21_VT203"))

    def test_positive_63_bit(self):
        # id=0 зайнятий точкою source; id таблиць - додатні в межах signed int64
        for name in ("_Document45", "_Reference21_VT203", "_AccumRgT12", ""):
            pid = sto.point_id(name)
            self.assertGreater(pid, 0)
            self.assertLess(pid, 2 ** 63)


class FieldBaseLabelTest(unittest.TestCase):
    def test_field_base(self):
        cases = {"_Fld344_TYPE": "_Fld344", "_Fld344_RTRef": "_Fld344", "_Fld344_RRRef": "_Fld344",
                 "_Fld344_N": "_Fld344", "_Fld344_S": "_Fld344", "_Fld339RRef": "_Fld339",
                 "_RecorderTRef": "_Recorder", "_RecorderRRef": "_Recorder", "_Fld344DtRRef": "_Fld344Dt",
                 "_Fld338": "_Fld338", "_Period": "_Period", "": ""}
        for db, base in cases.items():
            with self.subTest(db=db):
                self.assertEqual(sto.field_base(db), base)
        self.assertIsNone(sto.field_base(None))

    def test_column_label(self):
        self.assertEqual(sto.column_label([]), "")
        self.assertEqual(sto.column_label([{"db": "_Fld338"}]), "`_Fld338`")
        # одна колонка в кількох таблицях (загальний реквізит) - один раз
        self.assertEqual(sto.column_label([{"db": "_Fld12"}, {"db": "_Fld12"}]), "`_Fld12`")
        self.assertEqual(sto.column_label([{"db": "_Fld344_TYPE"}, {"db": "_Fld344_RTRef"}, {"db": "_Fld344_RRRef"}]),
                         "`_Fld344` (составной: `_TYPE`, `_RTRef`, `_RRRef`)")
        self.assertEqual(sto.column_label([{"db": "_RecorderTRef"}, {"db": "_RecorderRRef"}]),
                         "`_Recorder` (составной: `TRef`, `RRef`)")
        self.assertEqual(sto.column_label([{"db": "_Fld338"}, {"db": "_Fld339RRef"}]), "`_Fld338`, `_Fld339RRef`")
        self.assertEqual(sto.column_label([{"db": "_Fld344_TYPE"}, {"db": "_Fld345_N"}]),
                         "`_Fld344_TYPE`, `_Fld345_N`")

    def test_table_title(self):
        self.assertEqual(sto.table_title({"db_table": "_Reference21", "table_name": "Справочник.Номенклатура",
                                          "purpose": "Основная", "ref_type_code": 21}),
                         "`_Reference21` — Справочник.Номенклатура (Основная, код типа 21 (_RTRef = 0x00000015))")
        self.assertEqual(sto.table_title({"db_table": "_InfoRg326", "metadata": "РегистрСведений.Цены",
                                          "purpose": "Основная"}),
                         "`_InfoRg326` — РегистрСведений.Цены (Основная)")
        self.assertEqual(sto.table_title({"db_table": "_YearOffset"}), "`_YearOffset` — служебная ()")


class FormatTableTest(unittest.TestCase):
    def test_main_table(self):
        self.assertEqual(sto.format_table(wave_table(), types=TYPES), [
            "### `_Document45` — Документ.Волна (Основная, код типа 45 (_RTRef = 0x0000002D))",
            "Колонки (11):",
            "- `_IDRRef` → Ссылка (Стандартный)",
            "- `_Marked` → ПометкаУдаления (Стандартный) — булево",
            "- `_Posted` → Проведен (Стандартный) — булево",
            "- `_Date_Time` → Дата (Стандартный) — дата",
            "- `_Fld338` → КвоКонт (Реквизит) — число",
            "- Основание (Реквизит, составной тип): `_Fld344_TYPE` тип значения, `_Fld344_RTRef` вид ссылки "
            "(код типа), `_Fld344_RRRef` ссылка",
            "- `_Fld339RRef` → Склад (Реквизит)",
            "- `_Fld340` → Комментарий (Реквизит) — строка",
            "- `_Version` → — (служебное)",
            "Индексы: _Document45_ByDocDate (_Date_Time, _IDRRef)",
        ])

    def test_without_types_simple_kind_unknown(self):
        out = sto.format_table(wave_table())
        self.assertIn("- `_Fld338` → КвоКонт (Реквизит)", out)
        self.assertIn("- `_Marked` → ПометкаУдаления (Стандартный) — булево", out)

    def test_highlight(self):
        out = sto.format_table(wave_table(), highlight={"_fld344_rrref", "_fld338"}, types=TYPES)
        self.assertIn("- `_Fld338` → КвоКонт (Реквизит) — число ⬅", out)
        self.assertTrue([line for line in out if line.startswith("- Основание") and line.endswith(" ⬅")])
        self.assertIn("- `_Fld339RRef` → Склад (Реквизит)", out)

    def test_tabular_section_metadata_line(self):
        out = sto.format_table(goods_table(), types=TYPES)
        self.assertEqual(out[:3], ["### `_Document45_VT203` — Волна.Товары (ТабличнаяЧасть)",
                                   f"Метаданные: {WAVE}.ТабличнаяЧасть.Товары", "Колонки (4):"])
        self.assertIn("- `_Fld206` → Упакован (Реквизит) — булево", out)
        self.assertFalse([line for line in out if line.startswith("Индексы")])


class KindsTest(unittest.TestCase):
    def test_value_kind(self):
        cases = {"": "", None: "", "  ": "", "Строка, Число": "composite", "Логический": "bool", "Булево": "bool",
                 "Дата": "date", "Дата/Время": "date", "Время": "date", "Число": "number", "Строка": "string",
                 "ХранилищеЗначения": "storage", "УникальныйИдентификатор": "uuid",
                 "Справочник.Номенклатура": "ref", "ПеречислениеСсылка.Статусы": "ref", "CatalogRef": "ref",
                 "ДвоичныеДанные": "", " Число ": "number"}
        for type_1c, kind in cases.items():
            with self.subTest(type_1c=type_1c):
                self.assertEqual(sto.value_kind(type_1c), kind)

    def test_field_kind(self):
        self.assertEqual(sto.field_kind(fld("_Fld344_RTRef", part="ref_type")), "ref_type")
        self.assertEqual(sto.field_kind(fld("_Marked")), "bool")
        self.assertEqual(sto.field_kind(fld("_FOLDER")), "bool")
        self.assertEqual(sto.field_kind(fld("_Period")), "date")
        self.assertEqual(sto.field_kind(fld("_Fld338", metadata=f"{WAVE}.Реквизит.КвоКонт"), TYPES), "number")
        # посилання і складений тип - не вид простої колонки
        self.assertEqual(sto.field_kind(fld("_Fld339RRef", metadata=f"{WAVE}.Реквизит.Склад"), TYPES), "")
        self.assertEqual(sto.field_kind(fld("_Fld344", metadata=f"{WAVE}.Реквизит.Основание"), TYPES), "")
        self.assertEqual(sto.field_kind(fld("_Fld338", metadata=f"{WAVE}.Реквизит.КвоКонт")), "")
        self.assertEqual(sto.field_kind(fld("_Version")), "")

    def test_cols(self):
        self.assertEqual(sto._cols(["_Fld1", "_Fld2"]), "`_Fld1`, `_Fld2`")
        names = [f"_Fld{i}" for i in range(1, 9)]
        self.assertEqual(sto._cols(names), "`_Fld1`, `_Fld2`, `_Fld3`, `_Fld4`, `_Fld5`, `_Fld6` и ещё 2")
        self.assertEqual(sto._cols(names, limit=8), ", ".join(f"`{n}`" for n in names))
        self.assertEqual(sto._cols([]), "")


class QueryHintsTest(unittest.TestCase):
    def hint(self, hints, prefix):
        found = [h for h in hints if h.startswith("💡 " + prefix)]
        self.assertEqual(len(found), 1, f"{prefix!r} не найдено в {hints}")
        return found[0]

    def test_empty(self):
        self.assertEqual(sto.query_hints([]), [])
        self.assertEqual(sto.query_hints([{"db_table": "_YearOffset", "fields": [fld("_Ofset", kind=None)]}]), [])

    def test_all_hints_prefixed(self):
        hints = sto.query_hints([wave_table(), goods_table()], TYPES)
        self.assertTrue(hints)
        self.assertTrue(all(h.startswith("💡 ") for h in hints))

    def test_tabular_section_and_ref(self):
        hints = sto.query_hints([goods_table()], TYPES)
        self.assertIn("_LineNoNNN", self.hint(hints, "строки ТЧ связаны с шапкой"))
        self.assertIn("e1cib/data", self.hint(hints, "ссылка - `binary(16)`"))
        self.assertEqual(sto.query_hints([{"purpose": "Основная", "fields": [fld("_Fld338")]}]), [])

    def test_composite_codes_only_present_parts(self):
        hint = self.hint(sto.query_hints([wave_table()], TYPES), "составное поле")
        self.assertTrue(hint.startswith("💡 составное поле: `_TYPE` - вид значения: `0x01` Неопределено, "
                                        "`0x08` Ссылка (`_RTRef` + `_RRRef`); значение - в колонке своей части; "
                                        "`_RTRef` - код типа"))
        table = {"fields": [fld("_Fld350_TYPE", part="type"), fld("_Fld350_N", part="number"),
                            fld("_Fld350_S", part="string")]}
        hint = self.hint(sto.query_hints([table]), "составное поле")
        self.assertEqual(hint, "💡 составное поле: `_TYPE` - вид значения: `0x01` Неопределено, `0x03` Число "
                               "(`_N`), `0x05` Строка (`_S`); значение - в колонке своей части")

    def test_recorder_tref(self):
        table = {"fields": [fld("_RecorderTRef", part="ref_type"), fld("_RecorderRRef", part="ref"),
                            fld("_Fld344_RTRef", part="ref_type")]}
        hint = self.hint(sto.query_hints([table]), "ссылка на несколько типов без `_TYPE`")
        self.assertIn("(`_RecorderTRef`)", hint)
        self.assertNotIn("_Fld344_RTRef", hint)

    def test_accounting_register(self):
        for db in ("_AccountDtRRef", "_Fld344CtRRef", "_Fld344Dt", "_Fld344Ct_TYPE"):
            with self.subTest(db=db):
                self.hint(sto.query_hints([{"fields": [fld(db)]}]), "регистр бухгалтерии")
        hints = sto.query_hints([{"fields": [fld("_Fld338"), fld("_Fld339RRef"), fld("_Date_Time")]}])
        self.assertFalse([h for h in hints if "регистр бухгалтерии" in h])

    def test_enum(self):
        self.hint(sto.query_hints([{"fields": [fld("_IDRRef"), fld("_EnumOrder")]}]), "значение перечисления")

    def test_bool_with_standard_notes(self):
        hint = self.hint(sto.query_hints([wave_table()], TYPES), "булево")
        self.assertEqual(hint, "💡 булево - `binary(1)`: `0x01` Истина, `0x00` Ложь (`_Marked`, `_Posted`); "
                               "`_Marked` - пометка удаления; `_Posted` - проведён")
        hint = self.hint(sto.query_hints([{"fields": [fld("_Folder"), fld("_Marked")]}]), "булево")
        self.assertIn("`_Folder` наоборот: `0x00` - группа, `0x01` - элемент", hint)

    def test_bool_in_simple_field_needs_types(self):
        self.assertFalse([h for h in sto.query_hints([goods_table()]) if "булево" in h])
        hint = self.hint(sto.query_hints([goods_table()], TYPES), "булево")
        self.assertIn("(`_Fld206`)", hint)
        self.assertNotIn("пометка удаления", hint)

    def test_dates_strings_storage(self):
        types = dict(TYPES, **{"Справочник.Файлы.Реквизит.Данные": "ХранилищеЗначения"})
        table = {"fields": [fld("_Date_Time"), fld("_Fld340", metadata=f"{WAVE}.Реквизит.Комментарий"),
                            fld("_Fld400", metadata="Справочник.Файлы.Реквизит.Данные")]}
        hints = sto.query_hints([table], types)
        self.assertTrue(self.hint(hints, "даты").startswith("💡 даты (`_Date_Time`): в базе со смещением дат"))
        self.assertTrue(self.hint(hints, "строки").startswith("💡 строки (`_Fld340`) - `nvarchar`"))
        self.assertTrue(self.hint(hints, "хранилище значения").startswith("💡 хранилище значения (`_Fld400`)"))

    def test_kind_columns_deduplicated(self):
        # одна колонка в кількох таблицях (підсумки регістру) - у переліку один раз
        tables = [{"fields": [fld("_Period")]}, {"fields": [fld("_Period")]}]
        self.assertTrue(self.hint(sto.query_hints(tables), "даты").startswith("💡 даты (`_Period`):"))


class MetadataTest(unittest.TestCase):
    def test_columns_by_metadata(self):
        result = sto.columns_by_metadata([wave_table(), goods_table()])
        self.assertEqual(list(result), [f"{WAVE}.Реквизит.КвоКонт", f"{WAVE}.Реквизит.Основание",
                                        f"{WAVE}.Реквизит.Склад", f"{WAVE}.Реквизит.Комментарий",
                                        f"{WAVE}.ТабличнаяЧасть.Товары.Реквизит.Количество",
                                        f"{WAVE}.ТабличнаяЧасть.Товары.Реквизит.Упакован"])
        self.assertEqual([c["db"] for c in result[f"{WAVE}.Реквизит.Основание"]],
                         ["_Fld344_TYPE", "_Fld344_RTRef", "_Fld344_RRRef"])

    def test_columns_by_metadata_skips_standard(self):
        tables = [{"fields": [fld("_Period", "Период", "Стандартный", metadata="РегистрСведений.Цены.Период"),
                              fld("_Fld12", "ОбластьДанных", "", metadata="ОбщийРеквизит.ОбластьДанных"),
                              fld("_Fld13", "Цена", metadata="РегистрСведений.Цены.Ресурс.Цена")]},
                  {"fields": [fld("_Fld13", "Цена", metadata="РегистрСведений.Цены.Ресурс.Цена")]}]
        result = sto.columns_by_metadata(tables)
        self.assertEqual(list(result), ["РегистрСведений.Цены.Ресурс.Цена"])
        self.assertEqual(len(result["РегистрСведений.Цены.Ресурс.Цена"]), 2)

    def test_metadata_types(self):
        objects = {
            ("Документ", "Волна"): {
                "attributes": [{"Имя": "КвоКонт", "Тип": "Число"}, {"Имя": "Склад", "Тип": "Справочник.Склады"},
                               {"Тип": "Строка"}, "мусор"],
                "tabular_sections": [{"Имя": "Товары", "Реквизиты": [{"Имя": "Упакован", "Тип": "Булево"}]},
                                     {"Имя": "Ошибки", "attributes": [{"Имя": "Текст", "Тип": "Строка"}]}],
            },
            ("РегистрСведений", "Цены"): {
                "register_info": {"dimensions": [{"Имя": "Номенклатура", "Тип": "Справочник.Номенклатура"}],
                                  "resources": [{"Имя": "Цена", "Тип": "Число"}]},
            },
            ("ОбщийРеквизит", "ОбластьДанных"): {"properties": {"Тип": "Число"}},
        }
        calls = []

        def get_object(object_type, object_name):
            calls.append((object_type, object_name))
            return objects.get((object_type, object_name))

        tables = [
            {"fields": [fld("_Fld338", metadata=f"{WAVE}.Реквизит.КвоКонт"),
                        fld("_Fld206", metadata=f"{WAVE}.ТабличнаяЧасть.Товары.Реквизит.Упакован"),
                        fld("_Fld344_TYPE", part="type", metadata="Документ.Заказ.Реквизит.Основание"),
                        fld("_IDRRef", "Ссылка", "Стандартный"),
                        fld("_Fld999", metadata="Неизвестный")]},
            {"fields": [fld("_Fld13", metadata="РегистрСведений.Цены.Ресурс.Цена"),
                        fld("_Fld12", metadata="ОбщийРеквизит.ОбластьДанных"),
                        fld("_Fld15", metadata="Справочник.Удаленный.Реквизит.Х")]},
        ]
        result = sto.metadata_types(get_object, tables)
        self.assertEqual(result, {
            f"{WAVE}.Реквизит.КвоКонт": "Число",
            f"{WAVE}.Реквизит.Склад": "Справочник.Склады",
            f"{WAVE}.ТабличнаяЧасть.Товары.Реквизит.Упакован": "Булево",
            f"{WAVE}.ТабличнаяЧасть.Ошибки.Реквизит.Текст": "Строка",
            "РегистрСведений.Цены.Измерение.Номенклатура": "Справочник.Номенклатура",
            "РегистрСведений.Цены.Ресурс.Цена": "Число",
            "ОбщийРеквизит.ОбластьДанных": "Число",
        })
        # кожен об'єкт - один раз; частини складених полів і шляхи без крапки - не запитуються
        self.assertEqual(sorted(calls), sorted([("Документ", "Волна"), ("РегистрСведений", "Цены"),
                                                ("ОбщийРеквизит", "ОбластьДанных"), ("Справочник", "Удаленный")]))

    def test_metadata_types_feed_field_kind(self):
        types = sto.metadata_types(lambda t, n: {"attributes": [{"Имя": "Активна", "Тип": "Булево"}]},
                                   [{"fields": [fld("_Fld50", metadata="Справочник.Склады.Реквизит.Активна")]}])
        hint = [h for h in sto.query_hints([{"fields": [fld("_Fld50", metadata="Справочник.Склады.Реквизит.Активна")]}],
                                           types) if "булево" in h]
        self.assertEqual(len(hint), 1)
        self.assertIn("(`_Fld50`)", hint[0])


class WarningsNotesTest(unittest.TestCase):
    def test_warnings_empty(self):
        self.assertEqual(sto.warnings({}), [])
        self.assertEqual(sto.warnings({"checks": {"config": {"stale": True}, "sql": {"match_ok": True,
                                                                                      "match": 0.99}}}), [])

    def test_warnings_config_mismatch(self):
        src = {"checks": {"config": {"objects_without_tables": ["Справочник.Старый"],
                                     "tables_without_object": ["_Reference99", "_InfoRg100"],
                                     "fields_without_column": [], "columns_without_field": None}}}
        self.assertEqual(sto.warnings(src), [
            "структура хранения расходится с конфигурацией в индексе (3 расхождений) - выгружены из разных версий; "
            "колонки могут не совпадать"])

    def test_warnings_other_database(self):
        self.assertEqual(sto.warnings({"checks": {"sql": {"match_ok": False, "match": 0.42}}}),
                         ["структура совпадает со снимком SQL на 42% - похоже, другая база"])
        self.assertEqual(sto.warnings({"checks": {"sql": {"match_ok": False}}}),
                         ["структура совпадает со снимком SQL на 0% - похоже, другая база"])

    def test_notes(self):
        self.assertEqual(sto.notes({}), [])
        self.assertEqual(sto.notes({"checks": {"sql": {"match_ok": True}}}), [])
        # інша база - уже попередження, відомостей не треба
        self.assertEqual(sto.notes({"checks": {"sql": {"match_ok": False, "missing_tables": ["_Reference1"]}}}), [])
        out = sto.notes({"checks": {"sql": {"match_ok": True, "missing_tables": ["_Reference1", "_InfoRg2"],
                                            "missing_columns": {"_Document45": ["_Fld1"]}}}})
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].startswith("Снимок SQL ссылается на то, чего в базе нет: таблиц 2, объектов с "
                                          "пропавшими колонками 1 - "))


if __name__ == "__main__":
    unittest.main()
