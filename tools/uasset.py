"""Cooked UE 4.20 packages (.uasset/.umap + .uexp): names, imports, exports, tagged properties. Read and rebuild.

  uv run tools/uasset.py dump <file.uasset|.umap> [export regex]
Property values: scalars; Str = FString object (keeps its width); struct = Struct(name, props | raw bytes);
array = Array(inner, items, inner_tag); anything not understood stays raw bytes, so a rebuild is byte-identical.
"""
import json
import re
import struct
import sys
from pathlib import Path

U = struct.unpack_from
P = struct.pack


class FStr(str):
    wide = False


def rfstr(b, o):
    n, = U("<i", b, o)
    o += 4
    if n == 0:
        s = FStr("")
        s.wide = None
        return s, o
    if n > 0:
        if n > 1 << 20 or b[o + n - 1] != 0:
            raise ValueError("fstring")
        s = FStr(b[o:o + n - 1].decode("latin-1"))
        return s, o + n
    if n < -(1 << 20):
        raise ValueError("fstring")
    s = FStr(b[o:o - 2 * n - 2].decode("utf-16le", "surrogatepass"))
    s.wide = True
    return s, o - 2 * n


def wfstr(s):
    if s == "" and getattr(s, "wide", None) is None:
        return P("<i", 0)
    if getattr(s, "wide", False) or any(ord(c) > 127 for c in s) and not (isinstance(s, FStr) and s.wide is False):
        d = (s + "\0").encode("utf-16le", "surrogatepass")
        return P("<i", -(len(d) // 2)) + d
    d = s.encode("latin-1") + b"\0"
    return P("<i", len(d)) + d


class Name(tuple):  # (index, number)
    pass


class Prop:
    __slots__ = "name type size index extra guid value".split()

    def __repr__(self):
        return f"Prop({self.name},{self.type})"


class Struct:
    def __init__(self, name, value):
        self.name, self.value = name, value


class Array:
    def __init__(self, inner, items, tag=None):
        self.inner, self.items, self.tag = inner, items, tag


# structs with a native (untagged) binary layout: kept raw
NATIVE = {"Vector", "Rotator", "Quat", "Vector2D", "Vector4", "Color", "LinearColor", "Guid", "Box", "Box2D", "Plane",
          "IntPoint", "IntVector", "SoftObjectPath", "SoftClassPath", "GameplayTagContainer", "RichCurveKey",
          "SimpleCurveKey", "Matrix", "DateTime", "Timespan", "FrameNumber", "PerPlatformFloat", "PerPlatformInt",
          "ExpressionInput", "ColorMaterialInput", "ScalarMaterialInput", "VectorMaterialInput", "MaterialAttributesInput",
          "Vector2MaterialInput", "SkeletalMeshSamplingLODBuiltData", "SmartName", "MovieSceneFrameRange",
          "MovieSceneFloatValue", "MovieSceneFloatChannel", "MovieSceneSegment", "SectionEvaluationDataTree",
          "MovieSceneTrackIdentifier", "MovieSceneSequenceID", "MovieSceneEvaluationKey", "NiagaraVariable",
          "Vector_NetQuantize", "Vector_NetQuantize10", "Vector_NetQuantize100", "Vector_NetQuantizeNormal", "Sphere"}


class Package:
    def __init__(self, path):
        self.path = Path(path)
        self.head = self.path.read_bytes()
        self.uexp = self.path.with_suffix(".uexp").read_bytes()
        b = self.head
        tag, legacy = U("<Ii", b, 0)
        assert tag == 0x9E2A83C1 and legacy == -7, path
        assert U("<i", b, 20)[0] == 0
        self.header_size, = U("<i", b, 24)
        assert self.header_size == len(b)
        folder, o = rfstr(b, 28)
        self.sum_pos = o  # package flags, name count, name offset, ...
        self.flags, self.ncount, self.noff, _, _, self.ecount, self.eoff, self.icount, self.ioff, self.doff = \
            U("<I9i", b, o)
        o += 40 + 4 + 4 + 4 + 4  # string asset refs (count, offset), searchable names, thumbnails
        o += 16
        ng, = U("<i", b, o)
        self.gen_pos = o + 4 + 8 * (ng - 1)
        o += 4 + 8 * ng
        for _ in range(2):
            o += 10
            _, o = rfstr(b, o)
        o += 8  # compression flags, chunks
        o += 4 + 4  # package source, additional packages
        self.areg_off, = U("<i", b, o)
        self.areg_pos, self.bulk_pos = o, o + 4
        self.bulk_off, = U("<q", b, o + 4)
        self.names, self.hashes = [], []
        o = self.noff
        for _ in range(self.ncount):
            s, o = rfstr(b, o)
            self.names.append(str(s))
            self.hashes.append(b[o:o + 4])
            o += 4
        self.names_end = o
        self.added = []
        self.imports = []
        for i in range(self.icount):
            cp, cpn, cn, cnn, outer, on, onn = U("<7i", b, self.ioff + 28 * i)
            self.imports.append(dict(cls=self.names[cn], outer=outer, name=self.fname(on, onn), pkg=self.names[cp]))
        self.exports = []
        for i in range(self.ecount):
            q = self.eoff + 104 * i
            c, sup, tmpl, outer, n, nn, fl, size, off = U("<4iiiIqq", b, q)
            self.exports.append(dict(cls=c, sup=sup, tmpl=tmpl, outer=outer, name=self.fname(n, nn), flags=fl, size=size,
                                     off=off, pos=q, idx=i))
        self.new = {}  # export index -> new bytes

    def fname(self, i, n):
        if not 0 <= i < len(self.names) or n < 0:
            raise ValueError("fname")
        return self.names[i] if n == 0 else f"{self.names[i]}_{n - 1}"

    def ref(self, i):
        if i < 0:
            return self.imports[-i - 1]["name"]
        return self.exports[i - 1]["name"] if i > 0 else None

    def clsname(self, e):
        return self.ref(e["cls"]) or "Class"

    def fullname(self, i):
        out = []
        while i > 0:
            e = self.exports[i - 1]
            out.append(e["name"])
            i = e["outer"]
        return ".".join(reversed(out))

    def data(self, e):
        o = e["off"] - self.header_size
        return self.uexp[o:o + e["size"]]

    # --- tagged properties
    def rname(self, b, o):
        i, n = U("<ii", b, o)
        return Name((i, n)), o + 8

    def nm(self, n):
        return self.fname(*n)

    def read_tag(self, b, o):
        p = Prop()
        n, o = self.rname(b, o)
        p.name = n
        if self.nm(n) == "None":
            return None, o
        p.type, o = self.rname(b, o)
        p.size, p.index = U("<ii", b, o)
        o += 8
        t = self.nm(p.type)
        k = {"StructProperty": 24, "BoolProperty": 1, "ByteProperty": 8, "EnumProperty": 8, "ArrayProperty": 8,
             "SetProperty": 8, "MapProperty": 16}.get(t, 0)
        if not t.endswith("Property") or p.size < 0:
            raise ValueError("tag type " + t)
        p.extra = b[o:o + k]
        o += k
        g = b[o]
        p.guid = b[o:o + (17 if g else 1)]
        return p, o + len(p.guid)

    def read_props(self, b, o, end):
        props = []
        while True:
            p, o = self.read_tag(b, o)
            if p is None:
                return props, o
            if o + p.size > end:
                raise ValueError("size")
            raw = b[o:o + p.size]
            p.value = self.read_value(p, raw)
            o += p.size
            props.append(p)

    def read_value(self, p, raw):
        t = self.nm(p.type)
        try:
            if t == "StructProperty":
                v = self.read_struct(self.nm(Name(U("<ii", p.extra, 0))), raw)
            elif t == "StrProperty":
                v, o = rfstr(raw, 0)
                if o != len(raw):
                    raise ValueError
            elif t == "ArrayProperty":
                v = self.read_array(self.nm(Name(U("<ii", p.extra, 0))), raw)
            else:
                return raw
        except (ValueError, struct.error, IndexError, UnicodeDecodeError):
            return raw
        if self.write_value(v) != raw:
            return raw
        return v

    def read_struct(self, name, raw):
        if name in NATIVE:
            return Struct(name, raw)
        props, o = self.read_props(raw, 0, len(raw))
        if o != len(raw):
            raise ValueError
        return Struct(name, props)

    def read_array(self, inner, raw):
        n, = U("<i", raw, 0)
        o = 4
        if inner == "StrProperty":
            items = []
            for _ in range(n):
                s, o = rfstr(raw, o)
                items.append(s)
            if o != len(raw):
                raise ValueError
            return Array(inner, items)
        if inner == "StructProperty":
            tag, o = self.read_tag(raw, o)
            name = self.nm(Name(U("<ii", tag.extra, 0)))
            if name in NATIVE:
                raise ValueError
            items = []
            for _ in range(n):
                props, o = self.read_props(raw, o, len(raw))
                items.append(Struct(name, props))
            if o != len(raw):
                raise ValueError
            return Array(inner, items, tag)
        raise ValueError

    def none(self):
        return P("<ii", self.names.index("None"), 0)

    def write_props(self, props):
        out = []
        for p in props:
            v = self.write_value(p.value)
            out.append(self.write_tag(p, len(v)) + v)
        return b"".join(out) + self.none()

    @staticmethod
    def write_tag(p, size):
        return P("<iiiiii", *p.name, *p.type, size, p.index) + p.extra + p.guid

    def write_value(self, v):
        if isinstance(v, (bytes, bytearray)):
            return bytes(v)
        if isinstance(v, str):
            return wfstr(v)
        if isinstance(v, Struct):
            return v.value if isinstance(v.value, bytes) else self.write_props(v.value)
        if isinstance(v, Array):
            body = b"".join(self.write_value(x) for x in v.items)
            t = self.write_tag(v.tag, len(body)) if v.tag else b""
            return P("<i", len(v.items)) + t + body
        raise TypeError(v)

    def props(self, e):
        """-> (props, tail bytes) or None when the export isn't plain tagged data"""
        b = self.data(e)
        try:
            ps, o = self.read_props(b, 0, len(b))
        except (ValueError, struct.error, IndexError):
            return None
        return ps, b[o:]

    def set_props(self, e, props, tail):
        self.new[e["idx"]] = self.write_props(props) + tail

    def add_name(self, name, hashes):
        """append to the name table (hashes: the 4 bytes stored behind the same name in another package)"""
        if name not in self.names:
            self.names.append(name)
            self.hashes.append(hashes)
            self.added.append(wfstr(FStr(name)) + hashes)
        return self.names.index(name)

    def rename_export(self, e, num):
        """FName number of an export (glyph_36 -> glyph_<num>)"""
        self.renames = getattr(self, "renames", {})
        self.renames[e["pos"] + 20] = num + 1

    def tobytes(self):
        """rebuild with self.new exports and added names; every later offset moves -> (header, uexp)"""
        head = bytearray(self.head)
        for pos, v in getattr(self, "renames", {}).items():
            struct.pack_into("<i", head, pos, v)
        ins = b"".join(self.added)
        k = len(ins)
        size = self.header_size + k
        out, pos = bytearray(), 0
        for e in sorted(self.exports, key=lambda e: e["off"]):
            o = e["off"] - self.header_size
            assert o >= pos, "overlapping exports"
            out += self.uexp[pos:o]
            d = self.new.get(e["idx"], self.uexp[o:o + e["size"]])
            struct.pack_into("<qq", head, e["pos"] + 28, len(d), size + len(out))
            out += d
            pos = o + e["size"]
        out += self.uexp[pos:]
        struct.pack_into("<q", head, self.bulk_pos, self.bulk_off + k + len(out) - len(self.uexp))
        if k:
            n = len(self.names)
            struct.pack_into("<i", head, 24, size)
            struct.pack_into("<i", head, self.sum_pos + 4, n)
            struct.pack_into("<i", head, self.gen_pos + 4, n)
            # gatherable, export, import, depends, string asset refs, searchable names, thumbnails; asset registry,
            # world tile info, preload dependencies
            for q in [self.sum_pos + x for x in (16, 24, 32, 36, 44, 48, 52)] + [self.areg_pos, self.bulk_pos + 8,
                                                                                 self.bulk_pos + 20]:
                v, = U("<i", head, q)
                if v > 0:
                    assert v >= self.names_end, (self.path, q, v)
                    struct.pack_into("<i", head, q, v + k)
            head[self.names_end:self.names_end] = ins
        return bytes(head), bytes(out)

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        h, x = self.tobytes()
        path.write_bytes(h)
        path.with_suffix(".uexp").write_bytes(x)

    # --- readable form
    def show(self, v, t=None, extra=b""):
        if isinstance(v, str):
            return str(v)
        if isinstance(v, Struct):
            if isinstance(v.value, bytes):
                if v.name in ("Vector", "Rotator", "Vector2D", "LinearColor", "Quat"):
                    return [round(x, 3) for x in U(f"<{len(v.value) // 4}f", v.value)]
                return v.value.hex()
            return self.showp(v.value)
        if isinstance(v, Array):
            return [self.show(x) for x in v.items]
        n = len(v)
        if t == "BoolProperty":
            return bool(extra[0])
        if t in ("ObjectProperty", "ClassProperty") and n == 4:
            i, = U("<i", v)
            return f"@{i}:{self.ref(i)}"
        if t == "IntProperty":
            return U("<i", v)[0]
        if t == "FloatProperty":
            return round(U("<f", v)[0], 4)
        if t in ("NameProperty", "ByteProperty", "EnumProperty") and n == 8:
            return "#" + self.nm(Name(U("<ii", v)))
        if t == "ArrayProperty":
            k = self.nm(Name(U("<ii", extra)))
            c, = U("<i", v)
            if k == "ObjectProperty":
                return [f"@{i}:{self.ref(i)}" for i in U(f"<{c}i", v, 4)]
            if k == "FloatProperty":
                return [round(x, 4) for x in U(f"<{c}f", v, 4)]
            if k == "IntProperty":
                return list(U(f"<{c}i", v, 4))
        return "0x" + v[:64].hex() + ("..." if n > 64 else "")

    def showp(self, props):
        r = {}
        for p in props:
            k = self.nm(p.name) + (f"[{p.index}]" if p.index else "")
            r[k] = self.show(p.value, self.nm(p.type), p.extra)
        return r


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    pk = Package(sys.argv[2])
    rx = re.compile(sys.argv[3] if len(sys.argv) > 3 else "", re.I)
    for e in pk.exports:
        t = f"{pk.clsname(e)} {pk.fullname(e['idx'] + 1)}"
        if not rx.search(t):
            continue
        r = pk.props(e)
        print(f"[{e['idx'] + 1}] {t} size={e['size']}" + (f" tail={r[1][:64].hex()}({len(r[1])})" if r else " RAW"))
        if r:
            print(json.dumps(pk.showp(r[0]), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
