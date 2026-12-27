# -*- coding: utf-8 -*-
import hashlib
import json
import struct
from pathlib import Path

LOCRES_MAGIC = bytes.fromhex("0E147475674A03FC4A15909DC3377F1B")


def read_fstr(b: bytes, pos: int):
    n = struct.unpack_from("<i", b, pos)[0]
    pos += 4
    if n > 0:
        raw = b[pos : pos + n]
        pos += n
        try:
            s = raw.decode("utf-8")
            enc = "utf8"
        except UnicodeDecodeError:
            s = raw.decode("cp1252", errors="replace")
            enc = "cp1252"
    elif n < 0:
        raw = b[pos : pos - n * 2]
        pos += -n * 2
        s = raw.decode("utf-16-le")
        enc = "utf16"
    else:
        s = ""
        enc = "utf8"
    return s.rstrip("\x00"), pos, enc


def enc_fstr(s: str) -> bytes:
    if all(ord(c) < 0x80 for c in s):
        raw = s.encode("ascii") + b"\x00"
        return struct.pack("<i", len(raw)) + raw
    raw = s.encode("utf-16-le") + b"\x00\x00"
    return struct.pack("<i", -(len(raw) // 2)) + raw


def parse(path: Path):
    b = Path(path).read_bytes()
    n_bytes = len(b)

    has_magic = b[:16] == LOCRES_MAGIC
    if has_magic:
        magic = b[:16]
        ver = b[16]
        pos = 17
    else:
        magic = b""
        ver = 0
        pos = 0

    if has_magic and ver >= 1:
        st_off = struct.unpack_from("<q", b, pos)[0]
        pos += 8

        if ver >= 2:
            total_entries, ns_count = struct.unpack_from("<ii", b, pos)
            pos += 8
        else:
            ns_count = struct.unpack_from("<i", b, pos)[0]
            pos += 4
            total_entries = 0

        ns_list = []
        for _ in range(ns_count):
            h = struct.unpack_from("<I", b, pos)[0] if ver >= 2 else 0
            if ver >= 2:
                pos += 4
            name, pos, _ = read_fstr(b, pos)
            cnt = struct.unpack_from("<i", b, pos)[0]
            pos += 4
            if ver < 2:
                total_entries += cnt

            entries = []
            for _ in range(cnt):
                eh = struct.unpack_from("<I", b, pos)[0] if ver >= 2 else 0
                if ver >= 2:
                    pos += 4
                key, pos, _ = read_fstr(b, pos)
                srch, si = struct.unpack_from("<II", b, pos)
                pos += 8
                entries.append((eh, key, srch, si))
            ns_list.append((h, name, entries))

        assert pos == st_off, f"Offset mismatch: {pos} != {st_off}"

        count = struct.unpack_from("<i", b, st_off)[0]
        pos = st_off + 4
        strings = []
        for _ in range(count):
            s, pos, enc = read_fstr(b, pos)
            # В ver >= 2 после строки идёт 4-байтовый refCount; в ver == 1 (Compact) его нет
            if ver >= 2:
                ref = struct.unpack_from("<i", b, pos)[0]
                pos += 4
            else:
                ref = 1
            strings.append((s, ref, enc))
        assert pos == n_bytes, f"EOF mismatch: {pos} != {n_bytes}"
        return magic, ver, st_off, total_entries, ns_list, strings

    # Формат версии 0 (Legacy)
    ns_count = struct.unpack_from("<i", b, pos)[0]
    pos += 4
    total_entries = 0
    ns_list = []
    strings = []

    for _ in range(ns_count):
        name, pos, _ = read_fstr(b, pos)
        cnt = struct.unpack_from("<i", b, pos)[0]
        pos += 4
        total_entries += cnt
        entries = []
        for _ in range(cnt):
            key, pos, _ = read_fstr(b, pos)
            val, pos, enc = read_fstr(b, pos)
            si = len(strings)
            strings.append((val, 1, enc))
            entries.append((0, key, 0, si))
        ns_list.append((0, name, entries))

    assert pos == n_bytes, f"Legacy EOF mismatch: {pos} != {n_bytes}"
    return magic, ver, -1, total_entries, ns_list, strings


def locres_to_json(src_locres: Path, dst_json: Path) -> int:
    _, ver, _, total, ns_list, strings = parse(src_locres)
    texts = {str(i): s for i, (s, _, _) in enumerate(strings)}
    dst_json.parent.mkdir(parents=True, exist_ok=True)
    with dst_json.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(texts, ensure_ascii=False, indent=2) + "\n")
    print(f"Извлечено строк: {len(texts)} (ver {ver}, entries {total}, ns {len(ns_list)})")
    return len(texts)


def json_to_locres(template_locres: Path, src_json: Path, dst_locres: Path) -> Path:
    if not template_locres.is_file():
        raise FileNotFoundError(f"Базовый шаблон не найден: {template_locres}")

    raw_dict = json.loads(src_json.read_text(encoding="utf-8"))
    texts = {int(k): v for k, v in raw_dict.items()}

    b = template_locres.read_bytes()
    magic, ver, st_off, total_entries, ns_list, strings = parse(template_locres)

    expected_count = len(strings)
    if set(texts.keys()) != set(range(expected_count)):
        raise ValueError(f"Ошибка ключей JSON: ожидаются индексы 0..{expected_count - 1}, получено {len(texts)}")

    if magic and ver >= 1:
        out = bytearray(b[:st_off])
        out += struct.pack("<i", expected_count)
        for i, (orig_s, ref, _) in enumerate(strings):
            out += enc_fstr(texts.get(i, orig_s))
            if ver >= 2:
                out += struct.pack("<i", ref)
    else:
        out = bytearray()
        if magic:
            out += magic
            out += struct.pack("<B", ver)
        out += struct.pack("<i", len(ns_list))
        for _, name, entries in ns_list:
            out += enc_fstr(name)
            out += struct.pack("<i", len(entries))
            for _, key, _, si in entries:
                out += enc_fstr(key)
                out += enc_fstr(texts.get(si, strings[si][0]))

    dst_locres.parent.mkdir(parents=True, exist_ok=True)
    dst_locres.write_bytes(out)

    # Проверка обратной сборкой
    r = parse(dst_locres)
    assert len(r[5]) == expected_count and r[3] == total_entries and len(r[4]) == len(ns_list)
    for i, (s, _, _) in enumerate(r[5]):
        assert s == texts[i], f"Несовпадение на индексе {i}"

    sha = hashlib.sha256(out).hexdigest()[:12]
    print(f"Собран {dst_locres.name} (ver {ver}): {len(out)} байт, {expected_count} строк (sha256: {sha}...)")
    return dst_locres
