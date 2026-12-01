#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Макеты объекта из выгрузки (разбор при запросе, без индекса): табличный документ (MXL, SpreadsheetDocument)
и схема компоновки данных (СКД, DataCompositionSchema).

Форматы - по спецификациям выгрузки: Template.xml табличного документа (namedItem, rowsItem/c, parameter,
detailParameter, format.fillType) и DataCompositionSchema (dataSet, field, calculatedField, totalField, parameter,
template/groupTemplate, settingsVariant).
"""
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

NS_SS = "http://v8.1c.ru/8.2/data/spreadsheet"
NS_V8 = "http://v8.1c.ru/8.1/data/core"
NS_XSI = "http://www.w3.org/2001/XMLSchema-instance"
NS_DCS = "http://v8.1c.ru/8.1/data-composition-system/schema"
NS_DCSCOM = "http://v8.1c.ru/8.1/data-composition-system/common"
NS_DCSCOR = "http://v8.1c.ru/8.1/data-composition-system/core"
NS_DCSSET = "http://v8.1c.ru/8.1/data-composition-system/settings"
NS_DCSAT = "http://v8.1c.ru/8.1/data-composition-system/area-template"

TEMPLATE_TYPES = {"SpreadsheetDocument": "табличный документ", "DataCompositionSchema": "схема компоновки данных",
                  "TextDocument": "текстовый документ", "BinaryData": "двоичные данные", "AddIn": "внешняя компонента",
                  "HTMLDocument": "HTML-документ", "ActiveDocument": "активный документ", "GeographicalSchema": "географическая схема",
                  "GraphicalSchema": "графическая схема", "DataCompositionAppearanceTemplate": "макет оформления СКД"}

_TYPE_RE = re.compile(r"<TemplateType>([^<]+)</TemplateType>")
_SYN_RE = re.compile(r"<Synonym>.*?<v8:content>([^<]*)</v8:content>", re.S)


def _t(ns: str, tag: str) -> str:
    return f"{{{ns}}}{tag}"


def _xsi_type(el) -> str:
    return (el.get(_t(NS_XSI, "type")) or "").split(":")[-1]


PREFERRED_LANGS = ("ru", "uk", "en")


def _local_string(el) -> str:
    """v8:LocalStringType (русский, иначе первый язык) или простой текст."""
    if el is None:
        return ""
    items = el.findall(f".//{_t(NS_V8, 'item')}")
    if items:
        by_lang = {(i.findtext(_t(NS_V8, "lang")) or ""): (i.findtext(_t(NS_V8, "content")) or "") for i in items}
        lang = next((l for l in PREFERRED_LANGS if l in by_lang), None)
        return (by_lang[lang] if lang else next(iter(by_lang.values()))).strip()
    content = el.find(f".//{_t(NS_V8, 'content')}")
    if content is not None:
        return (content.text or "").strip()
    return (el.text or "").strip()


def _types(el) -> List[str]:
    """Типы из valueType: xs:string -> Строка, d5p1:CatalogRef.X -> СправочникСсылка.X."""
    if el is None:
        return []
    names = {"string": "Строка", "decimal": "Число", "dateTime": "Дата", "boolean": "Булево",
             "StandardPeriod": "СтандартныйПериод", "StandardBeginningDate": "СтандартнаяДатаНачала"}
    refs = {"CatalogRef": "СправочникСсылка", "DocumentRef": "ДокументСсылка", "EnumRef": "ПеречислениеСсылка",
            "ChartOfCharacteristicTypesRef": "ПланВидовХарактеристикСсылка", "ChartOfAccountsRef": "ПланСчетовСсылка",
            "ExchangePlanRef": "ПланОбменаСсылка", "BusinessProcessRef": "БизнесПроцессСсылка", "TaskRef": "ЗадачаСсылка"}
    result = []
    for t in el.iter(_t(NS_V8, "Type")):
        raw = (t.text or "").split(":")[-1]
        head, _, tail = raw.partition(".")
        result.append(f"{refs[head]}.{tail}" if head in refs and tail else names.get(raw, raw))
    return result


# ---------------------------------------------------------------- список макетов объекта
def list_templates(templates_dir: Path) -> List[Dict[str, str]]:
    """[{name, type, synonym}] по файлам Templates/<Макет>.xml."""
    result = []
    if not templates_dir.is_dir():
        return result
    for meta in sorted(templates_dir.glob("*.xml")):
        text = meta.read_text(encoding="utf-8-sig", errors="replace")
        m, s = _TYPE_RE.search(text), _SYN_RE.search(text)
        result.append({"name": meta.stem, "type": m.group(1).strip() if m else "",
                       "synonym": s.group(1).strip() if s else ""})
    return result


def template_type(meta_xml: Path) -> str:
    if not meta_xml.is_file():
        return ""
    m = _TYPE_RE.search(meta_xml.read_text(encoding="utf-8-sig", errors="replace"))
    return m.group(1).strip() if m else ""


# ---------------------------------------------------------------- табличный документ
def parse_spreadsheet(path: Path) -> Dict[str, Any]:
    """Области (namedItem) и содержимое ячеек: параметры, параметры расшифровки, шаблоны, тексты.

    Строки и колонки в результате - с 1 (как в конфигураторе); в XML - с 0."""
    root = ET.parse(path).getroot()
    q = lambda tag: _t(NS_SS, tag)
    # Палитра форматов 1-based: (fillType, строка формата ЧДЦ=2 ...)
    formats = [(None, "")] + [(f.findtext(q("fillType")), _local_string(f.find(q("format"))))
                              for f in root.findall(q("format"))]
    cells = []  # {row, col, parameter, detail, text, fill}
    for item in root.findall(q("rowsItem")):
        r_from = int(item.findtext(q("index")) or 0)
        r_to = int(item.findtext(q("indexTo")) or r_from)
        row = item.find(q("row"))
        if row is None:
            continue
        cols_id = (row.findtext(q("columnsID")) or "").strip()  # дополнительный набор колонок строки
        col = -1
        for group in row.findall(q("c")):
            i = group.findtext(q("i"))
            col = int(i) if i is not None else col + 1
            content = group.find(q("c"))
            if content is None:
                continue
            f = content.findtext(q("f"))
            fill, fmt = formats[int(f)] if f and f.isdigit() and int(f) < len(formats) else (None, "")
            cell = {"col": col + 1, "parameter": (content.findtext(q("parameter")) or "").strip(),
                    "detail": (content.findtext(q("detailParameter")) or "").strip(),
                    "text": _local_string(content.find(q("tl"))), "fill": fill or "", "format": fmt,
                    "columns": cols_id}
            if cell["parameter"] or cell["detail"] or cell["text"]:
                for r in range(r_from, r_to + 1):
                    cells.append(dict(cell, row=r + 1))
    # Параметры рисунков (drawing типа Text с <parameter>): привязаны к ячейке начала рисунка
    for d in root.findall(q("drawing")):
        param = (d.findtext(q("parameter")) or "").strip()
        detail = (d.findtext(q("detailParameter")) or "").strip()
        if not (param or detail):
            continue
        cells.append({"row": int(d.findtext(q("beginRow")) or 0) + 1, "col": int(d.findtext(q("beginColumn")) or 0) + 1,
                      "parameter": param, "detail": detail, "text": "", "fill": "", "format": "",
                      "columns": "", "drawing": True})
    areas = []
    for item in root.findall(q("namedItem")):
        name = (item.findtext(q("name")) or "").strip()
        if _xsi_type(item) == "NamedItemDrawing":
            areas.append({"name": name, "type": "Drawing"})
            continue
        area = item.find(q("area"))
        if area is None:
            continue
        num = lambda tag: int(area.findtext(q(tag)) or -1)
        areas.append({"name": name, "type": area.findtext(q("type")) or "",
                      "rows": (num("beginRow"), num("endRow")), "cols": (num("beginColumn"), num("endColumn")),
                      "columns": (area.findtext(q("columnsID")) or "").strip()})
    for a in areas:
        if a["type"] == "Drawing":
            a["cells"] = []
            continue
        r0, r1 = a["rows"]
        c0, c1 = a["cols"]
        # Номера колонок - в наборе колонок строки: область по колонкам берёт ячейки своего набора
        a["cells"] = [c for c in cells
                      if (r0 < 0 or r0 + 1 <= c["row"] <= r1 + 1)
                      and (c0 < 0 or (c0 + 1 <= c["col"] <= c1 + 1 and c["columns"] == a["columns"]))]
    in_rows = {id(c) for a in areas if a["type"] == "Rows" for c in a["cells"]}
    outside = [c for c in cells if id(c) not in in_rows]
    height = int(root.findtext(q("height")) or 0)
    return {"areas": areas, "outside": outside, "height": height, "cells": len(cells)}


def _template_params(text: str) -> List[str]:
    return re.findall(r"\[([^\[\]]+)\]", text or "")


def format_spreadsheet(data: Dict[str, Any], max_texts: int = 12) -> List[str]:
    out = [f"Строк: {data['height']}, областей: {len(data['areas'])}", ""]

    def cell_lines(cells: List[Dict[str, Any]]) -> List[str]:
        params, texts = [], []
        for c in cells:
            where = f"R{c['row']}C{c['col']}" + (", рисунок" if c.get("drawing") else "")
            if c["parameter"]:
                params.append(f"{c['parameter']}" + (f" [расшифровка: {c['detail']}]" if c["detail"] else "")
                              + (f" {{{c['format']}}}" if c["format"] else "") + f" ({where})")
            elif c["fill"] == "Template" and _template_params(c["text"]):
                params.append(f"шаблон «{c['text'][:80]}»" + (f" [расшифровка: {c['detail']}]" if c["detail"] else "")
                              + f" ({where})")
            elif c["detail"]:
                params.append(f"«{c['text'][:40]}» [расшифровка: {c['detail']}] ({where})")
            elif c["text"]:
                texts.append(c["text"].replace("\n", " ")[:50])
        lines = []
        if params:
            lines.append("   Параметры: " + "; ".join(params))
        if texts:
            uniq = list(dict.fromkeys(texts))
            lines.append("   Тексты: " + " | ".join(uniq[:max_texts])
                         + (f" … ещё {len(uniq) - max_texts}" if len(uniq) > max_texts else ""))
        return lines

    for a in data["areas"]:
        if a["type"] == "Drawing":
            out.append(f"- **{a['name']}** (рисунок)")
            continue
        r0, r1 = a["rows"]
        c0, c1 = a["cols"]
        span = {"Rows": f"строки {r0 + 1}-{r1 + 1}" if r1 != r0 else f"строка {r0 + 1}",
                "Columns": f"колонки {c0 + 1}-{c1 + 1}"}.get(a["type"], f"R{r0 + 1}C{c0 + 1}:R{r1 + 1}C{c1 + 1}")
        out.append(f"- **{a['name']}** ({span})")
        out += cell_lines(a["cells"])
    if data["outside"]:
        out.append("- (вне именованных областей строк)")
        out += cell_lines(data["outside"])
    return out


def spreadsheet_names(data: Dict[str, Any]) -> Tuple[List[str], List[str], List[str]]:
    """(области, параметры, параметры расшифровки) - для поиска обращений в коде."""
    areas = [a["name"] for a in data["areas"]]
    params, details = [], []
    for a in data["areas"]:
        for c in a["cells"]:
            for p in ([c["parameter"]] if c["parameter"] else []) + (
                    _template_params(c["text"]) if c["fill"] == "Template" else []):
                if p not in params:
                    params.append(p)
            if c["detail"] and c["detail"] not in details:
                details.append(c["detail"])
    for c in data["outside"]:
        if c["parameter"] and c["parameter"] not in params:
            params.append(c["parameter"])
        if c["detail"] and c["detail"] not in details:
            details.append(c["detail"])
    return areas, params, details


# ---------------------------------------------------------------- схема компоновки данных
def _settings_items(parent, ns_set) -> List[Dict[str, Any]]:
    """Элементы структуры варианта: группировки, таблицы, диаграммы (рекурсивно)."""
    result = []
    for item in parent.findall(_t(ns_set, "item")):
        kind = _xsi_type(item)
        if kind not in ("StructureItemGroup", "StructureItemTable", "StructureItemChart", "StructureItemNestedObject"):
            continue
        fields = [(g.findtext(_t(ns_set, "field")) or "").strip()
                  for g in item.findall(f"{_t(ns_set, 'groupItems')}/{_t(ns_set, 'item')}")]
        node = {"kind": kind, "name": (item.findtext(_t(ns_set, "name")) or item.findtext(_t(ns_set, "objectID"))
                                       or "").strip(),
                "fields": [f for f in fields if f], "filters": _filters(item, ns_set),
                "appearance": _conditional_appearance(item, ns_set), "children": _settings_items(item, ns_set)}
        for axis in ("row", "column", "point", "series"):
            for sub in item.findall(_t(ns_set, axis)):
                f = [(g.findtext(_t(ns_set, "field")) or "").strip()
                     for g in sub.findall(f"{_t(ns_set, 'groupItems')}/{_t(ns_set, 'item')}")]
                node["children"].append({"kind": axis, "name": (sub.findtext(_t(ns_set, "name")) or "").strip(),
                                         "fields": [x for x in f if x], "filters": _filters(sub, ns_set),
                                         "children": _settings_items(sub, ns_set)})
        result.append(node)
    return result


def _value_text(el) -> str:
    """Значение настройки: стандартный период, список значений, локализованная строка, пусто (xsi:nil)."""
    if el is None:
        return ""
    if el.get(_t(NS_XSI, "nil")) == "true":
        return "пусто"
    variant = el.find(_t(NS_V8, "variant"))
    if variant is not None:
        return (variant.text or "").strip()
    values = [(v.text or "").strip() for v in el.iter(_t(NS_V8, "value")) if (v.text or "").strip()]
    if values:
        return "[" + ", ".join(values[:5]) + (" …" if len(values) > 5 else "") + "]"
    if el.find(f".//{_t(NS_V8, 'content')}") is not None:
        return _local_string(el)
    return (el.text or "").strip()


_GROUP_LABELS = {"AndGroup": "И", "OrGroup": "ИЛИ", "NotGroup": "НЕ"}


def _filter_items(flt, ns_set) -> List[str]:
    """Отбор: сравнения и группы И / ИЛИ / НЕ (рекурсивно); верхний уровень - через И."""
    out = []
    for it in flt.findall(_t(ns_set, "item")):
        use = (it.findtext(_t(ns_set, "use")) or "true").strip()
        off = " (выключен)" if use == "false" else ""
        view = (it.findtext(_t(ns_set, "viewMode")) or "").strip()
        view = f" [{view}]" if view and view != "Normal" else ""
        if _xsi_type(it) == "FilterItemGroup":
            label = _GROUP_LABELS.get((it.findtext(_t(ns_set, "groupType")) or "").strip(), "И")
            out.append(f"{label}({'; '.join(_filter_items(it, ns_set))}){off}{view}")
        elif _xsi_type(it) == "FilterItemComparison":
            left = (it.findtext(_t(ns_set, "left")) or "").strip()
            comp = (it.findtext(_t(ns_set, "comparisonType")) or "").strip()
            right = _value_text(it.find(_t(ns_set, "right")))
            out.append(f"{left} {comp}{' ' + right[:40] if right else ''}{off}{view}")
    return out


def _filters(parent, ns_set) -> List[str]:
    flt = parent.find(_t(ns_set, "filter"))
    return _filter_items(flt, ns_set) if flt is not None else []


def _selection(sel, ns_set) -> List[str]:
    """Выбранные поля, включая поля в папках (SelectedItemFolder); SelectedItemAuto - «Авто»."""
    out = []
    if sel is None:
        return out
    for i in sel.findall(_t(ns_set, "item")):
        kind = _xsi_type(i)
        if kind == "SelectedItemField":
            out.append((i.findtext(_t(ns_set, "field")) or "").strip())
        elif kind == "SelectedItemFolder":
            title = _local_string(i.find(_t(ns_set, "lwsTitle"))) or "папка"
            out.append(f"{title}: (" + ", ".join(_selection(i, ns_set)) + ")")
        elif kind == "SelectedItemAuto":
            out.append("Авто")
    return [x for x in out if x]


def _order(parent, ns_set) -> List[str]:
    order = parent.find(_t(ns_set, "order"))
    out = []
    if order is None:
        return out
    for i in order.findall(_t(ns_set, "item")):
        if _xsi_type(i) == "OrderItemField":
            desc = (i.findtext(_t(ns_set, "orderType")) or "").strip() == "Desc"
            out.append((i.findtext(_t(ns_set, "field")) or "").strip() + (" ↓" if desc else ""))
        elif _xsi_type(i) == "OrderItemAuto":
            out.append("Авто")
    return out


def _conditional_appearance(parent, ns_set) -> List[str]:
    """Условное оформление: поля: условие → параметры оформления."""
    ca = parent.find(_t(ns_set, "conditionalAppearance"))
    out = []
    if ca is None:
        return out
    for it in ca.findall(_t(ns_set, "item")):
        if (it.findtext(_t(ns_set, "use")) or "true").strip() == "false":
            continue
        fields = [(f.findtext(_t(ns_set, "field")) or "").strip()
                  for f in it.findall(f"{_t(ns_set, 'selection')}/{_t(ns_set, 'item')}")]
        cond = _filters(it, ns_set)
        app = it.find(_t(ns_set, "appearance"))
        params = []
        if app is not None:
            for p in app.findall(_t(NS_DCSCOR, "item")):
                if (p.findtext(_t(NS_DCSCOR, "use")) or "true").strip() == "false":
                    continue
                name = (p.findtext(_t(NS_DCSCOR, "parameter")) or "").strip()
                value = _value_text(p.find(_t(NS_DCSCOR, "value")))
                params.append(f"{name}={value[:30]}" if value else name)
        out.append((", ".join(f for f in fields if f) or "все поля") + ": " + ("; ".join(cond) or "всегда")
                   + " → " + ", ".join(params))
    return out


def parse_dcs(path: Path) -> Dict[str, Any]:
    return _parse_dcs_element(ET.parse(path).getroot())


def _parse_dcs_element(root) -> Dict[str, Any]:
    """Схема компоновки: корень DataCompositionSchema или <schema> вложенной схемы (nestedSchema)."""
    q = lambda tag: _t(NS_DCS, tag)

    def field_info(f) -> Dict[str, Any]:
        role = f.find(q("role"))
        roles = []
        if role is not None:
            for r in role:
                if (r.text or "").strip() not in ("", "false"):
                    tag = r.tag.split("}")[-1]
                    roles.append(tag if (r.text or "").strip() == "true" else f"{tag}={r.text.strip()}")
        def banned(tag):
            restr = f.find(q(tag))
            return [r.tag.split("}")[-1] for r in restr if (r.text or "").strip() == "true"] if restr is not None else []
        fmt = ""
        app = f.find(q("appearance"))
        if app is not None:
            for p in app.findall(_t(NS_DCSCOR, "item")):
                if (p.findtext(_t(NS_DCSCOR, "parameter")) or "").strip() == "Формат":
                    fmt = _value_text(p.find(_t(NS_DCSCOR, "value")))
        return {"path": (f.findtext(q("dataPath")) or "").strip(), "field": (f.findtext(q("field")) or "").strip(),
                "title": _local_string(f.find(q("title"))), "types": _types(f.find(q("valueType"))),
                "roles": roles, "restricted": banned("useRestriction"), "attr_restricted": banned("attributeUseRestriction"),
                "format": fmt, "presentation": (f.findtext(q("presentationExpression")) or "").strip()}

    def dataset(ds) -> Dict[str, Any]:
        info = {"name": (ds.findtext(q("name")) or "").strip(), "kind": _xsi_type(ds),
                "fields": [field_info(f) if _xsi_type(f) == "DataSetFieldField"
                           # Вложенный набор данных (табличная часть в наборе-запросе): только путь и заголовок
                           else dict(field_info(f), roles=["вложенный набор"])
                           for f in ds.findall(q("field"))
                           if _xsi_type(f) in ("DataSetFieldField", "DataSetFieldNestedDataSet")],
                "query_lines": len((ds.findtext(q("query")) or "").strip().split("\n")) if ds.findtext(q("query")) else 0,
                "object": (ds.findtext(q("objectName")) or "").strip(),
                "items": [dataset(i) for i in ds.findall(q("item"))]}
        return info

    datasets = [dataset(ds) for ds in root.findall(q("dataSet"))]
    links = [{k: (l.findtext(q(k)) or "").strip() for k in ("sourceDataSet", "destinationDataSet", "sourceExpression",
                                                          "destinationExpression", "parameter")}
             for l in root.findall(q("dataSetLink"))]
    calculated = [{"path": (c.findtext(q("dataPath")) or "").strip(),
                   "expression": (c.findtext(q("expression")) or "").strip(),
                   "title": _local_string(c.find(q("title")))} for c in root.findall(q("calculatedField"))]
    totals = [{"path": (t.findtext(q("dataPath")) or "").strip(), "expression": (t.findtext(q("expression")) or "").strip(),
               "group": (t.findtext(q("group")) or "").strip()} for t in root.findall(q("totalField"))]
    params = []
    for p in root.findall(q("parameter")):
        value = p.find(q("value"))
        val = ""
        if value is not None:
            variant = value.find(_t(NS_V8, "variant"))
            val = (variant.text if variant is not None else value.text) or ""
        params.append({"name": (p.findtext(q("name")) or "").strip(), "title": _local_string(p.find(q("title"))),
                       "types": _types(p.find(q("valueType"))), "value": val.strip() or _value_text(value),
                       "expression": (p.findtext(q("expression")) or "").strip(),
                       "hidden": (p.findtext(q("useRestriction")) or "").strip() == "true",
                       "use": (p.findtext(q("use")) or "").strip()})
    area_templates = []
    for t in root.findall(q("template")):
        tparams = []
        for p in t.findall(q("parameter")):
            kind = _xsi_type(p)
            name = (p.findtext(_t(NS_DCSAT, "name")) or "").strip()
            if kind == "DetailsAreaTemplateParameter":
                fields = [(x.findtext(_t(NS_DCSAT, "expression")) or x.findtext(_t(NS_DCSAT, "field")) or "").strip()
                          for x in p.findall(_t(NS_DCSAT, "fieldExpression"))]
                action = (p.findtext(_t(NS_DCSAT, "mainAction")) or "").strip()
                tparams.append(f"{name}: расшифровка по {', '.join(f for f in fields if f) or '?'}"
                               + (f", действие {action}" if action else ""))
            else:
                tparams.append(f"{name} = {(p.findtext(_t(NS_DCSAT, 'expression')) or '').strip()}")
        area_templates.append({"name": (t.findtext(q("name")) or "").strip(), "parameters": tparams})
    text = lambda el, tag: (el.findtext(q(tag)) or "").strip()
    # groupTemplate / groupHeaderTemplate: groupField или groupName (бывают оба) + templateType + template
    group_templates = [{"groupField": text(g, "groupField"), "groupName": text(g, "groupName"),
                        "templateType": text(g, "templateType"), "template": text(g, "template"), "header": header}
                       for header, tag in ((False, "groupTemplate"), (True, "groupHeaderTemplate"))
                       for g in root.findall(q(tag))]
    # Пересечение группировок (кросс-таблица): groupField1|groupName1 + templateType1, ...2, template
    cross_templates = [{"group1": text(g, "groupField1") or text(g, "groupName1"), "type1": text(g, "templateType1"),
                        "group2": text(g, "groupField2") or text(g, "groupName2"), "type2": text(g, "templateType2"),
                        "template": text(g, "template")}
                       for g in root.findall(q("totalFieldsTemplate"))]
    # Макет поля: <fieldTemplate><field>Дата</field><template>Макет1</template></fieldTemplate>
    field_templates = {(f.findtext(q("template")) or "").strip(): (f.findtext(q("field")) or "").strip()
                       for f in root.findall(q("fieldTemplate"))}
    for t in area_templates:
        t["field"] = field_templates.get(t["name"], "")
    variants = []
    for v in root.findall(q("settingsVariant")):
        settings = v.find(_t(NS_DCSSET, "settings"))
        var = {"name": (v.findtext(_t(NS_DCSSET, "name")) or "").strip(),
               "presentation": _local_string(v.find(_t(NS_DCSSET, "presentation"))),
               "selection": [], "filters": [], "order": [], "appearance": [], "data_parameters": [], "structure": [],
               "title": ""}
        if settings is not None:
            var["selection"] = _selection(settings.find(_t(NS_DCSSET, "selection")), NS_DCSSET)
            var["filters"] = _filters(settings, NS_DCSSET)
            var["order"] = _order(settings, NS_DCSSET)
            var["appearance"] = _conditional_appearance(settings, NS_DCSSET)
            dp = settings.find(_t(NS_DCSSET, "dataParameters"))
            if dp is not None:
                for i in dp.findall(_t(NS_DCSCOR, "item")):
                    name = (i.findtext(_t(NS_DCSCOR, "parameter")) or "").strip()
                    use = (i.findtext(_t(NS_DCSCOR, "use")) or "true").strip()
                    view = (i.findtext(_t(NS_DCSSET, "viewMode")) or "").strip()
                    value = _value_text(i.find(_t(NS_DCSCOR, "value")))
                    var["data_parameters"].append(name + (f" = {value[:40]}" if value else "")
                                                  + (" (выключен)" if use == "false" else "")
                                                  + (f" [{view}]" if view and view != "Normal" else ""))
            op = settings.find(_t(NS_DCSSET, "outputParameters"))
            if op is not None:
                for i in op.findall(_t(NS_DCSCOR, "item")):
                    if (i.findtext(_t(NS_DCSCOR, "parameter")) or "").strip() == "Заголовок":
                        var["title"] = _local_string(i.find(_t(NS_DCSCOR, "value")))
            var["structure"] = _settings_items(settings, NS_DCSSET)
        variants.append(var)
    nested = [{"name": (n.findtext(q("name")) or "").strip(), "title": _local_string(n.find(q("title"))),
               "schema": _parse_dcs_element(n.find(q("schema")))}
              for n in root.findall(q("nestedSchema")) if n.find(q("schema")) is not None]
    return {"datasets": datasets, "links": links, "calculated": calculated, "totals": totals, "parameters": params,
            "area_templates": area_templates, "group_templates": group_templates,
            "cross_templates": cross_templates, "variants": variants,
            "nested": nested}


def _structure_lines(nodes: List[Dict[str, Any]], depth: int = 0) -> List[str]:
    labels = {"StructureItemGroup": "группировка", "StructureItemTable": "таблица", "StructureItemChart": "диаграмма",
              "StructureItemNestedObject": "вложенный отчёт", "row": "строки", "column": "колонки",
              "point": "точки", "series": "серии"}
    out = []
    for n in nodes:
        fields = ", ".join(n["fields"]) if n["fields"] else ("детальные записи" if n["kind"] in
                                                             ("StructureItemGroup", "row", "column") else "")
        out.append("     " + "  " * depth + f"- {labels.get(n['kind'], n['kind'])}"
                   + (f" «{n['name']}»" if n["name"] else "") + (f": {fields}" if fields else "")
                   + (f"; отбор: {'; '.join(n['filters'][:10])}" if n.get("filters") else "")
                   + (f"; условное оформление: {' | '.join(n['appearance'][:5])}" if n.get("appearance") else ""))
        out += _structure_lines(n["children"], depth + 1)
    return out


def format_dcs(data: Dict[str, Any], template: str, section: Optional[str] = None) -> List[str]:
    out = []
    want = lambda s: not section or section == s

    def ds_lines(ds, depth=0) -> List[str]:
        pad = "  " * depth
        kind = {"DataSetQuery": "запрос", "DataSetObject": "объект", "DataSetUnion": "объединение"}.get(ds["kind"], ds["kind"])
        extra = (f", запрос {ds['query_lines']} строк - текст: модуль СКД_{template}" if ds["query_lines"]
                 else f", объект «{ds['object']}» (заполняется в коде)" if ds["object"] else "")
        lines = [f"{pad}- **{ds['name']}** ({kind}{extra})"]
        for f in ds["fields"]:
            attrs = []
            if f["title"] and f["title"] != f["path"]:
                attrs.append(f"«{f['title']}»")
            if f["field"] and f["field"] != f["path"]:
                attrs.append(f"поле запроса {f['field']}")
            if f["types"]:
                attrs.append(", ".join(f["types"]))
            if f["roles"]:
                attrs.append("роль: " + ", ".join(f["roles"]))
            if f.get("format"):
                attrs.append(f"формат {f['format']}")
            if f["restricted"]:
                attrs.append("запрещено: " + ", ".join(f["restricted"]))
            if f.get("attr_restricted"):
                attrs.append("реквизиты запрещено: " + ", ".join(f["attr_restricted"]))
            if f["presentation"]:
                attrs.append(f"представление: {f['presentation'][:80]}")
            lines.append(f"{pad}   {f['path']}" + (f" - {'; '.join(attrs)}" if attrs else ""))
        for sub in ds["items"]:
            lines += ds_lines(sub, depth + 1)
        return lines

    if want("datasets"):
        out.append("## Наборы данных")
        for ds in data["datasets"]:
            out += ds_lines(ds)
        for l in data["links"]:
            out.append(f"   связь: {l['sourceDataSet']}.{l['sourceExpression']} → {l['destinationDataSet']}."
                       f"{l['destinationExpression']}" + (f" (параметр {l['parameter']})" if l["parameter"] else ""))
        out.append("")
    if want("fields") and (data["calculated"] or data["totals"]):
        if data["calculated"]:
            out.append("## Вычисляемые поля")
            out += [f"- {c['path']}" + (f" «{c['title']}»" if c["title"] and c["title"] != c["path"] else "")
                    + f" = {c['expression'][:200]}" for c in data["calculated"]]
            out.append("")
        if data["totals"]:
            out.append("## Ресурсы (итоговые поля)")
            out += [f"- {t['path']} = {t['expression'][:150]}" + (f" (группировка {t['group']})" if t["group"] else "")
                    for t in data["totals"]]
            out.append("")
    if want("parameters") and data["parameters"]:
        out.append("## Параметры")
        for p in data["parameters"]:
            attrs = [", ".join(p["types"])] if p["types"] else []
            if p["title"] and p["title"] != p["name"]:
                attrs.insert(0, f"«{p['title']}»")
            if p["value"]:
                attrs.append(f"по умолчанию {p['value'][:40]}")
            if p["expression"]:
                attrs.append(f"выражение {p['expression'][:80]}")
            if p["hidden"]:
                attrs.append("скрыт от пользователя")
            if p["use"]:
                attrs.append(f"использование {p['use']}")
            out.append(f"- {p['name']}" + (f" - {'; '.join(attrs)}" if attrs else ""))
        out.append("")
    if want("templates") and (data["area_templates"] or data["group_templates"] or data.get("cross_templates")):
        out.append("## Макеты областей и расшифровка")
        for t in data["area_templates"]:
            out.append(f"- {t['name']}" + (f" (макет поля {t['field']})" if t.get("field") else "")
                       + (": " + "; ".join(t["parameters"]) if t["parameters"] else ""))
        for g in data["group_templates"]:
            target = " / ".join(x for x in (g["groupField"], g["groupName"]) if x) or "?"
            kind = "заголовок группировки" if g.get("header") else "группировки"
            out.append(f"   {g['templateType'] or 'макет'} {kind} {target} → {g['template']}")
        for c in data.get("cross_templates") or []:
            out.append(f"   пересечение {c['group1'] or '?'} ({c['type1'] or '?'}) × "
                       f"{c['group2'] or '?'} ({c['type2'] or '?'}) → {c['template']}")
        out.append("")
    if want("variants") and data["variants"]:
        out.append("## Варианты настроек")
        for v in data["variants"]:
            out.append(f"- **{v['name']}**" + (f" «{v['presentation']}»" if v["presentation"] else "")
                       + (f", заголовок «{v['title']}»" if v["title"] else ""))
            if v["selection"]:
                out.append("   Поля: " + ", ".join(v["selection"][:40]))
            if v["filters"]:
                out.append("   Отбор: " + "; ".join(v["filters"][:20]))
            if v.get("order"):
                out.append("   Сортировка: " + ", ".join(v["order"][:20]))
            if v.get("appearance"):
                out.append(f"   Условное оформление ({len(v['appearance'])}): " + " | ".join(v["appearance"][:10])
                           + (f" … ещё {len(v['appearance']) - 10}" if len(v["appearance"]) > 10 else ""))
            if v["data_parameters"]:
                out.append("   Параметры данных: " + ", ".join(v["data_parameters"][:20]))
            if v["structure"]:
                out.append("   Структура:")
                out += _structure_lines(v["structure"])
        out.append("")
    for n in data.get("nested") or []:
        # Вложенная схема (nestedSchema): выводится в структуре как «вложенный отчёт» с тем же именем
        out.append(f"# Вложенная схема «{n['name']}»" + (f" ({n['title']})" if n["title"] and n["title"] != n["name"] else ""))
        out += [line.replace("## ", "### ", 1) if line.startswith("## ") else line
                for line in format_dcs(n["schema"], template, section)]
    return out
