import struct, sys, json

def read_fstr(b, pos):
    n = struct.unpack_from("<i", b, pos)[0]; pos += 4
    if n > 0:
        raw = b[pos:pos+n]; pos += n
        s = raw.decode("utf-8"); enc = "utf8"
    elif n < 0:
        raw = b[pos:pos-n*2]; pos += -n*2
        s = raw.decode("utf-16-le"); enc = "utf16"
    else:
        s = ""; enc = "utf8"
    return s.rstrip("\x00"), pos, enc

def parse(path):
    b = open(path, "rb").read()
    N = len(b)
    magic = b[:16]
    ver = b[16]
    st_off = struct.unpack_from("<q", b, 17)[0]
    pos = 25
    total_entries, ns_count = struct.unpack_from("<ii", b, pos); pos += 8
    ns_list = []
    for _ in range(ns_count):
        h = struct.unpack_from("<I", b, pos)[0]; pos += 4
        name, pos, _enc = read_fstr(b, pos)
        cnt = struct.unpack_from("<i", b, pos)[0]; pos += 4
        entries = []
        for _ in range(cnt):
            eh = struct.unpack_from("<I", b, pos)[0]; pos += 4
            key, pos, _enc = read_fstr(b, pos)
            srch, si = struct.unpack_from("<II", b, pos); pos += 8
            entries.append((eh, key, srch, si))
        ns_list.append((h, name, entries))
    assert pos == st_off, (pos, st_off)
    count = struct.unpack_from("<i", b, st_off)[0]
    pos = st_off + 4
    strings = []
    for _ in range(count):
        s, pos, enc = read_fstr(b, pos)
        ref = struct.unpack_from("<i", b, pos)[0]; pos += 4
        strings.append((s, ref, enc))
    assert pos == N, (pos, N)
    return magic, ver, st_off, total_entries, ns_list, strings

if __name__ == "__main__":
    path = sys.argv[1]
    magic, ver, st_off, total_entries, ns_list, strings = parse(path)
    print("magic", magic.hex(), "ver", ver, "st_off", st_off, "total", total_entries, "ns", len(ns_list), "strings", len(strings))
    used = [si for _, _, es in ns_list for (_, _, _, si) in es]
    print("entries", len(used), "max idx", max(used), "min idx", min(used), "unused strings", len(set(range(len(strings))) - set(used)))
    print("total chars:", sum(len(s) for s, _, _ in strings), "utf16 strings:", sum(1 for _, _, e in strings if e == "utf16"))
    print("enc: " + str({e: sum(1 for _, _, x in strings if x == e) for e in set(x for _, _, x in strings)}))
    from collections import Counter
    refs = Counter(r for _, r, _ in strings)
    print("refcounts:", dict(refs))
    print("first 5 ns:", [(n, len(es)) for _, n, es in ns_list[:5]])
