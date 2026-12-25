"""dist/ (tested build) + the user's original pak -> patches/ (manifest.json + pack.zip with one bsdiff per file)

  uv run tools/make_patches.py       after build_mod.py

New glyph meshes are diffed against the original glyph they were derived from, so no game data ships. The result is
verified by running the installer's own code.
"""
import hashlib
import json
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import bsdiff4

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / "tools"), str(REPO / "installer")]
import install  # noqa: E402
import uepak  # noqa: E402
from build_mod import OUT, SOURCES  # noqa: E402
from gametext import PAK  # noqa: E402

PATCHES = REPO / "patches"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def diff(job):
    return bsdiff4.diff(*job)


def main():
    new, old = uepak.Pak(OUT), uepak.Pak(PAK)
    donors = json.loads(SOURCES.read_text(encoding="utf-8"))
    names = sorted(new.entries)
    src = [n if n in old.entries else donors[n] for n in names]
    orig = {s: old.read(s) for s in sorted(set(src))}
    data = [new.read(n) for n in names]
    with ProcessPoolExecutor() as ex:
        diffs = list(ex.map(diff, [(orig[s], d) for s, d in zip(src, data)], chunksize=16))
    PATCHES.mkdir(exist_ok=True)
    with zipfile.ZipFile(PATCHES / "pack.zip", "w", zipfile.ZIP_STORED) as z:
        for i, d in enumerate(diffs):
            z.writestr(zipfile.ZipInfo(f"{i:04d}"), d)
    man = {"format": 1, "game": install.GAME, "title_id": install.TITLE_ID, "game_version": "1.0.0 (v0)",
           "mod_name": install.MOD_NAME, "pak": install.GAME_PAK, "output": install.MOD_PAK,
           "sources": {s: sha(b) for s, b in orig.items()},
           "files": [[n, s, sha(d)] for n, s, d in zip(names, src, data)]}
    (PATCHES / "manifest.json").write_text(json.dumps(man, indent=0) + "\n", encoding="utf-8", newline="\n")
    print(len(names), "files,", sum(map(len, diffs)) // 1024, "KB of patches")
    files = install.rebuild(old, print)
    assert files == dict(zip(names, data))
    print("verified: the installer rebuilds the tested mod exactly")


if __name__ == "__main__":
    main()
