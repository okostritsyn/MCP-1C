# -*- coding: utf-8 -*-
"""Контракт MCP-сервера: інструменти (імена, схеми, описи), шаблони ресурсів, промпти - у JSON на stdout.

Імпортує mcp_server (потрібен Qdrant), тому запускається окремим процесом з test_contract.py:
прапорці SQL_INDEX/STORAGE_INDEX/HELP_INDEX визначаються під час імпорту і в одному процесі не змінюються."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import mcp_server  # noqa: E402
from fastmcp import Client  # noqa: E402


async def dump() -> dict:
    async with Client(mcp_server.mcp) as client:
        tools = await client.list_tools()
        templates = await client.list_resource_templates()
        resources = await client.list_resources()
        prompts = await client.list_prompts()
        # текст промпту - теж контракт (його бачить модель); аргумент-маркер замість реальної задачі
        prompt_text = "\n".join(m.content.text for m in
                                (await client.get_prompt("develop_1c", {"task": "<TASK>"})).messages)
    return {
        "prompt_develop_1c": prompt_text,
        "flags": {"SQL_ENABLED": mcp_server.SQL_ENABLED, "STORAGE_ENABLED": mcp_server.STORAGE_ENABLED,
                  "HELP_ENABLED": mcp_server.HELP_ENABLED},
        "tools": {t.name: {"description": t.description, "inputSchema": t.input_schema,
                           "outputSchema": t.output_schema} for t in sorted(tools, key=lambda t: t.name)},
        "resource_templates": {r.uri_template: {"name": r.name, "mimeType": r.mime_type, "description": r.description}
                               for r in sorted(templates, key=lambda r: r.uri_template)},
        "resources": sorted(str(r.uri) for r in resources),
        "prompts": {p.name: {"description": p.description,
                             "arguments": [{"name": a.name, "required": a.required} for a in p.arguments or []]}
                    for p in sorted(prompts, key=lambda p: p.name)},
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(asyncio.run(dump()), ensure_ascii=False, indent=1, sort_keys=True))
