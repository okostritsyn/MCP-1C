# Встроенная справка внешней обработки 1С

Спецификация добавления встроенной справки (Help) к внешней обработке (EPF) в формате XML-выгрузки версии 2.17. Тот же формат справки используется в выгрузке конфигурации — у объектов, форм, общих форм, подсистем и у конфигурации в целом (раздел 7); ссылки внутри страниц — раздел 8.

## 1. Структура файлов

```
<ИмяОбработки>/
    Ext/
        Help.xml                    # Метаданные справки (обязательно)
        Help/
            ru.html                 # HTML-страница справки на русском языке
```

Справка **не регистрируется** в `ChildObjects` корневого XML обработки — достаточно наличия файлов `Help.xml` и `Help/<язык>.html` в каталоге `Ext/`.

## 2. Help.xml — метаданные справки

Пространство имён: `http://v8.1c.ru/8.3/xcf/extrnprops` (то же, что у Template.xml).

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Help xmlns="http://v8.1c.ru/8.3/xcf/extrnprops"
      xmlns:xs="http://www.w3.org/2001/XMLSchema"
      xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
      version="2.17">
    <Page>ru</Page>
</Help>
```

Элемент `<Page>` указывает код языка. Имя файла страницы: `<код_языка>.html`. Может быть несколько элементов `<Page>` для разных языков.

Ресурсы страницы (картинки) лежат рядом в `Ext/Help/_files/`. Тот же формат — у тела HTML-макета (`TemplateType` = `HTMLDocument`): `Templates/<Имя>/Ext/Template.xml` с `<Page>` + `Ext/Template/<язык>.html` + опционально `Ext/Template/_files/` (см. [1c-epf-spec.md](1c-epf-spec.md), раздел 5). Проверено на выгрузках 2.11: справка — `ru.html` 3 840, `uk.html` 1 016, `_files/` 32; HTML-макеты — 101, из них 29 с `<Page>ru</Page><Page>uk</Page>`, 43 с `_files/`.

## 3. HTML-страница справки

Формат: HTML 4.0 Transitional, кодировка UTF-8.

### Минимальный шаблон

```html
<!DOCTYPE html PUBLIC "-//W3C//DTD HTML 4.0 Transitional//EN">
<html>
<head>
    <meta http-equiv="Content-Type" content="text/html; charset=utf-8"/>
    <link rel="stylesheet" type="text/css" href="v8help://service_book/service_style"/>
</head>
<body>
    Содержимое справки
</body>
</html>
```

### Обязательные элементы head

| Элемент | Назначение |
|---------|------------|
| `<meta http-equiv="Content-Type" content="text/html; charset=utf-8"/>` | Кодировка UTF-8 |
| `<link rel="stylesheet" type="text/css" href="v8help://service_book/service_style"/>` | Стили справки 1С (протокол `v8help://`) |

### Поддерживаемая разметка

Стандартный HTML 4.0: `<h1>`..`<h4>`, `<p>`, `<ul>`, `<ol>`, `<li>`, `<table>`, `<strong>`, `<em>`, `<a>`, `<br>`, `<pre>` и др. Стили 1С автоматически форматируют заголовки и абзацы.

## 4. Метаданные формы — IncludeHelpInContents

В файле метаданных формы (`Forms/<ИмяФормы>.xml`) должен быть элемент:

```xml
<IncludeHelpInContents>false</IncludeHelpInContents>
```

Полный контекст в файле формы:

```xml
<Form uuid="...">
    <Properties>
        <Name>ОсновнаяФорма</Name>
        ...
        <FormType>Managed</FormType>
        <IncludeHelpInContents>false</IncludeHelpInContents>
        <UsePurposes>...</UsePurposes>
        <ExtendedPresentation/>
    </Properties>
</Form>
```

Значение `false` — справка не включается в общее оглавление справочной системы (стандартное поведение для внешних обработок).

## 5. Кнопка вызова справки на форме

Для вызова справки используется стандартная команда платформы `Form.StandardCommand.Help`.

### Вариант А: кнопка в AutoCommandBar формы

Простейший способ — добавить кнопку в автокомандную панель формы (`id="-1"`):

```xml
<AutoCommandBar name="ФормаКоманднаяПанель" id="-1">
    <Autofill>false</Autofill>
    <ChildItems>
        <Button name="ФормаСправка" id="<свободный_id>">
            <Type>CommandBarButton</Type>
            <CommandName>Form.StandardCommand.Help</CommandName>
            <ExtendedTooltip name="ФормаСправкаExtendedTooltip" id="<свободный_id>"/>
        </Button>
    </ChildItems>
</AutoCommandBar>
```

Кнопка появится на автокомандной панели формы (верхняя строка). Подходит для простых форм.

### Вариант Б: кнопка в пользовательской CommandBar

Если форма не использует AutoCommandBar (задан `Autofill=false`, панель скрыта или пуста), кнопку справки можно разместить в произвольной `<CommandBar>` группе среди других пользовательских кнопок:

```xml
<CommandBar name="МояКоманднаяПанель" id="...">
    <Autofill>false</Autofill>
    <HorizontalStretch>false</HorizontalStretch>
    <ExtendedTooltip name="МояКоманднаяПанельExtendedTooltip" id="..."/>
    <ChildItems>
        <!-- Другие кнопки -->
        <Button name="КнопкаДействие" id="...">
            <Type>CommandBarButton</Type>
            <CommandName>Form.Command.МояКоманда</CommandName>
            ...
        </Button>
        <!-- Кнопка справки -->
        <Button name="ФормаСправка" id="<свободный_id>">
            <Type>CommandBarButton</Type>
            <CommandName>Form.StandardCommand.Help</CommandName>
            <ExtendedTooltip name="ФормаСправкаExtendedTooltip" id="<свободный_id>"/>
        </Button>
    </ChildItems>
</CommandBar>
```

Для стандартной команды `Help` не нужно объявлять элемент в секции `<Commands>` — платформа предоставляет её автоматически.

### Важно

- `<Type>CommandBarButton</Type>` — кнопка должна быть типа CommandBarButton (внутри `<CommandBar>`)
- Никакого обработчика в Module.bsl не требуется — `Form.StandardCommand.Help` обрабатывается платформой
- Платформа сама найдёт `Help.xml` и откроет соответствующую HTML-страницу

## 6. Чек-лист добавления справки

1. Создать `<ИмяОбработки>/Ext/Help.xml` с указанием языка (`<Page>ru</Page>`)
2. Создать `<ИмяОбработки>/Ext/Help/ru.html` с содержимым справки
3. Убедиться что в `Forms/<ИмяФормы>.xml` есть `<IncludeHelpInContents>false</IncludeHelpInContents>`
4. Добавить кнопку `Form.StandardCommand.Help` в CommandBar или AutoCommandBar формы
5. Собрать EPF — проверить что справка открывается по кнопке

## 7. Справка в выгрузке конфигурации

Проверено на выгрузках 2.11 (And, HelpDesk, УПП, УТ, BUH): 3 841 файл `Help.xml`. Формат `Help.xml` везде один — корень `<Help xmlns="http://v8.1c.ru/8.3/xcf/extrnprops" … version="2.11">` и `<Page>` по языкам (`ru` 2 825, `ru`+`uk` 1 015, только `uk` 1). Рядом — `Help/<язык>.html` и при необходимости `Help/_files/` (картинки страниц). В `ChildObjects` справка нигде не регистрируется.

| Где лежит | Путь | Кол-во |
|---|---|---:|
| Объект метаданных | `<Тип>/<Имя>/Ext/Help.xml` | Reports 587, Documents 576, Catalogs 522, InformationRegisters 309, DataProcessors 302, DocumentJournals 32, ChartsOfCharacteristicTypes 22, ChartsOfCalculationTypes 9, ExchangePlans 8, AccountingRegisters 6, AccumulationRegisters 6, ChartsOfAccounts 6, BusinessProcesses 5, Tasks 4, CalculationRegisters 2 |
| Форма объекта | `<Тип>/<Имя>/Forms/<Форма>/Ext/Help.xml` | Reports 440, DataProcessors 352, Catalogs 241, InformationRegisters 52, Documents 42, SettingsStorages 12, Tasks 8, ChartsOfCharacteristicTypes 5, AccountingRegisters 4, FilterCriteria 2 |
| Общая форма | `CommonForms/<Имя>/Ext/Help.xml` | 203 |
| Подсистема (любой вложенности) | `Subsystems/<Имя>[/Subsystems/<Имя>…]/Ext/Help.xml` | 81 (1-й уровень 5, 2-й 73, 3-й 3) |
| Конфигурация в целом | `Ext/Help.xml` + `Ext/Help/ru.html` в корне выгрузки | 3 (And, УПП, УТ) |

Свойство `IncludeHelpInContents` (раздел 4) есть у объектов и форм конфигурации так же, как у EPF.

## 8. Ссылки и картинки в HTML-страницах справки

Проверено на выгрузках 2.11 (все `Ext/Help/*.html` и `Ext/Template/*.html` HTML-макетов). Атрибуты `href`/`src` бывают следующих видов:

| Вид | Пример | Кол-во в справке |
|---|---|---:|
| Стиль справки | `<link … href="v8help://service_book/service_style">` | 4 941 |
| Справка другого объекта / формы конфигурации | `href="Catalog.Организации/Help"`, `href="DataProcessor.ЗагрузкаКурсовВалют.Form.ПодборВалютИзКлассификатора/Help"`, `href="CommonForm.ПанельОтчетов/Help"`, `href="Subsystem.X/Help"` | 9 551 |
| Якорь на странице | `href="#Раздел"` | 720 |
| Общая картинка конфигурации | `<img src="CommonPicture.СостояниеПользователя08">` | 377 |
| Стандартная картинка платформы | `<img src="StdPicture.X">` | 612 |
| Справка платформы | `v8help://frame/form_common` 497, `v8help://mngbase/<страница>.lf` 41, `v8help://1cv8/<страница>` 44, `v8help://mngui/<страница>` 35, `v8help://moxelui/form_finddialog` 5, `v8help://frntend/…` 1 | — |
| Ссылка на объект метаданных по uuid | `href="v8config://<uuid конфигурации>/mdobject/id<uuid>"` | 42 |
| Относительные служебные | `href="../idn0#Отбор"` (110), `../id<uuid>…`, `about:../id<uuid>…` | — |
| Ресурсы рядом со страницей | `href`/`src` на `_files/…` | 105 |
| Внешние | `http`, `https`, `mailto` | 110 |

Формат ссылки на справку объекта: `<Тип>.<Имя>[.Form.<Форма>]/Help`, где `<Тип>` — английское имя вида метаданных в единственном числе (`Catalog`, `Document`, `DataProcessor`, `Report`, `InformationRegister`, `AccumulationRegister`, `ChartOfCharacteristicTypes`, `ChartOfAccounts`, `ChartOfCalculationTypes`, `CommonForm`, `Subsystem`, `SettingsStorage`, `Task`, `BusinessProcess`, `DocumentJournal`, `AccountingRegister`). Картинки — `CommonPicture.<Имя>` и `StdPicture.<Имя>` без расширения.

`href="__STYLE__"` (подстановка стиля вместо `v8help://service_book/service_style`) — признак HTML-макета (`HTMLDocument`): 82 вхождения в `Ext/Template/*.html`. В справке встречен один раз (HelpDesk `DataProcessors/БазаЗнаний/Forms/ФормаПоиска/Ext/Help/ru.html`), так что парсер справки должен его допускать. HTML-макеты также ссылаются на другие макеты: `DataProcessor.БыстроеОсвоение.Template.Контрагенты/Template` (УТ).
