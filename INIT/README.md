# 🛠️ INIT — загрузка и обновление данных MCP 1C

Контейнеры для подготовки и загрузки данных в Qdrant: разбор конфигурации 1С (**parser**),
загрузка конфигурации (**loader**), синтакс-помощника (**syntax-loader**) и — по желанию — SQL-объектов базы
и структуры хранения базы 1С (**sql-loader**).

Они поднимаются **поверх базового набора** MCP-1C (`..\start.bat`) и используют его
**Qdrant** и **Embedding Service** — своих экземпляров не запускают. После загрузки контейнеры INIT
останавливаются, базовый набор и MCP-серверы продолжают работать.

**Требуется только Docker** (Docker Desktop на Windows). 

---

## 🏗️ Как это связано

```
MCP-1C/ (базовый набор, ..\start.bat)          MCP-1C/INIT/ (этот каталог, INIT\start.bat)
────────────────────────────────────           ───────────────────────────────────────────
qdrant-1c          127.0.0.1:6333  ◄─── запись ── loader          :8501
embedding-service  127.0.0.1:5000  ◄─ векторы ─── syntax-loader   :8502
                                                  sql-loader      :8503  (in_sql → out_sql, опционально)
  CPU: ../embeddings/Dockerfile                   parser          :8504  (CONFIG_ROOT → out_conf)
  GPU: ../embeddings/Dockerfile.gpu (при NVIDIA GPU)
mcp-server-1c :9000, mssql-mcp :9001
                 └──────────── общая сеть mcp-1c-network ───────────┘
```

- **CPU или GPU** выбирает `..\start.bat`: при найденной NVIDIA GPU (`nvidia-smi`) embedding-service
  собирается из `../embeddings/Dockerfile.gpu` (FP16, CUDA), иначе — из `../embeddings/Dockerfile` (CPU). Для массовой
  загрузки большой конфигурации запускайте базовый набор на машине с GPU.
- **parser** не зависит от Qdrant и эмбеддингов. Если базовый набор не запущен, `start.bat` поднимает
  только его — разбор можно сделать заранее.
- Данные попадают в `../qdrant_storage/`.

---

## 📂 Структура

| Каталог / файл | Назначение |
|---|---|
| [parser/](parser/) | Разбор выгрузки конфигурации и объединение с расширениями (Streamlit UI, контейнер `parser-1c`). Входные выгрузки — папка `CONFIG_ROOT`, по умолчанию `../projects/` (общая с MCP-сервером, см. ниже), результат — `parser/out_conf/`. Код встроен в образ — после правок `.py` нужна пересборка. 📖 [README](parser/README.md) |
| [loader/](loader/) | Загрузка конфигурации в Qdrant (коллекции `1c_objects_meta`, `1c_modules_full`, `1c_code_chunks`, `1c_procedures`, а также `1c_meta` — сведения о загруженной конфигурации и `1c_help` — встроенная справка). Код монтируется томом. 📖 [README](loader/README.md) |
| [syntax_loader/](syntax_loader/) | Загрузка синтакс-помощника (`1c_syntax_help`), готовый `structure.json` в комплекте. Код монтируется томом. 📖 [README](syntax_loader/README.md) |
| [sql_loader/](sql_loader/) | **Опционально.** Тексты процедур, представлений, функций, триггеров и структура таблиц MS SQL (`1c_sql_objects`) — для баз с собственным SQL. Скрипты выгружаются вручную в `sql_loader/in_sql/<Набор>`. Там же — структура хранения базы 1С (`storage.json` → алиас `1c_db_storage`). Код монтируется томом. 📖 [README](sql_loader/README.md) |
| `docker-compose.yml` | parser, loader, syntax-loader, sql-loader (сеть `mcp-1c-network` — внешняя, из базового набора) |
| `.env` | Локальные настройки compose для INIT (не в git): `CONFIG_ROOT`, `SQL_PROC_WRAPPERS` — см. «Настройки» |
| `start.bat` / `stop.bat` (`start.sh` / `stop.sh`) | Запуск / остановка контейнеров INIT |

### Настройки (`INIT/.env`)

Compose читает `.env` из папки, где запущен, — корневой `..\.env` сюда **не попадает**, поэтому нужные
значения задаются в `INIT/.env` (или переменными окружения):

| Переменная | Назначение |
|---|---|
| `CONFIG_ROOT` | Папка выгрузок конфигурации для парсера (в контейнере `/data/in_conf`). Абсолютный путь или относительно `INIT`; укажите ту же папку, что и в корневом `.env` для MCP. `start.bat` / `start.sh` берут её из окружения, иначе из `INIT/.env`; если не задана — `../projects`, а при её отсутствии — `parser/in_conf`. Если заданной папки нет, скрипт выводит предупреждение. **`docker compose up` напрямую без `CONFIG_ROOT` монтирует `./parser/in_conf`.** |
| `SQL_PROC_WRAPPERS` | Процедуры 1С, вызывающие хранимую процедуру SQL по имени из первого параметра-строки (через запятую), например `ВыполнитьПроцедуруSQL,ИнициализироватьВызовПроцедуры`. Нужна парсеру; **должна совпадать** с `SQL_PROC_WRAPPERS` в корневом `.env` (MCP). |

---

## 🚀 Порядок работы

### 1. Запустите базовый набор

```bash
..\start.bat
```

Поднимает Qdrant, Embedding Service (CPU/GPU), MCP 1C, MCP SQL и создаёт сеть `mcp-1c-network`.

### 2. Запустите контейнеры INIT

```bash
start.bat
```

Скрипт проверяет, что `qdrant-1c` и `embedding-service` запущены, и показывает образ embedding-service
(`embedding-service-cpu` или `embedding-service-gpu`).

Ручной запуск:

```bash
docker compose up -d --build           # всё
docker compose up -d --build parser    # только parser
```

При ручном запуске `CONFIG_ROOT` берётся из окружения или `INIT/.env`; если её нет — монтируется
`./parser/in_conf`, а не `../projects`.

| Сервис | Адрес |
|---|---|
| Parser | http://localhost:8504 |
| Loader | http://localhost:8501 |
| Syntax Loader | http://localhost:8502 |
| SQL Loader (опционально) | http://localhost:8503 |
| Embedding Service (базовый) | http://localhost:5000 |
| Qdrant (базовый) | http://localhost:6333/dashboard |

### 3. Разбор конфигурации (parser)

1. Выгрузите конфигурацию (и расширения) в файлы: Конфигуратор → «Выгрузить конфигурацию в файлы».
2. Распакуйте выгрузку в `../projects/<Имя>/` (расширения — туда же, отдельными папками).
   Это единая папка выгрузок: её же MCP-сервер отдаёт скилам (`/config/...`). В контейнере парсера это
   `/data/in_conf` (только чтение); в UI выгрузка видна как «📁 <Имя>», новые папки появляются без перезапуска.
   ZIP-архивы в этой папке тоже работают. Другая папка — `CONFIG_ROOT` в `INIT/.env` и в корневом `.env`
   (см. «Настройки» выше и [README](../README.md#настройка)).
3. Откройте http://localhost:8504, выберите основную конфигурацию и расширения, нажмите «Начать парсинг».
4. Результат — в `parser/out_conf/parsed_<имя>/` (в контейнере `/data/out_conf`).

> Утилиты парсера (`parse_1c_conf.py`, `merge_config_with_extension.py`, `check_annotations.py`)
> запускаются внутри контейнера: `docker exec -it parser-1c python check_annotations.py`.

### 4. Загрузка конфигурации (loader)

1. Откройте http://localhost:8501.
2. Загрузите `merged.zip` из `parser/out_conf/parsed_<имя>/`
   (без расширений — `conf_<имя>.zip`; если нет `merged.zip`, заархивируйте папку `merged/`).
3. Нажмите «🚀 Запустить загрузку».

Для **дополнения/обновления** используйте инкрементальный режим: обновляются только объекты и модули
с изменившимся SHA256, удалённые — удаляются.

### 5. Загрузка синтакс-помощника (syntax-loader)

Нужна один раз (и после смены модели эмбеддингов): http://localhost:8502 → выберите
`syntax_loader/structure.json` → «🚀 Начать загрузку».

`structure.json` для другой версии платформы собирается без Python в образе syntax-loader
(путь к `bin` платформы замените на свой; образ появляется после первого `start.bat`, команда — для cmd):

```bash
docker run --rm -v "C:/Program Files/1cv8/8.3.27.2214/bin:/hbk:ro" -v "%cd%/syntax_loader:/app" syntax-loader-1c sh -c "7z x /hbk/shcntx_ru.hbk -o/tmp/shcntx -y >/dev/null; python parse_structure.py /tmp/shcntx --output /app/structure.json"
```

### 6. SQL-объекты базы (sql-loader, по желанию)

Только для баз с собственными процедурами/представлениями SQL. Скрипты выгружаются **вручную** (SSMS → Generate
Scripts → «один файл на объект» или `sql_loader/export_sql_modules.ps1`) в `sql_loader/in_sql/WMS`, затем:

```bash
docker compose run --rm sql-loader python parse_sql.py in_sql/WMS --name WMS
```

и http://localhost:8503 → набор `WMS` → «Загрузить» (коллекция перезаписывается целиком). После первой загрузки
перезапустите MCP-сервер (`docker restart mcp-server-1c`).

**Структура хранения базы 1С** (таблицы и колонки объектов 1С, нужна и базе без собственного SQL): обработкой
`sql_loader/ПолучениеСтруктуриБДВФайл.epf` выгрузите `storage.json` в `sql_loader/in_sql/<Набор>/`, затем
http://localhost:8503 → вкладка «Структура хранения» или

```bash
docker compose run --rm sql-loader python load_storage.py in_sql/WMS/storage.json
```

Коллекция пишется заново и подключается алиасом `1c_db_storage`. Обновляйте её после каждого обновления
конфигурации; после первой загрузки перезапустите MCP-сервер (`STORAGE_INDEX=auto`).
Подробно — [sql_loader/README.md](sql_loader/README.md).

### 7. Остановите контейнеры INIT

```bash
stop.bat
```

Базовый набор (Qdrant, Embedding Service, MCP 1C, MCP SQL) продолжает работать. `..\stop.bat`
останавливает всё, включая INIT.

---

## ⚠️ Важно

- **Модель эмбеддингов** задаётся в `../embeddings/config.json` (CPU) и `../embeddings/config.gpu.json` (GPU) —
  держите её одинаковой. После смены модели нужна **полная** загрузка конфигурации и повторная загрузка
  синтакс-помощника.
- Ориентировочное время полной (первоначальной) загрузки: УТ на RTX 3060 Ti — 2-3 часа, ERP + 2 расширения — около
  4 часов; Без GPU полная загрузка ERP занимает 10-12 часов. Инкрементальное обновление — 10-30 минут.
- Во время загрузки не перезапускайте базовый набор. Если embedding-service всё же перезапустился,
  Loader подождёт его готовности (до 10 минут, `EMBEDDING_SERVICE_WAIT_SECONDS`) и продолжит. После таймаута
  запроса Loader ждёт, пока сервис досчитает очередь (до 1 часа, `EMBEDDING_QUEUE_WAIT_SECONDS`), и повторяет батч.
- Переключение CPU ↔ GPU: остановите INIT, выполните `..\stop.bat` и `..\start.bat` на нужной машине.

## 🐛 Проверка

```bash
docker compose ps
curl http://localhost:8504/_stcore/health  # parser
curl http://localhost:5000/health          # embedding-service (поле device: cpu / cuda)
curl http://localhost:6333/collections     # коллекции Qdrant
docker compose logs -f loader
```

- `network mcp-1c-network declared as external, but could not be found` — не запущен базовый набор (`..\start.bat`).
- Loader пишет об ошибке подключения к `embedding-service` — базовый набор запущен не полностью или
  embedding-service ещё загружает модель (`docker logs embedding-service`).
