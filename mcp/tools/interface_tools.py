# -*- coding: utf-8 -*-
"""Меню обычных интерфейсов (Interfaces/<Имя>/Ext/Interface.bin): что и откуда открывает пользователь.

Формат описан в specs/1c-configuration-spec.md, «Interface.bin — структура»: скобочный формат 1С,
дерево элементов и узлов, панели (первая - главное меню). Отсюда - пункты меню с путём
(«Главное меню / Документы / Возвраты») и целью: команда объекта метаданных («Обработка.X: Открыть обработку»,
при наличии - конкретная форма) или процедура общего модуля.

Читается на запрос из папки вивантаження (config_files.config_dir), кэш - по времени изменения файлов.
"""
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

KIND_COMMAND = "88feaf15-7cd4-4fe8-9868-ed69cbea1957"
KIND_NODE_REF = "abde0c9a-18a6-4e0c-bbaa-af26b911b3e6"
KIND_PROCEDURE = "73f90e15-2766-4c71-bd4c-d3cd2992f475"
KIND_SUBMENU = "c93a51ed-b2d1-47f1-948d-38373f8710af"
KIND_PROCEDURE_NO_MODULE = "e1692cc2-605b-4535-84dd-28440238746c"

# Вид команды -> класс объекта (действие читается только из строки описания, см. спеку)
COMMAND_CLASS = {
    "7fad1973-8f65-4eb1-a285-71a48ca2d01f": "Документ", "c29f8840-2b63-11d6-a3c7-0050bae0a776": "Отчет",
    "f4785539-c5fb-40da-90be-b235496ec9aa": "Справочник", "203562fd-7bf3-46fb-8604-c3cc5a1bd885": "Обработка",
    "31d64ca0-f642-11d5-a3c7-0050bae0a776": "РегистрСведений",
    "1784fe30-ca08-11d5-b9a5-0050bae0a95d": "ЖурналДокументов", "a0bdf114-a18a-4ad9-be71-c9dfb7771ed9": "Интерфейс",
    "bdb287f0-0de8-4050-9732-3a4885c3a064": "Задача/БизнесПроцесс",
    "b63b65aa-1950-4246-8827-3686a8d4cc07": "ПланВидовРасчета", "e2c7e527-d739-4aab-8125-1e311edceaa8": "ОбщаяФорма",
    "1e288c58-9dca-4e20-9c13-50b82367819e": "ПланСчетов",
    "b6369718-ce78-41bf-8b06-b3a126a17e2c": "ПланВидовХарактеристик",
    "6b9c77e0-1666-11d6-a3c7-0050bae0a776": "РегистрНакопления",
    "1d1bf566-8a48-463e-a09a-25ee0a1c4e42": "РегистрРасчета",
    "ee999676-5ac0-49d2-bd5d-3a4ee6a776b0": "РегистрБухгалтерии",
}

MAX_DEPTH = 12         # защита от циклов подменю
REFS_SHOWN = 20         # пунктов меню на объект в find_object_references


class Q(str):
    """Строка в кавычках (в отличие от голого токена: числа, uuid)."""


def parse_brackets(text: str) -> Any:
    """Скобочный формат 1С -> вложенные списки; строки в кавычках - Q, прочее - str."""
    text = text.lstrip("﻿")
    pos, n = 0, len(text)
    stack: List[list] = []
    root = None
    while pos < n:
        ch = text[pos]
        if ch == "{":
            node: list = []
            if stack:
                stack[-1].append(node)
            stack.append(node)
            pos += 1
        elif ch == "}":
            if not stack:
                raise ValueError(f"лишняя '}}' в позиции {pos}")
            done = stack.pop()
            if not stack:
                root = done
            pos += 1
        elif ch == '"':
            end, parts = pos + 1, []
            while True:
                q = text.find('"', end)
                if q < 0:
                    raise ValueError(f"незакрытая строка с позиции {pos}")
                parts.append(text[end:q])
                if q + 1 < n and text[q + 1] == '"':
                    parts.append('"')
                    end = q + 2
                    continue
                pos = q + 1
                break
            if stack:
                stack[-1].append(Q("".join(parts)))
        elif ch in ", \t\r\n":
            pos += 1
        else:
            end = pos
            while end < n and text[end] not in ",{}\r\n":
                end += 1
            if stack:
                stack[-1].append(text[pos:end].strip())
            pos = end
    if stack or root is None:
        raise ValueError("несбалансированные скобки")
    return root


def ml_text(value: Any) -> str:
    """Многоязычная строка {1, N, {"ru","…"}, …} -> текст (ru, иначе первый язык)."""
    if not isinstance(value, list) or len(value) < 3:
        return ""
    pairs = [v for v in value[2:] if isinstance(v, list) and len(v) >= 2]
    for lang, text in ((p[0], p[1]) for p in pairs):
        if lang == "ru":
            return str(text)
    return str(pairs[0][1]) if pairs else ""


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _overrides(element: list) -> Dict[str, Any]:
    """Переопределения после маски: бит 2 - заголовок, 4 - подсказка, 1 - картинка, 8 - (?)."""
    if len(element) < 6:
        return {}
    mask = _int(element[5])
    values = element[6:]
    result, i = {}, 0
    for bit, key in ((2, "title"), (4, "tooltip"), (1, "picture"), (8, "x8")):
        if mask & bit and i < len(values):
            result[key] = values[i]
            i += 1
    return result


def _command(data: list, forms: Dict[str, str]) -> Dict[str, Any]:
    """Данные команды объекта: описание «Тип.Имя: Действие», синоним, форма."""
    out: Dict[str, Any] = {"kind": "command", "object_uuid": str(data[1]) if len(data) > 1 else "",
                           "object_class": COMMAND_CLASS.get(str(data[2]) if len(data) > 2 else "", "")}
    desc =next((v for v in data if isinstance(v, list) and len(v) >= 2 and isinstance(v[1], Q)
                 and ":" in v[1] and v[0] == "1"), None)
    if desc:
        target, _, action = desc[1].partition(":")
        out["target"] = target.strip()
        out["action"] = action.strip()
        out["synonym"] = ml_text(desc[2]) if len(desc) > 2 else ""
    form = next((v for v in data if isinstance(v, list) and v and v[0] in ("#", "U")), None)
    if form and form[0] == "#":
        ref = form[2] if len(form) > 2 and isinstance(form[2], list) else []
        uid = ref[1] if len(ref) > 1 else ""
        out["form"] = forms.get(uid, f"форма {uid}" if uid else "")
    return out


def parse_interface(text: str, forms: Optional[Dict[str, str]] = None,
                    modules: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """Interface.bin -> пункты меню: {panel, path[], kind, target, action, form, procedure, module, name}.

    kind: command (команда объекта), procedure (процедура общего модуля), unknown (вид не распознан).
    Подменю и именованные группы раскрываются в путь; разделители пропускаются."""
    forms, modules = forms or {}, modules or {}
    root = parse_brackets(text)
    tree = root[1]
    n = _int(tree[4])
    elements = {e[1]: e for e in tree[5:5 + n] if isinstance(e, list) and len(e) > 4}
    m = _int(tree[5 + n]) if len(tree) > 5 + n else 0
    nodes: Dict[Tuple[str, str], list] = {}
    for node in tree[6 + n:6 + n + m]:
        if isinstance(node, list) and len(node) > 4:
            nodes[(node[1], node[2])] = node

    items: List[Dict[str, Any]] = []

    def walk(key: Tuple[str, str], path: List[str], panel: str, depth: int) -> None:
        node = nodes.get(key)
        if node is None or depth > MAX_DEPTH:
            return
        c = _int(node[4])
        pairs = node[5:5 + 2 * c]
        for uid, props in zip(pairs[0::2], pairs[1::2]):
            element = elements.get(uid)
            if element is None:
                continue
            name = str(props[1]) if isinstance(props, list) and len(props) > 1 else ""
            title = ml_text(props[4]) if isinstance(props, list) and len(props) > 4 else ""
            over = _overrides(element)
            title = title or ml_text(over.get("title"))
            kind, data = element[3], element[4] if isinstance(element[4], list) else []
            if kind == KIND_SUBMENU:
                if len(data) > 2:
                    walk((data[1], data[2]), path + [title or name or "(подменю)"], panel, depth + 1)
                continue
            if kind == KIND_NODE_REF:
                if len(data) > 2 and (data[1], data[2]) in nodes:
                    sub = path + [title] if title else path
                    walk((data[1], data[2]), sub, panel, depth + 1)
                continue  # иначе разделитель
            item: Dict[str, Any] = {"panel": panel, "name": name}
            if kind == KIND_COMMAND:
                item.update(_command(data, forms))
                title = title or item.get("synonym") or item.get("target", "")
            elif kind in (KIND_PROCEDURE, KIND_PROCEDURE_NO_MODULE):
                item["kind"] = "procedure"
                item["procedure"] = str(data[1]) if len(data) > 1 else ""
                mod = data[2] if len(data) > 2 and isinstance(data[2], str) and not isinstance(data[2], Q) else ""
                item["module"] = modules.get(mod, "") if mod else ""
            else:
                item["kind"] = "unknown"
            item["path"] = path + [title or name or "(без заголовка)"]
            items.append(item)

    k = _int(root[2]) if len(root) > 2 else 0
    panels = [p for p in root[3:3 + 2 * k] if isinstance(p, list)]
    for panel in panels:
        if len(panel) < 6:
            continue
        panel_title = ml_text(panel[5]) or "(панель)"
        walk((panel[1], panel[2]), [panel_title], panel_title, 0)
    return items


_DUMP_RE = re.compile(r'<Metadata name="([^"]+)" id="([0-9a-f-]{36})"')


def dump_names(config_dir: Path) -> Tuple[Dict[str, str], Dict[str, str]]:
    """ConfigDumpInfo.xml -> (uuid формы -> «Форма», uuid общего модуля -> «ОбщийМодуль.Имя»)."""
    forms: Dict[str, str] = {}
    modules: Dict[str, str] = {}
    path = config_dir / "ConfigDumpInfo.xml"
    if not path.exists():
        return forms, modules
    for name, uid in _DUMP_RE.findall(path.read_text(encoding="utf-8-sig", errors="replace")):
        parts = name.split(".")
        if len(parts) == 4 and parts[2] == "Form":
            forms[uid] = parts[3]
        elif len(parts) == 2 and parts[0] == "CommonForm":
            forms[uid] = parts[1]
        elif len(parts) == 2 and parts[0] == "CommonModule":
            modules[uid] = f"ОбщийМодуль.{parts[1]}"
    return forms, modules


_cache: Dict[str, Any] = {"key": None, "menus": {}, "errors": {}}


def load_menus(config_dir: Path) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, str]]:
    """Все интерфейсы выгрузки: {имя интерфейса: пункты}, {имя: ошибка разбора}. Кэш по mtime файлов."""
    files = sorted((config_dir / "Interfaces").glob("*/Ext/Interface.bin"))
    key = (str(config_dir), tuple((str(f), f.stat().st_mtime_ns) for f in files))
    if _cache["key"] == key:
        return _cache["menus"], _cache["errors"]
    forms, modules = dump_names(config_dir)
    menus: Dict[str, List[Dict[str, Any]]] = {}
    errors: Dict[str, str] = {}
    for f in files:
        name = f.parent.parent.name
        try:
            menus[name] = parse_interface(f.read_text(encoding="utf-8-sig", errors="replace"), forms, modules)
        except Exception as e:  # формат восстановлен по выгрузкам: один битый файл не ломает остальные
            errors[name] = str(e)
            logger.warning("Interface.bin %s: %s", name, e)
    _cache.update(key=key, menus=menus, errors=errors)
    return menus, errors


def item_line(item: Dict[str, Any]) -> str:
    path = " / ".join(item.get("path") or [])
    if item.get("kind") == "command" and not item.get("target"):
        cls = item.get("object_class") or "объект"
        tail = (f"{cls}, которого нет в выгрузке (uuid {item.get('object_uuid', '?')}): вероятно, удалён, "
                f"а интерфейс не обновлён")
    elif item.get("kind") == "command":
        target = item.get("target", "?")
        tail = f"{target}: {item.get('action', '')}".rstrip(": ")
        if item.get("form"):
            tail += f" (форма {item['form']})"
    elif item.get("kind") == "procedure":
        tail = f"процедура {item.get('procedure', '?')}" + (f" ({item['module']})" if item.get("module") else "")
    else:
        tail = "действие не распознано"
    return f"{path} → {tail}"


def menu_references(menus: Dict[str, List[Dict[str, Any]]], object_type: str,
                    object_name: str) -> List[Tuple[str, Dict[str, Any]]]:
    """Пункты меню, открывающие объект «Тип.Имя» (по строке описания команды), или для общего модуля -
    вызывающие его процедуры."""
    full = f"{object_type}.{object_name}"
    return [(iface, it) for iface in sorted(menus) for it in menus[iface]
            if (it.get("kind") == "command" and it.get("target") == full)
            or (it.get("kind") == "procedure" and it.get("module") == full)]


def menu_section(menus: Dict[str, List[Dict[str, Any]]], object_type: str, object_name: str,
                 limit: int = REFS_SHOWN) -> List[str]:
    """Блок «Меню интерфейсов» для find_object_references; пусто, если пунктов нет."""
    refs = menu_references(menus, object_type, object_name)
    if not refs:
        return []
    ifaces = sorted({i for i, _ in refs})
    lines = [f"## Меню интерфейсов ({len(refs)} пунктов в {len(ifaces)} интерфейсах) - откуда открывает "
             f"пользователь", ""]
    for iface, it in refs[:limit]:
        lines.append(f"- **Интерфейс.{iface}**: {item_line(it)}")
    if len(refs) > limit:
        lines.append(f"- … ещё {len(refs) - limit}; все пункты интерфейса - "
                     f"get_object_metadata(\"Интерфейс\", \"<имя>\")")
    lines.append("")
    return lines
