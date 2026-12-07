# 🔍 MCP 1C RAG Server + MCP SQL

Рабочий проект: **MCP-сервер 1С** (семантический поиск по конфигурации 1С:Предприятие через Qdrant,
синтакс-помощник, проверка кода BSL) и **MCP-сервер MS SQL** (только чтение данных базы: T-SQL пакеты
под логином без прав на запись).

Загрузка данных в Qdrant (parser, loader, syntax-loader, sql-loader) лежит в папке **[INIT/](INIT/README.md)**:
эти контейнеры поднимаются поверх базового набора только при первичной загрузке и обновлении данных
и используют тот же Qdrant и Embedding Service.

---

## 📋 Содержание

- [Архитектура](#-архитектура)
- [Структура проекта](#-структура-проекта)
- [Быстрый старт](#-быстрый-старт)
- [Подключение к AI-агенту](#-подключение-к-ai-агенту)
- [Инструменты (MCP Tools)](#-инструменты-mcp-tools)
- [Примеры использования](#-примеры-использования)
- [Решение проблем](#-решение-проблем)
- [Модели эмбеддингов](#-модели-эмбеддингов)
- [FAQ](#-faq)

---

## 🏗️ Архитектура

```
Базовый набор (docker-compose.yml)                      INIT/ (по необходимости)
──────────────────────────────────                      ────────────────────────
AI Agent (Claude Code, Cursor, n8n ...)                 parser → loader / syntax-loader
   │ http://localhost:9000/mcp   http://localhost:9001/mcp          │ запись
   ▼                             ▼                                  │
mcp-server-1c ──► embedding-service ◄────── mssql-mcp ──► SQL Server│
   │              (CPU или GPU) ◄────────────────── векторы ────────┤
   ▼                                                                │
qdrant-1c  (./qdrant_storage) ◄──────────── сеть mcp-1c-network ────┘
```

| Контейнер | Порт | Назначение |
|---|---|---|
| `qdrant-1c` | `6333` (все интерфейсы) | Векторная БД с загруженной конфигурацией (`./qdrant_storage`) |
| `embedding-service` | `127.0.0.1:5000` | Эмбеддинги: поисковые запросы MCP и массовая загрузка из INIT. CPU — `embeddings/Dockerfile`, при NVIDIA GPU — `embeddings/Dockerfile.gpu` |
| `mcp-server-1c` | `9000` | MCP 1C (`/mcp`), `/health`, `GET /` (список инструментов, коллекций и HTTP-маршрутов), `/config/...` |
| `mssql-mcp` | `127.0.0.1:9001` (в контейнере `8000`) | MCP SQL (`/mcp`), только чтение |

`embedding-service` нужен MCP 1C постоянно: инструменты семантического поиска (`search_1c_*`,
`search_procedures_direct`, `bslsyntax_*`) превращают текст запроса в вектор. Остальные инструменты
читают готовые данные из Qdrant и работают без него.

### Коллекции Qdrant

| Коллекция | Содержимое |
|---|---|
| `1c_objects_meta` | Метаданные объектов, мультивекторный поиск по 5 векторам |
| `1c_modules_full` | Метаданные модулей и полный текст модуля (`code`, для поиска по тексту) |
| `1c_code_chunks` | Фрагменты кода для детального поиска |
| `1c_procedures` | Полный код процедур/функций, сигнатуры, вызовы 1С (`calls_to`) и SQL (`sql_calls`) |
| `1c_syntax_help` | Синтакс-помощник платформы 1С |
| `1c_meta` | Служебная: имя и версия конфигурации, даты разбора и загрузки индекса (показывает `diagnose_database`) |
| `1c_sql_objects` | *Необязательная*: SQL-объекты базы (процедуры, представления, функции, триггеры, таблицы) — [INIT/sql_loader](INIT/sql_loader/README.md) |
| `1c_db_storage` | *Необязательная*: структура хранения базы 1С (объект ↔ таблица, реквизит ↔ колонка) — INIT/sql_loader `load_storage.py` |
| `1c_help` | *Необязательная*: встроенная справка конфигурации — loader (`help.json` парсера) |

Инструменты необязательных коллекций регистрируются при запуске MCP, если коллекция есть и не пуста
(`SQL_INDEX` / `STORAGE_INDEX` / `HELP_INDEX` = `auto`, `on`, `off`); подробнее — [mcp/README.md](mcp/README.md).

В `1c_objects_meta` кроме реквизитов хранятся реквизиты форм (управляемых и обычных), поля, параметры и
тексты запросов СКД, регламентные задания и подписки на события. Для фильтров по `object_type`,
`object_name`, `module_name`, `procedure_name`, `calls_to` созданы keyword payload-индексы.

Образ Qdrant зафиксирован (`qdrant/qdrant:v1.20.0`): обновляйте его осознанно, сделав snapshot коллекций.

---

## 📂 Структура проекта

| Каталог / файл | Назначение |
|---|---|
| [mcp/](mcp/) | MCP-сервер 1С (FastMCP, BSL Language Server). 📖 [README](mcp/README.md) |
| [mssql-mcp/](mssql-mcp/) | MCP-сервер MS SQL. Настройки подключения — `mssql-mcp/.env`. 📖 [README](mssql-mcp/README.md) |
| [embeddings/](embeddings/) | Сервис эмбеддингов, оба варианта в одной папке: **CPU** — `Dockerfile` + `config.json` (`python:3.11-slim` + PyTorch CPU, ~1.4 GB); **GPU** — `Dockerfile.gpu` + `config.gpu.json` (`pytorch/pytorch` + CUDA, FP16, ~8 GB), подключается `docker-compose.gpu.yml` при наличии NVIDIA GPU. Кэш модели — `embeddings/models/`, общий для обоих. 📖 [README](embeddings/README.md) |
| [INIT/](INIT/README.md) | Контейнеры загрузки данных: parser (`8504`), loader (`8501`), syntax-loader (`8502`), [sql-loader](INIT/sql_loader/README.md) (`8503`, SQL-объекты и структура хранения базы) |
| `qdrant_storage/` | Данные Qdrant (переносимы между машинами) |
| [standards/](standards/) | Стандарты команды для `get_dev_standards` |
| [specs/](specs/1c-specs-index.md) | Спецификации XML-формата выгрузки 1С для `get_format_spec` (индекс — `1c-specs-index.md`) |
| [projects/](projects/) | **Единая папка выгрузок конфигурации**: `projects/<Имя>/Configuration.xml`. Её разбирает парсер (INIT, как `in_conf`), из неё MCP-сервер отдаёт файлы (`/config/...`) и проверяет `.bsl` (`/workspaces`) |
| [tools/config-fetch.ps1](tools/config-fetch.ps1) | Скрипт для скилов: забирает файлы выгрузки с MCP-сервера в локальный кеш и печатает путь |
| [tools/](tools/) | Также служебные скрипты: [mcp_golden.py](tools/mcp_golden.py) — регрессия MCP на живом индексе (эталонные ответы в [tools/baseline/](tools/baseline/)), `mcp_baseline.py`, `mcp_tool_docs.py`, `estimate_embeddings.py` |
| `cache/` | Локальный кеш `tools/config-fetch.ps1` (`cache/<Имя>`) и рабочие файлы скриптов; в git не попадает |
| [docs/](docs/) | Планы доработок (`PLAN-*.md`) и [MCP-TOOLS.md](docs/MCP-TOOLS.md) (инструменты 1c-rag и статистика их вызовов) |
| [CLAUDE.template.md](CLAUDE.template.md) | Шаблон `CLAUDE.md` для проекта 1С, работающего с MCP-1C |
| [standards/1C_DEVELOPMENT_RULES.md](standards/1C_DEVELOPMENT_RULES.md) | Правила разработки (отдаются через `get_dev_standards`, идут первыми). Лежат в `standards/`, отдельно не монтируются |
| `docker-compose.yml`, `docker-compose.gpu.yml` | Базовый набор и GPU-оверлей для embedding-service |
| `start.bat`/`stop.bat` (`start.sh`/`stop.sh`) | Запуск базового набора / остановка всего, включая INIT |

---

## 🚀 Быстрый старт

### Требования

- Docker Desktop (Windows) или Docker Engine (Linux)
- 4 GB RAM для контейнеров (embedding-service ~0.7 GB, Qdrant зависит от объёма конфигурации)
- Загруженные данные в `qdrant_storage/` (иначе — загрузите через [INIT](INIT/README.md))
- NVIDIA GPU — опционально, ускоряет массовую загрузку (нужен NVIDIA Container Toolkit / Docker Desktop с WSL2)

### Настройка

1. **MCP SQL** — заполните `mssql-mcp/.env` (хост, база, SQL-логин с правами `db_datareader`),
   см. [mssql-mcp/README.md](mssql-mcp/README.md).
2. **Выгрузка конфигурации** — распакуйте «Выгрузить конфигурацию в файлы» в `projects/<Имя>/`
   (в корне папки — `Configuration.xml`). Другая папка — абсолютный путь в `CONFIG_ROOT`, например
   `CONFIG_ROOT=D:/1C/Dumps`: переменная окружения или одинаково в двух файлах — в `.env` в корне (монтируется
   в MCP-сервер как `/workspaces`) и в `INIT/.env` (вход парсера `in_conf`).
   Несколько конфигураций в одной папке — `CONFIG_NAME=<Имя>` в `.env` (иначе берётся первая).

### Запуск

```bash
start.bat
```

Скрипт (`start.bat` на Windows, `start.sh` на Linux/Mac) сам определяет NVIDIA GPU (`nvidia-smi`): если GPU есть, подключается `docker-compose.gpu.yml`
и embedding-service собирается из `embeddings/Dockerfile.gpu`, иначе — CPU-образ из `embeddings/Dockerfile`.

Ручной запуск и проверка:

```bash
docker compose up -d --build
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
docker compose ps
```

> BSL Language Server скачивается при сборке `mcp-server` (версия — `BSL_VERSION`, по умолчанию 0.29.0).
> Для сборки без интернета положите `bsl-language-server.jar` в `mcp/bsl_syntax_check/`.

### Загрузка и обновление данных

Первичная загрузка конфигурации, инкрементальное обновление и загрузка синтакс-помощника выполняются
контейнерами **[INIT](INIT/README.md)**: после `start.bat` выполните `INIT\start.bat`, загрузите данные,
затем `INIT\stop.bat`. Базовый набор и MCP-серверы при этом не перезапускаются. Для больших конфигураций
загрузку лучше выполнять на машине с GPU.

Без веб-интерфейса — из командной строки контейнера loader
(подробнее — [INIT/loader/README.md](INIT/loader/README.md), раздел «Загрузка из командной строки»):

```bat
docker exec loader-1c python loader_cli.py /data/out_conf/<архив>.zip --incremental --yes
docker exec loader-1c python backfill_index.py /data/out_conf/<архив>.zip
```

`backfill_index.py` дополняет уже загруженный индекс (полный текст модулей, payload-индексы, `1c_meta`)
без пересчёта векторов. Изменение текста эмбеддинга процедур и `use_prompts: true` в
`embeddings/config*.json` (префиксы `query:` / `passage:` модели e5) вступают в силу только после
**полной переиндексации**.

---

## 🤖 Подключение к AI-агенту

Оба сервера работают по MCP **Streamable HTTP**:

| Сервер | URL |
|---|---|
| MCP 1C | `http://localhost:9000/mcp` |
| MCP SQL | `http://localhost:9001/mcp`|

**Claude Code**:

```bash
claude mcp add --transport http 1c-rag http://localhost:9000/mcp
```

```bash
claude mcp add --transport http --scope user mssql http://localhost:9001/mcp
```

**Cursor** — `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "1c-rag": { "url": "http://localhost:9000/mcp" },
    "mssql": { "url": "http://localhost:9001/mcp" }
  }
}
```

**Windsurf / Kilo Code / Cline / Continue** — сервер с типом `streamableHttp` (или `http`) и URL выше.
**n8n и собственные агенты** — MCP-клиент (например, *MCP Client Tool*) с теми же URL.

**Сервер для команды** — разверните стек на одной машине и укажите в клиентах
`http://<адрес-сервера>:9000/mcp`. MCP SQL и embedding-service привязаны к `127.0.0.1`; чтобы открыть их
по сети, измените `ports` в `docker-compose.yml`. Qdrant (`6333`) и MCP 1C (`9000`) слушают все интерфейсы —
закройте их файрволом, если сеть не доверенная.

**Правила для агента** — скопируйте [CLAUDE.template.md](CLAUDE.template.md) в корень своего проекта 1С как
`CLAUDE.md` (или в `.cursor/rules`) и поправьте разделы «Проект» и «SQL». Подробные правила
([1C_DEVELOPMENT_RULES.md](standards/1C_DEVELOPMENT_RULES.md) и стандарты команды) агент получает через
`get_dev_standards` и MCP-промпт `develop_1c`.

---

## 🔧 Инструменты (MCP Tools)

MCP 1C — 35 инструментов (эталон — `mcp/tests/snapshots/contract.json`); 5 из них — только когда загружена
соответствующая коллекция (SQL-объекты, структура хранения, справка). Фактический список сервера — `GET http://localhost:9000/`.
Параметры и ответы — [mcp/README.md](mcp/README.md).

### MCP 1C — метаданные

- **`diagnose_database`** - Состояние коллекций, статистика по объектам и модулям
- **`list_metadata_objects`** - Список объектов: сводка по типам или перечень объектов типа
- **`get_object_metadata`** - Полная структура объекта (реквизиты, ТЧ, измерения, ресурсы, индексирование)
- **`search_1c_objects`** - Семантический поиск объектов по описанию
- **`search_by_structure`** - Поиск по реквизитам/типам/ТЧ, в т.ч. по индексируемым полям (`indexed=True`)
- **`search_by_relationship`** - Поиск по связям (владельцы, основания, движения)
- **`find_object_references`** - Где используется объект: метаданные (в т.ч. реквизиты форм, поля и параметры СКД, подписки на события) + обращения в коде
- **`get_object_xml`** - Исходный XML объекта из выгрузки (первоисточник для проверки сводок), строки пронумерованы
- **`get_template_structure`** - Структура макета объекта: табличный документ (MXL) или СКД, и где макет используется в коде
- **`get_db_table`** - *(если загружена структура хранения базы, `1c_db_storage`)* Таблицы и колонки SQL, в которых хранится объект 1С, и расшифровка `_InfoRgNNN` / `_FldNNN`
- **`get_object_help`** - *(если загружена справка, `1c_help`)* Встроенная справка объекта или формы в markdown
- **`search_help`** - *(если загружена справка)* Поиск объектов по бизнес-описанию во встроенной справке

### MCP 1C — код

- **`search_1c_code`** - Семантический поиск в коде модулей
- **`search_code_text`** - Точный поиск по тексту кода всей конфигурации (замена Grep): подстрока, все слова или regex, с номерами строк; `scope="all|1c|sql"` — и по текстам SQL-объектов, если они загружены
- **`search_procedures_direct`** - Прямой поиск процедур
- **`search_1c_procedures`** - Поиск процедур и функций
- **`find_procedure_code`** - Код процедуры: точное имя, затем подстрока; `module_name` — если имя есть в нескольких модулях
- **`get_module_outline`** - Оглавление модуля: процедуры, сигнатуры, строки, Экспорт — без кода
- **`get_module_full_code`** - Код модуля целиком или частично (`procedures=[...]`, `from_line`/`to_line`); большой модуль — оглавление вместо кода
- **`list_object_modules`** - Список модулей объекта
- **`analyze_procedure_calls`** - Граф вызовов по всей конфигурации: кто вызывает (`callers`) / что вызывает (`callees`), глубина `depth`; для процедуры модуля формы — к какому событию, элементу или кнопке формы она привязана
- **`get_form_structure`** - Структура формы (управляемой и обычной): события, элементы с обработчиками, команды и кнопки, реквизиты, параметры, страницы, колонки табличных полей обычных форм, обработчики без процедуры в модуле, где форма открывается в коде, для чего она основная
- **`find_sql_usage`** - Где используются объекты SQL: в коде 1С (`exec [dbo].[X]`, `dbo.udf_X(...)`, таблицы, обёртки `SQL_PROC_WRAPPERS`) и — если загружены SQL-объекты — в других процедурах SQL
- **`get_sql_object_code`** - *(если загружены SQL-объекты базы, `1c_sql_objects`, [INIT/sql_loader](INIT/sql_loader/README.md))* Текст процедуры/представления/функции/триггера/таблицы с номерами строк и связями: что вызывает, читает, изменяет, кто использует, таблица и поля 1С, копии
- **`search_sql_objects`** - *(если загружены SQL-объекты)* Поиск объектов SQL по имени и смыслу
- **`find_similar_procedures`** - Поиск похожих процедур

Ответ любого инструмента ограничен `MAX_RESPONSE_CHARS` (40 000 символов): длиннее — обрезается с подсказкой,
как сузить запрос. Больше ~60 тыс. символов Claude Code не принимает («exceeds maximum allowed tokens»).

### MCP 1C — проверка кода и стандарты

- **`bslcheck_code`** - Проверка кода (текстом): BSL Language Server + проверки по стандартам
- **`bslcheck_analyze`** - То же для `.bsl` файла из `projects` (`/workspaces`), например `./projects/WMS/CommonModules/X/Ext/Module.bsl`; файл не изменяется
- **`bslcheck_format`** - Форматирование кода, результат возвращается текстом
- **`get_dev_standards`** - Стандарты разработки: [1C_DEVELOPMENT_RULES.md](standards/1C_DEVELOPMENT_RULES.md) + [standards/](standards/)
- MCP-ресурс `standards://<файл>` и MCP-промпт `develop_1c`
- **`get_format_spec`** - Спецификации XML-формата выгрузки 1С из [specs/](specs/1c-specs-index.md) (формы, СКД, макеты, роли, подсистемы…), ресурс `specs://<файл>`

### MCP 1C — синтакс-помощник

- **`bslsyntax_search_global_function`**, **`bslsyntax_search_method`**, **`bslsyntax_search_property`**, **`bslsyntax_get_details`**

### Файлы выгрузки для скилов (HTTP, мимо контекста модели)

Если скилу нужен сам файл (XML формы, `Form.bin`, роль, макет MXL, вся конфигурация для `load-config`),
он забирает его скриптом, а не через MCP-инструмент: содержимое не попадает в контекст модели.

| Маршрут | Что отдаёт |
|---|---|
| `GET /config/manifest?summary=1` | имя конфигурации и отпечаток (sha1 `ConfigDumpInfo.xml`) |
| `GET /config/manifest?object=Справочник.Номенклатура` | список файлов объекта (или `?prefix=Catalogs/Номенклатура`) |
| `GET /config/file/<путь>` | один файл как есть, например `/config/file/Catalogs/Адреса/Ext/ObjectModule.bsl` |
| `GET /config/zip?object=Справочник.Номенклатура` | ZIP объекта: папка + `<Имя>.xml` (`?path=...` — любая папка) |
| `GET /config/zip` | ZIP всей конфигурации (строится один раз на отпечаток, ~20 с; дальше — готовый файл) |

Пути в архивах — от корня выгрузки, поэтому распакованный кеш можно передавать скриптам как `-ConfigPath`:

```powershell
$cfg = powershell -NoProfile -File tools\config-fetch.ps1 -Object "Справочник.Номенклатура,Документ.Счет"
powershell -NoProfile -File tools\config-fetch.ps1 -Path "Catalogs/Адреса/Forms/ФормаСписка/Ext/Form.bin"
powershell -NoProfile -File tools\config-fetch.ps1 -All
```

Кеш — папка `cache\<Имя>` в корне проекта, из которого запущен скрипт (ближайшая вверх папка с `.git` или
`.claude`, иначе текущий каталог); очищается при смене отпечатка на сервере. В `cache\` скрипт кладёт
`.gitignore` с `*`, поэтому кеш не попадает в git. Другая папка — `-CacheRoot` или переменная `RAG_FILES_CACHE`.
Адрес сервера — `RAG_FILES_URL` (по умолчанию `http://localhost:9000`). Если сервер доступен из сети,
задайте `FILES_TOKEN` в `.env`: тогда `/config/...` требует заголовок `X-Files-Token`
(скрипт берёт его из `RAG_FILES_TOKEN`).

### MCP SQL

- **`query_sql(query, max_rows=200, check_only=false)`** - Выполнение T-SQL пакета целиком: `DECLARE`/`SET`
  переменных, временные таблицы `#t`, несколько запросов и результатов, пакеты через `GO`; результаты — CSV,
  первая строка ответа — `-- source: server X, database Y`. `check_only=true` — только компиляция (`SET NOEXEC ON`)
  без выполнения. Запись запрещена правами логина, транзакция вызова всегда откатывается
- **`list_tables(pattern, limit=200)`** - Таблицы и представления по маске имени с числом строк; без маски — только их количество

Подробнее — [mssql-mcp/README.md](mssql-mcp/README.md).

---

## 📖 Примеры использования

```
👤: Где используется справочник ВидыЦен?
🤖: find_object_references("Справочник", "ВидыЦен")
   Метаданные: РегистрСведений.ЦеныНоменклатуры — Измерение ВидЦены, ...
   Код: Документ.УстановкаЦен / МодульОбъекта: ОбработкаПроверкиЗаполнения, ...
```

```
👤: Проанализируй количество проиндексированных полей в регистрах сведений, выведи топ 5
🤖: search_by_structure(object_type="РегистрСведений", indexed=True, limit=5)
```

Агент вызывает `bslcheck_code` с написанным кодом, получает замечания построчно, сам исправляет код и
повторяет проверку.

---

## 🐛 Решение проблем

```bash
curl http://localhost:9000/health                       # MCP 1C: Qdrant, эмбеддинги, коллекции
curl http://localhost:6333/collections                  # Qdrant
curl http://localhost:5000/health                       # Embedding Service (device: cpu / cuda)
docker inspect --format "{{.State.Health.Status}}" mssql-mcp
docker compose logs -f mcp-server
```

- **`/health` показывает `embedding_service: ERROR`** — embedding-service ещё загружает модель
  (первый запуск без кэша `embeddings/models/` скачивает ~2 GB).
- **Поиск возвращает нерелевантные результаты / ошибку размерности** — модель в `embeddings/config.json`
  не совпадает с моделью, которой загружались данные. `embeddings/config.json` и `embeddings/config.gpu.json`
  должны указывать одну и ту же модель.
- **`could not select device driver "nvidia"`** — GPU найден, но не установлен NVIDIA Container Toolkit
  (на Windows — Docker Desktop с WSL2 и свежий драйвер). Запустите без GPU: `docker compose up -d --build`.
- **Ошибка сборки mcp-server (BSL Language Server)** — задайте `BSL_VERSION` в `.env` или положите jar в
  `mcp/bsl_syntax_check/`.
- **MCP SQL** — см. раздел Troubleshooting в [mssql-mcp/README.md](mssql-mcp/README.md).
- **`network mcp-1c-network has active endpoints`** при `docker compose down` вручную — сначала остановите
  INIT (`INIT\stop.bat`); `stop.bat` делает это сам.

---

## 🧠 Модели эмбеддингов

Модель задаётся в [embeddings/config.json](embeddings/config.json) и [embeddings/config.gpu.json](embeddings/config.gpu.json)
(`model.name`, держите одинаковой) или переменными в `.env` (`EMBEDDING_BACKEND`, `EMBEDDING_MODEL`,
`OPENAI_BASE_URL`, `OPENAI_API_KEY`). После смены модели нужна полная перезагрузка данных через INIT.


| Модель | Backend | Размерность | Комментарий |
|---|---|---|---|
| `intfloat/multilingual-e5-large` | sentence_transformers | 1024 | По умолчанию |
| `Qwen/Qwen3-Embedding-0.6B` | sentence_transformers | 1024 | Лучше E5 при том же размере |
| `Qwen/Qwen3-Embedding-4B` / `8B` | sentence_transformers | 2560 / 4096 | Для запросов на CPU медленно |
| `text-embedding-3-small` / `large` | openai | 1536 / 3072 | Платно, без GPU |
| модель Ollama / LM Studio / vLLM | openai | — | `OPENAI_BASE_URL=http://host.docker.internal:11434/v1` |

Код и запросы уходят во внешний API только при `backend: openai` с внешним `OPENAI_BASE_URL`.

---

## ❓ FAQ

**Нужны ли loader/parser/syntax_loader для работы MCP?** Нет. Они только записывают данные в Qdrant и
лежат в [INIT/](INIT/README.md) и запускаются только на время загрузки. Для работы нужны Qdrant с данными
и embedding-service (векторизация запросов).

**Нужен ли GPU?** Нет. GPU ускоряет только массовую загрузку через INIT (полная загрузка ERP на CPU
занимает ночь); один поисковый запрос на CPU векторизуется за доли секунды. При наличии NVIDIA GPU
`start.bat` сам собирает GPU-образ (`embeddings/Dockerfile.gpu`).

**Как перенести на другую машину?** Скопируйте этот проект вместе с `qdrant_storage/` (и `embeddings/models/`,
чтобы не скачивать модель), заполните `mssql-mcp/.env` и выполните `start.bat`.

**Как обновить данные после изменения конфигурации?** Инкрементальная загрузка через INIT — обновляются
только изменившиеся объекты и модули (около 10 минут на GPU).
