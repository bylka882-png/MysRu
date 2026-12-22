#!/usr/bin/env python3
"""Build a patch pak that replaces every UI font of Mysteria ~Occult Shadows~ with another font.

Usage:
    python make_font_mod.py EB_Garamond/static/EBGaramond-Regular.ttf ^
        --bold EB_Garamond/static/EBGaramond-Bold.ttf ^
        --medium EB_Garamond/static/EBGaramond-Medium.ttf ^
        --heavy EB_Garamond/static/EBGaramond-ExtraBold.ttf

The mod (FontSwap_P.pak plus a copy of the game .sig) is written to ~mods next to this
script and replaces any previous FontSwap mod. Only --regular is required; missing
weights fall back to regular (bold also feeds heavy).
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Same path inside the game content dir and inside the pak (mount point ../../../).
FONT_DIR_REL = Path("Mystria/Content/MystiraGame/UI/font")

# FontFace asset name -> weight slot. Italic faces do not exist in the game.
FACES = {
    "msyh": "regular",
    "MSYHBD": "bold",
    "MSYHL": "regular",  # Light: Regular is the closest weight we have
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
        sys.exit(f"font not found: {path}")
    data = path.read_bytes()
    magic = data[:4]
    if magic == b"ttcf":
        sys.exit(f"{path}: TTC collections are not supported, pick a single TTF/OTF")
    if magic not in SFNT_MAGICS:
        sys.exit(f"{path}: not a TTF/OTF font file")
    return data


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("regular", type=Path, help="regular weight TTF/OTF")
    ap.add_argument("--bold", type=Path, help="bold weight (default: regular)")
    ap.add_argument("--medium", type=Path, help="medium weight (default: regular)")
    ap.add_argument("--heavy", type=Path, help="heavy/black weight (default: bold)")
    ap.add_argument("--out", type=Path, default=HERE / "~mods", help="output directory (default: ~mods)")
    ap.add_argument("--paks", type=Path, default=HERE, help="game Paks directory (default: next to this script)")
    args = ap.parse_args()

    paks = args.paks.resolve()
    game_font_dir = paks / "Mystria-WindowsNoEditor" / FONT_DIR_REL
    repak = paks / "repak.exe"
    base_sig = paks / "Mystria-WindowsNoEditor.sig"
    for required in (game_font_dir, repak, base_sig):
        if not required.exists():
            sys.exit(f"missing: {required}")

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
    # Fixed name: rerunning the tool with another font replaces the previous mod.
    pak_path = args.out / "Mystria-WindowsNoEditor_FontSwap_P.pak"

    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / FONT_DIR_REL
        dest.mkdir(parents=True)
        for face, weight in FACES.items():
            for ext in (".uasset", ".uexp"):
                src = game_font_dir / f"{face}{ext}"
                if not src.exists():
                    sys.exit(f"missing game file: {src}")
                shutil.copyfile(src, dest / src.name)
            (dest / f"{face}.ufont").write_bytes(fonts[weight][1])

        result = subprocess.run(
            [str(repak), "pack", tmp, str(pak_path), "--mount-point", "../../../", "--version", "V8B", "--quiet"],
            capture_output=True, text=True,
        )
        if result.returncode != 0 or not pak_path.exists():
            sys.exit(f"repak failed:\n{result.stdout}\n{result.stderr}")

    listed = subprocess.run([str(repak), "list", str(pak_path)], capture_output=True, text=True, check=True).stdout
    entries = [line for line in listed.splitlines() if line.strip()]
    expected = len(FACES) * 3
    if len(entries) != expected:
        sys.exit(f"pak self-check failed: {len(entries)} entries, expected {expected}")

    sig_path = pak_path.with_suffix(".sig")
    shutil.copyfile(base_sig, sig_path)

    print(f"weights: " + ", ".join(f"{w}={fonts[w][0].name}" for w in ("regular", "bold", "medium", "heavy")))
    print(f"pak: {pak_path} ({pak_path.stat().st_size / 1024 / 1024:.2f} MB, {len(entries)} files)")
    print(f"sig: {sig_path}")


if __name__ == "__main__":
    main()
