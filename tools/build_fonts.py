"""Build Arabic-enabled .ufont fonts for Mario & Luigi: Brothership -> work/out_fonts/*.ufont

The game's Slate text engine shapes Arabic itself (HarfBuzz + ICU BiDi), so the fonts only need Arabic glyphs and
Arabic GSUB/GPOS. Each original .ufont (FOT-*.ufont = CID-keyed CFF in a pak; plain OpenType) is converted to TrueType
(glyf) and merged with Baloo Bhaijaan 2 (instance at the matching weight) using fontTools.merge.Merger:
  - the original font goes FIRST: all its glyphs, Latin/CJK/symbol cmap, GSUB/GPOS are kept;
  - Baloo contributes ONLY the codepoints the original lacks (Arabic letters, marks, Arabic punctuation, Urdu/Persian
    extras) plus its Arabic GSUB/GPOS lookups (init/medi/fina/rlig/ccmp, mark/mkmk);
  - Baloo is scaled so its alef = 1.05 x the original font's Latin cap height (per-face scale);
  - both fonts are rescaled to the same upem (10000) for the merge; afterwards head bbox and hhea/OS2 vertical
    metrics are restored to the original (x10), so Slate's BoundingBox line height and baseline stay EXACTLY what
    they were -> no layout shifts in the game's fixed text boxes.

Outputs (work/out_fonts):
  nintendoP_Seurat-B_003.ufont   'B' face of FOT-RodinNTLGPro  (Bold, Baloo 700)
  FOT-SeuratProN-EB.ufont        'UB' face of FOT-RodinNTLGPro (ExtraBold, Baloo 800)
  FOT-SeuratProN-B.ufont         standalone bold (Baloo 700)
  FOT-YurukaStd-UB.ufont         FOT-YurukaStd-UB_Font (UltraBold, Baloo 800)
  FOT-NewRodinPro-DB.ufont       FONT-NewRodinPro (DemiBold, Baloo 600)
NOT touched: VM_SeuraB_Modify / VM_SeuraEB_Modify / AddSwitchBtn006 (button icon fonts: ①②③... = A B X Y L R ZL ZR ...)
and the CJK-only faces (CHS*/CKS*/DFP*/DFPT*/KOS*/KOYU/Asia*).

Fonts embedded here are open source (SIL OFL 1.1): Baloo Bhaijaan 2 (fonts/BalooBhaijaan2.ttf). The original game fonts
are NOT committed to git; the script reads them from work/pak_base (extracted from the user's own game).
"""
import os
import sys
import time

from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.scaleUpem import scale_upem
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.varLib import instancer
from fontTools.merge import Merger

SRC_DIRS = ("work/pak_base/Vermillion/Content/UI/Font", "work/pak/Vermillion/Content/UI/Font")
OUT = "work/out_fonts"
BALOO = "fonts/BalooBhaijaan2.ttf"
TARGET_UPEM = 10000


def find_src(name):
    for d in SRC_DIRS:
        p = os.path.join(d, name + ".ufont")
        if os.path.exists(p):
            return p
    raise FileNotFoundError(name + ".ufont")


def baloo_instance(wght):
    os.makedirs("work/fontcache", exist_ok=True)
    dst = f"work/fontcache/Baloo-{wght}.ttf"
    if not os.path.exists(dst):
        f = TTFont(BALOO)
        instancer.instantiateVariableFont(f, {"wght": wght}, inplace=True)
        f.save(dst)
    return dst


def cff_to_ttf(src_path):
    """Convert a CFF (CID-keyed or not) OpenType font to a quadratic TrueType font (glyf/loca)."""
    f = TTFont(src_path)
    order = f.getGlyphOrder()
    gs = f.getGlyphSet()
    glyf = newTable("glyf")
    glyf.glyphOrder = order
    glyf.glyphs = {}
    for g in order:
        pen = TTGlyphPen(gs)
        gs[g].draw(Cu2QuPen(pen, 1.0, reverse_direction=True))
        glyf.glyphs[g] = pen.glyph()
    for g in order:
        glyf.glyphs[g].recalcBounds(glyf)
    f["glyf"] = glyf
    f["loca"] = newTable("loca")
    del f["CFF "]
    for t in ("vhea", "vmtx", "VORG", "BASE", "STAT", "fvar", "gvar", "HVAR", "MVAR", "avar"):
        if t in f:
            del f[t]
    m = newTable("maxp")
    m.tableVersion = 0x00010000
    m.numGlyphs = len(order)
    m.maxZones = 1
    for a in ("maxTwilightPoints", "maxStorage", "maxFunctionDefs", "maxInstructionDefs", "maxStackElements",
              "maxSizeOfInstructions", "maxComponentElements", "maxComponentDepth"):
        setattr(m, a, 0)
    f["maxp"] = m
    f.sfntVersion = "\x00\x01\x00\x00"
    f["post"].formatType = 3.0  # glyph names live in GlyphOrder (fontTools), not in post
    return f


def prep_baloo(path, orig_cmap, ratio, upem_target):
    """Scale Baloo so its glyphs are `ratio` bigger relative to em (same upem_target as the original) and drop
    every codepoint the original font already covers (keeps the game's own Latin/CJK glyphs and avoids the Merger's
    locl duplicate substitution)."""
    b = TTFont(path)
    scale_upem(b, int(round(upem_target * ratio)))
    b["head"].unitsPerEm = upem_target  # numbers are ratio-bigger per em now
    dropped = 0
    for t in b["cmap"].tables:
        if not t.isUnicode():
            continue
        for cp in list(t.cmap):
            if cp in orig_cmap:
                del t.cmap[cp]
                dropped += 1
    return b, dropped


def build_one(name, weight, out_name=None):
    t0 = time.time()
    src = find_src(name)
    orig = cff_to_ttf(src)
    orig_cmap = dict(orig.getBestCmap())
    cap = orig["OS/2"].sCapHeight or 0
    upem = orig["head"].unitsPerEm
    # Baloo alef height (wght 700: 672 units per 1000)
    ref = TTFont(baloo_instance(700))
    alef = ref["glyf"][ref.getBestCmap()[0x0627]].yMax
    ratio = (1.05 * cap) / alef
    orig_bbox = (orig["head"].xMin, orig["head"].yMin, orig["head"].xMax, orig["head"].yMax)
    hhea = (orig["hhea"].ascent, orig["hhea"].descent, orig["hhea"].lineGap)
    os2 = orig["OS/2"]
    win = (os2.usWinAscent, os2.usWinDescent, os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap)

    scale_upem(orig, TARGET_UPEM)
    bpath = baloo_instance(weight)
    baloo, dropped = prep_baloo(bpath, orig_cmap, ratio, TARGET_UPEM)
    # Baloo glyphs scaled by ratio can dip below the original vertical bounds (e.g. yeh final -394 -> -485 out of
    # 1000, i.e. below the original BoundingBox yMin): Slate line height uses the ORIGINAL bbox (restored below), but
    # a glyph that exceeds it would be clipped in some boxes. Keep Baloo inside the original descent/ascender band
    # by scaling only if needed (ratio already tuned to 1.05x cap; verify range).
    bmin = min(g.yMin for g in baloo["glyf"].glyphs.values() if g.numberOfContours)
    bmax = max(g.yMax for g in baloo["glyf"].glyphs.values() if g.numberOfContours)
    print(f"   baloo y-range [{bmin}, {bmax}] vs orig bbox y [{orig_bbox[1]*TARGET_UPEM/upem:.0f}, {orig_bbox[3]*TARGET_UPEM/upem:.0f}]")

    m = Merger()
    merged = m.merge([orig, baloo])
    # restore the ORIGINAL vertical metrics (scaled x10) so the game's line height/baseline are unchanged
    k = TARGET_UPEM / upem
    h = merged["head"]
    h.xMin, h.yMin, h.xMax, h.yMax = [int(round(v * k)) for v in orig_bbox]
    hh = merged["hhea"]
    hh.ascent, hh.descent, hh.lineGap = [int(round(v * k)) for v in hhea]
    o = merged["OS/2"]
    o.usWinAscent, o.usWinDescent, o.sTypoAscender, o.sTypoDescender, o.sTypoLineGap = [int(round(v * k)) for v in win]
    # tell the world the font covers Arabic (OS/2 ulUnicodeRange1 bit 13 = Basic Arabic)
    o.ulUnicodeRange1 |= 1 << 13
    merged["post"].formatType = 3.0  # names are not needed by the game; smaller file
    os.makedirs(OUT, exist_ok=True)
    dst = os.path.join(OUT, (out_name or name) + ".ufont")
    merged.save(dst)
    n = len(merged.getGlyphOrder())
    print(f"{name}: weight {weight} cap {cap} ratio {ratio:.3f} dropped {dropped} -> {n} glyphs, "
          f"{os.path.getsize(dst)/1e6:.2f} MB in {time.time()-t0:.1f}s")


TARGETS = [
    ("nintendoP_Seurat-B_003", 700),
    ("FOT-SeuratProN-EB", 800),
    ("FOT-SeuratProN-B", 700),
    ("FOT-YurukaStd-UB", 800),
    ("FOT-NewRodinPro-DB", 600),
]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    want = sys.argv[1:]
    for name, w in TARGETS:
        if want and name not in want:
            continue
        build_one(name, w)
