"""UE 4.27 .locres (FTextLocalizationResource) version 2/3 reader/writer.

Layout (v2/v3):
  16B magic, u8 version, pad 3, u64 string_table_offset, u32 entry_count, u32 namespace_count,
  per namespace: u32 name_hash, FString name, u32 key_count,
    per key: u32 key_hash, FString key, u32 source_hash, u32 string_index
  at string_table_offset: u32 count, per entry: FString string, i32 refcount
FString: i32 len (positive: ansi bytes incl NUL; negative: utf16le code units incl NUL).
Round-trip: writer rebuilds every original byte-identically (verify).
"""
import struct
import sys

MAGIC = bytes.fromhex("0e147475674a03fc4a15909dc3377f1b")


def read_fstring(b, o):
    n, = struct.unpack_from("<i", b, o)
    o += 4
    if n == 0:
        return "", o
    if n > 0:
        raw = b[o:o + n]
        o += n
        return raw[:-1].decode("utf-8", "replace") if raw.endswith(b"\0") else raw.decode("utf-8", "replace"), o
    ln = -n
    raw = b[o:o + ln * 2]
    o += ln * 2
    s = raw.decode("utf-16le", "replace")
    return (s[:-1] if s.endswith("\0") else s), o


def write_fstring(s):
    if s == "":
        return struct.pack("<i", 0)
    try:
        raw = s.encode("ascii") + b"\0"
        return struct.pack("<i", len(raw)) + raw
    except UnicodeEncodeError:
        raw = (s + "\0").encode("utf-16le")
        return struct.pack("<i", -(len(raw) // 2)) + raw


class Locres:
    def __init__(self, data=None):
        self.strings = []     # list of [text, refcount]
        self.namespaces = []  # list of dict(hash, name, keys=[dict(hash, key, src_hash, idx)])
        self.version = 3
        if data is not None:
            self.parse(data)

    def parse(self, b):
        assert b[:16] == MAGIC, "not a locres"
        self.version = b[16]
        assert self.version in (2, 3), self.version
        self.strtab_offset, self.entries_count = struct.unpack_from("<qI", b, 17)
        o = 29
        ns_count, = struct.unpack_from("<I", b, o); o += 4
        self.namespaces = []
        for _ in range(ns_count):
            h, = struct.unpack_from("<I", b, o); o += 4
            name, o = read_fstring(b, o)
            kc, = struct.unpack_from("<I", b, o); o += 4
            keys = []
            for _ in range(kc):
                kh, = struct.unpack_from("<I", b, o); o += 4
                key, o = read_fstring(b, o)
                sh, idx = struct.unpack_from("<II", b, o); o += 8
                keys.append(dict(hash=kh, key=key, src_hash=sh, idx=idx))
            self.namespaces.append(dict(hash=h, name=name, keys=keys))
        assert o == self.strtab_offset, (hex(o), hex(self.strtab_offset))
        o = self.strtab_offset
        n, = struct.unpack_from("<I", b, o); o += 4
        self.strings = []
        for _ in range(n):
            s, o = read_fstring(b, o)
            rc, = struct.unpack_from("<i", b, o); o += 4
            self.strings.append([s, rc])
        assert o == len(b), (hex(o), hex(len(b)))

    def build(self):
        body = bytearray()
        body += struct.pack("<I", len(self.namespaces))
        for ns in self.namespaces:
            body += struct.pack("<I", ns["hash"]) + write_fstring(ns["name"]) + struct.pack("<I", len(ns["keys"]))
            for k in ns["keys"]:
                body += struct.pack("<I", k["hash"]) + write_fstring(k["key"]) + struct.pack("<II", k["src_hash"], k["idx"])
        strtab_off = 29 + len(body)
        head = MAGIC + bytes([self.version]) + struct.pack("<qI", strtab_off, self.entries_count)
        st = bytearray(struct.pack("<I", len(self.strings)))
        for s, rc in self.strings:
            st += write_fstring(s) + struct.pack("<i", rc)
        return bytes(head + body + st)

    def get(self, key, ns=None):
        for n in self.namespaces:
            if ns is not None and n["name"] != ns:
                continue
            for k in n["keys"]:
                if k["key"] == key:
                    return self.strings[k["idx"]][0]
        raise KeyError(key)

    def items(self):
        for n in self.namespaces:
            for k in n["keys"]:
                yield n["name"], k["key"], self.strings[k["idx"]][0]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    path = sys.argv[1]
    lr = Locres(open(path, "rb").read())
    n = sum(len(ns["keys"]) for ns in lr.namespaces)
    print(f"version {lr.version} namespaces {len(lr.namespaces)} entries {n} strings {len(lr.strings)}")
    for i, (ns, k, s) in enumerate(lr.items()):
        if i >= 40:
            break
        print(f"[{ns}] {k} = {s[:100]!r}")


if __name__ == "__main__":
    main()
