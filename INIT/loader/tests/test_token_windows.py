# -*- coding: utf-8 -*-
"""Нарезка кода по токенам (token_windows.py).

    python -m unittest discover -s tests      (из INIT/loader)

Токенайзер-заглушка: токен = слово или символ-разделитель, смещения как у fast-токенайзера.
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from token_windows import TOKEN_MARGIN, embed_end, plan_items, token_budget, token_windows  # noqa: E402


def offsets(text):
    return [[m.start(), m.end()] for m in re.finditer(r"\w+|[^\w\s]", text)]


def tokens_in(text):
    return len(offsets(text))


def response(texts, max_tokens=60, special=2, prefix=3):
    return {"max_tokens": max_tokens, "special_tokens": special, "prefix_tokens": prefix,
            "results": [{"count": tokens_in(t), "offsets": offsets(t)} for t in texts]}


CODE = "\n".join(f"Строка{i} = Значение{i} + {i};" for i in range(60))  # 6 токенов на строку


class TokenWindowsTest(unittest.TestCase):
    def test_budget(self):
        tok = response([])
        self.assertEqual(token_budget(tok, 5), 60 - 2 - 3 - 5 - TOKEN_MARGIN)

    def test_short_code_fits(self):
        self.assertEqual(embed_end("А = 1;", offsets("А = 1;"), 10), len("А = 1;"))

    def test_windows_fit_budget_and_cover_tail(self):
        budget, overlap = 40, 30
        offs = offsets(CODE)
        end = embed_end(CODE, offs, budget)
        self.assertLess(end, len(CODE))
        self.assertLessEqual(tokens_in(CODE[:end]), budget)
        windows = token_windows(CODE, offs, end - overlap, budget, overlap)
        self.assertLessEqual(windows[0][0], end)            # хвост начинается не позже конца вектора
        self.assertEqual(windows[-1][1], len(CODE))         # и доходит до конца процедуры
        for (s, e), (s2, _) in zip(windows, windows[1:]):
            self.assertLess(s2, e)                          # окна перекрываются
            self.assertGreater(s2, s)                       # и движутся вперёд
        for s, e in windows:
            self.assertLessEqual(tokens_in(CODE[s:e]), budget)
            self.assertTrue(s == 0 or CODE[s - 1] == "\n")  # начало - с начала строки
            self.assertTrue(e == len(CODE) or CODE[e - 1] == "\n")

    def test_long_line_is_cut_inside(self):
        line = " ".join(f"с{i}" for i in range(100))
        windows = token_windows(line, offsets(line), 0, 20, 10)
        self.assertGreater(len(windows), 1)
        self.assertEqual(windows[-1][1], len(line))
        for s, e in windows:
            self.assertLessEqual(tokens_in(line[s:e]), 20)

    def test_plan_items(self):
        heads = ["Документ.Х.МодульОбъекта.Короткая", "Документ.Х.МодульОбъекта.Длинная"]
        codes = ["Процедура Короткая()\nКонецПроцедуры", CODE]
        plan = plan_items(response(heads + codes), heads, codes, overlap=30)
        self.assertEqual(plan[0], (len(codes[0]), []))
        end, windows = plan[1]
        self.assertLess(end, len(CODE))
        self.assertTrue(windows)

    def test_plan_whole_module(self):
        plan = plan_items(response(["Обработка.Х.МодульОбъекта", CODE]), ["Обработка.Х.МодульОбъекта"], [CODE],
                          overlap=30, whole=True)
        end, windows = plan[0]
        self.assertEqual(end, 0)
        self.assertEqual(windows[0][0], 0)
        self.assertEqual(windows[-1][1], len(CODE))


if __name__ == "__main__":
    unittest.main()
