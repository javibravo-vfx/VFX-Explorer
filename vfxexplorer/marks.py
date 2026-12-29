# -*- coding: utf-8 -*-
"""Notes de archivos y carpetas: marcas cortas (Rendered, CBB, OK…) que se ponen con clic derecho.

La lista de palabras se guarda en la config y se edita desde el mismo menú; lo que tiene cada archivo, en la
librería. Los archivos no se tocan ni se renombran."""

from PySide6.QtCore import Qt, QRect, QRectF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPen
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QDialogButtonBox, QInputDialog, QAbstractItemView, QMessageBox, QLineEdit)

DEFAULT_NOTES = ("To render", "Rendered", "Re-render", "WIP", "For review", "Sent", "Fix", "CBB", "OK", "Final",
                 "Hold", "Old")


def note_list(cfg):
    v = cfg["file_notes"]
    return list(DEFAULT_NOTES if v is None else v)


def clean(name):
    return " ".join((name or "").split())[:24]


def ink(color):
    """Negro o blanco, lo que mejor se lea sobre ese color."""
    c = QColor(color)
    return "#111111" if c.red() * .299 + c.green() * .587 + c.blue() * .114 > 130 else "#ffffff"


def paint_pills(p, font, names, right, cy, left, h_pad=5, solid=None, back=None):
    """Pastillas de derecha a izquierda desde right, centradas en cy; las que no entran se resumen en «+N».
    Caladas y grises, como las tasks de los pins, salvo las de solid {nombre: color}. back = fondo, para ponerlas sobre una imagen.
    Devuelve dónde empieza la última."""
    f = QFont(font)
    f.setBold(True)
    fm = QFontMetrics(f)
    p.save()
    p.setFont(f)
    x, h, solid = right, fm.height() + 2, solid or {}
    for i, n in enumerate(names):
        w = fm.horizontalAdvance(n) + 2 * h_pad
        rest = len(names) - i - 1
        if x - w - (fm.horizontalAdvance(f"+{rest}") + 14 if rest else 0) < left:
            n = f"+{rest + 1}"
            w = fm.horizontalAdvance(n) + 2 * h_pad
            if x - w < left:
                break
            rest = -1
        r = QRect(x - w, cy - h // 2, w, h)
        if n in solid:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(solid[n]))
            p.drawRoundedRect(QRectF(r), 3, 3)
            p.setPen(QColor(ink(solid[n])))
        else:
            p.setPen(QPen(QColor("#50545c"), 1))
            p.setBrush(QColor(back) if back else Qt.NoBrush)
            p.drawRoundedRect(QRectF(r).adjusted(.5, .5, -.5, -.5), 3, 3)
            p.setPen(QColor("#b4b8bf"))
        p.drawText(r, Qt.AlignCenter, n)
        x -= w + 3
        if rest < 0:
            break
    p.restore()
    return x


def paint_pills_left(p, font, names, left, cy, right, h_pad=5):
    """Lo mismo de izquierda a derecha (miniaturas)."""
    f = QFont(font)
    f.setBold(True)
    fm = QFontMetrics(f)
    show = list(names)

    def width(v):
        return sum(fm.horizontalAdvance(n) + 2 * h_pad + 3 for n in v) - 3
    while show and left + width(show + ([f"+{len(names) - len(show)}"] if len(show) < len(names) else [])) > right:
        show.pop()
    if len(show) < len(names):
        show.append(f"+{len(names) - len(show)}")
    x = left + width(show)
    if x <= right:
        paint_pills(p, font, show[::-1], x, cy, left - 60, h_pad, back="#d9141414")


class NoteEditor(QDialog):
    """Agregar, renombrar, ordenar y borrar palabras de la lista."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.setWindowTitle("Edit notes")
        self.setMinimumSize(420, 460)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        hint = QLabel("Double click to rename. Drag to change the order.")
        hint.setStyleSheet("color:#9d9d9d;")
        lay.addWidget(hint)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.list.setSpacing(1)
        row = QHBoxLayout()
        row.addWidget(self.list, 1)
        col = QVBoxLayout()
        col.setSpacing(7)
        for text, fn in (("Add", self.add), ("Rename", self.rename), ("Delete", self.delete),
                         ("Reset list", self.reset)):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(lambda c=False, f=fn: f())
            if text == "Reset list":
                col.addStretch(1)
            col.addWidget(b)
        row.addLayout(col)
        lay.addLayout(row, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._fill(note_list(app.cfg))

    def _item(self, name, old=""):
        it = QListWidgetItem(name)
        it.setFlags((it.flags() | Qt.ItemIsEditable) & ~Qt.ItemIsDropEnabled)
        it.setData(Qt.UserRole, old)                 # cómo se llamaba: los archivos que la tienen la conservan
        self.list.addItem(it)
        return it

    def _fill(self, notes):
        self.list.clear()
        for n in notes:
            self._item(n, n)

    def add(self):
        it = self._item("New note")
        self.list.setCurrentItem(it)
        self.list.editItem(it)

    def rename(self):
        if self.list.currentItem():
            self.list.editItem(self.list.currentItem())

    def delete(self):
        it = self.list.currentItem()
        if it is None:
            return
        n = self.app.lib.note_count(it.data(Qt.UserRole)) if it.data(Qt.UserRole) else 0
        if n and self.app._ask("Delete note", f"«{it.text()}» is on {n} file(s) or folder(s). It will be removed from "
                               "them too; the files are not touched.",
                               [("Delete", QMessageBox.DestructiveRole), ("Cancel", QMessageBox.RejectRole)],
                               default="Delete") != "Delete":
            return
        self.list.takeItem(self.list.row(it))

    def reset(self):
        """Vuelven las de fábrica que falten; las propias quedan."""
        have = {self.list.item(i).text().lower() for i in range(self.list.count())}
        for n in DEFAULT_NOTES:
            if n.lower() not in have:
                self._item(n, n)

    def accept(self):
        self.list.setFocus()                             # cierra un nombre a medio escribir
        out, names, seen = [], [], set()
        for i in range(self.list.count()):
            it = self.list.item(i)
            name = clean(it.text())
            if name and name.lower() not in seen:
                seen.add(name.lower())
                out.append(name)
                names.append((it.data(Qt.UserRole), name))
        lib, before = self.app.lib, note_list(self.app.cfg)
        kept = {o for o, _ in names if o}
        moved = [(o, n) for o, n in names if o and o != n]
        for o, _ in moved:                               # en dos pasos: así se pueden intercambiar dos nombres
            lib.rename_note(o, "\0" + o)
        for o, n in moved:
            lib.rename_note("\0" + o, n)
        for o in before:
            if o not in kept:
                lib.rename_note(o, "")
        self.app.cfg["file_notes"] = None if out == list(DEFAULT_NOTES) else out
        self.app.cfg.save()
        super().accept()


def fill_menu(app, menu, targets):
    """Submenú Notes: tilda / destilda en todo lo elegido."""
    nm = menu.addMenu("Notes")
    lib = app.lib
    have = [lib.notes(k) for k, _ in targets]
    names = note_list(app.cfg)
    names += [n for n in dict.fromkeys(x for h in have for x in h) if n not in names]     # puestas y ya no en la lista

    def put(name, on):
        lib.set_note(targets, name, on)
        app._lib_changed()
    for n in names:
        every = bool(have) and all(n in h for h in have)
        a = nm.addAction(n.replace("&", "&&"), lambda n=n, on=not every: put(n, on))
        a.setCheckable(True)
        a.setChecked(every)
    nm.addSeparator()

    def new():
        name, ok = QInputDialog.getText(app, "New note", "Note:", QLineEdit.Normal, "")
        name = clean(name)
        if not ok or not name:
            return
        cur = note_list(app.cfg)
        same = next((n for n in cur if n.lower() == name.lower()), None)
        if same is None:
            app.cfg["file_notes"] = cur + [name]
            app.cfg.save()
        put(same or name, True)

    def edit():
        if NoteEditor(app).exec():
            app._lib_changed()
    nm.addAction("New note…", new)
    nm.addAction("Edit notes…", edit)
    nm.addSeparator()
    nm.addAction("Remove all", lambda: put(None, False)).setEnabled(any(have))
