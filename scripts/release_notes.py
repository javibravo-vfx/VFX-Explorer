"""Descripción del release a partir de CHANGELOG.md.

    python scripts/release_notes.py v0.63.1 [--previous v0.63.0] [--output notes.md]

Junta las secciones del CHANGELOG desde la versión del tag hacia atrás, hasta el release anterior (sin
incluirlo). Si no se indica el release anterior, toma las secciones de la misma serie (0.63.x). Las betas solo
entran si el tag es una beta. Sale con error si el CHANGELOG no tiene la versión del tag.
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEAD = re.compile(r"^##\s+(\d+)\.(\d+)\.(\d+)(-[\w.-]+)?\b(.*)$")


def parse_version(s):
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)(-[\w.-]+)?$", (s or "").strip())
    if not m:
        raise ValueError(f"versión inválida: {s!r}")
    return (int(m[1]), int(m[2]), int(m[3])), (m[4] or "")


def sections(text):
    """[(versión, sufijo, [viñetas])] en el orden del CHANGELOG."""
    out, cur = [], None
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            cur = ((int(m[1]), int(m[2]), int(m[3])), m[4] or "", [])
            out.append(cur)
            continue
        if line.startswith("## "):
            cur = None
            continue
        if cur is None:
            continue
        if line.startswith("- "):
            cur[2].append(line[2:].strip())
        elif line.strip() and cur[2] and line.startswith((" ", "\t")):
            cur[2][-1] += " " + line.strip()          # continuación de la viñeta anterior
    return out


def notes(version, previous=None, changelog=None):
    (ver, suf) = parse_version(version)
    text = changelog if changelog is not None else open(os.path.join(ROOT, "CHANGELOG.md"),
                                                         encoding="utf-8").read()
    secs = sections(text)
    if not any(v == ver and s == suf for v, s, _ in secs):
        raise LookupError(f"CHANGELOG.md no tiene la sección {version.lstrip('v')}")
    prev = parse_version(previous)[0] if previous else None
    picked = []
    for v, s, bullets in secs:
        if v > ver or (v == ver and s != suf):
            continue
        if s and not suf:                              # betas: solo en un release beta
            continue
        if prev is not None:
            if v <= prev:
                continue
        elif v[:2] != ver[:2]:                         # sin release anterior: la serie actual
            continue
        picked.append((v, s, bullets))
    lines = ["## What's changed", ""]
    multi = len(picked) > 1
    for v, s, bullets in picked:
        if multi:
            lines += [f"**{'.'.join(map(str, v)) + s}**", ""]
        lines += [f"- {b}" for b in bullets] + [""]
    lines += ["## Download", "",
              "Windows 10/11 x64 — Portable. Extract the ZIP and run `VFXExplorer.exe`. No installation required; "
              "settings stay in `VFXExplorer_data` next to the exe. To update, replace the files and keep that folder.",
              ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("version")
    ap.add_argument("--previous")
    ap.add_argument("--output")
    a = ap.parse_args()
    try:
        md = notes(a.version, a.previous)
    except (ValueError, LookupError) as e:
        print(f"release_notes: {e}", file=sys.stderr)
        return 1
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(md)
    else:
        sys.stdout.write(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
