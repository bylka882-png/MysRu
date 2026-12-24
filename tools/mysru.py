# -*- coding: utf-8 -*-
import re
import subprocess
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
TEXTS_DIR = ROOT_DIR / "texts"
RU_RELEASES_DIR = TEXTS_DIR / "ru"
MAIN_JSON = TEXTS_DIR / "ru_texts.json"
CONFIG_FILE = TOOLS_DIR / "config.json"

sys.path.insert(0, str(TOOLS_DIR))
from chg import apply_json_patch
from core.font import build_font_pak
from core.hsi import generate_history_html
from core.locres import json_to_locres, locres_to_json
from core.pak import (
    ensure_base_locres,
    ensure_repak,
    get_game_dir,
    install_to_mods,
    pack_translation,
)


def get_next_version() -> str:
    RU_RELEASES_DIR.mkdir(parents=True, exist_ok=True)
    versions = []
    for d in RU_RELEASES_DIR.iterdir():
        if d.is_dir():
            m = re.match(r"^v(\d+)\.(\d+)\.(\d+)$", d.name)
            if m:
                versions.append(tuple(map(int, m.groups())))
    if not versions:
        return "1.0.0"
    major, minor, patch = sorted(versions)[-1]
    return f"{major}.{minor}.{patch + 1}"


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    ans = input(f"{prompt} {hint}: ").strip().lower()
    if not ans:
        return default
    return ans in ("y", "yes", "д", "да")


def git_commit_ru_texts() -> None:
    if not (ROOT_DIR / ".git").exists():
        return

    status = subprocess.run(
        ["git", "-C", str(ROOT_DIR), "status", "--porcelain", "texts/ru_texts.json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if not status.stdout.strip():
        print("В texts/ru_texts.json нет незакоммиченных изменений.")
        return

    if not ask_yes_no("Закоммитить и отправить (push) изменения в texts/ru_texts.json?", default=True):
        return

    msg = input("Введите название коммита: ").strip()
    if not msg:
        print("Название коммита не введено — коммит отменён.")
        return

    subprocess.run(["git", "-C", str(ROOT_DIR), "add", "--", "texts/ru_texts.json"], check=True)
    res = subprocess.run(
        ["git", "-C", str(ROOT_DIR), "commit", "-m", msg, "--only", "texts/ru_texts.json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if res.returncode != 0:
        print(f"[ОШИБКА GIT COMMIT] {res.stderr.strip() or res.stdout.strip()}")
        return

    print(f"Коммит создан: {msg}")
    print("Отправка на GitHub (git push)...")
    push_res = subprocess.run(
        ["git", "-C", str(ROOT_DIR), "push"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if push_res.returncode == 0:
        print("Изменения успешно отправлены на GitHub!")
    else:
        print(f"[ОШИБКА GIT PUSH] {push_res.stderr.strip() or push_res.stdout.strip()}")


def cmd_release() -> None:
    repak = ensure_repak(TOOLS_DIR)
    game_dir = get_game_dir(CONFIG_FILE)
    base_locres = ensure_base_locres(TOOLS_DIR, repak, game_dir)

    next_ver = get_next_version()
    print("=" * 60)
    print("  Сборка релиза перевода MysRu")
    print("=" * 60)

    ver_in = input(f"Версия релиза (Enter = {next_ver}): ").strip() or next_ver
    ver_in = ver_in.lstrip("vV")
    out_dir = RU_RELEASES_DIR / f"v{ver_in}"

    # Опциональное применение JSON-правок через chg.py перед сборкой
    patch_in = input("JSON-файл с правками для chg.py (Enter = пропустить): ").strip().strip('"').strip("'")
    if patch_in:
        apply_json_patch(Path(patch_in).resolve(), MAIN_JSON)

    print(f"\n[1/2] Сборка Game.locres -> {out_dir}...")
    locres_out = json_to_locres(base_locres, MAIN_JSON, out_dir / "Game.locres")

    print(f"\n[2/2] Упаковка .pak и .sig -> {out_dir}...")
    pak_out, sig_out = pack_translation(repak, game_dir, locres_out, out_dir)

    print("\n" + "=" * 60)
    print(f"  Релиз v{ver_in} готов: {out_dir}")
    print("=" * 60)

    if ask_yes_no("Скопировать .pak и .sig в папку ~mods игры?", default=True):
        install_to_mods(game_dir, pak_out, sig_out)

    print()
    git_commit_ru_texts()


def cmd_font() -> None:
    repak = ensure_repak(TOOLS_DIR)
    game_dir = get_game_dir(CONFIG_FILE)

    print("Укажите пути к шрифтам (.ttf / .otf). Для доп. начертаний нажмите Enter.")
    reg_raw = input("Обязательно - Regular шрифт: ").strip().strip('"').strip("'")
    if not reg_raw:
        print("[ОШИБКА] Regular шрифт обязателен.")
        return

    bold_raw = input("Опционально - Bold шрифт: ").strip().strip('"').strip("'")
    med_raw = input("Опционально - Medium шрифт: ").strip().strip('"').strip("'")
    heavy_raw = input("Опционально - Heavy/ExtraBold шрифт: ").strip().strip('"').strip("'")

    out_raw = input(f"Папка вывода (Enter = {TOOLS_DIR}): ").strip().strip('"').strip("'")
    out_dir = Path(out_raw) if out_raw else TOOLS_DIR

    pak_out, sig_out = build_font_pak(
        repak=repak,
        game_dir=game_dir,
        out_dir=out_dir,
        regular=Path(reg_raw),
        bold=Path(bold_raw) if bold_raw else None,
        medium=Path(med_raw) if med_raw else None,
        heavy=Path(heavy_raw) if heavy_raw else None,
    )

    if ask_yes_no("Скопировать шрифтовой .pak и .sig в папку ~mods игры?", default=True):
        install_to_mods(game_dir, pak_out, sig_out)


def cmd_locres_to_json() -> None:
    repak = ensure_repak(TOOLS_DIR)
    game_dir = get_game_dir(CONFIG_FILE)
    default_src = ensure_base_locres(TOOLS_DIR, repak, game_dir)

    src_raw = input(f"Путь к .locres (Enter = {default_src.name}): ").strip().strip('"').strip("'")
    src = Path(src_raw) if src_raw else default_src

    default_dst = TOOLS_DIR / f"{src.stem}.json"
    dst_raw = input(f"Куда сохранить JSON (Enter = {default_dst}): ").strip().strip('"').strip("'")
    dst = Path(dst_raw) if dst_raw else default_dst

    locres_to_json(src, dst)


def cmd_json_to_locres() -> None:
    repak = ensure_repak(TOOLS_DIR)
    game_dir = get_game_dir(CONFIG_FILE)
    base_locres = ensure_base_locres(TOOLS_DIR, repak, game_dir)

    src_raw = input(f"Путь к JSON (Enter = {MAIN_JSON}): ").strip().strip('"').strip("'")
    src = Path(src_raw) if src_raw else MAIN_JSON

    default_dst = TOOLS_DIR / "Game_out.locres"
    dst_raw = input(f"Куда сохранить .locres (Enter = {default_dst}): ").strip().strip('"').strip("'")
    dst = Path(dst_raw) if dst_raw else default_dst

    json_to_locres(base_locres, src, dst)


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1].lower() == "release":
        cmd_release()
        return

    while True:
        print("\n" + "=" * 46)
        print("  MysRu Toolkit")
        print("=" * 46)
        print("  1) Собрать релиз (vX.Y.Z + ~mods + git commit)")
        print("  2) Применить JSON-правки к ru_texts.json (chg.py)")
        print("  3) Собрать .pak со шрифтом (FontSwap)")
        print("  4) Конвертировать .locres -> .json")
        print("  5) Конвертировать .json -> .locres")
        print("  6) Открыть историю изменений (hsi.py)")
        print("  0) Выход")
        print("=" * 46)

        choice = input("Выберите действие (0-6): ").strip()
        try:
            if choice == "1":
                cmd_release()
            elif choice == "2":
                apply_json_patch()
            elif choice == "3":
                cmd_font()
            elif choice == "4":
                cmd_locres_to_json()
            elif choice == "5":
                cmd_json_to_locres()
            elif choice == "6":
                use_main = ask_yes_no(f"Открыть историю для {MAIN_JSON.name}?", default=True)
                generate_history_html(MAIN_JSON if use_main else None)
            elif choice == "0":
                break
            else:
                print("Неверный выбор.")
        except Exception as e:
            print(f"\n[ОШИБКА] {e}")


if __name__ == "__main__":
    main()
