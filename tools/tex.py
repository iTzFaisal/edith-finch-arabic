"""Cooked UE 4.20 Switch textures (PF_DXT1, PF_BC4): decode to an image, encode an image back with all mips.

  uv run tools/tex.py decode <x/...uasset> <out.png>

Mips are Tegra X1 block linear. Mips with bulk flag 0x100 live in the .ubulk, the small ones inline in the .uexp;
sizes never change, so encoding only swaps bytes and no offset has to be touched.
"""
import struct
import sys
from pathlib import Path

import etcpak
import numpy as np
import texture2ddecoder
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from uasset import Package  # noqa: E402

SEPARATE = 0x100


def swizzle_index(wb, hb, size, bh, pitch_gobs):
    """byte offset in the block linear data of every 8-byte texel block, shape (hb, wb)"""
    x = np.arange(wb)[None, :] * 8
    y = np.arange(hb)[:, None]
    gob = (y // (8 * bh)) * bh * pitch_gobs + (x // 64) * bh + (y % (8 * bh)) // 8
    inner = ((x % 64) // 32) * 256 + ((y % 8) // 2) * 64 + ((x % 32) // 16) * 32 + (y % 2) * 16 + x % 16
    return gob * 512 + inner


def layout(w, h, size):
    """(blocks wide, blocks high, GOBs per block, row width in GOBs) that fill exactly `size` bytes"""
    wb, hb = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    bh = 8
    while bh > 1 and hb <= 8 * bh // 2:
        bh //= 2
    gobs = -(-wb * 8 // 64)
    cand = []
    for b in (bh, bh // 2, bh * 2):
        if b < 1 or b > 32:
            continue
        rows = -(-hb // (8 * b))
        if size % (rows * b * 512) == 0 and size // (rows * b * 512) >= gobs:
            cand.append((size // (rows * b * 512) - gobs, b != bh, b, size // (rows * b * 512)))
    if not cand:
        raise ValueError((w, h, size))
    _, _, b, g = min(cand)
    return wb, hb, b, g


class Texture:
    def __init__(self, path):
        self.path = Path(path)
        self.pk = Package(self.path)
        self.exp = next(e for e in self.pk.exports if self.pk.clsname(e) == "Texture2D")
        self.props, tail = self.pk.props(self.exp)
        self.tail = bytearray(tail)
        ub = self.path.with_suffix(".ubulk")
        self.ubulk = bytearray(ub.read_bytes()) if ub.exists() else None
        t, o = self.tail, 28
        self.w, self.h = struct.unpack_from("<ii", t, o)
        n, = struct.unpack_from("<i", t, o + 12)
        self.fmt = t[o + 16:o + 15 + n].decode()
        o += 16 + n
        _, count = struct.unpack_from("<ii", t, o)
        o += 8
        self.mips, base = [], None
        for _ in range(count):
            _, flags, _, size, off = struct.unpack_from("<iIiiq", t, o)
            o += 24
            if flags & SEPARATE:
                base = off if base is None else base
                src, at = self.ubulk, off - base
            else:
                src, at = self.tail, o
                o += size
            w, h, _ = struct.unpack_from("<iii", t, o)
            o += 12
            self.mips.append((src, at, size, w, h))

    def raw(self, i=0):
        src, at, size, w, h = self.mips[i]
        wb, hb, bh, g = layout(w, h, size)
        return np.frombuffer(bytes(src[at:at + size]), "<u8")[swizzle_index(wb, hb, size, bh, g) // 8].tobytes()

    def image(self, i=0):
        _, _, _, w, h = self.mips[i]
        W, H = -(-w // 4) * 4, -(-h // 4) * 4
        f = {"PF_BC4": texture2ddecoder.decode_bc4, "PF_DXT1": texture2ddecoder.decode_bc1}[self.fmt]
        im = Image.frombytes("RGBA", (W, H), f(self.raw(i), W, H), "raw", "BGRA").crop((0, 0, w, h))
        return im.split()[0] if self.fmt == "PF_BC4" else im.convert("RGB")

    def replace(self, im):
        """new content for every mip; blocks whose pixels did not change keep their original bytes"""
        old = self.image(0)
        im = im.convert(old.mode)
        for i, (src, at, size, w, h) in enumerate(self.mips):
            W, H = -(-w // 4) * 4, -(-h // 4) * 4
            a = im.resize((w, h), Image.BOX) if i else im
            b = old.resize((w, h), Image.BOX) if i else old
            pad = tuple(((0, H - h), (0, W - w))) + (((0, 0),) if im.mode == "RGB" else ())
            A, B = (np.pad(np.asarray(z), pad, mode="edge") for z in (a, b))
            diff = (A != B).reshape(H, W, -1).any(2).reshape(H // 4, 4, W // 4, 4).any((1, 3))
            if im.mode == "L":
                rgba = np.dstack([A, A, A, np.full_like(A, 255)])
                enc = etcpak.compress_bc4(rgba.tobytes(), W, H)
            else:
                rgba = np.dstack([A, np.full(A.shape[:2], 255, "u1")])
                enc = etcpak.compress_bc1(rgba.tobytes(), W, H)
            enc = np.frombuffer(enc, "<u8").reshape(H // 4, W // 4)
            wb, hb, bh, g = layout(w, h, size)
            data = np.frombuffer(bytes(src[at:at + size]), "<u8").copy()
            idx = swizzle_index(wb, hb, size, bh, g) // 8
            data[idx[diff]] = enc[diff]
            src[at:at + size] = data.tobytes()

    def files(self, rel):
        self.pk.set_props(self.exp, self.props, bytes(self.tail))
        h, b = self.pk.tobytes()
        out = {rel + ".uasset": h, rel + ".uexp": b}
        if self.ubulk is not None:
            out[rel + ".ubulk"] = bytes(self.ubulk)
        return out


if __name__ == "__main__":
    t = Texture(sys.argv[2])
    print(t.fmt, t.w, t.h, [(m[3], m[4], m[2]) for m in t.mips])
    t.image().save(sys.argv[3])
