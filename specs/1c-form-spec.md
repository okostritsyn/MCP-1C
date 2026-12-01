# 1C Form.xml Format Specification

Спецификация формата управляемых форм 1С:Предприятие 8.3 (version 2.17).
Составлена на основе анализа 7723 форм конфигурации «Бухгалтерия предприятия 3.0.180».

---

## 0. Файловая структура и регистрация

### Файлы формы

Каждая форма объекта конфигурации состоит из 3 файлов:

```
<Объект>/Forms/
  ИмяФормы.xml                  ← метаданные (UUID, имя, синоним, FormType)
  ИмяФормы/
    Ext/
      Form.xml                   ← определение формы (описано в разделах 1–17)
      Form/
        Module.bsl               ← модуль формы (1С-код)
```

Общие формы (CommonForm) — аналогично, но на верхнем уровне конфигурации:

```
CommonForms/
  ИмяФормы.xml                  ← метаданные (тег <CommonForm>)
  ИмяФормы/
    Ext/
      Form.xml
      Form/
        Module.bsl
```

Отклонения от этой схемы (проверено на выгрузках 2.11, 4343 управляемые формы):

- **`Module.bsl` может отсутствовать** — у формы без кода нет ни файла, ни каталога `Ext/Form/` (643 формы: BUH 227, And 180, УПП 172, HelpDesk 62). Парсер не должен считать это ошибкой.
- **Справка формы** — рядом с `Form.xml` лежат `Ext/Help.xml` (корень `<Help xmlns="http://v8.1c.ru/8.3/xcf/extrnprops">` со списком `<Page>ru</Page>`…) и каталог `Ext/Help/` со страницами `<язык>.html` (815 форм). Формат — [1c-help-spec.md](1c-help-spec.md).
- **Встроенные картинки элементов** — `Ext/Form/Items/<ИмяЭлемента>/<Свойство>.<ext>` (`Picture.png`, `ValuesPicture.png`, `RowsPicture.png`, `HeaderPicture.png`, `ChoiceButtonPicture.bmp`; встречены `.png`, `.gif`, `.bmp`). В `Form.xml` на такой файл ссылается `<xr:Abs>Picture.png</xr:Abs>` вместо `<xr:Ref>` (см. §12).

```
ИмяФормы/Ext/
  Form.xml
  Help.xml                       ← необязательный
  Help/ru.html                   ← необязательный
  Form/
    Module.bsl                   ← необязательный
    Items/<Элемент>/Picture.png  ← необязательный
```

### Метаданные формы — шаблон

#### Форма объекта (Document, Catalog, DataProcessor, Report, ...)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses"
		xmlns:app="http://v8.1c.ru/8.2/managed-application/core"
		xmlns:v8="http://v8.1c.ru/8.1/data/core"
		xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
		xmlns:xs="http://www.w3.org/2001/XMLSchema"
		xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
		version="2.17">
	<Form uuid="XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX">
		<Properties>
			<Name>ИмяФормы</Name>
			<Synonym>
				<v8:item>
					<v8:lang>ru</v8:lang>
					<v8:content>Отображаемое имя</v8:content>
				</v8:item>
			</Synonym>
			<Comment/>
			<FormType>Managed</FormType>
			<IncludeHelpInContents>false</IncludeHelpInContents>
			<UsePurposes>
				<v8:Value xsi:type="app:ApplicationUsePurpose">PlatformApplication</v8:Value>
				<v8:Value xsi:type="app:ApplicationUsePurpose">MobilePlatformApplication</v8:Value>
			</UsePurposes>
		</Properties>
	</Form>
</MetaDataObject>
```

#### CommonForm

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses"
		xmlns:app="http://v8.1c.ru/8.2/managed-application/core"
		xmlns:v8="http://v8.1c.ru/8.1/data/core"
		xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
		xmlns:xs="http://www.w3.org/2001/XMLSchema"
		xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
		version="2.17">
	<CommonForm uuid="XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX">
		<Properties>
			<Name>ИмяФормы</Name>
			<Synonym>
				<v8:item>
					<v8:lang>ru</v8:lang>
					<v8:content>Отображаемое имя</v8:content>
				</v8:item>
			</Synonym>
			<Comment/>
			<FormType>Managed</FormType>
			<IncludeHelpInContents>false</IncludeHelpInContents>
			<UseStandardCommands>false</UseStandardCommands>
			<ExtendedPresentation/>
			<Explanation/>
			<UsePurposes>
				<v8:Value xsi:type="app:ApplicationUsePurpose">PlatformApplication</v8:Value>
				<v8:Value xsi:type="app:ApplicationUsePurpose">MobilePlatformApplication</v8:Value>
			</UsePurposes>
		</Properties>
	</CommonForm>
</MetaDataObject>
```

### Регистрация формы

#### В ChildObjects родительского объекта

```xml
<!-- В файле Documents/АвансовыйОтчет.xml (или Catalogs/Контрагенты.xml и т.д.) -->
<ChildObjects>
	<Form>ФормаДокумента</Form>
	<Form>ФормаСписка</Form>
	...
</ChildObjects>
```

CommonForms регистрируются в `Configuration.xml`:

```xml
<ChildObjects>
	<CommonForm>ИмяФормы</CommonForm>
	...
</ChildObjects>
```

#### DefaultForm в Properties родительского объекта

Формат значения: `ТипОбъекта.ИмяОбъекта.Form.ИмяФормы`

```xml
<Properties>
	<DefaultObjectForm>Document.АвансовыйОтчет.Form.ФормаДокумента</DefaultObjectForm>
	<DefaultListForm>Document.АвансовыйОтчет.Form.ФормаСписка</DefaultListForm>
	<DefaultChoiceForm>Document.АвансовыйОтчет.Form.ФормаВыбора</DefaultChoiceForm>
</Properties>
```

#### Свойства DefaultForm по типам объектов

| Тип объекта | Свойства DefaultForm |
|-------------|---------------------|
| Document | DefaultObjectForm, DefaultListForm, DefaultChoiceForm |
| Catalog | DefaultObjectForm, DefaultFolderForm, DefaultListForm, DefaultChoiceForm, DefaultFolderChoiceForm |
| ChartOfCharacteristicTypes | DefaultObjectForm, DefaultFolderForm, DefaultListForm, DefaultChoiceForm, DefaultFolderChoiceForm |
| ChartOfAccounts | DefaultObjectForm, DefaultListForm, DefaultChoiceForm |
| ChartOfCalculationTypes | DefaultObjectForm, DefaultListForm, DefaultChoiceForm |
| DataProcessor | DefaultForm |
| Report | DefaultForm |
| ExternalDataProcessor | DefaultForm |
| ExternalReport | DefaultForm |
| InformationRegister | DefaultRecordForm, DefaultListForm |
| AccumulationRegister | DefaultListForm |
| AccountingRegister | DefaultListForm |
| CalculationRegister | DefaultListForm |
| DocumentJournal | DefaultForm |
| Enum | DefaultListForm, DefaultChoiceForm |
| FilterCriterion | DefaultForm |
| SettingsStorage | DefaultSaveForm, DefaultLoadForm |
| ExchangePlan | DefaultObjectForm, DefaultListForm, DefaultChoiceForm |
| BusinessProcess | DefaultObjectForm, DefaultListForm, DefaultChoiceForm |
| Task | DefaultObjectForm, DefaultListForm, DefaultChoiceForm |
| Constant | DefaultForm — но собственных форм у константы нет, свойство указывает на общую форму |
| Table | DefaultObjectForm, DefaultRecordForm, DefaultListForm, DefaultChoiceForm |
| CommonForm | — (регистрируется в Configuration.xml, нет DefaultForm) |

> Report.DefaultForm может указывать на общую форму: `CommonForm.ФормаОтчета`.

#### Главный реквизит формы по назначению

Главный реквизит (`<MainAttribute>true</MainAttribute>`) задаёт вид формы. `{Имя}` — имя объекта.

| Назначение | Свойство объекта | Главный реквизит | Для каких типов |
|------------|------------------|------------------|-----------------|
| Форма объекта | DefaultObjectForm | `{Тип}Object.{Имя}` | Catalog, Document, ChartOfAccounts, ChartOfCharacteristicTypes, ChartOfCalculationTypes, ExchangePlan, BusinessProcess, Task, Table |
| Форма обработки/отчёта | DefaultForm | `{Тип}Object.{Имя}` | DataProcessor, Report, ExternalDataProcessor, ExternalReport |
| Форма группы | DefaultFolderForm | `{Тип}Object.{Имя}` | Catalog, ChartOfCharacteristicTypes |
| Форма списка | DefaultListForm (у DocumentJournal и FilterCriterion — DefaultForm) | `DynamicList` + `MainTable` | все типы со списком |
| Форма выбора | DefaultChoiceForm | `DynamicList` + `MainTable` | Catalog, Document, ChartOf*, ExchangePlan, BusinessProcess, Task, Enum |
| Форма выбора группы | DefaultFolderChoiceForm | `DynamicList` + `MainTable` | Catalog, ChartOfCharacteristicTypes |
| Форма записи | DefaultRecordForm | `InformationRegisterRecordManager.{Имя}` или `ExternalDataSourceTableRecordManager.{Источник}.{Имя}` | InformationRegister, Table |
| Форма набора записей | — (свойства нет) | `{Тип}RecordSet.{Имя}` | все регистры |
| Форма сохранения/загрузки настроек | DefaultSaveForm / DefaultLoadForm | нет | SettingsStorage |
| Произвольная форма | — (свойства нет) | нет | любой тип с собственными формами |

> Формы без главного реквизита («произвольные») — обычное дело, а не полуфабрикат: на acc+erp это
> 907 форм справочников, 941 форма документов, 3482 формы отчётов.
>
> У формы набора записей нет свойства, которым её можно назначить основной, — сама форма при этом
> допустима. У регистров накопления и бухгалтерии `{Тип}RecordSet` как главный реквизит в типовых
> не встречается: их формы — списки.

---

## 1. Корневой элемент

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Form xmlns="http://v8.1c.ru/8.3/xcf/logform"
      xmlns:app="http://v8.1c.ru/8.2/managed-application/core"
      xmlns:cfg="http://v8.1c.ru/8.1/data/enterprise/current-config"
      xmlns:dcscor="http://v8.1c.ru/8.1/data-composition-system/core"
      xmlns:dcssch="http://v8.1c.ru/8.1/data-composition-system/schema"
      xmlns:dcsset="http://v8.1c.ru/8.1/data-composition-system/settings"
      xmlns:ent="http://v8.1c.ru/8.1/data/enterprise"
      xmlns:lf="http://v8.1c.ru/8.2/managed-application/logform"
      xmlns:style="http://v8.1c.ru/8.1/data/ui/style"
      xmlns:sys="http://v8.1c.ru/8.1/data/ui/fonts/system"
      xmlns:v8="http://v8.1c.ru/8.1/data/core"
      xmlns:v8ui="http://v8.1c.ru/8.1/data/ui"
      xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web"
      xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows"
      xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
      xmlns:xs="http://www.w3.org/2001/XMLSchema"
      xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
      version="2.17">
  ...
</Form>
```

Набор namespace-деклараций на `<Form>` **не фиксирован** и зависит от версии формата: в 2.17 их 17, а в выгрузках 2.11 — 16, без `dcssch` (проверено на выгрузках 2.11: все 4343 формы пяти конфигураций). Внутри одной выгрузки набор одинаков, но парсер не должен опираться ни на число деклараций, ни на конкретные префиксы — **разрешать имена только по URI** (как это делает любой namespace-aware XML-парсер).

Атрибут `version` одинаков во всей выгрузке и определяется платформой выгрузки — по одной версии на релиз (см. [1c-configuration-spec.md §7.1](1c-configuration-spec.md#71-лестница-версий)); примеры ниже приведены для `2.17`, в старых выгрузках встречается `version="2.11"`. Парсер должен принимать **любое** значение `version` (отличия версий — в составе необязательных элементов, а не в структуре).

### Локальные объявления префиксов

Помимо корневых, префиксы объявляются **локально** — на `<v8:Type>` (где бы он ни стоял, в т.ч. в колонках) и на `<Settings>` реквизита, для типов, чьих схем нет в корневом наборе (проверено на выгрузках 2.11):

| Префикс | URI | Где | Тип |
|---------|-----|-----|-----|
| `mxl` | `http://v8.1c.ru/8.2/data/spreadsheet` | `v8:Type`, `Settings` | `mxl:SpreadsheetDocument` |
| `fd` | `http://v8.1c.ru/8.2/data/formatted-document` | `v8:Type` | `fd:FormattedDocument` |
| `pl` | `http://v8.1c.ru/8.3/data/planner` | `v8:Type`, `Settings` | `pl:Planner` |
| `dcsdet` | `http://v8.1c.ru/8.1/data-composition-system/details` | `v8:Type` | `dcsdet:DetailsProcessDescription` |
| `d5p1` | `http://v8.1c.ru/8.2/data/chart` | `v8:Type` | `d5p1:Chart`, `d5p1:GanttChart` |
| `d5p1` | `http://v8.1c.ru/8.1/data/txtedt` | `v8:Type` | `d5p1:TextDocument` |
| `d5p1` | `http://v8.1c.ru/8.2/data/graphscheme` | `v8:Type` | `d5p1:FlowchartContextType` |
| `d4p1` | `http://v8.1c.ru/8.2/data/chart` | `Settings` | `xsi:type="d4p1:Chart"`, `d4p1:GanttChart` |

```xml
<Attribute name="Диаграмма" id="12">
  <Type>
    <v8:Type xmlns:d5p1="http://v8.1c.ru/8.2/data/chart">d5p1:Chart</v8:Type>
  </Type>
  <Settings xmlns:d4p1="http://v8.1c.ru/8.2/data/chart" xsi:type="d4p1:Chart">
    <d4p1:seriesCurId>51</d4p1:seriesCurId>
    ...
```

Следствия для парсера:
- **один префикс — разные URI**: `d5p1` в одной форме означает диаграмму, в другой — текстовый документ или графическую схему;
- **один URI — разные префиксы**: схема диаграммы приходит и как `d5p1`, и как `d4p1`;
- значения `xsi:type` и текст `<v8:Type>` (QName в тексте!) нужно разрешать по декларациям в области видимости **этого** элемента, а не по таблице префиксов корня.

### Назначение namespace-префиксов

| Префикс | URI | Назначение |
|---------|-----|------------|
| _(default)_ | `http://v8.1c.ru/8.3/xcf/logform` | Основная схема формы |
| `v8` | `http://v8.1c.ru/8.1/data/core` | Базовые типы данных (Type, item, lang, content) |
| `v8ui` | `http://v8.1c.ru/8.1/data/ui` | UI-типы (Color, Font, Border, FormattedString) |
| `cfg` | `http://v8.1c.ru/8.1/data/enterprise/current-config` | Ссылки на объекты конфигурации (CatalogRef, DocumentRef) |
| `xr` | `http://v8.1c.ru/8.3/xcf/readable` | Читаемый формат (Ref, Item, LoadTransparent) |
| `style` | `http://v8.1c.ru/8.1/data/ui/style` | Стили оформления (FormBackColor и т.д.) |
| `web` | `http://v8.1c.ru/8.1/data/ui/colors/web` | Web-цвета |
| `win` | `http://v8.1c.ru/8.1/data/ui/colors/windows` | Windows-цвета |
| `sys` | `http://v8.1c.ru/8.1/data/ui/fonts/system` | Системные шрифты |
| `xs` | `http://www.w3.org/2001/XMLSchema` | XML Schema |
| `xsi` | `http://www.w3.org/2001/XMLSchema-instance` | XML Schema Instance |
| `app` | `http://v8.1c.ru/8.2/managed-application/core` | Ядро управляемого приложения |
| `lf` | `http://v8.1c.ru/8.2/managed-application/logform` | Формы управляемого приложения |
| `dcscor` | `http://v8.1c.ru/8.1/data-composition-system/core` | СКД — ядро |
| `dcssch` | `http://v8.1c.ru/8.1/data-composition-system/schema` | СКД — схема (в 2.11 на `<Form>` не объявлен) |
| `dcsset` | `http://v8.1c.ru/8.1/data-composition-system/settings` | СКД — настройки |
| `ent` | `http://v8.1c.ru/8.1/data/enterprise` | Данные предприятия |

---

## 2. Структура Form — порядок дочерних элементов

```
<Form>
  ┌─ Свойства формы (необязательные) — часть до <CommandSet>, часть после
  ├─ <CommandSet>           — исключённые стандартные команды
  ├─ …продолжение свойств формы (AutoTime, UsePostingMode, RepostOnWrite, ReportResult…)
  ├─ <AutoCommandBar>       — главная командная панель (обязательный, id="-1")
  ├─ <Events>               — обработчики событий формы
  ├─ <ChildItems>           — дерево UI-элементов
  ├─ <Attributes>           — реквизиты формы
  ├─ <Commands>             — пользовательские команды
  ├─ <Parameters>           — параметры открытия формы
  └─ <CommandInterface>     — командный интерфейс формы (§11, подраздел CommandInterface)
</Form>
```

Порядок **строгий**, а не произвольный: на 30223 формах корпуса (ERP, УТ, УНФ 8.5, БП, общие
формы) не встретилось ни одной пары элементов, идущей в разном порядке в разных формах.

Важно: `<CommandSet>` стоит **в середине блока свойств**, а не перед ним — свойства есть и до, и
после него. У всех 794 форм документов ERP с `CommandSet` он предшествует `AutoCommandBar`, а
`AutoTime`/`UsePostingMode`/`RepostOnWrite` идут **после** `CommandSet`.

Надёжная граница между свойствами и структурными секциями — **`<AutoCommandBar>`**: он присутствует
в 100% форм корпуса, и ни одно свойство никогда не стоит после него. Код, отделяющий свойства от
структуры, должен опираться на него, а не на «первую встреченную секцию».

Полный наблюдаемый порядок:

```
Title · Width · Height · WindowOpeningMode · EnterKeyBehavior · AutoSaveDataInSettings ·
SaveDataInSettings · SaveWindowSettings · SettingsStorage · AutoTitle · AutoURL · Group ·
ChildItemsWidth · ChildrenAlign · HorizontalSpacing · Scale · VerticalSpacing · HorizontalAlign ·
VerticalAlign · AutoFillCheck · Customizable · Enabled · CommandBarLocation · VerticalScroll ·
ScalingMode · ConversationsRepresentation · MobileDeviceCommandBarContent · ScaleVariant ·
CommandSet · GroupList · ShowTitle · CreateButtonsGroupPicture · CreateButtonsGroupTitle ·
ShowCloseButton · CollapseItemsByImportanceVariant · WindowViewMode · ShowCommandBar · AutoTime ·
ReportResult · DetailsData · ReportFormType · UseForFoldersAndItems · UsePostingMode ·
RepostOnWrite · VariantAppearance · AutoShowState · CustomSettingsFolder · ReportResultViewMode ·
ViewModeApplicationOnSetReportResult · AutoCommandBar · Events · ChildItems · Attributes ·
Commands · Parameters · CommandInterface
```

---

## 3. Свойства формы

Прямые дочерние элементы `<Form>` — все необязательные, порядок между ними фиксирован (см. §2):

### Общие свойства (все типы форм)

| Элемент | Тип | Значения | Описание |
|---------|-----|----------|----------|
| `<Title>` | multilang | — | Заголовок формы |
| `<Width>` | int | 60, 67... | Ширина формы в символах |
| `<Height>` | int | — | Высота формы в символах |
| `<Group>` | enum | `Vertical`, `Horizontal`, `AlwaysHorizontal`, `AlwaysVertical` | Направление размещения |
| `<WindowOpeningMode>` | enum | `LockOwnerWindow`, `Modeless` | Режим открытия окна |
| `<EnterKeyBehavior>` | enum | `DefaultButton`, `NewLine` | Действие по Enter |
| `<AutoTitle>` | bool | `true`/`false` | Автозаголовок |
| `<AutoURL>` | bool | `true`/`false` | Авто-URL |
| `<AutoFillCheck>` | bool | `true`/`false` | Автопроверка заполнения |
| `<Customizable>` | bool | `true`/`false` | Разрешить настройку |
| `<CommandBarLocation>` | enum | `Top`, `Bottom`, `None` | Расположение панели команд |
| `<VerticalScroll>` | enum | `useIfNecessary`, `Auto`, `AlwaysShow`, `Never` | Вертикальная прокрутка |
| `<ScalingMode>` | enum | — | Режим масштабирования |

### Свойства сохранения данных (DataProcessors)

| Элемент | Значения | Описание |
|---------|----------|----------|
| `<SaveDataInSettings>` | `UseList`, `Use`, `DontUse` | Сохранять данные в настройках |
| `<AutoSaveDataInSettings>` | `Use`, `DontUse` | Автосохранение |

### Свойства документов (Documents)

| Элемент | Значения | Описание |
|---------|----------|----------|
| `<AutoTime>` | `CurrentOrLast`, `DontUse`, `Current`, `Last` | Управление временем документа. В корпусе встречаются только `CurrentOrLast` и `DontUse` |
| `<UsePostingMode>` | `Auto`, `Regular` | Режим проведения |
| `<RepostOnWrite>` | `true`/`false` | Перепроведение при записи |

### Свойства справочников (Catalogs, ChartsOfAccounts)

| Элемент | Значения | Описание |
|---------|----------|----------|
| `<UseForFoldersAndItems>` | `Folders`, `Items`, `FoldersAndItems` | Назначение формы |

### Свойства отчётов (Reports)

| Элемент | Значения | Описание |
|---------|----------|----------|
| `<ReportResult>` | string | Имя реквизита результата (`Результат`) |
| `<DetailsData>` | string | Имя реквизита расшифровки (`ДанныеРасшифровки`) |
| `<ReportFormType>` | `Main`, `Settings`, `Variant` | Тип формы отчёта |
| `<AutoShowState>` | `Auto`, `Show`, `Hide` | Автоотображение состояния |
| `<ReportResultViewMode>` | `Auto`, `Table`, `Spreadsheet` | Режим отображения результата |
| `<ViewModeApplicationOnSetReportResult>` | `Auto`, `Always`, `Never` | Применение режима |

### Мобильные свойства

| Элемент | Описание |
|---------|----------|
| `<MobileDeviceCommandBarContent>` | Конфигурация панели команд мобильного устройства |

### Матрица свойств по типам форм

| Свойство | CommonForm | Document | Catalog | Report | DataProcessor | InfoRegister |
|----------|:---:|:---:|:---:|:---:|:---:|:---:|
| Title | + | + | + | + | + | + |
| Width | — | — | + | — | + | — |
| WindowOpeningMode | + | + | + | — | + | — |
| AutoTitle | + | + | + | + | + | + |
| CommandBarLocation | + | + | + | + | + | + |
| AutoTime | — | + | — | — | — | — |
| UsePostingMode | — | + | — | — | — | — |
| UseForFoldersAndItems | — | — | + | — | — | — |
| ReportResult | — | — | — | + | — | — |
| SaveDataInSettings | — | — | — | — | + | — |

---

## 4. CommandSet — исключённые команды

```xml
<CommandSet>
  <ExcludedCommand>CommandName</ExcludedCommand>
  ...
</CommandSet>
```

### Стандартные команды диалогов

`OK`, `Cancel`, `Yes`, `No`, `Abort`, `Retry`, `Ignore`, `Help`, `SaveValues`, `RestoreValues`

### Стандартные команды объектов

`Copy`, `Delete`, `SetDeletionMark`, `CreateInitialImage`, `ReadChanges`, `WriteChanges`

### Команды отчётов

`CustomizeForm`

---

## 5. AutoCommandBar — главная панель команд

Всегда присутствует. Фиксированные `name="ФормаКоманднаяПанель"` и `id="-1"`.

```xml
<AutoCommandBar name="ФормаКоманднаяПанель" id="-1">
  <HorizontalAlign>Right</HorizontalAlign>    <!-- Left | Center | Right -->
  <Autofill>false</Autofill>                  <!-- true | false -->
  <EnableContentChange>true</EnableContentChange>  <!-- optional -->
  <ChildItems>
    <!-- Button, ButtonGroup, Popup -->
  </ChildItems>
</AutoCommandBar>
```

Может быть пустым (самозакрывающийся тег) или содержать `<ChildItems>` с кнопками.

---

## 6. Events — обработчики событий формы

```xml
<Events>
  <Event name="EventName">ИмяОбработчика</Event>
  ...
</Events>
```

### Все события формы

| Имя события | Контекст | Описание |
|-------------|----------|----------|
| `OnCreateAtServer` | Сервер | Создание формы на сервере (инициализация) |
| `OnOpen` | Клиент | Открытие формы на клиенте |
| `BeforeClose` | Клиент | Перед закрытием формы |
| `OnClose` | Клиент | При закрытии формы |
| `AfterWrite` | Клиент | После записи объекта |
| `BeforeWrite` | Клиент | Перед записью объекта |
| `BeforeWriteAtServer` | Сервер | Перед записью на сервере |
| `OnWriteAtServer` | Сервер | При записи на сервере |
| `AfterWriteAtServer` | Сервер | После записи на сервере |
| `OnReadAtServer` | Сервер | При чтении объекта |
| `NotificationProcessing` | Клиент | Обработка межформенных оповещений |
| `ChoiceProcessing` | Клиент | Обработка результата выбора |
| `NewWriteProcessing` | Сервер | Создание нового объекта |
| `FillCheckProcessingAtServer` | Сервер | Проверка заполнения |
| `OnLoadUserSettingsAtServer` | Сервер | Загрузка пользовательских настроек (отчёты) |
| `OnSaveUserSettingsAtServer` | Сервер | Сохранение пользовательских настроек (отчёты) |
| `URLProcessing` | Клиент | Обработка навигационных ссылок |

### Типичные комбинации по типам форм

**Диалог:** `OnCreateAtServer` + `OnOpen`

**Документ:** `OnCreateAtServer` + `OnOpen` + `BeforeWriteAtServer` + `OnWriteAtServer` + `AfterWrite`

**Справочник:** `OnCreateAtServer` + `OnOpen` + `OnReadAtServer` + `BeforeWriteAtServer` + `AfterWrite` + `NotificationProcessing`

**Отчёт:** `OnCreateAtServer` + `OnOpen` + `BeforeClose` + `OnClose` + `OnLoadUserSettingsAtServer` + `OnSaveUserSettingsAtServer` + `NotificationProcessing` + `ChoiceProcessing` + `URLProcessing`

---

## 7. ChildItems — дерево UI-элементов

### 7.1. Иерархия вложенности

```
ChildItems
├── UsualGroup          → содержит любые элементы
│   └── ChildItems
├── Pages               → содержит только Page
│   └── ChildItems
│       └── Page        → содержит любые элементы
│           └── ChildItems
├── Table               → содержит колонки (InputField, LabelField, CheckBoxField, PictureField, ColumnGroup)
│   └── ChildItems
│       └── ColumnGroup → группа колонок, содержит колонки и вложенные ColumnGroup (§8.15)
│           └── ChildItems
├── CommandBar          → содержит Button, ButtonGroup, Popup, *Addition
│   └── ChildItems
├── SearchStringAddition / SearchControlAddition / ViewStatusAddition
│                       (лист; вынесенное дополнение таблицы, §8.16)
├── InputField          (лист)
├── LabelField          (лист)
├── CheckBoxField       (лист)
├── LabelDecoration     (лист)
├── PictureDecoration   (лист)
├── PictureField        (лист)
├── CalendarField       (лист)
└── Button              (лист)
```

### 7.2. Общие свойства всех элементов

Каждый UI-элемент имеет атрибуты `name` (string) и `id` (int). Третий возможный XML-**атрибут** открывающего тега — `DisplayImportance` (важность отображения для адаптивной раскладки на узких экранах):

```xml
<ButtonGroup name="ГруппаРаботаВТаблице" id="557" DisplayImportance="Usual">
<TrackBarField name="Прогресс" id="731" DisplayImportance="VeryHigh">
```

Это именно атрибут, а не дочерний тег `<DisplayImportance>` (дочернего тега в выгрузках нет). Значения: `VeryHigh`, `High`, `Usual`, `Low`, `VeryLow`; на выгрузках 2.11 встречены только `Usual` (88, у `ButtonGroup`) и `VeryHigh` (19: `UsualGroup`, `Table`, `CommandBar`, `Page`, `TrackBarField`, `HTMLDocumentField`). Значения `Normal` нет. Отсутствие атрибута — важность по умолчанию.

Кроме того, большинство элементов поддерживают:

| Свойство | Тип | Описание |
|----------|-----|----------|
| `<Title>` | multilang | Заголовок |
| `<ToolTip>` | multilang | Подсказка |
| `<Visible>` | bool | Видимость |
| `<Enabled>` | bool | Доступность |
| `<ReadOnly>` | bool | Только чтение |
| `<Width>` | int | Ширина |
| `<Height>` | int | Высота |
| `<HorizontalStretch>` | bool | Растягивание по горизонтали |
| `<VerticalStretch>` | bool | Растягивание по вертикали |
| `<HorizontalAlign>` | enum | `Left` / `Center` / `Right` |
| `<VerticalAlign>` | enum | `Top` / `Center` / `Bottom` |
| `<GroupHorizontalAlign>` | enum | Горизонтальное выравнивание в группе |
| `<GroupVerticalAlign>` | enum | Вертикальное выравнивание в группе |
| `<SkipOnInput>` | bool | Пропускать при вводе |
| `<ContextMenu>` | ref | Контекстное меню (name + id) |
| `<ExtendedTooltip>` | ref | Расширенная подсказка (name + id) |
| `<Events>` | block | Обработчики событий элемента |

### 7.3. Мультиязычный формат (multilang)

```xml
<Title>
  <v8:item>
    <v8:lang>ru</v8:lang>
    <v8:content>Текст на русском</v8:content>
  </v8:item>
</Title>
```

Атрибут `formatted="true"` на `<Title>` означает форматированную строку.

---

## 8. Типы UI-элементов — полное описание

### 8.1. UsualGroup — группа элементов

Основной контейнер для компоновки. Используется в ~90% форм.

```xml
<UsualGroup name="..." id="...">
  <!-- Компоновка -->
  <Group>Vertical | Horizontal | AlwaysHorizontal | AlwaysVertical</Group>
  <Behavior>Usual | Collapsible | CommandBar</Behavior>
  <Representation>None | NormalSeparation | WeakSeparation | StrongSeparation</Representation>
  <ShowTitle>true | false</ShowTitle>
  <United>true | false</United>

  <!-- Расположение дочерних -->
  <ChildItemsWidth>LeftWidest | RightWidest | Equal</ChildItemsWidth>
  <HorizontalSpacing>Single | Half | Double</HorizontalSpacing>
  <VerticalSpacing>Single | Half | Double</VerticalSpacing>
  <ThroughAlign>Use | DontUse</ThroughAlign>

  <!-- Внешний вид -->
  <BackColor>style:... | web:... | win:...</BackColor>
  <TextColor>style:...</TextColor>
  <TitleTextColor>style:...</TitleTextColor>
  <EnableContentChange>true | false</EnableContentChange>
  <!-- Отображение управления свёрткой у Behavior=Collapsible; TitleHyperlink — по умолчанию (не сериализуется) -->
  <ControlRepresentation>TitleHyperlink | Picture</ControlRepresentation>

  <ChildItems>...</ChildItems>
</UsualGroup>
```

### 8.2. InputField — поле ввода

Основной элемент ввода данных. Используется в ~80% форм.

```xml
<InputField name="..." id="...">
  <DataPath>Объект.Организация</DataPath>

  <!-- Заголовок -->
  <TitleLocation>Left | Right | Top | Bottom | None</TitleLocation>
  <TitleHeight>N</TitleHeight>
  <TitleWidth>N</TitleWidth>

  <!-- Размеры -->
  <AutoMaxWidth>true | false</AutoMaxWidth>
  <AutoMaxHeight>true | false</AutoMaxHeight>

  <!-- Режим редактирования -->
  <EditMode>Enter | EnterOnInput</EditMode>
  <MultiLine>true | false</MultiLine>
  <Wrap>true | false</Wrap>
  <ExtendedEdit>true | false</ExtendedEdit>
  <PasswordMode>true | false</PasswordMode>
  <DefaultItem>true | false</DefaultItem>

  <!-- Кнопки -->
  <ChoiceButton>true | false</ChoiceButton>
  <ChoiceButtonRepresentation>ShowInInputField | ShowInToolbar | Auto</ChoiceButtonRepresentation>
  <OpenButton>true | false</OpenButton>
  <ClearButton>true | false</ClearButton>
  <SpinButton>true | false</SpinButton>
  <CreateButton>true | false</CreateButton>
  <DropListButton>true | false</DropListButton>
  <TextEdit>true | false</TextEdit>
  <ListChoiceMode>true | false</ListChoiceMode>

  <!-- Автозаполнение и проверка -->
  <AutoMarkIncomplete>true | false</AutoMarkIncomplete>
  <MarkIncomplete>true | false</MarkIncomplete>
  <AutoComplete>true | false</AutoComplete>
  <QuickChoice>true | false</QuickChoice>
  <ChoiceHistoryOnInput>Auto | Never | Always</ChoiceHistoryOnInput>

  <!-- Подсказка ввода -->
  <InputHint>
    <v8:item>
      <v8:lang>ru</v8:lang>
      <v8:content>Placeholder text</v8:content>
    </v8:item>
  </InputHint>
  <Mask>маска ввода</Mask>

  <!-- Параметры выбора -->
  <ChoiceFoldersAndItems>Items | Folders | FoldersAndItems</ChoiceFoldersAndItems>
  <ChoiceParameters>
    <v8:Parameter>
      <v8:Name>name</v8:Name>
      <v8:Value>value</v8:Value>
    </v8:Parameter>
  </ChoiceParameters>

  <!-- Стилизация -->
  <TextColor>style:... | web:... | win:...</TextColor>
  <BackColor>style:... | web:... | win:...</BackColor>
  <BorderColor>style:... | web:... | win:...</BorderColor>
  <Font>...</Font>

  <!-- События -->
  <Events>
    <Event name="OnChange">...</Event>
    <Event name="StartChoice">...</Event>
    <Event name="ChoiceProcessing">...</Event>
    <Event name="Clearing">...</Event>
    <Event name="AutoComplete">...</Event>
    <Event name="TextEditEnd">...</Event>
    <Event name="Opening">...</Event>
    <Event name="OnEditEnd">...</Event>
    <Event name="DragCheck">...</Event>
    <Event name="Drag">...</Event>
    <Event name="DragStart">...</Event>
  </Events>
</InputField>
```

### 8.3. Button — кнопка

```xml
<Button name="..." id="...">
  <Type>CommandBarButton | UsualButton | Hyperlink</Type>
  <CommandName>Form.Command.Name | Form.StandardCommand.Name | CommonCommand.Name</CommandName>
  <DataPath>Attribute</DataPath>

  <Picture>
    <xr:Ref>StdPicture.Name | CommonPicture.Name</xr:Ref>
    <xr:LoadTransparent>true | false</xr:LoadTransparent>
  </Picture>
  <Representation>Auto | Picture | Text | PictureAndText</Representation>
  <ShapeRepresentation>Auto | None | Button</ShapeRepresentation>

  <DefaultButton>true | false</DefaultButton>
  <LocationInCommandBar>InCommandBar | InAdditionalSubmenu | InCommandBarAndInAdditionalSubmenu | Auto</LocationInCommandBar>
  <OnlyInAllActions>true | false</OnlyInAllActions>

  <Events>
    <Event name="Click">...</Event>
  </Events>
</Button>
```

### 8.4. Table — таблица

```xml
<Table name="..." id="...">
  <DataPath>ТабличныйРеквизит</DataPath>
  <RowPictureDataPath>ТабличныйРеквизит.Иконка</RowPictureDataPath>
  <RowsPicture>
    <xr:Ref>CommonPicture.Name</xr:Ref>
  </RowsPicture>

  <!-- Отображение -->
  <Representation>List | Tree | HierarchicalList</Representation>
  <TitleLocation>Top | None</TitleLocation>
  <HeightInTableRows>N</HeightInTableRows>
  <Header>true | false</Header>
  <Footer>true | false</Footer>
  <HorizontalLines>true | false</HorizontalLines>
  <VerticalLines>true | false</VerticalLines>
  <UseAlternationRowColor>true | false</UseAlternationRowColor>

  <!-- Редактирование -->
  <SelectionMode>SingleRow | MultiRow</SelectionMode>
  <ChangeRowSet>true | false</ChangeRowSet>
  <ChangeRowOrder>true | false</ChangeRowOrder>
  <AutoInsertNewRow>true | false</AutoInsertNewRow>

  <!-- Панели -->
  <CommandBarLocation>None | Top | Bottom | Auto</CommandBarLocation>
  <SearchStringLocation>None | Top | Bottom | CommandBar | Auto</SearchStringLocation>
  <ViewStatusLocation>Top | Bottom | None</ViewStatusLocation>
  <SearchControlLocation>Top | Bottom | Auto</SearchControlLocation>

  <!-- D&D -->
  <EnableStartDrag>true | false</EnableStartDrag>
  <EnableDrag>true | false</EnableDrag>
  <FileDragMode>AsFile | AsFileRef</FileDragMode>

  <!-- Дерево -->
  <TopLevelParent xsi:nil="true"/>
  <ShowRoot>true | false</ShowRoot>
  <AllowRootChoice>true | false</AllowRootChoice>
  <ChoiceFoldersAndItems>Items | Folders | FoldersAndItems</ChoiceFoldersAndItems>

  <!-- Обновление -->
  <AutoRefresh>true | false</AutoRefresh>
  <AutoRefreshPeriod>seconds</AutoRefreshPeriod>
  <UpdateOnDataChange>Auto | DontUpdate</UpdateOnDataChange>

  <!-- Исключённые команды таблицы -->
  <CommandSet>
    <ExcludedCommand>...</ExcludedCommand>
  </CommandSet>

  <!-- Служебные элементы -->
  <ContextMenu name="..." id="..."/>
  <AutoCommandBar name="..." id="..."/>
  <SearchStringAddition name="..." id="...">
    <AdditionSource>
      <Item>ИмяЭтойТаблицы</Item>
      <Type>SearchStringRepresentation</Type>
    </AdditionSource>
    <ContextMenu name="..." id="..."/>
    <ExtendedTooltip name="..." id="..."/>
  </SearchStringAddition>
  <ViewStatusAddition name="..." id="...">       <!-- AdditionSource/Type = ViewStatusRepresentation -->
  <SearchControlAddition name="..." id="...">    <!-- AdditionSource/Type = SearchControl -->

  <!-- Колонки -->
  <ChildItems>
    <!-- InputField, LabelField, CheckBoxField, PictureField -->
  </ChildItems>

  <!-- События -->
  <Events>
    <Event name="Selection">...</Event>
    <Event name="OnActivateRow">...</Event>
    <Event name="BeforeRowChange">...</Event>
    <Event name="BeforeAddRow">...</Event>
    <Event name="BeforeDeleteRow">...</Event>
    <Event name="AfterDeleteRow">...</Event>
    <Event name="DragStart">...</Event>
    <Event name="Drag">...</Event>
    <Event name="DragCheck">...</Event>
    <Event name="Drop">...</Event>
  </Events>
</Table>
```

### 8.5. Pages / Page — вкладки

```xml
<Pages name="..." id="...">
  <PagesRepresentation>None | TabsOnTop | TabsOnBottom | TabsOnLeft | TabsOnRight</PagesRepresentation>

  <Events>
    <Event name="OnCurrentPageChange">...</Event>
  </Events>

  <ChildItems>
    <Page name="..." id="...">
      <Title>...</Title>
      <Picture>
        <xr:Ref>StdPicture.Name</xr:Ref>
      </Picture>
      <ShowTitle>true | false</ShowTitle>
      <ChildItemsWidth>LeftWidest | RightWidest | Equal</ChildItemsWidth>

      <ChildItems>
        <!-- Любые UI-элементы -->
      </ChildItems>
    </Page>
  </ChildItems>
</Pages>
```

### 8.6. CommandBar — командная панель

```xml
<CommandBar name="..." id="...">
  <CommandSource>Form | FormCommandPanelGlobalCommands</CommandSource>
  <Autofill>true | false</Autofill>
  <EnableContentChange>true | false</EnableContentChange>
  <HorizontalLocation>Left | Right</HorizontalLocation>
  <VerticalLocation>Top | Bottom</VerticalLocation>

  <ChildItems>
    <!-- Button, ButtonGroup, Popup -->
  </ChildItems>
</CommandBar>
```

### 8.7. ButtonGroup — группа кнопок

```xml
<ButtonGroup name="..." id="...">
  <Representation>Auto | Compact | Separate</Representation>
  <CommandSource>Form | FormCommandPanelGlobalCommands | CommandPanel</CommandSource>

  <ChildItems>
    <!-- Button, ButtonGroup -->
  </ChildItems>
</ButtonGroup>
```

### 8.8. Popup — выпадающее меню

```xml
<Popup name="..." id="...">
  <Picture>
    <xr:Ref>StdPicture.Print</xr:Ref>
    <xr:LoadTransparent>true</xr:LoadTransparent>
  </Picture>
  <Representation>Auto | Picture | Text | PictureAndText</Representation>
  <ShapeRepresentation>Auto | None | Button</ShapeRepresentation>
  <LocationInCommandBar>InCommandBar | InAdditionalSubmenu | Auto</LocationInCommandBar>

  <ChildItems>
    <!-- Button, ButtonGroup, Popup -->
  </ChildItems>
</Popup>
```

### 8.9. LabelDecoration — декоративная надпись

```xml
<LabelDecoration name="..." id="...">
  <Title formatted="true">...</Title>
  <AutoMaxWidth>true | false</AutoMaxWidth>
  <AutoMaxHeight>true | false</AutoMaxHeight>
  <Hyperlink>true | false</Hyperlink>
  <ToolTipRepresentation>Auto | Button | None</ToolTipRepresentation>

  <TextColor>style:... | web:... | win:...</TextColor>
  <BackColor>style:... | web:... | win:...</BackColor>
  <Font>...</Font>
  <Border width="N">
    <v8ui:style xsi:type="v8ui:ControlBorderType">WithoutBorder | WithBorder</v8ui:style>
  </Border>

  <Events>
    <Event name="Click">...</Event>
  </Events>
</LabelDecoration>
```

### 8.10. LabelField — поле надписи (привязанное к данным)

```xml
<LabelField name="..." id="...">
  <DataPath>Реквизит.Свойство</DataPath>
  <TitleLocation>Left | Right | Top | Bottom | None</TitleLocation>
  <TitleTextColor>style:...</TitleTextColor>
  <PasswordMode>true | false</PasswordMode>
  <Hiperlink>true | false</Hiperlink>   <!-- именно Hiperlink: опечатка 1С, только у LabelField -->

  <TextColor>style:... | web:... | win:...</TextColor>
  <BackColor>style:... | web:... | win:...</BackColor>
  <Font>...</Font>

  <Events>
    <Event name="Click">...</Event>
    <Event name="URLProcessing">...</Event>
  </Events>
</LabelField>
```

> Режим гиперссылки у `LabelField` сериализуется тегом **`<Hiperlink>`** (опечатка платформы), а у `LabelDecoration`, `PictureDecoration` и `PictureField` — правильным `<Hyperlink>`. Проверено на выгрузках 2.11: `LabelField` — только `Hiperlink` (316), остальные — только `Hyperlink` (726 / 241 / 18). Парсер должен различать теги по владельцу, а не «исправлять» опечатку.

### 8.11. CheckBoxField — флажок

```xml
<CheckBoxField name="..." id="...">
  <DataPath>Реквизит.Свойство</DataPath>
  <TitleLocation>Left | Right | Top | Bottom | None</TitleLocation>
  <CheckBoxType>Auto | Checkbox | Tumbler</CheckBoxType>
  <EditMode>Enter | EnterOnInput</EditMode>

  <Events>
    <Event name="OnChange">...</Event>
  </Events>
</CheckBoxField>
```

### 8.12. PictureDecoration — декоративная картинка

```xml
<PictureDecoration name="..." id="..." DisplayImportance="VeryHigh | High | Usual | Low | VeryLow">  <!-- атрибут необязателен, §7.2 -->
  <Picture>
    <xr:Ref>StdPicture.Name | CommonPicture.Name</xr:Ref>
    <xr:LoadTransparent>true | false</xr:LoadTransparent>
  </Picture>
  <Zoomable>true | false</Zoomable>
  <NonselectedPictureText>текст</NonselectedPictureText>
  <Hyperlink>true | false</Hyperlink>
  <FileDragMode>AsFile | AsFileRef</FileDragMode>

  <Border width="N">
    <v8ui:style xsi:type="v8ui:ControlBorderType">WithoutBorder | WithBorder</v8ui:style>
  </Border>

  <Events>
    <Event name="Click">...</Event>
  </Events>
</PictureDecoration>
```

### 8.13. PictureField — поле картинки (привязанное к данным)

```xml
<PictureField name="..." id="...">
  <DataPath>Реквизит.Свойство</DataPath>
  <TitleLocation>Left | Right | Top | Bottom | None</TitleLocation>
  <ValuesPicture>
    <xr:Ref>CommonPicture.Name</xr:Ref>
  </ValuesPicture>
  <Zoomable>true | false</Zoomable>
  <NonselectedPictureText>текст</NonselectedPictureText>
  <Hyperlink>true | false</Hyperlink>
  <FileDragMode>AsFile | AsFileRef</FileDragMode>

  <Border width="N">
    <v8ui:style xsi:type="v8ui:ControlBorderType">WithoutBorder | WithBorder</v8ui:style>
  </Border>

  <Events>
    <Event name="Click">...</Event>
    <Event name="StartDrag">...</Event>
    <Event name="DragCheck">...</Event>
    <Event name="Drag">...</Event>
  </Events>
</PictureField>
```

### 8.14. CalendarField — календарь

```xml
<CalendarField name="..." id="...">
  <DataPath>Реквизит.Дата</DataPath>
  <TitleLocation>Left | Right | Top | Bottom | None</TitleLocation>
  <WidthInMonths>N</WidthInMonths>
  <HeightInWeeks>N</HeightInWeeks>
  <ShowCurrentDate>true | false</ShowCurrentDate>
  <BeginOfRepresentationPeriod>date</BeginOfRepresentationPeriod>
  <EndOfRepresentationPeriod>date</EndOfRepresentationPeriod>

  <Events>
    <Event name="Selection">...</Event>
    <Event name="OnPeriodOutput">...</Event>
  </Events>
</CalendarField>
```

### 8.15. ColumnGroup — группа колонок таблицы

Контейнер колонок внутри `<ChildItems>` таблицы; допускает вложенные `ColumnGroup` (проверено на выгрузках 2.11: 1558 групп, из них 1229 — прямо в `Table`, 329 — в другой `ColumnGroup`).

```xml
<ColumnGroup name="ГруппаКолонок" id="85">
  <Title>...</Title>                           <!-- multilang, необязательный -->
  <ToolTip>...</ToolTip>
  <Group>InCell</Group>                        <!-- InCell | Horizontal | (Vertical); может отсутствовать -->
  <ShowInHeader>true | false</ShowInHeader>
  <ExtendedTooltip name="ГруппаКолонокExtendedTooltip" id="86"/>
  <ChildItems>
    <CheckBoxField name="ДеревоПодсистемИспользование" id="69">...</CheckBoxField>
    <InputField name="ДеревоПодсистемПредставление" id="61">...</InputField>
    <!-- колонки: InputField, LabelField, CheckBoxField, PictureField; ColumnGroup -->
  </ChildItems>
</ColumnGroup>
```

`<Group>`: `InCell` — колонки в одной ячейке (546), `Horizontal` — рядом под общей шапкой (400); тег отсутствует у 612 групп (значение по умолчанию — вертикальная группа). `Vertical` явно в выгрузках 2.11 не встречен. Встречаются также `Width`, `HorizontalStretch`, `VerticalStretch`, `ReadOnly`, `Visible`, `UserVisible`, `EnableContentChange`, `TitleFont`, `FixingInTable`, `HeaderHorizontalAlign`, `ToolTipRepresentation`, `ShowTitle`. `ContextMenu` у группы колонок нет.

### 8.16. SearchStringAddition / SearchControlAddition / ViewStatusAddition — дополнения таблицы

Дополнения — элементы отображения строки поиска, управления поиском и состояния просмотра таблицы. Встречаются в двух местах:

1. **Внутри `<Table>`** (§8.4) — у каждой таблицы все три, всегда с `<AdditionSource>`, указывающим на саму таблицу.
2. **Самостоятельным элементом** в `<ChildItems>` командной панели (`CommandBar`, `AutoCommandBar`) или группы (`UsualGroup`, `Page`) — дополнение, вынесенное из таблицы в другое место формы (проверено на выгрузках 2.11: 62 элемента).

```xml
<SearchStringAddition name="ДополнениеСтрокаПоиска" id="224">
  <AdditionSource>
    <Item>Список</Item>                        <!-- имя таблицы-источника -->
    <Type>SearchStringRepresentation</Type>
  </AdditionSource>
  <Title>...</Title>
  <Width>20</Width>
  <HorizontalStretch>false</HorizontalStretch>
  <ContextMenu name="ДополнениеСтрокаПоискаКонтекстноеМеню" id="225"/>
  <ExtendedTooltip name="ДополнениеСтрокаПоискаРасширеннаяПодсказка" id="226"/>
</SearchStringAddition>
```

| Элемент | `AdditionSource/Type` |
|---------|-----------------------|
| `SearchStringAddition` | `SearchStringRepresentation` |
| `SearchControlAddition` | `SearchControl` |
| `ViewStatusAddition` | `ViewStatusRepresentation` |

`<AdditionSource>` всегда содержит ровно `<Item>` и `<Type>` в этом порядке и идёт первым дочерним элементом (до него может стоять лишь редкое свойство вроде `Enabled` или `ToolTipRepresentation`). Остальные свойства — как у поля (`Title`, `Width`, `MaxWidth`, `HorizontalStretch`, `HorizontalLocation`, …), затем `ContextMenu` и `ExtendedTooltip`.

---

## 9. Attributes — реквизиты формы

```xml
<Attributes>
  <Attribute name="ИмяРеквизита" id="N">
    <Title>...</Title>                          <!-- multilang, необязательный -->
    <ToolTip>...</ToolTip>                      <!-- multilang, необязательный -->
    <Type>...</Type>                            <!-- определение типа (обязательный, может быть <Type/>) -->
    <View>                                      <!-- просмотр по ролям (xr-флаг) -->
      <xr:Common>false</xr:Common>
      <xr:Value name="Role.ПолныеПрава">true</xr:Value>
    </View>
    <Edit>...</Edit>                            <!-- редактирование по ролям, формат как у View -->
    <MainAttribute>true</MainAttribute>         <!-- основной реквизит формы -->
    <SavedData>true</SavedData>                 <!-- сохраняемые данные -->
    <FillCheck>ShowError</FillCheck>            <!-- проверка заполнения -->
    <UseAlways>                                 <!-- поля, читаемые всегда -->
      <Field>Список.Ref</Field>
      <Field>Список.РаскрашиватьЖелтым</Field>
    </UseAlways>
    <Save>                                      <!-- сохраняемые в настройках поля -->
      <Field>Организация</Field>
    </Save>
    <FunctionalOptions>
      <Item>FunctionalOption.РаботаВМоделиСервиса</Item>
    </FunctionalOptions>
    <Columns>...</Columns>                      <!-- для ValueTable/ValueTree, §9.3 -->
    <Settings xsi:type="...">...</Settings>     <!-- настройки типа: DynamicList, диаграмма, табл. документ, §9.4 -->
  </Attribute>
  <ConditionalAppearance>...</ConditionalAppearance>  <!-- условное оформление формы, последним -->
</Attributes>
```

Порядок и значения дочерних элементов `<Attribute>` (проверено на выгрузках 2.11, 29547 реквизитов):

`Title` · `Type` · `View` · `Edit` · `MainAttribute` · `SavedData` · `FillCheck` / `UseAlways` · `Save` · `FunctionalOptions` · `Columns` / `Settings`

| Элемент | Содержимое | Примечание |
|---------|-----------|------------|
| `<FillCheck>` | `ShowError` | Единственное значение. Тега `<FillChecking>` в форме **нет** (304 реквизита с `FillCheck`) |
| `<UseAlways>` | список `<Field>Реквизит.Поле</Field>` | Тега `<UseAlwaysAttributes>` **нет**. Путь — от имени реквизита (`Список.Ref`, `Объект.ТекстХранилище`); у полей запроса динамического списка возможен префикс `~` (`~Список.ЭтоПапка`) |
| `<Save>` | список `<Field>Путь</Field>` | Поля реквизита, сохраняемые в настройках формы (ср. свойство формы `SaveDataInSettings`) |
| `<FunctionalOptions>` | список `<Item>FunctionalOption.Имя</Item>` | Вместо имени встречается голый GUID (11) и пустой `<Item/>` (9) — парсер должен это выдерживать |
| `<View>`, `<Edit>` | `<xr:Common>bool</xr:Common>` + 0..N `<xr:Value name="Role.Имя">bool</xr:Value>` | `name` бывает голым GUID роли или пустой строкой |
| `<Settings>` | зависит от `xsi:type` | `DynamicList` (§9.4), `v8:TypeDescription`, `mxl:SpreadsheetDocument`, `d4p1:Chart`, `d4p1:GanttChart`, `pl:Planner` — с локальными префиксами (§1) |

`<ConditionalAppearance>` — не реквизит, а условное оформление элементов формы; стоит **внутри `<Attributes>` последним**, после всех `<Attribute>` (341 форма). Содержимое — элементы `dcsset:item` в грамматике СКД (см. [1c-dcs-spec.md](1c-dcs-spec.md)). Парсер, перебирающий детей `<Attributes>` как реквизиты, должен его пропускать.

### 9.1. Система типов

Перечни ниже — самые полные в документации и НЕ только про формы: те же имена стоят в `<v8:Type>`
любого объекта метаданных. Набор доступных типов зависит от владельца: у реквизита, хранимого в базе,
это скаляры + ссылочные + ОпределяемыйТип/Характеристика; у реквизита обработки или формы — ещё и рантайм-типы
из таблиц `v8:*`, `v8ui:*`, `dcs*:*` и системные перечисления `ent:*`.

#### Примитивные типы (xs:*)

```xml
<!-- Строка -->
<Type>
  <v8:Type>xs:string</v8:Type>
  <v8:StringQualifiers>
    <v8:Length>100</v8:Length>              <!-- 0 = неограниченная -->
    <v8:AllowedLength>Variable</v8:AllowedLength>  <!-- Variable | Fixed -->
  </v8:StringQualifiers>
</Type>

<!-- Число -->
<Type>
  <v8:Type>xs:decimal</v8:Type>
  <v8:NumberQualifiers>
    <v8:Digits>15</v8:Digits>              <!-- всего цифр -->
    <v8:FractionDigits>2</v8:FractionDigits>  <!-- дробная часть -->
    <v8:AllowedSign>Any</v8:AllowedSign>   <!-- Any | Nonnegative -->
  </v8:NumberQualifiers>
</Type>

<!-- Булево -->
<Type>
  <v8:Type>xs:boolean</v8:Type>
</Type>

<!-- Дата -->
<Type>
  <v8:Type>xs:dateTime</v8:Type>
  <v8:DateQualifiers>
    <v8:DateFractions>Date</v8:DateFractions>  <!-- Date | Time | DateTime -->
  </v8:DateQualifiers>
</Type>

<!-- Двоичные данные -->
<Type>
  <v8:Type>xs:binary</v8:Type>
  <v8:BinaryDataQualifiers>
    <v8:Length>0</v8:Length>
    <v8:AllowedLength>Variable</v8:AllowedLength>
  </v8:BinaryDataQualifiers>
</Type>
```

#### Ссылочные типы (cfg:*)

| Шаблон | Пример | Описание |
|--------|--------|----------|
| `cfg:CatalogRef.<Имя>` | `cfg:CatalogRef.Организации` | Ссылка на элемент справочника |
| `cfg:CatalogObject.<Имя>` | `cfg:CatalogObject.Контрагенты` | Объект справочника |
| `cfg:DocumentRef.<Имя>` | `cfg:DocumentRef.СчетФактура` | Ссылка на документ |
| `cfg:DocumentObject.<Имя>` | `cfg:DocumentObject.ПроцессПокупки` | Объект документа |
| `cfg:EnumRef.<Имя>` | `cfg:EnumRef.СпособДоставки` | Ссылка на перечисление |
| `cfg:ChartOfAccountsRef.<Имя>` | `cfg:ChartOfAccountsRef.Хозрасчетный` | Ссылка на план счетов |
| `cfg:ChartOfCalculationTypesRef.<Имя>` | — | Ссылка на план видов расчёта |
| `cfg:ChartOfCharacteristicTypesRef.<Имя>` | — | Ссылка на план видов характеристик |
| `cfg:ExchangePlanRef.<Имя>` | `cfg:ExchangePlanRef.АвтономнаяРабота` | Ссылка на план обмена |
| `cfg:BusinessProcessRef.<Имя>` | — | Ссылка на бизнес-процесс |
| `cfg:TaskRef.<Имя>` | — | Ссылка на задачу |
| `cfg:InformationRegisterRecordSet.<Имя>` | — | Набор записей регистра сведений |
| `cfg:InformationRegisterRecordManager.<Имя>` | — | Менеджер записи регистра сведений |
| `cfg:AccumulationRegisterRecordSet.<Имя>` | — | Набор записей регистра накопления |
| `cfg:AccountingRegisterRecordSet.<Имя>` | — | Набор записей регистра бухгалтерии |
| `cfg:ChartOfAccountsObject.<Имя>` | — | Объект плана счетов |
| `cfg:ChartOfCharacteristicTypesObject.<Имя>` | — | Объект ПВХ |
| `cfg:ChartOfCalculationTypesObject.<Имя>` | — | Объект плана видов расчёта |
| `cfg:ExchangePlanObject.<Имя>` | — | Объект плана обмена |
| `cfg:BusinessProcessObject.<Имя>` | — | Объект бизнес-процесса |
| `cfg:TaskObject.<Имя>` | — | Объект задачи |
| `cfg:ConstantsSet` | — | Набор констант |
| `cfg:DataProcessorObject.<Имя>` | — | Объект обработки |
| `cfg:ReportObject.<Имя>` | — | Объект отчёта |
| `cfg:DynamicList` | — | Динамический список |

#### Платформенные типы (v8:*)

| Тип | Описание |
|-----|----------|
| `v8:ValueListType` | Список значений |
| `v8:ValueTable` | Таблица значений |
| `v8:ValueTree` | Дерево значений |
| `v8:TypeDescription` | Описание типов |
| `v8:Universal` | Произвольный тип |
| `v8:FixedArray` | Фиксированный массив |
| `v8:FixedStructure` | Фиксированная структура |
| `v8:FillChecking` | Проверка заполнения |
| `v8:Null` | Null |
| `v8:StandardPeriod` | Стандартный период |
| `v8:StandardBeginningDate` | Стандартная начальная дата |
| `v8:Type` | Тип |
| `v8:UUID` | Уникальный идентификатор |

#### UI-типы (v8ui:*)

| Тип | Описание |
|-----|----------|
| `v8ui:FormattedString` | Форматированная строка |
| `v8ui:Picture` | Картинка |
| `v8ui:Color` | Цвет |
| `v8ui:Font` | Шрифт |
| `v8ui:SizeChangeMode` | Режим изменения размера |
| `v8ui:VerticalAlign` | Вертикальное выравнивание |
| `v8ui:HorizontalAlign` | Горизонтальное выравнивание |

#### Типы СКД (dcs*:*)

| Тип | Описание |
|-----|----------|
| `dcsset:DataCompositionSettings` | Настройки СКД |
| `dcssch:DataCompositionSchema` | Схема СКД |
| `dcscor:DataCompositionComparisonType` | Тип сравнения СКД |
| `dcsset:Filter` | Отбор СКД |
| `dcsset:SettingsComposer` | Компоновщик настроек |
| `dcsset:DataCompositionFieldPlacement` | Размещение поля СКД |
| `dcscor:DataCompositionGroupType` | Тип группировки |
| `dcscor:DataCompositionPeriodAdditionType` | Тип дополнения периода |
| `dcscor:DataCompositionSortDirection` | Направление сортировки |
| `dcscor:Field` | Поле СКД |

#### Типы предприятия (ent:*)

| Тип | Описание |
|-----|----------|
| `ent:AccountType` | Тип счёта (Активный/Пассивный/АктивноПассивный) |
| `ent:AccumulationRecordType` | Тип движения регистра накопления (Приход/Расход) |
| `ent:AccountingRecordType` | Тип бухгалтерской записи |

#### Пустой тип

```xml
<Type/>  <!-- нетипизированный / произвольный -->
```

### 9.2. Составные типы

Несколько типов в одном реквизите:

```xml
<Type>
  <v8:Type>cfg:CatalogRef.Организации</v8:Type>
  <v8:Type>cfg:CatalogRef.ИндивидуальныеПредприниматели</v8:Type>
  <v8:Type>cfg:CatalogRef.Контрагенты</v8:Type>
</Type>
```

### 9.3. ValueTable / ValueTree с колонками

```xml
<Attribute name="Строки" id="5">
  <Type>
    <v8:Type>v8:ValueTable</v8:Type>
  </Type>
  <Columns>
    <Column name="Номенклатура" id="1">
      <Title>...</Title>
      <Type>
        <v8:Type>cfg:CatalogRef.Номенклатура</v8:Type>
      </Type>
    </Column>
    <Column name="Количество" id="2">
      <Type>
        <v8:Type>xs:decimal</v8:Type>
        <v8:NumberQualifiers>
          <v8:Digits>10</v8:Digits>
          <v8:FractionDigits>3</v8:FractionDigits>
          <v8:AllowedSign>Nonnegative</v8:AllowedSign>
        </v8:NumberQualifiers>
      </Type>
    </Column>
  </Columns>
</Attribute>
```

У `<Column>` дочерние элементы: `Title`, `Type` и редко `FunctionalOptions`, `Edit`, `View` (формат как у реквизита).

#### Дополнительные колонки табличных частей (AdditionalColumns)

Если главный реквизит — объект с табличными частями, в его `<Columns>` описываются колонки, **добавленные формой** к табличной части. Они группируются по табличной части элементом `<AdditionalColumns table="…">` (проверено на выгрузках 2.11: 850 блоков; у 567 реквизитов вместе с обычными `<Column>`, у 179 — только `AdditionalColumns`):

```xml
<Attribute name="Объект" id="1">
  <Type>
    <v8:Type>cfg:CatalogObject.Анд_Соискатели</v8:Type>
  </Type>
  <MainAttribute>true</MainAttribute>
  <SavedData>true</SavedData>
  <Columns>
    <AdditionalColumns table="Объект.Рекомендации">
      <Column name="Период" id="1">
        <Title>...</Title>
        <Type>...</Type>
      </Column>
    </AdditionalColumns>
  </Columns>
</Attribute>
```

Атрибут `table` — путь к табличной части от главного реквизита; внутри — обычные `<Column>`, к которым в `DataPath` элементов обращаются как к колонкам табличной части (`Объект.Рекомендации.Период`). Порядок в `<Columns>`: сначала `<Column>`, затем `<AdditionalColumns>`.

### 9.4. DynamicList — настройки динамического списка

Реквизит типа `cfg:DynamicList` несёт `<Settings xsi:type="DynamicList">` (здесь `DynamicList` — **без префикса**, тип из пространства имён по умолчанию `logform`). Проверено на выгрузках 2.11 (1585 списков):

```xml
<Attribute name="Список" id="1">
  <Type>
    <v8:Type>cfg:DynamicList</v8:Type>
  </Type>
  <MainAttribute>true</MainAttribute>
  <UseAlways>
    <Field>Список.Ref</Field>
  </UseAlways>
  <Settings xsi:type="DynamicList">
    <ManualQuery>false</ManualQuery>
    <DynamicDataRead>true</DynamicDataRead>
    <QueryText>ВЫБРАТЬ …</QueryText>                <!-- необязательный -->
    <MainTable>Catalog.АвтоматическиеСкидки</MainTable>  <!-- необязательный -->
    <AutoSaveUserSettings>false</AutoSaveUserSettings>  <!-- необязательный -->
    <ListSettings>
      <dcsset:filter>
        <dcsset:viewMode>Normal</dcsset:viewMode>
        <dcsset:userSettingID>dfcece9d-5077-440b-b6b3-45a5cb4538eb</dcsset:userSettingID>
      </dcsset:filter>
      <dcsset:order>...</dcsset:order>
      <dcsset:conditionalAppearance>...</dcsset:conditionalAppearance>
      <dcsset:itemsViewMode>Normal</dcsset:itemsViewMode>
      <dcsset:itemsUserSettingID>911b6018-f537-43e8-a417-da56b22f9aec</dcsset:itemsUserSettingID>
    </ListSettings>
  </Settings>
</Attribute>
```

Порядок строгий: `ManualQuery` · `DynamicDataRead` · [`QueryText`] · [`MainTable`] · [`AutoSaveUserSettings`] · `ListSettings`.

| Элемент | Обязательность в 2.11 | Описание |
|---------|----------------------|----------|
| `ManualQuery` | всегда | `true` — произвольный запрос |
| `DynamicDataRead` | всегда | Динамическое считывание |
| `QueryText` | 634 из 1585 | Текст запроса (экранированный текст, не CDATA). В 2.11 присутствует ровно при `ManualQuery=true`; upstream отмечает редкие списки с запросом и `ManualQuery=false` |
| `MainTable` | 1542 из 1585 | Основная таблица: `Catalog.X`, `Document.X`, `InformationRegister.X`… Отсутствует только у запросных списков (`ManualQuery=true`) |
| `AutoSaveUserSettings` | 30 из 1585 | Пишется только при отличии от умолчания (`true`), т.е. всегда со значением `false` |
| `ListSettings` | всегда | Настройки компоновщика (`dcsset:*`, грамматика СКД — [1c-dcs-spec.md](1c-dcs-spec.md)): `filter`, `order`, `conditionalAppearance`, `itemsViewMode`, `itemsUserSettingID` |

> В более новых версиях формата (по DSL upstream) в `Settings` бывают ещё `AutoFillAvailableFields`, `GetInvisibleFieldPresentations`, `KeyType`/`KeyField`, явные поля и параметры набора; в выгрузках 2.11 они не встречены. Парсер должен пропускать незнакомые дочерние элементы `Settings`.

---

## 10. Parameters — параметры формы

```xml
<Parameters>
  <Parameter name="ИмяПараметра">
    <Type>...</Type>                        <!-- идентично типам Attributes -->
    <KeyParameter>true</KeyParameter>       <!-- ключевой параметр -->
  </Parameter>
</Parameters>
```

Параметры **не имеют** атрибута `id`. Типы — те же, что для Attributes.

---

## 11. Commands — команды формы

```xml
<Commands>
  <Command name="ИмяКоманды" id="N">
    <Title>...</Title>                    <!-- multilang -->
    <ToolTip>...</ToolTip>                <!-- multilang -->
    <Picture>
      <xr:Ref>StdPicture.Refresh</xr:Ref>
      <xr:LoadTransparent>true</xr:LoadTransparent>
    </Picture>
    <Action>ИмяОбработчика</Action>       <!-- имя процедуры обработки -->
    <Shortcut>Ctrl+S</Shortcut>           <!-- клавиатурное сочетание -->
    <Representation>Auto | Picture | Text | PictureAndText | TextPicture | None | Compact</Representation>
    <CurrentRowUse>DontUse | Use | Auto</CurrentRowUse>
    <ModifiesData>true | false</ModifiesData>
    <ModifiesSavedData>true | false</ModifiesSavedData>
    <ChangedStateSavedData>true | false</ChangedStateSavedData>
    <Use>Auto</Use>
    <Mark>true | false</Mark>
    <ParameterUse>...</ParameterUse>
  </Command>
</Commands>
```

### CommandInterface — командный интерфейс формы

Последний дочерний элемент `<Form>` (после `Parameters`). Описывает **отличия** от автоматически сформированного командного интерфейса: скрытые глобальные команды, добавленные команды, перенос в другую группу. Проверено на выгрузках 2.11 (471 форма):

```xml
<CommandInterface>
  <NavigationPanel>
    <Item>
      <Command>CommonCommand.ПрисоединенныеФайлыКОбъекту</Command>
      <Type>Auto</Type>
      <CommandGroup>FormNavigationPanelImportant</CommandGroup>
      <Visible>
        <xr:Common>false</xr:Common>
      </Visible>
    </Item>
    <Item>
      <Command>InformationRegister.СчетаУчетаРасчетовСКонтрагентами.StandardCommand.OpenByValue.Контрагент</Command>
      <Type>Added</Type>
      <Attribute>Объект.Ref</Attribute>
      <CommandGroup>FormNavigationPanelGoTo</CommandGroup>
      <DefaultVisible>false</DefaultVisible>
      <Visible>
        <xr:Common>false</xr:Common>
        <xr:Value name="Role.ПолныеПрава">true</xr:Value>
      </Visible>
    </Item>
    <Item>
      <Command>1</Command>
      <Type>Auto</Type>
      <Index>3</Index>
      <DefaultVisible>false</DefaultVisible>
      <Visible>
        <xr:Common>false</xr:Common>
      </Visible>
    </Item>
  </NavigationPanel>
  <CommandBar>
    <Item>
      <Command>CommonCommand.ПоказатьДвиженияДокумента</Command>
      <Type>Added</Type>
      <Attribute>Items.Список.CurrentData.Ref</Attribute>
      <CommandGroup>FormCommandBarImportant</CommandGroup>
      <DefaultVisible>false</DefaultVisible>
    </Item>
  </CommandBar>
</CommandInterface>
```

- Панели: `<NavigationPanel>` (панель навигации формы) и `<CommandBar>` (командная панель формы); любая может отсутствовать, при наличии обеих — `NavigationPanel` первой (в 2.11: только `CommandBar` — 260, только `NavigationPanel` — 147, обе — 64).
- Порядок в `<Item>`: `Command` · `Type` · [`Attribute`] · [`CommandGroup`] · [`Index`] · [`DefaultVisible`] · [`Visible`]. `Command` и `Type` есть всегда.

| Элемент | Значения |
|---------|----------|
| `Command` | `CommonCommand.X`, `<Тип>.X.Command.Y`, `<Тип>.X.StandardCommand.Y` (в т.ч. `StandardCommand.OpenByValue`), а также безымянные внутренние ссылки: число (`0` — 344 раза, `1`…`4`) и `<число>:<UUID>` (550, чаще `0:<UUID>`); их семантика не установлена — парсер должен сохранять значение как есть и не требовать вида `Тип.Имя` |
| `Type` | `Auto` — команда из автоматического состава; `Added` — добавлена в форме |
| `Attribute` | Источник параметра команды: `Объект.Ref`, `Items.<Таблица>.CurrentData.<Поле>` |
| `CommandGroup` | `FormCommandBarImportant`, `FormCommandBarCreateBasedOn`, `FormNavigationPanelImportant`, `FormNavigationPanelGoTo`, `FormNavigationPanelSeeAlso`, `CommandGroup.<Имя>` (группа конфигурации), GUID (группа из расширения) |
| `Index` | Позиция в группе (int) |
| `DefaultVisible` | Видимость по умолчанию; в 2.11 встречено только `false` |
| `Visible` | xr-флаг: `<xr:Common>bool</xr:Common>` + 0..N `<xr:Value name="Role.Имя">bool</xr:Value>` (как `View`/`Edit` реквизита, §9) |

---

## 12. Ссылки на картинки

Три вида ссылок:

```xml
<!-- Стандартная картинка платформы -->
<xr:Ref>StdPicture.Refresh</xr:Ref>

<!-- Общая картинка конфигурации -->
<xr:Ref>CommonPicture.ЗаполнитьФорму</xr:Ref>

<!-- Картинка, встроенная в форму: файл Ext/Form/Items/<ИмяЭлемента>/Picture.png -->
<xr:Abs>Picture.png</xr:Abs>
```

`xr:Abs` содержит только имя файла; каталог определяется именем элемента, которому принадлежит свойство (`Picture`, `ValuesPicture`, `RowsPicture`, `HeaderPicture`, `ChoiceButtonPicture` — имя файла совпадает с именем свойства), см. §0. Проверено на выгрузках 2.11.

С прозрачностью:

```xml
<Picture>
  <xr:Ref>StdPicture.Print</xr:Ref>
  <xr:LoadTransparent>true</xr:LoadTransparent>
</Picture>
```

---

## 13. Ссылки на стили, цвета, шрифты

```xml
<!-- Стиль -->
<BackColor>style:FormBackColor</BackColor>

<!-- Web-цвет -->
<TextColor>web:Red</TextColor>

<!-- Windows-цвет -->
<BackColor>win:ButtonFace</BackColor>

<!-- Системный шрифт -->
<Font>sys:DefaultGUIFont</Font>
```

---

## 14. Рамки (Border)

```xml
<Border width="1">
  <v8ui:style xsi:type="v8ui:ControlBorderType">WithoutBorder</v8ui:style>
</Border>
```

Значения `ControlBorderType`: `WithoutBorder`, `WithBorder`.

---

## 15. DataPath — привязка к данным

Формат пути:

| Пример | Описание |
|--------|----------|
| `Объект.Организация` | Реквизит основного объекта формы |
| `Объект.Товары.Номенклатура` | Колонка табличной части объекта |
| `Отчет.НачалоПериода` | Параметр отчёта |
| `Запись.ОКОФ` | Поле записи регистра |
| `ТекстСообщения` | Реквизит формы верхнего уровня |

---

## 16. Статистика использования элементов

| Тип элемента | Частота |
|--------------|---------|
| UsualGroup | ~90% форм |
| Button | ~85% |
| InputField | ~80% |
| LabelDecoration | ~75% |
| CommandBar | ~70% |
| Table | ~60% |
| LabelField | ~60% |
| Pages / Page | ~55% |
| ButtonGroup | ~50% |
| CheckBoxField | ~45% |
| Popup | ~40% |
| PictureDecoration | ~40% |
| PictureField | ~15% |
| RadioButtonField | ~8.5% |
| CalendarField | ~5% |

---

## 17. Элементы, не встреченные в конфигурации

Следующие элементы управления существуют в платформе, но не использованы в БП 3.0:

- `TrackBarField`
- `ProgressBarField`
- `TextDocumentField`
- `SpreadSheetDocumentField`
- `HTMLDocumentField`
- `ChartField`
- `GanttChartField`
- `PlannerField`
- `GraphicalSchemaField`
- `FormattedDocumentField`
