# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
DEFAULT_TARGET = ROOT_DIR / "texts" / "ru_texts.json"


def apply_json_patch(patch_source: Path | str | None = None, target_path: Path = DEFAULT_TARGET) -> int:
    if not target_path.is_file():
        raise FileNotFoundError(f"Основной файл перевода не найден: {target_path}")

    if patch_source is None:
        raw = input("Введите путь к JSON-файлу или вставьте JSON-строку с правками: ").strip()
        if not raw:
            print("Данные не указаны, отмена.")
            return 0
    elif isinstance(patch_source, Path):
        raw = str(patch_source)
    else:
        raw = patch_source.strip()

    if raw.startswith("{"):
        try:
            fixes = json.loads(raw)
            source_name = "вставленного JSON"
        except json.JSONDecodeError as e:
            raise ValueError(f"Ошибка разбора JSON-строки: {e}")
    else:
        clean_path = raw.strip('"').strip("'")
        patch_path = Path(clean_path).resolve()
        if not patch_path.is_file():
            raise FileNotFoundError(f"Файл правок не найден: {patch_path}")
        fixes = json.loads(patch_path.read_text(encoding="utf-8"))
        source_name = patch_path.name

    if not isinstance(fixes, dict):
        raise ValueError('JSON с правками должен быть словарём формата {"ключ": "новый текст"}')

    data = json.loads(target_path.read_text(encoding="utf-8"))

    to_change = []
    unchanged = 0
    missing = []

    for k, v in fixes.items():
        key = str(k)
        if key not in data:
            missing.append(key)
            continue
        if data[key] != v:
            to_change.append((key, data[key], v))
        else:
            unchanged += 1

    if missing:
        print(f"\n[ВНИМАНИЕ] Не найдены ключи в {target_path.name}: {', '.join(missing)}")

    if not to_change:
        print(f"Новых изменений нет (совпадает с текущим файлом: {unchanged} из {len(fixes)}).")
        return 0

    print("\n" + "=" * 60)
    print(f"Предпросмотр изменений ({len(to_change)} шт.):")
    print("=" * 60)
    for key, old_val, new_val in to_change:
        print(f"#{key}:")
        print(f"  Было:  {old_val}")
        print(f"  Стало: {new_val}")
        print("-" * 60)

    ans = input(f"Применить эти {len(to_change)} изменений к {target_path.name}? [Y/n]: ").strip().lower()
    if ans and ans not in ("y", "yes", "д", "да"):
        print("Применение правок отменено.")
        return 0

    for key, _, new_val in to_change:
        data[key] = new_val

    with target_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")

    print(f"Готово! Применено правок из {source_name}: {len(to_change)} из {len(fixes)}.")
    return len(to_change)


if __name__ == "__main__":
    arg_patch = sys.argv[1] if len(sys.argv) > 1 else None
    apply_json_patch(arg_patch)
