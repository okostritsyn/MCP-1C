# -*- coding: utf-8 -*-
"""Docstring інструментів MCP: з розділу Args FastMCP бере описи параметрів, які бачить модель.

Опис губиться без жодної помилки, якщо:
  * кілька параметрів описано одним рядком («start_line, end_line: ...») - так було з get_object_xml,
    get_sql_object_code і search_code_text;
  * у docstring є рядок без відступу (неекранований «\\n» у прикладі: "...()\\n    Сообщить" без подвоєння
    зворотної риски) - Args тоді не розпізнається взагалі, так було з bslcheck_code.
Тест статичний (ast, без імпорту сервера й Qdrant) і вказує причину; наслідок (порожній description у схемі)
ловить test_contract."""
import ast
import re
import unittest
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent / "mcp_server.py"


def _tool_functions(tree: ast.Module) -> dict:
    """Функції-інструменти: з декоратором @tool або зареєстровані викликом tool(fn) (у т.ч. під if)."""
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.col_offset == 0}
    names = {n.name for n in funcs.values()
             if any(isinstance(d, ast.Name) and d.id == "tool" for d in n.decorator_list)}
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tool"
                and node.args and isinstance(node.args[0], ast.Name)):
            names.add(node.args[0].id)
    return {n: funcs[n] for n in sorted(names)}


def _args_section(doc: str) -> list:
    """Рядки розділу Args (до наступного розділу або кінця)."""
    lines = doc.split("\n")
    start = next((i for i, l in enumerate(lines) if l.strip() == "Args:"), None)
    if start is None:
        return []
    indent = len(lines[start]) - len(lines[start].lstrip())
    out = []
    for l in lines[start + 1:]:
        if l.strip() and len(l) - len(l.lstrip()) <= indent:
            break
        out.append(l)
    return out


class ToolDocstringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = _tool_functions(ast.parse(SERVER.read_text(encoding="utf-8")))

    def test_tools_found(self):
        # 30 постійних + 5 умовних (SQL, структура хранения, справка); менше - зламався пошук інструментів
        self.assertEqual(len(self.tools), 35, sorted(self.tools))

    def test_no_unindented_lines(self):
        for name, fn in self.tools.items():
            raw = ast.get_docstring(fn, clean=False) or ""
            bad = [l for l in raw.split("\n")[1:] if l.strip() and not l.startswith("    ")]
            with self.subTest(tool=name):
                self.assertEqual(bad, [], "рядок без відступу ламає розбір Args (неекранований \\n у прикладі?)")

    def test_one_param_per_line(self):
        combined = re.compile(r"^\s+\w+(?:\s*,\s*\w+)+\s*(?:\([^)]*\))?:")
        for name, fn in self.tools.items():
            with self.subTest(tool=name):
                bad = [l.strip() for l in _args_section(ast.get_docstring(fn) or "") if combined.match(l)]
                self.assertEqual(bad, [], "кожному параметру - власний рядок в Args")

    def test_every_param_in_args(self):
        for name, fn in self.tools.items():
            params = [a.arg for a in fn.args.args + fn.args.kwonlyargs]
            args = _args_section(ast.get_docstring(fn) or "")
            documented = {m.group(1) for l in args for m in [re.match(r"^\s+(\w+)\s*(?:\([^)]*\))?:", l)] if m}
            with self.subTest(tool=name):
                self.assertTrue(args, "немає розділу Args")
                self.assertEqual([p for p in params if p not in documented], [], "параметри без рядка в Args")


if __name__ == "__main__":
    unittest.main()
