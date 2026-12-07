#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MCP инструменты для обзора метаданных конфигурации 1С.

Предоставляет 2 инструмента:
- list_metadata_objects - список объектов конфигурации (сводка по типам или перечень объектов типа)
- find_object_references - где используется объект (метаданные + код)
"""

import sys
import os
import re
from collections import Counter, defaultdict
from typing import Any, Callable, Dict, Iterator, List, Optional

# Добавляем путь к родительской директории для импорта config
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue
import logging

from config import QDRANT_HOST, QDRANT_PORT, COLLECTION_OBJECTS, SQL_TABLE_NAME_PATTERN

logger = logging.getLogger(__name__)

qdrant_client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)

# Тип объекта -> имя менеджера в коде (Справочники.Номенклатура)
MANAGER_NAMES = {
    "Справочник": "Справочники",
    "Документ": "Документы",
    "Перечисление": "Перечисления",
    "РегистрСведений": "РегистрыСведений",
    "РегистрНакопления": "РегистрыНакопления",
    "РегистрБухгалтерии": "РегистрыБухгалтерии",
    "РегистрРасчета": "РегистрыРасчета",
    "ПланВидовХарактеристик": "ПланыВидовХарактеристик",
    "ПланСчетов": "ПланыСчетов",
    "ПланВидовРасчета": "ПланыВидовРасчета",
    "ПланОбмена": "ПланыОбмена",
    "БизнесПроцесс": "БизнесПроцессы",
    "Задача": "Задачи",
    "Константа": "Константы",
    "Обработка": "Обработки",
    "Отчет": "Отчеты",
    "ЖурналДокументов": "ЖурналыДокументов",
    "РегламентноеЗадание": "РегламентныеЗадания",
    "Последовательность": "Последовательности",
    "КритерийОтбора": "КритерииОтбора",
    "ХранилищеНастроек": "ХранилищаНастроек",
    "ВнешнийИсточникДанных": "ВнешниеИсточникиДанных",
}

MAX_LIST_LIMIT = 2000


def _scroll(collection: str, scroll_filter: Optional[Filter], payload_fields: List[str],
            page_size: int = 500) -> Iterator[Dict[str, Any]]:
    """Постраничный обход коллекции, только нужные поля payload."""
    offset = None
    while True:
        points, next_offset = qdrant_client.scroll(
            collection_name=collection,
            scroll_filter=scroll_filter,
            limit=page_size,
            offset=offset,
            with_payload=payload_fields,
            with_vectors=False
        )
        for point in points:
            yield point.payload or {}
        if not points or next_offset is None:
            break
        offset = next_offset


def _field(item: Dict[str, Any], ru: str, en: str, default: Any = "") -> Any:
    return item.get(ru, item.get(en, default))


def _split_types(type_str: str) -> List[str]:
    return [t.strip() for t in (type_str or "").split(",") if t.strip()]


def list_metadata_objects(object_type: Optional[str] = None, name_filter: Optional[str] = None,
                          limit: int = 200) -> str:
    """
    Список объектов конфигурации.

    Без object_type - сводка: сколько объектов каждого типа загружено.
    С object_type - перечень объектов этого типа (имя, синоним, модулей).
    """
    try:
        limit = max(1, min(limit, MAX_LIST_LIMIT))
        needle = name_filter.lower() if name_filter else None

        if not object_type:
            counts = Counter()
            for payload in _scroll(COLLECTION_OBJECTS, None, ["object_type", "object_name", "friendly_name"]):
                if needle and needle not in payload.get("object_name", "").lower() \
                        and needle not in (payload.get("friendly_name") or "").lower():
                    continue
                counts[payload.get("object_type", "?")] += 1

            if not counts:
                return "❌ Объекты не найдены. Проверьте, что конфигурация загружена (diagnose_database)."

            output = [f"Объектов в конфигурации: {sum(counts.values())}"
                      + (f" (фильтр: «{name_filter}»)" if name_filter else ""), "",
                      "| Тип объекта | Количество |", "|---|---|"]
            for obj_type, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
                output.append(f"| {obj_type} | {count} |")
            output += ["", "💡 Перечень объектов типа: list_metadata_objects(object_type=\"Справочник\")"]
            return "\n".join(output)

        type_filter = Filter(must=[FieldCondition(key="object_type", match=MatchValue(value=object_type))])
        items = []
        for payload in _scroll(COLLECTION_OBJECTS, type_filter,
                               ["object_name", "friendly_name", "modules_count", "comment"]):
            name = payload.get("object_name", "")
            synonym = payload.get("friendly_name") or ""
            if needle and needle not in name.lower() and needle not in synonym.lower():
                continue
            items.append((name, synonym, payload.get("modules_count", 0)))

        if not items:
            return (f"❌ Объекты типа «{object_type}» не найдены"
                    + (f" по фильтру «{name_filter}»" if name_filter else "")
                    + ". Сводка по типам: list_metadata_objects()")

        items.sort(key=lambda it: it[0].lower())
        shown = items[:limit]
        output = [f"{object_type}: {len(items)} объект(ов)"
                  + (f", показано {len(shown)}" if len(shown) < len(items) else "")
                  + (f" (фильтр: «{name_filter}»)" if name_filter else ""), ""]
        for name, synonym, modules_count in shown:
            line = f"- {name}"
            if synonym and synonym != name:
                line += f" — {synonym}"
            if modules_count:
                line += f" (модулей: {modules_count})"
            output.append(line)
        if len(shown) < len(items):
            output += ["", f"... ещё {len(items) - len(shown)}. Уточните name_filter или увеличьте limit (до {MAX_LIST_LIMIT})."]
        output += ["", "💡 Структура объекта: get_object_metadata(тип, имя)"]
        return "\n".join(output)

    except Exception as e:
        logger.error(f"Ошибка list_metadata_objects: {e}", exc_info=True)
        return f"❌ Ошибка получения списка объектов: {e}"


def _object_exists(object_type: str, object_name: str) -> bool:
    """Объект есть в индексе метаданных (при ошибке Qdrant - считаем, что есть: проверка не должна мешать)."""
    try:
        return qdrant_client.count(
            collection_name=COLLECTION_OBJECTS, exact=True,
            count_filter=Filter(must=[FieldCondition(key="object_type", match=MatchValue(value=object_type)),
                                      FieldCondition(key="object_name", match=MatchValue(value=object_name))]),
        ).count > 0
    except Exception:
        logger.exception("find_object_references: проверка объекта")
        return True


def _metadata_references(object_type: str, object_name: str) -> List[Dict[str, str]]:
    """Ссылки на объект в метаданных: типы реквизитов, владельцы, ввод на основании, движения."""
    full_name = f"{object_type}.{object_name}"
    refs = []

    fields = ["object_type", "object_name", "attributes", "tabular_sections", "register_info", "relationships",
              "form_attributes", "dcs", "sources", "event", "handler"]
    for obj in _scroll(COLLECTION_OBJECTS, None, fields, page_size=200):
        source = f"{obj.get('object_type', '')}.{obj.get('object_name', '')}"

        # Подписка на событие с источником - сам объект (D4); обработчик - процедура общего модуля
        sources = obj.get("sources") or []
        if full_name in sources or f"{object_type} (все)" in sources:
            scope = "" if full_name in sources else f" (на ВСЕ объекты вида «{object_type}», набор типов)"
            refs.append({"source": source, "where": f"Подписка на событие {obj.get('event', '')}{scope} "
                                                    f"→ {obj.get('handler', '')}"})
        if object_type == "ОбщийМодуль" and (obj.get("handler") or "").startswith(f"ОбщийМодуль.{object_name}."):
            refs.append({"source": source, "where": f"Обработчик {obj.get('handler')}"})

        # Формы и СКД объекта ссылаются на него самого постоянно - их тоже показываем (D2, D3)
        for item in obj.get("form_attributes") or []:
            if full_name in _split_types(_field(item, "Тип", "type")):
                refs.append({"source": source, "where": f"Форма {_field(item, 'Форма', 'form')} → "
                                                        f"реквизит/поле {_field(item, 'Имя', 'name')}"})
        for dcs in obj.get("dcs") or []:
            template = _field(dcs, "Макет", "template")
            for item in _field(dcs, "Поля", "fields", []) or []:
                if full_name in _split_types(_field(item, "Тип", "type")):
                    refs.append({"source": source, "where": f"СКД {template} → поле {_field(item, 'Имя', 'name')}"})
            for item in _field(dcs, "Параметры", "parameters", []) or []:
                if full_name in _split_types(_field(item, "Тип", "type")):
                    refs.append({"source": source, "where": f"СКД {template} → параметр {_field(item, 'Имя', 'name')}"})

        if source == full_name:
            continue

        def check_fields(items: List[Dict[str, Any]], location: str):
            for item in items or []:
                if full_name in _split_types(_field(item, "Тип", "type")):
                    refs.append({"source": source, "where": f"{location} {_field(item, 'Имя', 'name')}"})

        check_fields(obj.get("attributes"), "Реквизит")
        for ts in obj.get("tabular_sections") or []:
            check_fields(_field(ts, "Реквизиты", "attributes", []), f"ТЧ {_field(ts, 'Имя', 'name')} → реквизит")
        register_info = obj.get("register_info") or {}
        check_fields(register_info.get("dimensions"), "Измерение")
        check_fields(register_info.get("resources"), "Ресурс")

        relationships = obj.get("relationships") or {}
        for key, caption in (("owners", "Владелец"), ("based_on", "Ввод на основании"),
                             ("register_records", "Движения")):
            values = relationships.get(key) or []
            if full_name in values or object_name in values:
                refs.append({"source": source, "where": caption})

    return refs


# Английские имена видов и менеджеров (код на английском языке встроенного языка)
ENGLISH_NAMES = {
    "Справочник": ("Catalog", "Catalogs"),
    "Документ": ("Document", "Documents"),
    "Перечисление": ("Enum", "Enums"),
    "РегистрСведений": ("InformationRegister", "InformationRegisters"),
    "РегистрНакопления": ("AccumulationRegister", "AccumulationRegisters"),
    "РегистрБухгалтерии": ("AccountingRegister", "AccountingRegisters"),
    "РегистрРасчета": ("CalculationRegister", "CalculationRegisters"),
    "ПланВидовХарактеристик": ("ChartOfCharacteristicTypes", "ChartsOfCharacteristicTypes"),
    "ПланСчетов": ("ChartOfAccounts", "ChartsOfAccounts"),
    "ПланВидовРасчета": ("ChartOfCalculationTypes", "ChartsOfCalculationTypes"),
    "ПланОбмена": ("ExchangePlan", "ExchangePlans"),
    "БизнесПроцесс": ("BusinessProcess", "BusinessProcesses"),
    "Задача": ("Task", "Tasks"),
    "Константа": ("Constant", "Constants"),
    "Обработка": ("DataProcessor", "DataProcessors"),
    "Отчет": ("Report", "Reports"),
    "ЖурналДокументов": ("DocumentJournal", "DocumentJournals"),
    "Последовательность": ("Sequence", "Sequences"),
}

# Вид объекта -> коллекция метаданных в коде: Метаданные.<Коллекция>.<Имя> / Metadata.<Collection>.<Name>.
# Свойства ОбъектМетаданныхКонфигурация типа КоллекцияОбъектовМетаданных (синтакс-помощник платформы).
METADATA_COLLECTIONS = {
    "HTTPСервис": ("HTTPСервисы", "HTTPServices"),
    "WSСсылка": ("WSСсылки", "WSReferences"),
    "WebСервис": ("WebСервисы", "WebServices"),
    "БизнесПроцесс": ("БизнесПроцессы", "BusinessProcesses"),
    "ВнешнийИсточникДанных": ("ВнешниеИсточникиДанных", "ExternalDataSources"),
    "ГруппаКоманд": ("ГруппыКоманд", "CommandGroups"),
    "Документ": ("Документы", "Documents"),
    "ЖурналДокументов": ("ЖурналыДокументов", "DocumentJournals"),
    "Задача": ("Задачи", "Tasks"),
    "Интерфейс": ("Интерфейсы", "Interfaces"),
    "Константа": ("Константы", "Constants"),
    "КритерийОтбора": ("КритерииОтбора", "FilterCriteria"),
    "НумераторДокументов": ("НумераторыДокументов", "DocumentNumerators"),
    "Обработка": ("Обработки", "DataProcessors"),
    "ОбщаяКартинка": ("ОбщиеКартинки", "CommonPictures"),
    "ОбщаяКоманда": ("ОбщиеКоманды", "CommonCommands"),
    "ОбщийМакет": ("ОбщиеМакеты", "CommonTemplates"),
    "ОбщийМодуль": ("ОбщиеМодули", "CommonModules"),
    "ОбщийРеквизит": ("ОбщиеРеквизиты", "CommonAttributes"),
    "ОбщаяФорма": ("ОбщиеФормы", "CommonForms"),
    "ОпределяемыйТип": ("ОпределяемыеТипы", "DefinedTypes"),
    "Отчет": ("Отчеты", "Reports"),
    "ПакетXDTO": ("ПакетыXDTO", "XDTOPackages"),
    "ПараметрСеанса": ("ПараметрыСеанса", "SessionParameters"),
    "ПараметрФункциональныхОпций": ("ПараметрыФункциональныхОпций", "FunctionalOptionsParameters"),
    "Перечисление": ("Перечисления", "Enums"),
    "ПланВидовРасчета": ("ПланыВидовРасчета", "ChartsOfCalculationTypes"),
    "ПланВидовХарактеристик": ("ПланыВидовХарактеристик", "ChartsOfCharacteristicTypes"),
    "ПланОбмена": ("ПланыОбмена", "ExchangePlans"),
    "ПланСчетов": ("ПланыСчетов", "ChartsOfAccounts"),
    "ПодпискаНаСобытие": ("ПодпискиНаСобытия", "EventSubscriptions"),
    "Подсистема": ("Подсистемы", "Subsystems"),
    "Последовательность": ("Последовательности", "Sequences"),
    "РегистрБухгалтерии": ("РегистрыБухгалтерии", "AccountingRegisters"),
    "РегистрНакопления": ("РегистрыНакопления", "AccumulationRegisters"),
    "РегистрРасчета": ("РегистрыРасчета", "CalculationRegisters"),
    "РегистрСведений": ("РегистрыСведений", "InformationRegisters"),
    "РегламентноеЗадание": ("РегламентныеЗадания", "ScheduledJobs"),
    "Роль": ("Роли", "Roles"),
    "Справочник": ("Справочники", "Catalogs"),
    "Стиль": ("Стили", "Styles"),
    "ФункциональнаяОпция": ("ФункциональныеОпции", "FunctionalOptions"),
    "ХранилищеНастроек": ("ХранилищаНастроек", "SettingsStorages"),
    "ЭлементСтиля": ("ЭлементыСтиля", "StyleItems"),
    "Язык": ("Языки", "Languages"),
}

# Виды, у которых есть таблицы в базе: для них ищется и имя таблицы/представления SQL (SQL_TABLE_NAME_PATTERN)
SQL_TABLE_KINDS = {"Справочник", "Документ", "Перечисление", "РегистрСведений", "РегистрНакопления",
                   "РегистрБухгалтерии", "РегистрРасчета", "ПланВидовХарактеристик", "ПланСчетов",
                   "ПланВидовРасчета", "ПланОбмена", "БизнесПроцесс", "Задача", "Константа", "Последовательность"}

_ID = r"A-Za-zА-Яа-яЁё0-9_"
DEFAULT_CODE_LIMIT = 200
MAX_CODE_LIMIT = 2000


def _code_patterns(object_type: str, object_name: str) -> List[Dict[str, str]]:
    """Варианты обращения к объекту: [{text, kind}], kind - code (код и запросы 1С) или sql (имя таблицы)."""
    collection = METADATA_COLLECTIONS.get(object_type)
    # Обращение к метаданным объекта (реквизиты, типы): «Метаданные.» - только перед коллекцией и именем объекта,
    # поэтому объект с именем «Метаданные» (Метаданные.Справочники.Метаданные) тоже находится, а чужие - нет
    meta = [f"Метаданные.{collection[0]}.{object_name}", f"Metadata.{collection[1]}.{object_name}"] if collection else []
    if object_type == "ОбщийМодуль":
        return [{"text": f"{object_name}.", "kind": "code"}] + [{"text": t, "kind": "code"} for t in meta]
    patterns = []
    manager = MANAGER_NAMES.get(object_type)
    if manager:
        patterns.append(f"{manager}.{object_name}")  # Справочники.X.НайтиПоКоду(...)
    patterns.append(f"{object_type}.{object_name}")  # запросы, Тип("Справочник.X")
    eng = ENGLISH_NAMES.get(object_type)
    if eng:
        patterns += [f"{eng[1]}.{object_name}", f"{eng[0]}.{object_name}"]
    patterns += meta
    result = [{"text": p, "kind": "code"} for p in patterns]
    if SQL_TABLE_NAME_PATTERN and object_type in SQL_TABLE_KINDS:
        result.append({"text": SQL_TABLE_NAME_PATTERN.format(type=object_type, name=object_name), "kind": "sql"})
    return result


def _pattern_regex(item: Dict[str, str]) -> str:
    text = re.escape(item["text"])
    if item["kind"] == "sql":
        # Документ_Счет и таблицы его табличных частей (Документ_Счет_Товары), но не Документ_СчетВходящий
        return rf"(?<![{_ID}]){text}(?![A-Za-zА-Яа-яЁё0-9])"
    if item["text"].endswith("."):  # общий модуль: ИмяМодуля.Метод
        return rf"(?<![{_ID}.]){text}"
    return rf"(?<![{_ID}.]){text}(?![{_ID}])"


def code_references(object_type: str, object_name: str, code_search: Callable) -> Dict[str, Any]:
    """Строки кода с обращением к объекту. code_search(regex) -> [{object_type, object_name, module_name,
    line, text, proc}] - точный поиск по тексту модулей (без учёта регистра)."""
    patterns = _code_patterns(object_type, object_name)
    combined = re.compile("|".join(f"(?:{_pattern_regex(p)})" for p in patterns), re.IGNORECASE)
    sql_res = [re.compile(_pattern_regex(p), re.IGNORECASE) for p in patterns if p["kind"] == "sql"]
    own = (object_type, object_name)
    hits, commented = [], []
    for h in code_search(combined):
        if h["text"].strip().startswith("//"):
            commented.append(h)
            continue
        h = dict(h)
        h["sql"] = any(r.search(h["text"]) for r in sql_res)
        h["own"] = (h["object_type"], h["object_name"]) == own
        hits.append(h)
    return {"patterns": patterns, "hits": hits, "commented": commented}


def _format_code_section(code: Dict[str, Any], limit: int, offset: int, source: str) -> List[str]:
    hits = code["hits"]
    patterns = ", ".join(f"`{p['text']}`" + (" (SQL)" if p["kind"] == "sql" else "") for p in code["patterns"])
    # процедура -> строки; порядок - как в выдаче поиска (тип, объект, модуль, строка)
    procs: Dict[tuple, Dict[str, Any]] = {}
    for h in hits:
        key = (h["object_type"], h["object_name"], h["module_name"], h["proc"] or "")
        item = procs.setdefault(key, {"lines": [], "sql": False, "own": h["own"]})
        item["lines"].append(h["line"])
        item["sql"] = item["sql"] or h["sql"]
    modules = {(k[0], k[1], k[2]) for k in procs}
    sql_procs = sum(1 for v in procs.values() if v["sql"])
    keys = list(procs)
    page = keys[offset:offset + limit]
    out = [f"## Код ({len(hits)} строк в {len(procs)} процедурах, {len(modules)} модулях"
           + (f"; с именем таблицы SQL: {sql_procs} процедур" if sql_procs else "") + ")", "",
           f"Поиск: {patterns}, без учёта регистра. Источник: {source}", ""]
    commented = code.get("commented") or []
    if commented:
        where = sorted({f"{h['object_type']}.{h['object_name']}" + (f".{h['proc']}" if h["proc"] else "")
                        for h in commented})
        out += [f"В закомментированных строках (не считаются): {len(commented)} строк - "
                + ", ".join(where[:10]) + (f" и ещё {len(where) - 10}" if len(where) > 10 else ""), ""]
    if not procs:
        out += ["Обращений в коде не найдено.", ""]
        return out
    if offset >= len(keys):
        out += [f"offset={offset} за концом списка: процедур с обращениями {len(keys)}; "
                f"первая страница - offset=0", ""]
        return out
    if offset or len(page) < len(keys):
        out += [f"Показаны процедуры {offset + 1}-{offset + len(page)} из {len(keys)}.", ""]
    current = None
    for key in page:
        module = f"{key[0]}.{key[1]} / {key[2]}"
        if module != current:
            own = " (сам объект)" if procs[key]["own"] else ""
            out.append(f"- **{module}**{own}")
            current = module
        item = procs[key]
        lines = item["lines"]
        lines_txt = ", ".join(str(n) for n in lines[:8]) + (f" … ещё {len(lines) - 8}" if len(lines) > 8 else "")
        name = key[3] or "(вне процедур)"
        out.append(f"   - {name}: стр. {lines_txt}" + ("  [SQL]" if item["sql"] else ""))
    if offset + len(page) < len(keys):
        out += ["", f"… ещё {len(keys) - offset - len(page)} процедур: "
                    f"find_object_references(..., offset={offset + len(page)})"]
    out.append("")
    return out


def find_object_references(object_type: str, object_name: str, include_code: bool = True,
                           code_search: Optional[Callable] = None, code_source: str = "",
                           limit: int = DEFAULT_CODE_LIMIT, offset: int = 0) -> str:
    """Где используется объект: в метаданных других объектов и в коде процедур."""
    try:
        full_name = f"{object_type}.{object_name}"
        if not _object_exists(object_type, object_name):
            return (f"❌ Объект {full_name} не найден в конфигурации (в индексе). Имя и тип - как в "
                    f"конфигураторе: search_1c_objects(\"{object_name}\") или list_metadata_objects(\"{object_type}\")")
        output = [f"# Использование {full_name}", ""]

        meta_refs = _metadata_references(object_type, object_name)
        sources_count = len({ref["source"] for ref in meta_refs})
        meta_block = []
        if meta_refs:
            meta_block += [f"## Метаданные ({len(meta_refs)} ссылок в {sources_count} объектах)", ""]
            grouped = defaultdict(list)
            for ref in meta_refs:
                grouped[ref["source"]].append(ref["where"])
            for source in sorted(grouped):
                meta_block.append(f"- **{source}**: {', '.join(grouped[source])}")
        else:
            # Пустой блок метаданных - не первым: «0 ссылок» в начале ответа читается как «объект не используется»
            hint = (" - для этого вида это обычно: на него не ссылаются типы реквизитов, обращения - в коде"
                    if object_type not in SQL_TABLE_KINDS or object_type.startswith("Регистр") else "")
            meta_block += [f"## Метаданные: ссылок в типах реквизитов, владельцах, основаниях, подписках нет{hint}"]
        meta_block.append("")

        code_block = []
        if include_code and code_search:
            limit = max(1, min(int(limit or DEFAULT_CODE_LIMIT), MAX_CODE_LIMIT))
            offset = max(0, int(offset or 0))
            code_block = _format_code_section(code_references(object_type, object_name, code_search),
                                              limit, offset, code_source)
        output += (meta_block + code_block) if meta_refs else (code_block + meta_block)

        output.append("💡 Код процедуры: find_procedure_code(тип, имя, процедура); строки с контекстом: "
                      "search_code_text(\"Имя\", object_name=...). Динамические обращения "
                      "(Метаданные.Справочники[Имя], имя в переменной) не находятся.")
        return "\n".join(output)

    except Exception as e:
        logger.error(f"Ошибка find_object_references: {e}", exc_info=True)
        return f"❌ Ошибка поиска ссылок: {e}"
