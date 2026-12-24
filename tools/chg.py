# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
DEFAULT_TARGET = ROOT_DIR / "texts" / "ru_texts.json"


def apply_json_patch(patch_path: Path | None = None, target_path: Path = DEFAULT_TARGET) -> int:
    if not target_path.is_file():
        raise FileNotFoundError(f"Основной файл перевода не найден: {target_path}")

    if patch_path is None:
        raw = input("Перетащите JSON-файл с правками сюда или введите путь: ").strip().strip('"').strip("'")
        if not raw:
            print("Путь не указан, отмена.")
            return 0
        patch_path = Path(raw).resolve()

    if not patch_path.is_file():
        raise FileNotFoundError(f"Файл правок не найден: {patch_path}")

    data = json.loads(target_path.read_text(encoding="utf-8"))
    fixes = json.loads(patch_path.read_text(encoding="utf-8"))

    if not isinstance(fixes, dict):
        raise ValueError("JSON с правками должен быть словарём формата {\"ключ\": \"новый текст\"}")

    changed = 0
    missing = []
    for k, v in fixes.items():
        key = str(k)
        if key not in data:
            missing.append(key)
            continue
        if data[key] != v:
            data[key] = v
            changed += 1

    with target_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")

    print(f"Готово! Применено правок из {patch_path.name}: {changed} из {len(fixes)}.")
    if missing:
        print(f"[ВНИМАНИЕ] Не найдены ключи в ru_texts.json: {', '.join(missing)}")
    return changed


if __name__ == "__main__":
    arg_patch = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
    apply_json_patch(arg_patch)
