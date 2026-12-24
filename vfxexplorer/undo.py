# -*- coding: utf-8 -*-
"""Ctrl+Z: deshacer renombrar, mover, copiar y carpeta nueva.

El historial vive en memoria (se vacía al cerrar). Deshacer nunca pisa nada: si en el lugar original ya hay otra
cosa, ese archivo queda donde está y se avisa. Las copias que se modificaron después de copiarlas no se borran."""

import os

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QMessageBox

from . import fileops
from . import APP_NAME
from .core import IS_WIN, norm_key, same_path

LIMIT = 50


class UndoStack:
    def __init__(self):
        self.items = []

    def push(self, kind, label, **data):
        self.items.append(dict(kind=kind, label=label, **data))
        del self.items[:-LIMIT]

    def top(self):
        return self.items[-1] if self.items else None

    def pop(self):
        return self.items.pop() if self.items else None


def split_created(created):
    """(copias que siguen iguales, copias que se tocaron después o ya no están)."""
    same, changed = [], []
    for path, size, mtime in created:
        try:
            st = os.stat(path)
        except OSError:
            continue                                  # ya no está: nada que deshacer
        (same if st.st_size == size and abs(st.st_mtime - mtime) <= 2 else changed).append(path)
    return same, changed


def remove_empty(dirs):
    for d in sorted(dirs, key=len, reverse=True):
        try:
            os.rmdir(d)                               # solo si quedó vacía
        except OSError:
            pass


class UndoCopyWorker(QThread):
    done = Signal(int, int, list)                     # borrados, conservados (modificados), errores

    def __init__(self, created, dirs):
        super().__init__()
        self.created, self.dirs = created, dirs

    def run(self):
        try:
            same, changed = split_created(self.created)
            net = [p for p in same if fileops.is_network_path(p)]
            local = [p for p in same if not fileops.is_network_path(p)]
            errors = fileops.delete_permanently(net) + (fileops.trash(local) if local else [])
            remove_empty(self.dirs)
            self.done.emit(sum(not os.path.lexists(p) for p in same), len(changed), errors)
        except Exception as ex:
            self.done.emit(0, 0, [str(ex)])


class UndoMixin:
    """Para MainWindow. self.undo_stack se crea en __init__."""

    def push_undo(self, kind, label, **data):
        self.undo_stack.push(kind, label, **data)

    def undo_label(self):
        r = self.undo_stack.top()
        return "" if r is None else (r["label"] if r["kind"] != "delete" else "delete")

    def add_undo_action(self, m, icon=None):
        lab = self.undo_label()
        if lab:
            text = f"Undo {lab}\tCtrl+Z".replace("&", "&&")
            m.addAction(icon, text, self.op_undo) if icon is not None else m.addAction(text, self.op_undo)

    def op_undo(self):
        if self.op_worker is not None:
            self.status.setText("Wait for the current operation to finish")
            return
        r = self.undo_stack.pop()
        if r is None:
            self.status.setText("Nothing to undo")
            return
        getattr(self, "_undo_" + r["kind"])(r)

    # ---------------- renombrar / cambiar extensión
    def _undo_rename(self, r):
        back = [(b, a) for a, b in r["pairs"]]
        try:
            fileops.apply_renames(back)
        except Exception as ex:
            QMessageBox.warning(self, APP_NAME, f"Could not undo {r['label']}:\n{ex}")
            return
        self._undo_lib(r)
        if r.get("folder"):                           # los paneles que estaban adentro la siguen
            new, old = back[0]
            for pane in self.panes:
                cur = pane.current_dir() or ""
                if cur and (same_path(cur, new) or norm_key(cur).startswith(norm_key(new).rstrip("\\/") + os.sep)):
                    pane.navigate(old + cur[len(new):])
            for t in (self.minitree, self.winbonsai):
                if t._items.get(t._key(new)) is not None:
                    t.remove(new)
        parent = os.path.dirname(back[0][1])
        for p in self.all_panes:
            if same_path(p.current_dir() or "", parent):
                p.expect_changes(parent, added=[os.path.basename(a) for _, a in back],
                                 gone=[os.path.basename(b) for b, _ in back])
                if p is self.active and r.get("name"):
                    p.pending_select = r["name"]
        self.refresh_dirs({os.path.dirname(a) for _, a in back})
        self.status.setText(f"Undone: {r['label']}")

    def _undo_lib(self, r, only=None):
        """Color, tags, rating y colecciones vuelven al nombre / lugar original."""
        for new_key, old_key, ref in r.get("lib") or ():
            if only is None or old_key in only:
                try:
                    self.lib.path_moved(new_key, old_key, ref)
                except Exception:
                    pass
        self.colors.invalidate()
        self.save_soon()

    # ---------------- carpeta nueva
    def _undo_newfolder(self, r):
        try:
            os.rmdir(r["path"])
        except OSError:
            self.status.setText("Not undone: the new folder is no longer empty, or it was renamed or deleted")
            return
        self.refresh_dirs({os.path.dirname(r["path"])})
        self.status.setText(f"Undone: {r['label']}")

    # ---------------- borrar: Windows lo restaura desde la papelera
    def _undo_delete(self, r):
        if r.get("permanent"):
            QMessageBox.information(self, "Undo", f"{r['label']} was deleted permanently: it can't be undone.\n\n"
                                    "Press Ctrl+Z again to undo what was done before that.")
            return
        ans = self._ask("Undo", f"{r['label']} is in the Recycle Bin: restore it from there "
                        "(right click › Restore).\n\nPress Ctrl+Z again to undo what was done before that.",
                        [("Open Recycle Bin", QMessageBox.AcceptRole), ("Close", QMessageBox.RejectRole)],
                        default="Open Recycle Bin")
        if ans == "Open Recycle Bin" and IS_WIN:
            import subprocess
            subprocess.Popen(["explorer.exe", "shell:RecycleBinFolder"])

    # ---------------- copiar: se borran las copias
    def _undo_copy(self, r):
        n = len(r["created"])
        if not n and r.get("replaced"):
            QMessageBox.information(self, "Undo", f"The {r['label']} only replaced files that already existed: they "
                                    "can't be restored.\n\nPress Ctrl+Z again to undo what was done before that.")
            return
        net = fileops.is_network_path(r["created"][0][0]) if n else False
        text = (f"Undo {r['label']}?\n\n{n} copied file(s) will be " +
                ("deleted. ⚠ It's on a network drive: they are deleted PERMANENTLY." if net
                 else "sent to the Recycle Bin.") + "\nCopies modified since then are kept.")
        if r.get("replaced"):
            text += f"\n\n{r['replaced']} file(s) that were replaced can't be restored."
        if self._ask("Undo copy", text, [("Undo", QMessageBox.AcceptRole), ("Cancel", QMessageBox.RejectRole)],
                     default="Undo") != "Undo":
            self.undo_stack.items.append(r)
            return
        w = UndoCopyWorker(r["created"], r["dirs"])
        self.op_worker = self._op_last = w
        self.status.setText("Undoing…")

        def fin(removed, kept, errors):
            self.op_worker = None
            dirs = {os.path.dirname(p) for p, _, _ in r["created"]} | {os.path.dirname(d) for d in r["dirs"]}
            self.refresh_dirs({d for d in dirs if d not in r["dirs"]} | {r["dest"]})
            self.status.setText(f"Undone: {r['label']}" + (f" · {kept} modified file(s) kept" if kept else ""))
            if errors:
                QMessageBox.warning(self, APP_NAME, "\n".join(errors[:10]))
        w.done.connect(fin)
        w.start()

    # ---------------- mover: vuelve cada cosa a su lugar
    def _undo_move(self, r):
        for d in r["gone_dirs"]:
            try:
                os.makedirs(d, exist_ok=True)
            except OSError:
                pass
        back = {d: s for s, d in reversed(r["moves"])}
        w = fileops.FileOpWorker("move", list(back), r["dest"], False, back, threads=self.cfg["copy_threads"])

        def fin(ok, errors, cancelled):
            left = [d for d in back if os.path.lexists(d) and d not in w.moved]
            remove_empty(r["dirs"])
            old = {norm_key(back[d]) for d in w.moved}
            self._undo_lib(r, {k for _, k, _ in r.get("lib") or ()} if not left else old)
            dirs = {r["dest"]} | {os.path.dirname(s) for s in back.values()}
            for p in self.all_panes:
                p.expect_changes(r["dest"], gone=[os.path.basename(d) for d in w.moved
                                                  if same_path(os.path.dirname(d), r["dest"])])
            self.refresh_dirs(dirs)
            if left:                                  # lo que no volvió se puede reintentar
                self.push_undo("move", r["label"], moves=[(back[d], d) for d in left], dirs=r["dirs"], gone_dirs=[],
                               dest=r["dest"], lib=r.get("lib"))
            self.status.setText(f"Undone: {r['label']}" if not left else
                                f"Undo: {len(back) - len(left)} moved back, {len(left)} left where they are")
            if left and not cancelled:
                QMessageBox.warning(self, APP_NAME, f"{len(left)} item(s) were not moved back because something with "
                                    "that name is already there, or they could not be moved:\n\n" +
                                    "\n".join([os.path.basename(x) for x in left[:8]] + errors[:8]))
        self._run_transfer(w, "Moving back", os.path.dirname(next(iter(back.values()), "")), fin)
