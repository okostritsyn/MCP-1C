# -*- coding: utf-8 -*-
"""Стандартные реквизиты по виду объекта (A1, spec 1c-config-objects-spec §5.3).

    python -m unittest discover -s tests      (из INIT/parser)

Синтетические XML выгрузки 2.11: только свойства, от которых зависит набор.
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from parse_1c_conf import Config1CParser  # noqa: E402
except ImportError as e:  # pragma: no cover - зависимости парсера есть в контейнере parser-1c
    Config1CParser = None
    IMPORT_ERROR = e

HEAD = ('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses" xmlns:v8="http://v8.1c.ru/8.1/data/core" '
        'xmlns:xr="http://v8.1c.ru/8.3/xcf/readable" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.11">')


TABULAR = ('<TabularSection uuid="00000000-0000-0000-0000-000000000002"><Properties><Name>Товары</Name>'
           '</Properties><ChildObjects/></TabularSection>')


def xml(kind: str, props: str = "") -> str:
    return f'{HEAD}<{kind} uuid="00000000-0000-0000-0000-000000000001"><Properties><Name>Тест</Name>' \
           f'{props}</Properties><ChildObjects>{TABULAR}</ChildObjects></{kind}></MetaDataObject>'


@unittest.skipIf(Config1CParser is None, "нет зависимостей парсера")
class StandardAttributesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.parser = Config1CParser(cls.tmp.name, str(Path(cls.tmp.name) / "out"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def parse(self, kind: str, props: str = "") -> dict:
        path = Path(self.tmp.name) / f"{kind}.xml"
        path.write_text(xml(kind, props), encoding="utf-8")
        return self.parser.parse_xml_metadata(path)

    def std(self, kind: str, props: str = "") -> list:
        return self.parse(kind, props)["standard_attributes"]

    def test_tabular_section_line_number(self):
        for kind in ("Document", "DataProcessor", "ChartOfCharacteristicTypes"):
            sections = self.parse(kind)["tabular_sections"]
            self.assertEqual([ts["name"] for ts in sections], ["Товары"], kind)
            self.assertEqual(sections[0]["standard_attributes"], ["НомерСтроки"], kind)

    def test_document_posted_always(self):
        self.assertEqual(self.std("Document", "<Posting>Deny</Posting><NumberLength>12</NumberLength>"),
                         ["Проведен", "Ссылка", "ПометкаУдаления", "Дата", "Номер"])

    def test_document_without_number(self):
        self.assertNotIn("Номер", self.std("Document", "<NumberLength>0</NumberLength>"))

    def test_data_processor_and_report_none(self):
        self.assertEqual(self.std("DataProcessor"), [])
        self.assertEqual(self.std("Report"), [])

    def test_catalog(self):
        flat = self.std("Catalog", "<Hierarchical>false</Hierarchical><CodeLength>0</CodeLength>")
        self.assertEqual(flat, ["ИмяПредопределённыхДанных", "Предопределённый", "Ссылка", "ПометкаУдаления",
                                "Наименование"])
        items = self.std("Catalog", "<Hierarchical>true</Hierarchical>"
                                    "<HierarchyType>HierarchyOfItems</HierarchyType>")
        self.assertIn("Родитель", items)
        self.assertNotIn("ЭтоГруппа", items)

    def test_characteristic_types(self):
        flat = self.std("ChartOfCharacteristicTypes", "<Hierarchical>false</Hierarchical>")
        self.assertIn("ТипЗначения", flat)
        self.assertNotIn("Родитель", flat)
        self.assertNotIn("ЭтоГруппа", flat)
        self.assertNotIn("Проведен", flat)
        tree = self.std("ChartOfCharacteristicTypes", "<Hierarchical>true</Hierarchical>")
        self.assertIn("Родитель", tree)
        self.assertIn("ЭтоГруппа", tree)

    def test_chart_of_accounts_parent_always(self):
        attrs = self.std("ChartOfAccounts", "<OrderLength>5</OrderLength>")
        for name in ("Родитель", "Порядок", "Вид", "Забалансовый", "Код", "Наименование"):
            self.assertIn(name, attrs)
        self.assertNotIn("Порядок", self.std("ChartOfAccounts", "<OrderLength>0</OrderLength>"))

    def test_calculation_types(self):
        self.assertNotIn("ПериодДействияБазовый", self.std("ChartOfCalculationTypes"))
        self.assertIn("ПериодДействияБазовый",
                      self.std("ChartOfCalculationTypes", "<ActionPeriodUse>true</ActionPeriodUse>"))

    def test_exchange_plan(self):
        self.assertEqual(self.std("ExchangePlan"),
                         ["Ссылка", "ПометкаУдаления", "Наименование", "Код", "ЭтотУзел",
                          "НомерОтправленного", "НомерПринятого"])

    def test_business_process_and_task(self):
        self.assertEqual(self.std("BusinessProcess"),
                         ["Ссылка", "ПометкаУдаления", "Дата", "Номер", "Стартован", "Завершен", "ВедущаяЗадача"])
        self.assertEqual(self.std("Task", "<DescriptionLength>0</DescriptionLength>"),
                         ["Ссылка", "ПометкаУдаления", "Дата", "Номер", "Выполнена", "ТочкаМаршрута",
                          "БизнесПроцесс"])


if __name__ == "__main__":
    unittest.main()
