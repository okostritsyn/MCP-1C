# -*- coding: utf-8 -*-
"""Димовий тест етапу 3: кожен інструмент MCP один раз на фікстурі TestConf - відповідь не порожня, без помилки
інструмента ([isError]), traceback і «❌ Ошибка». Перевірки навмисно м'які; змістовні - у тестах окремих інструментів.

SMOKE_OUTPUT_DIR=<тека> - зберегти відповідь кожного інструмента у <тека>/<інструмент>.txt (щоб бачити, що
інструменти повертають на фікстурі), напр. -v "$(pwd -W)/cache:/cache" -e SMOKE_OUTPUT_DIR=/cache/stage3_outputs."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integration_base import FIXTURE_CONF, call, tool_names  # noqa: E402

BSL_SAMPLE = ("Процедура Тест()\n"
              "\tДата = ТекущаяДата();\n"
              "\tСообщить(\"Сейчас \" + Дата);\n"
              "КонецПроцедуры\n")

# Інструмент -> аргументи одного виклику
CALLS = {
    # синтакс-помічник (справжня колекція 1c_syntax_help - документація платформи)
    "bslsyntax_search_global_function": dict(query="длина строки"),
    "bslsyntax_search_method": dict(object_name="ТаблицаЗначений", method_query="добавить строку"),
    "bslsyntax_search_property": dict(query="колонки", object_name="ТаблицаЗначений"),
    "bslsyntax_get_details": dict(item_name="СтрДлина", item_type="function"),
    # перевірка коду
    "bslcheck_code": dict(code=BSL_SAMPLE),
    "bslcheck_analyze": dict(file_path=str(FIXTURE_CONF / "CommonModules" / "ОбщегоНазначения" / "Ext" / "Module.bsl")),
    "bslcheck_format": dict(code="процедура тест()\nсообщить(1);\nконецпроцедуры\n"),
    # стандарти, специфікації, файли вивантаження
    "get_dev_standards": dict(),
    "get_format_spec": dict(),
    "get_object_xml": dict(object_type="Справочник", object_name="Номенклатура"),
    "get_template_structure": dict(object_type="Обработка", object_name="ПечатьЭтикеток", template="Этикетка"),
    # метадані
    "get_object_metadata": dict(object_type="Справочник", object_name="Номенклатура"),
    "search_by_structure": dict(attribute_name="Артикул"),
    "search_by_relationship": dict(relationship_type="register_records", target_object="ОстаткиТоваров"),
    "diagnose_database": dict(),
    "search_1c_objects": dict(query="товары номенклатура"),
    "list_metadata_objects": dict(),
    "list_object_modules": dict(object_type="Справочник", object_name="Номенклатура"),
    "find_object_references": dict(object_type="Справочник", object_name="Номенклатура"),
    "get_form_structure": dict(object_type="Справочник", object_name="Номенклатура", form_name="ФормаЭлемента"),
    # код
    "search_1c_code": dict(query="запись движений по остаткам товаров"),
    "search_1c_procedures": dict(query="рассчитать сумму товаров"),
    "search_procedures_direct": dict(query="ПолучитьЦену"),
    "find_procedure_code": dict(object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                                procedure_name="РассчитатьСуммуТоваров"),
    "get_module_outline": dict(object_type="ОбщийМодуль", object_name="РаботаСSQL"),
    "get_module_full_code": dict(object_type="Документ", object_name="ЗаказКлиента", module_name="МодульОбъекта"),
    "search_code_text": dict(text="ВыполнитьПроцедуруSQL"),
    "analyze_procedure_calls": dict(object_type="Документ", object_name="ЗаказКлиента",
                                    procedure_name="ОбработкаПроведения", direction="callees", depth=4),
    "find_similar_procedures": dict(object_type="ОбщийМодуль", object_name="ОбщегоНазначения",
                                    procedure_name="РассчитатьСуммуТоваров"),
    # SQL і структура зберігання
    "find_sql_usage": dict(name="usp_UpdateStock"),
    "get_sql_object_code": dict(name="usp_UpdateStock"),
    "search_sql_objects": dict(query="остатки товаров на складе"),
    "get_db_table": dict(name="Справочник.Номенклатура"),
    # довідка конфігурації
    "get_object_help": dict(object_type="Справочник", object_name="Номенклатура"),
    "search_help": dict(query="заказ покупателя на поставку товаров"),
}

BAD_MARKERS = ("[isError]", "Traceback (most recent call last)", "❌ Ошибка")
OUTPUT_DIR = os.environ.get("SMOKE_OUTPUT_DIR", "")


class SmokeTest(unittest.TestCase):
    def test_all_tools_covered(self):
        """Кожен зареєстрований інструмент є в CALLS (новий інструмент - додайте виклик)."""
        self.assertEqual(sorted(CALLS), tool_names())


def _make_test(tool: str, args: dict):
    def test(self):
        text = call(tool, **args)
        if OUTPUT_DIR:
            Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
            (Path(OUTPUT_DIR) / f"{tool}.txt").write_text(f"# {tool}({args})\n\n{text}", encoding="utf-8")
        self.assertTrue(text.strip(), f"{tool}: порожня відповідь")
        for marker in BAD_MARKERS:
            self.assertNotIn(marker, text, f"{tool}: {text[:600]}")
    test.__doc__ = f"{tool}({', '.join(f'{k}={v!r}' for k, v in args.items())[:150]})"
    return test


for _tool, _args in CALLS.items():
    setattr(SmokeTest, f"test_{_tool}", _make_test(_tool, _args))


if __name__ == "__main__":
    unittest.main()
