#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Еталонні відповіді MCP-сервера 1c-rag: знімок і порівняння.

Знімок:     python tools/mcp_baseline.py snap tools/baseline/wms.json before
Порівняння: python tools/mcp_baseline.py diff before after
Знімок + порівняння з попереднім: python tools/mcp_baseline.py snap tools/baseline/wms.json after --diff before

Набір запитів — JSON-список {"tool": ім'я, "args": {...}, "id": необов'язковий ярлик}.
Відповіді лягають у cache/baseline/<мітка>/<NN>_<id>.txt (папка cache не потрапляє в git).
Сервер: --url або змінна MCP_URL (типово http://localhost:9000/mcp).
"""

import argparse
import difflib
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_ROOT = ROOT / "cache" / "baseline"


class McpClient:
    def __init__(self, url: str):
        self.url = url
        self.session = None
        self.next_id = 1

    def _post(self, payload: dict, timeout: int = 300):
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.session:
            headers["mcp-session-id"] = self.session
        req = urllib.request.Request(self.url, json.dumps(payload).encode("utf-8"), headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            self.session = resp.headers.get("mcp-session-id") or self.session
            body = resp.read().decode("utf-8")
            ctype = resp.headers.get("content-type", "")
        if not body.strip():
            return None
        if "text/event-stream" in ctype:
            # Последнее сообщение с данными
            data = [line[5:].strip() for line in body.splitlines() if line.startswith("data:")]
            return json.loads(data[-1]) if data else None
        return json.loads(body)

    def request(self, method: str, params: dict):
        msg = {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params}
        self.next_id += 1
        resp = self._post(msg)
        if resp is None:
            raise RuntimeError(f"{method}: пустой ответ")
        if "error" in resp:
            raise RuntimeError(f"{method}: {resp['error']}")
        return resp["result"]

    def connect(self):
        self.request("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                    "clientInfo": {"name": "mcp-baseline", "version": "1"}})
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def call(self, tool: str, args: dict) -> str:
        result = self.request("tools/call", {"name": tool, "arguments": args})
        parts = [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]
        text = "\n".join(parts)
        return ("[isError]\n" + text) if result.get("isError") else text


def _file_name(n: int, item: dict) -> str:
    label = item.get("id") or item["tool"] + "_" + "_".join(str(v) for v in item.get("args", {}).values())
    label = re.sub(r"[^\w.-]+", "_", label, flags=re.UNICODE).strip("_")[:80]
    return f"{n:02d}_{label}.txt"


def snap(queries_file: str, label: str, url: str) -> Path:
    queries = json.loads(Path(queries_file).read_text(encoding="utf-8"))
    out_dir = OUT_ROOT / label
    out_dir.mkdir(parents=True, exist_ok=True)
    ignore = OUT_ROOT.parent / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    for old in out_dir.glob("*.txt"):
        old.unlink()
    client = McpClient(url)
    client.connect()
    for n, item in enumerate(queries, 1):
        name = _file_name(n, item)
        try:
            text = client.call(item["tool"], item.get("args", {}))
        except Exception as e:
            text = f"[exception] {e}"
        header = f"# {item['tool']} {json.dumps(item.get('args', {}), ensure_ascii=False)}\n\n"
        (out_dir / name).write_text(header + text + "\n", encoding="utf-8")
        print(f"{name}: {len(text)} симв.")
    print(f"Записано: {out_dir}")
    return out_dir


def diff(label_a: str, label_b: str, context: int = 2) -> int:
    dir_a, dir_b = OUT_ROOT / label_a, OUT_ROOT / label_b
    names = sorted({p.name for p in dir_a.glob("*.txt")} | {p.name for p in dir_b.glob("*.txt")})
    changed = 0
    for name in names:
        a = (dir_a / name).read_text(encoding="utf-8").splitlines() if (dir_a / name).exists() else []
        b = (dir_b / name).read_text(encoding="utf-8").splitlines() if (dir_b / name).exists() else []
        if a == b:
            continue
        changed += 1
        print(f"\n===== {name} =====")
        for line in difflib.unified_diff(a, b, label_a, label_b, n=context, lineterm=""):
            print(line)
    print(f"\nИзменилось ответов: {changed} из {len(names)}")
    return changed


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snap", help="снять ответы")
    s.add_argument("queries")
    s.add_argument("label")
    s.add_argument("--url", default=os.environ.get("MCP_URL", "http://localhost:9000/mcp"))
    s.add_argument("--diff", metavar="LABEL", help="после снятия сравнить с этой меткой")
    d = sub.add_parser("diff", help="сравнить две метки")
    d.add_argument("label_a")
    d.add_argument("label_b")
    d.add_argument("-U", type=int, default=2, help="строк контекста")
    args = ap.parse_args()
    if args.cmd == "snap":
        snap(args.queries, args.label, args.url)
        if args.diff:
            diff(args.diff, args.label)
    else:
        diff(args.label_a, args.label_b, args.U)


if __name__ == "__main__":
    main()
