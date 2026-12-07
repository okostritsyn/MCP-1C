# -*- coding: utf-8 -*-
"""Г2: комментарий-шапка процедуры для payload comments (rag_extras.procedure_comment).
Нужен qdrant_client (импорт rag_extras) - запускать в контейнере loader-1c."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from rag_extras import procedure_comment
except ImportError:  # на хосте без qdrant_client
    procedure_comment = None

CODE = """Перем А;

////////////////////////////////////////////////////////////
// ОБРАБОТЧИКИ СОБЫТИЙ ФОРМЫ

// Служебный внос вынос денег
//
// Параметры:
//   Признак - Число
// + Kostrytsyn Oleg 3 мая 2023 г. #WMSN-897
&НаСервере
Процедура Внос(Признак) Экспорт
\t// комментарий в теле - не шапка
КонецПроцедуры

Функция БезШапки()
КонецФункции
""".split("\n")


@unittest.skipIf(procedure_comment is None, "нет qdrant_client - запускать в контейнере loader-1c")
class ProcedureCommentTest(unittest.TestCase):
    def test_header_as_is_without_rules(self):
        self.assertEqual(procedure_comment(CODE, 3),
                         "ОБРАБОТЧИКИ СОБЫТИЙ ФОРМЫ\nСлужебный внос вынос денег\nПараметры:\nПризнак - Число\n"
                         "+ Kostrytsyn Oleg 3 мая 2023 г. #WMSN-897")

    def test_stops_at_declaration(self):
        self.assertNotIn("теле", procedure_comment(CODE, 3))

    def test_no_header(self):
        self.assertEqual(procedure_comment(CODE, 16), "")

    def test_max_chars(self):
        self.assertEqual(procedure_comment(CODE, 3, max_chars=10), "ОБРАБОТЧИК")


if __name__ == "__main__":
    unittest.main()
