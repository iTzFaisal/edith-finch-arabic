"""text/ar_*.json + fonts -> dist/iTzFaisal-Arabic/romfs/FinchGame/Content/Paks/FinchGame-Switch_P.pak

  uv run tools/build_mod.py [--only REGEX of ids] [--text extra.json]
"""
import argparse
import json
import re
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import images  # noqa: E402
import uepak  # noqa: E402
import arfont  # noqa: E402
from arfont import load_fonts  # noqa: E402
from gametext import PAK, X, all_texts, unpack  # noqa: E402
from textlayout import FIT, SHRINK, WRAP, layout  # noqa: E402
from uasset import FStr, Package, Prop  # noqa: E402

OUT = Path("dist/iTzFaisal-Arabic/romfs/FinchGame/Content/Paks/FinchGame-Switch_P.pak")
SOURCES = Path("work/sources.json")  # new file -> the original it was derived from
ARABIC = re.compile("[\u0600-\u06ff]")
MODES = {None: FIT, "#ESizingPanelMode::SPM_OnlyShrinkToFit": SHRINK, "#ESizingPanelMode::SPM_WrapOnly": WRAP}
HAL = {None: "left", "#EHTA_Center": "center", "#EHTA_Right": "right"}
VAL = {None: "top", "#EVRTA_TextBottom": "bottom", "#EVRTA_TextCenter": "center"}
LEAD = {"house_nameplate_": 0.2, "house_memento_viewmaster": 0.1, "(swingset|bathtub)_storyobject": 0.12}  # extra line distance (em): dots under the name touch the dates
# title: common right edge, and room between the hamza of the 2nd line and the dots of the 3rd (font units)
OFFSET = {"menus_logo_finch": (-41, -23), "menus_logo_edith": (16, 0), "menus_logo_whatremainsof": (112, 22)}
LOADER = "finchgame/config/defaultglyphloader.ini"


def load_translations(extra=None):
    ar = {}
    for f in sorted(Path("text").glob("ar_*.json")):
        ar.update(json.loads(f.read_text(encoding="utf-8")))
    fx = Path("text/fixups.json")
    if fx.exists():
        fx = json.loads(fx.read_text(encoding="utf-8"))
        for a, b in fx.get("replace", []):
            ar = {k: v.replace(a, b) for k, v in ar.items()}
        ar.update(fx.get("id", {}))
    if extra:
        ar.update(json.loads(Path(extra).read_text(encoding="utf-8")))
    return ar


def prop(t, name):
    return next((q for q in t.props if t.pk.nm(q.name) == name), None)


def set_scale(t, s, hashes):
    q = prop(t, "TextScale")
    if q:
        q.value = struct.pack("<f", s)
        return
    if abs(s - 1) < 1e-6:
        return
    q = Prop()
    for n in ("TextScale", "FloatProperty"):
        t.pk.add_name(n, hashes[n])
    q.name, q.type = (t.pk.names.index("TextScale"), 0), (t.pk.names.index("FloatProperty"), 0)
    q.size, q.index, q.extra, q.guid, q.value = 4, 0, b"", b"\0", struct.pack("<f", s)
    i = next(i for i, p in enumerate(t.props) if t.pk.nm(p.name) == "TextString")
    t.props.insert(i, q)


def arabize(t, font, ar, scales):
    s = t.shown
    old = s.get("TextScale", 1.0)
    mode = MODES[s.get("SizingPanelMode")]
    hal = HAL[s.get("HorizontalAlignment")]
    right = None
    if hal == "left" and t.pos:
        # keep the block where the English one is seen: same right edge
        right = max(p[1] for p in t.pos) * old + 0.25 * font.em * old
        if "journal" in t.id:  # the handwritten page ends at the panel's edge
            right -= (1.0 if "page_2" in t.id else 0.3) * font.em * old
    panel = s["BoundingPanelSize"]
    if right and max(p[2] for p in t.pos) - min(p[2] for p in t.pos) > font.adv:
        # several English lines: wrap where they wrapped, the panel is often wider than the page behind it
        panel = (min(panel[0], right), panel[1])
    gap = s["GlyphSpacing"][1] if "GlyphSpacing" in s else 20.0
    gap += font.cfg.get("lead", 0) * font.em + sum(v for k, v in LEAD.items() if re.match(k, t.id)) * font.em
    # FIT panels grow short texts: don't let Arabic become much bigger than the English was
    txt, pos, scale = layout(font, ar, panel, mode, hal, VAL[s.get("VerticalAlignment")], gap,
                             max_scale=old * 1.15 if mode == FIT else None, right_edge=right)
    if t.id in OFFSET:
        pos = [(x + OFFSET[t.id][0], z + OFFSET[t.id][1]) for x, z in pos]
    if mode != WRAP and old > 0:
        scales.append((scale / old, t.id, ar))
    prop(t, "TextString").value = FStr(txt)
    prop(t, "TextString").value.wide = True
    q = prop(t, "RelativePositions")
    # count, inner struct tag (its size field at +16 of the tag), vectors (x = 2.5: glyph depth)
    raw = bytearray(q.value[:53])
    struct.pack_into("<i", raw, 0, len(pos))
    struct.pack_into("<i", raw, 4 + 16, 12 * len(pos))
    q.value = bytes(raw) + b"".join(struct.pack("<3f", 2.5, x, z) for x, z in pos)
    set_scale(t, scale, HASHES)
    if "TeaserLength" in s:
        p = prop(t, "TeaserLength")
        n, = struct.unpack("<i", p.value)
        p.value = struct.pack("<i", max(1, round(n * len(txt) / max(1, len(t.en)))))
    t.pk.set_props(t.exp, t.props, t.tail)


HASHES = {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--text")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    ar = load_translations(a.text)
    if a.only:
        ar = {k: v for k, v in ar.items() if re.search(a.only, k)}
    en = json.loads(Path("text/en.json").read_text(encoding="utf-8"))
    fonts = load_fonts()
    alltx = all_texts()
    for _, pk, _ in alltx:
        for n in ("TextScale", "FloatProperty"):
            if n in pk.names:
                HASHES.setdefault(n, pk.hashes[pk.names.index(n)])
    files, scales, latin = {}, [], {}
    done = set()
    for f, pk, ts in alltx:
        touched = False
        for t in ts:
            fname = t.shown["Font"].split(":")[1].rsplit("_", 1)[0].lower()
            if t.id in ar and ARABIC.search(ar[t.id]) and t.pos:
                arabize(t, fonts[fname], ar[t.id], scales)
                touched = True
                done.add(t.id)
            else:
                latin.setdefault(fname, set()).update(map(ord, t.en))
        if touched:
            h, x = pk.tobytes()
            files[f], files[f.rsplit(".", 1)[0] + ".uexp"] = h, x
    for n, fo in fonts.items():
        if fo.clusters:
            fo.build(files)
        print(f"  {n}: {len(fo.clusters)} Arabic glyphs ({fo.cfg['file']})")
    images.build(files)
    files[LOADER] = loader(fonts, latin)
    if a.text is None and not a.only:
        miss = [k for k in en if k not in ar]
        print("untranslated:", len(miss), miss[:10])
    scales.sort()
    print("texts:", len(done), "scale vs English: min", [(round(s, 2), i) for s, i, _ in scales[:12]])
    if OUT.exists():
        OUT.unlink()
    SOURCES.write_text(json.dumps(arfont.SOURCES), encoding="utf-8")
    uepak.build(files, OUT, compress=True)
    print(OUT, len(files), "files", OUT.stat().st_size // 1024, "KB (raw", sum(map(len, files.values())) // 1024, "KB)")


def loader(fonts, latin):
    """the list of glyphs the game preloads for English"""
    unpack_ini()
    lines = (X / LOADER).read_text(encoding="utf-8-sig").splitlines()
    out = []
    for ln in lines:
        m = re.match(r'\+EnglishLoad=\(FontName="([^"]+)", CharList=\(([\d, ]*)\)\)', ln)
        if m and m[1].lower() in fonts:
            fo = fonts[m[1].lower()]
            keep = {int(c) for c in m[2].split(",")}
            chars = sorted(keep | fo.used_native) + sorted(fo.clusters.values())
            ln = f'+EnglishLoad=(FontName="{m[1]}", CharList=({", ".join(map(str, chars))}))'
        out.append(ln)
    return ("\r\n".join(out) + "\r\n").encode("utf-8")


def unpack_ini():
    d = X / LOADER
    if not d.exists():
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_bytes(uepak.Pak(PAK).read(LOADER))


if __name__ == "__main__":
    main()
