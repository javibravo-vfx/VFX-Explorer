# -*- coding: utf-8 -*-
"""Check for updates: diálogo, descarga en un hilo propio y arranque del auxiliar.

Nada de esto corre al abrir la app: el chequeo automático (apagado por defecto) se hace 15 s después
del arranque, en un hilo aparte, como mucho una vez por día. Sin conexión no pasa nada."""

import os
import sys
import threading
import time
import uuid

from PySide6.QtCore import Qt, QObject, Signal, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QProgressBar,
                               QMessageBox, QFormLayout)

from . import VERSION


def installed_version():
    """La versión instalada («--pretend-version X» para probar el flujo con una versión más vieja)."""
    if "--pretend-version" in sys.argv:
        i = sys.argv.index("--pretend-version")
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return VERSION


def _mb(n):
    return f"{n / (1 << 20):.1f} MB"


class _Bridge(QObject):
    done = Signal(object, object)


def _run(bridge, fn, cb):
    """fn() en un hilo propio (no el de thumbnails ni NAS); cb(resultado, error) en el hilo de la interfaz."""
    def work():
        try:
            r, e = fn(), None
        except Exception as ex:
            r, e = None, ex
        try:
            bridge.done.emit(lambda: cb(r, e), None)
        except RuntimeError:
            pass
    threading.Thread(target=work, name="updater", daemon=True).start()


class UpdateDialog(QDialog):
    def __init__(self, parent, offer):
        super().__init__(parent)
        self.setWindowTitle("Update available")
        self.setMinimumWidth(520)
        v = QVBoxLayout(self)
        t = QLabel(f"<b>VFX Explorer {offer.version}</b> is available.")
        t.setStyleSheet("font-size:11pt;")
        v.addWidget(t)
        f = QFormLayout()
        f.addRow("Installed version:", QLabel(installed_version()))
        f.addRow("Available version:", QLabel(offer.version))
        f.addRow("Download size:", QLabel(_mb(offer.size)))
        v.addLayout(f)
        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        notes.setMarkdown(offer.notes or "_No release notes._")
        notes.setMinimumHeight(240)
        v.addWidget(notes, 1)
        hint = QLabel("Your settings, workspaces, thumbnail cache and reviews (VFXExplorer_data) are kept. "
                      "VFX Explorer closes, updates and opens again.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#9aa0a6;")
        v.addWidget(hint)
        b = QHBoxLayout()
        b.addStretch(1)
        later = QPushButton("Later")
        later.clicked.connect(self.reject)
        go = QPushButton("Update && Restart")
        go.setDefault(True)
        go.setStyleSheet("QPushButton{background:#4cc2ff; color:#0b1a24; font-weight:bold; padding:4px 14px;}")
        go.clicked.connect(self.accept)
        b.addWidget(later)
        b.addWidget(go)
        v.addLayout(b)


class ProgressDialog(QDialog):
    def __init__(self, parent, offer):
        super().__init__(parent)
        self.setWindowTitle("Updating VFX Explorer")
        self.setMinimumWidth(420)
        self.cancelled = False
        v = QVBoxLayout(self)
        self.label = QLabel(f"Downloading {offer.version}…")
        v.addWidget(self.label)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        v.addWidget(self.bar)
        b = QHBoxLayout()
        b.addStretch(1)
        self.cancel_b = QPushButton("Cancel")
        self.cancel_b.clicked.connect(self._cancel)
        b.addWidget(self.cancel_b)
        v.addLayout(b)

    def _cancel(self):
        self.cancelled = True
        self.label.setText("Cancelling…")

    def closeEvent(self, ev):
        self.cancelled = True
        super().closeEvent(ev)


class Updater(QObject):
    progress = Signal(object, object)

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.busy = False
        self._bridge = _Bridge(self)
        self._bridge.done.connect(lambda fn, _: fn())

    # ---------------- menú
    def fill_menu(self, m):
        m.addAction("Check for updates…", lambda: self.check(manual=True))
        a = m.addAction("Check for updates automatically")
        a.setCheckable(True)
        a.setChecked(bool(self.win.cfg["update_auto"]))
        a.toggled.connect(self._set_auto)

    def _set_auto(self, on):
        self.win.cfg["update_auto"] = bool(on)
        self.win.cfg.save()
        if on:
            self.schedule_auto(5000)

    # ---------------- chequeo
    def schedule_auto(self, delay=15000):
        """15 s después de abrir (nunca durante el arranque); solo si está prendido y pasó un día."""
        from .selfupdate import prefs_due
        if prefs_due(self.win.cfg):
            QTimer.singleShot(delay, lambda: self.check(manual=False))

    def check(self, manual):
        if self.busy:
            return
        from .selfupdate import prefs_due
        if not manual and not prefs_due(self.win.cfg):
            return
        self.busy = True
        if manual:
            self.win.status.setText("Checking for updates…")
        from . import selfupdate
        ver = installed_version()
        _run(self._bridge, lambda: selfupdate.check(ver), lambda r, e: self._checked(manual, r, e))

    def _checked(self, manual, offer, err):
        self.busy = False
        if err is not None:
            if manual:
                self.win.status.setText("")
                QMessageBox.warning(self.win, "Check for updates", str(err))
            return
        self.win.cfg["update_last_check"] = time.time()
        self.win.cfg.save()
        if offer is None:
            if manual:
                self.win.status.setText("")
                QMessageBox.information(self.win, "Check for updates",
                                        f"You have the latest version ({installed_version()}).")
            return
        if not manual and self.win.cfg["update_skip"] == offer.version:
            return
        self.win.status.setText(f"Update available: {offer.version}")
        d = UpdateDialog(self.win, offer)
        if d.exec():
            self.start(offer)
        elif not manual:
            self.win.cfg["update_skip"] = offer.version     # «Later» en el automático: no insistir con esta
            self.win.cfg.save()

    # ---------------- descarga + validación + auxiliar
    def start(self, offer):
        from .core import app_dir
        from . import selfupdate
        if not getattr(sys, "frozen", False):
            QMessageBox.information(self.win, "Update", "Updating works in the packaged VFX Explorer (the .exe).")
            return
        root = app_dir()
        upd = selfupdate.update_dir(root)
        try:
            os.makedirs(upd, exist_ok=True)
            probe = os.path.join(upd, ".write_test")
            open(probe, "w").close()
            os.remove(probe)
        except OSError as ex:
            QMessageBox.warning(self.win, "Update", f"VFX Explorer's folder isn't writable:\n{ex}")
            return
        self.busy = True
        dlg = ProgressDialog(self.win, offer)
        self.progress.connect(lambda got, total: dlg.bar.setValue(int(1000 * got / max(1, total))))
        zip_path = os.path.join(upd, offer.name)
        stage = os.path.join(upd, "stage")

        def work():
            selfupdate.cleanup(root)
            os.makedirs(upd, exist_ok=True)
            selfupdate.download(offer, zip_path, progress=lambda g, t: self.progress.emit(g, t),
                                cancelled=lambda: dlg.cancelled)
            if dlg.cancelled:
                raise selfupdate.UpdateError("Cancelled")
            self._bridge.done.emit(lambda: dlg.label.setText("Checking the package…"), None)
            selfupdate.extract(zip_path, stage)
            os.remove(zip_path)
            return os.path.join(stage, selfupdate.PKG_ROOT, selfupdate.EXE)

        def done(exe, err):
            self.busy = False
            try:
                self.progress.disconnect()
            except Exception:
                pass
            if err is not None or dlg.cancelled:
                dlg.reject()
                selfupdate.cleanup(root)
                if not dlg.cancelled:
                    QMessageBox.warning(self.win, "Update", f"The update was cancelled. Nothing was changed.\n\n{err}")
                return
            dlg.label.setText("Restarting…")
            dlg.cancel_b.setEnabled(False)
            self._restart_into(exe, root, offer)
            dlg.accept()

        _run(self._bridge, work, done)
        dlg.exec()

    def _restart_into(self, exe, root, offer):
        """Guarda todo, lanza el auxiliar (el exe nuevo, en modo actualización) y cierra la app normalmente."""
        from .selfupdate import _launch
        try:
            self.win.save_soon() if hasattr(self.win, "save_soon") else None
            self.win.cfg.save()
        except Exception:
            pass
        token = uuid.uuid4().hex[:12]
        try:
            _launch(exe, ["--apply-update", "--target", root, "--pid", str(os.getpid()),
                          "--token", token, "--version", offer.version])
        except Exception as ex:
            QMessageBox.warning(self.win, "Update", f"Couldn't start the update:\n{ex}")
            return
        QTimer.singleShot(200, self.win.close)


def after_start(win):
    """En cada arranque: si venimos de una actualización, confirmarla y limpiar la descarga (más tarde)."""
    from .core import app_dir
    from . import selfupdate
    root = app_dir()
    if "--update-confirm" in sys.argv:
        i = sys.argv.index("--update-confirm")
        token = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
        selfupdate.confirm_started(root, token)
        win.status.setText(f"Updated to {VERSION}")
    st = selfupdate.read_state(root)
    if st.get("status") == "rolled_back":
        win.status.setText(f"The update to {st.get('version')} didn't start; the previous version was restored")
    if os.path.isdir(selfupdate.update_dir(root)):
        # la carpeta stage la está usando el auxiliar hasta que ve la confirmación: borrar después
        QTimer.singleShot(20000, lambda: threading.Thread(target=selfupdate.cleanup, args=(root,),
                                                          daemon=True).start())
