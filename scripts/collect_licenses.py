"""Carpeta licenses/ del zip portable, con las licencias de lo que realmente se empaqueta.

    python scripts/collect_licenses.py dist/VFXExplorer --ffmpeg-dir ffmpeg_x/<carpeta> --ffmpeg-version "n8.1-..."

Copia los archivos de licencia que traen los paquetes instalados (PySide6/Qt, OpenImageIO, NumPy, pypdfium2,
PyInstaller), la licencia de Python y la de FFmpeg, y escribe THIRD-PARTY-NOTICES.md con versión, licencia y
dónde está el código de cada componente. Sale con error si falta alguna licencia obligatoria.
"""
import argparse
import importlib.metadata as md
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = ("LICENSE", "LICENCE", "COPYING", "NOTICE", "AUTHORS", "THIRD-PARTY", "THIRD_PARTY")

# (distribución, nombre mostrado, licencia, código fuente)
PACKAGES = [
    ("PySide6-Essentials", "Qt for Python (PySide6) and the Qt 6 libraries it bundles", "LGPL-3.0-only",
     "https://code.qt.io/cgit/pyside/pyside-setup.git · Qt: https://download.qt.io/official_releases/qt/"),
    ("shiboken6", "Shiboken6 (Qt for Python runtime)", "LGPL-3.0-only",
     "https://code.qt.io/cgit/pyside/pyside-setup.git"),
    ("OpenImageIO", "OpenImageIO, with the libraries it bundles (OpenEXR, Imath, libtiff, libpng, libjpeg-turbo, "
     "zlib…; see THIRD-PARTY.md in its folder)", "Apache-2.0", "https://github.com/AcademySoftwareFoundation/OpenImageIO"),
    ("numpy", "NumPy, with the libraries it bundles (OpenBLAS…)", "BSD-3-Clause and others",
     "https://github.com/numpy/numpy"),
    ("pypdfium2", "pypdfium2 and PDFium", "BSD-3-Clause, Apache-2.0 and others",
     "https://github.com/pypdfium2-team/pypdfium2 · PDFium: https://pdfium.googlesource.com/pdfium/"),
    ("pyinstaller", "PyInstaller bootloader", "GPL-2.0-or-later with the bootloader exception",
     "https://github.com/pyinstaller/pyinstaller"),
]


def copy_dist_licenses(dist_name, dest):
    try:
        dist = md.distribution(dist_name)
    except md.PackageNotFoundError:
        return None, []
    copied = []
    for f in dist.files or []:
        name = str(f)
        base = os.path.basename(name).upper()
        in_lic_dir = ".dist-info/licenses/" in name               # todo lo de esa carpeta es licencia
        if not (in_lic_dir or any(k in base for k in KEYS)):
            continue
        if any(f"/data/{p}" in name for p in ("linux", "darwin", "android", "ios", "musllinux")):
            continue                                              # licencias de builds de otros sistemas
        src = dist.locate_file(f)
        if not os.path.isfile(src):
            continue
        rel = name.split(".dist-info/", 1)[-1]
        if rel.startswith("licenses/"):
            rel = rel[len("licenses/"):]
        out = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copyfile(src, out)
        copied.append(rel)
    return dist.version, copied


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dist_dir")
    ap.add_argument("--ffmpeg-dir")
    ap.add_argument("--ffmpeg-version", default="")
    a = ap.parse_args()
    out = os.path.join(a.dist_dir, "licenses")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    rows, missing = [], []

    lgpl = os.path.join(ROOT, "licenses", "LGPL-3.0.txt")
    gpl = os.path.join(ROOT, "licenses", "GPL-3.0.txt")
    for dist, label, lic, src in PACKAGES:
        dest = os.path.join(out, dist)
        version, files = copy_dist_licenses(dist, dest)
        if version is None:
            if dist == "pyinstaller":
                continue
            missing.append(dist)
            continue
        if lic.startswith("LGPL"):                       # la wheel de PySide6 no trae el texto
            os.makedirs(dest, exist_ok=True)
            shutil.copyfile(lgpl, os.path.join(dest, "LGPL-3.0.txt"))
            shutil.copyfile(gpl, os.path.join(dest, "GPL-3.0.txt"))
            files += ["LGPL-3.0.txt", "GPL-3.0.txt"]
        if not files:
            missing.append(dist)
        rows.append((label, version, lic, src, dist))

    py_lic = None
    import sysconfig
    for cand in (os.path.join(sys.base_prefix, "LICENSE.txt"), os.path.join(sys.base_prefix, "LICENSE"),
                 os.path.join(sysconfig.get_paths()["stdlib"], "LICENSE.txt")):
        if os.path.isfile(cand):
            py_lic = cand
            break
    if py_lic:
        os.makedirs(os.path.join(out, "Python"), exist_ok=True)
        shutil.copyfile(py_lic, os.path.join(out, "Python", "LICENSE.txt"))
    else:
        missing.append("Python")
    rows.append(("Python", sys.version.split()[0], "PSF-2.0", "https://www.python.org/downloads/source/", "Python"))

    font_lic = os.path.join(ROOT, "assets", "fonts", "CascadiaMono-OFL.txt")
    if os.path.isfile(font_lic):
        os.makedirs(os.path.join(out, "CascadiaMono"), exist_ok=True)
        shutil.copyfile(font_lic, os.path.join(out, "CascadiaMono", "OFL.txt"))
    else:
        missing.append("CascadiaMono")
    rows.append(("Cascadia Mono (font, _internal/assets/fonts)", "2407.24", "OFL-1.1",
                 "https://github.com/microsoft/cascadia-code", "CascadiaMono"))

    fv = a.ffmpeg_version.split()
    if len(fv) >= 3 and fv[0].lower() == "ffmpeg" and fv[1] == "version":
        a.ffmpeg_version = fv[2]                         # «ffmpeg version n8.1.3-… Copyright…» → n8.1.3-…
    if a.ffmpeg_dir:
        lic = os.path.join(a.ffmpeg_dir, "LICENSE.txt")
        if os.path.isfile(lic):
            os.makedirs(os.path.join(out, "FFmpeg"), exist_ok=True)
            shutil.copyfile(lic, os.path.join(out, "FFmpeg", "LICENSE.txt"))
            shutil.copyfile(gpl, os.path.join(out, "FFmpeg", "GPL-3.0.txt"))
        else:
            missing.append("FFmpeg")
        rows.append(("FFmpeg (bin/, shared DLLs; LGPL build by BtbN)", a.ffmpeg_version or "n8.1", "LGPL-3.0-or-later",
                     "https://ffmpeg.org/download.html · build scripts: https://github.com/BtbN/FFmpeg-Builds",
                     "FFmpeg"))

    lines = ["# Third-party notices", "",
             "VFX Explorer redistributes the components below. Each folder next to this file holds the license "
             "texts shipped by that component.", "",
             "| Component | Version | License | Source code | Folder |", "|---|---|---|---|---|"]
    lines += [f"| {l} | {v} | {lic} | {s} | `{d}` |" for l, v, lic, s, d in rows]
    lines += ["",
              "Qt / PySide6 and FFmpeg are licensed under the GNU LGPL and are included as separate dynamic "
              "libraries (the DLLs in `_internal` and in `bin`). You may replace them with your own builds of the "
              "same libraries. Their source code is available at the links above.", ""]
    with open(os.path.join(out, "THIRD-PARTY-NOTICES.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))
    if missing:
        print(f"collect_licenses: faltan licencias de: {', '.join(missing)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
