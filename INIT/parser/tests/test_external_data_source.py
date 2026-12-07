# -*- coding: utf-8 -*-
"""Вложенные объекты внешнего источника данных (Д1, Д2): модули и формы таблиц, кубов, таблиц измерений.

    python -m unittest discover -s tests      (из INIT/parser)

Синтетический источник: таблица с модулем объекта и формой (обработчик есть и обработчик удалён), куб с модулем
менеджера, таблица измерений куба с модулем менеджера. Раскладка кубов в выгрузке не сверена с платформой
(в выгрузках УПП / And кубов нет) - по аналогии с таблицами.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from parse_1c_conf import Config1CParser, form_module_name, nested_prefix  # noqa: E402
except ImportError:  # pragma: no cover - зависимости парсера есть в контейнере parser-1c
    Config1CParser = None

from test_common_templates import descriptor, write  # noqa: E402

FORM_XML = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Form xmlns="http://v8.1c.ru/8.3/xcf/logform" xmlns:v8="http://v8.1c.ru/8.1/data/core" version="2.11">'
            '<Events><Event name="OnOpen">ПриОткрытии</Event>'
            '<Event name="OnCreateAtServer">ПриСозданииНаСервере</Event></Events>'
            '</Form>')


@unittest.skipIf(Config1CParser is None, "нет зависимостей парсера")
class ExternalDataSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cfg, out = Path(cls.tmp.name) / "cfg", Path(cls.tmp.name) / "out"
        src = cfg / "ExternalDataSources"
        write(src / "Учет.xml", descriptor("ExternalDataSource", "Учет"))
        t = src / "Учет" / "Tables" / "Товары"
        write(t.parent / "Товары.xml", descriptor("Table", "Товары"))
        write(t / "Ext" / "ObjectModule.bsl", "Процедура ПередЗаписью(Отказ)\nКонецПроцедуры\n")
        write(t / "Forms" / "ФормаСписка.xml", descriptor("Form", "ФормаСписка"))
        write(t / "Forms" / "ФормаСписка" / "Ext" / "Form.xml", FORM_XML)
        write(t / "Forms" / "ФормаСписка" / "Ext" / "Form" / "Module.bsl",
              "&НаКлиенте\nПроцедура ПриОткрытии(Отказ)\nКонецПроцедуры\n")
        c = src / "Учет" / "Cubes" / "Продажи"
        write(c / "Ext" / "ManagerModule.bsl", "Функция Куб() Экспорт\n\tВозврат 1;\nКонецФункции\n")
        write(c / "DimensionTables" / "Регионы" / "Ext" / "ManagerModule.bsl",
              "Функция Регион() Экспорт\n\tВозврат 2;\nКонецФункции\n")
        with contextlib.redirect_stdout(io.StringIO()):
            Config1CParser(str(cfg), str(out)).parse()
        cls.root = next(p.parent for p in out.rglob("modules_metadata.json"))
        cls.modules = {Path(m["file_path"]).stem for m in
                       json.loads((cls.root / "modules_metadata.json").read_text(encoding="utf-8"))
                       if m["object_name"] == "Учет"}
        cls.meta = json.loads((cls.root / "metadata" / "ВнешнийИсточникДанных" / "Учет.json")
                              .read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_helpers(self):
        self.assertEqual(nested_prefix(("Учет", "Tables", "Товары", "Ext", "ObjectModule.bsl")), "Товары")
        self.assertEqual(nested_prefix(("Cubes", "К", "DimensionTables", "И", "Ext", "M.bsl")), "К.И")
        self.assertEqual(nested_prefix(("Documents", "Д", "Ext", "ObjectModule.bsl")), "")
        self.assertEqual(form_module_name("Товары.ФормаСписка"), "Товары.МодульФормы_ФормаСписка")
        self.assertEqual(form_module_name("ФормаЭлемента"), "МодульФормы_ФормаЭлемента")

    def test_module_names(self):
        self.assertEqual(self.modules, {"Товары.МодульОбъекта", "Товары.МодульФормы_ФормаСписка",
                                        "Продажи.МодульМенеджера", "Продажи.Регионы.МодульМенеджера"})

    def test_form_structure_and_missing_handlers(self):
        forms = {f["form"]: f for f in self.meta["СтруктураФорм"]}
        self.assertEqual(set(forms), {"Товары.ФормаСписка"})
        # ПриОткрытии есть в модуле формы; ПриСозданииНаСервере - нет (раньше «отсутствовали» оба)
        self.assertEqual(forms["Товары.ФормаСписка"].get("missing_handlers"), ["ПриСозданииНаСервере"])


if __name__ == "__main__":
    unittest.main()
