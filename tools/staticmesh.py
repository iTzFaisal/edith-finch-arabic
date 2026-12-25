"""Cooked UE 4.20 StaticMesh tail (after the tagged properties): parse and rebuild. Glyph meshes only (1 section)."""
import struct


class R:
    def __init__(self, b, o=0):
        self.b, self.o = b, o

    def u(self, fmt):
        v = struct.unpack_from("<" + fmt, self.b, self.o)
        self.o += struct.calcsize("<" + fmt)
        return v if len(v) > 1 else v[0]

    def raw(self, n):
        v = self.b[self.o:self.o + n]
        assert len(v) == n
        self.o += n
        return v

    def bulk(self):
        size, n = self.u("ii")
        return size, n, self.raw(size * n)


def bulk(size, n, data):
    assert len(data) == size * n
    return struct.pack("<ii", size, n) + data


def parse_lod(r):
    d = dict(strip=r.raw(2))
    n = r.u("i")
    d["sections"] = [r.u("iIIIIII") for _ in range(n)]
    d["maxdev"] = r.u("f")
    d["pos_hdr"] = r.u("II")
    d["pos"] = r.bulk()
    d["vb_strip"] = r.raw(2)
    d["vb_hdr"] = r.u("IIII")  # NumTexCoords, NumVertices, bFullPrecisionUV, bHighPrecisionTangent
    d["tan"] = r.bulk()
    d["uv"] = r.bulk()
    d["col_strip"] = r.raw(2)
    d["col_hdr"] = r.u("II")
    d["col"] = r.bulk() if d["col_hdr"][1] else None
    d["idx"] = []
    for _ in range(4):  # index, reversed, depth only, reversed depth only
        d["idx"].append((r.u("I"), r.bulk()))
    return d


def build_lod(d):
    o = bytearray(d["strip"]) + struct.pack("<i", len(d["sections"]))
    for s in d["sections"]:
        o += struct.pack("<iIIIIII", *s)
    o += struct.pack("<fII", d["maxdev"], *d["pos_hdr"]) + bulk(*d["pos"])
    o += d["vb_strip"] + struct.pack("<IIII", *d["vb_hdr"]) + bulk(*d["tan"]) + bulk(*d["uv"])
    o += d["col_strip"] + struct.pack("<II", *d["col_hdr"])
    if d["col"]:
        o += bulk(*d["col"])
    for is32, b in d["idx"]:
        o += struct.pack("<I", is32) + bulk(*b)
    return bytes(o)
