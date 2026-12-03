# -*- coding: utf-8 -*-
"""Auto update portable (sin Qt: lo usa también el proceso auxiliar que reemplaza los archivos).

Flujo:
  1. check(): GitHub «releases/latest» (sin token) → la oferta, si hay una versión estable más nueva.
  2. download(): el ZIP portable a VFXExplorer_data/update/, controlando tamaño y SHA-256 (assets[].digest).
  3. extract(): valida cada entrada (solo el paquete conocido, sin rutas raras ni enlaces) y lo extrae a
     VFXExplorer_data/update/stage/. Hasta acá la instalación no se tocó.
  4. La app guarda todo, lanza el exe NUEVO (el de stage) con --apply-update y se cierra.
  5. run_helper(): espera que la app termine (con un handle de proceso), mueve los archivos del paquete viejo a
     VFXExplorer_data/update/previous/, copia los nuevos, abre la versión nueva y espera que confirme que arrancó.
     Si algo falla (archivo bloqueado, permisos, la versión nueva no arranca) vuelve a dejar la anterior.

Nunca toca VFXExplorer_data (config, caché de thumbnails, reviews, workspaces…) ni nada que no sea del paquete.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

REPO = "javibravo-vfx/VFX-Explorer"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
ALLOWED_HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com",
                 "objects.githubusercontent.com"}
ASSET_RE = re.compile(r"^VFXExplorer_(\d+\.\d+\.\d+)_Windows_x64_Portable\.zip$")
PKG_ROOT = "VFXExplorer"
EXE = "VFXExplorer.exe"
PKG_TOP = ("_internal", "bin", "licenses", "README.md", EXE)      # lo único que es del paquete distribuido
MAX_ZIP = 700 << 20
MAX_EXPANDED = 2 << 30
MAX_ENTRIES = 30000
CHECK_EVERY = 24 * 3600


class UpdateError(Exception):
    pass


# ----------------------------------------------------------------------------
# versiones
# ----------------------------------------------------------------------------

def parse_version(s, strict=True):
    """«v0.64.10» → (0, 64, 10). strict: rechaza «0.65.3-startup-beta» y similares (betas)."""
    s = (s or "").strip()
    if s[:1] in "vV":
        s = s[1:]
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)" + (r"$" if strict else r""), s)
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(installed, offered):
    """Comparación numérica: 0.64.10 > 0.64.9. La instalada puede ser una beta («0.66.2-…»)."""
    a = parse_version(installed, strict=False)
    b = parse_version(offered, strict=True)
    return bool(a and b and b > a)


# ----------------------------------------------------------------------------
# GitHub
# ----------------------------------------------------------------------------

def allowed_url(url):
    from urllib.parse import urlsplit
    u = urlsplit(url or "")
    return (u.scheme == "https" and not u.username and not u.password and u.port is None
            and (u.hostname or "").lower() in ALLOWED_HOSTS)


def _opener():
    import urllib.request

    class Redirect(urllib.request.HTTPRedirectHandler):
        max_redirections = 5

        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not allowed_url(newurl):
                raise UpdateError("Unexpected download redirect")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    return urllib.request.build_opener(Redirect)


def _get(url, timeout, accept=None):
    import urllib.request
    if not allowed_url(url):
        raise UpdateError("Invalid update URL")
    req = urllib.request.Request(url, headers={"User-Agent": "VFXExplorer-Updater",
                                               **({"Accept": accept} if accept else {})})
    return _opener().open(req, timeout=timeout)


def fetch_latest(timeout=10):
    """El JSON de «releases/latest». Sin conexión / GitHub caído → UpdateError."""
    try:
        with _get(API, timeout, "application/vnd.github+json") as r:
            if r.status != 200:
                raise UpdateError(f"GitHub returned HTTP {r.status}")
            data = r.read(2 << 20)
        return json.loads(data.decode("utf-8"))
    except UpdateError:
        raise
    except Exception as ex:
        raise UpdateError(f"Couldn't reach GitHub ({ex.__class__.__name__}: {ex})")


class Offer:
    def __init__(self, version, name, size, url, sha256, notes, page):
        self.version, self.name, self.size, self.url, self.sha256 = version, name, size, url, sha256
        self.notes, self.page = notes, page

    def __repr__(self):
        return f"Offer({self.version}, {self.name}, {self.size})"


def choose_update(release, installed):
    """La oferta del release, o None si no hay nada más nuevo. Ignora betas, prereleases y drafts.
    Solo el ZIP portable oficial (VFXExplorer_X.Y.Z_Windows_x64_Portable.zip) con SHA-256."""
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    ver = parse_version(release.get("tag_name") or "", strict=True)
    if not ver:
        return None
    v = "%d.%d.%d" % ver
    if not is_newer(installed, v):
        return None
    for a in release.get("assets") or []:
        m = ASSET_RE.match(a.get("name") or "")
        if not m or m.group(1) != v:
            continue
        dig = (a.get("digest") or "").lower()
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", dig):
            raise UpdateError("The release has no SHA-256 for the ZIP: update cancelled")
        size = int(a.get("size") or 0)
        url = a.get("browser_download_url") or ""
        if not (0 < size <= MAX_ZIP) or not allowed_url(url):
            raise UpdateError("Invalid release asset")
        return Offer(v, a["name"], size, url, dig[7:], release.get("body") or "", release.get("html_url") or "")
    raise UpdateError(f"Release {v} has no portable Windows ZIP")


def check(installed, timeout=10):
    return choose_update(fetch_latest(timeout), installed)


# ----------------------------------------------------------------------------
# descarga y validación
# ----------------------------------------------------------------------------

def download(offer, dest, progress=None, cancelled=None, timeout=30):
    """Descarga el ZIP a dest (.part mientras baja). Controla tamaño exacto y SHA-256; si algo no cierra, lo borra."""
    part = dest + ".part"
    h = hashlib.sha256()
    got = 0
    try:
        with _get(offer.url, timeout) as r, open(part, "wb") as f:
            if r.status != 200:
                raise UpdateError(f"Download failed (HTTP {r.status})")
            while True:
                if cancelled and cancelled():
                    raise UpdateError("Cancelled")
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                got += len(chunk)
                if got > offer.size:
                    raise UpdateError("The download is larger than announced")
                h.update(chunk)
                f.write(chunk)
                if progress:
                    progress(got, offer.size)
        if got != offer.size:
            raise UpdateError(f"Incomplete download ({got} of {offer.size} bytes)")
        if h.hexdigest() != offer.sha256:
            raise UpdateError("SHA-256 doesn't match: the download is corrupt")
        if os.path.exists(dest):
            os.remove(dest)
        os.replace(part, dest)
        return dest
    except UpdateError:
        _rm(part)
        raise
    except Exception as ex:
        _rm(part)
        raise UpdateError(f"Download failed ({ex.__class__.__name__}: {ex})")


def _pkg_path(name):
    """Entrada del ZIP → ruta relativa dentro del paquete, o None si no es del paquete."""
    if "\\" in name or name.startswith("/") or ":" in name.split("/")[0]:
        return None
    parts = name.split("/")
    if parts[0] != PKG_ROOT:
        return None
    rel = [p for p in parts[1:] if p != ""]
    if not rel or any(p in (".", "..") or p.strip() != p or p.endswith((".", " ")) for p in rel):
        return None
    if rel[0] not in PKG_TOP:
        return None
    if rel[0] in (EXE, "README.md") and len(rel) != 1:
        return None
    return "/".join(rel)


def extract(zip_path, dest):
    """Valida el ZIP entero y recién después lo extrae en dest/VFXExplorer. Devuelve las rutas relativas."""
    import stat
    import zipfile
    try:
        z = zipfile.ZipFile(zip_path)
    except Exception as ex:
        raise UpdateError(f"The ZIP is corrupt ({ex})")
    with z:
        infos = z.infolist()
        if not infos or len(infos) > MAX_ENTRIES:
            raise UpdateError("Unexpected number of entries in the ZIP")
        files, seen, total = [], set(), 0
        for i in infos:
            mode = (i.external_attr >> 16) & 0xFFFF
            if mode and stat.S_ISLNK(mode):
                raise UpdateError(f"Link in the ZIP: {i.filename}")
            if i.filename.rstrip("/") == PKG_ROOT:
                continue
            rel = _pkg_path(i.filename.rstrip("/") if i.is_dir() else i.filename)
            if rel is None:
                raise UpdateError(f"Unexpected entry in the ZIP: {i.filename}")
            if i.is_dir():
                continue
            k = rel.lower()
            if k in seen:
                raise UpdateError(f"Duplicate entry in the ZIP: {i.filename}")
            seen.add(k)
            total += i.file_size
            if total > MAX_EXPANDED:
                raise UpdateError("The ZIP expands to more than expected")
            files.append((i, rel))
        if EXE.lower() not in seen or not any(k.startswith("_internal/") for k in seen):
            raise UpdateError("Incomplete package (no VFXExplorer.exe or _internal)")
        bad = z.testzip()
        if bad:
            raise UpdateError(f"Corrupt file in the ZIP: {bad}")
        root = os.path.join(dest, PKG_ROOT)
        if os.path.exists(dest):
            shutil.rmtree(dest)
        os.makedirs(root)
        for i, rel in files:
            target = os.path.join(root, *rel.split("/"))
            if not os.path.abspath(target).startswith(os.path.abspath(root) + os.sep):
                raise UpdateError(f"Unsafe path in the ZIP: {i.filename}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(i) as src, open(target, "xb") as out:
                n = 0
                while True:
                    b = src.read(1 << 20)
                    if not b:
                        break
                    n += len(b)
                    if n > i.file_size:
                        raise UpdateError("Invalid extracted length")
                    out.write(b)
            if n != i.file_size:
                raise UpdateError("Invalid extracted length")
    return [rel for _, rel in files]


def _rm(p):
    try:
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p)
        elif os.path.lexists(p):
            os.remove(p)
    except OSError:
        pass


# ----------------------------------------------------------------------------
# lugares
# ----------------------------------------------------------------------------

def update_dir(app_root):
    return os.path.join(app_root, "VFXExplorer_data", "update")


def prefs_due(cfg, now=None):
    """Chequeo automático: prendido y sin un chequeo exitoso en las últimas 24 h."""
    if not cfg["update_auto"]:
        return False
    last = cfg["update_last_check"] or 0
    return (now or time.time()) - float(last) >= CHECK_EVERY


# ----------------------------------------------------------------------------
# proceso auxiliar (corre desde el exe NUEVO, en update/stage, sin Qt)
# ----------------------------------------------------------------------------

def _log(upd, msg):
    try:
        os.makedirs(upd, exist_ok=True)
        with open(os.path.join(upd, "update.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def _state(upd, **kw):
    try:
        with open(os.path.join(upd, "state.json"), "w", encoding="utf-8") as f:
            json.dump(kw, f)
    except OSError:
        pass


def read_state(app_root):
    try:
        with open(os.path.join(update_dir(app_root), "state.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def wait_pid(pid, timeout):
    """Espera a que termine el proceso (handle de proceso en Windows; nada de sleeps fijos ni taskkill)."""
    if pid <= 0:
        return True
    if sys.platform.startswith("win"):
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000, False, int(pid))          # SYNCHRONIZE
        if not h:
            return True                                         # ya no existe
        try:
            return k.WaitForSingleObject(h, int(timeout * 1000)) == 0
        finally:
            k.CloseHandle(h)
    end = time.time() + timeout
    while time.time() < end:
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        time.sleep(0.2)
    return False


def _retry(fn, seconds=30):
    """Los procesos hijos (decodificadores) pueden tardar un poco en soltar las DLL: reintentar."""
    end = time.time() + seconds
    while True:
        try:
            return fn()
        except OSError:
            if time.time() >= end:
                raise
            time.sleep(0.5)


def _copy(src, dst):
    if os.path.isdir(src):
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)


def install(target, new_root, backup, lock_wait=30, log=lambda m: None):
    """Mueve lo del paquete viejo a backup y copia el nuevo. Si algo falla, deja todo como estaba.
    Solo toca las entradas de PKG_TOP: VFXExplorer_data y cualquier otra cosa de la carpeta quedan igual."""
    _rm(backup)
    os.makedirs(backup)
    moved, copied = [], []
    try:
        for name in PKG_TOP:
            src = os.path.join(target, name)
            if os.path.lexists(src):
                _retry(lambda s=src, n=name: os.rename(s, os.path.join(backup, n)), lock_wait)
                moved.append(name)
        for name in PKG_TOP:
            src = os.path.join(new_root, name)
            if os.path.lexists(src):
                _copy(src, os.path.join(target, name))
                copied.append(name)
        if not os.path.isfile(os.path.join(target, EXE)):
            raise UpdateError("The new VFXExplorer.exe is missing after copying")
        return True
    except Exception as ex:
        log(f"install failed: {ex!r} — restoring the previous version")
        rollback(target, backup, copied, moved)
        raise


def rollback(target, backup, copied=None, moved=None):
    """Saca lo nuevo y devuelve lo anterior (todo lo que haya en backup)."""
    if copied is None and not os.path.isfile(os.path.join(backup, EXE)):
        raise UpdateError("No backup to restore")
    for name in (copied if copied is not None else PKG_TOP):
        _rm(os.path.join(target, name))
    for name in (moved if moved is not None else os.listdir(backup) if os.path.isdir(backup) else []):
        b = os.path.join(backup, name)
        if os.path.lexists(b):
            _retry(lambda b=b, n=name: os.rename(b, os.path.join(target, n)), 30)


def _launch(exe, args):
    flags = 0
    if sys.platform.startswith("win"):
        flags = 0x00000008 | 0x00000200          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    return subprocess.Popen([exe] + list(args), cwd=os.path.dirname(exe), close_fds=True, creationflags=flags)


def _alert(msg):
    if os.environ.get("VFX_UPDATE_TEST_EXIT"):       # (pruebas del build: sin ventanas que esperen un clic)
        print(msg, file=sys.stderr)
        return
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, msg, "VFX Explorer — Update", 0x30)
            return
        except Exception:
            pass
    print(msg, file=sys.stderr)


def run_helper(argv):
    """VFXExplorer.exe --apply-update --target DIR --pid N --token T [--version V] [--no-relaunch]
    Corre desde update/stage/VFXExplorer (el exe nuevo). Exit code 0 = actualizado."""
    def arg(name, default=""):
        return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default
    target = os.path.abspath(arg("--target"))
    pid = int(arg("--pid", "0") or 0)
    token = arg("--token", "x")
    version = arg("--version", "?")
    relaunch = "--no-relaunch" not in argv
    confirm_wait = float(arg("--confirm-wait", "120"))
    lock_wait = float(arg("--lock-wait", "30"))
    upd = update_dir(target)
    new_root = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) \
        else os.path.abspath(arg("--stage-root"))
    backup = os.path.join(upd, "previous")
    _log(upd, f"helper start: target={target} pid={pid} version={version} from={new_root}")
    if not os.path.isfile(os.path.join(target, EXE)) or not os.path.isdir(os.path.join(target, "VFXExplorer_data")):
        _log(upd, "refused: target doesn't look like a VFX Explorer folder")
        _alert("The update was cancelled: the VFX Explorer folder wasn't found.")
        return 2
    if not os.path.normcase(new_root).startswith(os.path.normcase(os.path.join(upd, "stage")) + os.sep):
        _log(upd, "refused: the helper isn't running from the update folder")
        return 2
    if not wait_pid(pid, 120):
        _log(upd, "VFX Explorer didn't close in 2 minutes: update cancelled")
        _state(upd, status="failed", version=version, reason="app still running")
        _alert("VFX Explorer didn't close, so the update was cancelled. Nothing was changed.")
        return 3
    try:
        install(target, new_root, backup, lock_wait=lock_wait, log=lambda m: _log(upd, m))
    except Exception as ex:
        _state(upd, status="failed", version=version, reason=str(ex))
        _alert(f"The update couldn't be installed and the previous version was kept.\n\n{ex}")
        if relaunch:
            try:
                _launch(os.path.join(target, EXE), [])
            except Exception:
                pass
        return 4
    _log(upd, "files replaced")
    if not relaunch:
        _state(upd, status="ok", version=version, token=token)
        return 0
    confirm = os.path.join(upd, f"confirm_{token}")
    failed = os.path.join(upd, f"failed_{token}")
    _rm(confirm)
    _rm(failed)
    _state(upd, status="installed", version=version, token=token)
    try:
        p = _launch(os.path.join(target, EXE), ["--update-confirm", token])
    except Exception as ex:
        p = None
        _log(upd, f"couldn't start the new version: {ex!r}")
    ok = False
    end = time.time() + confirm_wait
    while p is not None and time.time() < end:
        if os.path.exists(confirm):
            ok = True
            break
        if os.path.exists(failed) or p.poll() is not None:     # error al abrir, DLL faltante, crash…
            break
        time.sleep(0.25)
    if ok:
        _state(upd, status="ok", version=version, token=token)
        _log(upd, "new version running")
        return 0
    if p is not None and p.poll() is None:
        # no confirmó a tiempo (p. ej. un aviso de error de Windows que espera un clic): es la versión recién
        # abierta por el auxiliar, que todavía no llegó a mostrar la ventana; se cierra y se vuelve atrás
        _log(upd, f"the new version didn't confirm its start in {confirm_wait:.0f} s")
        try:
            p.terminate()
            p.wait(15)
        except Exception:
            pass
    try:
        with open(failed, encoding="utf-8") as f:
            _log(upd, "new version error:\n" + f.read().strip()[-1500:])
    except OSError:
        pass
    _log(upd, "the new version didn't start: restoring the previous one")
    try:
        rollback(target, backup)
        _state(upd, status="rolled_back", version=version)
        _alert("The new version didn't start, so the previous version was restored.")
        _launch(os.path.join(target, EXE), [])
    except Exception as ex:
        _log(upd, f"rollback failed: {ex!r}")
        _alert(f"The update failed and the previous version couldn't be restored automatically.\n"
               f"It is saved in:\n{backup}")
    return 5


def confirm_started(app_root, token):
    """La versión nueva arrancó bien: avisa al auxiliar y (un rato después) borra lo descargado."""
    upd = update_dir(app_root)
    try:
        with open(os.path.join(upd, f"confirm_{token}"), "w") as f:
            f.write("ok")
    except OSError:
        pass


def cleanup(app_root):
    """Borra la descarga y la copia extraída (no «previous»: queda como respaldo hasta la próxima actualización)."""
    upd = update_dir(app_root)
    if not os.path.isdir(upd):
        return
    for n in os.listdir(upd):
        if n in ("previous", "state.json", "update.log"):
            continue
        _rm(os.path.join(upd, n))
