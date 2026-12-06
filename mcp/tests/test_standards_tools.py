# -*- coding: utf-8 -*-
"""Стандарти розробки 1С (tools/standards_tools.py): перелік файлів (правила проєкту + тека стандартів, без
README і без дубля правил), читання файлу за іменем, розбивка markdown на розділи ##/###, get_dev_standards
(оглавлення і пошук за темою з ранжуванням та обмеженням розміру).

DEV_RULES_PATH і STANDARDS_DIR підміняються тимчасовими файлами.
Запуск (з теки mcp, у контейнері, де є залежності): python -m unittest tests.test_standards_tools -v
Qdrant, мережа і Java не потрібні."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Залежності сервера (qdrant_client, dotenv) є в образі mcp-server; локально без них - пропуск модуля
try:
    import dotenv, qdrant_client  # noqa: F401
except ImportError as e:
    raise unittest.SkipTest(f"немає залежності сервера {e.name} - запуск у контейнері (mcp/README.md)")

# test_sql_tools підставляє заглушку config (unittest discover імпортує його раніше) - потрібен справжній
if not all(hasattr(sys.modules.get("config"), n) for n in ("STANDARDS_DIR", "DEV_RULES_PATH", "QDRANT_HOST")):
    sys.modules.pop("config", None)

from tools import standards_tools as stt  # noqa: E402

RULES = """# Правила разработки проекта

Общие положения.

## Запросы
Запросы не выполняются в цикле.

### Временные таблицы
Временные таблицы индексируются по полям соединения.

## Транзакции
В транзакции не вызывать запрос к внешним системам.
"""

TEAM = """## Именование
Переменные называются по-русски.

## Запросы в цикле
Запросы в цикле запрещены: используйте пакетный запрос.
"""


class StandardsDirTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="standards_")
        self._saved = stt.DEV_RULES_PATH, stt.STANDARDS_DIR, stt.MAX_RESPONSE_CHARS
        self.rules = self.write("1C_DEVELOPMENT_RULES.md", RULES)
        self.team = self.write("team.md", TEAM, encoding="utf-8-sig")
        self.write("README.md", "## Запросы\nописание папки\n")
        self.write("draft.txt", "## Запросы\n")
        # правила лежать у тій самій теці; шлях - не нормалізований
        stt.DEV_RULES_PATH = os.path.join(self.dir, ".", "1C_DEVELOPMENT_RULES.md")
        stt.STANDARDS_DIR = self.dir

    def tearDown(self):
        stt.DEV_RULES_PATH, stt.STANDARDS_DIR, stt.MAX_RESPONSE_CHARS = self._saved
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, name, text, encoding="utf-8", folder=None):
        path = os.path.join(folder or self.dir, name)
        with open(path, "w", encoding=encoding, newline="\n") as f:
            f.write(text)
        return path


class ListReadTest(StandardsDirTest):
    def test_rules_first_no_duplicate_no_readme(self):
        self.assertEqual(stt.list_standard_files(), [("1C_DEVELOPMENT_RULES.md", os.path.normpath(self.rules)),
                                                     ("team.md", os.path.normpath(self.team))])

    def test_rules_outside_dir(self):
        other = tempfile.mkdtemp(prefix="rules_")
        try:
            os.remove(self.rules)
            stt.DEV_RULES_PATH = self.write("PROJECT_RULES.md", RULES, folder=other)
            self.assertEqual([n for n, _ in stt.list_standard_files()], ["PROJECT_RULES.md", "team.md"])
        finally:
            shutil.rmtree(other, ignore_errors=True)

    def test_missing_sources(self):
        stt.DEV_RULES_PATH = os.path.join(self.dir, "missing.md")
        self.assertEqual([n for n, _ in stt.list_standard_files()], ["1C_DEVELOPMENT_RULES.md", "team.md"])
        stt.STANDARDS_DIR = ""
        self.assertEqual(stt.list_standard_files(), [])
        stt.DEV_RULES_PATH = ""
        self.assertEqual(stt.list_standard_files(), [])

    def test_read_by_exact_name(self):
        self.assertEqual(stt.read_standard_file("team.md"), TEAM)  # без BOM
        self.assertEqual(stt.read_standard_file("1C_DEVELOPMENT_RULES.md"), RULES)
        self.assertIsNone(stt.read_standard_file("team"))
        self.assertIsNone(stt.read_standard_file("README.md"))
        self.assertIsNone(stt.read_standard_file("draft.txt"))
        # лише відомі джерела - не довільний шлях
        self.assertIsNone(stt.read_standard_file(self.team))


class SplitSectionsTest(unittest.TestCase):
    def test_sections(self):
        self.assertEqual(stt._split_sections(RULES), [
            {"title": "", "level": 1, "text": "# Правила разработки проекта\n\nОбщие положения."},
            {"title": "Запросы", "level": 2, "text": "## Запросы\nЗапросы не выполняются в цикле."},
            {"title": "Временные таблицы", "level": 3,
             "text": "### Временные таблицы\nВременные таблицы индексируются по полям соединения."},
            {"title": "Транзакции", "level": 2,
             "text": "## Транзакции\nВ транзакции не вызывать запрос к внешним системам."},
        ])

    def test_no_empty_preamble_and_deep_headings_are_body(self):
        sections = stt._split_sections("\n## Раздел  \nтекст\n#### Подпункт\nещё\n")
        self.assertEqual(sections, [{"title": "Раздел", "level": 2, "text": "## Раздел  \nтекст\n#### Подпункт\nещё"}])

    def test_empty_text(self):
        self.assertEqual(stt._split_sections(""), [{"title": "", "level": 1, "text": ""}])


class GetDevStandardsTest(StandardsDirTest):
    def test_no_files(self):
        stt.DEV_RULES_PATH, stt.STANDARDS_DIR = "", ""
        self.assertTrue(stt.get_dev_standards().startswith("❌ Стандарты не найдены."))

    def test_outline(self):
        self.assertEqual(stt.get_dev_standards(), "\n".join([
            "# Стандарты разработки", "",
            "## 1C_DEVELOPMENT_RULES.md", "- Запросы", "  - Временные таблицы", "- Транзакции", "",
            "## team.md", "- Именование", "- Запросы в цикле", "",
            "💡 Раздел по теме: get_dev_standards(\"запросы\"), get_dev_standards(\"транзакции\")"]))
        self.assertEqual(stt.get_dev_standards("  "), stt.get_dev_standards())

    def test_topic_ranked_title_first(self):
        out = stt.get_dev_standards("ЗАПРОС")
        self.assertTrue(out.startswith("# Стандарты: ЗАПРОС\n"))
        sections = [b.split("\n")[0] for b in out.split("_Источник: ")[1:]]
        self.assertEqual(len(sections), 3)
        # розділи з темою в заголовку (3+1) - вище за розділи, де вона лише в тексті (1)
        heads = [line for line in out.splitlines() if line.startswith("## ")]
        self.assertEqual(heads, ["## Запросы", "## Запросы в цикле", "## Транзакции"])
        self.assertLess(out.index("## Запросы в цикле"), out.index("## Транзакции"))
        self.assertNotIn("Временные таблицы", out)  # слова теми немає ні в заголовку, ні в тексті

    def test_topic_all_words_required(self):
        out = stt.get_dev_standards("запросы цикле")
        self.assertEqual([line for line in out.splitlines() if line.startswith("_Источник")],
                         ["_Источник: team.md_", "_Источник: 1C_DEVELOPMENT_RULES.md_"])
        self.assertLess(out.index("## Запросы в цикле"), out.index("## Запросы\n"))
        self.assertNotIn("Транзакции", out)

    def test_topic_not_found(self):
        self.assertEqual(stt.get_dev_standards("блокировки"),
                         "❌ По теме «блокировки» разделов не найдено. Оглавление: get_dev_standards() без параметров.")

    def test_topic_overflow(self):
        stt.MAX_RESPONSE_CHARS = 60
        out = stt.get_dev_standards("запрос")
        self.assertEqual(out.count("_Источник: "), 1)  # перший розділ - завжди
        self.assertTrue(out.endswith("... найдено ещё разделов: 2. Уточните тему."))


if __name__ == "__main__":
    unittest.main()
