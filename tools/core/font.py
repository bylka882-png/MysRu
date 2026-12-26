# -*- coding: utf-8 -*-
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from core.pak import PAK_NAME, SIG_NAME, extract_file

FONT_DIR_REL = Path("Mystria/Content/MystiraGame/UI/font")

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


def _extract_font_slug(font_path: Path, custom_name: str | None = None) -> str:
    raw = custom_name.strip() if custom_name else font_path.stem
    if not custom_name:
        raw = re.sub(
            r"[-_\s]*(regular|normal|book|text|roman|medium|bold|light|heavy|extrabold|semibold)$",
            "",
            raw,
            flags=re.IGNORECASE,
        )
    cleaned = re.sub(r"[^A-Za-z0-9А-Яа-яЁё]+", "", raw)
    return cleaned or "Custom"


def validate_font(path: Path) -> bytes:
    if not path.is_file():
        raise FileNotFoundError(f"Шрифт не найден: {path}")
    data = path.read_bytes()
    magic = data[:4]
    if magic == b"ttcf":
        raise ValueError(f"{path.name}: коллекции TTC не поддерживаются, выберите одиночный TTF/OTF")
    if magic not in SFNT_MAGICS:
        raise ValueError(f"{path.name}: файл не является TTF или OTF шрифтом")
    return data


def build_font_pak(
    repak: Path,
    game_dir: Path,
    out_dir: Path,
    regular: Path,
    bold: Path | None = None,
    medium: Path | None = None,
    heavy: Path | None = None,
    font_name: str | None = None,
) -> tuple[Path, Path]:
    paks = game_dir / "Mystria" / "Content" / "Paks"
    game_pak = paks / PAK_NAME
    base_sig = paks / SIG_NAME
    game_font_dir = paks / "Mystria-WindowsNoEditor" / FONT_DIR_REL

    fonts = {
        "regular": (regular, validate_font(regular)),
        "bold": (bold, validate_font(bold)) if bold else None,
        "medium": (medium, validate_font(medium)) if medium else None,
        "heavy": (heavy, validate_font(heavy)) if heavy else None,
    }
    fonts["bold"] = fonts["bold"] or fonts["regular"]
    fonts["medium"] = fonts["medium"] or fonts["regular"]
    fonts["heavy"] = fonts["heavy"] or fonts["bold"]

    slug = _extract_font_slug(regular, font_name)
    out_dir.mkdir(parents=True, exist_ok=True)
    pak_path = out_dir / f"Mystria-WindowsNoEditor_{slug}_FontSwap_P.pak"
    sig_path = pak_path.with_suffix(".sig")

    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / FONT_DIR_REL
        dest.mkdir(parents=True)
        for face, weight in FACES.items():
            for ext in (".uasset", ".uexp"):
                filename = f"{face}{ext}"
                src = game_font_dir / filename
                dst_file = dest / filename
                if src.is_file():
                    shutil.copy2(src, dst_file)
                else:
                    inner = f"Mystria/Content/MystiraGame/UI/font/{filename}"
                    extract_file(repak, game_pak, inner, dst_file)
            (dest / f"{face}.ufont").write_bytes(fonts[weight][1])

        res = subprocess.run(
            [str(repak), "pack", tmp, str(pak_path), "--mount-point", "../../../", "--version", "V8B", "--quiet"],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0 or not pak_path.is_file():
            raise RuntimeError(f"Ошибка repak при сборке шрифта:\n{res.stdout}\n{res.stderr}")

    shutil.copy2(base_sig, sig_path)
    print("Начертания: " + ", ".join(f"{w}={fonts[w][0].name}" for w in ("regular", "bold", "medium", "heavy")))
    print(f"Готов шрифтовой мод: {pak_path.name} ({pak_path.stat().st_size / 1024 / 1024:.2f} МБ)")
    return pak_path, sig_path
