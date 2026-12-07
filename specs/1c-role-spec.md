# Спецификация формата ролей 1С:Предприятия 8.3

Полное описание XML-формата ролей в выгрузке конфигурации. Проверенный диапазон версий формата: 2.17 (платформа 8.3.24) … 2.21 (8.5), дополнительно 2.11 (8.3.18, 5 выгрузок); полная лестница — [1c-configuration-spec.md §7.1](1c-configuration-spec.md#71-лестница-версий). Структура идентична; отличается атрибут `version`. Права со значением по умолчанию в выгрузку не пишутся — проверено уже на 2.11 (см. «Пропуск прав со значением по умолчанию» и «Версии формата»).

## Файловая структура

Каждая роль состоит из двух файлов:

```
Roles/
  ИмяРоли.xml                    ← метаданные (uuid, имя, синоним)
  ИмяРоли/
    Ext/
      Rights.xml                  ← определение прав
```

## Регистрация роли в конфигурации

При создании роли необходимо прописать ссылки в следующих местах:

### Configuration.xml — ChildObjects

Регистрация объекта в составе конфигурации:

```xml
<ChildObjects>
    ...
    <Role>ИмяРоли</Role>
    ...
</ChildObjects>
```

Элементы `<Role>` располагаются среди других объектов конфигурации в секции `<ChildObjects>`.

### Configuration.xml — DefaultRoles (опционально)

Если роль должна назначаться новым пользователям по умолчанию:

```xml
<DefaultRoles>
    <xr:Item xsi:type="xr:MDObjectRef">Role.ИмяРоли</xr:Item>
</DefaultRoles>
```

### Form.xml — права редактирования реквизитов (опционально)

В формах роль может упоминаться для ограничения редактирования реквизитов:

```xml
<Attribute>
    <Edit>
        <xr:Common>false</xr:Common>
        <xr:Value name="Role.ИмяРоли">true</xr:Value>
    </Edit>
</Attribute>
```

---

## Файл метаданных: Roles/ИмяРоли.xml

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses"
        xmlns:app="http://v8.1c.ru/8.2/managed-application/core"
        xmlns:cfg="http://v8.1c.ru/8.1/data/enterprise/current-config"
        xmlns:cmi="http://v8.1c.ru/8.2/managed-application/cmi"
        xmlns:ent="http://v8.1c.ru/8.1/data/enterprise"
        xmlns:lf="http://v8.1c.ru/8.2/managed-application/logform"
        xmlns:style="http://v8.1c.ru/8.1/data/ui/style"
        xmlns:sys="http://v8.1c.ru/8.1/data/ui/fonts/system"
        xmlns:v8="http://v8.1c.ru/8.1/data/core"
        xmlns:v8ui="http://v8.1c.ru/8.1/data/ui"
        xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web"
        xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows"
        xmlns:xen="http://v8.1c.ru/8.3/xcf/enums"
        xmlns:xpr="http://v8.1c.ru/8.3/xcf/predef"
        xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
        xmlns:xs="http://www.w3.org/2001/XMLSchema"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
        version="2.17">
    <Role uuid="XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX">
        <Properties>
            <Name>ИмяРоли</Name>
            <Synonym>
                <v8:item>
                    <v8:lang>ru</v8:lang>
                    <v8:content>Отображаемое имя роли</v8:content>
                </v8:item>
            </Synonym>
            <Comment/>
        </Properties>
    </Role>
</MetaDataObject>
```

### Элементы

| Элемент | Обязательный | Описание |
|---------|:------------:|----------|
| `Role/@uuid` | да | UUID роли (формат `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`) |
| `Name` | да | Программное имя роли (идентификатор, латиница/кириллица) |
| `Synonym` | да | Мультиязычное отображаемое имя (один или несколько `v8:item`) |
| `Comment` | да | Комментарий (может быть пустым `<Comment/>`) |

### Namespace

Основной: `http://v8.1c.ru/8.3/MDClasses`
Мультиязычные строки: `v8` = `http://v8.1c.ru/8.1/data/core`

---

## Файл прав: Roles/ИмяРоли/Ext/Rights.xml

### Корневой элемент

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Rights xmlns="http://v8.1c.ru/8.2/roles"
        xmlns:xs="http://www.w3.org/2001/XMLSchema"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
        xsi:type="Rights"
        version="2.17">
    <setForNewObjects>false</setForNewObjects>
    <setForAttributesByDefault>true</setForAttributesByDefault>
    <independentRightsOfChildObjects>false</independentRightsOfChildObjects>

    <object>...</object>
    ...

    <restrictionTemplate>...</restrictionTemplate>
    ...
</Rights>
```

### Namespace

`http://v8.1c.ru/8.2/roles` (NB: 8.2, а не 8.3 — исторически)

### Глобальные флаги

| Флаг | Тип | По умолчанию | Описание |
|------|-----|:------------:|----------|
| `setForNewObjects` | boolean | false | Устанавливать права для новых объектов конфигурации |
| `setForAttributesByDefault` | boolean | true | Устанавливать права для реквизитов по умолчанию |
| `independentRightsOfChildObjects` | boolean | false | Независимые права подчинённых объектов |

Все три флага пишутся всегда, в каждом `Rights.xml`. Нестандартные значения — проверено на выгрузках 2.11
(414 ролей: And 144, BUH 111, HelpDesk 67, УПП 79, УТ 13):

| Значение | Ролей | По выгрузкам |
|---|---|---|
| `independentRightsOfChildObjects=true` | 83 | УПП 63, УТ 10, HelpDesk 10; в And и BUH — ни одной |
| `setForAttributesByDefault=false` | 17 | HelpDesk 7, And 6, BUH 3, УПП 1 (`РежимВсеФункции`); в УТ — ни одной |
| `setForNewObjects=true` | 5 | по одной в каждой выгрузке — только `ПолныеПрава` |

Флаг `independentRightsOfChildObjects` на запись прав не влияет (см. ниже), `setForAttributesByDefault=false`
переворачивает умолчание для реквизитоподобных узлов.

### Пропуск прав со значением по умолчанию

Платформа пишет `<right>` **только если его значение отличается от значения по умолчанию** роли. Отсутствующее
право парсер обязан достроить сам, иначе, например, `ПолныеПрава` (`setForNewObjects=true`) выглядит как роль почти
без прав. Проверено на выгрузках 2.11 (5 конфигураций, 414 ролей) — правило действует **уже в 2.11**, а не с 2.19.

| Узел `<object>` | Значение отсутствующего права |
|---|---|
| Объект верхнего уровня (`Catalog.X`, `Configuration.X`, `CommonCommand.X`, …) и вложенная подсистема `Subsystem.A.Subsystem.B` | `setForNewObjects` |
| Команда объекта (`*.Command.*`), операция веб-сервиса (`*.Operation.*`), метод HTTP-сервиса (`*.URLTemplate.*.Method.*`), таблица внешнего источника (`*.Table.*`), перерасчёт (`*.Recalculation.*`) | `setForNewObjects` |
| Реквизитоподобные вложенные узлы: `Attribute`, `StandardAttribute`, `TabularSection`, `TabularSection.*.Attribute`, `Dimension`, `Resource`, `AddressingAttribute`, `AccountingFlag`, `ExtDimensionAccountingFlag`, `StandardTabularSection` (и его `StandardAttribute`) | `setForAttributesByDefault` |

Подтверждение (сумма по 5 выгрузкам):
- роли с `setForNewObjects=false`: права верхнего уровня — только `true` (все `false` — 24 случая — несут `restrictionByCondition`);
  команды, операции, методы, таблицы, перерасчёты, вложенные подсистемы — только `true`;
- роли с `setForAttributesByDefault=true`: реквизитоподобные узлы — только `false` (≈ 292 тыс. записей);
  с `setForAttributesByDefault=false` — только `true`;
- роли с `setForNewObjects=true` (`ПолныеПрава` во всех 5 выгрузках): только `false`; в BUH — 2995 `false` и 5 `true`.
  `Configuration.X.DataAdministration` и `Read` у большинства объектов в ней отсутствуют — значит `true`
  (записанные `Read` — только `false`, 83 запрета в BUH).

Исключения:
- право с `restrictionByCondition` пишется всегда, даже если значение совпадает с умолчанием (BUH 1, УПП 12, УТ 11 прав `false` с RLS в ролях с `setForNewObjects=false`);
- `Configuration.X` / `MainWindowModeNormal`, `MainWindowModeWorkplace`, `MainWindowModeEmbeddedWorkplace`,
  `MainWindowModeFullscreenWorkplace`, `MainWindowModeKiosk` в `ПолныеПрава` And, BUH и HelpDesk записаны явно как `true`
  при `setForNewObjects=true`; в УПП и УТ их нет (что по правилу тоже даёт `true`). Результат для парсера одинаков.

Наличие или отсутствие прав у родителя на запись вложенных прав не влияет: `false` у реквизитов пишется и для
объектов, у которых в роли нет ни одного права. Влияния `independentRightsOfChildObjects` на пропуск прав не
обнаружено (роли УПП/УТ/HelpDesk с `true` подчиняются тем же правилам).

### Структура блока `<object>`

```xml
<object>
    <name>ТипОбъекта.ИмяОбъекта</name>
    <right>
        <name>ИмяПрава</name>
        <value>true</value>
    </right>
    <right>
        <name>ИмяПрава</name>
        <value>true</value>
        <restrictionByCondition>
            <condition>Текст условия RLS</condition>
        </restrictionByCondition>
    </right>
</object>
```

| Элемент | Обязательный | Описание |
|---------|:------------:|----------|
| `object/name` | да | Полное имя объекта метаданных (dot-нотация) |
| `right/name` | да | Имя права (см. таблицы ниже) |
| `right/value` | да | `true` или `false` |
| `right/restrictionByCondition` | нет | Ограничение на уровне записей (RLS). Их может быть несколько на одно право |
| `restrictionByCondition/field` | нет | Поле, на которое действует ограничение. Может повторяться; порядок — ordinal |
| `restrictionByCondition/condition` | да | Текст условия на языке шаблонов ограничений. Пустой (`<condition/>`) = доступ без ограничения |

Ограничения права — это список строк, как таблица «Ограничения доступа к данным» в редакторе
ролей. Строка **без** `<field>` действует на все прочие поля, строка с `<field>` — только на
перечисленные. Строка без полей идёт первой. Типовой приём — закрыть таблицу целиком, оставив
ссылочные поля доступными, чтобы ссылки на объект не рвались:

```xml
<right>
    <name>Read</name>
    <value>true</value>
    <restrictionByCondition>
        <condition>ГДЕ ЛОЖЬ</condition>
    </restrictionByCondition>
    <restrictionByCondition>
        <field>Ref</field>
        <field>Date</field>
        <field>Number</field>
        <condition/>
    </restrictionByCondition>
</right>
```

Стандартные реквизиты в `<field>` платформа пишет по-английски: `Ref`, `Code`, `Description`,
`Parent`, `Owner`, `Date`, `Number`, `DeletionMark`, `IsFolder`, `DataVersion`, `Posted`,
`Predefined`. Прикладные реквизиты — своими именами.

### Зависимые права

Платформа при загрузке доводит набор прав до замыкания: `Edit` тянет `Read`, `Update`, `View`;
интерактивные права — свой базовый набор; `View` у обработки и отчёта — `Use`. Запрет работает в
обратную сторону: `View=false` у реквизита тянет `Edit=false`. Файл, записанный без замыкания,
после первой же загрузки разойдётся с базой.

Права `Configuration` версионные: по данным upstream до формата 2.19 (платформа 8.3.26) любое из них взводило весь
блок `MainWindowMode*` и `AnalyticsSystemClient`, начиная с 2.19 — нет.

Что видно на 2.11 (проверено на выгрузках 2.11, 414 ролей). Ролей с узлом `Configuration.X` при
`setForNewObjects=false` — 197 (And 57, BUH 26, HelpDesk 34, УПП 69, УТ 11). **У всех 197** записаны все пять
`MainWindowMode*` и `AnalyticsSystemClient`, все со значением `true`; частичного блока нет ни в одной роли.
- В 178 ролях рядом есть другие права `Configuration` (`ThinClient`, `Output`, `SaveUserData` и т.п.).
- В 19 ролях (And 7, BUH 9, HelpDesk 3, например HelpDesk `БазовыеПрава`) узел `Configuration.X` состоит **только**
  из этих шести прав. Блок без других прав конфигурации на 2.11 возможен (что именно включили в конфигураторе, по
  выгрузке не установить).
- Роли без узла `Configuration.X` (And 86, BUH 84, HelpDesk 32, УПП 9, УТ 1) не имеют и блока: по правилу пропуска
  у них все права конфигурации = `false`.
- `ПолныеПрава` (`setForNewObjects=true`): в And, BUH и HelpDesk явно записаны `MainWindowMode*`=`true` и
  `false` у прочих прав, `AnalyticsSystemClient` отсутствует (= `true` по умолчанию); в УПП и УТ узла `Configuration.X` нет.

Для парсера 2.11: наличие любого права `Configuration` означает и полный блок `MainWindowMode*` +
`AnalyticsSystemClient` = `true`. Обратное утверждение upstream («любое право взводит блок») на 2.11 не
опровергнуто: роли, где есть права конфигурации без блока, нет. Как ведут себя 2.17–2.18 и что
изменилось в 2.19, по нашим выгрузкам проверить нельзя.

### Порядок узлов

Порядок `<right>` внутри `<object>` фиксирован для типа объекта, порядок самих `<object>` —
по uuid объекта метаданных (у вложенного — по uuid самого реквизита или команды). Платформа
нормализует и то, и другое при выгрузке; порядок дерева конфигурации тут ни при чём.

### Именование объектов (dot-нотация)

Объекты адресуются иерархически через точку:

```
ТипОбъекта.ИмяОбъекта[.ТипВложенного[.ИмяВложенного[...]]]
```

#### Верхний уровень — объекты метаданных

```
Catalog.Контрагенты
Document.РеализацияТоваровУслуг
InformationRegister.ЦеныНоменклатуры
DataProcessor.ЗагрузкаДанных
Report.АнализПродаж
Configuration.ИмяКонфигурации
```

#### Стандартные реквизиты

```
Catalog.Контрагенты.StandardAttribute.Code
Catalog.Контрагенты.StandardAttribute.Description
Catalog.Контрагенты.StandardAttribute.DeletionMark
Catalog.Контрагенты.StandardAttribute.Predefined
Catalog.Контрагенты.StandardAttribute.PredefinedDataName
Catalog.Контрагенты.StandardAttribute.Ref
Catalog.Контрагенты.StandardAttribute.IsFolder
Catalog.Контрагенты.StandardAttribute.Parent
Catalog.Контрагенты.StandardAttribute.Owner
Document.Реализация.StandardAttribute.Posted
Document.Реализация.StandardAttribute.Date
Document.Реализация.StandardAttribute.Number
```

#### Реквизиты

```
Catalog.Контрагенты.Attribute.ИНН
Document.Реализация.Attribute.Организация
```

#### Табличные части и их реквизиты

```
Document.Реализация.TabularSection.Товары
Document.Реализация.TabularSection.Товары.Attribute.Номенклатура
Document.Реализация.TabularSection.Товары.StandardAttribute.LineNumber
```

#### Стандартные табличные части (планы счетов и видов расчёта)

Три уровня вложенности: `<Тип>.<Имя>.StandardTabularSection.<ТЧ>.StandardAttribute.<Реквизит>`. Имена ТЧ и
реквизитов — английские, фиксированные. Проверено на выгрузках 2.11 (узлов `<object>`, сумма по ролям):

| Путь | Реквизиты `Z` | And | BUH | УПП |
|---|---|---|---|---|
| `ChartOfAccounts.X.StandardTabularSection.ExtDimensionTypes` | — | 4 | 5 | 5 |
| `ChartOfAccounts.X.StandardTabularSection.ExtDimensionTypes.StandardAttribute.Z` | `ExtDimensionType`, `LineNumber`, `Predefined`, `TurnoversOnly` | 16 | 20 | 20 |
| `ChartOfCalculationTypes.X.StandardTabularSection.Y` (`Y` = `BaseCalculationTypes`, `DisplacingCalculationTypes`, `LeadingCalculationTypes`) | — | — | 36 | 3 |
| `ChartOfCalculationTypes.X.StandardTabularSection.Y.StandardAttribute.Z` | `CalculationType`, `LineNumber`, `Predefined` | — | 108 | 9 |

```
ChartOfAccounts.Хозрасчетный.StandardTabularSection.ExtDimensionTypes.StandardAttribute.TurnoversOnly
ChartOfCalculationTypes.СреднийЗаработок.StandardTabularSection.BaseCalculationTypes.StandardAttribute.Predefined
```

Права — `View`, `Edit`; умолчание — `setForAttributesByDefault` (в выгрузках все такие права `false`).
У `Catalog`, `Document` и `ChartOfCharacteristicTypes` узлов `StandardTabularSection` в выгрузках 2.11 нет.

#### Измерения, ресурсы, реквизиты регистров

```
InformationRegister.Цены.Dimension.Номенклатура
InformationRegister.Цены.Resource.Цена
AccumulationRegister.Остатки.Attribute.ДатаОперации
AccountingRegister.Хозрасчетный.Dimension.Организация
```

#### Команды

```
Catalog.Контрагенты.Command.ОткрытьКарточку
DataProcessor.Обработка.Command.Выполнить
CommonCommand.УправлениеОборудованием
ChartOfCharacteristicTypes.ДополнительныеРеквизитыИСведения.Command.ЗначенияСвойстваОбъектов
FilterCriterion.ДокументыПоПроекту.Command.ДокументыПоПроекту
```

Команды ПВХ и критериев отбора адресуются так же, как у остальных объектов (`<Тип>.<Имя>.Command.<Команда>`, право
`View`). Проверено на выгрузках 2.11: `ChartOfCharacteristicTypes.*.Command.*` — 2, `FilterCriterion.*.Command.*` — 4
(обе — только HelpDesk), `ChartOfAccounts.*.Command.*` — 12 (BUH); все `View=true`.

#### Реквизиты адресации (бизнес-процессы/задачи)

```
Task.ЗадачаИсполнителя.AddressingAttribute.Исполнитель
Task.ЗадачаИсполнителя.AddressingAttribute.ОсновнойОбъектАдресации
```

#### Операции веб-сервисов

```
WebService.Exchange.Operation.GetIBParameters
HTTPService.ЭДО.URLTemplate.Документы.Method.POST
```

#### Вложенные подсистемы

```
Subsystem.Администрирование.Subsystem.Пользователи
```

---

## Полный каталог прав по типам объектов

### Права объектов верхнего уровня

#### Configuration

Права конфигурации в целом. Объект: `Configuration.ИмяКонфигурации`.

| Право | Описание |
|-------|----------|
| `Administration` | Администрирование |
| `DataAdministration` | Администрирование данных |
| `UpdateDataBaseConfiguration` | Обновление конфигурации БД |
| `ConfigurationExtensionsAdministration` | Администрирование расширений |
| `ActiveUsers` | Активные пользователи |
| `EventLog` | Журнал регистрации |
| `ExclusiveMode` | Монопольный режим |
| `ThinClient` | Тонкий клиент |
| `ThickClient` | Толстый клиент |
| `WebClient` | Веб-клиент |
| `MobileClient` | Мобильный клиент |
| `ExternalConnection` | Внешнее соединение |
| `Automation` | Automation (COM) |
| `Output` | Вывод (печать, сохранение, копирование) |
| `SaveUserData` | Сохранение данных пользователя |
| `TechnicalSpecialistMode` | Режим технического специалиста |
| `InteractiveOpenExtDataProcessors` | Интерактивное открытие внешних обработок |
| `InteractiveOpenExtReports` | Интерактивное открытие внешних отчётов |
| `AnalyticsSystemClient` | Клиент системы аналитики |
| `CollaborationSystemInfoBaseRegistration` | Регистрация ИБ в системе взаимодействия |
| `MainWindowModeNormal` | Режим обычного окна |
| `MainWindowModeWorkplace` | Режим рабочего места |
| `MainWindowModeEmbeddedWorkplace` | Режим встроенного рабочего места |
| `MainWindowModeFullscreenWorkplace` | Режим полноэкранного рабочего места |
| `MainWindowModeKiosk` | Режим киоска |

#### Catalog

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Insert` | Добавление |
| `Update` | Изменение |
| `Delete` | Удаление |
| `View` | Просмотр |
| `Edit` | Редактирование |
| `InputByString` | Ввод по строке |
| `InteractiveInsert` | Интерактивное добавление |
| `InteractiveSetDeletionMark` | Интерактивная пометка удаления |
| `InteractiveClearDeletionMark` | Интерактивное снятие пометки удаления |
| `InteractiveDelete` | Интерактивное удаление |
| `InteractiveDeleteMarked` | Интерактивное удаление помеченных |
| `InteractiveDeletePredefinedData` | Интерактивное удаление предопределённых |
| `InteractiveSetDeletionMarkPredefinedData` | Пометка удаления предопределённых |
| `InteractiveClearDeletionMarkPredefinedData` | Снятие пометки удаления предопределённых |
| `InteractiveDeleteMarkedPredefinedData` | Удаление помеченных предопределённых |
| `ReadDataHistory` | Чтение истории данных |
| `ViewDataHistory` | Просмотр истории данных |
| `UpdateDataHistory` | Обновление истории данных |
| `UpdateDataHistoryOfMissingData` | Обновление истории отсутствующих данных |
| `ReadDataHistoryOfMissingData` | Чтение истории отсутствующих данных |
| `UpdateDataHistorySettings` | Обновление настроек истории данных |
| `UpdateDataHistoryVersionComment` | Обновление комментария версии |
| `EditDataHistoryVersionComment` | Редактирование комментария версии |
| `SwitchToDataHistoryVersion` | Переход к версии истории данных |

#### Document

Все права Catalog (кроме предопределённых) плюс:

| Право | Описание |
|-------|----------|
| `Posting` | Проведение |
| `UndoPosting` | Отмена проведения |
| `InteractivePosting` | Интерактивное проведение |
| `InteractivePostingRegular` | Интерактивное проведение (неоперативное) |
| `InteractiveUndoPosting` | Интерактивная отмена проведения |
| `InteractiveChangeOfPosted` | Интерактивное изменение проведённых |

#### InformationRegister

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Update` | Изменение |
| `View` | Просмотр |
| `Edit` | Редактирование |
| `TotalsControl` | Управление итогами (для периодических) |
| `ReadDataHistory` | Чтение истории данных |
| `ViewDataHistory` | Просмотр истории данных |
| `UpdateDataHistory` | Обновление истории данных |
| `UpdateDataHistoryOfMissingData` | Обновление истории отсутствующих данных |
| `ReadDataHistoryOfMissingData` | Чтение истории отсутствующих данных |
| `UpdateDataHistorySettings` | Настройки истории данных |
| `UpdateDataHistoryVersionComment` | Обновление комментария версии |
| `EditDataHistoryVersionComment` | Редактирование комментария версии |
| `SwitchToDataHistoryVersion` | Переход к версии |

#### AccumulationRegister

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Update` | Изменение |
| `View` | Просмотр |
| `Edit` | Редактирование |
| `TotalsControl` | Управление итогами |

#### AccountingRegister

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Update` | Изменение |
| `View` | Просмотр |
| `Edit` | Редактирование |
| `TotalsControl` | Управление итогами |

#### CalculationRegister

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Update` | Изменение |
| `View` | Просмотр |
| `Edit` | Редактирование |

#### Constant

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Update` | Изменение |
| `View` | Просмотр |
| `Edit` | Редактирование |
| `ReadDataHistory` | Чтение истории данных |
| `ViewDataHistory` | Просмотр истории данных |
| `UpdateDataHistory` | Обновление истории данных |
| `UpdateDataHistorySettings` | Настройки истории данных |
| `UpdateDataHistoryVersionComment` | Обновление комментария версии |
| `EditDataHistoryVersionComment` | Редактирование комментария версии |
| `SwitchToDataHistoryVersion` | Переход к версии |

#### ChartOfAccounts

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Insert` | Добавление |
| `Update` | Изменение |
| `Delete` | Удаление |
| `View` | Просмотр |
| `Edit` | Редактирование |
| `InputByString` | Ввод по строке |
| `InteractiveInsert` | Интерактивное добавление |
| `InteractiveSetDeletionMark` | Пометка удаления |
| `InteractiveClearDeletionMark` | Снятие пометки удаления |
| `InteractiveDelete` | Интерактивное удаление |
| `InteractiveDeletePredefinedData` | Удаление предопределённых |
| `InteractiveSetDeletionMarkPredefinedData` | Пометка удаления предопределённых |
| `InteractiveClearDeletionMarkPredefinedData` | Снятие пометки удаления предопределённых |
| `InteractiveDeleteMarkedPredefinedData` | Удаление помеченных предопределённых |
| `ReadDataHistory` | Чтение истории данных |
| `ReadDataHistoryOfMissingData` | Чтение истории отсутствующих данных |
| `UpdateDataHistory` | Обновление истории данных |
| `UpdateDataHistoryOfMissingData` | Обновление истории отсутствующих данных |
| `UpdateDataHistorySettings` | Настройки истории данных |
| `UpdateDataHistoryVersionComment` | Обновление комментария версии |
| `InteractiveDeleteMarked` | Интерактивное удаление помеченных |
| `ViewDataHistory` | Просмотр истории данных |
| `EditDataHistoryVersionComment` | Редактирование комментария версии |
| `SwitchToDataHistoryVersion` | Переход к версии |

#### ChartOfCharacteristicTypes

Аналогично ChartOfAccounts, плюс:

| Право | Описание |
|-------|----------|
| `InteractiveDeleteMarked` | Интерактивное удаление помеченных |
| `EditDataHistoryVersionComment` | Редактирование комментария версии |
| `SwitchToDataHistoryVersion` | Переход к версии |
| `ViewDataHistory` | Просмотр истории данных |

#### ChartOfCalculationTypes

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Insert` | Добавление |
| `Update` | Изменение |
| `Delete` | Удаление |
| `View` | Просмотр |
| `Edit` | Редактирование |
| `InputByString` | Ввод по строке |
| `InteractiveInsert` | Интерактивное добавление |
| `InteractiveSetDeletionMark` | Пометка удаления |
| `InteractiveClearDeletionMark` | Снятие пометки удаления |
| `InteractiveDelete` | Интерактивное удаление |
| `InteractiveDeletePredefinedData` | Удаление предопределённых |
| `InteractiveSetDeletionMarkPredefinedData` | Пометка удаления предопределённых |
| `InteractiveClearDeletionMarkPredefinedData` | Снятие пометки предопределённых |
| `InteractiveDeleteMarkedPredefinedData` | Удаление помеченных предопределённых |
| `InteractiveDeleteMarked` | Интерактивное удаление помеченных |
| `ReadDataHistory` | Чтение истории данных |
| `ReadDataHistoryOfMissingData` | Чтение истории отсутствующих данных |
| `UpdateDataHistory` | Обновление истории данных |
| `UpdateDataHistoryOfMissingData` | Обновление истории отсутствующих данных |
| `UpdateDataHistorySettings` | Настройки истории данных |
| `UpdateDataHistoryVersionComment` | Обновление комментария версии |
| `ViewDataHistory` | Просмотр истории данных |
| `EditDataHistoryVersionComment` | Редактирование комментария версии |
| `SwitchToDataHistoryVersion` | Переход к версии |

#### ExchangePlan

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Insert` | Добавление |
| `Update` | Изменение |
| `Delete` | Удаление |
| `View` | Просмотр |
| `Edit` | Редактирование |
| `InputByString` | Ввод по строке |
| `InteractiveInsert` | Интерактивное добавление |
| `InteractiveSetDeletionMark` | Пометка удаления |
| `InteractiveClearDeletionMark` | Снятие пометки удаления |
| `InteractiveDelete` | Интерактивное удаление |
| `InteractiveDeleteMarked` | Удаление помеченных |
| `ReadDataHistory` | Чтение истории данных |
| `ViewDataHistory` | Просмотр истории данных |
| `UpdateDataHistory` | Обновление истории данных |
| `ReadDataHistoryOfMissingData` | Чтение истории отсутствующих |
| `UpdateDataHistoryOfMissingData` | Обновление истории отсутствующих |
| `UpdateDataHistorySettings` | Настройки истории данных |
| `UpdateDataHistoryVersionComment` | Обновление комментария версии |
| `EditDataHistoryVersionComment` | Редактирование комментария версии |
| `SwitchToDataHistoryVersion` | Переход к версии |

#### BusinessProcess

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Insert` | Добавление |
| `Update` | Изменение |
| `Delete` | Удаление |
| `View` | Просмотр |
| `Edit` | Редактирование |
| `InputByString` | Ввод по строке |
| `Start` | Старт |
| `InteractiveInsert` | Интерактивное добавление |
| `InteractiveSetDeletionMark` | Пометка удаления |
| `InteractiveClearDeletionMark` | Снятие пометки удаления |
| `InteractiveDelete` | Интерактивное удаление |
| `InteractiveActivate` | Интерактивная активация |
| `InteractiveStart` | Интерактивный старт |

#### Task

| Право | Описание |
|-------|----------|
| `Read` | Чтение |
| `Insert` | Добавление |
| `Update` | Изменение |
| `Delete` | Удаление |
| `View` | Просмотр |
| `Edit` | Редактирование |
| `InputByString` | Ввод по строке |
| `Execute` | Выполнение |
| `InteractiveInsert` | Интерактивное добавление |
| `InteractiveSetDeletionMark` | Пометка удаления |
| `InteractiveClearDeletionMark` | Снятие пометки удаления |
| `InteractiveDelete` | Интерактивное удаление |
| `InteractiveActivate` | Интерактивная активация |
| `InteractiveExecute` | Интерактивное выполнение |

#### Простые типы (одно-два права)

| Тип объекта | Права |
|-------------|-------|
| `DataProcessor` | Use, View |
| `Report` | Use, View |
| `CommonForm` | View |
| `CommonCommand` | View |
| `Subsystem` | View |
| `FilterCriterion` | View |
| `DocumentJournal` | Read, View |
| `Sequence` | Read, Update |
| `WebService` | Use |
| `HTTPService` | Use |
| `IntegrationService` | Use |
| `SessionParameter` | Get, Set |
| `CommonAttribute` | View, Edit |
| `Interface` (интерфейс 8.2, обычное приложение) | Use |

`Interface.<Имя>` — проверено на выгрузках 2.11: 65 узлов (УПП 36, УТ 26, And 3), во всех 65 единственное право —
`Use` со значением `true` (например, `Interface.БухгалтерскийИНалоговыйУчет`). В BUH и HelpDesk интерфейсов 8.2 нет.
Умолчание — `setForNewObjects`, поэтому `false` в ролях с `setForNewObjects=false` не пишется.

#### ExternalDataSource

Источник ошибки в прежних редакциях спецификации: внешние источники данных права **имеют** —
узел «Внешние источники данных» есть в дереве редактора ролей. Значения ниже сняты с выгрузки
роли со всеми проставленными правами (8.3.25).

| Объект | Права |
|--------|-------|
| `ExternalDataSource.И` | Use, Administration, StandardAuthenticationChange, SessionStandardAuthenticationChange, SessionOSAuthenticationChange |
| `ExternalDataSource.И.Table.Т` | Read, Insert, Update, Delete, View, Edit, InputByString, InteractiveInsert, InteractiveDelete |
| `ExternalDataSource.И.Table.Т.Field.П` | View, Edit |
| `ExternalDataSource.И.Cube.К` | Read, View |
| `ExternalDataSource.И.Cube.К.Dimension.И` | View |
| `ExternalDataSource.И.Cube.К.Resource.Р` | View |
| `ExternalDataSource.И.Cube.К.DimensionTable.Т` | Read, View |
| `ExternalDataSource.И.Cube.К.DimensionTable.Т.Field.П` | View, Edit |
| `ExternalDataSource.И.Function.Ф` | Use, View |
| `…Table.Т.Command.К`, `…Cube.К.Command.К`, `…DimensionTable.Т.Command.К` | View |

#### Типы объектов БЕЗ прав в ролях

Следующие типы не фигурируют в Rights.xml — в дереве редактора ролей их нет:

- `Enum` (перечисления) — блок прав на перечисление приводит к зависанию загрузки
  конфигурации в информационную базу: конфигуратор не завершается и не выдаёт сообщений
- `CommonModule`
- `DefinedType`
- `CommonPicture`
- `CommonTemplate`
- `Language`
- `FunctionalOption`, `FunctionalOptionsParameter`
- `EventSubscription`
- `ScheduledJob`
- `StyleItem`, `Style`
- `SettingsStorage`
- `XDTOPackage`
- `WSReference`
- `DocumentNumerator`

---

### Права вложенных объектов

Права можно задавать не только на уровне объекта, но и на уровне его составных частей.

#### Реквизиты и стандартные реквизиты

Доступные права: `View`, `Edit`

```xml
<object>
    <name>Catalog.Контрагенты.StandardAttribute.PredefinedDataName</name>
    <right>
        <name>View</name>
        <value>false</value>
    </right>
    <right>
        <name>Edit</name>
        <value>false</value>
    </right>
</object>
```

Применимо к:
- `*.StandardAttribute.*` — стандартные реквизиты
- `*.Attribute.*` — реквизиты
- `*.TabularSection.*` — табличные части (целиком)
- `*.TabularSection.*.Attribute.*` — реквизиты табличных частей
- `*.TabularSection.*.StandardAttribute.*` — стандартные реквизиты табличных частей

#### Измерения, ресурсы регистров

Доступные права: `View`, `Edit`

```xml
<object>
    <name>InformationRegister.Цены.Dimension.Номенклатура</name>
    <right>
        <name>Edit</name>
        <value>false</value>
    </right>
</object>
```

Применимо к:
- `*Register.*.Dimension.*`
- `*Register.*.Resource.*`
- `*Register.*.Attribute.*`

#### Команды

Доступные права: `View`

```xml
<object>
    <name>Catalog.Контрагенты.Command.ОткрытьКарточку</name>
    <right>
        <name>View</name>
        <value>false</value>
    </right>
</object>
```

Применимо к:
- `*.Command.*` — команды любого объекта

#### Реквизиты адресации (Task)

Доступные права: `View`, `Edit`

```xml
<object>
    <name>Task.ЗадачаИсполнителя.AddressingAttribute.Исполнитель</name>
    <right>
        <name>View</name>
        <value>true</value>
    </right>
</object>
```

#### Полная таблица: вложенные объекты и их права

| Тип вложенного | Родители | Права |
|----------------|----------|-------|
| `StandardAttribute` | Catalog, Document, ExchangePlan, ChartOf*, Task, BusinessProcess, *Register, DocumentJournal | View, Edit |
| `Attribute` | Catalog, Document, ExchangePlan, ChartOf*, Task, BusinessProcess, *Register, DataProcessor, Report | View, Edit |
| `TabularSection` | Catalog, Document, ExchangePlan, ChartOf*, Task, BusinessProcess, DataProcessor, Report | View, Edit |
| `TabularSection.*.Attribute` | (все с TabularSection) | View, Edit |
| `Dimension` | InformationRegister, AccumulationRegister, AccountingRegister | View, Edit |
| `Resource` | InformationRegister, AccumulationRegister, AccountingRegister | View, Edit |
| `Command` | Catalog, Document, DataProcessor, Report, *Register, DocumentJournal, ExchangePlan, BusinessProcess, Task, ChartOfAccounts, ChartOfCharacteristicTypes, FilterCriterion, ExternalDataSource (Table/Cube/DimensionTable) | View |
| `AddressingAttribute` | Task, BusinessProcess | View, Edit |
| `StandardTabularSection` | Catalog, Document, ChartOf* (в выгрузках 2.11 — только ChartOfAccounts и ChartOfCalculationTypes) | View, Edit |
| `StandardTabularSection.*.StandardAttribute` | ChartOfAccounts (`ExtDimensionTypes`), ChartOfCalculationTypes (`Base`/`Displacing`/`LeadingCalculationTypes`) | View, Edit |
| `AccountingFlag`, `ExtDimensionAccountingFlag` | ChartOfAccounts | View, Edit |
| `Subsystem` | Subsystem (вложенная) | View |
| `Operation` | WebService | Use |
| `URLTemplate.*.Method` | HTTPService | Use |
| `IntegrationServiceChannel` | IntegrationService | Use |
| `Recalculation` | CalculationRegister | Read, Update |
| `Column` (графа журнала) | — | прав не имеет |
| `Table`, `Cube`, `Function`, `Field`, `DimensionTable` | только ExternalDataSource | см. раздел ExternalDataSource |

Виды, встречающиеся в выгрузках типовых конфигураций, сверены с корпусом
(`acc`, `erp`, `ut`, `unf` — ~2750 ролей); внешние источники данных — с выгрузкой роли,
где права проставлены по всему дереву.

---

## Ограничения на уровне записей (RLS)

### Структура

```xml
<right>
    <name>Read</name>
    <value>true</value>
    <restrictionByCondition>
        <condition>Текст условия</condition>
    </restrictionByCondition>
</right>
```

RLS добавляется внутрь `<right>` как дочерний элемент `<restrictionByCondition>`. Условие содержит текст на языке шаблонов ограничений 1С.

### Типичная структура условия

> **Зависит от версии БСП.** Текст условия — не формат платформы, а соглашение библиотеки (БСП) или самой
> конфигурации. Пример ниже — схема БСП 2.x/3.x с универсальным ограничением (из выгрузок 2.11 так устроена
> только BUH: `ОграничениеДоступаНаУровнеЗаписейУниверсально` встречается в 38 ролях). Конфигурации на старой
> БСП и не на БСП пишут условия иначе — см. «Условия в выгрузках 2.11». Парсер не должен опираться на конкретные имена
> макросов.

```
#Если &ОграничениеДоступаНаУровнеЗаписейУниверсально #Тогда
#ДляОбъекта("")
#Иначе
#ПоЗначениям("Документ.Реализация", "", "",
"Организации", "Организация",
"","",
...)
#КонецЕсли
```

Используются препроцессорные директивы (`#Если`, `#Тогда`, `#Иначе`, `#КонецЕсли`) и макросы шаблонов (`#ДляОбъекта`, `#ПоЗначениям`, `#ДляРегистра`, `#ПоЗначениямИНаборамРасширенный`).

XML-кодирование: `&` → `&amp;` в тексте условия.

### Условия в выгрузках 2.11

Проверено на выгрузках 2.11. Счёт — по блокам `restrictionByCondition`, в которых встречается вызов `#Имя(`
(один блок может вызывать несколько шаблонов). Всего блоков: УПП 5009, BUH 927, УТ 649, And 282, HelpDesk 74.

| Выгрузка | Шаблоны, вызываемые из условий (блоков) | Особенности |
|---|---|---|
| BUH (БСП 2.x/3.x) | `#ПоЗначениям(` 770, `#ДляОбъекта(` 604, `#ДляРегистра(` 317, `#ПоЗначениямРасширенный(` 113, `#ПоЗначениямИНаборамРасширенный(` 6, `#ПоНаборамЗначений(` 6 | Обёртка `#Если &ОграничениеДоступаНаУровнеЗаписейУниверсально #Тогда … #Иначе … #КонецЕсли`; без вызова шаблона — 5 блоков |
| УПП (собственная схема, не БСП) | `#Организация(` 467, `#Организация_Запись(` 340, `#КонтрагентОрганизацияПодразделение(` 226, `#Склад(` 125, `#Подразделение(` 81, `#Склад_Запись(` 82 — всего 76 имён шаблонов по видам доступа (`Контрагент*`, `Организация*`, `Подразделение*`, `ФизЛицо*`, `Проект`…) | Пара шаблонов на вид доступа: `<Вид>` для чтения и `<Вид>_Запись` для изменения. 1518 блоков без вызова: 673 — `#Если &ИспользоватьОграничениеПо… #Тогда ТекущаяТаблица ИЗ #ТекущаяТаблица …`, 115 — `где ЛОЖЬ`, остальное — текст запроса; пустых `<condition/>` — 459 |
| УТ (собственная схема) | `#ОрганизацияВШапкеКонтрагентВШапке(` 54 (+ `_Запись` 90), `#КонтрагентВШапке(` 25 (+ 29), `#ОрганизацияВШапке(` 20 (+ 26), `#КонтрагентВТабличнойЧасти(` 3 (+ 6), `#ТаблицаОсновогоВидаОбъектаДоступа(` 3 (+ 6) | Вызов без скобок: `#ДоступКЖурналам`, `#СвойстваИКатегории`, `#СвойстваИКатегории_Запись`. 278 блоков — `ГДЕ Ложь` |
| And (БСП) | `#ПоЗначениям(` 97, `#ПоЗначениямРасширенный(` 64, `#ПоЗначениямИНаборамРасширенный(` 6 | 113 блоков — **обычный текст запроса без шаблонов**: `ГДЕ Пользователь = &ТекущийПользователь` (23) или `<Таблица> ИЗ … ВНУТРЕННЕЕ СОЕДИНЕНИЕ (ВЫБРАТЬ …) …` / `<Таблица> ГДЕ <Таблица>.Сотрудник В (ВЫБРАТЬ …)` (собственные объекты `Анд_*`) |
| HelpDesk (БСП + свои шаблоны) | `#ПоЗначениямИНаборамРасширенный(` 13, `#ПоЗначениям(` 9 | Вызов без скобок: `#ОграничениеДобавленияИзмененияУдаления` (18), `#ОграничениеЧтенияОбъектов` (11); 21 блок — `ГДЕ Пользователь = &ТекущийВнешнийПользователь` |

Выводы для парсера:
- условие — произвольный текст; распознавать по нему можно только вызовы `#Имя(…)` или `#Имя` и директивы
  `#Если/#Тогда/#Иначе/#КонецЕсли`;
- имя шаблона ищется среди `restrictionTemplate` **той же роли** (у каждой роли свой набор, см. ниже), а не в
  справочнике БСП. Сравнение — **без учёта регистра**: в УПП условия вызывают `#ФизлицоВШапке(`, а шаблон роли
  называется `ФизЛицоВШапке` (102 таких вызова). С учётом этого все вызовы в 5 выгрузках находят шаблон своей роли;
- `#ТекущаяТаблица` (УПП) — подстановка имени таблицы, а не шаблон.

### Применимость

RLS применяется к правам `Read`, `Update`, `Insert`, `Delete` объектов данных (Catalog, Document, Register и др.). Не применяется к интерактивным правам и правам конфигурации.

---

## Шаблоны ограничений (restrictionTemplate)

Располагаются в конце файла Rights.xml, после всех блоков `<object>`.

```xml
<restrictionTemplate>
    <name>ИмяШаблона(Параметр1, Параметр2, ...)</name>
    <condition>
// Комментарий с описанием параметров
// ...
Текст шаблона на языке запросов 1С
    </condition>
</restrictionTemplate>
```

### Типичные шаблоны

> **Зависит от версии БСП.** Таблица ниже — шаблоны БСП. Набор `restrictionTemplate` хранится в каждой роли
> отдельно, его состав определяет конфигурация. Проверено на выгрузках 2.11 (сколько ролей определяют шаблон):
> - BUH: `ПоЗначениям` 40, `ДляОбъекта` 33, `ПоЗначениямРасширенный` 31, `ДляРегистра` 30, `ПоНаборамЗначений` 10,
>   `ПоЗначениямИНаборамРасширенный` 3;
> - And: `ПоЗначениям` 21, `ПоЗначениямРасширенный` 11, `ПоЗначениямИНаборамРасширенный` 2, `ПоНаборамЗначений` 1;
> - HelpDesk: БСП (`ПоЗначениям` 7, `ПоЗначениямИНаборамРасширенный` 6, …) и свои `ОграничениеЧтенияОбъектов` 8,
>   `ОграничениеДобавленияИзмененияУдаления` 7, `ОграничениеЧтенияРегистров` 4;
> - УПП: пары `<Вид>` / `<Вид>_Запись` по видам доступа: `Организация` 39/39, `Склад` 35/33, `Подразделение` 35/34,
>   `КонтрагентОрганизация` 34/34, … (около 30 ролей на шаблон); шаблонов БСП нет;
> - УТ: `ОрганизацияВШапке`, `КонтрагентВШапке`, `ОрганизацияВШапкеКонтрагентВШапке`, `СвойстваИКатегории`,
>   `ДоступКЖурналам` и др. — по 1–2 роли (`МенеджерПоПродажам`, `Пользователь`).

| Шаблон | Описание |
|--------|----------|
| `ДляОбъекта(Модификатор)` | Ограничение для ссылочных объектов (документы, справочники) |
| `ПоЗначениям(Таблица, -, Модификатор, В1,П1, ...)` | Ограничение по значениям видов доступа |
| `ДляРегистра(Регистр, Поле1, ..., Поле5)` | Ограничение для регистров |
| `ПоЗначениямИНаборамРасширенный(...)` | Расширенное ограничение по наборам и значениям |

Шаблоны определяются в роли и вызываются из `<condition>` блоков RLS через макросы `#ИмяШаблона(...)`.

---

## Примеры

### Минимальная роль (без прав)

**Roles/МояРоль.xml:**
```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses" xmlns:v8="http://v8.1c.ru/8.1/data/core"
        xmlns:xr="http://v8.1c.ru/8.3/xcf/readable" xmlns:xs="http://www.w3.org/2001/XMLSchema"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.17">
    <Role uuid="00000000-0000-0000-0000-000000000001">
        <Properties>
            <Name>МояРоль</Name>
            <Synonym>
                <v8:item>
                    <v8:lang>ru</v8:lang>
                    <v8:content>Моя роль</v8:content>
                </v8:item>
            </Synonym>
            <Comment/>
        </Properties>
    </Role>
</MetaDataObject>
```

**Roles/МояРоль/Ext/Rights.xml:**
```xml
<?xml version="1.0" encoding="UTF-8"?>
<Rights xmlns="http://v8.1c.ru/8.2/roles" xmlns:xs="http://www.w3.org/2001/XMLSchema"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
        xsi:type="Rights" version="2.17">
    <setForNewObjects>false</setForNewObjects>
    <setForAttributesByDefault>true</setForAttributesByDefault>
    <independentRightsOfChildObjects>false</independentRightsOfChildObjects>
</Rights>
```

### Роль для регламентного задания

Типичный набор прав для фонового задания, работающего со справочниками и регистрами:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Rights xmlns="http://v8.1c.ru/8.2/roles" xmlns:xs="http://www.w3.org/2001/XMLSchema"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
        xsi:type="Rights" version="2.17">
    <setForNewObjects>false</setForNewObjects>
    <setForAttributesByDefault>true</setForAttributesByDefault>
    <independentRightsOfChildObjects>false</independentRightsOfChildObjects>
    <object>
        <name>Catalog.Номенклатура</name>
        <right>
            <name>Read</name>
            <value>true</value>
        </right>
    </object>
    <object>
        <name>Catalog.Контрагенты</name>
        <right>
            <name>Read</name>
            <value>true</value>
        </right>
    </object>
    <object>
        <name>InformationRegister.ЦеныНоменклатуры</name>
        <right>
            <name>Read</name>
            <value>true</value>
        </right>
        <right>
            <name>Update</name>
            <value>true</value>
        </right>
    </object>
    <object>
        <name>DataProcessor.ОбновлениеЦен</name>
        <right>
            <name>Use</name>
            <value>true</value>
        </right>
    </object>
</Rights>
```

### Роль с запретом редактирования полей

```xml
<object>
    <name>Document.РеализацияТоваровУслуг</name>
    <right>
        <name>Read</name>
        <value>true</value>
    </right>
    <right>
        <name>View</name>
        <value>true</value>
    </right>
</object>
<object>
    <name>Document.РеализацияТоваровУслуг.StandardAttribute.Posted</name>
    <right>
        <name>Edit</name>
        <value>false</value>
    </right>
</object>
<object>
    <name>Document.РеализацияТоваровУслуг.StandardAttribute.DeletionMark</name>
    <right>
        <name>Edit</name>
        <value>false</value>
    </right>
</object>
```

---

## Версии формата

| Платформа | version (метаданные) | version (Rights.xml) | Изменения |
|-----------|:--------------------:|:--------------------:|-----------|
| 8.3.18 | 2.11 | 2.11 | Проверено на 5 выгрузках (414 ролей): структура та же; права со значением по умолчанию уже опускаются |
| 8.3.24 | 2.17 | 2.17 | Базовая (нижняя граница диапазона upstream) |
| 8.3.25 | 2.18 | 2.18 | Только номер версии |
| 8.3.26 | 2.19 | 2.19 | По данным upstream — пропуск права, совпадающего с `setForNewObjects` (см. ниже: на 2.11 это уже так) |
| 8.3.27 | 2.20 | 2.20 | Только номер версии |
| 8.5.1 | 2.21 | 2.21 | Только номер версии |

Полная лестница платформа → версия формата, включая ступени ниже проверенного диапазона, — [1c-configuration-spec.md §7.1](1c-configuration-spec.md#71-лестница-версий).

Upstream (проверенный диапазон 2.17–2.21) относит к `2.19` правило «платформа **опускает право, значение которого совпадает с `<setForNewObjects>`**». На выгрузках 2.11 (8.3.18) это правило уже действует, причём для реквизитоподобных вложенных узлов умолчанием служит `setForAttributesByDefault` — см. «Пропуск прав со значением по умолчанию». Что именно поменялось в 2.19, по нашим данным установить нельзя (выгрузок 2.17–2.19 нет); парсер должен достраивать умолчания для **любой** версии. Возможности не удалялись: право отсутствует в выгрузке, но действует по умолчанию роли. Структура файла не менялась.

Namespace Rights.xml (`http://v8.1c.ru/8.2/roles`) и namespace метаданных (`http://v8.1c.ru/8.3/MDClasses`) не менялись.
