"""Нормализация фильтров инструментов: вид объекта и имя модуля (аудит API 09.12, п.1).

Неверный фильтр («Справочники», «Catalog», «Отчёт», «ManagerModule») раньше давал пустой результат, неотличимый
от «объекта нет». Синонимы приводятся к имени из индекса (единственное число, по-русски), а неизвестное значение
дает ошибку с перечнем допустимых - агент не делает уверенный ложный вывод «такого нет».
"""
import difflib
from typing import Iterable, Optional

# Вид объекта в индексе (парсер: INIT/parser/parse_1c_conf.py, OBJECT_TYPES) -> (множественное, англ., англ. мн.)
OBJECT_TYPE_NAMES = {
    "Справочник": ("Справочники", "Catalog", "Catalogs"),
    "Документ": ("Документы", "Document", "Documents"),
    "РегистрСведений": ("РегистрыСведений", "InformationRegister", "InformationRegisters"),
    "РегистрНакопления": ("РегистрыНакопления", "AccumulationRegister", "AccumulationRegisters"),
    "РегистрБухгалтерии": ("РегистрыБухгалтерии", "AccountingRegister", "AccountingRegisters"),
    "РегистрРасчета": ("РегистрыРасчета", "CalculationRegister", "CalculationRegisters"),
    "Константа": ("Константы", "Constant", "Constants"),
    "Перечисление": ("Перечисления", "Enum", "Enums"),
    "ОбщийМодуль": ("ОбщиеМодули", "CommonModule", "CommonModules"),
    "ПланВидовХарактеристик": ("ПланыВидовХарактеристик", "ChartOfCharacteristicTypes",
                               "ChartsOfCharacteristicTypes"),
    "ПланСчетов": ("ПланыСчетов", "ChartOfAccounts", "ChartsOfAccounts"),
    "ПланВидовРасчета": ("ПланыВидовРасчета", "ChartOfCalculationTypes", "ChartsOfCalculationTypes"),
    "ПланОбмена": ("ПланыОбмена", "ExchangePlan", "ExchangePlans"),
    "Обработка": ("Обработки", "DataProcessor", "DataProcessors"),
    "Отчет": ("Отчеты", "Report", "Reports"),
    "ОбщаяФорма": ("ОбщиеФормы", "CommonForm", "CommonForms"),
    "РегламентноеЗадание": ("РегламентныеЗадания", "ScheduledJob", "ScheduledJobs"),
    "ПодпискаНаСобытие": ("ПодпискиНаСобытия", "EventSubscription", "EventSubscriptions"),
    "WebСервис": ("WebСервисы", "WebService", "WebServices"),
    "HTTPСервис": ("HTTPСервисы", "HTTPService", "HTTPServices"),
    "WSСсылка": ("WSСсылки", "WSReference", "WSReferences"),
    "БизнесПроцесс": ("БизнесПроцессы", "BusinessProcess", "BusinessProcesses"),
    "Задача": ("Задачи", "Task", "Tasks"),
    "ЖурналДокументов": ("ЖурналыДокументов", "DocumentJournal", "DocumentJournals"),
    "Последовательность": ("Последовательности", "Sequence", "Sequences"),
    "НумераторДокументов": ("НумераторыДокументов", "DocumentNumerator", "DocumentNumerators"),
    "КритерийОтбора": ("КритерииОтбора", "FilterCriterion", "FilterCriteria"),
    "ХранилищеНастроек": ("ХранилищаНастроек", "SettingsStorage", "SettingsStorages"),
    "СервисИнтеграции": ("СервисыИнтеграции", "IntegrationService", "IntegrationServices"),
    "ПакетXDTO": ("ПакетыXDTO", "XDTOPackage", "XDTOPackages"),
    "ВнешнийИсточникДанных": ("ВнешниеИсточникиДанных", "ExternalDataSource", "ExternalDataSources"),
    "Бот": ("Боты", "Bot", "Bots"),
    "WebSocketКлиент": ("WebSocketКлиенты", "WebSocketClient", "WebSocketClients"),
    "ОбщаяКоманда": ("ОбщиеКоманды", "CommonCommand", "CommonCommands"),
    "ГруппаКоманд": ("ГруппыКоманд", "CommandGroup", "CommandGroups"),
    "ОбщийМакет": ("ОбщиеМакеты", "CommonTemplate", "CommonTemplates"),
    "ОбщийРеквизит": ("ОбщиеРеквизиты", "CommonAttribute", "CommonAttributes"),
    "ПараметрСеанса": ("ПараметрыСеанса", "SessionParameter", "SessionParameters"),
    "ФункциональнаяОпция": ("ФункциональныеОпции", "FunctionalOption", "FunctionalOptions"),
    "ПараметрФункциональныхОпций": ("ПараметрыФункциональныхОпций", "FunctionalOptionsParameter",
                                    "FunctionalOptionsParameters"),
    "ОпределяемыйТип": ("ОпределяемыеТипы", "DefinedType", "DefinedTypes"),
    "Подсистема": ("Подсистемы", "Subsystem", "Subsystems"),
    "Роль": ("Роли", "Role", "Roles"),
    "ОбщаяКартинка": ("ОбщиеКартинки", "CommonPicture", "CommonPictures"),
    "Интерфейс": ("Интерфейсы", "Interface", "Interfaces"),
    "Стиль": ("Стили", "Style", "Styles"),
    "ЭлементСтиля": ("ЭлементыСтиля", "StyleItem", "StyleItems"),
    "Язык": ("Языки", "Language", "Languages"),
    "ЦветПалитры": ("ЦветаПалитры", "PaletteColor", "PaletteColors"),
    "Конфигурация": ("Configuration",),   # модули приложения/сеанса, справка конфигурации
}

# Частые виды - первыми в тексте ошибки
_COMMON_TYPES = ("Справочник", "Документ", "ОбщийМодуль", "Обработка", "Отчет", "РегистрСведений",
                 "РегистрНакопления", "Перечисление", "ОбщаяФорма", "РегламентноеЗадание", "Конфигурация")

# Имена модулей в индексе: английский вид модуля -> имя
MODULE_NAMES = {
    "ObjectModule": "МодульОбъекта",
    "ManagerModule": "МодульМенеджера",
    "RecordSetModule": "МодульНабораЗаписей",
    "ValueManagerModule": "МодульМенеджераЗначения",
    "CommonModule": "Модуль",
    "SessionModule": "МодульСеанса",
    "ExternalConnectionModule": "МодульВнешнегоСоединения",
    "ManagedApplicationModule": "МодульУправляемогоПриложения",
    "OrdinaryApplicationModule": "МодульОбычногоПриложения",
}
MODULE_NAMES_HINT = ("МодульОбъекта, МодульМенеджера, Модуль (общий модуль), МодульНабораЗаписей, "
                     "МодульМенеджераЗначения, МодульФормы_<ИмяФормы>, МодульКоманды_<ИмяКоманды>, "
                     "МодульСеанса, МодульУправляемогоПриложения, МодульОбычногоПриложения, МодульВнешнегоСоединения")


def _key(value: str) -> str:
    return value.strip().replace("ё", "е").replace("Ё", "Е").casefold()


_TYPE_ALIASES = {_key(alias): canon for canon, aliases in OBJECT_TYPE_NAMES.items()
                 for alias in (canon,) + aliases}
_MODULE_ALIASES = {_key(alias): name for en, name in MODULE_NAMES.items() for alias in (en, name)}


def normalize_object_type(value: str) -> Optional[str]:
    """Вид объекта как в индексе («Справочники», «Catalog», «Отчёт» -> «Справочник», «Отчет»); None - неизвестный."""
    return _TYPE_ALIASES.get(_key(value or ""))


def object_type_error(value: str) -> str:
    """Текст ошибки для неизвестного вида объекта: допустимые значения и ближайшее по написанию."""
    others = sorted(t for t in OBJECT_TYPE_NAMES if t not in _COMMON_TYPES)
    close = difflib.get_close_matches(value.strip(), list(OBJECT_TYPE_NAMES), n=1, cutoff=0.6)
    return (f"❌ Неизвестный тип объекта «{value}» - фильтр не применён, поиск не выполнялся "
            "(это не значит, что объекта нет)."
            + (f" Возможно, «{close[0]}»." if close else "")
            + "\nТип - в единственном числе, по-русски: " + ", ".join(_COMMON_TYPES + tuple(others))
            + ".\nМножественное число и английские имена (Справочники, Catalog) тоже принимаются.")


def normalize_module_name(value: str) -> str:
    """Имя модуля как в индексе («ManagerModule», «модульменеджера» -> «МодульМенеджера»); прочее - без изменений."""
    return _MODULE_ALIASES.get(_key(value or ""), (value or "").strip())


def module_key(value: str) -> str:
    """Ключ сравнения имен модулей: без учета регистра и ё/е."""
    return _key(value or "")


def module_name_error(value: str, known: Iterable[str]) -> Optional[str]:
    """Ошибка, если модуля с таким именем нет ни у одного объекта индекса; known пуст (индекс недоступен) - None."""
    known = {k for k in known if k}
    if not known or value in known:
        return None
    similar = sorted(k for k in known if k.startswith(value + "_"))[:5] or \
        difflib.get_close_matches(value, sorted(known), n=3, cutoff=0.7)
    return (f"❌ Модуля «{value}» нет ни у одного объекта - фильтр не применён, поиск не выполнялся "
            "(это не значит, что процедуры нет)."
            + (" Похожие: " + ", ".join(similar) + "." if similar else "")
            + f"\nИмена модулей: {MODULE_NAMES_HINT}. Без фильтра по модулю - поиск во всех модулях.")
