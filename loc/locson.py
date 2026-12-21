# -*- coding: utf-8 -*-
# Game.locres -> JSON {"0": "строка 0", "1": "строка 1", ...} (обратное к build_mod.py)
import json, os, sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from locres import parse

src = input("Введите путь до .locres файла: ").strip().strip('"')
if not os.path.isfile(src):
    print(f"Ошибка: файл не найден -> {src}")
    sys.exit(1)

dst = input("Введите путь, куда сохранить JSON (включая имя файла, например C:\\...\\Game.json): ").strip().strip('"')
if not dst:
    dst = os.path.join(BASE, "ru_texts.from_locres.json")

# Создаем целевую папку, если она ещё не существует
dst_dir = os.path.dirname(dst)
if dst_dir:
    os.makedirs(dst_dir, exist_ok=True)

magic, ver, st_off, total, ns_list, strings = parse(src)
texts = {str(i): s for i, (s, ref, enc) in enumerate(strings)}

with open(dst, "w", encoding="utf-8", newline="\n") as f:
    json.dump(texts, f, ensure_ascii=False, indent=0)

print(f"\nГотово! {src} -> {dst}")
print(f"Извлечено строк: {len(texts)} (ver {ver}, entries {total}, ns {len(ns_list)})")
