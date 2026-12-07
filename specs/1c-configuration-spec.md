# Спецификация корневой структуры конфигурации 1С

Формат: XML-выгрузка конфигурации 1С:Предприятие 8.3 (Конфигуратор → Конфигурация → Выгрузить конфигурацию в файлы).
Проверенный диапазон версий формата: `2.17` (платформа 8.3.24) … `2.21` (8.5); дополнительно проверено на выгрузках `2.11` (платформа 8.3.18). Полная лестница — [§7.1](#71-лестница-версий).

Источники: выгрузки Бухгалтерия предприятия (платформы 8.3.24–8.3.27), ERP 2 (8.3.24), УНФ (8.5.1). Проверка на `2.11`: пять выгрузок платформы 8.3.18 — УНФ (режим совместимости 8.3.5), HelpDesk (8.3.10), УПП (8.3.8, обычное приложение, интерфейс 8.2), УТ (8.2.13, обычное приложение), BAS Бухгалтерия (8.3.12, Taxi).

> **Связанные спецификации:**
> - Объекты метаданных — [1c-config-objects-spec.md](1c-config-objects-spec.md)
> - Подсистемы и командный интерфейс — [1c-subsystem-spec.md](1c-subsystem-spec.md)
> - Сводный индекс — [1c-specs-index.md](1c-specs-index.md)

---

## 1. Общая структура выгрузки

```
Configuration.xml                  # Корневой файл — свойства и состав конфигурации
ConfigDumpInfo.xml                 # Служебный файл — версии объектов
Ext/                               # Корневой каталог модулей и интерфейса
Languages/                         # Языки конфигурации
Subsystems/                        # Подсистемы
Catalogs/                          # Справочники
Documents/                         # Документы
...                                # Каталоги всех типов объектов (см. раздел 2.4)
```

Полный перечень каталогов объектов и их формат — [1c-config-objects-spec.md § 1](1c-config-objects-spec.md#1-общая-структура-выгрузки).

---

## 2. Configuration.xml — корневой файл конфигурации

### 2.1. Общая структура

```xml
<?xml version="1.0" encoding="utf-8"?>
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses"
    xmlns:v8="http://v8.1c.ru/8.1/data/core"
    xmlns:xr="http://v8.1c.ru/8.3/xcf/readable"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xmlns:app="http://v8.1c.ru/8.2/managed-application/core"
    ... version="2.17">
  <Configuration uuid="e0666db2-...">
    <InternalInfo>...</InternalInfo>
    <Properties>...</Properties>
    <ChildObjects>...</ChildObjects>
  </Configuration>
</MetaDataObject>
```

Атрибут `version` корневого элемента `MetaDataObject` определяет версию формата выгрузки.

### 2.2. InternalInfo

Содержит набор `xr:ContainedObject` — пары ClassId/ObjectId, идентифицирующие внутренние компоненты конфигурации (модули, интерфейс, справка и т.д.). Количество записей фиксировано (7 в типичной конфигурации).

```xml
<InternalInfo>
  <xr:ContainedObject>
    <xr:ClassId>9cd510cd-abfc-11d4-9434-004095e12fc7</xr:ClassId>
    <xr:ObjectId>f0ba0954-a66b-4085-9df1-b8a4283bdbd3</xr:ObjectId>
  </xr:ContainedObject>
  <!-- ещё 6 записей -->
</InternalInfo>
```

ClassId — фиксированные идентификаторы классов платформы. ObjectId — уникальные для каждой конфигурации.

### 2.3. Properties — свойства конфигурации

Свойства идут строго в фиксированном порядке. Пустые свойства записываются как самозакрывающийся элемент (`<Comment/>`) или с пробелом (`<Comment />`). Таблицы ниже сгруппированы по смыслу, а не по порядку в файле; фактический порядок — в следующем подразделе.

#### Фактический порядок свойств (2.11)

Проверено на выгрузках 2.11: 51 свойство, состав и порядок одинаковы во всех пяти выгрузках (УНФ, HelpDesk, УПП, УТ, BAS Бухгалтерия) независимо от режима совместимости и вида интерфейса:

```
Name Synonym Comment NamePrefix ConfigurationExtensionCompatibilityMode DefaultRunMode
UsePurposes ScriptVariant DefaultRoles Vendor Version UpdateCatalogAddress IncludeHelpInContents
UseManagedFormInOrdinaryApplication UseOrdinaryFormInManagedApplication
AdditionalFullTextSearchDictionaries CommonSettingsStorage ReportsUserSettingsStorage
ReportsVariantsStorage FormDataSettingsStorage DynamicListsUserSettingsStorage Content
DefaultReportForm DefaultReportVariantForm DefaultReportSettingsForm DefaultDynamicListSettingsForm
DefaultSearchForm DefaultDataHistoryChangeHistoryForm DefaultDataHistoryVersionDataForm
DefaultDataHistoryVersionDifferencesForm DefaultCollaborationSystemUsersChoiceForm
RequiredMobileApplicationPermissions UsedMobileApplicationFunctionalities
StandaloneConfigurationRestrictionRoles MobileApplicationURLs MainClientApplicationWindowMode
DefaultInterface DefaultStyle DefaultLanguage BriefInformation DetailedInformation Copyright
VendorInformationAddress ConfigurationInformationAddress DataLockControlMode
ObjectAutonumerationMode ModalityUseMode SynchronousPlatformExtensionAndAddInCallUseMode
InterfaceCompatibilityMode CompatibilityMode DefaultConstantsForm
```

В `2.17`+ добавляются `URLExternalDataStorage`, `DatabaseTablespacesUseMode`, `DefaultReportAppearanceTemplate`, `AllowedIncomingShareRequestTypes` (см. [§7.1](#71-лестница-версий)); их позиции в этом списке по выгрузкам 2.11 установить нельзя, поэтому парсер должен читать свойства по имени, а не по позиции.

Значения, зависящие от вида приложения (проверено на выгрузках 2.11):

| Выгрузка | `DefaultRunMode` | `InterfaceCompatibilityMode` | `CompatibilityMode` | `ModalityUseMode` | `DefaultInterface` | `DefaultStyle` | `DataLockControlMode` |
|---|---|---|---|---|---|---|---|
| УНФ | `ManagedApplication` | `TaxiEnableVersion8_2` | `Version8_3_5` | `DontUse` | `Interface.Общий` | `Style.Основной` | `Managed` |
| HelpDesk | `ManagedApplication` | `Taxi` | `Version8_3_10` | `Use` | пусто | пусто | `Managed` |
| УПП | `OrdinaryApplication` | `Version8_2` | `Version8_3_8` | `Use` | `Interface.Полный` | `Style.Основной` | `Managed` |
| УТ | `OrdinaryApplication` | `Version8_2` | `Version8_2_13` | `Use` | `Interface.Полный` | `Style.Основной` | `Automatic` |
| BAS Бухгалтерия | `ManagedApplication` | `Taxi` | `Version8_3_12` | `UseWithWarnings` | пусто | `Style.Основной` | `Managed` |

У всех пяти `ConfigurationExtensionCompatibilityMode=Version8_3_18` (подставляет выгружающая платформа, см. [§7.3](#73-configurationxml--properties)), `ScriptVariant=Russian`, `MainClientApplicationWindowMode=Normal`, `ObjectAutonumerationMode=NotAutoFree`, `SynchronousPlatformExtensionAndAddInCallUseMode=Use`. Пары `UseManagedFormInOrdinaryApplication`/`UseOrdinaryFormInManagedApplication`: `true`/`true` (УНФ, BAS Бухгалтерия), `true`/`false` (УПП), `false`/`false` (HelpDesk, УТ).

#### Идентификация и общие

| Свойство | Тип | Описание |
|----------|-----|----------|
| `Name` | `xs:string` | Имя конфигурации (идентификатор) |
| `Synonym` | `LocalString` | Отображаемое имя |
| `Comment` | `xs:string` | Комментарий |
| `NamePrefix` | `xs:string` | Префикс имён объектов |
| `Vendor` | `xs:string` | Поставщик |
| `Version` | `xs:string` | Версия конфигурации (напр. `3.0.181.31`) |
| `UpdateCatalogAddress` | `xs:string` | URL каталога обновлений |
| `BriefInformation` | `LocalString` | Краткая информация |
| `DetailedInformation` | `LocalString` | Подробная информация |
| `Copyright` | `LocalString` | Авторские права |
| `VendorInformationAddress` | `LocalString` | Адрес сайта поставщика |
| `ConfigurationInformationAddress` | `LocalString` | Адрес информации о конфигурации |

#### Режимы работы и совместимость

| Свойство | Тип | Описание |
|----------|-----|----------|
| `ConfigurationExtensionCompatibilityMode` | enum | Совместимость расширений (`Version8_3_24`, ...) |
| `DefaultRunMode` | enum | Режим запуска (`ManagedApplication` / `OrdinaryApplication` — обычное приложение 8.2) |
| `ScriptVariant` | enum | Язык скриптов (`Russian` / `English`) |
| `CompatibilityMode` | enum | Режим совместимости (`Version8_2_13`, `Version8_3_5` … `Version8_3_24`, ...) |
| `DataLockControlMode` | enum | Управление блокировками (`Managed` / `Automatic`) |
| `ObjectAutonumerationMode` | enum | Автонумерация (`NotAutoFree` / `AutoFree`) |
| `ModalityUseMode` | enum | Модальность (`DontUse` / `Use` / `UseWithWarnings`) |
| `SynchronousPlatformExtensionAndAddInCallUseMode` | enum | Синхр. вызовы (`DontUse` / `Use`) |
| `InterfaceCompatibilityMode` | enum | Совместимость интерфейса (`Taxi` / `TaxiEnableVersion8_2` / `Version8_2`; последнее — интерфейс 8.2 без Taxi, УПП и УТ в выгрузках 2.11) |
| `DatabaseTablespacesUseMode` | enum | Табличные пространства (`DontUse` / `Use`). Нет в `2.11` и `2.13`; появилось в 2.14–2.16 |
| `MainClientApplicationWindowMode` | enum | Режим окна (`Normal` / `Workplace` / `FullscreenWorkplace` / `Kiosk` / `EmbeddedWorkplace`) |

#### Назначение и использование

| Свойство | Тип | Описание |
|----------|-----|----------|
| `UsePurposes` | list | Назначения: `PlatformApplication`, `MobilePlatformApplication` |
| `DefaultRoles` | list | Роли по умолчанию: `<xr:Item xsi:type="xr:MDObjectRef">Role.XXX</xr:Item>` |
| `DefaultLanguage` | ref | Язык по умолчанию: `Language.Русский` |
| `IncludeHelpInContents` | `xs:boolean` | Включить справку в оглавление |
| `UseManagedFormInOrdinaryApplication` | `xs:boolean` | Управл. формы в обычном приложении |
| `UseOrdinaryFormInManagedApplication` | `xs:boolean` | Обычные формы в управл. приложении |
| `Content` | list | Состав конфигурации (обычно пуст — используется при расширениях) |
| `StandaloneConfigurationRestrictionRoles` | list | Роли ограничения автономной конфигурации |

#### Хранилища настроек

| Свойство | Тип | Описание |
|----------|-----|----------|
| `CommonSettingsStorage` | ref | Хранилище общих настроек |
| `ReportsUserSettingsStorage` | ref | Хранилище пользовательских настроек отчётов |
| `ReportsVariantsStorage` | ref | Хранилище вариантов отчётов (напр. `SettingsStorage.XXX`) |
| `FormDataSettingsStorage` | ref | Хранилище данных форм |
| `DynamicListsUserSettingsStorage` | ref | Хранилище настроек динамических списков |
| `URLExternalDataStorage` | ref | Хранилище внешних данных URL. Нет в `2.11`; в `2.13` уже есть |

#### Формы по умолчанию

| Свойство | Тип | Описание |
|----------|-----|----------|
| `DefaultReportForm` | ref | Форма отчёта по умолчанию (напр. `CommonForm.ФормаОтчета`) |
| `DefaultReportVariantForm` | ref | Форма варианта отчёта |
| `DefaultReportSettingsForm` | ref | Форма настроек отчёта |
| `DefaultReportAppearanceTemplate` | ref | Шаблон оформления отчёта. Нет в `2.11` и `2.13`; появилось в 2.14–2.16 |
| `DefaultDynamicListSettingsForm` | ref | Форма настроек динамического списка |
| `DefaultSearchForm` | ref | Форма поиска |
| `DefaultDataHistoryChangeHistoryForm` | ref | Форма истории изменений |
| `DefaultDataHistoryVersionDataForm` | ref | Форма данных версии |
| `DefaultDataHistoryVersionDifferencesForm` | ref | Форма различий версий |
| `DefaultCollaborationSystemUsersChoiceForm` | ref | Форма выбора пользователей |
| `DefaultConstantsForm` | ref | Форма констант |
| `DefaultInterface` | ref | Интерфейс 8.2 по умолчанию (устаревший): `Interface.X` или пусто, см. [§6.18](#618-interface--интерфейс-82) |
| `DefaultStyle` | ref | Стиль по умолчанию (устаревший): `Style.X` или пусто. В выгрузках 2.11 `Style.Основной` у четырёх из пяти, включая Taxi-конфигурацию BAS Бухгалтерия |

#### Полнотекстовый поиск

| Свойство | Тип | Описание |
|----------|-----|----------|
| `AdditionalFullTextSearchDictionaries` | `xs:string` | Дополнительные словари |

#### Мобильные настройки

| Свойство | Тип | Описание |
|----------|-----|----------|
| `RequiredMobileApplicationPermissions` | list | Обязательные разрешения |
| `UsedMobileApplicationFunctionalities` | list | Используемые функциональности (см. ниже) |
| `MobileApplicationURLs` | list | URL мобильного приложения |
| `AllowedIncomingShareRequestTypes` | list | Разрешённые типы входящих share-запросов. С `2.17`; в `2.11` нет |

**UsedMobileApplicationFunctionalities** — список из `app:functionality` с подэлементами `app:functionality` (имя) и `app:use` (boolean):

```xml
<UsedMobileApplicationFunctionalities>
  <app:functionality>
    <app:functionality>Biometrics</app:functionality>
    <app:use>true</app:use>
  </app:functionality>
  <!-- ... -->
</UsedMobileApplicationFunctionalities>
```

Известные функциональности: `Biometrics`, `Location`, `BackgroundLocation`, `BluetoothPrinters`, `WiFiPrinters`, `Contacts`, `Calendars`, `PushNotifications`, `LocalNotifications`, `InAppPurchases`, `PersonalComputerFileExchange`, `Ads`, `NumberDialing`, `CallProcessing`, `CallLog`, `AutoSendSMS`, `ReceiveSMS`, `SMSLog`, `Camera`, `Microphone`, `MusicLibrary`, `PictureAndVideoLibraries`, `AudioPlaybackAndVibration`, `BackgroundAudioPlaybackAndVibration`, `InstallPackages`, `OSBackup`, `ApplicationUsageStatistics`, `BarcodeScanning`, `BackgroundAudioRecording`, `AllFilesAccess`, `Videoconferences`, `NFC`, `DocumentScanning`, `SpeechToText`, `Geofences`, `IncomingShareRequests`, `AllIncomingShareRequestsTypesProcessing`, `TextToSpeech` (с `2.18`, см. [§7.2](#72-что-появилось-в-каждой-версии)).

Платформа пишет **все** известные ей функциональности в этом порядке, новые дописываются в конец: в `2.17` — 37 записей, в `2.18`+ — 38. В `2.11` — 28 записей, от `Biometrics` до `BarcodeScanning` включительно (проверено на выгрузках 2.11, во всех пяти одинаково); `BackgroundAudioRecording` и далее отсутствуют.

### 2.4. ChildObjects — состав конфигурации

Перечисляет все объекты метаданных, сгруппированные по типу. Имя XML-элемента = тип объекта, текстовое содержимое = имя объекта. Порядок типов фиксирован:

```xml
<ChildObjects>
  <Language>Русский</Language>
  <Subsystem>Администрирование</Subsystem>
  <Subsystem>Продажи</Subsystem>
  <StyleItem>АктуальнаяПодпискаЦвет</StyleItem>
  <!-- Style (ERP; в выгрузках 2.11 — у четырёх из пяти: УНФ, УПП, УТ, BAS Бухгалтерия) -->
  <CommonPicture>AppStore</CommonPicture>
  <!-- Interface (интерфейсы 8.2, см. §6.18; встречается в старых и переходных конфигурациях) -->
  <SessionParameter>АвторизованныйПользователь</SessionParameter>
  <Role>ПолныеПрава</Role>
  <CommonTemplate>fresh</CommonTemplate>
  <FilterCriterion>ДокументыПоВидуОплаты</FilterCriterion>
  <CommonModule>АвтоматическиеСкидки</CommonModule>
  <!-- Bot (Боты; платформа 8.3.18 и новее) -->
  <CommonAttribute>КомментарийЯзык1</CommonAttribute>
  <ExchangePlan>ОбновлениеИнформационнойБазы</ExchangePlan>
  <XDTOPackage>AgentScripts</XDTOPackage>
  <WebService>EnterpriseDataExchange_1_0_1_2</WebService>
  <HTTPService>RegApi</HTTPService>
  <WSReference>WSСборОтчетностиРосстата</WSReference>
  <EventSubscription>ВстраиваниеОбщихФорм</EventSubscription>
  <ScheduledJob>АвтоматическаяВыгрузкаЧеков</ScheduledJob>
  <SettingsStorage>БуферыОбменаНовостей</SettingsStorage>
  <FunctionalOption>ИспользоватьВалюту</FunctionalOption>
  <FunctionalOptionsParameter>Организация</FunctionalOptionsParameter>
  <DefinedType>ОписаниеТаблицОбъекта</DefinedType>
  <CommonCommand>АвтономнаяРабота</CommonCommand>
  <CommandGroup>Документы</CommandGroup>
  <Constant>АдресОбработкиОповещений</Constant>
  <CommonForm>ФормаОтчета</CommonForm>
  <Catalog>Банки</Catalog>
  <Document>АвансовыйОтчет</Document>
  <DocumentNumerator>ПерсонифицированныйУчет</DocumentNumerator>
  <Sequence>ДокументыОрганизаций</Sequence>
  <DocumentJournal>ЖурналДокументовЕГАИС</DocumentJournal>
  <Enum>АвтоОперацииСПодотчетником</Enum>
  <Report>АктСверки</Report>
  <DataProcessor>АвансовыйОтчет</DataProcessor>
  <InformationRegister>АвторизованныеПодключения</InformationRegister>
  <AccumulationRegister>ВозвратыТоваров</AccumulationRegister>
  <ChartOfCharacteristicTypes>ВидыСубконтоХозрасчетные</ChartOfCharacteristicTypes>
  <ChartOfAccounts>Хозрасчетный</ChartOfAccounts>
  <AccountingRegister>Хозрасчетный</AccountingRegister>
  <ChartOfCalculationTypes>Начисления</ChartOfCalculationTypes>
  <!-- CalculationRegister (только ERP и аналогичные) -->
  <BusinessProcess>Задание</BusinessProcess>
  <Task>ЗадачаИсполнителя</Task>
  <ExternalDataSource>ВнешниеДанные</ExternalDataSource>
  <IntegrationService>ОбменСообщениями</IntegrationService>
</ChildObjects>
```

#### Порядок типов в ChildObjects

| № | XML-элемент | Каталог | Описание |
|---|-------------|---------|----------|
| 1 | `Language` | `Languages/` | Языки |
| 2 | `Subsystem` | `Subsystems/` | Подсистемы |
| 3 | `StyleItem` | `StyleItems/` | Элементы стиля |
| 4 | `Style` | `Styles/` | Стили (устаревший тип; в выгрузках 2.11 — у четырёх из пяти, см. [§6.17](#617-style--стиль-устаревший)) |
| 5 | `CommonPicture` | `CommonPictures/` | Общие картинки |
| 6 | `Interface` | `Interfaces/` | Интерфейсы 8.2 (см. [§6.18](#618-interface--интерфейс-82)) |
| 7 | `SessionParameter` | `SessionParameters/` | Параметры сеанса |
| 8 | `Role` | `Roles/` | Роли |
| 9 | `CommonTemplate` | `CommonTemplates/` | Общие макеты |
| 10 | `FilterCriterion` | `FilterCriteria/` | Критерии отбора |
| 11 | `CommonModule` | `CommonModules/` | Общие модули |
| 12 | `CommonAttribute` | `CommonAttributes/` | Общие реквизиты |
| 13 | `ExchangePlan` | `ExchangePlans/` | Планы обмена |
| 14 | `XDTOPackage` | `XDTOPackages/` | XDTO-пакеты |
| 15 | `WebService` | `WebServices/` | Веб-сервисы |
| 16 | `HTTPService` | `HTTPServices/` | HTTP-сервисы |
| 17 | `WSReference` | `WSReferences/` | WS-ссылки |
| 18 | `EventSubscription` | `EventSubscriptions/` | Подписки на события |
| 19 | `ScheduledJob` | `ScheduledJobs/` | Регламентные задания |
| 20 | `SettingsStorage` | `SettingsStorages/` | Хранилища настроек |
| 21 | `FunctionalOption` | `FunctionalOptions/` | Функциональные опции |
| 22 | `FunctionalOptionsParameter` | `FunctionalOptionsParameters/` | Параметры ФО |
| 23 | `DefinedType` | `DefinedTypes/` | Определяемые типы |
| 24 | `Bot` | `Bots/` | Боты (платформа 8.3.18+) |
| 25 | `PaletteColor` | `PaletteColors/` | Цвета палитры (платформа 8.5+) |
| 26 | `CommonCommand` | `CommonCommands/` | Общие команды |
| 27 | `CommandGroup` | `CommandGroups/` | Группы команд |
| 28 | `Constant` | `Constants/` | Константы |
| 29 | `CommonForm` | `CommonForms/` | Общие формы |
| 30 | `Catalog` | `Catalogs/` | Справочники |
| 31 | `Document` | `Documents/` | Документы |
| 32 | `DocumentNumerator` | `DocumentNumerators/` | Нумераторы документов |
| 33 | `Sequence` | `Sequences/` | Последовательности |
| 34 | `DocumentJournal` | `DocumentJournals/` | Журналы документов |
| 35 | `Enum` | `Enums/` | Перечисления |
| 36 | `Report` | `Reports/` | Отчёты |
| 37 | `DataProcessor` | `DataProcessors/` | Обработки |
| 38 | `InformationRegister` | `InformationRegisters/` | Регистры сведений |
| 39 | `AccumulationRegister` | `AccumulationRegisters/` | Регистры накопления |
| 40 | `ChartOfCharacteristicTypes` | `ChartsOfCharacteristicTypes/` | Планы видов характеристик |
| 41 | `ChartOfAccounts` | `ChartsOfAccounts/` | Планы счетов |
| 42 | `AccountingRegister` | `AccountingRegisters/` | Регистры бухгалтерии |
| 43 | `ChartOfCalculationTypes` | `ChartsOfCalculationTypes/` | Планы видов расчёта |
| 44 | `CalculationRegister` | `CalculationRegisters/` | Регистры расчёта |
| 45 | `BusinessProcess` | `BusinessProcesses/` | Бизнес-процессы |
| 46 | `Task` | `Tasks/` | Задачи |
| 47 | `ExternalDataSource` | `ExternalDataSources/` | Внешние источники данных |
| 48 | `IntegrationService` | `IntegrationServices/` | Сервисы интеграции |

Типы, для которых нет объектов, в ChildObjects не записываются.

**Порядок объектов внутри типа не гарантирован.** В выгрузках `2.17`+ (upstream) объекты внутри типа отсортированы по имени. В выгрузках 2.11 сортировка неполная (проверено на выгрузках 2.11, соседние пары «по убыванию» без учёта регистра):

| Выгрузка | Нарушений порядка | Групп, где оно есть |
|---|---|---|
| BAS Бухгалтерия | 2 из 3705 пар | 2 из 40 (`CommonPicture`, `DataProcessor`) |
| УТ | 28 из 1379 | 13 из 30 |
| УПП | 123 из 3939 | 24 из 42 |
| HelpDesk | 141 из 976 | 18 из 31 |
| УНФ | 221 из 3615 | 24 из 38 |

Типичная картина — отсортированный блок объектов поставщика, за которым идут дописанные позже (`…Ячейки`, затем `Анд_Референции` в `Catalog` УНФ), а также сравнение без учёта регистра (`НДС` перед `НачалоРаботы32`). Парсер не должен опираться на порядок объектов внутри типа (бинарный поиск, «отсортированность» как признак целостности).

### 2.5. InternalInfo объектов — наборы GeneratedType

У каждого объекта метаданных в `<InternalInfo>` перечислены порождаемые платформой типы. Набор фиксирован для типа объекта: имя элемента — `<префикс>.<ИмяОбъекта>`, атрибут `category` — категория из таблицы. **Неполный набор платформа отвергает при загрузке**: «отсутствует один или более типов объекта <Тип>» (для заимствованных оболочек в расширениях — тоже).

Запись `префикс`/Категория; `…` в префиксе = имя типа объекта (`…Ref` у `ChartOfAccounts` читается `ChartOfAccountsRef`).

| Тип объекта | Префикс + категория (в порядке типовой выгрузки) |
|-------------|--------------------------------------------------|
| `Catalog` | `CatalogObject`/Object, `CatalogRef`/Ref, `CatalogSelection`/Selection, `CatalogList`/List, `CatalogManager`/Manager |
| `Document` | `DocumentObject`/Object, `DocumentRef`/Ref, `DocumentSelection`/Selection, `DocumentList`/List, `DocumentManager`/Manager |
| `Enum` | `EnumRef`/Ref, `EnumManager`/Manager, `EnumList`/List |
| `Constant` | `ConstantManager`/Manager, `ConstantValueManager`/ValueManager, `ConstantValueKey`/ValueKey |
| `Report` | `ReportObject`/Object, `ReportManager`/Manager |
| `DataProcessor` | `DataProcessorObject`/Object, `DataProcessorManager`/Manager |
| `ExchangePlan` | `ExchangePlanObject`/Object, `ExchangePlanRef`/Ref, `ExchangePlanSelection`/Selection, `ExchangePlanList`/List, `ExchangePlanManager`/Manager |
| `Task` | `TaskObject`/Object, `TaskRef`/Ref, `TaskSelection`/Selection, `TaskList`/List, `TaskManager`/Manager |
| `BusinessProcess` | `BusinessProcessObject`/Object, `BusinessProcessRef`/Ref, `BusinessProcessSelection`/Selection, `BusinessProcessList`/List, `BusinessProcessManager`/Manager, `BusinessProcessRoutePointRef`/RoutePointRef |
| `ChartOfCharacteristicTypes` | `ChartOfCharacteristicTypesObject`/Object, `…Ref`/Ref, `…Selection`/Selection, `…List`/List, `Characteristic`/Characteristic, `…Manager`/Manager |
| `ChartOfAccounts` | `ChartOfAccountsObject`/Object, `…Ref`/Ref, `…Selection`/Selection, `…List`/List, `…Manager`/Manager, `…ExtDimensionTypes`/ExtDimensionTypes, `…ExtDimensionTypesRow`/ExtDimensionTypesRow |
| `ChartOfCalculationTypes` | `ChartOfCalculationTypesObject`/Object, `…Ref`/Ref, `…Selection`/Selection, `…List`/List, `…Manager`/Manager, `DisplacingCalculationTypes`/DisplacingCalculationTypes, `DisplacingCalculationTypesRow`/DisplacingCalculationTypesRow, `BaseCalculationTypes`/BaseCalculationTypes, `BaseCalculationTypesRow`/BaseCalculationTypesRow, `LeadingCalculationTypes`/LeadingCalculationTypes, `LeadingCalculationTypesRow`/LeadingCalculationTypesRow |
| `InformationRegister` | `InformationRegisterRecord`/Record, `…Manager`/Manager, `…Selection`/Selection, `…List`/List, `…RecordSet`/RecordSet, `…RecordKey`/RecordKey, `…RecordManager`/RecordManager |
| `AccumulationRegister` | `AccumulationRegisterRecord`/Record, `…Manager`/Manager, `…Selection`/Selection, `…List`/List, `…RecordSet`/RecordSet, `…RecordKey`/RecordKey |
| `AccountingRegister` | `AccountingRegisterRecord`/Record, `AccountingRegisterExtDimensions`/ExtDimensions, `…Manager`/Manager, `…Selection`/Selection, `…List`/List, `…RecordSet`/RecordSet, `…RecordKey`/RecordKey |
| `CalculationRegister` | `CalculationRegisterRecord`/Record, `…Manager`/Manager, `…Selection`/Selection, `…List`/List, `…RecordSet`/RecordSet, `…RecordKey`/RecordKey, `RecalculationsManager`/Recalcs |
| `DocumentJournal` | `DocumentJournalSelection`/Selection, `DocumentJournalList`/List, `DocumentJournalManager`/Manager |
| `Sequence` | `SequenceRecord`/Record, `SequenceManager`/Manager, `SequenceRecordSet`/RecordSet |
| `FilterCriterion` | `FilterCriterionManager`/Manager, `FilterCriterionList`/List |
| `SettingsStorage` | `SettingsStorageManager`/Manager |
| `IntegrationService` | `IntegrationServiceManager`/Manager |
| `WSReference` | `WSReferenceManager`/Manager |
| `DefinedType` | `DefinedType`/DefinedType |
| `ExternalDataSource` | `ExternalDataSourceManager`/Manager, `ExternalDataSourceTablesManager`/TablesManager, `ExternalDataSourceCubesManager`/CubesManager |
| `Table` | `ExternalDataSourceTableManager`/Manager, `ExternalDataSourceTableObject`/Object, `ExternalDataSourceTableRef`/Ref, `ExternalDataSourceTableList`/List, `ExternalDataSourceTableRecord`/Record, `ExternalDataSourceTableRecordSet`/RecordSet, `ExternalDataSourceTableRecordKey`/RecordKey, `ExternalDataSourceTableRecordManager`/RecordManager |

`Table` — корневой элемент файла таблицы внешнего источника (`ExternalDataSources/<Источник>/Tables/<Имя>.xml`),
подчинённый объект со своим `<InternalInfo>` в отдельном файле. Не единственный: так же устроен перерасчёт
регистра расчёта `Recalculation` (`CalculationRegisters/<Регистр>/Recalculations/<Имя>.xml`, типы
`RecalculationRecord`/`RecalculationManager`/`RecalculationRecordSet` с трёхчастным именем, см.
[1c-config-objects-spec.md § 9.8](1c-config-objects-spec.md) — проверено на выгрузках 2.11). Имя элемента у `Table`
**трёхчастное**: `<префикс>.<ИмяИсточника>.<ИмяТаблицы>` (например
`ExternalDataSourceTableRef.PG.eds_public_products`), поэтому навыки-эмиттеры строят его инлайном,
а не из карты «вид → набор». У `<Field>` и `<Function>` блока `InternalInfo` нет — только атрибут `uuid`.

Табличные части объектов несут собственную пару в своём `<InternalInfo>`: `<Тип>TabularSection.<Объект>.<ТЧ>`/TabularSection и `<Тип>TabularSectionRow.<Объект>.<ТЧ>`/TabularSectionRow.

Без `<InternalInfo>`/`GeneratedType` идут `CommonModule`, `ScheduledJob`, `EventSubscription` и прочие объекты без порождаемых типов.

Порядок в таблице — как в типовых выгрузках; на загрузку он не влияет (проверено вставкой `Characteristic` в середину набора заимствованного плана видов характеристик), значим именно состав.

---

## 3. ConfigDumpInfo.xml — служебный файл выгрузки

Содержит информацию о версиях всех объектов конфигурации. Используется платформой для определения изменений при загрузке.

### 3.1. Общая структура

```xml
<?xml version="1.0" encoding="UTF-8"?>
<ConfigDumpInfo xmlns="http://v8.1c.ru/8.3/xcf/dumpinfo"
    xmlns:xen="http://v8.1c.ru/8.3/xcf/enums"
    xmlns:xs="http://www.w3.org/2001/XMLSchema"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    format="Hierarchical" version="2.17">
  <ConfigVersions>
    <Metadata name="..." id="..." configVersion="...">
      <Metadata name="..." id="..."/>
      ...
    </Metadata>
    ...
  </ConfigVersions>
</ConfigDumpInfo>
```

### 3.2. Атрибуты корневого элемента

| Атрибут | Описание |
|---------|----------|
| `format` | Формат выгрузки (`Hierarchical`) |
| `version` | Версия формата (`2.11` … `2.21`) — совпадает с Configuration.xml |

### 3.3. Структура записей Metadata

Каждый `<Metadata>` описывает один объект или его компоненту:

| Атрибут | Описание |
|---------|----------|
| `name` | Полное имя в dot-нотации (напр. `Catalog.Банки.Attribute.Код`) |
| `id` | UUID объекта; у записей файлов-частей (модули, форма, справка, макет, предопределённые…) — UUID владельца + суффикс `.<hex>` |
| `configVersion` | Хеш версии (32 hex-символа + `00000000`), только у записей с файлами |

**Правила:**
- Корневой объект содержит вложенные `<Metadata>` для реквизитов, измерений, ресурсов (без `configVersion`, т.к. они не имеют отдельных файлов)
- Формы, модули, справка — отдельные `<Metadata>` верхнего уровня с `configVersion`
- Суффикс id зависит от пары **«класс владельца + вид файла»**, а не только от вида файла: например, `ManagerModule` — `.2` у документа, `.3` у справочника, `.7` у регистра бухгалтерии, `.16` у ПВХ. Универсальной нумерации нет — см. таблицу ниже.
- Суффикс — **шестнадцатеричная строка**, не десятичное число: встречаются `.a`, `.b`, `.c`, `.1c`. Регулярное выражение `\.\d+` для отделения суффикса **неверно** (на выгрузке BAS Бухгалтерии даёт 78 ложных отказов). Отделять так: первые 36 символов — UUID, после точки — суффикс `[0-9a-f]+`. Суффикс трактовать как непрозрачный ключ, не переводить в число.
- UUID перед суффиксом — UUID владельца (тот же `id`, что у записи объекта `Catalog.X`, формы `….Form.Y` и т.д.). Исключение — записи `Configuration.<Имя>.*`: у них база — `ObjectId` первого `xr:ContainedObject` из `InternalInfo` конфигурации (ClassId `9cd510cd-abfc-11d4-9434-004095e12fc7`), а не `uuid` элемента `<Configuration>`.

**Суффиксы id по классу и виду файла** (проверено на выгрузках 2.11: таблица одинакова во всех пяти; в ячейке — вид файла и суффикс):

| Класс владельца | Суффиксы |
|---|---|
| Форма (`<Владелец>.Form.<N>`, в т.ч. у `ExternalDataSource.*.Table.*`) | `Form` `.0`, `Help` `.1` |
| Макет (`<Владелец>.Template.<N>`) | `Template` `.0` |
| Команда (`<Владелец>.Command.<N>`) | `CommandModule` `.2` |
| `Catalog` | `ObjectModule` `.0`, `Help` `.1`, `ManagerModule` `.3`, `Predefined` **`.1c`** |
| `Document` | `ObjectModule` `.0`, `Help` `.1`, `ManagerModule` `.2` |
| `Report`, `DataProcessor` | `ObjectModule` `.0`, `Help` `.1`, `ManagerModule` `.2` |
| `ExchangePlan` | `Help` `.0`, `Content` `.1`, `ObjectModule` `.2`, `ManagerModule` `.3` |
| `ChartOfAccounts` | `Help` `.5`, `Predefined` `.9`, `ObjectModule` `.14`, `ManagerModule` `.15` |
| `ChartOfCharacteristicTypes` | `Help` `.5`, `Predefined` `.7`, `ObjectModule` `.15`, `ManagerModule` `.16` |
| `ChartOfCalculationTypes` | `ObjectModule` `.0`, `Help` `.1`, `Predefined` `.2`, `ManagerModule` `.3` |
| `InformationRegister` | `Help` `.0`, `RecordSetModule` `.1`, `ManagerModule` `.2` |
| `AccumulationRegister` | `Help` `.0`, `RecordSetModule` `.1`, `ManagerModule` `.2`, `Aggregates` `.3` |
| `AccountingRegister` | `Help` `.5`, `RecordSetModule` `.6`, `ManagerModule` `.7` |
| `CalculationRegister` | `Help` `.0`, `RecordSetModule` `.1`, `ManagerModule` `.2` |
| `BusinessProcess` | `Help` `.5`, `ObjectModule` `.6`, `Flowchart` `.7`, `ManagerModule` `.8` |
| `Task` | `Help` `.5`, `ObjectModule` `.6`, `ManagerModule` `.7` |
| `DocumentJournal` | `Help` `.0`, `ManagerModule` `.1` |
| `Enum`, `FilterCriterion` | `ManagerModule` `.0` |
| `SettingsStorage` | `ManagerModule` `.8` |
| `Sequence` | `RecordSetModule` `.0` |
| `Constant` | `ValueManagerModule` `.0` |
| `Subsystem` (любой вложенности) | `Help` `.0`, `CommandInterface` `.1` |
| `CommonForm` | `Form` `.0`, `Help` `.1` |
| `CommonCommand` | `CommandModule` `.2` |
| `CommonModule` (`Module`), `CommonPicture` (`Picture`), `CommonTemplate` (`Template`), `HTTPService`/`WebService` (`Module`), `XDTOPackage` (`Package`), `Role` (`Rights`), `ScheduledJob` (`Schedule`), `Style` (`Style`), `Interface` (`Interface`) | `.0` |
| `Configuration` | `OrdinaryApplicationModule` `.0`, `Logo` `.1`, `Splash` `.2`, `Help` `.3`, `ParentConfigurations` `.4`, `ExternalConnectionModule` `.5`, `ManagedApplicationModule` `.6`, `SessionModule` `.7`, `HomePageWorkArea` `.8`, `MainSectionCommandInterface` `.9`, `CommandInterface` **`.a`**, `ClientApplicationInterface` **`.b`**, `MainSectionPicture` **`.c`** |

Записи без суффикса (собственный UUID, с `configVersion`): сам объект, форма/макет/команда как объект, `CalculationRegister.X.Recalculation.Y` (с вложенными `….Dimension.Z`). Набор записей зависит от наличия файлов: нет модуля — нет записи (например, `Configuration.*.Logo`/`Help` есть не во всех выгрузках, `ClientApplicationInterface`/`MainSectionPicture` — только у конфигураций Taxi).

```xml
<!-- Записи частей конфигурации (УНФ, 2.11): база — ObjectId из InternalInfo, суффиксы шестнадцатеричные -->
<Metadata name="Configuration.УправлениеНебольшойФирмой.CommandInterface" id="dc6d7646-10e5-41e7-9723-e450f206df84.a" configVersion="0364..."/>
<Metadata name="Configuration.УправлениеНебольшойФирмой.MainSectionPicture" id="dc6d7646-10e5-41e7-9723-e450f206df84.c" configVersion="65d3..."/>
<!-- Предопределённые справочника -->
<Metadata name="Catalog.Анд_ВидыОверов.Predefined" id="807fde01-ae72-482c-958d-ad5110c83ccb.1c" configVersion="f634..."/>
```

```xml
<!-- Объект с вложенными реквизитами -->
<Metadata name="AccountingRegister.Хозрасчетный" id="7b248429-..." configVersion="eda4...">
  <Metadata name="AccountingRegister.Хозрасчетный.Attribute.Содержание" id="17c87c43-..."/>
  <Metadata name="AccountingRegister.Хозрасчетный.Resource.Сумма" id="3656a8da-..."/>
  <Metadata name="AccountingRegister.Хозрасчетный.Dimension.Организация" id="4d42e16e-..."/>
</Metadata>
<!-- Форма — отдельная запись -->
<Metadata name="AccountingRegister.Хозрасчетный.Form.ФормаСписка" id="5a682c7f-..." configVersion="1362..."/>
<Metadata name="AccountingRegister.Хозрасчетный.Form.ФормаСписка.Form" id="5a682c7f-....0" configVersion="e384..."/>
<!-- Модули — отдельные записи -->
<Metadata name="AccountingRegister.Хозрасчетный.ManagerModule" id="7b248429-....7" configVersion="0387..."/>
```

---

## 4. Ext/ — корневой каталог конфигурации

Каталог `Ext/` содержит файлы, относящиеся к конфигурации в целом (не к отдельным объектам). **Ни один файл не обязателен**: набор зависит от вида приложения и от того, что заполнено в конфигурации. Состав в выгрузках 2.11 (проверено на выгрузках 2.11; «+» — есть):

| Файл / каталог | УНФ | HelpDesk | УПП | УТ | BAS Бух. | Запись `ConfigDumpInfo` |
|---|---|---|---|---|---|---|
| `OrdinaryApplicationModule.bsl` | + | + | + | + | + | `.0` |
| `ManagedApplicationModule.bsl` | + | + | + | — | + | `.6` |
| `SessionModule.bsl` | + | + | + | + | + | `.7` |
| `ExternalConnectionModule.bsl` | + | — | + | + | + | `.5` |
| `CommandInterface.xml` | + | + | + | — | + | `.a` |
| `MainSectionCommandInterface.xml` | + | + | + | — | + | `.9` |
| `HomePageWorkArea.xml` | + | + | + | — | + | `.8` |
| `ClientApplicationInterface.xml` | + | + | — | — | + | `.b` |
| `MainSectionPicture.xml` + `MainSectionPicture/Picture.png` | + | + | — | — | + | `.c` |
| `Splash.xml` + `Splash/Picture.*` | `.png` | `.png` | `.bmp` | `.bmp` | `.png` | `.2` |
| `Logo.xml` + `Logo/Picture.*` | `.jpg` | `.bmp` | — | — | — | `.1` |
| `Help.xml` + `Help/<язык>.html` | + | — | + | + | — | `.3` |
| `ParentConfigurations.bin` | + | + (16 байт) | + | + | + | `.4` |
| `ParentConfigurations/<Имя>.cf` | + | — | + | + | + | нет записи |

Обычное приложение 8.2 (УТ: `DefaultRunMode=OrdinaryApplication`, `InterfaceCompatibilityMode=Version8_2`) не имеет ни командного интерфейса, ни начальной страницы, ни `ManagedApplicationModule.bsl`; УПП (тоже `Version8_2`) их имеет, но без `ClientApplicationInterface` и `MainSectionPicture` — эти два файла есть только при `Taxi`/`TaxiEnableVersion8_2`.

### 4.1. Модули (BSL)

| Файл | Описание |
|------|----------|
| `ManagedApplicationModule.bsl` | Модуль управляемого приложения |
| `OrdinaryApplicationModule.bsl` | Модуль обычного приложения |
| `SessionModule.bsl` | Модуль сеанса |
| `ExternalConnectionModule.bsl` | Модуль внешнего соединения |

Все модули — текстовые файлы в кодировке UTF-8 с BOM, содержащие код на языке 1С (BSL).

### 4.2. Командный интерфейс

| Файл | Описание |
|------|----------|
| `CommandInterface.xml` | Корневой командный интерфейс (порядок подсистем, видимость) |
| `MainSectionCommandInterface.xml` | Командный интерфейс главного раздела |
| `ClientApplicationInterface.xml` | Интерфейс клиентского приложения (расположение панелей) |

**CommandInterface.xml** — описывает видимость разделов (подсистем верхнего уровня) по ролям и их порядок для главного окна. Дочерние элементы в фиксированном порядке: `SubsystemsVisibility` (опционально) → `SubsystemsOrder`:

```xml
<CommandInterface xmlns="http://v8.1c.ru/8.3/xcf/extrnprops" ... version="2.17">
  <SubsystemsVisibility>
    <Subsystem name="Subsystem.АдминистрированиеСервиса">
      <Visibility>
        <xr:Common>true</xr:Common>
        <xr:Value name="Role.ЧтениеДанныхБухгалтерии">false</xr:Value>
        <xr:Value name="5b609654-1fe4-434b-85f2-f20ba7168a93">false</xr:Value>
        ...
      </Visibility>
    </Subsystem>
  </SubsystemsVisibility>
  <SubsystemsOrder>
    <Subsystem>Subsystem.Руководителю</Subsystem>
    <Subsystem>Subsystem.БанкИКасса</Subsystem>
    ...
  </SubsystemsOrder>
</CommandInterface>
```

- `SubsystemsVisibility/Subsystem@name` — ссылка `Subsystem.X`; `Visibility` — `xr:Common` (видимость по умолчанию) и `xr:Value name="Role.X"` (переопределение для роли), формат тот же, что у `CommandsVisibility` подсистем.
- `xr:Value@name` бывает **голым UUID** вместо `Role.X` — ссылка на удалённую роль (BAS Бухгалтерия: 14 из 74 значений в `CommandInterface.xml`, ещё 3 в `Visibility` у `HomePageWorkArea.xml`; эти UUID больше нигде в выгрузке не встречаются). Парсер должен принимать `name` = `Role.X` | UUID.
- Проверено на выгрузках 2.11: `SubsystemsVisibility` + `SubsystemsOrder` — УНФ, HelpDesk, BAS Бухгалтерия; только `SubsystemsOrder` — УПП; в УТ (обычное приложение, интерфейс 8.2) файла `Ext/CommandInterface.xml` нет совсем.

Подробнее: [1c-subsystem-spec.md § 4](1c-subsystem-spec.md#4-формат-командного-интерфейса-commandinterfacexml).

**ClientApplicationInterface.xml** — расположение панелей рабочего пространства Taxi.

Структура: четыре стороны (`top`, `left`, `right`, `bottom`), внутри каждой произвольная комбинация `<panel>` и `<group>`. Список объявленных панелей — `<panelDef>` на верхнем уровне.

```xml
<ClientApplicationInterface xmlns="http://v8.1c.ru/8.2/managed-application/core" ... xsi:type="InterfaceLayouter">
  <top>
    <panel id="<arbitrary-uuid>"><uuid>cbab57f2-a0f3-4f0a-89ea-4cb19570ab75</uuid></panel>
  </top>
  <left>
    <panel id="<arbitrary-uuid>"><uuid>b553047f-c9aa-4157-978d-448ecad24248</uuid></panel>
  </left>
  <right>
    <group id="<arbitrary-uuid>">
      <group><panel id="..."><uuid>13322b22-...</uuid></panel></group>
      <group><panel id="..."><uuid>c933ac92-...</uuid></panel></group>
    </group>
  </right>
  <panelDef id="b553047f-c9aa-4157-978d-448ecad24248"/>
  <panelDef id="cbab57f2-a0f3-4f0a-89ea-4cb19570ab75"/>
  <panelDef id="13322b22-3960-4d68-93a6-fe2dd7f28ca3"/>
  <panelDef id="c933ac92-92cd-459d-81cc-e0c8a83ced99"/>
  <panelDef id="b2735bd3-d822-4430-ba59-c9e869693b24"/>
</ClientApplicationInterface>
```

**UUID платформенных панелей** (фиксированные константы во всех конфигурациях):

| UUID | Панель |
|------|--------|
| `cbab57f2-a0f3-4f0a-89ea-4cb19570ab75` | Панель открытых |
| `b553047f-c9aa-4157-978d-448ecad24248` | Панель разделов |
| `13322b22-3960-4d68-93a6-fe2dd7f28ca3` | Панель избранного |
| `c933ac92-92cd-459d-81cc-e0c8a83ced99` | Панель истории |
| `b2735bd3-d822-4430-ba59-c9e869693b24` | Панель функций текущего раздела |

**Семантика контейнеров:**
- Несколько прямых child-узлов внутри `<top>`/`<left>`/`<right>`/`<bottom>` располагаются **рядом** друг с другом (отдельные слоты на стороне).
- `<group id="...">` — контейнер-«ячейка»: вложенные `<panel>`/`<group>` располагаются **друг под другом** (стек).
- Атрибут `id` у `<group>` и `<panel>` — произвольный uuid экземпляра (Конфигуратор генерирует свой при сохранении). Привязка к платформенной панели — только через `<uuid>` внутри `<panel>`.
- `<panelDef id="...">` объявляет, что панель доступна пользователю. Если панель не размещена в `top/left/right/bottom`, она остаётся скрытой, но доступна через «Вид → Настройка панелей».

**Дефолтная раскладка** (как в типовых ERP/БП ≥ 8.3.24): «Панель открытых» в `top`, «Панель разделов» в `left`; «Функций», «Избранного», «История» — только в `panelDef`, по умолчанию не размещены.

> Замечание: в типовых конфигурациях встречается также `<panelDef id="8e10648b-...87de33778d95"/>` — наследие от старых версий платформы. В новых конфигурациях с нуля Конфигуратор её не создаёт; не закладывайте на неё логику.

**Выгрузки 2.11** (проверено на выгрузках 2.11: УНФ, HelpDesk, BAS Бухгалтерия; в УПП и УТ файла нет):
- Штампа `version` у корня нет; корень всегда `xsi:type="InterfaceLayouter"`.
- `panelDef` всегда пять (`b553047f`, `13322b22`, `c933ac92`, `cbab57f2`, `b2735bd3` — в этом порядке).
- `8e10648b-f52d-4ec2-b4dd-87de33778d95` встречается как размещённая панель (`<panel><uuid>8e10648b-…</uuid></panel>` внутри `group`: УНФ — в `left`, BAS Бухгалтерия — в `top`), но в `panelDef` не объявлена. Название этой панели по выгрузкам не установить.
- Внутри `panel` после `uuid` может идти `<height>1</height>` (панель открытых в УНФ и BAS Бухгалтерии).
- `panelDef` может иметь дочерний `<spr>Picture</spr>` (HelpDesk, у панели разделов `b553047f`) — по-видимому, вид отображения панели; других значений не встречено.

```xml
<top><panel id="7330cf4a-…"><uuid>b553047f-c9aa-4157-978d-448ecad24248</uuid></panel></top>
<panelDef id="b553047f-c9aa-4157-978d-448ecad24248"><spr>Picture</spr></panelDef>
<panelDef id="13322b22-3960-4d68-93a6-fe2dd7f28ca3"/>
```

### 4.3. Начальная страница

| Файл | Описание |
|------|----------|
| `HomePageWorkArea.xml` | Рабочая область начальной страницы |

```xml
<HomePageWorkArea xmlns="http://v8.1c.ru/8.3/xcf/extrnprops" ... version="2.17">
  <WorkingAreaTemplate>TwoColumnsVariableWidth</WorkingAreaTemplate>
  <LeftColumn>
    <Item>
      <Form>CommonForm.НачалоРаботы</Form>
      <Height>100</Height>
      <Visibility>
        <xr:Common>true</xr:Common>
        <xr:Value name="Role.ОператорОтправки...">false</xr:Value>
      </Visibility>
    </Item>
    ...
  </LeftColumn>
  <RightColumn>...</RightColumn>
</HomePageWorkArea>
```

Шаблон рабочей области: `TwoColumnsVariableWidth`, `OneColumn` и др. Контейнер колонок зависит от шаблона: `TwoColumns*` — `LeftColumn` + `RightColumn`, `OneColumn` — единственный `<Column>`:

```xml
<HomePageWorkArea xmlns="http://v8.1c.ru/8.3/xcf/extrnprops" ... version="2.11">
  <WorkingAreaTemplate>OneColumn</WorkingAreaTemplate>
  <Column>
    <Item>
      <Form>CommonForm.ФормаПередНачаломРаботыССистемой</Form>
      <Height>10</Height>
      <Visibility>
        <xr:Common>false</xr:Common>
        <xr:Value name="Role.АдминистраторСистемы">true</xr:Value>  <!-- из другого Item того же файла -->
      </Visibility>
    </Item>
  </Column>
</HomePageWorkArea>
```

- `Item` — всегда `Form` → `Height` → `Visibility`. `Form` — ссылка на общую форму или форму объекта (`DocumentJournal.ДокументыПоПродажам.Form.ФормаСписка`).
- `Height` — целое число, относительная высота элемента в колонке (не пиксели). Наблюдаемые значения: `4`, `5`, `10`, `15`, `19`, `30`, `100`; чаще всего `10`.
- `Visibility` — формат как в `CommandInterface.xml`: `xr:Common` + необязательные `xr:Value name="Role.X"` (`name` бывает голым UUID удалённой роли, см. [§4.2](#42-командный-интерфейс)).

Проверено на выгрузках 2.11: `OneColumn` + `Column` — УНФ (34 формы, 1498 `xr:Value`), УПП (56 форм); `TwoColumnsVariableWidth` + `LeftColumn`/`RightColumn` — HelpDesk (11), BAS Бухгалтерия (9). В УТ файла нет.

### 4.4. Картинки

| Файл | Описание |
|------|----------|
| `Splash.xml` + `Splash/Picture.<ext>` | Заставка при запуске |
| `MainSectionPicture.xml` + `MainSectionPicture/Picture.<ext>` | Картинка главного раздела (только Taxi) |
| `Logo.xml` + `Logo/Picture.<ext>` | Логотип конфигурации |

Формат XML-описания картинки:

```xml
<ExtPicture xmlns="http://v8.1c.ru/8.3/xcf/extrnprops" ... version="2.17">
  <Picture>
    <xr:Abs>Picture.png</xr:Abs>
    <xr:LoadTransparent>false</xr:LoadTransparent>
  </Picture>
</ExtPicture>
```

- `xr:Abs` — имя файла картинки в одноимённом подкаталоге; **формат определяется только расширением**. В upstream пример `MainSectionPicture/Picture.svg`; в выгрузках 2.11 — `MainSectionPicture/Picture.png` (все три Taxi-конфигурации, 1049 байт), `Splash/Picture.png` или `.bmp` (УПП, УТ), `Logo/Picture.jpg` (УНФ) или `.bmp` (HelpDesk).
- `xr:TransparentPixel x="…" y="…"` — необязательный элемент после `xr:LoadTransparent`: координаты пикселя, цвет которого считается прозрачным. В выгрузках 2.11 он есть ровно тогда, когда `LoadTransparent=true` (корневые картинки и все 2523 общие картинки пяти выгрузок):

```xml
<ExtPicture xmlns="http://v8.1c.ru/8.3/xcf/extrnprops" ... version="2.11">
  <Picture>
    <xr:Abs>Picture.jpg</xr:Abs>
    <xr:LoadTransparent>true</xr:LoadTransparent>
    <xr:TransparentPixel x="111" y="113"/>
  </Picture>
</ExtPicture>
```

(`Ext/Logo.xml` УНФ; проверено на выгрузках 2.11.) Тот же корень `ExtPicture` и та же структура — у `CommonPictures/<Имя>/Ext/Picture.xml`, см. [§6.1](#61-commonpicture--общая-картинка).

### 4.4a. Справка конфигурации (Help)

`Ext/Help.xml` + `Ext/Help/<язык>.html` — справка по конфигурации в целом (запись `ConfigDumpInfo` `Configuration.<Имя>.Help`, суффикс `.3`). Формат тот же, что у справки объектов и форм ([1c-help-spec.md](1c-help-spec.md)):

```xml
<Help xmlns="http://v8.1c.ru/8.3/xcf/extrnprops" xmlns:xs="..." xmlns:xsi="..." version="2.11">
	<Page>ru</Page>
</Help>
```

`Page` — код языка; рядом лежит `Help/ru.html` (HTML с BOM, ссылки на стили `v8help://service_book/service_style`). Проверено на выгрузках 2.11: УНФ, УПП, УТ — одна страница `ru`; в HelpDesk и BAS Бухгалтерии справки конфигурации нет.

### 4.5. Бинарные файлы

| Файл | Описание |
|------|----------|
| `ParentConfigurations.bin` | Состояние поддержки: конфигурации поставщика + пообъектные правила. Формат: [1c-support-state-spec.md](1c-support-state-spec.md) |
| `ParentConfigurations/<Имя>.cf` | Файл конфигурации поставщика (бинарный `.cf`, десятки–сотни МБ), по одному на поставщика; имя = имя конфигурации поставщика из блока `ParentConfigurations.bin`. Записи в `ConfigDumpInfo.xml` нет. Подробнее — [1c-support-state-spec.md § 1](1c-support-state-spec.md#1-где-лежит-и-когда-есть) |
| `MobileClientSignature.bin` | Подпись мобильного клиента |

Проверено на выгрузках 2.11: `ParentConfigurations/УправлениеНебольшойФирмой.cf` (174 МБ), `УправлениеПроизводственнымПредприятиемДляУкраины.cf` (176 МБ), `УправлениеТорговлейДляУкраины.cf` (59 МБ), `BASБухгалтерия.cf` (71 МБ) — имя файла совпадает с полем `"имя"` блока поставщика в `ParentConfigurations.bin`. У HelpDesk (поддержка снята, `bin` 16 байт) каталога нет. Парсеру метаданных `.cf` не нужен; его стоит пропускать при обходе выгрузки (размер).

---

## 5. Языки (Languages)

Языки — простейший тип объекта конфигурации. Каталог `Languages/`, один XML-файл на язык.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses" ... version="2.17">
  <Language uuid="db4a9ccb-9ef5-4b3c-8577-b6fe5db1b62e">
    <Properties>
      <Name>Русский</Name>
      <Synonym>
        <v8:item>
          <v8:lang>ru</v8:lang>
          <v8:content>Русский</v8:content>
        </v8:item>
      </Synonym>
      <Comment/>
      <LanguageCode>ru</LanguageCode>
    </Properties>
  </Language>
</MetaDataObject>
```

| Свойство | Описание |
|----------|----------|
| `Name` | Имя (идентификатор) |
| `Synonym` | Отображаемое имя |
| `Comment` | Комментарий |
| `LanguageCode` | Код языка (`ru`, `en`, и т.д.) |

Язык, указанный в `Properties.DefaultLanguage` конфигурации как `Language.Русский`, является основным.

---

## 6. Дополнительные типы объектов

Ниже описаны типы, не покрытые в [1c-config-objects-spec.md](1c-config-objects-spec.md). Все объекты следуют стандартной структуре `MetaDataObject / <Type> / Properties` с обязательными `Name`, `Synonym`, `Comment`.

### 6.1. CommonPicture — общая картинка

Каталог: `CommonPictures/`. Файлы: `<Имя>.xml` + `<Имя>/Ext/Picture/` (файлы картинок).

```xml
<CommonPicture uuid="...">
  <Properties>
    <Name>AppStore</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <AvailabilityForChoice>false</AvailabilityForChoice>
    <AvailabilityForAppearance>false</AvailabilityForAppearance>
  </Properties>
</CommonPicture>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `AvailabilityForChoice` | `xs:boolean` | Доступность для выбора в интерфейсе |
| `AvailabilityForAppearance` | `xs:boolean` | Доступность для оформления |

Порядок свойств — `Name Synonym Comment AvailabilityForChoice AvailabilityForAppearance` (проверено на выгрузках 2.11: 2523 картинки, без исключений).

**Файлы картинки.** Рядом с метаданными всегда лежит дескриптор `<Имя>/Ext/Picture.xml` (корень `ExtPicture`, пространство `http://v8.1c.ru/8.3/xcf/extrnprops`, та же структура, что у `Ext/Splash.xml`, см. [§4.4](#44-картинки)) и сам файл `<Имя>/Ext/Picture/<xr:Abs>`:

```xml
<ExtPicture xmlns="http://v8.1c.ru/8.3/xcf/extrnprops" ... version="2.11">
	<Picture>
		<xr:Abs>Picture.bmp</xr:Abs>
		<xr:LoadTransparent>true</xr:LoadTransparent>
		<xr:TransparentPixel x="0" y="8"/>
	</Picture>
</ExtPicture>
```

(`CommonPictures/ABC_АнализПродаж/Ext/Picture.xml`, УТ.) Тип картинки определяется **только расширением в `xr:Abs`** (запись `ConfigDumpInfo` — `CommonPicture.X.Picture`, суффикс `.0`). Распределение в выгрузках 2.11:

| Выгрузка | Всего | `.png` | `.bmp` | `.gif` | `.ico` | `.jpg` | `.zip` | прочее | `TransparentPixel` |
|---|---|---|---|---|---|---|---|---|---|
| УНФ | 522 | 511 | 3 | 7 | 1 | — | — | — | 14 |
| HelpDesk | 271 | 244 | 16 | 10 | 1 | — | — | — | 19 |
| УПП | 714 | 169 | 512 | 13 | 11 | 8 | — | `.tif` 1 | 474 |
| УТ | 338 | 4 | 267 | 19 | 48 | — | — | — | 235 |
| BAS Бухгалтерия | 678 | 185 | 200 | 12 | 29 | 7 | 245 | — | 201 |

**Адаптивная картинка `.zip`** (только BAS Бухгалтерия, 245 из 678): `xr:Abs` = `Picture.zip`, в архиве — `manifest.xml` (517–1403 байта) и растровые варианты под масштабы экрана 85–400 %. Состав архивов (по `namelist`, без распаковки):

| Архивов | Состав |
|---|---|
| 230 | `85.png 100.png 125.png 150.png 175.png 200.png 300.png 400.png Picture.png manifest.xml` |
| 6 | то же в `.gif` (+ `Picture.gif`) |
| 5 | восемь масштабов `.png` без `Picture.png` |
| 1 | `RegECS_85.png` … `RegECS_400.png` (имена с префиксом) |
| 3 | однобуквенные варианты `a a1 b h l l1 m u x` (`.gif`/`.png`); их назначение без разбора `manifest.xml` не установлено |

Сжатие записей — Deflate (2398) или Stored (45). Сопоставление «файл → масштаб» задаёт `manifest.xml`; его формат здесь не описан (не разбирался). Для чтения метаданных достаточно знать, что `.zip` — контейнер вариантов одной картинки; `Picture.<ext>` внутри, если есть, — вариант по умолчанию (предположение по имени).

### 6.2. CommonTemplate — общий макет

Каталог: `CommonTemplates/`. Файлы: `<Имя>.xml` (метаданные) + `<Имя>/Ext/Template.xml` (содержимое).

```xml
<CommonTemplate uuid="...">
  <Properties>
    <Name>fresh</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <TemplateType>BinaryData</TemplateType>
  </Properties>
</CommonTemplate>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `TemplateType` | enum | Тип макета: `SpreadsheetDocument`, `BinaryData`, `HTMLDocument`, `TextDocument`, `ActiveDocument`, `DataCompositionSchema`, `DataCompositionAppearanceTemplate`, `GraphicalSchema`, `GeographicalSchema`, `AddIn` |

**Где лежит тело макета** — зависит от `TemplateType` (тот же принцип у макетов объектов `<Объект>/Templates/<Имя>/Ext/`). Проверено на выгрузках 2.11, 242 общих макета:

| `TemplateType` | Файлы в `<Имя>/Ext/` | Формат тела | Встречено |
|---|---|---|---|
| `SpreadsheetDocument` | `Template.xml` | Табличный документ — [1c-spreadsheet-spec.md](1c-spreadsheet-spec.md) | 142 |
| `DataCompositionSchema` | `Template.xml` | СКД — [1c-dcs-spec.md](1c-dcs-spec.md) | 12 |
| `DataCompositionAppearanceTemplate` | `Template.xml` | Макет оформления СКД — [1c-dcs-spec.md](1c-dcs-spec.md) | 7 |
| `HTMLDocument` | `Template.xml` + `Template/<язык>.html` (+ `Template/<язык>_files/…`) | `Template.xml` — корень `<Help>` в `xcf/extrnprops` со списком `<Page>ru</Page><Page>uk</Page>` (как `Help.xml` справки), страницы — HTML | 6 |
| `TextDocument` | `Template.txt` | Текст | 19 |
| `BinaryData` | `Template.bin` | Произвольные байты; в выгрузках 2.11 все — zip-архивы (сигнатура `PK\x03\x04`) | 55 |
| `AddIn` | `Template.bin` | Внешняя компонента; zip-архив | 1 |

`ActiveDocument`, `GraphicalSchema`, `GeographicalSchema` в выгрузках 2.11 не встретились. Запись `ConfigDumpInfo` тела — `CommonTemplate.X.Template`, суффикс `.0`.

### 6.3. CommonAttribute — общий реквизит

Каталог: `CommonAttributes/`. Один XML-файл на объект.

```xml
<CommonAttribute uuid="...">
  <Properties>
    <Name>КомментарийЯзык1</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Type>
      <v8:Type>xs:string</v8:Type>
      <v8:StringQualifiers>
        <v8:Length>0</v8:Length>
        <v8:AllowedLength>Variable</v8:AllowedLength>
      </v8:StringQualifiers>
    </Type>
    <!-- Свойства аналогичны Attribute объекта: PasswordMode, Format, EditFormat, ... ChoiceHistoryOnInput -->
    <Content>
      <xr:Item>
        <xr:Metadata>InformationRegister.ДоступныеЛицензии</xr:Metadata>
        <xr:Use>Use</xr:Use>
        <xr:ConditionalSeparation/>
      </xr:Item>
      ...
    </Content>
    <AutoUse>DontUse</AutoUse>
    <DataSeparation>Separate</DataSeparation>
    <SeparatedDataUse>IndependentlyAndSimultaneously</SeparatedDataUse>
    <DataSeparationValue>SessionParameter.ОбластьДанныхЗначение</DataSeparationValue>
    <DataSeparationUse>SessionParameter.ОбластьДанныхИспользование</DataSeparationUse>
    <ConditionalSeparation>Constant.ИспользоватьРазделениеПоОбластямДанных</ConditionalSeparation>
    <UsersSeparation>DontUse</UsersSeparation>
    <AuthenticationSeparation>DontUse</AuthenticationSeparation>
    <ConfigurationExtensionsSeparation>DontUse</ConfigurationExtensionsSeparation>
    <Indexing>DontIndex</Indexing>
    <FullTextSearch>Use</FullTextSearch>
    <DataHistory>Use</DataHistory>
  </Properties>
</CommonAttribute>
```

Специфичные свойства (помимо стандартных реквизитных): `Content` (список объектов, к которым применяется), `AutoUse`, `DataSeparation`, `SeparatedDataUse`, `DataSeparationValue`, `DataSeparationUse`, `ConditionalSeparation`, `UsersSeparation`, `AuthenticationSeparation`, `ConfigurationExtensionsSeparation`, `Indexing`, `FullTextSearch`, `DataHistory`.

**Порядок свойств** (проверено на выгрузках 2.11: 7 общих реквизитов в УНФ, УПП, BAS Бухгалтерии — без исключений). `Content` стоит **после** `ChoiceHistoryOnInput` и **перед** `AutoUse`, а не в конце:

```
Name Synonym Comment Type PasswordMode Format EditFormat ToolTip MarkNegatives Mask MultiLine
ExtendedEdit MinValue MaxValue FillFromFillingValue FillValue FillChecking ChoiceFoldersAndItems
ChoiceParameterLinks ChoiceParameters QuickChoice CreateOnInput ChoiceForm LinkByType
ChoiceHistoryOnInput Content AutoUse DataSeparation SeparatedDataUse DataSeparationValue
DataSeparationUse ConditionalSeparation UsersSeparation AuthenticationSeparation
ConfigurationExtensionsSeparation Indexing FullTextSearch DataHistory
```

| Свойство | Значения (в выгрузках 2.11) | Описание |
|---|---|---|
| `Content` | список `xr:Item` или пустой `<Content/>` | Состав: к каким объектам применяется реквизит |
| `AutoUse` | `Use` / `DontUse` | Автоиспользование: `Use` — реквизит есть у всех объектов, кроме явно исключённых в `Content` |
| `DataSeparation` | `Separate` / `DontUse` | Разделение данных |
| `SeparatedDataUse` | `Independently` / `IndependentlyAndSimultaneously` | Использование разделяемых данных |
| `DataSeparationValue`, `DataSeparationUse` | `SessionParameter.X` или пусто | Параметры сеанса значения и признака использования разделителя |
| `ConditionalSeparation` | ссылка (`Constant.X`) или пусто | Условное разделение |
| `UsersSeparation`, `AuthenticationSeparation`, `ConfigurationExtensionsSeparation` | `Separate` / `DontUse` | Разделение пользователей, аутентификации, расширений |
| `Indexing` | `DontIndex` / `Index` | Индексирование |
| `FullTextSearch` | `Use` (другие значения не встретились) | Полнотекстовый поиск |
| `DataHistory` | `Use` (другие значения не встретились) | История данных |

**Формат `Content`:** каждый `xr:Item` содержит в фиксированном порядке `xr:Metadata` (ссылка на объект — `Catalog.X`, `Document.X`, `InformationRegister.X`, `Constant.X` и т.п.), `xr:Use` и `xr:ConditionalSeparation`. В выгрузках 2.11 `xr:Use` = `Use` (64) / `DontUse` (478); значение `Auto`, которое допускает DSL upstream, не встретилось. `xr:ConditionalSeparation` во всех 542 элементах пустой (`<xr:ConditionalSeparation/>`). Тег `xr:Item` здесь без `xsi:type` — это не `MDObjectRef`-список.

### 6.4. CommonForm — общая форма

Каталог: `CommonForms/`. Файлы: `<Имя>.xml` (метаданные) + `<Имя>/Ext/Form.xml` + `<Имя>/Ext/Form/Module.bsl`.

```xml
<CommonForm uuid="...">
  <Properties>
    <Name>АварийныйРежимИСМП</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <FormType>Managed</FormType>
    <IncludeHelpInContents>false</IncludeHelpInContents>
    <UsePurposes>
      <v8:Value xsi:type="app:ApplicationUsePurpose">PlatformApplication</v8:Value>
      <v8:Value xsi:type="app:ApplicationUsePurpose">MobilePlatformApplication</v8:Value>
    </UsePurposes>
    <UseStandardCommands>false</UseStandardCommands>
    <ExtendedPresentation/>
    <Explanation/>
  </Properties>
</CommonForm>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `FormType` | enum | `Managed` / `Ordinary` |
| `IncludeHelpInContents` | `xs:boolean` | Включить справку в оглавление |
| `UsePurposes` | list | Назначения |
| `UseStandardCommands` | `xs:boolean` | Использовать стандартные команды |
| `ExtendedPresentation` | `LocalString` | Расширенное представление |
| `Explanation` | `LocalString` | Пояснение |

**Файлы формы зависят от `FormType`** (проверено на выгрузках 2.11, 467 общих форм):

| `FormType` | Файлы в `<Имя>/Ext/` | Встречено |
|---|---|---|
| `Managed` | `Form.xml` + `Form/Module.bsl` (модуля может не быть — 3 формы) | 361 |
| `Managed` | + `Form/Items/<ИмяЭлемента>/Picture.<ext>` — картинки элементов формы | 4 из 361 (УНФ, BAS Бухгалтерия) |
| `Ordinary` | `Form.bin` — контейнер обычной формы, модуль внутри, отдельного `Module.bsl` нет; формат — [1c-form-ordinary-spec.md](1c-form-ordinary-spec.md) | 106 |
| любой | + `Help.xml` + `Help/<язык>.html` (+ `Help/<язык>_files/…`) — справка формы, [1c-help-spec.md](1c-help-spec.md) | 203 |

Распределение: УНФ — 158 управляемых; HelpDesk — 49 управляемых; УПП — 28 управляемых и 66 обычных; УТ — 38 обычных; BAS Бухгалтерия — 126 управляемых и 2 обычные (обычные формы в управляемом приложении при `UseOrdinaryFormInManagedApplication=true`). Записи `ConfigDumpInfo`: `CommonForm.X.Form` — `.0`, `CommonForm.X.Help` — `.1`.

### 6.5. CommonCommand — общая команда

Каталог: `CommonCommands/`. Файлы: `<Имя>.xml` + `<Имя>/Ext/CommandModule.bsl`.

```xml
<CommonCommand uuid="...">
  <Properties>
    <Name>АвтономнаяРабота</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Group>NavigationPanelOrdinary</Group>
    <Representation>Auto</Representation>
    <ToolTip/>
    <Picture/>
    <Shortcut/>
    <IncludeHelpInContents>false</IncludeHelpInContents>
    <CommandParameterType/>
    <ParameterUseMode>Single</ParameterUseMode>
    <ModifiesData>false</ModifiesData>
    <OnMainServerUnavalableBehavior>Auto</OnMainServerUnavalableBehavior>
  </Properties>
</CommonCommand>
```

Подробнее: [1c-subsystem-spec.md § 6](1c-subsystem-spec.md#6-формат-общей-команды-commoncommand).

### 6.6. SessionParameter — параметр сеанса

Каталог: `SessionParameters/`. Один XML-файл на объект.

```xml
<SessionParameter uuid="...">
  <Properties>
    <Name>АвторизованныйПользователь</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Type>
      <v8:Type>cfg:CatalogRef.ВнешниеПользователи</v8:Type>
      <v8:Type>cfg:CatalogRef.Пользователи</v8:Type>
    </Type>
  </Properties>
</SessionParameter>
```

Единственное специфичное свойство — `Type` (составной тип).

### 6.7. FunctionalOption — функциональная опция

Каталог: `FunctionalOptions/`. Один XML-файл на объект.

```xml
<FunctionalOption uuid="...">
  <Properties>
    <Name>АвансыВключаютсяВДоходыВПериодеПолучения</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Location>InformationRegister.НастройкиУчетаНДФЛ.Resource.АвансыВключаютсяВДоходыВПериодеПолучения</Location>
    <PrivilegedGetMode>true</PrivilegedGetMode>
    <Content/>
  </Properties>
</FunctionalOption>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `Location` | ref | Где хранится значение (ссылка на реквизит/ресурс/константу) |
| `PrivilegedGetMode` | `xs:boolean` | Привилегированный режим получения |
| `Content` | list | Состав (объекты, зависящие от опции) |

### 6.8. FunctionalOptionsParameter — параметр функциональных опций

Каталог: `FunctionalOptionsParameters/`. Один XML-файл.

```xml
<FunctionalOptionsParameter uuid="...">
  <Properties>
    <Name>ДополнительныеОтчетыИОбработкиОбъектНазначения</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Use>
      <xr:Item xsi:type="xr:MDObjectRef">InformationRegister.Назначение...Dimension.ОбъектНазначения</xr:Item>
    </Use>
  </Properties>
</FunctionalOptionsParameter>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `Use` | list | Список измерений/реквизитов, используемых как параметр |

### 6.9. Sequence — последовательность документов

Каталог: `Sequences/`. Файлы: `<Имя>.xml` + необязательный `<Имя>/Ext/RecordSetModule.bsl` (модуль набора записей; запись `ConfigDumpInfo` `Sequence.X.RecordSetModule` с суффиксом `.0`). Проверено на выгрузках 2.11: 11 последовательностей (BAS Бухгалтерия, УПП, УТ), модуль — у одной (BAS Бухгалтерия).

```xml
<Sequence uuid="4390326e-700d-4708-bc07-83b90394bc0e">
  <InternalInfo>
    <xr:GeneratedType name="SequenceRecord.ДокументыОрганизаций" category="Record">...</xr:GeneratedType>
    <xr:GeneratedType name="SequenceManager.ДокументыОрганизаций" category="Manager">...</xr:GeneratedType>
    <xr:GeneratedType name="SequenceRecordSet.ДокументыОрганизаций" category="RecordSet">...</xr:GeneratedType>
  </InternalInfo>
  <Properties>
    <Name>ДокументыОрганизаций</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <MoveBoundaryOnPosting>DontMove</MoveBoundaryOnPosting>
    <Documents>
      <xr:Item xsi:type="xr:MDObjectRef">Document.АвансовыйОтчет</xr:Item>
      ...
    </Documents>
    <RegisterRecords/>
    <DataLockControlMode>Managed</DataLockControlMode>
  </Properties>
  <ChildObjects>
    <Dimension uuid="2d3c3e51-59c0-4184-9a81-4ee34b8b4323">
      <Properties>
        <Name>Организация</Name>
        <Synonym>...</Synonym>
        <Comment/>
        <Type>
          <v8:Type>cfg:CatalogRef.Организации</v8:Type>
        </Type>
        <DocumentMap/>
        <RegisterRecordsMap/>
      </Properties>
    </Dimension>
  </ChildObjects>
</Sequence>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `MoveBoundaryOnPosting` | enum | Перемещение границы при проведении: `DontMove` / `Move` |
| `Documents` | list | Список документов, входящих в последовательность (`xr:Item xsi:type="xr:MDObjectRef"`, `Document.X`) |
| `RegisterRecords` | list | Регистры-движения, влияющие на последовательность (`xr:Item` → `InformationRegister.X`, `AccumulationRegister.X`…); часто пустой `<RegisterRecords/>` |
| `DataLockControlMode` | enum | `Automatic` / `Managed` |

Порядок свойств фиксирован: `Name Synonym Comment MoveBoundaryOnPosting Documents RegisterRecords DataLockControlMode`.

**Измерения.** `ChildObjects` содержит `Dimension` — полноценный элемент с `uuid` и `Properties` (не просто имя):

| Свойство | Описание |
|----------|----------|
| `Name`, `Synonym`, `Comment` | Стандартные |
| `Type` | Тип измерения (`v8:Type`, формат как у реквизитов) |
| `DocumentMap` | Соответствие реквизитам документов: `xr:Item` → `Document.X.Attribute.Y` или `Document.X.TabularSection.T.Attribute.Y` |
| `RegisterRecordsMap` | Соответствие измерениям регистров-движений: `xr:Item` → `AccumulationRegister.X.Dimension.Y` / `InformationRegister.X.Dimension.Y` |

```xml
<DocumentMap>
  <xr:Item xsi:type="xr:MDObjectRef">Document.ВозвратНаРаботуОрганизаций.Attribute.Организация</xr:Item>
  ...
</DocumentMap>
<RegisterRecordsMap>
  <xr:Item xsi:type="xr:MDObjectRef">InformationRegister.РаботникиОрганизаций.Dimension.Организация</xr:Item>
</RegisterRecordsMap>
```

В `ConfigDumpInfo.xml` измерения — вложенные `<Metadata name="Sequence.X.Dimension.Y">` без `configVersion`.

### 6.10. SettingsStorage — хранилище настроек

Каталог: `SettingsStorages/`. Файлы: `<Имя>.xml` + `<Имя>/` (формы, модули).

```xml
<SettingsStorage uuid="...">
  <InternalInfo>
    <xr:GeneratedType name="SettingsStorageManager.БуферыОбменаНовостей" category="Manager">...</xr:GeneratedType>
  </InternalInfo>
  <Properties>
    <Name>БуферыОбменаНовостей</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <DefaultSaveForm/>
    <DefaultLoadForm/>
    <AuxiliarySaveForm/>
    <AuxiliaryLoadForm/>
  </Properties>
  <ChildObjects>
    <Form>ФормаУправленияБуферамиОбмена</Form>
  </ChildObjects>
</SettingsStorage>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `DefaultSaveForm` | ref | Форма сохранения по умолчанию |
| `DefaultLoadForm` | ref | Форма загрузки по умолчанию |
| `AuxiliarySaveForm` | ref | Вспомогательная форма сохранения |
| `AuxiliaryLoadForm` | ref | Вспомогательная форма загрузки |

ChildObjects: `Form` (формы), `Template` (макеты).

### 6.11. FilterCriterion — критерий отбора

Каталог: `FilterCriteria/`. Один XML-файл.

```xml
<FilterCriterion uuid="...">
  <InternalInfo>
    <xr:GeneratedType name="FilterCriterionManager.ДокументыПоВидуОплаты" category="Manager">...</xr:GeneratedType>
    <xr:GeneratedType name="FilterCriterionList.ДокументыПоВидуОплаты" category="List">...</xr:GeneratedType>
  </InternalInfo>
  <Properties>
    <Name>ДокументыПоВидуОплаты</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Type>
      <v8:Type>cfg:CatalogRef.ВидыОплатОрганизаций</v8:Type>
    </Type>
    <UseStandardCommands>true</UseStandardCommands>
    <Content>
      <xr:Item xsi:type="xr:MDObjectRef">Document.ОплатаПлатежнойКартой.Attribute.ВидОплаты</xr:Item>
      ...
    </Content>
  </Properties>
</FilterCriterion>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `Type` | type-def | Тип значения критерия (обычно ссылочный) |
| `UseStandardCommands` | `xs:boolean` | Использовать стандартные команды |
| `Content` | list | Реквизиты объектов, по которым выполняется отбор |
| `DefaultForm` | ref | Основная форма (`FilterCriterion.X.Form.Y`) или пусто |
| `AuxiliaryForm` | ref | Дополнительная форма или пусто |
| `ListPresentation` | `LocalString` | Представление списка |
| `ExtendedListPresentation` | `LocalString` | Расширенное представление списка |
| `Explanation` | `LocalString` | Пояснение |

Порядок свойств фиксирован: `Name Synonym Comment Type UseStandardCommands Content DefaultForm AuxiliaryForm ListPresentation ExtendedListPresentation Explanation` (проверено на выгрузках 2.11: 36 критериев отбора в пяти выгрузках, без исключений). Пример выше обрезан после `Content`.

ChildObjects: `Form` (формы), `Command` (команды).

### 6.12. DocumentNumerator — нумератор документов

Каталог: `DocumentNumerators/`. Один XML-файл.

```xml
<DocumentNumerator uuid="...">
  <Properties>
    <Name>ПерсонифицированныйУчет</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <NumberType>String</NumberType>
    <NumberLength>11</NumberLength>
    <NumberAllowedLength>Variable</NumberAllowedLength>
    <NumberPeriodicity>Year</NumberPeriodicity>
    <CheckUnique>true</CheckUnique>
  </Properties>
</DocumentNumerator>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `NumberType` | enum | Тип номера: `String` / `Number` |
| `NumberLength` | `xs:decimal` | Длина номера |
| `NumberAllowedLength` | enum | Допустимая длина: `Variable` / `Fixed` |
| `NumberPeriodicity` | enum | Периодичность: `Nonperiodical` / `Year` / `Quarter` / `Month` / `Day` |
| `CheckUnique` | `xs:boolean` | Контроль уникальности |

### 6.13. IntegrationService — сервис интеграции

Каталог: `IntegrationServices/`. Файлы: `<Имя>.xml` + `<Имя>/Ext/Module.bsl`.

```xml
<IntegrationService uuid="...">
  <InternalInfo>
    <xr:GeneratedType name="IntegrationServiceManager.ОбменСообщениями" category="Manager">...</xr:GeneratedType>
  </InternalInfo>
  <Properties>
    <Name>ОбменСообщениями</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <ExternalIntegrationServiceAddress/>
  </Properties>
  <ChildObjects>
    <IntegrationServiceChannel uuid="...">
      <InternalInfo>...</InternalInfo>
      <Properties>
        <Name>input_from_SM_normal_priority</Name>
        <Synonym/>
        <Comment/>
        <ExternalIntegrationServiceChannelName>e1c::FreshBus::Main::...</ExternalIntegrationServiceChannelName>
        <MessageDirection>Receive</MessageDirection>
        <ReceiveMessageProcessing>ОбработатьСообщениеОбычныйПриоритет</ReceiveMessageProcessing>
        <Transactioned>false</Transactioned>
      </Properties>
    </IntegrationServiceChannel>
  </ChildObjects>
</IntegrationService>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `ExternalIntegrationServiceAddress` | `xs:string` | Адрес внешнего сервиса интеграции |

ChildObjects содержат `IntegrationServiceChannel` (каналы) — inline-определения с uuid, InternalInfo и Properties (Name, ExternalIntegrationServiceChannelName, MessageDirection: `Send`/`Receive`, ReceiveMessageProcessing, Transactioned).

### 6.14. XDTOPackage — XDTO-пакет

Каталог: `XDTOPackages/`. Файлы: `<Имя>.xml` (метаданные) + `<Имя>/Ext/Package.bin` (модель пакета — текстовый XML в UTF-8 с BOM, несмотря на расширение).

```xml
<XDTOPackage uuid="...">
  <Properties>
    <Name>AgentScripts</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Namespace>http://v8.1c.ru/agent/scripts/1.0</Namespace>
  </Properties>
</XDTOPackage>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `Namespace` | `xs:string` | URI пространства имён XDTO-пакета |

### 6.15. WSReference — WS-ссылка

Каталог: `WSReferences/`. Файлы: `<Имя>.xml` + `<Имя>/Ext/WSDefinition.wsdl`.

```xml
<WSReference uuid="...">
  <InternalInfo>
    <xr:GeneratedType name="WSReferenceManager.WSСборОтчетностиРосстата" category="Manager">...</xr:GeneratedType>
  </InternalInfo>
  <Properties>
    <Name>WSСборОтчетностиРосстата</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <LocationURL>file://C:/TEMP/ECCOwsdl.xml</LocationURL>
  </Properties>
</WSReference>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `LocationURL` | `xs:string` | URL WSDL-описания сервиса |

### 6.16. StyleItem — элемент стиля

Каталог: `StyleItems/`. Один XML-файл.

```xml
<StyleItem uuid="...">
  <Properties>
    <Name>АктуальнаяПодпискаЦвет</Name>
    <Synonym>...</Synonym>
    <Comment/>
    <Type>Color</Type>
    <Value xsi:type="v8ui:Color">#009646</Value>
  </Properties>
</StyleItem>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `Type` | enum | Тип элемента стиля: `Color`, `Font`, `Border` |
| `Value` | varies | Значение: цвет (`xsi:type="v8ui:Color"`), шрифт (`v8ui:Font`), рамка (`v8ui:Border`) |

Форматы `Value` (проверено на выгрузках 2.11, 248 элементов стиля: цветов 224, шрифтов 22, рамок 2):

**Цвет** — `<Value xsi:type="v8ui:Color">…</Value>`, текст в одном из трёх видов:

| Вид | Пример | Встречено |
|---|---|---|
| Абсолютный | `#FCEB9F` | 118 |
| Web-цвет (префикс `web:` = `http://v8.1c.ru/8.1/data/ui/colors/web`) | `web:Red`, `web:Gainsboro` | 97 |
| Ссылка на элемент стиля платформы (префикс `style:`) | `style:FormTextColor`, `style:SpecialTextColor` | 9 |

`win:` (системные цвета Windows) объявлен в шапке, но в значениях элементов стиля не встретился.

**Шрифт** — пустой элемент с атрибутами, вариант определяет `kind`:

```xml
<!-- абсолютный -->
<Value xsi:type="v8ui:Font" faceName="Verdana" height="7" bold="false" italic="false" underline="false" strikeout="false" kind="Absolute" scale="100"/>
<!-- от шрифта стиля -->
<Value xsi:type="v8ui:Font" ref="style:TextFont" height="10" bold="true" italic="false" underline="false" strikeout="false" kind="StyleItem"/>
<Value xsi:type="v8ui:Font" ref="style:TextFont" kind="StyleItem"/>
```

- `kind="Absolute"` — задано `faceName` + `height` + флаги `bold`/`italic`/`underline`/`strikeout`; `scale` есть не всегда.
- `kind="StyleItem"` — `ref="style:<ШрифтСтиля>"` (`TextFont`, `NormalTextFont`, `LargeTextFont`, `ExtraLargeTextFont`) и только переопределённые атрибуты: `height` и флаги необязательны, вплоть до одного `ref`.

**Рамка** — только в УПП (2 элемента):

```xml
<Value xsi:type="v8ui:Border" width="1">
	<v8ui:style xsi:type="v8ui:ControlBorderType">Underline</v8ui:style>
</Value>
```

### 6.17. Style — стиль (устаревший)

Каталог: `Styles/`. Файлы: `<Имя>.xml` + `<Имя>/Ext/Style.xml`.

```xml
<Style uuid="...">
  <Properties>
    <Name>Основной</Name>
    <Synonym>...</Synonym>
    <Comment/>
  </Properties>
</Style>
```

Присутствует только в конфигурациях с поддержкой устаревших стилей (ERP). Не имеет специфичных свойств в метаданных; содержимое в `Ext/Style.xml`. В выгрузках 2.11 стиль `Основной` (+ `Ext/Style.xml`) есть у четырёх из пяти — УНФ, УПП, УТ и даже Taxi-конфигурации BAS Бухгалтерия; на него ссылается `DefaultStyle` (проверено на выгрузках 2.11). Формат `Style.xml` здесь не описан.

### 6.18. Interface — интерфейс (8.2)

Интерфейс обычного приложения 8.2 (набор меню и панелей). В upstream не описан; раздел составлен по выгрузкам 2.11: УНФ (3 интерфейса, `InterfaceCompatibilityMode=TaxiEnableVersion8_2`), УПП (25), УТ (12) (обе — `Version8_2`). В HelpDesk и BAS Бухгалтерии (`Taxi`) отсутствует.

Каталог: `Interfaces/`. Файлы: `<Имя>.xml` + `<Имя>/Ext/Interface.bin`. Позиция в `ChildObjects` конфигурации — между `CommonPicture` и `SessionParameter` (см. [§2.4](#24-childobjects--состав-конфигурации)).

```xml
<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses" ... version="2.11">
  <Interface uuid="073f0938-ac56-4ce4-a87e-f155cfde0097">
    <Properties>
      <Name>Общий</Name>
      <Synonym>...</Synonym>
      <Comment/>
      <Switchable>false</Switchable>
    </Properties>
  </Interface>
</MetaDataObject>
```

| Свойство | Тип | Описание |
|----------|-----|----------|
| `Switchable` | bool | Интерфейс можно переключать в режиме Предприятия (меню «Сервис → Переключить интерфейс») |

- Нет `InternalInfo` и `ChildObjects` (40 из 40 файлов).
- `Ext/Interface.bin` — содержимое интерфейса (главное меню и панели инструментов) во внутреннем скобочном формате 1С (UTF-8 BOM + `{3,…}`), см. [ниже](#interfacebin--структура). Запись `ConfigDumpInfo` — `Interface.X.Interface` с суффиксом `.0`.
- Ссылки на интерфейс (`Interface.X`): свойство конфигурации `DefaultInterface` (`<DefaultInterface>Interface.Полный</DefaultInterface>`, пустой `<DefaultInterface/>` в Taxi-конфигурациях), `Content` подсистемы (`xr:Item xsi:type="xr:MDObjectRef"`), права ролей — единственное право `Use`:

```xml
<object>
  <name>Interface.Полный</name>
  <right>
    <name>Use</name>
    <value>true</value>
  </right>
</object>
```

#### Interface.bin — структура

Формат восстановлен по выгрузкам (проверено на выгрузках 2.11: все 40 файлов — УНФ 3, УПП 25, УТ 12; от 709 байт до 0,9 МБ), документации 1С нет. Ниже — то, что подтверждается на всех 40 файлах; поля, назначение которых не установлено, помечены «?».

**Синтаксис.** UTF-8 с BOM, один скобочный узел `{…}` на файл, элементы через запятую, переводы строк произвольные. Токены: числа, UUID без кавычек, строки в `"…"` (кавычка удваивается), вложенные `{…}`. Картинки встречаются инлайн как `{#base64:…}` (BMP). Простой токенизатор (`{`, `}`, `,`, строка в кавычках, прочее до разделителя) разбирает все 40 файлов в одно сбалансированное дерево; синтаксис тот же, что у потоков `Form.bin` ([1c-form-ordinary-spec.md](1c-form-ordinary-spec.md)).

**Верхний уровень:**

```
{3,
  <дерево>,                      ← {5,…}, все элементы и узлы интерфейса
  K,                             ← число панелей (1…7)
  9ca116f6-d116-470b-9612-4ecb6e69aa9c, <панель 1>,
  ...
  9ca116f6-d116-470b-9612-4ecb6e69aa9c, <панель K>
}
```

UUID перед каждой панелью — константа `9ca116f6-…` во всех 67 панелях (по-видимому, класс «командная панель»). Первая панель — главное меню (`"Главное меню"` в 39 файлах; в `УТ/тдИнтерфейсОбычн` единственная панель называется `"Панель ТекДок"`), остальные — панели инструментов (`"Справочники"`, `"Документы"`, `"Отчеты"`, `"Обмены"`, `"Интерфейсы"`…).

**Панель** — `{3, <uuidУзла>, <номерУзла>, <uuidПанели>, F1, <заголовок>, F2, F3, 0}`:
- `(<uuidУзла>, <номерУзла>)` — ключ корневого узла панели в дереве (разрешается в 67 из 67);
- `<uuidПанели>` — идентификатор панели, у разных интерфейсов разный;
- `<заголовок>` — многоязычная строка `{1, N, {"ru","…"}, …}` (N — число языков);
- флаги (?): `F1` — `0` у 39 главных меню, `1` у остальных 28 панелей; `F2` — `0` в 66 из 67; `F3` — `1` в 66 из 67.

**Дерево** — `{5, <uuidДерева>, <счётчик>, 0, n, <элемент>×n, m, <узел>×m}`:
- `n` элементов (4371 во всех файлах) и `m` узлов (936);
- `<счётчик>` — не меньше всех числовых номеров элементов (в 37 из 40 файлов), по-видимому «следующий свободный номер» (?).

**Узел** (подменю или содержимое панели) — `{5, <uuid>, <номер>, 0, c, (<uuidЭлемента>, <свойстваЭлемента>)×c, <хвост>}`:
- ключ узла — **пара** `(uuid, номер)`: один `uuid` повторяется во многих узлах одного файла, уникальна только пара. Чаще всего `uuid` узла совпадает с `<uuidДерева>`;
- `c` пар «элемент + его свойства в этом узле»; порядок пар = порядок пунктов меню. Все ссылки на `<uuidЭлемента>` разрешаются; один элемент может стоять в нескольких узлах;
- `<хвост>` — ровно один `{-1,0,{…}}` (в отдельных файлах `{0,0,…}`, `{1,0,…}`, `{7,0,…}`), назначение не установлено (?).

**Свойства элемента в узле** — `{8, "<Имя>", 0, ?, <Заголовок>, ?, <uuidДерева>, <номер>, …}` (16 полей; вариант `{7,…}` — 13 полей):
- `"<Имя>"` — имя пункта (`"Подменю1"`, `"Обработка_ВыгрузкаДанныхCommerceML_ОткрытьОбработку"`) или `""`;
- `<Заголовок>` — многоязычная строка; пустой заголовок — `{1,0}`;
- `<номер>` — числовой идентификатор пункта, уникален в файле;
- остальные поля (`1e2`, флаги `0/1/2`) — не разобраны (?).

**Элемент** — `{6, <uuidЭлемента>, 1, <вид>, <данные>, <маска>, <переопределения…>}` (в двух файлах УТ — `{7,…}` с дополнительным `0` в конце). Вид задаёт UUID-константа:

| `<вид>` | Встречено | Что это | `<данные>` |
|---|---|---|---|
| `88feaf15-7cd4-4fe8-9868-ed69cbea1957` | 3738 | Команда объекта метаданных | см. ниже |
| `abde0c9a-18a6-4e0c-bbaa-af26b911b3e6` | 447 | Ссылка на узел | `{1, <uuid>, <номер>}` |
| `73f90e15-2766-4c71-bd4c-d3cd2992f475` | 99 | Вызов процедуры общего модуля | `{1, "<ИмяПроцедуры>", <uuidОбщегоМодуля>}` |
| `c93a51ed-b2d1-47f1-948d-38373f8710af` | 86 | Подменю | `{4, <uuid>, <номер>, {…}, 0, 0\|1}` — `(uuid, номер)` — узел с пунктами подменю (86 из 86 разрешаются) |
| `e1692cc2-605b-4535-84dd-28440238746c` | 1 | Вызов процедуры без ссылки на модуль (?) | `{3, "<ИмяПроцедуры>", {…описание…}}` (УТ, `Общий`) |

`abde0c9a`: в 412 из 447 случаев `(uuid, номер)` — узел этого же дерева (именованная группа, например `"См. также"`); в 35 случаях — константа `{1, 9d0a2e40-b978-11d4-84b6-008048da06df, 0}`, такого узла в файле нет. Пункт с такой ссылкой всегда без имени и с пустым заголовком — по поведению похоже на разделитель меню (гипотеза, не проверено в Конфигураторе).

**Команда объекта** (`88feaf15`) — 10 полей (9, если нет ссылки на форму):

```
{6, <uuidОбъекта>, <uuidВидаКоманды>, 0|1, 0, 1|0,     ← 1 — поле <форма> есть, 0 — нет (41 команда)
    <форма>,                                   ← {"U"} — форма по умолчанию;
                                                 {"#",157fa490-4ce9-11d4-9415-008048da11f9,{1,<uuidФормы>}} — конкретная форма
    {1, 0, <uuid>, N, 0|1},                    ← не разобрано (?)
    1,
    {1, "<ТипРус>.<Имя>: <Действие>",          ← описание команды, читаемое
        <синоним>, <синоним>, <подсказка>, <картинка>, {0,0,0}}}
```

- `<uuidОбъекта>` — `uuid` объекта метаданных (разрешается через `ConfigDumpInfo.xml` или атрибут `uuid` корня файла объекта): 3737 из 3738; единственный неразрешённый `uuid` (описание «Справочник.…: Открыть справочник») в выгрузке не найден — вероятно, объект удалён, а интерфейс не обновлён. Парсер должен выдерживать такие ссылки. `<uuidФормы>` — `uuid` формы объекта (`DataProcessor.X.Form.Y`).
- `<uuidВидаКоманды>` — константа платформы, зависит от класса объекта (совпадения с `uuid` в выгрузке нет):

| `<uuidВидаКоманды>` | Класс | Описание после `:` |
|---|---|---|
| `7fad1973-8f65-4eb1-a285-71a48ca2d01f` | Документ | «Открыть список документов» (1188), «Новый документ», «Ввести документ» |
| `c29f8840-2b63-11d6-a3c7-0050bae0a776` | Отчет | «Открыть отчет» |
| `f4785539-c5fb-40da-90be-b235496ec9aa` | Справочник | «Открыть справочник», «Ввести элемент справочника» |
| `203562fd-7bf3-46fb-8604-c3cc5a1bd885` | Обработка | «Открыть обработку» |
| `31d64ca0-f642-11d5-a3c7-0050bae0a776` | РегистрСведений | «Открыть регистр сведений», «Открыть запись регистра сведений» |
| `1784fe30-ca08-11d5-b9a5-0050bae0a95d` | ЖурналДокументов | «Открыть журнал документов» |
| `a0bdf114-a18a-4ad9-be71-c9dfb7771ed9` | Интерфейс | «Переключить интерфейс» |
| `bdb287f0-0de8-4050-9732-3a4885c3a064` | Задача, БизнесПроцесс | «Открыть список задач», «Новая задача», «Открыть список бизнес-процессов» |
| `b63b65aa-1950-4246-8827-3686a8d4cc07` | ПланВидовРасчета | «Открыть план видов расчета» |
| `e2c7e527-d739-4aab-8125-1e311edceaa8` | ОбщаяФорма | «Открыть форму» |
| `1e288c58-9dca-4e20-9c13-50b82367819e` | ПланСчетов | «Открыть план счетов» |
| `b6369718-ce78-41bf-8b06-b3a126a17e2c` | ПланВидовХарактеристик | «Открыть план видов характеристик» |
| `6b9c77e0-1666-11d6-a3c7-0050bae0a776` | РегистрНакопления | «Открыть регистр накопления» |
| `1d1bf566-8a48-463e-a09a-25ee0a1c4e42` | РегистрРасчета | «Открыть регистр расчета» |
| `ee999676-5ac0-49d2-bd5d-3a4ee6a776b0` | РегистрБухгалтерии | «Открыть регистр бухгалтерии» |

  Один и тот же `<uuidВидаКоманды>` используется для разных действий класса («Открыть список» и «Новый документ»), поэтому **действие надёжно читается только из строки описания**. Где в структуре закодировано само действие, не установлено (?).
- Строка описания `"<ТипРус>.<Имя>: <Действие>"` есть у всех 3738 команд: `"Справочник.СтраныМира: Открыть справочник"`, `"Документ.РеализацияТоваровУслуг: Новый документ"`. Тип — русское имя класса (`Документ`, `Отчет`, `Справочник`, `Обработка`, `РегистрСведений`, `ЖурналДокументов`, `Интерфейс`, `ПланВидовРасчета`, `ОбщаяФорма`, `ПланСчетов`, `Задача`, `ПланВидовХарактеристик`, `БизнесПроцесс`, `РегистрНакопления`, `РегистрРасчета`, `РегистрБухгалтерии`). Ссылок на команды объектов (`Command`) и общие команды в 40 файлах нет — только стандартные действия.

**Переопределения в элементе.** После `<данные>` идёт `<маска>` и столько значений, сколько бит в ней взведено, в порядке: бит `2` — заголовок (многоязычная строка), бит `4` — подсказка (многоязычная строка), бит `1` — картинка (`{3,…}` или `{4,…}`, может содержать `{#base64:…}`), бит `8` — `{…}` из 3 полей (?). Маска `0` (2484 элемента) — переопределений нет; встречены маски `0`–`11`, `14`, `15`. Пример: маска `6` → `{1,1,{"ru","Реализация товаров"}}, {1,1,{"ru","Открыть список документов Реализация товаров"}}`.

Минимальный файл (`УНФ/Interfaces/Административный`, 709 байт) — главное меню с одним пустым подменю «Операции»:

```
{3,{5,11f3b0fd-…,18,0,1,
     {6,9b41b4a9-…,1,c93a51ed-b2d1-47f1-948d-38373f8710af,{4,875faa24-…,3,{1,11,b78f2e80-ec68-11d4-9dcf-0050bae2bc79,1,0},0,0},0},
   2,
     {5,875faa24-…,3,0,0,{-1,0,{0}}},
     {5,11f3b0fd-…,1,0,1,9b41b4a9-…,{8,"Подменю1",0,1,{1,1,{"ru","Операции"}},0,11f3b0fd-…,3,11,1,0,1,0,1,0,0},{-1,0,{1,11f3b0fd-…,3,0}}}},
 1,9ca116f6-d116-470b-9612-4ecb6e69aa9c,{3,11f3b0fd-…,1,92900e79-…,0,{1,1,{"ru","Главное меню"}},0,1,0}}
```

Панель → узел `(11f3b0fd, 1)` → пункт `9b41b4a9` с именем `"Подменю1"` и заголовком «Операции» → элемент вида `c93a51ed` (подменю) → узел `(875faa24, 3)` без пунктов.

Проверено также на WMS (153 интерфейса, 2.11): все файлы разбираются, обход дерева от панелей достигает всех 236 команд и процедур; одна команда ссылается на удалённый отчёт с пустой строкой описания (`{1,"",{1,0},…}`) — цель тогда восстанавливается только по `<uuidОбъекта>`, а его в выгрузке нет. Читатель — `mcp/tools/interface_tools.py`.

**Что надёжно извлекается парсером:** список панелей с заголовками; дерево меню (узел → пункты по порядку → подменю → узел) с именами и заголовками пунктов; для команд — `uuid` объекта метаданных, строка `"<ТипРус>.<Имя>: <Действие>"` и, при наличии, `uuid` конкретной формы; для процедур — имя процедуры и `uuid` общего модуля. **Не разобрано:** флаги панелей и свойств пунктов, `{1,0,<uuid>,N,0|1}` в командах, хвосты узлов, бит `8` маски, кодирование действия команды. Генерировать `Interface.bin` по этому описанию нельзя.

---

## 7. Различия версий формата 2.17 → 2.18 → 2.19 → 2.20 → 2.21

### 7.1. Лестница версий

Версию формата задаёт **платформа, которой выгружают**; от режима совместимости конфигурации она не зависит. Версия меняется **каждым релизом платформы**, промежуточных не пропускается:

| Платформа | Версия формата | Замерено |
|-----------|----------------|----------|
| 8.3.18 | `2.11` | да, по пяти реальным выгрузкам (см. ниже) |
| 8.3.19 | `2.12` | нет |
| 8.3.20 | `2.13` | да |
| 8.3.21 | `2.14` | нет |
| 8.3.22 | `2.15` | нет |
| 8.3.23 | `2.16` | да |
| 8.3.24 | `2.17` | да |
| 8.3.25 | `2.18` | да |
| 8.3.26 | `2.19` | да |
| 8.3.27 | `2.20` | да |
| 8.5.1 | `2.21` | да |

«Замерено» = создана пустая ИБ этой платформой и выгружена ею же; результат прочитан из `ConfigDumpInfo.xml` и корня `Configuration.xml`. Строки «нет» — интерполяция по шагу лестницы: платформ 8.3.21 и 8.3.22 в наличии не было. Замеренные крайние точки жёстко ограничивают этот пробел: 2.13 на 8.3.20 и 2.16 на 8.3.23 — ровно +3 версии на 3 релиза.

**Проверенный диапазон навыков — `2.17`–`2.21`.** Ниже 2.17 навыки работать не запрещают, но и не обещают: `*-init` выпустят скаффолд с предупреждением, валидаторы отметят версию как непроверенную. Дельты форматов 2.13–2.16 не изучались.

**Версия `2.11` (платформа 8.3.18) — проверено на выгрузках 2.11.** Пять реальных конфигураций (УНФ, HelpDesk, УПП, УТ, BAS Бухгалтерия) с режимами совместимости от `Version8_2_13` до `Version8_3_12` выгружены одной платформой: у всех `ConfigurationExtensionCompatibilityMode=Version8_3_18` (платформа подставляет свой режим, см. [§7.3](#73-configurationxml--properties)), и во всех 10 тыс.+ файлах штамп `version="2.11"`. Это подтверждает: версию формата задаёт платформа, а не `CompatibilityMode`.

- **Режим совместимости и вид интерфейса меняют только состав файлов и значения, но не схему.** У всех пяти одинаковы набор и порядок 51 свойства `Configuration.xml`, порядок групп `ChildObjects`, таблица суффиксов `ConfigDumpInfo` ([§3.3](#33-структура-записей-metadata)). Различаются: наличие `Ext/ClientApplicationInterface.xml` и `MainSectionPicture` (только Taxi), `Interfaces/` ([§6.18](#618-interface--интерфейс-82)), значения `DefaultRunMode` (`ManagedApplication` / `OrdinaryApplication`), `InterfaceCompatibilityMode` (`Taxi` / `TaxiEnableVersion8_2` / `Version8_2`), `CompatibilityMode` (`Version8_2_13` … `Version8_3_12`).
- **BOM.** Файлы `2.11` — в UTF-8 **с BOM** (`EF BB BF`): все `.xml`, `.bsl`, а также `Package.bin` XDTO, `ParentConfigurations.bin`, `Interface.bin`. Наличие BOM признаком версии не является.
- **Парсер не должен зависеть от номера версии**: принимать любую `version` из диапазона `2.11`–`2.21`, читать необязательные элементы как необязательные и не требовать тегов, появившихся позже. Номер версии полезен только для генерации (что писать) и для сверки частей одного объекта (см. ниже).

Чего **нет** в `2.11` по сравнению с `2.17` (проверено поиском по всем пяти выгрузкам — 0 вхождений):

| Элемент | Где | Появился |
|---|---|---|
| `URLExternalDataStorage` | `Configuration.xml` | 2.12–2.13 (в 2.13 уже есть) |
| `DatabaseTablespacesUseMode`, `DefaultReportAppearanceTemplate` | `Configuration.xml` | 2.14–2.16 |
| `AllowedIncomingShareRequestTypes` | `Configuration.xml` | 2.17 |
| `BackgroundAudioRecording` … `AllIncomingShareRequestsTypesProcessing` (9 записей) | `UsedMobileApplicationFunctionalities` | 2.12–2.17 (в 2.11 — 28 записей, в 2.17 — 37) |
| `UseOneCommand` | свойство подсистемы | ≤ 2.17 (точнее не установлено) |
| `TypeReductionMode` | стандартные реквизиты, измерения РС | 2.18 |
| `LineNumberLength` | табличные части | 2.20 |
| `Bot` | `ChildObjects` | тип есть с 8.3.18, но в выгрузках не встретился — проверить нельзя |

**Версия согласована внутри объекта, а не во всей выгрузке.** Штамп `version` стоит в корне каждого XML выгрузки, кроме тел макетов табличного документа и СКД, `WSDefinition.xml` и `ClientApplicationInterface.xml`. Платформа при загрузке сверяет штамп тела `X/Ext/*.xml` с его дескриптором `X.xml` и отвергает объект, чьи части в разных версиях: «Версия формата загружаемого файла … отличается от версии формата ранее загруженных файлов». У заимствованной формы расширения сверяется и вложенный `<BaseForm version=…>`. Форма и макет — отдельные объекты (`Forms/F.xml` + `Forms/F/Ext/Form.xml`), от владельца не зависят. Конфигурация — такой же объект: `Configuration.xml` + `Ext/*.xml` (`CommandInterface`, `MainSectionCommandInterface`, `HomePageWorkArea`, `Splash`, `MainSectionPicture`, `Logo`). Объекты разных версий между собой платформа грузит, если ни один не новее её самой («Неизвестная версия формата N загружаемого файла»); обратная выгрузка перештамповывает всё версией платформы. Измерено на 8.3.27.1859, Full и Partial, конфигурация, расширение и внешняя обработка:

| Расхождение | Загрузка |
|---|---|
| Тело `X/Ext/*.xml` ≠ дескриптор `X.xml` (Form, Rights, Help, Predefined, ExchangePlanContent, JobSchedule, Style, ExtPicture, CommandInterface, тела макетов GraphicalSchema и HTML) — в любую сторону | отказ |
| `Ext/*.xml` конфигурации ≠ `Configuration.xml` | отказ |
| `<BaseForm version>` заимствованной формы ≠ дескриптор формы | отказ |
| Объект со всеми своими частями в `2.18` в выгрузке `2.20` (типично после мержа веток, выгруженных разными платформами) | грузится |
| `Configuration.xml` со своими `Ext/*.xml` в `2.18`, объекты в `2.20` | грузится |

Отсюда уровни в валидаторах: расхождение части со своим дескриптором — ошибка (`meta-validate` 24 обходит объект с формами и макетами, `cf-validate` 10, `cfe-validate` 17, `epf-validate` 11, `form-validate` 14, `interface-validate` 14, `subsystem-validate` 14, `role-validate`); расхождение с якорем выгрузки (`Configuration.xml` или корень EPF/ERF) — предупреждение о неоднородной выгрузке. Генераторы тела берут версию из дескриптора объекта, если он есть (`template-add`, `help-add`).

```xml
<MetaDataObject ... version="2.17">
<MetaDataObject ... version="2.21">
```

### 7.2. Что появилось в каждой версии

| Версия | Изменения |
|--------|-----------|
| `2.18` | `TypeReductionMode` у стандартных реквизитов и измерений регистров сведений; `TextToSpeech` в `UsedMobileApplicationFunctionalities`; три редких свойства форм (`ViewModeApplicationOnSetReportResult`, `ReportResultViewMode`, `UseForFoldersAndItems`) |
| `2.19` | Новых тегов нет. По данным upstream роли перестали писать право, совпадающее с `setForNewObjects`; на выгрузках 2.11 это уже так (см. [1c-role-spec.md](1c-role-spec.md#версии-формата)) — парсер достраивает умолчания для любой версии |
| `2.20` | `LineNumberLength` у табличных частей |
| `2.21` | Пространство имён `xmlns:pal` в шапке; `Color` у значений перечислений; `AuxiliaryVariantForm`; `UseInInterfaceCompatibilityMode`; блок свойств интерфейса 8.5 в `Configuration.xml` (`MainClientApplicationWindowInterfaceVariant`, `ClientApplicationTheme`, `ClientApplicationWindowsOpenVariant`, `Version85InterfaceMigrationMode`, `Caption`/`ShortCaption`, восемь `Auxiliary*Form`) |

Ниже `2.17` дельта снята по пустой конфигурации в двух точках, 2.13 (8.3.20) и 2.16 (8.3.23):

| Переход | Что появилось в `Configuration.xml` |
|---|---|
| `2.13` → `2.16` | `DatabaseTablespacesUseMode`, `DefaultReportAppearanceTemplate` — на какой из ступеней 2.14–2.16, не установлено |
| `2.16` → `2.17` | `AllowedIncomingShareRequestTypes` |

Это свойства корня конфигурации, а не объектов метаданных, поэтому в реестр «тег → минимальная версия» (`meta-validate`, проверка 18) они не идут: он про объекты. Внутри проверенного диапазона `AllowedIncomingShareRequestTypes` существует всегда, так что гейт по версии для него не нужен.

Три свойства форм — не новые возможности, а изменение **дефолта эмиссии**: платформа 8.3.24 их принимает и сохраняет при роундтрипе, просто не пишет сама. `TypeReductionMode`, наоборот, свойство новое — 8.3.24 молча отбраковывает его при загрузке («Свойство не входит в состав объекта метаданных», при этом exit 0).

`TextToSpeech` — третья, самая жёсткая категория: на 8.3.24 его присутствие роняет загрузку («Ошибка XDTO в файле - Configuration.xml, при чтении свойства»), а не отбраковывается молча. Это последняя, 38-я запись `UsedMobileApplicationFunctionalities` (в `2.17` их 37); значение значимое — `true` переживает роундтрип. Пропуск тега на `2.18`+ ошибкой не является, но платформа допишет его со значением `false` и роундтрип разойдётся. Замерено выгрузками пустой ИБ шести платформ и роликами загрузки на 8.3.24/8.3.25.

### 7.3. Configuration.xml — Properties

Набор свойств Properties **идентичен** во всех версиях `2.17`–`2.20` (в `2.21` добавлен блок свойств интерфейса 8.5, см. [§7.2](#72-что-появилось-в-каждой-версии)). В `2.11` свойств 51 — нет `URLExternalDataStorage`, `DatabaseTablespacesUseMode`, `DefaultReportAppearanceTemplate`, `AllowedIncomingShareRequestTypes` (см. [§7.1](#71-лестница-версий)). `ConfigurationExtensionCompatibilityMode` платформа при выгрузке подставляет **свой собственный** (8.3.25 пишет `Version8_3_25`, 8.3.27 — `Version8_3_27`) даже если конфигурация не менялась, — при диффе двух дампов это выглядит как правка конфигурации, но ею не является.

### 7.4. Configuration.xml — ChildObjects

Порядок типов между версиями не меняется, а вот набор — растёт: `Bot` доступен с платформы 8.3.18,
`PaletteColor` — с 8.5. Версия появления указана в колонке «Описание» таблицы порядка типов.
Конфигурация на более старой платформе просто не содержит таких групп; позиция типа, когда он есть,
одна и та же (замерено: 8.3.27 и 8.5.1 ставят `Bot` сразу за `DefinedType`).

### 7.5. ConfigDumpInfo.xml и Ext/ файлы

В `ConfigDumpInfo.xml`, `CommandInterface.xml`, `HomePageWorkArea.xml` меняется только атрибут `version`. Структура не изменилась.

### 7.6. Форматирование XML

Стиль пустых элементов (`<Comment/>` против `<Comment />`) признаком версии **не является** — он различается и между дампами одной версии формата. Платформа принимает оба варианта; опираться на него нельзя.

---

## 8. Пространства имён XML

Полный набор namespace, используемых в Configuration.xml:

| Префикс | URI | Назначение |
|---------|-----|------------|
| *(default)* | `http://v8.1c.ru/8.3/MDClasses` | Метаданные объектов |
| `v8` | `http://v8.1c.ru/8.1/data/core` | Ядро данных (типы, LocalString) |
| `xr` | `http://v8.1c.ru/8.3/xcf/readable` | Человекочитаемые ссылки |
| `xs` | `http://www.w3.org/2001/XMLSchema` | XML Schema типы |
| `xsi` | `http://www.w3.org/2001/XMLSchema-instance` | Атрибуты xsi:type, xsi:nil |
| `app` | `http://v8.1c.ru/8.2/managed-application/core` | Управляемое приложение |
| `cfg` | `http://v8.1c.ru/8.1/data/enterprise/current-config` | Ссылочные типы конфигурации |
| `v8ui` | `http://v8.1c.ru/8.1/data/ui` | UI-элементы (цвета, шрифты) |
| `style` | `http://v8.1c.ru/8.1/data/ui/style` | Стили |
| `sys` | `http://v8.1c.ru/8.1/data/ui/fonts/system` | Системные шрифты |
| `web` | `http://v8.1c.ru/8.1/data/ui/colors/web` | Web-цвета |
| `win` | `http://v8.1c.ru/8.1/data/ui/colors/windows` | Windows-цвета |
| `xen` | `http://v8.1c.ru/8.3/xcf/enums` | Перечисления формата |
| `xpr` | `http://v8.1c.ru/8.3/xcf/predef` | Предопределённые элементы |
| `ent` | `http://v8.1c.ru/8.1/data/enterprise` | Предприятие |
| `cmi` | `http://v8.1c.ru/8.2/managed-application/cmi` | Командный интерфейс |
| `lf` | `http://v8.1c.ru/8.2/managed-application/logform` | Логические формы |
