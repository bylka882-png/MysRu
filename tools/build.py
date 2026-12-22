import struct, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from locres import parse

def enc_fstr(s):
    """Serialize FString the way UE4 does: ANSI/UTF-8 (positive, bytes incl NUL) if all chars < 0x80, else UTF-16 (negative, chars incl NUL)."""
    if all(ord(c) < 0x80 for c in s):
        raw = s.encode("ascii") + b"\x00"
        return struct.pack("<i", len(raw)) + raw
    raw = s.encode("utf-16-le") + b"\x00\x00"
    return struct.pack("<i", -(len(raw) // 2)) + raw

def build(src_path, translations, dst_path):
    b = open(src_path, "rb").read()
    magic, ver, st_off, total_entries, ns_list, strings = parse(src_path)
    head = b[:st_off]
    out = bytearray(head)
    out += struct.pack("<i", len(strings))
    for i, (s, ref, enc) in enumerate(strings):
        t = translations.get(i, s) if translations is not None else s
        out += enc_fstr(t)
        out += struct.pack("<i", ref)
    open(dst_path, "wb").write(out)
    return bytes(out)

if __name__ == "__main__":
    src = r"D:\Steam\steamapps\common\MysteriaOccultShadows\Mystria\Content\Paks\Mystria-WindowsNoEditor\Game.locres"
    base = os.path.dirname(os.path.abspath(__file__))
    # byte-exact self check
    orig = open(src, "rb").read()
    test = build(src, None, os.path.join(base, "roundtrip.locres"))
    print("roundtrip identical:", test == orig, len(test), len(orig))
    # check original encoding rule
    magic, ver, st_off, total_entries, ns_list, strings = parse(src)
    weird = [(i, e, s[:40]) for i, (s, r, e) in enumerate(strings) if (e == "utf8" and any(ord(c) > 127 for c in s)) or (e == "utf16" and all(ord(c) < 128 for c in s))]
    print("encoding anomalies:", len(weird), weird[:10])
