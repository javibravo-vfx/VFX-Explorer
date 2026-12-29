# -*- coding: utf-8 -*-
"""Núcleo sin Qt: detección de secuencias, escaneo de carpetas, búsqueda, config y rutas portables."""

import os
import re
import unicodedata
import sys
import json
import time
import shutil
import fnmatch
from dataclasses import dataclass, field

from . import APP_NAME

IS_WIN = sys.platform.startswith("win")

IMAGE_EXTS = {
    ".exr", ".sxr", ".mxr", ".dpx", ".cin", ".png", ".jpg", ".jpeg", ".tif", ".tiff",
    ".tga", ".bmp", ".hdr", ".rgbe", ".webp", ".psd", ".psb", ".jp2", ".j2k", ".sgi",
    ".rgb", ".tx", ".jxl", ".dds", ".pfm", ".iff", ".rla", ".pic", ".gif",
}
HDR_EXTS = {".exr", ".hdr"}      # imágenes HDR sueltas (las secuencias van al player)

RAW_EXTS = {      # RAW de cámaras de fotos + DNG
    ".dng", ".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".raf", ".orf", ".rw2", ".rwl",
    ".pef", ".srw", ".x3f", ".3fr", ".fff", ".iiq", ".erf", ".kdc", ".dcr", ".mrw", ".mos", ".raw", ".gpr",
}
IMAGE_EXTS |= RAW_EXTS
HEIF_EXTS = {".heic", ".heif"}   # fotos de celular (iPhone): se leen con pi-heif
IMAGE_EXTS |= HEIF_EXTS
AUDIO_EXTS = {".wav", ".mp3", ".aif", ".aiff", ".flac", ".ogg", ".m4a", ".aac", ".wma", ".opus"}
VIDEO_EXTS = {
    ".mov", ".mp4", ".m4v", ".mxf", ".avi", ".mkv", ".webm", ".mpg", ".mpeg",
    ".wmv", ".mts", ".m2ts",
}
MODEL_EXTS = {
    ".max", ".fbx", ".obj", ".abc", ".usd", ".usda", ".usdc", ".usdz", ".blend",
    ".ma", ".mb", ".hip", ".hiplc", ".hipnc", ".c4d", ".gltf", ".glb", ".ply",
    ".stl", ".3ds", ".vrmesh", ".vrscene", ".bgeo", ".sc", ".vdb", ".spp", ".ztl",
    ".zpr", ".nk", ".aep", ".prproj", ".drp",
}

CATEGORIES = ("dir", "seq", "video", "image", "model", "other")

FILTERS = [
    ("All", "all"),
    ("Media (no others)", "media"),
    ("Sequences", "seq"),
    ("EXR", "exr"),
    ("HDR", "hdr"),
    ("EXR + HDR", "exrhdr"),
    ("Camera RAW", "raw"),
    ("Hide Camera RAW", "noraw"),
    ("HEIF / HEIC", "heif"),
    ("Videos", "video"),
    ("Single images", "image"),
    ("Models / scenes", "model"),
    ("Folders", "dir"),
]


# ----------------------------------------------------------------------------
# Rutas
# ----------------------------------------------------------------------------

def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def data_dir():
    d = os.path.join(app_dir(), "VFXExplorer_data")
    old = os.path.join(app_dir(), "SeqBrowser_data")   # nombre anterior (v0.1)
    if not os.path.isdir(d) and os.path.isdir(old):
        try:
            os.rename(old, d)
        except OSError:
            pass
    try:
        os.makedirs(d, exist_ok=True)
        probe = os.path.join(d, ".write_test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return d
    except OSError:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        d = os.path.join(base, APP_NAME)
        os.makedirs(d, exist_ok=True)
        return d


# ---------------------------------------------------------------- red sin congelarse
# Preguntar por una carpeta de un NAS apagado (o una unidad mapeada desconectada) traba el hilo que pregunta
# hasta 20-30 s en Windows. Antes de tocar una ruta de red desde la interfaz, se consulta `reachable()`:
# el chequeo corre en otro hilo con un tiempo máximo y el resultado se guarda por «share» (\\server\share o X:).
import threading as _thr

_NET = {}            # raíz -> {"ok": bool|None, "t": float, "busy": bool, "ev": Event}
_NET_LOCK = _thr.Lock()
_NET_OK_TTL = 30.0   # una vez visto vivo, no se vuelve a chequear por 30 s
_NET_BAD_TTL = 8.0   # caído: se reintenta cada 8 s (en otro hilo)
_DRIVE_TYPES = {}
NET_FAKE_ROOTS = set()     # pruebas en Linux: carpetas que se tratan como un share de red
NET_FAKE_OFFLINE = set()   # pruebas: de esas, las que están caídas (el chequeo tarda y falla)


def _drive_is_remote(letter):
    if letter in _DRIVE_TYPES:
        return _DRIVE_TYPES[letter]
    r = False
    if IS_WIN:
        try:
            import ctypes
            kind = ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(letter + "\\"))
            from .storage import _remembered
            r = kind == 4 or (kind in (0, 1) and bool(_remembered(letter)))
        except Exception:
            r = False
    _DRIVE_TYPES[letter] = r
    return r


def net_root(path):
    r"""«\\server\share», «T:» (unidad de red) o None si la ruta es local."""
    p = str(path or "").replace("/", "\\") if IS_WIN else str(path or "")
    if p.startswith("\\\\") or p.startswith("//"):
        parts = [x for x in re.split(r"[\\/]+", p) if x]
        return ("\\\\" + "\\".join(parts[:2])) if len(parts) >= 2 else None
    if NET_FAKE_ROOTS:                               # pruebas
        np_ = os.path.normcase(os.path.normpath(p))
        for r in NET_FAKE_ROOTS:
            nr = os.path.normcase(os.path.normpath(r))
            if np_ == nr or np_.startswith(nr.rstrip("\\/") + os.sep):
                return r
    if IS_WIN and len(p) >= 2 and p[1] == ":":
        letter = p[:2].upper()
        return letter if _drive_is_remote(letter) else None
    return None


def _net_probe(root, st):
    try:
        if root in NET_FAKE_OFFLINE:
            time.sleep(3.0)
            ok = False
        else:
            ok = os.path.isdir(root + ("\\" if IS_WIN and len(root) == 2 else ""))
    except Exception:
        ok = False
    with _NET_LOCK:
        st["ok"], st["t"], st["busy"] = ok, time.monotonic(), False
    st["ev"].set()


def reachable(path, timeout=0.6):
    """True si la ruta es local o su servidor responde. Nunca bloquea más de `timeout`."""
    root = net_root(path)
    if not root:
        return True
    now = time.monotonic()
    with _NET_LOCK:
        st = _NET.setdefault(root, {"ok": None, "t": 0.0, "busy": False, "ev": _thr.Event()})
        fresh = st["ok"] is not None and now - st["t"] < (_NET_OK_TTL if st["ok"] else _NET_BAD_TTL)
        if fresh or st["busy"]:
            return bool(st["ok"])
        st["busy"] = True
        st["ev"] = _thr.Event()
        ev = st["ev"]
    _thr.Thread(target=_net_probe, args=(root, st), daemon=True).start()
    if st["ok"] is not True:
        ev.wait(timeout)
    with _NET_LOCK:
        if st["busy"]:              # no contestó a tiempo: por ahora, caída (el chequeo sigue en su hilo)
            if st["ok"] is None:
                st["ok"] = False
            return bool(st["ok"])
        return bool(st["ok"])


def net_offline_roots():
    with _NET_LOCK:
        return [r for r, st in _NET.items() if st["ok"] is False]


_ISDIR = {}          # ruta de red -> [resultado, momento, chequeando]
_ISDIR_TTL = 30.0


def safe_isdir(path, timeout=0.6):
    """isdir que no traba con carpetas de red: si el servidor está lento (un NAS despertando), contesta lo
    último conocido (o que sí, si el servidor responde) y lo confirma en otro hilo."""
    if not path:
        return False
    if not net_root(path):
        return os.path.isdir(path)
    if not reachable(path, timeout):
        return False
    now = time.monotonic()
    with _NET_LOCK:
        st = _ISDIR.get(path)
        if st and (now - st[1] < _ISDIR_TTL or st[2]):
            return st[0]
        st = _ISDIR.setdefault(path, [True, 0.0, False])
        st[2] = True
        ev = _thr.Event()

    def work():
        try:
            r = os.path.isdir(path)
        except Exception:
            r = False
        with _NET_LOCK:
            st[0], st[1], st[2] = r, time.monotonic(), False
        ev.set()
    _thr.Thread(target=work, daemon=True).start()
    ev.wait(min(timeout, 0.25))
    return st[0]


_PRETTY_UPPER = {"3d": "3D", "2d": "2D", "vfx": "VFX", "fx": "FX", "cg": "CG", "hdri": "HDRI", "hdr": "HDR",
                 "exr": "EXR", "pbr": "PBR", "4k": "4K", "8k": "8K", "2k": "2K", "1k": "1K", "16k": "16K",
                 "uv": "UV", "ai": "AI", "fbx": "FBX", "usd": "USD", "obj": "OBJ", "dmp": "DMP", "sfx": "SFX",
                 "ui": "UI", "suv": "SUV", "vdb": "VDB", "abc": "ABC", "usdz": "USDZ", "rgb": "RGB", "lut": "LUT", "aces": "ACES", "ocio": "OCIO", "tv": "TV"}


def pretty_name(name, keep_ext=False):
    """«01_assets_3d» → «Assets 3D» (solo para mostrar): saca el número de orden del principio, cambia _ por
    espacios, mayúscula al comienzo de cada palabra y siglas conocidas en mayúsculas (3D, 2D, VFX, HDRI…)."""
    base, ext = (os.path.splitext(name) if keep_ext else (name, ""))
    t = re.sub(r"^\d{1,3}[ _.-]+(?=\D)", "", base)          # 01_ · 02 - · 3. (si sigue texto)
    t = re.sub(r"[_]+", " ", t).strip()
    words = []
    for w in t.split(" "):
        if not w:
            continue
        lw = w.lower()
        if lw in _PRETTY_UPPER:
            words.append(_PRETTY_UPPER[lw])
        elif w[0].isalpha():
            words.append(w[0].upper() + w[1:])
        else:
            words.append(w)
    out = " ".join(words) or base
    return out + ext


def norm_key(path):
    return os.path.normcase(os.path.normpath(path))


def fwd(path):
    return path.replace("\\", "/")


def same_path(a, b):
    return bool(a) and bool(b) and norm_key(a) == norm_key(b)


_VERSION_RE = re.compile(r"(?<![A-Za-z])v\d{1,4}(?![A-Za-z0-9])", re.I)


def version_label(name):
    """La versión escrita en el nombre («v012»), "" si no tiene. Con varias vale la última (plate_v001_comp_v012),
    salvo una comparación: «v001_vs_v002» → «v001 vs v002»."""
    found = list(_VERSION_RE.finditer(name))
    if not found:
        return ""
    if len(found) > 1 and re.fullmatch(r"[ _.-]*vs[ _.-]*", name[found[-2].end():found[-1].start()], re.I):
        return f"{found[-2].group().lower()} vs {found[-1].group().lower()}"
    return found[-1].group().lower()


def human_size(n):
    if n is None:
        return ""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return ""


def fmt_time(t):
    if not t:
        return ""
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(t))


_NAT_RE = re.compile(r"(\d+)")


def natural_key(s):
    return [int(t) if t.isdigit() else t for t in _NAT_RE.split(s.lower())]


def compress_ranges(nums):
    if not nums:
        return ""
    out = []
    start = prev = nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
            continue
        out.append((start, prev))
        start = prev = n
    out.append((start, prev))
    return ", ".join(f"{a}-{b}" if a != b else f"{a}" for a, b in out)


# ----------------------------------------------------------------------------
# Entradas y secuencias
# ----------------------------------------------------------------------------

SEQ_RE = re.compile(r"^(?P<head>.*?)(?P<frame>\d+)(?P<ext>\.[^.]+)$")

# qué largos de número hacen una secuencia: «####, #####» = 4 o 5 dígitos (render_0001.exr, render_10000.exr).
# Con otro largo, archivos sueltos (foto_12.jpg, v01…). Lo ajusta Settings › General (seq_pads)
SEQ_LENGTHS = {4, 5}
DEFAULT_SEQ_PADS = "####, #####"


def parse_seq_pads(text):
    """«####, #####» → {4, 5}. También acepta números («4, 5»)."""
    out = set()
    for part in str(text or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if set(part) == {"#"}:
            out.add(len(part))
        elif part.isdigit() and 0 < int(part) <= 12:
            out.add(int(part))
    return out


def set_seq_pads(text):
    global SEQ_LENGTHS
    SEQ_LENGTHS = parse_seq_pads(text) or parse_seq_pads(DEFAULT_SEQ_PADS)


SPLIT_SEQS = set()        # secuencias separadas a mano (clic derecho): claves de seq_key(); por workspace


def seq_key(dirpath, head, ext):
    return os.path.normcase(os.path.normpath(os.path.join(dirpath, head or ""))) + "|" + (ext or "").lower()


def set_split_seqs(keys):
    global SPLIT_SEQS
    SPLIT_SEQS = set(keys or [])


def set_seq_digits(n):
    """(antes: «al menos n dígitos»; queda por compatibilidad)"""
    try:
        n = max(1, min(10, int(n)))
    except (TypeError, ValueError):
        n = 4
    set_seq_pads(", ".join("#" * k for k in range(n, 11)))


@dataclass
class Entry:
    kind: str            # 'dir' | 'seq' | 'file'
    dirpath: str
    name: str            # nombre a mostrar
    path: str            # ruta completa (dir/archivo) o primer frame de la secuencia
    ext: str = ""
    size: int = 0
    mtime: float = 0.0
    head: str = ""
    pad: int = 0
    frames: list = field(default_factory=list)
    files: list = field(default_factory=list)
    _missing: list = None
    review: bool = False     # hay notas de review al lado (imagen.ext.review.json, del visor de imágenes)
    split_key: str = ""      # frame de una secuencia separada a mano (seq_key): «Group back into sequence»
    thumb_mtime: float = 0.0
    thumb_size: int = 0

    @property
    def cat(self):
        if self.kind == "header":
            return "header"
        if self.kind == "drive":
            return "drive"
        if self.kind == "dir":
            return "dir"
        if self.kind == "seq":
            return "seq"
        if self.ext in VIDEO_EXTS:
            return "video"
        if self.ext in IMAGE_EXTS:
            return "image"
        if self.ext in MODEL_EXTS:
            return "model"
        return "other"

    @property
    def first(self):
        return self.frames[0] if self.frames else None

    @property
    def last(self):
        return self.frames[-1] if self.frames else None

    @property
    def missing(self):
        if self._missing is None:
            if self.kind != "seq" or not self.frames or self.last - self.first + 1 > 2_000_000:
                self._missing = []
            else:
                have = set(self.frames)
                self._missing = [f for f in range(self.first, self.last + 1) if f not in have]
        return self._missing

    def hashes(self):
        return "#" * max(self.pad, 1)

    def printf(self):
        return f"%0{self.pad}d" if self.pad > 1 else "%d"

    @property
    def ext_real(self):
        if self.files:
            m = SEQ_RE.match(self.files[0])
            if m:
                return m.group("ext")
        return self.ext

    def pattern_path(self, style="hash"):
        if self.kind != "seq":
            return self.path
        token = self.hashes() if style == "hash" else self.printf()
        return os.path.join(self.dirpath, f"{self.head}{token}{self.ext_real}")

    def thumb_source(self):
        if self.kind == "seq" and self.files:
            return os.path.join(self.dirpath, self.files[len(self.files) // 2])
        return self.path

    def key(self):
        """Clave estable para color/tags/rating/colecciones."""
        if self.kind == "seq":
            return norm_key(os.path.join(self.dirpath, f"{self.head}#{self.ext}"))
        return norm_key(self.path)

    def ref(self):
        """Referencia para volver a encontrar la entrada (colecciones, tags)."""
        return {"dir": self.dirpath, "name": self.name, "kind": self.kind}

    def all_paths(self):
        if self.kind == "seq":
            return [os.path.join(self.dirpath, f) for f in self.files]
        return [self.path]

    def type_label(self):
        e = self.ext[1:].upper() if self.ext else ""
        if self.kind == "dir":
            return "Folder"
        if self.kind == "drive":
            return {"network": "Network drive", "removable": "Removable drive", "cdrom": "CD drive"}.get(
                getattr(self, "drive_kind", "local"), "Local Disk")
        if self.kind == "seq":
            return f"Sequence {e}"
        return {"video": f"Video {e}", "image": f"Image {e}", "model": f"Scene/Model {e}"}.get(self.cat, e or "File")


def _is_frame_boundary(head):
    if head == "":
        return True
    c = head[-1]
    if c in "._- ":
        return True
    # "beauty0001.exr" sí; "shot_v001.exr" no (es versión, no frame)
    return c.isalpha() and c not in "vV"


def split_frame(name):
    """'plate.1001.exr' -> ('plate.', '1001', '.exr') o None si no es candidato a frame."""
    m = SEQ_RE.match(name)
    if not m:
        return None
    if m.group("ext").lower() not in IMAGE_EXTS or not _is_frame_boundary(m.group("head")):
        return None
    if len(m.group("frame")) not in SEQ_LENGTHS:   # no es un largo de secuencia (Settings): archivo suelto
        return None
    return m.group("head"), m.group("frame"), m.group("ext")


def group_files(dirpath, files, collapse=True):
    """files: lista de (nombre, size, mtime). Devuelve Entries de secuencias y archivos."""
    groups = {}
    if not collapse:
        return [Entry(kind="file", dirpath=dirpath, name=name, path=os.path.join(dirpath, name),
                      ext=os.path.splitext(name)[1].lower(), size=size, mtime=mtime) for name, size, mtime in files]
    singles = []
    for name, size, mtime in files:
        sp = split_frame(name)
        if sp:
            head, frame, ext = sp
            groups.setdefault((head, ext.lower()), []).append((int(frame), frame, name, size, mtime))
        else:
            singles.append((name, size, mtime))

    out = []
    split = {}
    for (head, ext), items in groups.items():
        if len(items) == 1:
            _, _, name, size, mtime = items[0]
            singles.append((name, size, mtime))
            continue
        if SPLIT_SEQS:
            k = seq_key(dirpath, head, ext)
            if k in SPLIT_SEQS:                       # separada a mano: cada frame suelto (se puede volver a juntar)
                for _, _, name, size, mtime in items:
                    singles.append((name, size, mtime))
                    split[name] = k
                continue
        items.sort(key=lambda t: t[0])
        lens = {len(t[1]) for t in items}
        if len(lens) == 1:
            pad = lens.pop()
        else:
            shortest = min(lens)
            pad = shortest if any(t[1].startswith("0") and len(t[1]) == shortest for t in items) else 0
        e = Entry(
            kind="seq", dirpath=dirpath, name="", path=os.path.join(dirpath, items[0][2]),
            ext=ext, size=sum(t[3] for t in items), mtime=max(t[4] for t in items),
            head=head, pad=pad, frames=[t[0] for t in items], files=[t[2] for t in items],
            thumb_size=items[len(items) // 2][3], thumb_mtime=items[len(items) // 2][4],
        )
        e.name = f"{head}{e.hashes()}{e.ext_real}"
        out.append(e)

    for name, size, mtime in singles:
        out.append(Entry(kind="file", dirpath=dirpath, name=name, path=os.path.join(dirpath, name),
                         ext=os.path.splitext(name)[1].lower(), size=size, mtime=mtime,
                         split_key=split.get(name, "")))
    return out


HIDDEN_NAMES = {"thumbs.db", "desktop.ini", "@eadir", "#recycle", "$recycle.bin", "system volume information"}
FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4
DEFAULT_HIDE_ALWAYS = "@eaDir, #recycle, $RECYCLE.BIN, System Volume Information, desktop.ini, Thumbs.db"

# Settings › General › Hidden items (qué se esconde con «Hidden items» apagado)
HIDE_RULES = {"hidden": True, "system": False, "dot": False,
              "always": [p.strip().lower() for p in DEFAULT_HIDE_ALWAYS.split(",")]}


def set_hide_rules(hidden=True, system=False, dot=False, always=DEFAULT_HIDE_ALWAYS):
    HIDE_RULES.update(hidden=bool(hidden), system=bool(system), dot=bool(dot),
                      always=[p.strip().lower() for p in str(always or "").replace("\n", ",").split(",") if p.strip()])


def hidden_entry(name, attrs=0):
    """¿Se esconde con «Hidden items» apagado? Según Settings › General › Hidden items; de fábrica como el
    Explorador de Windows (solo lo marcado Oculto) más la basura de NAS y del sistema. Fuera de Windows,
    los nombres con punto se esconden siempre (es lo que significa ahí)."""
    import fnmatch
    low = name.lower()
    if any(fnmatch.fnmatchcase(low, p) for p in HIDE_RULES["always"]):
        return True
    if (HIDE_RULES["dot"] or not IS_WIN) and name.startswith("."):
        return True
    if IS_WIN:
        if HIDE_RULES["hidden"] and attrs & FILE_ATTRIBUTE_HIDDEN:
            return True
        if HIDE_RULES["system"] and attrs & FILE_ATTRIBUTE_SYSTEM:
            return True
    return False


def entry_hidden(de):
    """hidden_entry de un os.DirEntry: los atributos del propio ítem (sin seguir vínculos)."""
    attrs = 0
    if IS_WIN:
        try:
            attrs = getattr(de.stat(follow_symlinks=False), "st_file_attributes", 0)
        except OSError:
            pass
    return hidden_entry(de.name, attrs)


def scan_dir(path, show_hidden=False, collapse=True, hint=None):
    """hint = ({nombres recién pegados}, {nombres recién movidos a otro lado}): Windows guarda unos segundos
    el listado de las carpetas de red (SMB) y justo después de pegar puede devolver el viejo. Esos pocos
    nombres se confirman uno por uno contra el disco; el resto del listado no cambia."""
    dirs, files = [], []
    seen = set()
    with os.scandir(path) as it:
        for de in it:
            name = de.name
            if not show_hidden and entry_hidden(de):
                continue
            # un ítem que no se puede leer (sin permiso, vínculo roto, nube sin bajar) se lista igual,
            # como en el Explorador de Windows: antes desaparecía sin aviso
            try:
                st = de.stat()
            except OSError:
                try:
                    st = de.stat(follow_symlinks=False)
                except OSError:
                    st = None
            try:
                is_dir = de.is_dir()
            except OSError:
                is_dir = False
            mtime = st.st_mtime if st else 0
            # copia en curso de fileops: no se lista (una vieja, de un corte de luz, sí: así se puede borrar)
            if name.startswith("~vfxcopy_") and not is_dir and time.time() - mtime < 600:
                continue
            if is_dir:
                dirs.append(Entry(kind="dir", dirpath=path, name=name, path=os.path.join(path, name), mtime=mtime))
            else:
                files.append((name, st.st_size if st else 0, mtime))
            seen.add(name.lower())
    if hint:
        import stat
        added, gone = hint
        for name in added or ():
            if name.lower() in seen:
                continue
            try:
                st = os.stat(os.path.join(path, name))
            except OSError:
                continue
            if not show_hidden:
                try:
                    lattrs = getattr(os.lstat(os.path.join(path, name)), "st_file_attributes", 0)
                except OSError:
                    lattrs = 0
                if hidden_entry(name, lattrs):
                    continue
            if stat.S_ISDIR(st.st_mode):
                dirs.append(Entry(kind="dir", dirpath=path, name=name, path=os.path.join(path, name), mtime=st.st_mtime))
            else:
                files.append((name, st.st_size, st.st_mtime))
        g = {n.lower() for n in gone or () if n.lower() in seen and not os.path.lexists(os.path.join(path, n))}
        if g:
            dirs = [d for d in dirs if d.name.lower() not in g]
            files = [f for f in files if f[0].lower() not in g]
    # notas de review del visor (imagen.jpg.review.json): no se listan; la imagen lleva la marquita
    reviews = {f[0][:-len(REVIEW_SUFFIX)].lower() for f in files if f[0].lower().endswith(REVIEW_SUFFIX)}
    if reviews and not show_hidden:
        files = [f for f in files if not f[0].lower().endswith(REVIEW_SUFFIX)]
    out = group_files(path, files, collapse)
    if reviews:
        for e in out:
            if e.kind == "file":
                e.review = e.name.lower() in reviews
            elif e.kind == "seq":
                e.review = any(n.lower() in reviews for n in e.files)
    return dirs + out


REVIEW_SUFFIX = ".review.json"


_VIEWER_CACHE = [None]


def find_image_viewer():
    """Visor de imágenes portable: PhotoLiteFast*.exe (la versión más nueva si hay varias, p. ej.
    PhotoLiteFast12.exe). Busca en la carpeta de VFX Explorer y una carpeta adentro; si no está, en la carpeta
    de arriba, que puede tener las dos apps lado a lado (Portable\\VFXExplorer y Portable\\PhotoLiteFast).
    En la de arriba solo mira lo que se llama PhotoLite*: no recorre carpetas ajenas."""
    c = _VIEWER_CACHE[0]
    if c and os.path.isfile(c):
        return c

    def pick(cands):
        found = []
        for c in cands:
            n = os.path.basename(c).lower()
            if n.startswith("photolitefast") and n.endswith(".exe") and os.path.isfile(c):
                m = re.search(r"(\d+)", n[len("photolitefast"):])
                found.append((int(m.group(1)) if m else 0, c))
        return max(found)[1] if found else ""

    def listed(d):
        try:
            return [os.path.join(d, n) for n in os.listdir(d)]
        except OSError:
            return []

    base = app_dir()
    cands = listed(base)
    for d in [c for c in cands if os.path.isdir(c)]:
        cands += listed(d)
    hit = pick(cands)
    if not hit:
        up = os.path.dirname(os.path.normpath(base))
        if up and os.path.normcase(up) != os.path.normcase(os.path.normpath(base)):
            near = [c for c in listed(up) if os.path.basename(c).lower().startswith("photolite")]
            more = []
            for d in [c for c in near if os.path.isdir(c)]:
                more += listed(d)
            hit = pick(near + more)
    _VIEWER_CACHE[0] = hit or None
    return hit


# ----------------------------------------------------------------------------
# Este equipo: discos y ubicaciones de red
# ----------------------------------------------------------------------------

THISPC = "::thispc"
LINUX_FS = {"ext2", "ext3", "ext4", "xfs", "btrfs", "zfs", "ntfs", "ntfs3", "vfat", "exfat", "fuseblk",
            "nfs", "nfs4", "cifs", "smbfs", "smb3", "overlay", "9p", "f2fs"}


def _win_drives():
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.windll.kernel32
    mpr = ctypes.windll.mpr
    out = []
    mask = k32.GetLogicalDrives()
    for i in range(26):
        if not mask & (1 << i):
            continue
        letter = chr(65 + i) + ":"
        root = letter + "\\"
        dtype = k32.GetDriveTypeW(ctypes.c_wchar_p(root))   # 2 removible, 3 fijo, 4 red, 5 cd
        if dtype in (0, 1):
            continue
        label = ""
        _DRIVE_TYPES[letter] = dtype == 4
        buf = ctypes.create_unicode_buffer(261)
        # con una unidad de red caída, GetVolumeInformation traba: solo si responde
        if (dtype != 4 or reachable(root, 0.3)) and \
                k32.GetVolumeInformationW(ctypes.c_wchar_p(root), buf, 261, None, None, None, None, 0):
            label = buf.value
        unc = ""
        if dtype == 4:
            ubuf = ctypes.create_unicode_buffer(1024)
            n = wintypes.DWORD(1024)
            if mpr.WNetGetConnectionW(ctypes.c_wchar_p(letter), ubuf, ctypes.byref(n)) == 0:
                unc = ubuf.value
        kind = {2: "removable", 3: "local", 4: "network", 5: "cdrom"}.get(dtype, "local")
        out.append({"letter": letter, "root": root, "label": label, "unc": unc, "kind": kind})
    return out


def _posix_drives():
    out, seen = [], set()
    try:
        with open("/proc/mounts") as f:
            lines = f.read().splitlines()
    except OSError:
        lines = []
    for line in lines:
        parts = line.split()
        if len(parts) < 3:
            continue
        dev, mnt, fs = parts[0], parts[1].replace("\\040", " "), parts[2]
        if fs not in LINUX_FS or mnt in seen or mnt.startswith(("/proc", "/sys", "/dev", "/run", "/snap", "/boot/efi")):
            continue
        if fs == "overlay" and mnt != "/":
            continue
        seen.add(mnt)
        kind = "network" if fs in ("nfs", "nfs4", "cifs", "smbfs", "smb3", "9p") else "local"
        out.append({"letter": "", "root": mnt, "label": os.path.basename(mnt) or "System",
                    "unc": dev if kind == "network" else "", "kind": kind})
    if not out:
        out.append({"letter": "", "root": "/", "label": "System", "unc": "", "kind": "local"})
    return out


DRIVE_ALIASES = {}        # nombre propio de cada disco (solo en la app; el disco real no se toca): norm_key(raíz) → nombre


def set_drive_aliases(d):
    global DRIVE_ALIASES
    DRIVE_ALIASES = dict(d or {})


def drive_display_name(label, letter, unc, kind, root):
    """«Nombre (T:)» o «Nombre (\\\\host) (T:)», con el nombre propio si se le puso uno (la letra queda)."""
    label = DRIVE_ALIASES.get(norm_key(root)) or label
    if letter:
        if unc and kind == "network":
            host = unc.lstrip("\\").split("\\")[0]
            return f"{label} (\\\\{host}) ({letter})"
        return f"{label} ({letter})"
    if root == "/" and norm_key(root) not in DRIVE_ALIASES:
        return "System (/)"
    return label


def list_drives():
    """Entradas tipo 'drive' con nombre, total y libre (puede tardar con unidades de red: usar en un thread)."""
    raw = _win_drives() if IS_WIN else _posix_drives()
    out = []
    for d in raw:
        total = free = 0
        try:
            if d["kind"] != "network" or reachable(d["root"], 0.3):
                u = shutil.disk_usage(d["root"])
                total, free = u.total, u.free
        except OSError:
            pass
        label = d["label"] or ({"local": "Local Disk", "network": "Network drive", "removable": "Removable drive",
                                "cdrom": "CD drive"}[d["kind"]])
        name = drive_display_name(label, d["letter"], d["unc"], d["kind"], d["root"])
        e = Entry(kind="drive", dirpath="", name=name, path=d["root"], size=total)
        e.label = label                    # el nombre real del disco (para «Back to the drive's name»)
        e.letter = d["letter"]
        e.free = free
        e.drive_kind = d["kind"]
        e.unc = d["unc"]
        out.append(e)
    return out


def resolve_refs(refs, show_hidden=True):
    """Convierte referencias guardadas (colecciones / tags) en Entries actuales. Devuelve (entries, faltantes)."""
    by_dir = {}
    for key, ref in refs:
        by_dir.setdefault(ref.get("dir", ""), []).append((key, ref))
    out, missing = [], []
    for d, items in by_dir.items():
        try:
            listing = {e.key(): e for e in scan_dir(d, show_hidden)}
        except OSError:
            listing = {}
        for key, ref in items:
            e = listing.get(key)
            if e is None and ref.get("kind") == "dir" and os.path.isdir(os.path.join(d, ref.get("name", ""))):
                p = os.path.join(d, ref["name"])
                e = Entry(kind="dir", dirpath=d, name=ref["name"], path=p, mtime=os.path.getmtime(p))
            if e is None:
                missing.append((key, ref))
            else:
                out.append(e)
    return out, missing


# ----------------------------------------------------------------------------
# Búsqueda: texto, wildcards, #tags y ★rating
# ----------------------------------------------------------------------------

@dataclass
class Query:
    names: list = field(default_factory=list)
    tags: list = field(default_factory=list)
    min_rating: int = 0
    any_of: list = field(default_factory=list)   # pastillas de tags rápidos: alcanza con que coincida una
    any_root: str = ""                          # raíz de la búsqueda (para mirar los nombres de las carpetas)

    @property
    def empty(self):
        return not (self.names or self.tags or self.min_rating or self.any_of)


DATE_GROUPS = ["Today", "Yesterday", "Earlier this week", "Last week", "Earlier this month", "Last month",
               "Earlier this year", "A long time ago"]


def date_group(ts, today=None):
    """Grupo de fecha como «Group by › Date modified» de Windows 11 → índice en DATE_GROUPS."""
    import datetime as _dt
    today = today or _dt.date.today()
    if not ts:
        return 7
    d = _dt.date.fromtimestamp(ts)
    if d >= today:
        return 0
    if d == today - _dt.timedelta(days=1):
        return 1
    week = today - _dt.timedelta(days=today.weekday())          # lunes
    if d >= week:
        return 2
    if d >= week - _dt.timedelta(days=7):
        return 3
    month = today.replace(day=1)
    if d >= month:
        return 4
    if d >= (month - _dt.timedelta(days=1)).replace(day=1):
        return 5
    if d.year == today.year:
        return 6
    return 7


def fold(text):
    """minúsculas y sin acentos: «Explosión» == «explosion»."""
    t = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def parse_pill(text):
    """«Fuego: fire, flame» → ("Fuego", ["fuego", "fire", "flame"])."""
    text = (text or "").strip()
    if ":" in text:
        label, rest = text.split(":", 1)
    else:
        label, rest = text, ""
    label = label.strip()
    kws = [fold(label)] + [fold(k.strip()) for k in re.split(r"[,;]", rest) if k.strip()]
    out = []
    for k in kws:
        if k and k not in out:
            out.append(k)
    return label, out


def parse_query(text):
    q = Query()
    for tok in (text or "").strip().split():
        low = tok.lower()
        if low.startswith("#") and len(low) > 1:
            q.tags.append(low[1:])
        elif low.startswith("tag:") and len(low) > 4:
            q.tags.append(low[4:])
        elif low.startswith("★") or low.startswith("r:") or low.startswith("rating:"):
            digits = re.sub(r"\D", "", low)
            q.min_rating = int(digits) if digits else low.count("★")
        else:
            q.names.append(low)
    return q


def entry_matches(e, q, cat, recursive=False, meta=None):
    """meta: función key -> dict(tags, rating) o None."""
    if cat != "all":
        c = e.cat
        if cat == "dir":
            if c != "dir":
                return False
        elif c == "dir":
            if recursive:
                return False
        elif cat == "media":
            if c not in ("seq", "video", "image"):
                return False
        elif cat == "exr":
            if e.ext != ".exr":
                return False
        elif cat == "hdr":
            if e.ext not in (".hdr", ".rgbe"):
                return False
        elif cat == "exrhdr":
            if e.ext not in (".exr", ".hdr", ".rgbe"):
                return False
        elif cat == "raw":
            if e.ext not in RAW_EXTS:
                return False
        elif cat == "heif":
            if e.ext not in HEIF_EXTS:
                return False
        elif cat == "noraw":              # todo menos los RAW de cámara (las carpetas siguen)
            if e.ext in RAW_EXTS:
                return False
        elif c != cat:
            return False
    if q.empty:
        return not (recursive and e.kind == "dir" and cat != "dir")
    name = e.name.lower()
    for tok in q.names:
        if "*" in tok or "?" in tok:
            pat = tok if tok.startswith("*") else "*" + tok
            pat = pat if pat.endswith("*") else pat + "*"
            if not fnmatch.fnmatch(name, pat):
                return False
        elif tok not in name:
            return False
    if q.any_of:
        if recursive and e.kind == "dir" and cat != "dir":
            return False
        rel = e.dirpath
        if q.any_root:
            try:
                rel = os.path.relpath(e.dirpath, q.any_root)
            except ValueError:
                pass
        hay = fold(e.name + "/" + rel)
        if not any(k in hay for k in q.any_of):
            m = meta(e.key()) if meta else None
            tags = [fold(t) for t in (m or {}).get("tags", [])]
            if not any(t.startswith(k) for k in q.any_of for t in tags):
                return False
    if q.tags or q.min_rating:
        m = meta(e.key()) if meta else None
        if not m:
            return False
        if q.min_rating and int(m.get("rating", 0)) < q.min_rating:
            return False
        tags = [t.lower() for t in m.get("tags", [])]
        for t in q.tags:
            if not any(x.startswith(t) for x in tags):
                return False
    return True


# ----------------------------------------------------------------------------
# Configuración
# ----------------------------------------------------------------------------

DEFAULT_QUICK_TAGS = [
    "Smoke: smoke, humo",
    "Fire: fire, flame, fuego",
    "Explosion: explosion, blast, exp",
    "Sparks: sparks, spark, embers",
    "Dust: dust, polvo",
    "Water: water, splash, agua",
    "Debris: debris, rocks, escombros",
    "Blood: blood, sangre",
    "HDRI: hdri, hdr, skydome",
]


DEFAULT_COLOR_FILTERS = """\
# Color filters: pattern = text color   (or  = text color, background color)
# Several patterns with ;  ·  dir: only folders  ·  case-insensitive, * and ? allowed
*.exe;*.msi;*.bat;*.cmd = #ff5c5c
*.zip;*.rar;*.7z = #ff9f43
# *.nk;*.gizmo = #f5a623
# *.max;*.hip;*.hipnc;*.blend = #4cc2ff
# *.mov;*.mp4 = #c49bff
# dir:_input = #3ecf8e
# *_v001* = #ffffff, #5a1f1f
"""


def parse_color_filters(text):
    """→ [(patrones, solo_carpetas, color_texto, color_fondo)] en orden (gana la primera que coincide)."""
    rules = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        pat, col = line.rsplit("=", 1)
        cols = [c.strip() for c in col.split(",")]
        fg = cols[0] if cols and cols[0].startswith("#") else None
        bg = cols[1] if len(cols) > 1 and cols[1].startswith("#") else None
        pat = pat.strip()
        only_dirs = pat.lower().startswith("dir:")
        if only_dirs:
            pat = pat[4:]
        pats = [x.strip().lower() for x in pat.split(";") if x.strip()]
        if pats and (fg or bg):
            rules.append((pats, only_dirs, fg, bg))
    return rules


def color_filter_match(rules, name, is_dir):
    import fnmatch
    n = name.lower()
    for pats, only_dirs, fg, bg in rules:
        if only_dirs and not is_dir:
            continue
        if any(fnmatch.fnmatchcase(n, x) for x in pats):
            return fg, bg
    return None


class Config:
    DEFAULTS = {
        "favorites": [],
        "quick_names": {},              # Quick access: nombre propio de una carpeta fijada (la carpeta no cambia)
        "player": "",
        "ffmpeg": "",
        "colorspace": "acescg",
        "use_chromaticities": True,
        "threads": 4,
        "copy_threads": 4,              # copiar / mover: archivos a la vez (en un disco rígido local, siempre 1)
        "copy_verify": False,           # releer cada copia y compararla (SHA-256) antes de darla por buena
        "export_opts": {},              # lo último elegido en Create MP4 / Contact sheet
        "show_hidden": False,
        "update_auto": False,           # Check for updates automatically (apagado por defecto)
        "update_last_check": 0,         # último chequeo exitoso (como mucho uno por día)
        "update_skip": "",              # «Later» en el aviso automático: esa versión no se vuelve a ofrecer sola
        "hide_extensions": True,        # Name sin la extensión (como Windows); F2 no la puede cambiar
        "sidecar_previews": True,
        "pipeline_use_stm": False,      # obsoleto (0.11): se importa una vez
        "pipeline_root": "T:",
        "pipeline_prefix": "",          # vacío = toda carpeta del root es un proyecto (ej. «VFX-»)
        "pipeline_seq_exclude": "",     # ej. «3D,SOURCE,FOOTAGE,AUDIO,RENDER»
        "pipeline_seq_show": "",        # Sequence / Episode: patrones (vacío = todas las carpetas del proyecto)
        "pipeline_shot_show": "",       # Shot: patrones (vacío = todas las carpetas de la sequence)
        "pipeline_shot_hide": "",       # Shot: carpetas que no son shots (vacío = ninguna; ej. «_*»)
        "pipeline_state": {},
        "thumb_size": 200,
        "dual": False,
        "panes": [],
        "geometry": "",
        "splitter": "",
        "splitter_left": "",
        "splitter_panes": "",
        "splitter_library": "",
        # 0.3
        "library_features": False,     # tags, rating y colecciones
        "folder_sizes": False,
        "tree_line_colors": True,
        "color_mode": "manual",
        "name_rules": None,            # None = reglas por defecto
        "library_roots": [],
        "library_pane": {},
        "mode": "explorer",
        "viewer_res": 1280,
        "viewer_mem": 1024,
        "viewer_fps": 24,
        "viewer_autoplay": True,
        "viewer_loop": True,
        # 0.4
        "win_bonsai": False,            # modo Windows con el Bonsai (con líneas) en vez del árbol tipo Windows
        "win_nav": True,                # panel izquierdo en modo Windows (un solo árbol, sin líneas); por workspace
        "ws_continue": False,           # al abrir: seguir donde quedó (si no, entra en el Startup workspace)
        "ws_reset_default": True,       # al abrir: Default vuelve a cero
        "workspace_default_base": None,  # «Set as new Default»: la vista con la que arranca y se resetea Default
        "ws_startup": "Default",        # al abrir sin «Continue where you left off»: este workspace
        "left_split_sync": True,        # panel izquierdo: el divisor de arriba igual en File Explorer y en la librería
        "left_sizes_0": None,           # … si no: la altura de cada uno (File Explorer / VFX Library)
        "left_sizes_1": None,
        "details_explorer": False,      # panel Details en File Explorer (de fábrica apagado)
        "details_library": True,        # … y en la VFX Library (de fábrica prendido); cada uno se recuerda
        "details_tab": "details",       # panel derecho: DETAILS o NOTES
        "tree_lines_style": "chevron",  # chevron (› + línea del camino) | solid | dotted
        "tree_trace": True,             # Tree Path Tracing 
        "tree_trace_width": 1,
        "tree_trace_color": "accent",   # accent | folder
        # 0.5
        "pipeline_location": "center",  # center | sidebar | hidden
        "pipeline_depts": "",           # vacío = todas las carpetas del shot (3D, Comp, DMP…)
        "group_mode": "auto",           # auto | none | folder | type
        "scrub_thumbs": True,
        # 0.6
        "folder_color": "yellow",       # yellow (Windows) | blue
        "splitter_left2": "",
        "cfg_version": 16,
        "pipeline_task_depts": None,    # None = "3D": departamentos que tienen tasks
        "pipeline_stages": None,        # None = "1_projects, 2_review, 3_publish"
        "pipeline_templates": {},       # (0.17, reemplazado por pipeline_departments)
        "pipeline_departments": None,   # None = DEFAULT_DEPTS (o lo que había en la config vieja)
        "pipeline_only_depts": None,
        "pipeline_input": None,         # carpeta de plates dentro del shot (None = "_input")
        "pipeline_input_subs": None,    # (viejo) sus subcarpetas; se migra a pipeline_plates / pipeline_refs
        "pipeline_plates": None,        # ruta de los plates dentro del shot, con subcarpetas (None = la vieja)
        "pipeline_refs": None,          # ruta de las references dentro del shot ("" = no hay)
        "pipeline_dept_case": "upper",  # dropdown Dept: as_is | upper | cap | lower
        "pipeline_task_case": "cap",    # último dropdown (Task / Stage / Folder): as_is | upper | cap | lower
        "file_notes": None,             # Notes de archivos y carpetas: lista de palabras; None = las de fábrica
        "pin_tasks": "",                # tasks de los Workspace Pins («Nombre = SIGLA» por línea; vacío = de fábrica)
        "pipeline_hide_prefix": True,   # dropdowns: sin los 00_ 01_ de las carpetas
        "ws_keep_default_colors": False,  # Reset Default to zero on startup conserva los colores del Default
        "rules_editor_mode": "visual",  # Name rules: visual | text
        "cfilters_editor_mode": "visual",  # Color filters: visual | text
        "sys_view_defaults": 0,         # vistas por defecto de Downloads / Videos ya aplicadas
        # 0.7
        "lib_favorites": [],            # acceso rápido de la VFX Library
        "quick_tags": None,             # None = pastillas por defecto (DEFAULT_QUICK_TAGS)
        "quick_tags_hdri": False,       # ya se sumó la pastilla HDRI a una lista editada antes de 0.49
        "lib_tree_line_color": "#ffcf48",     # amarillo: las carpetas de la librería son celestes
        "splitter_left3": "",
        "hidden_sys": ["onedrive"],
        "collapse_seqs": True,
        "seq_pads": "####, #####",
        "hide_attr_hidden": True,       # Hidden items apagado: esconde lo marcado Oculto (como el Explorador)
        "hide_attr_system": False,      # … lo marcado Sistema
        "hide_dot_names": False,        # … los nombres con punto (.nuke, .git)
        "hide_always": DEFAULT_HIDE_ALWAYS,  # … estos nombres / patrones siempre      # qué largos de número son secuencia (render_0001.exr, render_10000.exr)
        "seq_split": [],
        "drive_names": {},              # nombre propio de los discos (solo en la app)
        "history_max": 10,              # ← / →: cuántas carpetas recuerda cada pestaña
        "drive_icons": {},              # ícono elegido para cada disco (hdd, ssd, m2, nas, usb; vacío = el de siempre)                # secuencias separadas a mano en el workspace actual (seq_key)
        "mini_tree_on": True,
        "hover_box": True,
        "image_viewer": "",             # programa para abrir imágenes (vacío = el predeterminado de Windows)
        "hdr_app": "",                  # EXR / HDR sueltos: programa elegido (vacío = el de Windows)
        "hdr_use_viewer": True,         # … o el visor de imágenes (prendido de fábrica)
        "raw_app": "",                  # RAW de cámara (DNG, CR2…): programa elegido
        "raw_use_viewer": True,
        "lib_slots": [None, None, None, None],
        "lib_tree_lock": True,          # VFX Library: el árbol no mueve, copia ni escribe carpetas (candado)
        "lib_tree_autocollapse": True,  # VFX Library: el árbol cierra las carpetas fuera del camino actual
        "lib_tree_sort_name": True,     # VFX Library: raíces por nombre (si no, en el orden en que se agregaron)
        "lib_folder_pdf": True,
        "lib_pretty_names": True,       # VFX Library: «01_assets_3d» se ve «Assets 3D» (F2 muestra el nombre real)         # VFX Library: el PDF de la carpeta (o de una madre) se ve en Details   # canales del player de la librería (Ctrl / Shift + 1…4)
        "col_layouts": {},              # layouts de columnas propios {nombre: [columnas en orden]}
        "col_order": None,              # orden de columnas del último layout aplicado              # preview flotante al dejar el mouse sobre un ítem           # árbol solo con las carpetas visitadas
        "mini_tree": [],                # carpetas visitadas (más recientes primero)          # secuencias de imágenes en una sola entrada
        "lib_main_type_only": True,     # VFX Library: en cada carpeta solo el tipo que manda (videos, HDR, fotos…)
        "hidden_drives": [],
        "list_cols": {},
        "system_icons": True,
        "review_live": True,            # marquitas REVIEW al día vigilando las carpetas locales abiertas           # ícono original de programas/documentos (no en imágenes, video, audio)
        "workspaces": [],               # Workspaces: [{name, state}] — pestañas, paneles y medidas guardados
        "workspace_current": "",
        "workspace_keep_updated": True,
        "font_engine": "directwrite",   # motor de texto de Windows: DirectWrite (Qt) o GDI (alternativa)
        "ws_remember_selection": True,  # al cambiar de workspace, cada pestaña vuelve con lo que tenía seleccionado  # cada workspace recuerda solo lo que se hace en él
        "workspace_default_state": {},   # memoria de Default
        "workspace_default_notes": {},   # notas de Default
        "dual_orient": "h",             # doble panel: h = lado a lado (F9) · v = uno arriba del otro (F10)
        "color_filters_on": False,      # pintar nombres por tipo / patrón
        "color_filters": None,          # None = DEFAULT_COLOR_FILTERS
        "list_row_numbers": True,        # numeración de filas en Detalles                 # columnas de Detalles tildadas/destildadas
        "folder_views": {},             # vista/orden/agrupado recordados por carpeta
        "folder_view_default": None,
        "show_hidden_quick": False,
        "show_hidden_drives": False,               # Escritorio/Descargas/Imágenes/Videos ocultos en Acceso rápido
    }

    def __init__(self, path):
        self.path = path
        self.data = json.loads(json.dumps(self.DEFAULTS))
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            self.data.update(saved)
            if int(saved.get("cfg_version", 0)) < 6:
                self.data["pipeline_location"] = "center"   # 0.6: nuevo lugar por defecto
                self.data["cfg_version"] = 6
            if int(saved.get("cfg_version", 0)) < 8:
                self._import_studio_toolbar()
                self.data["cfg_version"] = 8
            if int(saved.get("cfg_version", 0)) < 9:            # 0.12: árbol con chevrons, acento celeste
                self.data["tree_lines_style"] = "chevron"
                self.data["tree_trace_width"] = 1
                if self.data.get("lib_tree_line_color") == "#8d6fd1":
                    self.data["lib_tree_line_color"] = "#4cc2ff"
                self.data["cfg_version"] = 9
            if int(saved.get("cfg_version", 0)) < 10:           # 0.15: OneDrive en Quick access, oculto
                hs = list(self.data.get("hidden_sys") or [])
                if "onedrive" not in hs:
                    hs.append("onedrive")
                self.data["hidden_sys"] = hs
                self.data["cfg_version"] = 10
            if int(saved.get("cfg_version", 0)) < 11:           # 0.22: librería con línea amarilla, hover box off
                if self.data.get("lib_tree_line_color") in ("#4cc2ff", "#8d6fd1", None):
                    self.data["lib_tree_line_color"] = "#ffcf48"
                self.data["hover_box"] = False
                self.data["cfg_version"] = 11
            if int(saved.get("cfg_version", 0)) < 12:           # 0.23: hover box de nuevo (solo imágenes y PDF)
                self.data["hover_box"] = True
                self.data["cfg_version"] = 12
            if int(saved.get("cfg_version", 0)) < 13:           # 0.27: imágenes con la app del sistema
                self.data["cfg_version"] = 13
            if int(saved.get("cfg_version", 0)) < 14:           # 0.27.1: Fotos con anterior/siguiente en esta PC
                self.data.pop("image_opener", None)          # (opción vieja, ya no existe)
                self.data["cfg_version"] = 14
            if int(saved.get("cfg_version", 0)) < 15:           # 0.70.4: nuevos defaults de pipeline
                # una instalación que ya se usaba sigue viendo sus departamentos y plates de antes
                if self.data.get("pipeline_departments") is None:
                    from .pipeline import legacy_departments, _LEGACY_DEPTS
                    self.data["pipeline_departments"] = legacy_departments(self, _LEGACY_DEPTS)
                if all(self.data.get(k) is None for k in ("pipeline_plates", "pipeline_input", "pipeline_input_subs")):
                    self.data["pipeline_input_subs"] = "plates, refs"
                self.data["cfg_version"] = 15
            if int(saved.get("cfg_version", 0)) < 16:           # 0.70.7: carpeta lightrig en lighting
                if self.data.get("pipeline_departments"):
                    from .pipeline import add_lightrig_folder
                    add_lightrig_folder(self.data["pipeline_departments"])
                self.data["cfg_version"] = 16
        except Exception:
            pass

    def _import_studio_toolbar(self):
        """0.11: el pipeline ya no lee la config de the toolbar; si se usaba, se copia una vez."""
        if not self.data.get("pipeline_use_stm", True):
            return
        self.data["pipeline_use_stm"] = False
        p = os.path.join(os.path.expanduser("~"), ".studio-toolbar", "pipeline_config.ini")
        try:
            with open(p, "r") as f:
                stm = json.load(f)
        except Exception:
            return
        if stm.get("root_drive"):
            self.data["pipeline_root"] = stm["root_drive"]
        if stm.get("project_prefix"):
            self.data["pipeline_prefix"] = stm["project_prefix"]
        if stm.get("seq_exclude") is not None:
            self.data["pipeline_seq_exclude"] = stm["seq_exclude"]
        subs = [stm.get(k, "").strip() for k in ("sub_projects", "sub_review", "sub_publish")]
        subs += [x.strip() for x in stm.get("extra_subs", "").split(",")]
        subs = [x for x in subs if x]
        if subs:
            self.data["pipeline_stages"] = ", ".join(subs)

    def __getitem__(self, k):
        return self.data.get(k, self.DEFAULTS.get(k))

    def __setitem__(self, k, v):
        self.data[k] = v

    def get(self, k, default=None):
        return self.data.get(k, default)

    def save_if_changed(self):
        """Skip an unchanged snapshot; still persist changed data and migrations."""
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                if json.load(f) == self.data:
                    return
        except (OSError, ValueError):
            pass
        self.save()

    def save(self):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=1, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass


def find_tool(cfg_value, name):
    exe = name + (".exe" if IS_WIN else "")
    cands = []
    if cfg_value:
        cands.append(cfg_value)
        if name == "ffprobe":
            cands.append(os.path.join(os.path.dirname(cfg_value), exe))
    cands += [os.path.join(app_dir(), "bin", exe), os.path.join(app_dir(), exe)]
    for c in cands:
        if c and os.path.isfile(c) and name in os.path.basename(c).lower():
            return c
    return shutil.which(name)
