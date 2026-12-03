# -*- coding: utf-8 -*-
"""Мини-архив парсера из нескольких объектов распакованного архива - для ручной проверки загрузчика
на одноразовом Qdrant (A3, A6, A7, A8):

    python tests/make_mini_archive.py /app/temp_extracted /tmp/a7/mini.zip Документ.Волна ОбщийМодуль.ОбщегоНазначения
"""
import csv
import io
import json
import sys
import zipfile
from pathlib import Path


def main(src: str, dst: str, *keys: str) -> int:
    root = Path(src)
    wanted = {tuple(k.split(".", 1)) for k in keys}
    with open(root / "objects.csv", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = [r for r in reader if (r["object_type"], r["object_name"]) in wanted]
        fields = reader.fieldnames
    meta = [m for m in json.loads((root / "modules_metadata.json").read_text(encoding="utf-8"))
            if (m["object_type"], m["object_name"]) in wanted]
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("objects.csv", out.getvalue())
        z.writestr("modules_metadata.json", json.dumps(meta, ensure_ascii=False))
        if (root / "build_info.json").exists():
            z.write(root / "build_info.json", "build_info.json")
        for t, n in wanted:
            for sub in ("modules", "metadata"):
                d = root / sub / t / n
                for f in (d.rglob("*") if d.exists() else []):
                    if f.is_file():
                        z.write(f, f.relative_to(root).as_posix())
            for f in (root / "metadata" / t).glob(f"{n}.*"):
                z.write(f, f.relative_to(root).as_posix())
    print(f"{dst}: объектов {len(rows)}, модулей {len(meta)}")
    return 0 if len(rows) == len(wanted) else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
