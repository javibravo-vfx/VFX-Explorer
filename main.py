#!/usr/bin/env python3
"""VFX Explorer — punto de entrada.  Uso: VFXExplorer.exe [carpeta]   |   VFXExplorer.exe --selftest"""
import os
import sys
import time

_T0 = time.perf_counter()
_MARKS = []


def _mark(name):
    _MARKS.append((name, time.perf_counter()))


def _process_age():
    """Segundos desde que Windows creó el proceso (incluye el arranque del exe y la carga de Python)."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        c, e, kk, u, now = (wintypes.FILETIME() for _ in range(5))
        if not k.GetProcessTimes(k.GetCurrentProcess(), ctypes.byref(c), ctypes.byref(e), ctypes.byref(kk),
                                 ctypes.byref(u)):
            return None
        k.GetSystemTimeAsFileTime(ctypes.byref(now))
        v = lambda ft: (ft.dwHighDateTime << 32) | ft.dwLowDateTime
        return (v(now) - v(c)) / 1e7
    except Exception:
        return None


_AGE0 = _process_age()


def _write_timing(extra_print=False):
    """VFXExplorer_data/startup.log: cuánto tarda cada etapa del arranque."""
    lines = []
    if _AGE0 is not None:
        lines.append(f"{'exe + python start':28s} {_AGE0:6.2f} s")
    prev = _T0
    for name, t in _MARKS:
        lines.append(f"{name:28s} {t - prev:6.2f} s")
        prev = t
    total = (_MARKS[-1][1] - _T0 if _MARKS else 0) + (_AGE0 or 0)
    lines.append(f"{'TOTAL until usable':28s} {total:6.2f} s")
    if extra_print and sys.platform == "win32":
        try:                                      # confirma si fue un arranque en frío (recién reiniciado)
            import ctypes
            ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
            up = ctypes.windll.kernel32.GetTickCount64() / 1000.0
            lines.append(f"{'(system uptime)':28s} {up:6.0f} s")
            from vfxexplorer import startup_boost as sb
            lines.append(f"{'(font engine)':28s} {getattr(sb, 'font_engine', '?')}")
            snapshot = sb.prefetch_snapshot()
            stats = snapshot[0]
            lines.append(f"{'(DLL prefetch mode)':28s} {'on' if stats['enabled'] else 'off'}")
            lines.append(f"{'(prefetch strategy)':28s} {stats.get('strategy', 'priority')}")
            lines.append(f"{'(DLL prefetch)':28s} {stats['files']} files, {stats['bytes'] / 2**20:.0f} MB, "
                         f"{stats['seconds']:.2f} s{'' if stats['done'] else ' (still reading)'}")
            if "--startup-timing" in sys.argv:
                lines.append("\n" + sb.prefetch_report(snapshot))
        except Exception:
            pass
    txt = "\n".join(lines)
    try:
        from vfxexplorer.core import data_dir
        with open(os.path.join(data_dir(), "startup.log"), "w", encoding="utf-8") as f:
            f.write(txt + "\n")
    except Exception:
        pass
    if extra_print:
        import tempfile
        with open(os.path.join(tempfile.gettempdir(), "vfxexplorer_startup.log"), "w", encoding="utf-8") as f:
            f.write(txt + "\n")
        try:
            print(txt)
        except Exception:
            pass


def selftest():
    """Chequeo rápido para CI: lee imágenes, genera thumbnails y abre la ventana. Exit code 0 = ok."""
    import time
    import tempfile
    import traceback
    log = []
    ok = True
    try:
        import numpy as np
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QTimer
        app = QApplication(sys.argv[:1])
        from vfxexplorer import VERSION, imaging, core
        imaging.init_formats()
        log.append(f"VFX Explorer {VERSION} · OIIO={imaging.HAS_OIIO} · OIIO formats={len(imaging.OIIO_EXTS)}")
        tmp = tempfile.mkdtemp()
        if imaging.HAS_OIIO:
            import OpenImageIO as oiio
            for i in range(1001, 1004):
                p = os.path.join(tmp, f"plate.{i}.exr")
                arr = np.random.rand(64, 96, 4).astype(np.float32)
                o = oiio.ImageOutput.create(p)
                o.open(p, oiio.ImageSpec(96, 64, 4, "half"))
                o.write_image(arr)
                o.close()
        ents = core.scan_dir(tmp)
        log.append("entries: " + ", ".join(e.name for e in ents))
        settings = {"cs": "acescg", "chroma": True, "ffmpeg": None, "sidecar": True}
        for e in ents:
            img = imaging.load_thumbnail(e, settings, tmp, imaging.DirIndex())
            log.append(f"thumb {e.name}: {img.width()}x{img.height()}")
            ok = ok and not img.isNull()
        # video: con el ffmpeg incluido en bin\ (en CI es obligatorio: --require-ffmpeg)
        ffmpeg = core.find_tool(None, "ffmpeg")
        ffprobe = core.find_tool(None, "ffprobe")
        log.append(f"ffmpeg: {ffmpeg or '-'} · ffprobe: {ffprobe or '-'}")
        if "--require-ffmpeg" in sys.argv and not (ffmpeg and ffprobe):
            ok = False
            log.append("ffmpeg/ffprobe missing in bin\\")
        if ffmpeg and ffprobe:
            import subprocess
            vdir = tempfile.mkdtemp()
            mp4 = os.path.join(vdir, "test.mp4")
            subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=24",
                            "-t", "1", "-c:v", "mpeg4", mp4], timeout=60, creationflags=imaging.NO_WINDOW)
            vimg = imaging.video_thumb(mp4, ffmpeg)
            info = dict(imaging.video_info(mp4, ffprobe))
            log.append(f"video thumb: {vimg.width()}x{vimg.height()} · info: {info.get('Resolution', info)}")
            ok = ok and not vimg.isNull()
        # PDF (pypdfium2 incluido en el exe)
        if "pypdfium2" in sys.modules:
            ok = False
            log.append("PDFium loaded before the first PDF request")
        try:
            import pypdfium2 as pdfium
            pdf = os.path.join(tempfile.mkdtemp(), "test.pdf")
            doc = pdfium.PdfDocument.new()
            doc.new_page(400, 300)
            doc.save(pdf)
            doc.close()
            pimg = imaging.pdf_render(pdf, 0, 200)
            log.append(f"pdf render: {pimg.width()}x{pimg.height()}")
            ok = ok and not pimg.isNull()
        except Exception as ex:
            ok = False
            log.append(f"pdf: {ex}")
        # HEIC / HEIF (pi-heif incluido en el exe): una foto de 640x400 guardada «acostada» (orientación 6)
        try:
            import base64
            hp = os.path.join(tempfile.mkdtemp(), "test.heif")
            with open(hp, "wb") as f:
                f.write(base64.b64decode("AAAAHGZ0eXBoZWljAAAAAG1pZjFoZWljbWlhZgAAAaJtZXRhAAAAAAAAACFoZGxyAAAAAAAAAABwaWN0AAAAAAAAAAAAAAAAAAAAADRpbG9jAAAAAERAAAIAAQAAAAABxgABAAAAAAAAA+UAAgAAAAAFqwABAAAAAAAAACQAAAA4aWluZgAAAAAAAgAAABVpbmZlAgAAAAABAABodmMxAAAAABVpbmZlAgAAAQACAABFeGlmAAAAAA5waXRtAAAAAAABAAAA4WlwcnAAAADBaXBjbwAAAHlodmNDAQNwAAAAkAAAAAAAWvAA/P34+AAADwNgAAEAGEABDAH//wNwAAADAJAAAAMAAAMAWroCQGEAAQAsQgEBA3AAAAMAkAAAAwAAAwBaoAUCAZFlupJKa5uAhoMCAAADADIAAAMAAhBiAAEAB0QBwXKwYkAAAAATY29scm5jbHgAAQANAAaAAAAAFGlzcGUAAAAAAAACgAAAAZAAAAAQcGl4aQAAAAADCAgIAAAACWlyb3QDAAAAGGlwbWEAAAAAAAAAAQABBYECAwSFAAAAGmlyZWYAAAAAAAAADmNkc2MAAgABAAEAAAQRbWRhdAAAA+EoAa8JzisPCEIAgCAH4OGmEBryPb/+IU//yCOy+j7e0vhjMeBgATmzOge3IDS96fPdxSPhH/f0To+ESZOrXR/mFa0bxKQkZyAGh7FcJMrgtThD2aYVJColtnj/MF9sf8/rGs/lDP5/YmzlPq6hCggyWdHKUyr/A79XT8+8ukEVfJDxtREQAyhaACyopx+FG9df9BS2hdVktKZijUbcXJghVWUY5+NIJR5ExRScAGxOjqFPpj3SsoyVrQQThJfzmRkByQQQBnS3QNbhNrPf2E/u/267ZVN8OmBy3cgCOpTsAhqhpf6rnE3gQXDmHoazf2SOxaZkILCKeVig9awaldDdOAOu2CxIFcRo7EBJIE3pQLfzn8+e7gxWPUwGofQfB3amyo/rXGbBwE/rkKeeSwBCW+DSdzQrPOHaRUJFkWJrRB8oVABEaMCTa4BhLes+TWiBsyWqT3QHTmLW0f7uGOVdl8PYXvQVXqebRDp83eSaRy8NAAyRCKTuGSSHXTWotAUum2aOGa/SupiUlurT/gjc6SNk/Le63dRo3JJZj8ZKsBtNzaHCx3EVpQbBaPBu86+u5XveOxXU2OZAI2nPARR+ztkbBJHr/7Y3TMK8YMKWbo0gy1DaiDaK+0BL97xC7bgfinfpRNB1LzagfN3g3eGy+NwNJec9GsfOr+1iVuGWC/rKOrBU3MQsmwFmf2cqLQ8tFiLbPw0w9Kxx+9cFsZks/fYNIkjwJ+U9iCBBfB4EoDZBtY6G81F67pf0fHg5fE79MRGkDCbHjKSI7BWmp0Ej38CbcAwl977mKRwZH7EwE8Fh9LKzWxz+8V9WIzCbPexo/D42gSZUhdTQNI4ozNvI0VXOERHtsx1sqEexlD/ujrts/a7ObU7Fc7V5x+Vcn7E5xoyalnsr9IPhIRqDtM7e//9ZOiRn1Cd7EQEhAAASMAARgAAzNTGusOsUucxCJKAyaROw/Wa31s+X8TU7gvBbgdZqYYoIMU8F4+VY4aPjr5/UfDy3Cub0/r+n/NoKoctsmIfJTgus5Lkul4cq+SLdlum0pAAOsANAAAADAz6igAAJGAAL8ABZgAqBPsgqAE8ct5FFwAAAAwAAAwAAAwIGkwADrABmgAAAAwGxDdbYAS6FJ6iQAAADAAADAAADAFZAhwAAAwAAAwAAAwAEMbIa4ALpptORgAAAAwAAAwAAAwHzAAADAAADAAADAACaI9EaAHo3DJJ2AAADAAADAAADAHfAAAADAAADAAADAAWDgVCoAdrbt0qcAAADAAADAAADA2oAAAMAAAMAAAMAAAd0qlQPCmAAAAMAAAMAAAMAVsAAAAAGRXhpZgAATU0AKgAAAAgAAQESAAMAAAABAAYAAAAAAAA="))
            himg = imaging.qt_thumb(hp, 320)
            log.append(f"heif thumb: {himg.width()}x{himg.height()} · info: {dict(imaging.qt_info(hp)).get('Resolution')}")
            ok = ok and himg.width() == 200 and himg.height() == 320
        except Exception as ex:
            ok = False
            log.append(f"heif: {ex}")
        from vfxexplorer.mainwindow import MainWindow
        w = MainWindow(tmp)
        w.show()
        seq = [e for e in ents if e.kind == "seq"]
        if seq:
            w.set_mode("library")
            w.libpage.viewer.load(seq[0])
        t0 = time.time()
        frames = {"n": 0}

        def poll():
            v = w.libpage.viewer
            n = v.thread.cached_count() if v.thread else 0
            frames["n"] = max(frames["n"], n)
            if ((not seq or n >= 1) and time.time() - t0 > 1.0) or time.time() - t0 > 12:
                app.quit()
            else:
                QTimer.singleShot(200, poll)
        QTimer.singleShot(200, poll)
        app.exec()
        if seq:
            v = w.libpage.viewer
            got = frames["n"]
            log.append(f"viewer: {got}/{v.n} frames decoded")
            ok = ok and got >= 1
        w.close()
        log.append("window ok")
    except Exception:
        ok = False
        log.append(traceback.format_exc())
    log.append("SELFTEST " + ("OK" if ok else "FAILED"))
    out = os.path.join(tempfile.gettempdir(), "vfxexplorer_selftest.log")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(log))
    try:
        print("\n".join(log))
    except Exception:
        pass
    return 0 if ok else 1


def main():
    if "--apply-update" in sys.argv:              # auxiliar del auto update: sin Qt ni el resto de la app
        from vfxexplorer.selfupdate import run_helper
        sys.exit(run_helper(sys.argv))
    if "--nas-stress" in sys.argv:
        from vfxexplorer.nas_stress import run
        sys.exit(run(sys.argv))
    if "--nas-selftest" in sys.argv:
        from vfxexplorer.nas_selftest import run
        sys.exit(run())
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("javibravo-vfx.vfxexplorer")
        except Exception:
            pass
    try:
        from vfxexplorer import crashlog, VERSION
        from vfxexplorer.core import data_dir
        crashlog.install(data_dir(), VERSION)
    except Exception:
        crashlog = None
    try:                                          # leer las DLL de NumPy/OpenImageIO en paralelo (ver startup_boost)
        from vfxexplorer import startup_boost
        startup_boost.prefetch_native_libs(
            strategy=startup_boost.prefetch_strategy(sys.argv),
            detailed="--startup-timing" in sys.argv)
    except Exception:
        startup_boost = None
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer
    if crashlog:
        crashlog.install_qt()
    _mark("import Qt")
    prof = None
    if "--startup-timing" in sys.argv:            # perfil desde QApplication hasta el primer pintado
        import cProfile
        prof = cProfile.Profile()
        prof.enable()
    qt_argv = list(sys.argv)
    if startup_boost:
        setting = startup_boost.saved_font_engine()
        extra = startup_boost.font_engine_args(qt_argv, setting=setting)
        startup_boost.font_engine, startup_boost.font_engine_source = startup_boost.font_session(qt_argv, setting=setting)
        qt_argv += extra
    app = QApplication(qt_argv)
    app.setApplicationName("VFX Explorer")
    _mark("QApplication")
    if startup_boost:
        try:
            startup_boost.warm_ui_font()
        except Exception:
            pass
        _mark("UI font")
    for mod in ("numpy", "OpenImageIO"):
        try:
            __import__(mod)
        except Exception:
            pass
        _mark(f"import {mod}")
    from vfxexplorer.widgets import apply_dark
    from vfxexplorer.mainwindow import MainWindow
    _mark("import app modules")
    apply_dark(app, mark=_mark)
    args, skip = [], False
    for a in sys.argv[1:]:                        # (los valores de --update-confirm / --pretend-version no son carpetas)
        if skip:
            skip = False
        elif a in ("--update-confirm", "--pretend-version"):
            skip = True
        elif not a.startswith("-"):
            args.append(a)
    timing = "--startup-timing" in sys.argv
    measure = timing or "--startup-measure" in sys.argv
    try:
        if os.environ.get("VFX_UPDATE_TEST_FAIL") and "--update-confirm" in sys.argv:
            raise RuntimeError("test: the new version fails to start")
        w = MainWindow(args[0] if args else None)
    except Exception:
        if "--update-confirm" in sys.argv:        # recién actualizada y no arranca: avisar al auxiliar y salir ya
            try:
                from vfxexplorer.core import app_dir
                from vfxexplorer.selfupdate import update_dir
                tok = sys.argv[sys.argv.index("--update-confirm") + 1]
                with open(os.path.join(update_dir(app_dir()), f"failed_{tok}"), "w") as f:
                    import traceback
                    f.write(traceback.format_exc())
            except Exception:
                pass
            os._exit(3)
        raise
    _mark("build window")
    w.show()
    _mark("show")

    def ready():
        _mark("first paint / idle")
        if prof:
            prof.disable()
        _write_timing(measure)
        if prof:
            import io
            import pstats
            out = io.StringIO()
            st = pstats.Stats(prof, stream=out)
            st.sort_stats("cumulative").print_stats(45)
            st.sort_stats("tottime").print_stats(30)
            import tempfile
            with open(os.path.join(tempfile.gettempdir(), "vfxexplorer_startup.log"), "a", encoding="utf-8") as f:
                from vfxexplorer.startup_trace import stack_report
                f.write("\n" + out.getvalue() + "\n" + stack_report())
                try:
                    from vfxexplorer.startup_boost import missing_glyphs
                    miss = missing_glyphs(w)
                    f.write("\nGlyphs outside UI font: " + ("none" if not miss else
                            "; ".join(f"{k} ({v})" for k, v in miss.items())) + "\n")
                except Exception as e:
                    f.write(f"\nGlyphs outside UI font: check failed ({e})\n")
        if measure:
            QTimer.singleShot(300, w.close)
        elif crashlog:                            # ventana trabada > 3 s: pila de todos los hilos en freeze.log
            try:
                crashlog.install_freeze_watch(data_dir(), VERSION)
                app.aboutToQuit.connect(crashlog.stop_freeze_watch)
            except Exception:
                pass
        try:                                      # auto update: nada al abrir; como mucho un chequeo a los 15 s
            from vfxexplorer.core import app_dir
            if "--update-confirm" in sys.argv or os.path.isdir(os.path.join(app_dir(), "VFXExplorer_data", "update")):
                from vfxexplorer.updater_ui import after_start
                after_start(w)
            if w.cfg["update_auto"]:
                QTimer.singleShot(15000, lambda: w.updater().check(manual=False))
        except Exception:
            import traceback
            traceback.print_exc()
        if os.environ.get("VFX_UPDATE_TEST_EXIT") and "--update-confirm" in sys.argv:
            QTimer.singleShot(1500, app.quit)     # (pruebas del build: la versión nueva confirma y se cierra)
    QTimer.singleShot(0, ready)
    sys.exit(app.exec())


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    main()
