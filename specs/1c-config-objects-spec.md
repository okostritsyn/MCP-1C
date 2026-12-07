# Спецификация формата XML объектов метаданных конфигурации 1С

Формат: XML-выгрузка конфигурации 1С:Предприятие 8.3 (Конфигуратор → Конфигурация → Выгрузить конфигурацию в файлы).
Проверенный диапазон версий формата: `2.17` (платформа 8.3.24) … `2.21` (8.5); дополнительно проверено на выгрузках `2.11` (по лестнице — платформа 8.3.18). Полная лестница — [1c-configuration-spec.md §7.1](1c-configuration-spec.md#71-лестница-версий).

Источники: выгрузки ERP 2, Бухгалтерия предприятия (платформы 8.3.24–8.3.27); проверено на выгрузках 2.11 (пять типовых и отраслевых конфигураций, в т.ч. УПП, УТ, БП).

> **Версия формата.** Парсер не должен зависеть от значения атрибута `version`: все описанные ниже структуры одинаково читаются в выгрузках `2.11`–`2.21`. Элементы, появившиеся позже, помечены версией (см. [§27](#27-различия-версий-платформы)); в выгрузках 2.11 их просто нет.

> **Связанные спецификации:**
> - Корневая структура конфигурации — [1c-configuration-spec.md](1c-configuration-spec.md)
> - Подсистемы и командный интерфейс — [1c-subsystem-spec.md](1c-subsystem-spec.md)
> - Сводный индекс — [1c-specs-index.md](1c-specs-index.md)

---

## 1. Общая структура выгрузки

### 1.1. Верхний уровень каталогов

```
Configuration.xml                  # Корневой файл конфигурации
ConfigDumpInfo.xml                 # Служебный файл выгрузки
Catalogs/                          # Справочники
Documents/                         # Документы
InformationRegisters/              # Регистры сведений
AccumulationRegisters/             # Регистры накопления
AccountingRegisters/               # Регистры бухгалтерии
CalculationRegisters/              # Регистры расчёта
ChartsOfAccounts/                  # Планы счетов
ChartsOfCharacteristicTypes/       # Планы видов характеристик
ChartsOfCalculationTypes/          # Планы видов расчёта
BusinessProcesses/                 # Бизнес-процессы
Tasks/                             # Задачи
ExchangePlans/                     # Планы обмена
DocumentJournals/                  # Журналы документов
Enums/                             # Перечисления
Reports/                           # Отчёты
DataProcessors/                    # Обработки
Constants/                         # Константы
CommonModules/                     # Общие модули
CommonAttributes/                  # Общие реквизиты
CommonCommands/                    # Общие команды
CommonForms/                       # Общие формы
CommonPictures/                    # Общие картинки
CommonTemplates/                   # Общие макеты
CommandGroups/                     # Группы команд
DefinedTypes/                      # Определяемые типы
DocumentNumerators/                # Нумераторы документов
EventSubscriptions/                # Подписки на события
FilterCriteria/                    # Критерии отбора
FunctionalOptions/                 # Функциональные опции
FunctionalOptionsParameters/       # Параметры функциональных опций
HTTPServices/                      # HTTP-сервисы
Languages/                         # Языки
Roles/                             # Роли
ScheduledJobs/                     # Регламентные задания
SessionParameters/                 # Параметры сеанса
SettingsStorages/                  # Хранилища настроек
StyleItems/                        # Элементы стиля
Styles/                            # Стили
Subsystems/                        # Подсистемы
WebServices/                       # Web-сервисы
WSReferences/                      # WS-ссылки
XDTOPackages/                      # XDTO-пакеты
Ext/                               # Расширение конфигурации
```

### 1.2. Структура каталога объекта метаданных

Каждый объект метаданных (справочник, документ и т.д.) описывается файлом `<ИмяОбъекта>.xml` в каталоге вида (`Catalogs/`, `Documents/`, …) и, если у него есть модули, формы, макеты и т.п., — одноимённым подкаталогом рядом с ним:

```
<ИмяОбъекта>.xml               # Корневой XML — определение объекта (рядом с каталогом, не внутри)
<ИмяОбъекта>/
├── Ext/
│   ├── ObjectModule.bsl      # Модуль объекта (опционально)
│   ├── ManagerModule.bsl     # Модуль менеджера (опционально)
│   ├── ValueManagerModule.bsl # Модуль менеджера значения — только для констант (опционально)
│   ├── RecordSetModule.bsl   # Модуль набора записей — для регистров (опционально)
│   ├── Predefined.xml        # Предопределённые элементы (опционально)
│   ├── Help.xml              # Метаданные справки: список <Page>ru</Page><Page>uk</Page>… (опционально)
│   ├── Help/
│   │   ├── ru.html           # HTML-страница справки — по файлу на язык (<lang>.html)
│   │   ├── uk.html           # …например, украинская (УПП, УТ, BUH)
│   │   └── _files/           # Картинки и прочие ресурсы страниц (опционально)
│   ├── Flowchart.xml         # Карта маршрута — только для бизнес-процессов (§13.3)
│   ├── Flowchart/Items/<Элемент>/Picture.gif  # Картинки декораций карты маршрута (§13.3)
│   ├── Schedule.xml          # Расписание — только для регламентных заданий (§22.2)
│   ├── Aggregates.xml        # Агрегаты — только для регистров накопления (§9.9)
│   └── Content.xml           # Состав плана обмена — только для планов обмена
├── Forms/
│   ├── <ИмяФормы>.xml        # Метаданные (дескриптор) формы
│   ├── <ИмяФормы>/
│   │   └── Ext/
│   │       ├── Form.xml      # Описание управляемой формы (FormType=Managed)
│   │       ├── Form.bin      # …или обычная форма в двоичном виде (FormType=Ordinary)
│   │       ├── Form/
│   │       │   ├── Module.bsl  # Модуль управляемой формы
│   │       │   └── Items/<Элемент>/Picture.png  # Картинки элементов формы (см. ниже)
│   │       ├── Help.xml      # Справка формы (опционально)
│   │       └── Help/ru.html  # …и её страницы
│   └── ...
├── Templates/
│   ├── <ИмяМакета>.xml       # Метаданные (дескриптор) макета
│   ├── <ИмяМакета>/
│   │   └── Ext/
│   │       ├── Template.xml  # Тело макета (MXL, СКД, оглавление HTML)
│   │       ├── Template.bin  # …или двоичные данные / внешняя компонента
│   │       ├── Template.txt  # …или текстовый документ
│   │       └── Template/     # Страницы HTML-макета: <lang>.html и _files/ (§6.4)
│   └── ...
├── Recalculations/
│   └── <ИмяПерерасчета>.xml  # Перерасчёт — только для регистров расчёта (§9.8)
└── Commands/
    └── <ИмяКоманды>/
        └── Ext/
            └── CommandModule.bsl  # Модуль команды (сама команда описана в ChildObjects владельца)
```

**Файлы, которые парсер должен ожидать** (проверено на выгрузках 2.11, все 5 конфигураций):
- **Справка.** `Ext/Help.xml` (корень `<Help>` в пространстве `http://v8.1c.ru/8.3/xcf/extrnprops`) перечисляет языки элементами `<Page>`; на каждый язык — свой `Ext/Help/<lang>.html`. Кроме `ru.html` встречается `uk.html` (УПП 172, УТ 56, BUH 788). Картинки страниц лежат в `Ext/Help/_files/` (имена произвольные, с пробелами и кириллицей). Своя справка есть и у форм: `Forms/<Имя>/Ext/Help.xml` + `Ext/Help/<lang>.html`.
- **Картинки элементов формы.** `Forms/<Имя>/Ext/Form/Items/<ИмяЭлемента>/<Свойство>.<ext>`, где имя файла — имя свойства-картинки: `Picture` (`.png`, `.gif`, `.bmp`), `HeaderPicture`, `RowsPicture`, `ValuesPicture`, `ChoiceButtonPicture`. То же у общих форм (`CommonForms/<Имя>/Ext/Form/Items/…`).
- **Команды.** У команды объекта нет своего XML: свойства — в `ChildObjects` владельца (§6.5), каталог `Commands/<Имя>/` содержит только `Ext/CommandModule.bsl`.
- **Тело макета** — `Template.xml`, `Template.bin` или `Template.txt` в зависимости от `TemplateType` (§6.4); каталога может не быть вовсе.
- **Обычная форма** — `Ext/Form.bin` вместо `Ext/Form.xml` (§6.3).

**Модули без исходного текста** (проверено на выгрузках 2.11). Вместо `<Модуль>.bsl` модуль может лежать как `<Модуль>.bin` — например, `Ext/ObjectModule.bin` и `Ext/ManagerModule.bin` у обработки, поставленной без исходного кода (`УТ: DataProcessors/тдТекДокИ1С/Ext/`). Текста BSL в таком файле нет; парсер должен проверять оба варианта и не считать отсутствие `.bsl` отсутствием модуля.

**Модули по типам объектов:**

| Тип объекта | ObjectModule | ManagerModule | RecordSetModule | CommandModule |
|---|---|---|---|---|
| Справочник | + | + | - | + |
| Документ | + | + | - | + |
| Регистры сведений | - | + | + | - |
| Регистры накопления | - | + | + | - |
| Регистры бухгалтерии | - | + | + | - |
| Регистры расчёта | - | + | + | - |
| ПланСчетов | + | + | - | + |
| ПВХ | + | + | - | + |
| ПВР | + | + | - | + |
| БизнесПроцесс | + | + | - | + |
| Задача | + | + | - | + |
| ПланОбмена | + | + | - | + |
| Перечисление | - | + | - | - |
| Отчёт | + | + | - | + |
| Обработка | + | + | - | + |
| Константа | - | - | - | - |

У константы модуль — `Ext/ValueManagerModule.bsl` (модуль менеджера значения), а не `ManagerModule.bsl` (проверено на выгрузках 2.11: 112 констант с модулем, все — `ValueManagerModule.bsl`). Любой из модулей может быть записан как `.bin` без исходного текста (см. выше).

---

## 2. Общий формат XML

### 2.1. Корневой элемент

Все файлы метаданных объектов используют корневой элемент `<MetaDataObject>`:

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
    version="2.17">                       <!-- в выгрузках 2.11 — version="2.11", набор xmlns тот же -->

    <Catalog uuid="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx">
        <InternalInfo> ... </InternalInfo>
        <Properties> ... </Properties>
        <ChildObjects> ... </ChildObjects>
    </Catalog>

</MetaDataObject>
```

### 2.2. Пространства имён

| Префикс | URI | Назначение |
|---|---|---|
| *(default)* | `http://v8.1c.ru/8.3/MDClasses` | Основное пространство классов метаданных |
| `v8` | `http://v8.1c.ru/8.1/data/core` | Базовые типы данных (Type, item, lang, content) |
| `cfg` | `http://v8.1c.ru/8.1/data/enterprise/current-config` | Ссылки на объекты текущей конфигурации |
| `xr` | `http://v8.1c.ru/8.3/xcf/readable` | Человекочитаемый формат (GeneratedType, StandardAttribute) |
| `xsi` | `http://www.w3.org/2001/XMLSchema-instance` | Типы атрибутов (`xsi:type`, `xsi:nil`) |
| `xs` | `http://www.w3.org/2001/XMLSchema` | Типы XML Schema (`xs:string`, `xs:boolean`, ...) |
| `app` | `http://v8.1c.ru/8.2/managed-application/core` | Ядро управляемого приложения (ChoiceParameters) |
| `xen` | `http://v8.1c.ru/8.3/xcf/enums` | Перечисления формата |
| `xpr` | `http://v8.1c.ru/8.3/xcf/predef` | Предопределённые типы; default-namespace файла `Ext/Predefined.xml` (§7.2) |

Служебные файлы объектов используют свои пространства имён по умолчанию: `Ext/Predefined.xml` — `http://v8.1c.ru/8.3/xcf/predef`, `Ext/Content.xml` плана обмена — `http://v8.1c.ru/8.3/xcf/extrnprops` (проверено на выгрузках 2.11). Парсер должен сопоставлять элементы по URI пространства имён, а не по префиксу.

### 2.3. Элемент типа объекта

Внутри `<MetaDataObject>` содержится единственный дочерний элемент, имя которого соответствует типу объекта:

| Тип метаданных | XML-элемент |
|---|---|
| Справочник | `<Catalog>` |
| Документ | `<Document>` |
| Перечисление | `<Enum>` |
| Константа | `<Constant>` |
| Регистр сведений | `<InformationRegister>` |
| Регистр накопления | `<AccumulationRegister>` |
| Регистр бухгалтерии | `<AccountingRegister>` |
| Регистр расчёта | `<CalculationRegister>` |
| План счетов | `<ChartOfAccounts>` |
| План видов характеристик | `<ChartOfCharacteristicTypes>` |
| План видов расчёта | `<ChartOfCalculationTypes>` |
| Бизнес-процесс | `<BusinessProcess>` |
| Задача | `<Task>` |
| План обмена | `<ExchangePlan>` |
| Журнал документов | `<DocumentJournal>` |
| Отчёт | `<Report>` |
| Обработка | `<DataProcessor>` |
| Определяемый тип | `<DefinedType>` |
| Общий модуль | `<CommonModule>` |
| Регламентное задание | `<ScheduledJob>` |
| Подписка на событие | `<EventSubscription>` |
| HTTP-сервис | `<HTTPService>` |
| Веб-сервис | `<WebService>` |
| Перерасчёт (подчинённый регистру расчёта, файл `Recalculations/<Имя>.xml`) | `<Recalculation>` (§9.8) |

Атрибут `uuid` — уникальный идентификатор объекта.

### 2.4. Три секции объекта

Каждый объект метаданных содержит три секции:

```xml
<[ТипОбъекта] uuid="...">
    <InternalInfo>      <!-- Внутренняя информация: генерируемые типы -->
    <Properties>        <!-- Свойства: имя, синоним, настройки, стандартные реквизиты -->
    <ChildObjects>      <!-- Дочерние объекты: реквизиты, ТЧ, формы, макеты, команды -->
</[ТипОбъекта]>
```

Обязательна только `<Properties>`; остальные секции присутствуют не у всех видов (проверено на выгрузках 2.11, все 5 конфигураций):

| Вид | `InternalInfo` | `ChildObjects` |
|---|---|---|
| CommonModule, ScheduledJob, EventSubscription | нет | нет |
| HTTPService, WebService | нет | есть |
| Constant, DefinedType | есть | нет |
| Recalculation (§9.8) | есть | есть (только `Dimension`) |
| Остальные виды этой спецификации (Catalog, Document, регистры, ChartOf*, Report, DataProcessor, …) | есть | есть (может быть пустым `<ChildObjects/>`) |

Блок `<StandardAttributes>` внутри `<Properties>` тоже необязателен: он выгружается, только если хотя бы один стандартный реквизит изменён относительно умолчаний, и тогда содержит **полный** набор стандартных реквизитов вида (см. §5). Парсер должен проверять наличие каждой секции, а не предполагать её.

---

## 3. InternalInfo — внутренняя информация

Секция содержит определения типов, генерируемых платформой для работы с объектом.

### 3.1. GeneratedType

```xml
<InternalInfo>
    <xr:GeneratedType name="CatalogObject.Номенклатура" category="Object">
        <xr:TypeId>xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx</xr:TypeId>
        <xr:ValueId>xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx</xr:ValueId>
    </xr:GeneratedType>
    <xr:GeneratedType name="CatalogRef.Номенклатура" category="Ref">
        <xr:TypeId>...</xr:TypeId>
        <xr:ValueId>...</xr:ValueId>
    </xr:GeneratedType>
    <!-- ... другие категории ... -->
</InternalInfo>
```

**Категории генерируемых типов по видам объектов:**

| Вид объекта | Категории (category) |
|---|---|
| Catalog | Object, Ref, Selection, List, Manager |
| Document | Object, Ref, Selection, List, Manager |
| Enum | Ref, Manager, List |
| Constant | Manager, ValueManager, ValueKey |
| InformationRegister | Record, Manager, Selection, List, RecordSet, RecordKey, RecordManager |
| AccumulationRegister | Record, Manager, Selection, List, RecordSet, RecordKey |
| AccountingRegister | Record, Manager, Selection, List, RecordSet, RecordKey + ExtDimensions |
| CalculationRegister | Record, Manager, Selection, List, RecordSet, RecordKey + Recalcs (имя `RecalculationsManager.<Регистр>`) |
| Recalculation (перерасчёт, `Recalculations/<Имя>.xml`) | Record, Manager, RecordSet — см. §9.8 |
| ChartOfAccounts | Object, Ref, Selection, List, Manager |
| ChartOfCharacteristicTypes | Object, Ref, Selection, List, Manager + Characteristic |
| ChartOfCalculationTypes | Object, Ref, Selection, List, Manager + Displacing, Base, Leading |
| BusinessProcess | Object, Ref, Selection, List, Manager + RoutePointRef (`BusinessProcessRoutePointRef.<Имя>`) |
| Task | Object, Ref, Selection, List, Manager |
| ExchangePlan | Object, Ref, Selection, List, Manager |
| DocumentJournal | Selection, List, Manager |
| Report | Object, Manager |
| DataProcessor | Object, Manager |

Формат имени: `{ТипОбъектаEng}.{ИмяОбъекта}` (напр. `CatalogObject.Номенклатура`, `DocumentRef.АвансовыйОтчет`).

### 3.2. ThisNode (только ExchangePlan)

```xml
<InternalInfo>
    <xr:ThisNode>xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx</xr:ThisNode>
    ...
</InternalInfo>
```

---

## 4. Общие элементы Properties

### 4.1. Базовые свойства (есть у всех объектов)

```xml
<Properties>
    <Name>ИмяОбъекта</Name>
    <Synonym>
        <v8:item>
            <v8:lang>ru</v8:lang>
            <v8:content>Отображаемое имя</v8:content>
        </v8:item>
        <v8:item>
            <v8:lang>en</v8:lang>
            <v8:content>Display name</v8:content>
        </v8:item>
    </Synonym>
    <Comment>Комментарий разработчика</Comment>
</Properties>
```

- **Name** — системное имя (идентификатор, без пробелов и спецсимволов)
- **Synonym** — локализованное отображаемое имя (структура `v8:item`)
- **Comment** — комментарий (может быть пустым элементом `<Comment/>`)

### 4.2. Многоязычный текст (v8:item)

Используется для Synonym, ToolTip, ObjectPresentation, ListPresentation и других текстовых свойств:

```xml
<Synonym>
    <v8:item>
        <v8:lang>ru</v8:lang>
        <v8:content>Текст на русском</v8:content>
    </v8:item>
    <v8:item>
        <v8:lang>en</v8:lang>
        <v8:content>English text</v8:content>
    </v8:item>
</Synonym>
```

### 4.3. Определение типа (Type)

Тип реквизита задаётся элементом `<Type>`, содержащим один или несколько `<v8:Type>`:

**Примитивные типы:**
```xml
<!-- Строка -->
<Type>
    <v8:Type>xs:string</v8:Type>
    <v8:StringQualifiers>
        <v8:Length>100</v8:Length>                         <!-- 0 = неограниченная -->
        <v8:AllowedLength>Variable</v8:AllowedLength>     <!-- Variable | Fixed -->
    </v8:StringQualifiers>
</Type>

<!-- Число -->
<Type>
    <v8:Type>xs:decimal</v8:Type>
    <v8:NumberQualifiers>
        <v8:Digits>15</v8:Digits>                         <!-- Всего знаков -->
        <v8:FractionDigits>2</v8:FractionDigits>          <!-- Дробная часть -->
        <v8:AllowedSign>Any</v8:AllowedSign>               <!-- Any | Nonnegative -->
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
        <v8:DateFractions>DateTime</v8:DateFractions>     <!-- Date | Time | DateTime -->
    </v8:DateQualifiers>
</Type>
```

**Ссылочные типы:**
```xml
<!-- Ссылка на справочник -->
<Type><v8:Type>cfg:CatalogRef.Номенклатура</v8:Type></Type>

<!-- Ссылка на документ -->
<Type><v8:Type>cfg:DocumentRef.РеализацияТоваровУслуг</v8:Type></Type>

<!-- Ссылка на перечисление -->
<Type><v8:Type>cfg:EnumRef.ВидыОпераций</v8:Type></Type>

<!-- Ссылка на план счетов -->
<Type><v8:Type>cfg:ChartOfAccountsRef.Хозрасчетный</v8:Type></Type>

<!-- Ссылка на ПВХ -->
<Type><v8:Type>cfg:ChartOfCharacteristicTypesRef.ВидыСубконто</v8:Type></Type>

<!-- Ссылка на ПВР -->
<Type><v8:Type>cfg:ChartOfCalculationTypesRef.Начисления</v8:Type></Type>

<!-- Ссылка на план обмена -->
<Type><v8:Type>cfg:ExchangePlanRef.ОбменССайтом</v8:Type></Type>

<!-- Ссылка на бизнес-процесс -->
<Type><v8:Type>cfg:BusinessProcessRef.Задание</v8:Type></Type>

<!-- Ссылка на задачу -->
<Type><v8:Type>cfg:TaskRef.ЗадачаИсполнителя</v8:Type></Type>
```

**Специальные типы:**
```xml
<!-- Хранилище значения (произвольные данные) -->
<Type><v8:Type>v8:ValueStorage</v8:Type></Type>

<!-- Уникальный идентификатор -->
<Type><v8:Type>v8:UUID</v8:Type></Type>
```

**Составной тип (несколько типов):**
```xml
<Type>
    <v8:Type>cfg:CatalogRef.Контрагенты</v8:Type>
    <v8:Type>cfg:CatalogRef.ФизическиеЛица</v8:Type>
    <v8:Type>xs:string</v8:Type>
    <v8:StringQualifiers>
        <v8:Length>100</v8:Length>
        <v8:AllowedLength>Variable</v8:AllowedLength>
    </v8:StringQualifiers>
</Type>
```

**Определяемый тип (DefinedType):**
```xml
<Type>
    <v8:TypeSet>cfg:DefinedType.Цена</v8:TypeSet>
</Type>
```

**Наборы типов `v8:TypeSet`** (проверено на выгрузках 2.11, все 5 конфигураций). Кроме `DefinedType.X` в `<v8:TypeSet>` встречаются:

| Значение | Смысл | Где встречается |
|---|---|---|
| `cfg:Characteristic.<ПВХ>` | Тип значения характеристики (все типы из `Type` ПВХ) | реквизиты-значения доп. реквизитов и сведений (926) |
| `cfg:AnyRef` | Любая ссылка | реквизиты, параметры (174) |
| `cfg:CatalogRef`, `cfg:DocumentRef`, `cfg:EnumRef`, `cfg:ExchangePlanRef`, `cfg:ChartOfCharacteristicTypesRef`, `cfg:ChartOfAccountsRef`, `cfg:ChartOfCalculationTypesRef`, `cfg:BusinessProcessRef`, `cfg:TaskRef` | Все ссылки вида (без имени) | реквизиты, `Type` критериев отбора, `CommandParameterType` |
| `cfg:BusinessProcessRoutePointRef` | Все точки маршрута всех бизнес-процессов | реквизиты (УТ) |
| `cfg:CatalogObject`, `cfg:DocumentObject`, `cfg:ExchangePlanObject`, `cfg:ChartOf*Object`, `cfg:BusinessProcessObject`, `cfg:TaskObject`, `cfg:*RegisterRecordSet`, `cfg:SequenceRecordSet`, `cfg:RecalculationRecordSet`, `cfg:ConstantValueManager` | Все объекты / наборы записей вида | `Source` подписок на события (§23) |

`v8:Type` и `v8:TypeSet` могут стоять в одном `<Type>` вперемешку. Тип точки маршрута конкретного бизнес-процесса пишется обычным `<v8:Type>cfg:BusinessProcessRoutePointRef.<ИмяБП></v8:Type>`. `cfg:AnyIBRef` в выгрузках 2.11 не встречается.

### 4.4. Свойства представления

```xml
<ObjectPresentation>                <!-- Единственное число: "Контрагент" -->
    <v8:item><v8:lang>ru</v8:lang><v8:content>...</v8:content></v8:item>
</ObjectPresentation>
<ExtendedObjectPresentation>...</ExtendedObjectPresentation>   <!-- Расширенное -->
<ListPresentation>...</ListPresentation>                       <!-- Множественное: "Контрагенты" -->
<ExtendedListPresentation>...</ExtendedListPresentation>       <!-- Расширенное множ. -->
<Explanation>...</Explanation>                                  <!-- Пояснение -->
```

### 4.5. Свойства поведения

```xml
<UseStandardCommands>true</UseStandardCommands>     <!-- Стандартные команды -->
<IncludeHelpInContents>true</IncludeHelpInContents> <!-- В оглавлении справки -->
<FullTextSearch>Use</FullTextSearch>                 <!-- Use | DontUse -->
<DataLockControlMode>Managed</DataLockControlMode>  <!-- Managed | Automatic -->
<DataHistory>Use</DataHistory>                       <!-- Use | DontUse -->
<UpdateDataHistoryImmediatelyAfterWrite>true</UpdateDataHistoryImmediatelyAfterWrite>
<ExecuteAfterWriteDataHistoryVersionProcessing>true</ExecuteAfterWriteDataHistoryVersionProcessing>
```

### 4.6. Свойства форм

```xml
<DefaultObjectForm>Catalog.Номенклатура.Form.ФормаЭлемента</DefaultObjectForm>
<DefaultFolderForm>Catalog.Номенклатура.Form.ФормаГруппы</DefaultFolderForm>
<DefaultListForm>Catalog.Номенклатура.Form.ФормаСписка</DefaultListForm>
<DefaultChoiceForm>Catalog.Номенклатура.Form.ФормаВыбора</DefaultChoiceForm>
<DefaultFolderChoiceForm>...</DefaultFolderChoiceForm>
<AuxiliaryObjectForm>...</AuxiliaryObjectForm>
<AuxiliaryFolderForm>...</AuxiliaryFolderForm>
<AuxiliaryListForm>...</AuxiliaryListForm>
<AuxiliaryChoiceForm>...</AuxiliaryChoiceForm>
<AuxiliaryFolderChoiceForm>...</AuxiliaryFolderChoiceForm>
```

### 4.7. Свойства поиска при вводе

```xml
<InputByString>
    <xr:Field>Catalog.Номенклатура.StandardAttribute.Description</xr:Field>
    <xr:Field>Catalog.Номенклатура.StandardAttribute.Code</xr:Field>
</InputByString>
<SearchStringModeOnInputByString>Begin</SearchStringModeOnInputByString>  <!-- Begin | AnyPart (проверено на выгрузках 2.11) -->
<FullTextSearchOnInputByString>Use</FullTextSearchOnInputByString>
<ChoiceDataGetModeOnInputByString>Directly</ChoiceDataGetModeOnInputByString> <!-- Directly | SlowlyObtainedSet -->
<CreateOnInput>DontUse</CreateOnInput>                  <!-- Use | DontUse -->
<ChoiceHistoryOnInput>Auto</ChoiceHistoryOnInput>        <!-- Auto | Use | DontUse -->
```

### 4.8. Свойства блокировки данных

```xml
<DataLockFields>
    <xr:Field>Document.АвансовыйОтчет.Attribute.Организация</xr:Field>
</DataLockFields>
<DataLockControlMode>Managed</DataLockControlMode>  <!-- Managed | Automatic -->
```

### 4.9. Ввод на основании (BasedOn)

```xml
<BasedOn>
    <xr:Item xsi:type="xr:MDObjectRef">Document.РасходныйКассовыйОрдер</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">Document.СписаниеБезналичныхДС</xr:Item>
</BasedOn>
```

### 4.10. Характеристики (Characteristics)

Механизм динамических свойств — позволяет расширять состав реквизитов объекта в режиме 1С:Предприятие:

```xml
<Characteristics>
    <xr:Characteristic>
        <xr:CharacteristicTypes from="Catalog.НаборыДополнительныхРеквизитовИСведений.TabularSection.ДополнительныеРеквизиты.Attribute.ДополнительныйРеквизит">
            <xr:KeyField>InformationRegister.ДополнительныеСведения.Dimension.Свойство</xr:KeyField>
            <xr:TypesFilterField>Catalog.НаборыДополнительныхРеквизитовИСведений.TabularSection.ДополнительныеРеквизиты.Attribute.ДополнительныйРеквизит</xr:TypesFilterField>
            <xr:TypesFilterValue xsi:type="xs:string">Документ_АвансовыйОтчет</xr:TypesFilterValue>
            <xr:DataPathField>-1</xr:DataPathField>
            <xr:MultipleValuesUseField>-1</xr:MultipleValuesUseField>
        </xr:CharacteristicTypes>
        <xr:CharacteristicValues from="InformationRegister.ДополнительныеСведения">
            <xr:ObjectField>InformationRegister.ДополнительныеСведения.Dimension.Объект</xr:ObjectField>
            <xr:TypeField>InformationRegister.ДополнительныеСведения.Dimension.Свойство</xr:TypeField>
            <xr:ValueField>InformationRegister.ДополнительныеСведения.Resource.Значение</xr:ValueField>
            <xr:MultipleValuesKeyField>-1</xr:MultipleValuesKeyField>
            <xr:MultipleValuesOrderField>-1</xr:MultipleValuesOrderField>
        </xr:CharacteristicValues>
    </xr:Characteristic>
</Characteristics>
```

> Проверено на выгрузках 2.11: элементы `xr:DataPathField`, `xr:MultipleValuesUseField`, `xr:MultipleValuesKeyField`, `xr:MultipleValuesOrderField` в 2.11 не встречаются (появились в более поздних версиях формата), а `xr:TypesFilterValue` бывает и `xsi:type="xr:DesignTimeRef"`. Парсер должен считать эти элементы необязательными.

---

## 5. Стандартные реквизиты (StandardAttributes)

Каждый объект имеет набор предопределённых стандартных реквизитов, задаваемых в секции `<StandardAttributes>` внутри `<Properties>`.

Секция необязательна: её нет, если все стандартные реквизиты имеют свойства по умолчанию. Если же она есть, в ней перечислен **полный** набор стандартных реквизитов вида — независимо от `Hierarchical`, `Owners` и т.п. (проверено на выгрузках 2.11: у всех 394 справочников с секцией — одни и те же 9 реквизитов `PredefinedDataName Predefined Ref DeletionMark IsFolder Owner Parent Description Code`, в том числе у неиерархических и без владельцев). Порядок реквизитов в секции не совпадает с порядком в таблице ниже, на него нельзя опираться.

**Фактический порядок в выгрузках 2.11** (одинаков во всех 5 конфигурациях; для части видов отличается от порядка, который приводит upstream `meta-dsl`, — парсер должен собирать реквизиты по `name`):

| Вид | Порядок `xr:StandardAttribute name=…` |
|---|---|
| Catalog | `PredefinedDataName Predefined Ref DeletionMark IsFolder Owner Parent Description Code` |
| Document | `Posted Ref DeletionMark Date Number` |
| Enum | `Order Ref` |
| ChartOfAccounts | `PredefinedDataName Order OffBalance Type Description Code Parent Predefined DeletionMark Ref` |
| ChartOfCharacteristicTypes | `PredefinedDataName ValueType Description Code IsFolder Parent Predefined DeletionMark Ref` |
| ExchangePlan | `ThisNode ReceivedNo SentNo Ref DeletionMark Description Code` |
| BusinessProcess | `Started HeadTask Completed Ref DeletionMark Date Number` |
| Task | `Executed Description RoutePoint BusinessProcess Ref DeletionMark Date Number` |
| DocumentJournal | `Type Ref Date Posted DeletionMark Number` |
| InformationRegister | `Active LineNumber Recorder Period` |
| AccumulationRegister | `[RecordType] Active LineNumber Recorder Period` (`RecordType` — только у `RegisterType=Balance`) |
| AccountingRegister | `Account RecordType Active LineNumber Recorder Period` (And, план счетов без субконто) |

У `ChartOfCalculationTypes` и `CalculationRegister` блока `<StandardAttributes>` в выгрузках 2.11 нет ни разу.

### 5.1. Формат стандартного реквизита

```xml
<StandardAttributes>
    <xr:StandardAttribute name="Description">
        <xr:LinkByType/>
        <xr:FillChecking>ShowError</xr:FillChecking>
        <xr:MultiLine>false</xr:MultiLine>
        <xr:FillFromFillingValue>true</xr:FillFromFillingValue>
        <xr:CreateOnInput>Auto</xr:CreateOnInput>
        <xr:MaxValue xsi:nil="true"/>
        <xr:ToolTip>
            <v8:item><v8:lang>ru</v8:lang><v8:content>Подсказка</v8:content></v8:item>
        </xr:ToolTip>
        <xr:ExtendedEdit>false</xr:ExtendedEdit>
        <xr:Format/>
        <xr:ChoiceForm/>
        <xr:QuickChoice>Auto</xr:QuickChoice>
        <xr:ChoiceHistoryOnInput>Auto</xr:ChoiceHistoryOnInput>
        <xr:EditFormat/>
        <xr:PasswordMode>false</xr:PasswordMode>
        <xr:DataHistory>Use</xr:DataHistory>
        <xr:MarkNegatives>false</xr:MarkNegatives>
        <xr:MinValue xsi:nil="true"/>
        <xr:Synonym>
            <v8:item><v8:lang>ru</v8:lang><v8:content>Наименование</v8:content></v8:item>
        </xr:Synonym>
        <xr:Comment/>
        <xr:FullTextSearch>Use</xr:FullTextSearch>
        <xr:ChoiceParameterLinks/>
        <xr:FillValue xsi:type="xs:string"></xr:FillValue>
        <xr:Mask/>
        <xr:ChoiceParameters/>
    </xr:StandardAttribute>
</StandardAttributes>
```

### 5.2. Свойства стандартного реквизита

| Свойство | Тип | Описание |
|---|---|---|
| `name` | атрибут | Имя стандартного реквизита |
| `LinkByType` | элемент | Связь по типу (обычно пустой) |
| `FillChecking` | enum | `DontCheck` \| `ShowError` |
| `MultiLine` | boolean | Многострочное поле |
| `FillFromFillingValue` | boolean | Заполнять из значения заполнения |
| `CreateOnInput` | enum | `Auto` \| `Use` \| `DontUse` |
| `MaxValue` | any | Макс. значение (`xsi:nil="true"` если не задано) |
| `MinValue` | any | Мин. значение |
| `ToolTip` | v8:item | Подсказка |
| `ExtendedEdit` | boolean | Расширенное редактирование |
| `Format` | v8:item | Формат отображения |
| `EditFormat` | v8:item | Формат редактирования |
| `ChoiceForm` | string | Форма выбора |
| `QuickChoice` | enum | `Auto` \| `Use` \| `DontUse` |
| `ChoiceHistoryOnInput` | enum | `Auto` \| `Use` \| `DontUse` |
| `PasswordMode` | boolean | Режим пароля |
| `DataHistory` | enum | `Use` \| `DontUse` |
| `MarkNegatives` | boolean | Выделять отрицательные |
| `Synonym` | v8:item | Переопределённый синоним |
| `Comment` | string | Комментарий |
| `FullTextSearch` | enum | `Use` \| `DontUse` |
| `ChoiceParameterLinks` | сложный | Связи параметров выбора |
| `FillValue` | typed | Значение заполнения |
| `Mask` | string | Маска ввода |
| `ChoiceParameters` | сложный | Параметры выбора |

### 5.3. Стандартные реквизиты по видам объектов

| Стандартный реквизит | Catalog | Document | Enum | ChartOfAccounts | ChartOfCharacteristicTypes | ExchangePlan | BusinessProcess | Task |
|---|---|---|---|---|---|---|---|---|
| Ref | + | + | + | + | + | + | + | + |
| DeletionMark | + | + | - | + | + | + | + | + |
| PredefinedDataName | + | - | - | + | + | - | - | - |
| Predefined | + | - | - | + | + | - | - | - |
| Code | + | - | - | + | + | + | - | - |
| Description | + | - | - | + | + | + | - | + |
| IsFolder | +* | - | - | - | +* | - | - | - |
| Owner | +** | - | - | - | - | - | - | - |
| Parent | +* | - | - | + | +* | - | - | - |
| Date | - | + | - | - | - | - | + | + |
| Number | - | + | - | - | - | - | + | + |
| Posted | - | + | - | - | - | - | - | - |
| Order | - | - | + | + | - | - | - | - |
| ValueType | - | - | - | - | + | - | - | - |
| Type (тип счёта) | - | - | - | + | - | - | - | - |
| OffBalance | - | - | - | + | - | - | - | - |
| ThisNode | - | - | - | - | - | + | - | - |
| SentNo | - | - | - | - | - | + | - | - |
| ReceivedNo | - | - | - | - | - | + | - | - |
| Started | - | - | - | - | - | - | + | - |
| Completed | - | - | - | - | - | - | + | - |
| HeadTask | - | - | - | - | - | - | + | - |
| Executed | - | - | - | - | - | - | - | + |
| RoutePoint | - | - | - | - | - | - | - | + |
| BusinessProcess | - | - | - | - | - | - | - | + |

`*` — используется, если Hierarchical=true. `**` — используется, если задан Owners. Это условия смысла реквизита, а не его присутствия в XML: в выгруженной секции `<StandardAttributes>` реквизиты `IsFolder`, `Owner`, `Parent` есть всегда (см. начало §5).

`IsFolder` у ПВХ: иерархия ПВХ — только иерархия групп, поэтому при `Hierarchical=true` есть и `Parent`, и `IsFolder` (свойства `HierarchyType` у ПВХ нет). В выгруженной секции `<StandardAttributes>` ПВХ `IsFolder` есть всегда (порядок — выше).

`Code`, `Description`, `Number`, `Order` есть, если соответствующая длина (`CodeLength`, `DescriptionLength`, `NumberLength`, `OrderLength`) не `0`.

**ChartOfCalculationTypes** (в таблице нет; блока `<StandardAttributes>` в выгрузках нет, набор — по платформе): `Ref`, `DeletionMark`, `PredefinedDataName`, `Predefined`, `Code`, `Description`, `ActionPeriodIsBasic` (если `ActionPeriodUse=true`, §12.3).

`DataProcessor`, `Report` — стандартных реквизитов нет.

`Posted` у документа есть всегда, в том числе при `<Posting>Deny</Posting>`: проверено по структуре хранения WMS (`ПолучитьСтруктуруХраненияБазыДанных`) — у `Документ.Счет` и `Документ.СчетВходящий` (`Posting=Deny`) в таблицах `_Document*` есть колонка `_Posted` «Проведен».

**Стандартные реквизиты регистров:**

| Стандартный реквизит | InformationRegister | AccumulationRegister | AccountingRegister | CalculationRegister |
|---|---|---|---|---|
| Active | + | + | + | + |
| Period | + | + | + | - |
| Recorder | +* | + | + | + |
| LineNumber | +* | + | + | + |
| RecordType | - | +**** | +***** | - |
| Account | - | - | + | - |
| PeriodAdjustment | - | - | +****** | - |
| ExtDimension1..3 | - | - | + | - |
| ExtDimensionType1..3 | - | - | + | - |
| RegistrationPeriod | - | - | - | + |
| CalculationType | - | - | - | + |
| ActionPeriod | - | - | - | +** |
| BegOfActionPeriod | - | - | - | +** |
| EndOfActionPeriod | - | - | - | +** |
| BegOfBasePeriod | - | - | - | +*** |
| EndOfBasePeriod | - | - | - | +*** |
| ReversingEntry | - | - | - | + |

`*` — если WriteMode = RecorderSubordinate. `**` — если ActionPeriod = true. `***` — если BasePeriod = true. `****` — только у регистра остатков (`RegisterType=Balance`): в выгрузках 2.11 у всех 39 регистров остатков с блоком `<StandardAttributes>` он есть, у всех 31 оборотного — нет. `*****` — вид движения бухгалтерии (`Дебет`/`Кредит`); по `meta-dsl` — только при `Correspondence=false`, но в And (`AccountingRegisters/Управленческий.xml`, `Correspondence=true`) он в блоке есть, так что парсер не должен выводить его наличие из `Correspondence`. `******` — при `PeriodAdjustmentLength > 0` (в выгрузках 2.11 не встречен: у всех 6 регистров бухгалтерии длина 0). `ExtDimension1..3`/`ExtDimensionType1..3` — по числу `MaxExtDimensionCount` плана счетов (у плана с `MaxExtDimensionCount=0` их нет). Как и для объектов, это условия использования: в выгруженной секции `<StandardAttributes>` набор полный (проверено на выгрузках 2.11: у всех 499 регистров сведений с секцией — `Active LineNumber Period Recorder`, включая независимые и непериодические).

### 5.4. LinkByType (связь по типу)

Используется в регистрах бухгалтерии для привязки субконто к счёту:

```xml
<xr:LinkByType>
    <xr:DataPath>AccountingRegister.Хозрасчетный.StandardAttribute.Account</xr:DataPath>
    <xr:LinkItem>1</xr:LinkItem>   <!-- Номер субконто: 1, 2 или 3 -->
</xr:LinkByType>
```

### 5.5. FillValue — значение заполнения

```xml
<!-- Пустое значение -->
<xr:FillValue xsi:nil="true"/>

<!-- Литеральные значения -->
<xr:FillValue xsi:type="xs:string">Текст</xr:FillValue>
<xr:FillValue xsi:type="xs:boolean">false</xr:FillValue>
<xr:FillValue xsi:type="xs:decimal">0</xr:FillValue>
<xr:FillValue xsi:type="xs:dateTime">0001-01-01T00:00:00</xr:FillValue>

<!-- Ссылка на объект конфигурации (design-time) -->
<xr:FillValue xsi:type="xr:DesignTimeRef">Catalog.Номенклатура.EmptyRef</xr:FillValue>
<xr:FillValue xsi:type="xr:DesignTimeRef">Enum.ВидыОпераций.EnumValue.Продажа</xr:FillValue>
```

---

## 6. Дочерние объекты (ChildObjects)

#### Порядок групп в ChildObjects объекта

Дочерние элементы идут группами по виду, порядок групп **зависит от вида объекта** — единого порядка нет
(у документа форма стоит ДО табличных частей, у справочника — после). Загрузка принимает любой порядок,
выгрузка ставит группы в канон, поэтому вставка не на место даёт дифф при следующей выгрузке. Порядок
элементов внутри группы платформа не меняет.

Канон — `xs:sequence` типа `<Вид>ChildObjects` из `v8.1c.ru-8.3-MDClasses.xsd` (одинаков в версиях
формата 2.10–2.21), сверен раундтрипом через базу на 8.3.24 и 8.3.27, в том числе для заимствованных
объектов расширения. Виды с пометкой «XSD» стендом не проверены. Проверено на выгрузках 2.11: во всех
5 конфигурациях последовательность групп каждого объекта — подпоследовательность канона своего вида
(отсутствующие группы просто пропускаются: у регистра без реквизитов — `Resource Dimension`).

**Парсер не должен опираться на порядок групп:** порядок фиксирован только для выгрузки, загрузка его не
проверяет, а у разных видов он разный. Дочерние элементы надо собирать по имени тега.

| Вид | Порядок групп |
|-----|---------------|
| `Catalog` | `Attribute TabularSection Form Template Command` |
| `Document` | `Attribute Form TabularSection Template Command` |
| `ExchangePlan` | `Attribute TabularSection Form Template Command` |
| `ChartOfCharacteristicTypes` | `Attribute TabularSection Form Template Command` |
| `ChartOfAccounts` | `Attribute TabularSection AccountingFlag ExtDimensionAccountingFlag Form Template Command` |
| `ChartOfCalculationTypes` | `Attribute TabularSection Form Template Command` |
| `BusinessProcess` | `Attribute TabularSection Form Template Command` |
| `Task` | `Attribute TabularSection Form Template AddressingAttribute Command` |
| `DataProcessor` | `Attribute TabularSection Form Template Command` |
| `Report` | `Attribute TabularSection Form Template Command` |
| `ExternalDataProcessor` | `Attribute TabularSection Form Template` |
| `ExternalReport` | `Attribute TabularSection Form Template` |
| `Enum` | `EnumValue Form Template Command` |
| `InformationRegister` | `Resource Attribute Dimension Form Template Command` |
| `AccumulationRegister` | `Resource Attribute Dimension Form Template Command` |
| `AccountingRegister` | `Dimension Resource Attribute Form Template Command` |
| `CalculationRegister` | `Resource Attribute Dimension Recalculation Form Template Command` (Recalculation проверен на выгрузках 2.11, §9.8) |
| `DocumentJournal` | `Column Form Template Command` |
| `Table` (внешнего источника) | `Field Form Command Template` |
| `ExternalDataSource` | `Table Cube Function` (XSD) |
| `Cube` | `DimensionTable Dimension Resource Form Command Template` (XSD) |
| `DimensionTable` | `Field Form Command Template` (XSD) |
| `FilterCriterion` | `Form Command` (XSD) |
| `SettingsStorage` | `Form Template` (XSD) |
| `TabularSection` | `Attribute` |

### 6.1. Реквизит (Attribute)

```xml
<Attribute uuid="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx">
    <Properties>
        <Name>Организация</Name>
        <Synonym>
            <v8:item><v8:lang>ru</v8:lang><v8:content>Организация</v8:content></v8:item>
        </Synonym>
        <Comment/>
        <Type>
            <v8:Type>cfg:CatalogRef.Организации</v8:Type>
        </Type>
        <PasswordMode>false</PasswordMode>
        <Format/>
        <EditFormat/>
        <ToolTip/>
        <MarkNegatives>false</MarkNegatives>
        <Mask/>
        <MultiLine>false</MultiLine>
        <ExtendedEdit>false</ExtendedEdit>
        <MinValue xsi:nil="true"/>
        <MaxValue xsi:nil="true"/>
        <FillFromFillingValue>true</FillFromFillingValue>
        <FillValue xsi:nil="true"/>
        <FillChecking>DontCheck</FillChecking>
        <ChoiceFoldersAndItems>Items</ChoiceFoldersAndItems>
        <ChoiceParameterLinks/>
        <ChoiceParameters/>
        <QuickChoice>Auto</QuickChoice>
        <CreateOnInput>Auto</CreateOnInput>
        <ChoiceForm/>
        <LinkByType/>
        <ChoiceHistoryOnInput>Auto</ChoiceHistoryOnInput>
        <Use>ForItem</Use>               <!-- Только у реквизитов справочника; стоит ПЕРЕД Indexing -->
        <Indexing>DontIndex</Indexing>
        <FullTextSearch>Use</FullTextSearch>
        <DataHistory>Use</DataHistory>
    </Properties>
</Attribute>
```

`Use` у реквизита справочника стоит между `ChoiceHistoryOnInput` и `Indexing` и выгружается **всегда**, в том числе у неиерархических справочников (проверено на выгрузках 2.11: 5295 реквизитов справочников, у всех одна и та же последовательность свойств; значения `ForItem` 5248, `ForFolderAndItem` 45, `ForFolder` 2). У табличной части справочника `Use` — последнее свойство (§6.2).

**Специфичные свойства реквизита:**

| Свойство | Тип | Описание |
|---|---|---|
| `Indexing` | enum | `DontIndex` \| `Index` \| `IndexWithAdditionalOrder` |
| `ChoiceFoldersAndItems` | enum | `Items` \| `Folders` \| `FoldersAndItems` |
| `Use` | enum | `ForItem` \| `ForFolder` \| `ForFolderAndItem` (только для справочников, всегда присутствует) |
| `QuickChoice` | enum | `Auto` \| `Use` \| `DontUse` — у реквизита это перечисление, а у самого объекта (§7.1, §16.1) — boolean |
| `FillFromFillingValue` | boolean | Заполнять из значения по умолчанию |

> **Различие хранимых и нехранимых объектов**: Свойства `Indexing`, `FullTextSearch`, `DataHistory`, `FillFromFillingValue`, `FillValue` присутствуют только у **хранимых** объектов (Catalog, Document, ExchangePlan, ChartOf*, BusinessProcess, Task). У объектов DataProcessor и Report (как в конфигурации, так и внешних EPF/ERF) эти свойства **отсутствуют**. Свойство `Use` есть только у справочников (Catalog).

### 6.2. Табличная часть (TabularSection)

```xml
<TabularSection uuid="...">
    <InternalInfo>
        <xr:GeneratedType name="CatalogTabularSection.Номенклатура.Штрихкоды" category="TabularSection">
            <xr:TypeId>...</xr:TypeId>
            <xr:ValueId>...</xr:ValueId>
        </xr:GeneratedType>
        <xr:GeneratedType name="CatalogTabularSectionRow.Номенклатура.Штрихкоды" category="TabularSectionRow">
            <xr:TypeId>...</xr:TypeId>
            <xr:ValueId>...</xr:ValueId>
        </xr:GeneratedType>
    </InternalInfo>
    <Properties>
        <Name>Штрихкоды</Name>
        <Synonym>...</Synonym>
        <Comment/>
        <ToolTip/>
        <FillChecking>DontCheck</FillChecking>
        <StandardAttributes>
            <xr:StandardAttribute name="LineNumber">
                <!-- Свойства стандартного реквизита НомерСтроки -->
            </xr:StandardAttribute>
        </StandardAttributes>
        <Use>ForItem</Use>  <!-- Только для иерарх. справочников -->
    </Properties>
    <ChildObjects>
        <Attribute uuid="...">
            <!-- Реквизиты-колонки таблицы: формат как у обычных реквизитов,
                 но без FillFromFillingValue, FillValue, Use.
                 У нехранимых объектов (DataProcessor, Report) реквизиты ТЧ
                 содержат FillFromFillingValue и FillValue, но не содержат
                 Indexing, FullTextSearch, DataHistory -->
        </Attribute>
    </ChildObjects>
</TabularSection>
```

Имя генерируемого типа: `{Тип}TabularSection.{Объект}.{ИмяТЧ}` и `{Тип}TabularSectionRow.{Объект}.{ИмяТЧ}`.

### 6.3. Форма (Form)

В `ChildObjects` владельца форма записана **только именем**, без `uuid` и свойств:

```xml
<ChildObjects>
    ...
    <Form>ФормаСписка</Form>
    <Form>ФормаЭлемента</Form>
    <Template>КлассификаторБанков</Template>
</ChildObjects>
```

Свойства формы лежат в дескрипторе `Forms/<Имя>.xml` (корень `<MetaDataObject>`, внутри `<Form uuid="...">`, без `InternalInfo`/`ChildObjects`). Пример из выгрузки 2.11 (BUH, `Catalogs/Банки/Forms/ФормаВыбора.xml`):

```xml
<Form uuid="e441fa25-4eaf-41fb-a1fd-e12ec3357d16">
    <Properties>
        <Name>ФормаВыбора</Name>
        <Synonym>...</Synonym>
        <Comment/>
        <FormType>Managed</FormType>   <!-- Managed = управляемая форма, Ordinary = обычная (толстый клиент) -->
        <IncludeHelpInContents>false</IncludeHelpInContents>
        <UsePurposes>
            <v8:Value xsi:type="app:ApplicationUsePurpose">PlatformApplication</v8:Value>
            <v8:Value xsi:type="app:ApplicationUsePurpose">MobilePlatformApplication</v8:Value>
        </UsePurposes>
    </Properties>
</Form>
```

| Свойство | Тип | Описание |
|---|---|---|
| `FormType` | enum | `Managed` \| `Ordinary` — определяет формат тела формы |
| `IncludeHelpInContents` | boolean | Включать справку формы в оглавление |
| `UsePurposes` | список `v8:Value xsi:type="app:ApplicationUsePurpose"` | Назначения использования: `PlatformApplication`, `MobilePlatformApplication` |

Тело формы зависит от `FormType`:
- `Managed` — `Forms/<Имя>/Ext/Form.xml` (см. [1c-form-spec.md](1c-form-spec.md)) и модуль `Forms/<Имя>/Ext/Form/Module.bsl`;
- `Ordinary` — двоичный `Forms/<Имя>/Ext/Form.bin` (модуль внутри него, отдельного `Module.bsl` нет; см. [1c-form-ordinary-spec.md](1c-form-ordinary-spec.md)).

Дескриптор и тело — в одной версии формата (см. 1c-configuration-spec.md, §7.1). В выгрузках 2.11 обычные формы встречаются массово (УПП, УТ, часть форм And/BUH), поэтому парсер должен поддерживать оба варианта.

### 6.4. Макет (Template)

Как и форма, в `ChildObjects` владельца макет записан только именем: `<Template>ИмяМакета</Template>`. Свойства — в дескрипторе `Templates/<Имя>.xml`:

```xml
<Template uuid="...">  <!-- корень дескриптора Templates/<Имя>.xml, внутри <MetaDataObject> -->
    <Properties>
        <Name>ОсновнаяСхемаКомпоновкиДанных</Name>
        <Synonym>...</Synonym>
        <Comment/>
        <TemplateType>DataCompositionSchema</TemplateType>  <!-- SpreadsheetDocument | BinaryData | HTMLDocument | TextDocument | ActiveDocument | DataCompositionSchema | DataCompositionAppearanceTemplate | GraphicalSchema | GeographicalSchema | AddIn — см. 1c-configuration-spec.md, «Template» -->
    </Properties>
</Template>
```

Тело макета лежит в `Templates/<Имя>/Ext/`, а файл зависит от `TemplateType` (проверено на выгрузках 2.11, все 5 конфигураций):

| `TemplateType` | Тело |
|---|---|
| `SpreadsheetDocument`, `DataCompositionSchema`, `DataCompositionAppearanceTemplate` | `Ext/Template.xml` |
| `HTMLDocument` | `Ext/Template.xml` — только оглавление `<Help xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"><Page>ru</Page>…</Help>`; сами страницы — `Ext/Template/<lang>.html`, ресурсы (необязательно) — `Ext/Template/_files/` |
| `BinaryData`, `AddIn` | `Ext/Template.bin` |
| `TextDocument` | `Ext/Template.txt` |

У пустого `SpreadsheetDocument` каталога `Templates/<Имя>/` может не быть совсем (5 макетов в BUH): есть только дескриптор. Парсер не должен считать это ошибкой. Подробнее — [1c-epf-spec.md, «Раскладка тела макета по типам»](1c-epf-spec.md#раскладка-тела-макета-по-типам).

### 6.5. Команда (Command)

```xml
<Command uuid="...">
    <Properties>
        <Name>ВвестиНаОсновании</Name>
        <Synonym>...</Synonym>
        <Comment/>
        <Group>FormCommandBarImportant</Group>   <!-- FormCommandBar | FormNavigationPanel | ActionsPanelTools | ... -->
        <CommandParameterType>
            <v8:Type>cfg:DocumentRef.НалоговаяНакладная</v8:Type>
            <v8:Type>cfg:DocumentRef.Приложение2КНалоговойНакладной</v8:Type>
        </CommandParameterType>
        <ParameterUseMode>Multiple</ParameterUseMode>  <!-- Single | Multiple -->
        <ModifiesData>true</ModifiesData>
        <Representation>Auto</Representation>    <!-- Auto | Text | Picture | PictureAndText (у команды формы — TextPicture) -->
        <ToolTip>...</ToolTip>
        <Picture>
            <xr:Ref>CommonPicture.Создать</xr:Ref>
            <xr:LoadTransparent>false</xr:LoadTransparent>
        </Picture>
        <Shortcut/>
        <OnMainServerUnavalableBehavior>Auto</OnMainServerUnavalableBehavior>
    </Properties>
</Command>
```

Команда объекта описывается целиком внутри `ChildObjects` владельца (отдельного XML-дескриптора нет); её модуль — `Commands/<Имя>/Ext/CommandModule.bsl`.

**`CommandParameterType`** (проверено на выгрузках 2.11) содержит элементы `<v8:Type>` (или `<v8:TypeSet>`, например `cfg:DefinedType.X`) **непосредственно**, без обёртки `<v8:TypeDescription>`; квалификаторов нет. Если тип параметра не задан — пустой `<CommandParameterType/>` (большинство команд). `ParameterUseMode`: `Single` | `Multiple`.

`Group` — либо стандартная группа (`FormCommandBarImportant`, `FormCommandBarCreateBasedOn`, `FormNavigationPanelGoTo`, `FormNavigationPanelImportant`, `FormNavigationPanelSeeAlso`, `NavigationPanelOrdinary`, `NavigationPanelImportant`, `NavigationPanelSeeAlso`, `ActionsPanelTools`, `ActionsPanelReports`, `ActionsPanelCreate` — все встречены в выгрузках 2.11), либо ссылка на группу команд конфигурации `CommandGroup.<Имя>`.

---

## 7. Справочники (Catalogs)

XML-элемент: `<Catalog>`. Категория InternalInfo: CatalogObject, CatalogRef, CatalogSelection, CatalogList, CatalogManager.

### 7.1. Специфичные свойства

**Иерархия:**

```xml
<Hierarchical>true</Hierarchical>
<HierarchyType>HierarchyFoldersAndItems</HierarchyType>  <!-- HierarchyFoldersAndItems | HierarchyOfItems -->
<LimitLevelCount>true</LimitLevelCount>
<LevelCount>3</LevelCount>
<FoldersOnTop>true</FoldersOnTop>
```

**Код и наименование:**

```xml
<CodeLength>11</CodeLength>
<CodeType>String</CodeType>                          <!-- String | Number -->
<CodeAllowedLength>Variable</CodeAllowedLength>      <!-- Variable | Fixed -->
<CodeSeries>WholeCatalog</CodeSeries>                <!-- WholeCatalog | WithinOwnerSubordination | WithinSubordination -->
<DescriptionLength>150</DescriptionLength>
<CheckUnique>true</CheckUnique>
<Autonumbering>true</Autonumbering>
<DefaultPresentation>AsDescription</DefaultPresentation>  <!-- AsDescription | AsCode; у задачи AsDescription | AsNumber -->
```

**Владелец:**

```xml
<Owners>
    <xr:Item xsi:type="xr:MDObjectRef">Catalog.Контрагенты</xr:Item>
</Owners>
<SubordinationUse>ToItems</SubordinationUse>  <!-- ToItems | ToFolders | ToFoldersAndItems -->
```

**Прочее:**

```xml
<EditType>InDialog</EditType>               <!-- InDialog | InList | BothWays -->
<QuickChoice>true</QuickChoice>              <!-- boolean (у реквизитов — enum Auto|Use|DontUse) -->
<ChoiceMode>BothWays</ChoiceMode>            <!-- BothWays | FromForm | QuickChoice -->
<PredefinedDataUpdate>Auto</PredefinedDataUpdate>  <!-- Auto | DontAutoUpdate | AutoUpdate -->
```

Значения проверены на выгрузках 2.11 (744 справочника): `QuickChoice` на уровне объекта — `true`/`false`, а на уровне реквизита — `Auto`/`Use`/`DontUse`, так что тип свойства зависит от уровня; `ChoiceMode` — `BothWays` 728, `FromForm` 9, `QuickChoice` 7; `PredefinedDataUpdate` — `Auto` 733, `DontAutoUpdate` 6, `AutoUpdate` 5.

### 7.2. Предопределённые элементы (Predefined.xml)

Файл `Ext/Predefined.xml` содержит предопределённые элементы справочника, плана счетов, ПВХ или ПВР (если есть). Формат проверен на выгрузках 2.11 (217 файлов во всех 5 конфигурациях). Пример (BUH, `Catalogs/ВидыКонтактнойИнформации/Ext/Predefined.xml`, сокращено):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<PredefinedData xmlns="http://v8.1c.ru/8.3/xcf/predef"
        xmlns:v8="http://v8.1c.ru/8.1/data/core"
        xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
        xmlns:xs="http://www.w3.org/2001/XMLSchema"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
        xsi:type="CatalogPredefinedItems" version="2.11">
    <Item id="0aa28650-7012-4289-9b0c-256af59753ec">
        <Name>СправочникКонтактныеЛица</Name>
        <Code/>
        <Description>Контактная информация справочника "Контактные лица"</Description>
        <IsFolder>true</IsFolder>
        <ChildItems>
            <Item id="125756c6-d55f-4411-b2d0-e8cd53187d7f">
                <Name>EmailКонтактныеЛица</Name>
                <Code/>
                <Description>Email</Description>
                <IsFolder>false</IsFolder>
            </Item>
        </ChildItems>
    </Item>
</PredefinedData>
```

**Правила:**
- Корень `<PredefinedData>` в пространстве имён `http://v8.1c.ru/8.3/xcf/predef` (не `MDClasses`), с атрибутами `xsi:type` и `version`.
- `xsi:type` корня задаёт вид владельца:

  | Владелец | `xsi:type` |
  |---|---|
  | Справочник | `CatalogPredefinedItems` |
  | План счетов | `ChartOfAccountsPredefinedItems` |
  | ПВХ | `PlanOfCharacteristicKindPredefinedItems` |
  | ПВР | `CalculationTypePredefinedItems` |

- Каждый `<Item>` имеет атрибут `id` (GUID предопределённого элемента).
- Иерархия — вложенные `<Item>` внутри `<ChildItems>` (группы справочника/ПВХ, субсчета плана счетов); глубина произвольная.
- Поля идут в фиксированном порядке: `Name Code Description`, затем поля вида (см. ниже), затем `ChildItems`. Значений обычных реквизитов в файле нет.
- `<Code/>` может быть пустым (755 случаев в выгрузках 2.11). Числовой код записывается с типом: `<Code xsi:type="xs:decimal">0</Code>`; строковый — без `xsi:type`, с сохранением хвостовых пробелов (`<Code>00008     </Code>`).

**Поля по видам** (порядок как в файле):

| Вид | Поля после `Name Code Description` |
|---|---|
| Справочник | `IsFolder` |
| ПВХ | `Type`, `IsFolder` |
| План счетов | `AccountType`, `OffBalance`, `Order`, `AccountingFlags`, `ExtDimensionTypes` (последний — только если у счёта есть субконто) |
| ПВР | `ActionPeriodIsBase`, `Base` (если заданы базовые виды расчёта) |

План счетов (BUH, `ChartsOfAccounts/Хозрасчетный/Ext/Predefined.xml`):

```xml
<Item id="46577474-4d50-41f5-94fe-28c866b17629">
    <Name>ИнвестиционнаяНедвижимость</Name>
    <Code>100</Code>
    <Description>Инвестиционная недвижимость</Description>
    <AccountType>Active</AccountType>          <!-- Active | Passive | ActivePassive -->
    <OffBalance>false</OffBalance>
    <Order>100</Order>
    <AccountingFlags>
        <Flag ref="ChartOfAccounts.Хозрасчетный.AccountingFlag.Валютный">false</Flag>
        <Flag ref="ChartOfAccounts.Хозрасчетный.AccountingFlag.НалоговыйУчет">true</Flag>
    </AccountingFlags>
    <ExtDimensionTypes>
        <ExtDimensionType name="ChartOfCharacteristicTypes.ВидыСубконтоХозрасчетные.ОсновныеСредства">
            <Turnover>false</Turnover>
            <AccountingFlags>
                <Flag ref="ChartOfAccounts.Хозрасчетный.ExtDimensionAccountingFlag.Суммовой">true</Flag>
            </AccountingFlags>
        </ExtDimensionType>
    </ExtDimensionTypes>
</Item>
```

ПВХ — `Type` содержит описание типа значения (`v8:Type` и квалификаторы `v8:StringQualifiers`/`v8:NumberQualifiers`/`v8:DateQualifiers`); префикс `cfg` объявлен локально:

```xml
<Type>
    <v8:Type xmlns:d4p1="http://v8.1c.ru/8.1/data/enterprise/current-config">d4p1:CatalogRef.БанковскиеСчета</v8:Type>
</Type>
<IsFolder>false</IsFolder>
```

ПВР:

```xml
<ActionPeriodIsBase>false</ActionPeriodIsBase>
<Base>
    <CalculationType>ChartOfCalculationTypes.ОтражениеЗарплатыОрганизаций.НачислениеСдельно</CalculationType>
</Base>
```

> Не путать: поле `Predefined.xml` называется `ActionPeriodIsBase`, а стандартный реквизит ПВР (§12.3, права ролей) — `ActionPeriodIsBasic`.

---

## 8. Документы (Documents)

XML-элемент: `<Document>`. Категория InternalInfo: DocumentObject, DocumentRef, DocumentSelection, DocumentList, DocumentManager.

### 8.1. Специфичные свойства

**Нумерация:**

```xml
<Numerator/>                                          <!-- Ссылка на нумератор (опционально) -->
<NumberType>String</NumberType>                       <!-- String | Number -->
<NumberLength>11</NumberLength>
<NumberAllowedLength>Variable</NumberAllowedLength>   <!-- Variable | Fixed -->
<NumberPeriodicity>Year</NumberPeriodicity>            <!-- Nonperiodical | Year | Quarter | Month | Day -->
<CheckUnique>true</CheckUnique>
<Autonumbering>true</Autonumbering>
```

**Проведение:**

```xml
<Posting>Allow</Posting>                              <!-- Allow | Deny -->
<RealTimePosting>Allow</RealTimePosting>              <!-- Allow | Deny -->
<PostInPrivilegedMode>true</PostInPrivilegedMode>
<UnpostInPrivilegedMode>true</UnpostInPrivilegedMode>
```

**Движения по регистрам:**

```xml
<RegisterRecords>
    <xr:Item xsi:type="xr:MDObjectRef">AccumulationRegister.ТоварыНаСкладах</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">InformationRegister.ЦеныНоменклатуры</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">AccountingRegister.Хозрасчетный</xr:Item>
</RegisterRecords>
<RegisterRecordsDeletion>AutoDeleteOnUnpost</RegisterRecordsDeletion>   <!-- AutoDeleteOnUnpost | AutoDeleteOff -->
<RegisterRecordsWritingOnPost>WriteSelected</RegisterRecordsWritingOnPost>  <!-- WriteSelected | WriteModified -->
<SequenceFilling>AutoFill</SequenceFilling>                              <!-- AutoFill | AutoFillOff -->
```

### 8.2. Стандартные реквизиты документа

- **Ref** — ссылка
- **DeletionMark** — пометка удаления
- **Date** — дата документа
- **Number** — номер документа
- **Posted** — проведён

В блоке `<StandardAttributes>` выгрузки 2.11 порядок другой: `Posted Ref DeletionMark Date Number` (133 документа с блоком, все 5 конфигураций; см. §5).

---

## 9. Регистры

### 9.1. Регистры сведений (InformationRegisters)

XML-элемент: `<InformationRegister>`.

**Специфичные свойства:**

```xml
<EditType>InList</EditType>                     <!-- InDialog | InList | BothWays — способ редактирования записей -->
<DefaultRecordForm>InformationRegister.КурсыВалют.Form.ФормаЗаписи</DefaultRecordForm>  <!-- основная форма записи (или пусто) -->
<DefaultListForm/>
<AuxiliaryRecordForm/>                          <!-- дополнительная форма записи -->
<AuxiliaryListForm/>
<InformationRegisterPeriodicity>Month</InformationRegisterPeriodicity>
    <!-- Nonperiodical | Second | Day | Month | Quarter | Year | RecorderPosition -->
<WriteMode>Independent</WriteMode>              <!-- Independent | RecorderSubordinate -->
<MainFilterOnPeriod>true</MainFilterOnPeriod>
<EnableTotalsSliceFirst>false</EnableTotalsSliceFirst>
<EnableTotalsSliceLast>false</EnableTotalsSliceLast>
<RecordPresentation>...</RecordPresentation>                  <!-- v8:item, представление записи -->
<ExtendedRecordPresentation>...</ExtendedRecordPresentation>  <!-- v8:item, расширенное представление записи -->
```

- `WriteMode=Independent` — записи создаются напрямую, без документа-регистратора
- `WriteMode=RecorderSubordinate` — записи привязаны к документу-регистратору
- `RecorderPosition` — непериодический, но подчинённый регистратору (период = момент записи регистратора)

**Полный порядок свойств** (проверено на выгрузках 2.11: все 1057 регистров сведений, одна последовательность; `StandardAttributes` есть у 499):

`Name Synonym Comment UseStandardCommands EditType DefaultRecordForm DefaultListForm AuxiliaryRecordForm AuxiliaryListForm [StandardAttributes] InformationRegisterPeriodicity WriteMode MainFilterOnPeriod IncludeHelpInContents DataLockControlMode FullTextSearch EnableTotalsSliceFirst EnableTotalsSliceLast RecordPresentation ExtendedRecordPresentation ListPresentation ExtendedListPresentation Explanation DataHistory UpdateDataHistoryImmediatelyAfterWrite ExecuteAfterWriteDataHistoryVersionProcessing`

Свойства, которых нет у других регистров: `EditType` (`InList` 555, `InDialog` 485, `BothWays` 17), формы записи `DefaultRecordForm`/`AuxiliaryRecordForm` (у регистра сведений есть форма записи, у остальных регистров — только форма списка) и представления записи `RecordPresentation`/`ExtendedRecordPresentation`. Пустая форма — `<DefaultRecordForm/>`; заполненная — ссылка `InformationRegister.<Имя>.Form.<Форма>`.

**Дочерние объекты (ChildObjects):**

- `<Dimension>` — измерения (ключевые поля)
- `<Resource>` — ресурсы (хранимые значения)
- `<Attribute>` — реквизиты (дополнительная информация)
- `<Form>`, `<Template>`, `<Command>`

### 9.2. Измерение (Dimension)

Дополнительные свойства по сравнению с обычным реквизитом (пример — регистр сведений; у других видов регистров набор свой, см. §9.7):

```xml
<Dimension uuid="...">
    <Properties>
        <!-- Общий блок реквизита (Name … ChoiceHistoryOnInput), затем: -->
        <Master>true</Master>                           <!-- Ведущее измерение -->
        <MainFilter>true</MainFilter>                   <!-- Основной отбор -->
        <DenyIncompleteValues>true</DenyIncompleteValues> <!-- Запрет незаполненных -->
        <Indexing>DontIndex</Indexing>
        <FullTextSearch>Use</FullTextSearch>
        <DataHistory>Use</DataHistory>
    </Properties>
</Dimension>
```

### 9.3. Ресурс (Resource)

Общий блок реквизита плюс свойства, зависящие от вида регистра (§9.7). Семантически ресурс — это хранимое значение, по которому возможна агрегация. У ресурса регистра сведений есть `Indexing`, у ресурсов остальных регистров — нет (только `FullTextSearch`).

### 9.4. Регистры накопления (AccumulationRegisters)

XML-элемент: `<AccumulationRegister>`.

**Специфичные свойства:**

```xml
<RegisterType>Balance</RegisterType>        <!-- Balance (остатки) | Turnovers (обороты) -->
<EnableTotalsSplitting>true</EnableTotalsSplitting>
```

- `Balance` — хранит остатки (приход/расход → итоговое сальдо)
- `Turnovers` — хранит только обороты (без остатков)

**Полный порядок свойств** (проверено на выгрузках 2.11, все 294 регистра накопления): `Name Synonym Comment UseStandardCommands DefaultListForm AuxiliaryListForm RegisterType IncludeHelpInContents [StandardAttributes] DataLockControlMode FullTextSearch EnableTotalsSplitting ListPresentation ExtendedListPresentation Explanation`. Стандартный реквизит `RecordType` (вид движения) — только у `RegisterType=Balance` (§5.3).

**Дочерние объекты:** `<Dimension>`, `<Resource>`, `<Attribute>`. Набор свойств полей — §9.7. Агрегаты оборотного регистра — `Ext/Aggregates.xml` (§9.9).

### 9.5. Регистры бухгалтерии (AccountingRegisters)

XML-элемент: `<AccountingRegister>`.

**Специфичные свойства:**

```xml
<ChartOfAccounts>ChartOfAccounts.Хозрасчетный</ChartOfAccounts>  <!-- Ссылка на план счетов -->
<Correspondence>true</Correspondence>                              <!-- Корреспонденция (двойная запись) -->
<PeriodAdjustmentLength>3</PeriodAdjustmentLength>
```

**Полный порядок свойств** (проверено на выгрузках 2.11, все 6 регистров бухгалтерии): `Name Synonym Comment UseStandardCommands IncludeHelpInContents ChartOfAccounts Correspondence PeriodAdjustmentLength DefaultListForm AuxiliaryListForm [StandardAttributes] DataLockControlMode EnableTotalsSplitting FullTextSearch ListPresentation ExtendedListPresentation Explanation`.

**Стандартные реквизиты** включают Account, ExtDimension1-3, ExtDimensionType1-3 — субконто и виды субконто, привязанные к счёту через LinkByType (их число — `MaxExtDimensionCount` плана счетов), а также `RecordType` и `PeriodAdjustment` (§5.3).

**Дочерние объекты:** `<Dimension>` (доп. разрезы, напр. Организация), `<Resource>` и `<Attribute>`. Ресурсы и реквизиты в регистрах бухгалтерии есть: в выгрузках 2.11 у 6 регистров — 15 измерений, 20 ресурсов и 21 реквизит; ресурсы — суммы, количества, валютные суммы (`Сумма`, `Количество`, `ВалютнаяСумма`, `СуммаВал`…), реквизиты — `Содержание`, `НомерЖурнала` и т.п. Порядок групп — `Dimension Resource Attribute` (§6). Специфичные свойства полей (`Balance`, `AccountingFlag`, `ExtDimensionAccountingFlag`) — §9.7.

### 9.6. Регистры расчёта (CalculationRegisters)

XML-элемент: `<CalculationRegister>`.

**Специфичные свойства:**

```xml
<ChartOfCalculationTypes>ChartOfCalculationTypes.Начисления</ChartOfCalculationTypes>
<Periodicity>Month</Periodicity>             <!-- Month | Quarter | Year -->
<ActionPeriod>true</ActionPeriod>            <!-- Период действия -->
<BasePeriod>true</BasePeriod>                <!-- Базовый период -->
<Schedule>InformationRegister.ГрафикиРаботы</Schedule>
<ScheduleValue>InformationRegister.ГрафикиРаботы.Resource.ЗначениеДень</ScheduleValue>
<ScheduleDate>InformationRegister.ГрафикиРаботы.Dimension.Дата</ScheduleDate>
```

**Полный порядок свойств** (проверено на выгрузках 2.11, все 10 регистров расчёта): `Name Synonym Comment UseStandardCommands DefaultListForm AuxiliaryListForm Periodicity ActionPeriod BasePeriod Schedule ScheduleValue ScheduleDate ChartOfCalculationTypes IncludeHelpInContents DataLockControlMode FullTextSearch ListPresentation ExtendedListPresentation Explanation`. Блока `StandardAttributes` в выгрузках 2.11 у регистров расчёта нет.

**Специфика полей:** измерения и реквизиты содержат `<ScheduleLink>` — ссылку на измерение регистра-графика (`InformationRegister.<График>.Dimension.<Имя>`) или пустой `<ScheduleLink/>`; измерения ещё и `<BaseDimension>` (boolean). См. §9.7.

**Дочерние объекты:** `<Resource>`, `<Attribute>`, `<Dimension>`, `<Recalculation>` (перерасчёты, §9.8), `<Form>`, `<Template>`, `<Command>` — в этом порядке групп.

### 9.7. Набор свойств полей по видам регистров

Все поля регистров (`Dimension`, `Resource`, `Attribute`) начинаются общим блоком реквизита:

`Name Synonym Comment Type PasswordMode Format EditFormat ToolTip MarkNegatives Mask MultiLine ExtendedEdit MinValue MaxValue [FillFromFillingValue FillValue] FillChecking ChoiceFoldersAndItems ChoiceParameterLinks ChoiceParameters QuickChoice CreateOnInput ChoiceForm LinkByType ChoiceHistoryOnInput`

`FillFromFillingValue` и `FillValue` есть **только у полей регистра сведений**. Дальше идут свойства вида (проверено на выгрузках 2.11, все 5 конфигураций; внутри каждой клетки последовательность одна для всех полей):

| Регистр | Dimension | Resource | Attribute |
|---|---|---|---|
| Сведений | `Master MainFilter DenyIncompleteValues Indexing FullTextSearch DataHistory` (2550) | `Indexing FullTextSearch DataHistory` (3432) | `Indexing FullTextSearch DataHistory` (650) |
| Накопления | `DenyIncompleteValues Indexing FullTextSearch UseInTotals` (1727) | `FullTextSearch` (632) | `Indexing FullTextSearch` (540) |
| Бухгалтерии | `Balance AccountingFlag DenyIncompleteValues Indexing FullTextSearch` (15) | `Balance AccountingFlag ExtDimensionAccountingFlag FullTextSearch` (20) | `Indexing FullTextSearch` (21) |
| Расчёта | `DenyIncompleteValues BaseDimension ScheduleLink Indexing FullTextSearch` (26) | `FullTextSearch` (36) | `ScheduleLink Indexing FullTextSearch` (131) |

| Свойство | Тип | Описание |
|---|---|---|
| `Master` | boolean | Ведущее измерение регистра сведений |
| `MainFilter` | boolean | Основной отбор |
| `DenyIncompleteValues` | boolean | Запрет незаполненных значений |
| `UseInTotals` | boolean | Использовать измерение в итогах (РН; `false` у 72 из 1727 измерений) |
| `Balance` | boolean | Балансовый (РБ): поле участвует в балансе (`Дт = Кт`) |
| `AccountingFlag` | ссылка или пусто | Признак учёта плана счетов `ChartOfAccounts.<План>.AccountingFlag.<Имя>`, от которого зависит заполнение поля (РБ) |
| `ExtDimensionAccountingFlag` | ссылка или пусто | Признак учёта субконто `ChartOfAccounts.<План>.ExtDimensionAccountingFlag.<Имя>` (только ресурсы РБ) |
| `BaseDimension` | boolean | Базовое измерение (РР) |
| `ScheduleLink` | ссылка или пусто | Связь с измерением регистра-графика `InformationRegister.<График>.Dimension.<Имя>` (РР) |

`DataHistory` есть только у полей регистра сведений; `Indexing` — у всех измерений и реквизитов, но не у ресурсов (кроме регистра сведений).

### 9.8. Перерасчёт (Recalculation)

Подчинённый объект регистра расчёта. В `ChildObjects` регистра записан **только именем** (`<Recalculation>ПерерасчетВзносовВФонды</Recalculation>`), а описан в отдельном файле `CalculationRegisters/<Регистр>/Recalculations/<Имя>.xml` с собственным `InternalInfo` (проверено на выгрузках 2.11: 4 перерасчёта — 3 в УПП, 1 в BUH). Это второй, кроме таблицы внешнего источника (§26), подчинённый объект со своим `InternalInfo` в отдельном файле.

```xml
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses" ... version="2.11">
    <Recalculation uuid="942013c8-18b9-4301-9ad0-d568974693f3">
        <InternalInfo>
            <xr:GeneratedType name="RecalculationRecord.ВзносыВФонды.ПерерасчетВзносовВФонды" category="Record">
                <xr:TypeId>...</xr:TypeId>
                <xr:ValueId>...</xr:ValueId>
            </xr:GeneratedType>
            <xr:GeneratedType name="RecalculationManager.ВзносыВФонды.ПерерасчетВзносовВФонды" category="Manager">...</xr:GeneratedType>
            <xr:GeneratedType name="RecalculationRecordSet.ВзносыВФонды.ПерерасчетВзносовВФонды" category="RecordSet">...</xr:GeneratedType>
        </InternalInfo>
        <Properties>
            <Name>ПерерасчетВзносовВФонды</Name>
            <Synonym>...</Synonym>
            <Comment/>
            <DataLockControlMode>Automatic</DataLockControlMode>
        </Properties>
        <ChildObjects>
            <Dimension uuid="ef0eaa26-da37-4324-beb2-a55def52a02c">
                <Properties>
                    <Name>Сотрудник</Name>
                    <Synonym>...</Synonym>
                    <Comment/>
                    <RegisterDimension>CalculationRegister.ВзносыВФонды.Dimension.Сотрудник</RegisterDimension>
                    <LeadingRegisterData>
                        <xr:Item xsi:type="xr:MDObjectRef">CalculationRegister.ОсновныеНачисленияРаботниковОрганизаций.Dimension.Сотрудник</xr:Item>
                    </LeadingRegisterData>
                </Properties>
            </Dimension>
        </ChildObjects>
    </Recalculation>
</MetaDataObject>
```

**Правила:**
- `GeneratedType` перерасчёта — три категории `Record`, `Manager`, `RecordSet`; имя **трёхчастное**: `Recalculation<Категория>.<Регистр>.<Перерасчёт>`. У регистра расчёта при этом всегда (даже без перерасчётов) есть категория `Recalcs` с именем `RecalculationsManager.<Регистр>`.
- Свойства перерасчёта — `Name Synonym Comment DataLockControlMode`.
- Измерение перерасчёта (`Dimension uuid`) имеет только `Name Synonym Comment RegisterDimension LeadingRegisterData`: `RegisterDimension` — измерение своего регистра, `LeadingRegisterData` — список `xr:Item xsi:type="xr:MDObjectRef"` с измерениями ведущих регистров (в выгрузках — по одному элементу). `InternalInfo` у измерения нет.
- Модулей и других файлов у перерасчёта нет; в правах ролей он адресуется как `CalculationRegister.<Регистр>.Recalculation.<Имя>` (§29), в составе плана обмена — так же.

### 9.9. Агрегаты регистра накопления (Ext/Aggregates.xml)

Оборотный регистр накопления может иметь файл `AccumulationRegisters/<Имя>/Ext/Aggregates.xml` (проверено на выгрузках 2.11: 5 файлов в УПП, 53 агрегата; у всех пяти регистров `RegisterType=Turnovers`):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<AccumulationRegisterAggregates xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"
        xmlns:v8="http://v8.1c.ru/8.1/data/core" xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
        xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
        version="2.11">
    <Aggregate id="b6436eaf-97f1-45be-82a3-ddb76a0a7ffa">
        <Use>Always</Use>                <!-- Always | Auto -->
        <Periodicity>Auto</Periodicity>  <!-- в выгрузках только Auto -->
        <Dimensions>
            <Dimension ref="AccumulationRegister.Продажи.Dimension.Номенклатура">true</Dimension>
            <Dimension ref="AccumulationRegister.Продажи.Dimension.Контрагент">false</Dimension>
            <!-- … по элементу на КАЖДОЕ измерение регистра … -->
        </Dimensions>
    </Aggregate>
</AccumulationRegisterAggregates>
```

- Корень `<AccumulationRegisterAggregates>` в пространстве `http://v8.1c.ru/8.3/xcf/extrnprops`, атрибут `version`.
- `<Aggregate id="GUID">` — последовательность `Use Periodicity Dimensions`; `Use`: `Always` (5) или `Auto` (48).
- `<Dimensions>` перечисляет **все** измерения регистра в порядке `ChildObjects` (сверено для всех 53 агрегатов); значение `true` — измерение входит в агрегат, `false` — нет. Ссылка — в атрибуте `ref` (`AccumulationRegister.<Имя>.Dimension.<Измерение>`).

---

## 10. Планы счетов (ChartsOfAccounts)

XML-элемент: `<ChartOfAccounts>`.

### 10.1. Специфичные свойства

```xml
<ExtDimensionTypes>ChartOfCharacteristicTypes.ВидыСубконтоХозрасчетные</ExtDimensionTypes>
<MaxExtDimensionCount>3</MaxExtDimensionCount>
<CodeMask>@@@.@@.@</CodeMask>         <!-- Маска кода счёта -->
<CodeLength>8</CodeLength>
<DescriptionLength>120</DescriptionLength>
<CodeSeries>WholeChartOfAccounts</CodeSeries>
<AutoOrderByCode>true</AutoOrderByCode>
<OrderLength>5</OrderLength>
```

**Свойства `Hierarchical` у плана счетов нет** — иерархия счетов (субсчета) встроена, а не настраивается (проверено на выгрузках 2.11: 6 планов счетов, ни у одного нет `Hierarchical`, `HierarchyType`, `LevelCount`, `FoldersOnTop`). Стандартный реквизит `Parent` при этом есть (§5).

**Полный порядок свойств** (проверено на выгрузках 2.11): `Name Synonym Comment UseStandardCommands IncludeHelpInContents BasedOn ExtDimensionTypes MaxExtDimensionCount CodeMask CodeLength DescriptionLength CodeSeries CheckUnique DefaultPresentation [StandardAttributes] Characteristics [StandardTabularSections] PredefinedDataUpdate EditType QuickChoice ChoiceMode InputByString SearchStringModeOnInputByString FullTextSearchOnInputByString ChoiceDataGetModeOnInputByString CreateOnInput ChoiceHistoryOnInput DefaultObjectForm DefaultListForm DefaultChoiceForm AuxiliaryObjectForm AuxiliaryListForm AuxiliaryChoiceForm AutoOrderByCode OrderLength DataLockFields DataLockControlMode FullTextSearch DataHistory UpdateDataHistoryImmediatelyAfterWrite ExecuteAfterWriteDataHistoryVersionProcessing ObjectPresentation ExtendedObjectPresentation ListPresentation ExtendedListPresentation Explanation`.

### 10.2. Специфичные стандартные реквизиты

- **Type** — тип счёта (`Active` | `Passive` | `ActivePassive`)
- **OffBalance** — забалансовый
- **Order** — порядок

### 10.3. Стандартная табличная часть (StandardTabularSections)

```xml
<StandardTabularSections>
    <xr:StandardTabularSection name="ExtDimensionTypes">
        <xr:StandardAttributes>
            <xr:StandardAttribute name="TurnoversOnly">...</xr:StandardAttribute>
            <xr:StandardAttribute name="Predefined">...</xr:StandardAttribute>
            <xr:StandardAttribute name="ExtDimensionType">...</xr:StandardAttribute>
            <xr:StandardAttribute name="LineNumber">...</xr:StandardAttribute>
        </xr:StandardAttributes>
    </xr:StandardTabularSection>
</StandardTabularSections>
```

### 10.4. Специфичные дочерние объекты

- **AccountingFlag** — признаки учёта (напр. `Валютный`, `Количественный`, `НалоговыйУчет`):

```xml
<AccountingFlag uuid="...">
    <Properties>
        <Name>Валютный</Name>
        <Synonym>...</Synonym>
        <Type><v8:Type>xs:boolean</v8:Type></Type>
        <!-- стандартные свойства реквизита -->
    </Properties>
</AccountingFlag>
```

- **ExtDimensionAccountingFlag** — признаки учёта субконто (напр. `Суммовой`, `Валютный`, `Количественный`):

```xml
<ExtDimensionAccountingFlag uuid="...">
    <Properties>
        <Name>Суммовой</Name>
        <Type><v8:Type>xs:boolean</v8:Type></Type>
        <!-- ... -->
    </Properties>
</ExtDimensionAccountingFlag>
```

---

## 11. Планы видов характеристик (ChartsOfCharacteristicTypes)

XML-элемент: `<ChartOfCharacteristicTypes>`.

### 11.1. Специфичные свойства

```xml
<CharacteristicExtValues>Catalog.Субконто</CharacteristicExtValues>  <!-- Доп. значения характеристик -->
<Type>
    <!-- Составной тип со ВСЕМИ допустимыми типами значений характеристик -->
    <v8:Type>cfg:CatalogRef.Контрагенты</v8:Type>
    <v8:Type>cfg:CatalogRef.Номенклатура</v8:Type>
    <!-- ... сотни типов ... -->
</Type>
<Hierarchical>false</Hierarchical>
```

Стандартный реквизит **ValueType** определяет тип значения конкретного вида характеристики.

Порядок свойств (проверено на выгрузках 2.11, 36 ПВХ; блок `StandardAttributes` есть у половины, порядок остальных совпадает):

```
Name Synonym Comment UseStandardCommands IncludeHelpInContents CharacteristicExtValues Type Hierarchical
FoldersOnTop CodeLength CodeAllowedLength DescriptionLength CodeSeries CheckUnique Autonumbering
DefaultPresentation [StandardAttributes] Characteristics PredefinedDataUpdate EditType QuickChoice ChoiceMode
InputByString CreateOnInput SearchStringModeOnInputByString ChoiceDataGetModeOnInputByString
FullTextSearchOnInputByString ChoiceHistoryOnInput DefaultObjectForm DefaultFolderForm DefaultListForm
DefaultChoiceForm DefaultFolderChoiceForm AuxiliaryObjectForm AuxiliaryFolderForm AuxiliaryListForm
AuxiliaryChoiceForm AuxiliaryFolderChoiceForm BasedOn DataLockFields DataLockControlMode FullTextSearch
ObjectPresentation ExtendedObjectPresentation ListPresentation ExtendedListPresentation Explanation
DataHistory UpdateDataHistoryImmediatelyAfterWrite ExecuteAfterWriteDataHistoryVersionProcessing
```

Значения в выгрузках 2.11:

| Свойство | Значения (кол-во) | Примечание |
|---|---|---|
| `CodeSeries` | `WholeCharacteristicKind` 33, `WithinSubordination` 3 | у ПВХ своё значение «во всём плане», не `WholeCatalog` |
| `Hierarchical` | `false` 23, `true` 13 | у ПВХ — только группы (иерархии элементов нет) |
| `CodeLength` | 0…20 (0 — 9 ПВХ без кода) | |
| `CodeAllowedLength` | `Fixed` 27, `Variable` 9 | |
| `EditType` | `InDialog` 18, `InList` 13, `BothWays` 5 | |
| `DataLockControlMode` | `Automatic` 20, `Managed` 16 | |
| `ChoiceMode` | `BothWays` | |
| `DefaultPresentation` | `AsDescription` | |
| `CreateOnInput` | `DontUse` | |
| `QuickChoice` | `false` (boolean) | |

---

## 12. Планы видов расчёта (ChartsOfCalculationTypes)

XML-элемент: `<ChartOfCalculationTypes>`.

### 12.1. Специфичные свойства

```xml
<DependenceOnCalculationTypes>OnActionPeriod</DependenceOnCalculationTypes>  <!-- DontUse | OnActionPeriod | OnRegistrationPeriod -->
<BaseCalculationTypes>
    <xr:Item xsi:type="xr:MDObjectRef">ChartOfCalculationTypes.Начисления</xr:Item>
</BaseCalculationTypes>
<ActionPeriodUse>true</ActionPeriodUse>
```

`DependenceOnCalculationTypes` в выгрузках 2.11: `OnActionPeriod` 6, `OnRegistrationPeriod` 4 (из 10 ПВР); `DontUse` — по `meta-dsl`, в выгрузках не встречен.

### 12.2. Дополнительные генерируемые типы

- `DisplacingCalculationTypes.{Имя}` — вытесняющие виды расчёта
- `BaseCalculationTypes.{Имя}` — базовые виды расчёта
- `LeadingCalculationTypes.{Имя}` — ведущие виды расчёта

### 12.3. Специфичный стандартный реквизит

- **ActionPeriodIsBasic** — период действия является базовым

Предопределённые виды расчёта — в `Ext/Predefined.xml` (§7.2, `xsi:type="CalculationTypePredefinedItems"`); там соответствующее поле называется `ActionPeriodIsBase`, не `ActionPeriodIsBasic`. Предопределённые счета и виды характеристик — там же (§7.2).

---

## 13. Бизнес-процессы (BusinessProcesses)

XML-элемент: `<BusinessProcess>`.

### 13.1. Специфичные свойства

```xml
<EditType>InDialog</EditType>
<NumberType>String</NumberType>
<NumberLength>11</NumberLength>
<NumberAllowedLength>Variable</NumberAllowedLength>
<CheckUnique>true</CheckUnique>
<Autonumbering>true</Autonumbering>
<NumberPeriodicity>Year</NumberPeriodicity>            <!-- Nonperiodical | Year | Quarter | Month | Day, как у документа -->
<Task>Task.ЗадачаИсполнителя</Task>                    <!-- Задача, которую создают точки маршрута -->
<CreateTaskInPrivilegedMode>false</CreateTaskInPrivilegedMode>
```

**Полный порядок свойств** (проверено на выгрузках 2.11: 5 бизнес-процессов в HelpDesk, УПП, УТ):

`Name Synonym Comment UseStandardCommands EditType InputByString CreateOnInput SearchStringModeOnInputByString ChoiceDataGetModeOnInputByString FullTextSearchOnInputByString DefaultObjectForm DefaultListForm DefaultChoiceForm AuxiliaryObjectForm AuxiliaryListForm AuxiliaryChoiceForm ChoiceHistoryOnInput NumberType NumberLength NumberAllowedLength CheckUnique [StandardAttributes] Characteristics Autonumbering BasedOn NumberPeriodicity Task CreateTaskInPrivilegedMode DataLockFields DataLockControlMode IncludeHelpInContents FullTextSearch ObjectPresentation ExtendedObjectPresentation ListPresentation ExtendedListPresentation Explanation DataHistory UpdateDataHistoryImmediatelyAfterWrite ExecuteAfterWriteDataHistoryVersionProcessing`

| Свойство | Тип | Описание |
|---|---|---|
| `Task` | ссылка `Task.<Имя>` | Задача бизнес-процесса (во всех 5 заполнена) |
| `NumberPeriodicity` | enum | Периодичность номера: в выгрузках `Year` 3, `Nonperiodical` 2 |
| `CreateTaskInPrivilegedMode` | boolean | Создавать задачи в привилегированном режиме (`false` 4, `true` 1) |

**InternalInfo:** `Object Ref Selection List Manager RoutePointRef` — шестая категория `RoutePointRef` даёт тип точки маршрута `BusinessProcessRoutePointRef.<Имя>` (у всех 5). В реквизитах он пишется как `<v8:Type>cfg:BusinessProcessRoutePointRef.<Имя></v8:Type>`, набор всех точек — `<v8:TypeSet>cfg:BusinessProcessRoutePointRef</v8:TypeSet>` (§4.3).

### 13.2. Стандартные реквизиты

- **Started** — запущен
- **Completed** — завершён
- **HeadTask** — ведущая задача
- **Ref**, **DeletionMark**, **Date**, **Number**

Порядок в блоке `<StandardAttributes>` (HelpDesk): `Started HeadTask Completed Ref DeletionMark Date Number`.

### 13.3. Карта маршрута (Flowchart.xml)

Файл `Ext/Flowchart.xml` содержит графическую схему маршрута бизнес-процесса: точки маршрута и соединяющие их линии. Формат проверен на выгрузках 2.11 (5 файлов: HelpDesk 1, УПП 1, УТ 3). Пример (HelpDesk, `BusinessProcesses/Задание/Ext/Flowchart.xml`, сокращено):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<GraphicalSchema xmlns="http://v8.1c.ru/8.3/xcf/scheme"
        xmlns:sch="http://v8.1c.ru/8.2/data/graphscheme"
        xmlns:style="http://v8.1c.ru/8.1/data/ui/style" xmlns:v8="http://v8.1c.ru/8.1/data/core"
        xmlns:v8ui="http://v8.1c.ru/8.1/data/ui" xmlns:web="http://v8.1c.ru/8.1/data/ui/colors/web"
        xmlns:win="http://v8.1c.ru/8.1/data/ui/colors/windows" xmlns:xs="http://www.w3.org/2001/XMLSchema"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.11">
    <BackColor>style:FieldBackColor</BackColor>
    <GridEnabled>true</GridEnabled>
    <DrawGridMode>Lines</DrawGridMode>
    <GridHorizontalStep>20</GridHorizontalStep>
    <GridVerticalStep>20</GridVerticalStep>
    <PrintParameters>...</PrintParameters>
    <Items>
        <Start id="1" uuid="0e506886-d155-46df-9ace-ce806b7c0b6b">
            <Properties>
                <Name>Старт</Name>
                <Title/>
                <ToolTip/>
                <TabOrder>1</TabOrder>
                <!-- … общие свойства оформления … -->
                <Location top="20" left="380" bottom="60" right="420"/>
                <Border width="1" gap="false">
                    <v8ui:style xsi:type="sch:ConnectorLineType">Solid</v8ui:style>
                </Border>
                <Picture/>
                <PictureSize>AutoSize</PictureSize>
            </Properties>
            <Events>
                <Event name="BeforeStart">СтартПередСтартом</Event>
            </Events>
        </Start>
        <ConnectionLine id="2">
            <Properties>
                <Name>Линия1</Name>
                <!-- … общие свойства оформления … -->
                <PivotPoints>
                    <Point x="400" y="60"/>
                    <Point x="400" y="100"/>
                </PivotPoints>
                <Connect>
                    <From><Item>Старт</Item><PortIndex>4</PortIndex></From>
                    <To><Item>Выполнить</Item><PortIndex>2</PortIndex></To>
                </Connect>
                <Line width="1" gap="false">
                    <v8ui:style xsi:type="sch:ConnectorLineType">Solid</v8ui:style>
                </Line>
                <DecorativeLine>false</DecorativeLine>
                <TextLocation>FirstSegment</TextLocation>
                <BeginArrow>None</BeginArrow>
                <EndArrow>Filled</EndArrow>
            </Properties>
        </ConnectionLine>
        <Activity id="3" uuid="fa123bb1-d6d4-46b6-9285-47328d5526b2">
            <Properties>
                <Name>Выполнить</Name>
                <Title><v8:item><v8:lang>ru</v8:lang><v8:content>Выполнить</v8:content></v8:item></Title>
                <!-- … общие свойства, Location, Border, Picture, PictureSize … -->
                <TaskDescription>Выполнить</TaskDescription>
                <Explanation>Исполнитель</Explanation>
                <Group>true</Group>
                <AddressingAttributes>
                    <AddressingAttribute ref="Task.ЗадачаИсполнителя.AddressingAttribute.Исполнитель">
                        <Value xsi:nil="true"/>
                    </AddressingAttribute>
                </AddressingAttributes>
            </Properties>
            <Events>
                <Event name="InteractiveActivationProcessing"/>
                <Event name="BeforeCreateTasks">ВыполнитьПередСозданиемЗадач</Event>
                <Event name="OnCreateTask">ВыполнитьПриСозданииЗадач</Event>
                <Event name="OnExecute">ВыполнитьПриВыполнении</Event>
                <Event name="CheckExecutionProcessing">...</Event>
                <Event name="BeforeExecute"/>
                <Event name="BeforeExecuteInteractively"/>
            </Events>
        </Activity>
    </Items>
</GraphicalSchema>
```

**Правила:**
- Корень `<GraphicalSchema>` в пространстве `http://v8.1c.ru/8.3/xcf/scheme` (не `MDClasses`); стили линий типизированы через `xsi:type="sch:ConnectorLineType"` из `http://v8.1c.ru/8.2/data/graphscheme`. Дочерние элементы корня: `BackColor GridEnabled DrawGridMode GridHorizontalStep GridVerticalStep PrintParameters Items` (у всех 5 файлов).
- Каждый элемент `<Items>` имеет атрибут `id` (целое; идёт по возрастанию, но с пропусками — номера удалённых элементов не переиспользуются); точки маршрута, кроме того, — атрибут `uuid` (идентификатор точки маршрута). У `ConnectionLine` и `Decoration` атрибута `uuid` нет.
- Все элементы начинают `Properties` общим блоком: `Name Title ToolTip TabOrder BackColor TextColor LineColor GroupNumber ZOrder Hyperlink Transparent Font HorizontalAlign VerticalAlign PictureLocation`. Линии ссылаются на элементы **по имени** (`<Item>`), номер порта — `<PortIndex>` (в выгрузках 0–5).
- Порядок элементов в `<Items>` — порядок `id` (порядок создания), а не логика маршрута; маршрут восстанавливается по `ConnectionLine/Connect`.

**Виды элементов** (в выгрузках 2.11, всего 130):

| Элемент | `uuid` | Свойства после общего блока | События (`<Events>`) |
|---|---|---|---|
| `Start` (5) | да | `Location Border Picture PictureSize` | `BeforeStart` |
| `Activity` (29) | да | `Location Border Picture PictureSize TaskDescription Explanation Group AddressingAttributes` | `InteractiveActivationProcessing BeforeCreateTasks OnCreateTask OnExecute CheckExecutionProcessing BeforeExecute BeforeExecuteInteractively` |
| `Condition` (4) | да | `Location Border Picture PictureSize TruePortIndex FalsePortIndex` | `ConditionCheck` |
| `Split` (3) | да | `Location Border Picture PictureSize` | — |
| `Join` (3) | да | `Location Border Picture PictureSize` | — |
| `Completion` (6) | да | `Location Border Picture PictureSize` | `OnComplete` |
| `SubBusinessProcess` (1) | да | `Location Border Picture PictureSize Subprocess TaskDescription` | `BeforeCreateTasks OnCreateTask OnCreateSubBusinessProcesses OnExecute BeforeExecute BeforeCreateSubBusinessProcesses` |
| `ConnectionLine` (63) | нет | `PivotPoints [ManualyMovedSegments] Connect Line DecorativeLine TextLocation BeginArrow EndArrow` | — |
| `Decoration` (16) | нет | `Location Picture PictureSize Shape FlipMode Angle` | — |

- `Event` пишется всегда, даже без обработчика: `<Event name="BeforeExecute"/>`; с обработчиком — имя процедуры модуля объекта текстом.
- `Activity/Group` — групповая точка маршрута (boolean). `AddressingAttributes` — по элементу `<AddressingAttribute ref="Task.<Задача>.AddressingAttribute.<Имя>">` на каждый реквизит адресации задачи, с `<Value>` (в выгрузках всегда `xsi:nil="true"`).
- `Condition`: `TruePortIndex`/`FalsePortIndex` — номера портов выходов «Истина»/«Ложь».
- `SubBusinessProcess/Subprocess` — ссылка `BusinessProcess.<Имя>`.
- `ConnectionLine`: `DecorativeLine=true` — линия-оформление вне маршрута (6 из 63); `BeginArrow`/`EndArrow` — `None`/`Filled`; `ManualyMovedSegments` (с опечаткой, как в платформе) — необязательный (8 из 63).
- `Decoration`: `Shape` — `None`, `Block`, `Document`; картинка задаётся `<Picture><Abs xmlns="http://v8.1c.ru/8.3/xcf/readable">Picture.gif</Abs><LoadTransparent xmlns="…/xcf/readable">false</LoadTransparent></Picture>` (пространство `readable` объявлено на каждом элементе как default, без префикса `xr`), а сам файл лежит в `Ext/Flowchart/Items/<ИмяДекорации>/Picture.gif` (УПП, 5 декораций). Пустая картинка — `<Picture/>`.

---

## 14. Задачи (Tasks)

XML-элемент: `<Task>`.

### 14.1. Специфичные свойства

```xml
<NumberType>String</NumberType>
<NumberLength>14</NumberLength>
<TaskNumberAutoPrefix>BusinessProcessNumber</TaskNumberAutoPrefix>  <!-- BusinessProcessNumber | DontUse -->
<DescriptionLength>150</DescriptionLength>
<Addressing>InformationRegister.ИсполнителиЗадач</Addressing>     <!-- Регистр адресации -->
<MainAddressingAttribute>Task.ЗадачаИсполнителя.AddressingAttribute.Исполнитель</MainAddressingAttribute>
<CurrentPerformer>SessionParameter.АвторизованныйПользователь</CurrentPerformer>
```

`TaskNumberAutoPrefix` в выгрузках 2.11: `DontUse` 3, `BusinessProcessNumber` 1 (из 4 задач). `Addressing`, `MainAddressingAttribute`, `CurrentPerformer` могут быть пустыми (у 2 задач нет регистра адресации). `DefaultPresentation` — `AsDescription` | `AsNumber`.

**Полный порядок свойств** (проверено на выгрузках 2.11: 4 задачи в HelpDesk, УПП, УТ):

`Name Synonym Comment UseStandardCommands NumberType NumberLength NumberAllowedLength CheckUnique Autonumbering TaskNumberAutoPrefix DescriptionLength Addressing MainAddressingAttribute CurrentPerformer BasedOn [StandardAttributes] Characteristics DefaultPresentation EditType InputByString SearchStringModeOnInputByString FullTextSearchOnInputByString ChoiceDataGetModeOnInputByString CreateOnInput DefaultObjectForm DefaultListForm DefaultChoiceForm AuxiliaryObjectForm AuxiliaryListForm AuxiliaryChoiceForm ChoiceHistoryOnInput IncludeHelpInContents DataLockFields DataLockControlMode FullTextSearch ObjectPresentation ExtendedObjectPresentation ListPresentation ExtendedListPresentation Explanation DataHistory UpdateDataHistoryImmediatelyAfterWrite ExecuteAfterWriteDataHistoryVersionProcessing`

### 14.2. Стандартные реквизиты

- **Executed** — выполнена
- **Description** — описание
- **RoutePoint** — точка маршрута
- **BusinessProcess** — бизнес-процесс
- **Ref**, **DeletionMark**, **Date**, **Number**

Порядок в блоке `<StandardAttributes>` (HelpDesk): `Executed Description RoutePoint BusinessProcess Ref DeletionMark Date Number`.

### 14.3. Реквизит адресации (AddressingAttribute)

Специальный тип дочернего объекта для маршрутизации задач:

```xml
<AddressingAttribute uuid="...">
    <Properties>
        <Name>Исполнитель</Name>
        <Synonym>...</Synonym>
        <Type>...</Type>
        <!-- … общий блок реквизита до ChoiceHistoryOnInput … -->
        <Indexing>Index</Indexing>
        <AddressingDimension>InformationRegister.ИсполнителиЗадач.Dimension.Исполнитель</AddressingDimension>
        <FullTextSearch>Use</FullTextSearch>
        <DataHistory>Use</DataHistory>
    </Properties>
</AddressingAttribute>
```

Порядок свойств (проверено на выгрузках 2.11: 10 реквизитов адресации, одна последовательность): общий блок реквизита `Name … MinValue MaxValue FillFromFillingValue FillValue FillChecking … ChoiceHistoryOnInput`, затем `Indexing AddressingDimension FullTextSearch DataHistory` — `AddressingDimension` стоит **между** `Indexing` и `FullTextSearch`. Реквизиты адресации перечисляются в карте маршрута бизнес-процесса (`Activity/AddressingAttributes`, §13.3).

---

## 15. Планы обмена (ExchangePlans)

XML-элемент: `<ExchangePlan>`.

### 15.1. Специфичные свойства

```xml
<DistributedInfoBase>false</DistributedInfoBase>     <!-- Распределённая ИБ -->
<IncludeConfigurationExtensions>false</IncludeConfigurationExtensions>
<CodeLength>9</CodeLength>
<DescriptionLength>100</DescriptionLength>
```

**Полный порядок свойств** (проверено на выгрузках 2.11: все 41 план обмена, одна последовательность; `StandardAttributes` есть у 28):

`Name Synonym Comment UseStandardCommands CodeLength CodeAllowedLength DescriptionLength DefaultPresentation EditType QuickChoice ChoiceMode InputByString SearchStringModeOnInputByString FullTextSearchOnInputByString ChoiceDataGetModeOnInputByString DefaultObjectForm DefaultListForm DefaultChoiceForm AuxiliaryObjectForm AuxiliaryListForm AuxiliaryChoiceForm [StandardAttributes] Characteristics BasedOn DistributedInfoBase IncludeConfigurationExtensions CreateOnInput ChoiceHistoryOnInput IncludeHelpInContents DataLockFields DataLockControlMode FullTextSearch ObjectPresentation ExtendedObjectPresentation ListPresentation ExtendedListPresentation Explanation DataHistory UpdateDataHistoryImmediatelyAfterWrite ExecuteAfterWriteDataHistoryVersionProcessing`

В отличие от справочника, у плана обмена нет `CodeType`, `CodeSeries`, `CheckUnique`, `Autonumbering`, `Hierarchical` и `PredefinedDataUpdate`. `DistributedInfoBase=true` — у 7 из 41; `IncludeConfigurationExtensions` везде `false`.

### 15.2. Стандартные реквизиты

- **ThisNode** — этот узел
- **SentNo** — номер отправленного
- **ReceivedNo** — номер принятого
- **Ref**, **DeletionMark**, **Description**, **Code**

Порядок в блоке `<StandardAttributes>` выгрузки 2.11: `ThisNode ReceivedNo SentNo Ref DeletionMark Description Code` (28 планов обмена).

### 15.3. InternalInfo — ThisNode

```xml
<InternalInfo>
    <xr:ThisNode>xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx</xr:ThisNode>
    <!-- GeneratedType элементы -->
</InternalInfo>
```

### 15.4. Состав плана обмена (Content.xml)

Файл `Ext/Content.xml` определяет, какие объекты участвуют в обмене:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<ExchangePlanContent xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"
        xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
        xmlns:xs="http://www.w3.org/2001/XMLSchema"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.11">
    <Item>
        <Metadata>Catalog.Контрагенты</Metadata>
        <AutoRecord>Allow</AutoRecord>       <!-- Allow | Deny -->
    </Item>
    <Item>
        <Metadata>Document.РеализацияТоваровУслуг</Metadata>
        <AutoRecord>Allow</AutoRecord>
    </Item>
</ExchangePlanContent>
```

Пространство имён по умолчанию — `http://v8.1c.ru/8.3/xcf/extrnprops`, а не `MDClasses` (проверено на выгрузках 2.11: все 41 `Content.xml`); `version` — версия формата выгрузки.

---

## 16. Перечисления (Enums)

XML-элемент: `<Enum>`. Категория InternalInfo: EnumRef, EnumManager, EnumList.

### 16.1. Специфичные свойства

```xml
<UseStandardCommands>false</UseStandardCommands>
<QuickChoice>true</QuickChoice>              <!-- boolean: true 1133, false 3 -->
<ChoiceMode>BothWays</ChoiceMode>            <!-- BothWays 1107 | QuickChoice 29 -->
```

**Полный порядок свойств** (проверено на выгрузках 2.11, все 1136 перечислений): `Name Synonym Comment UseStandardCommands [StandardAttributes] Characteristics QuickChoice ChoiceMode DefaultListForm DefaultChoiceForm AuxiliaryListForm AuxiliaryChoiceForm ListPresentation ExtendedListPresentation Explanation ChoiceHistoryOnInput`.

**Дочерние объекты:** кроме `EnumValue` у перечисления бывают формы (`EnumValue Form` — 5 перечислений, например And `Enums/ТипыНалогообложенияНДС/Forms/ПродажаНаЭкспорт.xml`), по канону также `Template` и `Command` (§6; в выгрузках 2.11 команд у перечислений нет). `ChildObjects` может быть пустым (5 перечислений без значений).

### 16.2. Стандартные реквизиты

- **Order** — порядок
- **Ref** — ссылка

### 16.3. Значения перечисления (EnumValue)

```xml
<ChildObjects>
    <EnumValue uuid="...">
        <Properties>
            <Name>Продажа</Name>
            <Synonym>
                <v8:item><v8:lang>ru</v8:lang><v8:content>Продажа</v8:content></v8:item>
            </Synonym>
            <Comment/>
        </Properties>
    </EnumValue>
    <EnumValue uuid="...">
        <Properties>
            <Name>Возврат</Name>
            <Synonym>...</Synonym>
            <Comment/>
        </Properties>
    </EnumValue>
</ChildObjects>
```

Порядок `<EnumValue>` в XML определяет порядок отображения.

---

## 17. Константы (Constants)

XML-элемент: `<Constant>`. Категория InternalInfo: ConstantManager, ConstantValueManager, ConstantValueKey.

### 17.1. Свойства

Константа — простейший объект, хранящий одно значение заданного типа:

```xml
<Properties>
    <Name>ВалютаРегламентированногоУчета</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Type>
        <v8:Type>cfg:CatalogRef.Валюты</v8:Type>
    </Type>
    <UseStandardCommands>true</UseStandardCommands>
    <DefaultForm/>
    <ExtendedPresentation/>
    <Explanation/>
    <PasswordMode>false</PasswordMode>
    <Format/>
    <EditFormat/>
    <ToolTip/>
    <MarkNegatives>false</MarkNegatives>
    <Mask/>
    <MultiLine>false</MultiLine>
    <ExtendedEdit>false</ExtendedEdit>
    <MinValue xsi:nil="true"/>
    <MaxValue xsi:nil="true"/>
    <FillChecking>ShowError</FillChecking>
    <ChoiceFoldersAndItems>Items</ChoiceFoldersAndItems>
    <ChoiceParameterLinks/>
    <ChoiceParameters/>
    <QuickChoice>Auto</QuickChoice>
    <ChoiceForm/>
    <LinkByType/>
    <ChoiceHistoryOnInput>Auto</ChoiceHistoryOnInput>
    <DataLockControlMode>Managed</DataLockControlMode>
    <DataHistory>DontUse</DataHistory>
</Properties>
```

**ChildObjects** у константы отсутствует (`InternalInfo` есть). Модуль константы — `Ext/ValueManagerModule.bsl` (модуль менеджера значения); `ManagerModule.bsl` у констант в выгрузках 2.11 не встречается.

---

## 18. Отчёты и обработки

### 18.1. Отчёты (Reports)

XML-элемент: `<Report>`. Категории InternalInfo: Object, Manager; у каждой табличной части — свои TabularSection, TabularSectionRow в её собственном `InternalInfo` (§6.2; проверено на выгрузках 2.11). Модули: `Ext/ObjectModule.bsl`, `Ext/ManagerModule.bsl`.

```xml
<Properties>
    <Name>АнализПродаж</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <UseStandardCommands>true</UseStandardCommands>
    <DefaultForm>CommonForm.ФормаОтчета</DefaultForm>
    <AuxiliaryForm/>
    <MainDataCompositionSchema>Report.АнализПродаж.Template.ОсновнаяСхемаКомпоновкиДанных</MainDataCompositionSchema>
    <DefaultSettingsForm>CommonForm.ФормаНастроекОтчета</DefaultSettingsForm>
    <AuxiliarySettingsForm/>
    <DefaultVariantForm>CommonForm.ФормаВариантаОтчета</DefaultVariantForm>
    <VariantsStorage/>
    <SettingsStorage/>
    <IncludeHelpInContents>false</IncludeHelpInContents>
    <ExtendedPresentation/>
    <Explanation/>
</Properties>
```

**Дочерние объекты:** `<Attribute>`, `<TabularSection>`, `<Form>`, `<Template>`, `<Command>`.

### 18.2. Обработки (DataProcessors)

XML-элемент: `<DataProcessor>`. Категории InternalInfo: Object, Manager; у каждой табличной части — свои TabularSection, TabularSectionRow в её собственном `InternalInfo` (§6.2; проверено на выгрузках 2.11). Модули: `Ext/ObjectModule.bsl`, `Ext/ManagerModule.bsl` (или `.bin` без исходного текста, см. §1.2).

```xml
<Properties>
    <Name>ЗагрузкаДанных</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <UseStandardCommands>false</UseStandardCommands>
    <DefaultForm>DataProcessor.ЗагрузкаДанных.Form.Форма</DefaultForm>
    <AuxiliaryForm/>
    <IncludeHelpInContents>true</IncludeHelpInContents>
    <ExtendedPresentation/>
    <Explanation/>
</Properties>
```

**Дочерние объекты:** `<Attribute>`, `<TabularSection>`, `<Form>`, `<Template>`, `<Command>`.

**Различия Отчёт vs Обработка:**
- Отчёт имеет `MainDataCompositionSchema`, `DefaultSettingsForm`, `DefaultVariantForm`, `VariantsStorage`, `SettingsStorage`
- Обработка не имеет этих свойств

---

## 19. Журналы документов (DocumentJournals)

XML-элемент: `<DocumentJournal>`. Категория InternalInfo: DocumentJournalSelection, DocumentJournalList, DocumentJournalManager.

### 19.1. Специфичные свойства

```xml
<DefaultForm>DocumentJournal.Взаимодействия.Form.ФормаСписка</DefaultForm>
<AuxiliaryForm/>
<UseStandardCommands>true</UseStandardCommands>
<RegisteredDocuments>
    <xr:Item xsi:type="xr:MDObjectRef">Document.Встреча</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">Document.ТелефонныйЗвонок</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">Document.ЭлектронноеПисьмо</xr:Item>
</RegisteredDocuments>
```

### 19.2. Стандартные реквизиты

- **Type** — тип документа
- **Ref** — ссылка
- **Date** — дата
- **Posted** — проведён
- **DeletionMark** — пометка удаления
- **Number** — номер

Это и есть порядок в блоке `<StandardAttributes>` выгрузки 2.11 (28 журналов с блоком).

### 19.3. Графы журнала (Column)

```xml
<ChildObjects>
    <Column uuid="...">
        <Properties>
            <Name>Организация</Name>
            <Synonym>...</Synonym>
            <Comment/>
            <Indexing>Index</Indexing>    <!-- DontIndex | Index | IndexWithAdditionalOrder -->
            <References>
                <xr:Item xsi:type="xr:MDObjectRef">Document.Встреча.Attribute.Организация</xr:Item>
                <xr:Item xsi:type="xr:MDObjectRef">Document.ТелефонныйЗвонок.Attribute.Организация</xr:Item>
            </References>
        </Properties>
    </Column>
</ChildObjects>
```

Каждая графа ссылается на реквизиты нескольких документов через `<References>`.

Кроме граф, у журнала бывают формы и команды: в выгрузках 2.11 группы `Column Form` (64 журнала), `Column Form Command` (7), только `Column` (4). Порядок свойств журнала: `Name Synonym Comment DefaultForm AuxiliaryForm UseStandardCommands RegisteredDocuments IncludeHelpInContents [StandardAttributes] ListPresentation ExtendedListPresentation Explanation` (все 75).

---

## 20. Определяемые типы (DefinedTypes)

XML-элемент: `<DefinedType>`. Категория InternalInfo: DefinedType.

### 20.1. Свойства

Определяемый тип — именованный составной тип, используемый для унификации типов реквизитов:

```xml
<Properties>
    <Name>ДенежныеСредстваВДокументах</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Type>
        <v8:Type>cfg:CatalogRef.БанковскиеСчета</v8:Type>
        <v8:Type>cfg:CatalogRef.КассыККМ</v8:Type>
        <v8:Type>cfg:CatalogRef.Кассы</v8:Type>
    </Type>
</Properties>
```

**ChildObjects** отсутствует.

---

## 21. Общие модули (CommonModules)

XML-элемент: `<CommonModule>`.

### 21.1. Свойства

```xml
<Properties>
    <Name>ОбменДаннымиСервер</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Global>false</Global>
    <ClientManagedApplication>false</ClientManagedApplication>
    <Server>true</Server>
    <ExternalConnection>false</ExternalConnection>
    <ClientOrdinaryApplication>false</ClientOrdinaryApplication>
    <ServerCall>true</ServerCall>
    <Privileged>false</Privileged>
    <ReturnValuesReuse>DuringRequest</ReturnValuesReuse>
</Properties>
```

| Свойство | Тип | Описание |
|---|---|---|
| `Global` | boolean | Глобальный модуль |
| `Server` | boolean | Доступен на сервере |
| `ServerCall` | boolean | Вызов сервера (из клиентского кода) |
| `ClientManagedApplication` | boolean | Клиент управляемого приложения |
| `ClientOrdinaryApplication` | boolean | Обычный клиент |
| `ExternalConnection` | boolean | Внешнее соединение |
| `Privileged` | boolean | Привилегированный режим |
| `ReturnValuesReuse` | enum | `DontUse` \| `DuringRequest` \| `DuringSession` |

**InternalInfo** и **ChildObjects** отсутствуют. Код модуля — в файле `Ext/Module.bsl`.

---

## 22. Регламентные задания (ScheduledJobs)

XML-элемент: `<ScheduledJob>`.

### 22.1. Свойства

```xml
<Properties>
    <Name>АвтоматическоеЗакрытиеМесяца</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <MethodName>CommonModule.ЗакрытиеМесяца.АвтоматическоеЗакрытиеМесяцаРегламентноеЗадание</MethodName>
    <Description>Автоматическое закрытие месяца</Description>
    <Key/>
    <Use>false</Use>
    <Predefined>false</Predefined>
    <RestartCountOnFailure>3</RestartCountOnFailure>
    <RestartIntervalOnFailure>10</RestartIntervalOnFailure>
</Properties>
```

| Свойство | Тип | Описание |
|---|---|---|
| `MethodName` | string | Метод вида `CommonModule.ИмяМодуля.ИмяПроцедуры` |
| `Use` | boolean | Использование (включено/выключено) |
| `Predefined` | boolean | Предопределённое |
| `RestartCountOnFailure` | int | Количество перезапусков при аварийном завершении |
| `RestartIntervalOnFailure` | int | Интервал перезапуска (секунды) |

**InternalInfo** и **ChildObjects** отсутствуют. Порядок свойств фиксирован (проверено на выгрузках 2.11, все 149 заданий): `Name Synonym Comment MethodName Description Key Use Predefined RestartCountOnFailure RestartIntervalOnFailure`.

### 22.2. Расписание (Ext/Schedule.xml)

Расписание задания лежит отдельно — в `ScheduledJobs/<Имя>/Ext/Schedule.xml`. Файл необязателен: в выгрузках 2.11 он есть у 97 заданий из 149; у остальных расписание не задано. Пример (And, `ScheduledJobs/Анд_ЗагрузкаДанныхVPN/Ext/Schedule.xml`):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<JobSchedule xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"
        xmlns:ent="http://v8.1c.ru/8.1/data/enterprise"
        xmlns:xs="http://www.w3.org/2001/XMLSchema"
        xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="2.11">
    <Schedule BeginDate="0001-01-01" EndDate="0001-01-01" BeginTime="23:01:00" EndTime="00:00:00"
              CompletionTime="00:00:00" CompletionInterval="0" RepeatPeriodInDay="0" RepeatPause="0"
              WeekDayInMonth="0" DayInMonth="0" WeeksPeriod="1" DaysRepeatPeriod="1">
        <ent:WeekDays>1 2 3 4 5 6 7</ent:WeekDays>
        <ent:Months>1 2 3 4 5 6 7 8 9 10 11 12</ent:Months>
        <ent:DetailedDailySchedules BeginDate="0001-01-01" EndDate="0001-01-01" BeginTime="13:30:00"
              EndTime="00:00:00" CompletionTime="00:00:00" CompletionInterval="0" RepeatPeriodInDay="0"
              RepeatPause="0" WeekDayInMonth="0" DayInMonth="0" WeeksPeriod="1" DaysRepeatPeriod="0">
            <ent:WeekDays/>
            <ent:Months/>
        </ent:DetailedDailySchedules>
    </Schedule>
</JobSchedule>
```

**Правила** (проверено на выгрузках 2.11: 97 файлов во всех 5 конфигурациях):
- Корень `<JobSchedule>` в пространстве `http://v8.1c.ru/8.3/xcf/extrnprops`, единственный дочерний элемент — `<Schedule>` (без префикса).
- Параметры расписания — **атрибуты** `<Schedule>`, всегда все 12 в одном порядке: `BeginDate EndDate BeginTime EndTime CompletionTime CompletionInterval RepeatPeriodInDay RepeatPause WeekDayInMonth DayInMonth WeeksPeriod DaysRepeatPeriod`. Даты — `ГГГГ-ММ-ДД` (`0001-01-01` = не задана), время — `ЧЧ:ММ:СС`, интервалы — секунды (`RepeatPeriodInDay`: 60, 300, 3600, 10800…).
- Дочерние элементы `<Schedule>` — в пространстве `ent` (`http://v8.1c.ru/8.1/data/enterprise`): `ent:WeekDays` (номера дней недели 1–7 через пробел), `ent:Months` (номера месяцев 1–12 через пробел), затем ноль или больше `ent:DetailedDailySchedules`.
- `ent:DetailedDailySchedules` — детальное дневное расписание (несколько запусков в день по разным правилам): те же 12 атрибутов и вложенные `ent:WeekDays`/`ent:Months` (как правило, пустые). Встречается в 4 файлах из 97 (And 2, HelpDesk 1, BUH 1; по 2–3 элемента в файле).
- `DayInMonth` (0 или 1–31), `WeekDayInMonth` (0 = не задан), `WeeksPeriod`, `DaysRepeatPeriod` (0, 1, 7) — числа.

---

## 23. Подписки на события (EventSubscriptions)

XML-элемент: `<EventSubscription>`.

### 23.1. Свойства

```xml
<Properties>
    <Name>ПолныйРегистрацияУдаления</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Source>
        <v8:Type>cfg:DocumentObject.АвансовыйОтчет</v8:Type>
        <v8:Type>cfg:CatalogObject.Контрагенты</v8:Type>
        <!-- ... список типов-источников ... -->
    </Source>
    <Event>BeforeDelete</Event>
    <Handler>CommonModule.ОбменДаннымиРИБСобытия.ПолныйЗарегистрироватьУдаленияПередУдалением</Handler>
</Properties>
```

| Свойство | Тип | Описание |
|---|---|---|
| `Source` | `v8:Type[]` / `v8:TypeSet[]` | Типы объектов-источников (в формате `cfg:{Тип}.{Имя}`) или наборы типов |
| `Event` | enum | `BeforeWrite` \| `OnWrite` \| `AfterWrite` \| `BeforeDelete` \| `Posting` \| `UndoPosting` \| `FillCheckProcessing` и др. |
| `Handler` | string | Обработчик вида `CommonModule.ИмяМодуля.ИмяПроцедуры` |

Типы источников: `cfg:CatalogObject.Xxx`, `cfg:DocumentObject.Xxx`, `cfg:InformationRegisterRecordSet.Xxx`, `cfg:AccumulationRegisterRecordSet.Xxx` и др.

**Варианты `Source`** (проверено на выгрузках 2.11). Кроме `<v8:Type>` объектов и наборов записей встречаются:
- **типы менеджеров** — для событий менеджера (`FormGetProcessing`, `PresentationGetProcessing`, `PresentationFieldsGetProcessing`) и для констант: `cfg:DocumentManager.X`, `cfg:CatalogManager.X`, `cfg:ConstantValueManager.X`;
- **`<v8:TypeSet>`** — набор типов: все объекты вида без имени (`cfg:CatalogObject`, `cfg:DocumentObject`, `cfg:ExchangePlanObject`, `cfg:ConstantValueManager`, `cfg:InformationRegisterRecordSet`, …) или определяемый тип `cfg:DefinedType.X`.

`v8:Type` и `v8:TypeSet` могут идти в одном `Source` вперемешку.

```xml
<Source>
    <v8:Type>cfg:DocumentManager.ЗаказПоставщику</v8:Type>
    <v8:Type>cfg:DocumentManager.ЧекККМ</v8:Type>
</Source>
<Event>PresentationGetProcessing</Event>

<Source>
    <v8:TypeSet>cfg:ConstantValueManager</v8:TypeSet>
</Source>
<Event>BeforeWrite</Event>

<Source>
    <v8:TypeSet>cfg:DefinedType.МестоХраненияФункциональныхОпций</v8:TypeSet>
</Source>
```

**InternalInfo** и **ChildObjects** отсутствуют.

---

## 24. HTTP-сервисы (HTTPServices)

XML-элемент: `<HTTPService>`. Трёхуровневая вложенность: сервис → шаблон URL → метод. Секции `InternalInfo` нет (ни у сервиса, ни у дочерних объектов), `ChildObjects` есть.

### 24.1. Свойства

```xml
<Properties>
    <Name>ExternalAPI</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <RootURL>api</RootURL>
    <ReuseSessions>DontUse</ReuseSessions>
    <SessionMaxAge>20</SessionMaxAge>
</Properties>
```

### 24.2. Дочерние объекты: URLTemplate → Method

```xml
<ChildObjects>
    <URLTemplate uuid="...">
        <Properties>
            <Name>ПоказателиМонитора</Name>
            <Synonym>...</Synonym>
            <Comment/>
            <Template>/v1/kpi/</Template>
        </Properties>
        <ChildObjects>
            <Method uuid="...">
                <Properties>
                    <Name>Получить</Name>
                    <Synonym>...</Synonym>
                    <Comment/>
                    <HTTPMethod>GET</HTTPMethod>
                    <Handler>ПоказателиМонитораПолучить</Handler>
                </Properties>
            </Method>
        </ChildObjects>
    </URLTemplate>
</ChildObjects>
```

Порядок свойств (проверено на выгрузках 2.11: 5 сервисов, 32 шаблона, 41 метод): сервис — `Name Synonym Comment RootURL ReuseSessions SessionMaxAge`; шаблон — `Name Synonym Comment Template`; метод — `Name Synonym Comment HTTPMethod Handler`. `Comment` у шаблона и метода присутствует всегда (в выгрузках — пустой).

`HTTPMethod`: в выгрузках 2.11 встречены `GET` 23, `POST` 13, `PUT` 4, `DELETE` 1. Полный список значений (по `meta-dsl`): `GET`, `HEAD`, `PUT`, `POST`, `DELETE`, `PATCH`, `MERGE`, `OPTIONS`, `TRACE`, `CONNECT`, `PROPFIND`, `PROPPATCH`, `MOVE`, `COPY`, `LOCK`, `UNLOCK`, `MKCOL` и `Any` (любой метод). `ReuseSessions`: `DontUse` | `Use` | `AutoUse`.

Код обработчиков — в файле `Ext/Module.bsl`.

---

## 25. Веб-сервисы (WebServices)

XML-элемент: `<WebService>`. Трёхуровневая вложенность: сервис → операция → параметр. Секции `InternalInfo` нет, `ChildObjects` есть.

### 25.1. Свойства

```xml
<Properties>
    <Name>EnterpriseDataUpload_1_0_1_1</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Namespace>http://www.1c.ru/SSL/EnterpriseDataUpload_1_0_1_1</Namespace>
    <XDTOPackages>
        <xr:Item>
            <xr:Presentation/>
            <xr:CheckState>0</xr:CheckState>
            <xr:Value xsi:type="xr:MDObjectRef">XDTOPackage.EnterpriseDataExchange_1_0_1_1</xr:Value>
        </xr:Item>
        <xr:Item>
            <xr:Presentation/>
            <xr:CheckState>0</xr:CheckState>
            <xr:Value xsi:type="xs:string">http://v8.1c.ru/8.1/data/core</xr:Value>
        </xr:Item>
    </XDTOPackages>
    <DescriptorFileName>EnterpriseDataUpload_1_0_1_1.1cws</DescriptorFileName>
    <ReuseSessions>DontUse</ReuseSessions>
    <SessionMaxAge>20</SessionMaxAge>
</Properties>
```

Порядок свойств фиксирован (проверено на выгрузках 2.11: 32 веб-сервиса): `Name Synonym Comment Namespace XDTOPackages DescriptorFileName ReuseSessions SessionMaxAge`.

| Свойство | Описание |
|---|---|
| `XDTOPackages` | Список `<xr:Item>`, у каждого — `xr:Presentation` (пусто), `xr:CheckState` (`0`) и `xr:Value`. Значение `xsi:type="xr:MDObjectRef"` — пакет конфигурации `XDTOPackage.<Имя>` (17); `xsi:type="xs:string"` — URI внешнего пространства имён, например `http://v8.1c.ru/8.1/data/core` (12). Пустой список — `<XDTOPackages/>` (8) |
| `DescriptorFileName` | Имя файла описания сервиса `<Имя>.1cws`. Обычно совпадает с именем сервиса, но не всегда (11 из 32 отличаются: регистром — `Exchange_2_0_1_6` → `exchange_2_0_1_6.1cws`, или совсем — `SiteExchange` → `ExchangeWithSites.1cws`, `MobileService` → `mobile.1cws`) — это имя публикации, его нельзя выводить из `Name` |
| `ReuseSessions` | `DontUse` \| `Use` \| `AutoUse` (в выгрузках — везде `DontUse`) |
| `SessionMaxAge` | Время жизни сеанса, секунды (везде `20`) |

### 25.2. Дочерние объекты: Operation → Parameter

```xml
<ChildObjects>
    <Operation uuid="...">
        <Properties>
            <Name>TestConnection</Name>
            <Synonym>...</Synonym>
            <Comment>Проверка подключения</Comment>
            <XDTOReturningValueType>xs:boolean</XDTOReturningValueType>
            <Nillable>false</Nillable>
            <Transactioned>false</Transactioned>
            <ProcedureName>ПроверкаПодключения</ProcedureName>
            <DataLockControlMode>Managed</DataLockControlMode>
        </Properties>
        <ChildObjects>
            <Parameter uuid="...">
                <Properties>
                    <Name>ErrorMessage</Name>
                    <Synonym>...</Synonym>
                    <XDTOValueType>xs:string</XDTOValueType>
                    <Nillable>true</Nillable>
                    <TransferDirection>Out</TransferDirection>
                </Properties>
            </Parameter>
        </ChildObjects>
    </Operation>
</ChildObjects>
```

| Свойство параметра | Тип | Описание |
|---|---|---|
| `XDTOValueType` | string | Тип XDTO (`xs:string`, `xs:boolean`, `xs:int`, `xs:base64Binary` и др.) |
| `TransferDirection` | enum | `In` \| `Out` \| `InOut` |
| `Nillable` | boolean | Допускает пустое значение |

Порядок свойств (проверено на выгрузках 2.11: 233 операции, 536 параметров): операция — `Name Synonym Comment XDTOReturningValueType Nillable Transactioned ProcedureName DataLockControlMode`; параметр — `Name Synonym Comment XDTOValueType Nillable TransferDirection`. `DataLockControlMode` операции — `Managed` во всех 233; `Comment` присутствует всегда и бывает заполнен (46 операций). `TransferDirection`: `In` 425, `Out` 73, `InOut` 38.

**Типы XDTO** (`XDTOReturningValueType`, `XDTOValueType`) записываются как QName `префикс:ИмяТипа`:
- типы XML Schema и платформы — через префиксы, объявленные в корне файла: `xs:string`, `xs:boolean`, `xs:base64Binary`, `v8:UUID`, `v8:Structure`, `v8:ValueStorage`, `v8:ValueTable`…;
- тип из пакета XDTO (своего пространства имён) — через **локальный префикс, объявленный прямо на элементе**: имя префикса генерирует платформа (в выгрузках — `d6p1` у операции 17 раз, `d8p1` у параметра 22 раза: число в имени зависит от глубины вложенности), URI — пространство имён пакета:

```xml
<XDTOReturningValueType xmlns:d6p1="http://www.1c.ru/1cFresh/Application/Permissions/Management/1.0.0.1">d6p1:PermissionsRequestsList</XDTOReturningValueType>
<XDTOValueType xmlns:d8p1="http://www.1c.ru/SaaS/ServiceCommon">d8p1:ErrorDescription</XDTOValueType>
```

Парсер должен разрешать префикс по объявлениям `xmlns` в области видимости элемента (а не по таблице корня) и хранить тип как пару «URI + локальное имя».

Код операций — в файле `Ext/Module.bsl`.

---

## 26. Внешние источники данных (ExternalDataSources)

XML-элемент: `<ExternalDataSource>`. Двухуровневая вложенность: источник → таблица → поле,
но **уровней каталогов только два**:

```
ExternalDataSources/PG.xml                          источник
ExternalDataSources/PG/Tables/products.xml          таблица (поля — внутри этого файла)
ExternalDataSources/PG/Tables/products/Ext/ManagerModule.bsl
ExternalDataSources/PG/Tables/products/Forms/ФормаСписка.xml (+ Forms/<Форма>/Ext/Form.xml)
```

Модули таблицы — `ObjectModule.bsl`, `RecordSetModule.bsl`, `ManagerModule.bsl`; в выгрузку попадают
только непустые. Формы — как у справочника.

**Параметров соединения в метаданных нет.** Строка соединения, пользователь, пароль и тип СУБД
задаются в режиме «Предприятие» (стандартная функция «Управление внешними источниками данных») и
хранятся в информационной базе. В конфигурации у источника всего четыре свойства.

> Проверено на выгрузках 2.11 (`And/ExternalDataSources/Kerio` — 3 таблицы, `УПП/ExternalDataSources/SUN` — 6 таблиц, 13 файлов): раскладка файлов, `InternalInfo` (`Manager`/`TablesManager`/`CubesManager` у источника, 8 типов у таблицы), свойства источника (`Name Synonym Comment DataLockControlMode`), 38 свойств таблицы в том же порядке, поля `Field` с полным набором свойств реквизита + `NameInDataSource`/`ReadOnly`/`AllowNull`, `xr:Field` с полным путём, форма таблицы (`SUN/Tables/dbo_SGS_ACNT/Forms/ФормаВыбора`) совпадают с описанием ниже. Все таблицы — `TableType=Table`; модулей таблиц в выгрузках нет. **Не сверено с выгрузками** (их там нет): `Function`, `TableType=Expression`, кубы (`Cube`, `DimensionTable`) — описаны по данным upstream.

### 26.1. Свойства источника

```xml
<Properties>
    <Name>PG</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <DataLockControlMode>AutomaticAndManaged</DataLockControlMode>
</Properties>
```

`DataLockControlMode`: `Automatic` | `Managed` | `AutomaticAndManaged`. При конкретном значении
одноимённое свойство таблицы игнорируется; `AutomaticAndManaged` отдаёт решение таблицам.

### 26.2. ChildObjects источника: Table (именем) + Function (целиком)

Смешанный список: таблицы перечислены **именами** (их содержимое — в отдельных файлах), функции
лежат **полными узлами** прямо здесь.

```xml
<ChildObjects>
    <Table>products</Table>
    <Table>prices</Table>
    <Function uuid="...">
        <Properties>
            <Name>total</Name>
            <Synonym/>
            <Comment/>
            <ReturnValue>true</ReturnValue>
            <Type>
                <v8:Type>xs:decimal</v8:Type>
                <v8:NumberQualifiers>...</v8:NumberQualifiers>
            </Type>
            <ExpressionInDataSource>public.f_total(&amp;1, &amp;2)</ExpressionInDataSource>
        </Properties>
    </Function>
</ChildObjects>
```

Свойств у функции шесть. **Параметров как объектов метаданных не существует**: формальные параметры
записываются прямо в выражении как `&1`, `&2`; необязательные — в фигурных скобках (`f(&1{, &2})`),
переменное число — `&n[]` (последним в списке). `ReturnValue=false` описывает процедуру, тогда
`<Type/>` пуст.

Куб (`<Cube>`) — четвёртый вид дочернего объекта источника, здесь не описан.

### 26.3. Свойства таблицы

38 свойств в фиксированном порядке:

`Name`, `Synonym`, `Comment`, `TableType`, `NameInDataSource`, `ExpressionInDataSource`,
`TableDataType`, `KeyFields`, `PresentationField`, `ParentField`, `UnfilledParentValue`,
`Characteristics`, `UseStandardCommands`, `QuickChoice`, `InputByString`, `CreateOnInput`,
`SearchStringModeOnInputByString`, `ChoiceDataGetModeOnInputByString`, `ChoiceHistoryOnInput`,
`DefaultObjectForm`, `DefaultRecordForm`, `DefaultListForm`, `DefaultChoiceForm`,
`ObjectPresentation`, `ExtendedObjectPresentation`, `RecordPresentation`,
`ExtendedRecordPresentation`, `ListPresentation`, `ExtendedListPresentation`, `Explanation`,
`IncludeHelpInContents`, `ReadOnly`, `TransactionsIsolationLevel`, `DataVersionField`, `EditType`,
`BasedOn`, `DataLockFields`, `DataLockControlMode`.

Специфичные для внешнего источника:

| Свойство | Тип | Описание |
|---|---|---|
| `TableType` | enum | `Table` — реальная таблица или представление; `Expression` — табличная функция/выражение |
| `NameInDataSource` | string | Имя физической таблицы. Три части: `<база>.<схема>.<таблица>`. У `TableType=Expression` — **пусто** |
| `ExpressionInDataSource` | string | Выражение для `TableType=Expression`, напр. `public.f_by_parent(&1)`. Здесь имя базы **не указывается** |
| `TableDataType` | enum | `ObjectData` — запись идентифицируется одним полем; `NonobjectData` — составным ключом |
| `KeyFields` | список | Ключевые поля, `<xr:Field>` с полным путём |
| `PresentationField` | скаляр | Поле представления (только `ObjectData`) |
| `ParentField` | скаляр | Поле родителя для иерархии; тип поля должен быть ссылкой на эту же таблицу |
| `UnfilledParentValue` | значение | Значение «нет родителя», типизировано (`xsi:type`) |
| `ReadOnly` | boolean | Запрет записи. Платформа сама ставит `true` представлениям и таблицам вида `Expression` |
| `TransactionsIsolationLevel` | enum | `Auto` \| `ReadUncommitted` \| `ReadCommitted` \| `RepeatableRead` \| `Serializable` |
| `DataVersionField` | скаляр | Поле, растущее при каждой записи, — по нему ловится конкурентное изменение |
| `DataLockFields` | список | Поля управляемой блокировки |

`BasedOn`, `Characteristics`, `EditType`, представления и формы — как у справочника.

**Признака незаполненного родителя отдельным узлом нет.** «NULL» против «Заданное значение»
различаются формой самого `UnfilledParentValue`:

```xml
<UnfilledParentValue xsi:nil="true"/>              <!-- NULL -->
<UnfilledParentValue xsi:type="xs:decimal">0</UnfilledParentValue>   <!-- Заданное значение -->
```

Тип значения — тип **ключевого** поля таблицы, а не ссылочный тип поля родителя.

### 26.4. Скаляры против списков

Путь внутри одинаковый, оборачивание разное:

```xml
<PresentationField>ExternalDataSource.PG.Table.products.Field.name</PresentationField>

<KeyFields>
    <xr:Field>ExternalDataSource.PG.Table.products.Field.id</xr:Field>
</KeyFields>
```

Скаляры: `PresentationField`, `ParentField`, `DataVersionField`.
Списки `<xr:Field>`: `KeyFields`, `InputByString`, `DataLockFields`.

### 26.5. Поле таблицы

26 свойств: канонический блок реквизита (см. §6.1) без `ChoiceFoldersAndItems`, `LinkByType`,
`Indexing`, `Use`, `FullTextSearch`, `DataHistory`, плюс три своих в конце:

| Свойство | Тип | Описание |
|---|---|---|
| `NameInDataSource` | string | Имя колонки. В одинарных кавычках попадает в SQL как есть, без них — экранируется двойными при спецсимволах |
| `ReadOnly` | boolean | Поле не записывается (вычисляемые, автоинкрементные) |
| `AllowNull` | boolean | Допускает `NULL`; в форме показывается как «Не заполнено» |

Типы поля: `Число`, `Строка`, `Дата`, `Булево`, `УникальныйИдентификатор`, `ДвоичныеДанные` и
ссылка на таблицу внешнего источника:

```xml
<Type><v8:Type>cfg:ExternalDataSourceTableRef.PG.products</v8:Type></Type>
```

Префикс корневой `cfg:` (объявлен в шапке `MetaDataObject`), квалификаторов у ссылки нет.

**Составной тип платформой запрещён.** Документация «Руководства разработчика» (17.5.2.3.4)
разрешает составной тип из Числа/Строки/Даты/Булева, но 8.3.24 отвергает загрузку:
«Поле не может иметь составной тип».

### 26.6. Расхождения Конфигуратора и загрузки XML

Интерактивный редактор строже загрузчика. Измерено на 8.3.24.1691:

| Ситуация | Конфигуратор | Загрузка XML |
|---|---|---|
| Таблица без `KeyFields` | ошибка «Не указано ни одного поля ключа» | принимает молча, обновление БД проходит |
| Составной тип поля | галочки «Составной тип» нет | явная ошибка при загрузке |

Первое означает, что валидатор не должен считать пустой ключ ошибкой: рабочие конфигурации с
таблицами без ключа существуют.

### 26.7. Что платформа заполняет сама

Конструктор загрузки структуры из СУБД:

- `TableDataType` — `ObjectData` при первичном ключе из одного поля, иначе `NonobjectData`;
- `KeyFields` — из первичного ключа СУБД (у представления его нет → пусто);
- `ReadOnly` таблицы — `true` для представлений и таблиц вида `Expression`;
- `AllowNull` поля — из `NOT NULL` колонки;
- ссылочный тип поля — из внешнего ключа СУБД;
- имя объекта — `<база>_<схема>_<объект>` (точки заменяются подчёркиваниями).

Кроме того, при задании `PresentationField` платформа добавляет это поле в `InputByString`.

---

## 27. Различия версий платформы

### 27.1. Лестница версий

Атрибут `version` корневого элемента `<MetaDataObject>` задаёт платформа, которой выгружают, — по одной версии формата на релиз платформы: 8.3.24 → `2.17`, 8.3.25 → `2.18`, 8.3.26 → `2.19`, 8.3.27 → `2.20`, 8.5 → `2.21`. От режима совместимости конфигурации он не зависит. Полная лестница, включая версии ниже проверенного диапазона, — [1c-configuration-spec.md §7.1](1c-configuration-spec.md#71-лестница-версий).

**Версия 2.11** (по лестнице — платформа 8.3.18; проверено на выгрузках 2.11). Структура каталогов, пространства имён и состав секций те же, что в 2.17+; нет только элементов, появившихся позже (`TypeReductionMode`, `LineNumberLength` в выгрузках 2.11 не встречаются). Парсер не должен проверять значение `version` и должен одинаково принимать `2.11`–`2.21`, считая любой поздний элемент необязательным.

**Изменения в версии 2.18 (платформа 8.3.25):**

1. **TypeReductionMode** — новый элемент в каждом стандартном реквизите:

```xml
<xr:StandardAttribute name="Description">
    <xr:TypeReductionMode>TransformValues</xr:TypeReductionMode>
    <!-- остальные свойства без изменений -->
</xr:StandardAttribute>
```

Свойство «Режим сокращения типа», три значения:

| XML | В конфигураторе |
|-----|-----------------|
| `TransformValues` | Преобразовывать значения (по умолчанию) |
| `DeleteData` | Удалять данные |
| `Deny` | Запрещать |

У измерений его пишут только регистры сведений. `DeleteData` в выгрузках редок (7 измерений на всю УТ 11.5.27, ни одного в БП) и принимается платформами 8.3.25–8.3.27 — тот же порог, что у самого свойства.

Свойство именно новое: платформа 8.3.24 при загрузке молча его отбраковывает («Свойство не входит в состав объекта метаданных»), сообщая при этом об успехе.

**Изменения в версии 2.19 (платформа 8.3.26):** новых элементов нет; по данным upstream изменилась только выгрузка ролей — право, совпадающее с `setForNewObjects`, больше не пишется. На выгрузках 2.11 это правило уже действует, поэтому парсер достраивает умолчания для любой версии (см. [1c-role-spec.md](1c-role-spec.md#версии-формата)).

**Изменения в версии 2.20 (платформа 8.3.27):**

2. **LineNumberLength** — длина поля номера строки в табличных частях:

```xml
<TabularSection>
    <Properties>
        <LineNumberLength>5</LineNumberLength>
        <!-- ... -->
    </Properties>
</TabularSection>
```

### 27.2. Стабильные элементы

Между версиями 8.3.24 → 8.3.25 → 8.3.26 → 8.3.27:
- Структура каталогов **без изменений**
- Пространства имён **без изменений**
- UUID объектов **сохраняются**
- Именование файлов и каталогов **без изменений**

---

## 28. Сводная таблица: свойства по типам объектов

| Свойство | Cat | Doc | Enum | Const | InfoReg | AccReg | AcctReg | CalcReg | CoA | CoCT | CoCaT | BP | Task | EP | DJ | Rep | DP |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Name, Synonym, Comment | + | + | + | + | + | + | + | + | + | + | + | + | + | + | + | + | + |
| Code, Description | + | - | - | - | - | - | - | - | + | + | + | - | +* | + | - | - | - |
| Hierarchical | + | - | - | - | - | - | - | - | -** | + | - | - | - | - | - | - | - |
| Owners | + | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| NumberType/Length | - | + | - | - | - | - | - | - | - | - | - | + | + | - | - | - | - |
| Posting | - | + | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| RegisterRecords | - | + | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| RegisterType | - | - | - | - | - | + | - | - | - | - | - | - | - | - | - | - | - |
| Periodicity | - | - | - | - | + | - | - | + | - | - | - | - | - | - | - | - | - |
| WriteMode | - | - | - | - | + | - | - | - | - | - | - | - | - | - | - | - | - |
| ChartOfAccounts | - | - | - | - | - | - | + | - | - | - | - | - | - | - | - | - | - |
| ChartOfCalculationTypes | - | - | - | - | - | - | - | + | - | - | - | - | - | - | - | - | - |
| ExtDimensionTypes | - | - | - | - | - | - | - | - | + | - | - | - | - | - | - | - | - |
| CharacteristicExtValues | - | - | - | - | - | - | - | - | - | + | - | - | - | - | - | - | - |
| DistributedInfoBase | - | - | - | - | - | - | - | - | - | - | - | - | - | + | - | - | - |
| RegisteredDocuments | - | - | - | - | - | - | - | - | - | - | - | - | - | - | + | - | - |
| MainDCS | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | + | - |
| Addressing | - | - | - | - | - | - | - | - | - | - | - | - | + | - | - | - | - |
| Dimension/Resource | - | - | - | - | + | + | + | + | - | - | - | - | - | - | - | - | - |
| AccountingFlag | - | - | - | - | - | - | - | - | + | - | - | - | - | - | - | - | - |
| EnumValue | - | - | + | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| Column | - | - | - | - | - | - | - | - | - | - | - | - | - | - | + | - | - |
| AddressingAttribute | - | - | - | - | - | - | - | - | - | - | - | - | + | - | - | - | - |

`+*` — Description (без Code) у задач. `-**` — у плана счетов свойства `Hierarchical` нет: иерархия встроена (§10.1, проверено на выгрузках 2.11).

Сокращения: Cat=Справочник, Doc=Документ, Const=Константа, InfoReg=РегСведений, AccReg=РегНакопления, AcctReg=РегБухгалтерии, CalcReg=РегРасчёта, CoA=ПланСчетов, CoCT=ПВХ, CoCaT=ПВР, BP=БизнесПроцесс, EP=ПланОбмена, DJ=ЖурналДокументов, Rep=Отчёт, DP=Обработка.

Внешний источник данных в матрицу не вошёл: набор его свойств не пересекается с колонками (ни кода с наименованием, ни реквизитов, ни табличных частей — вместо них таблицы и поля). См. § 26.

---

## 29. Формат ссылок на объекты метаданных

В свойствах типа `DefaultObjectForm`, `InputByString`, `RegisterRecords`, `DataLockFields` и др. используется формат ссылок:

```
{ВидОбъекта}.{ИмяОбъекта}                                     # На объект
{ВидОбъекта}.{ИмяОбъекта}.Attribute.{ИмяРеквизита}             # На реквизит
{ВидОбъекта}.{ИмяОбъекта}.TabularSection.{ИмяТЧ}               # На табличную часть
{ВидОбъекта}.{ИмяОбъекта}.TabularSection.{ИмяТЧ}.Attribute.{Реквизит}  # На колонку ТЧ
{ВидОбъекта}.{ИмяОбъекта}.StandardAttribute.{Имя}              # На стандартный реквизит
{ВидОбъекта}.{ИмяОбъекта}.Form.{ИмяФормы}                      # На форму
{ВидОбъекта}.{ИмяОбъекта}.Template.{ИмяМакета}                 # На макет
{ВидОбъекта}.{ИмяОбъекта}.Dimension.{ИмяИзмерения}             # На измерение регистра
{ВидОбъекта}.{ИмяОбъекта}.Resource.{ИмяРесурса}                # На ресурс регистра
{ВидОбъекта}.{ИмяОбъекта}.AddressingAttribute.{Имя}            # На реквизит адресации
{ВидОбъекта}.{ИмяОбъекта}.EnumValue.{ИмяЗначения}              # На значение перечисления
ExternalDataSource.{Источник}.Table.{Таблица}                  # На таблицу внешнего источника
ExternalDataSource.{Источник}.Table.{Таблица}.Field.{Поле}      # На поле таблицы
ExternalDataSource.{Источник}.Table.{Таблица}.Form.{Форма}      # На форму таблицы
```

Виды объектов в ссылках: `Catalog`, `Document`, `Enum`, `InformationRegister`, `AccumulationRegister`, `AccountingRegister`, `CalculationRegister`, `ChartOfAccounts`, `ChartOfCharacteristicTypes`, `ChartOfCalculationTypes`, `BusinessProcess`, `Task`, `ExchangePlan`, `DocumentJournal`, `Report`, `DataProcessor`, `CommonForm`, `CommonPicture`, `SessionParameter`, `Constant`, `ExternalDataSource`, а также (проверено на выгрузках 2.11) `CommonModule`, `CommonCommand`, `CommonTemplate`, `CommonAttribute`, `CommandGroup`, `FilterCriterion`, `FunctionalOption`, `FunctionalOptionsParameter`, `DefinedType`, `Subsystem`, `Role`, `Sequence`, `SettingsStorage`, `StyleItem`, `Style`, `Language`, `Interface`, `DocumentNumerator`, `ScheduledJob`, `EventSubscription`, `WebService`, `HTTPService`, `XDTOPackage`, `Configuration` (последний — только в правах ролей: `Configuration.<ИмяКонфигурации>`).

### 29.1. Сегменты подчинённых объектов

Кроме перечисленных выше, в выгрузках 2.11 встречаются сегменты (источник — дескрипторы объектов, `Rights.xml` ролей, `CommandInterface.xml`, `Predefined.xml`, `Content.xml`, `Aggregates.xml`, `Flowchart.xml`):

```
{Вид}.{Объект}.Command.{Имя}                                  # Команда объекта
{Вид}.{Объект}.StandardCommand.{Имя}                          # Стандартная команда: OpenList, Open, Create… (только командный интерфейс)
{Вид}.{Объект}.TabularSection.{ТЧ}.StandardAttribute.{Имя}    # Стандартный реквизит ТЧ (в выгрузках — Ref, в Characteristics)
ChartOfAccounts.{План}.StandardTabularSection.ExtDimensionTypes.StandardAttribute.{Имя}  # TurnoversOnly, Predefined, ExtDimensionType, LineNumber
ChartOfCalculationTypes.{План}.StandardTabularSection.{ТЧ}.StandardAttribute.{Имя}       # ТЧ LeadingCalculationTypes | DisplacingCalculationTypes | BaseCalculationTypes; реквизиты CalculationType, Predefined, LineNumber
ChartOfAccounts.{План}.AccountingFlag.{Имя}                   # Признак учёта
ChartOfAccounts.{План}.ExtDimensionAccountingFlag.{Имя}       # Признак учёта субконто
CalculationRegister.{Регистр}.Recalculation.{Имя}             # Перерасчёт (§9.8)
WebService.{Сервис}.Operation.{Имя}                           # Операция веб-сервиса
HTTPService.{Сервис}.URLTemplate.{Шаблон}.Method.{Имя}        # Метод HTTP-сервиса (пятичастная ссылка)
Subsystem.{A}.Subsystem.{B}.Subsystem.{C}…                    # Вложенная подсистема, глубина произвольная (в выгрузках до 4 уровней)
CommonModule.{Модуль}.{Процедура}                             # Обработчик (Handler, MethodName)
{Вид}.{Объект}.EmptyRef                                       # Пустая ссылка (FillValue, DesignTimeRef)
{Вид}.{Объект}.{ИмяПредопределённого}                         # Предопределённый элемент (DesignTimeRef)
Enum.{Перечисление}.EnumValue.{Значение}                      # Значение перечисления (DesignTimeRef)
```

- **Предопределённый элемент** в `xr:DesignTimeRef` записывается **без сегмента-вида**: `Catalog.НаборыДополнительныхРеквизитовИСведений.Справочник_ДоговорыКонтрагентов`, `ChartOfAccounts.Управленческий.Банк` (третий сегмент — имя из `Predefined.xml`). Его нельзя спутать с подчинённым объектом только по числу частей — нужно проверять, что третий сегмент не служебное слово (`Attribute`, `Form`, `EmptyRef`…). Так же адресуются виды субконто в `Predefined.xml` (`ExtDimensionType name="ChartOfCharacteristicTypes.<ПВХ>.<Имя>"`, §7.2).
- **`EmptyRef`** встречается у всех ссылочных видов: `Catalog`, `Document`, `Enum`, `ChartOfAccounts`, `ChartOfCharacteristicTypes`, `ExchangePlan`, `BusinessProcess`, `Task`.
- **`StandardCommand`** — только в командном интерфейсе (`Ext/CommandInterface.xml`, `MainSectionCommandInterface.xml`, атрибут `name`), в том числе у `CommonForm`, `Constant`, `Enum`.
- `StandardTabularSection…`, `Recalculation`, `Operation`, `URLTemplate…Method`, `Configuration` встречаются прежде всего в правах ролей (`Rights.xml`, [1c-role-spec.md](1c-role-spec.md)); `AccountingFlag`/`ExtDimensionAccountingFlag` — в `Predefined.xml` плана счетов (`Flag ref=…`, §7.2) и в свойствах полей регистра бухгалтерии (§9.7).

### 29.2. Сырая форма `<TypeId>.<ValueId>`

Если тип значения не удаётся выразить именем (объект удалён или тип отсутствует в конфигурации), `xr:DesignTimeRef` записывается двумя GUID через точку:

```xml
<xr:FillValue xsi:type="xr:DesignTimeRef">357cf802-45da-4084-adb7-a07496253859.00000000-0000-0000-0000-000000000000</xr:FillValue>
<v8:Value xsi:type="xr:DesignTimeRef">195e505d-d40e-4c76-b1f1-be25d65c4144.4392f3b3-dde5-4608-9573-91063e0958e3</v8:Value>
```

Первый GUID — идентификатор типа, второй — значения (нулевой GUID = пустая ссылка). В выгрузках 2.11 такие значения встречаются в `FillValue` реквизитов и стандартных реквизитов, в `ChoiceParameters` (`app:value`, `v8:Value`), в `TypesFilterValue` характеристик — во всех 5 конфигурациях (например, 38 файлов в `BUH/Catalogs`); первый GUID не совпадает ни с одним `xr:TypeId` выгрузки. Парсер должен принимать такую форму и не пытаться разобрать её как `Вид.Имя`.

В формах встречается ещё одна сырая форма — `N:<uuid>` (например, `<MainTable>1:81d900be-…</MainTable>`), см. [1c-form-spec.md](1c-form-spec.md).

### 29.3. Виртуальные таблицы

В свойстве `MainTable` динамического списка формы ссылка может указывать на виртуальную таблицу — четвёртым сегментом (проверено на выгрузках 2.11, `Form.xml`):

| Ссылка | Таблица |
|---|---|
| `InformationRegister.{Регистр}.SliceLast` | Срез последних (7) |
| `AccumulationRegister.{Регистр}.Balance` | Остатки (7) |
| `AccountingRegister.{Регистр}.RecordsWithExtDimensions` | Движения с субконто (1) |
| `Task.{Задача}.TasksByExecutive` | Задачи по исполнителю (2) |

В дескрипторах объектов (`*.xml` вида) виртуальные таблицы не встречаются.

Ссылки на внешний источник — единственные **шестичастные**: между видом и подчинённой сущностью стоит имя источника. Разбор с конца (как в ролях) на них не работает — считать надо с начала.

---

## 30. GeneratedType категории

Каждый объект метаданных содержит блок `<InternalInfo>` с элементами `<GeneratedType>`, описывающими платформенные типы. Ниже — эталонная таблица категорий по типам объектов (источник: выгрузки ACC 8.3.24, ERP 8.3.24).

| Тип объекта | Категории |
|---|---|
| Catalog | Object, Ref, Selection, List, Manager |
| Document | Object, Ref, Selection, List, Manager |
| Enum | Ref, Manager, List |
| Constant | Manager, ValueManager, ValueKey |
| InformationRegister | Record, Manager, Selection, List, RecordSet, RecordKey, RecordManager |
| AccumulationRegister | Record, Manager, Selection, List, RecordSet, RecordKey |
| AccountingRegister | Record, ExtDimensions, RecordSet, RecordKey, Selection, List, Manager |
| CalculationRegister | Record, Manager, Selection, List, RecordSet, RecordKey, Recalcs (`RecalculationsManager.<Регистр>`; в выгрузках 2.11 — у всех 10 регистров расчёта, даже без перерасчётов) |
| ChartOfAccounts | Object, Ref, Selection, List, Manager |
| ChartOfCharacteristicTypes | Object, Ref, Selection, List, Characteristic, Manager |
| ChartOfCalculationTypes | Object, Ref, Selection, List, Manager, DisplacingCalculationTypes, DisplacingCalculationTypesRow, BaseCalculationTypes, BaseCalculationTypesRow, LeadingCalculationTypes, LeadingCalculationTypesRow |
| BusinessProcess | Object, Ref, Selection, List, Manager, RoutePointRef |
| CalculationRegister → Recalculation | Record, Manager, RecordSet (в `Recalculations/<Имя>.xml`, §9.8) |
| Task | Object, Ref, Selection, List, Manager |
| ExchangePlan | Object, Ref, Selection, List, Manager (+ ThisNode как отдельный UUID-элемент) |
| DocumentJournal | Selection, List, Manager |
| Report | Object, Manager |
| DataProcessor | Object, Manager |
| DefinedType | DefinedType |
| ExternalDataSource | Manager, TablesManager, CubesManager |
| ExternalDataSource → Table | Manager, Object, Ref, List, Record, RecordSet, RecordKey, RecordManager |

Формат `name` в XML: `{Prefix}.{ObjectName}`, где Prefix = `{MetaType}{Category}` (например `CatalogObject.Номенклатура`, `AccountingRegisterExtDimensions.Хозрасчетный`).

Исключение — таблица внешнего источника: имя **трёхчастное**, `{Prefix}.{Источник}.{Таблица}` (`ExternalDataSourceTableRef.PG.products`), а префикс строится от `ExternalDataSourceTable`, а не от имени вида. Так же трёхчастно имя у перерасчёта: `RecalculationRecordSet.{Регистр}.{Перерасчёт}` (префикс от `Recalculation`, §9.8). У `<Field>` и `<Function>` блока `InternalInfo` нет вовсе — только атрибут `uuid`.

Примечание: TabularSection/TabularSectionRow генерируются динамически для каждой табличной части. ChartOfAccounts может иметь условные ExtDimensionTypes/ExtDimensionTypesRow (зависит от наличия `extDimensionTypes`).

---

## 31. Кодировка

Все XML-файлы используют кодировку UTF-8 с BOM (байты `EF BB BF`). BOM есть и в выгрузках 2.11 (проверено: дескрипторы объектов, `Predefined.xml`, `Content.xml`, `Form.xml`), это не признак новых версий; перевод строки в выгрузках 2.11 — CRLF. Парсер должен принимать файл как с BOM, так и без него:

```xml
<?xml version="1.0" encoding="UTF-8"?>
```
