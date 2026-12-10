# -*- coding: utf-8 -*-
"""Етап 3: інтеграційні тести SQL/структури зберігання, синтакс-помічника, перевірки BSL, документації
(стандарти, специфікації, ресурси, промпт) і HTTP-маршрутів /config/..., /health, /.

SQL і структура зберігання - на фікстурі mcp/tests/fixtures/sql (знімок TestStockDB, storage.json TestConf);
синтакс-помічник - на справжній колекції 1c_syntax_help (документація платформи, стабільна);
стандарти/специфікації - на папках /standards і /specs контейнера.

Запуск (з D:\\1C\\Projects\\MCP-1C, Git Bash):

    MSYS_NO_PATHCONV=1 docker compose run --rm --no-deps -T -v "$(pwd -W)/mcp:/app" mcp-server \\
        python -m unittest discover -s tests/integration -p "test_sql_and_misc_tools.py" -v

Семантичне ранжування не перевіряється: лише вміст (імена, рядки, зв'язки), фільтри, межі й помилки.
Коментар «# раніше (виправлено): ...» - регресійні тести знайдених і виправлених недоліків."""
import asyncio
import io
import json
import logging
import os
import re
import sys
import unittest
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integration_base import FIXTURE_CONF, QDRANT_URL, Client, call, srv  # noqa: E402

import config  # noqa: E402  (вже імпортований integration_base з тестовими налаштуваннями)

SQL_MODULE = FIXTURE_CONF / "CommonModules" / "РаботаСSQL" / "Ext" / "Module.bsl"
COMMON_MODULE = FIXTURE_CONF / "CommonModules" / "ОбщегоНазначения" / "Ext" / "Module.bsl"

# Усі об'єкти знімка SQL фікстури (mcp/tests/fixtures/sql/scripts)
SQL_OBJECTS = {
    "ext_Stock": "таблица", "ext_StockAudit": "таблица", "fn_StockBalance": "функция (скалярная)",
    "tr_ext_Stock_Audit": "триггер", "usp_RecalcPrices": "процедура", "usp_RecalcPrices_old": "процедура",
    "usp_SyncStock": "процедура", "usp_UpdateStock": "процедура", "usp_WriteMovement": "процедура",
    "Документ_ЗаказКлиента_Товары": "представление", "РегистрНакопления_ОстаткиТоваров": "представление",
    "РегистрСведений_ЦеныНоменклатуры": "представление", "Справочник_Номенклатура": "представление",
    "ext_MoveArchive": "таблица", "ext_ReportSnapshot": "таблица", "usp_CompactArchive": "процедура",
    "usp_RebuildReport": "процедура",
}
_RESULT_LINE = re.compile(r"^- (.+?) \*\*(\w+)\*\*", re.M)


def sql_hits(text: str):
    """search_sql_objects -> [(вид, ім'я), ...] у порядку виводу."""
    return [(m.group(1), m.group(2)) for m in _RESULT_LINE.finditer(text)]


def code_lines(text: str):
    """Нумеровані рядки тексту get_sql_object_code -> {номер: текст}."""
    return {int(m.group(1)): m.group(2) for m in re.finditer(r"^\s*(\d+): (.*)$", text, re.M)}


def section(text: str, header: str) -> str:
    """Рядок «**header:** ...» відповіді get_sql_object_code (порожньо - немає)."""
    m = re.search(rf"^\*\*{re.escape(header)}:\*\*(.*)$", text, re.M)
    return m.group(1).strip() if m else ""


# =====================================================================================================
# find_sql_usage
# =====================================================================================================
class FindSqlUsageTest(unittest.TestCase):
    def test_summary_lists_sql_objects_used_from_1c(self):
        """Без name - зведення: 6 об'єктів SQL, на які посилається код 1С (з динамічним «usp_Sync*»), з видом
        і кількістю процедур."""
        text = call("find_sql_usage")
        self.assertIn("Объекты SQL, используемые в 1С: 6 (процедура: 4, функция: 1", text)
        rows = {m.group(3): (int(m.group(1)), m.group(2).strip())
                for m in re.finditer(r"^\s*(\d+) \|\s+\d+ \| (\S+(?: \S+)?)\s*\| (\S+)$", text, re.M)}
        self.assertEqual(set(rows), {"fn_StockBalance", "usp_RecalcPrices", "usp_Sync*", "usp_SyncStock",
                                     "usp_UpdateStock", "РегистрНакопления_ОстаткиТоваров"})
        self.assertTrue(all(procs == 1 for procs, _ in rows.values()), rows)
        self.assertEqual(rows["fn_StockBalance"][1], "функция")
        for name in ("usp_RecalcPrices", "usp_Sync*", "usp_SyncStock", "usp_UpdateStock"):
            self.assertEqual(rows[name][1], "процедура", name)
        # вид представлення - окремий тест test_summary_kind_of_view_is_view
        # usp_WriteMovement викликається лише з SQL - у зведенні 1С його немає
        self.assertNotIn("usp_WriteMovement", text)

    def test_summary_kind_of_view_is_view(self):
        """Зведення: РегистрНакопления_ОстаткиТоваров - представлення у знімку SQL, вид має бути «представление»."""
        # раніше (виправлено): «таблица» - вид береться лише з коду 1С (from dbo.X), знімок SQL не враховується
        text = call("find_sql_usage")
        self.assertRegex(text, r"\| представление\s*\| РегистрНакопления_ОстаткиТоваров")

    def test_summary_limit(self):
        """limit обрізає зведення і каже, скільки всього."""
        text = call("find_sql_usage", limit=1)
        self.assertIn("⚠️ обрезано: показано 1 из 6", text)
        self.assertEqual(len(re.findall(r"^\s*\d+ \|", text, re.M)), 1)

    def test_summary_object_name_filter(self):
        """object_name у зведенні - лише процедури цього об'єкта 1С."""
        text = call("find_sql_usage", object_name="РаботаСSQL")
        self.assertIn("(в РаботаСSQL)", text)
        self.assertIn("usp_UpdateStock", text)
        other = call("find_sql_usage", object_name="ЗаказКлиента")
        self.assertNotIn("usp_UpdateStock", other)

    def test_wrapper_call_of_procedure(self):
        """Виклик через обгортку ВыполнитьПроцедуруSQL("usp_UpdateStock") - місце, рядок, ознака обгортки,
        у SQL - хто ще викликає (usp_SyncStock)."""
        text = call("find_sql_usage", name="usp_UpdateStock")
        self.assertIn("1 строк в 1 процедурах 1С (вызывает: 1)", text)
        self.assertIn("📄 ОбщийМодуль.РаботаСSQL.Модуль.ОбновитьОстаткиВSQL  ← обёртка, вызывающих: 1", text)
        self.assertIn('27 [вызывает]: ВыполнитьПроцедуруSQL("usp_UpdateStock", '
                      'ДокументСсылка.УникальныйИдентификатор());', text)
        self.assertIn("вызывает (1): usp_SyncStock", text)
        # номер рядка відповідає файлу вивантаження
        line27 = SQL_MODULE.read_text(encoding="utf-8-sig").splitlines()[26]
        self.assertIn('ВыполнитьПроцедуруSQL("usp_UpdateStock"', line27)

    def test_dynamic_name_prefix(self):
        """Обгортка з ім'ям, зібраним у коді (ВыполнитьПроцедуруSQL("usp_Sync" + ...)): «usp_Sync*» - місце виклику
        з позначкою «имя частично» і процедури снімка з таким початком; префікс має збігатися точно."""
        text = call("find_sql_usage", name="usp_Sync*")
        self.assertIn("🗄️ Обращения к объекту SQL «usp_Sync*»: 1 строк в 1 процедурах 1С (вызывает: 1)", text)
        self.assertIn("📄 ОбщийМодуль.РаботаСSQL.Модуль.СинхронизироватьВид  ← обёртка, вызывающих: 0", text)
        self.assertIn('66 [вызывает]: ВыполнитьПроцедуруSQL("usp_Sync" + ВидДанных);  [имя частично: usp_Sync*]',
                      text)
        module = (FIXTURE_CONF / "CommonModules/РаботаСSQL/Ext/Module.bsl").read_text(encoding="utf-8-sig")
        self.assertIn('ВыполнитьПроцедуруSQL("usp_Sync" + ВидДанных)', module.split("\n")[65])
        self.assertIn("🗄️ Процедуры снимка с таким началом (1): usp_SyncStock", text)
        self.assertIn("в коде 1С не найдено", call("find_sql_usage", name="usp_Sy*"))

    def test_dynamic_call_counts_for_full_name(self):
        """Повне ім'я, що починається з префікса динамічного виклику, - і прямий виклик, і динамічний
        (з позначкою); ім'я з іншим початком динамічного виклику не отримує."""
        text = call("find_sql_usage", name="usp_SyncStock")
        self.assertIn("«usp_SyncStock»: 2 строк в 2 процедурах 1С (вызывает: 2)", text)
        self.assertIn('57 [вызывает]: ВыполнитьПроцедуруSQL("usp_SyncStock");\n', text)
        self.assertIn("[имя частично: usp_Sync*]", text)
        text = call("find_sql_usage", name="usp_UpdateStock")
        self.assertNotIn("СинхронизироватьВид", text)
        self.assertNotIn("имя частично", text)

    def test_summary_dynamic_name_note(self):
        """Зведення: рядок «usp_Sync*» (процедура, без виду зі снімка) і пояснення «Имя*»."""
        text = call("find_sql_usage")
        self.assertRegex(text, r"(?m)^\s+1 \|\s+1 \| процедура\s+\| usp_Sync\*$")
        self.assertIn("«Имя*» - имя собирается в коде, известно начало.", text)

    def test_parser_sql_calls_of_dynamic_wrapper(self):
        """Парсер INIT (SQL_PROC_WRAPPERS) пише в test_1c_procedures sql_calls [{usp_Sync*, proc}] - звідси зведення
        бере виклики і без пошуку обгорток у тексті."""
        body = json.dumps({"filter": {"must": [{"key": "procedure_name", "match": {"value": "СинхронизироватьВид"}}]},
                           "with_payload": ["sql_calls", "object_name"], "limit": 5}).encode("utf-8")
        req = urllib.request.Request(f"{QDRANT_URL}/collections/test_1c_procedures/points/scroll", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            points = json.loads(r.read().decode("utf-8"))["result"]["points"]
        self.assertEqual([p["payload"]["object_name"] for p in points], ["РаботаСSQL"])
        self.assertEqual(points[0]["payload"]["sql_calls"], [{"name": "usp_Sync*", "kind": "proc"}])

    def test_schema_qualified_name(self):
        """dbo.X і [dbo].[X] - те саме, що X."""
        for name in ("dbo.usp_UpdateStock", "[dbo].[usp_UpdateStock]"):
            with self.subTest(name=name):
                text = call("find_sql_usage", name=name)
                self.assertIn("ОбщийМодуль.РаботаСSQL.Модуль.ОбновитьОстаткиВSQL", text)

    def test_exec_and_function_calls(self):
        """exec [dbo].[usp_RecalcPrices] і dbo.fn_StockBalance(...) у тексті запиту 1С."""
        text = call("find_sql_usage", name="usp_RecalcPrices")
        self.assertIn("📄 ОбщийМодуль.РаботаСSQL.Модуль.ПересчитатьЦеныSQL", text)
        self.assertIn("33 [вызывает]: Соединение.Execute(\"exec [dbo].[usp_RecalcPrices]", text)
        text = call("find_sql_usage", name="fn_StockBalance")
        self.assertIn("📄 ОбщийМодуль.РаботаСSQL.Модуль.ОстатокТовараSQL", text)
        self.assertIn("45 [вызывает]:", text)
        self.assertIn("функция (скалярная) fn_StockBalance", text)

    def test_view_read_maps_to_1c_table(self):
        """Представлення над таблицею 1С: читання з 1С (рядок 52), таблиця _AccumRg60, хто читає в SQL."""
        text = call("find_sql_usage", name="РегистрНакопления_ОстаткиТоваров")
        self.assertIn("представление над таблицей _AccumRg60 (РегистрНакопления.ОстаткиТоваров)", text)
        self.assertIn("52 [читает]: Возврат Соединение.Execute(\"select * from dbo.РегистрНакопления_ОстаткиТоваров",
                      text)
        self.assertIn("читает (2): usp_SyncStock, usp_UpdateStock", text)
        self.assertIn("_AccumRg60 - обращаются из SQL (1):", text)

    def test_1c_object_name_resolves_to_tables_and_view(self):
        """Ім'я об'єкта 1С (повне і коротке) та таблиця бази -> представлення і таблиці об'єкта."""
        text = call("find_sql_usage", name="РегистрНакопления.ОстаткиТоваров")
        self.assertIn("представление РегистрНакопления_ОстаткиТоваров (над таблицей _AccumRg60)", text)
        self.assertIn("52 [читает]:", text)
        for name in ("Номенклатура", "_Reference10"):
            with self.subTest(name=name):
                text = call("find_sql_usage", name=name)
                self.assertIn("Справочник.Номенклатура", text)
                self.assertIn("таблицы в базе: _Reference10, _Reference10_VT16", text)
                self.assertIn("в коде 1С не найдено", text)
                self.assertIn("читает (2): usp_SyncStock, usp_UpdateStock", text)

    def test_tabular_section_view(self):
        """Представлення табличної частини -> таблиця _Document40_VT45."""
        text = call("find_sql_usage", name="Документ_ЗаказКлиента_Товары")
        self.assertIn("_Document40_VT45 (Документ.ЗаказКлиента (ТабличнаяЧасть.Товары))", text)
        self.assertIn("читает (1): Документ_ЗаказКлиента_Товары", text)

    def test_sql_only_procedure(self):
        """usp_WriteMovement - з 1С не викликається, у SQL його викликає usp_UpdateStock."""
        text = call("find_sql_usage", name="usp_WriteMovement")
        self.assertIn("«usp_WriteMovement» в коде 1С не найдено", text)
        self.assertIn("вызывает (1): usp_UpdateStock", text)

    def test_table_writers_readers_trigger(self):
        """Таблиця ext_Stock: хто змінює (з операціями), хто читає, тригер."""
        text = call("find_sql_usage", name="ext_Stock")
        self.assertIn("изменяет (2): usp_SyncStock (delete, insert), usp_WriteMovement (update, insert)", text)
        self.assertIn("триггер (1): tr_ext_Stock_Audit", text)
        self.assertRegex(text, r"читает \(\d\): fn_StockBalance")

    def test_delete_from_is_not_a_read(self):
        """DELETE FROM dbo.ext_Stock у usp_SyncStock - запис, не читання."""
        # раніше (виправлено): «читает (2): fn_StockBalance, usp_SyncStock» - INIT/sql_loader/parsers/sql_text.py
        # dependencies(): _READ_RE (from|join) ловить «from» з «delete from» і не пропускає write_spans
        text = call("find_sql_usage", name="ext_Stock")
        self.assertIn("читает (1): fn_StockBalance", text)

    def test_unknown_name(self):
        """Невідоме ім'я - не знайдено в 1С і немає в знімку SQL."""
        text = call("find_sql_usage", name="usp_NoSuchProc")
        self.assertIn("«usp_NoSuchProc» в коде 1С не найдено", text)
        self.assertIn("⚠️ Объекта «usp_NoSuchProc» в снимке нет", text)

    def test_object_name_filter(self):
        """object_name - лише в цьому об'єкті 1С."""
        text = call("find_sql_usage", name="usp_UpdateStock", object_name="РаботаСSQL")
        self.assertIn("ОбщийМодуль.РаботаСSQL.Модуль.ОбновитьОстаткиВSQL", text)
        text = call("find_sql_usage", name="usp_UpdateStock", object_name="ЗаказКлиента")
        self.assertIn("в коде 1С не найдено", text)
        self.assertNotIn("ОбновитьОстаткиВSQL", text)

    def test_object_name_full_form(self):
        """object_name у формі «Тип.Ім'я» (як name: «Справочник.Номенклатура») має знаходити те саме."""
        # раніше (виправлено): «Обращений ... в коде 1С не найдено» - object_name порівнюється лише з коротким ім'ям,
        # повне «ОбщийМодуль.РаботаСSQL» мовчки нічого не знаходить
        text = call("find_sql_usage", name="usp_UpdateStock", object_name="ОбщийМодуль.РаботаСSQL")
        self.assertIn("ОбщийМодуль.РаботаСSQL.Модуль.ОбновитьОстаткиВSQL", text)


# =====================================================================================================
# get_sql_object_code
# =====================================================================================================
class GetSqlObjectCodeTest(unittest.TestCase):
    def test_procedure_full(self):
        """Процедура: опис, параметри, виклики, читання, зміни через виклики, хто використовує, текст."""
        text = call("get_sql_object_code", name="usp_UpdateStock")
        self.assertIn("# 🗄️ процедура dbo.usp_UpdateStock", text)
        self.assertIn("База: TestStockDB, снимок 2026-12-01, файл dbo.usp_UpdateStock.StoredProcedure.sql", text)
        self.assertEqual(section(text, "Описание"),
                         "Передача остатков по документу 1С (вызывается из 1С через ВыполнитьПроцедуруSQL)")
        self.assertEqual(section(text, "Параметры"), "@Key nvarchar(36)")
        self.assertEqual(section(text, "Вызывает"), "usp_WriteMovement")
        self.assertEqual(section(text, "Читает"), "РегистрНакопления_ОстаткиТоваров, Справочник_Номенклатура")
        self.assertEqual(section(text, "Изменяет через вызовы"), "usp_WriteMovement → ext_Stock (update, insert)")
        self.assertEqual(section(text, "Изменяет"), "")  # сама нічого не пише
        self.assertIn("из 1С (1): ОбщийМодуль.РаботаСSQL.Модуль.ОбновитьОстаткиВSQL", text)
        self.assertIn("вызывает (1): usp_SyncStock", text)
        self.assertIn("## Текст (строки 8-19 из 19)", text)   # номери файлу: шапка SSMS - рядки 1-7
        lines = code_lines(text)
        self.assertEqual(sorted(lines), list(range(8, 20)))
        self.assertEqual(lines[9], "CREATE PROCEDURE [dbo].[usp_UpdateStock]")
        self.assertEqual(lines[18].strip(), "EXEC dbo.usp_WriteMovement @ItemCode, @Warehouse, @Qty;")

    def test_file_line_numbers(self):
        """Кожен показаний номер - рядок файлу-скрипта фікстури з тим самим текстом (шапка SSMS врахована)."""
        script = Path(__file__).resolve().parents[1] / "fixtures" / "sql" / "scripts" / \
            "dbo.usp_UpdateStock.StoredProcedure.sql"
        file_lines = script.read_text(encoding="utf-8-sig").split("\n")
        lines = code_lines(call("get_sql_object_code", name="usp_UpdateStock"))
        self.assertTrue(lines)
        for no, text in lines.items():
            self.assertEqual(file_lines[no - 1].rstrip(), text.rstrip(), no)

    def test_schema_prefix(self):
        """dbo.X - те саме, що X; процедура з записом: «Изменяет» з операціями."""
        text = call("get_sql_object_code", name="dbo.usp_WriteMovement")
        self.assertIn("# 🗄️ процедура dbo.usp_WriteMovement", text)
        self.assertEqual(section(text, "Параметры"),
                         "@ItemCode nvarchar(25), @Warehouse nvarchar(50), @Qty numeric(15, 3)")
        self.assertEqual(section(text, "Изменяет"), "ext_Stock (update, insert)")
        self.assertIn("вызывает (1): usp_UpdateStock", text)

    def test_line_range(self):
        """start_line/end_line - лише ці рядки і підказка, звідки продовжити."""
        text = call("get_sql_object_code", name="usp_UpdateStock", start_line=15, end_line=17)
        self.assertIn("## Текст (строки 15-17 из 19)", text)
        lines = code_lines(text)
        self.assertEqual(sorted(lines), [15, 16, 17])
        self.assertIn("FROM dbo.РегистрНакопления_ОстаткиТоваров r", lines[16])
        self.assertIn('далее ещё 2: get_sql_object_code("usp_UpdateStock", start_line=18)', text)

    def test_start_line_only(self):
        """Лише start_line - до кінця тексту."""
        text = call("get_sql_object_code", name="usp_UpdateStock", start_line=18)
        self.assertIn("## Текст (строки 18-19 из 19)", text)
        self.assertEqual(sorted(code_lines(text)), [18, 19])

    def test_end_line_only(self):
        """Лише end_line - від початку до end_line."""
        text = call("get_sql_object_code", name="usp_UpdateStock", end_line=10)
        self.assertEqual(sorted(code_lines(text)), [8, 9, 10])

    def test_bad_ranges(self):
        """start_line > end_line і start_line за кінцем тексту - помилка з поясненням."""
        self.assertEqual(call("get_sql_object_code", name="usp_UpdateStock", start_line=10, end_line=3),
                         "❌ start_line (10) больше end_line (3)")
        text = call("get_sql_object_code", name="usp_UpdateStock", start_line=50)
        self.assertTrue(text.startswith("❌ start_line=50 за концом текста: текст dbo.usp_UpdateStock - строки 8-19"), text)

    def test_copies(self):
        """Версії X / X_old: по порядку використання (першою - та, що викликається з 1С), без оцінок; у представлення -
        «+ копий»."""
        text = call("get_sql_object_code", name="usp_RecalcPrices")
        self.assertIn("Версии: usp_RecalcPrices (этот объект), usp_RecalcPrices_old", text)
        self.assertIn("из 1С (1): ОбщийМодуль.РаботаСSQL.Модуль.ПересчитатьЦеныSQL", text)
        text = call("get_sql_object_code", name="usp_RecalcPrices_old")
        self.assertIn("Версии: usp_RecalcPrices, usp_RecalcPrices_old (этот объект)", text)
        self.assertNotIn("действующ", text)
        self.assertIn("вызывающих в 1С и в SQL-объектах снимка нет", text)
        text = call("get_sql_object_code", name="РегистрСведений_ЦеныНоменклатуры")
        self.assertIn("читает (2): usp_RecalcPrices (+ копий: 1)", text)

    def test_view_maps_to_1c_table_and_fields(self):
        """Представлення: таблиця 1С, таблиця бази і поля (ім'я 1С = колонка)."""
        text = call("get_sql_object_code", name="РегистрНакопления_ОстаткиТоваров")
        self.assertIn("# 🗄️ представление dbo.РегистрНакопления_ОстаткиТоваров", text)
        self.assertEqual(section(text, "Таблица 1С"), "РегистрНакопления.ОстаткиТоваров (в базе _AccumRg60)")
        self.assertEqual(section(text, "Поля"),
                         "Номенклатура = _Fld61RRef, Склад = _Fld62RRef, Количество = _Fld63")
        self.assertEqual(section(text, "Читает"), "_AccumRg60")
        self.assertIn("читает (2): usp_SyncStock, usp_UpdateStock", text)
        text = call("get_sql_object_code", name="Документ_ЗаказКлиента_Товары")
        self.assertEqual(section(text, "Таблица 1С"),
                         "Документ.ЗаказКлиента, табличная часть Товары (в базе _Document40_VT45)")
        self.assertIn("Номенклатура = _Fld47RRef", section(text, "Поля"))

    def test_table(self):
        """Таблиця: колонки, первинний ключ, хто змінює/читає, тригер."""
        text = call("get_sql_object_code", name="ext_Stock")
        self.assertIn("# 🗄️ таблица dbo.ext_Stock", text)
        self.assertEqual(section(text, "Колонки (4)"), "ItemCode nvarchar(25) NOT NULL, Warehouse nvarchar(50) "
                                                       "NOT NULL, Qty numeric(15, 3) NOT NULL, UpdatedAt datetime NOT NULL")
        self.assertEqual(section(text, "Индексы"), "PK_ext_Stock (primary key: ItemCode, Warehouse)")
        self.assertIn("изменяет (2): usp_SyncStock (delete, insert), usp_WriteMovement (update, insert)", text)
        self.assertIn("триггер (1): tr_ext_Stock_Audit", text)

    def test_trigger_and_function(self):
        """Тригер: подія і таблиця, що змінюється; функція: вид, читання, виклик з 1С."""
        text = call("get_sql_object_code", name="tr_ext_Stock_Audit")
        self.assertIn("# 🗄️ триггер dbo.tr_ext_Stock_Audit", text)
        self.assertEqual(section(text, "Триггер"), "after insert, update на ext_Stock")
        self.assertEqual(section(text, "Изменяет"), "ext_StockAudit (insert)")
        text = call("get_sql_object_code", name="fn_StockBalance")
        self.assertIn("# 🗄️ функция (скалярная) dbo.fn_StockBalance", text)
        self.assertEqual(section(text, "Читает"), "ext_Stock")
        self.assertIn("из 1С (1): ОбщийМодуль.РаботаСSQL.Модуль.ОстатокТовараSQL", text)

    def test_sync_stock(self):
        """usp_SyncStock: виклик usp_UpdateStock, зміни ext_Stock (delete, insert), виклики з 1С (регл. завдання
        і динамічне ім'я «usp_Sync» + ...)."""
        text = call("get_sql_object_code", name="usp_SyncStock")
        self.assertEqual(section(text, "Вызывает"), "usp_UpdateStock")
        self.assertEqual(section(text, "Изменяет"), "ext_Stock (delete, insert)")
        self.assertIn("РегистрНакопления_ОстаткиТоваров", section(text, "Читает"))
        self.assertIn("из 1С (2): ОбщийМодуль.РаботаСSQL.Модуль.СинхронизацияОстатков, "
                      "ОбщийМодуль.РаботаСSQL.Модуль.СинхронизироватьВид", text)

    def test_sync_stock_does_not_read_ext_stock(self):
        """usp_SyncStock лише видаляє/вставляє в ext_Stock - серед «Читает» його бути не повинно."""
        # раніше (виправлено): «Читает: ext_Stock, РегистрНакопления_ОстаткиТоваров, Справочник_Номенклатура» -
        # «DELETE FROM dbo.ext_Stock» розпізнається і як запис, і як читання (INIT sql_text.dependencies)
        text = call("get_sql_object_code", name="usp_SyncStock")
        self.assertEqual(section(text, "Читает"), "РегистрНакопления_ОстаткиТоваров, Справочник_Номенклатура")

    def test_unknown(self):
        """Невідомий об'єкт - помилка з підказкою пошуку."""
        text = call("get_sql_object_code", name="usp_NoSuchProc")
        self.assertTrue(text.startswith("❌ Объекта SQL «usp_NoSuchProc» в снимке нет"), text)
        self.assertIn("search_sql_objects", text)


# =====================================================================================================
# get_sql_object_code / search_sql_objects / find_sql_usage: довгі тексти
# =====================================================================================================
class LongSqlObjectTest(unittest.TestCase):
    """Довгі тексти: карта тексту (> 200 рядків), обрізання (> 600), сторінки, запис лише в хвості."""

    def test_text_map_without_truncation(self):
        """269 рядків: карта (розділи з «--», select into, однакові update підряд - діапазоном, транзакція,
        динамічний SQL), увесь текст без обрізання; короткий текст - без карти."""
        text = call("get_sql_object_code", name="usp_CompactArchive")
        self.assertIn("## Структура текста (строки → операции и разделы; 269 строк)", text)
        mapped = text.split("## Структура текста")[1].split("```")[1]
        for row in (r"^\s+16  select into #ToCompact$", r"^\s+19  -- 2\. Приведение старых кодов складов к новым$",
                    r"^ 20-259  update #ToCompact$", r"^\s+267  begin tran$", r"^\s+268  delete ext_MoveArchive$",
                    r"^\s+269  insert ext_MoveArchive$", r"^\s+271  commit tran$",
                    r"^\s+273  delete ext_MoveArchive \(динамический SQL\)$"):
            self.assertRegex(mapped, re.compile(row, re.M))
        self.assertNotIn("update #ToCompact", mapped.replace(" 20-259  update #ToCompact", ""))
        self.assertIn('Нужная часть: get_sql_object_code("usp_CompactArchive", start_line=N, end_line=M)', text)
        self.assertIn("## Текст (строки 8-276 из 276)", text)
        lines = code_lines(text)
        self.assertEqual(sorted(lines), list(range(8, 277)))
        self.assertIn("N'Склад 240'", lines[259])
        self.assertNotIn("обрезано", text)
        self.assertNotIn("Структура текста", call("get_sql_object_code", name="usp_UpdateStock"))

    def test_truncated_with_map_overflow(self):
        """630 рядків (у файлі 8-637): перші 600 і маркер «ещё 30 … start_line=608»; карта - 80 пунктів і «… ещё 71»;
        «Изменяет» - за всім текстом (запис у ext_ReportSnapshot лише в рядках 630-631 файлу)."""
        text = call("get_sql_object_code", name="usp_RebuildReport")
        self.assertIn("**Изменяет:** ext_ReportSnapshot (delete, insert)", text)
        self.assertIn("**Читает:** ext_MoveArchive", text)
        mapped = text.split("## Структура текста (строки → операции и разделы; 630 строк)")[1].split("```")[1]
        rows = [r for r in mapped.split("\n") if r.strip()]
        self.assertEqual(len(rows), 81)
        self.assertEqual(rows[-1], "… ещё 71 - дальше по start_line / end_line")
        self.assertRegex(rows[0], r"^\s+8  -- Пересборка помесячного отчёта по складам")
        self.assertRegex(mapped, re.compile(r"^\s+14  create table #Report$", re.M))
        self.assertNotIn("ext_ReportSnapshot", mapped)   # хвіст - поза 80 пунктами карти
        self.assertIn("## Текст (строки 8-607 из 637)", text)
        self.assertEqual(sorted(code_lines(text)), list(range(8, 608)))
        self.assertTrue(text.rstrip().endswith('⚠️ обрезано: показаны строки 8-607 из 637, ещё 30: '
                                               'get_sql_object_code("usp_RebuildReport", start_line=608)'),
                        text[-300:])

    def test_pages(self):
        """Друга сторінка за маркером - до кінця, без карти й маркера; заданий діапазон - «ℹ️», не «обрезано»."""
        text = call("get_sql_object_code", name="usp_RebuildReport", start_line=608)
        self.assertIn("## Текст (строки 608-637 из 637)", text)
        lines = code_lines(text)
        self.assertEqual(sorted(lines), list(range(608, 638)))
        self.assertIn("DELETE FROM dbo.ext_ReportSnapshot", lines[630])
        self.assertIn("INSERT INTO dbo.ext_ReportSnapshot", lines[631])
        self.assertNotIn("Структура текста", text)
        self.assertNotIn("обрезано", text)
        self.assertNotIn("ℹ️", text)
        text = call("get_sql_object_code", name="usp_RebuildReport", start_line=307, end_line=327)
        self.assertEqual(sorted(code_lines(text)), list(range(307, 328)))
        self.assertIn('ℹ️ показаны строки 307-327 из 637, далее ещё 310: '
                      'get_sql_object_code("usp_RebuildReport", start_line=328)', text)
        self.assertNotIn("⚠️", text)

    def test_tail_write_found(self):
        """Запис лише в хвості (після 600-го рядка) знаходять search_sql_objects, find_sql_usage, search_code_text."""
        text = call("search_sql_objects", query="ReportSnapshot")
        self.assertIn("- процедура **usp_RebuildReport**; изменяет: ext_ReportSnapshot", text)
        text = call("find_sql_usage", name="ext_ReportSnapshot")
        self.assertIn("изменяет (1): usp_RebuildReport (delete, insert)", text)
        text = call("search_code_text", text="ext_ReportSnapshot", scope="sql", object_name="usp_RebuildReport")
        self.assertIn("🗄️ SQL-объекты базы в «usp_RebuildReport»: 2 строк в 1 объектах", text)
        self.assertIn(">630: \tDELETE FROM dbo.ext_ReportSnapshot", text)
        self.assertIn(">631: \tINSERT INTO dbo.ext_ReportSnapshot", text)


# =====================================================================================================
# search_sql_objects
# =====================================================================================================
class SearchSqlObjectsTest(unittest.TestCase):
    def assertValidHits(self, hits):
        for kind, name in hits:
            self.assertIn(name, SQL_OBJECTS)
            self.assertEqual(kind, SQL_OBJECTS[name], name)

    def test_name_match_and_copy_after_original(self):
        """Збіг імені: оригінал і копія - копія після оригіналу; версії розраховано - без позначки «копия»."""
        text = call("search_sql_objects", query="RecalcPrices")
        self.assertIn("Снимок SQL: TestStockDB, 2026-12-01", text)
        hits = sql_hits(text)
        self.assertValidHits(hits)
        names = [n for _, n in hits]
        self.assertLess(names.index("usp_RecalcPrices"), names.index("usp_RecalcPrices_old"))
        self.assertIn("- процедура **usp_RecalcPrices_old**", text)
        self.assertNotIn("[копия usp_RecalcPrices]", text)
        self.assertIn("**usp_RecalcPrices** - Пересчёт цен на дату по регистру цен 1С (совпадение: имя", text)

    def test_kind_filter(self):
        """kind - лише об'єкти цього виду (корпус малий: семантика добирає всі об'єкти виду), збіги імені - першими."""
        labels = {"table": "таблица", "trigger": "триггер", "function": "функция (скалярная)"}
        by_name = {"table": ["ext_Stock", "ext_StockAudit"], "trigger": ["tr_ext_Stock_Audit"],
                   "function": ["fn_StockBalance"]}
        for kind, label in labels.items():
            with self.subTest(kind=kind):
                hits = sql_hits(call("search_sql_objects", query="Stock", kind=kind))
                self.assertEqual({n for _, n in hits}, {n for n, k in SQL_OBJECTS.items() if k == label})
                self.assertEqual(sorted(n for _, n in hits[:len(by_name[kind])]), by_name[kind])
        hits = sql_hits(call("search_sql_objects", query="остатки", kind="view"))
        self.assertTrue(hits)
        self.assertEqual({k for k, _ in hits}, {"представление"})
        hits = sql_hits(call("search_sql_objects", query="Stock", kind="procedure"))
        self.assertTrue({"usp_SyncStock", "usp_UpdateStock"} <= {n for _, n in hits})
        self.assertEqual({k for k, _ in hits}, {"процедура"})

    def test_write_target_and_description_in_line(self):
        """Рядок результату: що змінює процедура/тригер і опис з коментаря."""
        text = call("search_sql_objects", query="Stock")
        self.assertIn("- процедура **usp_WriteMovement**; изменяет: ext_Stock - Записывает изменение остатка", text)
        self.assertIn("- триггер **tr_ext_Stock_Audit**; изменяет: ext_StockAudit - Аудит изменений", text)
        self.assertValidHits(sql_hits(text))

    def test_limit(self):
        """limit - скільки показати."""
        hits = sql_hits(call("search_sql_objects", query="Stock", limit=2))
        self.assertEqual(len(hits), 2)
        self.assertValidHits(hits)
        self.assertLessEqual(len(sql_hits(call("search_sql_objects", query="Stock"))), 10)


# =====================================================================================================
# get_db_table
# =====================================================================================================
class GetDbTableTest(unittest.TestCase):
    def test_catalog_with_tabular_section(self):
        """Справочник: основна таблиця і ТЧ, колонки з іменами 1С і видами, індекси, код типу, підказки."""
        text = call("get_db_table", name="Справочник.Номенклатура")
        self.assertIn("Структура хранения базы (TestConf 1.0.0.1, выгружена 2026-12-01T10:00:00 UTC)", text)
        self.assertIn("### `_Reference10` — Справочник.Номенклатура (Основная, код типа 10 (_RTRef = 0x0000000A))",
                      text)
        self.assertIn("Колонки (13):", text)
        self.assertIn("- `_Fld11` → Артикул (Реквизит) — строка", text)
        self.assertIn("- `_Fld13RRef` → ОсновнойПоставщик (Реквизит) — ссылка", text)
        self.assertIn("- `_Fld15` → Услуга (Реквизит) — булево", text)
        self.assertIn("_Reference10_ByField11 (_Fld11, _IDRRef)", text)
        self.assertIn("### `_Reference10_VT16` — Справочник.Номенклатура.Штрихкоды (ТабличнаяЧасть)", text)
        self.assertIn("- `_Fld18` → Штрихкод (Реквизит) — строка", text)
        self.assertIn("строки ТЧ связаны с шапкой", text)
        # Номенклатура_old - інший об'єкт (_Reference20), сюди не потрапляє
        self.assertNotIn("_Reference20", text)

    def test_lookup_forms(self):
        """Таблиця бази, колонка (позначена ⬅), код типу, ТЧ, коротке ім'я - знаходять ту саму структуру."""
        text = call("get_db_table", name="_Reference10")
        self.assertIn("### `_Reference10` — Справочник.Номенклатура", text)
        self.assertNotIn("### `_Reference10_VT16`", text)
        self.assertIn('Все таблицы объекта: get_db_table("Справочник.Номенклатура")', text)
        text = call("get_db_table", name="_Fld11")
        self.assertIn("- `_Fld11` → Артикул (Реквизит) — строка ⬅", text)
        self.assertEqual(text.count("⬅"), 1)
        text = call("get_db_table", name="0x0000000A")
        self.assertIn("### `_Reference10` — Справочник.Номенклатура", text)
        text = call("get_db_table", name="Справочник.Номенклатура.Штрихкоды")
        self.assertIn("### `_Reference10_VT16`", text)
        self.assertNotIn("### `_Reference10` ", text)
        text = call("get_db_table", name="ОстаткиТоваров")
        self.assertIn("### `_AccumRg60` — РегистрНакопления.ОстаткиТоваров (Основная)", text)

    def test_view_name_maps_to_storage(self):
        """Ім'я представлення SQL над таблицею 1С -> таблиця 1С."""
        text = call("get_db_table", name="РегистрСведений_ЦеныНоменклатуры")
        self.assertIn("«РегистрСведений_ЦеныНоменклатуры» - представление SQL над таблицей _InfoRg70 "
                      "(РегистрСведений.ЦеныНоменклатуры)", text)
        self.assertIn("- `_Fld71RRef` → Номенклатура (Измерение) — ссылка", text)
        self.assertIn("- `_Fld72` → Цена (Ресурс) — число", text)
        self.assertIn("- `_Fld73` → Комментарий (Реквизит) — строка", text)
        text = call("get_db_table", name="Документ_ЗаказКлиента_Товары")
        self.assertIn("### `_Document40_VT45` — Документ.ЗаказКлиента.Товары (ТабличнаяЧасть)", text)
        self.assertIn("- `_Fld47RRef` → Номенклатура (Реквизит) — ссылка", text)

    def test_include_service(self):
        """Службові таблиці (підсумки регістра) - лише згадка без include_service, повна структура - з ним."""
        text = call("get_db_table", name="РегистрНакопления.ОстаткиТоваров")
        self.assertIn("Служебные таблицы (include_service=True): `_AccumRgT65` (Итоги)", text)
        self.assertNotIn("### `_AccumRgT65`", text)
        self.assertIn("Регистратор (Стандартный, составной тип): `_RecorderTRef` вид ссылки (код типа), "
                      "`_RecorderRRef` ссылка", text)
        self.assertIn("- `_Fld61RRef` → Номенклатура (Измерение) — ссылка", text)
        self.assertIn("- `_Fld63` → Количество (Ресурс) — число", text)
        text = call("get_db_table", name="РегистрНакопления.ОстаткиТоваров", include_service=True)
        self.assertIn("### `_AccumRgT65` — РегистрНакопления.ОстаткиТоваров.Итоги (Итоги)", text)
        self.assertIn("- `_Splitter` → — (служебное)", text)
        self.assertNotIn("Служебные таблицы (include_service=True)", text)
        # службову таблицу можна запитати і напряму
        self.assertIn("### `_AccumRgT65`", call("get_db_table", name="_AccumRgT65"))

    def test_owned_catalog(self):
        """Підпорядкований довідник: колонка власника `_OwnerIDRRef` (посилання) і індекс за власником і кодом."""
        text = call("get_db_table", name="Справочник.ДоговорыКонтрагентов")
        self.assertIn("### `_Reference90` — Справочник.ДоговорыКонтрагентов (Основная, код типа 90", text)
        self.assertIn("Колонки (8):", text)
        self.assertIn("- `_OwnerIDRRef` → Владелец (Стандартный) — ссылка", text)
        self.assertIn("- `_Fld91` → ДатаДоговора (Реквизит) — дата", text)
        self.assertIn("_Reference90_ByOwnerCode_SR (_OwnerIDRRef, _Code, _IDRRef)", text)
        self.assertIn("💡 даты (`_Fld91`)", text)
        self.assertNotIn("_ParentIDRRef", text)
        self.assertNotIn("Служебные таблицы", text)

    def test_catalog_service_table(self):
        """Службова таблиця довідника (`_RefSInf`, ИмяТаблицы порожнє) - згадка, include_service, прямий запит."""
        text = call("get_db_table", name="Справочник.Номенклатура")
        self.assertIn("Служебные таблицы (include_service=True): "
                      "`_RefSInf17` (ИнициализированныеПредопределенныеДанныеСправочника)", text)
        self.assertNotIn("### `_RefSInf17`", text)
        self.assertNotIn("_PDInitialized", text)
        text = call("get_db_table", name="Справочник.Номенклатура", include_service=True)
        self.assertIn("### `_RefSInf17` — Справочник.Номенклатура "
                      "(ИнициализированныеПредопределенныеДанныеСправочника)", text)
        self.assertIn("- `_PDInitialized` → — (служебное)", text)
        self.assertIn("### `_Reference10_VT16`", text)
        text = call("get_db_table", name="_RefSInf17")
        self.assertIn("### `_RefSInf17`", text)
        self.assertNotIn("### `_Reference10` ", text)
        self.assertIn('Все таблицы объекта: get_db_table("Справочник.Номенклатура")', text)

    def test_enum_and_constant(self):
        """Перелічення (_EnumOrder) і константа (_Fld81RRef → Значение)."""
        text = call("get_db_table", name="Перечисление.СтатусыЗаказов")
        self.assertIn("### `_Enum35` — Перечисление.СтатусыЗаказов (Основная, код типа 35 (_RTRef = 0x00000023))",
                      text)
        self.assertIn("- `_EnumOrder` → Порядок (Стандартный)", text)
        text = call("get_db_table", name="Константа.ОсновнойСклад")
        self.assertIn("### `_Const80` — Константа.ОсновнойСклад (Основная)", text)
        self.assertIn("- `_Fld81RRef` → Значение (Стандартный) — ссылка", text)

    def test_unknown(self):
        """Невідоме ім'я - пояснення, як шукати."""
        text = call("get_db_table", name="НетТакого")
        self.assertIn("Объекта «НетТакого» в структуре хранения нет", text)
        self.assertNotIn("###", text)

    def test_storage_matches_metadata(self):
        """Структура зберігання ↔ метадані: кожна колонка-реквизит Номенклатуры є в get_object_metadata
        з тією ж колонкою (· `_FldNN`)."""
        storage = call("get_db_table", name="Справочник.Номенклатура")
        meta = call("get_object_metadata", object_type="Справочник", object_name="Номенклатура")
        main = storage.split("### `_Reference10_VT16`")[0]
        attrs = re.findall(r"^- `(_Fld\d+(?:RRef)?)` → (\w+) \(Реквизит\)", main, re.M)
        self.assertEqual({a for _, a in attrs}, {"Артикул", "ЕдиницаИзмерения", "ОсновнойПоставщик", "Вес", "Услуга"})
        for column, attr in attrs:
            with self.subTest(attr=attr):
                self.assertRegex(meta, rf"\*\*{attr}\*\*[^\n]*`{column}`")

    def test_no_config_mismatch_warning(self):
        """Структура і конфігурація фікстури - з однієї версії: попередження про розбіжність бути не повинно."""
        # раніше (виправлено): «⚠️ структура хранения расходится с конфигурацией в индексе (2 расхождений)» - sql_loader
        # (storage_indexer.check_config/config_paths) чекає колонку «Константа.X.Реквизит.X»: парсер подає
        # тип константи як псевдо-реквизит, а у структурі зберігання поле значення константи має
        # Метаданные = «Константа.X» (сама константа, реквизитів у константи немає)
        text = call("get_db_table", name="Справочник.Номенклатура")
        self.assertNotIn("расходится с конфигурацией", text)


# =====================================================================================================
# Синтакс-помічник (справжня колекція 1c_syntax_help)
# =====================================================================================================
def result_titles(text: str, label: str):
    """«**Функция:** X» / «**Метод:** O.X» / «**Свойство:** O.X» -> [X, ...]."""
    return re.findall(rf"^\*\*{label}:\*\* (.+?)\s*$", text, re.M)


class BslSyntaxSearchGlobalFunctionTest(unittest.TestCase):
    def test_exact_name(self):
        """Точне ім'я функції - вона серед результатів з англійським ім'ям, синтаксисом і параметрами."""
        text = call("bslsyntax_search_global_function", query="СтрНайти", limit=2)
        self.assertIn("Найдено глобальных функций: 2", text)
        self.assertEqual(len(result_titles(text, "Функция")), 2)
        self.assertIn("СтрНайти", result_titles(text, "Функция"))
        self.assertIn("**Английское имя:** StrFind", text)
        self.assertIn("СтрНайти(<Строка>, <ПодстрокаПоиска>, <НаправлениеПоиска>, <НачальнаяПозиция>, "
                      "<НомерВхождения>)", text)

    def test_limit(self):
        """limit - кількість результатів."""
        for limit in (1, 7):
            with self.subTest(limit=limit):
                text = call("bslsyntax_search_global_function", query="длина строки", limit=limit)
                self.assertEqual(len(result_titles(text, "Функция")), limit)
                self.assertIn(f"Найдено глобальных функций: {limit}", text)


class BslSyntaxSearchMethodTest(unittest.TestCase):
    def test_object_filter(self):
        """object_name - лише методи цього об'єкта; Запрос.Выполнить є."""
        text = call("bslsyntax_search_method", object_name="Запрос", method_query="выполнить")
        titles = result_titles(text, "Метод")
        self.assertTrue(titles)
        self.assertTrue(all(t.startswith("Запрос.") for t in titles), titles)
        self.assertIn("Запрос.Выполнить", titles)
        self.assertIn("**Английское имя:** Execute", text)

    def test_method_query_only_and_limit(self):
        """Лише method_query - методи різних об'єктів; limit."""
        text = call("bslsyntax_search_method", method_query="добавить строку в таблицу значений", limit=3)
        self.assertIn("Найдено методов объектов: 3", text)
        self.assertEqual(len(result_titles(text, "Метод")), 3)
        text = call("bslsyntax_search_method", object_name="ТаблицаЗначений", method_query="добавить строку")
        self.assertIn("ТаблицаЗначений.Добавить", result_titles(text, "Метод"))

    def test_not_found_and_no_args(self):
        """Невідомий об'єкт - не знайдено; без аргументів - помилка."""
        text = call("bslsyntax_search_method", object_name="НетТакогоОбъекта", method_query="x")
        self.assertTrue(text.startswith("По запросу 'НетТакогоОбъекта x' методы объектов не найдены"), text)
        self.assertEqual(call("bslsyntax_search_method"), "❌ Укажите хотя бы object_name или method_query")


class BslSyntaxSearchPropertyTest(unittest.TestCase):
    def test_object_filter(self):
        """Свойства ТаблицаЗначений: Колонки з типом КоллекцияКолонокТаблицыЗначений."""
        text = call("bslsyntax_search_property", query="колонки", object_name="ТаблицаЗначений")
        titles = result_titles(text, "Свойство")
        self.assertIn("ТаблицаЗначений.Колонки", titles)
        self.assertTrue(all(t.startswith("ТаблицаЗначений.") for t in titles), titles)
        self.assertIn("**Тип:** КоллекцияКолонокТаблицыЗначений", text)

    def test_limit_and_not_found(self):
        """limit=1 - один результат; невідомий об'єкт - не знайдено."""
        text = call("bslsyntax_search_property", query="количество колонок", limit=1)
        self.assertEqual(len(result_titles(text, "Свойство")), 1, text)
        self.assertIn("Найдено свойств объектов: 1", text)
        text = call("bslsyntax_search_property", query="колонки", object_name="НетТакогоОбъекта")
        self.assertTrue(text.startswith("По запросу 'НетТакогоОбъекта колонки' свойства не найдены"), text)


class BslSyntaxGetDetailsTest(unittest.TestCase):
    def test_function_case_insensitive(self):
        """Глобальна функція: точне ім'я без урахування регістру, type function/global_function."""
        for name, item_type in (("СтрНайти", "function"), ("стрнайти", "global_function")):
            with self.subTest(name=name):
                text = call("bslsyntax_get_details", item_name=name, item_type=item_type)
                self.assertIn("# СтрНайти\n", text)
                self.assertIn("**Английское имя:** StrFind", text)
                self.assertIn("**<ПодстрокаПоиска> (обязательный)** — Тип: `Строка`", text)
                self.assertNotIn("Точного совпадения", text)

    def test_method_of_object(self):
        """Метод об'єкта з object_name (без урахування регістру)."""
        for obj in ("Запрос", "запрос"):
            with self.subTest(obj=obj):
                text = call("bslsyntax_get_details", item_name="Выполнить", item_type="method", object_name=obj)
                self.assertIn("# Запрос.Выполнить\n", text)
                self.assertIn("**Английское имя:** Execute", text)
                self.assertNotIn("ПостроительЗапроса", text)

    def test_method_of_many_objects(self):
        """«Добавить» без object_name - список об'єктів і перші три описи."""
        text = call("bslsyntax_get_details", item_name="Добавить", item_type="method")
        self.assertRegex(text, r"^⚠️ «Добавить» есть у \d+ объектов: ")
        self.assertIn("для нужного объекта укажите object_name", text)
        self.assertEqual(len(re.findall(r"^# \S+\.Добавить$", text, re.M)), 3)

    def test_property(self):
        """Свойство ТаблицаЗначений.Колонки - тип свойства."""
        text = call("bslsyntax_get_details", item_name="Колонки", item_type="property", object_name="ТаблицаЗначений")
        self.assertIn("# ТаблицаЗначений.Колонки\n", text)
        self.assertIn("## Тип свойства\n`КоллекцияКолонокТаблицыЗначений`", text)

    def test_no_exact_match_and_not_found(self):
        """Точного імені немає - явне попередження і ІНШІ елементи; невідомий об'єкт - не знайдено."""
        text = call("bslsyntax_get_details", item_name="СтрНайтиЧтоТо")
        self.assertTrue(text.startswith("⚠️ Точного совпадения «СтрНайтиЧтоТо» (тип 'function') нет."), text)
        self.assertIn("Это ДРУГИЕ элементы", text)
        self.assertNotIn("# СтрНайтиЧтоТо", text)
        text = call("bslsyntax_get_details", item_name="Колонки", item_type="property", object_name="НетТакогоОбъекта")
        self.assertTrue(text.startswith("❌ Элемент 'Колонки' типа 'property' в объекте 'НетТакогоОбъекта' не найден"),
                        text)


# =====================================================================================================
# Перевірка BSL (BSL Language Server + стандарти)
# =====================================================================================================
def diagnostics(text: str):
    """«❌ 2:9 [Rule] ...» -> [(рядок, колонка, правило), ...]."""
    return [(int(m.group(1)), int(m.group(2)), m.group(3))
            for m in re.finditer(r"^\S+ (\d+):(\d+) \[([\w:]+)\]", text, re.M)]


class BslCheckCodeTest(unittest.TestCase):
    def test_deprecated_and_standards(self):
        """ТекущаяДата - ❌ з позицією; Сообщить - ℹ️; ПолучитьОбъект() ради реквизиту - правило стандартів."""
        text = call("bslcheck_code", code="Процедура Тест()\n\tДата = ТекущаяДата();\n\tСообщить(\"Сейчас \" + Дата);\n"
                                          "КонецПроцедуры\n")
        self.assertIn("❌ 2:9 [DeprecatedCurrentDate]", text)
        self.assertIn("    > Дата = ТекущаяДата();", text)
        self.assertIn("ℹ️ 3:2 [DeprecatedMessage]", text)
        self.assertIn("Замечаний: 2 (❌ Error: 1, ℹ️ Information: 1)", text)
        text = call("bslcheck_code", code="Процедура Тест(Ссылка)\n\tИмя = Ссылка.ПолучитьОбъект().Наименование;\n"
                                          "\tСообщить(Имя);\nКонецПроцедуры\n")
        self.assertIn((2, 14, "std:GetObjectForAttribute"), diagnostics(text))

    def test_parse_error(self):
        """Синтаксична помилка - ParseError."""
        text = call("bslcheck_code", code="Процедура Тест(\n")
        self.assertIn("ParseError", {r for _, _, r in diagnostics(text)})
        self.assertIn("❌", text)

    def test_empty_code(self):
        """Порожній код - помилка параметра."""
        self.assertEqual(call("bslcheck_code", code="   "), "❌ Передайте код для проверки (параметр code)")


class BslCheckAnalyzeTest(unittest.TestCase):
    def test_fixture_module(self):
        """Файл фікстури: замечания з номерами рядків файлу (ТекущаяДата у рядку 33, COMОбъект у 12 і 74)."""
        text = call("bslcheck_analyze", file_path=str(SQL_MODULE))
        self.assertTrue(text.startswith("# Проверка Module.bsl"), text[:200])
        diags = diagnostics(text)
        self.assertIn((33, 72, "DeprecatedCurrentDate"), diags)
        self.assertIn((12, 12, "UsingObjectNotAvailableUnix"), diags)
        self.assertIn((74, 15, "UsingObjectNotAvailableUnix"), diags)
        lines = SQL_MODULE.read_text(encoding="utf-8-sig").splitlines()
        self.assertIn("ТекущаяДата()", lines[32])
        self.assertIn(f"    > {lines[32].strip()}", text)

    def test_bad_paths(self):
        """Не .bsl і відсутній файл - помилки."""
        text = call("bslcheck_analyze", file_path=str(FIXTURE_CONF / "Configuration.xml"))
        self.assertTrue(text.startswith("❌ Неподдерживаемый формат файла. Ожидается .bsl"), text)
        text = call("bslcheck_analyze", file_path="/app/nope/Module.bsl")
        self.assertTrue(text.startswith("❌ Файл не найден: /app/nope/Module.bsl"), text)


class BslCheckFormatTest(unittest.TestCase):
    def test_format_code(self):
        """Регістр ключових слів, відступи, пробіли навколо операторів."""
        text = call("bslcheck_format", code="если а=1 тогда\nб=2;\nконецесли;\n")
        self.assertIn("```bsl\nЕсли а = 1 Тогда\n\tб = 2;\nКонецЕсли;\n```", text)

    def test_format_file_does_not_change_it(self):
        """file_path: відформатований текст повертається, сам файл не змінюється."""
        before = SQL_MODULE.read_bytes()
        text = call("bslcheck_format", file_path=str(SQL_MODULE))
        self.assertEqual(SQL_MODULE.read_bytes(), before)
        self.assertIn("Процедура ОбновитьОстаткиВSQL(ДокументСсылка) Экспорт", text)
        self.assertIn('\tВыполнитьПроцедуруSQL("usp_UpdateStock", ДокументСсылка.УникальныйИдентификатор());', text)

    def test_no_input(self):
        """Ні code, ні file_path - помилка."""
        self.assertEqual(call("bslcheck_format"), "❌ Передайте код (code) или путь к .bsl файлу (file_path)")


# =====================================================================================================
# Документація: get_dev_standards, get_format_spec, ресурси standards:// і specs://, промпт develop_1c
# =====================================================================================================
def spec_files():
    return sorted(n for n in os.listdir(config.SPECS_DIR) if n.endswith(".md"))


class GetDevStandardsTest(unittest.TestCase):
    def test_outline(self):
        """Без теми - оглавление обох файлів (README.md пропускається)."""
        text = call("get_dev_standards")
        self.assertIn("## 1C_DEVELOPMENT_RULES.md", text)
        self.assertIn("## 1c-best-practices.md", text)
        self.assertIn("- Транзакции и блокировки", text)
        self.assertNotIn("README.md", text)

    def test_topic(self):
        """Тема - розділи з джерелом."""
        text = call("get_dev_standards", topic="транзакции")
        self.assertIn("_Источник: 1c-best-practices.md_\n\n## Транзакции и блокировки", text)
        self.assertIn("НачатьТранзакцию()", text)
        text = call("get_dev_standards", topic="маркеры изменений")
        self.assertIn("### Маркеры изменений (ОБЯЗАТЕЛЬНО!)", text)
        self.assertIn("//++ <Ваше_ФИО>", text)

    def test_unknown_topic(self):
        """Невідома тема - помилка з підказкою."""
        self.assertEqual(call("get_dev_standards", topic="zzqqxx несуществующее"),
                         "❌ По теме «zzqqxx несуществующее» разделов не найдено. Оглавление: "
                         "get_dev_standards() без параметров.")


class GetFormatSpecTest(unittest.TestCase):
    def test_outline_all_files(self):
        """Без параметрів - оглавление всіх файлів specs/."""
        text = call("get_format_spec")
        for name in spec_files():
            self.assertIn(f"## {name} — ", text)
        self.assertIn("- 17. Константы (Constants)", text)

    def test_topic(self):
        """topic - розділи всіх специфікацій з джерелом."""
        text = call("get_format_spec", topic="dataSetLink")
        self.assertIn("_Источник: 1c-dcs-spec.md → 5. Связи между наборами данных (dataSetLink)_", text)
        self.assertIn("| `sourceDataSet` | да | Имя набора-источника |", text)

    def test_file_outline_and_short_name(self):
        """file (коротке ім'я) без section - оглавление файлу."""
        text = call("get_format_spec", file="dcs")
        self.assertTrue(text.startswith("## 1c-dcs-spec.md — "), text[:100])
        self.assertIn("- 5. Связи между наборами данных (dataSetLink)", text)
        self.assertIn("  - 4.4. Поля набора данных (field)", text)

    def test_file_section(self):
        """section - номер або частина заголовка; лише цей розділ."""
        text = call("get_format_spec", file="config-objects", section="17")
        self.assertIn("## 17. Константы (Constants)", text)
        self.assertIn("XML-элемент: `<Constant>`", text)
        self.assertNotIn("## 18.", text)
        self.assertNotIn("## 16.", text)
        text = call("get_format_spec", file="dcs", section="Вычисляемые поля")
        self.assertIn("## 6. Вычисляемые поля (calculatedField)", text)
        self.assertNotIn("## 7.", text)

    def test_file_with_topic(self):
        """file + topic - пошук лише в цьому файлі."""
        text = call("get_format_spec", file="dcs", topic="dataSetLink")
        sources = set(re.findall(r"^_Источник: (\S+)", text, re.M))
        self.assertEqual(sources, {"1c-dcs-spec.md"})

    def test_errors(self):
        """Невідомий файл, розділ, тема - помилки з підказкою."""
        text = call("get_format_spec", file="nosuchfile")
        self.assertTrue(text.startswith("❌ Спецификация «nosuchfile» не найдена. Доступны: "), text)
        for name in spec_files():
            self.assertIn(name, text)
        text = call("get_format_spec", file="dcs", section="99.99")
        self.assertTrue(text.startswith("❌ Раздел «99.99» не найден. Оглавление:"), text)
        self.assertIn("## 1c-dcs-spec.md", text)
        self.assertEqual(call("get_format_spec", topic="zzqqxxyy"),
                         "❌ По теме «zzqqxxyy» разделов не найдено. Оглавление: get_format_spec() без параметров.")


async def _read_resource(uri: str) -> str:
    async with Client(srv.mcp) as client:
        result = await client.read_resource(uri)
        return "".join(getattr(r, "text", "") or "" for r in result)


async def _templates():
    async with Client(srv.mcp) as client:
        return {t.uri_template: t for t in await client.list_resource_templates()}


async def _prompt(task: str):
    async with Client(srv.mcp) as client:
        return await client.get_prompt("develop_1c", {"task": task})


class ResourcesAndPromptTest(unittest.TestCase):
    def test_templates_registered(self):
        """Шаблони ресурсів standards://{name} і specs://{name} (text/markdown)."""
        templates = asyncio.run(_templates())
        self.assertEqual(set(templates), {"standards://{name}", "specs://{name}"})
        self.assertTrue(all(t.mime_type == "text/markdown" for t in templates.values()))

    def test_standards_resource(self):
        """standards://<файл> - вміст файлу як є."""
        for name in ("1c-best-practices.md", "1C_DEVELOPMENT_RULES.md"):
            with self.subTest(name=name):
                expected = Path(config.STANDARDS_DIR, name).read_text(encoding="utf-8")
                self.assertEqual(asyncio.run(_read_resource(f"standards://{name}")).strip(), expected.strip())

    def test_specs_resource(self):
        """specs://<файл> і коротке ім'я (specs://dcs) - вміст файлу."""
        expected = Path(config.SPECS_DIR, "1c-dcs-spec.md").read_text(encoding="utf-8")
        self.assertEqual(asyncio.run(_read_resource("specs://dcs")).strip(), expected.strip())
        index = asyncio.run(_read_resource("specs://1c-specs-index.md"))
        self.assertTrue(index.startswith("# Сводный индекс спецификаций формата XML конфигурации 1С"))

    def test_unknown_resource(self):
        """Невідомий файл - помилка зі списком доступних."""
        logging.disable(logging.ERROR)  # FastMCP логує помилку ресурсу з traceback - тут вона очікувана
        self.addCleanup(logging.disable, logging.NOTSET)
        with self.assertRaisesRegex(Exception, r"Стандарт nope\.md не найден\. Доступны: .*1c-best-practices\.md"):
            asyncio.run(_read_resource("standards://nope.md"))
        with self.assertRaisesRegex(Exception, r"Спецификация nope\.md не найдена\. Доступны: .*1c-dcs-spec\.md"):
            asyncio.run(_read_resource("specs://nope.md"))

    def test_prompt_develop_1c(self):
        """Промпт develop_1c: задача і порядок роботи (стандарти, синтакс-помічник, bslcheck_code)."""
        result = asyncio.run(_prompt("добавить реквизит Вес"))
        self.assertEqual(len(result.messages), 1)
        msg = result.messages[0]
        self.assertEqual(msg.role, "user")
        self.assertTrue(msg.content.text.startswith("Задача по доработке конфигурации 1С: добавить реквизит Вес\n"))
        for tool in ("get_dev_standards", "bslsyntax_", "bslcheck_code", "find_procedure_code"):
            self.assertIn(tool, msg.content.text)


# =====================================================================================================
# HTTP: /config/manifest, /config/file/{path}, /config/zip, /health, /
# =====================================================================================================
def fixture_files():
    """Відносні шляхи всіх файлів вивантаження фікстури."""
    return sorted(p.relative_to(FIXTURE_CONF).as_posix() for p in FIXTURE_CONF.rglob("*") if p.is_file())


class HttpRoutesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from starlette.testclient import TestClient
        cls._client_cm = TestClient(srv.mcp.http_app())
        cls.client = cls._client_cm.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls._client_cm.__exit__(None, None, None)

    def setUp(self):
        # Токен вимкнено (окремі тести вмикають його самі)
        patcher = mock.patch.object(srv, "FILES_TOKEN", "")
        patcher.start()
        self.addCleanup(patcher.stop)

    def get(self, url, **kw):
        return self.client.get(url, **kw)

    def test_root(self):
        """/ - опис сервера з тестовими колекціями і спільною колекцією синтаксису."""
        data = self.get("/").json()
        self.assertEqual(data["collections"]["objects"], "test_1c_objects_meta")
        self.assertEqual(data["collections"]["procedures"], "test_1c_procedures")
        self.assertEqual(data["collections"]["syntax"], config.COLLECTION_SYNTAX)
        self.assertIn("bslcheck_code", data["bsl_syntax_checker"]["tools"])
        # раніше (виправлено): список інструментів був вписаний руками і застарів (23 з 35) -
        # тепер це всі зареєстровані інструменти з першим рядком опису
        listed = {line.split(" - ", 1)[0] for line in data["tools"]}
        registered = {t.name for t in asyncio.run(srv.mcp.list_tools())}
        self.assertEqual(listed, registered)
        self.assertIn("get_sql_object_code", listed)
        self.assertTrue(all(" - " in line for line in data["tools"]), data["tools"])

    def test_health(self):
        """/health - healthy, тестові колекції існують і не порожні, ембеддинги працюють."""
        data = self.get("/health").json()
        self.assertEqual(data["status"], "healthy")
        self.assertEqual(data["embedding_service"], "OK")
        self.assertGreater(data["embedding_dimension"], 0)
        for name in ("test_1c_objects_meta", "test_1c_modules_full", "test_1c_code_chunks", "test_1c_procedures"):
            self.assertTrue(data["collections"][name]["exists"], name)
            self.assertGreater(data["collections"][name]["points_count"], 0, name)

    def test_manifest(self):
        """Маніфест - усі файли вивантаження фікстури, відбиток; summary=1 - лише відбиток."""
        data = self.get("/config/manifest").json()
        self.assertEqual(data["config"], "TestConf")
        self.assertEqual(sorted(f["path"] for f in data["files"]), fixture_files())
        self.assertEqual(data["files_count"], len(fixture_files()))
        self.assertEqual(data["total_size"], sum((FIXTURE_CONF / p).stat().st_size for p in fixture_files()))
        summary = self.get("/config/manifest?summary=1").json()
        self.assertEqual(summary, {"config": "TestConf", "fingerprint": data["fingerprint"]})

    def test_manifest_object_and_prefix(self):
        """object=Тип.Ім'я - файли об'єкта (без Номенклатура_old); prefix - піддерево."""
        data = self.get("/config/manifest", params={"object": "Справочник.Номенклатура"}).json()
        self.assertEqual(data["object"], "Справочник.Номенклатура")
        paths = sorted(f["path"] for f in data["files"])
        expected = [p for p in fixture_files() if p == "Catalogs/Номенклатура.xml"
                    or p.startswith("Catalogs/Номенклатура/")]
        self.assertEqual(paths, expected)
        self.assertIn("Catalogs/Номенклатура/Ext/ObjectModule.bsl", paths)
        self.assertFalse(any("Номенклатура_old" in p for p in paths))
        # англійська назва типу (папка) теж приймається
        data = self.get("/config/manifest", params={"object": "Catalogs.Номенклатура"}).json()
        self.assertEqual(sorted(f["path"] for f in data["files"]), expected)
        data = self.get("/config/manifest", params={"prefix": "CommonModules/РаботаСSQL"}).json()
        self.assertEqual([f["path"] for f in data["files"]], ["CommonModules/РаботаСSQL/Ext/Module.bsl"])

    def test_manifest_object_errors(self):
        """Неправильний object - 400, немає об'єкта - 404."""
        for obj, status in (("Справочник", 400), ("Foo.Bar", 400), ("Справочник.../x", 400),
                            ("Справочник.НетТакого", 404)):
            with self.subTest(obj=obj):
                r = self.get("/config/manifest", params={"object": obj})
                self.assertEqual(r.status_code, status, r.text)
                self.assertIn("error", r.json())

    def test_file(self):
        """/config/file/<шлях> - файл як є і відбиток у заголовку."""
        r = self.get("/config/file/CommonModules/РаботаСSQL/Ext/Module.bsl")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, SQL_MODULE.read_bytes())
        fingerprint = self.get("/config/manifest?summary=1").json()["fingerprint"]
        self.assertEqual(r.headers["x-config-fingerprint"], fingerprint)
        r = self.get("/config/file/nope.xml")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json(), {"error": "Файл не знайдено: nope.xml"})

    def test_path_traversal(self):
        """Вихід за межі вивантаження - 400 (file і zip?path)."""
        for url in ("/config/file/..%2F..%2Fetc%2Fpasswd", "/config/file/..%2FTestConf%2F..%2F..%2Fx"):
            with self.subTest(url=url):
                r = self.get(url)
                self.assertEqual(r.status_code, 400, r.text)
                self.assertEqual(r.json(), {"error": "Шлях виходить за межі вивантаження"})
        r = self.get("/config/zip", params={"path": "../x"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json(), {"error": "Шлях виходить за межі вивантаження"})

    def test_zip_object_and_path(self):
        """zip?object - папка і XML об'єкта, шляхи від кореня; zip?path - піддерево; немає шляху - 404."""
        r = self.get("/config/zip", params={"object": "Справочник.Номенклатура"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "application/zip")
        names = sorted(zipfile.ZipFile(io.BytesIO(r.content)).namelist())
        self.assertEqual(names, [p for p in fixture_files() if p == "Catalogs/Номенклатура.xml"
                                 or p.startswith("Catalogs/Номенклатура/")])
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            self.assertEqual(z.read("Catalogs/Номенклатура.xml"), (FIXTURE_CONF / "Catalogs/Номенклатура.xml").read_bytes())
        r = self.get("/config/zip", params={"path": "CommonModules"})
        names = sorted(zipfile.ZipFile(io.BytesIO(r.content)).namelist())
        self.assertEqual(names, [p for p in fixture_files() if p.startswith("CommonModules/")])
        r = self.get("/config/zip", params={"path": "NoSuchFolder"})
        self.assertEqual(r.status_code, 404)

    def test_zip_full(self):
        """zip без параметрів - усе вивантаження."""
        r = self.get("/config/zip")
        self.assertEqual(r.status_code, 200)
        names = sorted(zipfile.ZipFile(io.BytesIO(r.content)).namelist())
        self.assertEqual(names, fixture_files())

    def test_token(self):
        """FILES_TOKEN заданий: /config/... без токена або з неправильним - 401; X-Files-Token або Bearer - 200;
        /health і / токена не потребують."""
        with mock.patch.object(srv, "FILES_TOKEN", "s3cret"):
            for url in ("/config/manifest?summary=1", "/config/file/Configuration.xml",
                        "/config/zip?path=CommonModules"):
                with self.subTest(url=url):
                    self.assertEqual(self.get(url).status_code, 401)
                    self.assertEqual(self.get(url, headers={"X-Files-Token": "wrong"}).status_code, 401)
                    self.assertEqual(self.get(url, headers={"Authorization": "Bearer wrong"}).status_code, 401)
                    self.assertEqual(self.get(url, headers={"X-Files-Token": "s3cret"}).status_code, 200)
                    self.assertEqual(self.get(url, headers={"Authorization": "Bearer s3cret"}).status_code, 200)
            r = self.get("/config/manifest?summary=1")
            self.assertEqual(r.json(), {"error": "Потрібен токен: заголовок X-Files-Token"})
            self.assertEqual(self.get("/health").status_code, 200)
            self.assertEqual(self.get("/").status_code, 200)
        # токен вимкнено - без заголовка
        self.assertEqual(self.get("/config/manifest?summary=1").status_code, 200)


if __name__ == "__main__":
    unittest.main()
