# -*- coding: utf-8 -*-
"""Контракт MCP-сервера (етап 1): набір інструментів, їх параметри й описи, ресурси, промпт.

Ловить випадкові зміни інтерфейсу: перейменований чи прибраний інструмент або параметр, змінене значення
за замовчуванням, тип, опис. Еталон - tests/snapshots/contract.json (у git).

Потрібен Qdrant (mcp_server підключається під час імпорту). Запуск разом з рештою тестів, з кореня проєкту:
    docker compose run --rm --no-deps -T -v "<шлях>/mcp:/app" mcp-server python -m unittest discover -s tests -v
Свідома зміна інтерфейсу - оновити еталон і переглянути diff у git:
    ... -e UPDATE_SNAPSHOT=1 mcp-server python -m unittest tests.test_contract
"""
import importlib.util
import json
import os
import socket
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE / "snapshots" / "contract.json"
UPDATE = os.environ.get("UPDATE_SNAPSHOT") == "1"

# Інструменти, що реєструються лише з увімкненими прапорцями (колекції SQL / структури хранення / справки)
CONDITIONAL = {
    "SQL_INDEX": {"get_sql_object_code", "search_sql_objects"},
    "STORAGE_INDEX": {"get_db_table"},
    "HELP_INDEX": {"get_object_help", "search_help"},
}

# Параметри без опису на момент запровадження тесту. Список має лише скорочуватись:
# новий параметр без description - помилка тесту.
UNDOCUMENTED: set = set()


def _qdrant_reachable() -> bool:
    try:
        with socket.create_connection((os.environ.get("QDRANT_HOST", "localhost"),
                                       int(os.environ.get("QDRANT_PORT", "6333"))), timeout=3):
            return True
    except OSError:
        return False


def _dump(**flags) -> dict:
    env = dict(os.environ, QDRANT_WAIT_TIMEOUT="15", LOG_LEVEL="WARNING", PYTHONIOENCODING="utf-8", **flags)
    proc = subprocess.run([sys.executable, "-W", "ignore", str(HERE / "contract_dump.py")],
                          capture_output=True, env=env, timeout=300)
    if proc.returncode:
        raise AssertionError("contract_dump.py: " + proc.stderr.decode("utf-8", "replace")[-3000:])
    return json.loads(proc.stdout.decode("utf-8"))


def _tool_diff(old: dict, new: dict) -> list:
    """Зміни по інструментах, придатні для читання (а не JSON-diff на 70 КБ)."""
    out = []
    for name in sorted(old.keys() - new.keys()):
        out.append(f"- прибрано інструмент {name}")
    for name in sorted(new.keys() - old.keys()):
        out.append(f"+ новий інструмент {name}")
    for name in sorted(old.keys() & new.keys()):
        a, b = old[name], new[name]
        if a == b:
            continue
        pa, pb = a["inputSchema"].get("properties", {}), b["inputSchema"].get("properties", {})
        for p in sorted(pa.keys() - pb.keys()):
            out.append(f"  {name}: прибрано параметр {p}")
        for p in sorted(pb.keys() - pa.keys()):
            out.append(f"  {name}: новий параметр {p}")
        for p in sorted(pa.keys() & pb.keys()):
            for key in sorted(pa[p].keys() | pb[p].keys()):
                if pa[p].get(key) != pb[p].get(key):
                    out.append(f"  {name}.{p}.{key}: {pa[p].get(key)!r} -> {pb[p].get(key)!r}")
        if a["inputSchema"].get("required") != b["inputSchema"].get("required"):
            out.append(f"  {name}: required {a['inputSchema'].get('required')} -> {b['inputSchema'].get('required')}")
        if a["description"] != b["description"]:
            out.append(f"  {name}: змінено опис інструмента")
        if a["outputSchema"] != b["outputSchema"]:
            out.append(f"  {name}: змінено outputSchema")
    return out


@unittest.skipUnless(_qdrant_reachable() and importlib.util.find_spec("fastmcp"),
                     "Qdrant або fastmcp недоступні - контрактні тести пропущено")
class ContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = _dump(SQL_INDEX="on", STORAGE_INDEX="on", HELP_INDEX="on")

    def test_snapshot(self):
        if UPDATE or not SNAPSHOT.exists():
            SNAPSHOT.parent.mkdir(exist_ok=True)
            SNAPSHOT.write_text(json.dumps(self.full, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                encoding="utf-8")
            self.skipTest(f"еталон записано: {SNAPSHOT}")
        expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        changes = _tool_diff(expected["tools"], self.full["tools"])
        self.assertEqual(changes, [], "Змінився контракт інструментів (свідомо - UPDATE_SNAPSHOT=1):\n"
                         + "\n".join(changes))
        for key in sorted(expected.keys() - {"tools"}):
            self.assertEqual(self.full.get(key), expected[key], f"змінилось: {key}")

    def test_all_flags_on(self):
        self.assertEqual(self.full["flags"], {"SQL_ENABLED": True, "STORAGE_ENABLED": True, "HELP_ENABLED": True})
        for names in CONDITIONAL.values():
            self.assertLessEqual(names, self.full["tools"].keys())

    def test_flags_off_hide_conditional_tools(self):
        off = _dump(SQL_INDEX="off", STORAGE_INDEX="off", HELP_INDEX="off")
        self.assertEqual(off["flags"], {"SQL_ENABLED": False, "STORAGE_ENABLED": False, "HELP_ENABLED": False})
        hidden = set().union(*CONDITIONAL.values())
        self.assertEqual(off["tools"].keys(), self.full["tools"].keys() - hidden)

    def test_each_flag_controls_only_its_tools(self):
        for flag, names in CONDITIONAL.items():
            with self.subTest(flag=flag):
                flags = {f: ("off" if f == flag else "on") for f in CONDITIONAL}
                self.assertEqual(_dump(**flags)["tools"].keys(), self.full["tools"].keys() - names)

    def test_schema_invariants(self):
        for name, t in self.full["tools"].items():
            with self.subTest(tool=name):
                self.assertTrue((t["description"] or "").strip(), "немає опису інструмента")
                schema = t["inputSchema"]
                self.assertIs(schema.get("additionalProperties"), False, "зайві аргументи мають відхилятися")
                # усі інструменти повертають текст (обгортка tool() + cap_response)
                self.assertEqual(t["outputSchema"]["properties"], {"result": {"type": "string"}})
                for p, spec in schema.get("properties", {}).items():
                    if (name, p) not in UNDOCUMENTED:
                        self.assertTrue(spec.get("description"), f"параметр {p} без опису")

    def test_undocumented_list_is_current(self):
        stale = {(n, p) for n, p in UNDOCUMENTED
                 if self.full["tools"].get(n, {}).get("inputSchema", {}).get("properties", {}).get(p, {})
                 .get("description") or p not in self.full["tools"].get(n, {}).get("inputSchema", {})
                 .get("properties", {})}
        self.assertEqual(stale, set(), "ці параметри вже з описом або прибрані - приберіть їх з UNDOCUMENTED")

    def test_resources_and_prompt(self):
        self.assertEqual(set(self.full["resource_templates"]), {"standards://{name}", "specs://{name}"})
        self.assertIn("develop_1c", self.full["prompts"])
        self.assertIn("<TASK>", self.full["prompt_develop_1c"])


if __name__ == "__main__":
    unittest.main()
