# -*- coding: utf-8 -*-
"""Синтакс-помічник 1С (tools/bsl_syntax_tools.py) - вивід параметрів методу (_format_parameters): ознака
обов'язковості, тип, опис без дубля «Тип: X .», обмеження довжини, жирне ім'я.

Дані - у форматі INIT/syntax_loader/structure.json. QdrantClient створюється під час імпорту модуля, але не
підключається; пошукові функції тут не викликаються.
Запуск (з теки mcp, у контейнері, де є залежності): python -m unittest tests.test_bsl_syntax_tools -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Залежності сервера (qdrant_client, dotenv) є в образі mcp-server; локально без них - пропуск модуля
try:
    import dotenv, qdrant_client  # noqa: F401
except ImportError as e:
    raise unittest.SkipTest(f"немає залежності сервера {e.name} - запуск у контейнері (mcp/README.md)")

# test_sql_tools підставляє заглушку config (unittest discover імпортує його раніше) - потрібен справжній
if not all(hasattr(sys.modules.get("config"), n) for n in ("COLLECTION_SYNTAX", "QDRANT_HOST")):
    sys.modules.pop("config", None)

from tools import bsl_syntax_tools as bs  # noqa: E402


class FormatParametersTest(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(bs._format_parameters([]), [])
        self.assertEqual(bs._format_parameters(None), [])

    def test_type_prefix_removed_from_description(self):
        params = [{"name": "<Строка> (обязательный)", "type": "Строка",
                   "description": "Тип: Строка . Исходная строка."},
                  {"name": "<ЧислоСимволов> (необязательный)", "type": "Число",
                   "description": "Тип: Число. Количество символов."}]
        self.assertEqual(bs._format_parameters(params), [
            "- `<Строка> (обязательный)` — Тип: `Строка`. Исходная строка.",
            "- `<ЧислоСимволов> (необязательный)` — Тип: `Число`. Количество символов.",
        ])

    def test_bold(self):
        self.assertEqual(bs._format_parameters([{"name": "<Значение> (обязательный)", "type": "Произвольный"}],
                                               bold=True),
                         ["- **<Значение> (обязательный)** — Тип: `Произвольный`"])

    def test_required_flag_appended_once(self):
        params = [{"name": "<Отбор>", "required": True}, {"name": "<Порядок>", "required": False},
                  {"name": "<Ключ> (обязательный)", "required": True},
                  {"name": "<Колонки> (необязательный)", "required": True},
                  {"name": "<БезПризнака>"}]
        self.assertEqual(bs._format_parameters(params), [
            "- `<Отбор> (обязательный)`", "- `<Порядок> (необязательный)`", "- `<Ключ> (обязательный)`",
            "- `<Колонки> (необязательный)`", "- `<БезПризнака>`"])

    def test_description_only_type(self):
        # опис - лише тип: після вирізання нічого не лишається
        self.assertEqual(bs._format_parameters([{"name": "<Ч>", "type": "Число", "description": "Тип: Число ."}]),
                         ["- `<Ч>` — Тип: `Число`"])

    def test_description_without_type_prefix_and_none(self):
        self.assertEqual(bs._format_parameters([{"name": "<А>", "description": "  Описание параметра.  "},
                                                {"name": "<Б>", "description": None}, {}]),
                         ["- `<А>`. Описание параметра.", "- `<Б>`", "- ``"])

    def test_long_description_truncated(self):
        line = bs._format_parameters([{"name": "<Текст>", "description": "я" * 500}])[0]
        self.assertEqual(line, "- `<Текст>`. " + "я" * 300)

    def test_type_with_dots_removed_whole(self):
        # У structure.json сотні описів з типом через крапку: «Тип: СправочникСсылка.<Имя справочника> ; ... .»;
        # розділювач типу й опису - « . » (крапки в імені типу без пробілу після себе)
        params = [{"name": "<Ссылка> (обязательный)", "type": "СправочникСсылка.<Имя справочника>",
                   "description": "Тип: СправочникСсылка.<Имя справочника> ; ДокументСсылка.<Имя документа> . "
                                  "Ссылка измененного объекта."}]
        self.assertEqual(bs._format_parameters(params), [
            "- `<Ссылка> (обязательный)` — Тип: `СправочникСсылка.<Имя справочника>`. Ссылка измененного объекта."])

    def test_type_prefix_formats_from_help(self):
        cases = {
            # «Тип: X.» без пробілу перед крапкою (495 описів у довідці)
            "Тип: Произвольный. Значение, для типа которого нужно получить тип XML.":
                "Значение, для типа которого нужно получить тип XML.",
            "Тип: ОбъектМетаданных: Куб , ОбъектМетаданных: ТаблицаИзмерения . Объект метаданных.":
                "Объект метаданных.",
            "Тип: ПерерасчетЗапись.<Имя перерасчета> . Запись. Вторая фраза.": "Запись. Вторая фраза.",
            # лише тип без опису - опис порожній
            "Тип: Неопределено ; Null ; Булево": "",
            "Тип: Строка .": "",
            # без префікса - не чіпаємо
            "Имя поля. Тип: Строка.": "Имя поля. Тип: Строка.",
        }
        for description, expected in cases.items():
            with self.subTest(description=description):
                line = bs._format_parameters([{"name": "<П>", "description": description}])[0]
                self.assertEqual(line, "- `<П>`" + (f". {expected}" if expected else ""))


if __name__ == "__main__":
    unittest.main()
