#!/usr/bin/env python3
"""Build a patch pak that replaces every UI font of Mysteria ~Occult Shadows~ with another font."""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONT_DIR_REL = Path("Mystria/Content/MystiraGame/UI/font")
AES_KEY = "0xE8ACD09150D522C9E09557B658E0F5DB06E4BE459690A80CE47F7A716FA8B2ED"

FACES = {
    "msyh": "regular",
    "MSYHBD": "bold",
    "MSYHL": "regular",
    "SourceHanSansCN-Regular": "regular",
    "SourceHanSansCN-Normal": "regular",
    "SourceHanSansCN-Light": "regular",
    "SourceHanSansCN-ExtraLight": "regular",
    "SourceHanSansCN-Medium": "medium",
    "SourceHanSansCN-Bold": "bold",
    "SourceHanSansCN-Heavy": "heavy",
    "文泉驿微米黑": "regular",
    "文泉驿等宽微米黑": "regular",
    "文泉驿正黑": "bold",
    "文泉驿等宽正黑": "bold",
}

SFNT_MAGICS = {b"\x00\x01\x00\x00": "TTF", b"true": "TTF", b"OTTO": "OTF"}


def check_font(path: Path) -> bytes:
    if not path.is_file():
        sys.exit(f"Шрифт не найден: {path}")
    data = path.read_bytes()
    magic = data[:4]
    if magic == b"ttcf":
        sys.exit(f"{path}: коллекции TTC не поддерживаются, выберите одиночный TTF/OTF")
    if magic not in SFNT_MAGICS:
        sys.exit(f"{path}: файл не является TTF или OTF шрифтом")
    return data


def extract_from_pak(repak: Path, game_pak: Path, inner_path: str, out_file: Path) -> None:
    res = subprocess.run(
        [str(repak), "--aes-key", AES_KEY, "get", str(game_pak), inner_path],
        capture_output=True,
    )
    if res.returncode != 0 or not res.stdout:
        sys.exit(f"Не удалось извлечь {inner_path} из архива игры:\n{res.stderr.decode(errors='ignore')}")
    out_file.write_bytes(res.stdout)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("regular", type=Path, help="regular weight TTF/OTF")
    ap.add_argument("--bold", type=Path, help="bold weight (default: regular)")
    ap.add_argument("--medium", type=Path, help="medium weight (default: regular)")
    ap.add_argument("--heavy", type=Path, help="heavy/black weight (default: bold)")
    ap.add_argument("--out", type=Path, default=HERE, help="папка вывода (по умолчанию: рядом со скриптом)")
    ap.add_argument("--paks", type=Path, default=HERE, help="папка Paks игры")
    args = ap.parse_args()

    paks = args.paks.resolve()
    repak = HERE / "repak.exe"
    if not repak.exists():
        repak = paks / "repak.exe"

    game_pak = paks / "Mystria-WindowsNoEditor.pak"
    base_sig = paks / "Mystria-WindowsNoEditor.sig"
    game_font_dir = paks / "Mystria-WindowsNoEditor" / FONT_DIR_REL

    for required in (repak, base_sig):
        if not required.exists():
            sys.exit(f"Не найден обязательный файл: {required}")

    if not game_font_dir.exists() and not game_pak.exists():
        sys.exit(f"Не найдены ни распакованные шрифты ({game_font_dir}), ни архив игры ({game_pak})")

    fonts = {
        "regular": (args.regular, check_font(args.regular)),
        "bold": (args.bold, check_font(args.bold)) if args.bold else None,
        "medium": (args.medium, check_font(args.medium)) if args.medium else None,
        "heavy": (args.heavy, check_font(args.heavy)) if args.heavy else None,
    }
    fonts["bold"] = fonts["bold"] or fonts["regular"]
    fonts["medium"] = fonts["medium"] or fonts["regular"]
    fonts["heavy"] = fonts["heavy"] or fonts["bold"]

    args.out.mkdir(parents=True, exist_ok=True)
    pak_path = args.out / "Mystria-WindowsNoEditor_FontSwap_P.pak"

    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / FONT_DIR_REL
        dest.mkdir(parents=True)
        for face, weight in FACES.items():
            for ext in (".uasset", ".uexp"):
                filename = f"{face}{ext}"
                src = game_font_dir / filename
                dst_file = dest / filename
                if src.exists():
                    shutil.copyfile(src, dst_file)
                else:
                    inner = f"Mystria/Content/MystiraGame/UI/font/{filename}"
                    extract_from_pak(repak, game_pak, inner, dst_file)
            (dest / f"{face}.ufont").write_bytes(fonts[weight][1])

        result = subprocess.run(
            [str(repak), "pack", tmp, str(pak_path), "--mount-point", "../../../", "--version", "V8B", "--quiet"],
            capture_output=True, text=True,
        )
        if result.returncode != 0 or not pak_path.exists():
            sys.exit(f"Ошибка repak при сборке:\n{result.stdout}\n{result.stderr}")

    listed = subprocess.run([str(repak), "list", str(pak_path)], capture_output=True, text=True, check=True).stdout
    entries = [line for line in listed.splitlines() if line.strip()]
    expected = len(FACES) * 3
    if len(entries) != expected:
        sys.exit(f"Ошибка проверки архива: найдено {len(entries)} файлов, ожидалось {expected}")

    sig_path = pak_path.with_suffix(".sig")
    shutil.copyfile(base_sig, sig_path)

    print("Начертания: " + ", ".join(f"{w}={fonts[w][0].name}" for w in ("regular", "bold", "medium", "heavy")))
    print(f"Готов .pak: {pak_path} ({pak_path.stat().st_size / 1024 / 1024:.2f} МБ, {len(entries)} файлов)")
    print(f"Готов .sig: {sig_path}")


if __name__ == "__main__":
    main()
