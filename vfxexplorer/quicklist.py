# -*- coding: utf-8 -*-
"""Acceso rápido estilo Windows 11: filas cómodas, divisor entre las carpetas de Windows y las fijadas,
pin a la derecha, y soltar carpetas encima para fijarlas."""

import os

from PySide6.QtCore import Qt, QSize, QRect, QRectF, Signal, QMimeData, QUrl
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QFontMetrics
from PySide6.QtWidgets import (QListWidget, QStyledItemDelegate, QAbstractItemView, QStyle, QToolButton,
                               QStyleOptionViewItem)

ROLE_PATH = Qt.UserRole
ROLE_SYS = Qt.UserRole + 1       # escritorio, descargas… (de Windows)
ROLE_SEP = Qt.UserRole + 2       # divisor
ROLE_HIDDEN = Qt.UserRole + 3    # oculto (se ve atenuado con el ojito prendido)
ROLE_WSPIN = Qt.UserRole + 5     # Workspace Pin (mostrado en Quick access, después de la línea)
TAB_MIME = "application/x-vfxexplorer-path"   # una pestaña arrastrada (no lleva URLs: nadie copia nada)


def dropped_paths(md, accept_files=True):
    """Rutas de un arrastre: archivos/carpetas, o la carpeta de una pestaña arrastrada."""
    if md.hasFormat(TAB_MIME):
        p = bytes(md.data(TAB_MIME)).decode("utf-8", "replace")
        return [os.path.normpath(p)] if p and os.path.isdir(p) else []
    if not md.hasUrls():
        return []
    return [os.path.normpath(u.toLocalFile()) for u in md.urls()
            if u.isLocalFile() and (accept_files or os.path.isdir(u.toLocalFile()))]


def tab_mime(path):
    md = QMimeData()
    md.setData(TAB_MIME, path.encode("utf-8"))
    md.setText(path)
    return md


ROLE_META = Qt.UserRole + 20     # Workspace Pin de File Explorer: {"status": clave, "pct": 0..100}

# estados de un Workspace Pin (nombres de ShotGrid / ftrack); (clave, nombre, color)
PIN_STATUSES = (
    ("not_started", "Not started", "#8a8f98"),
    ("waiting", "Waiting", "#a78bfa"),
    ("in_progress", "In progress", "#4cc2ff"),
    ("review", "Review", "#f5d90a"),
    ("retake", "Retake", "#ff6b6b"),
    ("on_hold", "On hold", "#5f6368"),
    ("approved", "Approved", "#3ecf8e"),
    ("delivered", "Delivered", "#2e9e6a"),
)
PIN_STATUS = {k: (n, c) for k, n, c in PIN_STATUSES}
PIN_PCTS = (0, 25, 50, 75, 100)

# Tasks de un pin: una por línea, «Nombre = SIGLA»; una línea vacía separa grupos en el menú
DEFAULT_PIN_TASKS = """Plate = PLATE
References = REF
Matchmove = MM
Roto = ROTO
Paint / Cleanup = PAINT

Model = MODEL
Retopo = RETOPO
Textures / Shaders = TEX
Rigging = RIG
Animation = ANIM
FX = FX
Lighting = LGT

DMP = DMP
Comp = COMP

Editorial / Conform = EDIT"""


def parse_pin_tasks(text):
    """[(nombre, sigla) | None (separador)]. Sin sigla, sale del nombre: «Lookdev» → LOOKD."""
    out, seen = [], set()
    for line in (text or DEFAULT_PIN_TASKS).splitlines():
        name, _, short = (x.strip() for x in line.partition("="))
        if not name:
            if out and out[-1] is not None:
                out.append(None)
            continue
        if name.lower() not in seen:
            seen.add(name.lower())
            out.append((name, (short or task_short(name))[:8]))
    while out and out[-1] is None:
        out.pop()
    return out


def task_short(name):
    return (name.split()[0] if name.split() else name)[:5].upper()


def _meta_font(font):
    f = QFont(font)
    f.setPointSizeF(max(6.5, f.pointSizeF() * 0.78))
    return f


def pin_meta_width(meta, font):
    """Lo que ocupan la task y el estado a la derecha (0 = nada): ahí termina el nombre."""
    fm = QFontMetrics(_meta_font(font))
    st = PIN_STATUS.get((meta or {}).get("status") or "")
    task = (meta or {}).get("task_short") or ""
    w = fm.horizontalAdvance(st[0]) + 12 if st else 0
    if task:
        w += fm.horizontalAdvance(task) + 10 + (5 if st else 0)
    return w + 6 if w else 0


def paint_pin_meta(p, rect, meta, right_pad=30, left=None):
    """Estado (pastilla a la derecha, antes del clavito) y % hecho (barrita finita abajo) de un pin.
    Devuelve el x donde empieza la pastilla (para no tapar el nombre) o None."""
    if not meta:
        return None
    st = PIN_STATUS.get(meta.get("status") or "")
    task = meta.get("task_short") or ""
    pct = meta.get("pct")
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    x0 = None
    color = QColor(st[1]) if st else QColor("#4cc2ff")
    font = _meta_font(p.font())
    if st:
        p.setFont(font)
        fm = p.fontMetrics()
        w = fm.horizontalAdvance(st[0]) + 12
        h = fm.height() + 2
        r = QRect(rect.right() - right_pad - w, rect.center().y() - h // 2 - 1, w, h)
        bg = QColor(color)
        bg.setAlpha(46)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(r, h / 2, h / 2)
        p.setPen(color)
        p.drawText(r, Qt.AlignCenter, st[0])
        x0 = r.left()
    if task:                                    # gris y con borde: el color es solo del estado
        p.setFont(font)
        fm = p.fontMetrics()
        w, h = fm.horizontalAdvance(task) + 10, fm.height() + 2
        end = x0 - 5 if x0 is not None else rect.right() - right_pad
        r = QRect(end - w, rect.center().y() - h // 2 - 1, w, h)
        p.setPen(QPen(QColor("#50545c"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(r).adjusted(.5, .5, -.5, -.5), 3, 3)
        p.setPen(QColor("#b4b8bf"))
        p.drawText(r, Qt.AlignCenter, task)
        x0 = r.left()
    if pct is not None:
        lx = (left if left is not None else rect.left() + 30)
        rx = rect.right() - right_pad
        y = rect.bottom() - 1
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2f3136"))
        p.drawRoundedRect(QRect(lx, y, max(1, rx - lx), 2), 1, 1)
        if pct > 0:
            p.setBrush(color)
            p.drawRoundedRect(QRect(lx, y, max(2, int((rx - lx) * min(100, pct) / 100)), 2), 1, 1)
    p.restore()
    return x0


class QuickDelegate(QStyledItemDelegate):
    def __init__(self, view, pin_icon, wspin_icon=None):
        super().__init__(view)
        self.view = view
        self.pin = pin_icon
        self.wspin = wspin_icon or pin_icon

    def sizeHint(self, option, index):
        if index.data(ROLE_SEP):
            return QSize(10, 13)
        return QSize(10, 30)

    def paint(self, p, option, index):
        if index.data(ROLE_SEP):
            p.save()
            hot = index.data(ROLE_WSPIN) and getattr(self.view, "_pins_hot", False)
            p.setPen(QPen(QColor("#4cc2ff" if hot else "#3a3a3a"), 2 if hot else 1))
            y = option.rect.center().y()
            p.drawLine(option.rect.left() + 10, y, option.rect.right() - 10, y)
            p.restore()
            return
        if index.data(ROLE_HIDDEN):
            p.save()
            p.setOpacity(0.4)
        meta = index.data(ROLE_META)
        full = QRect(option.rect)
        mw = pin_meta_width(meta, self.view.font())
        if mw:                                            # el nombre no pasa por debajo de las pastillas
            option = QStyleOptionViewItem(option)
            option.rect = option.rect.adjusted(0, 0, -(30 + mw), 0)
            super().paint(p, option, index)
        else:
            super().paint(p, option, index)
        if index.data(ROLE_HIDDEN):
            p.restore()
        if meta:
            paint_pin_meta(p, full, meta, right_pad=30, left=full.left() + 34)
        if index.data(ROLE_PATH) and not index.data(ROLE_SYS) and not index.data(ROLE_HIDDEN):
            r = full
            hover = option.state & QStyle.State_MouseOver
            p.save()
            p.setOpacity(1.0 if hover else 0.55)
            ws = index.data(ROLE_WSPIN) or getattr(self.view, "all_wspins", False)
            (self.wspin if ws else self.pin).paint(p, QRect(r.right() - 24, r.center().y() - 7, 14, 14))
            p.restore()


RIGHT_MIME = "application/x-vfxexplorer-rightdrag"   # arrastrado con el botón derecho: se duplica (no se mueve)


def is_right_drag(md):
    return md is not None and md.hasFormat(RIGHT_MIME)


class RightDragMixin:
    """Arrastrar con el botón derecho (entre Quick access y los Workspace Pins: duplica en vez de mover).
    Un clic derecho sin arrastrar sigue abriendo el menú."""

    def _rd_path(self, it):
        return None

    def _rd_press(self, ev):
        self._rd_start = None
        if ev.button() == Qt.RightButton:
            pos = ev.position().toPoint()
            it = self.itemAt(pos)
            if it is not None and self._rd_path(it):
                self._rd_start, self._rd_item = pos, it

    def _rd_move(self, ev):
        st = getattr(self, "_rd_start", None)
        if st is None or not (ev.buttons() & Qt.RightButton):
            return False
        from PySide6.QtWidgets import QApplication
        if (ev.position().toPoint() - st).manhattanLength() < QApplication.startDragDistance():
            return False
        self._rd_start = None
        p = self._rd_path(self._rd_item)
        if not p:
            return False
        from PySide6.QtGui import QDrag
        import time
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(p)])
        md.setData(RIGHT_MIME, b"1")
        d = QDrag(self)
        d.setMimeData(md)
        d.exec(Qt.CopyAction | Qt.LinkAction)
        self._rd_block = time.monotonic() + 0.8      # el menú que llega al soltar el botón, no
        return True

    def menu_ok(self):
        import time
        return time.monotonic() > getattr(self, "_rd_block", 0)


class QuickList(RightDragMixin, QListWidget):
    """Lista de acceso rápido. Se reordena arrastrando y acepta carpetas soltadas desde los árboles o el panel.
    En Quick access, la parte de los Workspace Pins (después de su línea) recibe carpetas y archivos para el
    workspace (dropped_pins)."""
    dropped = Signal(list)
    dropped_pins = Signal(list)

    def moveCursor(self, action, mods):
        """Home / End: al primer / último acceso. Si la selección está en los Workspace Pins, al primer / último
        pin. Saltea divisores, ocultos y textos de ayuda."""
        if action in (QAbstractItemView.MoveHome, QAbstractItemView.MoveEnd):
            rows = self._section_rows(self.currentRow())
            if rows:
                return self.model().index(rows[0] if action == QAbstractItemView.MoveHome else rows[-1], 0)
        return super().moveCursor(action, mods)

    def _section_rows(self, cur):
        n = self.count()
        pin = bool(self.item(cur).data(ROLE_WSPIN)) if 0 <= cur < n else None
        return [i for i in range(n)
                if not self.isRowHidden(i) and self.item(i).data(ROLE_PATH) and not self.item(i).data(ROLE_SEP)
                and self.item(i).flags() & Qt.ItemIsSelectable
                and (pin is None or bool(self.item(i).data(ROLE_WSPIN)) == pin)]

    def __init__(self, pin_icon, accept_files=False, wspin_icon=None, all_wspins=False):
        super().__init__()
        self.accept_files = accept_files            # Workspace Pins: también archivos
        self.all_wspins = all_wspins                # la lista entera son Workspace Pins (otro pin)
        self._pins_hot = False
        self._zone = None                           # mientras se arrastra encima: "quick" o "pins"
        self.setObjectName("quickList")
        self.setItemDelegate(QuickDelegate(self, pin_icon, wspin_icon))
        self.setIconSize(QSize(18, 18))
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDropIndicatorShown(False)             # la rayita la dibujamos nosotros (bien visible)
        self._iline = None
        self.setDefaultDropAction(Qt.MoveAction)
        self.setMouseTracking(True)
        self.setSpacing(0)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QListWidget::item{padding-left:6px;}")

    def _rd_path(self, it):
        return it.data(ROLE_PATH) if it is not None and not it.data(ROLE_SEP) else None

    def mimeData(self, items):
        """El arrastre normal (botón izquierdo) lleva también las rutas: así se puede soltar en la otra lista
        (Quick access ↔ Workspace Pins) y se mueve; dentro de la misma lista sigue reordenando."""
        md = super().mimeData(items)
        paths = [it.data(ROLE_PATH) for it in items if it is not None and it.data(ROLE_PATH)]
        if paths:
            md.setUrls([QUrl.fromLocalFile(p) for p in paths])
        return md

    def mousePressEvent(self, ev):
        self._rd_press(ev)
        it = self.itemAt(ev.position().toPoint())
        if it is not None and it.data(ROLE_PATH):
            self.last_path = it.data(ROLE_PATH)     # F2 sigue sabiendo cuál era aunque la lista se rearme
            self.set_dim(False)
        elif it is None and ev.button() == Qt.LeftButton:
            self.set_dim(True)                     # clic en el fondo: el marcado queda tenue (no se pierde)
            return
        super().mousePressEvent(ev)

    def set_dim(self, on):
        """Marcado tenue: el acceso de la carpeta actual se sigue viendo, pero sin el resaltado fuerte."""
        on = bool(on)
        if getattr(self, "_dim", False) == on:
            return
        self._dim = on
        base = "QListWidget::item{padding-left:6px;}"
        self.setStyleSheet(base + (" QListWidget::item:selected { background: rgba(255,255,255,0.07); "
                                   "color: #cfd3d8; }" if on else ""))

    def mouseMoveEvent(self, ev):
        if self._rd_move(ev):
            return
        super().mouseMoveEvent(ev)

    def _in_pins_zone(self, pos):
        """¿El mouse está sobre la parte de Workspace Pins (la línea y lo que sigue)?"""
        first = next((i for i in range(self.count()) if self.item(i).data(ROLE_WSPIN)), None)
        if first is None:
            return False
        it = self.itemAt(pos)
        if it is not None:
            return self.row(it) >= first
        return pos.y() >= self.visualItemRect(self.item(first)).top()

    def _over_sys(self, ev):
        """¿Sobre Desktop, Documents, Downloads…? Ahí no se meten accesos de otro lado (ni se reordenan)."""
        it = self.itemAt(ev.position().toPoint())
        return it is not None and bool(it.data(ROLE_SYS))

    def _external(self, ev):
        """(rutas, ¿va a Workspace Pins?)"""
        if ev.source() is self or self._over_sys(ev):
            return [], False
        zone = self._in_pins_zone(ev.position().toPoint())
        return dropped_paths(ev.mimeData(), self.accept_files or zone), zone

    def _hot(self, zone):
        """zone: None, "quick" o "pins" (True/False por compatibilidad)."""
        if zone is True:
            zone = "pins"
        elif zone is False:
            zone = None
        if zone != self._zone:
            self._zone = zone
            self._pins_hot = zone == "pins"
            self.viewport().update()

    def _zone_rect(self):
        vr = self.viewport().rect()
        first = next((i for i in range(self.count()) if self.item(i).data(ROLE_WSPIN)), None)
        if first is None:
            return vr
        top = self.visualItemRect(self.item(first)).top()
        if self._zone == "pins":
            return QRect(vr.left(), top, vr.width(), vr.bottom() - top + 1)
        return QRect(vr.left(), vr.top(), vr.width(), max(0, top - vr.top()))

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if self._iline is not None:
            p = QPainter(self.viewport())
            p.setPen(QPen(QColor("#4cc2ff"), 2))
            p.drawLine(8, self._iline, self.viewport().width() - 8, self._iline)
            p.end()
        if not self._zone:
            return
        # la zona donde va a caer lo que se arrastra, pintada de celeste muy suave (como en el árbol)
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        r = self._zone_rect().adjusted(3, 1, -3, -1)
        if r.height() > 4:
            p.setPen(QPen(QColor(76, 194, 255, 120), 1))
            p.setBrush(QColor(76, 194, 255, 26))
            p.drawRoundedRect(r, 6, 6)
        p.end()

    def dragEnterEvent(self, ev):
        if ev.source() is self:
            super().dragEnterEvent(ev)
            return
        paths, zone = self._external(ev)
        if paths:
            ev.setDropAction(Qt.LinkAction)
            ev.accept()
            self._hot("pins" if zone else "quick")
        else:
            ev.ignore()

    def _set_iline(self, y):
        if y != self._iline:
            self._iline = y
            self.viewport().update()

    def _iline_at(self, pos):
        """Reordenar: la rayita entre los accesos, donde va a caer."""
        it = self.itemAt(pos)
        if it is not None and not it.data(ROLE_SEP):
            r = self.visualItemRect(it)
            return r.top() if pos.y() < r.center().y() else r.bottom()
        rows = [self.item(i) for i in range(self.count()) if self.item(i).data(ROLE_PATH)]
        return self.visualItemRect(rows[-1]).bottom() if rows else None

    def dragMoveEvent(self, ev):
        if ev.source() is self:
            if self._over_sys(ev):
                self._set_iline(None)
                ev.ignore()
                return
            super().dragMoveEvent(ev)
            self._set_iline(self._iline_at(ev.position().toPoint()))
            return
        paths, zone = self._external(ev)
        if paths:
            ev.setDropAction(Qt.LinkAction)
            ev.accept()
            self._hot("pins" if zone else "quick")
        else:
            self._hot(None)
            ev.ignore()

    def dragLeaveEvent(self, ev):
        self._hot(False)
        self._set_iline(None)
        super().dragLeaveEvent(ev)

    def dropEvent(self, ev):
        self._hot(False)
        self._set_iline(None)
        if ev.source() is self:
            if self._over_sys(ev) or is_right_drag(ev.mimeData()):   # duplicar en la misma lista: nada
                ev.ignore()
                return
            super().dropEvent(ev)
            return
        paths, zone = self._external(ev)
        if paths:
            ev.setDropAction(Qt.LinkAction)
            ev.accept()
            # de otra lista de accesos: con el botón izquierdo se mueve; con el derecho, se duplica
            self.last_src = None if is_right_drag(ev.mimeData()) else ev.source()
            (self.dropped_pins if zone else self.dropped).emit(paths)
            self.last_src = None
        else:
            ev.ignore()


class DropTabButton(QToolButton):
    """Pestaña «WORKSPACE PINS»: se le pueden soltar carpetas o archivos aunque se esté viendo Quick access."""
    dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self._hot = False

    def _paths(self, ev):
        return dropped_paths(ev.mimeData(), True)

    def _set_hot(self, on):
        if on != self._hot:
            self._hot = on
            self.setProperty("hot", on)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragEnterEvent(self, ev):
        if self.isEnabled() and self._paths(ev):
            ev.setDropAction(Qt.LinkAction)
            ev.accept()
            self._set_hot(True)
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):
        if self.isEnabled() and self._paths(ev):
            ev.setDropAction(Qt.LinkAction)
            ev.accept()
        else:
            ev.ignore()

    def dragLeaveEvent(self, ev):
        self._set_hot(False)

    def dropEvent(self, ev):
        self._set_hot(False)
        paths = self._paths(ev)
        if paths:
            ev.setDropAction(Qt.LinkAction)
            ev.accept()
            self.dropped.emit(paths)
        else:
            ev.ignore()
