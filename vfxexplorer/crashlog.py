"""Registro de cierres inesperados: VFXExplorer_data/crash.log.

El exe no tiene consola, así que si la app se cierra de golpe no queda rastro. Acá se anota:
- un cierre nativo (access violation en Qt, OpenImageIO, etc.) con la pila de todos los hilos (faulthandler);
- errores de Python no atrapados, en el hilo principal o en otros hilos;
- mensajes críticos o fatales de Qt;
- el cierre normal (así se distingue un cierre de golpe: un arranque sin su «exit» correspondiente).
"""
import os
import sys
import time
import threading
import traceback

_f = None
_lock = threading.Lock()
MAX_BYTES = 512 << 10


def _write(text):
    if _f is None:
        return
    with _lock:
        try:
            _f.write(text if text.endswith("\n") else text + "\n")
            _f.flush()
        except Exception:
            pass


def _stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def install(data_dir, version):
    global _f
    path = os.path.join(data_dir, "crash.log")
    try:
        if os.path.getsize(path) > MAX_BYTES:            # se queda con la última parte
            with open(path, "rb") as f:
                f.seek(-MAX_BYTES // 2, 2)
                tail = f.read()
            with open(path, "wb") as f:
                f.write(tail)
    except OSError:
        pass
    try:
        _f = open(path, "a", encoding="utf-8", buffering=1)
    except OSError:
        return None
    _write(f"\n=== start {_stamp()} · VFX Explorer {version} · pid {os.getpid()} ===")
    try:
        import faulthandler
        faulthandler.enable(_f, all_threads=True)
    except Exception:
        pass

    prev_hook = sys.excepthook

    def excepthook(t, v, tb):
        _write(f"--- {_stamp()} error no atrapado (hilo principal)\n" + "".join(traceback.format_exception(t, v, tb)))
        try:
            prev_hook(t, v, tb)
        except Exception:
            pass
    sys.excepthook = excepthook

    def thread_hook(args):
        if args.exc_type is SystemExit:
            return
        name = args.thread.name if args.thread else "?"
        _write(f"--- {_stamp()} error no atrapado (hilo {name})\n"
               + "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
    threading.excepthook = thread_hook

    import atexit
    atexit.register(lambda: _write(f"=== exit {_stamp()} · pid {os.getpid()} ==="))
    return path


def install_qt():
    """Mensajes críticos / fatales de Qt (después de importar PySide6)."""
    try:
        from PySide6.QtCore import qInstallMessageHandler, QtMsgType
    except Exception:
        return

    def handler(mode, ctx, msg):
        if mode in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
            kind = "FATAL" if mode == QtMsgType.QtFatalMsg else "critical"
            _write(f"--- {_stamp()} Qt {kind}: {msg}")
            if mode == QtMsgType.QtFatalMsg:
                _write("".join(traceback.format_stack()))
        elif sys.stderr is not None:                      # el resto, como siempre (consola al desarrollar)
            try:
                sys.stderr.write(msg + "\n")
            except Exception:
                pass
    qInstallMessageHandler(handler)


# ----------------------------------------------------------------------------
# Ventana trabada: VFXExplorer_data/freeze.log
# ----------------------------------------------------------------------------
_freeze_f = None
_freeze_timer = None
FREEZE_SECONDS = 3.0


def install_freeze_watch(data_dir, version):
    """Si la interfaz no responde FREEZE_SECONDS, anota la pila de todos los hilos en freeze.log.

    Usa faulthandler.dump_traceback_later: lo escribe un hilo de C que no necesita el GIL, así que funciona
    aunque la traba sea una librería nativa que se queda con el GIL (OpenImageIO esperando al NAS).
    El reloj se rearma desde el hilo de la interfaz cada 250 ms; mientras responde, nunca llega a escribir."""
    global _freeze_f, _freeze_timer
    import faulthandler
    from PySide6.QtCore import QTimer
    path = os.path.join(data_dir, "freeze.log")
    try:
        if os.path.getsize(path) > MAX_BYTES:
            with open(path, "rb") as f:
                f.seek(-MAX_BYTES // 2, 2)
                tail = f.read()
            with open(path, "wb") as f:
                f.write(tail)
    except OSError:
        pass
    try:
        _freeze_f = open(path, "a", encoding="utf-8", buffering=1)
    except OSError:
        return
    last = [time.monotonic()]

    def tick():
        now = time.monotonic()
        gap = now - last[0]
        last[0] = now
        if gap > FREEZE_SECONDS:                  # se recuperó: anotar cuándo y cuánto (la pila quedó arriba)
            try:
                _freeze_f.write(f"--- {_stamp()} · VFX Explorer {version} · the window did not respond for "
                                f"{gap:.1f} s (stacks above, taken at {FREEZE_SECONDS:.0f} s) ---\n\n")
                _freeze_f.flush()
            except Exception:
                pass
        try:
            faulthandler.dump_traceback_later(FREEZE_SECONDS, repeat=False, file=_freeze_f, exit=False)
        except Exception:
            pass

    _freeze_timer = QTimer()
    _freeze_timer.setInterval(250)
    _freeze_timer.timeout.connect(tick)
    _freeze_timer.start()
    tick()


def stop_freeze_watch():
    try:
        import faulthandler
        faulthandler.cancel_dump_traceback_later()
    except Exception:
        pass
    if _freeze_timer is not None:
        _freeze_timer.stop()
