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

**`ExtendedPresentation`** (multilang, обычно пустой `<ExtendedPresentation/>`) — последнее свойство после `UsePurposes`, но только у форм **обработок и отчётов** (`DataProcessors`, `Reports`: 1234 из 3982 форм объектов); у форм справочников, документов, регистров и прочих тега нет. У `CommonForm` есть всегда (361), между `UseStandardCommands` и `Explanation`. Непустой — 23 формы (в основном УПП). Проверено на выгрузках 2.11.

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

Всегда присутствует, `id="-1"` фиксирован. **Имя не фиксировано** (проверено на выгрузках 2.11, 4343 формы): `ФормаКоманднаяПанель` — 4277, пустое `name=""` — 45 (BUH 24, And 18, УПП 3), `Форма_КоманднаяПанель` — 15, `FormCommandBar` — 6 (УПП). Парсер должен искать панель по тегу `AutoCommandBar` — прямому потомку `<Form>`, а не по имени. В выгрузках встречены дочерние: `Autofill` (только `false`), `HorizontalAlign` (`Right`/`Center`), `ChildItems`. Свой `AutoCommandBar` есть и у каждой `Table` (§8.4).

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

Проверено на выгрузках 2.11 (4343 формы; число — сколько форм содержат событие). Порядок `<Event>` внутри `<Events>` произвольный.

| Имя события | Контекст | Форм | Описание |
|-------------|----------|-----:|----------|
| `OnCreateAtServer` | Сервер | 3443 | Создание формы на сервере (инициализация) |
| `OnOpen` | Клиент | 1197 | Открытие формы на клиенте |
| `NotificationProcessing` | Клиент | 782 | Обработка межформенных оповещений |
| `OnClose` | Клиент | 511 | При закрытии формы |
| `BeforeClose` | Клиент | 474 | Перед закрытием формы |
| `OnReadAtServer` | Сервер | 362 | При чтении объекта |
| `ChoiceProcessing` | Клиент | 287 | Обработка результата выбора |
| `AfterWriteAtServer` | Сервер | 266 | После записи на сервере |
| `BeforeWriteAtServer` | Сервер | 245 | Перед записью на сервере |
| `AfterWrite` | Клиент | 226 | После записи объекта |
| `FillCheckProcessingAtServer` | Сервер | 180 | Проверка заполнения |
| `BeforeWrite` | Клиент | 159 | Перед записью объекта |
| `BeforeLoadDataFromSettingsAtServer` | Сервер | 119 | Перед загрузкой данных из настроек (`SaveDataInSettings`) |
| `OnWriteAtServer` | Сервер | 67 | При записи на сервере |
| `OnSaveUserSettingsAtServer` | Сервер | 66 | Сохранение пользовательских настроек (отчёты) |
| `OnLoadDataFromSettingsAtServer` | Сервер | 57 | При загрузке данных из настроек |
| `OnLoadUserSettingsAtServer` | Сервер | 56 | Загрузка пользовательских настроек (отчёты) |
| `OnSaveDataInSettingsAtServer` | Сервер | 37 | При сохранении данных в настройках |
| `OnLoadVariantAtServer` | Сервер | 24 | Загрузка варианта отчёта |
| `OnReopen` | Клиент | 18 | Повторное открытие уже открытой формы |
| `NewWriteProcessing` | Клиент | 13 | Обработка записи нового объекта |
| `URLProcessing` | Клиент | 12 | Обработка навигационных ссылок |
| `ExternalEvent` | Клиент | 6 | Внешнее событие (внешняя компонента) |
| `OnSaveVariantAtServer` | Сервер | 4 | Сохранение варианта отчёта |
| `OnUpdateUserSettingSetAtServer` | Сервер | 4 | Обновление состава пользовательских настроек |
| `BeforeLoadVariantAtServer` | Сервер | 4 | Перед загрузкой варианта (только BUH) |
| `BeforeLoadUserSettingsAtServer` | Сервер | 3 | Перед загрузкой пользовательских настроек (только BUH; у `Table` — 99, §8.4) |
| `NavigationProcessing` | Клиент | 2 | Обработка навигации (только And) |
| `OnChangeDisplaySettings` | Клиент | 2 | Изменение параметров отображения (только And) |
| `ActivationProcessing` | Клиент | 1 | Обработка активизации (только And) |
| *GUID* | — | 19 | Событие с GUID вместо имени (30 событий), см. ниже |

Парсер не должен ограничиваться этим списком: имя события — произвольная строка (в т.ч. GUID).

### События с GUID-именем

Атрибут `name` у `<Event>` формы бывает GUID (19 форм в And, HelpDesk, BUH; у событий элементов — не встречено). Значение — имя обработчика, как у обычного события; сохранять как есть. Соответствие выведено по имени обработчика и совпадает во всех выгрузках (проверено на выгрузках 2.11):

| GUID | Обработчик (рус. имя события) | Форм |
|------|-------------------------------|-----:|
| `047d4d09-961c-4bdc-8519-eef10674c35b` | `ПослеЗаписи` | 6 |
| `390d5e4b-e732-4c88-8748-9e211a416984` | `ПриЧтенииНаСервере` | 1 |
| `7b15b3db-1cd0-4e1d-a74b-2c972c9e2226` | `ПриЗагрузкеПользовательскихНастроекНаСервере` | 2 |
| `87ce636e-9de6-4e42-9395-f0f189d08397` | `ПриЗагрузкеВариантаНаСервере` | 2 |
| `8a5894c9-d2ff-4c1d-b433-89cc352bbfbc` | `ПередЗаписью` | 3 |
| `9cc34712-da5f-4faa-a653-343d2085fbe8` | `ПередЗаписью` | 2 |
| `961ee7c6-0327-422b-adcb-97a90c46753d` | `ПриСохраненииПользовательскихНастроекНаСервере` | 2 |
| `bf0ac0e1-bcbb-4dfe-8fc4-0b1923b461a6` | `ПередЗаписьюНаСервере` | 9 |
| `c1bc0d3e-d35e-4207-a06b-ece68ed25314` | `ПриЗаписиНаСервере` | 2 |
| `d817bccf-504e-4133-a79a-dd16e3a4df73` | `ПриОбновленииСоставаПользовательскихНастроекНаСервере` | 1 |

GUID-события встречаются в формах, где одноимённое событие в текущем контексте недоступно (события записи в форме обработки или формы без основного реквизита-объекта, события настроек в форме хранилища настроек), и рядом с именованным событием того же обработчика (`8a5894c9…` и `BeforeWrite` → оба `ПередЗаписью` в форме справочника). Для `ПередЗаписью` встречено два разных GUID. Генератору создавать такие события не нужно; парсеру — сохранять.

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
├── RadioButtonField, SpreadSheetDocumentField, HTMLDocumentField, TextDocumentField,
│   FormattedDocumentField, ChartField, GanttChartField, PlannerField,
│   GraphicalSchemaField, ProgressBarField, TrackBarField   (листья, §8.17–§8.19)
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

### 7.4. ExtendedTooltip и ContextMenu — служебные дочерние элементы

Проверено на выгрузках 2.11 (110 510 `ExtendedTooltip`, 63 183 `ContextMenu`). Оба имеют `name` и `id` и входят в общую нумерацию `id` формы.

**Где присутствуют** (правило без исключений — у 100% элементов типа):

| Тип элемента | `ContextMenu` | `ExtendedTooltip` |
|--------------|:---:|:---:|
| `InputField`, `LabelField`, `CheckBoxField`, `RadioButtonField`, `PictureField`, `CalendarField`, `SpreadSheetDocumentField`, `HTMLDocumentField`, `TextDocumentField`, `FormattedDocumentField`, `ChartField`, `GanttChartField`, `PlannerField`, `GraphicalSchemaField`, `ProgressBarField`, `TrackBarField` | есть | есть |
| `LabelDecoration`, `PictureDecoration` | есть | есть |
| `Table` (+ свой `AutoCommandBar`) | есть | есть |
| `SearchStringAddition`, `SearchControlAddition`, `ViewStatusAddition` | есть | есть |
| `UsualGroup`, `Pages`, `Page`, `ColumnGroup`, `CommandBar`, `ButtonGroup`, `Popup`, `Button` | **нет** | есть |
| `AutoCommandBar`, `ContextMenu`, `ExtendedTooltip` | нет | нет |

Порядок — после всех свойств элемента, свойства после них не встречаются: `ContextMenu` → [`AutoCommandBar` у `Table`] → `ExtendedTooltip` → [у `Table`: `SearchStringAddition` → `ViewStatusAddition` → `SearchControlAddition`] → [`Events`] → [`ChildItems`]. То есть `Events` идёт **перед** `ChildItems` (у `Table`, `Pages`).

**ContextMenu** — командная панель контекстного меню. Обычно пустой тег `<ContextMenu name="…КонтекстноеМеню" id="N"/>`; иначе содержит только `Autofill` (730, `false`) и `ChildItems` (919: `Button`, `ButtonGroup`, `Popup`). Событий нет.

**ExtendedTooltip** — полноценная декорация-надпись (расширенная подсказка), обычно пустой тег `<ExtendedTooltip name="…РасширеннаяПодсказка" id="N"/>` (суффикс бывает и `ExtendedTooltip`). Встреченные свойства:

| Свойство | Кол-во | Примечание |
|----------|-------:|-----------|
| `Title` | 643 | multilang, `formatted="false"` или `"true"` (форматированная строка) |
| `AutoMaxWidth` | 85 | только `false`, только BUH |
| `Height`, `Width`, `MaxWidth` | 50 / 9 / 1 | |
| `HorizontalStretch` | 28 | |
| `VerticalAlign` | 26 | |
| `TextColor` | 22 | |
| `Border` | 10 | |
| `Font` | 9 | напр. `<Font ref="0" kind="StyleItem"/>` |
| `Events` | 23 | только `URLProcessing` (ссылки в форматированном `Title`) |

```xml
<ExtendedTooltip name="ПотребоватьСменуПароляПриВходеРасширеннаяПодсказка" id="328">
  <Events>
    <Event name="URLProcessing">ПотребоватьСменуПароляПриВходеРасширеннаяПодсказкаОбработкаНавигационнойСсылки</Event>
  </Events>
</ExtendedTooltip>
```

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

Уточнения по выгрузкам 2.11 (14 171 группа; проверено на выгрузках 2.11):

| Свойство | Значения в выгрузках | Примечание |
|----------|----------------------|-----------|
| `Group` | `Horizontal` 6950, `Vertical` 6287, `AlwaysHorizontal` 98 | `AlwaysVertical` не встречен; `InCell` — только у `ColumnGroup` (§8.15), `HorizontalIfPossible` — только у `Page` (§8.5) |
| `Behavior` | `Collapsible` 179, `PopUp` 1 | `Usual` — по умолчанию, не пишется |
| `Representation` | `None` 11045, `NormalSeparation` 1103, `StrongSeparation` 401 | `WeakSeparation` не встречен |
| `Collapsed` | `true` 144 | свёрнута при открытии (`Behavior=Collapsible`) |
| `CollapsedRepresentationTitle` | multilang, 43 | заголовок свёрнутой группы |
| `TitleDataPath` | 26 | путь к данным заголовка: `НадписьВидДоступа`, `Items.Программы.CurrentData.Наименование`; встречено и голое число (`43`) — сохранять как есть |
| `ChildItemsWidth` | `Equal`, `LeftNarrowest`, `LeftWide`, `LeftNarrow`… | |
| `ChildrenAlign` | `None`, `ItemsLeftTitlesLeft`, `ItemsLeftTitlesRight`, `ItemsRightTitlesLeft` | 8 |
| `ShowLeftMargin` | `false` | 14 |
| `VerticalSpacing` / `HorizontalSpacing` | `None`, `Half`, `Single`, `Double` | 32 / 8, **только BUH** |
| `GroupVerticalAlign` / `GroupHorizontalAlign` | `Top`/`Center`/`Bottom`, `Left`/`Right` | 22 / 38 (BUH и And) |
| `Shortcut`, `Format` | | редкие |

У `UsualGroup` нет `ContextMenu` и `Events` (§7.4). Теги «только BUH» — не признак другой версии формата (все выгрузки 2.11), а свойства, которые в остальных конфигурациях просто не меняли от значения по умолчанию; парсер обязан их принимать у любых элементов: `GroupVerticalAlign` встречен у 12 типов элементов (BUH; в And — у `UsualGroup`, `Button`), `VerticalSpacing`/`HorizontalSpacing` — у `UsualGroup` и `Page` (только BUH), `Representation=Compact` у `ButtonGroup` — только BUH (76).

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
  <EditMode>EnterOnInput | Directly</EditMode>   <!-- Enter — по умолчанию, не пишется -->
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
    <app:item name="Отбор.ВидРасходовНУ">
      <app:value xsi:type="FormChoiceListDesTimeValue">
        <Presentation/>
        <Value xsi:type="xr:DesignTimeRef">Enum.X.EnumValue.Y</Value>
      </app:value>
    </app:item>
  </ChoiceParameters>

  <!-- Стилизация -->
  <TextColor>style:... | web:... | win:...</TextColor>
  <BackColor>style:... | web:... | win:...</BackColor>
  <BorderColor>style:... | web:... | win:...</BorderColor>
  <Font>...</Font>

  <!-- События: см. таблицу ниже -->
  <Events>
    <Event name="OnChange">...</Event>
    <Event name="StartChoice">...</Event>
  </Events>
</InputField>
```

**События `InputField`** (проверено на выгрузках 2.11, 23 616 полей, 6965 с `Events`): `OnChange` 5797, `StartChoice` 1328, `ChoiceProcessing` 465, `AutoComplete` 294, `Clearing` 267, `TextEditEnd` 223, `Opening` 188, `Tuning` 62 (кнопка настройки), `StartListChoice` 16, `EditTextChange` 15 (изменение текста редактирования). Событий `OnEditEnd`, `DragCheck`, `Drag`, `DragStart` у `InputField` в выгрузках нет.

**`EditMode`**: `EnterOnInput` 12 576, `Directly` 71; значение `Enter` не пишется (по умолчанию). То же у `CheckBoxField`, `LabelField`, `PictureField`, `RadioButtonField`.

**Дополнительные свойства `InputField`** (сверх шаблона; проверено на выгрузках 2.11):

| Свойство | Кол-во | Значения / формат |
|----------|-------:|-------------------|
| `ChooseType` | 555 | `false` (запрет выбора типа у составного) |
| `ChoiceListButton` | 512 | `true` / `false` |
| `ChoiceList` | 469 | список `<xr:Item>` (`xr:Presentation`, `xr:CheckState`, `<xr:Value xsi:type="FormChoiceListDesTimeValue">` с `<Presentation>` multilang и `<Value xsi:type="xs:decimal\|xs:string\|xs:boolean\|xr:DesignTimeRef\|v8:FixedArray">`) |
| `EditFormat`, `Format` | 468 / 292 | multilang-строка формата (`ДФ=ЧЧ:мм`, `БЛ=…; БИ=…`) |
| `FooterHorizontalAlign`, `HeaderHorizontalAlign` | 387 / 433 | колонка таблицы |
| `ShowInHeader`, `ShowInFooter`, `FixingInTable` (`Left`), `AutoCellHeight`, `CellHyperlink`, `HeaderPicture` | | колонка таблицы |
| `FooterDataPath` | 268 | путь к итогу подвала: `Объект.НДФЛ.TotalНалог` |
| `DropListWidth` | 215 | число (`40`, `9`…); в основном BUH (182) |
| `AutoChoiceIncomplete` | 189 | `true` / `false` |
| `MinValue` / `MaxValue` | 150 / 96 | `<MinValue xsi:type="xs:decimal">0</MinValue>` |
| `ChoiceParameters` | 149 | `<app:item name="Отбор.X"><app:value xsi:type="FormChoiceListDesTimeValue">` (`Presentation` + `Value`, как элемент `ChoiceList`); тега `v8:Parameter` нет |
| `ChoiceParameterLinks` | 147 | `<xr:Link><xr:Name>Отбор.Владелец</xr:Name><xr:DataPath xsi:type="xs:string">Объект.Owner</xr:DataPath><xr:ValueChange>Clear</xr:ValueChange></xr:Link>` |
| `WarningOnEditRepresentation` / `WarningOnEdit` | 130 / 38 | `Show` / `DontShow`; текст — multilang |
| `ChoiceButtonRepresentation` | 106 | `ShowInInputField`, `ShowInDropList`, `ShowInDropListAndInInputField` |
| `QuickChoice` | 103 | `true` / `false` |
| `EditTextUpdate` | 98 | `OnValueChange`, `DontUse` |
| `ChoiceHistoryOnInput` | 68 | `DontUse` (единственное встреченное) |
| `TypeLink` | 61 | `<xr:DataPath>Items.Т.CurrentData.Тип</xr:DataPath><xr:LinkItem>0</xr:LinkItem>`; в основном BUH |
| `ChoiceButtonPicture` | 60 | картинка (`xr:Ref`/`xr:Abs`, §12) |
| `TypeDomainEnabled` | 39 | `false` |
| `IncompleteChoiceMode` | 38 | `OnActivate` |
| `FooterFont`, `FooterText`, `TitleBackColor` | 33 / 10 / 6 | |
| `AvailableTypes` | 20 | список `<v8:Type>` |
| `MarkNegatives` | 20 | `true` |
| `ChoiceForm` | 18 | имя формы выбора |
| `ChoiceListHeight` | 16 | число строк |

### 8.3. Button — кнопка

```xml
<Button name="..." id="...">
  <Type>CommandBarButton | UsualButton | Hyperlink | CommandBarHyperlink</Type>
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

  <ExtendedTooltip name="..." id="..."/>   <!-- всегда; ContextMenu и Events у кнопки нет -->
</Button>
```

Проверено на выгрузках 2.11 (21 036 кнопок):
- **`Events` у `Button` нет ни разу** — действие задаётся только командой (`CommandName` → `<Command>` с `<Action>`, §11). Нет и `ContextMenu`; `ExtendedTooltip` есть у всех.
- `Type`, `CommandName`, `ExtendedTooltip` — у всех кнопок. `Type`: `CommandBarButton` 18 020, `UsualButton` 2198, `Hyperlink` 815, **`CommandBarHyperlink`** 3 (гиперссылка в командной панели).
- `DataPath` (1138) — параметр команды; бывает путём к реквизиту или к элементу формы с префиксом `Items.` (`Items.Список.CurrentData.Ref`, 628) и `~Items.` (4), см. §15.
- Прочие встреченные: `SkipOnInput`, `LocationInCommandBar`, `Representation`, `Title`, `DefaultButton`, `Picture`, `Enabled`, `Width`/`Height`, `TextColor`/`BackColor`/`BorderColor`/`Font`, `Visible`/`UserVisible`, `ToolTipRepresentation`, `DefaultItem`, `GroupHorizontalAlign`/`GroupVerticalAlign`, `AutoMaxWidth`, `Check` (18, кнопка-флажок), `PictureLocation`.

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
  <TitleLocation>Top | Left | Auto | None</TitleLocation>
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

  <!-- События (перед ChildItems, §7.4); полный список — ниже -->
  <Events>
    <Event name="Selection">...</Event>
    <Event name="OnActivateRow">...</Event>
  </Events>
</Table>
```

Проверено на выгрузках 2.11 (3832 таблицы).

**Обязательные дочерние элементы** (у 100% таблиц, в этом порядке, после свойств): `ContextMenu`, `AutoCommandBar`, `ExtendedTooltip`, `SearchStringAddition`, `ViewStatusAddition`, `SearchControlAddition`; затем необязательные `Events` (2133) и `ChildItems` (3659; таблица без колонок — 173). `DataPath` — у всех (у 13 — с префиксом `Items.`).

**Блок свойств динамического списка.** У таблицы, привязанной к реквизиту `cfg:DynamicList` (1578), — и только у неё — всегда есть 9 тегов подряд: `AutoRefresh`, `AutoRefreshPeriod` (обычно `60`), `Period`, `ChoiceFoldersAndItems`, `RestoreCurrentRow`, `TopLevelParent` (`xsi:nil="true"`), `ShowRoot`, `AllowRootChoice`, `UpdateOnDataChange` (`Auto`); за ними необязательный `UserSettingsGroup` (448), затем `ContextMenu`:

```xml
<AutoRefresh>false</AutoRefresh>
<AutoRefreshPeriod>60</AutoRefreshPeriod>
<Period>
  <v8:variant xsi:type="v8:StandardPeriodVariant">Custom</v8:variant>
  <v8:startDate>0001-01-01T00:00:00</v8:startDate>
  <v8:endDate>0001-01-01T00:00:00</v8:endDate>
</Period>
<ChoiceFoldersAndItems>Items</ChoiceFoldersAndItems>
<RestoreCurrentRow>false</RestoreCurrentRow>
<TopLevelParent xsi:nil="true"/>
<ShowRoot>true</ShowRoot>
<AllowRootChoice>false</AllowRootChoice>
<UpdateOnDataChange>Auto</UpdateOnDataChange>
<UserSettingsGroup>ГруппаБыстрыеОтборы</UserSettingsGroup>
```

**Свойства таблицы сверх шаблона:**

| Свойство | Кол-во | Значения |
|----------|-------:|----------|
| `Representation` | 2989 | `List` 2381, `Tree` 608 (`HierarchicalList` не встречен) |
| `RowFilter` | 1519 | всегда `<RowFilter xsi:nil="true"/>` |
| `InitialTreeView` | 1293 | `ExpandTopLevel`, `ExpandAllLevels` |
| `ChoiceMode` | 601 | `true` (таблица в режиме выбора) |
| `RestoreCurrentRow` | 1578 | `false` 1555, `true` 23 |
| `UserSettingsGroup` | 448 | имя группы формы для пользовательских настроек; бывает `1:<UUID>` (13) |
| `SelectionMode` | 331 | `SingleRow` (`MultiRow` — по умолчанию) |
| `RowSelectionMode` | 230 | `Row` |
| `TitleLocation` | 174 | `Top`, `Left`, **`Auto`** (31; `Auto` встречен только у `Table`) |
| `ViewMode` | 124 | `QuickAccess`, `All` |
| `SettingsNamedItemDetailedRepresentation` | 112 | `false` (в основном BUH) |
| `InitialListView` | 86 | `Beginning`, `End` |
| `SearchOnInput` | 74 | `Use`, `DontUse` |
| `AutoAddIncomplete` | 63 | `false`, `true` |
| `HorizontalScrollBar` / `VerticalScrollBar` | 50 / 9 | `DontUse`, `UseAlways` |
| `Output` | 40 | `Enable`, `Disable` |
| `MultipleChoice` | 35 | `true` |
| `CurrentRowUse` | 22 | `SelectionPresentationAndChoice`, `SelectionPresentation`, `Choice` (только BUH) |
| `RowInputMode` | 15 | `AfterCurrentRow` |
| `HeaderHeight`, `FooterHeight`, `TitleFont`, `TitleHeight`, `TitleTextColor`, `Shortcut` | | редкие |

Значения панелей: `SearchStringLocation` — `None`/`CommandBar`/`Top`; `ViewStatusLocation` — `None`/`Top`; `SearchControlLocation` — `None`/`CommandBar`; `CommandBarLocation` — `None`/`Top`/`Bottom`; `FileDragMode` — `AsFile` (3828).

**События таблицы** (2133 таблицы с `Events`):

| Событие | Кол-во | | Событие | Кол-во |
|---------|-------:|-|---------|-------:|
| `Selection` | 859 | | `ValueChoice` | 81 |
| `OnActivateRow` | 664 | | `Drag` | 71 |
| `BeforeAddRow` | 503 | | `ChoiceProcessing` | 69 |
| `BeforeRowChange` | 360 | | `DragCheck` | 68 |
| `OnChange` | 325 | | `DragStart` | 38 |
| `BeforeDeleteRow` | 253 | | `BeforeEditEnd` | 35 |
| `OnStartEdit` | 229 | | `OnActivateCell` | 21 |
| `OnEditEnd` | 170 | | `DragEnd` | 13 |
| `AfterDeleteRow` | 106 | | `NewWriteProcessing`, `BeforeExpand` | 10 / 10 |
| `BeforeLoadUserSettingsAtServer` | 99 (только BUH) | | `OnActivateField` | 7 |
| `OnGetDataAtServer` | 3 | | `OnCurrentParentChange`, `BeforeCollapse` | 2 / 1 |

Окончание перетаскивания — **`DragEnd`**, события `Drop` в выгрузках нет.

### 8.5. Pages / Page — вкладки

```xml
<Pages name="..." id="...">
  <PagesRepresentation>None | TabsOnTop | TabsOnBottom | TabsOnLeftHorizontal | TabsOnRightHorizontal</PagesRepresentation>

  <Events>
    <Event name="OnCurrentPageChange">...</Event>
  </Events>

  <ChildItems>
    <Page name="..." id="...">
      <Title>...</Title>
      <Picture>
        <xr:Ref>StdPicture.Name</xr:Ref>
      </Picture>
      <Group>Horizontal | HorizontalIfPossible | AlwaysHorizontal</Group>
      <ShowTitle>true | false</ShowTitle>
      <TitleDataPath>Объект.Товары.RowsCount</TitleDataPath>
      <ChildItemsWidth>LeftWidest | RightWidest | Equal</ChildItemsWidth>

      <ExtendedTooltip name="..." id="..."/>
      <ChildItems>
        <!-- Любые UI-элементы -->
      </ChildItems>
    </Page>
  </ChildItems>
</Pages>
```

Проверено на выгрузках 2.11 (1407 `Pages`, 4185 `Page`):
- `PagesRepresentation` (902): `None` 888, `TabsOnLeftHorizontal` 7, `TabsOnBottom` 6, `TabsOnRightHorizontal` 1; `TabsOnTop` — по умолчанию, не пишется. Значений `TabsOnLeft`/`TabsOnRight` без суффикса нет.
- `Pages`: единственное событие `OnCurrentPageChange` (95); `Events` стоит перед `ChildItems`. Встречаются также `EnableContentChange`, `ToolTipRepresentation`, `GroupVerticalAlign` (BUH).
- `Page.Group` (550): `Horizontal` 424, **`HorizontalIfPossible`** 99 (только у `Page`), `AlwaysHorizontal` 27; нет тега — вертикально.
- `Page.TitleDataPath` (218) — данные в заголовке вкладки, чаще `Объект.<ТЧ>.RowsCount` (число строк). Также `Picture`, `BackColor`, `HorizontalSpacing`/`VerticalSpacing` (BUH), `ScrollOnCompress`.
- У `Pages` и `Page` нет `ContextMenu`; у `Page` нет `Events`.

### 8.6. CommandBar — командная панель

```xml
<CommandBar name="..." id="...">
  <HorizontalLocation>Left | Center | Right</HorizontalLocation>
  <CommandSource>Form | FormCommandPanelGlobalCommands | Item.ИмяТаблицы</CommandSource>
  <EnableContentChange>true | false</EnableContentChange>

  <ExtendedTooltip name="..." id="..."/>
  <ChildItems>
    <!-- Button, ButtonGroup, Popup, *Addition -->
  </ChildItems>
</CommandBar>
```

Проверено на выгрузках 2.11 (1446 панелей): `CommandSource` (466) — `Form` 425, `FormCommandPanelGlobalCommands` 5 или **`Item.<ИмяЭлемента>`** (`Item.Список`, `Item.Содержание` — команды таблицы формы). `HorizontalLocation`: `Right`, `Center`. Тегов `Autofill` и `VerticalLocation` у `CommandBar` в выгрузках нет. Событий и `ContextMenu` нет.

### 8.7. ButtonGroup — группа кнопок

```xml
<ButtonGroup name="..." id="...">
  <CommandSource>Form | FormCommandPanelGlobalCommands | Item.ИмяЭлемента</CommandSource>
  <Representation>Compact</Representation>

  <ExtendedTooltip name="..." id="..."/>
  <ChildItems>
    <!-- Button, ButtonGroup, Popup -->
  </ChildItems>
</ButtonGroup>
```

Проверено на выгрузках 2.11 (2607 групп): `CommandSource` (625) — `FormCommandPanelGlobalCommands` 266, `Form` 131, `Item.<Имя>` (`Item.Отборы` 37, `Item.Список` 33…); значения `CommandPanel` нет. `Representation` встречен только в BUH (76) и только `Compact`. У `ButtonGroup` бывает XML-атрибут `DisplayImportance="Usual"` (88, §7.2). Событий и `ContextMenu` нет.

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
  <CheckBoxType>Auto | CheckBox | Tumbler</CheckBoxType>
  <EditMode>EnterOnInput | Directly</EditMode>
  <ThreeState>true</ThreeState>

  <ContextMenu name="..." id="..."/>
  <ExtendedTooltip name="..." id="..."/>
  <Events>
    <Event name="OnChange">...</Event>
  </Events>
</CheckBoxField>
```

Проверено на выгрузках 2.11 (3572 флажка): `CheckBoxType` (3524) — `Auto` 3497, **`CheckBox`** 15 (именно так, с заглавной `B`), `Tumbler` 12. `EditMode` — `EnterOnInput` 771, `Directly` 171. **`ThreeState`** (48, только `true`) — флажок с тремя состояниями. Как колонка таблицы: `ShowInHeader`, `HeaderPicture`, `HeaderHorizontalAlign`, `FooterHorizontalAlign`, `FixingInTable`, `ShowInFooter`. Также `EditFormat` (24, multilang `БЛ=…; БИ=…`), `WarningOnEditRepresentation`, `EqualItemsWidth`, `ItemWidth`. Единственное событие — `OnChange` (1319).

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
  </Events>
</PictureField>
```

Проверено на выгрузках 2.11 (574 поля): единственное встреченное событие — `Click` (16); `StartDrag`/`DragCheck`/`Drag` у `PictureField` не встречены. Также `PictureSize` (`Proportionally`, `AutoSize`, `Stretch`), `HeaderPicture`, `EditMode`, `FileDragMode` (`AsFile`).

### 8.14. CalendarField — календарь

```xml
<CalendarField name="..." id="...">
  <DataPath>Реквизит.Дата</DataPath>
  <TitleLocation>Left | Right | Top | Bottom | None</TitleLocation>
  <WidthInMonths>N</WidthInMonths>
  <HeightInMonths>N</HeightInMonths>
  <ShowCurrentDate>true | false</ShowCurrentDate>
  <ShowMonthsPanel>true | false</ShowMonthsPanel>
  <SelectionMode>Interval</SelectionMode>

  <ContextMenu name="..." id="..."/>
  <ExtendedTooltip name="..." id="..."/>
  <Events>
    <Event name="Selection">...</Event>
    <Event name="OnPeriodOutput">...</Event>
  </Events>
</CalendarField>
```

Проверено на выгрузках 2.11 (12 полей: And 4, HelpDesk 4, BUH 4): размер в месяцах — `WidthInMonths` (6) и **`HeightInMonths`** (4), тега `HeightInWeeks` нет; `BeginOfRepresentationPeriod`/`EndOfRepresentationPeriod` не встречены. Также `ShowCurrentDate` (`false`), `ShowMonthsPanel`, `SelectionMode` (`Interval`), `Border`. События: `OnPeriodOutput` 5, `Selection` 5, `OnChange` 4, `OnActivateDate` 2.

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

### 8.17. RadioButtonField — переключатель

```xml
<RadioButtonField name="ВариантЗаполнения" id="12">
  <DataPath>ВариантЗаполнения</DataPath>
  <TitleLocation>None</TitleLocation>
  <RadioButtonType>Auto | Tumbler | RadioButtons</RadioButtonType>
  <ColumnsCount>1</ColumnsCount>
  <ChoiceList>
    <xr:Item>
      <xr:Presentation/>
      <xr:CheckState>0</xr:CheckState>
      <xr:Value xsi:type="FormChoiceListDesTimeValue">
        <Presentation>...</Presentation>          <!-- multilang -->
        <Value xsi:type="xs:decimal">1</Value>
      </xr:Value>
    </xr:Item>
  </ChoiceList>
  <ContextMenu name="..." id="..."/>
  <ExtendedTooltip name="..." id="..."/>
  <Events>
    <Event name="OnChange">...</Event>
  </Events>
</RadioButtonField>
```

Проверено на выгрузках 2.11 (530 полей во всех выгрузках, кроме УТ): `RadioButtonType` — у всех 530; `ChoiceList` — 526 (формат — как у `InputField`, §8.2); `ColumnsCount` 264 (`1`…`4`); также `EqualColumnsWidth`, `ItemWidth`, `ItemHeight`, `ItemTitleHeight`, `EditMode` (`EnterOnInput`), `ToolTipRepresentation`, `VerticalAlign`. Единственное событие — `OnChange` (400).

### 8.18. SpreadSheetDocumentField — поле табличного документа

```xml
<SpreadSheetDocumentField name="ТабличныйДокумент" id="5">
  <DataPath>ТабличныйДокумент</DataPath>              <!-- реквизит типа mxl:SpreadsheetDocument -->
  <TitleLocation>None</TitleLocation>
  <VerticalScrollBar>true</VerticalScrollBar>
  <HorizontalScrollBar>true</HorizontalScrollBar>
  <ViewScalingMode>Normal</ViewScalingMode>
  <SelectionShowMode>WhenActive</SelectionShowMode>
  <ContextMenu name="..." id="..."/>
  <ExtendedTooltip name="..." id="..."/>
  <Events>
    <Event name="Selection">...</Event>
    <Event name="DetailProcessing">...</Event>
  </Events>
</SpreadSheetDocumentField>
```

Проверено на выгрузках 2.11 (333 поля): `VerticalScrollBar` и `HorizontalScrollBar` — у всех, **булевы** (`true`/`false`, в отличие от `Table`, где это перечисление); `ViewScalingMode` (`Normal`) 83, `SelectionShowMode` (`WhenActive`) 41, `ShowGroups`, `ShowHeaders`, `ShowGrid`, `Protection`, `Edit`, `Output` (`Enable`), `EnableStartDrag`/`EnableDrag`, `CommandSet`. События: `Selection` 105, `DetailProcessing` 92, `OnChangeAreaContent` 79, `OnActivate` 57, `AdditionalDetailProcessing` 40, `OnChange` 1.

### 8.19. Прочие поля: HTML, текст, диаграммы, планировщик, индикаторы

Общая структура — как у поля: `DataPath`, свойства, затем `ContextMenu` → `ExtendedTooltip` → [`Events`]; `TitleLocation` почти всегда `None`. Проверено на выгрузках 2.11:

| Элемент | Кол-во | Специфичные свойства | События |
|---------|-------:|----------------------|---------|
| `HTMLDocumentField` | 136 | `Output`, `WarningOnEditRepresentation`, `EditMode`; бывает атрибут `DisplayImportance` | `OnClick` 82, `DocumentComplete` 15, `OnChange` 3 |
| `ChartField` | 34 | — (настройки диаграммы — в `Settings xsi:type="d4p1:Chart"` реквизита, §9) | `Selection` 4, `DetailProcessing` 4 |
| `TextDocumentField` | 24 | `ReadOnly`, `EditMode` | `OnChange` 1 |
| `FormattedDocumentField` | 20 | `CommandSet`, `AutoMaxHeight`, `EditMode` | `OnChange` 4 |
| `ProgressBarField` | 15 | `ShowPercent` (`true`) | — |
| `TrackBarField` | 5 | `MaxValue`, `Step`, `LargeStep`, `MarkingStep`, `MarkingAppearance` (`DontShow`/`BothSides`) | `OnChange` 4 |
| `GanttChartField` | 3 | — (`Settings xsi:type="d4p1:GanttChart"`) | `Selection`, `DetailProcessing`, `OnIntervalEditEnd` |
| `PlannerField` | 3 | `EnableDrag` (`Settings xsi:type="pl:Planner"`) | `BeforeCreate`, `BeforeDelete`, `BeforeStartEdit`, `BeforeStartQuickEdit`, `OnEditEnd`, `OnCurrentRepresentationPeriodChange`, `DragCheck`, `Drag` |
| `GraphicalSchemaField` | 1 | `Edit` (`false`) | `Selection` |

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

**`<Settings>` не только у `DynamicList`** (проверено на выгрузках 2.11): `DynamicList` 1585, `v8:TypeDescription` 287, `mxl:SpreadsheetDocument` 27, `d4p1:Chart` 30, `pl:Planner` 3, `d4p1:GanttChart` 2.

- `xsi:type="v8:TypeDescription"` — тип элементов у реквизита `v8:ValueListType` (список значений); содержимое — как у `<Type>` (`v8:Type`, `v8:TypeSet`, `v8:StringQualifiers`/`NumberQualifiers`/`DateQualifiers`):

  ```xml
  <Attribute name="ВариантыОтчетов" id="4">
    <Type><v8:Type>v8:ValueListType</v8:Type></Type>
    <Settings xsi:type="v8:TypeDescription">
      <v8:Type>cfg:CatalogRef.ВариантыОтчетов</v8:Type>
    </Settings>
  </Attribute>
  ```

- `xsi:type="mxl:SpreadsheetDocument"` — встроенный (начальный) табличный документ реквизита типа `mxl:SpreadsheetDocument`. Префикс `mxl` объявлен **локально на самом `<Settings>`** (§1); содержимое — в грамматике табличного документа ([1c-spreadsheet-spec.md](1c-spreadsheet-spec.md)), обычно пустой документ:

  ```xml
  <Settings xmlns:mxl="http://v8.1c.ru/8.2/data/spreadsheet" xsi:type="mxl:SpreadsheetDocument">
    <mxl:columns>
      <mxl:size>0</mxl:size>
    </mxl:columns>
    <mxl:vgRows>0</mxl:vgRows>
  </Settings>
  ```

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
    <FunctionalOptions>
      <Item>FunctionalOption.СтандартныеПодсистемыВЛокальномРежиме</Item>
    </FunctionalOptions>
  </Command>
</Commands>
```

Проверено на выгрузках 2.11: у команд формы встречены только `Title`, `ToolTip`, `Action`, `CurrentRowUse`, `Picture`, `Representation`, `ModifiesSavedData`, `Shortcut`, **`FunctionalOptions`** (263 — команда видна только при включённой функциональной опции; формат как у реквизита, §9) и `Use` (129). Тегов `ModifiesData`, `ChangedStateSavedData`, `Mark`, `ParameterUse` в выгрузках нет.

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
| `Items.Список.CurrentData.Ref` | Данные **элемента формы** (текущая строка таблицы) |
| `~Список.Сотрудник` | Поле динамического списка с префиксом `~` |
| `~Items.Список.CurrentData.Ref` | Комбинация обоих префиксов |

Префиксы (проверено на выгрузках 2.11, 45 тыс. `DataPath`): `Items.` — 874 (`Button` 628 — параметр команды, `InputField` 124, `LabelField` 66, `Table` 13, `CheckBoxField` 4); `~` — 122 (`LabelField` 102, `CheckBoxField` 19, `InputField` 1); `~Items.` — 4 (`Button`, HelpDesk). Значение `~` у полей формы не установлено точно (тот же префикс — в `UseAlways`, §9); парсер должен снимать префикс при разрешении пути и сохранять его. `Items.<Элемент>.CurrentData.<Поле>` встречается также в `TitleDataPath`, `TypeLink/xr:DataPath` и `CommandInterface/Item/Attribute`.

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

Число элементов по выгрузкам 2.11 (4343 формы): `ExtendedTooltip` 110 510, `ContextMenu` 63 183, `InputField` 23 616, `Button` 21 036, `UsualGroup` 14 171, `LabelField` 11 713, `AutoCommandBar` 8175, `LabelDecoration` 5729, `Page` 4185, `Table` 3832 (и столько же каждого `*Addition`), `CheckBoxField` 3572, `ButtonGroup` 2607, `ColumnGroup` 1558, `PictureDecoration` 1473, `CommandBar` 1446, `Pages` 1407, `Popup` 917, `PictureField` 574, `RadioButtonField` 530, `SpreadSheetDocumentField` 333, `HTMLDocumentField` 136, `ChartField` 34, `TextDocumentField` 24, `FormattedDocumentField` 20, `ProgressBarField` 15, `CalendarField` 12, `TrackBarField` 5, `GanttChartField` 3, `PlannerField` 3, `GraphicalSchemaField` 1.

---

## 17. Редкие элементы управления

В исходной версии спецификации (БП 3.0) элементы `TrackBarField`, `ProgressBarField`, `TextDocumentField`, `SpreadSheetDocumentField`, `HTMLDocumentField`, `ChartField`, `GanttChartField`, `PlannerField`, `GraphicalSchemaField`, `FormattedDocumentField` считались не встреченными. В выгрузках 2.11 встречены **все**; описаны в §8.17–§8.19, количества — в §16. Проверено на выгрузках 2.11.
