"""Arabic for the game's 3D mesh fonts.

Every glyph of a mesh font is a StaticMesh package. The levels store the position of every glyph, so nothing has to be
joined by the engine: text is shaped here with HarfBuzz, each distinct shaped cluster (letter form + its dots, marks
and offsets) becomes one mesh glyph with a private code (U+E000...), and textlayout.py writes the positions.
Digits and Latin letters keep the game's own glyphs.
"""
import json
import struct
import sys
import unicodedata
from pathlib import Path

import mapbox_earcut as earcut
import numpy as np
import pathops
import uharfbuzz as hb
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

sys.path.insert(0, str(Path(__file__).resolve().parent))
import staticmesh as sm  # noqa: E402
from arabic_visual import bracket_pairs, levels  # noqa: E402
from uasset import FStr, Package, Struct  # noqa: E402

FONTDIR = Path("work/x/finchgame/content/common/fonts")
FIRST_CODE = 0xE000
FIRST_FILE = 60000          # glyph_60000.uasset ...: above every original glyph number
DEPTH = 2.5
TOL = 0.12                  # curve flattening, font units (cap height is about 70)


def static_font(file, wght):
    """variable font -> cached static instance"""
    src = Path("fonts") / file
    if not wght:
        return src
    dst = Path("work/static") / f"{src.stem}-{wght}.ttf"
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        f = TTFont(src)
        loc = {a.axisTag: a.defaultValue for a in f["fvar"].axes}
        loc["wght"] = wght
        instancer.instantiateVariableFont(f, loc, inplace=True)
        f.save(dst)
    return dst


class FlatPen(BasePen):
    """outline -> polylines"""

    def __init__(self, gs, tol):
        super().__init__(gs)
        self.c, self.tol = [], tol

    def _moveTo(self, p):
        self.c.append([p])

    def _lineTo(self, p):
        self.c[-1].append(p)

    def _curveToOne(self, a, b, c):
        s = self.c[-1][-1]
        d = max(abs(s[i] - 2 * a[i] + b[i]) + abs(a[i] - 2 * b[i] + c[i]) for i in (0, 1))
        n = max(2, min(24, int(np.ceil(np.sqrt(d * 0.75 / self.tol)))))
        for k in range(1, n + 1):
            t = k / n
            u = 1 - t
            self.c[-1].append(tuple(u ** 3 * s[i] + 3 * u * u * t * a[i] + 3 * u * t * t * b[i] + t ** 3 * c[i]
                                    for i in (0, 1)))

    def _qCurveToOne(self, a, c):
        s = self.c[-1][-1]
        d = max(abs(s[i] - 2 * a[i] + c[i]) for i in (0, 1))
        n = max(1, min(16, int(np.ceil(np.sqrt(d / (4 * self.tol))))))
        for k in range(1, n + 1):
            t = k / n
            u = 1 - t
            self.c[-1].append(tuple(u * u * s[i] + 2 * u * t * a[i] + t * t * c[i] for i in (0, 1)))


def area(c):
    x, y = c[:, 0], c[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def inside(pt, c):
    x, y = pt
    a, b = c, np.roll(c, -1, 0)
    m = (a[:, 1] > y) != (b[:, 1] > y)
    if not m.any():
        return False
    a, b = a[m], b[m]
    return bool(np.sum(x < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / (b[:, 1] - a[:, 1]) + a[:, 0]) % 2)


def clean(c):
    c = np.array(c, float)
    keep = [0]
    for i in range(1, len(c)):
        if np.abs(c[i] - c[keep[-1]]).max() > 1e-3:
            keep.append(i)
    c = c[keep]
    if len(c) > 1 and np.abs(c[0] - c[-1]).max() <= 1e-3:
        c = c[:-1]
    return c


def polygons(contours):
    """[(outer ccw, [holes cw])] by nesting depth"""
    cs = [c for c in map(clean, contours) if len(c) > 2 and abs(area(c)) > 0.02]
    depth = [sum(inside(c[0], o) for o in cs if o is not c) for c in cs]
    out = []
    for i, c in enumerate(cs):
        if depth[i] % 2 == 0:
            hs = [h for j, h in enumerate(cs) if depth[j] == depth[i] + 1 and inside(h[0], c)]
            out.append((c if area(c) > 0 else c[::-1], [h if area(h) < 0 else h[::-1] for h in hs]))
    return out


def triangulate(polys):
    """-> points (n,2), ccw triangles"""
    pts, tris, n = [], [], 0
    for o, hs in polys:
        v = np.concatenate([o] + hs)
        ends = np.cumsum([len(r) for r in [o] + hs]).astype(np.uint32)
        t = np.asarray(earcut.triangulate_float64(v, ends), dtype=np.int64).reshape(-1, 3)
        p = v[t]
        a = (p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 2, 0] - p[:, 0, 0]) * (p[:, 1, 1] - p[:, 0, 1])
        t = np.where((a < 0)[:, None], t[:, ::-1], t)[np.abs(a) > 1e-9]
        pts.append(v)
        tris.append(t + n)
        n += len(v)
    return np.concatenate(pts), np.concatenate(tris)


def lod(polys, size, sides, template):
    """polys centred on 0 -> parsed-LOD dict. UE winding: cross(p1-p0, p2-p0) points against the normal"""
    p2, tri = triangulate(polys)
    pos, nor, idx = [], [], []

    def add(xyz, n, t):
        idx.append(np.asarray(t) + sum(map(len, pos)))
        pos.append(np.asarray(xyz, float))
        nor.append(np.tile(n, (len(xyz), 1)))

    # seen from +Y, X points right and Z up: (x, z) counter-clockwise gives a cross product along -Y = against +Y
    front = np.column_stack([p2[:, 0], np.full(len(p2), DEPTH), p2[:, 1]])
    add(front, (0, 1, 0), tri)
    if sides:
        add(front * (1, -1, 1), (0, -1, 0), tri[:, ::-1])
        for o, hs in polys:
            for r in [o] + hs:  # outer ccw, holes cw: the outside is on the right hand of each edge
                for a, b in zip(r, np.roll(r, -1, 0)):
                    d = b - a
                    n = np.array([d[1], 0, -d[0]]) / np.hypot(*d)
                    q = [(a[0], DEPTH, a[1]), (b[0], DEPTH, b[1]), (b[0], -DEPTH, b[1]), (a[0], -DEPTH, a[1])]
                    c = np.cross(np.subtract(q[1], q[0]), np.subtract(q[2], q[0]))
                    add(q, n, [(0, 1, 2), (0, 2, 3)] if c @ n < 0 else [(0, 2, 1), (0, 3, 2)])
    pos, nor, idx = np.concatenate(pos), np.concatenate(nor), np.concatenate(idx)
    n = len(pos)
    assert n < 65536
    w, h = size
    uv = np.column_stack([(pos[:, 0] + w / 2) / w, (pos[:, 2] + h / 2) / h]).astype("<f2")
    tan = np.zeros((n, 8), "i1")
    tan[:, 0] = tan[:, 3] = tan[:, 7] = 127
    tan[:, 4:7] = np.round(nor * 127)
    s = template["sections"][0]
    i16 = idx.astype("<u2")
    fwd, rev = i16.tobytes(), i16.ravel()[::-1].tobytes()
    d = dict(template)
    d.update(sections=[(s[0], 0, len(idx), 0, n - 1, s[5], s[6])], pos_hdr=(12, n),
             pos=(12, n, pos.astype("<f4").tobytes()), vb_hdr=(1, n, 0, 0), tan=(8, n, tan.tobytes()),
             uv=(4, n, uv.tobytes()), idx=[(0, (1, len(b), b)) for b in (fwd, rev, fwd, rev)])
    return d


def fset(p, x):
    p.value = struct.pack("<f", x)


SOURCES = {}


class ArFont:
    """one game mesh font + the Arabic face that extends it"""

    def __init__(self, asset, cfg):
        self.asset, self.cfg = asset, cfg
        self.pk = Package(FONTDIR / f"{asset}_meshfont.uasset")
        self.exp = self.pk.exports[0]
        self.props, self.tail = self.pk.props(self.exp)
        s = self.pk.showp(self.props)
        self.em, self.cap = s["Em"], s["CapHeight"]
        self.cell, self.base, self.adv = s["CellHeight"], s["BaseLine"], s["AdvanceHeight"]
        self.native = {g["Name"]: g for g in s["SavedGlyphArray"]}
        self.dir = s["SavedGlyphArray"][0]["PackageRef"].rsplit("/", 1)[0]  # /Game/Common/Fonts/Mesh/<Name>
        self.meshdir = FONTDIR / "mesh" / self.dir.rsplit("/", 1)[1].lower()
        self.ttf = static_font(cfg["file"], cfg.get("wght"))
        self.hbfont = hb.Font(hb.Face(self.ttf.read_bytes()))
        self.tt = TTFont(self.ttf)
        self.gs = self.tt.getGlyphSet()
        self.order = self.tt.getGlyphOrder()
        self.cmap = self.tt.getBestCmap()
        alef = self._shape("ا", True)[0]
        self.k = 1.0
        top = self._bounds(alef[1])[3]
        self.k = cfg.get("alef", 1.1) * self.cap / top
        self.space = self._shape(" ", True)[0][2] * cfg.get("space", 1.0)
        self.clusters = {}   # key -> code
        self.info = {}       # code -> (x0, y0, x1, y1) box relative to the cluster origin
        self.used_native = set()
        self.boxes = {}

    def _shape(self, text, rtl):
        """-> [(logical index, key, advance)] in logical order; key = ((glyph, dx, dy), ...)"""
        b = hb.Buffer()
        b.add_str(text)
        b.direction = "rtl" if rtl else "ltr"
        b.script = "Arab" if any(unicodedata.bidirectional(c) == "AL" for c in text) else "Latn"
        b.language = "ar"
        hb.shape(self.hbfont, b)
        k = getattr(self, "k", 1.0)
        out, pen, cur = [], 0, None
        for i, p in zip(b.glyph_infos, b.glyph_positions):  # visual order, left to right
            if i.cluster != cur:
                out.append([i.cluster, [], 0, pen])
                cur = i.cluster
            c = out[-1]
            c[1].append((i.codepoint, pen - c[3] + p.x_offset, p.y_offset))
            c[2] += p.x_advance
            pen += p.x_advance
        out = [(c[0], tuple(c[1]), c[2] * k) for c in out]
        return out[::-1] if rtl else out

    def _bounds(self, key):
        x0 = y0 = 1e9
        x1 = y1 = -1e9
        for c in self._contours(key):
            a = np.array(c)
            x0, y0 = min(x0, a[:, 0].min()), min(y0, a[:, 1].min())
            x1, y1 = max(x1, a[:, 0].max()), max(y1, a[:, 1].max())
        return x0, y0, x1, y1

    def _contours(self, key):
        path = pathops.Path()
        for g, dx, dy in key:
            sub = pathops.Path()
            self.gs[self.order[g]].draw(sub.getPen(glyphSet=self.gs))
            path.addPath(sub.transform(self.k, 0, 0, self.k, dx * self.k, dy * self.k))
        path.simplify(fix_winding=True, keep_starting_points=False)
        pen = FlatPen(None, TOL)
        path.draw(pen)
        return [c for c in pen.c if len(c) > 2]

    def nat(self, ch):
        return self.native.get(ord(ch))

    def runs(self, text):
        """logical text -> [(string, rtl)] in logical order"""
        types = []
        for c in text:
            b = unicodedata.bidirectional(c)
            types.append({"AL": "R", "AN": "EN", "B": "WS", "S": "WS", "NSM": "ON", "BN": "ON"}.get(b, b))
        lv = levels(bracket_pairs(list(text), types))
        # number + separator + number stays one LTR run ("1988-2010")
        out, start = [], 0
        for i in range(1, len(text) + 1):
            if i == len(text) or lv[i] != lv[start]:
                out.append((text[start:i], lv[start] == 1))
                start = i
        return out

    def items(self, text):
        """one line -> [(code or None for a space, width, box or None, rtl)] in logical order, box relative to the
        item's left origin"""
        out = []
        for run, rtl in self.runs(text):
            i = 0
            while i < len(run):
                native = self.is_native(run[i])
                j = i
                while j < len(run) and self.is_native(run[j]) == native:
                    j += 1
                seg = run[i:j]
                if native:
                    seq = seg[::-1] if False else seg
                    for ch in seq:
                        if ch == " ":
                            out.append((None, self.space, None, rtl))
                            continue
                        g = self.nat(ch)
                        self.used_native.add(ord(ch))
                        x0 = g["LeftBearingEm"] * self.em
                        w, h = self.native_box(ch)
                        y0 = -g["BaselineToBottomEm"] * self.em
                        out.append((ord(ch), g["AdvanceWidthEm"] * self.em, (x0, y0, x0 + w, y0 + h), rtl))
                else:
                    for _, key, adv in self._shape(seg, rtl):
                        if all(self.order[g] == ".notdef" for g, _, _ in key):
                            raise ValueError(f"{self.cfg['file']}: no glyph for {seg!r}")
                        out.append((self.code(key), adv, self.box(key), rtl))
                i = j
        return out

    def is_native(self, ch):
        if ch == " ":
            return True
        return (ch.isascii() and ch.isalnum() or ch in self.cfg.get("native", "")) and self.nat(ch) is not None

    def native_box(self, ch):
        if ch not in self.boxes:
            n = self.nat(ch)["PackageRef"].split(".")[-1]
            m = Package(self.meshdir / f"{n}.uasset")
            e = next(e for e in m.exports if m.clsname(e) == "StaticMesh")
            d = sm.parse_lod(sm.R(m.props(e)[1], 42))
            v = np.frombuffer(d["pos"][2], "<f4").reshape(-1, 3)
            self.boxes[ch] = tuple(v.max(0)[[0, 2]] - v.min(0)[[0, 2]])
        return self.boxes[ch]

    def box(self, key):
        if key not in self.info:
            self.info[key] = self._bounds(key)
        return self.info[key]

    def code(self, key):
        if key not in self.clusters:
            self.clusters[key] = FIRST_CODE + len(self.clusters)
        return self.clusters[key]

    # --- output
    def build(self, files):
        """add {pak path: bytes} of the font asset and all new glyph packages"""
        arr = next(p for p in self.props if self.pk.nm(p.name) == "SavedGlyphArray").value
        proto = arr.items[0]
        donors = self._donors()
        for key, code in self.clusters.items():
            x0, y0, x1, y1 = self.box(key)
            num = FIRST_FILE + code - FIRST_CODE
            w, h = x1 - x0, y1 - y0
            files.update(self._mesh(key, (x0 + x1) / 2, (y0 + y1) / 2, w, h, num, donors))
            adv = max(w, 1.0)
            vals = dict(AdvanceWidthEm=adv / self.em, BaselineToBottomEm=-y0 / self.em, LeftBearingEm=x0 / self.em,
                        RightBearingEm=0.0)
            ps = []
            for q in proto.value:
                n = self.pk.nm(q.name)
                c = type(q)()
                for a in ("name", "type", "size", "index", "extra", "guid", "value"):
                    setattr(c, a, getattr(q, a))
                if n == "Name":
                    c.value = struct.pack("<i", code)
                elif n == "FilenameIdx":
                    c.value = struct.pack("<I", num)
                elif n == "PackageRef":
                    c.value = FStr(f"{self.dir}/glyph_{num}.glyph_{num}")
                elif n in vals:
                    fset(c, vals[n])
                ps.append(c)
            arr.items.append(Struct(proto.name, ps))
        self.pk.set_props(self.exp, self.props, self.tail)
        rel = f"finchgame/content/common/fonts/{self.asset}_meshfont"
        head, body = self.pk.tobytes()
        files[rel + ".uasset"], files[rel + ".uexp"] = head, body

    def _donors(self):
        """(w, h, path) of some original glyphs: a new glyph reuses the package (collision hull) of the closest one"""
        out = []
        for f in sorted(self.meshdir.glob("glyph_*.uasset")):
            m = Package(f)
            e = next(e for e in m.exports if m.clsname(e) == "StaticMesh")
            d = sm.parse_lod(sm.R(m.props(e)[1], 42))
            v = np.frombuffer(d["pos"][2], "<f4").reshape(-1, 3)
            w, _, h = v.max(0) - v.min(0)
            out.append((w, h, f))
        return out

    def _mesh(self, key, cx, cy, w, h, num, donors):
        polys = polygons(self._contours(key))
        shift = np.array([cx, cy])
        polys = [(o - shift, [x - shift for x in hs]) for o, hs in polys]
        src = min(donors, key=lambda d: abs(np.log(d[0] / w)) + abs(np.log(d[1] / h)))[2]
        m = Package(src)
        e = next(e for e in m.exports if m.clsname(e) == "StaticMesh")
        props, t = m.props(e)
        r = sm.R(t, 38)
        n = r.u("i")
        out = bytearray(t[:42])
        for i in range(n):
            tmpl = sm.parse_lod(r)
            out += sm.build_lod(lod(polys, (w, h), i == 0, tmpl))
            out += r.raw(24)
        out += r.raw(6 * n)  # no distance fields
        r.raw(28)
        ext = (w / 2, DEPTH, h / 2)
        rad = float(np.sqrt(sum(x * x for x in ext)))
        out += struct.pack("<7f", 0, 0, 0, *ext, rad) + t[r.o:]
        for p in props:
            if m.nm(p.name) == "ExtendedBounds":
                for q in p.value.value:
                    if m.nm(q.name) == "BoxExtent":
                        q.value = Struct("Vector", struct.pack("<3f", *ext))
                    elif m.nm(q.name) == "SphereRadius":
                        fset(q, rad)
        m.set_props(e, props, bytes(out))
        m.rename_export(e, num)
        head, body = m.tobytes()
        rel = f"finchgame/content/common/fonts/mesh/{self.dir.rsplit('/', 1)[1].lower()}/glyph_{num}"
        for ext in (".uasset", ".uexp"):  # make_patches.py diffs against this original glyph
            SOURCES[rel + ext] = src.with_suffix(ext).relative_to("work/x").as_posix()
        return {rel + ".uasset": head, rel + ".uexp": body}


def load_fonts(cfg="fonts/fonts.json"):
    return {k: ArFont(k, v) for k, v in json.loads(Path(cfg).read_text(encoding="utf-8")).items()}
