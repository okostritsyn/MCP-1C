# -*- coding: utf-8 -*-
"""build_info.json объединения с расширениями.

    python -m unittest discover -s tests      (из INIT/parser)

раніше (виправлено): merged/ не содержал build_info.json - loader писал в 1c_meta пустые имя, версию и дату
разбора для конфигурации с расширениями.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from merge_config_with_extension import IntelligentConfigMerger  # noqa: E402
except ImportError as e:  # зависимости парсера не установлены локально
    IntelligentConfigMerger = None
    IMPORT_ERROR = e


def write_build_info(folder: Path, **info):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "build_info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")


@unittest.skipIf(IntelligentConfigMerger is None, "нет зависимостей парсера")
class MergeBuildInfoTest(unittest.TestCase):
    def merger(self, root: Path, main: Path, ext: Path, out: Path):
        m = IntelligentConfigMerger(str(main), str(ext), str(root / "unused"))
        m.main_output, m.ext_output, m.merged_output = main, ext, out
        out.mkdir(parents=True, exist_ok=True)
        return m

    def test_chain_of_extensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_build_info(root / "WMS", config_name="WMS", config_version="1.2.3", parsed_at="2026-12-01 10:00 UTC",
                             modules_code_md5="old")
            write_build_info(root / "Ext1", config_name="Расширение1", config_version="0.1")
            (root / "Ext2").mkdir()  # расширение без build_info - имя папки
            step0, step1 = root / "step0", root / "step1"
            (step0 / "modules" / "ОбщийМодуль").mkdir(parents=True)
            (step0 / "modules" / "ОбщийМодуль" / "М.bsl").write_text("﻿Процедура А()\nКонецПроцедуры\n",
                                                                     encoding="utf-8")

            self.merger(root, root / "WMS", root / "Ext1", step0).merge_build_info()
            self.merger(root, step0, root / "Ext2", step1).merge_build_info()

            info = json.loads((step1 / "build_info.json").read_text(encoding="utf-8"))
            self.assertEqual(info["config_name"], "WMS")
            self.assertEqual(info["config_version"], "1.2.3")
            self.assertEqual(info["parsed_at"], "2026-12-01 10:00 UTC")
            self.assertEqual(info["extensions"], [{"name": "Расширение1", "version": "0.1"}, {"name": "Ext2"}])
            self.assertIn("merged_at", info)
            # step1 без modules/ - отпечаток унаследован от step0, а step0 посчитал его по объединённому коду
            step0_info = json.loads((step0 / "build_info.json").read_text(encoding="utf-8"))
            self.assertNotEqual(step0_info["modules_code_md5"], "old")
            self.assertEqual(len(step0_info["modules_code_md5"]), 32)


if __name__ == "__main__":
    unittest.main()
