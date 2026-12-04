# mssql-mcp in Docker

Read-only MCP server for one MS SQL Server database over Streamable HTTP (Python, `pyodbc`, `mcp` 2.3.0).
It only executes queries and returns results.

| | |
|---|---|
| Tools | `query_sql`, `list_tables` |
| Auth to SQL Server | SQL login + password (Windows auth is not possible from a Linux container) |

## Tools

**`query_sql(query, max_rows=200, check_only=false)`** — runs a T-SQL batch as a whole:
- the first line of every answer, errors included, is `-- source: server X, database Y` (`@@SERVERNAME`,
  `DB_NAME()` of the connection), so a number quoted from it names its database;
- `check_only=true` compiles the query under `SET NOEXEC ON` without running it: syntax errors, an aggregate
  inside an aggregate (`Msg 130`), an unknown column of an existing table are reported; a missing table is
  not (name resolution is deferred to run time); the answer is `-- check_only: OK, N batches compiled`;
- `DECLARE` / `SET` of variables, temporary tables (`#t`, live only for this call), several statements and
  result sets, batches separated by `GO` lines (`GO -- comment` is fine, `GO N` is refused);
- every result set is returned as CSV under `-- result set N: K rows`; `NULL` is an empty field, an empty
  string is `""` (text with a comma, quote or line break is quoted too), binary as `0x…` (values longer than
  64 bytes are cut, with their length), dates in ISO format (`datetimeoffset` with its offset); `sql_variant`
  columns must be `CAST` in the query;
- each set is cut at `max_rows` (up to `MSSQL_MAX_ROWS_LIMIT`) and marked `truncated`; the whole response is
  limited to `MCP_MAX_RESPONSE_CHARS`. Rows past `max_rows` are still transferred by the server and dropped,
  so limit big queries with `TOP` / `WHERE`;
- `PRINT` messages follow in a `-- messages` block, as printed;
- an error returns the SQL Server message number and text (`Msg 207: Invalid column name 'x'.`) together with
  the result sets and messages returned before it (in the same batch and in earlier `GO` batches).

**`list_tables(pattern, limit=200)`** — tables and views whose name matches the pattern (`*` or `%` — any text,
`_` — a literal underscore), with row counts. Without a pattern — only the number of tables and views.

## Read-only

Writes are prevented by the database login, not by checking the query text:
- the login has `db_datareader` only, and `EXECUTE` is denied (see Setup);
- every call runs in a transaction that is rolled back at the end; a `COMMIT` written in the query would still
  commit, so the login's permissions are what actually protects the data;
- the isolation level is the server's (usually `READ COMMITTED`); a query may add `WITH (NOLOCK)` itself;
  `SET LOCK_TIMEOUT` makes a lock wait fail instead of hanging;
- statements time out after `MSSQL_QUERY_TIMEOUT` seconds.

## Setup

1. On the SQL Server create a read-only login:

   ```sql
   CREATE LOGIN claude_reader WITH PASSWORD = '<strong password>';
   USE your_database;
   CREATE USER claude_reader FOR LOGIN claude_reader;
   ALTER ROLE db_datareader ADD MEMBER claude_reader;
   DENY EXECUTE TO claude_reader;
   ```

   Check that the login cannot write: `query_sql` with
   `SELECT IS_ROLEMEMBER('db_datawriter'), HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'EXECUTE')` returns `0, 0`.

   `DENY EXECUTE` covers only this database. Through `public`, every login can still run some extended
   procedures in `master` (`xp_dirtree`, `xp_fileexist`, `xp_regread`… — they read the server's file system
   and registry). List them with
   `SELECT name FROM master.sys.all_objects WHERE name LIKE 'xp[_]%' AND HAS_PERMS_BY_NAME('master.sys.' + name, 'OBJECT', 'EXECUTE') = 1`
   and deny them to the login (`USE master; CREATE USER claude_reader FOR LOGIN claude_reader;
   DENY EXECUTE ON sys.xp_dirtree TO claude_reader;` …) or revoke them from `public` if nothing else needs them.

   The server needs SQL Server and Windows Authentication mode, TCP/IP enabled and
   port 1433 open in Windows Firewall.

2. Copy `.env.example` to `.env` and fill it in.

3. Build and start:

   ```bash
   start.bat
   ```

   or only this service: `docker compose up -d --build mssql-mcp`.

4. Register it in Claude Code:

   ```bash
   claude mcp add --transport http --scope user mssql http://localhost:9001/mcp
   ```

## Settings

| Variable | Default | |
|---|---|---|
| `MSSQL_HOST`, `MSSQL_DATABASE`, `MSSQL_USER`, `MSSQL_PASSWORD` | | connection |
| `MSSQL_DRIVER` | `ODBC Driver 18 for SQL Server` | |
| `TrustServerCertificate` | `no` | `yes` for a self-signed certificate |
| `MSSQL_QUERY_TIMEOUT` | `60` | seconds per statement, `0` — no limit |
| `MSSQL_LOCK_TIMEOUT_MS` | `10000` | lock wait before an error |
| `MSSQL_MAX_ROWS` / `MSSQL_MAX_ROWS_LIMIT` | `200` / `5000` | default / maximum `max_rows` |
| `MCP_MAX_RESPONSE_CHARS` | `60000` | response size limit |
| `MCP_HEALTHCHECK_DB` | `true` | healthcheck also runs `SELECT 1` |

Tests of the formatting helpers (no database needed): `python -m unittest discover -s tests`.

## Healthcheck

Every 30 s `healthcheck.py` does an MCP `initialize` against the local endpoint.
With `MCP_HEALTHCHECK_DB=true` it also runs `SELECT 1` on SQL Server.

```bash
docker inspect --format "{{.State.Health.Status}}" mssql-mcp
```

Docker does not restart an unhealthy container by itself; it only reports the state.

## Troubleshooting

- `docker logs mssql-mcp` shows connection errors when a tool is called.
- Certificate error: set `TrustServerCertificate=yes`.
- SQL Server on the same PC: `MSSQL_HOST=host.docker.internal`.
- Named instance (`SERVER\SQLEXPRESS`): use its fixed TCP port instead, e.g. `MSSQL_HOST=192.168.1.10,1433`;
  the SQL Browser lookup does not work reliably from a container.
