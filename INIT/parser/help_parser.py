# -*- coding: utf-8 -*-
"""
Встроенная справка конфигурации 1С (этап 5Б): Ext/Help.xml + Ext/Help/<язык>.html.

Где бывает справка (по выгрузкам WMS и УПП):
  <Вид>/<Объект>/Ext/Help.xml                       - справка объекта (scope=object)
  <Вид>/<Объект>/Forms/<Форма>/Ext/Help.xml         - справка формы (scope=form)
  Subsystems/<A>[/Subsystems/<B>...]/Ext/Help.xml   - справка подсистемы (scope=subsystem, вложенные - путь A.B)
  Ext/Help.xml (корень выгрузки)                    - справка конфигурации (scope=configuration)
  прочие вложенные папки с Ext/Help.xml             - scope=other, путь внутри объекта в поле "part"

HTML (HTML 4.0, UTF-8 с BOM) переводится в markdown: заголовки, абзацы, списки, таблицы, жирный текст.
Ссылки на справку других объектов (href="Catalog.Номенклатура/Help", "Subsystem.A.Subsystem.B/Help#якорь")
-> "текст [Справочник.Номенклатура]" и список links; якоря (#x, ../idnN), v8help://, v8config:// - только текст.
Картинки не сохраняются: [рисунок: StdPicture.X] / [рисунок: файл.bmp].

Только стандартная библиотека: html.parser.
"""

import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple
from urllib.parse import unquote

_BLOCK_TAGS = {"p", "div", "blockquote", "center", "dl", "dd", "dt", "section", "article", "address"}
_SKIP_TAGS = {"head", "style", "script", "title", "noscript"}
NEWLINE = chr(10)
_LIST_TAGS = {"ul": "ul", "ol": "ol", "menu": "ul", "dir": "ul"}
SOFT_BREAK = " "  # <br> внутри абзаца или пункта списка: переживает схлопывание пробелов
_HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 4, "h6": 4}


def _norm_space(text: str) -> str:
    return re.sub(r"[ \t\r\n ]+", " ", text)


class _HelpHTML(HTMLParser):
    """HTML страницы справки -> строки markdown + ссылки на объекты."""

    def __init__(self, link_resolver):
        super().__init__(convert_charrefs=True)
        self.resolve = link_resolver
        self.out: List[Tuple[str, str, int]] = []  # готовые блоки: (block|item, текст, номер списка)
        self.buf: List[str] = []          # текущий абзац
        self.skip = 0
        self.lists: List[List] = []       # стек списков: [вид ul/ol, счётчик]
        self.table: Optional[List[List[str]]] = None
        self.row: Optional[List[str]] = None
        self.cell: Optional[List[str]] = None
        self.heading = 0
        self.link: Optional[Dict] = None  # текущая ссылка {target, text: []}
        self.links: List[Dict] = []
        self.pictures = 0
        self.headings: List[Tuple[int, str]] = []
        self.pre: Optional[List[str]] = None  # <pre> - текст как есть, блок кода
        self.list_no = 0                      # номер списка: пункты разных списков разделяются пустой строкой

    # --- служебное ---
    def _target(self) -> List[str]:
        if self.pre is not None:
            return self.pre
        if self.cell is not None:
            return self.cell
        return self.buf

    def _emit(self, text: str):
        if self.link is not None:
            self.link["text"].append(text)
        self._target().append(text)

    def _flush(self, prefix: str = ""):
        text = _norm_space("".join(self.buf)).strip()
        text = re.sub(f" *{SOFT_BREAK} *", SOFT_BREAK, text).strip(SOFT_BREAK + " ")
        self.buf = []
        if not text:
            return
        if self.heading:
            level = self.heading
            text = text.replace(SOFT_BREAK, " ").strip("* ").strip()
            self.headings.append((level, text))
            self.out.append(("block", "#" * level + " " + text, 0))
        elif self.lists:
            kind = self.lists[-1]
            indent = "  " * (len(self.lists) - 1)
            if kind[0] == "ol":
                kind[1] += 1
                marker = f"{kind[1]}."
            else:
                marker = "-"
            text = text.replace(SOFT_BREAK, NEWLINE + indent + " " * (len(marker) + 1))
            self.out.append(("item", f"{indent}{marker} {text}", self.list_no))
        else:
            self.out.append(("block", prefix + text.replace(SOFT_BREAK, NEWLINE), 0))

    # --- разбор ---
    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        a = dict(attrs)
        if tag in _SKIP_TAGS:
            self.skip += 1
            return
        if self.skip:
            return
        if tag in _HEADINGS:
            self._flush()
            self.heading = _HEADINGS[tag]
        elif tag in _BLOCK_TAGS:
            if self.cell is None:
                self._flush()
        elif tag == "br":
            if self.pre is not None:
                self.pre.append(NEWLINE)
            elif self.cell is not None:
                self.cell.append(" ")
            else:
                self.buf.append(SOFT_BREAK)
        elif tag == "pre":
            self._flush()
            self.pre = []
        elif tag in _LIST_TAGS:
            self._flush()
            if not self.lists:
                self.list_no += 1
            self.lists.append([_LIST_TAGS[tag], 0])
        elif tag == "li":
            self._flush()
        elif tag == "table":
            self._flush()
            self.table = []
        elif tag == "tr" and self.table is not None:
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag in ("strong", "b"):
            self._emit("**")
        elif tag == "a":
            target = self.resolve(a.get("href") or "")
            self.link = {"target": target, "text": []}
        elif tag == "img":
            self.pictures += 1
            src = unquote(a.get("src") or "")
            name = src.rsplit("/", 1)[-1] if "/" in src else src
            self._emit(f" [рисунок: {name or '?'}] ")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in _SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag in _HEADINGS:
            self._flush()
            self.heading = 0
        elif tag in _BLOCK_TAGS:
            if self.cell is None:
                self._flush()
        elif tag == "pre" and self.pre is not None:
            code, self.pre = "".join(self.pre).strip(NEWLINE).rstrip(), None
            if code.strip():
                self.out.append(("block", "```" + NEWLINE + code + NEWLINE + "```", 0))
        elif tag in _LIST_TAGS:
            self._flush()
            if self.lists:
                self.lists.pop()
        elif tag == "li":
            self._flush()
        elif tag in ("td", "th") and self.cell is not None:
            text = _norm_space("".join(self.cell)).strip().replace("|", "/")
            self.row.append(text.replace("****", ""))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if any(self.row):
                self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            self._flush_table()
        elif tag in ("strong", "b"):
            self._emit("**")
        elif tag == "a" and self.link is not None:
            link, self.link = self.link, None
            target = link["target"]
            if target:
                label = target["ref"]
                text = _norm_space("".join(link["text"])).strip().strip("*").strip()
                if label not in text:
                    self._target().append(f" [{label}]")
                if target not in self.links:
                    self.links.append(target)

    def _flush_table(self):
        rows, self.table = self.table or [], None
        if not rows:
            return
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
        lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
        self.out.append(("block", NEWLINE.join(lines), 0))

    def handle_data(self, data):
        if self.skip:
            return
        self._emit(data)

    def result(self) -> str:
        self._flush()
        if self.table:
            self._flush_table()
        parts, prev = [], None
        for kind, block, group in self.out:
            if not block.strip():
                continue
            if parts:
                # пункты одного списка - без пустой строки, остальное - через пустую строку
                parts.append(NEWLINE if kind == "item" and prev == ("item", group) else NEWLINE * 2)
            parts.append(block)
            prev = (kind, group)
        text = "".join(parts)
        text = text.replace("****", "").replace("** **", " ")
        # соседние жирные куски в одной строке; перевод строки между ними сохраняется (абзацы не склеиваются)
        text = re.sub(r"\*\*([ \t]*)\*\*", r"\1", text)
        return re.sub(r"\n{3,}", "\n\n", text).strip()


def make_link_resolver(kind_map: Dict[str, str]):
    """href справки -> {object_type, object_name, form?, subsystem?, ref} или None (якорь, внешняя ссылка)."""

    def resolve(href: str) -> Optional[Dict]:
        href = unquote(href or "").strip()
        if not href or href.startswith(("#", "../", "v8help:", "v8config:", "http:", "https:", "mailto:", "e1c:")):
            return None
        path = href.split("#", 1)[0]
        if path.endswith("/Help"):
            path = path[:-5]
        parts = path.split(".")
        if len(parts) < 2 or len(parts) % 2:
            return None
        pairs = list(zip(parts[0::2], parts[1::2]))
        kind, name = pairs[0]
        rus = kind_map.get(kind)
        if not rus:
            return None
        target = {"object_type": rus, "object_name": name}
        ref = f"{rus}.{name}"
        rest = pairs[1:]
        if rus == "Подсистема" and rest and all(k == "Subsystem" for k, _ in rest):
            target["object_name"] = name
            target["subsystem"] = ".".join([name] + [n for _, n in rest])
            ref = f"Подсистема.{target['subsystem']}"
        elif rest and rest[0][0] == "Form":
            target["form"] = rest[0][1]
            ref += f".Форма.{rest[0][1]}"
        target["ref"] = ref
        return target

    return resolve


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZА-ЯЁІЇЄ0-9«\"(])")


def page_purpose(markdown: str, limit: int = 200) -> str:
    """Первое содержательное предложение: не заголовок, не таблица, не абзац из одних ссылок."""
    for block in markdown.split("\n\n"):
        block = block.strip()
        if not block or block.startswith(("#", "|", "```")):
            continue
        plain = re.sub(r"\[[^\]]*\]", "", block).replace("**", "")
        plain = re.sub(r"^\s*(?:-|\d+\.)\s+", "", plain, flags=re.M)
        plain = _norm_space(plain).strip(" :;-")
        if len(re.findall(r"[A-Za-zА-Яа-яЁёІіЇїЄє]", plain)) < 20:
            continue
        sentence = _SENTENCE_END.split(plain, 1)[0].strip()
        if len(sentence) > limit:
            cut = sentence[:limit].rsplit(" ", 1)[0]
            sentence = cut.rstrip(",;:") + "…"
        return sentence
    return ""


def help_languages(help_xml: Path) -> List[str]:
    """Языки из Help.xml (<Page>ru</Page>...); при ошибке разбора - пусто."""
    try:
        root = ET.parse(help_xml).getroot()
    except (ET.ParseError, OSError):
        return []
    langs = []
    for el in root.iter():
        if el.tag.split("}", 1)[-1] == "Page" and (el.text or "").strip():
            langs.append(el.text.strip())
    return langs


def html_to_markdown(html: str, resolver) -> Tuple[str, List[Dict], int, List[Tuple[int, str]]]:
    parser = _HelpHTML(resolver)
    parser.feed(html)
    parser.close()
    return parser.result(), parser.links, parser.pictures, parser.headings


def _include_in_contents(form_xml: Path) -> Optional[bool]:
    try:
        text = form_xml.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    m = re.search(r"<IncludeHelpInContents>(\w+)</IncludeHelpInContents>", text)
    return None if not m else m.group(1).lower() == "true"


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _help_locations(config_dir: Path, object_types: Dict[str, str]) -> Iterator[Tuple[Path, Dict]]:
    """(папка Ext с Help.xml, описание места справки)."""
    root_ext = config_dir / "Ext"
    if (root_ext / "Help.xml").exists():
        yield root_ext, {"scope": "configuration"}
    for eng_type, rus_type in object_types.items():
        type_dir = config_dir / eng_type
        if not type_dir.is_dir():
            continue
        for obj_dir in sorted(d for d in type_dir.iterdir() if d.is_dir()):
            for help_xml in sorted(obj_dir.rglob("Help.xml")):
                ext = help_xml.parent
                if ext.name != "Ext":
                    continue
                rel = ext.parent.relative_to(obj_dir).parts  # () | (Forms, F) | (Subsystems, B, ...)
                place = {"object_type": rus_type, "object_name": obj_dir.name}
                if not rel:
                    place["scope"] = "subsystem" if rus_type == "Подсистема" else "object"
                    if eng_type == "CommonForms":
                        place["_form_xml"] = type_dir / f"{obj_dir.name}.xml"
                    if rus_type == "Подсистема":
                        place["subsystem"] = obj_dir.name
                elif len(rel) == 2 and rel[0] == "Forms":
                    place.update(scope="form", form=rel[1])
                    place["_form_xml"] = obj_dir / "Forms" / f"{rel[1]}.xml"
                elif rus_type == "Подсистема" and all(p == "Subsystems" for p in rel[0::2]):
                    place.update(scope="subsystem", subsystem=".".join((obj_dir.name,) + rel[1::2]))
                else:
                    place.update(scope="other", part="/".join(rel))
                yield ext, place


def collect_help(config_dir: Path, object_types: Dict[str, str], kind_map: Dict[str, str],
                 config_name: str, stats: Optional[Dict] = None) -> List[Dict]:
    """Все страницы справки выгрузки: [{scope, object_type, object_name, form?, subsystem?, part?, lang,
    title, text (markdown), links, pictures, size, purpose, sections}]."""
    config_dir = Path(config_dir)
    resolver = make_link_resolver(kind_map)
    stats = stats if stats is not None else {}
    stats.setdefault("help_xml", 0)
    stats.setdefault("pages", 0)
    stats.setdefault("missing_html", 0)
    stats.setdefault("errors", 0)
    stats.setdefault("empty", 0)
    pages = []
    for ext, place in _help_locations(config_dir, object_types):
        stats["help_xml"] += 1
        if place["scope"] == "configuration":
            place = {"scope": "configuration", "object_type": "Конфигурация", "object_name": config_name}
        form_xml = place.pop("_form_xml", None)
        if form_xml is not None:
            # IncludeHelpInContents формы: справка в общем оглавлении (в метаданных формы, не в Ext/Form.xml)
            flag = _include_in_contents(form_xml)
            if flag is not None:
                place["include_in_contents"] = flag
        langs = help_languages(ext / "Help.xml")
        # Язык без <Page> в Help.xml, но с файлом - тоже берём
        for f in sorted((ext / "Help").glob("*.html")) if (ext / "Help").is_dir() else []:
            if f.stem not in langs:
                langs.append(f.stem)
        for lang in langs:
            html_file = ext / "Help" / f"{lang}.html"
            if not html_file.exists():
                stats["missing_html"] += 1
                continue
            try:
                md, links, pictures, headings = html_to_markdown(_read_text(html_file), resolver)
            except Exception as e:  # одна страница не должна ронять разбор
                stats["errors"] += 1
                print(f"  ⚠️ Справка {html_file}: {e}")
                continue
            if not md.strip():
                stats["empty"] = stats.get("empty", 0) + 1  # заготовка страницы без текста (УПП: 115)
                continue
            title = next((t for lvl, t in headings if lvl == 1), "") or (headings[0][1] if headings else "")
            pages.append({
                **place,
                "lang": lang,
                "title": title,
                "text": md,
                "links": links,
                "pictures": pictures,
                "size": len(md),
                "purpose": page_purpose(md),
                "sections": [t for lvl, t in headings if lvl > 1 or t != title],
            })
            stats["pages"] += 1
    return pages


def page_key(page: Dict) -> str:
    """Уникальный ключ страницы: Вид.Объект[.Форма.Ф | .Подсистема.A.B | .part].язык"""
    key = f"{page.get('object_type')}.{page.get('object_name')}"
    if page.get("form"):
        key += f".Форма.{page['form']}"
    elif page.get("scope") == "subsystem" and page.get("subsystem") and page["subsystem"] != page.get("object_name"):
        key += f".{page['subsystem']}"
    elif page.get("part"):
        key += f".{page['part']}"
    return f"{key}.{page.get('lang', '')}"


def page_file_name(page: Dict) -> str:
    """Имя файла markdown в архиве: help/<Вид>/<Объект>[.<Форма>].<язык>.md"""
    name = page.get("object_name", "")
    if page.get("form"):
        name += f".{page['form']}"
    elif page.get("scope") == "subsystem" and page.get("subsystem") and page["subsystem"] != name:
        name = page["subsystem"]
    elif page.get("part"):
        name += "." + page["part"].replace("/", ".")
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    return f"{page.get('object_type')}/{name}.{page.get('lang', '')}.md"
