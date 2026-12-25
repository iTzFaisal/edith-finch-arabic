"""Write fonts/charset.txt: every character the merged fonts (work/out_fonts/*.ufont) can draw
(used by check_ar.py --charset). Includes the original Latin/CJK/symbol glyphs kept from the game faces plus the
Arabic letters/punctuation added from Baloo Bhaijaan 2. Combiners (harakat, tatweel) are excluded: the checker
forbids them anyway."""
import sys
from fontTools.ttLib import TTFont

EXCL = set(range(0x064C, 0x0660)) | {0x061C, 0x0600, 0x0601, 0x0602, 0x0603, 0x0604, 0x0605, 0x06DD, 0x06DE, 0x06E5, 0x06E6}
out = set()
for n in ["nintendoP_Seurat-B_003", "FOT-SeuratProN-EB", "FOT-SeuratProN-B", "FOT-YurukaStd-UB", "FOT-NewRodinPro-DB"]:
    f = TTFont(f"work/out_fonts/{n}.ufont")
    cm = f.getBestCmap()
    for ch in cm:
        if ch >= 0x20 and ch not in EXCL:
            out.add(chr(ch))
# punctuation/specials that the game text uses in English and the original fonts have
out |= set("\u064b\u060c\u061b\u061f\u066a\u066b\u066c\u066d\u2009 \u00d7\u2014\u2013\u2026\u2190\u2191\u2192\u2193\u266a\u2661©®™")
txt = "".join(sorted(out))
open("fonts/charset.txt", "w", encoding="utf-8").write(txt)
print(len(out), "characters -> fonts/charset.txt")
