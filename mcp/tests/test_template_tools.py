# -*- coding: utf-8 -*-
"""Макети об'єкта з вивантаження (tools/template_tools.py): список макетів і їх тип (метадані Templates/*.xml),
табличний документ (parse_spreadsheet, format_spreadsheet, spreadsheet_names: області, параметри, шаблони,
розшифровка, рисунки, тексти) і схема компоновки даних (parse_dcs, format_dcs: набори даних, поля, параметри,
макети областей, варіанти налаштувань - відбір, вибрані поля, сортування, умовне оформлення, структура,
аргумент section, вкладені схеми).

Фікстури - мінімальні XML за зразком реального вивантаження, у тимчасовій теці.
Запуск з папки mcp: python -m unittest tests.test_template_tools (або discover -s tests); без Qdrant і сервера,
потрібні залежності сервера (tools/__init__ імпортує інші інструменти) - є в docker-образі."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Залежності сервера (qdrant_client, dotenv) є в образі mcp-server; локально без них - пропуск модуля
try:
    import dotenv, qdrant_client  # noqa: F401
except ImportError as e:
    raise unittest.SkipTest(f"немає залежності сервера {e.name} - запуск у контейнері (mcp/README.md)")

# test_sql_tools підставляє заглушку config - пакету tools потрібен справжній
if not hasattr(sys.modules.get("config"), "CONFIG_FILES_ROOT"):
    sys.modules.pop("config", None)

from tools import template_tools as tt  # noqa: E402

# ---------------------------------------------------------------- фікстури
NS = ('xmlns:v8="http://v8.1c.ru/8.1/data/core" xmlns:xs="http://www.w3.org/2001/XMLSchema" '
      'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"')


def meta_xml(name: str, kind: str, synonym: str = "") -> str:
    """Templates/<Макет>.xml - метадані макета (як у вивантаженні)."""
    syn = (f"<Synonym><v8:item><v8:lang>ru</v8:lang><v8:content>{synonym}</v8:content></v8:item></Synonym>"
           if synonym else "<Synonym/>")
    return ('﻿<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses" {NS} version="2.11">\n'
            f'\t<Template uuid="06002c94-e967-446d-b46e-3431aecbf638"><Properties><Name>{name}</Name>{syn}'
            f'<Comment/><TemplateType>{kind}</TemplateType></Properties></Template>\n</MetaDataObject>')


def tl(text: str) -> str:
    return f"<tl><v8:item><v8:lang>ru</v8:lang><v8:content>{text}</v8:content></v8:item></tl>"


# Табличний документ: рядок 1 - текст і параметр з розшифровкою (колонка задана <i>), рядки 2-3 (indexTo) -
# шаблон і параметр з форматом, рядок 5 - шаблон поза іменованими областями рядків, рисунок з параметром.
SPREADSHEET = f"""﻿<?xml version="1.0" encoding="UTF-8"?>
<document xmlns="http://v8.1c.ru/8.2/data/spreadsheet" {NS}>
	<columns><size>5</size></columns>
	<rowsItem><index>0</index><row>
		<c><c><f>1</f>{tl("Накладная")}</c></c>
		<c><i>3</i><c><f>2</f><parameter>НомерДокумента</parameter><detailParameter>Документ</detailParameter></c></c>
	</row></rowsItem>
	<rowsItem><index>1</index><indexTo>2</indexTo><row>
		<c><c><f>3</f>{tl("Итого [Сумма] руб.")}</c></c>
		<c><c><f>4</f><parameter>Сумма</parameter></c></c>
		<c><c><f>1</f></c></c>
	</row></rowsItem>
	<rowsItem><index>4</index><row>
		<c><i>1</i><c><f>3</f>{tl("Подпись [Ответственный]")}</c></c>
	</row></rowsItem>
	<height>5</height>
	<namedItem xsi:type="NamedItemCells"><name>Шапка</name><area><type>Rows</type><beginRow>0</beginRow>
		<endRow>0</endRow><beginColumn>-1</beginColumn><endColumn>-1</endColumn></area></namedItem>
	<namedItem xsi:type="NamedItemCells"><name>Строка</name><area><type>Rows</type><beginRow>1</beginRow>
		<endRow>2</endRow><beginColumn>-1</beginColumn><endColumn>-1</endColumn></area></namedItem>
	<namedItem xsi:type="NamedItemCells"><name>Колонка</name><area><type>Columns</type><beginRow>-1</beginRow>
		<endRow>-1</endRow><beginColumn>3</beginColumn><endColumn>3</endColumn></area></namedItem>
	<namedItem xsi:type="NamedItemDrawing"><name>Логотип</name><drawingID>0</drawingID></namedItem>
	<drawing><drawingType>Text</drawingType><id>0</id><beginRow>4</beginRow><beginColumn>3</beginColumn>
		<parameter>ТекстРисунка</parameter></drawing>
	<format><width>32</width></format>
	<format><fillType>Parameter</fillType><format><v8:item><v8:lang>ru</v8:lang><v8:content>ДФ=dd.MM.yyyy</v8:content></v8:item></format></format>
	<format><fillType>Template</fillType></format>
	<format><fillType>Parameter</fillType><format><v8:item><v8:lang>ru</v8:lang><v8:content>ЧДЦ=2</v8:content></v8:item></format></format>
</document>"""

# Прямокутна область у додатковому наборі колонок: бере лише клітинки рядків з тим самим columnsID
SPREADSHEET_COLUMNS = f"""<?xml version="1.0" encoding="UTF-8"?>
<document xmlns="http://v8.1c.ru/8.2/data/spreadsheet" {NS}>
	<rowsItem><index>0</index><row><c><c>{tl("Основной")}</c></c></row></rowsItem>
	<rowsItem><index>1</index><row><columnsID>abc</columnsID><c><c>{tl("Дополнительный")}</c></c></row></rowsItem>
	<height>2</height>
	<namedItem xsi:type="NamedItemCells"><name>Блок</name><area><type>Rectangle</type><beginRow>0</beginRow>
		<endRow>1</endRow><beginColumn>0</beginColumn><endColumn>0</endColumn><columnsID>abc</columnsID></area></namedItem>
</document>"""

DCS_NS = ('xmlns="http://v8.1c.ru/8.1/data-composition-system/schema" '
          'xmlns:dcscom="http://v8.1c.ru/8.1/data-composition-system/common" '
          'xmlns:dcscor="http://v8.1c.ru/8.1/data-composition-system/core" '
          'xmlns:dcsset="http://v8.1c.ru/8.1/data-composition-system/settings" '
          'xmlns:v8ui="http://v8.1c.ru/8.1/data/ui" ' + NS)
REF = '<v8:Type xmlns:d5p1="http://v8.1c.ru/8.1/data/enterprise/current-config">d5p1:{}</v8:Type>'


def title(text: str) -> str:
    return (f'<title xsi:type="v8:LocalStringType"><v8:item><v8:lang>ru</v8:lang><v8:content>{text}</v8:content>'
            f'</v8:item></title>')


DCS = f"""﻿<?xml version="1.0" encoding="UTF-8"?>
<DataCompositionSchema {DCS_NS}>
	<dataSource><name>ИсточникДанных1</name><dataSourceType>Local</dataSourceType></dataSource>
	<dataSet xsi:type="DataSetQuery">
		<name>Основной</name>
		<field xsi:type="DataSetFieldField">
			<dataPath>Товар</dataPath><field>Товар</field>{title("Товар")}
			<role><dcscom:dimension>true</dcscom:dimension><dcscom:periodNumber>1</dcscom:periodNumber>
				<dcscom:required>false</dcscom:required></role>
			<valueType>{REF.format("CatalogRef.Номенклатура")}</valueType>
		</field>
		<field xsi:type="DataSetFieldField">
			<dataPath>Сумма</dataPath><field>СуммаВсего</field>{title("Сумма, руб.")}
			<useRestriction><condition>false</condition><group>true</group><order>true</order></useRestriction>
			<attributeUseRestriction><field>true</field></attributeUseRestriction>
			<valueType><v8:Type>xs:decimal</v8:Type></valueType>
			<appearance><dcscor:item xsi:type="dcsset:SettingsParameterValue"><dcscor:parameter>Формат</dcscor:parameter>
				<dcscor:value xsi:type="v8:LocalStringType"><v8:item><v8:lang>ru</v8:lang><v8:content>ЧДЦ=2</v8:content>
				</v8:item></dcscor:value></dcscor:item></appearance>
			<presentationExpression>Формат(Сумма, "ЧДЦ=2")</presentationExpression>
		</field>
		<field xsi:type="DataSetFieldNestedDataSet"><dataPath>Товары</dataPath><field>Товары</field></field>
		<field xsi:type="DataSetFieldFolder"><dataPath>Папка</dataPath></field>
		<dataSource>ИсточникДанных1</dataSource>
		<query>ВЫБРАТЬ
	Т.Товар,
	Т.Сумма КАК СуммаВсего</query>
	</dataSet>
	<dataSet xsi:type="DataSetObject">
		<name>Внешний</name>
		<field xsi:type="DataSetFieldField"><dataPath>Адрес</dataPath><field>Адрес</field>
			<valueType><v8:Type>xs:string</v8:Type></valueType></field>
		<dataSource>ИсточникДанных1</dataSource>
		<objectName>ТаблицаДанных</objectName>
	</dataSet>
	<dataSet xsi:type="DataSetUnion">
		<name>Объединение</name>
		<item xsi:type="DataSetQuery"><name>Часть1</name>
			<field xsi:type="DataSetFieldField"><dataPath>Склад</dataPath><field>Склад</field></field>
			<query>ВЫБРАТЬ 1</query></item>
	</dataSet>
	<dataSetLink><sourceDataSet>Основной</sourceDataSet><destinationDataSet>Внешний</destinationDataSet>
		<sourceExpression>Товар</sourceExpression><destinationExpression>Адрес</destinationExpression>
		<parameter>Отбор</parameter></dataSetLink>
	<calculatedField><dataPath>Наценка</dataPath><expression>Сумма * 0.2</expression>{title("Наценка, %")}</calculatedField>
	<calculatedField><dataPath>Пусто</dataPath><expression>0</expression>{title("Пусто")}</calculatedField>
	<totalField><dataPath>Сумма</dataPath><expression>Сумма(Сумма)</expression><group>Товар</group></totalField>
	<parameter><name>Период</name>{title("Период отчёта")}<valueType><v8:Type>v8:StandardPeriod</v8:Type></valueType>
		<value xsi:type="v8:StandardPeriod"><v8:variant xsi:type="v8:StandardPeriodVariant">ThisMonth</v8:variant></value>
		<use>Always</use></parameter>
	<parameter><name>Склад</name>{title("Склад")}<valueType>{REF.format("CatalogRef.Склады")}</valueType>
		<value xsi:nil="true"/><useRestriction>true</useRestriction></parameter>
	<parameter><name>ДатаОтчета</name><valueType><v8:Type>xs:dateTime</v8:Type></valueType>
		<expression>&amp;Период.ДатаОкончания</expression><useRestriction>false</useRestriction></parameter>
	<template>
		<name>Макет1</name>
		<template xmlns:dcsat="http://v8.1c.ru/8.1/data-composition-system/area-template" xsi:type="dcsat:AreaTemplate"/>
		<parameter xmlns:dcsat="http://v8.1c.ru/8.1/data-composition-system/area-template" xsi:type="dcsat:ExpressionAreaTemplateParameter">
			<dcsat:name>П1</dcsat:name><dcsat:expression>Товар.Код</dcsat:expression></parameter>
		<parameter xmlns:dcsat="http://v8.1c.ru/8.1/data-composition-system/area-template" xsi:type="dcsat:DetailsAreaTemplateParameter">
			<dcsat:name>Расшифровка</dcsat:name>
			<dcsat:fieldExpression><dcsat:field>Товар</dcsat:field><dcsat:expression>Товар</dcsat:expression></dcsat:fieldExpression>
			<dcsat:mainAction>OpenValue</dcsat:mainAction></parameter>
	</template>
	<groupTemplate><groupField>Товар</groupField><templateType>Header</templateType><template>Макет1</template></groupTemplate>
	<groupHeaderTemplate><groupName>ПоТовару</groupName><templateType>OverallHeader</templateType><template>Макет1</template></groupHeaderTemplate>
	<totalFieldsTemplate><groupName1>ПоТовару</groupName1><templateType1>Header</templateType1>
		<groupField2>Склад</groupField2><templateType2>Footer</templateType2><template>Макет1</template></totalFieldsTemplate>
	<fieldTemplate><field>Товар</field><template>Макет1</template></fieldTemplate>
	<settingsVariant>
		<dcsset:name>Основной</dcsset:name>
		<dcsset:presentation xsi:type="v8:LocalStringType"><v8:item><v8:lang>en</v8:lang><v8:content>Main</v8:content></v8:item>
			<v8:item><v8:lang>ru</v8:lang><v8:content>Основной вариант</v8:content></v8:item></dcsset:presentation>
		<dcsset:settings>
			<dcsset:selection>
				<dcsset:item xsi:type="dcsset:SelectedItemField"><dcsset:field>Товар</dcsset:field></dcsset:item>
				<dcsset:item xsi:type="dcsset:SelectedItemFolder">
					<dcsset:lwsTitle><v8:item><v8:lang>ru</v8:lang><v8:content>Суммы</v8:content></v8:item></dcsset:lwsTitle>
					<dcsset:item xsi:type="dcsset:SelectedItemField"><dcsset:field>Сумма</dcsset:field></dcsset:item>
					<dcsset:item xsi:type="dcsset:SelectedItemField"><dcsset:field>Наценка</dcsset:field></dcsset:item>
				</dcsset:item>
				<dcsset:item xsi:type="dcsset:SelectedItemAuto"/>
			</dcsset:selection>
			<dcsset:filter>
				<dcsset:item xsi:type="dcsset:FilterItemComparison">
					<dcsset:use>false</dcsset:use>
					<dcsset:left xsi:type="dcscor:Field">Адрес</dcsset:left>
					<dcsset:comparisonType>Equal</dcsset:comparisonType>
					<dcsset:right xsi:type="xs:string"/>
				</dcsset:item>
				<dcsset:item xsi:type="dcsset:FilterItemGroup">
					<dcsset:groupType>OrGroup</dcsset:groupType>
					<dcsset:item xsi:type="dcsset:FilterItemComparison">
						<dcsset:left xsi:type="dcscor:Field">Количество</dcsset:left>
						<dcsset:comparisonType>Greater</dcsset:comparisonType>
						<dcsset:right xsi:type="xs:decimal">0</dcsset:right>
					</dcsset:item>
					<dcsset:item xsi:type="dcsset:FilterItemGroup">
						<dcsset:groupType>NotGroup</dcsset:groupType>
						<dcsset:item xsi:type="dcsset:FilterItemComparison">
							<dcsset:left xsi:type="dcscor:Field">Склад</dcsset:left>
							<dcsset:comparisonType>InList</dcsset:comparisonType>
							<dcsset:right xsi:type="v8:ValueListType"><v8:valueType/>
								<v8:item><v8:value xsi:type="xs:string">А</v8:value></v8:item>
								<v8:item><v8:value xsi:type="xs:string">Б</v8:value></v8:item></dcsset:right>
						</dcsset:item>
					</dcsset:item>
				</dcsset:item>
				<dcsset:item xsi:type="dcsset:FilterItemComparison">
					<dcsset:left xsi:type="dcscor:Field">Товар</dcsset:left>
					<dcsset:comparisonType>Filled</dcsset:comparisonType>
					<dcsset:viewMode>QuickAccess</dcsset:viewMode>
				</dcsset:item>
			</dcsset:filter>
			<dcsset:order>
				<dcsset:item xsi:type="dcsset:OrderItemField"><dcsset:field>Сумма</dcsset:field>
					<dcsset:orderType>Desc</dcsset:orderType></dcsset:item>
				<dcsset:item xsi:type="dcsset:OrderItemField"><dcsset:field>Товар</dcsset:field>
					<dcsset:orderType>Asc</dcsset:orderType></dcsset:item>
				<dcsset:item xsi:type="dcsset:OrderItemAuto"/>
			</dcsset:order>
			<dcsset:conditionalAppearance>
				<dcsset:item>
					<dcsset:selection><dcsset:item><dcsset:field>Сумма</dcsset:field></dcsset:item></dcsset:selection>
					<dcsset:filter><dcsset:item xsi:type="dcsset:FilterItemComparison">
						<dcsset:left xsi:type="dcscor:Field">Сумма</dcsset:left>
						<dcsset:comparisonType>Less</dcsset:comparisonType>
						<dcsset:right xsi:type="xs:decimal">0</dcsset:right></dcsset:item></dcsset:filter>
					<dcsset:appearance>
						<dcscor:item xsi:type="dcsset:SettingsParameterValue"><dcscor:parameter>ЦветТекста</dcscor:parameter>
							<dcscor:value xsi:type="v8ui:Color">web:Red</dcscor:value></dcscor:item>
						<dcscor:item xsi:type="dcsset:SettingsParameterValue"><dcscor:use>false</dcscor:use>
							<dcscor:parameter>Шрифт</dcscor:parameter></dcscor:item>
					</dcsset:appearance>
				</dcsset:item>
				<dcsset:item>
					<dcsset:selection/>
					<dcsset:filter/>
					<dcsset:appearance><dcscor:item xsi:type="dcsset:SettingsParameterValue">
						<dcscor:parameter>Видимость</dcscor:parameter><dcscor:value xsi:type="xs:boolean">false</dcscor:value>
					</dcscor:item></dcsset:appearance>
				</dcsset:item>
				<dcsset:item>
					<dcsset:use>false</dcsset:use>
					<dcsset:appearance><dcscor:item xsi:type="dcsset:SettingsParameterValue">
						<dcscor:parameter>Отключено</dcscor:parameter></dcscor:item></dcsset:appearance>
				</dcsset:item>
			</dcsset:conditionalAppearance>
			<dcsset:dataParameters>
				<dcscor:item xsi:type="dcsset:SettingsParameterValue">
					<dcscor:parameter>Период</dcscor:parameter>
					<dcscor:value xsi:type="v8:StandardPeriod"><v8:variant xsi:type="v8:StandardPeriodVariant">ThisMonth</v8:variant></dcscor:value>
					<dcsset:viewMode>QuickAccess</dcsset:viewMode>
				</dcscor:item>
				<dcscor:item xsi:type="dcsset:SettingsParameterValue">
					<dcscor:use>false</dcscor:use>
					<dcscor:parameter>Склад</dcscor:parameter>
					<dcscor:value xsi:nil="true"/>
				</dcscor:item>
			</dcsset:dataParameters>
			<dcsset:outputParameters>
				<dcscor:item xsi:type="dcsset:SettingsParameterValue"><dcscor:parameter>Заголовок</dcscor:parameter>
					<dcscor:value xsi:type="v8:LocalStringType"><v8:item><v8:lang>ru</v8:lang><v8:content>Продажи</v8:content>
					</v8:item></dcscor:value></dcscor:item>
			</dcsset:outputParameters>
			<dcsset:item xsi:type="dcsset:StructureItemGroup">
				<dcsset:name>ПоТовару</dcsset:name>
				<dcsset:groupItems><dcsset:item xsi:type="dcsset:GroupItemField"><dcsset:field>Товар</dcsset:field>
					<dcsset:groupType>Items</dcsset:groupType></dcsset:item></dcsset:groupItems>
				<dcsset:filter><dcsset:item xsi:type="dcsset:FilterItemComparison">
					<dcsset:left xsi:type="dcscor:Field">Сумма</dcsset:left><dcsset:comparisonType>Greater</dcsset:comparisonType>
					<dcsset:right xsi:type="xs:decimal">100</dcsset:right></dcsset:item></dcsset:filter>
				<dcsset:conditionalAppearance><dcsset:item>
					<dcsset:selection><dcsset:item><dcsset:field>Товар</dcsset:field></dcsset:item></dcsset:selection>
					<dcsset:appearance><dcscor:item xsi:type="dcsset:SettingsParameterValue">
						<dcscor:parameter>ЦветФона</dcscor:parameter><dcscor:value xsi:type="v8ui:Color">web:Yellow</dcscor:value>
					</dcscor:item></dcsset:appearance></dcsset:item></dcsset:conditionalAppearance>
				<dcsset:item xsi:type="dcsset:StructureItemGroup">
					<dcsset:order><dcsset:item xsi:type="dcsset:OrderItemAuto"/></dcsset:order>
				</dcsset:item>
			</dcsset:item>
			<dcsset:item xsi:type="dcsset:StructureItemTable">
				<dcsset:row><dcsset:name>Строки</dcsset:name>
					<dcsset:groupItems><dcsset:item xsi:type="dcsset:GroupItemField"><dcsset:field>Склад</dcsset:field></dcsset:item></dcsset:groupItems>
				</dcsset:row>
				<dcsset:column/>
			</dcsset:item>
			<dcsset:item xsi:type="dcsset:StructureItemNestedObject">
				<dcsset:objectID>Вложенный</dcsset:objectID>
			</dcsset:item>
		</dcsset:settings>
	</settingsVariant>
	<nestedSchema>
		<name>Вложенный</name>{title("Вложенный отчёт")}
		<schema>
			<dataSet xsi:type="DataSetQuery"><name>НаборВложенный</name>
				<field xsi:type="DataSetFieldField"><dataPath>Код</dataPath><field>Код</field></field>
				<query>ВЫБРАТЬ 1 КАК Код</query></dataSet>
			<parameter><name>ВложенныйПараметр</name><valueType><v8:Type>xs:boolean</v8:Type></valueType></parameter>
		</schema>
	</nestedSchema>
</DataCompositionSchema>"""


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tt_test_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, rel: str, text: str) -> Path:
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p


# ---------------------------------------------------------------- список макетів
class ListTemplatesTest(TempDirTest):
    def test_lists_sorted_with_type_and_synonym(self):
        tdir = self.tmp / "Templates"
        self.write("Templates/Печать.xml", meta_xml("Печать", "SpreadsheetDocument", "Печатная форма"))
        self.write("Templates/Схема.xml", meta_xml("Схема", "DataCompositionSchema"))
        self.write("Templates/Печать/Ext/Template.xml", SPREADSHEET)  # тіло макета - не в списку
        self.assertEqual(tt.list_templates(tdir), [
            {"name": "Печать", "type": "SpreadsheetDocument", "synonym": "Печатная форма"},
            {"name": "Схема", "type": "DataCompositionSchema", "synonym": ""},
        ])

    def test_missing_dir_is_empty(self):
        self.assertEqual(tt.list_templates(self.tmp / "Нет"), [])

    def test_meta_without_type(self):
        self.write("Templates/Битый.xml", "<MetaDataObject/>")
        self.assertEqual(tt.list_templates(self.tmp / "Templates"), [{"name": "Битый", "type": "", "synonym": ""}])

    def test_template_type(self):
        meta = self.write("Templates/Схема.xml", meta_xml("Схема", "DataCompositionSchema", "СКД"))
        self.assertEqual(tt.template_type(meta), "DataCompositionSchema")
        self.assertEqual(tt.template_type(self.tmp / "нет.xml"), "")
        self.assertEqual(tt.TEMPLATE_TYPES[tt.template_type(meta)], "схема компоновки данных")


# ---------------------------------------------------------------- табличний документ
class SpreadsheetTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.data = tt.parse_spreadsheet(self.write("Template.xml", SPREADSHEET))

    def area(self, name):
        return next(a for a in self.data["areas"] if a["name"] == name)

    def test_summary(self):
        # 2 клітинки рядка 1 + (2 непорожні клітинки x 2 рядки indexTo) + шаблон рядка 5 + рисунок; порожня - ні
        self.assertEqual(self.data["height"], 5)
        self.assertEqual(self.data["cells"], 8)
        self.assertEqual([(a["name"], a["type"]) for a in self.data["areas"]],
                         [("Шапка", "Rows"), ("Строка", "Rows"), ("Колонка", "Columns"), ("Логотип", "Drawing")])

    def test_cells_1_based_with_format_and_detail(self):
        shapka = self.area("Шапка")
        self.assertEqual(shapka["rows"], (0, 0))
        cells = {(c["row"], c["col"]): c for c in shapka["cells"]}
        self.assertEqual(set(cells), {(1, 1), (1, 4)})  # <i>3</i> -> колонка 4
        self.assertEqual(cells[(1, 1)]["text"], "Накладная")
        self.assertEqual(cells[(1, 1)]["fill"], "")
        p = cells[(1, 4)]
        self.assertEqual((p["parameter"], p["detail"], p["fill"], p["format"]),
                         ("НомерДокумента", "Документ", "Parameter", "ДФ=dd.MM.yyyy"))

    def test_rows_range_index_to(self):
        cells = self.area("Строка")["cells"]
        self.assertEqual(sorted((c["row"], c["col"]) for c in cells), [(2, 1), (2, 2), (3, 1), (3, 2)])
        self.assertTrue(all(c["fill"] == "Template" for c in cells if c["col"] == 1))

    def test_columns_area_and_drawing(self):
        cells = self.area("Колонка")["cells"]
        self.assertEqual([(c["row"], c["col"], c["parameter"]) for c in cells],
                         [(1, 4, "НомерДокумента"), (5, 4, "ТекстРисунка")])
        self.assertTrue(cells[1]["drawing"])
        self.assertEqual(self.area("Логотип")["cells"], [])

    def test_outside_rows_areas(self):
        self.assertEqual([(c["row"], c["col"]) for c in self.data["outside"]], [(5, 2), (5, 4)])

    def test_format(self):
        out = tt.format_spreadsheet(self.data)
        self.assertEqual(out, [
            "Строк: 5, областей: 4", "",
            "- **Шапка** (строка 1)",
            "   Параметры: НомерДокумента [расшифровка: Документ] {ДФ=dd.MM.yyyy} (R1C4)",
            "   Тексты: Накладная",
            "- **Строка** (строки 2-3)",
            "   Параметры: шаблон «Итого [Сумма] руб.» (R2C1); шаблон «Итого [Сумма] руб.» (R3C1); "
            "Сумма {ЧДЦ=2} (R2C2); Сумма {ЧДЦ=2} (R3C2)",
            "- **Колонка** (колонки 4-4)",
            "   Параметры: НомерДокумента [расшифровка: Документ] {ДФ=dd.MM.yyyy} (R1C4); ТекстРисунка (R5C4, рисунок)",
            "- **Логотип** (рисунок)",
            "- (вне именованных областей строк)",
            "   Параметры: шаблон «Подпись [Ответственный]» (R5C2); ТекстРисунка (R5C4, рисунок)",
        ])

    def test_names(self):
        areas, params, details = tt.spreadsheet_names(self.data)
        self.assertEqual(areas, ["Шапка", "Строка", "Колонка", "Логотип"])
        # параметр шаблону «[Сумма]» і параметр клітинки «Сумма» - один раз
        self.assertEqual(params[:3], ["НомерДокумента", "Сумма", "ТекстРисунка"])
        self.assertEqual(details, ["Документ"])

    def test_names_include_template_params_outside_areas(self):
        # параметри шаблону поза областями рядків ([Ответственный] у «Подпись [Ответственный]») - як і в
        # format_spreadsheet; без них find_object_references/шаблон не бачить звернень до параметра в коді
        _, params, _ = tt.spreadsheet_names(self.data)
        self.assertIn("Ответственный", params)
        self.assertEqual(len(params), len(set(params)))  # без повторів

    def test_columns_id_rectangle(self):
        data = tt.parse_spreadsheet(self.write("Cols.xml", SPREADSHEET_COLUMNS))
        block = data["areas"][0]
        self.assertEqual([c["text"] for c in block["cells"]], ["Дополнительный"])
        self.assertEqual(tt.format_spreadsheet(data)[2:4], ["- **Блок** (R1C1:R2C1)", "   Тексты: Дополнительный"])

    def test_texts_dedup_and_limit(self):
        cell = lambda text: {"row": 1, "col": 1, "parameter": "", "detail": "", "text": text, "fill": "",
                             "format": "", "columns": ""}
        data = {"height": 1, "cells": 5, "outside": [],
                "areas": [{"name": "А", "type": "Rows", "rows": (0, 0), "cols": (-1, -1), "columns": "",
                           "cells": [cell("т1"), cell("т1"), cell("т2\nстрока"), cell("т3"), cell("т4")]}]}
        self.assertEqual(tt.format_spreadsheet(data, max_texts=2)[-1], "   Тексты: т1 | т2 строка … ещё 2")


# ---------------------------------------------------------------- СКД
class DcsParseTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.data = tt.parse_dcs(self.write("Template.xml", DCS))

    def test_datasets(self):
        ds = self.data["datasets"]
        self.assertEqual([(d["name"], d["kind"]) for d in ds],
                         [("Основной", "DataSetQuery"), ("Внешний", "DataSetObject"), ("Объединение", "DataSetUnion")])
        main = ds[0]
        self.assertEqual(main["query_lines"], 3)
        # папка (DataSetFieldFolder) не поле
        self.assertEqual([f["path"] for f in main["fields"]], ["Товар", "Сумма", "Товары"])
        tovar, summa, nested = main["fields"]
        self.assertEqual(tovar["types"], ["СправочникСсылка.Номенклатура"])
        self.assertEqual(tovar["roles"], ["dimension", "periodNumber=1"])
        self.assertEqual((summa["field"], summa["title"], summa["types"]), ("СуммаВсего", "Сумма, руб.", ["Число"]))
        self.assertEqual(summa["restricted"], ["group", "order"])
        self.assertEqual(summa["attr_restricted"], ["field"])
        self.assertEqual(summa["format"], "ЧДЦ=2")
        self.assertEqual(nested["roles"], ["вложенный набор"])
        self.assertEqual(ds[1]["object"], "ТаблицаДанных")
        self.assertEqual(ds[1]["query_lines"], 0)
        self.assertEqual([(i["name"], i["query_lines"]) for i in ds[2]["items"]], [("Часть1", 1)])

    def test_links_calculated_totals(self):
        self.assertEqual(self.data["links"], [{"sourceDataSet": "Основной", "destinationDataSet": "Внешний",
                                               "sourceExpression": "Товар", "destinationExpression": "Адрес",
                                               "parameter": "Отбор"}])
        self.assertEqual(self.data["calculated"][0],
                         {"path": "Наценка", "expression": "Сумма * 0.2", "title": "Наценка, %"})
        self.assertEqual(self.data["totals"], [{"path": "Сумма", "expression": "Сумма(Сумма)", "group": "Товар"}])

    def test_parameters(self):
        p = {x["name"]: x for x in self.data["parameters"]}
        self.assertEqual(list(p), ["Период", "Склад", "ДатаОтчета"])
        self.assertEqual((p["Период"]["title"], p["Период"]["types"], p["Период"]["value"], p["Период"]["use"]),
                         ("Период отчёта", ["СтандартныйПериод"], "ThisMonth", "Always"))
        self.assertEqual(p["Склад"]["types"], ["СправочникСсылка.Склады"])
        self.assertTrue(p["Склад"]["hidden"])
        self.assertEqual(p["Склад"]["value"], "пусто")  # xsi:nil
        self.assertEqual((p["ДатаОтчета"]["expression"], p["ДатаОтчета"]["hidden"], p["ДатаОтчета"]["value"]),
                         ("&Период.ДатаОкончания", False, ""))

    def test_templates(self):
        self.assertEqual(self.data["area_templates"], [{
            "name": "Макет1", "field": "Товар",
            "parameters": ["П1 = Товар.Код", "Расшифровка: расшифровка по Товар, действие OpenValue"]}])
        self.assertEqual([(g["groupField"], g["groupName"], g["templateType"], g["header"])
                          for g in self.data["group_templates"]],
                         [("Товар", "", "Header", False), ("", "ПоТовару", "OverallHeader", True)])
        self.assertEqual(self.data["cross_templates"], [{"group1": "ПоТовару", "type1": "Header", "group2": "Склад",
                                                         "type2": "Footer", "template": "Макет1"}])

    def test_variant_settings(self):
        v = self.data["variants"][0]
        self.assertEqual((v["name"], v["presentation"], v["title"]), ("Основной", "Основной вариант", "Продажи"))
        self.assertEqual(v["selection"], ["Товар", "Суммы: (Сумма, Наценка)", "Авто"])
        self.assertEqual(v["filters"], ["Адрес Equal (выключен)",
                                        "ИЛИ(Количество Greater 0; НЕ(Склад InList [А, Б]))",
                                        "Товар Filled [QuickAccess]"])
        self.assertEqual(v["order"], ["Сумма ↓", "Товар", "Авто"])
        # вимкнене оформлення і вимкнений параметр оформлення пропущено
        self.assertEqual(v["appearance"], ["Сумма: Сумма Less 0 → ЦветТекста=web:Red",
                                           "все поля: всегда → Видимость=false"])
        self.assertEqual(v["data_parameters"], ["Период = ThisMonth [QuickAccess]", "Склад = пусто (выключен)"])

    def test_structure(self):
        s = self.data["variants"][0]["structure"]
        self.assertEqual([(n["kind"], n["name"]) for n in s], [("StructureItemGroup", "ПоТовару"),
                                                               ("StructureItemTable", ""),
                                                               ("StructureItemNestedObject", "Вложенный")])
        group = s[0]
        self.assertEqual(group["fields"], ["Товар"])
        self.assertEqual(group["filters"], ["Сумма Greater 100"])
        self.assertEqual(group["appearance"], ["Товар: всегда → ЦветФона=web:Yellow"])
        self.assertEqual([(c["kind"], c["fields"]) for c in group["children"]], [("StructureItemGroup", [])])
        self.assertEqual([(c["kind"], c["name"], c["fields"]) for c in s[1]["children"]],
                         [("row", "Строки", ["Склад"]), ("column", "", [])])

    def test_nested_schema(self):
        n = self.data["nested"]
        self.assertEqual([(x["name"], x["title"]) for x in n], [("Вложенный", "Вложенный отчёт")])
        self.assertEqual(n[0]["schema"]["datasets"][0]["name"], "НаборВложенный")
        self.assertEqual(n[0]["schema"]["parameters"][0]["types"], ["Булево"])


class DcsFormatTest(TempDirTest):
    def setUp(self):
        super().setUp()
        self.data = tt.parse_dcs(self.write("Template.xml", DCS))
        self.out = tt.format_dcs(self.data, "ОсновнаяСхема")

    def section(self, heading):
        """Рядки розділу від заголовка до порожнього рядка."""
        i = self.out.index(heading)
        j = self.out.index("", i)
        return self.out[i + 1:j]

    def test_sections_order(self):
        headings = [l for l in self.out if l.startswith("#")]
        self.assertEqual(headings, ["## Наборы данных", "## Вычисляемые поля", "## Ресурсы (итоговые поля)",
                                    "## Параметры", "## Макеты областей и расшифровка", "## Варианты настроек",
                                    "# Вложенная схема «Вложенный» (Вложенный отчёт)", "### Наборы данных",
                                    "### Параметры"])

    def test_datasets_section(self):
        self.assertEqual(self.section("## Наборы данных"), [
            "- **Основной** (запрос, запрос 3 строк - текст: модуль СКД_ОсновнаяСхема)",
            "   Товар - СправочникСсылка.Номенклатура; роль: dimension, periodNumber=1",
            "   Сумма - «Сумма, руб.»; поле запроса СуммаВсего; Число; формат ЧДЦ=2; запрещено: group, order; "
            "реквизиты запрещено: field; представление: Формат(Сумма, \"ЧДЦ=2\")",
            "   Товары - роль: вложенный набор",
            "- **Внешний** (объект, объект «ТаблицаДанных» (заполняется в коде))",
            "   Адрес - Строка",
            "- **Объединение** (объединение)",
            "  - **Часть1** (запрос, запрос 1 строк - текст: модуль СКД_ОсновнаяСхема)",
            "     Склад",
            "   связь: Основной.Товар → Внешний.Адрес (параметр Отбор)",
        ])

    def test_fields_and_parameters_sections(self):
        self.assertEqual(self.section("## Вычисляемые поля"), ["- Наценка «Наценка, %» = Сумма * 0.2", "- Пусто = 0"])
        self.assertEqual(self.section("## Ресурсы (итоговые поля)"), ["- Сумма = Сумма(Сумма) (группировка Товар)"])
        self.assertEqual(self.section("## Параметры"), [
            "- Период - «Период отчёта»; СтандартныйПериод; по умолчанию ThisMonth; использование Always",
            "- Склад - СправочникСсылка.Склады; по умолчанию пусто; скрыт от пользователя",
            "- ДатаОтчета - Дата; выражение &Период.ДатаОкончания",
        ])

    def test_templates_section(self):
        self.assertEqual(self.section("## Макеты областей и расшифровка"), [
            "- Макет1 (макет поля Товар): П1 = Товар.Код; Расшифровка: расшифровка по Товар, действие OpenValue",
            "   Header группировки Товар → Макет1",
            "   OverallHeader заголовок группировки ПоТовару → Макет1",
            "   пересечение ПоТовару (Header) × Склад (Footer) → Макет1",
        ])

    def test_variants_section(self):
        self.assertEqual(self.section("## Варианты настроек"), [
            "- **Основной** «Основной вариант», заголовок «Продажи»",
            "   Поля: Товар, Суммы: (Сумма, Наценка), Авто",
            "   Отбор: Адрес Equal (выключен); ИЛИ(Количество Greater 0; НЕ(Склад InList [А, Б])); "
            "Товар Filled [QuickAccess]",
            "   Сортировка: Сумма ↓, Товар, Авто",
            "   Условное оформление (2): Сумма: Сумма Less 0 → ЦветТекста=web:Red | все поля: всегда → Видимость=false",
            "   Параметры данных: Период = ThisMonth [QuickAccess], Склад = пусто (выключен)",
            "   Структура:",
            "     - группировка «ПоТовару»: Товар; отбор: Сумма Greater 100; "
            "условное оформление: Товар: всегда → ЦветФона=web:Yellow",
            "       - группировка: детальные записи",
            "     - таблица",
            "       - строки «Строки»: Склад",
            "       - колонки: детальные записи",
            "     - вложенный отчёт «Вложенный»",
        ])

    def test_section_argument(self):
        out = tt.format_dcs(self.data, "ОсновнаяСхема", section="parameters")
        headings = [l for l in out if l.startswith("#")]
        # вкладена схема виводиться з тим самим фільтром розділів
        self.assertEqual(headings, ["## Параметры", "# Вложенная схема «Вложенный» (Вложенный отчёт)", "### Параметры"])
        self.assertIn("- ВложенныйПараметр - Булево", out)
        self.assertNotIn("## Наборы данных", out)

        fields = tt.format_dcs(self.data, "ОсновнаяСхема", section="fields")
        self.assertEqual([l for l in fields if l.startswith("## ")], ["## Вычисляемые поля", "## Ресурсы (итоговые поля)"])
        variants = tt.format_dcs(self.data, "ОсновнаяСхема", section="variants")
        self.assertEqual([l for l in variants if l.startswith("## ")], ["## Варианты настроек"])
        self.assertIn("   Сортировка: Сумма ↓, Товар, Авто", variants)

    def test_appearance_truncated_after_10(self):
        v = self.data["variants"][0]
        v["appearance"] = [f"п{i}: всегда → Цвет" for i in range(12)]
        line = next(l for l in tt.format_dcs(self.data, "С", "variants") if l.startswith("   Условное оформление"))
        self.assertTrue(line.startswith("   Условное оформление (12): п0: всегда → Цвет | "))
        self.assertTrue(line.endswith("п9: всегда → Цвет … ещё 2"))

    def test_empty_schema(self):
        self.write("Empty.xml", f'<DataCompositionSchema {DCS_NS}/>')
        data = tt.parse_dcs(self.tmp / "Empty.xml")
        self.assertEqual(tt.format_dcs(data, "Пусто"), ["## Наборы данных", ""])


if __name__ == "__main__":
    unittest.main()
