# -*- coding: utf-8 -*-
"""Збирає тестовий індекс (етап 3) зі синтетичної вивантаження mcp/tests/fixtures справжнім конвеєром INIT.

    python mcp/tests/fixtures/build_fixture.py [--force]

Запускається на ХОСТІ звичайним python (лише стандартна бібліотека), сам викликає docker:
  1. parser-1c      parse_1c_conf.py   fixtures/conf/TestConf -> cache/stage3_build/parsed
  2. loader-1c      loader_cli.py      повне завантаження -> test_1c_objects_meta, test_1c_modules_full,
                                       test_1c_code_chunks, test_1c_procedures, test_1c_meta, test_1c_help
  3. sql-loader-1c  parse_sql.py + load_sql.py -> test_1c_sql_objects;
                    load_storage.py fixtures/sql/storage.json -> аліас test_1c_db_storage
Код INIT монтується з репозиторію (тобто перевіряється поточний код, а не той, що запечений в образі);
проміжні файли - у cache/stage3_build (cache/ - у .gitignore).

БЕЗПЕКА: справжній індекс WMS лежить у тому ж Qdrant. Перед кожним запуском завантажувача перевіряється,
що КОЖНА колекція, яку він пише, починається з "test_"; після збирання - що кількість точок у всіх
не-тестових колекціях не змінилася (інакше - помилка).

Повторний запуск без змін нічого не робить: хеш фікстур (файли conf/ і sql/, сам скрипт, код INIT parser/loader/
sql_loader) зберігається в payload службової точки test_1c_meta (поле fixture_hash) і в cache/stage3_build/
fixture.hash; збирання пропускається, якщо хеш збігся і всі тестові колекції існують і не порожні.
--force - зібрати заново.

Потрібно: запущений базовий набір (qdrant-1c, embedding-service у мережі mcp-1c-network), зібрані образи
parser-1c, loader-1c, sql-loader-1c (INIT\\start.bat або docker compose -f INIT/docker-compose.yml build).
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).resolve().parent
CONF_NAME = "TestConf"
CONF_DIR = FIXTURES / "conf" / CONF_NAME
SQL_DIR = FIXTURES / "sql"
BUILD = REPO / "cache" / "stage3_build"
HASH_FILE = BUILD / "fixture.hash"

QDRANT_URL = os.environ.get("QDRANT_URL", "http://localhost:6333")
NETWORK = "mcp-1c-network"
# Обгортка виклику SQL-процедур за іменем у коді фікстури (те саме значення ставить integration_base.py)
SQL_PROC_WRAPPERS = "ВыполнитьПроцедуруSQL"
SQL_SET = "TestStockDB"

# Усі колекції, які пишуть завантажувачі (getenv COLLECTION_* у INIT/loader, INIT/sql_loader)
COLLECTIONS = {
    "COLLECTION_OBJECTS": "test_1c_objects_meta",
    "COLLECTION_MODULES": "test_1c_modules_full",
    "COLLECTION_CHUNKS": "test_1c_code_chunks",
    "COLLECTION_PROCEDURES": "test_1c_procedures",
    "COLLECTION_META": "test_1c_meta",
    "COLLECTION_HELP": "test_1c_help",
    "COLLECTION_SQL": "test_1c_sql_objects",
    "COLLECTION_STORAGE": "test_1c_db_storage",
}
COMMON_ENV = {"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "QDRANT_HOST": "qdrant-1c", "QDRANT_PORT": "6333",
              "EMBEDDING_SERVICE_URL": "http://embedding-service:5000", "EMBEDDING_BATCH_SIZE": "50"}
LOADER_ENV = {**COMMON_ENV, "CHUNK_SIZE": "1000", "MIN_LINES_FOR_CHUNKING": "800", "ROW_BATCH_SIZE": "100",
              "SQL_PROC_WRAPPERS": SQL_PROC_WRAPPERS}
SQL_ENV = {**COMMON_ENV, "STORAGE_MATCH_MIN": "0.9", "STORAGE_KEEP_PREVIOUS": "1", "OUT_SQL_DIR": "/out/sql_out"}
BUILD_VERSION = "1"


class BuildError(Exception):
    pass


# ---------------------------------------------------------------------------------------------- безпека
def assert_test_collections(env: dict) -> None:
    """Кожна COLLECTION_* у середовищі завантажувача має починатися з test_ - інакше зупинка до запуску."""
    bad = {k: v for k, v in env.items() if k.startswith("COLLECTION") and not str(v).startswith("test_")}
    if bad:
        raise BuildError(f"ЗУПИНЕНО: завантажувач писав би в не-тестові колекції {bad}")
    missing = [k for k in COLLECTIONS if k not in env]
    if missing:
        raise BuildError(f"ЗУПИНЕНО: не задано {missing} - завантажувач узяв би типові (справжні) колекції")


# ---------------------------------------------------------------------------------------------- Qdrant REST
def qdrant(method: str, path: str, body=None, timeout=30):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(QDRANT_URL + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def all_collections() -> list:
    return sorted(c["name"] for c in qdrant("GET", "/collections")["result"]["collections"])


def points_count(name: str):
    info = qdrant("GET", f"/collections/{name}")
    return None if info is None else info["result"].get("points_count")


def real_counts() -> dict:
    """Кількість точок у всіх НЕ тестових колекціях (контроль, що збирання їх не зачепило)."""
    return {c: points_count(c) for c in all_collections() if not c.startswith("test_")}


def test_counts() -> dict:
    return {v: points_count(v) for v in COLLECTIONS.values()}


def stored_hash():
    res = qdrant("POST", f"/collections/{COLLECTIONS['COLLECTION_META']}/points",
                 {"ids": [1], "with_payload": ["fixture_hash"]})
    pts = (res or {}).get("result") or []
    return (pts[0].get("payload") or {}).get("fixture_hash") if pts else None


def save_hash(value: str) -> None:
    meta = COLLECTIONS["COLLECTION_META"]
    assert meta.startswith("test_")
    qdrant("POST", f"/collections/{meta}/points/payload?wait=true",
           {"payload": {"fixture_hash": value}, "points": [1]})
    HASH_FILE.write_text(value, encoding="utf-8")


# ---------------------------------------------------------------------------------------------- хеш
def fixture_hash() -> str:
    """Вміст фікстур і коду конвеєра (переводи рядків нормалізуються - хеш не залежить від autocrlf)."""
    files = [p for p in sorted(CONF_DIR.rglob("*")) + sorted(SQL_DIR.rglob("*")) if p.is_file()]
    files.append(Path(__file__).resolve())
    for sub in ("parser", "loader", "sql_loader", "sql_loader/parsers"):
        files += sorted((REPO / "INIT" / sub).glob("*.py"))
    h = hashlib.sha256(f"v{BUILD_VERSION}|{SQL_PROC_WRAPPERS}".encode("utf-8"))
    for p in files:
        rel = p.relative_to(REPO).as_posix() if p.is_relative_to(REPO) else p.name
        h.update(rel.encode("utf-8") + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


# ---------------------------------------------------------------------------------------------- docker
def docker_run(image: str, args: list, env: dict, mounts: list, log_name: str, network=True, workdir="/app") -> None:
    cmd = ["docker", "run", "--rm"]
    if network:
        cmd += ["--network", NETWORK]
    for k, v in env.items():
        cmd += ["-e", f"{k}={v}"]
    for host, cont in mounts:
        cmd += ["-v", f"{Path(host).as_posix()}:{cont}"]
    cmd += ["-w", workdir, image] + args
    log = BUILD / f"{log_name}.log"
    started = time.time()
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = proc.stdout.decode("utf-8", errors="replace")
    log.write_text(out, encoding="utf-8")
    took = time.time() - started
    if proc.returncode != 0:
        tail = "\n".join(out.splitlines()[-30:])
        raise BuildError(f"{log_name}: код {proc.returncode} за {took:.0f} с (журнал {log})\n{tail}")
    print(f"  {log_name}: {took:.0f} с (журнал {log.relative_to(REPO)})", flush=True)


def run_parser() -> Path:
    out = BUILD / "parsed"
    if out.exists():
        shutil.rmtree(out)
    docker_run("parser-1c:latest", ["python", "parse_1c_conf.py", f"/fixture/{CONF_NAME}", "/out/parsed"],
               {"PYTHONIOENCODING": "utf-8", "SQL_PROC_WRAPPERS": SQL_PROC_WRAPPERS},
               [(REPO / "INIT/parser", "/app:ro"), (FIXTURES / "conf", "/fixture:ro"), (BUILD, "/out")],
               "1_parser", network=False)
    if not (out / "objects.csv").exists():
        raise BuildError(f"Парсер не створив {out / 'objects.csv'}")
    return out


def run_loader() -> None:
    env = {**LOADER_ENV, **{k: v for k, v in COLLECTIONS.items() if k in (
        "COLLECTION_OBJECTS", "COLLECTION_MODULES", "COLLECTION_CHUNKS", "COLLECTION_PROCEDURES",
        "COLLECTION_META", "COLLECTION_HELP")}}
    # Завантажувач не знає SQL/STORAGE, але перевірка вимагає повний набір - передаємо й ці (не використовуються)
    env.update({k: COLLECTIONS[k] for k in ("COLLECTION_SQL", "COLLECTION_STORAGE")})
    assert_test_collections(env)
    work = BUILD / "loader_work"  # temp_extracted/ і checkpoint завантажувача - тут, а не в INIT/loader
    work.mkdir(parents=True, exist_ok=True)
    docker_run("loader-1c:latest", ["python", "/app/loader_cli.py", "/out/parsed", "--yes"], env,
               [(REPO / "INIT/loader", "/app:ro"), (BUILD, "/out"), (work, "/work")], "2_loader", workdir="/work")


def run_sql_loader() -> None:
    env = {**SQL_ENV, **COLLECTIONS}
    assert_test_collections(env)
    mounts = [(REPO / "INIT/sql_loader", "/app:ro"), (SQL_DIR, "/fixture:ro"), (BUILD, "/out")]
    docker_run("sql-loader-1c:latest", ["python", "/app/parse_sql.py", "/fixture/scripts", "--name", SQL_SET,
                                        "--out-root", "/out/sql_out"], env, mounts, "3_parse_sql", network=False,
               workdir="/out")
    docker_run("sql-loader-1c:latest", ["python", "/app/load_sql.py", f"/out/sql_out/{SQL_SET}/sql_structure.json"],
               env, mounts, "4_load_sql", workdir="/out")
    docker_run("sql-loader-1c:latest", ["python", "/app/load_storage.py", "/fixture/storage.json"], env, mounts,
               "5_load_storage", workdir="/out")


# ---------------------------------------------------------------------------------------------- main
def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="зібрати заново, навіть якщо хеш не змінився")
    args = ap.parse_args()

    started = time.time()
    assert_test_collections(COLLECTIONS)
    try:
        qdrant("GET", "/collections")
    except Exception as e:
        print(f"❌ Qdrant недоступний ({QDRANT_URL}): {e}. Запустіть базовий набір (start.bat).")
        return 2

    current = fixture_hash()
    counts = test_counts()
    if not args.force and all(counts.values()) and stored_hash() == current:
        print(f"✅ Тестовий індекс актуальний (хеш {current[:12]}), збирання пропущено за {time.time() - started:.1f} с")
        for k, v in counts.items():
            print(f"  {k}: {v}")
        return 0

    BUILD.mkdir(parents=True, exist_ok=True)
    before = real_counts()
    print(f"Збирання тестового індексу (хеш {current[:12]}); справжні колекції: "
          + ", ".join(f"{k}={v}" for k, v in before.items()), flush=True)
    error = None
    try:
        run_parser()
        run_loader()
        run_sql_loader()
    except BuildError as e:
        error = e
    after = real_counts()
    changed = {k: (before.get(k), after.get(k)) for k in set(before) | set(after) if before.get(k) != after.get(k)}
    if changed:
        print(f"❌❌ НЕ ТЕСТОВІ КОЛЕКЦІЇ ЗМІНИЛИСЯ: {changed}")
        return 3
    if error:
        print(f"❌ {error}")
        return 1

    counts = test_counts()
    empty = [k for k, v in counts.items() if not v]
    if empty:
        print(f"❌ Порожні або відсутні тестові колекції: {empty}")
        return 1
    save_hash(current)
    print(f"✅ Зібрано за {time.time() - started:.0f} с; справжні колекції не змінилися")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
