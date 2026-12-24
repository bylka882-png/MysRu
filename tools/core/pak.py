# -*- coding: utf-8 -*-
import json
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

try:
    import winreg
except ImportError:
    winreg = None

AES_KEY = "0xE8ACD09150D522C9E09557B658E0F5DB06E4BE459690A80CE47F7A716FA8B2ED"
PAK_NAME = "Mystria-WindowsNoEditor.pak"
SIG_NAME = "Mystria-WindowsNoEditor.sig"
GAME_FOLDER_NAME = "MysteriaOccultShadows"


def load_config(config_path: Path) -> dict:
    if config_path.is_file():
        try:
            return json.loads(config_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_config(config_path: Path, cfg: dict) -> None:
    config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def find_steam_game() -> Path | None:
    if winreg is None:
        return None
    steam_paths = []
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for subkey in (r"Software\Valve\Steam", r"SOFTWARE\WOW6432Node\Valve\Steam"):
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    val, _ = winreg.QueryValueEx(k, "SteamPath")
                    if val:
                        steam_paths.append(Path(val))
            except OSError:
                pass

    libraries = []
    for sp in steam_paths:
        if sp.exists():
            libraries.append(sp)
            vdf = sp / "steamapps" / "libraryfolders.vdf"
            if vdf.is_file():
                text = vdf.read_text(encoding="utf-8", errors="ignore")
                for match in re.findall(r'"path"\s+"([^"]+)"', text):
                    libraries.append(Path(match.replace("\\\\", "\\")))

    for lib in libraries:
        candidate = lib / "steamapps" / "common" / GAME_FOLDER_NAME
        if (candidate / "Mystria" / "Content" / "Paks" / PAK_NAME).is_file():
            return candidate.resolve()
    return None


def get_game_dir(config_path: Path) -> Path:
    cfg = load_config(config_path)
    saved = cfg.get("game_dir")
    if saved:
        p = Path(saved)
        if (p / "Mystria" / "Content" / "Paks" / PAK_NAME).is_file():
            return p

    detected = find_steam_game()
    if detected:
        print(f"Игра автоматически найдена в Steam: {detected}")
        cfg["game_dir"] = str(detected)
        save_config(config_path, cfg)
        return detected

    while True:
        raw = input("Укажите корневую папку игры (где лежит папка Mystria): ").strip().strip('"').strip("'")
        p = Path(raw)
        if (p / "Mystria" / "Content" / "Paks" / PAK_NAME).is_file():
            cfg["game_dir"] = str(p.resolve())
            save_config(config_path, cfg)
            return p.resolve()
        print(f"[ОШИБКА] Не найден {PAK_NAME} в {p}\\Mystria\\Content\\Paks")


def ensure_repak(tools_dir: Path) -> Path:
    repak = tools_dir / "repak.exe"
    if repak.is_file():
        return repak

    print("repak.exe не найден. Скачиваю релиз с GitHub...")
    zip_url = "https://github.com/trumank/repak/releases/download/v0.2.3/repak_cli-x86_64-pc-windows-msvc.zip"

    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "repak.zip"
        req = urllib.request.Request(zip_url, headers={"User-Agent": "MysRu-Tool"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            zip_path.write_bytes(resp.read())

        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.namelist():
                if member.lower().endswith("repak.exe"):
                    repak.write_bytes(zf.read(member))
                    print(f"repak.exe успешно загружен в {repak}")
                    return repak

    raise RuntimeError("В скачанном архиве не обнаружен repak.exe.")

def extract_file(repak: Path, game_pak: Path, inner_path: str, out_file: Path) -> None:
    res = subprocess.run(
        [str(repak), "--aes-key", AES_KEY, "get", str(game_pak), inner_path],
        capture_output=True,
    )
    if res.returncode != 0 or not res.stdout:
        raise RuntimeError(f"Ошибка извлечения {inner_path}: {res.stderr.decode(errors='ignore')}")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_bytes(res.stdout)


def ensure_base_locres(tools_dir: Path, repak: Path, game_dir: Path) -> Path:
    base_locres = tools_dir / "Game.locres"
    if base_locres.is_file() and base_locres.stat().st_size > 0:
        return base_locres

    print("Извлечение оригинального Game.locres из архива игры...")
    game_pak = game_dir / "Mystria" / "Content" / "Paks" / PAK_NAME
    extract_file(repak, game_pak, "Mystria/Content/Localization/Game/en/Game.locres", base_locres)
    print(f"Базовый шаблон сохранён: {base_locres}")
    return base_locres


def pack_translation(repak: Path, game_dir: Path, locres_file: Path, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pak_out = out_dir / "Mystria-WindowsNoEditor_Ru_P.pak"
    sig_out = out_dir / "Mystria-WindowsNoEditor_Ru_P.sig"
    base_sig = game_dir / "Mystria" / "Content" / "Paks" / SIG_NAME

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "Mystria" / "Content" / "Localization" / "Game" / "ru"
        stage.mkdir(parents=True)
        shutil.copy2(locres_file, stage / "Game.locres")

        res = subprocess.run([str(repak), "pack", tmp, str(pak_out)], capture_output=True, text=True)
        if res.returncode != 0 or not pak_out.is_file():
            raise RuntimeError(f"Ошибка repak при упаковке:\n{res.stdout}\n{res.stderr}")

    shutil.copy2(base_sig, sig_out)
    print(f"Упаковано: {pak_out.name} + {sig_out.name}")
    return pak_out, sig_out


def install_to_mods(game_dir: Path, pak_path: Path, sig_path: Path) -> None:
    mods_dir = game_dir / "Mystria" / "Content" / "Paks" / "~mods"
    mods_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(pak_path, mods_dir / pak_path.name)
    shutil.copy2(sig_path, mods_dir / sig_path.name)
    print(f"Мод установлен в игру: {mods_dir}")
