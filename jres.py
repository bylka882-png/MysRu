# -*- coding: utf-8 -*-
import json, os, sys, hashlib

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import build

SRC = os.path.join(BASE, "loc", "Mystria", "Content", "Localization", "Game", "en", "Game.locres")

if not os.path.exists(SRC):
    raise FileNotFoundError(f"Оригинальный шаблон не найден рядом со скриптом: {SRC}")

json_path = input("Введите путь до файла JSON: ").strip().strip('"')
dst_path = input("Введите путь сохранения .locres (например, C:\\Users\\Arc\\Desktop\\Новая папка\\Game.locres): ").strip().strip('"')

dst_dir = os.path.dirname(dst_path)
if dst_dir:
    os.makedirs(dst_dir, exist_ok=True)

with open(json_path, encoding="utf-8") as f:
    texts = {int(k): v for k, v in json.load(f).items()}

assert set(texts) == set(range(2231)), "Ошибка: количество или индексы строк в JSON не совпадают (ожидается 0..2230)"

out = build.build(SRC, texts, dst_path)
r = build.parse(dst_path)

assert len(r[5]) == 2231
assert r[3] == 2484 and r[1] == 2 and len(r[4]) == 86

# every value roundtrips exactly
for i, (s, ref, enc) in enumerate(r[5]):
    assert s == texts[i], f"Несовпадение на индексе {i}"

print("built", dst_path)
print("bytes", len(out), "strings", len(r[5]), "sha256", hashlib.sha256(out).hexdigest())
