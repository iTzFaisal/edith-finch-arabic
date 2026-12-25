"""Lay out one Arabic text the way the game's TextTypography does, but right to left.

Rules measured on the original English layouts: a position is the centre of the glyph's box (x right, z up, 0 = top
left of the panel) in font units; line n's baseline is at -(BaseLine + n * (AdvanceHeight + GlyphSpacing.y)); block
height = CellHeight + (lines - 1) * that advance; TextScale = the largest scale whose wrapped text fits
BoundingPanelSize / scale, capped at 1 for SPM_OnlyShrinkToFit, always 1 for SPM_WrapOnly.
"""
import re

SHRINK, WRAP, FIT = "shrink", "wrap", "fit"


def words(font, line):
    """-> [(items, width)] and the gaps in front of them"""
    out, cur, gap = [], [], 0.0
    for it in font.items(line):
        if it[0] is None:
            if cur:
                out.append((gap, cur))
                cur, gap = [], 0.0
            gap += it[1]
        else:
            cur.append(it)
    if cur:
        out.append((gap, cur))
    return out


def width(ws):
    return sum((g if i else 0) + sum(x[1] for x in w) for i, (g, w) in enumerate(ws))


def wrap(paras, limit):
    lines = []
    for ws in paras:
        cur = []
        for w in ws:
            if cur and width(cur + [w]) > limit + 0.01:
                lines.append(cur)
                cur = []
            cur.append(w)
        lines.append(cur)
    return lines


def balance(paras, limit, n):
    """narrowest limit that keeps n lines: avoids a single word on the last line"""
    lo, hi = limit * 0.4, limit
    for _ in range(12):
        m = (lo + hi) / 2
        ls = wrap(paras, m)
        if len(ls) <= n and max(map(width, ls)) <= m + 0.01:
            hi = m
        else:
            lo = m
    return wrap(paras, hi)


def place(font, line, right):
    """visual placement of one line -> [(code, x centre, z centre rel. to the baseline)] in LOGICAL (reading) order:
    the game reveals the glyphs in string order"""
    out = []
    pen = right
    flat = []
    for i, (gap, w) in enumerate(line):
        # a gap belongs to a left-to-right run only when both neighbours do
        flat += ([(None, gap, None, flat[-1][3] or w[0][3])] if i else []) + list(w)
    i = 0
    while i < len(flat):
        rtl = flat[i][3]
        j = i
        while j < len(flat) and (flat[j][3] == rtl):
            j += 1
        seg = flat[i:j]
        while not rtl and seg[-1][0] is None:  # a space after a number belongs to the RTL text
            seg.pop()
            j -= 1
        w = sum(x[1] for x in seg)
        p = pen if rtl else pen - w
        for code, adv, box, _ in seg:
            if rtl:
                p -= adv
            if code is not None:
                out.append((code, p + (box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
            else:
                out.append((None, 0, 0))
            if not rtl:
                p += adv
        pen -= w
        i = j
    return out


def layout(font, text, panel, mode=SHRINK, halign="right", valign="top", gap=20.0, max_scale=None, right_edge=None):
    """-> (string of private codes in reading order, [(x, z)] per visible glyph, scale)"""
    paras = [words(font, ln) for ln in re.split(r"\r\n|\r|\n", text)]
    step = font.adv + gap
    pw, ph = panel

    def lines_at(s):
        ls = wrap(paras, pw / s)
        ok = max(map(width, ls)) <= pw / s + 0.01 and font.cell + (len(ls) - 1) * step <= ph / s + 0.01
        return ls, ok

    cap = {SHRINK: 1.0, WRAP: 1.0, FIT: 1e9}[mode]
    if max_scale:
        cap = min(cap, max_scale)
    if mode == WRAP:
        s = 1.0
    else:
        lo, hi = 0.0, min(cap, 2 * ph / font.cell)
        if lines_at(hi)[1]:
            lo = hi
        else:
            for _ in range(40):
                m = (lo + hi) / 2
                if lines_at(m)[1]:
                    lo = m
                else:
                    hi = m
        s = lo
    ls = lines_at(s)[0]
    if len(ls) > len(paras):
        ls = balance(paras, pw / s, len(ls))
    W, H = pw / s, ph / s
    height = font.cell + (len(ls) - 1) * step
    top = {"top": 0.0, "center": (H - height) / 2, "bottom": H - height}[valign]
    block = max(map(width, ls))
    chars, pos = [], []
    for n, ln in enumerate(ls):
        w = width(ln)
        if halign == "center":
            r = (W + w) / 2
        else:
            r = W
            if right_edge is not None:  # the English block's right edge, moved out if Arabic is wider
                r = min(W, max(right_edge / s, block))
        base = -(top + font.base + n * step)
        for code, x, z in place(font, ln, r):
            if code is None:
                chars.append(" ")
            else:
                chars.append(chr(code))
                pos.append((x, base + z))
        chars.append("\r" if n + 1 < len(ls) else "")
    return "".join(chars), pos, s
