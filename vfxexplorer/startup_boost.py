# -*- coding: utf-8 -*-
"""Arranque en frío: trabajo que se puede solapar.

- prefetch_native_libs(): un hilo lee del disco las DLL/.pyd de NumPy y OpenImageIO mientras el hilo
  principal importa Qt, crea la app y carga las fuentes. Cuando después se importan, ya están en la caché
  de Windows (y ya pasaron por el antivirus). Solo lectura: no carga ni ejecuta nada, y si falla no pasa nada.
- warm_ui_font(): elige la fuente de la interfaz y crea sus métricas (normal, negrita, chica) temprano,
  en paralelo con esa lectura; la primera vez en frío Windows tarda en leer las fuentes.
Este módulo no importa NumPy ni nada pesado."""

import os
import sys
import threading
import time

WIN11_FONT = "Segoe UI Variable Text"
UI_FONTS = (WIN11_FONT, "Segoe UI Variable", "Segoe UI", "Inter", "Noto Sans")
_PACKAGES = ("numpy", "OpenImageIO")
# DLL sueltas que PyInstaller deja en la raíz del paquete y que usan NumPy/OpenImageIO
_ROOT_HINTS = ("openblas", "openimageio", "oiio", "openexr", "imath", "opencolorio", "tbb", "boost",
               "jpeg", "png", "tiff", "deflate", "webp", "raw", "heif", "libde265", "yaml", "pystring",
               "minizip", "zlib", "z.dll", "lzma", "bz2", "zstd", "fmt", "gif", "openjp", "ptex")
_EXT = (".pyd", ".dll", ".so")
_MIN_BYTES = 64 * 1024

stats = {"files": 0, "bytes": 0, "seconds": 0.0, "done": False, "enabled": True, "discovery_seconds": 0.0}
_font = None
_font_done = False


def _base():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return None


def native_lib_files():
    """Las librerías nativas de NumPy y OpenImageIO, NumPy primero (se importa primero)."""
    roots = []
    base = _base()
    for pkg in _PACKAGES:
        if base:
            d = os.path.join(base, pkg)
        else:
            try:
                import importlib.util
                spec = importlib.util.find_spec(pkg)
                d = os.path.dirname(spec.origin) if spec and spec.origin else None
            except (ImportError, ValueError):
                d = None
        if d:
            roots += [d, d + ".libs"]
    out, seen = [], set()
    for r in roots:
        if not os.path.isdir(r):
            continue
        for dp, _dn, fns in os.walk(r):
            for fn in sorted(fns):
                p = os.path.join(dp, fn)
                if fn.lower().endswith(_EXT) and p not in seen:
                    seen.add(p)
                    out.append(p)
    if base:
        try:
            for fn in sorted(os.listdir(base)):
                low = fn.lower()
                if low.endswith((".dll", ".pyd")) and any(h in low for h in _ROOT_HINTS):
                    p = os.path.join(base, fn)
                    if p not in seen:
                        seen.add(p)
                        out.append(p)
        except OSError:
            pass
    return out


PREFETCH_STRATEGIES = ("priority", "legacy", "selective", "off")


def prefetch_strategy(argv):
    """El orden es experimental; legacy reproduce beta11 y off desactiva sólo el prefetch."""
    if "--startup-no-prefetch" in argv:
        return "off"
    for arg in argv:
        if arg.startswith("--startup-prefetch="):
            mode = arg.split("=", 1)[1].lower()
            if mode in PREFETCH_STRATEGIES:
                return mode
    return "priority"


def prefetch_enabled(argv):
    return prefetch_strategy(argv) != "off"


def _native_rank(path):
    # Sólo nombres de archivos de la instalación, nunca un acceso al NAS.
    name = os.path.basename(path).lower()
    # En Windows OpenBLAS tiene un hash de versión en el nombre.
    if "openblas" in name:
        return 0
    if "_multiarray_umath" in name:
        return 1
    if name.startswith("msvcp140") and "numpy.libs" in path.lower():
        return 2
    if name.removeprefix("lib").startswith("openimageio"):
        return 3
    if name.removeprefix("lib").startswith(("openexr", "imath", "iex", "ilmthread")):
        return 4
    return 5


def select_prefetch_paths(paths, strategy):
    """Orden estable: sólo se reordena/filtra la lectura, no la carga real de DLL."""
    if strategy == "off":
        return []
    if strategy == "legacy":
        return list(paths)
    ranked = sorted(paths, key=_native_rank)
    if strategy == "selective":
        return [p for p in ranked if _native_rank(p) < 5]
    return ranked


# El hilo publica snapshots coherentes; nunca se espera al disco desde la UI.
_prefetch_lock = threading.Lock()
_prefetch_details = []
_prefetch_current = None
_prefetch_started = None


def prefetch_snapshot():
    with _prefetch_lock:
        summary = dict(stats)
        if not summary["done"] and _prefetch_started is not None:
            summary["seconds"] = time.perf_counter() - _prefetch_started
        return summary, tuple(_prefetch_details), _prefetch_current


def _display_path(path):
    base = _base()
    if base:
        try:
            return os.path.relpath(path, base)
        except ValueError:
            pass
    return path


def _read_all(paths=None, detailed=False, strategy="priority"):
    global _prefetch_current
    t0 = time.perf_counter()
    try:
        if paths is None:
            try:
                paths = native_lib_files()
            except Exception:
                paths = []
        candidates = list(paths)
        paths = select_prefetch_paths(candidates, strategy)
        with _prefetch_lock:
            stats["discovery_seconds"] = time.perf_counter() - t0
            stats["candidates"] = len(candidates)
            stats["planned"] = len(paths)
            stats["first_path"] = _display_path(paths[0]) if paths else "-"
        buf = bytearray(4 << 20)
        view = memoryview(buf)
        for p in paths:
            n, stat_s, open_s, read_s = 0, 0.0, 0.0, 0.0
            status = "ok"
            phase = "stat"
            started = time.perf_counter()
            label = _display_path(p) if detailed else ""
            try:
                if detailed:
                    with _prefetch_lock:
                        _prefetch_current = (label, phase, started)
                size = os.path.getsize(p)
                stat_s = time.perf_counter() - started
                if size < _MIN_BYTES:
                    status = "small/skip"
                    continue
                phase = "open"
                started = time.perf_counter()
                if detailed:
                    with _prefetch_lock:
                        _prefetch_current = (label, phase, started)
                with open(p, "rb", buffering=0) as f:
                    open_s = time.perf_counter() - started
                    phase = "read"
                    started = time.perf_counter()
                    if detailed:
                        with _prefetch_lock:
                            _prefetch_current = (label, phase, started)
                    while True:
                        k = f.readinto(view)
                        if not k:
                            break
                        n += k
                        if detailed:
                            read_s = time.perf_counter() - started
                read_s = time.perf_counter() - started
                with _prefetch_lock:
                    stats["files"] += 1
                    stats["bytes"] += n
            except OSError as ex:
                elapsed = time.perf_counter() - started
                if phase == "stat":
                    stat_s = elapsed
                elif phase == "open":
                    open_s = elapsed
                else:
                    read_s = elapsed
                status = f"{phase}: {type(ex).__name__}"
            finally:
                if detailed:
                    with _prefetch_lock:
                        _prefetch_details.append((label, n, stat_s, open_s, read_s, status))
                        _prefetch_current = None
    finally:
        with _prefetch_lock:
            stats["seconds"] = time.perf_counter() - t0
            stats["done"] = True
            _prefetch_current = None


def prefetch_native_libs(enabled=True, detailed=False, paths=None, strategy="priority"):
    """Arranca la lectura en un hilo daemon, o no realiza ninguna lectura anticipada."""
    global _prefetch_current, _prefetch_started
    enabled = enabled and strategy != "off"
    strategy = strategy if enabled else "off"
    with _prefetch_lock:
        stats.update(files=0, bytes=0, seconds=0.0, discovery_seconds=0.0,
                     done=not enabled, enabled=enabled, strategy=strategy,
                     candidates=0, planned=0, first_path="-")
        _prefetch_started = time.perf_counter() if enabled else None
        _prefetch_details.clear()
        _prefetch_current = None
    if not enabled:
        return None
    t = threading.Thread(target=_read_all, args=(paths, detailed, strategy),
                         name="prefetch-native-libs", daemon=True)
    t.start()
    return t


def prefetch_report(snapshot):
    """Datos de lectura anticipada, no tiempos del cargador de DLL ni del antivirus."""
    summary, details, current = snapshot
    lines = ["DLL prefetch detail (ms; wall-clock stat/open/read, not loader or AV-exclusive time)",
             f"Discovery: {summary.get('discovery_seconds', 0) * 1000:.1f} ms",
             f"Plan: {summary.get('planned', 0)}/{summary.get('candidates', 0)} candidates; "
             f"first: {summary.get('first_path', '-')}",
             "      KiB     stat     open     read  status / package path"]
    for path, n, stat_s, open_s, read_s, status in sorted(
            details, key=lambda item: sum(item[2:5]), reverse=True):
        lines.append(f"{n / 1024:9.1f} {stat_s * 1000:8.1f} {open_s * 1000:8.1f} "
                     f"{read_s * 1000:8.1f}  {status} / {path}")
    if current:
        path, phase, started = current
        lines.append(f"In progress at snapshot: {phase} / {path} "
                     f"({(time.perf_counter() - started) * 1000:.1f} ms elapsed)")
    if not summary.get("enabled", True):
        lines.append("Disabled: no prefetch file discovery, stat, open or read.")
    elif not summary["done"]:
        lines.append("Partial: startup did not wait for the background thread.")
    return "\n".join(lines)


def pick_ui_font(candidates=UI_FONTS):
    """La primera fuente instalada de la lista. Pregunta solo por esas familias: QFontDatabase.families()
    carga todas las fuentes del sistema."""
    from PySide6.QtGui import QFont, QFontInfo
    for fam in candidates:
        if QFontInfo(QFont(fam, 9)).family().casefold() == fam.casefold():
            return fam
    return None


def ui_font():
    """pick_ui_font() con la lista por defecto, calculada una sola vez."""
    global _font, _font_done
    if not _font_done:
        _font = pick_ui_font()
        _font_done = True
    return _font


def warm_ui_font():
    """Elige la fuente y crea métricas de los tamaños y pesos que usa la ventana (requiere QApplication)."""
    from PySide6.QtGui import QFont, QFontMetrics
    fam = ui_font()
    for pt, bold in ((9, False), (9, True), (8.5, False), (8, True)):
        f = QFont(fam, 9) if fam else QFont()
        f.setPointSizeF(pt)
        f.setBold(bold)
        QFontMetrics(f).horizontalAdvance("VFX Explorer 0123")
    return fam


MONO_FAMILIES = ("Consolas", "Cascadia Mono", "DejaVu Sans Mono", "monospace")


def warm_mono_font():
    """La fuente monoespaciada del visor/hover/consola (Consolas…): la primera fuente distinta de la interfaz
    costaba ~0,4 s en frío al armar la ventana; acá se paga mientras el hilo de fondo todavía lee las DLL."""
    from PySide6.QtGui import QFont, QFontMetrics
    f = QFont()
    f.setFamilies(list(MONO_FAMILIES))
    for pt in (9, 8.5):
        f.setPointSizeF(pt)
        QFontMetrics(f).horizontalAdvance("\u2014 1920x1080 0123 EXR")


def missing_glyphs(window, has=None):
    """Caracteres de los textos de la ventana que la fuente de la interfaz no tiene ({"U+XXXX c": dónde}).
    Cada uno obliga a Qt a buscar en otras fuentes (lento en frío). has(ch): para probar sin fuentes reales."""
    from PySide6.QtWidgets import QWidget, QLabel, QAbstractButton, QTabBar, QLineEdit, QGroupBox, QComboBox
    if has is None:
        from PySide6.QtGui import QFont, QFontMetrics
        fm = QFontMetrics(QFont(ui_font() or "Segoe UI", 9))
        has = lambda ch: fm.inFontUcs4(ord(ch))
    out = {}
    for c in [window] + window.findChildren(QWidget):
        texts = []
        if isinstance(c, (QLabel, QAbstractButton)):
            texts.append(c.text())
        if isinstance(c, QTabBar):
            texts += [c.tabText(i) for i in range(c.count())]
        if isinstance(c, QLineEdit):
            texts += [c.placeholderText(), c.text()]
        if isinstance(c, QGroupBox):
            texts.append(c.title())
        if isinstance(c, QComboBox):
            texts += [c.itemText(i) for i in range(c.count())]
        for t in texts:
            for ch in t or "":
                if ord(ch) > 0x7e and not ch.isspace() and not has(ch):
                    out.setdefault(f"U+{ord(ch):04X} {ch}", f"{type(c).__name__} {t[:30]!r}")
    return out


DEFAULT_FONT_ENGINE = "directwrite"
FONT_ENGINES = (("directwrite", "DirectWrite — Qt default (recommended)"),
                ("gdi", "GDI — classic Windows rendering"))


def saved_font_engine():
    """La opción de Settings › Advanced, leída de config.json antes de crear la app (sin Qt)."""
    try:
        import json
        from .core import data_dir
        with open(os.path.join(data_dir(), "config.json"), "r", encoding="utf-8") as f:
            v = json.load(f).get("font_engine")
        return v if isinstance(v, str) else None
    except (OSError, ValueError, AttributeError):
        return None


def _platform_override(argv, env):
    for i, arg in enumerate(argv):
        if arg == "-platform" and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith("-platform="):
            return arg.split("=", 1)[1]
    return env.get("QT_QPA_PLATFORM")


def font_session(argv, environ=None, setting=None):
    """Report the startup selection, not a low-level Qt backend probe."""
    env = os.environ if environ is None else environ
    override = _platform_override(argv, env)
    if sys.platform != "win32":
        return "qt default", "Platform default"
    if override:
        # Explicit Qt platform flags are intentionally not changed by this app.
        if override.lower().startswith("windows:fontengine=gdi"):
            return "gdi", "Qt platform override"
        return "qt platform override", "Qt platform override"
    engine = (env.get("VFX_FONT_ENGINE") or setting or DEFAULT_FONT_ENGINE).strip().lower()
    source = "Environment override" if env.get("VFX_FONT_ENGINE") else "Saved preference" if setting else "Default"
    return ("gdi" if engine == "gdi" else "qt default"), source


def font_engine_args(argv, environ=None, setting=None):
    """Argumentos extra para QApplication: en Windows, el motor de fuentes GDI. Con DirectWrite (el de Qt 6 por
    defecto) la primera consulta de fuentes tras reiniciar costaba ~0,4 s; GDI usa el catálogo que Windows ya
    tiene cargado para el escritorio. Se pasa como argumento (no variable de entorno) para que no lo hereden
    ffmpeg ni otros programas. Orden: -platform o QT_QPA_PLATFORM > VFX_FONT_ENGINE > Settings › Advanced > DirectWrite."""
    env = os.environ if environ is None else environ
    if sys.platform != "win32" or _platform_override(argv, env):
        return []
    engine = (env.get("VFX_FONT_ENGINE") or setting or DEFAULT_FONT_ENGINE).strip().lower()
    if engine != "gdi":
        return []
    return ["-platform", f"windows:fontengine={engine}"]


def style_on_first_show(widget, css):
    """Aplica css cuando el widget se muestra por primera vez. Para estilos con otra fuente (Consolas):
    armarlos al construir la ventana obligaba a cargar esa fuente en el arranque (~0,2 s en frío)."""
    from PySide6.QtCore import QObject, QEvent

    class _F(QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Show:
                obj.removeEventFilter(self)
                obj.setStyleSheet(css)
                self.deleteLater()
            return False

    f = _F(widget)
    widget.installEventFilter(f)
    if widget.isVisible():
        widget.removeEventFilter(f)
        widget.setStyleSheet(css)
        f.deleteLater()
    return f
