#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Параметры инструментов MCP-сервера 1c-rag без описания в схеме (tools/list) - модель видит только эти описания.

    python tools/mcp_tool_docs.py [--url http://localhost:9000/mcp]

Описание параметра FastMCP берёт из раздела Args docstring. Теряется, если:
  * несколько параметров описаны одной строкой («start_line, end_line: …») - каждому нужна своя строка;
  * в docstring есть строка без отступа (например, «\\n» в примере не экранирован) - Args не распознаётся.
Код выхода 1, если такие параметры есть.
"""
import argparse
import os
import sys

from mcp_baseline import McpClient


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=os.getenv("MCP_URL", "http://localhost:9000/mcp"))
    args = ap.parse_args()
    client = McpClient(args.url)
    client.connect()
    tools = client.request("tools/list", {})["tools"]
    missing = 0
    for t in sorted(tools, key=lambda t: t["name"]):
        props = (t.get("inputSchema") or {}).get("properties") or {}
        names = [p for p, schema in props.items() if not (schema.get("description") or "").strip()]
        if names:
            missing += len(names)
            print(f"{t['name']}: {', '.join(names)}")
    print(f"Инструментов: {len(tools)}, параметров без описания: {missing}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
