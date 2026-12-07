# -*- coding: utf-8 -*-
"""Ручная проверка нарезки загрузчиком на распакованном архиве (в контейнере loader-1c, нужен сервис эмбеддингов):

    docker exec loader-1c python tests/smoke_token_cuts.py /app/temp_extracted Документ Волна

Печатает по модулям объекта: процедур, сколько процедур не поместилось в вектор, окон и способ нарезки
(по токенам / по символам, если сервис не отдал /tokenize).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import loader_cli  # noqa: E402

sys.modules["streamlit"] = loader_cli.FakeStreamlit(set())
import loader  # noqa: E402
from token_windows import fetch_tokenization  # noqa: E402


def main(parsed: str, obj_type: str, obj_name: str) -> int:
    parsed_dir = Path(parsed)
    metadata = loader.load_modules_metadata(parsed_dir)
    result = loader.process_object_modules(obj_type, obj_name, parsed_dir / "modules",
                                           modules_metadata=metadata)
    for mod in result["modules"]:
        items = mod["parsed"]["procedures"] + mod["parsed"]["functions"]
        by_tokens = all("embed_end" in it for it in items) if items else \
            "module_token_windows" in mod["parsed"]
        cut = sum(1 for it in items if it.get("embed_end", len(it["full_code"])) < len(it["full_code"]))
        # Тексты векторов - как в загрузке: процедуры и окна; длина в токенах вместе со служебными и префиксом
        texts = [loader.procedure_embedding_text(obj_type, obj_name, mod["module_name"], it) for it in items]
        texts += [loader.window_embedding_text(obj_type, obj_name, mod["module_name"], ch.get("procedure_name"),
                                               ch["code"]) for ch in mod["chunks"]]
        longest = 0
        if texts:
            tok = fetch_tokenization(loader.EMBEDDING_SERVICE_URL, texts)
            if tok:
                extra = tok["special_tokens"] + tok["prefix_tokens"]
                longest = max(r["count"] + extra for r in tok["results"])
        print(f"{mod['module_name']}: процедур {len(items)}, не поместилось в вектор {cut}, "
              f"окон {len(mod['chunks'])}, нарезка {'по токенам' if by_tokens else 'по символам'}, "
              f"самый длинный текст вектора {longest} токенов")
    if result.get("processing_errors"):
        print("ошибки:", result["processing_errors"])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
