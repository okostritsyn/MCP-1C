# -*- coding: utf-8 -*-
"""Streamlit UI: загрузка sql_structure.json в Qdrant (коллекция 1c_sql_objects, полная перезапись)."""
import json
from pathlib import Path

import streamlit as st
from qdrant_client import QdrantClient

import config
from parsers.sql_indexer import load_structure
from parsers.sql_structure import validate


def available_sets():
    root = Path(config.OUT_SQL_DIR)
    return sorted(p.parent.name for p in root.glob("*/sql_structure.json")) if root.is_dir() else []


def show_collection():
    try:
        client = QdrantClient(host=config.QDRANT_HOST, port=config.QDRANT_PORT)
        if not client.collection_exists(config.COLLECTION_SQL):
            st.info(f"Коллекции {config.COLLECTION_SQL} нет - SQL-инструменты MCP выключены.")
            return
        info = client.get_collection(config.COLLECTION_SQL)
        first = client.retrieve(config.COLLECTION_SQL, ids=[1], with_payload=["source"])
        src = (first[0].payload or {}).get("source", {}) if first else {}
        st.write(f"**{config.COLLECTION_SQL}:** {info.points_count} объектов; база {src.get('database', '?')}, "
                 f"снимок {src.get('snapshot_date', '?')} ({src.get('mode', '?')})")
        if src.get("objects_by_kind"):
            st.write(src["objects_by_kind"])
    except Exception as e:
        st.warning(f"Qdrant недоступен: {e}")


def main():
    st.set_page_config(page_title="Загрузчик SQL-объектов", page_icon="🗄️", layout="wide")
    st.title("🗄️ SQL-объекты базы → Qdrant")
    st.write("Тексты процедур, представлений, функций, триггеров и структура пользовательских таблиц "
             "для MCP 1c-rag. Загрузка **полностью перезаписывает** коллекцию.")

    st.sidebar.header("⚙️ Настройки")
    st.sidebar.write(f"**Qdrant:** {config.QDRANT_HOST}:{config.QDRANT_PORT}")
    st.sidebar.write(f"**Embedding:** {config.EMBEDDING_SERVICE_URL}")
    st.sidebar.write(f"**Коллекция:** {config.COLLECTION_SQL}")
    st.sidebar.markdown("---")
    st.sidebar.info(
        "**Где взять sql_structure.json?**\n\n"
        "1) Выгрузите скрипты объектов вручную: SSMS → Tasks → Generate Scripts → «один файл на объект» "
        "или `export_sql_modules.ps1`, в папку `in_sql/WMS` (заменить целиком).\n\n"
        "2) `python parse_sql.py in_sql/WMS --name WMS` → `out_sql/WMS/sql_structure.json`.")

    st.header("📊 Текущая коллекция")
    show_collection()

    st.header("📁 Загрузка")
    sets = available_sets()
    choice = st.selectbox("Набор из out_sql", sets) if sets else None
    uploaded = st.file_uploader("…или файл sql_structure.json", type=["json"])
    if st.button("🚀 Загрузить (коллекция будет перезаписана)", type="primary", use_container_width=True):
        try:
            if uploaded:
                structure = json.load(uploaded)
            elif choice:
                structure = json.loads((Path(config.OUT_SQL_DIR) / choice / "sql_structure.json")
                                       .read_text(encoding="utf-8"))
            else:
                st.error("Выберите набор или файл")
                return
            error = validate(structure)
            if error:
                st.error(f"❌ {error}. Коллекция не изменена.")
                return
            src = structure["source"]
            st.write(f"База **{src.get('database')}**, снимок {src.get('snapshot_date')}, "
                     f"объектов {len(structure['objects'])}: {src.get('objects_by_kind')}")
            bar = st.progress(0.0)
            stats = load_structure(structure, config.QDRANT_HOST, config.QDRANT_PORT,
                                   config.EMBEDDING_SERVICE_URL, config.COLLECTION_SQL,
                                   config.EMBEDDING_BATCH_SIZE, log=st.info,
                                   progress=lambda done, total: bar.progress(done / total))
            st.success(f"✅ Загружено объектов: {stats['objects']}. Если коллекция создана впервые - "
                       f"перезапустите MCP-сервер, чтобы включились SQL-инструменты.")
        except Exception as e:
            st.error(f"❌ Ошибка: {e}")
            import traceback
            with st.expander("Подробности"):
                st.code(traceback.format_exc())


main()
