# sql_loader — SQL-объекты базы в индекс 1c-rag

Тексты хранимых процедур, представлений, функций, триггеров и структура пользовательских таблиц MS SQL
для MCP 1c-rag (коллекция `1c_sql_objects`). Модуль **опциональный**: для баз без собственного SQL он не нужен,
MCP без коллекции работает как раньше.

Ни `sql_loader`, ни MCP к SQL Server **не подключаются**: скрипты выгружаются вручную, дальше — разбор и
загрузка в Qdrant.

```
in_sql/<Набор>/*.sql  --parse_sql.py-->  out_sql/<Набор>/sql_structure.json  --UI / load_sql.py-->  Qdrant
```

`in_sql/` и `out_sql/` — в `.gitignore` (в текстах бывают адреса и учётные данные linked server). Скрипты
**не кладите в выгрузку 1С** (`projects/<Имя>`): её читает парсер и раздаёт `/config/...`.

## 1. Выгрузка скриптов (вручную)

Папку `in_sql/<Набор>` (например `in_sql/WMS`) при каждом обновлении **заменяйте целиком** — иначе удалённые
на сервере объекты останутся в индексе.

**SSMS → база → Tasks → Generate Scripts:**
- объекты: Stored Procedures, Views, User-Defined Functions, Database Triggers; Tables — только собственные
  (не `_InfoRg…`, `_Document…`, `_Reference…`, `Config*`, `sysdiagrams`);
- Save as script files → **One script file per object**, Unicode или UTF-8;
- Advanced: Types of data to script = **Schema only**, Script DROP and CREATE = **Script CREATE**,
  Script USE DATABASE = False (база всё равно возьмётся из шапки), Script Triggers / Indexes / Primary Keys = True,
  Script Object-Level Permissions / Logins / Owner = False.

**Или скрипт** (процедуры, представления, SQL-функции, триггеры; без CLR-функций и структуры таблиц):

```powershell
.\export_sql_modules.ps1 -Server SQLHOST -Database wms_preprod -Out .\in_sql\WMS
```

Нужны права на чтение и `VIEW DEFINITION`; без `-User` — Windows-аутентификация.

## 2. Разбор

```powershell
docker compose run --rm sql-loader python parse_sql.py in_sql/WMS --name WMS
```

(из папки `INIT`; локально — `python parse_sql.py in_sql/WMS --name WMS` из `INIT/sql_loader`)

- вид объекта — из текста `CREATE PROCEDURE/VIEW/FUNCTION/TRIGGER/TABLE`, имя файла не важно;
- база — из `USE [...]` (или `--database`), дата снимка — `Script Date` (или `--snapshot-date`);
- для каждого объекта: параметры, комментарий в начале, что вызывает, читает, изменяет
  (insert/update/delete/merge/select into, в т.ч. `top (N)`, через псевдоним и через CTE — запись в таблицу,
  над которой построен CTE), внешние объекты (другие базы, linked server, `OPENQUERY`) с операцией
  (`external_ops`: read / insert / update / delete / merge / exec / function),
  для представления — таблица и поля 1С (`_InfoRg345`, `_Fld346RRef → Товар`), копии
  (`X_2024_01_01`, `X_22_10_2020`, `X_old`, `X_sleptsov`, `X_WMSN-696` при наличии `X`);
- таблицы и служебные объекты 1С, диаграммы SSMS отбрасываются;
- результат — `out_sql/WMS/sql_structure.json` и `dump_report.txt` (статистика, внешние объекты, предупреждения).

Тесты разбора зависимостей: `python -m unittest discover -s tests` (из `INIT/sql_loader`).
Не находится: динамический SQL (`exec(@sql)`, `sp_executesql` с именем в переменной); запись вызываемой
процедуры не переносится на вызывающую (в MCP — строка «Изменяет через вызовы», 1 уровень).

## 3. Загрузка в Qdrant

UI: http://localhost:8503 → набор из `out_sql` (или файл) → «Загрузить». Или:

```powershell
docker compose run --rm sql-loader python load_sql.py out_sql/WMS/sql_structure.json
```

Загрузка **полностью перезаписывает** коллекцию: сначала проверяются файл, Qdrant и сервис эмбеддингов, затем
коллекция пересоздаётся и загружается с нуля. Прервалась — запустите ещё раз. WMS (647 объектов) — около 36 минут
на CPU.

После **первого** создания коллекции перезапустите MCP-сервер: SQL-инструменты включаются при запуске
(`SQL_INDEX=auto`; `on` / `off` — принудительно).

## Что появляется в MCP

- `get_sql_object_code(name)` — текст с номерами строк и связи: вызывает/читает/изменяет, кто использует
  (код 1С и другие SQL-объекты), таблица и поля 1С для представления, колонки и индексы таблицы, копии;
- `search_sql_objects(query)` — поиск по имени и смыслу;
- `search_code_text(..., scope="all|1c|sql")` — SQL отдельным блоком после 1С;
- `find_sql_usage(name)` — кроме мест в 1С: есть ли объект в снимке и какие SQL-объекты к нему обращаются;
- `find_object_references` — какие SQL-объекты читают/изменяют таблицы объекта 1С;
- `analyze_procedure_calls(direction="callees")` — какие SQL-объекты вызывает процедура 1С (в т.ч. через обёртки);
- `diagnose_database` — состояние коллекции.

В каждом ответе — база и дата снимка.

## Настройки

| Переменная | По умолчанию | |
|---|---|---|
| `COLLECTION_SQL` | `1c_sql_objects` | коллекция (то же значение — у MCP) |
| `QDRANT_HOST`, `QDRANT_PORT` | `qdrant-1c`, `6333` | |
| `EMBEDDING_SERVICE_URL` | `http://embedding-service:5000` | |
| `EMBEDDING_BATCH_SIZE` | `50` | объектов в одном запросе эмбеддингов |
| `IN_SQL_DIR`, `OUT_SQL_DIR` | `in_sql`, `out_sql` | |
