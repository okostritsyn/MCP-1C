# -*- coding: utf-8 -*-
"""Файли вивантаження конфігурації (tools/config_files.py): пошук теки вивантаження (config_dir), захист від
виходу за її межі (safe_path), об'єкт метаданих -> шляхи (object_paths, регістр імені), модуль індексу -> файл
(module_file / module_file_line: модулі об'єкта, менеджера, форм, команд, макетів, загальні модулі, модулі
конфігурації, зовнішні джерела даних), відбиток (fingerprint) і його зміна, manifest / manifest_json (фільтри
prefix, obj, summary), zip_bytes і full_zip_path.

Вивантаження - крихітна синтетична структура в тимчасовій теці; CONFIG_FILES_ROOT / CONFIG_NAME /
CONFIG_ZIP_CACHE_DIR / CONFIG_MANIFEST_TTL підміняються на модулі і відновлюються в tearDown.
Запуск з папки mcp: python -m unittest tests.test_config_files (або discover -s tests); без Qdrant і сервера,
потрібні залежності сервера (config.py, tools/__init__) - є в docker-образі."""
import hashlib
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Залежності сервера (qdrant_client, dotenv) є в образі mcp-server; локально без них - пропуск модуля
try:
    import dotenv, qdrant_client  # noqa: F401
except ImportError as e:
    raise unittest.SkipTest(f"немає залежності сервера {e.name} - запуск у контейнері (mcp/README.md)")

# test_sql_tools підставляє заглушку config без CONFIG_FILES_ROOT - модулю потрібен справжній
if not hasattr(sys.modules.get("config"), "CONFIG_FILES_ROOT"):
    sys.modules.pop("config", None)

from tools import config_files as cf  # noqa: E402
from tools.config_files import ConfigFilesError  # noqa: E402

CONF = "Conf"
# Відносний шлях -> вміст. Номенклатура2 - «сусід за префіксом» для перевірки фільтрів.
FILES = {
    "Configuration.xml": "<MetaDataObject><Configuration/></MetaDataObject>",
    "ConfigDumpInfo.xml": "<ConfigDumpInfo version=\"1\"/>",
    "Ext/SessionModule.bsl": "// модуль сеанса",
    "Catalogs/Номенклатура.xml": "<Catalog/>",
    "Catalogs/Номенклатура/Ext/ObjectModule.bsl": "Процедура ПередЗаписью(Отказ)\nКонецПроцедуры",
    "Catalogs/Номенклатура/Ext/ManagerModule.bsl": "// менеджер",
    "Catalogs/Номенклатура/Forms/ФормаЭлемента.xml": "<Form/>",
    "Catalogs/Номенклатура/Forms/ФормаЭлемента/Ext/Form/Module.bsl": "&НаКлиенте\nПроцедура П()\nКонецПроцедуры",
    "Catalogs/Номенклатура/Forms/ФормаСписка/Ext/Form.bin": "BIN",
    "Catalogs/Номенклатура/Forms/Форма_Подбора/Ext/Form/Module.bsl": "// форма з _ в імені",
    "Catalogs/Номенклатура/Commands/Печать/Ext/CommandModule.bsl": "// команда",
    "Catalogs/Номенклатура/Templates/Этикетка/Ext/Template.txt": "текст",
    "Catalogs/Номенклатура/Templates/Отчет/Ext/Template.xml": "<DataCompositionSchema/>",
    "Catalogs/Номенклатура2.xml": "<Catalog/>",
    "Catalogs/Номенклатура2/Ext/ObjectModule.bsl": "// інший довідник",
    "Documents/Заказ.xml": "<Document/>",
    "Documents/Заказ/Ext/ObjectModule.bsl": "// документ",
    "InformationRegisters/Цены/Ext/RecordSetModule.bsl": "// набір записів",
    "Constants/Валюта/Ext/ValueManagerModule.bsl": "// менеджер значення",
    "CommonModules/ОбщегоНазначения.xml": "<CommonModule/>",
    "CommonModules/ОбщегоНазначения/Ext/Module.bsl": "// загальний модуль",
    "CommonForms/Выбор/Ext/Form/Module.bsl": "// загальна форма",
    "CommonCommands/Обновить/Ext/CommandModule.bsl": "// загальна команда",
    "CommonTemplates/Схема/Ext/Template.xml": "<DataCompositionSchema/>",
    "ExternalDataSources/Склад/Tables/Остатки/Ext/ObjectModule.bsl": "// таблиця",
    "ExternalDataSources/Склад/Cubes/Продажи/Ext/ObjectModule.bsl": "// куб",
    "ExternalDataSources/Склад/Cubes/Продажи/DimensionTables/Товары/Ext/ObjectModule.bsl": "// таблиця вимірювань",
}


class DumpTest(unittest.TestCase):
    """Тимчасове вивантаження TMP/Conf і підміна налаштувань модуля."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cf_test_"))
        self.root = self.tmp / "root"
        self.base = self.root / CONF
        for rel, text in FILES.items():
            self.write(rel, text)
        self._saved = []
        self.patch("CONFIG_FILES_ROOT", str(self.root))
        self.patch("CONFIG_NAME", "")
        self.patch("CONFIG_ZIP_CACHE_DIR", str(self.tmp / "zip-cache"))
        self.patch("CONFIG_MANIFEST_TTL", 3600)
        self.clear_caches()

    def tearDown(self):
        for name, value in reversed(self._saved):
            setattr(cf, name, value)
        self.clear_caches()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def patch(self, name, value):
        self._saved.append((name, getattr(cf, name)))
        setattr(cf, name, value)

    @staticmethod
    def clear_caches():
        cf._fp_cache.clear()
        cf._manifest_cache.clear()
        cf._module_file_cache.clear()

    def write(self, rel: str, text: str) -> Path:
        p = self.base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def assertStatus(self, status, func, *args):
        with self.assertRaises(ConfigFilesError) as ctx:
            func(*args)
        self.assertEqual(ctx.exception.status, status, ctx.exception.message)
        return ctx.exception


# ---------------------------------------------------------------- тека вивантаження
class ConfigDirTest(DumpTest):
    def test_first_subdir_with_configuration(self):
        (self.root / "A").mkdir()  # без Configuration.xml - пропускається
        self.assertEqual(cf.config_dir(), self.base)

    def test_first_sorted_subdir_wins(self):
        (self.root / "B").mkdir()
        (self.root / "B" / "Configuration.xml").write_text("<x/>", encoding="utf-8")
        self.assertEqual(cf.config_dir().name, "B")

    def test_root_itself(self):
        (self.root / "Configuration.xml").write_text("<x/>", encoding="utf-8")
        self.assertEqual(cf.config_dir(), self.root)

    def test_config_name(self):
        (self.root / "B").mkdir()
        (self.root / "B" / "Configuration.xml").write_text("<x/>", encoding="utf-8")
        self.patch("CONFIG_NAME", CONF)
        self.assertEqual(cf.config_dir(), self.base)

    def test_config_name_missing(self):
        self.patch("CONFIG_NAME", "Нет")
        e = self.assertStatus(404, cf.config_dir)
        self.assertIn("CONFIG_NAME", e.message)

    def test_no_dump(self):
        self.patch("CONFIG_FILES_ROOT", str(self.tmp / "пусто"))
        self.assertStatus(404, cf.config_dir)


class SafePathTest(DumpTest):
    def test_inside(self):
        self.assertEqual(cf.safe_path("Catalogs/Номенклатура.xml"), (self.base / "Catalogs/Номенклатура.xml").resolve())
        self.assertEqual(cf.safe_path("Catalogs\\Номенклатура.xml"), (self.base / "Catalogs/Номенклатура.xml").resolve())
        self.assertEqual(cf.safe_path(""), self.base.resolve())
        self.assertEqual(cf.safe_path(None), self.base.resolve())
        # «..» всередині вивантаження допустимо
        self.assertEqual(cf.safe_path("Catalogs/../Documents/Заказ.xml"), (self.base / "Documents/Заказ.xml").resolve())

    def test_absolute_path_is_relative_to_dump(self):
        self.assertEqual(cf.safe_path("/etc/passwd"), (self.base / "etc/passwd").resolve())

    def test_traversal(self):
        for rel in ("..", "../root", "../../x", "Catalogs/../../x", "..\\..\\x", "Catalogs/../../" + CONF + "X/a"):
            with self.subTest(rel=rel):
                e = self.assertStatus(400, cf.safe_path, rel)
                self.assertIn("за межі", e.message)

    def test_sibling_with_same_prefix(self):
        # Conf2 починається з «Conf», але це інша тека - порівняння за parents, а не за рядком
        (self.root / (CONF + "2")).mkdir()
        self.assertStatus(400, cf.safe_path, f"../{CONF}2/secret.txt")

    def test_symlink_escape(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        try:
            os.symlink(outside, self.base / "link", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink недоступний")
        self.assertStatus(400, cf.safe_path, "link/file.txt")


# ---------------------------------------------------------------- об'єкт -> шляхи
class ObjectPathsTest(DumpTest):
    def test_russian_type(self):
        self.assertEqual(cf.object_paths("Справочник.Номенклатура"),
                         ("Справочник.Номенклатура", ["Catalogs/Номенклатура.xml", "Catalogs/Номенклатура"]))

    def test_folder_type_and_case(self):
        self.assertEqual(cf.object_paths(" catalogs.номенклатура "),
                         ("catalogs.Номенклатура", ["Catalogs/Номенклатура.xml", "Catalogs/Номенклатура"]))
        self.assertEqual(cf.object_paths("ДОКУМЕНТ.заказ")[1], ["Documents/Заказ.xml", "Documents/Заказ"])

    def test_only_folder_without_xml(self):
        self.assertEqual(cf.object_paths("ОбщаяКоманда.Обновить")[1],
                         ["CommonCommands/Обновить.xml", "CommonCommands/Обновить"])

    def test_configuration(self):
        for name in ("Конфигурация", "configuration"):
            self.assertEqual(cf.object_paths(name), ("Конфигурация", ["Configuration.xml", "Ext"]))

    def test_errors(self):
        self.assertIn("<Тип>.<Ім'я>", self.assertStatus(400, cf.object_paths, "Номенклатура").message)
        self.assertIn("Невідомий тип метаданих: Справка",
                      self.assertStatus(400, cf.object_paths, "Справка.Номенклатура").message)
        self.assertIn("Catalogs/Нет", self.assertStatus(404, cf.object_paths, "Справочник.Нет").message)
        self.assertStatus(404, cf.object_paths, "Отчет.Продажи")  # тека типу відсутня
        self.assertStatus(400, cf.object_paths, "")

    def test_traversal_outside_dump(self):
        self.assertStatus(400, cf.object_paths, "Справочник.../../../etc/passwd")

    def test_empty_name(self):
        # «Справочник.» інакше дало б шляхи Catalogs/.xml і Catalogs/ - усю теку типу (zip по obj - усі довідники)
        for obj in ("Справочник.", "Справочник. ", "Справочник.  "):
            with self.subTest(obj=obj):
                self.assertIn("ідентифікатором 1С", self.assertStatus(400, cf.object_paths, obj).message)

    def test_name_with_parent_dir(self):
        # Catalogs/../Documents/Заказ.xml - у межах вивантаження, але це документ, а не довідник
        for obj in ("Справочник.../Documents/Заказ", "Справочник.Номенклатура/Ext", "Справочник.Номенклатура\\..",
                    "Справочник..Номенклатура", "Справочник.1Номенклатура",
                    "Справочник.Номенк\nлатура"):
            with self.subTest(obj=obj):
                self.assertStatus(400, cf.object_paths, obj)

    def test_identifier_names_accepted(self):
        # звичайні імена 1С: кирилиця, латиниця, цифри не на початку, підкреслення
        self.assertEqual(cf.object_paths("Справочник.Номенклатура")[0], "Справочник.Номенклатура")
        self.assertStatus(404, cf.object_paths, "Справочник._Тест_2024_01")
        self.assertStatus(404, cf.object_paths, "Справочник.Item2")


# ---------------------------------------------------------------- модуль індексу -> файл
class ModuleFileTest(DumpTest):
    def test_mapping(self):
        bin_note = "обычная форма: код внутри Form.bin, текст модуля - get_module_full_code"
        dcs_note = "тексты запросов СКД собраны из XML - номера строк к файлу не относятся"
        cases = [
            (("Справочник", "Номенклатура", "МодульОбъекта"), ("Catalogs/Номенклатура/Ext/ObjectModule.bsl", "")),
            (("Справочник", "Номенклатура", "МодульМенеджера"), ("Catalogs/Номенклатура/Ext/ManagerModule.bsl", "")),
            (("Документ", "Заказ", "МодульОбъекта"), ("Documents/Заказ/Ext/ObjectModule.bsl", "")),
            (("РегистрСведений", "Цены", "МодульНабораЗаписей"),
             ("InformationRegisters/Цены/Ext/RecordSetModule.bsl", "")),
            (("Константа", "Валюта", "МодульМенеджераЗначения"), ("Constants/Валюта/Ext/ValueManagerModule.bsl", "")),
            (("Справочник", "Номенклатура", "МодульФормы_ФормаЭлемента"),
             ("Catalogs/Номенклатура/Forms/ФормаЭлемента/Ext/Form/Module.bsl", "")),
            (("Справочник", "Номенклатура", "МодульФормы_Форма_Подбора"),
             ("Catalogs/Номенклатура/Forms/Форма_Подбора/Ext/Form/Module.bsl", "")),
            (("Справочник", "Номенклатура", "МодульФормы_ФормаСписка"),
             ("Catalogs/Номенклатура/Forms/ФормаСписка/Ext/Form.bin", bin_note)),
            (("Справочник", "Номенклатура", "МодульКоманды_Печать"),
             ("Catalogs/Номенклатура/Commands/Печать/Ext/CommandModule.bsl", "")),
            (("Справочник", "Номенклатура", "Макет_Этикетка"),
             ("Catalogs/Номенклатура/Templates/Этикетка/Ext/Template.txt", "")),
            (("Справочник", "Номенклатура", "СКД_Отчет"),
             ("Catalogs/Номенклатура/Templates/Отчет/Ext/Template.xml", dcs_note)),
            (("ОбщийМодуль", "ОбщегоНазначения", "Модуль"), ("CommonModules/ОбщегоНазначения/Ext/Module.bsl", "")),
            (("ОбщаяФорма", "Выбор", "МодульФормы"), ("CommonForms/Выбор/Ext/Form/Module.bsl", "")),
            (("ОбщаяКоманда", "Обновить", "МодульКоманды"), ("CommonCommands/Обновить/Ext/CommandModule.bsl", "")),
            (("ОбщийМакет", "Схема", "СКД_Схема"), ("CommonTemplates/Схема/Ext/Template.xml", dcs_note)),
            (("Конфигурация", "", "МодульСеанса"), ("Ext/SessionModule.bsl", "")),
            (("ВнешнийИсточникДанных", "Склад", "Остатки.МодульОбъекта"),
             ("ExternalDataSources/Склад/Tables/Остатки/Ext/ObjectModule.bsl", "")),
            (("ВнешнийИсточникДанных", "Склад", "Продажи.МодульОбъекта"),
             ("ExternalDataSources/Склад/Cubes/Продажи/Ext/ObjectModule.bsl", "")),
            (("ВнешнийИсточникДанных", "Склад", "Продажи.Товары.МодульОбъекта"),
             ("ExternalDataSources/Склад/Cubes/Продажи/DimensionTables/Товары/Ext/ObjectModule.bsl", "")),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                self.assertEqual(cf.module_file(*args), expected)

    def test_not_found(self):
        for args in [("Справочник", "Номенклатура", "МодульМенеджераЗначения"),  # файлу немає
                     ("Справочник", "Нет", "МодульОбъекта"),
                     ("Неизвестный", "X", "МодульОбъекта"),
                     ("Конфигурация", "", "МодульВнешнегоСоединения"),
                     ("Конфигурация", "", "Чужой"),
                     ("Справочник", "Номенклатура", "ЧтоТо"),
                     ("Справочник", "Номенклатура", "МодульФормы_Нет"),
                     ("Справочник", "../../..", "МодульОбъекта"),  # вихід за межі -> не знайдено, без винятку
                     (None, None, None)]:
            with self.subTest(args=args):
                self.assertEqual(cf.module_file(*args), (None, ""))

    def test_no_dump(self):
        self.patch("CONFIG_FILES_ROOT", str(self.tmp / "пусто"))
        self.assertEqual(cf.module_file("Документ", "Заказ", "МодульОбъекта"), (None, ""))
        self.assertEqual(cf.module_file_line("Документ", "Заказ", "МодульОбъекта", 1, 2), "")

    def test_line(self):
        args = ("Документ", "Заказ", "МодульОбъекта")
        self.assertEqual(cf.module_file_line(*args, 10, 50), "Файл: Documents/Заказ/Ext/ObjectModule.bsl, строки 10-50")
        self.assertEqual(cf.module_file_line(*args, 7), "Файл: Documents/Заказ/Ext/ObjectModule.bsl, строка 7")
        self.assertEqual(cf.module_file_line(*args), "Файл: Documents/Заказ/Ext/ObjectModule.bsl")
        # примітка замість номерів рядків
        self.assertEqual(cf.module_file_line("Справочник", "Номенклатура", "МодульФормы_ФормаСписка", 1, 5),
                         "Файл: Catalogs/Номенклатура/Forms/ФормаСписка/Ext/Form.bin "
                         "(обычная форма: код внутри Form.bin, текст модуля - get_module_full_code)")
        self.assertEqual(cf.module_file_line("Документ", "Нет", "МодульОбъекта", 1, 5), "")

    def test_cache_reset_on_fingerprint_change(self):
        args = ("Документ", "Заказ", "МодульМенеджера")
        self.assertEqual(cf.module_file(*args), (None, ""))
        self.write("Documents/Заказ/Ext/ManagerModule.bsl", "// новий")
        self.assertEqual(cf.module_file(*args), (None, ""))  # відбиток той самий - результат з кешу
        self.write("ConfigDumpInfo.xml", "<ConfigDumpInfo version=\"2\"/>")
        self.assertEqual(cf.module_file(*args), ("Documents/Заказ/Ext/ManagerModule.bsl", ""))


# ---------------------------------------------------------------- відбиток і manifest
class FingerprintTest(DumpTest):
    def test_from_config_dump_info(self):
        name, fp = cf.fingerprint()
        self.assertEqual(name, CONF)
        self.assertEqual(fp, hashlib.sha1(FILES["ConfigDumpInfo.xml"].encode("utf-8")).hexdigest())
        # зміна інших файлів не змінює відбиток (він з ConfigDumpInfo.xml)
        self.write("Documents/Заказ/Ext/ObjectModule.bsl", "// змінено, інший розмір")
        self.assertEqual(cf.fingerprint()[1], fp)
        new = "<ConfigDumpInfo version=\"22\"/>"
        self.write("ConfigDumpInfo.xml", new)
        self.assertEqual(cf.fingerprint()[1], hashlib.sha1(new.encode("utf-8")).hexdigest())

    def test_without_config_dump_info(self):
        (self.base / "ConfigDumpInfo.xml").unlink()
        self.patch("CONFIG_MANIFEST_TTL", -1)  # перерахунок при кожному виклику
        fp = cf.fingerprint()[1]
        self.assertEqual(cf.fingerprint()[1], fp)
        self.write("Documents/Заказ/Ext/ObjectModule.bsl", "// змінено, інший розмір")
        fp2 = cf.fingerprint()[1]
        self.assertNotEqual(fp2, fp)
        self.write("Documents/Заказ/Ext/Новый.bsl", "")
        self.assertNotEqual(cf.fingerprint()[1], fp2)

    def test_without_config_dump_info_ttl(self):
        (self.base / "ConfigDumpInfo.xml").unlink()
        fp = cf.fingerprint()[1]
        self.write("Documents/Заказ/Ext/ObjectModule.bsl", "// змінено, інший розмір")
        self.assertEqual(cf.fingerprint()[1], fp)  # у межах TTL - з кешу
        self.patch("CONFIG_MANIFEST_TTL", -1)
        self.assertNotEqual(cf.fingerprint()[1], fp)


class ManifestTest(DumpTest):
    def paths(self, data):
        return [f["path"] for f in data["files"]]

    def test_manifest(self):
        m = cf.manifest()
        self.assertEqual(m["config"], CONF)
        self.assertEqual(m["fingerprint"], cf.fingerprint()[1])
        self.assertEqual([f[0] for f in m["files"]], sorted(FILES))
        self.assertEqual(m["total_size"], sum(len(t.encode("utf-8")) for t in FILES.values()))
        size = dict((f[0], f[1]) for f in m["files"])
        self.assertEqual(size["Ext/SessionModule.bsl"], len(FILES["Ext/SessionModule.bsl"].encode("utf-8")))

    def test_manifest_rebuilt_on_fingerprint_change(self):
        self.assertNotIn("Documents/Новый.xml", [f[0] for f in cf.manifest()["files"]])
        self.write("Documents/Новый.xml", "<Document/>")
        self.assertNotIn("Documents/Новый.xml", [f[0] for f in cf.manifest()["files"]])  # той самий відбиток
        self.write("ConfigDumpInfo.xml", "<ConfigDumpInfo version=\"3\"/>")
        self.assertIn("Documents/Новый.xml", [f[0] for f in cf.manifest()["files"]])

    def test_summary(self):
        self.assertEqual(cf.manifest_json(summary=True), {"config": CONF, "fingerprint": cf.fingerprint()[1]})

    def test_all_files(self):
        data = cf.manifest_json()
        self.assertEqual(data["files_count"], len(FILES))
        self.assertEqual(self.paths(data), sorted(FILES))
        self.assertNotIn("object", data)
        f = next(x for x in data["files"] if x["path"] == "Configuration.xml")
        self.assertEqual(set(f), {"path", "size", "mtime"})
        self.assertEqual(f["size"], len(FILES["Configuration.xml"]))

    def test_prefix(self):
        expected = sorted(p for p in FILES if p.startswith("Catalogs/Номенклатура/"))
        # регістр, зворотні слеші і крайні «/» не важливі; Номенклатура2 і Номенклатура.xml - не під префіксом
        for prefix in ("Catalogs/Номенклатура", "catalogs\\номенклатура\\", "/CATALOGS/НОМЕНКЛАТУРА/"):
            with self.subTest(prefix=prefix):
                data = cf.manifest_json(prefix=prefix)
                self.assertEqual(self.paths(data), expected)
                self.assertEqual(data["files_count"], len(FILES))  # загальна кількість, не відфільтрована
        self.assertEqual(self.paths(cf.manifest_json(prefix="Ext")), ["Ext/SessionModule.bsl"])
        self.assertEqual(self.paths(cf.manifest_json(prefix="Configuration.xml")), ["Configuration.xml"])
        self.assertEqual(self.paths(cf.manifest_json(prefix="Нет")), [])

    def test_object(self):
        data = cf.manifest_json(obj="справочник.номенклатура")
        self.assertEqual(data["object"], "справочник.Номенклатура")
        self.assertEqual(self.paths(data), sorted(p for p in FILES if p == "Catalogs/Номенклатура.xml"
                                                  or p.startswith("Catalogs/Номенклатура/")))
        self.assertNotIn("Catalogs/Номенклатура2.xml", self.paths(data))

    def test_object_has_priority_over_prefix(self):
        data = cf.manifest_json(prefix="Ext", obj="Документ.Заказ")
        self.assertEqual(self.paths(data), ["Documents/Заказ.xml", "Documents/Заказ/Ext/ObjectModule.bsl"])

    def test_object_errors(self):
        self.assertStatus(404, cf.manifest_json, None, "Документ.Нет")
        self.assertStatus(400, cf.manifest_json, None, "Нет")


# ---------------------------------------------------------------- архіви
class ZipTest(DumpTest):
    def read_zip(self, data: bytes):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return {n: z.read(n).decode("utf-8") for n in z.namelist()}

    def test_object_zip(self):
        _, paths = cf.object_paths("Документ.Заказ")
        content = self.read_zip(cf.zip_bytes(paths))
        self.assertEqual(content, {"Documents/Заказ.xml": "<Document/>",
                                   "Documents/Заказ/Ext/ObjectModule.bsl": "// документ"})

    def test_dir_recursive_and_missing_skipped(self):
        content = self.read_zip(cf.zip_bytes(["Catalogs/Номенклатура/Forms", "Нет/файла.xml", "Ext/SessionModule.bsl"]))
        self.assertEqual(sorted(content), sorted([p for p in FILES if p.startswith("Catalogs/Номенклатура/Forms/")]
                                                 + ["Ext/SessionModule.bsl"]))
        self.assertEqual(content["Catalogs/Номенклатура/Forms/ФормаСписка/Ext/Form.bin"], "BIN")

    def test_empty(self):
        self.assertEqual(self.read_zip(cf.zip_bytes([])), {})

    def test_traversal(self):
        self.assertStatus(400, cf.zip_bytes, ["Documents/Заказ.xml", "../../etc/passwd"])

    def test_full_zip(self):
        fp = cf.fingerprint()[1]
        target = cf.full_zip_path()
        self.assertEqual(target, self.tmp / "zip-cache" / f"{CONF}-{fp[:16]}.zip")
        with zipfile.ZipFile(target) as z:
            self.assertEqual(sorted(z.namelist()), sorted(FILES))
            self.assertEqual(z.read("Documents/Заказ/Ext/ObjectModule.bsl").decode("utf-8"), "// документ")
        # повторний виклик - той самий файл, без перебудови
        mtime = target.stat().st_mtime_ns
        self.assertEqual(cf.full_zip_path(), target)
        self.assertEqual(target.stat().st_mtime_ns, mtime)
        # зміна вивантаження - новий архів, старий видалено
        self.write("ConfigDumpInfo.xml", "<ConfigDumpInfo version=\"4\"/>")
        target2 = cf.full_zip_path()
        self.assertNotEqual(target2, target)
        self.assertFalse(target.exists())
        self.assertEqual([p.name for p in (self.tmp / "zip-cache").iterdir()], [target2.name])


if __name__ == "__main__":
    unittest.main()
