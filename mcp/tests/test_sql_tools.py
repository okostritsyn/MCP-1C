# -*- coding: utf-8 -*-
"""SQL-объекты (tools/sql_tools.py): слияние окон контекста (9.3), маркер выборки (9.4).
Запуск: python -m unittest discover -s tests из папки mcp (без Qdrant и сервера)."""
import re
import sys
import threading
import time
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

# config.py тянет dotenv и переменные окружения - для тестов достаточно заглушки
_config = types.ModuleType("config")
_config.COLLECTION_SQL, _config.SQL_INDEX, _config.SQL_TABLE_NAME_PATTERN, _config.NAME_INDEX_TTL = \
    "1c_sql_objects", "auto", "{type}_{name}", 600
sys.modules.setdefault("config", _config)

import sql_tools as st  # noqa: E402

OBJ = {"name": "P", "kind": "procedure",
       "text": "CREATE PROCEDURE dbo.P\nAS\nselect 1\nCREATE INDEX i\nselect Бонус\nselect 2"}


class FormatObjectTest(unittest.TestCase):
    def setUp(self):
        self._objects, self._copies = st.objects, st.copies_of
        st.objects = lambda client: {"items": [OBJ], "source": {}, "by_name": {}, "users": {}, "user_prefixes": []}
        st.copies_of = lambda client, name: []

    def tearDown(self):
        st.objects, st.copies_of = self._objects, self._copies

    def fmt(self, start=None, end=None):
        return st.format_object(None, OBJ, start, end, lambda name: [], lambda t, n: False)

    def test_whole_text_no_marker(self):
        out = self.fmt()
        self.assertIn("строки 1-6 из 6", out)
        self.assertNotIn("обрезано", out)
        self.assertNotIn("ℹ️", out)

    def test_range_is_not_truncation(self):
        out = self.fmt(2, 4)
        self.assertIn("ℹ️ показаны строки 2-4 из 6, далее ещё 2: get_sql_object_code(\"P\", start_line=5)", out)
        self.assertNotIn("⚠️ обрезано", out)

    def test_start_after_end(self):
        self.assertEqual(self.fmt(5, 2), "❌ start_line (5) больше end_line (2)")

    def test_start_beyond_text(self):
        self.assertIn("❌ start_line=7 за концом текста: текст dbo.P - строки 1-6", self.fmt(7))

    def test_server_cut_is_truncation(self):
        old = st.MAX_TEXT_LINES
        st.MAX_TEXT_LINES = 3
        try:
            self.assertIn("⚠️ обрезано: показаны строки 1-3 из 6", self.fmt())
        finally:
            st.MAX_TEXT_LINES = old


OBJ_MAP = {"name": "Q", "kind": "procedure", "file": "dbo.Q.StoredProcedure.sql",
           "text": "CREATE PROCEDURE dbo.Q\nAS\nselect 1\nselect 2\nselect 3",
           "line_map": [[1, 8], [4, 12]]}                    # файл: 8,9,10, GO на 11, 12,13


class LineNumbersTest(unittest.TestCase):
    """Номери рядків тексту SQL - як у файлі-скрипті (карта line_map від парсера)."""

    def setUp(self):
        self._objects, self._copies = st.objects, st.copies_of
        st.objects = lambda client: {"items": [OBJ_MAP], "source": {}, "by_name": {}, "users": {}, "user_prefixes": []}
        st.copies_of = lambda client, name: []

    def tearDown(self):
        st.objects, st.copies_of = self._objects, self._copies

    def fmt(self, o=OBJ_MAP, start=None, end=None):
        return st.format_object(None, o, start, end, lambda name: [], lambda t, n: False)

    def numbers(self, out):
        return [int(m.group(1)) for m in re.finditer(r"^\s*(\d+): ", out, re.M)]

    def test_line_numbers(self):
        self.assertEqual(st.line_numbers(OBJ_MAP), [8, 9, 10, 12, 13])
        self.assertEqual(st.line_numbers({"text": "a\nb"}), [1, 2])

    def test_whole_text(self):
        out = self.fmt()
        self.assertIn("## Текст (строки 8-13 из 13)", out)
        self.assertEqual(self.numbers(out), [8, 9, 10, 12, 13])
        self.assertNotIn("ℹ️ номера строк от CREATE", out)

    def test_range_over_removed_line(self):
        out = self.fmt(start=10, end=12)
        self.assertEqual(self.numbers(out), [10, 12])
        self.assertIn("## Текст (строки 10-12 из 13)", out)
        self.assertIn('ℹ️ показаны строки 10-12 из 13, далее ещё 1: get_sql_object_code("Q", start_line=13)', out)

    def test_start_in_header(self):
        self.assertEqual(self.numbers(self.fmt(start=1, end=9)), [8, 9])

    def test_range_without_text(self):
        self.assertEqual(self.fmt(start=11, end=11),
                         "❌ в строках 11-11 текста нет (шапка SSMS / GO): текст dbo.Q - строки 8-13")
        self.assertIn("текста нет", self.fmt(start=1, end=3))

    def test_start_beyond_text(self):
        self.assertIn("❌ start_line=14 за концом текста: текст dbo.Q - строки 8-13", self.fmt(start=14))

    def test_old_index_note(self):
        old = {k: v for k, v in OBJ_MAP.items() if k != "line_map"}
        self.assertIn("ℹ️ номера строк от CREATE: шапка SSMS не считается - с файлом не совпадают", self.fmt(old))

    def test_text_map_numbers(self):
        rows = st.text_map("update dbo.T set a = 1\nupdate dbo.T set a = 2", [5, 9])
        self.assertEqual([r.split()[0] for r in rows], ["5-9"])

    def test_search_text_old_index_note(self):
        old = {k: v for k, v in OBJ_MAP.items() if k != "line_map"}
        st.objects = lambda client: {"items": [old]}
        lines, _, _ = st.search_text(None, re.compile("select 3"), 10)
        self.assertIn("  ℹ️ номера строк от CREATE: шапка SSMS не считается - с файлом не совпадают", lines)

    def test_search_text_numbers(self):
        lines, _, _ = st.search_text(None, re.compile("select 3"), 10)
        self.assertTrue(any(l.strip().startswith(">13: select 3") for l in lines), lines)


class SearchTextTest(unittest.TestCase):
    def setUp(self):
        self._objects = st.objects
        st.objects = lambda client: {"items": [OBJ]}

    def tearDown(self):
        st.objects = self._objects

    def body(self, lines):
        return [l for l in lines if re.match(r"^\s*[> ]\d+:", l)]

    def test_overlapping_windows_merged(self):
        lines, total, _ = st.search_text(None, re.compile("select", re.I), 10, context=1)
        numbers = [int(re.search(r"(\d+):", l).group(1)) for l in self.body(lines)]
        self.assertEqual(total, 3)
        self.assertEqual(numbers, [2, 3, 4, 5, 6])              # без повторов
        self.assertEqual([l.lstrip()[0] for l in self.body(lines)], ["2", ">", "4", ">", ">"])

    def test_gap_marked(self):
        lines, _, _ = st.search_text(None, re.compile("^(CREATE PROCEDURE dbo.P|select 2)$"), 10, context=1)
        self.assertIn("   …", lines)

    def test_rest_in_object_has_call(self):
        lines, _, _ = st.search_text(None, re.compile("select", re.I), 1)
        self.assertTrue(any('object_name="P"' in l for l in lines), lines)


class _Point:
    def __init__(self, payload):
        self.payload = payload


class _Client:
    """Qdrant с одной коллекцией SQL: objects() строит по ней настоящие индексы (users и т.д.)."""
    def __init__(self, items):
        self.items = items

    def get_collection(self, name):
        return types.SimpleNamespace(points_count=len(self.items))

    def scroll(self, name, **kw):
        return [_Point(dict(o)) for o in self.items], None


def proc(name, copy_of=None, writes=(), ext=None, calls=(), modify_date=None):
    o = {"name": name, "kind": "procedure", "text": f"CREATE PROCEDURE {name}", "writes": list(writes),
         "calls": list(calls), "external_ops": ext or {}}
    if copy_of:
        o["copy_of"] = copy_of
    if modify_date:
        o["modify_date"] = modify_date
    return o


def func(name, copy_of=None):
    return dict(proc(name, copy_of), kind="function")


# Случай бенча 07.12 (T008): ЭкспортСтатистикаУпаковки3 - замена v1, а по имени - «копия»
PACK = [
    proc("ЭкспортСтатистикаУпаковки", writes=["ВерсииИнтеграцииОбъектов"]),
    proc("ЭкспортСтатистикаУпаковки2", "ЭкспортСтатистикаУпаковки", writes=["ВерсииИнтеграцииОбъектов"],
         ext={"WMS_MAIN_RW.wms_exchange.wms.СтатистикаУпаковки2": ["insert"],
              "WMS_MAIN_RW.wms_exchange.wms.BufferDataToDelete": ["insert"]}),
    proc("ЭкспортСтатистикаУпаковки3", "ЭкспортСтатистикаУпаковки", writes=["ВерсииИнтеграцииОбъектов"],
         ext={"WMS_MAIN_RW.wms_exchange.wms.СтатистикаУпаковки3": ["insert"],
              "WMS_MAIN_RW.wms_exchange.wms.BufferDataToDelete": ["insert"]}),
]
PACK_REFS = {  # кто в 1С упоминает имена: каждую версию вызывает свой отчёт, таблицу v3 читают киоск и мотивация
    "экспортстатистикаупаковки": ["Отчет.СтатистикаУпаковки"],
    "экспортстатистикаупаковки2": ["Отчет.СтатистикаУпаковки2"],
    "экспортстатистикаупаковки3": ["Отчет.СтатистикаУпаковки3"],
    "статистикаупаковки2": ["Отчет.СтатистикаУпаковки2"],
    "статистикаупаковки3": ["Отчет.СтатистикаУпаковки3", "Обработка.КиоскОПроделанныхРаботах",
                            "Отчет.ОтчетПоМотивации"],
}


class VersionsTest(unittest.TestCase):
    def setUp(self):
        st._cache.clear()
        self._refs, self._stamp = st._refs_1c, getattr(st, "_refs_stamp", None)
        self._retry = getattr(st, "VERSIONS_RETRY_SEC", None)

    def tearDown(self):
        st._cache.clear()
        if self._stamp is not None:
            st.set_refs_1c(self._refs, self._stamp)
            st.VERSIONS_RETRY_SEC = self._retry
        else:
            st.set_refs_1c(self._refs)

    def test_incomplete_refs_recomputed(self):
        """Дані 1С ще недоступні (None) - результат не кешується довше VERSIONS_RETRY_SEC."""
        st.set_refs_1c(lambda names: None)
        c = _Client(PACK)
        self.assertNotEqual(st.versions(c)[("procedure", "экспортстатистикаупаковки3")]["active"], "ЭкспортСтатистикаУпаковки3")
        st.VERSIONS_RETRY_SEC = 0
        st.set_refs_1c(lambda names: {k: v for k, v in PACK_REFS.items() if k in {n.lower() for n in names}})
        self.assertEqual(st.versions(c)[("procedure", "экспортстатистикаупаковки3")]["active"], "ЭкспортСтатистикаУпаковки3")

    def test_refs_exception_is_incomplete(self):
        def boom(names):
            raise RuntimeError("corpus")
        st.set_refs_1c(boom)
        c = _Client(PACK)
        st.versions(c)
        self.assertFalse(st.objects(c)["versions_entry"][2])     # (result, stamp, complete, time)

    def test_concurrent_calls_compute_once(self):
        """Холодний кеш і кілька запитів одночасно - корпус 1С сканується один раз, решта чекає результат."""
        calls = []

        def refs(names):
            calls.append(1)
            time.sleep(0.3)
            return {}
        st.set_refs_1c(refs)
        c = _Client(PACK)
        st.objects(c)
        threads = [threading.Thread(target=st.versions, args=(c,)) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(calls), 1)

    def test_recomputed_when_1c_stamp_changes(self):
        """Нове завантаження 1С (інший штамп) при тій самій кількості SQL-точок - версії перераховуються."""
        stamp = ["2026-12-01"]
        refs = {}
        st.set_refs_1c(lambda names: {k: v for k, v in refs.items() if k in {n.lower() for n in names}},
                       lambda: stamp[0])
        c = _Client(PACK)
        st.versions(c)
        refs.update(PACK_REFS)
        stamp[0] = "2026-12-09"
        self.assertEqual(st.versions(c)[("procedure", "экспортстатистикаупаковки3")]["active"], "ЭкспортСтатистикаУпаковки3")

    def client(self, items, refs=None):
        st.set_refs_1c(lambda names: {k: v for k, v in (refs or {}).items() if k in {n.lower() for n in names}})
        return _Client(items)

    def test_replacement_with_consumers_is_active(self):
        c = self.client(PACK, PACK_REFS)
        v = st.versions(c)
        info = v[("procedure", "экспортстатистикаупаковки3")]
        self.assertEqual(info["active"], "ЭкспортСтатистикаУпаковки3")
        self.assertEqual(info["members"][0], "ЭкспортСтатистикаУпаковки3")
        ev = info["evidence"]["ЭкспортСтатистикаУпаковки3"]
        # свой отчёт - вызывающий, а не читатель; общие таблицы (BufferDataToDelete, Версии...) не в счёт
        self.assertEqual(ev["outputs"], ["СтатистикаУпаковки3"])
        self.assertEqual([r for _, r in ev["consumers"]],
                         ["Обработка.КиоскОПроделанныхРаботах", "Отчет.ОтчетПоМотивации"])
        self.assertEqual(ev["score"], 3)
        # v1 і v2 викликає кожну свій звіт - використовуються, хоч діюча v3
        self.assertEqual(v[("procedure", "экспортстатистикаупаковки")]["status"], st.VERSION_USED)
        self.assertEqual(v[("procedure", "экспортстатистикаупаковки2")]["status"], st.VERSION_USED)

    def test_secondary_and_marks(self):
        c = self.client(PACK, PACK_REFS)
        v1, v3 = PACK[0], PACK[2]
        self.assertFalse(st.is_secondary(c, v1))          # прямо викликається - не згортається
        self.assertFalse(st.is_secondary(c, v3))
        self.assertEqual(st.primary_of(c, v1), "ЭкспортСтатистикаУпаковки3")
        # версии рассчитаны - « [копия X]» по имени не ставится: действующая v3 не выглядит копией v1
        self.assertEqual(st.version_mark(c, v1), "")
        self.assertEqual(st.version_mark(c, v3), "")

    def test_format_object_versions_block(self):
        c = self.client(PACK, PACK_REFS)
        out = st.format_object(c, PACK[0], None, None, lambda name: [], lambda t, n: False)
        line = next(l for l in out.splitlines() if l.startswith("Версии: "))
        self.assertTrue(line.startswith("Версии: ЭкспортСтатистикаУпаковки3, "), line)
        self.assertIn("ЭкспортСтатистикаУпаковки (этот объект)", line)
        for gone in ("⚠️", "✅", "ℹ️", "действующ", "устарела", "Копии:"):
            self.assertNotIn(gone, out)

    def test_plain_copy_without_mark(self):
        """Обычная копия X_old без вызовов при вызываемом X: X действует; версии рассчитаны - пометки нет,
        X_old по-прежнему вторична (после X и в «+ копий»)."""
        items = [proc("P"), proc("P_old", "P"), proc("Caller", calls=["P"])]
        c = self.client(items)
        self.assertEqual(st.versions(c)[("procedure", "p")]["active"], "P")
        self.assertEqual(st.version_mark(c, items[0]), "")
        self.assertEqual(st.version_mark(c, items[1]), "")
        self.assertTrue(st.is_secondary(c, items[1]))

    def test_direct_call_outweighs_readers(self):
        """Оригинал вызывает диспетчер; копия пишет таблицу с общим именем, которую читают трое - действует оригинал."""
        items = [proc("Экспорт_РН", ext={"x.wms.РН_*": ["insert"]}),
                 proc("Экспорт_РН_sleptsov", "Экспорт_РН", ext={"x.wms.РасходныеНакладные": ["insert"]}),
                 proc("Экспорт", calls=["Экспорт_РН"])]
        c = self.client(items, {"расходныенакладные": ["Обработка.А", "Обработка.Б", "Обработка.В"]})
        info = st.versions(c)[("procedure", "экспорт_рн")]
        self.assertEqual(info["active"], "Экспорт_РН")
        self.assertEqual(info["evidence"]["Экспорт_РН_sleptsov"]["key"], (0, 3))
        self.assertEqual(info["evidence"]["Экспорт_РН"]["key"], (1, 0))

    def test_tie_broken_by_modify_date(self):
        items = [proc("P", modify_date="2023-01-01T00:00:00"), proc("P2", "P", modify_date="2025-05-05T10:00:00")]
        c = self.client(items)
        info = st.versions(c)[("procedure", "p")]
        self.assertEqual((info["active"], info["reason"]), ("P2", "date"))
        out = st.format_object(c, items[0], None, None, lambda name: [], lambda t, n: False)
        self.assertIn("Версии: P2, P (этот объект)", out)
        self.assertNotIn("действующ", out)

    def test_unknown_without_usage_and_dates(self):
        items = [proc("P"), proc("P2", "P")]
        c = self.client(items)
        info = st.versions(c)[("procedure", "p2")]
        self.assertIsNone(info["active"])
        self.assertEqual(info["status"], st.VERSION_UNKNOWN)
        self.assertTrue(st.is_secondary(c, items[1]))          # как раньше - копия по имени
        self.assertFalse(st.is_secondary(c, items[0]))
        self.assertEqual(st.version_mark(c, items[1]), " [копия P]")   # не рассчитано - пометка по имени
        out = st.format_object(c, items[0], None, None, lambda name: [], lambda t, n: False)
        self.assertIn("Версии: P (этот объект), P2", out)
        self.assertNotIn("Действующ", out)

    def test_same_root_different_kinds(self):
        """Процедура X і функція X - різні сімейства: X_old - лише у процедури, X2 - лише у функції."""
        items = [proc("X"), proc("X_old", "X"), func("X"), func("X2", "X")]
        c = self.client(items)
        self.assertNotIn("X2", st.version_of(c, items[1])["members"])
        self.assertNotIn("X_old", st.version_of(c, items[3])["members"])
        self.assertEqual(st.version_of(c, items[2])["members"][0], "X")

    def test_copy_cycle_terminates(self):
        items = [proc("A", "B"), proc("B", "A")]
        self.assertIsInstance(st.versions(self.client(items)), dict)

    def test_copy_cycle_one_family(self):
        """Цикл copy_of (A -> B -> A, і X -> A): одне сімейство з коренем - найменшим ім'ям циклу."""
        for items in ([proc("A", "B"), proc("B", "A"), proc("X", "A")],
                      [proc("X", "A"), proc("B", "A"), proc("A", "B")],
                      [proc("X", "0Y"), proc("0Y", "A"), proc("A", "B"), proc("B", "A")]):   # ланцюжок до циклу
            st._cache.clear()
            c = self.client(items)
            infos = [st.version_of(c, o) for o in items]
            self.assertEqual({i["family"] for i in infos}, {"a"}, items)
            self.assertEqual(sorted(infos[0]["members"]), sorted(o["name"] for o in items))

    def test_called_version_never_stale(self):
        """Версію, яку прямо викликають (Отчет.А), не ховає діюча, обрана за датою: USED, не згортається."""
        items = [proc("P", modify_date="2023-01-01"), proc("P2", "P", modify_date="2025-01-01")]
        c = self.client(items, {"p": ["Отчет.А"], "p2": ["Отчет.Б"]})
        info = st.versions(c)[("procedure", "p")]
        self.assertEqual((info["active"], info["status"]), ("P2", st.VERSION_USED))
        self.assertFalse(st.is_secondary(c, items[0]))
        lines, _, _ = st.search_text(c, re.compile("CREATE"), 10, exclude_copies=True)  # «CREATE» - в обох текстах
        self.assertNotIn("копии объектов пропущены", "\n".join(lines))

    def test_used_version_first_despite_newer_date(self):
        items = [proc("P", modify_date="2023-01-01"), proc("P2", "P", modify_date="2025-01-01"),
                 proc("Caller", calls=["P"])]
        c = self.client(items)
        out = st.format_object(c, items[0], None, None, lambda name: [], lambda t, n: False)
        self.assertIn("Версии: P (этот объект), P2", out)      # используемая первой, несмотря на дату
        self.assertNotIn("ℹ️", out)

    def test_search_text_called_versions_not_folded(self):
        items = [dict(o, text=o["text"] + "\nselect Приведен") for o in PACK]
        c = self.client(items, PACK_REFS)
        lines, _, _ = st.search_text(c, re.compile("Приведен"), 10)
        summary = "\n".join(lines)
        self.assertNotIn("+ копий", summary)                  # усі три версії викликаються - жодна не згорнута
        for name in ("ЭкспортСтатистикаУпаковки (", "ЭкспортСтатистикаУпаковки2 (", "ЭкспортСтатистикаУпаковки3 ("):
            self.assertIn(name, summary)



class FindTest(unittest.TestCase):
    def setUp(self):
        st._cache.clear()

    def tearDown(self):
        st._cache.clear()

    def test_find_by_kind(self):
        """Однойменні функція й процедура: kind вибирає потрібну; без kind - перша, як раніше."""
        c = _Client([func("A3"), proc("A3")])
        self.assertEqual(st.find(c, "A3", kind="procedure")["kind"], "procedure")
        self.assertEqual(st.find(c, "A3")["kind"], "function")
        self.assertIsNone(st.find(c, "A3", kind="view"))


class ObjectsCacheTest(unittest.TestCase):
    """objects(): число точок - не частіше COUNT_CHECK_SEC; перебудова - у новий словник."""
    def setUp(self):
        st._cache.clear()
        self._check = st.COUNT_CHECK_SEC

    def tearDown(self):
        st.COUNT_CHECK_SEC = self._check
        st._cache.clear()

    def test_rebuild_keeps_old_dict(self):
        st.COUNT_CHECK_SEC = 0
        o1 = st.objects(_Client([proc("P")]))
        o2 = st.objects(_Client([proc("P"), proc("Q")]))
        self.assertIsNot(o1, o2)
        self.assertEqual([o["name"] for o in o1["items"]], ["P"])

    def test_count_checked_once_per_interval(self):
        c = _Client([proc("P")])
        calls = []
        orig = c.get_collection
        c.get_collection = lambda n: calls.append(n) or orig(n)
        for _ in range(3):
            st.objects(c)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
