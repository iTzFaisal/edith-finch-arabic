"""Preview Arabic text through a built .ufont the way Slate does (HarfBuzz shaping, RTL/LTR runs) -> PNG.

Usage: uv run tools/preview.py out.png "نص" [--font nintendoP_Seurat-B_003] [--size 40]
"""
import argparse
import os
import sys

import freetype
import numpy as np
import uharfbuzz as hb
from PIL import Image

OUT_FONTS = "work/out_fonts"


def shape(path, text, size, upem, ft):
    face = hb.Face(hb.Blob.from_file_path(path))
    font = hb.Font(face)
    font.scale = (face.upem, face.upem)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": True, "liga": True})
    scale = size / face.upem
    return buf, scale


def render(font_path, text, size, bg=(255, 255, 255), fg=(20, 20, 20)):
    ft = freetype.Face(font_path)
    ft.set_char_size(int(size * 64), 0, 72, 72)
    lines = text.replace("\\r\\n", "\n").replace("\\n", "\n").split("\n")
    rendered = []
    for line in lines:
        buf, scale = shape(font_path, line, size, ft.face_flags and 1000, ft)
        total = sum(p.x_advance for p in buf.glyph_positions) * scale
        rendered.append((buf, scale, total))
    W = int(max(r[2] for r in rendered) + 80)
    lh = int(size * 1.7)
    H = lh * len(lines) + 40
    img = Image.new("RGB", (W, H), bg)
    for li, (buf, scale, total) in enumerate(rendered):
        pen_x = int(W - 30 - total)
        base_y = 25 + int(size * 1.25) + li * lh
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            ft.load_glyph(info.codepoint, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_NO_HINTING)
            g = ft.glyph
            bm = g.bitmap
            if bm.rows and bm.width:
                arr = np.array(bm.buffer, dtype=np.uint8).reshape(bm.rows, bm.width).astype(np.float32) / 255.0
                x = pen_x + g.bitmap_left + round(pos.x_offset * scale)
                y = base_y - g.bitmap_top - round(pos.y_offset * scale)
                for c, col in enumerate(fg):
                    region = np.array(img.crop((x, y, x + bm.width, y + bm.rows)))[:, :, c].astype(np.float32)
                    blended = region * (1 - arr) + col * arr
                    sub = img.crop((x, y, x + bm.width, y + bm.rows))
                    sub_arr = np.array(sub)
                    sub_arr[:, :, c] = blended.astype(np.uint8)
                    img.paste(Image.fromarray(sub_arr), (x, y))
            pen_x += round(pos.x_advance * scale)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("text")
    ap.add_argument("--font", default="nintendoP_Seurat-B_003")
    ap.add_argument("--size", type=int, default=40)
    a = ap.parse_args()
    path = a.font if os.path.exists(a.font) else os.path.join(OUT_FONTS, a.font + ".ufont")
    img = render(path, a.text, a.size)
    img.save(a.out)
    print("wrote", a.out, img.size)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
