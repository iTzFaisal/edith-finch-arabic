"""Draw texts as the build lays them out: panel (grey), English glyph area (blue), Arabic glyphs (black).
Latin glyphs of the game's own fonts are drawn as grey boxes.

  uv run tools/preview.py OUT.png REGEX_OF_IDS [first]      24 texts per sheet
  uv run tools/preview.py --report                          texts that leave their panel or became small
"""
import re
import struct
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_mod as bm  # noqa: E402
from arfont import FIRST_CODE, load_fonts  # noqa: E402

CW, CH, COLS, PER = 460, 250, 4, 24


def rows(rx):
    ar, fonts, seen = bm.load_translations(), load_fonts(), set()
    todo = []
    for f, pk, ts in bm.all_texts():
        for t in ts:
            for n in ("TextScale", "FloatProperty"):
                if n in pk.names:
                    bm.HASHES.setdefault(n, pk.hashes[pk.names.index(n)])
            key = (t.id, str(t.shown.get("BoundingPanelSize")), t.shown.get("TextScale"))
            if t.id in ar and t.pos and bm.ARABIC.search(ar[t.id]) and re.search(rx, t.id) and key not in seen:
                seen.add(key)
                todo.append(t)
    for t in todo:
        fo = fonts[t.shown["Font"].split(":")[1].rsplit("_", 1)[0].lower()]
        old, en, panel = t.shown.get("TextScale", 1.0), t.pos, t.shown["BoundingPanelSize"]
        got = []
        bm.arabize(t, fo, ar[t.id], got)
        txt = bm.prop(t, "TextString").value
        raw = bm.prop(t, "RelativePositions").value
        pos = [struct.unpack_from("<3f", raw, 53 + 12 * i)[1:] for i in range(struct.unpack_from("<i", raw)[0])]
        q = bm.prop(t, "TextScale")
        s = struct.unpack("<f", q.value)[0] if q else 1.0
        yield t, fo, str(txt), pos, s, old, en, panel, {v: k for k, v in fo.clusters.items()}


def glyph_box(fo, ch, keys):
    if ord(ch) >= FIRST_CODE:
        return fo.box(keys[ord(ch)])
    w, h = fo.native_box(ch)
    return 0, 0, w, h


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "--report":
        for t, fo, txt, pos, s, old, en, panel, keys in rows("."):
            vis = [c for c in txt if not c.isspace()]
            b = [glyph_box(fo, c, keys) for c in vis]
            x0 = min(p[0] - (q[2] - q[0]) / 2 for p, q in zip(pos, b)) * s
            x1 = max(p[0] + (q[2] - q[0]) / 2 for p, q in zip(pos, b)) * s
            y0 = -min(p[1] - (q[3] - q[1]) / 2 for p, q in zip(pos, b)) * s
            m = 0.12 * fo.em * s
            enx = max(p[1] for p in en) * old + 0.6 * fo.em * old
            why = []
            if x0 < -m or x1 > panel[0] + m:
                why.append(f"x {x0:.0f}..{x1:.0f} of {panel[0]:.0f}")
            if y0 > panel[1] + m:
                why.append(f"bottom {y0:.0f} of {panel[1]:.0f}")
            if s / old < 0.8:
                why.append(f"scale {old:.2f}->{s:.2f}")
            if x1 > enx + 0.5 * fo.em * old and t.shown.get("HorizontalAlignment") is None:
                why.append(f"right {x1:.0f} vs English {enx:.0f}")
            if why:
                print(t.id, "|", "; ".join(why), "|", t.en[:40].replace("\r", "/"))
        return
    first = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    todo = list(rows(sys.argv[2]))
    print(len(todo), "texts")
    todo = todo[first:first + PER]
    im = Image.new("RGB", (COLS * CW, -(-len(todo) // COLS) * CH), "white")
    d = ImageDraw.Draw(im)
    for i, (t, fo, txt, pos, s, old, en, panel, keys) in enumerate(todo):
        ox, oy = i % COLS * CW + 10, i // COLS * CH + 24
        k = min((CW - 20) / panel[0], (CH - 34) / panel[1])
        d.text((ox, oy - 20), f"{t.id}  {old:.2f}->{s:.2f}", fill="red")
        d.rectangle((ox, oy, ox + panel[0] * k, oy + panel[1] * k), outline="#bbbbbb")
        xs, ys = [p[1] * old * k for p in en], [-p[2] * old * k for p in en]
        d.rectangle((ox + min(xs), oy + min(ys), ox + max(xs), oy + max(ys)), outline="#88aaff")
        for c, (x, z) in zip([c for c in txt if not c.isspace()], pos):
            x0, y0, x1, y1 = glyph_box(fo, c, keys)
            fx, fy = x - (x0 + x1) / 2, z - (y0 + y1) / 2
            if ord(c) < FIRST_CODE:
                d.rectangle((ox + (x - (x1 - x0) / 2) * s * k, oy - (z + (y1 - y0) / 2) * s * k,
                             ox + (x + (x1 - x0) / 2) * s * k, oy - (z - (y1 - y0) / 2) * s * k), outline="#666666")
                continue
            for con in fo._contours(keys[ord(c)]):
                a = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(con, con[1:] + con[:1]))
                pts = [(ox + (px + fx) * s * k, oy - (py + fy) * s * k) for px, py in con]
                d.polygon(pts, fill="black" if (a > 0) == (fo_sign(fo, keys)) else "white")
    im.save(sys.argv[1])


def fo_sign(fo, keys, cache={}):
    if fo.asset not in cache:
        k = next(iter(fo.clusters))
        big = max(fo._contours(k), key=lambda c: abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(c, c[1:] + c[:1]))))
        cache[fo.asset] = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(big, big[1:] + big[:1])) > 0
    return cache[fo.asset]


if __name__ == "__main__":
    main()
