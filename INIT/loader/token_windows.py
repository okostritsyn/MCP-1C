"""Нарезка кода для эмбеддингов по токенам модели (A2 плана исправлений 02.12).

Модель видит не больше max_tokens токенов (e5 - 512) вместе со служебными, префиксом задачи ("passage: ")
и путём процедуры; лишнее отбрасывает молча. Предел в символах этого не гарантирует: замер на WMS при 1300
символах - 39% окон и 16% векторов процедур длиннее 512 токенов. Поэтому сервис эмбеддингов отдаёт смещения
токенов (POST /tokenize), а здесь текст режется так, чтобы весь текст вектора попал в модель.

Без зависимостей загрузчика (Qdrant, Streamlit) - проверяется тестами tests/test_token_windows.py.
"""
import bisect
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Запас на расхождение токенизации кусков и целого текста (граница путь/код, начало окна с середины)
TOKEN_MARGIN = 8

_fallback_reported = False


def fetch_tokenization(url: str, texts: List[str], task: str = "retrieval.passage",
                       timeout: int = 60) -> Optional[Dict[str, Any]]:
    """Ответ /tokenize сервиса эмбеддингов или None (сервис старый, токенайзера нет, ошибка) - тогда
    загрузчик режет по символам. О переходе на символы сообщается один раз за процесс."""
    global _fallback_reported
    import requests
    reason = None
    try:
        resp = requests.post(f"{url}/tokenize", json={"texts": texts, "task": task, "offsets": True},
                             timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            if len(data.get("results", [])) == len(texts):
                return data
            reason = "ответ /tokenize не совпадает с запросом"
        else:
            reason = f"/tokenize: HTTP {resp.status_code}"
    except (requests.RequestException, ValueError) as e:
        reason = f"/tokenize: {e}"
    if not _fallback_reported:
        _fallback_reported = True
        print(f"⚠️ Нарезка кода по символам, а не по токенам ({reason})", file=sys.stderr, flush=True)
    return None


def token_budget(tok: Dict[str, Any], head_tokens: int) -> int:
    """Сколько токенов кода помещается в вектор: предел модели без служебных, префикса задачи и пути."""
    return max(16, int(tok["max_tokens"]) - int(tok["special_tokens"]) - int(tok.get("prefix_tokens", 0))
               - head_tokens - TOKEN_MARGIN)


def _fit_end(n: int, starts: Sequence[int], offsets: Sequence[Sequence[int]], pos: int, budget: int) -> int:
    """Конец (символ, не включая) части текста с позиции pos, которая укладывается в budget токенов;
    n - если укладывается вся."""
    i = bisect.bisect_left(starts, pos)
    j = i + budget
    if j >= len(offsets):
        return n
    return max(pos + 1, int(offsets[j - 1][1]))


def embed_end(code: str, offsets: Sequence[Sequence[int]], budget: int) -> int:
    """Сколько символов начала code идёт в вектор процедуры (len(code) - процедура помещается целиком)."""
    starts = [o[0] for o in offsets]
    return _fit_end(len(code), starts, offsets, 0, budget)


def token_windows(code: str, offsets: Sequence[Sequence[int]], start: int, budget: int,
                  overlap: int) -> List[Tuple[int, int]]:
    """Окна [(начало, конец)] по символам code с позиции start: каждое - не больше budget токенов,
    границы - по строкам (кроме строки длиннее окна), перекрытие ~overlap символов."""
    n = len(code)
    starts = [o[0] for o in offsets]
    windows: List[Tuple[int, int]] = []
    pos = max(0, start)
    if pos:
        pos = code.rfind("\n", 0, pos) + 1  # к началу строки
    while pos < n:
        end = _fit_end(n, starts, offsets, pos, budget)
        if end < n:
            nl = code.rfind("\n", pos + 1, end)
            if nl > pos:
                end = nl + 1  # окно заканчивается целой строкой
        windows.append((pos, end))
        if end >= n:
            break
        nxt = code.rfind("\n", 0, max(pos + 1, end - overlap)) + 1
        pos = nxt if nxt > pos else end
    return windows


def plan_items(tok: Dict[str, Any], heads: List[str], codes: List[str], overlap: int,
               whole: bool = False) -> List[Tuple[int, List[Tuple[int, int]]]]:
    """Для каждого кода: (символов в векторе процедуры, окна хвоста).

    tok - ответ /tokenize на тексты heads + codes (сначала пути, потом коды, в том же порядке).
    whole=True - модуль без процедур: вектора процедуры нет, окна по всему коду.
    """
    k = len(codes)
    results = tok["results"]
    plan = []
    for i, code in enumerate(codes):
        budget = token_budget(tok, results[i]["count"])
        offsets = results[k + i]["offsets"]
        if whole:
            plan.append((0, token_windows(code, offsets, 0, budget, overlap)))
            continue
        end = embed_end(code, offsets, budget)
        windows = token_windows(code, offsets, max(0, end - overlap), budget, overlap) if end < len(code) else []
        plan.append((end, windows))
    return plan
