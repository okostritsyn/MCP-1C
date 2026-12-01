# Спецификация формата XML подсистем и командного интерфейса 1С

Формат: XML-выгрузка конфигурации 1С:Предприятие 8.3 (Конфигуратор → Конфигурация → Выгрузить конфигурацию в файлы).
Проверенный диапазон версий формата: `2.17` (платформа 8.3.24) … `2.21` (8.5); дополнительно проверено на выгрузках `2.11` (8.3.18, пять конфигураций). Парсер не должен зависеть от номера версии. Полная лестница — [1c-configuration-spec.md §7.1](1c-configuration-spec.md#71-лестница-версий).

Источники: выгрузки Бухгалтерия предприятия (платформы 8.3.24–8.3.27), ERP 2 (8.3.24).

> **Связанные спецификации:**
> - Корневая структура конфигурации — [1c-configuration-spec.md](1c-configuration-spec.md)
> - Объекты метаданных — [1c-config-objects-spec.md](1c-config-objects-spec.md)
> - Сводный индекс — [1c-specs-index.md](1c-specs-index.md)

---

## 1. Структура каталогов

### 1.1. Подсистемы (Subsystems)

Подсистемы организуют иерархическое дерево в каталоге `Subsystems/`:

```
Subsystems/
├── ПодсистемаА.xml                       # Определение подсистемы
├── ПодсистемаА/                          # Каталог подсистемы (если есть вложенные или CommandInterface)
│   ├── Ext/
│   │   └── CommandInterface.xml          # Командный интерфейс подсистемы (опционально)
│   └── Subsystems/                       # Вложенные подсистемы (опционально)
│       ├── Дочерняя1.xml
│       ├── Дочерняя1/
│       │   ├── Ext/
│       │   │   └── CommandInterface.xml
│       │   └── Subsystems/
│       │       └── Внучатая1.xml         # Вложенность до 3+ уровней
│       └── Дочерняя2.xml
├── ПодсистемаБ.xml                       # Лист — без каталога
└── ...
```

**Правила:**
- Каждая подсистема имеет файл `<Имя>.xml` (обязательно)
- Каталог `<Имя>/` создаётся только если есть вложенные подсистемы или файл `Ext/CommandInterface.xml`
- Вложенные подсистемы хранятся в `<Имя>/Subsystems/` — рекурсивно повторяя ту же структуру
- Глубина вложенности не ограничена (на практике до 3–4 уровней)

### 1.2. Группы команд (CommandGroups)

```
CommandGroups/
├── Документы.xml
├── Отчеты.xml
├── Печать.xml
└── ...
```

Плоская структура — только XML-файлы, без подкаталогов.

### 1.3. Общие команды (CommonCommands)

```
CommonCommands/
├── АнализСчета.xml                     # Метаданные
├── АнализСчета/
│   └── Ext/
│       └── CommandModule.bsl           # Модуль команды
└── ...
```

### 1.4. Командный интерфейс конфигурации (корневой)

```
Ext/
└── CommandInterface.xml              # Глобальный командный интерфейс — порядок разделов
```

Корневой `CommandInterface.xml` определяет видимость разделов по ролям (`SubsystemsVisibility`) и порядок подсистем верхнего уровня в панели разделов (`SubsystemsOrder`). Файл необязателен: в выгрузке УТ (обычное приложение, интерфейс 8.2) его нет.

---

## 2. Пространства имён XML

### 2.1. Подсистема (файл метаданных)

Корневой элемент — `<MetaDataObject>`, стандартный набор деклараций:

```xml
<MetaDataObject
    xmlns="http://v8.1c.ru/8.3/MDClasses"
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
```

### 2.2. Командный интерфейс (CommandInterface.xml)

Корневой элемент — `<CommandInterface>`:

```xml
<CommandInterface
    xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"
    xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    version="2.17">
```

---

## 3. Формат подсистемы

### 3.1. Общая структура

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="..." version="2.17">
    <Subsystem uuid="<UUID>">
        <Properties>
            <Name>ИмяПодсистемы</Name>
            <Synonym>...</Synonym>
            <Comment/>
            <IncludeHelpInContents>true</IncludeHelpInContents>
            <IncludeInCommandInterface>true</IncludeInCommandInterface>
            <UseOneCommand>false</UseOneCommand>
            <Explanation>...</Explanation>
            <Picture>...</Picture>
            <Content>...</Content>
        </Properties>
        <ChildObjects>
            <Subsystem>Дочерняя1</Subsystem>
            <Subsystem>Дочерняя2</Subsystem>
        </ChildObjects>
    </Subsystem>
</MetaDataObject>
```

### 3.2. Свойства (Properties)

| Свойство | Тип | Обязательно | Описание |
|---|---|---|---|
| `Name` | string | да | Программное имя (CamelCase, без пробелов) |
| `Synonym` | LocalString | да | Отображаемое имя (локализованное) |
| `Comment` | string | да | Комментарий. Обычно пустой тег `<Comment/>` |
| `IncludeHelpInContents` | bool | да | Включать справку в содержание |
| `IncludeInCommandInterface` | bool | да | Отображать в командном интерфейсе (`true` — раздел видим) |
| `UseOneCommand` | bool | да (в `2.17`+); в `2.11` тега нет — по умолчанию `false` | Использовать единственную команду (подсистема-ярлык). `true` — при открытии сразу выполняется единственная команда из Content |
| `Explanation` | LocalString | да | Подсказка при наведении на раздел. Пустой тег если не задана |
| `Picture` | Picture | да | Иконка раздела. Пустой тег `<Picture/>` если не задана |
| `Content` | Content | да | Список включённых объектов метаданных. Пустой тег `<Content/>` если нет |

#### Synonym, Explanation (LocalString)

Локализованная строка с элементами по языкам:

```xml
<Synonym>
    <v8:item>
        <v8:lang>ru</v8:lang>
        <v8:content>Администрирование</v8:content>
    </v8:item>
    <v8:item>
        <v8:lang>en</v8:lang>
        <v8:content>Administration</v8:content>
    </v8:item>
</Synonym>
```

Может быть пустым тегом: `<Explanation/>`

#### Picture

Ссылка на общую картинку конфигурации:

```xml
<Picture>
    <xr:Ref>CommonPicture.Администрирование</xr:Ref>
    <xr:LoadTransparent>false</xr:LoadTransparent>
</Picture>
```

- `xr:Ref` — ссылка на объект `CommonPicture.<Имя>`
- `xr:LoadTransparent` — загружать с прозрачностью (`true`/`false`)
- Пустой тег `<Picture/>` если иконка не задана

#### Content

Список объектов метаданных, включённых в подсистему:

```xml
<Content>
    <xr:Item xsi:type="xr:MDObjectRef">Catalog.Номенклатура</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">Document.РеализацияТоваровУслуг</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">Report.Продажи</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">CommonCommand.Настройки</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">FunctionalOption.ИспользоватьСклады</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">Constant.ИспользоватьСклады</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">CommandGroup.Настройки</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">Role.ПодсистемаПродажи</xr:Item>
</Content>
```

Каждый элемент `<xr:Item>` имеет фиксированный атрибут `xsi:type="xr:MDObjectRef"` и содержит полный путь объекта в формате `<ТипОбъекта>.<Имя>`.

**Встречающиеся типы объектов в Content:**

| Тип | Пример |
|---|---|
| `Catalog` | `Catalog.Номенклатура` |
| `Document` | `Document.РеализацияТоваровУслуг` |
| `Report` | `Report.Продажи` |
| `DataProcessor` | `DataProcessor.ПанельАдминистрирования` |
| `CommonModule` | `CommonModule.МодульОбщий` |
| `CommonCommand` | `CommonCommand.Настройки` |
| `CommonForm` | `CommonForm.ФормаОбщая` |
| `CommonPicture` | `CommonPicture.КартинкаОбщая` |
| `CommandGroup` | `CommandGroup.Настройки` |
| `Constant` | `Constant.ИспользоватьСклады` |
| `FunctionalOption` | `FunctionalOption.ИспользоватьСклады` |
| `Enum` | `Enum.ВидыОпераций` |
| `Role` | `Role.ПодсистемаПродажи` |
| `InformationRegister` | `InformationRegister.КурсыВалют` |
| `AccumulationRegister` | `AccumulationRegister.Продажи` |
| `AccountingRegister` | `AccountingRegister.Хозрасчетный` |
| `ChartOfAccounts` | `ChartOfAccounts.Хозрасчетный` |
| `ChartOfCharacteristicTypes` | `ChartOfCharacteristicTypes.Виды` |
| `ExchangePlan` | `ExchangePlan.ОбменДанными` |
| `DocumentJournal` | `DocumentJournal.Журнал` |
| UUID (ссылка по идентификатору) | `cf4e9dea-4052-4a62-8427-0d37e8c47a23` |

> **UUID-ссылки**: Некоторые элементы Content содержат UUID вместо именованной ссылки. Это ссылки на объекты из расширений или объекты, которые были удалены/переименованы.

Пустой тег `<Content/>` — подсистема не содержит объектов (организующая подсистема).

### 3.3. Дочерние объекты (ChildObjects)

Список вложенных подсистем:

```xml
<ChildObjects>
    <Subsystem>НастройкиПрограммы</Subsystem>
    <Subsystem>Пользователи</Subsystem>
    <Subsystem>ПроведениеДокументов</Subsystem>
</ChildObjects>
```

- Каждый `<Subsystem>` содержит только **имя** дочерней подсистемы (не UUID, не путь)
- Порядок элементов значим — определяет порядок в дереве конфигурации
- Пустой тег `<ChildObjects/>` — лист дерева, нет вложенных подсистем
- Определения дочерних подсистем находятся в `<ИмяРодителя>/Subsystems/<ИмяДочерней>.xml`

### 3.4. Типовые паттерны подсистем

**Организующая подсистема** — содержит только дочерние, без собственных объектов:
```xml
<Content/>
<ChildObjects>
    <Subsystem>Дочерняя1</Subsystem>
    <Subsystem>Дочерняя2</Subsystem>
</ChildObjects>
```

**Листовая подсистема** — содержит объекты, без вложенных:
```xml
<Content>
    <xr:Item xsi:type="xr:MDObjectRef">Catalog.Товары</xr:Item>
</Content>
<ChildObjects/>
```

**Подсистема-ярлык** (`UseOneCommand=true`) — открывает единственную команду:
```xml
<UseOneCommand>true</UseOneCommand>
<Content>
    <xr:Item xsi:type="xr:MDObjectRef">DataProcessor.Помощь</xr:Item>
</Content>
<ChildObjects/>
```

**Смешанная подсистема** — и объекты, и дочерние:
```xml
<Content>
    <xr:Item xsi:type="xr:MDObjectRef">CommonModule.Модуль</xr:Item>
    <xr:Item xsi:type="xr:MDObjectRef">Report.Отчёт</xr:Item>
</Content>
<ChildObjects>
    <Subsystem>Дочерняя1</Subsystem>
</ChildObjects>
```

---

## 4. Формат командного интерфейса (CommandInterface.xml)

### 4.1. Общая структура

```xml
<?xml version="1.0" encoding="UTF-8"?>
<CommandInterface xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"
    xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    version="2.17">
    <CommandsVisibility>...</CommandsVisibility>       <!-- опционально -->
    <CommandsPlacement>...</CommandsPlacement>          <!-- опционально -->
    <CommandsOrder>...</CommandsOrder>                  <!-- опционально -->
    <SubsystemsOrder>...</SubsystemsOrder>             <!-- опционально -->
    <GroupsOrder>...</GroupsOrder>                      <!-- опционально -->
</CommandInterface>
```

Все 5 дочерних элементов опциональны. Порядок фиксирован: `CommandsVisibility` → `CommandsPlacement` → `CommandsOrder` → `SubsystemsOrder` → `GroupsOrder`. Корневой `Ext/CommandInterface.xml` конфигурации имеет свой набор: `SubsystemsVisibility` → `SubsystemsOrder` (см. [§4.2](#42-два-уровня-commandinterface)). Проверено на выгрузках 2.11 (191 файл подсистем): порядок секций всегда этот.

### 4.2. Два уровня CommandInterface

| Уровень | Путь | Типичное содержание |
|---|---|---|
| **Корневой** (конфигурация) | `Ext/CommandInterface.xml` | `SubsystemsVisibility` (опционально) → `SubsystemsOrder` — видимость разделов по ролям и их порядок |
| **Подсистема** | `Subsystems/<Имя>/Ext/CommandInterface.xml` | Любая комбинация из 5 секций |

#### Корневой командный интерфейс

Содержит видимость разделов по ролям (`SubsystemsVisibility`, опционально) и порядок подсистем верхнего уровня (`SubsystemsOrder`). Секция `SubsystemsVisibility` бывает только в корневом файле; в файлах подсистем её нет. Проверено на выгрузках 2.11: `SubsystemsVisibility` + `SubsystemsOrder` — 3 конфигурации из 4, имеющих файл, только `SubsystemsOrder` — 1.

```xml
<CommandInterface xmlns="..." version="2.11">
    <SubsystemsVisibility>
        <Subsystem name="Subsystem.АдминистрированиеСервиса">
            <Visibility>
                <xr:Common>true</xr:Common>
                <xr:Value name="Role.ЧтениеДанныхБухгалтерии">false</xr:Value>
                <xr:Value name="5b609654-1fe4-434b-85f2-f20ba7168a93">false</xr:Value>
            </Visibility>
        </Subsystem>
    </SubsystemsVisibility>
    <SubsystemsOrder>
        <Subsystem>Subsystem.Руководителю</Subsystem>
        <Subsystem>Subsystem.БанкИКасса</Subsystem>
        <Subsystem>Subsystem.Продажи</Subsystem>
        <Subsystem>Subsystem.Покупки</Subsystem>
        <Subsystem>Subsystem.Администрирование</Subsystem>
    </SubsystemsOrder>
</CommandInterface>
```

- `SubsystemsVisibility/Subsystem@name` — `Subsystem.X` (раздел верхнего уровня); `Visibility` — тот же формат, что в [CommandsVisibility](#43-commandsvisibility--видимость-команд): `xr:Common` + необязательные `xr:Value name="Role.X"` (переопределение для роли).
- `xr:Value@name` может быть **голым UUID** вместо `Role.X` — ссылка на удалённую роль (BAS Бухгалтерия: 14 из 74 значений; UUID больше нигде в выгрузке не встречается). Парсер должен принимать `name` = `Role.X` | UUID и не падать на неразрешимой ссылке.

### 4.3. CommandsVisibility — видимость команд

Управляет видимостью отдельных команд в разделе:

```xml
<CommandsVisibility>
    <Command name="Catalog.Номенклатура.StandardCommand.OpenList">
        <Visibility>
            <xr:Common>false</xr:Common>
        </Visibility>
    </Command>
    <Command name="Report.Продажи.Command.ПродажиПоКонтрагентам">
        <Visibility>
            <xr:Common>true</xr:Common>
        </Visibility>
    </Command>
</CommandsVisibility>
```

**Элемент `Command`:**
- Атрибут `name` — полный путь команды (см. [формат ссылок на команды](#8-формат-ссылок-на-команды-в-commandinterface))
- `Visibility` > `xr:Common` — видимость для всех пользователей: `true` (видима) / `false` (скрыта)
- `Visibility` > `xr:Value name="Role.X"` (0..n, после `xr:Common`) — переопределение видимости для роли; формат тот же, что в корневом `SubsystemsVisibility` ([§4.2](#42-два-уровня-commandinterface))

> **Семантика**: Определяет какие команды видимы/скрыты **по умолчанию** для всех пользователей в данном разделе. Перечисляются только команды, чья видимость **отличается** от автоматической.

Видимость по ролям в подсистемах (проверено на выгрузках 2.11):

```xml
<!-- УНФ, Subsystems/Andersen/Subsystems/hr -->
<Command name="Catalog.Анд_Соискатели.StandardCommand.Create">
    <Visibility>
        <xr:Common>false</xr:Common>
        <xr:Value name="Role.Анд_ПолныеПрава">false</xr:Value>
    </Visibility>
</Command>
<!-- УНФ, Subsystems/ИнтернетПоддержкаПользователей/Subsystems/Новости/Subsystems/КатегоризацияНовостей -->
<Command name="0:60c8bc2e-853b-4622-8dbf-7628931c5c59">
    <Visibility>
        <xr:Common>true</xr:Common>
        <xr:Value name="7bab5cc8-4056-454d-a7d6-e4b0f8a007c3">false</xr:Value>
        ...
        <xr:Value name="Role.ЧтениеНовостей">false</xr:Value>
    </Visibility>
</Command>
```

Голые UUID и `Role.X` перемешаны в одном `Visibility`; порядок `xr:Value` не алфавитный и для парсера значения не имеет.

| Выгрузка | `xr:Value name="Role.X"` | `xr:Value name="<UUID>"` |
|---|---|---|
| HelpDesk | 1622 | — |
| УНФ | 16 | 12 |
| УПП, УТ, BAS Бухгалтерия | — | — |

Голый UUID в `name` не находится ни в `ConfigDumpInfo.xml`, ни в других файлах — по аналогии с корневым `SubsystemsVisibility` это ссылка на удалённую роль. Парсер должен принимать `name` = `Role.X` | UUID.

### 4.4. CommandsPlacement — размещение команд в группах

Определяет в какую группу команд помещается команда:

```xml
<CommandsPlacement>
    <Command name="Report.Продажи.Command.ПродажиПоКонтрагентам">
        <CommandGroup>CommandGroup.Отчеты</CommandGroup>
        <Placement>Auto</Placement>
    </Command>
    <Command name="DataProcessor.Настройки.Command.Открыть">
        <CommandGroup>NavigationPanelOrdinary</CommandGroup>
        <Placement>Auto</Placement>
    </Command>
</CommandsPlacement>
```

**Элемент `Command`:**
- `name` — ссылка на команду
- `CommandGroup` — идентификатор группы (см. [стандартные группы](#9-группы-команд-в-commandinterface))
- `Placement` — стратегия размещения. Единственное наблюдаемое значение: `Auto`

### 4.5. CommandsOrder — порядок команд

Определяет порядок отображения команд внутри групп:

```xml
<CommandsOrder>
    <Command name="Document.СчётНаОплату.StandardCommand.Create">
        <CommandGroup>ActionsPanelCreate</CommandGroup>
    </Command>
    <Command name="Document.Реализация.StandardCommand.Create">
        <CommandGroup>ActionsPanelCreate</CommandGroup>
    </Command>
    <Command name="Report.Продажи.Command.ПродажиПоКонтрагентам">
        <CommandGroup>CommandGroup.Отчеты</CommandGroup>
    </Command>
</CommandsOrder>
```

**Элемент `Command`:**
- `name` — ссылка на команду
- `CommandGroup` — группа, в которой определяется порядок

Команды отображаются в порядке их перечисления в `CommandsOrder`.

### 4.6. SubsystemsOrder — порядок вложенных подсистем

Определяет порядок дочерних подсистем в навигационной панели:

```xml
<SubsystemsOrder>
    <Subsystem>Subsystem.Продажи.Subsystem.ПродажиГлавное</Subsystem>
    <Subsystem>Subsystem.Продажи.Subsystem.РозничныеПродажи</Subsystem>
    <Subsystem>Subsystem.Продажи.Subsystem.РасчетыСКонтрагентами</Subsystem>
</SubsystemsOrder>
```

**Формат пути подсистемы:**
- Корневой уровень: `Subsystem.<Имя>`
- Вложенный уровень: `Subsystem.<Родитель>.Subsystem.<Дочерняя>`
- Глубже: `Subsystem.<A>.Subsystem.<B>.Subsystem.<C>`

> **В корневом CommandInterface** используются пути `Subsystem.<Имя>` (верхний уровень).
> **В CommandInterface подсистемы** используются полные пути от корня: `Subsystem.<Родитель>.Subsystem.<Дочерняя>`.

### 4.7. GroupsOrder — порядок групп команд

Определяет порядок отображения самих групп:

```xml
<GroupsOrder>
    <Group>NavigationPanelOrdinary</Group>
    <Group>CommandGroup.НачальноеЗаполнение</Group>
    <Group>NavigationPanelSeeAlso</Group>
    <Group>ActionsPanelTools</Group>
    <Group>CommandGroup.Отчеты</Group>
    <Group>CommandGroup.Сервис</Group>
    <Group>CommandGroup.Информация</Group>
</GroupsOrder>
```

`Group` может быть **голым UUID** (проверено на выгрузках 2.11: 1 случай, BAS Бухгалтерия, `Subsystems/Покупки/Subsystems/НДС`, `110da4eb-1558-4a11-baea-cff453867567`; в выгрузке не находится) — по-видимому, ссылка на удалённую группу команд. Парсер должен её пропускать, а не падать.

---

## 5. Формат группы команд (CommandGroup)

### 5.1. Структура каталогов

```
CommandGroups/
├── Документы.xml
├── Отчеты.xml
├── Печать.xml
├── Настройки.xml
└── ...
```

Плоская структура — только XML-файлы, без подкаталогов и модулей.

### 5.2. Общая структура XML

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="..." version="2.17">
    <CommandGroup uuid="<UUID>">
        <Properties>
            <Name>Документы</Name>
            <Synonym>...</Synonym>
            <Comment/>
            <Representation>Auto</Representation>
            <ToolTip>...</ToolTip>
            <Picture>...</Picture>
            <Category>ActionsPanel</Category>
        </Properties>
    </CommandGroup>
</MetaDataObject>
```

### 5.3. Свойства (Properties)

| Свойство | Тип | Обязательно | Описание |
|---|---|---|---|
| `Name` | string | да | Программное имя (CamelCase) |
| `Synonym` | LocalString | да | Отображаемое имя |
| `Comment` | string | да | Комментарий. Обычно пустой тег |
| `Representation` | enum | да | Способ отображения |
| `ToolTip` | LocalString | да | Подсказка. Пустой тег если не задана |
| `Picture` | Picture | да | Иконка. Пустой тег если не задана |
| `Category` | enum | да | Категория размещения |

#### Representation

| Значение | Описание |
|---|---|
| `Auto` | По умолчанию (наиболее частое) |
| `Picture` | Только картинка |
| `PictureAndText` | Картинка с текстом |
| `Text` | Только текст |

#### Category

| Значение | Описание |
|---|---|
| `ActionsPanel` | Панель действий (главное меню раздела) |
| `FormCommandBar` | Командная панель формы |
| `NavigationPanel` | Панель навигации |
| `FormNavigationPanel` | Панель навигации формы |

Проверено на выгрузках 2.11 (29 групп команд; в УТ их нет): `Representation` — `Auto` 23, `Picture` 3, `PictureAndText` 2, `Text` 1 (УНФ); `Category` — `FormCommandBar` 14, `ActionsPanel` 11, `NavigationPanel` 3, `FormNavigationPanel` 1 (УПП).

#### Picture (расширенный формат)

```xml
<Picture>
    <xr:Ref>StdPicture.Print</xr:Ref>
    <xr:LoadTransparent>true</xr:LoadTransparent>
    <xr:TransparentPixel x="7" y="5"/>          <!-- опционально -->
</Picture>
```

- `xr:Ref` — ссылка на картинку: `StdPicture.<Имя>`, `CommonPicture.<Имя>`, или `0` (числовая ссылка)
- `xr:LoadTransparent` — загружать с прозрачностью
- `xr:TransparentPixel` — координаты прозрачного пикселя (опционально)

### 5.4. Пример: минимальная группа

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="..." version="2.17">
    <CommandGroup uuid="774911fc-5b94-4ac7-8923-fd317727c671">
        <Properties>
            <Name>Документы</Name>
            <Synonym>
                <v8:item>
                    <v8:lang>ru</v8:lang>
                    <v8:content>Документы</v8:content>
                </v8:item>
            </Synonym>
            <Comment/>
            <Representation>Auto</Representation>
            <ToolTip/>
            <Picture/>
            <Category>ActionsPanel</Category>
        </Properties>
    </CommandGroup>
</MetaDataObject>
```

### 5.5. Пример: группа с картинкой и подсказкой

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="..." version="2.17">
    <CommandGroup uuid="ac39b903-0c60-417e-a50f-49ed375424f5">
        <Properties>
            <Name>Печать</Name>
            <Synonym>
                <v8:item>
                    <v8:lang>ru</v8:lang>
                    <v8:content>Печать</v8:content>
                </v8:item>
            </Synonym>
            <Comment>Печать</Comment>
            <Representation>Auto</Representation>
            <ToolTip>
                <v8:item>
                    <v8:lang>ru</v8:lang>
                    <v8:content>Печать</v8:content>
                </v8:item>
            </ToolTip>
            <Picture>
                <xr:Ref>StdPicture.Print</xr:Ref>
                <xr:LoadTransparent>true</xr:LoadTransparent>
            </Picture>
            <Category>FormCommandBar</Category>
        </Properties>
    </CommandGroup>
</MetaDataObject>
```

---

## 6. Формат общей команды (CommonCommand)

### 6.1. Структура каталогов

```
CommonCommands/
├── АнализСчета.xml                     # Метаданные команды
├── АнализСчета/
│   └── Ext/
│       └── CommandModule.bsl           # Модуль команды
├── НастройкиСинхронизации.xml
├── НастройкиСинхронизации/
│   └── Ext/
│       └── CommandModule.bsl
└── ...
```

Каждая команда состоит из:
- `<Имя>.xml` — определение метаданных (обязательно)
- `<Имя>/Ext/CommandModule.bsl` — модуль реализации (обязательно)

### 6.2. Общая структура XML

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="..." version="2.17">
    <CommonCommand uuid="<UUID>">
        <Properties>
            <Name>АнализСчета</Name>
            <Synonym>...</Synonym>
            <Comment/>
            <Group>NavigationPanelOrdinary</Group>
            <Representation>Auto</Representation>
            <ToolTip>...</ToolTip>
            <Picture/>
            <Shortcut/>
            <IncludeHelpInContents>false</IncludeHelpInContents>
            <CommandParameterType/>
            <ParameterUseMode>Single</ParameterUseMode>
            <ModifiesData>false</ModifiesData>
            <OnMainServerUnavalableBehavior>Auto</OnMainServerUnavalableBehavior>
        </Properties>
    </CommonCommand>
</MetaDataObject>
```

### 6.3. Свойства (Properties)

| Свойство | Тип | Обязательно | Описание |
|---|---|---|---|
| `Name` | string | да | Программное имя |
| `Synonym` | LocalString | да | Отображаемое имя |
| `Comment` | string | да | Комментарий |
| `Group` | string | да | Группа размещения команды |
| `Representation` | enum | да | Способ отображения: `Auto`, `PictureAndText`, `Picture`, `Text` |
| `ToolTip` | LocalString | да | Подсказка |
| `Picture` | Picture | да | Иконка |
| `Shortcut` | string | да | Сочетание клавиш. Пример: `F11`. Пустой тег если нет |
| `IncludeHelpInContents` | bool | да | Включать в содержание справки |
| `CommandParameterType` | TypeList | да | Типы параметра команды |
| `ParameterUseMode` | enum | да | Режим использования параметра: `Single` или `Multiple` |
| `ModifiesData` | bool | да | Модифицирует данные |
| `OnMainServerUnavalableBehavior` | enum | да | Поведение при недоступности сервера: `Auto` |

#### Group — стандартные группы размещения

Команда размещается в одной из групп:

**Панель навигации раздела:**
- `NavigationPanelOrdinary` — обычные команды навигации
- `NavigationPanelImportant` — важные команды навигации
- `NavigationPanelSeeAlso` — «См. также»

**Панель навигации формы:**
- `FormNavigationPanelGoTo` — «Перейти» в форме
- `FormNavigationPanelImportant` — важные в навигации формы
- `FormNavigationPanelSeeAlso` — «См. также» в навигации формы

**Командная панель формы:**
- `FormCommandBarImportant` — важные на панели команд формы
- `FormCommandBarCreateBasedOn` — «Создать на основании»

**Панель действий:**
- `ActionsPanelCreate` — «Создать»
- `ActionsPanelTools` — сервисные действия
- `ActionsPanelReports` — отчёты в панели действий

**Пользовательская группа:**
- `CommandGroup.<Имя>` — ссылка на группу команд

Значения `Group` в выгрузках 2.11 (проверено на выгрузках 2.11, 445 общих команд):

| `Group` | УНФ | HelpDesk | УПП | УТ | BAS Бух. |
|---|---|---|---|---|---|
| `NavigationPanelOrdinary` | 88 | — | 6 | — | 67 |
| `NavigationPanelImportant` | — | 1 | — | 1 | 1 |
| `NavigationPanelSeeAlso` | 6 | — | — | — | 2 |
| `FormNavigationPanelGoTo` | 6 | 6 | 6 | 1 | 9 |
| `FormNavigationPanelImportant` | 1 | — | 1 | — | 3 |
| `FormNavigationPanelSeeAlso` | 2 | 3 | — | — | 1 |
| `FormCommandBarImportant` | 13 | 4 | — | — | 12 |
| `FormCommandBarCreateBasedOn` | 1 | — | 3 | — | 3 |
| `ActionsPanelCreate` | 1 | 1 | 1 | — | 1 |
| `ActionsPanelTools` | 25 | 2 | 3 | — | 24 |
| `ActionsPanelReports` | 69 | — | — | — | 3 |
| `CommandGroup.<Имя>` | 17 | 2 | 8 | — | 41 |

`Representation` общих команд: `Auto` 405, `PictureAndText` 27, `Picture` 12, `Text` 1 (BAS Бухгалтерия). Порядок свойств — как в таблице выше (`Name … OnMainServerUnavalableBehavior`), без исключений.

#### CommandParameterType — типы параметра

Определяет к каким объектам привязана команда. Если пусто — команда глобальная.

**Без параметра (глобальная команда):**
```xml
<CommandParameterType/>
```

**Один тип:**
```xml
<CommandParameterType>
    <v8:Type>cfg:CatalogRef.Сотрудники</v8:Type>
</CommandParameterType>
```

**Несколько типов:**
```xml
<CommandParameterType>
    <v8:Type>cfg:ExchangePlanRef.Полный</v8:Type>
    <v8:Type>cfg:ExchangePlanRef.ПоОрганизации</v8:Type>
    <v8:Type>cfg:ExchangePlanRef.АвтономнаяРабота</v8:Type>
</CommandParameterType>
```

Формат типов: `cfg:<ТипСсылки>.<ИмяОбъекта>`, где типы ссылок:
- `cfg:CatalogRef.<Имя>` — ссылка на справочник
- `cfg:DocumentRef.<Имя>` — ссылка на документ
- `cfg:ExchangePlanRef.<Имя>` — ссылка на план обмена

---

## 7. Команды объектов (встроенные команды)

Помимо общих команд (`CommonCommands/`), команды могут быть определены внутри объектов метаданных (справочников, документов, обработок и т.д.).

### 7.1. Структура

Команды определяются в секции `<ChildObjects>` родительского объекта и хранят модуль в подкаталоге:

```
Catalogs/
├── Номенклатура.xml              # В ChildObjects определены Command-ы
└── Номенклатура/
    └── Commands/
        └── КомандаИсторияДвижений/
            └── Ext/
                └── CommandModule.bsl   # Модуль команды
```

### 7.2. XML-определение (внутри ChildObjects родителя)

```xml
<ChildObjects>
    <Form>ФормаЭлемента</Form>
    <Form>ФормаСписка</Form>
    <Command uuid="d95fb51f-719f-4d67-ab58-b8144e3f2b7e">
        <Properties>
            <Name>КомандаИсторияДвижений</Name>
            <Synonym>
                <v8:item>
                    <v8:lang>ru</v8:lang>
                    <v8:content>История движений</v8:content>
                </v8:item>
            </Synonym>
            <Comment/>
            <Group>FormNavigationPanelImportant</Group>
            <CommandParameterType>
                <v8:Type>cfg:CatalogRef.Номенклатура</v8:Type>
            </CommandParameterType>
            <ParameterUseMode>Single</ParameterUseMode>
            <ModifiesData>false</ModifiesData>
            <Representation>Auto</Representation>
            <ToolTip/>
            <Picture/>
            <Shortcut/>
            <OnMainServerUnavalableBehavior>Auto</OnMainServerUnavalableBehavior>
        </Properties>
    </Command>
</ChildObjects>
```

### 7.3. Свойства команды объекта

Набор свойств идентичен CommonCommand (см. [раздел 6.3](#63-свойства-properties)), за исключением отсутствия `IncludeHelpInContents`.

| Свойство | Описание |
|---|---|
| `Name` | Программное имя команды |
| `Synonym` | Отображаемое имя |
| `Comment` | Комментарий |
| `Group` | Группа размещения (те же значения что у CommonCommand) |
| `CommandParameterType` | Тип параметра (обычно ссылка на тип владельца) |
| `ParameterUseMode` | `Single` или `Multiple` |
| `ModifiesData` | Модифицирует данные (`true`/`false`) |
| `Representation` | Способ отображения |
| `ToolTip` | Подсказка |
| `Picture` | Иконка |
| `Shortcut` | Сочетание клавиш |
| `OnMainServerUnavalableBehavior` | Поведение при недоступности сервера |

> **Порядок свойств**: В командах объектов `Representation` идёт **после** `ModifiesData`, а в CommonCommand — после `Comment`. Это единственное структурное различие.

### 7.4. Ссылка на команду объекта в CommandInterface

В `CommandInterface.xml` команда объекта адресуется как:
```
<ТипОбъекта>.<ИмяОбъекта>.Command.<ИмяКоманды>
```

Пример: `Catalog.Номенклатура.Command.КомандаИсторияДвижений`

---

## 8. Формат ссылок на команды в CommandInterface

Атрибут `name` в элементах `Command` использует точечную нотацию:

### 8.1. Стандартные команды (StandardCommand)

```
<ТипОбъекта>.<ИмяОбъекта>.StandardCommand.<Операция>
```

| Операция | Назначение |
|---|---|
| `OpenList` | Открыть список |
| `Open` | Открыть (для отчётов, обработок, общих форм) |
| `Create` | Создать новый |
| `CreateFolder` | Создать группу (для иерархических справочников) |

**Примеры:**
- `Catalog.Номенклатура.StandardCommand.OpenList`
- `Document.Реализация.StandardCommand.Create`
- `Report.Продажи.StandardCommand.Open`
- `DataProcessor.Настройки.StandardCommand.Open`
- `CommonForm.ФормаОбщая.StandardCommand.Open`
- `InformationRegister.КурсыВалют.StandardCommand.OpenList`
- `DocumentJournal.ЖурналДокументов.StandardCommand.OpenList`

### 8.2. Пользовательские команды (Command)

```
<ТипОбъекта>.<ИмяОбъекта>.Command.<ИмяКоманды>
```

**Примеры:**
- `Report.Продажи.Command.ПродажиПоКонтрагентам`
- `DataProcessor.Панель.Command.ОткрытьНастройки`
- `Catalog.Оборудование.Command.ОткрытьОборудование`
- `InformationRegister.Настройки.Command.ОбменДанными`
- `ExchangePlan.Мобильное.Command.ОткрытьНастройки`

### 8.3. Общие команды (CommonCommand)

```
CommonCommand.<ИмяКоманды>
```

**Примеры:**
- `CommonCommand.НастройкиСинхронизацииДанных`
- `CommonCommand.ДополнительныеОбработкиПродажи`
- `CommonCommand.ПерсональныеНастройки`

### 8.4. UUID-ссылки

```
<N>:<UUID>
```

**Пример:** `0:91941f81-07dd-43a0-9baa-f5969b7472db`

Формат `0:<UUID>` используется для команд из расширений или ссылок на объекты, недоступные по имени.

**Выгрузки 2.11** (проверено на выгрузках 2.11; все пять — выгрузки основной конфигурации, не расширений, так что «команды из расширений» объясняют не всё). Наблюдаемые формы атрибута `Command@name`, кроме точечной нотации:

| Форма | УНФ | HelpDesk | УПП | УТ | BAS Бух. | Где встречается |
|---|---|---|---|---|---|---|
| `0:<UUID>` | 98 | 18 | 3 | — | 22 | `CommandsVisibility`, `CommandsPlacement`, `CommandsOrder` |
| `1:<UUID>` | 2 | — | — | — | — | `CommandsOrder`, группа `ActionsPanelCreate` |
| `2:<UUID>` | 1 | — | — | — | — | `CommandsOrder`, группа `ActionsPanelCreate` |
| `100:<UUID>` | 1 | — | — | — | — | `CommandsVisibility` |
| `0` (без UUID) | — | — | — | — | 37 | `CommandsVisibility` 15, `CommandsPlacement` 2, `CommandsOrder` 20 |
| `1` (без UUID) | — | — | — | — | 1 | `CommandsOrder` |

Что известно о `<UUID>`:
- Часть UUID — это `uuid` **объекта метаданных** (находится в `ConfigDumpInfo.xml` как запись без суффикса): `0:75bcec27-…` → `Report.ПлатежныйКалендарь`, `2:bf83958f-…` → `Catalog.Сотрудники`, `1:4ad30334-…` → `InformationRegister.Анд_РаботаНаПроектах`. Так разрешаются 77 из 98 ссылок `0:` в УНФ (в основном отчёты в `CommandsVisibility`), 1 из 18 в HelpDesk, 3 из 3 в УПП, 1 из 22 в BAS Бухгалтерии.
- Остальные UUID (в том числе `100:6366c7e1-…`) не находятся ни в `ConfigDumpInfo.xml`, ни как `uuid` объекта — вероятно, ссылки на удалённые объекты или команды.
- Что означает число `N` (`0`, `1`, `2`, `100`), по выгрузкам не установить. `1:` и `2:` встретились только в группе `ActionsPanelCreate` рядом с `…StandardCommand.Create` — возможно, номер стандартной команды объекта, но это не проверено.

`name="0"` и `name="1"` без UUID (только BAS Бухгалтерия, например `Subsystems/ЗарплатаИКадры/Subsystems/НДФЛ`: шесть `<Command name="0">` подряд в `CommandsVisibility`) — **не уникальны в пределах файла**, поэтому `name` нельзя использовать как ключ команды. По-видимому, это «битые» ссылки на удалённые команды.

**Требования к парсеру:** принимать `name` в трёх видах — точечная нотация, `<N>:<UUID>`, голое число; не падать на неразрешимых ссылках; не считать `name` уникальным.

---

## 9. Группы команд в CommandInterface

### 9.1. Стандартные группы панелей

| Идентификатор | Панель | Описание |
|---|---|---|
| `NavigationPanelImportant` | Навигация | Важные команды (верхняя часть) |
| `NavigationPanelOrdinary` | Навигация | Обычные команды |
| `NavigationPanelSeeAlso` | Навигация | Блок «См. также» (нижняя часть) |
| `ActionsPanelCreate` | Действия | Блок «Создать» |
| `ActionsPanelReports` | Действия | Блок «Отчеты» |
| `ActionsPanelTools` | Действия | Блок «Сервис» |

В `CommandsPlacement`/`CommandsOrder`/`GroupsOrder` подсистем выгрузок 2.11 встречаются все семь значений: `NavigationPanelOrdinary`, `NavigationPanelImportant`, `NavigationPanelSeeAlso`, `ActionsPanelCreate`, `ActionsPanelReports`, `ActionsPanelTools` и `CommandGroup.<Имя>`; групп `FormNavigationPanel*`/`FormCommandBar*` в командном интерфейсе подсистем нет (они бывают только у `Group` самих команд, [§6.3](#63-свойства-properties)). Проверено на выгрузках 2.11. Изредка `Group` в `GroupsOrder` — голый UUID, см. [§4.7](#47-groupsorder--порядок-групп-команд).

### 9.2. Пользовательские группы

```
CommandGroup.<ИмяГруппы>
```

Ссылаются на объекты метаданных `CommandGroup`, определённые в конфигурации (каталог `CommandGroups/`).

**Типичные примеры:**
- `CommandGroup.Настройки`
- `CommandGroup.Отчеты`
- `CommandGroup.Сервис`
- `CommandGroup.Информация`
- `CommandGroup.НачальноеЗаполнение`
- `CommandGroup.НДС`

---

## 10. Различия версий формата

| Аспект | `2.11` (8.3.18) | `2.17` (8.3.24) | `2.18`–`2.21` (8.3.25–8.5) |
|---|---|---|---|
| Атрибут `version` | `2.11` | `2.17` | `2.18` / `2.19` / `2.20` / `2.21` по платформе |
| Набор элементов | Идентичный | Идентичный | Идентичный |
| Набор свойств подсистемы | Без `UseOneCommand` | Идентичный | Идентичный |
| Секции CommandInterface | Идентичные | Идентичные | Идентичные |

> Структурных различий в формате подсистем и командного интерфейса между `2.17` и `2.21` не обнаружено ни на одном шаге лестницы. Меняется только атрибут `version`.
>
> **BOM признаком версии не является.** Прежняя запись «в 2.17 BOM нет, в 2.18+ есть» опровергнута: выгрузки `2.11` тоже в UTF-8 с BOM (`EF BB BF`) — проверено на выгрузках 2.11, все 926 XML-файлов в `Subsystems/` пяти конфигураций. Отсутствие BOM в образцах `2.17`, по-видимому, связано с обработкой файлов после выгрузки, а не с версией формата; парсер должен принимать оба варианта.
>
> **`2.11`** (проверено на выгрузках 2.11: 654 подсистемы в пяти конфигурациях): свойства подсистемы — `Name Synonym Comment IncludeHelpInContents IncludeInCommandInterface Explanation Picture Content`, тега `UseOneCommand` нет ни в одном файле. Секции и порядок `CommandInterface.xml` те же. Парсер не должен требовать `UseOneCommand` (отсутствие = `false`).

---

## 11. Полные примеры

### 11.1. Подсистема верхнего уровня (Продажи.xml)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses"
    xmlns:v8="http://v8.1c.ru/8.1/data/core"
    xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    version="2.17">
    <Subsystem uuid="2885099a-00f4-481b-8469-faee8a208e7c">
        <Properties>
            <Name>Продажи</Name>
            <Synonym>
                <v8:item>
                    <v8:lang>ru</v8:lang>
                    <v8:content>Продажи</v8:content>
                </v8:item>
            </Synonym>
            <Comment/>
            <IncludeHelpInContents>true</IncludeHelpInContents>
            <IncludeInCommandInterface>true</IncludeInCommandInterface>
            <UseOneCommand>false</UseOneCommand>
            <Explanation/>
            <Picture>
                <xr:Ref>CommonPicture.Продажи</xr:Ref>
                <xr:LoadTransparent>false</xr:LoadTransparent>
            </Picture>
            <Content>
                <xr:Item xsi:type="xr:MDObjectRef">Report.Продажи</xr:Item>
                <xr:Item xsi:type="xr:MDObjectRef">Report.ВаловаяПрибыль</xr:Item>
                <xr:Item xsi:type="xr:MDObjectRef">CommonCommand.ДополнительныеОбработкиПродажи</xr:Item>
                <xr:Item xsi:type="xr:MDObjectRef">CommonCommand.ДополнительныеОтчетыПродажи</xr:Item>
                <xr:Item xsi:type="xr:MDObjectRef">Role.ПодсистемаПродажи</xr:Item>
            </Content>
        </Properties>
        <ChildObjects>
            <Subsystem>ПродажиГлавное</Subsystem>
            <Subsystem>РозничныеПродажи</Subsystem>
            <Subsystem>РасчетыСКонтрагентами</Subsystem>
        </ChildObjects>
    </Subsystem>
</MetaDataObject>
```

### 11.2. CommandInterface подсистемы (Продажи/Ext/CommandInterface.xml)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<CommandInterface xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"
    xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    version="2.17">
    <CommandsVisibility>
        <Command name="Report.Продажи.Command.ПродажиПоКонтрагентам">
            <Visibility>
                <xr:Common>true</xr:Common>
            </Visibility>
        </Command>
        <Command name="Report.Продажи.Command.ПродажиПоНоменклатуре">
            <Visibility>
                <xr:Common>true</xr:Common>
            </Visibility>
        </Command>
        <Command name="CommonCommand.ДополнительныеОбработкиПродажи">
            <Visibility>
                <xr:Common>true</xr:Common>
            </Visibility>
        </Command>
    </CommandsVisibility>
    <CommandsPlacement>
        <Command name="Report.Продажи.Command.ПродажиПоКонтрагентам">
            <CommandGroup>CommandGroup.Отчеты</CommandGroup>
            <Placement>Auto</Placement>
        </Command>
        <Command name="CommonCommand.ДополнительныеОбработкиПродажи">
            <CommandGroup>CommandGroup.Сервис</CommandGroup>
            <Placement>Auto</Placement>
        </Command>
    </CommandsPlacement>
    <CommandsOrder>
        <Command name="Report.Продажи.Command.ПродажиПоКонтрагентам">
            <CommandGroup>CommandGroup.Отчеты</CommandGroup>
        </Command>
        <Command name="Report.Продажи.Command.ПродажиПоНоменклатуре">
            <CommandGroup>CommandGroup.Отчеты</CommandGroup>
        </Command>
        <Command name="CommonCommand.ДополнительныеОбработкиПродажи">
            <CommandGroup>CommandGroup.Сервис</CommandGroup>
        </Command>
    </CommandsOrder>
    <SubsystemsOrder>
        <Subsystem>Subsystem.Продажи.Subsystem.ПродажиГлавное</Subsystem>
        <Subsystem>Subsystem.Продажи.Subsystem.РозничныеПродажи</Subsystem>
        <Subsystem>Subsystem.Продажи.Subsystem.РасчетыСКонтрагентами</Subsystem>
    </SubsystemsOrder>
    <GroupsOrder>
        <Group>ActionsPanelTools</Group>
        <Group>CommandGroup.Отчеты</Group>
        <Group>CommandGroup.Сервис</Group>
    </GroupsOrder>
</CommandInterface>
```

### 11.3. Корневой CommandInterface (Ext/CommandInterface.xml)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<CommandInterface xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"
    xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    version="2.17">
    <SubsystemsVisibility>                              <!-- опционально -->
        <Subsystem name="Subsystem.АдминистрированиеСервиса">
            <Visibility>
                <xr:Common>true</xr:Common>
                <xr:Value name="Role.ЧтениеДанныхБухгалтерии">false</xr:Value>
            </Visibility>
        </Subsystem>
    </SubsystemsVisibility>
    <SubsystemsOrder>
        <Subsystem>Subsystem.Руководителю</Subsystem>
        <Subsystem>Subsystem.БанкИКасса</Subsystem>
        <Subsystem>Subsystem.Продажи</Subsystem>
        <Subsystem>Subsystem.Покупки</Subsystem>
        <Subsystem>Subsystem.Администрирование</Subsystem>
    </SubsystemsOrder>
</CommandInterface>
```
