# -*- coding: utf-8 -*-
"""Структура обычной формы 1С: поток "form" из Form.bin (скобочный формат) -> form_structure.

По спецификации D:/1C/Projects/docs/1c-form-ordinary-spec.md («spec §N»). Разбор по содержимому, а не по
жёстким индексам (версии формата 19-27 отличаются, spec §3.1):
  * элемент - список, первый член которого GUID, а среди дочерних есть {14,"Имя",...} (spec §5);
  * обработчик - {<код>, e1692cc2-…, {3,"Процедура",…}} (spec §9);
  * команда командной панели - {6,<GUID команды>,1,<GUID вида>,{тело},…} (spec §8.1-8.2), также {7,…};
  * кнопка - {8,"Имя",…,{подпись},…}, связана с командой GUID, стоящим перед ней (spec §8.1);
  * реквизит - {{<id>},<флаг>,0,1,"Имя",{"Pattern",…}} (spec §10.1);
  * колонка ТабличногоПоля - {<GUID вида колонки>,{…{16|17,{заголовок},…,"Имя",…,{"Pattern",…},…}}} (spec §7.1).
Неизвестный тип элемента - «? <GUID>», неизвестный код события - «код N».
"""
import re
from typing import Any, Callable, Dict, List, Optional

from form_codes import (COMMAND_KINDS, HANDLER_GUID, NO_GUID, ORDINARY_COLUMN_KINDS, ORDINARY_ELEMENT_EVENTS,
                        ORDINARY_ELEMENT_TYPES, ORDINARY_FORM_EVENTS, ORDINARY_FORM_KINDS, ORDINARY_OBJECT_EVENTS,
                        ORDINARY_REPORT_EVENTS, ORDINARY_REPORT_KINDS, PLATFORM_TYPE_IDS, STANDARD_ACTIONS)

_GUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.IGNORECASE)
PANEL_GUID = "09ccdc77-ea1a-4a6d-ab1c-3435eada2433"
# Псевдоэлемент для событий и страниц корневой панели окна (у неё нет имени в потоке)
ROOT_PANEL_NAME = "(панель формы)"
COMMAND_PANEL_TYPE = "КоманднаяПанель"
STANDARD_ACTION_KIND = "fbe38877-b914-4fd5-8540-07dde06ba2e1"
SUBMENU_KIND = "c93a51ed-b2d1-47f1-948d-38373f8710af"
SEPARATOR_KIND = "abde0c9a-18a6-4e0c-bbaa-af26b911b3e6"


class QStr(str):
    """Строка в кавычках (в отличие от числа или GUID без кавычек)."""


# ------------------------------------------------------------------ скобочный формат (spec §2)
def parse_brackets(text: str) -> Any:
    """Дерево списков: QStr - строки в кавычках, str - числа/GUID, {#base64:…} - str без раскодирования."""
    i, n = 0, len(text)
    stack: List[list] = []
    root = None
    token = []

    def flush():
        if token:
            value = "".join(token).strip()
            token.clear()
            if value:
                stack[-1].append(value)

    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            buf = []
            while j < n:
                if text[j] == '"':
                    if j + 1 < n and text[j + 1] == '"':
                        buf.append('"')
                        j += 2
                        continue
                    break
                buf.append(text[j])
                j += 1
            if stack:
                stack[-1].append(QStr("".join(buf)))
            i = j + 1
        elif c == '{':
            if text.startswith('{#base64:', i):
                j = text.find('}', i)
                j = n if j < 0 else j
                if stack:
                    stack[-1].append("#base64")
                i = j + 1
                continue
            new: list = []
            if stack:
                stack[-1].append(new)
            stack.append(new)
            i += 1
        elif c == '}':
            flush()
            done = stack.pop()
            if not stack:
                root = done
            i += 1
        elif c == ',':
            flush()
            i += 1
        else:
            if c not in '\r\n\t\ufeff':
                token.append(c)
            i += 1
    return root


def _is_guid(v) -> bool:
    return isinstance(v, str) and not isinstance(v, QStr) and bool(_GUID_RE.match(v))


def _num(v) -> Optional[int]:
    if isinstance(v, str) and not isinstance(v, QStr):
        try:
            return int(v)
        except ValueError:
            return None
    return None


def multilang(v) -> Optional[str]:
    """{1,<N>,{"ru","Текст"},…} -> текст (ru, иначе первый); {1,0} -> ""; не мультиязычная строка -> None."""
    if not (isinstance(v, list) and len(v) >= 2 and v[0] == "1" and _num(v[1]) is not None):
        return None
    texts = [x for x in v[2:] if isinstance(x, list) and len(x) == 2 and all(isinstance(y, QStr) for y in x)]
    if _num(v[1]) and not texts:
        return None
    for lang, text in texts:
        if lang == "ru":
            return text
    return texts[0][1] if texts else ""


def _walk(node, skip: Callable[[list], bool] = lambda x: False):
    """Все списки поддерева (в глубину), не заходя в списки, для которых skip(...) истинно."""
    stack = [node]
    while stack:
        cur = stack.pop()
        if not isinstance(cur, list):
            continue
        yield cur
        if skip(cur) and cur is not node:
            continue
        stack.extend(reversed([x for x in cur if isinstance(x, list)]))


def _is_element(lst: list) -> bool:
    return (len(lst) >= 5 and _is_guid(lst[0])
            and any(isinstance(x, list) and len(x) >= 2 and x[0] == "14" and isinstance(x[1], QStr) for x in lst[1:7]))


def _element_name(lst: list) -> str:
    for x in lst[1:7]:
        if isinstance(x, list) and len(x) >= 2 and x[0] == "14" and isinstance(x[1], QStr):
            return str(x[1])
    return ""


def _element_props(lst: list) -> list:
    """Свойства элемента - член за два до {14,"Имя"}: [2] у 6-членных элементов, [3] у 7-членных
    (Диаграмма, ПолеГрафическойСхемы: на [2] - блок данных элемента)."""
    i_name = next((i for i, x in enumerate(lst[1:7], 1)
                   if isinstance(x, list) and len(x) >= 2 and x[0] == "14" and isinstance(x[1], QStr)), None)
    i_props = i_name - 2 if i_name is not None and i_name >= 4 else 2
    props = lst[i_props] if len(lst) > i_props else []
    return props if isinstance(props, list) else []


def _handler(lst) -> Optional[tuple]:
    """{<код>, e1692cc2-…, {3,"Процедура",…}} -> (код, процедура)."""
    if (isinstance(lst, list) and len(lst) >= 3 and lst[1] == HANDLER_GUID and _num(lst[0]) is not None
            and isinstance(lst[2], list) and len(lst[2]) >= 2 and isinstance(lst[2][1], QStr)):
        return _num(lst[0]), str(lst[2][1])
    return None


def _handlers_in(node, own_element: Optional[list] = None) -> List[tuple]:
    """Обработчики в поддереве, без вложенных элементов (у панели дочерние элементы - отдельно)."""
    result = []
    for lst in _walk(node, skip=lambda x: x is not own_element and _is_element(x)):
        if lst is not own_element and _is_element(lst):
            continue
        h = _handler(lst)
        if h:
            result.append(h)
    return result


def _title(props) -> str:
    """Подпись элемента: первая непустая мультиязычная строка среди прямых детей свойств, затем глубже."""
    if not isinstance(props, list):
        return ""
    for x in props:
        t = multilang(x)
        if t:
            return t
    for x in props:
        if isinstance(x, list):
            for y in x:
                t = multilang(y)
                if t:
                    return t
    return ""


def _event_name(element_type: str, code: int) -> str:
    return ORDINARY_ELEMENT_EVENTS.get(element_type, {}).get(code) or f"код {code}"


# ------------------------------------------------------------------ командные панели (spec §8)
def _command_panel(props: list) -> List[Dict[str, Any]]:
    """Команды панели с процедурой/стандартным действием и кнопками."""
    commands: Dict[str, Dict[str, Any]] = {}
    for lst in _walk(props):
        if (len(lst) >= 5 and lst[0] in ("6", "7") and _is_guid(lst[1]) and lst[1] not in commands):
            kind_guid = next((x for x in lst[2:5] if _is_guid(x)), None)
            body = next((x for x in lst[3:7] if isinstance(x, list)), None)
            if kind_guid not in COMMAND_KINDS or kind_guid == SEPARATOR_KIND:
                continue
            cmd: Dict[str, Any] = {"id": lst[1], "kind": COMMAND_KINDS[kind_guid], "buttons": []}
            if kind_guid == HANDLER_GUID and isinstance(body, list) and len(body) >= 2 and isinstance(body[1], QStr):
                cmd["handler"] = str(body[1])
            elif kind_guid == STANDARD_ACTION_KIND and isinstance(body, list) and len(body) >= 4:
                code = _num(body[3])
                cmd["standard_action"] = STANDARD_ACTIONS.get(code, f"код {code}") if code is not None else "?"
            commands[lst[1]] = cmd
    # Кнопки: GUID команды, затем {8,"Имя",…,{подпись},…}; каждая кнопка встречается дважды
    for lst in _walk(props):
        for i in range(1, len(lst)):
            b = lst[i]
            if (isinstance(b, list) and len(b) >= 5 and b[0] == "8" and isinstance(b[1], QStr)
                    and _is_guid(lst[i - 1]) and lst[i - 1] in commands):
                cmd = commands[lst[i - 1]]
                if any(x["name"] == str(b[1]) for x in cmd["buttons"]):
                    continue
                title = next((t for t in (multilang(x) for x in b[2:6]) if t), "")
                cmd["buttons"].append({"name": str(b[1]), "title": title})
    result = []
    for cmd in commands.values():
        if cmd["kind"] == "Подменю" and not cmd["buttons"]:
            continue
        cmd.pop("id")
        result.append(cmd)
    return result


def _pages(props: list) -> List[Dict[str, str]]:
    """Страницы панели: {4,{подпись},{картинка},-1,1,1,"ИмяСтраницы",…} (spec §6.2)."""
    pages = []
    for lst in _walk(props):
        if len(lst) >= 7 and lst[0] == "4" and multilang(lst[1]) is not None and isinstance(lst[6], QStr):
            pages.append({"name": str(lst[6]), "title": multilang(lst[1]) or ""})
    return pages


# ------------------------------------------------------------------ колонки ТабличногоПоля (spec §7.1)
def _column(record: list, type_ids: Dict[str, str]) -> Optional[Dict[str, str]]:
    """{<вид>,{…{16|17|19,{заголовок},{1,0},{1,0},…,"Имя",{},…,{"Pattern",…},0,1,<GUID редактирования>,…}}}
    -> {name, title?, type?, edit?}; имя - первая непустая строка блока, остальное - по содержимому."""
    # версия блока свойств колонки: 16, 17, 19 (WMS) - по версии не фильтруем, только по форме блока
    block = next((x for x in _walk(record[1:]) if len(x) >= 2 and (_num(x[0]) or 0) >= 16
                  and multilang(x[1]) is not None and any(isinstance(y, list) and y and y[0] == "Pattern" for y in x)),
                 None)
    if block is None:
        return None
    i_name = next((i for i, x in enumerate(block) if isinstance(x, QStr) and x), None)
    if i_name is None:
        return None
    col: Dict[str, str] = {"name": str(block[i_name])}
    title = multilang(block[1])
    if title:
        col["title"] = title
    i_pat = next((i for i, x in enumerate(block[i_name:], i_name)
                  if isinstance(x, list) and x and x[0] == "Pattern"), None)
    if i_pat is not None:
        if len(block[i_pat]) > 1:  # {"Pattern"} без типов - колонка без значения (НомерСтроки, Картинка)
            col["type"] = _pattern_type(block[i_pat], type_ids)
        edit = next((x for x in block[i_pat + 1:i_pat + 5] if _is_guid(x)), None)
        if edit and edit != NO_GUID:
            col["edit"] = ORDINARY_ELEMENT_TYPES.get(edit.lower(), f"? {edit}")
    return col


def _columns(props: list, type_ids: Dict[str, str]) -> List[Dict[str, str]]:
    """Колонки табличного поля: записи {<GUID вида колонки>,{…}} в его свойствах (не элементы формы)."""
    result = []
    for lst in _walk(props, skip=_is_element):
        if len(lst) >= 2 and _is_guid(lst[0]) and lst[0].lower() in ORDINARY_COLUMN_KINDS and isinstance(lst[1], list):
            col = _column(lst, type_ids)
            if col and not any(c["name"] == col["name"] for c in result):
                result.append(col)
    return result


# ------------------------------------------------------------------ реквизиты (spec §10)
def _pattern_type(pattern: list, type_ids: Dict[str, str]) -> str:
    """{"Pattern",{"B"},{"#",<GUID>},…} -> "Булево, Справочник.X"."""
    names = []
    for t in pattern[1:]:
        if not isinstance(t, list) or not t:
            continue
        code = str(t[0])
        if code == "#" and len(t) >= 2:
            names.append(type_ids.get(str(t[1]).lower(), f"? {t[1]}"))
        elif code == "B":
            names.append("Булево")
        elif code == "S":
            names.append("Строка" + (f"({t[1]})" if len(t) >= 2 and t[1] not in ("0",) else ""))
        elif code == "N":
            names.append("Число" + (f"({t[1]},{t[2]})" if len(t) >= 3 else ""))
        elif code == "D":
            names.append({"D": "Дата", "T": "Время"}.get(str(t[1]) if len(t) >= 2 else "", "Дата/Время"))
        else:
            names.append(code)
    return ", ".join(names) or "Произвольный"


def _attributes(data: list, type_ids: Dict[str, str]) -> List[Dict[str, Any]]:
    """Реквизиты; основной - тот, чей id в первом элементе данных формы ({{<id основного>},…}, spec §10)."""
    main_id = _num(data[0][0]) if data and isinstance(data[0], list) and data[0] else 0
    result = []
    for lst in _walk(data):
        if (len(lst) >= 5 and isinstance(lst[0], list) and len(lst[0]) == 1 and _num(lst[0][0]) is not None):
            name = next((x for x in lst[1:6] if isinstance(x, QStr)), None)
            pattern = next((x for x in lst[1:7] if isinstance(x, list) and x and x[0] == "Pattern"), None)
            if name is None or pattern is None:
                continue
            attr = {"name": str(name), "type": _pattern_type(pattern, type_ids)}
            if _num(lst[0][0]) == main_id:
                attr["main"] = True
            result.append(attr)
    return result


# ------------------------------------------------------------------ форма целиком
def parse_ordinary_form(text: str, type_ids: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """form_structure обычной формы (kind="ordinary"); unknown - нераспознанные типы и коды."""
    type_ids = {**PLATFORM_TYPE_IDS, **{k.lower(): v for k, v in (type_ids or {}).items()}}
    root = parse_brackets(text)
    if not isinstance(root, list) or len(root) < 5:
        raise ValueError("поток form: нет корневой структуры")
    unknown: List[str] = []
    window = root[1] if isinstance(root[1], list) else []
    title = multilang(window[1][0]) if len(window) > 1 and isinstance(window[1], list) and window[1] else None
    if title is None and len(window) > 1:
        title = multilang(window[1])
    kind_guid = root[3][0] if isinstance(root[3], list) and root[3] and _is_guid(root[3][0]) else None
    form_kind = ORDINARY_FORM_KINDS.get(kind_guid, f"? {kind_guid}" if kind_guid else "")
    object_events = ORDINARY_REPORT_EVENTS if kind_guid in ORDINARY_REPORT_KINDS else ORDINARY_OBJECT_EVENTS

    events = []
    for code, proc in _handlers_in(root[4]):
        name = ORDINARY_FORM_EVENTS.get(code)
        if not name:
            unknown.append(f"событие формы код {code}")
        events.append({"event": name or f"код {code}", "handler": proc})
    for code, proc in _handlers_in(root[3]):
        name = object_events.get(code)
        if not name:
            unknown.append(f"событие основного реквизита код {code}")
        events.append({"event": name or f"код {code}", "handler": proc, "source": "основной реквизит"})

    elements: List[Dict[str, Any]] = []
    commands: List[Dict[str, Any]] = []

    def visit(node: list, parent: str):
        for lst in node:
            if not isinstance(lst, list):
                continue
            if _is_element(lst):
                etype = ORDINARY_ELEMENT_TYPES.get(lst[0].lower())
                if not etype:
                    unknown.append(f"тип элемента {lst[0]}")
                    etype = f"? {lst[0]}"
                name = _element_name(lst)
                props = _element_props(lst)
                el: Dict[str, Any] = {"name": name, "type": etype}
                # у 7-членных элементов первая строка свойств - не подпись (у Диаграммы - имя серии)
                t = _title(props) if len(lst) > 2 and props is lst[2] else ""
                if t:
                    el["title"] = t
                if parent:
                    el["parent"] = parent
                ev = []
                for code, proc in _handlers_in(props):
                    ev_name = _event_name(etype, code)
                    if ev_name.startswith("код "):
                        unknown.append(f"событие {etype} код {code}")
                    ev.append({"event": ev_name, "handler": proc})
                if ev:
                    el["events"] = ev
                if etype == COMMAND_PANEL_TYPE:
                    for cmd in _command_panel(props):
                        cmd["panel"] = name
                        commands.append(cmd)
                elif etype == "Кнопка":
                    for cmd in _command_panel(props):  # подменю отдельной кнопки
                        cmd["panel"] = name
                        commands.append(cmd)
                if etype == "Панель":
                    pages = _pages(props)
                    if pages:
                        el["pages"] = pages
                elif etype == "ТабличноеПоле":
                    columns = _columns(props, type_ids)
                    if columns:
                        el["columns"] = columns
                elements.append(el)
                for child in lst[3:]:
                    if isinstance(child, list) and child and _num(child[0]) is not None:
                        visit(child, name)
            else:
                visit(lst, parent)

    # Корневая панель окна: элементы верхнего уровня (spec §4)
    root_panel = next((x for x in window if isinstance(x, list) and x and x[0] == PANEL_GUID), None)
    if root_panel is not None:
        # Собственные обработчики и страницы корневой панели - в [1] (дочерние элементы - дальше)
        own = root_panel[1] if len(root_panel) > 1 and isinstance(root_panel[1], list) else []
        panel_events = []
        for code, proc in _handlers_in(own):
            ev_name = _event_name("Панель", code)
            if ev_name.startswith("код "):
                unknown.append(f"событие Панель код {code}")
            panel_events.append({"event": ev_name, "handler": proc})
        pages = _pages(own)
        if len(pages) < 2:  # одна страница «Страница1» - у каждой формы, это не информация
            pages = []
        if panel_events or pages:
            panel: Dict[str, Any] = {"name": ROOT_PANEL_NAME, "type": "Панель"}
            if panel_events:
                panel["events"] = panel_events
            if pages:
                panel["pages"] = pages
            elements.append(panel)
        for child in root_panel[1:]:
            if isinstance(child, list):
                visit(child, "")

    return {"kind": "ordinary", "title": title or "", "form_kind": form_kind, "version": _num(root[0]),
            "events": events, "elements": elements, "commands": commands,
            "attributes": _attributes(root[2], type_ids) if isinstance(root[2], list) else [],
            "unknown": sorted(set(unknown))}
