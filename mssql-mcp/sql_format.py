"""Pure helpers for the SQL tools: batch splitting, driver message cleanup, value and result formatting.

No database or MCP imports here, so the module is unit-testable without pyodbc.
"""
import datetime
import decimal
import re
import struct
import uuid
from typing import Any, Iterable, List, Optional, Sequence, Tuple

# A line holding only GO separates batches in SSMS/sqlcmd; the driver does not understand it.
# "GO", "GO;", "GO -- comment"; "GO N" (repeat N times in sqlcmd) is refused, see split_batches.
_GO_RE = re.compile(r"^[ \t]*GO(?:[ \t]+(\d+))?[ \t]*;?[ \t]*(?:--[^\n]*)?$", re.IGNORECASE | re.MULTILINE)
# "[42S22] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]" - vendor prefixes at the start only;
# brackets inside the text itself ("[dbo].[T]") stay.
_DRIVER_PREFIX_RE = re.compile(r"^(?:\s*\[[^\]]*\])+")
_NATIVE_CODE_RE = re.compile(r"\((\d+)\)\s*(?:\(SQL\w+\))?\s*$")
_ODBC_CALL_RE = re.compile(r"\s*\(SQL\w+\)\s*$")
_SQLSTATE_RE = re.compile(r"^[0-9A-Z]{5}$")

BINARY_SHOWN_BYTES = 64

# ODBC SQL types pyodbc cannot read by itself
SQL_SS_TIMESTAMPOFFSET = -155        # datetimeoffset
SQL_SS_VARIANT_TYPES = (-150, -16)   # sql_variant (ODBC Driver 18 reports -16)


def split_batches(text: str) -> List[str]:
    """Split on GO lines; empty batches are dropped. A GO inside a string or comment is not detected
    (same as sqlcmd). "GO N" with N > 1 raises ValueError: repeating a batch is not supported."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    parts, start = [], 0
    for m in _GO_RE.finditer(text):
        if m.group(1) and int(m.group(1)) != 1:
            raise ValueError(f"\"{m.group(0).strip()}\": GO with a repeat count is not supported; "
                             f"write the batch once (or a WHILE loop inside it).")
        parts.append(text[start:m.start()])
        start = m.end()
    parts.append(text[start:])
    return [p for p in (x.strip() for x in parts) if p]


def strip_driver_prefix(text: str) -> str:
    """Remove "[42000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]" at the start only."""
    return _DRIVER_PREFIX_RE.sub("", str(text or ""), count=1).strip()


def clean_message(raw: str) -> Tuple[Optional[int], str]:
    """Driver error message -> (native error number or None, readable text).

    "[42S22] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Invalid column name 'x'. (207) (SQLExecDirectW)"
    -> (207, "Invalid column name 'x'.")
    """
    text = str(raw or "").strip()
    code = None
    m = _NATIVE_CODE_RE.search(text)
    if m:
        code = int(m.group(1))
        text = text[:m.start()].rstrip()
    text = _ODBC_CALL_RE.sub("", text)
    return code, strip_driver_prefix(text)


def _split_error_args(args: Sequence[Any]) -> Tuple[str, str]:
    """pyodbc.Error.args -> (sqlstate, message). Usually (sqlstate, message), but for some errors
    (HY106 "ODBC SQL type -155 is not yet supported") pyodbc puts the message first."""
    items = [str(a) for a in args]
    if not items:
        return "", ""
    states = [a for a in items if _SQLSTATE_RE.match(a)]
    sqlstate = states[0] if states else (items[0] if len(items) > 1 else "")
    rest = [a for a in items if a != sqlstate] or items
    return sqlstate, max(rest, key=len)


def error_lines(args: Sequence[Any]) -> List[str]:
    """pyodbc.Error.args -> readable lines. The message can hold several driver messages separated by "; "."""
    sqlstate, message = _split_error_args(args)
    lines = []
    for part in re.split(r";\s*(?=\[)", message):
        code, text = clean_message(part)
        if text:
            lines.append(f"Msg {code}: {text}" if code else text)
    if sqlstate == "HYT00" or "timeout expired" in message.lower():
        lines.append("The query hit the time limit (MSSQL_QUERY_TIMEOUT). Narrow it: TOP, a filter on an "
                     "indexed column, fewer joins.")
    m = re.search(r"ODBC SQL type (-?\d+) is not yet supported", message)
    if m:
        hint = ("sql_variant" if int(m.group(1)) in SQL_SS_VARIANT_TYPES else f"ODBC type {m.group(1)}")
        lines.append(f"A column of type {hint} cannot be read: CAST it in the query, "
                     f"e.g. CAST(col AS nvarchar(4000)).")
    return lines or [message or "unknown database error"]


def message_line(item: Any) -> str:
    """One entry of cursor.messages (PRINT, low-severity RAISERROR) -> text.

    ("[01000] (0)", "[Microsoft][ODBC Driver 18 for SQL Server][SQL Server]text") -> "text";
    a non-zero number (RAISERROR ... WITH severity 10) -> "Msg 50000: text". The text is kept as is:
    line breaks, brackets and a "(123)" at the end are part of what was printed.
    """
    if isinstance(item, (tuple, list)) and len(item) > 1:
        head, text = str(item[0]), str(item[1])
    else:
        head, text = "", str(item)
    m = re.search(r"\((\d+)\)\s*$", head)
    code = int(m.group(1)) if m else 0
    text = strip_driver_prefix(text)
    return f"Msg {code}: {text}" if code else text


def datetimeoffset_value(raw: Optional[bytes]) -> Optional[str]:
    """Output converter for datetimeoffset (SQL_SS_TIMESTAMPOFFSET): driver struct -> ISO text."""
    if raw is None:
        return None
    year, month, day, hour, minute, second, fraction, tz_h, tz_m = struct.unpack("<6hI2h", raw)
    value = f"{year:04d}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}"
    if fraction:
        value += "." + f"{fraction:09d}".rstrip("0")
    sign = "-" if tz_h < 0 or tz_m < 0 else "+"
    return f"{value} {sign}{abs(tz_h):02d}:{abs(tz_m):02d}"


def format_value(value: Any) -> str:
    """One non-NULL cell: binary as 0x (long values cut), dates ISO, decimals without exponent."""
    if isinstance(value, (bytes, bytearray, memoryview)):
        data = bytes(value)
        if len(data) > BINARY_SHOWN_BYTES:
            return f"0x{data[:BINARY_SHOWN_BYTES].hex().upper()}... ({len(data)} bytes)"
        return "0x" + data.hex().upper()
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, datetime.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return format(value, "f")
    if isinstance(value, uuid.UUID):
        return str(value).upper()
    return str(value)


def csv_cell(value: Any) -> str:
    """NULL -> empty field; an empty string and text with a comma, quote or line break -> in double quotes
    (so NULL, '' and 'NULL' differ)."""
    if value is None:
        return ""
    text = format_value(value)
    if text == "" or any(c in text for c in ',"\n\r'):
        return '"' + text.replace('"', '""') + '"'
    return text


def format_result_set(index: int, columns: Sequence[str], rows: Iterable[Sequence[Any]], truncated: bool,
                      max_rows: int, limit_name: str = "max_rows") -> str:
    rows = list(rows)
    lines = [",".join(csv_cell(c) for c in columns)]
    lines += [",".join(csv_cell(v) for v in row) for row in rows]
    head = f"-- result set {index}: {len(rows)} row{'s' if len(rows) != 1 else ''}"
    if truncated:
        head += (f" (⚠️ truncated: first {max_rows} shown, more rows exist - raise {limit_name} "
                 f"or narrow the query)")
    return head + "\n" + "\n".join(lines)


def cap_text(text: str, limit: int) -> str:
    """Cut the whole response at a line boundary with a marker."""
    if len(text) <= limit:
        return text
    cut = text.rfind("\n", 0, limit)
    cut = cut if cut > 0 else limit
    return text[:cut] + f"\n⚠️ truncated: response limit {limit} characters reached; select fewer columns or rows"


def source_line(server: Optional[str], database: Optional[str]) -> str:
    """First line of every query_sql answer: which server and database the data came from
    (@@SERVERNAME, DB_NAME() of the connection; a USE inside the query is not reflected)."""
    return f"-- source: server {server or '?'}, database {database or '?'}"


def like_pattern(pattern: str) -> str:
    """User pattern -> LIKE pattern with ESCAPE '\\': '*' and '%' are wildcards, '_' and '[' are literal
    (table names such as _tmp_orders may start with '_')."""
    p = (pattern or "").strip()
    p = p.replace("\\", "\\\\").replace("[", "\\[").replace("_", "\\_").replace("*", "%")
    if "%" not in p:
        p = f"%{p}%"
    return p
