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
            # MP4 para revisión: con el H.264 que tenga esta PC (el FFmpeg incluido no trae x264)
            from PySide6.QtCore import Qt as _Qt
            from vfxexplorer import review_export as rx
            fr = os.path.join(vdir, "frame.png")
            vimg.save(fr)
            job = rx.Mp4Job(os.path.join(vdir, "review.mp4"), [(i, fr if i != 1003 else None) for i in range(1001, 1013)],
                            {"cs": "acescg", "chroma": True}, ffmpeg, size=1920, label="review")
            res = []
            job.done.connect(lambda *a: res.append(a), _Qt.DirectConnection)
            job.run()
            made = dict(imaging.video_info(job.out, ffprobe)) if res and res[0][0] else {}
            log.append(f"review mp4: {job.encoder or 'no encoder'} · {made.get('Resolution', res)} · {job.note}")
            ok = ok and bool(made.get("Resolution"))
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
        # miniatura embebida (como las del iPhone) leída directo de la libheif del exe
        try:
            import base64
            tp = os.path.join(tempfile.mkdtemp(), "thumb.heic")
            with open(tp, "wb") as f:
                f.write(base64.b64decode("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"))
            timg = imaging.heif_embedded_thumb(tp, 320)
            log.append(f"heif embedded thumb: {'none' if timg is None else f'{timg.width()}x{timg.height()}'}")
            ok = ok and timg is not None and timg.width() == 240 and timg.height() == 320
        except Exception as ex:
            ok = False
            log.append(f"heif embedded: {ex}")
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
