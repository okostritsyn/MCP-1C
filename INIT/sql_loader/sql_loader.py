# -*- coding: utf-8 -*-
"""Streamlit UI: SQL-объекты базы (sql_structure.json -> 1c_sql_objects, полная перезапись) и структура хранения
базы 1С (storage.json -> 1c_db_storage, новая коллекция под алиасом)."""
import hashlib
import json
import re
from pathlib import Path

import streamlit as st
from qdrant_client import QdrantClient

import config
from parsers.sql_indexer import load_structure
from parsers.sql_structure import validate
from parsers.storage import StorageFormatError, normalize, read_bytes
from parsers.storage_indexer import (alias_target, analyze, changes_count, format_report, warnings_of,
                                     write as write_storage)


def available_sets():
    root = Path(config.OUT_SQL_DIR)
    return sorted(p.parent.name for p in root.glob("*/sql_structure.json")) if root.is_dir() else []


def storage_sets():
    root = Path(config.IN_SQL_DIR)
    return sorted(p.parent.name for p in root.glob(f"*/{config.STORAGE_FILE}")) if root.is_dir() else []


def qdrant() -> QdrantClient:
    return QdrantClient(host=config.QDRANT_HOST, port=config.QDRANT_PORT, timeout=300)


def show_collection():
    try:
        client = qdrant()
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


def sql_objects_tab():
    st.write("Тексты процедур, представлений, функций, триггеров и структура пользовательских таблиц "
             "для MCP 1c-rag. Загрузка **полностью перезаписывает** коллекцию.")
    st.subheader("📊 Текущая коллекция")
    show_collection()

    st.subheader("📁 Загрузка")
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


def show_storage():
    try:
        client = qdrant()
        target = alias_target(client, config.COLLECTION_STORAGE)
        if not target:
            st.info(f"Структуры хранения нет ({config.COLLECTION_STORAGE}) - MCP сопоставляет объекты 1С с "
                    f"таблицами только по представлениям снимка SQL.")
            return
        points = client.retrieve(target, ids=[0], with_payload=True)
        src = dict(points[0].payload or {}) if points else {}
        config_label = " ".join(x for x in (src.get("config_name") or "?", src.get("config_version")) if x)
        st.write(f"**{config.COLLECTION_STORAGE}** → {target}: {config_label}, выгружено {src.get('generated_at', '?')} UTC, "
                 f"загружено {src.get('loaded_at', '?')}; таблиц {src.get('tables', '?')}, полей {src.get('fields', '?')}")
        report = {"checks": src.get("checks") or {}, "changes": src.get("changes") or {}}
        for w in warnings_of(report):
            st.warning(w)
        changes = report["changes"]
        if changes and not changes.get("first_load"):
            st.write(f"Изменений при последней загрузке: {changes_count(changes)}")
    except Exception as e:
        st.warning(f"Qdrant недоступен: {e}")


def storage_tab():
    processor = Path(__file__).resolve().parent / config.STORAGE_PROCESSOR
    st.markdown(
        "Данные из `ПолучитьСтруктуруХраненияБазыДанных`. Файл формирует обработка "
        f"**{config.STORAGE_PROCESSOR}**.\n\n"
        f"Откройте обработку в 1С и выгрузите файл в `in_sql` (`<набор>/{config.STORAGE_FILE}`).\n\n"
        "**Обновляйте при каждом обновлении конфигурации в MCP** — реструктуризация меняет таблицы и колонки.")
    if processor.is_file():
        st.download_button(f"⬇️ Скачать {config.STORAGE_PROCESSOR}", processor.read_bytes(),
                           file_name=config.STORAGE_PROCESSOR, mime="application/octet-stream")
    else:
        st.warning(f"Обработки {config.STORAGE_PROCESSOR} нет в папке sql_loader.")
    st.subheader("📊 Текущая структура")
    show_storage()

    st.subheader("📁 Файл")
    sets = storage_sets()
    choice = st.selectbox(f"Набор из in_sql (<набор>/{config.STORAGE_FILE})", sets) if sets else None
    uploaded = st.file_uploader("…или файл storage.json", type=["json"], key="storage_upload")
    col_check, col_load = st.columns(2)
    check = col_check.button("🔍 Проверить", use_container_width=True)
    load = col_load.button("🚀 Загрузить", type="primary", use_container_width=True)
    if not (check or load):
        return
    try:
        if uploaded:
            data, set_name = uploaded.getvalue(), Path(uploaded.name).stem
        elif choice:
            data, set_name = (Path(config.IN_SQL_DIR) / choice / config.STORAGE_FILE).read_bytes(), choice
        else:
            st.error("Выберите набор или файл")
            return
        try:
            storage, parse_warnings = normalize(read_bytes(data))
        except StorageFormatError as e:
            st.error(f"❌ {e}. Коллекция не изменена.")
            return
        if uploaded and set_name.lower() == Path(config.STORAGE_FILE).stem.lower():
            # загруженный storage.json - отчёт в папку набора по имени конфигурации, а не out_sql/storage
            set_name = re.sub(r'[\\/:*?"<>|]', "_", storage["source"].get("config_name") or "") or set_name
        client = qdrant()
        report = analyze(storage, client, config.COLLECTION_STORAGE, config.COLLECTION_OBJECTS,
                         config.COLLECTION_META, config.COLLECTION_SQL, config.STORAGE_MATCH_MIN)
        text = format_report(report, parse_warnings)
        out_dir = Path(config.OUT_SQL_DIR) / set_name
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "storage_report.txt").write_text(text, encoding="utf-8")
        for w in warnings_of(report):
            st.warning(w)
        st.write(f"Изменений относительно текущей структуры: "
                 f"{'первая загрузка' if report['changes']['first_load'] else changes_count(report['changes'])}")
        with st.expander("Отчёт", expanded=not load):
            st.code(text, language=None)
        if load:
            bar = st.progress(0.0)
            name = write_storage(storage, report, client, config.COLLECTION_STORAGE, config.STORAGE_KEEP_PREVIOUS,
                                 file_md5=hashlib.md5(data).hexdigest(), log=st.info,
                                 progress=lambda done, total: bar.progress(done / total))
            st.success(f"✅ {config.COLLECTION_STORAGE} → {name}. Если структура загружена впервые - "
                       f"перезапустите MCP-сервер.")
    except Exception as e:
        st.error(f"❌ Ошибка: {e}")
        import traceback
        with st.expander("Подробности"):
            st.code(traceback.format_exc())


def main():
    st.set_page_config(page_title="Загрузчик SQL-объектов", page_icon="🗄️", layout="wide")
    st.title("🗄️ База SQL → Qdrant")

    st.sidebar.header("⚙️ Настройки")
    st.sidebar.write(f"**Qdrant:** {config.QDRANT_HOST}:{config.QDRANT_PORT}")
    st.sidebar.write(f"**Embedding:** {config.EMBEDDING_SERVICE_URL}")
    st.sidebar.write(f"**Коллекции:** {config.COLLECTION_SQL}, {config.COLLECTION_STORAGE}")
    st.sidebar.markdown("---")
    st.sidebar.info(
        "**Где взять sql_structure.json?**\n\n"
        "1) Выгрузите скрипты объектов вручную: SSMS → Tasks → Generate Scripts → «один файл на объект» "
        "или `export_sql_modules.ps1`, в папку `in_sql/WMS` (заменить целиком).\n\n"
        "2) `python parse_sql.py in_sql/WMS --name WMS` → `out_sql/WMS/sql_structure.json`.\n\n"
        "**storage.json** - обработка `ПолучениеСтруктуриБДВФайл.epf` (вкладка «Структура хранения») → `in_sql/WMS/storage.json`.")

    # Структура хранения есть у любой базы 1С, собственные SQL-объекты - не всегда
    tab_storage, tab_sql = st.tabs(["Структура хранения", "SQL-объекты"])
    with tab_storage:
        storage_tab()
    with tab_sql:
        sql_objects_tab()


main()
