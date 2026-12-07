"""Read-only MS SQL Server MCP server over Streamable HTTP.

Tools:
  query_sql   - run a T-SQL batch (DECLARE, #temp tables, several SELECTs, GO-separated batches) and return
                every result set, PRINT messages and SQL Server errors as text;
  list_tables - tables and views by name pattern, with row counts.

The server only executes queries and returns results; it knows nothing about the applications whose data
the database holds. Writes are prevented by the database login (db_datareader, DENY EXECUTE); in addition
every call runs in a transaction that is rolled back at the end (a COMMIT inside the query still commits, so
the login's permissions are the real protection). Reads use the server's isolation level (no forced
READ UNCOMMITTED); a query can add WITH (NOLOCK) itself.
"""
import logging
import os
from typing import List, Optional

import pyodbc
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from sql_format import (SQL_SS_TIMESTAMPOFFSET, cap_text, datetimeoffset_value, error_lines, format_result_set,
                        like_pattern, message_line, source_line, split_batches)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("mssql_mcp")


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


QUERY_TIMEOUT = env_int("MSSQL_QUERY_TIMEOUT", 60)          # seconds per statement, 0 = no limit
LOCK_TIMEOUT_MS = env_int("MSSQL_LOCK_TIMEOUT_MS", 10000)   # wait for a lock, then fail instead of hanging
LOGIN_TIMEOUT = env_int("MSSQL_LOGIN_TIMEOUT", 15)
DEFAULT_MAX_ROWS = env_int("MSSQL_MAX_ROWS", 200)
MAX_ROWS_LIMIT = env_int("MSSQL_MAX_ROWS_LIMIT", 5000)
MAX_RESPONSE_CHARS = env_int("MCP_MAX_RESPONSE_CHARS", 60000)

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True}


def _brace(value: Optional[str]) -> str:
    """Connection string value in braces (a '}' inside is doubled)."""
    return "{" + str(value or "").replace("}", "}}") + "}"


def connection_string() -> str:
    """Same environment variables as before (mssql-mcp-server 1.0.0), so an existing .env keeps working."""
    database = os.getenv("MSSQL_DATABASE")
    user, password = os.getenv("MSSQL_USER"), os.getenv("MSSQL_PASSWORD")
    trusted = os.getenv("Trusted_Connection", "no").lower() == "yes"
    if not database or not (trusted or (user and password)):
        raise ValueError("set MSSQL_DATABASE and MSSQL_USER + MSSQL_PASSWORD (or Trusted_Connection=yes)")
    parts = [f"Driver={_brace(os.getenv('MSSQL_DRIVER', 'ODBC Driver 18 for SQL Server'))}",
             f"Server={_brace(os.getenv('MSSQL_HOST') or os.getenv('MSSQL_SERVER') or 'localhost')}",
             f"Database={_brace(database)}",
             f"TrustServerCertificate={_brace(os.getenv('TrustServerCertificate', 'no'))}"]
    parts += ["Trusted_Connection=yes"] if trusted else [f"UID={_brace(user)}", f"PWD={_brace(password)}"]
    return ";".join(parts) + ";"


def connect() -> pyodbc.Connection:
    conn = pyodbc.connect(connection_string(), autocommit=False, timeout=LOGIN_TIMEOUT)
    conn.timeout = QUERY_TIMEOUT
    conn.add_output_converter(SQL_SS_TIMESTAMPOFFSET, datetimeoffset_value)
    cur = conn.cursor()
    # Session settings: no row-count results between statements, give up on a lock instead of waiting
    # forever. The isolation level is left as the server has it.
    cur.execute(f"SET NOCOUNT ON; SET LOCK_TIMEOUT {int(LOCK_TIMEOUT_MS)};")
    cur.close()
    return conn


def connection_source(conn: pyodbc.Connection) -> str:
    """"-- source: server X, database Y" of this connection (the answer names where the numbers came from)."""
    try:
        cur = conn.cursor()
        cur.execute("SELECT @@SERVERNAME, DB_NAME()")
        server, database = cur.fetchone()
        cur.close()
        return source_line(server, database)
    except pyodbc.Error:
        return source_line(None, os.getenv("MSSQL_DATABASE"))


def close(conn: Optional[pyodbc.Connection]) -> None:
    """Always roll back: nothing a query did survives the call."""
    if conn is None:
        return
    try:
        conn.rollback()
    except pyodbc.Error:
        pass
    try:
        conn.close()
    except pyodbc.Error:
        pass


def _messages(cursor: pyodbc.Cursor) -> List[str]:
    """PRINT / RAISERROR (low severity) messages of the current result."""
    return [message_line(item) for item in getattr(cursor, "messages", None) or []]


def _run_batch(cursor: pyodbc.Cursor, batch: str, max_rows: int, sets: List[str], messages: List[str]) -> None:
    """Execute one batch; append every result set (each cut at max_rows) and message to the caller's lists,
    so what came before an error in the middle of the batch is not lost.

    Rows past max_rows are still sent by the server and dropped by the driver (nextset reads them through),
    so a cut set of millions of rows holds the call until it is transferred. Not cancelled: cancel() would
    also silently drop the following statements of the batch."""
    cursor.execute(batch)
    while True:
        messages += _messages(cursor)
        if cursor.description:
            columns = [d[0] or f"column{i + 1}" for i, d in enumerate(cursor.description)]
            rows = cursor.fetchmany(max_rows + 1)
            sets.append(format_result_set(len(sets) + 1, columns, rows[:max_rows], len(rows) > max_rows,
                                          max_rows))
        if not cursor.nextset():
            break


def _response(sets: List[str], messages: List[str], batches: int, source: str = "") -> str:
    parts = list(sets)
    if messages:
        parts.append("-- messages\n" + "\n".join(messages))
    if not sets:
        parts.insert(0, f"-- no result sets ({batches} batch{'es' if batches != 1 else ''} executed)")
    text = "\n\n".join(parts)
    return cap_text(f"{source}\n{text}" if source else text, MAX_RESPONSE_CHARS)


mcp = MCPServer("mssql", instructions=(
    "Read-only access to one MS SQL Server database. query_sql runs T-SQL (batches, variables, temp tables, "
    "several result sets) and returns the results; list_tables finds tables and views by name."))


@mcp.tool(annotations=ToolAnnotations(**READ_ONLY))
def query_sql(query: str, max_rows: int = DEFAULT_MAX_ROWS, check_only: bool = False) -> str:
    """Run a read-only T-SQL batch and return all result sets as CSV.

    Allowed: SELECT, WITH, DECLARE / SET of variables, temporary tables (#t, only for this call), several
    statements and result sets, batches separated by GO lines ("GO N" is not supported). Data changes and
    EXEC are refused by the database permissions. The call's transaction is rolled back at the end, but a
    COMMIT written in the query would still commit.

    Output: first line "-- source: server X, database Y" (cite it with the numbers: they come from this
    database only), then "-- result set N: K rows" + CSV per result set, then PRINT messages. CSV: NULL is an empty
    field; an empty string and text with a comma, quote or line break are in double quotes ("" is an empty
    string); binary as 0x... (long values cut). On an error: SQL Server message number and text, with the
    result sets and messages returned before it.

    Reads use the server's isolation level (committed data, may wait for locks); add WITH (NOLOCK) to read
    a busy table without waiting. Statements time out after MSSQL_QUERY_TIMEOUT seconds; a lock wait fails
    after MSSQL_LOCK_TIMEOUT_MS. Limit rows with TOP / WHERE: rows past max_rows are not shown but are
    still read from the server, so SELECT * from a big table is slow even with a small max_rows.

    Args:
        query: T-SQL text.
        max_rows: rows shown per result set (default 200); a cut set is marked "truncated".
        check_only: compile the query without running it (SET NOEXEC ON): finds syntax errors and errors
            such as an aggregate inside an aggregate (Msg 130) or an unknown column of an existing table.
            Nothing is read. Not caught: a missing table (name resolution is deferred to run time) and
            errors that depend on data or variable values. Use it to check a long query before running it.
    """
    max_rows = max(1, min(int(max_rows or DEFAULT_MAX_ROWS), MAX_ROWS_LIMIT))
    try:
        batches = split_batches(query)
    except ValueError as e:
        raise ToolError(str(e)) from e
    if not batches:
        raise ToolError("Empty query.")
    logger.info("query_sql: %d batch(es), %d chars", len(batches), len(query))
    sets: List[str] = []
    messages: List[str] = []
    conn = None
    source = ""
    done = 0
    try:
        conn = connect()
        source = connection_source(conn)
        cursor = conn.cursor()
        if check_only:
            cursor.execute("SET NOEXEC ON")
        for batch in batches:
            _run_batch(cursor, batch, max_rows, sets, messages)
            done += 1
        if check_only:
            text = f"-- check_only: OK, {done} batch{'es' if done != 1 else ''} compiled, nothing executed"
            if messages:
                text += "\n\n-- messages\n" + "\n".join(messages)
            return cap_text(f"{source}\n{text}", MAX_RESPONSE_CHARS)
        return _response(sets, messages, done, source)
    except pyodbc.Error as e:
        if conn is None:
            logger.info("query_sql connection error: %s", e)
            raise ToolError("Cannot connect to SQL Server:\n" + "\n".join(error_lines(e.args))) from e
        where = f" (batch {done + 1} of {len(batches)})" if len(batches) > 1 else ""
        logger.info("query_sql error%s: %s", where, e)
        head = "SQL Server error" + (" (check_only, nothing executed)" if check_only else "") + where
        text = f"{source}\n{head}:\n" + "\n".join(error_lines(e.args))
        if sets or messages:
            text += "\n\nReturned before the error:\n" + _response(sets, messages, done)
        raise ToolError(cap_text(text, MAX_RESPONSE_CHARS)) from e
    except ValueError as e:  # configuration
        raise ToolError(str(e)) from e
    finally:
        if check_only and conn is not None:
            try:  # a pooled connection must not stay in NOEXEC
                conn.execute("SET NOEXEC OFF")
            except pyodbc.Error:
                pass
        close(conn)


LIST_TABLES_SQL = """
SELECT s.name AS [schema], o.name AS [name],
       CASE o.type WHEN 'U' THEN 'table' ELSE 'view' END AS [type],
       (SELECT SUM(p.rows) FROM sys.partitions p WHERE p.object_id = o.object_id AND p.index_id IN (0, 1)) AS [rows]
FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id
WHERE o.type IN ('U', 'V') AND o.is_ms_shipped = 0 AND o.name LIKE ? ESCAPE '\\'
ORDER BY s.name, o.name
"""


@mcp.tool(annotations=ToolAnnotations(**READ_ONLY))
def list_tables(pattern: str | None = None, limit: int = 200) -> str:
    """Tables and views of the database whose name matches a pattern, with row counts (tables only).

    Without a pattern: only how many tables and views there are (a large database has thousands).

    Args:
        pattern: part of the name or a mask: "*" or "%" is any text, "_" is a literal underscore
                 ("Order*" - names starting with Order; "_tmp*" - names starting with _tmp;
                 "Orders" - names containing Orders).
        limit: rows to show (default 200).
    """
    limit = max(1, min(int(limit or 200), MAX_ROWS_LIMIT))
    conn = None
    try:
        conn = connect()
        cursor = conn.cursor()
        if not (pattern or "").strip():
            cursor.execute("SELECT SUM(CASE WHEN type = 'U' THEN 1 ELSE 0 END), "
                           "SUM(CASE WHEN type = 'V' THEN 1 ELSE 0 END) "
                           "FROM sys.objects WHERE type IN ('U', 'V') AND is_ms_shipped = 0")
            tables, views = cursor.fetchone()
            return (f"Database has {tables or 0} tables and {views or 0} views. "
                    f"Pass a pattern to list them, e.g. list_tables(\"Order*\").")
        cursor.execute(LIST_TABLES_SQL, like_pattern(pattern))
        rows = cursor.fetchmany(limit + 1)
        if not rows:
            return f"No tables or views match \"{pattern}\"."
        text = format_result_set(1, ["schema", "name", "type", "rows"], rows[:limit], len(rows) > limit, limit,
                                 limit_name="limit")
        return cap_text(text, MAX_RESPONSE_CHARS)
    except pyodbc.Error as e:
        if conn is None:
            raise ToolError("Cannot connect to SQL Server:\n" + "\n".join(error_lines(e.args))) from e
        raise ToolError("SQL Server error:\n" + "\n".join(error_lines(e.args))) from e
    except ValueError as e:
        raise ToolError(str(e)) from e
    finally:
        close(conn)


def main() -> None:
    allowed_hosts = [h.strip() for h in os.getenv("MCP_ALLOWED_HOSTS", "localhost:*,127.0.0.1:*").split(",")
                     if h.strip()]
    mcp.run(
        transport="streamable-http",
        host=os.getenv("MCP_HOST", "0.0.0.0"),
        port=int(os.getenv("MCP_PORT", "8000")),
        streamable_http_path=os.getenv("MCP_PATH", "/mcp"),
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,
                                                     allowed_hosts=allowed_hosts),
    )


if __name__ == "__main__":
    main()
