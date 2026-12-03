"""Дополнения индекса 1c-rag (этап C плана доработки): payload-индексы, текст для эмбеддинга процедуры,
служебная коллекция 1c_meta с версией конфигурации. Используются loader.py и backfill_index.py."""
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Iterable, List, Optional, Tuple

from qdrant_client import QdrantClient
from qdrant_client.models import PayloadSchemaType, PointStruct

from config import COLLECTION_OBJECTS, COLLECTION_MODULES, COLLECTION_CHUNKS, COLLECTION_PROCEDURES

COLLECTION_META = os.getenv("COLLECTION_META", "1c_meta")

# Сколько символов кода процедуры идёт в эмбеддинг, если сервис не отдал токены (/tokenize, token_windows.py):
# основная нарезка - по токенам модели. Символы предела 512 токенов не гарантируют: замер e5 на WMS
# (tools/estimate_embeddings.py) - при 1300 символах длиннее 512 токенов 39% окон и 16% векторов процедур,
# при 1000 - около 1%, при 800 - ни одного. Запасной предел - 1000.
PROC_EMBED_MAX_CHARS = int(os.getenv("PROC_EMBED_MAX_CHARS", "1000"))

# Keyword-индексы для фильтров MatchValue/MatchAny сервера (без них Qdrant перебирает все точки).
# Полнотекстовый индекс не создаётся: search_code_text ищет точную подстроку без учёта регистра
# по кешу в памяти сервера, а токенизатор Qdrant (word/prefix) подстрок вида "[dbo].[Имя" не гарантирует.
PAYLOAD_INDEXES = {
    COLLECTION_OBJECTS: ["object_type", "object_name"],
    COLLECTION_MODULES: ["object_type", "object_name", "module_name"],
    # chunk_type - фильтр окон (search_in_chunks), procedure_key - group_by окон по процедуре (Г1)
    COLLECTION_CHUNKS: ["object_type", "object_name", "module_name", "chunk_type", "procedure_key"],
    COLLECTION_PROCEDURES: ["object_type", "object_name", "module_name", "procedure_name", "calls_to"],
}


PROC_COMMENT_MAX_CHARS = 300
_COMMENT_RULE_RE = re.compile(r"^[\s/\-=*_#~+]*$")  # разделители вида //////// или // -----


def procedure_comment(lines: List[str], start_line: int, max_chars: int = PROC_COMMENT_MAX_CHARS) -> str:
    """Г2: комментарий-шапка процедуры - строки // от start_line до объявления (парсер включает шапку
    и директивы &НаСервере в start_line). Без //, без строк-разделителей и пустых, не длиннее max_chars."""
    out = []
    for line in lines[max(start_line - 1, 0):]:
        s = line.strip()
        if not s or s.startswith("&"):
            continue
        if not s.startswith("//"):
            break  # объявление Процедура / Функция
        text = s.lstrip("/").strip()
        if text and not _COMMENT_RULE_RE.match(text):
            out.append(text)
    return "\n".join(out)[:max_chars].rstrip()


def ensure_payload_indexes(client: QdrantClient, log=print) -> None:
    """Создать недостающие keyword-индексы (идемпотентно)."""
    for collection, fields in PAYLOAD_INDEXES.items():
        if not client.collection_exists(collection):
            continue
        existing = client.get_collection(collection).payload_schema or {}
        for field in fields:
            if field in existing:
                continue
            client.create_payload_index(collection, field_name=field, field_schema=PayloadSchemaType.KEYWORD,
                                        wait=True)
            log(f"  индекс {collection}.{field} (keyword) создан")


# 5В-B: окна для хвостов длинных процедур - вектор процедуры видит лишь начало кода. Основная нарезка - по токенам
# (token_windows.py); здесь - запасная по символам: окно ~CHUNK_WINDOW_CHARS символов с перекрытием
# CHUNK_WINDOW_OVERLAP, границы - по строкам; первое окно начинается за CHUNK_WINDOW_OVERLAP до конца «головы».
CHUNK_WINDOW_CHARS = int(os.getenv("CHUNK_WINDOW_CHARS", "1000"))  # запасной, как PROC_EMBED_MAX_CHARS
CHUNK_WINDOW_OVERLAP = int(os.getenv("CHUNK_WINDOW_OVERLAP", "300"))


def code_windows(code: str, start: int = 0, size: int = CHUNK_WINDOW_CHARS,
                 overlap: int = CHUNK_WINDOW_OVERLAP) -> List[Tuple[int, int]]:
    """Окна [(начало, конец)] по символам code начиная с start; границы окон - начала строк."""
    windows = []
    n = len(code)
    pos = max(0, start)
    if pos:
        pos = code.rfind("\n", 0, pos) + 1  # к началу строки
    step = max(1, size - overlap)
    while pos < n:
        end = min(n, pos + size)
        if end < n:
            nl = code.rfind("\n", pos + 1, end)
            if nl > pos:
                end = nl + 1  # окно заканчивается целой строкой
        windows.append((pos, end))
        if end >= n:
            break
        nxt = pos + step
        nxt = code.rfind("\n", 0, nxt) + 1
        pos = nxt if nxt > pos else end
    return windows


def window_embedding_text(obj_type: str, obj_name: str, module_name: str, procedure_name: str | None,
                          code: str) -> str:
    """Текст для вектора окна: путь процедуры (или модуля) + код окна, без номеров строк."""
    head = f"{obj_type}.{obj_name}.{module_name}" + (f".{procedure_name}" if procedure_name else "")
    return f"{head}\n{code}"


def procedure_embedding_text(obj_type: str, obj_name: str, module_name: str, proc: Dict[str, Any]) -> str:
    """Текст для вектора процедуры: путь + начало кода (комментарий-шапка, сигнатура, первые строки тела).
    Модель всё равно видит только первые ~512 токенов - явно отдаём ей самое информативное."""
    code = proc.get('full_code', '') or ''
    head = f"{obj_type}.{obj_name}.{module_name}.{proc.get('name', '')}"
    # embed_end - по токенам модели (loader.plan_token_cuts); без него - запасной предел в символах
    return f"{head}\n{code[:proc.get('embed_end', PROC_EMBED_MAX_CHARS)]}"


def read_configuration_xml(path: Path) -> Dict[str, str]:
    """Name/Synonym/Version из Configuration.xml выгрузки."""
    try:
        text = Path(path).read_text(encoding='utf-8-sig', errors='replace')
    except OSError:
        return {}
    props = text.split('<Properties>', 1)[1] if '<Properties>' in text else text
    result = {}
    for tag, key in (("Name", "config_name"), ("Version", "config_version"), ("Vendor", "config_vendor")):
        m = re.search(rf"<{tag}>([^<]*)</{tag}>", props)
        if m:
            result[key] = m.group(1).strip()
    return result


def modules_code_md5(codes: Iterable[tuple]) -> str:
    """Отпечаток всего кода: md5 по отсортированным (путь, код) - не зависит от порядка и упаковки архива."""
    h = hashlib.md5()
    for path, code in sorted(codes):
        h.update(path.encode('utf-8'))
        h.update(b'\0')
        h.update(code.encode('utf-8'))
    return h.hexdigest()


def read_build_info(parsed_dir: Path) -> Dict[str, Any]:
    """build_info.json, который пишет парсер (имя/версия конфигурации, дата разбора)."""
    f = Path(parsed_dir) / "build_info.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            pass
    return {}


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def write_index_meta(client: QdrantClient, updates: Dict[str, Any]) -> Dict[str, Any]:
    """Служебная точка id=1 в коллекции 1c_meta (без векторов). Поля сливаются с уже записанными."""
    if not client.collection_exists(COLLECTION_META):
        client.create_collection(COLLECTION_META, vectors_config={})
    current = client.retrieve(COLLECTION_META, ids=[1], with_payload=True)
    payload = dict(current[0].payload) if current else {}
    payload.update({k: v for k, v in updates.items() if v is not None})
    client.upsert(COLLECTION_META, points=[PointStruct(id=1, vector={}, payload=payload)], wait=True)
    return payload
