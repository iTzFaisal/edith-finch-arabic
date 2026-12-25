"""Build the user-facing release: dist/Edith-Finch-Arabic.zip

  uv run tools/build_mod.py && uv run tools/make_patches.py   (first: tested build -> verified patches/)
  uv run tools/build_release.py

Single-file Windows program (PyInstaller) = installer + patches/ (bsdiffs of our changes, manifest),
zipped with the readme and licenses. No game data: the program builds the mod from the user's own copy.
--no-project keeps the exe small (no numpy/fonttools from the project environment).
"""
import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
NAME = "Edith-Finch-Arabic"  # release file names; the Eden mod name is MOD_NAME in installer/install.py
EXTRAS = [
    ("docs/INSTALL.md", "README.md"),
    ("LICENSE", "LICENSE.txt"),
] + [(f"fonts/{p.name}", f"licenses/{p.name}") for p in sorted((REPO / "fonts").glob("*-OFL.txt"))]


def main():
    if not (REPO / "patches" / "manifest.json").exists():
        sys.exit("run tools/make_patches.py first")
    work = REPO / "work" / "pyinstaller"
    sep = ";" if sys.platform == "win32" else ":"
    cmd = [
        "uv", "run", "--no-project", "--python", "3.12",
        "--with", "pyinstaller", "--with", "pycryptodome", "--with", "cryptography", "--with", "bsdiff4",
        "--", "pyinstaller", "--noconfirm", "--onefile", "--console", "--name", NAME,
        "--paths", str(REPO / "tools"), "--paths", str(REPO / "installer"),
        "--hidden-import", "switchfs", "--hidden-import", "uepak",
        "--add-data", f"{REPO / 'patches'}{sep}patches",
        "--distpath", str(work / "dist"), "--workpath", str(work / "build"), "--specpath", str(work),
        str(REPO / "installer" / "install.py"),
    ]
    print(">", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=REPO)
    exe = work / "dist" / (NAME + (".exe" if sys.platform == "win32" else ""))

    dist = REPO / "dist"
    out = dist / f"{NAME}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(exe, f"{NAME}/{exe.name}")
        for src, dst in EXTRAS:
            z.write(REPO / src, f"{NAME}/{dst}")
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    (dist / f"{out.name}.sha256").write_text(f"{digest}  {out.name}\n")
    shutil.copy(exe, dist / exe.name)
    print(f"\n{out} ({out.stat().st_size // 1024} KB)\nsha256 {digest}")


if __name__ == "__main__":
    main()
