# -*- coding: utf-8 -*-
"""
Встроенная справка конфигурации (этап 5Б) -> коллекция 1c_help.

Источник - help.json архива парсера. Коллекция создаётся только если в архиве есть страницы справки;
архив без help.json удаляет старую 1c_help (справка исчезла из конфигурации или выключена в парсере).

Точки:
  kind=summary  - одна на страницу (объект/форма/подсистема/конфигурация + язык), без вектора:
                  title, purpose, size, sections, links, полный текст страницы (text) - для get_object_help,
                  отметки в search_1c_objects и строки в get_object_metadata;
  kind=fragment - части страницы по заголовкам (до HELP_FRAGMENT_CHARS символов), вектор "text":
                  "<Вид> <Объект>[ форма Ф]: <заголовок> / <раздел>" + текст фрагмента - для search_help.

Обновление инкрементальное по хешу страницы (page_hash): неизменённые страницы не пересчитываются,
изменённые перезаписываются целиком, исчезнувшие удаляются. Метаданные объектов, модули и процедуры
не затрагиваются (справка не входит в хеш объекта).
"""
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from qdrant_client import QdrantClient
from qdrant_client.models import (Distance, FieldCondition, Filter, MatchAny, MatchValue, PayloadSchemaType,
                                  PointStruct, VectorParams, FilterSelector)

COLLECTION_HELP = os.getenv("COLLECTION_HELP", "1c_help")
HELP_FRAGMENT_CHARS = int(os.getenv("HELP_FRAGMENT_CHARS", "1500"))
HELP_INDEXES = ["kind", "object_type", "object_name", "page_key", "lang", "scope"]
NL = chr(10)


def read_help(parsed_dir: Path) -> Optional[Dict[str, Any]]:
    f = Path(parsed_dir) / "help.json"
    if not f.exists():
        return None
    data = json.loads(f.read_text(encoding="utf-8"))
    return data if data.get("pages") else None


def page_key(page: Dict) -> str:
    """Тот же ключ, что в парсере (help_parser.page_key)."""
    key = f"{page.get('object_type')}.{page.get('object_name')}"
    if page.get("form"):
        key += f".Форма.{page['form']}"
    elif page.get("scope") == "subsystem" and page.get("subsystem") and page["subsystem"] != page.get("object_name"):
        key += f".{page['subsystem']}"
    elif page.get("part"):
        key += f".{page['part']}"
    return f"{key}.{page.get('lang', '')}"


def _point_id(key: str) -> int:
    return int.from_bytes(hashlib.sha256(key.encode("utf-8")).digest()[:8], "big") & 0x7FFFFFFFFFFFFFFF


def page_hash(page: Dict) -> str:
    return hashlib.md5(json.dumps(page, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def page_label(page: Dict) -> str:
    """Справочник Номенклатура / Отчет X форма Y / Подсистема A.B / Конфигурация УПП"""
    if page.get("scope") == "subsystem":
        return f"Подсистема {page.get('subsystem') or page.get('object_name')}"
    label = f"{page.get('object_type')} {page.get('object_name')}"
    if page.get("form"):
        label += f" форма {page['form']}"
    return label


_SEE_ALSO = re.compile(r"^#+\s*(см\.?\s*также|дивись\s*також|див\.?\s*також|смотри(те)?\s*также)", re.I)


SKIP_SECTION = "<skip>"  # раздел «См. также» - не индексируется


def _split_long(text: str, limit: int) -> List[str]:
    """Текст раздела -> части до limit символов: по абзацам; длинный абзац - по предложениям, затем жёстко."""
    units = []  # (текст, разделитель перед ним)
    for para in text.split(NL + NL):
        para = para.strip()
        if not para:
            continue
        if len(para) <= limit:
            units.append((para, NL + NL))
            continue
        # Длинный абзац (обычно список или таблица): по строкам, длинная строка - по предложениям
        for i, line in enumerate(para.split(NL)):
            sep = NL + NL if i == 0 else NL
            if len(line) <= limit:
                units.append((line, sep))
                continue
            for j, sentence in enumerate(re.split(r"(?<=[.!?])\s+", line)):
                while len(sentence) > limit:
                    units.append((sentence[:limit], " "))
                    sentence = sentence[limit:]
                if sentence:
                    units.append((sentence, sep if j == 0 else " "))
    parts, cur = [], ""
    for unit, sep in units:
        if cur and len(cur) + len(sep) + len(unit) > limit:
            parts.append(cur)
            cur = unit
        else:
            cur = cur + sep + unit if cur else unit
    if cur:
        parts.append(cur)
    return parts


def page_fragments(page: Dict, limit: int = HELP_FRAGMENT_CHARS) -> List[Dict[str, str]]:
    """Разделы страницы по заголовкам -> фрагменты [{section, text}]. Разделы «См. также» и абзацы из одних
    ссылок не индексируются."""
    sections, title, current, body = [], page.get("title") or "", "", []
    for line in (page.get("text") or "").split(NL):
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            if body:
                sections.append((current, NL.join(body).strip()))
            body = []
            heading = m.group(2).strip()
            current = "" if (m.group(1) == "#" and heading == title) else heading
            if _SEE_ALSO.match(line):
                current = SKIP_SECTION
            continue
        body.append(line)
    if body:
        sections.append((current, NL.join(body).strip()))
    fragments = []
    for section, text in sections:
        if section == SKIP_SECTION or not text:
            continue
        meaningful = re.sub(r"\[[^\]]*\]", "", text)
        if len(re.findall(r"[A-Za-zА-Яа-яЁёІіЇїЄє]", meaningful)) < 15:
            continue
        for chunk in _split_long(text, limit):
            fragments.append({"section": section, "text": chunk})
    return fragments


def fragment_embedding_text(page: Dict, fragment: Dict) -> str:
    head = page_label(page)
    titles = " / ".join(t for t in (page.get("title"), fragment.get("section")) if t)
    return f"{head}: {titles}{NL}{fragment['text']}" if titles else f"{head}{NL}{fragment['text']}"


def _base_payload(page: Dict, key: str, h: str) -> Dict[str, Any]:
    p = {k: page[k] for k in ("scope", "object_type", "object_name", "form", "subsystem", "part", "lang",
                              "title", "include_in_contents", "from_extension") if page.get(k) not in (None, "")}
    p.update(page_key=key, page_hash=h)
    return p


def _existing_hashes(client: QdrantClient) -> Dict[str, str]:
    result, offset = {}, None
    while True:
        points, offset = client.scroll(COLLECTION_HELP, scroll_filter=Filter(must=[
            FieldCondition(key="kind", match=MatchValue(value="summary"))]),
            with_payload=["page_key", "page_hash"], with_vectors=False, limit=1000, offset=offset)
        for p in points:
            result[p.payload.get("page_key")] = p.payload.get("page_hash")
        if offset is None:
            return result


def _delete_pages(client: QdrantClient, keys: List[str]):
    for i in range(0, len(keys), 200):
        client.delete(COLLECTION_HELP, points_selector=FilterSelector(filter=Filter(must=[
            FieldCondition(key="page_key", match=MatchAny(any=keys[i:i + 200]))])), wait=True)


def load_help(client: QdrantClient, parsed_dir: Path, get_embeddings: Callable[[List[str]], List[List[float]]],
              batch_size: int = 50, log: Callable[[str], None] = print,
              progress: Optional[Callable[[int, int], None]] = None) -> Dict[str, Any]:
    """help.json -> 1c_help. Возвращает статистику {pages, new, changed, unchanged, deleted, fragments, ...}."""
    data = read_help(parsed_dir)
    if data is None:
        if client.collection_exists(COLLECTION_HELP):
            client.delete_collection(COLLECTION_HELP)
            log(f"📖 Справки в архиве нет - коллекция {COLLECTION_HELP} удалена")
            return {"pages": 0, "deleted_collection": True}
        return {"pages": 0}

    pages = {}
    for page in data["pages"]:
        if (page.get("text") or "").strip():
            pages[page_key(page)] = page
    hashes = {k: page_hash(p) for k, p in pages.items()}

    vector_size = len(get_embeddings(["тест"])[0])
    if client.collection_exists(COLLECTION_HELP):
        info = client.get_collection(COLLECTION_HELP)
        vectors = info.config.params.vectors
        size = vectors.get("text").size if isinstance(vectors, dict) and vectors.get("text") else None
        if size != vector_size:
            log(f"📖 Размерность {COLLECTION_HELP} ({size}) не совпадает с моделью ({vector_size}) - пересоздание")
            client.delete_collection(COLLECTION_HELP)
    if not client.collection_exists(COLLECTION_HELP):
        client.create_collection(COLLECTION_HELP, vectors_config={
            "text": VectorParams(size=vector_size, distance=Distance.COSINE)})
        for field in HELP_INDEXES:
            client.create_payload_index(COLLECTION_HELP, field, PayloadSchemaType.KEYWORD)
        existing = {}
    else:
        existing = _existing_hashes(client)

    new = [k for k in pages if k not in existing]
    changed = [k for k in pages if k in existing and existing[k] != hashes[k]]
    deleted = [k for k in existing if k not in pages]
    unchanged = len(pages) - len(new) - len(changed)
    log(f"📖 Справка: страниц {len(pages)} (новых {len(new)}, изменённых {len(changed)}, "
        f"без изменений {unchanged}, удалённых {len(deleted)})")
    if changed or deleted:
        _delete_pages(client, changed + deleted)

    # Шаблонные фрагменты (одинаковый текст во многих страницах) - один раз
    seen_texts = set()
    texts, metas, summaries = [], [], []
    for key in new + changed:
        page = pages[key]
        base = _base_payload(page, key, hashes[key])
        links = [ln.get("ref") for ln in page.get("links", []) if ln.get("ref")]
        summaries.append(PointStruct(id=_point_id(key + "#summary"), vector={}, payload={
            **base, "kind": "summary", "purpose": page.get("purpose", ""), "size": page.get("size", 0),
            "sections": page.get("sections", []), "links": links, "pictures": page.get("pictures", 0),
            "text": page.get("text", "")}))
        for no, fr in enumerate(page_fragments(page)):
            digest = hashlib.md5(fr["text"].encode("utf-8")).hexdigest()
            if digest in seen_texts:
                continue
            seen_texts.add(digest)
            frag_links = [r for r in links if r in fr["text"]]
            texts.append(fragment_embedding_text(page, fr))
            metas.append(PointStruct(id=_point_id(f"{key}#{no}"), vector={}, payload={
                **base, "kind": "fragment", "fragment_no": no, "section": fr["section"], "text": fr["text"],
                "links": frag_links}))

    for i in range(0, len(summaries), 200):
        client.upsert(COLLECTION_HELP, points=summaries[i:i + 200], wait=True)
    done = 0
    for i in range(0, len(texts), batch_size):
        vectors = get_embeddings(texts[i:i + batch_size])
        batch = metas[i:i + batch_size]
        for point, vec in zip(batch, vectors):
            point.vector = {"text": vec}
        client.upsert(COLLECTION_HELP, points=batch, wait=True)
        done += len(batch)
        if progress:
            progress(done, len(texts))
    langs = sorted({p.get("lang") for p in pages.values() if p.get("lang")})
    stats = {"pages": len(pages), "new": len(new), "changed": len(changed), "unchanged": unchanged,
             "deleted": len(deleted), "fragments": done, "languages": langs,
             "default_language": data.get("default_language") or ""}
    log(f"📖 Справка загружена: фрагментов {done}, языки {', '.join(langs)}")
    return stats
