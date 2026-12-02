"""Pure helpers for the SQL tools: batch splitting, driver error cleanup, value and result formatting.

No database or MCP imports here, so the module is unit-testable without pyodbc.
"""
import csv
import datetime
import decimal
import io
import re
import uuid
from typing import Any, Iterable, List, Optional, Sequence, Tuple

# A line holding only GO (optionally with a repeat count) separates batches in SSMS/sqlcmd; the driver
# does not understand it.
_GO_RE = re.compile(r"^[ \t]*GO(?:[ \t]+\d+)?[ \t]*;?[ \t]*$", re.IGNORECASE | re.MULTILINE)
# "[Microsoft][ODBC Driver 18 for SQL Server][SQL Server]" and similar vendor prefixes
_DRIVER_PREFIX_RE = re.compile(r"(?:\[[^\]]*\])+")
_NATIVE_CODE_RE = re.compile(r"\((\d+)\)\s*(?:\(SQL\w+\))?\s*$")
_ODBC_CALL_RE = re.compile(r"\s*\(SQL\w+\)\s*$")

BINARY_SHOWN_BYTES = 64


def split_batches(text: str) -> List[str]:
    """Split on GO lines; empty batches are dropped. A GO inside a string or comment is not detected
    (same as sqlcmd)."""
    parts = _GO_RE.split(text or "")
    return [p for p in (x.strip() for x in parts) if p]


def clean_message(raw: str) -> Tuple[Optional[int], str]:
    """Driver message -> (native error number or None, readable text).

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
    text = _DRIVER_PREFIX_RE.sub(" ", text)
    return code, re.sub(r"\s+", " ", text).strip()


def error_lines(args: Sequence[Any]) -> List[str]:
    """pyodbc.Error.args -> readable lines. args is (sqlstate, message); the message can hold several
    driver messages separated by "; "."""
    sqlstate = str(args[0]) if len(args) > 1 else ""
    message = str(args[-1]) if args else ""
    lines = []
    for part in re.split(r";\s*(?=\[)", message):
        code, text = clean_message(part)
        if text:
            lines.append(f"Msg {code}: {text}" if code else text)
    if sqlstate == "HYT00" or "timeout expired" in message.lower():
        lines.append("The query hit the time limit (MSSQL_QUERY_TIMEOUT). Narrow it: TOP, a filter on an "
                     "indexed column, fewer joins.")
    return lines or [message or "unknown database error"]


def format_value(value: Any) -> str:
    """One cell: NULL explicit, binary as 0x (long values cut), dates ISO, decimals without exponent."""
    if value is None:
        return "NULL"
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


def format_result_set(index: int, columns: Sequence[str], rows: Iterable[Sequence[Any]], truncated: bool,
                      max_rows: int) -> str:
    rows = list(rows)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([format_value(v) for v in row])
    head = f"-- result set {index}: {len(rows)} row{'s' if len(rows) != 1 else ''}"
    if truncated:
        head += f" (⚠️ truncated: first {max_rows} shown, more rows exist - raise max_rows or narrow the query)"
    return head + "\n" + out.getvalue().rstrip("\n")


def cap_text(text: str, limit: int) -> str:
    """Cut the whole response at a line boundary with a marker."""
    if len(text) <= limit:
        return text
    cut = text.rfind("\n", 0, limit)
    cut = cut if cut > 0 else limit
    return text[:cut] + f"\n⚠️ truncated: response limit {limit} characters reached; select fewer columns or rows"


def like_pattern(pattern: str) -> str:
    """User pattern -> LIKE pattern with ESCAPE '\\': '*' and '%' are wildcards, '_' and '[' are literal
    (table names such as _InfoRg326 start with '_')."""
    p = (pattern or "").strip()
    p = p.replace("\\", "\\\\").replace("[", "\\[").replace("_", "\\_").replace("*", "%")
    if "%" not in p:
        p = f"%{p}%"
    return p
