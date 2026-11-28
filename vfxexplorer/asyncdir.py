# -*- coding: utf-8 -*-
"""Listar subcarpetas en otro hilo (para carpetas de red: un NAS que se está despertando puede tardar
varios segundos en contestar y la interfaz no tiene que trabarse)."""

import os
import threading

from PySide6.QtCore import QObject, Signal, Qt, Slot


def list_subdirs(path, show_hidden=False):
    out = []
    try:
        with os.scandir(path) as sc:
            for d in sc:
                try:
                    if not d.is_dir():
                        continue
                    if not show_hidden:
                        if d.name.startswith((".", "$")):
                            continue
                        attrs = getattr(d.stat(follow_symlinks=False), "st_file_attributes", 0)
                        if attrs & 0x6:
                            continue
                except OSError:
                    continue
                out.append(d.name)
    except OSError:
        return None          # no se pudo leer (NAS arrancando o caído): no es «carpeta vacía»; se reintenta
    return sorted(out, key=str.lower)


class AsyncLister(QObject):
    done = Signal(str, object)        # ruta, subcarpetas (None: no se pudo leer)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = set()

    def request(self, path, show_hidden=False):
        if path in self.busy:
            return
        self.busy.add(path)

        def work():
            names = list_subdirs(path, show_hidden)
            self.busy.discard(path)
            try:
                self.done.emit(path, names)
            except RuntimeError:             # la ventana ya se cerró
                pass
        threading.Thread(target=work, daemon=True).start()


class _AsyncResult(QObject):
    sig = Signal(object)

    def __init__(self, owner, callback):
        super().__init__(owner)
        self.callback = callback
        self.sig.connect(self.deliver, Qt.QueuedConnection)

    @Slot(object)
    def deliver(self, result):
        try:
            self.callback(result)
        finally:
            self.deleteLater()


def run_async(fn, callback, owner):
    """Deliver only on the Qt owner's thread; ignore a destroyed receiver."""
    s = _AsyncResult(owner, callback)
    def work():
        try:
            result = fn()
        except Exception:
            # Preserve the thread exception in crash.log, but release the receiver.
            import sys
            sys.excepthook(*sys.exc_info())
            result = None
        try:
            s.sig.emit(result)
        except RuntimeError:
            pass
    threading.Thread(target=work, daemon=True).start()
