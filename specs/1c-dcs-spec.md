# Спецификация XML-формата схемы компоновки данных 1С (DCS)

Спецификация формата `DataCompositionSchema` — макетов типа «Схема компоновки данных» в конфигурации 1С:Предприятие 8.3.
Составлена на основе анализа 930 схем конфигурации «Бухгалтерия предприятия 3.0.180» (платформа 8.3.24).

---

## 0. Файловая структура

### Два файла на каждую схему

```
<Объект>/Templates/
  ИмяМакета.xml                  ← метаданные (UUID, имя, TemplateType)
  ИмяМакета/
    Ext/
      Template.xml               ← тело схемы (DataCompositionSchema)
```

Типичные имена макетов: `ОсновнаяСхемаКомпоновкиДанных`, `СхемаКомпоновкиДанных`, произвольные.

### Метаданные макета — шаблон

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses"
    xmlns:v8="http://v8.1c.ru/8.1/data/core"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    version="2.17">
  <Template uuid="XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX">
    <Properties>
      <Name>ОсновнаяСхемаКомпоновкиДанных</Name>
      <Synonym>
        <v8:item>
          <v8:lang>ru</v8:lang>
          <v8:content>Основная схема компоновки данных</v8:content>
        </v8:item>
      </Synonym>
      <Comment/>
      <TemplateType>DataCompositionSchema</TemplateType>
    </Properties>
  </Template>
</MetaDataObject>
```

Значение `TemplateType` для DCS всегда: **`DataCompositionSchema`**.

### Где встречаются DCS-макеты

| Тип объекта метаданных | Частота | Примечание |
|---|---|---|
| Reports (Отчёты) | ~420 | Основное место — каждый отчёт СКД |
| DataProcessors (Обработки) | ~11 | Обработки с отчётными функциями |
| Enums (Перечисления) | ~20 | Дополнительные ссылки |
| Catalogs (Справочники) | ~5 | Запросы к справочным данным |
| DocumentJournals | ~4 | Журналы документов |
| CommonTemplates | ~3 | Общие макеты |
| InformationRegisters | ~2 | Регистры сведений |
| Documents (Документы) | ~1 | Редко |

---

## 1. Пространства имён

Корневой элемент — `<DataCompositionSchema>`.

```xml
<DataCompositionSchema
    xmlns="http://v8.1c.ru/8.1/data-composition-system/schema"
    xmlns:dcscom="http://v8.1c.ru/8.1/data-composition-system/common"
    xmlns:dcscor="http://v8.1c.ru/8.1/data-composition-system/core"
    xmlns:dcsset="http://v8.1c.ru/8.1/data-composition-system/settings"
    xmlns:v8="http://v8.1c.ru/8.1/data/core"
    xmlns:v8ui="http://v8.1c.ru/8.1/data/ui"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
```

| Префикс | URI | Назначение |
|---|---|---|
| *(default)* | `.../data-composition-system/schema` | Элементы схемы (dataSource, dataSet, field, parameter, ...) |
| `dcscom` | `.../data-composition-system/common` | Общие типы СКД (dimension, account, role, ...) |
| `dcscor` | `.../data-composition-system/core` | Ядро СКД (Field, SettingsParameterValue, ChoiceParameterLinks, ...) |
| `dcsset` | `.../data-composition-system/settings` | Настройки варианта (selection, filter, order, group, ...) |
| `v8` | `.../data/core` | Типы данных ядра (LocalStringType, Type, StandardPeriod, ...) |
| `v8ui` | `.../data/ui` | UI-типы (HorizontalAlign, ...) |
| `xs` | `.../XMLSchema` | Стандартные XSD-типы (string, dateTime, boolean, decimal, ...) |
| `xsi` | `.../XMLSchema-instance` | Атрибуты экземпляра (xsi:type, xsi:nil) |

Дополнительные пространства имён (появляются в `settingsVariant`):

| Префикс | URI | Где |
|---|---|---|
| `style` | `http://v8.1c.ru/8.1/data/ui/style` | В settings — стили оформления |
| `sys` | `http://v8.1c.ru/8.1/data/ui/fonts/system` | В settings — системные шрифты |
| `web` | `http://v8.1c.ru/8.1/data/ui/colors/web` | В settings — веб-цвета |
| `win` | `http://v8.1c.ru/8.1/data/ui/colors/windows` | В settings — цвета Windows |

---

## 2. Общая структура DataCompositionSchema

Элементы верхнего уровня (порядок фиксирован):

```
DataCompositionSchema
├── dataSource*              — источники данных (раздел 3)
├── dataSet*                 — наборы данных (раздел 4)
├── dataSetLink*             — связи между наборами (раздел 5)
├── calculatedField*         — вычисляемые поля (раздел 6)
├── totalField*              — итоговые поля (раздел 7)
├── parameter*               — параметры схемы (раздел 8)
├── template*                — макеты областей (раздел 9)
├── fieldTemplate*           — привязки макетов к полям (раздел 10.1)
├── groupTemplate*           — привязки макетов группировок (раздел 10)
├── groupHeaderTemplate*     — привязки макетов заголовков группировок (раздел 10)
├── totalFieldsTemplate*     — макеты пересечения двух группировок (раздел 10.2)
├── nestedSchema*            — вложенные схемы (раздел 10.3)
├── settingsVariant*         — варианты настроек (раздел 11)
```

`*` — 0..N элементов.

> Порядок `fieldTemplate`, `groupHeaderTemplate`, `totalFieldsTemplate`, `nestedSchema` проверен на выгрузках 2.11 (508 схем; противоречий порядку нет). `nestedSchema` в одной схеме с макетами (`template`, `*Template`) не встретилась — подтверждено только «после `parameter`, перед `settingsVariant`».

Минимальная DCS содержит: 1 dataSource + 1 dataSet + 1 settingsVariant.

---

## 3. Источники данных (dataSource)

```xml
<dataSource>
  <name>ИсточникДанных1</name>
  <dataSourceType>Local</dataSourceType>
</dataSource>
```

| Элемент | Обязат. | Описание |
|---|---|---|
| `name` | да | Уникальное имя, на которое ссылаются наборы данных |
| `dataSourceType` | да | Тип: `Local` (текущая информационная база) или `External` (внешний) |

В подавляющем большинстве случаев — один источник `Local`. Имя произвольное: `ИсточникДанных1`, `ИнформационнаяБаза` и т.п.

---

## 4. Наборы данных (dataSet)

Тип набора определяется атрибутом `xsi:type`. Три типа:

### 4.1. DataSetQuery — запрос

Самый распространённый тип. Содержит SQL-подобный запрос на языке 1С.

```xml
<dataSet xsi:type="DataSetQuery">
  <name>НаборДанных1</name>
  <field xsi:type="DataSetFieldField">...</field>   <!-- 0..N полей -->
  <dataSource>ИсточникДанных1</dataSource>
  <query>ВЫБРАТЬ ... ИЗ ...</query>
  <autoFillFields>false</autoFillFields>             <!-- опционально -->
</dataSet>
```

| Элемент | Обязат. | Описание |
|---|---|---|
| `name` | да | Уникальное имя набора |
| `field` | нет | Описания полей (раздел 4.4) |
| `dataSource` | да | Ссылка на имя dataSource |
| `query` | да | Текст запроса на языке 1С (XML-экранирование: `&amp;` для `&`, `&gt;` для `>`) |
| `autoFillFields` | нет | `false` — отключить автозаполнение полей из запроса (по умолчанию `true`) |

#### Особенности запросов в DCS

- Параметры: `&ИмяПараметра` (в XML: `&amp;ИмяПараметра`)
- Авторазметка полей в фигурных скобках: `{ВЫБРАТЬ ...}`, `{ГДЕ ...}`, `{ЛЕВОЕ СОЕДИНЕНИЕ ...}` — позволяют СКД автоматически модифицировать запрос
- Пакетные запросы: несколько запросов через `; ////////////////`
- Временные таблицы: `ПОМЕСТИТЬ ИмяВТ`, `ИНДЕКСИРОВАТЬ ПО`

### 4.2. DataSetObject — объект

Данные берутся из программно заполненной таблицы значений.

```xml
<dataSet xsi:type="DataSetObject">
  <name>НаборДанных1</name>
  <field xsi:type="DataSetFieldField">...</field>
  <dataSource>ИсточникДанных1</dataSource>
  <objectName>ТаблицаПроверки</objectName>
</dataSet>
```

| Элемент | Обязат. | Описание |
|---|---|---|
| `objectName` | да | Имя объекта (таблицы значений), передаваемого программно |

### 4.3. DataSetUnion — объединение

Объединяет поля из нескольких наборов. Сам не содержит запросов — объединяет подчинённые наборы.

```xml
<dataSet xsi:type="DataSetUnion">
  <name>РасчетНалога</name>
  <field xsi:type="DataSetFieldField">...</field>   <!-- агрегированные поля -->
  <item xsi:type="DataSetQuery">                     <!-- вложенные наборы -->
    <name>ДанныеПоСтоимости</name>
    ...
  </item>
  <item xsi:type="DataSetQuery">
    <name>ДанныеПоКадастру</name>
    ...
  </item>
</dataSet>
```

| Элемент | Обязат. | Описание |
|---|---|---|
| `field` | нет | Поля объединения (описывают результирующие колонки) |
| `item` | да | Вложенные наборы (DataSetQuery или другие) |

### 4.4. Поля набора данных (field)

Каждое поле — элемент `<field xsi:type="DataSetFieldField">`:

```xml
<field xsi:type="DataSetFieldField">
  <dataPath>ОстаточнаяСтоимость</dataPath>
  <field>ОстаточнаяСтоимость</field>
  <title xsi:type="v8:LocalStringType">
    <v8:item>
      <v8:lang>ru</v8:lang>
      <v8:content>Остаточная стоимость</v8:content>
    </v8:item>
  </title>
  <useRestriction>
    <condition>true</condition>
  </useRestriction>
  <role>
    <dcscom:dimension>true</dcscom:dimension>
  </role>
  <presentationExpression>...</presentationExpression>
  <valueType>
    <v8:Type>xs:string</v8:Type>
    <v8:StringQualifiers>
      <v8:Length>11</v8:Length>
      <v8:AllowedLength>Variable</v8:AllowedLength>
    </v8:StringQualifiers>
  </valueType>
  <appearance>
    <dcscor:item xsi:type="dcsset:SettingsParameterValue">
      <dcscor:parameter>Формат</dcscor:parameter>
      <dcscor:value xsi:type="xs:string">ЧДЦ=2</dcscor:value>
    </dcscor:item>
  </appearance>
  <inputParameters>...</inputParameters>
</field>
```

#### Элементы поля

| Элемент | Обязат. | Описание |
|---|---|---|
| `dataPath` | да | Путь к данным (имя поля в результате СКД). Через точку — реквизиты: `Номенклатура.Артикул` |
| `field` | да | Имя поля в запросе (может отличаться от dataPath) |
| `title` | нет | Локализованный заголовок (`v8:LocalStringType`) |
| `useRestriction` | нет | Ограничения использования поля (раздел 4.5) |
| `attributeUseRestriction` | нет | Ограничения использования реквизитов поля (раздел 4.5) |
| `role` | нет | Роль поля в СКД (раздел 4.6) |
| `presentationExpression` | нет | Выражение для формирования представления (на языке 1С) |
| `inHierarchyDataSet` | нет | Имя набора данных проверки иерархии (BUH `Reports/ОборотныеСредства`: `ПроверкаИерархии`) |
| `inHierarchyDataSetParameter` | нет | Параметр этого набора (`ПроверкаИерархииРаздел`) |
| `orderExpression` | нет | Выражение упорядочивания (0..N): `dcscom:expression`, `dcscom:orderType` (`Asc`/`Desc`), `dcscom:autoOrder` (`true`/`false`) |
| `valueType` | нет | Тип значения поля (раздел 4.7) |
| `availableValue` | нет | Допустимое значение с представлением (0..N, как у параметра, раздел 8) |
| `appearance` | нет | Оформление — список параметров `dcscor:item` (раздел 4.8) |
| `inputParameters` | нет | Параметры ввода / связи параметров выбора (раздел 4.9) |

Порядок элементов — как в таблице: `dataPath`, `field`, `title`, `useRestriction`, `attributeUseRestriction`, `role`, `presentationExpression`, `inHierarchyDataSet`, `inHierarchyDataSetParameter`, `orderExpression`, `valueType`, `availableValue`, `appearance`, `inputParameters`. Проверено на выгрузках 2.11 (14 369 полей `DataSetFieldField`, противоречий нет; взаимный порядок `availableValue`/`appearance` не встречен). `presentationExpression` всегда стоит перед `valueType` и `inputParameters`.

```xml
<orderExpression>
  <dcscom:expression>Версия</dcscom:expression>
  <dcscom:orderType>Asc</dcscom:orderType>
  <dcscom:autoOrder>false</dcscom:autoOrder>
</orderExpression>
```

`orderExpression` на выгрузках 2.11: 50 (в полях набора 48, в `calculatedField` 2), состав всегда `expression`, `orderType`, `autoOrder`.

#### Папка полей и вложенный набор (DataSetFieldFolder, DataSetFieldNestedDataSet)

Кроме `DataSetFieldField`, в `field` набора встречаются ещё два типа:

```xml
<field xsi:type="DataSetFieldFolder">        <!-- папка полей: группирует поля по префиксу dataPath -->
  <dataPath>Комиссия</dataPath>
  <title xsi:type="v8:LocalStringType">…</title>
  <useRestriction>…</useRestriction>          <!-- опционально -->
</field>
<field xsi:type="DataSetFieldNestedDataSet"> <!-- вложенный набор (табличная часть) -->
  <dataPath>Товары</dataPath>
  <field>Товары</field>
</field>
```

Проверено на выгрузках 2.11: `DataSetFieldFolder` 193 (состав `dataPath`, `title` [, `useRestriction`]; в `DataSetQuery`, `DataSetUnion` и вложенных `item`), `DataSetFieldNestedDataSet` 5 (только And `ExchangePlans/ОбменУправлениеНебольшойФирмойСайт/Templates/СхемаВыгрузкиЗаказов`, состав `dataPath`, `field`). Поля вложенного набора адресуются через точку (`Товары.Артикул`).

### 4.5. Ограничения использования поля (useRestriction / attributeUseRestriction)

```xml
<useRestriction>
  <field>true</field>         <!-- запрет использования как поле в выборке -->
  <condition>true</condition>  <!-- запрет в условиях отбора -->
  <group>true</group>          <!-- запрет в группировках -->
  <order>true</order>          <!-- запрет в сортировке -->
</useRestriction>
```

Каждый подэлемент — `true`/`false` (по умолчанию `false` = разрешено). Можно указывать подмножество.

`attributeUseRestriction` — аналогичная структура, применяется к реквизитам (дочерним полям) поля.

### 4.6. Роли полей (role)

```xml
<role>
  <dcscom:dimension>true</dcscom:dimension>          <!-- поле — измерение -->
  <dcscom:account>true</dcscom:account>               <!-- поле — счёт -->
  <dcscom:accountTypeExpression>Счет.Вид</dcscom:accountTypeExpression>  <!-- выражение типа счёта -->
</role>
```

| Подэлемент | Описание |
|---|---|
| `dcscom:dimension` | Поле является измерением (`true`/`false`) |
| `dcscom:account` | Поле является счётом |
| `dcscom:accountTypeExpression` | Выражение для определения типа счёта |
| `dcscom:balance` | Поле является остатком |
| `dcscom:balanceGroup` | Группа остатка |
| `dcscom:periodNumber` | Номер периода (обычно `1`) |
| `dcscom:periodType` | Тип периода (`Main`, `Additional`) |

### 4.7. Тип значения (valueType)

```xml
<valueType>
  <v8:Type>xs:string</v8:Type>
  <v8:StringQualifiers>
    <v8:Length>11</v8:Length>
    <v8:AllowedLength>Variable</v8:AllowedLength>
  </v8:StringQualifiers>
</valueType>
```

Типы: `xs:string`, `xs:dateTime`, `xs:decimal`, `xs:boolean`, ссылочные типы конфигурации.

Ссылочные типы объявляются с inline namespace на элементе `<v8:Type>`:

```xml
<v8:Type xmlns:d5p1="http://v8.1c.ru/8.1/data/enterprise/current-config">d5p1:CatalogRef.Номенклатура</v8:Type>
```

Префикс (`d5p1`, `d4p1` и т.д.) — автогенерируемый, суть в URI `http://v8.1c.ru/8.1/data/enterprise/current-config`. Поддерживаются: `CatalogRef`, `DocumentRef`, `EnumRef`, `ChartOfAccountsRef`, `ChartOfCharacteristicTypesRef` и др.

Квалификаторы:
- `v8:StringQualifiers` → `v8:Length`, `v8:AllowedLength` (Fixed/Variable)
- `v8:DateQualifiers` → `v8:DateFractions` (Date/Time/DateTime)
- `v8:NumberQualifiers` → `v8:Digits`, `v8:FractionDigits`, `v8:AllowedSign` (Any/Nonnegative)

### 4.8. Оформление полей (appearance)

Список параметров оформления:

```xml
<appearance>
  <dcscor:item xsi:type="dcsset:SettingsParameterValue">
    <dcscor:parameter>Формат</dcscor:parameter>
    <dcscor:value xsi:type="xs:string">ЧДЦ=2</dcscor:value>
  </dcscor:item>
  <dcscor:item xsi:type="dcsset:SettingsParameterValue">
    <dcscor:parameter>ГоризонтальноеПоложение</dcscor:parameter>
    <dcscor:value xsi:type="v8ui:HorizontalAlign">Center</dcscor:value>
  </dcscor:item>
</appearance>
```

Типичные параметры оформления:

| Параметр | Тип значения | Пример |
|---|---|---|
| `Формат` | `xs:string` | `ЧДЦ=2`, `ЧГ=0`, `ЧН=0`, `ДФ=dd.MM.yyyy`, `Л=ru; ДФ=ММММ` |
| `ГоризонтальноеПоложение` | `v8ui:HorizontalAlign` | `Left`, `Center`, `Right`, `Auto` |

Все параметры оформления на выгрузках 2.11 (блоки `appearance` полей, условного оформления и ячеек `dcsat`, всего 47 578 `dcscor:item`):

| Параметр | Тип значения | Кол-во | Значения / примечание |
|---|---|---|---|
| `МинимальнаяШирина` | `xs:decimal` | 12 303 | Ширина в символах |
| `МаксимальнаяШирина` | `xs:decimal` | 12 285 | — |
| `ОбъединятьПоГоризонтали` | `xs:boolean` | 5 530 | — |
| `СтильГраницы` | `v8ui:Line` | 3 251 | `<v8ui:Line width="1" gap="false"><v8ui:style xsi:type="v8ui:SpreadsheetDocumentCellLineType">Solid</v8ui:style></v8ui:Line>`; бывают уточнения `СтильГраницы.Слева/Справа/Сверху/Снизу` (вложенные `dcscor:item`) |
| `ВертикальноеПоложение` | `v8ui:VerticalAlign` | 2 454 | `Top`, `Center`, `Bottom` |
| `Шрифт` | `v8ui:Font` | 2 275 | Атрибуты `ref`/`faceName`, `height`, `bold`, `italic`, `underline`, `strikeout`, `kind` |
| `Размещение` | `dcscor:DataCompositionTextPlacementType` | 1 909 | Встречено только `Wrap` |
| `ГоризонтальноеПоложение` | `v8ui:HorizontalAlign` | 1 813 | `Right`, `Center`, `Left`, `Auto` (1) |
| `Формат` | `xs:string` / `v8:LocalStringType` | 1 641 / 275 | Строка формата 1С |
| `Расшифровка` | `dcscor:Parameter` | 1 148 | Имя параметра `DetailsAreaTemplateParameter` (раздел 9) |
| `МинимальнаяВысота` | `xs:decimal` | 815 | — |
| `ЦветФона`, `ЦветГраницы`, `ЦветТекста` | `v8ui:Color` | 700 / 265 / 201 | См. формы записи цвета ниже |
| `ОбъединятьПоВертикали` | `xs:boolean` | 258 | — |
| `ВыделятьОтрицательные` | `xs:boolean` | 154 | — |
| `Отступ` | `xs:decimal` | 101 | — |
| `Текст` | `v8:LocalStringType` / `dcscor:Field` / `xs:string` | 86 / 10 / 6 | — |
| `АвтоОтступ` | `xs:decimal` | 58 | — |
| `МаксимальнаяВысота` | `xs:decimal` | 18 | — |
| `ОриентацияТекста` | `xs:decimal` | 14 | Угол |
| `ЦветВДиаграмме` | `v8ui:Color` | 8 | — |

Формы записи `v8ui:Color` (проверено на выгрузках 2.11): `#RRGGBB` (большинство), `style:ИмяЦветаСтиля`, `web:ИмяЦвета`, автопрефикс с локальным объявлением пространства стиля (`<dcscor:value xmlns:d8p1="http://v8.1c.ru/8.1/data/ui/style" xsi:type="v8ui:Color">d8p1:FieldBackColor</dcscor:value>` — префикс `d8p1`, `d10p1` и т.п. произвольный, значим URI) и литерал `auto` (7, в основном в макетах оформления с `<dcscor:use>false</dcscor:use>`).

### 4.9. Параметры ввода (inputParameters)

Связи параметров выбора для интерактивных полей:

```xml
<inputParameters>
  <dcscor:item>
    <dcscor:parameter>СвязиПараметровВыбора</dcscor:parameter>
    <dcscor:value xsi:type="dcscor:ChoiceParameterLinks">
      <dcscor:item>
        <dcscor:choiceParameter>Отбор.Владелец</dcscor:choiceParameter>
        <dcscor:value>Организация</dcscor:value>
        <dcscor:mode xmlns:d8p1="http://v8.1c.ru/8.1/data/enterprise"
                     xsi:type="d8p1:LinkedValueChangeMode">Clear</dcscor:mode>
      </dcscor:item>
    </dcscor:value>
  </dcscor:item>
</inputParameters>
```

Используется для каскадных зависимостей в пользовательских настройках (например, подразделение зависит от организации).

---

## 5. Связи между наборами данных (dataSetLink)

Позволяют передавать параметры из одного набора в другой:

```xml
<dataSetLink>
  <sourceDataSet>Периоды</sourceDataSet>
  <destinationDataSet>ДанныеТ13</destinationDataSet>
  <sourceExpression>НачалоМесяца</sourceExpression>
  <destinationExpression>Месяц</destinationExpression>
  <parameter>НачалоМесяца</parameter>
  <parameterListAllowed>false</parameterListAllowed>
</dataSetLink>
```

| Элемент | Обязат. | Описание |
|---|---|---|
| `sourceDataSet` | да | Имя набора-источника |
| `destinationDataSet` | да | Имя целевого набора |
| `sourceExpression` | да | Выражение из источника (поле или формула) |
| `destinationExpression` | да | Выражение для сопоставления в целевом наборе |
| `parameter` | нет | Имя параметра для передачи значения |
| `linkConditionExpression` | нет | Условие связи (выражение на языке 1С), например `НЕ Город = Значение(Справочник.СтруктурныеЕдиницы.ПустаяСсылка)` |
| `required` | нет | `true` — обязательная связь (внутреннее соединение); на выгрузках всегда `false` |
| `parameterListAllowed` | нет | Допустим ли список значений (`true`/`false`) |

Порядок: `sourceDataSet`, `destinationDataSet`, `sourceExpression`, `destinationExpression`, затем `parameter` / `linkConditionExpression` / `required`, последним `parameterListAllowed`. Проверено на выгрузках 2.11 (383 связи, из них 8 внутри `nestedSchema/schema`): только четыре обязательных элемента — 328; `+ required` — 39 (`false`); `+ parameter, parameterListAllowed` — 15; `+ linkConditionExpression` — 1 (And `DataProcessors/Анд_ПанельБыстрогоЗапуска_ResourceManager`). Взаимный порядок `parameter`, `linkConditionExpression`, `required` не встречен (в одной связи вместе не бывают).

---

## 6. Вычисляемые поля (calculatedField)

Поля, вычисляемые выражением на языке 1С (не из запроса):

```xml
<calculatedField>
  <dataPath>УИД</dataPath>
  <expression>БухгалтерскиеОтчеты.ПолучитьУИДСсылкиСтрокой(Номенклатура)</expression>
  <title xsi:type="v8:LocalStringType">
    <v8:item>
      <v8:lang>ru</v8:lang>
      <v8:content>Уникальный идентификатор</v8:content>
    </v8:item>
  </title>
  <useRestriction>
    <condition>true</condition>
    <group>true</group>
    <order>true</order>
  </useRestriction>
</calculatedField>
```

| Элемент | Обязат. | Описание |
|---|---|---|
| `dataPath` | да | Путь к полю в результате |
| `expression` | да | Выражение на языке 1С (может вызывать методы общих модулей) |
| `title` | нет | Локализованный заголовок |
| `useRestriction` | нет | Ограничения использования (аналогично полям) |
| `presentationExpression` | нет | Выражение представления |
| `orderExpression` | нет | Выражение упорядочивания (раздел 4.4) |
| `appearance` | нет | Оформление |
| `availableValue` | нет | Допустимые значения (0..N) |
| `valueType` | нет | Тип значения |

Порядок — как в таблице: `dataPath`, `expression`, `title`, `useRestriction`, `presentationExpression`, `orderExpression`, `appearance`, `availableValue`, `valueType`. В отличие от поля набора, `valueType` стоит **последним** (после `appearance` и `availableValue`). Проверено на выгрузках 2.11 (650 вычисляемых полей, 17 вариантов состава, противоречий нет).

---

## 7. Итоговые поля (totalField)

Агрегатные функции для подведения итогов:

```xml
<totalField>
  <dataPath>Количество</dataPath>
  <expression>Сумма(Количество)</expression>
</totalField>
<totalField>
  <dataPath>Цена</dataPath>
  <expression>Максимум(Цена)</expression>
</totalField>
```

| Элемент | Обязат. | Описание |
|---|---|---|
| `dataPath` | да | Путь к полю |
| `expression` | да | Агрегатная функция: `Сумма(...)`, `Количество(...)`, `Максимум(...)`, `Минимум(...)`, `Среднее(...)` |
| `group` | нет | Имя группировки, для которой считать итоги. Без `group` — для всех группировок |

### Разные формулы для разных группировок

Одно поле может иметь несколько записей `totalField` с разными формулами для разных группировок:

```xml
<!-- Для группировки "ОбъектМетаданных" — агрегация самого поля -->
<totalField>
  <dataPath>ПравоИнтерактивное</dataPath>
  <expression>Максимум(ПравоИнтерактивное)</expression>
  <group>ОбъектМетаданных</group>
</totalField>
<!-- Для группировки "Отчет" — агрегация другого поля -->
<totalField>
  <dataPath>ПравоИнтерактивное</dataPath>
  <expression>Максимум(ПравоОтчета)</expression>
  <group>Отчет</group>
</totalField>
```

Это позволяет вычислять ресурс по-разному в зависимости от контекста группировки.

---

## 8. Параметры схемы (parameter)

Параметры, доступные для задания пользователем или программно:

```xml
<parameter>
  <name>Период</name>
  <title xsi:type="v8:LocalStringType">
    <v8:item>
      <v8:lang>ru</v8:lang>
      <v8:content>Период</v8:content>
    </v8:item>
  </title>
  <valueType>
    <v8:Type>v8:StandardPeriod</v8:Type>
  </valueType>
  <value xsi:type="v8:StandardPeriod">
    <v8:variant xsi:type="v8:StandardPeriodVariant">LastMonth</v8:variant>
  </value>
  <useRestriction>false</useRestriction>
  <expression>&amp;Период.ДатаНачала</expression>
  <availableAsField>false</availableAsField>
  <use>Always</use>
</parameter>
```

| Элемент | Обязат. | Описание |
|---|---|---|
| `name` | да | Имя параметра (используется в запросах как `&ИмяПараметра`) |
| `title` | нет | Локализованный заголовок |
| `valueType` | нет | Тип значения (раздел 4.7) |
| `value` | нет | Значение по умолчанию |
| `useRestriction` | нет | `true` — параметр скрыт от пользователя, `false` — доступен |
| `expression` | нет | Выражение для автоматического вычисления (например, `&Период.ДатаНачала`) |
| `availableValue` | нет | Допустимое значение параметра с представлением (может повторяться) |
| `valueListAllowed` | нет | `true` — разрешает передавать список значений в параметр |
| `availableAsField` | нет | `false` — параметр недоступен как поле в отчёте |
| `inputParameters` | нет | Параметры ввода (например, `ФорматРедактирования`) |
| `denyIncompleteValues` | нет | `true` — запретить произвольные значения, только из `availableValue` |
| `use` | нет | Режим: `Always` (всегда), `Auto` (автоматически) |

### Типы значений параметров

| Тип | XML-тип | Пример value |
|---|---|---|
| Дата | `xs:dateTime` | `0001-01-01T00:00:00` |
| Строка | `xs:string` | `Т13` |
| Стандартный период | `v8:StandardPeriod` | `<v8:variant>LastMonth</v8:variant>` |
| Ссылка | `d5p1:CatalogRef.ИмяСправочника` (с `xmlns:d5p1="http://v8.1c.ru/8.1/data/enterprise/current-config"`) | `xsi:nil="true"` |
| null | — | `xsi:nil="true"` |
| Предопределённое значение / значение перечисления | `dcscor:DesignTimeValue` | `ПланСчетов.Хозрасчетный.ПустаяСсылка`, `Перечисление.X.Y` (текстом, раздел 12) |
| Стандартная дата начала | `v8:StandardBeginningDate` | `<v8:variant xsi:type="v8:StandardBeginningDateVariant">BeginningOfThisDay</v8:variant>` (раздел 12) |

Стандартные варианты периодов (`v8:StandardPeriodVariant`): `Custom`, `Today`, `ThisWeek`, `ThisMonth`, `ThisQuarter`, `ThisYear`, `LastMonth`, `LastQuarter`, `LastYear` и др.

#### Значение-список (несколько значений по умолчанию)

Значением параметра может быть список — несколько элементов `<value>` подряд внутри
`<parameter>`, при `<valueListAllowed>true</valueListAllowed>`:

```xml
<parameter>
  <name>ВидыСубконто</name>
  <valueType>
    <v8:Type xmlns:d5p1="http://v8.1c.ru/8.1/data/enterprise/current-config">d5p1:ChartOfCharacteristicTypesRef.ВидыСубконтоХозрасчетные</v8:Type>
  </valueType>
  <value xsi:type="dcscor:DesignTimeValue">ПланВидовХарактеристик.ВидыСубконтоХозрасчетные.Контрагенты</value>
  <value xsi:type="dcscor:DesignTimeValue">ПланВидовХарактеристик.ВидыСубконтоХозрасчетные.Договоры</value>
  <useRestriction>true</useRestriction>
  <valueListAllowed>true</valueListAllowed>
</parameter>
```

Порядок элементов (`xs:sequence` XSD): `name, title, valueType, value*, useRestriction, expression, availableValue*, valueListAllowed, availableAsField, functionalOptionsParameter, inputParameters, denyIncompleteValues, use`. Порядок обязателен: платформа переписывает его при выгрузке, а XDTO-чтение отчёта отвергает файл с нарушенным порядком.

---

## 9. Макеты областей (template)

Пользовательские шаблоны вывода (макеты ячеек):

```xml
<template>
  <name>Макет1</name>
  <template xmlns:dcsat="http://v8.1c.ru/8.1/data-composition-system/area-template"
            xsi:type="dcsat:AreaTemplate">
    <dcsat:item xsi:type="dcsat:TableRow">
      <dcsat:tableCell>
        <dcsat:item xsi:type="dcsat:Field">
          <dcsat:value xsi:type="dcscor:Parameter">ТипЦены</dcsat:value>
        </dcsat:item>
      </dcsat:tableCell>
    </dcsat:item>
  </template>
  <parameter xmlns:dcsat="http://v8.1c.ru/8.1/data-composition-system/area-template"
             xsi:type="dcsat:ExpressionAreaTemplateParameter">
    <dcsat:name>ТипЦены</dcsat:name>
    <dcsat:expression>Представление(ТипЦен)</dcsat:expression>
  </parameter>
</template>
```

Пространство имён `dcsat`: `http://v8.1c.ru/8.1/data-composition-system/area-template`.

| Элемент | Описание |
|---|---|
| `name` | Имя макета (ссылаются groupTemplate) |
| `template` (вложенный) | Описание строк/ячеек (`dcsat:AreaTemplate`) |
| `parameter` (Expression) | Параметры макета (`dcsat:ExpressionAreaTemplateParameter`) — выражения для подстановки |
| `parameter` (Details) | Параметры расшифровки (`dcsat:DetailsAreaTemplateParameter`) — для drilldown |

Состав `dcsat:AreaTemplate`: `dcsat:item xsi:type="dcsat:TableRow"` (строки) → `dcsat:tableCell` (ячейки) → `dcsat:item xsi:type="dcsat:Field"` (`dcsat:value`) и/или `dcsat:appearance`. Оформление (`dcsat:appearance`, список `dcscor:item` с параметрами раздела 4.8) бывает в двух местах:

- на ячейке — последним элементом `dcsat:tableCell` (после `dcsat:item`, если он есть); ячейка может быть и пустой `<dcsat:tableCell/>`;
- на поле — после `dcsat:value` внутри `dcsat:item xsi:type="dcsat:Field"`.

```xml
<dcsat:tableCell>
  <dcsat:item xsi:type="dcsat:Field">
    <dcsat:value xsi:type="dcscor:Parameter">Сумма</dcsat:value>
    <dcsat:appearance>
      <dcscor:item>
        <dcscor:parameter>ГоризонтальноеПоложение</dcscor:parameter>
        <dcscor:value xsi:type="v8ui:HorizontalAlign">Left</dcscor:value>
      </dcscor:item>
    </dcsat:appearance>
  </dcsat:item>
  <dcsat:appearance>
    <dcscor:item>
      <dcscor:parameter>МинимальнаяШирина</dcscor:parameter>
      <dcscor:value xsi:type="xs:decimal">12</dcscor:value>
    </dcscor:item>
  </dcsat:appearance>
</dcsat:tableCell>
```

Проверено на выгрузках 2.11: 1 089 `AreaTemplate`, 1 879 строк, 15 154 ячейки (`appearance` 9 736, `item + appearance` 3 473, пустые 1 747, только `item` 198); `dcsat:Field` 3 800, из них с `appearance` 1 090. Элементы `dcscor:item` внутри `dcsat:appearance` — без `xsi:type`.

#### DetailsAreaTemplateParameter

Параметр расшифровки — активирует drilldown при клике на ячейку:

```xml
<parameter xmlns:dcsat="http://v8.1c.ru/8.1/data-composition-system/area-template"
           xsi:type="dcsat:DetailsAreaTemplateParameter">
  <dcsat:name>Расшифровка_ПоступлениеСырья</dcsat:name>
  <dcsat:fieldExpression>
    <dcsat:field>ИмяРесурса</dcsat:field>
    <dcsat:expression>"ПоступлениеСырья"</dcsat:expression>
  </dcsat:fieldExpression>
  <dcsat:mainAction>DrillDown</dcsat:mainAction>
</parameter>
```

Привязка к ячейке — через appearance `Расшифровка`:

```xml
<dcscor:item>
  <dcscor:parameter>Расшифровка</dcscor:parameter>
  <dcscor:value xsi:type="dcscor:Parameter">Расшифровка_ПоступлениеСырья</dcscor:value>
</dcscor:item>
```

---

## 10. Привязки макетов группировок (groupTemplate, groupHeaderTemplate)

Связывают группировку с пользовательским макетом. Два XML-элемента:

- `<groupTemplate>` — шаблон строки данных (`Header`/`Footer`) и общих итогов (`OverallHeader`/`OverallFooter`)
- `<groupHeaderTemplate>` — шаблон заголовка группировки (шапка таблицы)

```xml
<groupHeaderTemplate>
  <groupName>ДанныеОтчета</groupName>
  <templateType>Header</templateType>
  <template>Макет1</template>
</groupHeaderTemplate>
<groupTemplate>
  <groupField>Счет</groupField>
  <templateType>Header</templateType>
  <template>Макет2</template>
</groupTemplate>
```

| Элемент | Описание |
|---|---|
| `groupField` | Привязка к полю группировки |
| `groupName` | Привязка к именованной группировке в структуре варианта |
| `templateType` | `Header` (строки данных / заголовок), `Footer` (подвал группировки), `OverallHeader` (общие итоги в начале), `OverallFooter` (общие итоги в конце). Значения `Overall` нет. В `totalFieldsTemplate` (раздел 10.2) встречается ещё `HierarchicalHeader` (заголовок иерархической группировки) |
| `template` | Ссылка на имя template из раздела 9 |

> Проверено на выгрузках 2.11 (УНФ, УПП, УТ, BAS Бухгалтерия, ПоддержкаПользователей): `Header` 258, `Footer` 24, `OverallHeader` 9, `OverallFooter` 8. `groupField` и `groupName` могут стоять в одном `groupTemplate` одновременно (не альтернативы; 17 из 258 `groupTemplate`, напр. And `Reports/Продажи`) — тогда порядок `groupField`, `groupName`, `templateType`, `template`. Допустимые значения `templateType` для парсера: `Header`, `Footer`, `OverallHeader`, `OverallFooter`, `HierarchicalHeader`.

### 10.1. Привязка макета к полю (fieldTemplate)

Макет области (раздел 9), которым выводится значение поля `field` (вместо стандартной ячейки):

```xml
<fieldTemplate>
  <field>ДатаПлатежа</field>
  <template>Макет2</template>
</fieldTemplate>
```

| Элемент | Описание |
|---|---|
| `field` | Путь к полю (`dataPath` поля набора / вычисляемого поля) |
| `template` | Имя `template` из раздела 9 |

Состав и порядок (`field`, `template`) — единственный на выгрузках 2.11: 711 элементов (BUH 402, УПП 299, And 9, HelpDesk 1).

### 10.2. Макет пересечения группировок (totalFieldsTemplate)

Макет ячейки на пересечении двух группировок (строк и колонок кросс-таблицы) — каждая со своим типом макета. Пример (BUH `Reports/ШахматнаяВедомость/Templates/СхемаКомпоновкиДанных`):

```xml
<totalFieldsTemplate>
  <groupField1>СчетДт</groupField1>
  <templateType1>Header</templateType1>
  <groupField2>СчетКт</groupField2>
  <templateType2>OverallFooter</templateType2>
  <template>Макет2</template>
</totalFieldsTemplate>
```

| Элемент | Описание |
|---|---|
| `groupField1` \| `groupName1` | Первая группировка — по полю или по имени группировки в структуре варианта |
| `templateType1` | Тип макета первой группировки |
| `groupField2` \| `groupName2` | Вторая группировка |
| `templateType2` | Тип макета второй группировки |
| `template` | Имя `template` из раздела 9 |

Порядок фиксирован: `groupField1|groupName1` → `templateType1` → `groupField2|groupName2` → `templateType2` → `template`. Проверено на выгрузках 2.11 (12 элементов: BUH 11, УПП 1): `groupField1+groupField2` 9, `groupName1+groupField2` 2, `groupField1+groupName2` 1. Значения `templateType1/2`: `Header` 14, `OverallFooter` 7, `HierarchicalHeader` 3 (последнего в `groupTemplate` не встречено).

### 10.3. Вложенные схемы (nestedSchema)

Именованная вложенная схема компоновки; в структуре варианта на неё ссылается элемент `dcsset:StructureItemNestedObject` (`<dcsset:objectID>` = `name`) со своими `dcsset:settings`. Пример (And `Reports/ЗакрытиеМесяца`):

```xml
<nestedSchema>
  <name>ФинансовыйРезультат</name>
  <title xsi:type="v8:LocalStringType">
    <v8:item>
      <v8:lang>ru</v8:lang>
      <v8:content>Финансовый результат</v8:content>
    </v8:item>
  </title>
  <schema>
    <dataSource>…</dataSource>
    <dataSet xsi:type="DataSetQuery">…</dataSet>
    <parameter>…</parameter>
    <settingsVariant>…</settingsVariant>
  </schema>
  <settings xmlns:style="…" xmlns:sys="…" xmlns:web="…" xmlns:win="…">
    <dcsset:filter>…</dcsset:filter>
    <dcsset:dataParameters>…</dcsset:dataParameters>
  </settings>
</nestedSchema>
```

| Элемент | Описание |
|---|---|
| `name` | Имя вложенной схемы |
| `title` | Заголовок (`v8:LocalStringType`) |
| `schema` | Полная схема: те же элементы верхнего уровня, что у `DataCompositionSchema` (раздел 2), в том же порядке, без префикса |
| `settings` | Настройки вложенной схемы; сам элемент без префикса, содержимое — `dcsset:` (как `dcsset:settings`, раздел 11.1) |

Проверено на выгрузках 2.11: 10 элементов (And 6, УПП 4), состав и порядок `name`, `title`, `schema`, `settings` везде одинаковы; в `settings` встречены только `dcsset:filter` и `dcsset:dataParameters`.

---

## 11. Варианты настроек (settingsVariant)

Каждый вариант — именованная конфигурация отчёта. Отчёт может иметь несколько вариантов.

```xml
<settingsVariant>
  <dcsset:name>Основной</dcsset:name>
  <dcsset:presentation xsi:type="v8:LocalStringType">
    <v8:item>
      <v8:lang>ru</v8:lang>
      <v8:content>Основной вариант отчёта</v8:content>
    </v8:item>
  </dcsset:presentation>
  <dcsset:settings xmlns:style="..." xmlns:sys="..." xmlns:web="..." xmlns:win="...">
    <!-- содержимое настроек -->
  </dcsset:settings>
</settingsVariant>
```

### 11.1. Структура settings

```
dcsset:settings
├── dcsset:userFields             — пользовательские поля (раздел 11.9)
├── dcsset:selection              — выбранные поля (раздел 11.2)
├── dcsset:filter                 — отборы (раздел 11.3)
├── dcsset:dataParameters         — значения параметров данных (раздел 11.7)
├── dcsset:order                  — сортировка (раздел 11.4)
├── dcsset:conditionalAppearance  — условное оформление (раздел 11.5)
├── dcsset:outputParameters       — параметры вывода (раздел 11.6)
├── dcsset:item*                  — элементы структуры (раздел 11.8)
├── dcsset:itemsViewMode          — режим отображения структуры (Normal/QuickAccess/Inaccessible)
├── dcsset:itemsUserSettingID     — GUID пользовательской настройки структуры
├── dcsset:additionalProperties   — дополнительные свойства варианта
```

Порядок проверен на выгрузках 2.11 (732 элемента `settings`, включая `settings` вложенных схем и `StructureItemNestedObject`; противоречий нет). **`dataParameters` стоит сразу после `filter`, перед `order`** (415 случаев `filter`→`dataParameters`, 380 `dataParameters`→`order`, обратного порядка нет), `userFields` — первым. Значения `itemsViewMode`: `Normal` 218, `Inaccessible` 1; `itemsViewMode` бывает и в `StructureItemGroup` (последним элементом).

`additionalProperties` (4, BUH `Reports/АнализНачисленийИУдержаний`) — последний элемент `settings`, содержимое в пространстве `v8`:

```xml
<dcsset:additionalProperties>
  <v8:Property name="КлючВарианта">
    <v8:Value xsi:type="xs:string">РасчетнаяВедомость</v8:Value>
  </v8:Property>
</dcsset:additionalProperties>
```

### 11.2. Выборка полей (selection)

```xml
<dcsset:selection>
  <dcsset:item xsi:type="dcsset:SelectedItemField">
    <dcsset:field>ТипОбъекта</dcsset:field>
    <dcsset:lwsTitle>                          <!-- опциональный заголовок -->
      <v8:item>
        <v8:lang>ru</v8:lang>
        <v8:content>Наименование</v8:content>
      </v8:item>
    </dcsset:lwsTitle>
  </dcsset:item>
  <dcsset:item xsi:type="dcsset:SelectedItemAuto"/>   <!-- авто-выбор -->
</dcsset:selection>
```

Типы элементов выборки:
- `dcsset:SelectedItemField` — конкретное поле (элемент `dcsset:field`)
- `dcsset:SelectedItemAuto` — автоматический подбор полей
- `dcsset:SelectedItemFolder` — папка (группа колонок) с вложенными элементами выборки

Порядок `SelectedItemField`: `use`, `field`, `lwsTitle` | `title`, `viewMode`.

```xml
<dcsset:item xsi:type="dcsset:SelectedItemFolder">
  <dcsset:use>false</dcsset:use>                     <!-- опционально -->
  <dcsset:lwsTitle>…</dcsset:lwsTitle>               <!-- или dcsset:title, или dcsset:field -->
  <dcsset:item xsi:type="dcsset:SelectedItemField">
    <dcsset:field>Товары.Артикул</dcsset:field>
  </dcsset:item>
  <dcsset:placement>Auto</dcsset:placement>
</dcsset:item>
```

Состав папки: `use`?, затем одно из `lwsTitle` / `title` / `field` (или ничего), `item*` (в том числе вложенные папки), `placement` — обязателен, последний. Значения `placement`: `Auto` 269, `Together` 57, `Vertically` 38, `Horizontally` 24, `SpecialColumn` 6. Проверено на выгрузках 2.11: 394 папки (в `selection` 351, вложенных 43); `field` у папки — 8 (папка по полю вложенного набора или папке полей, напр. `Товары`, `Комиссия`).

### 11.3. Отборы (filter)

```xml
<dcsset:filter>
  <dcsset:item xsi:type="dcsset:FilterItemComparison">
    <dcsset:use>false</dcsset:use>                    <!-- включён/выключен -->
    <dcsset:left xsi:type="dcscor:Field">Организация</dcsset:left>
    <dcsset:comparisonType>Equal</dcsset:comparisonType>
    <dcsset:right xsi:type="xs:boolean">false</dcsset:right>
    <dcsset:presentation xsi:type="v8:LocalStringType">
      <v8:item>
        <v8:lang>ru</v8:lang>
        <v8:content>Описание фильтра</v8:content>
      </v8:item>
    </dcsset:presentation>
    <dcsset:viewMode>Normal</dcsset:viewMode>
    <dcsset:userSettingID>GUID</dcsset:userSettingID>
  </dcsset:item>
</dcsset:filter>
```

Типы элементов фильтра:
- `dcsset:FilterItemComparison` — сравнение поля с значением
- `dcsset:FilterItemGroup` — группа условий (И/ИЛИ)

Порядок `FilterItemComparison`: `use`, `left`, `comparisonType`, `right` | `application`, `presentation`, `viewMode`, `userSettingID`, `userSettingPresentation`. `dcsset:application` (значение `Hierarchy`, 4 случая, And `Reports/АнализЖурналаРегистрации`) — область применения условия; встречен при `comparisonType=Filled` без `right`. Порядок `FilterItemGroup`: `groupType`, `item*`, `presentation`, `viewMode`, `userSettingID`, `userSettingPresentation`. Проверено на выгрузках 2.11 (2 182 сравнения, 142 группы).

Значение `right` (и `dcscor:value` в `dataParameters`) бывает `dcscor:DesignTimeValue` (ссылка на предопределённый элемент текстом) и `v8:StandardBeginningDate` — см. раздел 12.

Типы сравнения (`comparisonType`):

| Значение | Описание |
|---|---|
| `Equal` | Равно |
| `NotEqual` | Не равно |
| `Greater` | Больше |
| `GreaterOrEqual` | Больше или равно |
| `Less` | Меньше |
| `LessOrEqual` | Меньше или равно |
| `InList` | В списке |
| `NotInList` | Не в списке |
| `InHierarchy` | В иерархии |
| `InListByHierarchy` | В списке по иерархии |
| `Contains` | Содержит |
| `NotContains` | Не содержит |
| `BeginsWith` | Начинается с |
| `NotBeginsWith` | Не начинается с |
| `Filled` | Заполнено |
| `NotFilled` | Не заполнено |

Значение правой части (`right`) — может содержать списки:
```xml
<dcsset:right xsi:type="v8:ValueListType">
  <v8:valueType/>
  <v8:lastId xsi:type="xs:decimal">-1</v8:lastId>
</dcsset:right>
```

### 11.4. Сортировка (order)

```xml
<dcsset:order>
  <dcsset:item xsi:type="dcsset:OrderItemField">
    <dcsset:field>РазмерДанных</dcsset:field>
    <dcsset:orderType>Desc</dcsset:orderType>
  </dcsset:item>
  <dcsset:item xsi:type="dcsset:OrderItemAuto"/>
</dcsset:order>
```

Типы элементов сортировки:
- `dcsset:OrderItemField` — по полю (`dcsset:field` + `dcsset:orderType`: `Asc`/`Desc`)
- `dcsset:OrderItemAuto` — автоматическая сортировка

### 11.5. Условное оформление (conditionalAppearance)

```xml
<dcsset:conditionalAppearance>
  <dcsset:item>
    <dcsset:selection>
      <dcsset:item>
        <dcsset:field>ИмяПоля</dcsset:field>
      </dcsset:item>
    </dcsset:selection>
    <dcsset:filter>
      <dcsset:item xsi:type="dcsset:FilterItemComparison">
        <dcsset:left xsi:type="dcscor:Field">ИмяПоля</dcsset:left>
        <dcsset:comparisonType>Equal</dcsset:comparisonType>
        <dcsset:right xsi:type="xs:decimal">0</dcsset:right>
      </dcsset:item>
    </dcsset:filter>
    <dcsset:appearance>
      <dcscor:item xsi:type="dcsset:SettingsParameterValue">
        <dcscor:parameter>Текст</dcscor:parameter>
        <dcscor:value xsi:type="xs:string"/>
      </dcscor:item>
    </dcsset:appearance>
    <dcsset:useInHeader>DontUse</dcsset:useInHeader>   <!-- опционально -->
  </dcsset:item>
</dcsset:conditionalAppearance>
```

Порядок элементов `dcsset:item` условного оформления (проверено на выгрузках 2.11, 745 элементов):

```
use?, selection, filter, appearance, presentation?, viewMode?, userSettingID?, userSettingPresentation?,
useInGroup?, useInHierarchicalGroup?, useInOverall?, useInFieldsHeader?, useInHeader?, useInParameters?, useInFilter?
```

Флаги `useIn*` — области, где оформление **не** применяется. Встречено только значение `DontUse` (`useInHeader` 31, `useInFieldsHeader` 30, `useInParameters` 27, `useInFilter` 27, `useInOverall` 14, `useInGroup` 13, `useInHierarchicalGroup` 13); отсутствие элемента — оформление применяется. Взаимный порядок `presentation`/`viewMode`/`userSettingID` и `useIn*` в одном элементе не встречен.

Сам `dcsset:conditionalAppearance` после `item*` может содержать `dcsset:viewMode` и `dcsset:userSettingID` (бывает и без `item`: только `viewMode` — 134, `viewMode` + `userSettingID` — 41). То же у `selection`, `filter`, `order` (порядок `item*`, `viewMode`, `userSettingID`, `userSettingPresentation`; проверено на выгрузках 2.11).

### 11.6. Параметры вывода (outputParameters)

```xml
<dcsset:outputParameters>
  <dcscor:item xsi:type="dcsset:SettingsParameterValue">
    <dcscor:use>false</dcscor:use>                     <!-- опционально -->
    <dcscor:parameter>Заголовок</dcscor:parameter>
    <dcscor:value xsi:type="v8:LocalStringType">
      <v8:item>
        <v8:lang>ru</v8:lang>
        <v8:content>Текст заголовка</v8:content>
      </v8:item>
    </dcscor:value>
  </dcscor:item>
</dcsset:outputParameters>
```

Типичные параметры вывода:

| Параметр | Тип значения | Описание |
|---|---|---|
| `Заголовок` | `v8:LocalStringType` | Заголовок отчёта |
| `МакетОформления` | `xs:string` | Имя макета оформления: стандартного (`Основной`, `Зеленый`, `Море`, `БезОформления`, англ. `Main`/`Green`/`Sea`/`None`) или макета конфигурации (`ОформлениеОтчетовЗеленый` и т.п., раздел 14) |
| `РасположениеПолейГруппировки` | `dcsset:DataCompositionGroupFieldsPlacement` | `Together`, `Separately`, `SeparatelyAndInGroups` |
| `РасположениеРеквизитов` | `dcsset:DataCompositionAttributesPlacement` | `Together`, `Separately`, `SeparatelyAndInGroups` |
| `ГоризонтальноеРасположениеОбщихИтогов` | `dcscor:DataCompositionTotalPlacement` | `None`, `Begin`, `End`, `Auto` |
| `ВертикальноеРасположениеОбщихИтогов` | `dcscor:DataCompositionTotalPlacement` | `None`, `Begin`, `End`, `Auto` |
| `ВыводитьЗаголовок` | `dcsset:DataCompositionTextOutputType` | `Auto`, `DontOutput`, `Output` |
| `ВыводитьПараметрыДанных` | `dcsset:DataCompositionTextOutputType` | То же |
| `ВыводитьОтбор` | `dcsset:DataCompositionTextOutputType` | То же |
| `РасположениеИтогов` | `dcscor:DataCompositionTotalPlacement` | `None` и др. (125) |
| `ВыводитьЗаголовок` (альт.) | `xs:boolean` | встречается и булевым (164) |
| `ТипДиаграммы` | `v8ui:ChartType` | `Pie`, … (85) |
| `ТипДиаграммы.ВидПодписей` | `v8ui:ChartLabelType` | `SeriesValue`, … (37) |
| `Периодичность` (и др. параметры-значения) | `dcscor:DesignTimeValue` | `Перечисление.Периодичность.Месяц` |
| `СтПериод`, `Период`, `ПериодОтчета` | `v8:StandardPeriod` | стандартный период |
| `НачалоПериода`, `КонецПериода` | `xs:dateTime` | |
| `СвязиПараметровВыбора` | `dcscor:ChoiceParameterLinks` | |

> Проверено на выгрузках 2.11: тип значения `dcscor:value` бывает записан с локальным префиксом (`d4p1:ChartType` с `xmlns:d4p1` на самом `value`) — тип разрешается по URI, а не по префиксу. Набор параметров не закрыт (в выгрузках встречаются и `ТипДиаграммы.*`, `ChartLegendPlacement`, `DataCompositionResourcesAutoPosition` и др.); парсер должен принимать любой `xsi:type` и сохранять значение как есть.

Значения `МакетОформления` на выгрузках 2.11 (174): `Основной` 52, `МакетОформленияОтчетовЗеленый` 33, `ОформлениеОтчетовЗеленый` 27, `БезОформления` 25, `None` 6, `Green` 6, `Main` 5, `Зеленый` 5, `Море` 4, `ОформлениеОтчетовЧерноБелый` 2, `Sea` 1, без значения 8. Имя макета конфигурации разрешается по общим макетам (`CommonTemplates`) и макетам объекта; встречаются ссылки на макет, которого в данной конфигурации нет (в BUH 28 схем ссылаются на `МакетОформленияОтчетовЗеленый`, а такой общий макет есть только в УПП), — парсер не должен считать это ошибкой.

### 11.7. Параметры данных (dataParameters)

Значения параметров схемы в конкретном варианте:

```xml
<dcsset:dataParameters>
  <dcscor:item xsi:type="dcsset:SettingsParameterValue">
    <dcscor:use>false</dcscor:use>
    <dcscor:parameter>Период</dcscor:parameter>
    <dcscor:value xsi:type="v8:StandardPeriod">
      <v8:variant xsi:type="v8:StandardPeriodVariant">LastMonth</v8:variant>
    </dcscor:value>
    <dcsset:viewMode>Normal</dcsset:viewMode>
    <dcsset:userSettingID>GUID</dcsset:userSettingID>
  </dcscor:item>
</dcsset:dataParameters>
```

| Элемент | Описание |
|---|---|
| `dcscor:use` | `true`/`false` — использовать значение или нет |
| `dcscor:parameter` | Имя параметра из раздела 8 |
| `dcscor:value` | Значение параметра. Список значений — элемент повторяется подряд по одному на значение, без обёртки (как `<value>` у параметра схемы) |
| `dcsset:viewMode` | Режим отображения: `Normal`, `QuickAccess`, `Inaccessible` |
| `dcsset:userSettingID` | GUID пользовательской настройки |

Порядок элементов строгий: `use`, `parameter`, `value`…, `viewMode`, `userSettingID`. Элемент не на своём месте (например, `value` после `userSettingID`) платформа не читает: «Ошибка преобразования данных XDTO … Проверка свойства 'value'».

```xml
<dcscor:item xsi:type="dcsset:SettingsParameterValue">
  <dcscor:parameter>Склады</dcscor:parameter>
  <dcscor:value xsi:type="xs:string">Основной</dcscor:value>
  <dcscor:value xsi:type="xs:string">Склад, розница</dcscor:value>
  <dcsset:userSettingID>GUID</dcsset:userSettingID>
</dcscor:item>
```

Одно `dcscor:value` со склеенным текстом (`A B C`) платформа читает молча как строку, отбор `В (&Параметр)` по нему ничего не находит. Список работает и у параметра без `valueListAllowed`.

### 11.8. Элементы структуры (structure items)

Структура отчёта — иерархия группировок, таблиц, диаграмм.

#### StructureItemGroup — группировка

```xml
<dcsset:item xsi:type="dcsset:StructureItemGroup">
  <dcsset:name>Группировка</dcsset:name>
  <dcsset:groupItems>
    <dcsset:item xsi:type="dcsset:GroupItemField">
      <dcsset:field>Организация</dcsset:field>
      <dcsset:groupType>Items</dcsset:groupType>
      <dcsset:periodAdditionType>None</dcsset:periodAdditionType>
      <dcsset:periodAdditionBegin xsi:type="xs:dateTime">0001-01-01T00:00:00</dcsset:periodAdditionBegin>
      <dcsset:periodAdditionEnd xsi:type="xs:dateTime">0001-01-01T00:00:00</dcsset:periodAdditionEnd>
    </dcsset:item>
  </dcsset:groupItems>
  <dcsset:order>
    <dcsset:item xsi:type="dcsset:OrderItemAuto"/>
  </dcsset:order>
  <dcsset:selection>
    <dcsset:item xsi:type="dcsset:SelectedItemAuto"/>
  </dcsset:selection>
  <dcsset:outputParameters>...</dcsset:outputParameters>
  <dcsset:item xsi:type="dcsset:StructureItemGroup">  <!-- вложенная группировка -->
    ...
  </dcsset:item>
</dcsset:item>
```

Типы группировки (`groupType`): `Items`, `Hierarchy`, `HierarchyOnly`.

Типы дополнения периодом (`periodAdditionType`): `None`, `Year`, `HalfYear`, `Quarter`, `Month`, `TenDays`, `Week`, `Day`.

Пустая группировка (без `groupItems`) = детальные записи.

Порядок элементов `StructureItemGroup` (проверено на выгрузках 2.11, 1 298 группировок): `name` | `use`, `groupItems`, `filter`, `order`, `selection`, `conditionalAppearance`, `outputParameters`, `item*`, `viewMode`, `userSettingID`, `userSettingPresentation`, `itemsViewMode`. `name` и `use` вместе не встречены (у `row` таблицы порядок `use`, `name`). Порядок `GroupItemField`: `use`?, `field`, `groupType`, `periodAdditionType`, `periodAdditionBegin`, `periodAdditionEnd`; кроме `GroupItemField` в `groupItems` бывает `dcsset:GroupItemAuto` (3).

#### StructureItemTable — таблица (кросс-таблица)

```xml
<dcsset:item xsi:type="dcsset:StructureItemTable">
  <dcsset:name>Таблица</dcsset:name>
  <dcsset:column>                               <!-- группировки колонок -->
    <dcsset:groupItems>...</dcsset:groupItems>
    <dcsset:order>...</dcsset:order>
    <dcsset:selection>...</dcsset:selection>
  </dcsset:column>
  <dcsset:row>                                  <!-- группировки строк -->
    <dcsset:name>Группировка</dcsset:name>
    <dcsset:groupItems>...</dcsset:groupItems>
    <dcsset:order>...</dcsset:order>
    <dcsset:selection>...</dcsset:selection>
  </dcsset:row>
  <dcsset:columnsViewMode>Normal</dcsset:columnsViewMode>      <!-- опционально -->
  <dcsset:columnsUserSettingID>GUID</dcsset:columnsUserSettingID>
  <dcsset:rowsViewMode>Normal</dcsset:rowsViewMode>
  <dcsset:rowsUserSettingID>GUID</dcsset:rowsUserSettingID>
</dcsset:item>
```

Порядок `StructureItemTable` (проверено на выгрузках 2.11, 92 таблицы): `name` | `use`, `column*`, `row*`, `selection`, `conditionalAppearance`, `outputParameters`, затем `viewMode`/`userSettingID` элемента, `columnsViewMode`, `columnsUserSettingID`, `rowsViewMode`, `rowsUserSettingID`. Значения `columnsViewMode`/`rowsViewMode` — встречено только `Normal` (по 15). Таблица бывает и вложенной в `StructureItemGroup` (9).

`row` и `column` — это группировки (тот же состав, что у `StructureItemGroup`, без `xsi:type`): `use`, `name`, `groupItems`, `filter`, `order`, `selection`, `conditionalAppearance`, `outputParameters`, `item*` (вложенные группировки), `viewMode`, `userSettingID`. `row/name` — 18 из 89, `row/use` — 9.

#### StructureItemChart — диаграмма

```xml
<dcsset:item xsi:type="dcsset:StructureItemChart">
  <dcsset:point>                                <!-- точки (ось X) -->
    <dcsset:groupItems>...</dcsset:groupItems>
    <dcsset:order>...</dcsset:order>
    <dcsset:selection>...</dcsset:selection>
  </dcsset:point>
  <dcsset:series>                               <!-- серии (необязательно) -->
    <dcsset:groupItems>...</dcsset:groupItems>
    ...
  </dcsset:series>
  <dcsset:selection>                            <!-- значения для отображения -->
    <dcsset:item xsi:type="dcsset:SelectedItemField">
      <dcsset:field>РазмерДанных</dcsset:field>
    </dcsset:item>
  </dcsset:selection>
  <dcsset:outputParameters>...</dcsset:outputParameters>
</dcsset:item>
```

Порядок `StructureItemChart` (проверено на выгрузках 2.11, 66 диаграмм): `name` | `use`, `point`, `series`, `selection`, `conditionalAppearance`, `outputParameters`, `viewMode`, `userSettingID`, `userSettingPresentation`.

#### StructureItemNestedObject — вложенная схема

Элемент структуры, выводящий вложенную схему (`nestedSchema`, раздел 10.3). `objectID` — имя вложенной схемы; `settings` — её настройки (элемент `dcsset:settings` того же состава, что в разделе 11.1).

```xml
<dcsset:item xsi:type="dcsset:StructureItemNestedObject">
  <dcsset:objectID>КалькуляцияСебестоимостиРегл</dcsset:objectID>
  <dcsset:settings>
    <dcsset:selection>
      <dcsset:viewMode>Normal</dcsset:viewMode>
    </dcsset:selection>
    <dcsset:filter>…</dcsset:filter>
    <dcsset:outputParameters>…</dcsset:outputParameters>
  </dcsset:settings>
</dcsset:item>
```

Порядок: `name`?, `objectID`, `settings`, `viewMode`?. Проверено на выгрузках 2.11: 10 элементов (And `Reports/ЗакрытиеМесяца` 9 — у одного есть `name`; УПП `Reports/КалькуляцияСебестоимости` 1 — с `viewMode`). Встречается на верхнем уровне `settings`.

### 11.9. Пользовательские поля (userFields)

Первый элемент `dcsset:settings` (раздел 11.1). Поля адресуются как `ПользовательскиеПоля.ПолеN`. Два типа элементов:

```xml
<dcsset:userFields>
  <dcsset:item xsi:type="dcsset:UserFieldExpression">
    <dcsset:dataPath>ПользовательскиеПоля.Поле1</dcsset:dataPath>
    <dcsset:lwsTitle>…</dcsset:lwsTitle>
    <dcsset:detailExpression>ОтработаноДней</dcsset:detailExpression>
    <dcsset:detailExpressionPresentation>[Отработано дней]</dcsset:detailExpressionPresentation>
    <dcsset:totalExpression>Сумма(ОтработаноДней)</dcsset:totalExpression>
    <dcsset:totalExpressionPresentation>Сумма([Отработано дней])</dcsset:totalExpressionPresentation>
  </dcsset:item>
  <dcsset:item xsi:type="dcsset:UserFieldCase">
    <dcsset:dataPath>ПользовательскиеПоля.Поле3</dcsset:dataPath>
    <dcsset:lwsTitle>…</dcsset:lwsTitle>                   <!-- или dcsset:title -->
    <dcsset:cases>
      <dcsset:item>
        <dcsset:filter>…</dcsset:filter>                    <!-- условие варианта, как раздел 11.3 -->
        <dcsset:value xsi:type="xs:string">0ИГ</dcsset:value>
        <dcsset:lwsPresentationValue>…</dcsset:lwsPresentationValue>  <!-- или dcsset:presentationValue -->
      </dcsset:item>
    </dcsset:cases>
  </dcsset:item>
</dcsset:userFields>
```

| Тип | Состав (порядок) |
|---|---|
| `UserFieldExpression` | `dataPath`, `lwsTitle`, `detailExpression`, `detailExpressionPresentation`, `totalExpression`, `totalExpressionPresentation` |
| `UserFieldCase` | `dataPath`, `title` \| `lwsTitle`, `cases` → `item*` → `filter`, `value`, `presentationValue` \| `lwsPresentationValue` |

`title`/`presentationValue` — простая строка (`<dcsset:title>Возраст интервалами</dcsset:title>`); `lwsTitle`/`lwsPresentationValue` — локализованная строка из `v8:item` без `xsi:type`. Префикс `dataPath` бывает и английским: `UserFields.field1` (УПП). Проверено на выгрузках 2.11: 15 блоков `userFields` (УПП 8 файлов, BUH 2, УТ 1), `UserFieldExpression` 157, `UserFieldCase` 13, вариантов `cases/item` 90 (`presentationValue` 84, `lwsPresentationValue` 6).

---

## 12. Типы данных — сводка

### v8:LocalStringType — локализованная строка

```xml
<title xsi:type="v8:LocalStringType">
  <v8:item>
    <v8:lang>ru</v8:lang>
    <v8:content>Текст на русском</v8:content>
  </v8:item>
</title>
```

Также можно задать как простую строку: `xsi:type="xs:string"`.

### dcscor:SettingsParameterValue — параметр настройки

```xml
<dcscor:item xsi:type="dcsset:SettingsParameterValue">
  <dcscor:use>true</dcscor:use>                <!-- опционально -->
  <dcscor:parameter>ИмяПараметра</dcscor:parameter>
  <dcscor:value xsi:type="ТипЗначения">Значение</dcscor:value>
</dcscor:item>
```

### dcscor:Field — ссылка на поле

```xml
<dcsset:left xsi:type="dcscor:Field">ИмяПоля</dcsset:left>
```

### dcscor:DesignTimeValue — значение, заданное при разработке

Ссылка на предопределённый элемент, пустую ссылку или значение перечисления, записанная текстом в виде `<ВидОбъекта>.<Имя>.<Значение>` (русские имена видов):

```xml
<dcsset:right xsi:type="dcscor:DesignTimeValue">ПланСчетов.Хозрасчетный.РасчетыПоОплатеТруда</dcsset:right>
<dcsset:right xsi:type="dcscor:DesignTimeValue">Перечисление.ГруппыНачисленияУдержанияВыплаты.НачальноеСальдо</dcsset:right>
<value xsi:type="dcscor:DesignTimeValue">ПланСчетов.Хозрасчетный.ПустаяСсылка</value>
```

Проверено на выгрузках 2.11: 1 262 значения — `right` отбора 749, `value` параметра схемы 357, `dcscor:value` в `dataParameters`/`outputParameters` 123, `availableValue/value` 33.

### v8:StandardBeginningDate — стандартная дата начала

```xml
<dcsset:right xsi:type="v8:StandardBeginningDate">
  <v8:variant xsi:type="v8:StandardBeginningDateVariant">BeginningOfThisDay</v8:variant>
</dcsset:right>
<dcscor:value xsi:type="v8:StandardBeginningDate">
  <v8:variant xsi:type="v8:StandardBeginningDateVariant">Custom</v8:variant>
  <v8:date>0001-01-01T00:00:00</v8:date>
</dcscor:value>
```

`v8:date` есть только при `variant=Custom`. Значения `StandardBeginningDateVariant` на выгрузках 2.11 (156): `Custom` 110, `BeginningOfThisDay` 32, `BeginningOfNextDay` 6, `BeginningOfThisWeek` 3, `BeginningOfLastDay` 3, `BeginningOfNextWeek` 2. Встречается в `right` отбора и в `dcscor:value` параметров данных.

---

## 13. Полный минимальный пример

Простая DCS: один запрос, два поля, один итог, один вариант:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<DataCompositionSchema xmlns="http://v8.1c.ru/8.1/data-composition-system/schema"
    xmlns:dcscom="http://v8.1c.ru/8.1/data-composition-system/common"
    xmlns:dcscor="http://v8.1c.ru/8.1/data-composition-system/core"
    xmlns:dcsset="http://v8.1c.ru/8.1/data-composition-system/settings"
    xmlns:v8="http://v8.1c.ru/8.1/data/core"
    xmlns:v8ui="http://v8.1c.ru/8.1/data/ui"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dataSource>
    <name>ИсточникДанных1</name>
    <dataSourceType>Local</dataSourceType>
  </dataSource>
  <dataSet xsi:type="DataSetQuery">
    <name>НаборДанных1</name>
    <field xsi:type="DataSetFieldField">
      <dataPath>Наименование</dataPath>
      <field>Наименование</field>
      <title xsi:type="v8:LocalStringType">
        <v8:item>
          <v8:lang>ru</v8:lang>
          <v8:content>Наименование</v8:content>
        </v8:item>
      </title>
    </field>
    <field xsi:type="DataSetFieldField">
      <dataPath>Количество</dataPath>
      <field>Количество</field>
    </field>
    <dataSource>ИсточникДанных1</dataSource>
    <query>ВЫБРАТЬ
	Номенклатура.Наименование КАК Наименование,
	КОЛИЧЕСТВО(1) КАК Количество
ИЗ
	Справочник.Номенклатура КАК Номенклатура
СГРУППИРОВАТЬ ПО
	Номенклатура.Наименование</query>
  </dataSet>
  <totalField>
    <dataPath>Количество</dataPath>
    <expression>Сумма(Количество)</expression>
  </totalField>
  <settingsVariant>
    <dcsset:name>Основной</dcsset:name>
    <dcsset:presentation xsi:type="v8:LocalStringType">
      <v8:item>
        <v8:lang>ru</v8:lang>
        <v8:content>Основной</v8:content>
      </v8:item>
    </dcsset:presentation>
    <dcsset:settings xmlns:style="http://v8.1c.ru/8.1/data/ui/style"
        xmlns:sys="http://v8.1c.ru/8.1/data/ui/fonts/system"
        xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web"
        xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows">
      <dcsset:selection>
        <dcsset:item xsi:type="dcsset:SelectedItemField">
          <dcsset:field>Наименование</dcsset:field>
        </dcsset:item>
        <dcsset:item xsi:type="dcsset:SelectedItemField">
          <dcsset:field>Количество</dcsset:field>
        </dcsset:item>
      </dcsset:selection>
      <dcsset:item xsi:type="dcsset:StructureItemGroup">
        <dcsset:order>
          <dcsset:item xsi:type="dcsset:OrderItemAuto"/>
        </dcsset:order>
        <dcsset:selection>
          <dcsset:item xsi:type="dcsset:SelectedItemAuto"/>
        </dcsset:selection>
      </dcsset:item>
    </dcsset:settings>
  </settingsVariant>
</DataCompositionSchema>
```

---

## 14. Макет оформления (DataCompositionAppearanceTemplate)

Макет с `TemplateType` = `DataCompositionAppearanceTemplate` — набор оформлений областей отчёта. На него ссылается параметр вывода `МакетОформления` (раздел 11.6) по имени макета. Тело — `Ext/Template.xml`, корневой элемент `AppearanceTemplate`:

```xml
<AppearanceTemplate xmlns="http://v8.1c.ru/8.1/data-composition-system/appearance-template"
    xmlns:dcscor="http://v8.1c.ru/8.1/data-composition-system/core"
    xmlns:style="http://v8.1c.ru/8.1/data/ui/style"
    xmlns:sys="http://v8.1c.ru/8.1/data/ui/fonts/system"
    xmlns:v8ui="http://v8.1c.ru/8.1/data/ui"
    xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web"
    xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dcscor:item>
    <dcscor:use>false</dcscor:use>
    <dcscor:parameter>ЗаголовокГруппировки</dcscor:parameter>
    <dcscor:value xsi:type="AppearanceTemplateArea">
      <item>
        <level>0</level>
        <appearance>
          <dcscor:item>
            <dcscor:parameter>ЦветГраницы</dcscor:parameter>
            <dcscor:value xsi:type="v8ui:Color">#ACC8BD</dcscor:value>
          </dcscor:item>
          <dcscor:item>
            <dcscor:parameter>Шрифт</dcscor:parameter>
            <dcscor:value xsi:type="v8ui:Font" ref="sys:DefaultGUIFont" height="9" bold="false" italic="false" underline="false" strikeout="false" kind="WindowsFont"/>
          </dcscor:item>
        </appearance>
      </item>
      <item>
        <level>1</level>
        <appearance>…</appearance>
      </item>
    </dcscor:value>
  </dcscor:item>
  <!-- … следующие области -->
</AppearanceTemplate>
```

Структура:

| Элемент | Описание |
|---|---|
| `dcscor:item` | Область оформления (0..N, единственный вид дочерних элементов корня) |
| `dcscor:use` | Опционально, `false` — область отключена |
| `dcscor:parameter` | Имя области: `Заголовок`, `ЗаголовокТаблицы`, `ЗаголовокГруппировки`, `ПодвалГруппировки`, `ЗаголовокИерархическойГруппировки`, `ЗаголовокГруппировкиКолонки`, `ДетальныеЗаписи`, `РесурсыЗаголовкаГруппировки`, `ИтогПоРесурсамДетальныхЗаписей`, `ОбщиеИтогиПоВертикали`, `…Списка` и др. |
| `dcscor:value xsi:type="AppearanceTemplateArea"` | Оформление области (тип без префикса — namespace по умолчанию). Встречено и `<dcscor:value xsi:nil="true"/>` |
| `item` (без префикса) | Оформление уровня: `level` (0-based уровень группировки) + `appearance` |
| `appearance` | Список `dcscor:item` (`use?`, `parameter`, `value`) — те же параметры оформления, что в разделе 4.8: `Шрифт`, `СтильГраницы`, `ЦветГраницы`, `ЦветФона`, `ЦветТекста`, реже `ВертикальноеПоложение`, `ГоризонтальноеПоложение`, `АвтоОтступ` |

Параметры оформления в макетах оформления на выгрузках 2.11 (2 001): `Шрифт` 462, `СтильГраницы` 447, `ЦветГраницы` 427, `ЦветФона` 328, `ЦветТекста` 327, `ВертикальноеПоложение` 7, `ГоризонтальноеПоложение` 2 (BUH `МакетОформленияКомпоновкиДанныхРеестра`, значение `Center`), `АвтоОтступ` 1 (УТ `…Песок`). Цвета (1 082): `#RRGGBB` 1 027, `style:…` 50, литерал `auto` 5 (BUH `ОформлениеОтчетовЧерноБелый`, УПП `МакетОформленияОтчетовЧерноБелый`, УПП `РедактированиеДанныхРаспределения/МакетОформления`; у таких элементов обычно `<dcscor:use>false</dcscor:use>`). Формы записи цвета — раздел 4.8.

Проверено на выгрузках 2.11: 9 макетов: 7 общих (And `ОформлениеОтчетовЗеленый`; BUH `ОформлениеОтчетовЗеленый`, `ОформлениеОтчетовЧерноБелый`, `МакетОформленияКомпоновкиДанныхРеестра`; УПП `МакетОформленияОтчетов`, `…Зеленый`, `…ЧерноБелый`) и 2 макета объектов (УПП `DataProcessors/РедактированиеДанныхРаспределения/Templates/МакетОформления`, УТ `Reports/ВедомостьПоПартиямТоваровНаСкладах/Templates/МакетОформленияКомпоновкиДанныхПесок`); 226 областей, 602 уровня (`level` 0–5). Метаданные — как в разделе 0, но `<TemplateType>DataCompositionAppearanceTemplate</TemplateType>` (у общего макета — элемент `CommonTemplate`).
