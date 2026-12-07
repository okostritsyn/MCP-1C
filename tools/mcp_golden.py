#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Регресія MCP-сервера на живому індексі WMS: еталонні відповіді в git (tools/baseline/golden/<id>.txt).

Набір запитів - tools/baseline/golden.json: [{"id", "tool", "args", необов'язково "expect": [...]}].
  expect: "error"     - відповідь інструмента з isError (інакше isError - порушення інваріанта);
          "truncated" - відповідь обрізана cap_response («⚠️ обрезано: показано N из M символов»), інакше обрізання - порушення.

Порівнюються нормалізовані відповіді (normalize): дати й час, хеші, кількості точок колекцій, оцінки
семантичної близькості - змінюються від завантаження до завантаження, а не від коду. Інваріанти (незалежно від
еталона): відповідь не порожня, без traceback і «❌ Ошибка», isError та обрізання - лише де очікувано.

Режими:
  check   - порівняти з еталонами; код виходу 1, якщо є відмінності або порушені інваріанти
  update  - записати еталони (усі або перелічені id); diff переглянути в git перед комітом

Код сервера - або з робочого дерева в контейнері (--inprocess, справжні колекції й вивантаження з
docker-compose), або запущений сервер (--url, типово MCP_URL / http://localhost:9000/mcp):

  docker compose run --rm --no-deps -T -v "$(pwd -W)/mcp:/app" -v "$(pwd -W)/tools:/tools" mcp-server \\
      python /tools/mcp_golden.py check --inprocess
  python tools/mcp_golden.py check --url http://localhost:9000/mcp
  ... update [id ...]
"""

import argparse
import asyncio
import difflib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERIES = HERE / "baseline" / "golden.json"
GOLDEN = HERE / "baseline" / "golden"

# (шаблон, заміна) - порядок важливий: дата з часом раніше за дату
NORMALIZE = [
    # дати завантаження/знімків (20xx); літерали дат у коді (0001-01-01, 3999-12-31) лишаються
    (re.compile(r"\b20[2-9]\d-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?)?(?: ?UTC|Z|[+-]\d{2}:\d{2})?"),
     "<дата>"),
    (re.compile(r"\b[0-9a-f]{32}\b"), "<хеш>"),
    (re.compile(r"(?m)^(✓ \S+: )\d+( точек)"), r"\1<N>\2"),
    (re.compile(r"(Режим загрузки: )\S+"), r"\1<режим>"),
    # оцінки семантичного пошуку: «оценка 0.898», «релевантность: 0.840», «ранг RRF: 0.783», «← найдено (0.824»
    (re.compile(r"((?:оценка|score|сходство|релевантность|RRF)[:=]? ?|← найдено \()-?\d+\.\d+"), r"\1<~>"),
]
RETRIES = 3  # повторів при розбіжності з еталоном
BAD_MARKERS = ("Traceback (most recent call last)", "❌ Ошибка")
TRUNCATED = re.compile(r"⚠️ обрезано: показано \d+ из \d+ символов")  # cap_response, не обрізання самого інструмента


def normalize(text: str) -> str:
    for pattern, repl in NORMALIZE:
        text = pattern.sub(repl, text)
    return "\n".join(line.rstrip() for line in text.strip("\n").split("\n")) + "\n"


def violations(item: dict, text: str, is_error: bool) -> list:
    """Порушення інваріантів, що не залежать від даних індексу."""
    expect = set(item.get("expect", []))
    out = []
    if not text.strip():
        out.append("порожня відповідь")
    if is_error != ("error" in expect):
        out.append("isError" if is_error else "очікувалась помилка (isError), а її немає")
    out += [f"«{m}» у відповіді" for m in BAD_MARKERS if m in text]
    cut = bool(TRUNCATED.search(text))
    if cut != ("truncated" in expect):
        out.append("обрізано (cap_response)" if cut else "очікувалось обрізання, а його немає")
    return out


def render(item: dict, text: str, is_error: bool) -> str:
    """Вміст файла еталона: заголовок із запитом і нормалізована відповідь."""
    head = f"# {item['tool']} {json.dumps(item.get('args', {}), ensure_ascii=False, sort_keys=True)}\n"
    return head + ("[isError]\n" if is_error else "") + "\n" + normalize(text)


# ------------------------------------------------------------------ виклик інструментів
def http_caller(url: str):
    sys.path.insert(0, str(HERE))
    from mcp_baseline import McpClient
    client = McpClient(url)
    client.connect()

    def call(tool: str, args: dict):
        result = client.request("tools/call", {"name": tool, "arguments": args})
        text = "\n".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
        return text, bool(result.get("isError"))
    return call


def inprocess_caller(app_dir: str):
    """Сервер з робочого дерева в тому ж процесі (у контейнері mcp-server, ./mcp змонтовано в /app)."""
    sys.path.insert(0, app_dir)
    import logging
    logging.getLogger("httpx").setLevel(logging.WARNING)
    import mcp_server as srv
    from fastmcp import Client

    def call(tool: str, args: dict):
        async def run():
            async with Client(srv.mcp) as client:
                return await client.call_tool(tool, args, raise_on_error=False)
        result = asyncio.run(run())
        return "\n".join(c.text for c in result.content if getattr(c, "text", None)), bool(result.is_error)
    return call


# ------------------------------------------------------------------ режими
def load_queries(ids=None) -> list:
    queries = json.loads(QUERIES.read_text(encoding="utf-8"))
    seen = set()
    for q in queries:
        assert re.fullmatch(r"[\w.-]+", q["id"]), f"id {q['id']!r}: лише літери, цифри, _ . -"
        assert q["id"] not in seen, f"id {q['id']} повторюється"
        seen.add(q["id"])
    if ids:
        unknown = set(ids) - seen
        assert not unknown, f"немає таких id: {sorted(unknown)}"
        queries = [q for q in queries if q["id"] in ids]
    return queries


def _retry_matches(call, q: dict, expected: str) -> bool:
    try:
        return render(q, *call(q["tool"], q.get("args", {}))) == expected
    except Exception:
        return False


def run(call, mode: str, ids=None, context: int = 2) -> int:
    queries = load_queries(ids)
    GOLDEN.mkdir(parents=True, exist_ok=True)
    changed, broken, missing, unstable = [], [], [], []
    for q in queries:
        try:
            text, is_error = call(q["tool"], q.get("args", {}))
        except Exception as e:
            text, is_error = f"[exception] {e}", True
        bad = violations(q, text, is_error)
        if bad:
            broken.append(q["id"])
            print(f"❌ {q['id']}: {'; '.join(bad)}")
        path = GOLDEN / f"{q['id']}.txt"
        actual = render(q, text, is_error)
        if mode == "update":
            if not path.exists() or path.read_text(encoding="utf-8") != actual:
                path.write_text(actual, encoding="utf-8", newline="\n")
                print(f"записано {path.name}")
            continue
        if not path.exists():
            missing.append(q["id"])
            print(f"⚠️ {q['id']}: еталона немає (update {q['id']})")
            continue
        expected = path.read_text(encoding="utf-8")
        if expected != actual:
            # Близькі оцінки семантичного пошуку можуть мінятися місцями від виклику до виклику:
            # повтор, що збігся з еталоном, - нестабільність порядку, а не зміна
            if any(_retry_matches(call, q, expected) for _ in range(RETRIES)):
                unstable.append(q["id"])
                print(f"〰️ {q['id']}: збіг з еталоном лише з повтору (близькі оцінки пошуку)")
                continue
            changed.append(q["id"])
            print(f"\n===== {q['id']} =====")
            for line in difflib.unified_diff(expected.splitlines(), actual.splitlines(), "еталон", "зараз",
                                             n=context, lineterm=""):
                print(line)
    if mode == "update" and not ids:
        stale = sorted({p.stem for p in GOLDEN.glob("*.txt")} - {q["id"] for q in queries})
        for name in stale:
            (GOLDEN / f"{name}.txt").unlink()
            print(f"видалено {name}.txt (запиту немає в golden.json)")
    print(f"\nЗапитів: {len(queries)}; змінилось: {len(changed)}; без еталона: {len(missing)}; "
          f"порушено інваріанти: {len(broken)}; нестабільний порядок: {len(unstable)}")
    return 1 if (changed or broken or missing) else 0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["check", "update"])
    ap.add_argument("ids", nargs="*", help="лише ці запити (id з golden.json)")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--inprocess", action="store_true",
                     help="сервер з коду в --app-dir у цьому процесі (у контейнері mcp-server)")
    src.add_argument("--url", default=os.environ.get("MCP_URL", "http://localhost:9000/mcp"))
    ap.add_argument("--app-dir", default="/app", help="код сервера для --inprocess (типово /app)")
    ap.add_argument("-U", type=int, default=2, help="рядків контексту в diff")
    args = ap.parse_intermixed_args()
    call = inprocess_caller(args.app_dir) if args.inprocess else http_caller(args.url)
    sys.exit(run(call, args.mode, args.ids, args.U))


if __name__ == "__main__":
    main()
