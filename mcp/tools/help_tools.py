# -*- coding: utf-8 -*-
"""
Встроенная справка конфигурации (этап 5Б): коллекция COLLECTION_HELP от loader (help.json парсера).

Точки kind=summary (без вектора) - страница целиком: объект/форма/подсистема/конфигурация + язык, title, purpose,
sections, links, text. Точки kind=fragment (вектор "text") - разделы страницы для search_help.

HELP_INDEX: auto - включено, если коллекция есть и не пуста (определяется при старте MCP); on; off.
Без справки инструменты не регистрируются, а get_object_metadata / search_1c_objects отвечают как раньше.
"""
import re
import time
from typing import Any, Dict, List, Optional

from qdrant_client.models import FieldCondition, Filter, MatchValue

from config import COLLECTION_HELP, HELP_INDEX, NAME_INDEX_TTL

NL = chr(10)
_cache: Dict[str, Any] = {}


def enabled(client) -> bool:
    if HELP_INDEX == "off":
        return False
    try:
        if not client.collection_exists(COLLECTION_HELP):
            return HELP_INDEX == "on"
        return HELP_INDEX == "on" or client.get_collection(COLLECTION_HELP).points_count > 0
    except Exception:
        return False


def _count(client) -> Optional[int]:
    try:
        return client.get_collection(COLLECTION_HELP).points_count
    except Exception:
        return None


def summaries(client) -> Dict[str, Any]:
    """Сводки страниц без текста: {by_object: {(вид, имя): [страница]}, default_language, loaded}.
    Кеш до изменения числа точек или NAME_INDEX_TTL."""
    count = _count(client)
    c = _cache.get("summaries")
    if c and c["count"] == count and time.time() - c["time"] < NAME_INDEX_TTL:
        return c
    by_object: Dict[tuple, List[Dict]] = {}
    langs: Dict[str, int] = {}
    if count:
        offset = None
        fields = ["page_key", "scope", "object_type", "object_name", "form", "subsystem", "part", "lang", "title",
                  "purpose", "size", "sections", "links", "include_in_contents", "from_extension"]
        while True:
            points, offset = client.scroll(COLLECTION_HELP, scroll_filter=Filter(must=[
                FieldCondition(key="kind", match=MatchValue(value="summary"))]),
                with_payload=fields, with_vectors=False, limit=1000, offset=offset)
            for p in points:
                page = dict(p.payload or {})
                by_object.setdefault((page.get("object_type"), page.get("object_name")), []).append(page)
                langs[page.get("lang", "")] = langs.get(page.get("lang", ""), 0) + 1
            if offset is None:
                break
    default_language = _default_language(client) or (max(langs, key=langs.get) if langs else "")
    c = {"count": count, "time": time.time(), "by_object": by_object, "default_language": default_language,
         "languages": sorted(langs)}
    _cache["summaries"] = c
    return c


def _default_language(client) -> str:
    try:
        from config import COLLECTION_META
        points = client.retrieve(COLLECTION_META, ids=[1], with_payload=True)
        return (points[0].payload or {}).get("help_default_language", "") if points else ""
    except Exception:
        return ""


def pages_of(client, object_type: str, object_name: str) -> List[Dict]:
    pages = summaries(client)["by_object"].get((object_type, object_name), [])
    if not pages:  # регистр имени не совпал
        low = (object_type.lower(), object_name.lower())
        for (t, n), items in summaries(client)["by_object"].items():
            if (str(t).lower(), str(n).lower()) == low:
                return items
    return pages


def _pick_lang(pages: List[Dict], lang: Optional[str], default: str) -> List[Dict]:
    if lang:
        return [p for p in pages if p.get("lang") == lang]
    preferred = [p for p in pages if p.get("lang") == default]
    return preferred or pages


def object_purpose(client, object_type: str, object_name: str) -> str:
    """Назначение объекта из его справки (язык по умолчанию; без справки объекта - пусто)."""
    s = summaries(client)
    own = [p for p in pages_of(client, object_type, object_name) if p.get("scope") in ("object", "subsystem",
                                                                                         "configuration")]
    for p in _pick_lang(own, None, s["default_language"]):
        if p.get("purpose"):
            return p["purpose"]
    return ""


def metadata_line(client, object_type: str, object_name: str) -> List[str]:
    """Строки для get_object_metadata: объём справки, языки, формы со справкой, назначение."""
    pages = pages_of(client, object_type, object_name)
    if not pages:
        return []
    own = [p for p in pages if not p.get("form")]
    forms = sorted({p["form"] for p in pages if p.get("form")})
    size = sum(p.get("size", 0) for p in _pick_lang(own, None, summaries(client)["default_language"]))
    langs = sorted({p.get("lang", "") for p in pages})
    parts = []
    if own:
        parts.append(f"{size} символов")
    parts.append("языки " + "/".join(langs))
    if forms:
        parts.append("формы со справкой: " + ", ".join(forms))
    out = [f"**📖 Справка:** {', '.join(parts)} → `get_object_help(\"{object_type}\", \"{object_name}\")`"]
    purpose = object_purpose(client, object_type, object_name)
    if purpose:
        out.append(f"**Назначение (справка):** {purpose}")
    return out


def search_mark(client, object_type: str, object_name: str, limit: int = 150) -> str:
    """Строка для search_1c_objects: назначение из справки (В1)."""
    purpose = object_purpose(client, object_type, object_name)
    if not purpose:
        if any(p.get("form") for p in pages_of(client, object_type, object_name)):
            return "📖 есть справка форм → get_object_help"
        return ""
    if len(purpose) > limit:
        purpose = purpose[:limit].rsplit(" ", 1)[0] + "…"
    return f"📖 «{purpose}» → get_object_help"


def _page_text(client, page_key: str) -> str:
    points, _ = client.scroll(COLLECTION_HELP, scroll_filter=Filter(must=[
        FieldCondition(key="kind", match=MatchValue(value="summary")),
        FieldCondition(key="page_key", match=MatchValue(value=page_key))]),
        with_payload=["text"], with_vectors=False, limit=1)
    return (points[0].payload or {}).get("text", "") if points else ""


def _sections(text: str) -> List[Dict[str, Any]]:
    """Разделы markdown по заголовкам ## и ниже: [{title, text}]; первый - вводный (title '')."""
    result, cur = [{"title": "", "lines": []}], None
    for line in text.split(NL):
        m = re.match(r"^(#{2,4})\s+(.*)$", line)
        if m:
            cur = {"title": m.group(2).strip(), "lines": [line]}
            result.append(cur)
        else:
            result[-1]["lines"].append(line)
    return [{"title": s["title"], "text": NL.join(s["lines"]).strip()} for s in result if NL.join(s["lines"]).strip()]


def page_label(page: Dict) -> str:
    if page.get("scope") == "subsystem":
        return f"Подсистема.{page.get('subsystem') or page.get('object_name')}"
    if page.get("scope") == "configuration":
        return f"Конфигурация {page.get('object_name')}"
    label = f"{page.get('object_type')}.{page.get('object_name')}"
    if page.get("form"):
        label += f", форма {page['form']}"
    elif page.get("part"):
        label += f" ({page['part']})"
    return label


def format_help(client, object_type: str, object_name: str, form_name: Optional[str], lang: Optional[str],
                section: Optional[str], max_chars: int) -> str:
    s = summaries(client)
    pages = pages_of(client, object_type, object_name)
    if not pages:
        return (f"У {object_type}.{object_name} нет встроенной справки (или объект не найден).\n"
                f"💡 Описание объекта: get_object_metadata(\"{object_type}\", \"{object_name}\"); "
                f"поиск по справке: search_help(\"...\")")
    if form_name:
        chosen = [p for p in pages if (p.get("form") or "").lower() == form_name.lower()]
        if not chosen:
            forms = sorted({p["form"] for p in pages if p.get("form")})
            return (f"У формы {form_name} нет справки. Формы со справкой: {', '.join(forms) or 'нет'}")
    else:
        chosen = [p for p in pages if not p.get("form")]
        if not chosen:  # справка только у форм
            forms = sorted({p["form"] for p in pages if p.get("form")})
            return (f"У {object_type}.{object_name} справка есть только у форм: {', '.join(forms)}.\n"
                    f"💡 get_object_help(\"{object_type}\", \"{object_name}\", form_name=\"{forms[0]}\")")
    all_langs = sorted({p.get("lang") for p in chosen})
    chosen = _pick_lang(chosen, lang, s["default_language"])
    if not chosen:
        return f"Справки на языке '{lang}' нет; языки: {', '.join(all_langs)}"
    out = []
    for page in chosen[:3]:  # объект + подсистемы/части с тем же языком
        text = _page_text(client, page["page_key"])
        head = f"# 📖 Справка: {page_label(page)} [{page.get('lang')}]"
        meta = []
        if len(all_langs) > 1:
            meta.append("другие языки: " + ", ".join(x for x in all_langs if x != page.get("lang")))
        if page.get("from_extension"):
            meta.append(f"из расширения {page['from_extension']}")
        if page.get("include_in_contents") is not None:
            meta.append("в общем оглавлении" if page["include_in_contents"] else "не в общем оглавлении")
        out.append(head)
        if meta:
            out.append("_" + "; ".join(meta) + "_")
        out.append("")
        secs = _sections(text)
        if section:
            want = section.lower()
            picked = [x for x in secs if want in x["title"].lower()]
            if not picked:
                out.append(f"Раздел '{section}' не найден. Разделы: " + "; ".join(x["title"] for x in secs if x["title"]))
                continue
            text = (NL + NL).join(x["text"] for x in picked)
        if len(text) > max_chars:
            cut = text.rfind(NL, 0, max_chars)
            cut = cut if cut > max_chars // 2 else max_chars
            out.append(text[:cut])
            out.append("")
            titles = [x["title"] for x in secs if x["title"]]
            out.append(f"[Показано {cut} из {len(text)} символов. Разделы: {'; '.join(titles)}. "
                       f"Продолжение: get_object_help(..., section=\"<раздел>\")]")
        else:
            out.append(text)
        out.append("")
    if not form_name:
        forms = sorted({p["form"] for p in pages if p.get("form")})
        if forms:
            out.append(f"Формы со своей справкой: {', '.join(forms)} → get_object_help(..., form_name=\"<форма>\")")
    links = []
    for page in chosen:
        links += [ln for ln in page.get("links", []) if ln not in links]
    if links:
        out.append("Ссылки справки (get_object_metadata / get_object_help): " + ", ".join(links[:30]))
    out.append("⚠️ Справка конфигурации может устареть: при расхождении с кодом верен код.")
    return NL.join(out).strip()


def search(client, vector: List[float], query: str, object_type: Optional[str], lang: Optional[str],
           limit: int) -> str:
    """Семантика по фрагментам + точное совпадение слов; результат сгруппирован по объекту."""
    s = summaries(client)
    lang = lang or s["default_language"]
    must = [FieldCondition(key="kind", match=MatchValue(value="fragment"))]
    if object_type:
        must.append(FieldCondition(key="object_type", match=MatchValue(value=object_type)))
    if lang:
        must.append(FieldCondition(key="lang", match=MatchValue(value=lang)))
    hits = client.query_points(COLLECTION_HELP, query=vector, using="text", query_filter=Filter(must=must),
                               limit=limit * 6, with_payload=True).points
    words = [w for w in re.findall(r"\w+", query.lower()) if len(w) > 2]
    grouped: Dict[tuple, Dict] = {}
    for h in hits:
        p = h.payload or {}
        key = (p.get("object_type"), p.get("object_name"))
        text_low = " ".join([p.get("text") or "", page_label(p), p.get("section") or "", p.get("title") or ""]).lower()
        # Совпадение основ слов запроса (первые 5 букв) - признак, что фрагмент по теме: оценки семантики
        # у справки лежат в узком диапазоне (≈0.77-0.83) и сами по себе релевантность не отличают
        exact = sum(1 for w in words if w[:5] in text_low) / len(words) if words else 0
        score = h.score + 0.1 * exact
        if key not in grouped or (exact, score) > (grouped[key]["exact"], grouped[key]["score"]):
            grouped[key] = {"score": score, "exact": exact, "payload": p}
    if not grouped:
        return f"В справке по запросу '{query}' ничего не найдено" + (f" (язык {lang})" if lang else "")
    # По теме - фрагмент содержит не меньше половины основ слов запроса; остальные - «ближайшие по смыслу»
    for r in grouped.values():
        r["relevant"] = not words or r["exact"] >= 0.5
    ranked = sorted(grouped.values(), key=lambda x: (not x["relevant"], -x["score"]))
    relevant = [r for r in ranked if r["relevant"]][:limit]
    weak = [r for r in ranked if not r["relevant"]][:2 if relevant else 3]
    lang_note = f", язык {lang}" if lang else ""
    if relevant:
        out = [f"Справка: найдено объектов {len(relevant)} по запросу '{query}'{lang_note}", ""]
    else:
        out = [f"Справка: фрагментов со словами запроса '{query}' нет{lang_note} - похоже, в справке этой темы нет;",
               "ищите по коду и метаданным (search_1c_objects, search_code_text).", ""]

    def item(i: int, r: Dict) -> List[str]:
        p = r["payload"]
        section = p.get("section") or p.get("title") or ""
        lines = [ln.replace("**", "").strip() for ln in (p.get("text") or "").split(NL) if ln.strip()]
        snippet = " ".join(lines)[:300]
        return [f"{i}. {page_label(p)}" + (f" — {section}" if section else "") + f" (оценка {r['score']:.3f})",
                f"   {snippet}" + ("…" if len(" ".join(lines)) > 300 else "")]

    for i, r in enumerate(relevant, 1):
        out += item(i, r)
    if weak:
        out += ([""] if relevant else []) + ["Ближайшие по смыслу, НИЗКАЯ уверенность (слов запроса в тексте нет или мало):"]
        for i, r in enumerate(weak, len(relevant) + 1):
            out += item(i, r)
    out += ["", "💡 Структура объекта: get_object_metadata(вид, имя); текст справки: get_object_help(вид, имя"
                "[, form_name])"]
    return NL.join(out)
