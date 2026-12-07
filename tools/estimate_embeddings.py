# -*- coding: utf-8 -*-
"""Оценка эмбеддингов кода до загрузки (A2): векторы процедур и окна хвостов при разных размерах окна,
и замер длины текстов в токенах модели (предел e5 - 512, лишнее модель отбрасывает молча).

Счёт (на хосте, по результату парсера):
    python tools/estimate_embeddings.py INIT/parser/out_conf/parsed_WMS_14/WMS --sizes 1600 1300

Тексты для замера токенов (JSONL) и сам замер (в контейнере сервиса эмбеддингов - там токенайзер модели):
    python tools/estimate_embeddings.py <parsed> --size 1300 --dump texts.jsonl
    docker cp tools/estimate_embeddings.py embedding-service:/tmp/
    docker exec -i embedding-service python /tmp/estimate_embeddings.py --count-tokens < texts.jsonl

Нарезка по токенам, как в загрузчике (token_windows.plan_items + /tokenize): элементы модулей и проверка, что
каждый текст вектора укладывается в предел модели:
    python tools/estimate_embeddings.py <parsed> --dump-items items.jsonl
    docker cp INIT/loader/token_windows.py embedding-service:/tmp/
    docker exec -i embedding-service python /tmp/estimate_embeddings.py --token-plan < items.jsonl

Логика окон по символам - как в INIT/loader (rag_extras.code_windows, loader.chunk_by_procedures): процедура длиннее
PROC_EMBED_MAX_CHARS получает окна с позиции PROC_EMBED_MAX_CHARS - OVERLAP; модуль без процедур - окна
по всему коду. Здесь размер окна и предел вектора процедуры одинаковы (как в загрузчике по умолчанию).
"""
import argparse
import json
import sys
from pathlib import Path

PREFIX = "passage: "  # префикс e5 для документов (embeddings/config.json), входит в 512 токенов
TOKEN_LIMIT = 512


def code_windows(code: str, start: int, size: int, overlap: int):
    """Копия rag_extras.code_windows (без зависимостей загрузчика)."""
    windows, n = [], len(code)
    pos = max(0, start)
    if pos:
        pos = code.rfind("\n", 0, pos) + 1
    step = max(1, size - overlap)
    while pos < n:
        end = min(n, pos + size)
        if end < n:
            nl = code.rfind("\n", pos + 1, end)
            if nl > pos:
                end = nl + 1
        windows.append((pos, end))
        if end >= n:
            break
        nxt = code.rfind("\n", 0, pos + step) + 1
        pos = nxt if nxt > pos else end
    return windows


def iter_texts(parsed: Path, size: int, overlap: int):
    """(вид, текст для эмбеддинга): "procedure" - вектор процедуры, "window" / "full" - окна."""
    modules = json.loads((parsed / "modules_metadata.json").read_text(encoding="utf-8"))
    for m in modules:
        path = parsed / m["file_path"]
        if not path.exists():
            continue
        code = path.read_text(encoding="utf-8-sig")
        lines = code.split("\n")
        module_name = Path(m["file_path"]).stem
        base = f"{m['object_type']}.{m['object_name']}.{module_name}"
        items = (m.get("procedures") or []) + (m.get("functions") or [])
        for p in items:
            proc_code = "\n".join(lines[p["start_line"] - 1:p["end_line"]])
            head = f"{base}.{p['name']}"
            yield "procedure", f"{head}\n{proc_code[:size]}"
            if len(proc_code) > size:
                for cs, ce in code_windows(proc_code, size - overlap, size, overlap):
                    yield "window", f"{head}\n{proc_code[cs:ce]}"
        if not items and code.strip():
            for cs, ce in code_windows(code, 0, size, overlap):
                yield "full", f"{base}\n{code[cs:ce]}"


def iter_items(parsed: Path):
    """[head, [код процедур...] или None, код модуля] по модулям - как plan_token_cuts загрузчика."""
    modules = json.loads((parsed / "modules_metadata.json").read_text(encoding="utf-8"))
    for m in modules:
        path = parsed / m["file_path"]
        if not path.exists():
            continue
        code = path.read_text(encoding="utf-8-sig")
        lines = code.split("\n")
        base = f"{m['object_type']}.{m['object_name']}.{Path(m['file_path']).stem}"
        items = (m.get("procedures") or []) + (m.get("functions") or [])
        if items:
            yield [[f"{base}.{p['name']}" for p in items],
                   ["\n".join(lines[p["start_line"] - 1:p["end_line"]]) for p in items]]
        elif code.strip():
            yield [[base], None, code]


def token_plan(model: str, overlap: int) -> None:
    """Нарезка по токенам (token_windows.plan_items) и замер каждого текста вектора токенайзером модели."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from token_windows import plan_items
    from transformers import AutoTokenizer
    try:
        tok = AutoTokenizer.from_pretrained(model, local_files_only=True)
    except OSError:
        tok = AutoTokenizer.from_pretrained(model)
    prefix_tokens = len(tok(PREFIX, add_special_tokens=False)["input_ids"])
    special = tok.num_special_tokens_to_add()
    stats = {k: {"n": 0, "over": 0, "max": 0} for k in ("procedure", "window", "full")}

    def measure(kind, text):
        n = len(tok(PREFIX + text)["input_ids"])
        s = stats[kind]
        s["n"] += 1
        s["over"] += n > TOKEN_LIMIT
        s["max"] = max(s["max"], n)

    for line in sys.stdin:
        if not line.strip():
            continue
        row = json.loads(line)
        heads, codes = row[0], row[1] if row[1] is not None else [row[2]]
        whole = row[1] is None
        texts = heads + codes
        enc = tok(texts, add_special_tokens=False, return_offsets_mapping=True)
        resp = {"max_tokens": TOKEN_LIMIT, "special_tokens": special, "prefix_tokens": prefix_tokens,
                "results": [{"count": len(ids), "offsets": [list(o) for o in enc["offset_mapping"][i]]}
                            for i, ids in enumerate(enc["input_ids"])]}
        for head, code, (end, windows) in zip(heads, codes, plan_items(resp, heads, codes, overlap, whole)):
            if not whole:
                measure("procedure", f"{head}\n{code[:end]}")
            for s, e in windows:
                measure("full" if whole else "window", f"{head}\n{code[s:e]}")
    total = 0
    for kind, s in stats.items():
        total += s["n"]
        print(f"{kind:>10}: векторов {s['n']}, > {TOKEN_LIMIT} токенов {s['over']}, макс. {s['max']}")
    print(f"     всего: {total}")


def count(parsed: Path, sizes, overlap: int) -> None:
    print(f"{'размер':>7} {'процедур':>9} {'окон хвостов':>13} {'окон модулей':>13} {'всего векторов':>15}")
    for size in sizes:
        c = {"procedure": 0, "window": 0, "full": 0}
        for kind, _ in iter_texts(parsed, size, overlap):
            c[kind] += 1
        print(f"{size:>7} {c['procedure']:>9} {c['window']:>13} {c['full']:>13} {sum(c.values()):>15}")


def count_tokens(model: str) -> None:
    from transformers import AutoTokenizer
    try:
        tok = AutoTokenizer.from_pretrained(model, local_files_only=True)
    except OSError:
        tok = AutoTokenizer.from_pretrained(model)
    stats = {}
    for line in sys.stdin:
        if not line.strip():
            continue
        kind, text = json.loads(line)
        n = len(tok(PREFIX + text, add_special_tokens=True)["input_ids"])
        s = stats.setdefault(kind, {"n": 0, "over": 0, "max": 0, "sum": 0})
        s["n"] += 1
        s["sum"] += n
        s["max"] = max(s["max"], n)
        s["over"] += n > TOKEN_LIMIT
    for kind, s in sorted(stats.items()):
        print(f"{kind:>10}: текстов {s['n']}, > {TOKEN_LIMIT} токенов {s['over']}, "
              f"макс. {s['max']}, среднее {s['sum'] / max(1, s['n']):.0f}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("parsed", nargs="?", help="папка результата парсера (с modules_metadata.json)")
    ap.add_argument("--sizes", type=int, nargs="+", default=[1600, 1300])
    ap.add_argument("--size", type=int, default=1300, help="размер для --dump")
    ap.add_argument("--overlap", type=int, default=300)
    ap.add_argument("--dump", help="записать тексты (JSONL: [вид, текст]) для замера токенов")
    ap.add_argument("--count-tokens", action="store_true", help="замер токенов текстов из stdin (JSONL)")
    ap.add_argument("--model", default="intfloat/multilingual-e5-large")
    ap.add_argument("--dump-items", help="записать элементы модулей (JSONL) для --token-plan")
    ap.add_argument("--token-plan", action="store_true", help="нарезка по токенам и замер (stdin - JSONL)")
    args = ap.parse_args()

    if args.count_tokens:
        count_tokens(args.model)
        return 0
    if args.token_plan:
        token_plan(args.model, args.overlap)
        return 0
    if not args.parsed:
        ap.error("нужна папка результата парсера")
    parsed = Path(args.parsed)
    if args.dump_items:
        with open(args.dump_items, "w", encoding="utf-8") as f:
            for row in iter_items(parsed):
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return 0
    if args.dump:
        with open(args.dump, "w", encoding="utf-8") as f:
            for kind, text in iter_texts(parsed, args.size, args.overlap):
                f.write(json.dumps([kind, text], ensure_ascii=False) + "\n")
        return 0
    count(parsed, args.sizes, args.overlap)
    return 0


if __name__ == "__main__":
    sys.exit(main())
