"""Загрузка разобранной конфигурации в Qdrant из командной строки (без Streamlit UI) - этап F1 (упрощённо).

    python loader_cli.py <архив или папка парсера> [--incremental] [--yes] [--sync-payload] [--resume]

  --incremental   обновить только изменённые объекты/модули (по content_hash); без флага - полная перезагрузка
  --yes           подтвердить обновление; без него инкрементальный режим только показывает статистику изменений
  --sync-payload  перед загрузкой обновить payload модулей и процедур, у которых не изменились код и границы
                  процедур (calls_to, sql_calls, параметры) - без пересчёта векторов; их content_hash
                  приводится к новому, и загрузчик их пропускает
  --resume        продолжить с checkpoint прерванной загрузки
  --help-only     только встроенная справка (help.json -> 1c_help, этап 5Б): объекты, модули и процедуры
                  не затрагиваются; страницы обновляются по хешу. При полной и инкрементальной загрузке
                  справка обновляется автоматически

Streamlit подменяется заглушкой: сообщения loader.py печатаются в консоль, кнопка «Продолжить обновление»
нажимается флагом --yes. Логика загрузки - та же функция process_uploaded_data, что в UI.
"""
import argparse
import json
import shutil
import sys
import tempfile
import time
import types
import zipfile
from pathlib import Path


class StopRun(Exception):
    pass


class RerunRun(Exception):
    pass


class _SessionState(dict):
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k)

    def __setattr__(self, k, v):
        self[k] = v

    def __delattr__(self, k):
        self.pop(k, None)


class _Widget:
    """Заглушка любого элемента Streamlit: контекстный менеджер, вызывается, имеет любые атрибуты."""

    def __init__(self, st):
        self._st = st

    def __call__(self, *a, **k):
        return self

    def __getattr__(self, name):
        return getattr(self._st, name)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeStreamlit(types.ModuleType):
    def __init__(self, press_keys):
        super().__init__("streamlit")
        self.session_state = _SessionState()
        self._press = set(press_keys)
        self._last_progress = 0.0
        self.errors = 0  # A6: st.error за запуск - код выхода 1

    # сообщения
    def _say(self, prefix, *a, **k):
        text = " ".join(str(x) for x in a if not hasattr(x, "shape"))
        if text.strip():
            print(f"{prefix}{text.strip()}", flush=True)
        return _Widget(self)

    def info(self, *a, **k): return self._say("", *a)
    def success(self, *a, **k): return self._say("", *a)
    def warning(self, *a, **k): return self._say("WARN ", *a)
    def error(self, *a, **k):
        self.errors += 1
        return self._say("ERROR ", *a)
    def write(self, *a, **k): return self._say("", *a)
    def markdown(self, *a, **k): return self._say("", *a)
    def text(self, *a, **k): return self._say("  ", *a)
    def caption(self, *a, **k): return _Widget(self)

    def metric(self, label, value, *a, **k):
        print(f"  {label}: {value}", flush=True)

    def progress(self, value=0, text=None, *a, **k):
        try:
            v = float(value)
            v = v / 100 if v > 1 else v
        except (TypeError, ValueError):
            v = 0
        if v - self._last_progress >= 0.1 or v >= 1 or v < self._last_progress:
            print(f"  … {v:.0%} {text or ''}", flush=True)
            self._last_progress = v
        return _Widget(self)

    # раскладка
    def columns(self, spec, *a, **k):
        n = spec if isinstance(spec, int) else len(spec)
        return [_Widget(self) for _ in range(n)]

    def tabs(self, labels, *a, **k):
        return [_Widget(self) for _ in labels]

    def expander(self, *a, **k): return _Widget(self)
    def container(self, *a, **k): return _Widget(self)
    def empty(self, *a, **k): return _Widget(self)
    def spinner(self, *a, **k): return _Widget(self)
    def status(self, *a, **k): return _Widget(self)

    @property
    def sidebar(self):
        return _Widget(self)

    # управление
    def button(self, label="", key=None, *a, **k):
        return key in self._press

    # поля ввода - значения по умолчанию (фильтры отчёта об изменениях: без них - pandas падает на _Widget)
    def multiselect(self, label="", options=(), default=None, *a, **k):
        return list(default or [])

    def text_input(self, label="", value="", *a, **k):
        return value or ""

    def checkbox(self, label="", value=False, *a, **k):
        return value

    def stop(self):
        raise StopRun()

    def rerun(self):
        raise RerunRun()

    def cache_data(self, *a, **k):
        return a[0] if a and callable(a[0]) else (lambda f: f)

    cache_resource = cache_data

    def __getattr__(self, name):
        return lambda *a, **k: _Widget(self)


def _module_payload_items(items, kind, lines):
    from rag_extras import procedure_comment
    return [{"name": p["name"], "type": kind, "signature": f"{p['name']}({', '.join(p.get('params_decl') or p.get('params', []))})",
             "is_export": p.get("is_export", False), "params": p.get("params", []),
             "start_line": p["start_line"], "end_line": p["end_line"],
             "calls_to": p.get("calls_to", []), "sql_calls": p.get("sql_calls", []),
             "comments": procedure_comment(lines, p["start_line"])}
            for p in items]


def _extract_root(zip_path: Path, dest: Path) -> Path:
    """A9: распаковать архив парсера в dest и вернуть папку с objects.csv (корень или вложенная папка) -
    как ищет её process_uploaded_data."""
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest)
    if (dest / "objects.csv").exists():
        return dest
    inner = [d for d in dest.iterdir() if d.is_dir() and (d / "objects.csv").exists()]
    if inner:
        return inner[0]
    raise SystemExit(f"ERROR в архиве {zip_path} нет objects.csv")


def sync_payload(loader, parsed_dir: Path) -> None:
    """Payload без пересчёта векторов для модулей, у которых не изменились код и границы процедур."""
    from qdrant_client.models import SetPayloadOperation, SetPayload
    client = loader.QdrantClient(host=loader.QDRANT_HOST, port=loader.QDRANT_PORT, timeout=300)
    modules = json.loads((parsed_dir / "modules_metadata.json").read_text(encoding="utf-8"))
    by_id = {}
    for m in modules:
        module_name = Path(m["file_path"]).stem
        key = f"{m['object_type']}.{m['object_name']}.{module_name}"
        by_id[loader.generate_deterministic_id(key)] = (key, module_name, m)
    ids = list(by_id)
    stored = {}
    for i in range(0, len(ids), 200):
        for pt in client.retrieve(loader.COLLECTION_MODULES, ids=ids[i:i + 200], with_payload=[
                "code", "procedures", "functions", "content_hash"]):
            stored[pt.id] = pt.payload or {}

    ops_modules, ops_procs = [], []
    stats = {"synced": 0, "hash_fixed": 0, "new": 0, "code_changed": 0, "bounds_changed": 0}
    for mid, (key, module_name, m) in by_id.items():
        old = stored.get(mid)
        if old is None:
            stats["new"] += 1
            continue
        code = (parsed_dir / m["file_path"]).read_text(encoding="utf-8-sig")
        if old.get("code") != code:
            stats["code_changed"] += 1
            continue
        old_bounds = sorted((p.get("name"), p.get("start_line"), p.get("end_line"))
                            for p in (old.get("procedures") or []) + (old.get("functions") or []))
        new_items = m.get("procedures", []) + m.get("functions", [])
        if old_bounds != sorted((p["name"], p["start_line"], p["end_line"]) for p in new_items):
            stats["bounds_changed"] += 1
            continue
        parsed = {"procedures": [{**p, "type": "Процедура"} for p in m.get("procedures", [])],
                  "functions": [{**p, "type": "Функция"} for p in m.get("functions", [])]}
        new_hash = loader.calculate_module_hash({"code": code, "parsed": parsed})
        if new_hash != old.get("content_hash"):
            stats["hash_fixed"] += 1
        stats["synced"] += 1
        lines = code.split("\n")
        procs = _module_payload_items(m.get("procedures", []), "Процедура", lines)
        funcs = _module_payload_items(m.get("functions", []), "Функция", lines)
        ops_modules.append(SetPayloadOperation(set_payload=SetPayload(points=[mid], payload={
            "procedures": procs, "functions": funcs, "content_hash": new_hash,
            "export_methods": [p["name"] for p in procs + funcs if p["is_export"]]})))
        for p in procs + funcs:
            pid = loader.generate_deterministic_id(f"{key}.{p['name']}")
            ops_procs.append(SetPayloadOperation(set_payload=SetPayload(points=[pid], payload={
                "calls_to": p["calls_to"], "sql_calls": p["sql_calls"], "params": p["params"],
                "is_export": p["is_export"], "signature": p["signature"], "comments": p["comments"]})))

    for coll, ops in ((loader.COLLECTION_MODULES, ops_modules), (loader.COLLECTION_PROCEDURES, ops_procs)):
        for i in range(0, len(ops), 200):
            client.batch_update_points(coll, update_operations=ops[i:i + 200], wait=True)
    print(f"sync-payload: модулей обновлено {stats['synced']} (хеш приведён у {stats['hash_fixed']}), "
          f"процедур {len(ops_procs)}; остаются загрузчику: новые {stats['new']}, изменён код "
          f"{stats['code_changed']}, изменены границы процедур {stats['bounds_changed']}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="архив парсера (.zip) или папка с objects.csv")
    ap.add_argument("--incremental", action="store_true")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--sync-payload", action="store_true")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--help-only", action="store_true",
                    help="загрузить только справку (help.json -> 1c_help), остальные коллекции не трогать")
    ap.add_argument("--embedding-batch-size", type=int, default=50)
    ap.add_argument("--max-workers", type=int, default=4)
    args = ap.parse_args()

    press = {"confirm_update"} if args.yes else set()
    if args.resume:
        press.add("continue_checkpoint")
    fake = FakeStreamlit(press)
    sys.modules["streamlit"] = fake
    import loader  # noqa: E402  (после подмены streamlit)

    source = Path(args.source)
    tmp = None
    if source.is_dir():
        tmp = Path(tempfile.mkdtemp())
        zip_path = tmp / "parsed.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for f in source.rglob("*"):
                if f.is_file():
                    z.write(f, f.relative_to(source).as_posix())
        parsed_dir = source
    else:
        zip_path = source
        parsed_dir = None

    try:
        if parsed_dir is None and (args.help_only or args.sync_payload):
            tmp = Path(tempfile.mkdtemp())
            parsed_dir = _extract_root(zip_path, tmp)

        if args.help_only:
            started = time.time()
            client = loader.QdrantClient(host=loader.QDRANT_HOST, port=loader.QDRANT_PORT, timeout=600)
            stats = loader.load_help_step(client, parsed_dir)
            print(f"Справка: {stats} за {time.time() - started:.0f} с", flush=True)
            return 0 if stats else 1

        if args.sync_payload:
            sync_payload(loader, parsed_dir)

        started = time.time()
        for attempt in range(5):
            try:
                loader.process_uploaded_data(
                    str(zip_path), force_restart=not args.resume, incremental_mode=args.incremental,
                    embedding_batch_size=args.embedding_batch_size, max_workers=args.max_workers)
                if fake.errors:
                    print(f"ERROR Готово за {time.time() - started:.0f} с, ошибок: {fake.errors} "
                          f"(индекс может быть неполным)", flush=True)
                    return 1
                print(f"Готово за {time.time() - started:.0f} с", flush=True)
                return 0
            except RerunRun:
                continue
            except StopRun:
                if fake.errors:
                    print(f"ERROR Загрузка остановлена, ошибок: {fake.errors}", flush=True)
                    return 1
                if args.incremental and not args.yes:
                    print("Статистика показана; для загрузки запустите с --yes", flush=True)
                return 0
            except Exception:
                # A7: обрыв (эмбеддинги, Qdrant) не оставляет коллекции без индексации
                loader.restore_indexing(loader.QdrantClient(host=loader.QDRANT_HOST, port=loader.QDRANT_PORT,
                                                            timeout=60), log=print)
                raise
        print("ERROR слишком много перезапусков", flush=True)
        return 1
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
