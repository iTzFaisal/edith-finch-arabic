"""Redraw the text baked into the journal art and the controller / pause prompts.

  uv run tools/images.py        -> work/tex/ar_*.png (to look at)
build_mod.py calls build(files).
"""
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arfont import ArFont, polygons  # noqa: E402
from gametext import PAK, X  # noqa: E402
from tex import Texture  # noqa: E402
import uepak  # noqa: E402

J = "finchgame/content/common/characters/edithjournal/edithjournal_v6/"
P = "finchgame/content/common/ui/engagement/en-us/"
SS = 6
K = 2048 / 2000  # the rectangles below were read off a 2000 px wide view

NAMES = {  # name part only: the handwritten dates under it stay
    "إديث": (1028, 210, 1092, 243), "ميلتون": (805, 255, 880, 288), "لويس": (612, 286, 692, 322),
    "غاس": (1075, 416, 1130, 447), "غريغوري": (1272, 400, 1350, 433), "داون": (822, 493, 895, 518),
    "سام": (1060, 648, 1116, 682), "والتر": (1388, 630, 1470, 664), "مولي": (530, 691, 597, 732),
    "كالفن": (866, 716, 942, 748), "باربرا": (662, 778, 752, 814), "أودين": (1436, 783, 1502, 812),
    "إيدي": (1024, 888, 1075, 921),
}
LEAVES = {"سانجاي": (672, 400, 738, 434), "كاي": (1252, 526, 1300, 562), "سفين": (864, 855, 926, 889),
          "إنغبورغ": (1632, 776, 1714, 816)}
BANNER = (462, 66, 712, 114)


def fonts():
    return (ArFont("architectsdaughter", {"file": "PlaypenSansArabic.ttf", "wght": 600, "alef": 1.0}),
            ArFont("lstkclarendonbold", {"file": "Lalezar.ttf", "alef": 1.0}))


def mask(font, text, box=None, height=None, grow=0.0, stroke=0):
    """coverage image of `text` that fits in box (w, h), or with an alef of `height` px; -> (L image, baseline y)"""
    items, pen = [], 0.0
    for _, key, adv in font._shape(text, True):
        pen -= adv
        items.append((pen, key))
    polys = []
    for x, key in items:
        for outer, holes in polygons(font._contours(key)):
            polys.append((np.array(outer) + (x, 0), [np.array(h) + (x, 0) for h in holes]))
    allp = np.vstack([o for o, _ in polys])
    lo, hi = allp.min(0), allp.max(0)
    k = min(box[0] / (hi[0] - lo[0]), box[1] / (hi[1] - lo[1])) if box else height / font.cap
    m = stroke + 2
    W, H = (int(np.ceil(v * k)) + 2 * m for v in hi - lo)
    im = Image.new("L", (W * SS, H * SS), 0)
    d = ImageDraw.Draw(im)

    def tr(p):
        return [(((x - lo[0]) * k + m) * SS, ((hi[1] - y) * k + m) * SS) for x, y in p]
    for o, holes in polys:
        one = Image.new("L", im.size, 0)
        e = ImageDraw.Draw(one)
        e.polygon(tr(o), fill=255)
        for h in holes:
            e.polygon(tr(h), fill=0)
        im.paste(255, (0, 0), one)
    if grow:
        r = int(grow * SS) | 1
        im = Image.fromarray(cv2.dilate(np.asarray(im), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r, r))))
    return im.resize((W, H), Image.BOX), hi[1] * k + m


def scaled(r, k=K):
    return [round(v * k) for v in r]


def inside(lab, n, rect):
    """labels of the connected strokes whose centre lies in rect"""
    x0, y0, x1, y1 = rect
    c = ndimage.center_of_mass(np.ones(lab.shape), lab, range(1, n + 1))
    return [i + 1 for i, (y, x) in enumerate(c) if x0 <= x <= x1 and y0 <= y <= y1]


def put(im, m, cx, cy, color):
    im.paste(color, (round(cx - m.width / 2), round(cy - m.height / 2)), m)


def tree_names(t, hand):
    im = t.image()
    a = np.asarray(im).copy()
    lab, n = ndimage.label(a > 40, np.ones((3, 3)))
    for r in NAMES.values():
        gone = np.isin(lab, inside(lab, n, scaled(r)))
        a[ndimage.binary_dilation(gone, iterations=3) & ((lab == 0) | gone)] = 0
    im = Image.fromarray(a)
    for name, r in NAMES.items():
        x0, y0, x1, y1 = scaled(r)
        m, _ = mask(hand, name, box=((x1 - x0) * 1.1, y1 - y0 + 6))
        put(im, m, (x0 + x1) / 2, (y0 + y1) / 2 - 4, 255)
    return im


def wipe(rgb, rect, border=False):
    """remove the ink strokes in rect; strokes that also run outside it (leaf and banner outlines) stay"""
    x0, y0, x1, y1 = rect
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    pad = 40
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), x1 + pad, y1 + pad
    sub = rgb[Y0:Y1, X0:X1].copy()
    ink = g[Y0:Y1, X0:X1] < np.median(g[y0:y1, x0:x1]) - 14
    lab, n = ndimage.label(ink, np.ones((3, 3)))
    box = [x0 - X0, y0 - Y0, x1 - X0, y1 - Y0]
    keep = []
    for i, s in enumerate(ndimage.find_objects(lab), 1):
        if s[1].start >= box[0] - 6 and s[1].stop <= box[2] + 6 and s[0].start >= box[1] - 6 and s[0].stop <= box[3] + 6:
            keep.append(i)
    m = ndimage.binary_dilation(np.isin(lab, keep), iterations=3).astype("u1") * 255
    rgb[Y0:Y1, X0:X1] = cv2.inpaint(sub, m, 4, cv2.INPAINT_TELEA)
    return rgb


def tree_page(t, hand):
    a = np.asarray(t.image()).copy()
    for r in [*LEAVES.values(), BANNER]:
        a = wipe(a, scaled(r))
    im = Image.fromarray(a)
    for name, r in LEAVES.items():
        x0, y0, x1, y1 = scaled(r)
        m, _ = mask(hand, name, box=((x1 - x0) * 0.98, (y1 - y0) * 0.95))
        put(im, m, (x0 + x1) / 2, (y0 + y1) / 2, (22, 22, 22))
    x0, y0, x1, y1 = scaled(BANNER)
    out, _ = mask(hand, "آل فينش", box=((x1 - x0) * 0.8, (y1 - y0) * 1.0), grow=5, stroke=4)
    fill, _ = mask(hand, "آل فينش", box=((x1 - x0) * 0.8, (y1 - y0) * 1.0), stroke=4)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 + 2
    put(im, out, cx, cy, (22, 22, 22))
    put(im, fill, cx, cy, a[y0 + 10, (x0 + x1) // 2].tolist() and tuple(np.median(a[y0:y1, x0:x1], (0, 1)).astype(int)))
    return im


def mirrored(t, jobs):
    """pages that are stored mirrored: (rect, text, font, rect of the old text if different)"""
    a = np.asarray(t.image()).copy()
    for r, _, _, old in jobs:
        a = wipe(a, old or r)
    im = Image.fromarray(a)
    for (x0, y0, x1, y1), text, hand, _ in jobs:
        m, _ = mask(hand, text, box=(x1 - x0, y1 - y0))
        put(im, m.transpose(Image.FLIP_LEFT_RIGHT), (x0 + x1) / 2, (y0 + y1) / 2, (22, 22, 22))
    return im


def prompt(t, menu, lines, buttons=()):
    old = t.image()
    im = Image.new("RGB", old.size, (0, 0, 0))
    ys = np.nonzero(np.asarray(old.convert("L")).max(1) > 60)[0]
    top = ys[0]
    for i, s in enumerate(lines):
        m, base = mask(menu, s, height=30)
        put(im, m, 960, top + 22 + i * 66 - base + m.height / 2 + 12, (255, 255, 255))
    for (x0, y0, x1, y1), at, s in buttons:
        im.paste(old.crop((x0, y0, x1, y1)), (at, y0))
        m, base = mask(menu, s, height=30)
        im.paste((255, 255, 255), (at - 14 - m.width, round((y0 + y1) / 2 + 14 - base)), m)
    return im


def make():
    hand, menu = fonts()
    todo = [J + n for n in ("edithjournal_names_o", "edithjournal_a_c", "edithjournal_c_c", "finale_journaldrawing_c")]
    todo += [P + n for n in ("controllerdisconnect", "engagementprompt", "gamepausedprompt", "switchprofileprompt")]
    pak = uepak.Pak(PAK)
    for rel in todo:
        for ext in (".uasset", ".uexp", ".ubulk"):
            d = X / (rel + ext)
            if not d.exists() and rel + ext in pak.entries:
                d.parent.mkdir(parents=True, exist_ok=True)
                d.write_bytes(pak.read(rel + ext))
        t = Texture(X / (rel + ".uasset"))
        n = rel.rsplit("/", 1)[1]
        k = 2048 / 900
        im = {
            "edithjournal_names_o": lambda: tree_names(t, hand),
            "edithjournal_a_c": lambda: tree_page(t, hand),
            "edithjournal_c_c": lambda: mirrored(t, [(scaled((346, 311, 420, 349), k), "أمي", hand, None)]),
            "finale_journaldrawing_c": lambda: mirrored(t, [
                (scaled((436, 312, 515, 368), k), "إديث", hand, scaled((424, 326, 517, 394), k)), (scaled((184, 232, 236, 247), k), "آل فينش", hand, None)]),
            "controllerdisconnect": lambda: prompt(t, menu, ["يرجى توصيل ذراع تحكم"]),
            "engagementprompt": lambda: prompt(t, menu, ["اضغط أي زر"]),
            "gamepausedprompt": lambda: prompt(t, menu, ["اللعبة متوقفة مؤقتًا"]),
            "switchprofileprompt": lambda: prompt(
                t, menu, ["ستفقد كل تقدم غير محفوظ.", "هل تريد تبديل الحساب؟"],
                [((623, 572, 706, 656), 1180, "موافق"), ((1019, 572, 1102, 656), 800, "إلغاء")]),
        }[n]()
        t.replace(im)
        yield rel, t, im


def build(files):
    for rel, t, _ in make():
        files.update(t.files(rel))


if __name__ == "__main__":
    for rel, t, im in make():
        t.image().save(f"work/tex/ar_{rel.rsplit('/', 1)[1]}.png")
        print(rel)
