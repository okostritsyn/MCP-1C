# -*- coding: utf-8 -*-
"""Дополнительный разбор выгрузки для индекса 1c-rag (этапы D и E плана доработки):

  * D2 - реквизиты форм: управляемые (Form.xml) и обычные (поток "form" в Form.bin, типы - по TypeId);
  * D3 - схемы компоновки данных: поля, параметры, тексты запросов;
  * D4 - регламентные задания и подписки на события;
  * D7 - объявление процедуры/функции на нескольких строках;
  * E1 - вызовы хранимых процедур и функций SQL из кода (exec [dbo].[X], dbo.udf_X(...)).
"""
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

NS_V8 = "http://v8.1c.ru/8.1/data/core"
NS_MD = "http://v8.1c.ru/8.3/MDClasses"
NS_XR = "http://v8.1c.ru/8.3/xcf/readable"
NS_LF = "http://v8.1c.ru/8.3/xcf/logform"
NS_DCS = "http://v8.1c.ru/8.1/data-composition-system/schema"

# ---------------------------------------------------------------- типы
# Виды типов, которые встречаются в источниках подписок и типах полей (кроме *Ref - они в REF_KIND_MAP парсера)
OBJECT_KIND_MAP = {
    "CatalogObject": "Справочник", "DocumentObject": "Документ",
    "ChartOfCharacteristicTypesObject": "ПланВидовХарактеристик", "DataProcessorObject": "Обработка",
    "ReportObject": "Отчет", "InformationRegisterRecordSet": "РегистрСведений",
    "AccumulationRegisterRecordSet": "РегистрНакопления", "InformationRegisterRecordManager": "РегистрСведений",
    "ConstantValueManager": "Константа", "CatalogManager": "Справочник", "DocumentManager": "Документ",
    "ExchangePlanObject": "ПланОбмена", "ChartOfAccountsObject": "ПланСчетов",
    "ChartOfCalculationTypesObject": "ПланВидовРасчета", "BusinessProcessObject": "БизнесПроцесс",
    "TaskObject": "Задача", "AccountingRegisterRecordSet": "РегистрБухгалтерии",
    "CalculationRegisterRecordSet": "РегистрРасчета",
}

# Суффикс источника подписки, заданного набором типов (<v8:TypeSet>cfg:DocumentObject</v8:TypeSet>)
ALL_OF_KIND = " (все)"

_PREFIX_RE = re.compile(r"^[A-Za-z][\w]*:(?=[A-Za-z]+\.)")


def strip_type_prefix(raw: str) -> str:
    """d5p1:CatalogRef.X / cfg:CatalogRef.X -> CatalogRef.X (xs:/v8: не трогаем)."""
    raw = (raw or "").strip()
    if raw.startswith(("xs:", "v8:", "v8ui:")):
        return raw
    return _PREFIX_RE.sub("", raw)


def normalize_any_type(raw: str, normalize: Callable[[str], str]) -> str:
    t = strip_type_prefix(raw)
    m = re.match(r"^([A-Za-z]+)\.(.+)$", t)
    if m and m.group(1) in OBJECT_KIND_MAP:
        return f"{OBJECT_KIND_MAP[m.group(1)]}.{m.group(2)}"
    return normalize(t)


def build_type_id_map(config_dir: Path, normalize: Callable[[str], str]) -> Dict[str, str]:
    """TypeId ссылочных типов (GeneratedType category="Ref") -> "Справочник.X".
    По этим GUID обычная форма хранит типы своих реквизитов."""
    result = {}
    pattern = re.compile(r'<xr:GeneratedType name="([^"]+)" category="Ref">\s*<xr:TypeId>([0-9a-f-]{36})</xr:TypeId>')
    for xml_file in Path(config_dir).glob("*/*.xml"):
        try:
            text = xml_file.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for name, guid in pattern.findall(text):
            result[guid.lower()] = normalize(name)
    return result


_GENERATED_KIND_RU = [  # длинные имена раньше коротких (ChartOfAccounts раньше Catalog и т.п.)
    ("ChartOfCharacteristicTypes", "ПланВидовХарактеристик"), ("ChartOfCalculationTypes", "ПланВидовРасчета"),
    ("ChartOfAccounts", "ПланСчетов"), ("InformationRegister", "РегистрСведений"),
    ("AccumulationRegister", "РегистрНакопления"), ("AccountingRegister", "РегистрБухгалтерии"),
    ("CalculationRegister", "РегистрРасчета"), ("DocumentJournal", "ЖурналДокументов"),
    ("BusinessProcess", "БизнесПроцесс"), ("ExchangePlan", "ПланОбмена"), ("DataProcessor", "Обработка"),
    ("Catalog", "Справочник"), ("Document", "Документ"), ("Report", "Отчет"), ("Enum", "Перечисление"),
    ("Task", "Задача"), ("Constant", "Константа"), ("FilterCriterion", "КритерийОтбора"),
    ("SettingsStorage", "ХранилищеНастроек"), ("Sequence", "Последовательность"),
]
_GENERATED_SUFFIX_RU = [
    ("TabularSectionRow", "СтрокаТабличнойЧасти"), ("TabularSection", "ТабличнаяЧасть"),
    ("RecordManager", "МенеджерЗаписи"), ("RecordSet", "НаборЗаписей"), ("RecordKey", "КлючЗаписи"),
    ("ValueManager", "МенеджерЗначения"), ("RoutePointRef", "ТочкаМаршрутаСсылка"), ("Record", "Запись"),
    ("Object", "Объект"), ("Manager", "Менеджер"), ("List", "Список"), ("Selection", "Выборка"), ("Ref", "Ссылка"),
]


def generated_type_name(name: str) -> str:
    """DataProcessorObject.АРМУпаковки -> ОбработкаОбъект.АРМУпаковки (вид + категория по-русски)."""
    kind_part, _, rest = name.partition(".")
    for en, ru in _GENERATED_KIND_RU:
        if kind_part.startswith(en):
            suffix = kind_part[len(en):]
            suffix_ru = next((r for e, r in _GENERATED_SUFFIX_RU if suffix == e), suffix)
            return f"{ru}{suffix_ru}" + (f".{rest}" if rest else "")
    return name


def build_all_type_id_map(config_dir: Path, normalize: Callable[[str], str]) -> Dict[str, str]:
    """TypeId всех генерируемых типов (Ref, Object, List, RecordManager, ...) для типов реквизитов обычных форм.
    Ссылки - как в build_type_id_map ("Справочник.X"), остальное - "ОбработкаОбъект.X", "ДокументСписок.X"."""
    result = {}
    pattern = re.compile(r'<xr:GeneratedType name="([^"]+)" category="(\w+)">\s*<xr:TypeId>([0-9a-f-]{36})</xr:TypeId>')
    for xml_file in Path(config_dir).glob("*/*.xml"):
        try:
            text = xml_file.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        for name, category, guid in pattern.findall(text):
            result[guid.lower()] = (normalize(name) if category in ("Ref", "DefinedType", "Characteristic")
                                    else generated_type_name(name))
    return result


# ---------------------------------------------------------------- D2: реквизиты форм
_PATTERN_RE = re.compile(r'\{"Pattern",((?:\s*\{[^{}]*\}\s*,?)+)\}')
_GUID_RE = re.compile(r'\{"#",\s*([0-9a-fA-F-]{36})\s*\}')
_QUOTED_RE = re.compile(r'"([A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё]*)"')


# Описание типа - первое свойство элемента: {<GUID типа>,<id>,{<версия>,{"Pattern",...} (ТабличноеПоле, §7)
_ELEMENT_PROPS_RE = re.compile(r'\{([0-9a-fA-F-]{36}),\d+,\{\d+,\s*$')
_ELEMENT_NAME_RE = re.compile(r'\{14,"([^"]*)"')


def _element_name(text: str, start: int) -> Optional[str]:
    """Имя элемента, начинающегося с «{» в позиции start: его запись [4] {14,"Имя",...} (spec §4) -
    дочерний список первого уровня, а не имя вложенного элемента или колонки."""
    depth, i = 0, start - 1
    while i + 1 < len(text):
        i += 1
        ch = text[i]
        if ch == '"':   # строка целиком (кавычка внутри удвоена - две строки подряд): скобки в ней не считаются
            end = text.find('"', i + 1)
            if end < 0:
                return None
            i = end
            continue
        if ch == "{":
            depth += 1
            if depth == 2:
                m = _ELEMENT_NAME_RE.match(text, i)
                if m:
                    return m.group(1)
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return None
    return None


def ordinary_form_references(form_text: str, type_map: Dict[str, str]) -> List[Dict[str, str]]:
    """Реквизиты/поля обычной формы со ссылочными типами конфигурации: [{name, type}].
    Тип - свойство элемента (ТабличноеПоле: тип связанного значения) - имя элемента из его записи {14,"Имя"};
    иначе имя - последняя непустая строка в кавычках перед описанием типа (реквизит, колонка)."""
    result, seen = [], set()
    for m in _PATTERN_RE.finditer(form_text or ""):
        types = [type_map[g.lower()] for g in _GUID_RE.findall(m.group(1)) if g.lower() in type_map]
        if not types:
            continue
        before = form_text[max(0, m.start() - 400):m.start()]
        owner = _ELEMENT_PROPS_RE.search(before)
        name = _element_name(form_text, max(0, m.start() - 400) + owner.start()) if owner else None
        if not name:
            names = [q for q in _QUOTED_RE.findall(before) if q not in ("Pattern", "ru", "en", "uk")]
            name = names[-1] if names else "?"
        key = (name, ", ".join(types))
        if key in seen:
            continue
        seen.add(key)
        result.append({"name": name, "type": ", ".join(types)})
    return result


def managed_form_attributes(form_xml: Path, normalize: Callable[[str], str]) -> List[Dict[str, str]]:
    """Реквизиты управляемой формы и колонки реквизитов-таблиц со ссылочными типами: [{name, type}]."""
    try:
        root = ET.parse(form_xml).getroot()
    except (ET.ParseError, OSError):
        return []
    result = []
    attrs = root.find(f"{{{NS_LF}}}Attributes")
    if attrs is None:
        return result

    def types_of(el) -> List[str]:
        type_el = el.find(f"{{{NS_LF}}}Type")
        if type_el is None:
            return []
        return [normalize_any_type(t.text, normalize) for t in type_el.iter(f"{{{NS_V8}}}Type") if t.text]

    for attr in attrs.findall(f"{{{NS_LF}}}Attribute"):
        name = attr.get("name", "")
        refs = [t for t in types_of(attr) if "." in t]
        if refs:
            result.append({"name": name, "type": ", ".join(refs)})
        for col in attr.iter(f"{{{NS_LF}}}Column"):
            refs = [t for t in types_of(col) if "." in t]
            if refs:
                result.append({"name": f"{name}.{col.get('name', '')}", "type": ", ".join(refs)})
    return result


# ---------------------------------------------------------------- D3: СКД
def template_type(template_xml: Path) -> str:
    """TemplateType из <Макет>.xml (DataCompositionSchema, TextDocument, SpreadsheetDocument...)."""
    try:
        text = template_xml.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""
    m = re.search(r"<TemplateType>([^<]+)</TemplateType>", text)
    return m.group(1).strip() if m else ""


def parse_dcs(template_xml: Path, normalize: Callable[[str], str]) -> Optional[Dict]:
    """Поля (с типами), параметры и тексты запросов схемы компоновки данных."""
    try:
        root = ET.parse(template_xml).getroot()
    except (ET.ParseError, OSError):
        return None
    q = lambda tag: f"{{{NS_DCS}}}{tag}"

    def value_types(el) -> List[str]:
        vt = el.find(q("valueType"))
        if vt is None:
            return []
        return [normalize_any_type(t.text, normalize) for t in vt.iter(f"{{{NS_V8}}}Type") if t.text]

    fields, queries, seen = [], [], set()
    # Наборы данных: <dataSet> и вложенные <item> объединения (DataSetUnion -> item xsi:type="DataSetQuery"),
    # в т.ч. item внутри item; root.iter охватывает и наборы вложенных схем (nestedSchema)
    data_sets = [el for el in root.iter() if el.tag in (q("dataSet"), q("item"))
                 and (el.find(q("query")) is not None or el.find(q("field")) is not None)]
    for ds in data_sets:
        ds_name = (ds.findtext(q("name")) or "").strip()
        query = ds.findtext(q("query"))
        if query and query.strip():
            queries.append((ds_name, query.replace("\r\n", "\n").replace("\r", "\n")))
        for f in ds.findall(q("field")):
            path = (f.findtext(q("dataPath")) or f.findtext(q("field")) or "").strip()
            types = value_types(f)
            if path and types and path not in seen:
                seen.add(path)
                fields.append({"name": path, "type": ", ".join(types)})
    params = []
    for p in root.findall(q("parameter")):
        name = (p.findtext(q("name")) or "").strip()
        types = value_types(p)
        if name:
            params.append({"name": name, "type": ", ".join(types) if types else ""})
    return {"fields": fields, "parameters": params, "queries": queries}


def dcs_queries_module(queries: List[Tuple[str, str]]) -> str:
    """Тексты запросов наборов данных одним «модулем» (для точного поиска по тексту)."""
    parts = []
    for name, text in queries:
        parts.append(f"// Набор данных: {name}\n{text}")
    return "\n\n".join(parts)


# ---------------------------------------------------------------- D4: регламентные задания и подписки
EVENT_MAP = {
    "BeforeWrite": "ПередЗаписью", "OnWrite": "ПриЗаписи", "BeforeDelete": "ПередУдалением",
    "Posting": "ОбработкаПроведения", "UndoPosting": "ОбработкаУдаленияПроведения",
    "Filling": "ОбработкаЗаполнения", "OnCopy": "ПриКопировании", "FillCheckProcessing": "ОбработкаПроверкиЗаполнения",
    "OnReadAtServer": "ПриЧтенииНаСервере", "OnSetNewNumber": "ПриУстановкеНовогоНомера",
    "OnSetNewCode": "ПриУстановкеНовогоКода", "ChoiceDataGetProcessing": "ОбработкаПолученияДанныхВыбора",
    "FormGetProcessing": "ОбработкаПолученияФормы", "PresentationGetProcessing": "ОбработкаПолученияПредставления",
    "PresentationFieldsGetProcessing": "ОбработкаПолученияПолейПредставления",
    "OnSendDataToSlave": "ПриОтправкеДанныхПодчиненному", "OnSendDataToMaster": "ПриОтправкеДанныхГлавному",
    "OnReceiveDataFromSlave": "ПриПолученииДанныхОтПодчиненного",
    "OnReceiveDataFromMaster": "ПриПолученииДанныхОтГлавного",
    "BeforeStart": "ПередСтартом", "OnStart": "ПриСтарте", "OnComplete": "ПриЗавершении",
    "BeforeExecute": "ПередВыполнением", "OnExecute": "ПриВыполнении",
}
# Событие, которого нет в EVENT_MAP, выводится как есть (английское имя из выгрузки)


def method_to_ru(method: str) -> str:
    """CommonModule.X.Proc -> ОбщийМодуль.X.Proc"""
    method = (method or "").strip()
    return re.sub(r"^CommonModule\.", "ОбщийМодуль.", method)


def _props(xml_file: Path, tag: str):
    root = ET.parse(xml_file).getroot()
    el = root.find(f"{{{NS_MD}}}{tag}")
    return None if el is None else el.find(f"{{{NS_MD}}}Properties")


def _text(props, tag: str) -> str:
    el = props.find(f"{{{NS_MD}}}{tag}")
    return (el.text or "").strip() if el is not None and el.text else ""


def _synonym(props) -> str:
    syn = props.find(f"{{{NS_MD}}}Synonym")
    if syn is None:
        return ""
    for item in syn.findall(f"{{{NS_V8}}}item"):
        if item.findtext(f"{{{NS_V8}}}lang") == "ru":
            return item.findtext(f"{{{NS_V8}}}content") or ""
    return syn.findtext(f".//{{{NS_V8}}}content") or ""


def parse_scheduled_job(xml_file: Path) -> Dict:
    props = _props(xml_file, "ScheduledJob")
    if props is None:
        return {}
    yes = lambda v: "Да" if v.lower() == "true" else "Нет"
    handler = method_to_ru(_text(props, "MethodName"))
    return {
        "name": _text(props, "Name"), "synonym": _synonym(props), "comment": _text(props, "Comment"),
        "handler": handler,
        "properties": {"Метод": handler, "Использование": yes(_text(props, "Use")),
                       "Предопределенное": yes(_text(props, "Predefined")), "Ключ": _text(props, "Key"),
                       "Наименование": _text(props, "Description"),
                       "КоличествоПовторовПриАварийномЗавершении": _text(props, "RestartCountOnFailure"),
                       "ИнтервалПовтораПриАварийномЗавершении": _text(props, "RestartIntervalOnFailure")},
    }


def parse_event_subscription(xml_file: Path, normalize: Callable[[str], str]) -> Dict:
    props = _props(xml_file, "EventSubscription")
    if props is None:
        return {}
    src = props.find(f"{{{NS_MD}}}Source")
    sources = []
    if src is not None:
        for t in src:
            raw = (t.text or "").strip()
            if not raw:
                continue
            if t.tag == f"{{{NS_V8}}}TypeSet":
                # Набор типов: cfg:DocumentObject - все документы; cfg:DefinedType.X - определяемый тип
                kind = strip_type_prefix(raw).split(":", 1)[-1]
                if "." not in kind and kind in OBJECT_KIND_MAP:
                    sources.append(OBJECT_KIND_MAP[kind] + ALL_OF_KIND)
                else:
                    sources.append(normalize_any_type(raw, normalize))
            elif t.tag == f"{{{NS_V8}}}Type":
                sources.append(normalize_any_type(raw, normalize))
    event = _text(props, "Event")
    handler = method_to_ru(_text(props, "Handler"))
    return {
        "name": _text(props, "Name"), "synonym": _synonym(props), "comment": _text(props, "Comment"),
        "handler": handler, "sources": sources, "event": EVENT_MAP.get(event, event),
        "properties": {"Событие": EVENT_MAP.get(event, event), "Обработчик": handler,
                       "Источники": ", ".join(sources)},
    }


# ---------------------------------------------------------------- D7: объявление процедуры
DECL_START_RE = re.compile(
    r"^\s*(?:(?:Асинх|Async)\s+)?(Процедура|Функция|Procedure|Function)\s+([\wА-Яа-яЁё]+)\s*\(", re.IGNORECASE)
END_RE = re.compile(r"^\s*(КонецПроцедуры|КонецФункции|EndProcedure|EndFunction)(?![\wА-Яа-яЁё])", re.IGNORECASE)


def parse_declaration(lines: List[str], i: int, max_lines: int = 30) -> Optional[Dict]:
    """Объявление, начинающееся в строке i (0-based): сигнатура может занимать несколько строк.
    Возвращает {name, is_function, params, is_export, last} (last - индекс строки с закрывающей скобкой)."""
    m = DECL_START_RE.match(lines[i])
    if not m:
        return None
    is_function = m.group(1).lower() in ("функция", "function")
    text = lines[i][m.end():]
    depth, j, buf, in_str = 1, i, [], False
    pos = 0
    while True:
        while pos < len(text):
            ch = text[pos]
            if ch == '"':
                in_str = not in_str
            elif not in_str:
                if ch == "/" and text[pos:pos + 2] == "//":
                    break
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        params_str = "".join(buf)
                        tail = text[pos + 1:].split("//", 1)[0]
                        is_export = bool(re.match(r"\s*(Экспорт|Export)\b", tail, re.IGNORECASE))
                        if not is_export and not tail.strip() and j + 1 < len(lines):
                            # «Экспорт» на следующей строке
                            is_export = bool(re.match(r"\s*(Экспорт|Export)\b", lines[j + 1], re.IGNORECASE))
                        raw = [" ".join(p.split()) for p in _split_params(params_str)]
                        params = [p.split("=")[0].strip() for p in raw]
                        # params_decl - как в объявлении (со значениями по умолчанию): для сигнатуры
                        decl = [re.sub(r"\s*=\s*", " = ", p, count=1) for p in raw]
                        return {"name": m.group(2), "is_function": is_function,
                                "params": [p for p in params if p],
                                "params_decl": [d for d, p in zip(decl, params) if p],
                                "is_export": is_export, "last": j}
            buf.append(ch)
            pos += 1
        j += 1
        if j >= len(lines) or j - i > max_lines:
            return None
        buf.append(" ")
        text, pos, in_str = lines[j], 0, False


def _split_params(s: str) -> List[str]:
    """Разделить параметры по запятым вне строк и скобок."""
    parts, depth, cur, in_str = [], 0, [], False
    for ch in s:
        if ch == '"':
            in_str = not in_str
        elif not in_str:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append("".join(cur))
                cur = []
                continue
        cur.append(ch)
    if "".join(cur).strip():
        parts.append("".join(cur))
    return parts


# ---------------------------------------------------------------- E1: вызовы SQL
# exec [база].[схема].[X] / exec схема.X / exec X - имя без базы и схемы (msdb.dbo.sp_x -> sp_x, sys.sp_x -> sp_x)
_SQL_EXEC_RE = re.compile(r"\b(?:exec|execute)\s+(?:@\w+\s*=\s*)?"
                          r"(?:\[?[A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё]*\]?\s*\.\s*){0,2}"
                          r"\[?([A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё]*)\]?", re.IGNORECASE)
_SQL_FUNC_RE = re.compile(r"\[?dbo\]?\s*\.\s*\[?([A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё]*)\]?\s*\(", re.IGNORECASE)
_SQL_SKIP = {"sp_executesql", "dbo", "as", "sp_getapplock", "sp_releaseapplock"}
# from/join/into/update dbo.X: таблица или представление; from/join dbo.X(аргументы) - табличная функция
_SQL_TABLE_RE = re.compile(r"\b(from|join|into|update)\s+\[?dbo\]?\s*\.\s*\[?([A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё]*)\]?"
                           r"(\s*\(\s*(\w*))?", re.IGNORECASE)
_SQL_TABLE_HINTS = {"nolock", "readpast", "readuncommitted", "readcommitted", "holdlock", "updlock", "rowlock",
                    "paglock", "tablock", "tablockx", "xlock", "index", "forceseek", "serializable", "repeatableread",
                    "snapshot", "noexpand"}
# Порядок, в котором вид побеждает, если имя встретилось по-разному
SQL_KINDS = ("proc", "func", "table")
DYNAMIC_SUFFIX = "*"


def sql_proc_wrappers(value: Optional[str] = None) -> List[str]:
    """Процедуры 1С, которые вызывают хранимую процедуру по имени из первого параметра-строки:
    SQL_PROC_WRAPPERS="ВыполнитьПроцедуруSQL,ИнициализироватьВызовПроцедуры". По умолчанию - нет."""
    import os
    raw = os.getenv("SQL_PROC_WRAPPERS", "") if value is None else value
    return [w.strip() for w in raw.replace(";", ",").split(",") if w.strip()]


def sql_object_name(raw: str) -> str:
    """Имя объекта SQL без базы и схемы: "[dbo].[X]", "dbo.X", "[X]", "msdb.dbo.X", "stg.X" -> "X".
    Точка внутри [скобок] - часть имени ("[a.b]" -> "a.b"). Незакрытая скобка динамического имени
    ("[dbo].[Префикс_" + ...) отбрасывается."""
    raw = (raw or "").strip()
    if raw.endswith(("[", ".")):  # имя целиком собирается в коде: "[dbo].[" + Имя
        return ""
    parts = re.findall(r"\[([^\]]*)\]?|([^.\[\]]+)", raw)
    names = [(a or b).strip() for a, b in parts if (a or b).strip()]
    return names[-1] if names else ""


def _wrapper_re(wrappers: List[str]) -> Optional["re.Pattern"]:
    """Обёртка("Имя" ...) или Обёртка("Префикс" + ...) - имя из строкового литерала первого параметра."""
    if not wrappers:
        return None
    names = "|".join(re.escape(w) for w in wrappers)
    return re.compile(rf"(?<![\wА-Яа-яЁё])(?:{names})\s*\(\s*\"([^\"]*)\"\s*(\+)?", re.IGNORECASE)


def extract_sql_calls(code: str, wrappers: Optional[List[str]] = None) -> List[Dict[str, str]]:
    """Объекты SQL, к которым обращается код процедуры: [{name, kind}], kind - proc|func|table.

    proc  - exec [dbo].[X], EXEC X, а также Обёртка("X", ...) для процедур из SQL_PROC_WRAPPERS;
            динамическое имя Обёртка("X_" + ...) - name "X_*";
    func  - dbo.X(...) вне from/join (скалярная) и from/join dbo.X(аргументы) (табличная);
    table - from/join/into/update dbo.X (в т.ч. с табличной подсказкой (nolock)).
    Ищется и в строковых литералах (тексты запросов), строки-комментарии 1С пропускаются."""
    wrapper_re = _wrapper_re(sql_proc_wrappers() if wrappers is None else wrappers)
    found: Dict[str, Dict[str, str]] = {}

    def add(name: str, kind: str):
        key = name.lower()
        old = found.get(key)
        if old is None or SQL_KINDS.index(kind) < SQL_KINDS.index(old["kind"]):
            found[key] = {"name": name, "kind": kind}

    for line in (code or "").split("\n"):
        s = line.strip()
        if s.startswith("//"):
            continue
        for m in _SQL_EXEC_RE.finditer(line):
            name = m.group(1)
            if name.lower() not in _SQL_SKIP and not name.startswith("@"):
                add(name, "proc")
        if wrapper_re:
            for m in wrapper_re.finditer(line):
                name = sql_object_name(m.group(1))
                if m.group(2):
                    name += DYNAMIC_SUFFIX
                if name and name != DYNAMIC_SUFFIX:
                    add(name, "proc")
        table_spans = []
        for m in _SQL_TABLE_RE.finditer(line):
            verb, name, paren, first = m.group(1).lower(), m.group(2), m.group(3), (m.group(4) or "").lower()
            if name.lower() in _SQL_SKIP:
                continue
            is_tvf = verb in ("from", "join") and paren and first not in _SQL_TABLE_HINTS
            add(name, "func" if is_tvf else "table")
            table_spans.append(m.span())
        for m in _SQL_FUNC_RE.finditer(line):
            if any(a <= m.start() < b for a, b in table_spans):
                continue
            name = m.group(1)
            if name.lower() in _SQL_SKIP:
                continue
            # dbo.X (nolock) - таблица, у которой from/join остался на предыдущей строке
            hint = re.match(r"\s*(\w*)", line[m.end():])
            add(name, "table" if hint and hint.group(1).lower() in _SQL_TABLE_HINTS else "func")
    return sorted(found.values(), key=lambda c: c["name"].lower())



# ---------------------------------------------------------------- события форм расширений (callType)
# Тип вызова обработчика расширения -> вид аннотации (Override пишет выгрузка расширения, Instead - старые версии)
CALL_TYPE_ANNOTATION = {"Before": "Перед", "After": "После", "Override": "Вместо", "Instead": "Вместо"}


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _event_scope(el: ET.Element, parents: Dict[ET.Element, ET.Element], stop: ET.Element) -> str:
    """Где задан обработчик: "" - форма, "Элемент <Имя>", "Команда <Имя>" (по ближайшему предку с name)."""
    node = parents.get(el)
    while node is not None and node is not stop:
        name = node.get("name")
        if name and _local(node.tag) not in ("Event", "Action"):
            return f"Команда {name}" if _local(node.tag) == "Command" else f"Элемент {name}"
        node = parents.get(node)
    return ""


def form_event_handlers(form_xml: Path) -> Dict[str, Any]:
    """Обработчики событий управляемой формы (Form.xml).

    Возвращает {handlers, base, intercepts}:
      handlers   - {ключ события: имя процедуры}: обработчики самой формы без callType;
      base       - то же для заимствованной формы (секция BaseForm формы расширения) или None, если её нет;
      intercepts - обработчики расширения с callType: [{key, handler, annotation_type, call_type}].
    Ключ события: "OnOpen" (событие формы), "Элемент Поле1: OnChange", "Команда Записать: Action".
    """
    root = ET.parse(form_xml).getroot()
    parents = {child: parent for parent in root.iter() for child in parent}
    base = next((el for el in root.iter() if _local(el.tag) == "BaseForm"), None)
    in_base = set(base.iter()) if base is not None else set()

    handlers, base_handlers, intercepts = {}, {}, []
    for el in root.iter():
        tag = _local(el.tag)
        if tag not in ("Event", "Action") or not (el.text or "").strip():
            continue
        stop = base if el in in_base else root
        scope = _event_scope(el, parents, stop)
        event = el.get("name") or ("Action" if tag == "Action" else "")
        if tag == "Action" and not scope:
            continue  # Action встречается только у команд
        key = f"{scope}: {event}" if scope else event
        handler = el.text.strip()
        call_type = el.get("callType")
        if call_type:
            intercepts.append({"key": key, "handler": handler, "call_type": call_type,
                               "annotation_type": CALL_TYPE_ANNOTATION.get(call_type, "")})
        elif el in in_base:
            base_handlers.setdefault(key, handler)
        else:
            handlers.setdefault(key, handler)
    return {"handlers": handlers, "base": base_handlers if base is not None else None, "intercepts": intercepts}
