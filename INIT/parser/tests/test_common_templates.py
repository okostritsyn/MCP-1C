# -*- coding: utf-8 -*-
"""Макеты в индексе (Д3): общие макеты (CommonTemplates/<X>/Ext/Template.*) и макеты объекта.

    python -m unittest discover -s tests      (из INIT/parser)

Синтетическая мини-конфигурация: общий макет СКД, общий текстовый, табличный (не индексируется),
отчёт с макетом СКД (как было до Д3).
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
    from parse_1c_conf import Config1CParser  # noqa: E402
except ImportError:  # pragma: no cover - зависимости парсера есть в контейнере parser-1c
    Config1CParser = None

MD_HEAD = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses" xmlns:v8="http://v8.1c.ru/8.1/data/core" '
           'xmlns:xr="http://v8.1c.ru/8.3/xcf/readable" '
           'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.11">')


def descriptor(tag: str, name: str, template_type: str = "") -> str:
    kind = f"<TemplateType>{template_type}</TemplateType>" if template_type else ""
    return (f'{MD_HEAD}<{tag} uuid="00000000-0000-0000-0000-000000000001"><Properties><Name>{name}</Name>'
            f'{kind}</Properties></{tag}></MetaDataObject>')


def dcs(query: str) -> str:
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<DataCompositionSchema xmlns="http://v8.1c.ru/8.1/data-composition-system/schema" '
            'xmlns:v8="http://v8.1c.ru/8.1/data/core" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dataSet xsi:type="DataSetQuery"><name>НаборДанных1</name>'
            f'<query>{query}</query></dataSet>'
            '<parameter><name>Проект</name><valueType><v8:Type>xs:string</v8:Type></valueType></parameter>'
            '</DataCompositionSchema>')


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@unittest.skipIf(Config1CParser is None, "нет зависимостей парсера")
class CommonTemplatesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cfg, out = Path(cls.tmp.name) / "cfg", Path(cls.tmp.name) / "out"
        ct = cfg / "CommonTemplates"
        write(ct / "ОбщаяСхема.xml", descriptor("CommonTemplate", "ОбщаяСхема", "DataCompositionSchema"))
        write(ct / "ОбщаяСхема" / "Ext" / "Template.xml", dcs("ВЫБРАТЬ 1 КАК Поле ИЗ Справочник.Проекты"))
        write(ct / "ОбщийТекст.xml", descriptor("CommonTemplate", "ОбщийТекст", "TextDocument"))
        write(ct / "ОбщийТекст" / "Ext" / "Template.txt", "Сообщить(\"Текст\");")
        write(ct / "ПечатнаяФорма.xml", descriptor("CommonTemplate", "ПечатнаяФорма", "SpreadsheetDocument"))
        write(ct / "ПечатнаяФорма" / "Ext" / "Template.xml", "<document/>")
        rep = cfg / "Reports"
        write(rep / "Отчет1.xml", descriptor("Report", "Отчет1"))
        write(rep / "Отчет1" / "Templates" / "ОсновнаяСхема.xml",
              descriptor("Template", "ОсновнаяСхема", "DataCompositionSchema"))
        write(rep / "Отчет1" / "Templates" / "ОсновнаяСхема" / "Ext" / "Template.xml",
              dcs("ВЫБРАТЬ 2 КАК Поле"))
        with contextlib.redirect_stdout(io.StringIO()):
            Config1CParser(str(cfg), str(out)).parse()
        root = next(p.parent for p in out.rglob("modules_metadata.json"))
        cls.root = root
        cls.modules = {(m["object_type"], m["object_name"], Path(m["file_path"]).stem): m
                       for m in json.loads((root / "modules_metadata.json").read_text(encoding="utf-8"))}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def code(self, key) -> str:
        return (self.root / self.modules[key]["file_path"]).read_text(encoding="utf-8-sig")

    def test_common_dcs_module(self):
        key = ("ОбщийМакет", "ОбщаяСхема", "СКД_ОбщаяСхема")
        self.assertIn(key, self.modules)
        self.assertIn("Справочник.Проекты", self.code(key))

    def test_common_text_module(self):
        key = ("ОбщийМакет", "ОбщийТекст", "Макет_ОбщийТекст")
        self.assertIn(key, self.modules)
        self.assertIn("Сообщить", self.code(key))

    def test_spreadsheet_not_indexed(self):
        self.assertFalse([k for k in self.modules if k[1] == "ПечатнаяФорма"])

    def test_object_template_unchanged(self):
        self.assertIn(("Отчет", "Отчет1", "СКД_ОсновнаяСхема"), self.modules)

    def test_common_dcs_metadata(self):
        meta = json.loads((self.root / "metadata" / "ОбщийМакет" / "ОбщаяСхема.json").read_text(encoding="utf-8"))
        self.assertEqual([s["Макет"] for s in meta["СКД"]], ["ОбщаяСхема"])


if __name__ == "__main__":
    unittest.main()
