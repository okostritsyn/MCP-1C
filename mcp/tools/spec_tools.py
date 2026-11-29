#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Спецификации XML-формата выгрузки 1С для агента (инструмент get_format_spec).

Источник: SPECS_DIR/*.md (папка specs/ репозитория). Сводный индекс - 1c-specs-index.md.
Нужны, когда агент читает сырой XML (get_object_xml) или пишет/правит файлы выгрузки:
что означает элемент, какие значения допустимы, где лежит файл.

Файлы читаются при каждом вызове, перезапуск сервера после правки не нужен.
"""

import sys
import os
import re
import logging
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import SPECS_DIR

logger = logging.getLogger(__name__)

MAX_RESPONSE_CHARS = 20000
INDEX_FILE = "1c-specs-index.md"
_HEADING_RE = re.compile(r'^(#{1,4})\s+(.+?)\s*$')
_NUMBER_RE = re.compile(r'^(\d+(?:\.\d+)*)\.?\s')


def list_spec_files() -> List[Tuple[str, str]]:
    """Список (имя, путь) файлов спецификаций, индекс - первым."""
    if not SPECS_DIR or not os.path.isdir(SPECS_DIR):
        return []
    files = []
    for name in sorted(os.listdir(SPECS_DIR)):
        path = os.path.join(SPECS_DIR, name)
        if name.lower().endswith(".md") and name.lower() != "readme.md" and os.path.isfile(path):
            files.append((name, path))
    files.sort(key=lambda item: item[0] != INDEX_FILE)
    return files


def _resolve_file(name: str) -> Optional[Tuple[str, str]]:
    """Файл по имени: точное, без .md, без префикса 1c-/суффикса -spec (dcs -> 1c-dcs-spec.md)."""
    key = name.strip().lower().replace("\\", "/").split("/")[-1]
    key = key[:-3] if key.endswith(".md") else key
    files = list_spec_files()
    for file_name, path in files:
        stem = file_name[:-3].lower()
        if key in (stem, stem.removeprefix("1c-"), stem.removeprefix("1c-").removesuffix("-spec")):
            return file_name, path
    return None


def read_spec_file(name: str) -> Optional[str]:
    """Содержимое файла спецификации по имени (только из SPECS_DIR)."""
    found = _resolve_file(name)
    if not found:
        return None
    with open(found[1], "r", encoding="utf-8-sig") as f:
        return f.read()


def _split_sections(text: str) -> Tuple[List[Dict], List[str]]:
    """Разделы markdown по заголовкам ##..#### (заголовки внутри ``` не учитываются).

    У каждого раздела: title, level, start/end - строки собственного текста, full_end - конец раздела
    вместе с подразделами."""
    lines = text.splitlines()
    heads = []
    in_code = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        match = _HEADING_RE.match(line)
        if match and len(match.group(1)) >= 2:
            heads.append((i, len(match.group(1)), match.group(2)))
    sections = []
    for k, (start, level, title) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        full_end = len(lines)
        for nxt_start, nxt_level, _ in heads[k + 1:]:
            if nxt_level <= level:
                full_end = nxt_start
                break
        sections.append({"title": title, "level": level, "start": start, "end": end, "full_end": full_end})
    return sections, lines


def _outline(name: str, text: str, max_level: int = 3) -> List[str]:
    title = next((line[2:].strip() for line in text.splitlines() if line.startswith("# ")), "")
    out = [f"## {name}" + (f" — {title}" if title else "")]
    sections, _ = _split_sections(text)
    for s in sections:
        if s["level"] <= max_level:
            out.append("  " * (s["level"] - 2) + f"- {s['title']}")
    return out


def _find_section(sections: List[Dict], query: str) -> Optional[Dict]:
    """Раздел по номеру («4.1») или по подстроке заголовка; точное совпадение важнее."""
    q = query.strip().lower().rstrip(".")
    if re.fullmatch(r'\d+(?:\.\d+)*', q):
        for s in sections:
            match = _NUMBER_RE.match(s["title"])
            if match and match.group(1) == q:
                return s
    for s in sections:
        if s["title"].lower() == q:
            return s
    for s in sections:
        if q in s["title"].lower():
            return s
    return None


def _cap(text: str, hint: str) -> str:
    if len(text) <= MAX_RESPONSE_CHARS:
        return text
    cut = text.rfind("\n", 0, MAX_RESPONSE_CHARS)
    return text[:cut] + f"\n\n⚠️ обрезано ({cut} из {len(text)} символов). {hint}"


def get_format_spec(topic: Optional[str] = None, file: Optional[str] = None, section: Optional[str] = None) -> str:
    """Оглавление спецификаций, раздел файла или разделы по теме."""
    try:
        files = list_spec_files()
        if not files:
            return f"❌ Спецификации не найдены. Проверьте монтирование папки specs/ (SPECS_DIR={SPECS_DIR})"

        if file:
            found = _resolve_file(file)
            if not found:
                names = ", ".join(name for name, _ in files)
                return f"❌ Спецификация «{file}» не найдена. Доступны: {names}"
            name, path = found
            with open(path, "r", encoding="utf-8-sig") as f:
                text = f.read()
            if not section:
                if topic:
                    return _search([(name, path)], topic)
                return "\n".join(_outline(name, text, max_level=4) + [
                    "", f"💡 Раздел: get_format_spec(file=\"{name}\", section=\"<номер или часть заголовка>\")"])
            sections, lines = _split_sections(text)
            s = _find_section(sections, section)
            if not s:
                return "\n".join([f"❌ Раздел «{section}» не найден. Оглавление:", ""] + _outline(name, text, 4))
            body = "\n".join(lines[s["start"]:s["full_end"]]).strip()
            return _cap(f"_Источник: {name}_\n\n{body}",
                        f"Запросите подраздел: get_format_spec(file=\"{name}\", section=\"<номер>\")")

        if topic and topic.strip():
            return _search(files, topic)

        output = ["# Спецификации XML-формата выгрузки 1С", ""]
        for name, path in files:
            with open(path, "r", encoding="utf-8-sig") as f:
                output += _outline(name, f.read(), max_level=2)
            output.append("")
        output += [
            f"💡 {INDEX_FILE} - какой файл/элемент выгрузки описан в какой спецификации.",
            "💡 Оглавление файла: get_format_spec(file=\"dcs\"); раздел: get_format_spec(file=\"dcs\", section=\"4.4\");"
            " поиск: get_format_spec(\"dataSetLink\")",
        ]
        return "\n".join(output)

    except Exception as e:
        logger.error(f"Ошибка get_format_spec: {e}", exc_info=True)
        return f"❌ Ошибка чтения спецификаций: {e}"


def _search(files: List[Tuple[str, str]], topic: str) -> str:
    """Разделы (собственный текст, без подразделов), где есть все слова темы; заголовок весит больше."""
    words = [w for w in re.split(r'\s+', topic.lower().strip()) if w]
    found = []
    for name, path in files:
        with open(path, "r", encoding="utf-8-sig") as f:
            sections, lines = _split_sections(f.read())
        for s in sections:
            body = "\n".join(lines[s["start"]:s["end"]]).strip()
            title, text = s["title"].lower(), body.lower()
            if not all(w in text for w in words):
                continue
            score = sum(5 for w in words if w in title) + sum(min(text.count(w), 5) for w in words)
            # Индекс - только ссылки на разделы, ниже по приоритету
            if name == INDEX_FILE:
                score -= 3
            found.append((score, name, s["title"], body))
    if not found:
        return f"❌ По теме «{topic}» разделов не найдено. Оглавление: get_format_spec() без параметров."

    found.sort(key=lambda item: -item[0])
    output = [f"# Спецификации: {topic}", ""]
    size = shown = 0
    for _, name, title, body in found:
        block = f"_Источник: {name} → {title}_\n\n{body}\n"
        if shown and size + len(block) > MAX_RESPONSE_CHARS:
            rest = [f"- {n} → {t}" for _, n, t, _ in found[shown:shown + 15]]
            output += [f"... ещё разделов: {len(found) - shown}:"] + rest + [
                "Раздел целиком: get_format_spec(file=..., section=...)"]
            break
        output += [block, ""]
        size += len(block)
        shown += 1
    return _cap("\n".join(output), "Уточните тему или запросите раздел через file/section.")
