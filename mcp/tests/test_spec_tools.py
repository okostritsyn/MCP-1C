# -*- coding: utf-8 -*-
"""Специфікації XML-формату вивантаження 1С (tools/spec_tools.py): перелік і пошук файлів, розбивка markdown
на розділи, оглавлення, пошук розділу за номером/заголовком, обрізання, get_format_spec (оглавлення, файл,
розділ, тема) і _search.

SPECS_DIR підміняється тимчасовою текою з маленькими markdown-файлами - від specs/ репозиторію тести не залежать.
Запуск (з теки mcp, у контейнері, де є залежності): python -m unittest tests.test_spec_tools -v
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
if not all(hasattr(sys.modules.get("config"), n) for n in ("SPECS_DIR", "QDRANT_HOST")):
    sys.modules.pop("config", None)

from tools import spec_tools as st  # noqa: E402

INDEX = """# Индекс спецификаций

## Файлы

- 1c-dcs-spec.md: макеты СКД, dataSetLink
"""

DCS = """# СКД: схема компоновки данных

Вводный текст без раздела.

## 1. Общие сведения
Файл Template.xml макета СКД.

## 4. Наборы данных
Текст про наборы.

### 4.1. dataSet
Элемент dataSet описывает набор данных.

### 4.4. dataSetLink
Связь наборов: dataSetLink, sourceDataSet, destinationDataSet.

```xml
## не заголовок - внутри блока кода
```

#### 4.4.1 Пример
пример dataSetLink

## 5. Параметры
Элемент parameter.
"""

FORM = """# Формы

## Элементы формы
InputField - поле ввода.
"""


class SpecDirTest(unittest.TestCase):
    """Тимчасова тека специфікацій замість SPECS_DIR."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="specs_")
        self._specs_dir, self._max = st.SPECS_DIR, st.MAX_RESPONSE_CHARS
        st.SPECS_DIR = self.dir
        self.write("1c-specs-index.md", INDEX)
        self.write("1c-dcs-spec.md", DCS)
        # BOM на початку - читається через utf-8-sig
        self.write("1c-form-spec.md", FORM, encoding="utf-8-sig")
        self.write("README.md", "# Не спецификация\n\n## Раздел\ndataSetLink\n")
        self.write("notes.txt", "## dataSetLink\n")
        os.mkdir(os.path.join(self.dir, "sub.md"))  # тека з ім'ям .md - не файл

    def tearDown(self):
        st.SPECS_DIR, st.MAX_RESPONSE_CHARS = self._specs_dir, self._max
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, name, text, encoding="utf-8"):
        with open(os.path.join(self.dir, name), "w", encoding=encoding, newline="\n") as f:
            f.write(text)


class ListResolveReadTest(SpecDirTest):
    def test_list_index_first_then_sorted_md_only(self):
        names = [name for name, _ in st.list_spec_files()]
        self.assertEqual(names, ["1c-specs-index.md", "1c-dcs-spec.md", "1c-form-spec.md"])
        self.assertEqual(st.list_spec_files()[1][1], os.path.join(self.dir, "1c-dcs-spec.md"))

    def test_list_without_dir(self):
        st.SPECS_DIR = os.path.join(self.dir, "missing")
        self.assertEqual(st.list_spec_files(), [])
        st.SPECS_DIR = ""
        self.assertEqual(st.list_spec_files(), [])

    def test_resolve_variants(self):
        for name in ("dcs", "DCS", "dcs-spec", "1c-dcs-spec", "1c-dcs-spec.md", " 1C-DCS-SPEC.MD ",
                     "specs/1c-dcs-spec.md", "specs\\dcs.md"):
            with self.subTest(name=name):
                self.assertEqual(st._resolve_file(name)[0], "1c-dcs-spec.md")
        self.assertEqual(st._resolve_file("form")[0], "1c-form-spec.md")
        self.assertEqual(st._resolve_file("specs-index")[0], "1c-specs-index.md")

    def test_resolve_unknown(self):
        self.assertIsNone(st._resolve_file("skd"))
        self.assertIsNone(st._resolve_file("readme"))  # README пропускається
        self.assertIsNone(st._resolve_file("notes"))   # не .md

    def test_read_file(self):
        self.assertEqual(st.read_spec_file("form"), FORM)  # без BOM
        self.assertEqual(st.read_spec_file("dcs"), DCS)
        self.assertIsNone(st.read_spec_file("missing"))


class SplitOutlineFindTest(unittest.TestCase):
    def test_split_sections(self):
        sections, lines = st._split_sections(DCS)
        self.assertEqual([(s["title"], s["level"]) for s in sections], [
            ("1. Общие сведения", 2), ("4. Наборы данных", 2), ("4.1. dataSet", 3),
            ("4.4. dataSetLink", 3), ("4.4.1 Пример", 4), ("5. Параметры", 2)])
        by_title = {s["title"]: s for s in sections}
        sec4, sec41, sec5 = by_title["4. Наборы данных"], by_title["4.1. dataSet"], by_title["5. Параметры"]
        self.assertEqual(lines[sec4["start"]], "## 4. Наборы данных")
        # власний текст - до наступного заголовка; повний - до заголовка того ж рівня
        self.assertEqual(sec4["end"], sec41["start"])
        self.assertEqual(sec4["full_end"], sec5["start"])
        self.assertEqual(by_title["4.4. dataSetLink"]["full_end"], sec5["start"])
        self.assertEqual(by_title["4.1. dataSet"]["full_end"], by_title["4.4. dataSetLink"]["start"])
        self.assertEqual(sec5["end"], len(lines))
        self.assertEqual(sec5["full_end"], len(lines))

    def test_split_ignores_code_and_h1(self):
        sections, _ = st._split_sections("# Заголовок\n```\n## в коде\n```\n## Настоящий\n##### пятый\nтекст")
        self.assertEqual([s["title"] for s in sections], ["Настоящий"])

    def test_outline(self):
        self.assertEqual(st._outline("1c-dcs-spec.md", DCS), [
            "## 1c-dcs-spec.md — СКД: схема компоновки данных",
            "- 1. Общие сведения", "- 4. Наборы данных", "  - 4.1. dataSet", "  - 4.4. dataSetLink",
            "- 5. Параметры"])
        self.assertIn("    - 4.4.1 Пример", st._outline("x.md", DCS, max_level=4))
        self.assertEqual(st._outline("x.md", "## Раздел\n"), ["## x.md", "- Раздел"])

    def test_find_by_number(self):
        sections, _ = st._split_sections(DCS)
        self.assertEqual(st._find_section(sections, "4.4")["title"], "4.4. dataSetLink")  # не 4.4.1
        self.assertEqual(st._find_section(sections, "4.4.")["title"], "4.4. dataSetLink")
        self.assertEqual(st._find_section(sections, "4.4.1")["title"], "4.4.1 Пример")
        self.assertEqual(st._find_section(sections, " 4 ")["title"], "4. Наборы данных")

    def test_find_by_title(self):
        sections, _ = st._split_sections(DCS)
        self.assertEqual(st._find_section(sections, "DATASETLINK")["title"], "4.4. dataSetLink")
        self.assertEqual(st._find_section(sections, "параметр")["title"], "5. Параметры")
        self.assertIsNone(st._find_section(sections, "9.9"))
        self.assertIsNone(st._find_section(sections, "нет такого"))

    def test_find_exact_title_beats_substring(self):
        sections, _ = st._split_sections("## Пример расширенный\nа\n## Пример\nб\n")
        self.assertEqual(st._find_section(sections, "пример")["title"], "Пример")

    def test_cap(self):
        st_max = st.MAX_RESPONSE_CHARS
        try:
            st.MAX_RESPONSE_CHARS = 25
            self.assertEqual(st._cap("короткий", "подсказка"), "короткий")
            text = "строка-01\nстрока-02\nстрока-03\nстрока-04"
            self.assertEqual(st._cap(text, "Уточните."),
                             f"строка-01\nстрока-02\n\n⚠️ обрезано (19 из {len(text)} символов). Уточните.")
        finally:
            st.MAX_RESPONSE_CHARS = st_max


class GetFormatSpecTest(SpecDirTest):
    def test_no_files(self):
        st.SPECS_DIR = os.path.join(self.dir, "missing")
        out = st.get_format_spec()
        self.assertTrue(out.startswith("❌ Спецификации не найдены"))
        self.assertIn(f"SPECS_DIR={st.SPECS_DIR}", out)

    def test_overview(self):
        out = st.get_format_spec()
        lines = out.splitlines()
        self.assertEqual(lines[0], "# Спецификации XML-формата выгрузки 1С")
        # індекс - першим, далі файли за алфавітом; лише розділи рівня ##
        self.assertLess(out.index("## 1c-specs-index.md — Индекс спецификаций"),
                        out.index("## 1c-dcs-spec.md — СКД: схема компоновки данных"))
        self.assertLess(out.index("## 1c-dcs-spec.md"), out.index("## 1c-form-spec.md — Формы"))
        self.assertIn("- 4. Наборы данных", lines)
        self.assertNotIn("4.1. dataSet", out)
        self.assertNotIn("README", out)
        self.assertIn("💡 1c-specs-index.md", out)
        self.assertEqual(st.get_format_spec(topic="   "), out)  # порожня тема - оглавлення

    def test_file_outline(self):
        out = st.get_format_spec(file="dcs")
        self.assertTrue(out.startswith("## 1c-dcs-spec.md — СКД: схема компоновки данных\n"))
        self.assertIn("    - 4.4.1 Пример", out)
        self.assertTrue(out.endswith(
            '💡 Раздел: get_format_spec(file="1c-dcs-spec.md", section="<номер или часть заголовка>")'))

    def test_file_unknown(self):
        self.assertEqual(st.get_format_spec(file="skd"), "❌ Спецификация «skd» не найдена. Доступны: "
                                                         "1c-specs-index.md, 1c-dcs-spec.md, 1c-form-spec.md")

    def test_section_with_subsections(self):
        out = st.get_format_spec(file="dcs", section="4")
        self.assertTrue(out.startswith("_Источник: 1c-dcs-spec.md_\n\n## 4. Наборы данных\nТекст про наборы."))
        self.assertIn("### 4.1. dataSet", out)
        self.assertIn("#### 4.4.1 Пример\nпример dataSetLink", out)
        self.assertNotIn("5. Параметры", out)

    def test_section_by_number_and_title(self):
        self.assertEqual(st.get_format_spec(file="1c-dcs-spec.md", section="4.1"),
                         "_Источник: 1c-dcs-spec.md_\n\n### 4.1. dataSet\nЭлемент dataSet описывает набор данных.")
        self.assertEqual(st.get_format_spec(file="dcs", section="параметры"),
                         "_Источник: 1c-dcs-spec.md_\n\n## 5. Параметры\nЭлемент parameter.")

    def test_section_not_found(self):
        out = st.get_format_spec(file="dcs", section="9.9")
        self.assertTrue(out.startswith("❌ Раздел «9.9» не найден. Оглавление:\n\n## 1c-dcs-spec.md"))
        self.assertIn("    - 4.4.1 Пример", out)

    def test_section_capped(self):
        st.MAX_RESPONSE_CHARS = 80
        out = st.get_format_spec(file="dcs", section="4")
        self.assertIn("⚠️ обрезано", out)
        self.assertIn('Запросите подраздел: get_format_spec(file="1c-dcs-spec.md", section="<номер>")', out)

    def test_topic_ranked(self):
        out = st.get_format_spec("dataSetLink")
        self.assertTrue(out.startswith("# Спецификации: dataSetLink\n"))
        sources = [line for line in out.splitlines() if line.startswith("_Источник:")]
        # заголовок важить більше; індекс - нижче за пріоритетом
        self.assertEqual(sources, ["_Источник: 1c-dcs-spec.md → 4.4. dataSetLink_",
                                   "_Источник: 1c-dcs-spec.md → 4.4.1 Пример_",
                                   "_Источник: 1c-specs-index.md → Файлы_"])
        # власний текст розділу, без підрозділів
        block = out.split("_Источник: 1c-dcs-spec.md → 4.4. dataSetLink_")[1].split("_Источник:")[0]
        self.assertNotIn("4.4.1 Пример", block)
        self.assertNotIn("README", out)

    def test_topic_all_words_required(self):
        out = st.get_format_spec("dataset sourcedataset")
        sources = [line for line in out.splitlines() if line.startswith("_Источник:")]
        self.assertEqual(sources, ["_Источник: 1c-dcs-spec.md → 4.4. dataSetLink_"])

    def test_topic_not_found(self):
        self.assertEqual(st.get_format_spec("zzz"), "❌ По теме «zzz» разделов не найдено. "
                                                    "Оглавление: get_format_spec() без параметров.")

    def test_topic_within_file(self):
        out = st.get_format_spec(topic="dataSetLink", file="dcs")
        self.assertNotIn("1c-specs-index.md", out)
        self.assertIn("_Источник: 1c-dcs-spec.md → 4.4. dataSetLink_", out)

    def test_search_overflow_lists_rest(self):
        self.write("big.md", "## Раздел 1\nключ\n## Раздел 2\nключ " + "я" * 200 + "\n## Раздел 3\nключ "
                   + "я" * 200 + "\n")
        st.MAX_RESPONSE_CHARS = 250
        out = st._search([("big.md", os.path.join(self.dir, "big.md"))], "ключ")
        self.assertEqual(out, "# Спецификации: ключ\n\n_Источник: big.md → Раздел 1_\n\n## Раздел 1\nключ\n\n\n"
                              "... ещё разделов: 2:\n- big.md → Раздел 2\n- big.md → Раздел 3\n"
                              "Раздел целиком: get_format_spec(file=..., section=...)")


if __name__ == "__main__":
    unittest.main()
