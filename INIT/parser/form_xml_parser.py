# -*- coding: utf-8 -*-
"""Структура управляемой формы 1С (Ext/Form.xml) -> form_structure.

По спецификации D:/1C/Projects/docs/1c-form-spec.md: события формы (все, callType - признак расширения),
дерево ChildItems (имя, вид, заголовок, DataPath, родитель, события), команды (Action) и кнопки
(CommandName = Form.Command.X), реквизиты (все типы, MainAttribute), параметры (KeyParameter).
Модель - та же, что у обычных форм (form_bin_parser.parse_ordinary_form).
"""
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from config_extras import generated_type_name
from form_codes import MANAGED_ELEMENT_TYPES, MANAGED_EVENT_GUIDS, MANAGED_EVENTS, MANAGED_SKIP_ELEMENTS

_GUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

NS = {"f": "http://v8.1c.ru/8.3/xcf/logform", "v8": "http://v8.1c.ru/8.1/data/core"}
CALL_TYPES = {"Before": "Перед", "After": "После", "Override": "Вместо", "Instead": "Вместо"}


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _ml(el: Optional[ET.Element]) -> str:
    """Мультиязычная строка (ru, иначе первая)."""
    if el is None:
        return ""
    items = el.findall("v8:item", NS)
    for it in items:
        if (it.findtext("v8:lang", "", NS) or "") == "ru":
            return (it.findtext("v8:content", "", NS) or "").strip()
    return (items[0].findtext("v8:content", "", NS) or "").strip() if items else (el.text or "").strip()


def event_name(name: str, handler: str = "") -> str:
    """Имя события по-русски. GUID вместо имени (события основного реквизита) - по таблице, иначе
    по имени обработчика (типовое имя обработчика совпадает с событием)."""
    if _GUID_RE.match(name or ""):
        return MANAGED_EVENT_GUIDS.get(name.lower()) or handler or name
    return MANAGED_EVENTS.get(name, name)


def _events(parent: ET.Element) -> List[Dict[str, str]]:
    result = []
    events = parent.find("f:Events", NS)
    for ev in (events if events is not None else []):
        handler = (ev.text or "").strip()
        if not handler:
            continue
        item = {"event": event_name(ev.get("name", ""), handler), "handler": handler}
        if ev.get("callType"):
            item["call_type"] = CALL_TYPES.get(ev.get("callType"), ev.get("callType"))
        result.append(item)
    return result


def _types(type_el: Optional[ET.Element], normalize: Callable[[str], str]) -> str:
    if type_el is None:
        return ""
    names = []
    for t in type_el.iter():
        if t is type_el or _local(t.tag) not in ("Type", "TypeSet") or not t.text:
            continue
        name = normalize(t.text.strip())
        if re.match(r"^[A-Za-z]+\.", name):  # DataProcessorObject.X -> ОбработкаОбъект.X
            name = generated_type_name(name)
        names.append(name)
    return ", ".join(names) or "Произвольный"


def parse_managed_form(form_xml: Path, normalize: Callable[[str], str]) -> Dict[str, Any]:
    root = ET.parse(form_xml).getroot()
    unknown: List[str] = []
    title = _ml(root.find("f:Title", NS))

    elements: List[Dict[str, Any]] = []
    buttons_by_command: Dict[str, List[Dict[str, str]]] = {}

    def collect_buttons(bar: ET.Element):
        """Кнопки командной панели/контекстного меню элемента (AutoCommandBar, ContextMenu таблицы и т.п.):
        сами панели в elements не попадают, а кнопки привязываются к командам (Form.Command.X)."""
        panel = bar.get("name", "")
        for btn in bar.iter():
            command = btn.findtext("f:CommandName", "", NS).strip() if btn is not bar else ""
            if command and btn.get("name"):
                buttons_by_command.setdefault(command, []).append(
                    {"name": btn.get("name"), "title": _ml(btn.find("f:Title", NS)), "panel": panel})

    def visit(container: Optional[ET.Element], parent: str, page: str):
        if container is None:
            return
        for el in container:
            tag = _local(el.tag)
            name = el.get("name")
            if tag in ("ContextMenu", "AutoCommandBar"):
                collect_buttons(el)
                continue
            if not name or tag in MANAGED_SKIP_ELEMENTS:
                continue
            etype = MANAGED_ELEMENT_TYPES.get(tag)
            if not etype:
                unknown.append(f"элемент {tag}")
                etype = tag
            item: Dict[str, Any] = {"name": name, "type": etype}
            t = _ml(el.find("f:Title", NS))
            if t:
                item["title"] = t
            path = el.findtext("f:DataPath", "", NS).strip()
            if path:
                item["data_path"] = path
            if parent:
                item["parent"] = parent
            if page and page != parent:
                item["page"] = page
            ev = _events(el)
            for e in ev:
                if e["event"] not in MANAGED_EVENTS.values():
                    unknown.append(f"событие {e['event']}")
            if ev:
                item["events"] = ev
            command = el.findtext("f:CommandName", "", NS).strip()
            if command:
                item["command"] = command
                buttons_by_command.setdefault(command, []).append({"name": name, "title": t,
                                                                   "panel": parent or ""})
            elements.append(item)
            # Панель и контекстное меню элемента (таблицы, поля) - не в ChildItems, а соседними узлами
            for bar_tag in ("f:ContextMenu", "f:AutoCommandBar"):
                bar = el.find(bar_tag, NS)
                if bar is not None:
                    collect_buttons(bar)
            visit(el.find("f:ChildItems", NS), name, name if tag == "Page" else page)

    visit(root.find("f:ChildItems", NS), "", "")
    auto_bar = root.find("f:AutoCommandBar", NS)
    if auto_bar is not None:
        visit(auto_bar.find("f:ChildItems", NS), auto_bar.get("name", "КоманднаяПанель"), "")

    commands = []
    cmds = root.find("f:Commands", NS)
    for c in (cmds if cmds is not None else []):
        name = c.get("name", "")
        item: Dict[str, Any] = {"name": name, "kind": "Процедура"}
        t = _ml(c.find("f:Title", NS))
        if t:
            item["title"] = t
        action = c.find("f:Action", NS)
        if action is not None and (action.text or "").strip():
            item["handler"] = action.text.strip()
            if action.get("callType"):
                item["call_type"] = CALL_TYPES.get(action.get("callType"), action.get("callType"))
        item["buttons"] = buttons_by_command.pop(f"Form.Command.{name}", [])
        commands.append(item)
    # Кнопки стандартных и общих команд (Form.StandardCommand.X, CommonCommand.X) - без обработчика в модуле
    for command, buttons in sorted(buttons_by_command.items()):
        commands.append({"name": command, "kind": "Стандартная" if ".StandardCommand." in command else "Общая",
                         "buttons": buttons})

    attributes = []
    attrs = root.find("f:Attributes", NS)
    for a in (attrs if attrs is not None else []):
        if _local(a.tag) != "Attribute":
            continue
        item = {"name": a.get("name", ""), "type": _types(a.find("f:Type", NS), normalize)}
        if (a.findtext("f:MainAttribute", "", NS) or "").strip() == "true":
            item["main"] = True
        # Колонки: собственные (<Columns><Column>) и дополнительные колонки табличных частей основного
        # реквизита (<AdditionalColumns table="Объект.Товары"><Column>) - с префиксом своей ТЧ: "Товары.Колонка"
        columns = []
        cols_el = a.find("f:Columns", NS)
        for c in (cols_el if cols_el is not None else []):
            if _local(c.tag) == "Column" and c.get("name"):
                columns.append(c.get("name"))
            elif _local(c.tag) == "AdditionalColumns":
                table = c.get("table", "")
                owner, _, ts = table.partition(".")
                prefix = ts if owner == item["name"] and ts else table
                columns += [f"{prefix}.{x.get('name')}" if prefix else x.get("name")
                            for x in c if _local(x.tag) == "Column" and x.get("name")]
        if columns:
            item["columns"] = columns
        attributes.append(item)

    parameters = []
    params = root.find("f:Parameters", NS)
    for p in (params if params is not None else []):
        item = {"name": p.get("name", ""), "type": _types(p.find("f:Type", NS), normalize)}
        if (p.findtext("f:KeyParameter", "", NS) or "").strip() == "true":
            item["key"] = True
        parameters.append(item)

    return {"kind": "managed", "title": title, "events": _events(root), "elements": elements,
            "commands": commands, "attributes": attributes, "parameters": parameters,
            "unknown": sorted(set(unknown))}
