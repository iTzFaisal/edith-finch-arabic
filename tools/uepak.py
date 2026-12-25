"""Unreal .pak version 3-5 (UE 4.3-4.19) reader and writer. Zlib or stored, no encryption.

  uv run tools/uepak.py list <pak> [--grep REGEX]
  uv run tools/uepak.py extract <pak> <outdir> [--grep REGEX]
  uv run tools/uepak.py build <folder> <out.pak>      # stored, mount ../../../
"""
import argparse
import hashlib
import re
import struct
import sys
import zlib
from pathlib import Path

MAGIC = 0x5A6F12E1
BLOCK = 0x10000


def read_fstring(b, o):
    n = struct.unpack_from("<i", b, o)[0]
    o += 4
    if n >= 0:
        return b[o:o + n].rstrip(b"\0").decode("utf-8", "replace"), o + n
    return b[o:o - 2 * n].decode("utf-16le").rstrip("\0"), o - 2 * n


def fstring(s):
    if s.isascii():
        d = s.encode() + b"\0"
        return struct.pack("<i", len(d)) + d
    d = (s + "\0").encode("utf-16le")
    return struct.pack("<i", -len(d) // 2) + d


class Entry:
    __slots__ = "offset size usize method sha blocks enc bsize".split()

    def parse(self, b, o):
        self.offset, self.size, self.usize, self.method = struct.unpack_from("<qqqi", b, o)
        o += 28
        self.sha = b[o:o + 20]
        o += 20
        self.blocks = []
        if self.method:
            n, = struct.unpack_from("<i", b, o)
            o += 4
            for _ in range(n):
                self.blocks.append(struct.unpack_from("<qq", b, o))
                o += 16
        self.enc, self.bsize = struct.unpack_from("<BI", b, o)
        return o + 5

    def header_size(self):
        return 53 + (4 + 16 * len(self.blocks) if self.method else 0)


class Pak:
    def __init__(self, path):
        self.f = path if hasattr(path, "read") else open(path, "rb")
        self.f.seek(-44, 2)
        magic, self.version, ioff, isize = struct.unpack("<IIqq", self.f.read(24))
        sha = self.f.read(20)
        assert magic == MAGIC and self.version <= 5, (hex(magic), self.version)
        self.f.seek(ioff)
        b = self.f.read(isize)
        assert hashlib.sha1(b).digest() == sha, "index sha1"
        self.mount, o = read_fstring(b, 0)
        n, = struct.unpack_from("<i", b, o)
        o += 4
        self.entries = {}
        for _ in range(n):
            name, o = read_fstring(b, o)
            e = Entry()
            o = e.parse(b, o)
            self.entries[name] = e
        assert o == len(b)

    def read(self, name):
        e = self.entries[name]
        assert not e.enc, "encrypted entry"
        if not e.method:
            self.f.seek(e.offset + e.header_size())
            return self.f.read(e.size)
        base = e.offset if self.version >= 5 else 0
        out = []
        for a, z in e.blocks:
            self.f.seek(base + a)
            out.append(zlib.decompress(self.f.read(z - a)))
        d = b"".join(out)
        assert len(d) == e.usize, name
        return d


def build(files, out, version=5, compress=False):
    """files: {path relative to the mount: bytes}"""
    index = [fstring("../../../"), struct.pack("<i", len(files))]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        for name in sorted(files):
            d = files[name]
            blocks = [zlib.compress(d[i:i + BLOCK], 9) for i in range(0, len(d), BLOCK)] if compress else []
            if blocks and sum(map(len, blocks)) < 0.95 * len(d):
                head = 53 + 4 + 16 * len(blocks)
                table, o = b"", head
                for z in blocks:
                    table += struct.pack("<qq", o, o + len(z))
                    o += len(z)
                body = b"".join(blocks)
                bsize = BLOCK if len(blocks) > 1 else len(d)
                tail = (struct.pack("<qqi", len(body), len(d), 1) + hashlib.sha1(body).digest()
                        + struct.pack("<i", len(blocks)) + table + struct.pack("<BI", 0, bsize))
            else:
                body = d
                tail = struct.pack("<qqi", len(d), len(d), 0) + hashlib.sha1(d).digest() + struct.pack("<BI", 0, 0)
            index.append(fstring(name) + struct.pack("<q", f.tell()) + tail)
            f.write(struct.pack("<q", 0) + tail + body)
        idx = b"".join(index)
        ioff = f.tell()
        f.write(idx + struct.pack("<IIqq", MAGIC, version, ioff, len(idx)) + hashlib.sha1(idx).digest())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "extract", "build"])
    ap.add_argument("pak")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--grep", default="")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "build":
        src = Path(a.pak)
        build({p.relative_to(src).as_posix(): p.read_bytes() for p in src.rglob("*") if p.is_file()}, a.out)
        return
    pk = Pak(a.pak)
    print(f"version {pk.version} entries {len(pk.entries)} mount {pk.mount!r}", file=sys.stderr)
    rx = re.compile(a.grep, re.I)
    for name, e in sorted(pk.entries.items()):
        if not rx.search(name):
            continue
        if a.cmd == "list":
            print(f"{e.usize:>10} m{e.method} {name}")
        else:
            dst = Path(a.out) / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(pk.read(name))


if __name__ == "__main__":
    main()
