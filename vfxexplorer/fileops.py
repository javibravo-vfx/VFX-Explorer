# -*- coding: utf-8 -*-
"""Operaciones de archivo: copiar / mover con progreso, renombrar y renumerar secuencias,
papelera, carpeta nueva y portapapeles compatible con el Explorador de Windows."""

import os
import re
import errno
import hashlib
import shutil
import ctypes
import threading
import time
import uuid

from PySide6.QtCore import QThread, Signal, QMimeData, QUrl, QFile

from .core import IS_WIN, same_path, norm_key

DROP_EFFECT_FMT = 'application/x-qt-windows-mime;value="Preferred DropEffect"'
INVALID_CHARS = set('<>:"/\\|?*')
CHUNK = 8 * 1024 * 1024


# ----------------------------------------------------------------------------
# Portapapeles
# ----------------------------------------------------------------------------

def make_clip_mime(paths, cut=False):
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(p) for p in paths])
    md.setData(DROP_EFFECT_FMT, (2 if cut else 5).to_bytes(4, "little"))
    return md


def read_clip_mime(md):
    paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()] if md is not None else []
    cut = False
    if md is not None and md.hasFormat(DROP_EFFECT_FMT):
        b = bytes(md.data(DROP_EFFECT_FMT))
        if len(b) >= 1:
            v = int.from_bytes(b[:4].ljust(4, b"\0"), "little")
            cut = bool(v & 2) and not (v & 1)
    return [os.path.normpath(p) for p in paths if p], cut


# ----------------------------------------------------------------------------
# Utilidades
# ----------------------------------------------------------------------------

def valid_name(name):
    name = name.strip()
    if not name or name in (".", "..") or any(c in INVALID_CHARS for c in name):
        return False
    return not name.endswith((".", " "))


def is_subpath(child, parent):
    c, p = norm_key(child), norm_key(parent)
    return c == p or c.startswith(p.rstrip("\\/") + os.sep)


def is_network_path(path):
    # Use the session-cached drive type rather than querying Windows on every paint/timer.
    from .core import net_root
    return bool(net_root(os.path.abspath(path)))


def new_folder(parent, name):
    if not valid_name(name):
        raise ValueError("Invalid name")
    p = os.path.join(parent, name.strip())
    if os.path.exists(p):
        raise FileExistsError(f"Already exists: {name}")
    os.makedirs(p)
    return p


# ----------------------------------------------------------------------------
# Papelera
# ----------------------------------------------------------------------------

def _trash_windows(paths):
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND), ("wFunc", ctypes.c_uint),
            ("pFrom", ctypes.c_wchar_p), ("pTo", ctypes.c_wchar_p),
            ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", ctypes.c_wchar_p),
        ]

    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
    errors = []
    for i in range(0, len(paths), 2000):
        batch = [os.path.abspath(p) for p in paths[i:i + 2000]]
        buf = ctypes.create_unicode_buffer("\0".join(batch) + "\0\0")
        op = SHFILEOPSTRUCTW()
        op.wFunc = FO_DELETE
        op.pFrom = ctypes.cast(buf, ctypes.c_wchar_p)
        op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
        res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if res != 0 or op.fAnyOperationsAborted:
            errors.append(f"Error {res} moving to the Recycle Bin ({len(batch)} files)")
    return errors


def trash(paths):
    """Manda a la papelera. Devuelve lista de errores."""
    paths = [p for p in paths if os.path.exists(p)]
    if not paths:
        return []
    if IS_WIN:
        return _trash_windows(paths)
    errors = []
    for p in paths:
        if not QFile.moveToTrash(p):
            errors.append(f"Could not send to the Recycle Bin: {p}")
    return errors


def delete_permanently(paths):
    """Borra sin pasar por la papelera (Shift+Del). Devuelve lista de errores."""
    import shutil
    errors = []
    for p in paths:
        try:
            if os.path.isdir(p) and not os.path.islink(p):
                shutil.rmtree(p)
            elif os.path.lexists(p):
                os.remove(p)
        except Exception as ex:
            errors.append(f"Could not delete {p}: {ex}")
    return errors


def unique_name(parent, base="New folder"):
    """«New folder», «New folder (2)»… como Windows."""
    name, n = base, 2
    while os.path.exists(os.path.join(parent, name)):
        name = f"{base} ({n})"
        n += 1
    return name


class TrashWorker(QThread):
    done = Signal(list)

    def __init__(self, paths, permanent=False):
        super().__init__()
        self.paths = paths
        self.permanent = permanent

    def run(self):
        try:
            self.done.emit(delete_permanently(self.paths) if self.permanent else trash(self.paths))
        except Exception as ex:
            self.done.emit([str(ex)])


# ----------------------------------------------------------------------------
# Renombrar / renumerar
# ----------------------------------------------------------------------------

def split_head(head):
    """'plate_v001.' -> ('plate_v001', '.')"""
    if head and head[-1] in "._- ":
        return head[:-1], head[-1]
    return head, ""


def rename_plan(e, new_base, start_frame=None, sep=None):
    """Lista de (viejo, nuevo). Para secuencias: new_base sin separador, frame ni extensión."""
    new_base = new_base.strip()
    if e.kind != "seq":
        if not valid_name(new_base):
            raise ValueError("Invalid name")
        return [(e.path, os.path.join(e.dirpath, new_base))]
    if new_base and not valid_name(new_base):
        raise ValueError("Invalid name")
    base, old_sep = split_head(e.head)
    sep = old_sep if sep is None else sep
    offset = 0 if start_frame is None else int(start_frame) - e.first
    if e.first + offset < 0:
        raise ValueError("The first frame can't be negative")
    pairs = []
    ext = e.ext_real
    for f, name in zip(e.frames, e.files):
        nf = f + offset
        num = str(nf).zfill(e.pad) if e.pad > 1 else str(nf)
        pairs.append((os.path.join(e.dirpath, name), os.path.join(e.dirpath, f"{new_base}{sep}{num}{ext}")))
    return pairs


SEQ_TOKEN_RE = re.compile(r"^(?P<head>.*?)(?P<tok>#+|@+|%0?(?P<n>\d*)d)(?P<tail>.*)$")


def seq_rename_from_text(e, text):
    """Renombra una secuencia a partir del texto editado (F2), ej. 'plate_v001.####.exr' -> 'sh010_v002.####.exr'.
    Cambiar la cantidad de # cambia el padding. Si no hay # se toma como nombre base y se conserva el separador."""
    text = text.strip()
    if not text:
        raise ValueError("Empty name")
    ext = e.ext_real
    m = SEQ_TOKEN_RE.match(text)
    if m:
        head, tok, tail = m.group("head"), m.group("tok"), m.group("tail")
        if tok.startswith("%"):
            pad = int(m.group("n") or 0)
        elif tok.startswith("@"):
            pad = 0
        else:
            pad = len(tok) if len(tok) > 1 or e.pad > 1 else 0
        if tail and tail.lower() != ext.lower():
            raise ValueError(f"The extension must stay {ext}")
    else:
        stem = text[:-len(ext)] if text.lower().endswith(ext.lower()) else text
        base, sep = split_head(e.head)
        head, pad = stem + sep, e.pad
    if any(c in INVALID_CHARS for c in head):
        raise ValueError("Invalid name")
    if not head.strip(" ._-"):
        raise ValueError("Missing name")
    return seq_plan(e, head, pad)


def seq_plan(e, new_head, new_pad=None, start_frame=None):
    pad = e.pad if new_pad is None else new_pad
    offset = 0 if start_frame is None else int(start_frame) - e.first
    if e.first + offset < 0:
        raise ValueError("The first frame can't be negative")
    ext = e.ext_real
    pairs = []
    for f, name in zip(e.frames, e.files):
        nf = f + offset
        num = str(nf).zfill(pad) if pad > 1 else str(nf)
        pairs.append((os.path.join(e.dirpath, name), os.path.join(e.dirpath, f"{new_head}{num}{ext}")))
    return pairs


def apply_renames(pairs):
    """Renombra en dos fases si hace falta (renumerado que se pisa). Falla antes de tocar nada si hay choques."""
    pairs = [(a, b) for a, b in pairs if a != b]
    if not pairs:
        return
    srcs = {norm_key(a) for a, _ in pairs}
    dsts = [norm_key(b) for _, b in pairs]
    if len(set(dsts)) != len(dsts):
        raise ValueError("Two files would end up with the same name")
    for _, b in pairs:
        if os.path.exists(b) and norm_key(b) not in srcs:
            # en Windows renombrar solo mayúsculas/minúsculas es válido
            raise FileExistsError(f"Already exists: {os.path.basename(b)}")
    two_steps = any(d in srcs for d in dsts)
    now = {}                                   # original → nombre que tiene ahora
    try:
        if two_steps:
            for i, (a, _) in enumerate(pairs):
                t = f"{a}.__sbtmp{i}"
                os.rename(a, t)
                now[a] = t
        for a, b in pairs:
            os.rename(now.get(a, a), b)
            now[a] = b
    except Exception:
        # todo vuelve al nombre original (en dos pasos si hace falta: un nombre original puede estar ocupado)
        back = [(cur, a) for a, cur in now.items()]
        for i, (cur, a) in enumerate(back):
            if two_steps and not cur.endswith(f".__sbtmp{i}"):
                try:
                    os.rename(cur, f"{a}.__sbtmp{i}")
                    back[i] = (f"{a}.__sbtmp{i}", a)
                except OSError:
                    pass
        for cur, a in back:
            try:
                os.rename(cur, a)
            except OSError:
                pass
        raise


# ----------------------------------------------------------------------------
# Copiar / mover
# ----------------------------------------------------------------------------

def plan_conflicts(sources, dest_dir):
    """Destinos que ya existen (archivos), para preguntar antes."""
    out = []
    for src in sources:
        dst = os.path.join(dest_dir, os.path.basename(src))
        if os.path.isdir(src):
            if os.path.isdir(dst):
                for root, _, files in os.walk(src):
                    rel = os.path.relpath(root, src)
                    for f in files:
                        d = os.path.normpath(os.path.join(dst, rel, f))
                        if os.path.exists(d):
                            out.append(d)
                            if len(out) > 500:
                                return out
        elif os.path.exists(dst):
            out.append(dst)
    return out


def _free(path_fn):
    """Primer nombre libre: « - Copy», « - Copy (2)», « - Copy (3)»… (como Windows)."""
    n = 1
    while True:
        cand = path_fn(" - Copy" if n == 1 else f" - Copy ({n})")
        if cand is not None:
            return cand
        n += 1


def duplicate_map(paths, entries=None):
    """Copiar y pegar en la misma carpeta = duplicar: {origen: destino} con « - Copy».
    Las secuencias se duplican enteras con el mismo nombre nuevo (siguen siendo una secuencia):
    shot.1001.exr → shot - Copy.1001.exr. Archivos: name - Copy.ext. Carpetas: name - Copy."""
    out = {}
    done = set()
    for e in entries or []:
        if e.kind != "seq" or not e.files:
            continue
        head = e.head
        sep = head[-1] if head and head[-1] in "._- " else ""
        stem = head[:-1] if sep else head

        def try_head(suffix, e=e, stem=stem, sep=sep):
            nh = stem + suffix + sep
            if any(os.path.exists(os.path.join(e.dirpath, nh + f[len(e.head):])) for f in e.files):
                return None
            return nh
        nh = _free(try_head)
        for f in e.files:
            src = os.path.join(e.dirpath, f)
            out[src] = os.path.join(e.dirpath, nh + f[len(e.head):])
            done.add(norm_key(src))
    taken = set()
    for src in paths:
        if norm_key(src) in done:
            continue
        d, name = os.path.split(src.rstrip("\\/"))
        if os.path.isdir(src):
            stem, ext = name, ""
        else:
            stem, ext = os.path.splitext(name)

        def try_name(suffix, d=d, stem=stem, ext=ext):
            c = os.path.join(d, stem + suffix + ext)
            return None if (os.path.exists(c) or norm_key(c) in taken) else c
        dst = _free(try_name)
        taken.add(norm_key(dst))
        out[src] = dst
    return out


def validate_transfer(sources, dest_dir, op):
    """Devuelve mensaje de error o None."""
    if not os.path.isdir(dest_dir):
        return f"Destination folder doesn't exist: {dest_dir}"
    for s in sources:
        if os.path.isdir(s) and is_subpath(dest_dir, s):
            return f"Can't {'copy' if op == 'copy' else 'move'} a folder into itself: {os.path.basename(s)}"
        if same_path(os.path.dirname(s), dest_dir):
            return "Source and destination are the same folder" if op == "move" else \
                "Can't copy into the same folder (pick another folder)"
    return None


TMP_PREFIX = "~vfxcopy_"          # copia en curso (core.scan_dir no la lista mientras se escribe)
BIG_FILE = 256 << 20              # desde acá los archivos van de a uno: varios grandes a la vez no suman


def _not_same_device(ex):
    return getattr(ex, "winerror", None) == 17 or ex.errno == errno.EXDEV


def copy_threads(paths, count):
    """Cuántos archivos a la vez. En la red y en los SSD conviene; un disco rígido local, de a uno."""
    count = max(1, min(16, int(count or 1)))
    if count > 1 and any(not is_network_path(p) and _spinning(p) for p in paths if p):
        return 1
    return count


_SPIN = {}


def _spinning(path):
    """True si el disco local tiene «seek penalty» (rígido). Ante la duda, False."""
    if not IS_WIN:
        return False
    letter = os.path.splitdrive(os.path.abspath(path))[0].upper()
    if len(letter) != 2:
        return False
    if letter not in _SPIN:
        _SPIN[letter] = _seek_penalty(letter)
    return _SPIN[letter]


def _seek_penalty(letter):
    try:
        from ctypes import wintypes

        class QUERY(ctypes.Structure):
            _fields_ = [("PropertyId", ctypes.c_int), ("QueryType", ctypes.c_int), ("Extra", ctypes.c_byte * 4)]

        class RESULT(ctypes.Structure):
            _fields_ = [("Version", wintypes.DWORD), ("Size", wintypes.DWORD), ("Penalty", ctypes.c_byte)]
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype = wintypes.HANDLE
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                  wintypes.DWORD, wintypes.HANDLE]
        k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                      wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k.CreateFileW("\\\\.\\" + letter, 0, 3, None, 3, 0, None)          # sin permisos: solo consulta
        if not h or h == wintypes.HANDLE(-1).value:
            return False
        try:
            q, r, n = QUERY(7, 0), RESULT(), wintypes.DWORD()              # StorageDeviceSeekPenaltyProperty
            ok = k.DeviceIoControl(h, 0x2D1400, ctypes.byref(q), ctypes.sizeof(q), ctypes.byref(r),
                                   ctypes.sizeof(r), ctypes.byref(n), None)
            return bool(ok and r.Penalty)
        finally:
            k.CloseHandle(h)
    except Exception:
        return False


class FileOpWorker(QThread):
    """Copiar / mover. Cada archivo se escribe con un nombre temporal en la carpeta destino y recién cuando está
    completo toma el nombre final: si se cancela o se corta la red, lo que ya existía queda intacto y nunca hay
    un archivo a medias con el nombre bueno. verify=True relee la copia y la compara (SHA-256) antes de eso."""
    progress = Signal(object, object, str)   # bytes o elementos, total, archivo actual
    done = Signal(int, list, bool)           # ok, errores, cancelado

    def __init__(self, op, sources, dest_dir, overwrite, rename_map=None, verify=False, threads=1):
        super().__init__()
        self.op, self.sources, self.dest, self.overwrite = op, list(sources), dest_dir, overwrite
        self.rename_map = rename_map or {}          # origen → destino (duplicar, deshacer un movimiento)
        self.verify = verify
        self.threads = threads
        self.cancelled = False
        self.ok = 0
        self.errors = []
        self.total = 0
        self.done_bytes = 0
        self.moved = set()
        self.by_item = False
        self.verified = 0
        # para deshacer
        self.created = []           # copias nuevas: (destino, tamaño, fecha)
        self.moves = []             # (origen, destino)
        self.made_dirs = []
        self.gone_dirs = []         # carpetas del origen que quedaron vacías y se sacaron
        self.replaced = 0
        self._lock = threading.Lock()
        self._last_progress = 0.0

    def _progress(self, source, final=False):
        now = time.monotonic()
        with self._lock:
            if not final and now - self._last_progress < 0.05:
                return
            self._last_progress = now
            done = self.ok if self.by_item else self.done_bytes
        self.progress.emit(done, self.total, os.path.basename(source))

    @staticmethod
    def _same_dev(src, dst):
        try:
            d = os.path.dirname(dst)
            while not os.path.isdir(d) and os.path.dirname(d) != d:
                d = os.path.dirname(d)
            return os.stat(src).st_dev == os.stat(d).st_dev
        except OSError:
            return False

    def _plan(self):
        tasks = []  # (tipo, src, dst, size)
        same = {}
        for src in self.sources:
            if self.cancelled:
                break
            src = src.rstrip("\\/") or src
            dst = self.rename_map.get(src) or os.path.join(self.dest, os.path.basename(src))
            if same_path(src, dst) or not os.path.exists(src):
                continue
            fast_move = False
            if self.op == "move":
                k = (os.path.dirname(src), os.path.dirname(dst), os.path.isdir(src) and src)
                if k not in same:
                    same[k] = self._same_dev(src, dst)
                fast_move = same[k]
            if os.path.isdir(src):
                if fast_move and not os.path.exists(dst):
                    tasks.append(("rename", src, dst, 0))
                    continue
                self._plan_tree(tasks, src, dst, "rename" if fast_move else "copy")
            else:
                if os.path.exists(dst) and not self.overwrite:
                    continue
                tasks.append(("rename" if fast_move else "copy", src, dst, os.path.getsize(src)))
        return tasks

    def _plan_tree(self, tasks, src, dst, kind):
        for root, dirs, files in os.walk(src):
            droot = os.path.normpath(os.path.join(dst, os.path.relpath(root, src)))
            tasks.append(("mkdir", root, droot, 0))
            for f in files:
                s, d = os.path.join(root, f), os.path.join(droot, f)
                if os.path.exists(d) and not self.overwrite:
                    continue
                tasks.append((kind, s, d, os.path.getsize(s)))
        if self.op == "move":
            tasks.append(("prune", src, "", 0))

    # ---------------- un archivo
    def _hash_back(self, path):
        h = hashlib.sha256()
        with open(path, "rb", buffering=0) as f:
            while True:
                if self.cancelled:
                    raise InterruptedError()
                buf = f.read(CHUNK)
                if not buf:
                    return h.digest()
                h.update(buf)

    def _copy_file(self, s, d):
        folder = os.path.dirname(d)
        tmp = os.path.join(folder, f"{TMP_PREFIX}{uuid.uuid4().hex[:12]}.tmp")
        h = hashlib.sha256() if self.verify else None
        n = 0
        try:
            with open(s, "rb", buffering=0) as fi, open(tmp, "xb", buffering=0) as fo:
                while True:
                    if self.cancelled:
                        raise InterruptedError()
                    buf = fi.read(CHUNK)
                    if not buf:
                        break
                    if h:
                        h.update(buf)
                    view = memoryview(buf)
                    while view:                              # sin buffer, write() puede escribir menos
                        view = view[fo.write(view):]
                    n += len(buf)
                    with self._lock:
                        self.done_bytes += len(buf)
                    if not self.by_item:
                        self._progress(s)
                if h:
                    os.fsync(fo.fileno())
            if os.path.getsize(tmp) != n:
                raise OSError("the copy is incomplete (size doesn't match)")
            if h and self._hash_back(tmp) != h.digest():
                raise OSError("verification failed: the copy is different from the original")
            try:
                shutil.copystat(s, tmp)
            except OSError:                                  # NAS que no acepta atributos: al menos la fecha
                try:
                    st = os.stat(s)
                    os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
                except OSError:
                    pass
            existed = os.path.lexists(d)
            if existed and not self.overwrite:               # apareció mientras se copiaba
                raise FileExistsError("already exists")
            if self.cancelled:
                raise InterruptedError()
            for wait in (0.1, 0.3, 0.8, 0):                  # recién acá se toca lo que había
                try:
                    os.replace(tmp, d)
                    break
                except PermissionError:                      # el antivirus suele tenerla abierta un instante
                    if not wait:
                        raise
                    time.sleep(wait)
        except BaseException:
            try:
                if os.path.lexists(tmp):
                    try:
                        os.chmod(tmp, 0o666)                 # copystat pudo dejarla de solo lectura
                    except OSError:
                        pass
                    os.remove(tmp)
            except OSError:
                pass
            raise
        with self._lock:
            if h:
                self.verified += 1
            if existed:
                self.replaced += 1
            elif self.op == "copy":
                try:
                    st = os.stat(d)
                    self.created.append((d, st.st_size, st.st_mtime))
                except OSError:
                    pass

    def _move_done(self, s, d):
        with self._lock:
            self.moves.append((s, d))
            if s in self._roots:
                self.moved.add(s)

    def _run_copy(self, s, d):
        if self.cancelled:
            return
        try:
            self._copy_file(s, d)
            if self.op == "move":
                try:
                    os.remove(s)
                except OSError as ex:
                    raise OSError(f"copied, but the original could not be removed ({ex.strerror or ex})")
                self._move_done(s, d)
            with self._lock:
                self.ok += 1
            if self.by_item:
                self._progress(s)
        except InterruptedError:
            pass
        except Exception as ex:
            with self._lock:
                self.errors.append(f"{os.path.basename(s)}: {ex}")

    def _copy_all(self, tasks):
        """Los chicos (frames) de a varios a la vez; los grandes, de a uno."""
        big = [t for t in tasks if t[3] >= BIG_FILE]
        small = [t for t in tasks if t[3] < BIG_FILE]
        if self.threads > 1 and len(small) > 1:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(min(self.threads, len(small)), "copy") as ex:
                list(ex.map(lambda t: self._run_copy(t[1], t[2]), small))
        else:
            for t in small:
                self._run_copy(t[1], t[2])
        for t in big:
            self._run_copy(t[1], t[2])

    def _mkdir(self, d):
        new = []
        cur = d
        while cur and not os.path.isdir(cur) and os.path.dirname(cur) != cur:
            new.append(cur)
            cur = os.path.dirname(cur)
        os.makedirs(d, exist_ok=True)
        self.made_dirs.extend(reversed(new))

    def _rename(self, s, d):
        """Mover en el mismo disco. Devuelve las tareas de copia si al final era otro disco."""
        existed = os.path.isfile(d)
        if os.path.lexists(d) and not self.overwrite:
            raise FileExistsError("already exists")
        try:
            os.replace(s, d)
        except OSError as ex:
            if not _not_same_device(ex):
                raise
            more = []
            if os.path.isdir(s):
                self._plan_tree(more, s, d, "copy")
            else:
                more.append(("copy", s, d, os.path.getsize(s)))
            return more
        self.replaced += existed
        self._move_done(s, d)
        self.ok += 1
        self._progress(s)
        return []

    def run(self):
        self._roots = set(self.sources) | {x.rstrip("\\/") for x in self.sources} if self.op == "move" else set()
        try:
            self.threads = copy_threads(self.sources[:1] + [self.dest], self.threads)
            tasks = self._plan()
        except Exception as ex:
            self.done.emit(0, [str(ex)], False)
            return
        self.total = sum(t[3] for t in tasks if t[0] == "copy")
        self.by_item = not self.total
        if self.by_item:
            self.total = sum(t[0] in ("rename", "copy") for t in tasks) or 1
        if tasks:
            self._progress(tasks[0][1])
        try:
            self._steps(tasks)
        except Exception as ex:
            self.errors.append(str(ex))
        if tasks and not self.cancelled:
            self._progress(tasks[-1][1], final=True)
        self.done.emit(self.ok, self.errors, self.cancelled)

    def _steps(self, tasks):
        copies, prunes, extra = [], [], []
        for kind, s, d, size in tasks:
            if self.cancelled:
                return
            try:
                if kind == "mkdir":
                    self._mkdir(d)
                elif kind == "rename":
                    if not os.path.isdir(os.path.dirname(d)):
                        self._mkdir(os.path.dirname(d))
                    extra += self._rename(s, d)
                elif kind == "copy":
                    if not os.path.isdir(os.path.dirname(d)):
                        self._mkdir(os.path.dirname(d))
                    copies.append((kind, s, d, size))
                elif kind == "prune":
                    prunes.append(s)
            except Exception as ex:
                self.errors.append(f"{os.path.basename(s)}: {ex}")
        self._copy_all(copies)
        if extra and not self.cancelled:              # Windows decía «mismo disco» y no lo era
            n = sum(t[3] for t in extra)
            if n:
                self.total = n if self.by_item else self.total + n
                self.by_item = False
            self._steps(extra)
        if self.cancelled:
            return
        for s in prunes:
            for root, dirs, files in os.walk(s, topdown=False):
                try:
                    if not os.listdir(root):
                        os.rmdir(root)
                        self.gone_dirs.append(root)
                        if root in self._roots:
                            self.moved.add(root)
                except OSError as ex:
                    self.errors.append(f"{os.path.basename(root)}: {ex}")
