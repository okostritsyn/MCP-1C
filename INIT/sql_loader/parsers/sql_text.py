# -*- coding: utf-8 -*-
"""Разбор текста объекта MS SQL (процедура, представление, функция, триггер, таблица).

Вход - скрипты, выгруженные вручную (SSMS Generate Scripts, export_sql_modules.ps1).
Результат - словарь объекта для sql_structure.json:
  schema, name, kind, subkind, text, params, comment, calls, functions, reads, writes, write_ops,
  external_refs, external_ops, table_1c, fields_1c, replaces_1c_table, trigger, columns, indexes, clr, content_hash.
"""
import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .names_1c import is_1c_table, table_1c_head

# Имя объекта: [a].[b].[c].[d] / a.b / [a] (кириллица, $, #, @ допустимы)
_PART = r'(?:\[[^\]]+\]|[\w$#@]+)'
_NAME = rf'({_PART}(?:\s*\.\s*{_PART}){{0,3}})'

KINDS = {"proc": "procedure", "procedure": "procedure", "view": "view", "function": "function",
         "trigger": "trigger", "table": "table"}

_CREATE_RE = re.compile(rf'^\s*create\s+(?:or\s+alter\s+)?(proc(?:edure)?|view|function|trigger|table)\s+{_NAME}',
                        re.IGNORECASE | re.MULTILINE)
_SSMS_LINE_RE = re.compile(r'^\s*(?:USE\s+\[[^\]]*\]|GO|SET\s+(?:ANSI_NULLS|QUOTED_IDENTIFIER|ANSI_PADDING)\s+\w+)\s*;?\s*$'
                           r'|^\s*/\*{6} Object:.*\*{6}/\s*$', re.IGNORECASE)
_SCRIPT_DATE_RE = re.compile(r'Script Date:\s*(\d{1,2})\.(\d{1,2})\.(\d{4})')
_USE_RE = re.compile(r'^\s*USE\s+\[([^\]]+)\]', re.IGNORECASE | re.MULTILINE)

# Служебные слова, которые не могут быть именем таблицы/псевдонимом
_KEYWORDS = {
    "where", "on", "inner", "left", "right", "full", "outer", "cross", "join", "with", "group", "order", "having",
    "union", "set", "select", "from", "as", "and", "or", "not", "values", "output", "when", "then", "else",
    "end", "begin", "option", "pivot", "unpivot", "apply", "into", "top", "case", "exists", "in", "is", "null",
    "declare", "return", "if", "while", "exec", "execute", "update", "delete", "insert", "merge", "using",
    "go", "for", "tablesample", "nolock", "readpast", "updlock", "rowlock", "holdlock",
}
_TABLE_HINTS = {"nolock", "readpast", "readuncommitted", "readcommitted", "holdlock", "updlock", "rowlock", "paglock",
                "tablock", "tablockx", "xlock", "index", "forceseek", "serializable", "repeatableread", "snapshot",
                "noexpand"}
_SYSTEM_SCHEMAS = {"sys", "information_schema"}
_BUILTIN_FUNCTIONS = {"openjson", "openquery", "openrowset", "opendatasource", "openxml", "string_split",
                      "string_agg", "trim"}
_SYSTEM_PROCS = {"sp_executesql", "sp_getapplock", "sp_releaseapplock", "sp_rename", "sp_send_dbmail"}


# ------------------------------------------------------------------ чтение и очистка
def read_script(path: Path) -> str:
    """Текст скрипта: UTF-16 (по BOM), UTF-8 с BOM или без; переводы строк - \\n."""
    raw = path.read_bytes()
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        text = raw.decode('utf-16')
    elif raw[:3] == b'\xef\xbb\xbf':
        text = raw[3:].decode('utf-8')
    else:
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            text = raw.decode('cp1251')
    return text.replace('\r\n', '\n').replace('\r', '\n')


def script_meta(text: str) -> Dict[str, str]:
    """База (USE [x]) и дата скриптования из шапки SSMS."""
    meta = {}
    m = _USE_RE.search(text)
    if m:
        meta["database"] = m.group(1)
    m = _SCRIPT_DATE_RE.search(text)
    if m:
        meta["script_date"] = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return meta


def clean_script(text: str) -> str:
    """Убрать шапку SSMS (USE, GO, SET ANSI_NULLS..., /****** Object ******/); текст начинается с CREATE
    или с комментария перед ним. Пустые строки в начале и конце убираются."""
    return clean_script_map(text)[0]


def clean_script_map(text: str) -> Tuple[str, List[List[int]]]:
    """clean_script и карта строк: отрезки [строка текста, строка файла] (с 1) - новый отрезок там, где
    вырезаны строки (шапка SSMS, GO / SET посередине). По карте сервер показывает номера строк файла."""
    kept = [(no, l) for no, l in enumerate(text.split('\n'), 1) if not _SSMS_LINE_RE.match(l)]
    while kept and not kept[0][1].strip():
        kept.pop(0)
    while kept and not kept[-1][1].strip():
        kept.pop()
    line_map: List[List[int]] = []
    for i, (no, _) in enumerate(kept, 1):
        if not line_map or no - i != line_map[-1][1] - line_map[-1][0]:
            line_map.append([i, no])
    return '\n'.join(l.rstrip() for _, l in kept), line_map


def strip_comments(text: str) -> str:
    """Комментарии -- и /* */ заменяются пробелами (строковые литералы не трогаются: в них динамический SQL)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == "'":
            j = i + 1
            while j < n:
                if text[j] == "'":
                    if j + 1 < n and text[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith('--', i):
            j = text.find('\n', i)
            j = n if j < 0 else j
            out.append(' ' * (j - i))
            i = j
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r'[^\n]', ' ', text[i:j]))
            i = j
        else:
            out.append(c)
            i += 1
    return ''.join(out)


# ------------------------------------------------------------------ имена
def name_parts(raw: str) -> List[str]:
    parts = re.findall(r'\[([^\]]+)\]|([^\s.\[\]]+)', raw)
    return [a or b for a, b in parts]


def local_name(raw: str) -> Optional[str]:
    """Имя локального объекта (dbo.X -> X, other.X -> other.X); None - временные (#), переменные (@),
    ключевые слова и объекты других баз/серверов (3-4 части)."""
    parts = name_parts(raw)
    if not parts or len(parts) > 2:
        return None
    name = parts[-1]
    if (name.startswith(('#', '@')) or name.lower() in _KEYWORDS or name.lower() in _BUILTIN_FUNCTIONS
            or re.search(r"['\s+]", name)):
        return None
    if len(parts) == 2:
        schema = parts[0].lower()
        if schema in _SYSTEM_SCHEMAS:
            return None
        if schema != 'dbo':
            return f"{parts[0]}.{name}"
    return name


def external_name(raw: str) -> Optional[str]:
    """Объект другой базы или сервера (db.schema.obj, server.db.schema.obj)."""
    parts = name_parts(raw)
    if len(parts) >= 3:
        name = ".".join(p for p in parts if p)
        # имя собирается в динамическом SQL: wms.Перемещения_' + @База + ' -> wms.Перемещения_*
        if "'" in name:
            name = name.split("'", 1)[0].rstrip() + "*"
        return name
    return None


# ------------------------------------------------------------------ зависимости
_EXEC_RE = re.compile(rf'\bexec(?:ute)?\s+(?:@[\w]+\s*=\s*)?{_NAME}', re.IGNORECASE)
_FUNC_RE = re.compile(rf'(?<![\w.\]\[]){_NAME}\s*\(', re.IGNORECASE)
_READ_RE = re.compile(rf'\b(from|join|apply)\s+{_NAME}(\s*\(\s*(\w*))?', re.IGNORECASE)
# top (N) / top N / top (@n) [percent] после insert/update/delete/merge
_TOP = r'(?:top\s*(?:\([^()]*\)|\d+)\s*(?:percent\s+)?)?'
_WRITE_RE = re.compile(rf'\b(insert\s+{_TOP}(?:into\s+)?|update\s+{_TOP}|delete\s+{_TOP}(?:from\s+)?|'
                       rf'merge\s+{_TOP}(?:into\s+)?|truncate\s+table\s+){_NAME}', re.IGNORECASE)
_CTE_HEAD_RE = re.compile(rf'\bwith\s+(?=(?:{_PART})\s*(?:\([^()]*\))?\s*as\s*\()', re.IGNORECASE)
_CTE_ITEM_RE = re.compile(rf'\s*,?\s*({_PART})\s*(?:\([^()]*\))?\s*as\s*\(', re.IGNORECASE)
_EXT_WRITE_BEFORE_RE = re.compile(r'\b(insert|update|delete|merge)\s+(?:into\s+|from\s+)?$', re.IGNORECASE)
_SELECT_INTO_RE = re.compile(rf'(?<!insert)(?<!merge)\s+into\s+{_NAME}', re.IGNORECASE)
_ALIAS_RE = re.compile(rf'\b(?:from|join|update)\s+{_NAME}(?:\s+with\s*\([^)]*\))?\s+(?:as\s+)?(\[[^\]]+\]|[\w]+)',
                       re.IGNORECASE)
_OPENQUERY_RE = re.compile(r'\b(openquery|openrowset|opendatasource)\s*\(\s*(\[[^\]]+\]|[\w]+)', re.IGNORECASE)
_WRITE_OPS = {"insert": "insert", "update": "update", "delete": "delete", "merge": "merge", "truncate": "truncate"}


def _literal_spans(body: str) -> List[Tuple[int, int]]:
    spans, i, n = [], 0, len(body)
    while i < n:
        if body[i] == "'":
            j = i + 1
            while j < n:
                if body[j] == "'":
                    if j + 1 < n and body[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            spans.append((i, j))
            i = j + 1
        else:
            i += 1
    return spans


def _close_paren(body: str, i: int) -> int:
    """Позиция скобки, закрывающей body[i] == '(' (строковые литералы пропускаются); -1 - не закрыта."""
    depth, n = 0, len(body)
    while i < n:
        c = body[i]
        if c == "'":
            j = body.find("'", i + 1)
            while j >= 0 and j + 1 < n and body[j + 1] == "'":
                j = body.find("'", j + 2)
            if j < 0:
                return -1
            i = j
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def cte_targets(body: str) -> Dict[str, Optional[str]]:
    """CTE (with c as (...)) -> таблица, над которой он построен: {имя_cte_lower: таблица | None}.
    update/delete через CTE изменяют эту таблицу; None - CTE над несколькими таблицами (цель неизвестна)."""
    ctes: Dict[str, Optional[str]] = {}
    for head in _CTE_HEAD_RE.finditer(body):
        pos, first = head.end(), True
        while True:
            if not first:
                m = re.match(r'\s*,', body[pos:])
                if not m:
                    break
                pos += m.end()
            m = _CTE_ITEM_RE.match(body, pos)
            if not m:
                break
            name = (name_parts(m.group(1)) or [""])[0].lower()
            open_pos = m.end() - 1
            close = _close_paren(body, open_pos)
            if not name or close < 0:
                break
            sources, unknown = [], False
            for r in _READ_RE.finditer(body[open_pos + 1:close]):
                if r.group(3) and (r.group(4) or "").lower() not in _TABLE_HINTS:
                    continue  # from dbo.f(...) - табличная функция
                src = local_name(r.group(2))
                if not src:
                    continue
                if src.lower() in ctes:
                    src = ctes[src.lower()]
                    if src is None:  # CTE над CTE с неизвестной целью - цель тоже неизвестна
                        unknown = True
                        continue
                if src not in sources:
                    sources.append(src)
            ctes[name] = sources[0] if len(sources) == 1 and not unknown else None
            pos, first = close + 1, False
    return ctes


def dependencies(text: str) -> Dict[str, Any]:
    """calls (exec), functions (dbo.f(...), from dbo.tvf(...)), reads, writes + write_ops, external_refs +
    external_ops (что делается с объектом другой базы: read, insert, update, delete, merge, exec, function ...).
    update/delete через CTE (with c as (select ... from dbo.T) update c) - запись в T; имена CTE не зависимости.

    Имена, найденные только внутри строковых литералов (динамический SQL, тексты сообщений), - в
    string_only: сборщик структуры оставляет их, только если такой объект есть в базе (иначе это слово
    из сообщения вроде 'Cannot insert duplicate key')."""
    body = strip_comments(text)
    calls, functions, reads, writes, external = [], [], [], [], []
    write_ops: Dict[str, List[str]] = {}
    external_ops: Dict[str, List[str]] = {}
    literals = _literal_spans(body)
    ctes = cte_targets(body)
    in_code, in_literal = set(), set()

    def add(lst, value, pos=None):
        if not value:
            return
        if pos is not None:
            (in_literal if any(a < pos < b for a, b in literals) else in_code).add(value)
        if value not in lst:
            lst.append(value)

    def add_ext(value, op):
        add(external, value)
        ops = external_ops.setdefault(value, [])
        if op not in ops:
            ops.append(op)

    # Псевдонимы таблиц: from dbo.X as A / join dbo.X A / update dbo.X A
    aliases, ext_aliases = {}, {}
    for m in _ALIAS_RE.finditer(body):
        alias = name_parts(m.group(2))[0] if m.group(2) else ""
        if not alias or alias.lower() in _KEYWORDS:
            continue
        name = local_name(m.group(1))
        if name:
            aliases[alias.lower()] = name
        elif external_name(m.group(1)):  # update x ... from OtherDb.dbo.T x - запись во внешнюю таблицу
            ext_aliases[alias.lower()] = external_name(m.group(1))

    # Объявление самого объекта (CREATE ... [dbo].[X]) - не зависимость
    create = _CREATE_RE.search(body)
    own_span = create.span() if create else (0, 0)

    for m in _EXEC_RE.finditer(body):
        raw = m.group(1)
        if raw.startswith('(') or raw.startswith('@'):
            continue
        ext = external_name(raw)
        if ext:
            add_ext(ext, "exec")
            continue
        name = local_name(raw)
        if name and name.lower() not in _SYSTEM_PROCS:
            add(calls, name, m.start(1))

    write_spans = []
    for m in _WRITE_RE.finditer(body):
        if own_span[0] <= m.start() < own_span[1]:
            continue
        write_spans.append(m.span(2))
        verb = m.group(1).split()[0].lower()
        raw = m.group(2)
        ext = external_name(raw)
        if ext:
            add_ext(ext, _WRITE_OPS[verb])
            continue
        name = local_name(raw)
        if not name:
            continue
        # Псевдоним внешней таблицы: только update/delete x (insert в псевдоним не бывает) и имя без схемы
        if (verb in ("update", "delete") and len(name_parts(raw)) == 1 and name.lower() in ext_aliases
                and name.lower() not in aliases):
            add_ext(ext_aliases[name.lower()], _WRITE_OPS[verb])
            continue
        name = aliases.get(name.lower(), name)
        if name.lower() in ctes:  # update c / delete c через CTE - запись в таблицу CTE
            name = ctes[name.lower()]
            if not name:
                continue
        add(writes, name, m.start(2))
        ops = write_ops.setdefault(name, [])
        if _WRITE_OPS[verb] not in ops:
            ops.append(_WRITE_OPS[verb])
    for m in _SELECT_INTO_RE.finditer(body):
        if any(a <= m.start(1) < b for a, b in write_spans):
            continue  # insert top (N) into X - уже учтено как insert
        ext = external_name(m.group(1))
        if ext:
            add_ext(ext, "select into")
            continue
        name = local_name(m.group(1))
        if name:
            add(writes, name, m.start(1))
            ops = write_ops.setdefault(name, [])
            if "select into" not in ops:
                ops.append("select into")

    read_spans = []
    for m in _READ_RE.finditer(body):
        raw, paren, first = m.group(2), m.group(3), (m.group(4) or "").lower()
        if m.span(2) in write_spans:
            continue  # «delete from dbo.X» - from здесь часть записи, а не чтение
        ext = external_name(raw)
        if ext:
            add_ext(ext, "read")
            continue
        name = local_name(raw)
        if not name:
            continue
        if name.lower() in ctes and (ctes[name.lower()] or "").lower() != name.lower():
            continue  # from c - имя CTE, а не таблица
        read_spans.append(m.span(2))
        if paren and first not in _TABLE_HINTS:
            add(functions, name, m.start(2))  # табличная функция: from dbo.f(...)
        elif not (len(name_parts(raw)) == 1 and aliases.get(name.lower(), name).lower() != name.lower()):
            add(reads, name, m.start(2))  # «from t» с псевдонимом t другой таблицы - не чтение; dbo.U u - чтение

    for m in _FUNC_RE.finditer(body):
        raw = m.group(1)
        parts = name_parts(raw)
        if len(parts) < 2 or any(a <= m.start(1) < b for a, b in read_spans + write_spans):
            continue  # функции пользователя вызываются только со схемой: dbo.f(...)
        if own_span[0] <= m.start() < own_span[1]:
            continue
        nxt = re.match(r'\s*(\w*)', body[m.end():])
        if nxt and nxt.group(1).lower() in _TABLE_HINTS:
            # dbo.X (nolock): таблица, from/join остался на предыдущей строке
            name = local_name(raw)
            if name:
                add(reads, name, m.start(1))
            continue
        ext = external_name(raw)
        if ext:
            add_ext(ext, "function")
            continue
        name = local_name(raw)
        if name:
            add(functions, name, m.start(1))

    for m in _OPENQUERY_RE.finditer(body):
        before = _EXT_WRITE_BEFORE_RE.search(body[max(0, m.start() - 40):m.start()])
        add_ext(f"{m.group(1).upper()} {name_parts(m.group(2))[0]}",
                _WRITE_OPS[before.group(1).lower()] if before else "read")

    # Объект не зависит от себя (рекурсия, ALTER внутри не бывает)
    own = local_name(create.group(2)) if create else None
    for lst in (calls, functions, reads):
        if own in lst:
            lst.remove(own)
    return {"calls": calls, "functions": functions, "reads": reads, "writes": writes,
            "write_ops": write_ops, "external_refs": external, "external_ops": external_ops,
            "string_only": sorted(in_literal - in_code)}


# ------------------------------------------------------------------ заголовок объекта
def _split_top_level(s: str) -> List[str]:
    parts, depth, cur = [], 0, []
    for ch in s:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ',' and depth == 0:
            parts.append(''.join(cur))
            cur = []
        else:
            cur.append(ch)
    if ''.join(cur).strip():
        parts.append(''.join(cur))
    return parts


def parse_params(header: str) -> List[Dict[str, Any]]:
    """Параметры из заголовка процедуры/функции (текст между именем и AS/RETURNS)."""
    h = strip_comments(header).strip()
    if h.startswith('(') and h.endswith(')'):
        h = h[1:-1]
    params = []
    for part in _split_top_level(h):
        part = ' '.join(part.split())
        m = re.match(r'(@[\w]+)\s+(?:as\s+)?(.+)$', part, re.IGNORECASE)
        if not m:
            continue
        rest = m.group(2).strip()
        output = bool(re.search(r'\b(out|output)\b', rest, re.IGNORECASE))
        rest = re.sub(r'\s*\b(out|output|readonly)\b', '', rest, flags=re.IGNORECASE).strip()
        default = None
        if '=' in rest:
            rest, default = [x.strip() for x in rest.split('=', 1)]
        p = {"name": m.group(1), "type": rest.replace('[', '').replace(']', '')}
        if default is not None:
            p["default"] = default
        if output:
            p["output"] = True
        params.append(p)
    return params


def _header_and_body(text: str, create: re.Match) -> Tuple[str, int]:
    """Заголовок (параметры, RETURNS) - до первого AS верхнего уровня после имени."""
    body = strip_comments(text)
    i, depth = create.end(), 0
    while i < len(body):
        ch = body[i]
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        elif depth == 0 and re.match(r'as\b', body[i:i + 3], re.IGNORECASE) and \
                (i == 0 or not (body[i - 1].isalnum() or body[i - 1] in '_@')):
            return text[create.end():i], i
        i += 1
    return text[create.end():], len(text)


def leading_comment(text: str, body_start: int) -> str:
    """Комментарии перед CREATE и первый блок комментариев в начале тела (описание объекта)."""
    chunks = []
    head = text[:max(text.lower().find('create'), 0)]
    chunks += re.findall(r'--[^\n]*|/\*.*?\*/', head, re.S)
    tail = text[body_start:body_start + 1500]
    m = re.match(r'\s*as\b\s*(?:begin\b)?\s*((?:(?:--[^\n]*|/\*.*?\*/)\s*)+)', tail, re.IGNORECASE | re.S)
    if m:
        chunks += re.findall(r'--[^\n]*|/\*.*?\*/', m.group(1), re.S)
    text_out = '\n'.join(re.sub(r'^(--|/\*+|\*+/)|\*+/$', '', c.strip()).strip() for c in chunks)
    return text_out.strip()[:1500]


# ------------------------------------------------------------------ представления над таблицами 1С
_VIEW_FIELD_RE = re.compile(r'(?:\w+\s*\.\s*)?\[?(_[A-Za-z]+\d+\w*)\]?\s+as\s+\[?([^\],\n]+?)\]?\s*(?:,|$|\n)',
                            re.IGNORECASE)


def view_mapping(text: str, name: str, reads: List[str]) -> Dict[str, Any]:
    """Представление над таблицей 1С: таблица (_InfoRg345), поля (_Fld346RRef -> Товар); представление
    с именем таблицы 1С (_InfoRg1725 над _InfoRg1725_X) - подменяет таблицу 1С при чтении из 1С."""
    result: Dict[str, Any] = {}
    base = next((r for r in reads if table_1c_head(r)), None)
    if base:
        result["table_1c"] = {"db_table": base}
        fields = {}
        for m in _VIEW_FIELD_RE.finditer(strip_comments(text)):
            col, alias = m.group(1), m.group(2).strip()
            if is_1c_table(col):
                continue  # dbo.[_InfoRg345] AS D - псевдоним таблицы, а не поле
            if alias and alias not in fields:
                fields[alias] = col
        if fields:
            result["fields_1c"] = fields
    if table_1c_head(name):
        result["replaces_1c_table"] = table_1c_head(name)
    return result


# ------------------------------------------------------------------ таблицы
_COLUMN_RE = re.compile(r'^\s*\[([^\]]+)\]\s+\[?([\w]+)\]?\s*(\([^)]*\))?(.*)$')
_INDEX_RE = re.compile(r'create\s+(unique\s+)?(clustered\s+|nonclustered\s+)?(columnstore\s+)?index\s+\[([^\]]+)\]\s+on\s+'
                       rf'{_NAME}\s*\(([^)]*)\)', re.IGNORECASE | re.S)
_PK_RE = re.compile(r'constraint\s+\[([^\]]+)\]\s+primary\s+key\s+(clustered|nonclustered)?\s*\(([^)]*)\)',
                    re.IGNORECASE | re.S)


def table_structure(text: str, create: re.Match) -> Dict[str, Any]:
    body = strip_comments(text)
    start = body.find('(', create.end())
    depth, i = 0, start
    while i < len(body):
        if body[i] == '(':
            depth += 1
        elif body[i] == ')':
            depth -= 1
            if depth == 0:
                break
        i += 1
    columns = []
    for line in body[start + 1:i].split('\n'):
        m = _COLUMN_RE.match(line)
        if not m:
            continue
        rest = m.group(4) or ""
        col = {"name": m.group(1), "type": m.group(2) + (m.group(3) or ""),
               "nullable": not re.search(r'\bnot\s+null\b', rest, re.IGNORECASE)}
        if re.search(r'\bidentity\b', rest, re.IGNORECASE):
            col["identity"] = True
        columns.append(col)
    indexes = []
    pk = _PK_RE.search(body)
    if pk:
        indexes.append({"name": pk.group(1), "kind": "primary key",
                        "columns": [c for c in re.findall(r'\[([^\]]+)\]', pk.group(3))]})
    for m in _INDEX_RE.finditer(body):
        kind = " ".join(x.strip().lower() for x in (m.group(1), m.group(2), m.group(3)) if x)
        indexes.append({"name": m.group(4), "kind": (kind + " index").strip(),
                        "columns": re.findall(r'\[([^\]]+)\]', m.group(6))})
    return {"columns": columns, "indexes": indexes}


# ------------------------------------------------------------------ объект целиком
def parse_object(text: str, kind_hint: str = "", schema_hint: str = "", name_hint: str = "") -> Optional[Dict[str, Any]]:
    """Объект из текста CREATE ...; None - если CREATE не найден."""
    text, line_map = clean_script_map(text)
    create = _CREATE_RE.search(strip_comments(text))
    if not create:
        return None
    parts = name_parts(create.group(2))
    schema = parts[-2] if len(parts) >= 2 else (schema_hint or "dbo")
    name = parts[-1]
    kind = KINDS[create.group(1).lower()]
    obj: Dict[str, Any] = {"schema": schema, "name": name, "kind": kind, "text": text, "line_map": line_map}
    header, body_start = _header_and_body(text, create)

    if kind in ("procedure", "function"):
        params_part = re.split(r'\breturns\b', header, maxsplit=1, flags=re.IGNORECASE)[0]
        params_part = re.split(r'\bwith\s+(?:recompile|encryption|execute\s+as)\b', params_part,
                               maxsplit=1, flags=re.IGNORECASE)[0]
        obj["params"] = parse_params(params_part)
    if kind == "function":
        returns = re.search(r'\breturns\s+(@\w+\s+)?(\w+)', header, re.IGNORECASE)
        if returns and returns.group(2).lower() == 'table':
            obj["subkind"] = "table" if returns.group(1) else "inline"
        else:
            obj["subkind"] = "scalar"
        clr = re.search(r'external\s+name\s+([^\n]+)', strip_comments(text), re.IGNORECASE)
        if clr:
            obj["subkind"] = "clr"
            obj["clr"] = clr.group(1).strip().rstrip(';')
    if kind == "trigger":
        trg = re.search(rf'\bon\s+(all\s+server|database|{_NAME})\s+(?:with\s+[^\n]*?\s+)?'
                        r'(after|for|instead\s+of)\s+([\w\s,]+?)\s+as\b', strip_comments(text), re.IGNORECASE | re.S)
        if trg:
            target = trg.group(1)
            events = [e.strip().lower() for e in trg.group(4).split(',') if e.strip()]
            obj["trigger"] = {"table": None if target.lower() in ("database", "all server") else local_name(target),
                              "scope": "database" if target.lower() == "database" else
                              "server" if target.lower() == "all server" else "table",
                              "timing": " ".join(trg.group(3).lower().split()), "events": events}
    if kind == "table":
        obj.update(table_structure(text, create))
    else:
        obj.update(dependencies(text))
        obj["comment"] = leading_comment(text, body_start)
        if kind == "view":
            obj.update(view_mapping(text, name, obj["reads"]))
    obj["content_hash"] = hashlib.sha1(text.encode('utf-8')).hexdigest()
    return obj


# ------------------------------------------------------------------ копии
_COPY_TAIL_RE = re.compile(
    r'(?:_\d{4}(?:_\d{2}){1,2}|_\d{2}_\d{2}_\d{4}|_?\d{1,4}|_[A-Z][A-Z0-9]*-\d+|'
    r'_?(?:дубль|копия|old|new|test|тест|прод|bak|backup|стар|старая|v\d+|tmp|temp|arh|арх))$', re.IGNORECASE)
# Суффикс-фамилия автора копии: только латиница в нижнем регистре (_sleptsov), без IGNORECASE
_SURNAME_TAIL_RE = re.compile(r'_[a-z]{3,}$')


_COPY_WORDS = {"дубль", "копия", "old", "new", "test", "тест", "прод", "prod", "preprod", "bak", "backup", "стар",
               "старая", "tmp", "temp", "arh", "арх", "fix", "current", "history", "draft", "v2", "v3"}


def _copy_token(token: str) -> bool:
    """Часть суффикса, по которой видно копию: дата/число, служебное слово, латинское слово с маленькой
    буквы (фамилия автора: _sleptsov), номер задачи (WMSN-696). Кириллица с маленькой буквы (_ящики) -
    это вариант объекта, а не копия."""
    t = token.strip()
    if not t:
        return False
    if re.fullmatch(r'\d{1,8}', t) or re.fullmatch(r'v\d+', t, re.IGNORECASE):
        return True
    if t.lower() in _COPY_WORDS or re.fullmatch(r'[A-Z][A-Z0-9]*-\d+', t):
        return True
    return bool(re.fullmatch(r'[a-z]{3,}', t))


def copy_base(name: str, names: Dict[str, str]) -> Optional[str]:
    """Оригинал копии: самое длинное имя того же вида из names ({имя в нижнем регистре: имя}), после которого
    идёт суффикс с признаком копии (_2022_10_05, _1252, _sleptsov, _WMSN-696, _old, _25_08_2002_Доработки).
    Суффикс без признака (ИмпортСчетов_Новые при наличии ИмпортСчетов) копией не считается."""
    for rx in (_COPY_TAIL_RE, _SURNAME_TAIL_RE):
        m = rx.search(name)
        if m and m.start() > 0:
            base = names.get(name[:m.start()].lower())
            if base and base != name:
                return base
    parts = name.split("_")
    for k in range(len(parts) - 1, 0, -1):
        base = names.get("_".join(parts[:k]).lower())
        if base and base != name and any(_copy_token(t) for t in parts[k:]):
            return base
    return None


def mark_copies(objects: List[Dict[str, Any]]) -> int:
    """copy_of: имя другого объекта того же вида + суффикс (_2022_10_05, _1252, _sleptsov, _WMSN-696, _old)."""
    by_kind: Dict[str, Dict[str, str]] = {}
    for o in objects:
        by_kind.setdefault(o["kind"], {})[o["name"].lower()] = o["name"]
    marked = 0
    for o in objects:
        base = copy_base(o["name"], by_kind.get(o["kind"], {}))
        if base:
            o["copy_of"] = base
            marked += 1
    return marked
