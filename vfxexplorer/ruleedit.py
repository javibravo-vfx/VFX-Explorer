# -*- coding: utf-8 -*-
"""Editor de reglas de color (Name rules y Color filters) con dos modos: visual (filas con dropdown y
color picker) y texto (el formato de siempre). Los dos editan lo mismo y se guarda como texto."""

from PySide6.QtCore import Qt, QEvent, QRectF, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from .startup_boost import MONO_CSS
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QToolButton, QLabel, QComboBox, QCheckBox,
                               QPlainTextEdit, QStackedWidget, QScrollArea, QPushButton, QColorDialog, QMenu,
                               QButtonGroup, QFrame, QSizePolicy)

FILTER_PRESETS = [
    ("Executables", "*.exe;*.msi;*.bat;*.cmd"),
    ("Archives", "*.zip;*.rar;*.7z"),
    ("Nuke scripts", "*.nk;*.gizmo"),
    ("Houdini scenes", "*.hip;*.hipnc;*.hiplc"),
    ("3ds Max scenes", "*.max"),
    ("Blender scenes", "*.blend"),
    ("Maya scenes", "*.ma;*.mb"),
    ("Video", "*.mov;*.mp4;*.mxf;*.avi"),
    ("EXR / HDR", "*.exr;*.hdr"),
    ("Images", "*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.dpx"),
    ("Audio", "*.wav;*.mp3;*.aif;*.aiff"),
    ("Caches", "*.abc;*.vdb;*.bgeo;*.bgeo.sc;*.usd;*.usdc"),
    ("Documents", "*.pdf;*.docx;*.xlsx;*.txt"),
    ("First versions", "*_v001*"),
    ("Input folders", "_input"),
]

NAME_PRESETS = [
    ("3D", "3D"), ("2D", "2D"), ("Comp", "comp"), ("Plates", "plates"), ("Renders", "renders"),
    ("Footage", "footage"), ("Source", "source"), ("Audio", "audio"), ("References", "ref*"),
    ("Publish", "*_publish"), ("Review", "*_review"), ("Projects", "*_projects"), ("Input", "_input"),
    ("Cache", "cache"), ("Textures", "textures"),
]

FILTER_HEADER = ("# Color filters: pattern = text color   (or  = text color, background color)\n"
                 "# Several patterns with ;  ·  dir: only folders  ·  case-insensitive, * and ? allowed\n")
NAME_HEADER = "# pattern = color   (case-insensitive; * and ? allowed)\n"


def _valid(c):
    return bool(c) and c.startswith("#") and QColor(c).isValid()


def parse_rows(text, filters):
    """Texto → filas [{on, pat, dirs, fg, bg}]. Las reglas comentadas con # quedan como filas apagadas."""
    rows = []
    for line in (text or "").splitlines():
        line = line.strip()
        on = True
        if line.startswith("#"):
            on = False
            line = line.lstrip("#").strip()
        if not line or "=" not in line:
            continue
        pat, col = line.rsplit("=", 1)
        pat = pat.strip()
        cols = [c.strip() for c in col.split(",")]
        fg = cols[0] if cols and _valid(cols[0]) else ""
        bg = cols[1] if filters and len(cols) > 1 and _valid(cols[1]) else ""
        if not pat or not (fg or bg) or (not filters and len(cols) > 1):
            continue
        dirs = False
        if filters and pat.lower().startswith("dir:"):
            dirs, pat = True, pat[4:].strip()
        rows.append({"on": on, "pat": pat, "dirs": dirs, "fg": QColor(fg).name() if fg else "",
                     "bg": QColor(bg).name() if bg else ""})
    return rows


def rows_to_text(rows, filters):
    out = [FILTER_HEADER if filters else NAME_HEADER]
    for r in rows:
        pat = (r.get("pat") or "").strip()
        if not pat or not (r.get("fg") or r.get("bg")):
            continue
        if filters:
            cols = r.get("fg") or "#e6e6e6"
            if r.get("bg"):
                cols += ", " + r["bg"]
            line = ("dir:" if r.get("dirs") else "") + pat + " = " + cols
        else:
            line = pat + " = " + (r.get("fg") or r.get("bg"))
        out.append(("" if r.get("on", True) else "# ") + line + "\n")
    return "".join(out)


def grip_pixmap(color="#8b9099"):
    """Asa para arrastrar: 2 columnas × 3 puntos redondos."""
    pm = QPixmap(12 * 2, 18 * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    for x in (3.5, 8.5):
        for y in (4, 9, 14):
            p.drawEllipse(QRectF(x - 1.6, y - 1.6, 3.2, 3.2))
    p.end()
    return pm


def swatch_icon(color, w=18, h=18):
    pm = QPixmap(w * 2, h * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(1, 1, w - 2, h - 2)
    if color:
        p.setPen(QPen(QColor("#5f6368"), 1))
        p.setBrush(QColor(color))
        p.drawRoundedRect(r, 3, 3)
    else:                                         # sin color: recuadro vacío con una diagonal
        p.setPen(QPen(QColor("#5f6368"), 1, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 3, 3)
        p.setPen(QPen(QColor("#5f6368"), 1))
        p.drawLine(r.bottomLeft(), r.topRight())
    p.end()
    return QIcon(pm)


class _Row(QFrame):
    changed = Signal()

    def __init__(self, editor, row, filters):
        super().__init__()
        self.editor = editor
        self.filters = filters
        self.fg = row.get("fg") or ""
        self.bg = row.get("bg") or ""
        self.setObjectName("ruleRow")
        self.setStyleSheet("#ruleRow{border-bottom:1px solid #2c2d31;}")
        h = QHBoxLayout(self)
        h.setContentsMargins(4, 2, 4, 2)
        h.setSpacing(8)
        self.handle = QLabel()
        self.handle.setPixmap(grip_pixmap())
        self.handle.setToolTip("Drag to change the order (the first rule that matches wins)")
        self.handle.setCursor(Qt.SizeAllCursor)
        self.handle.setFixedWidth(16)
        self.handle.installEventFilter(editor)
        h.addWidget(self.handle)
        self.on = QCheckBox()
        self.on.setToolTip("On / off (off = the rule stays as a # comment)")
        self.on.setChecked(bool(row.get("on", True)))
        h.addWidget(self.on)
        self.pat = QComboBox()
        self.pat.setEditable(True)
        self.pat.setInsertPolicy(QComboBox.NoInsert)
        self.pat.setMinimumContentsLength(14)
        self.pat.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._presets = FILTER_PRESETS if filters else NAME_PRESETS
        for label, pat in self._presets:
            self.pat.addItem(f"{label}   ·   {pat}" if label.lower() != pat.lower() else pat, pat)
        self.pat.setCurrentIndex(-1)
        self.pat.setEditText(row.get("pat") or "")
        self.pat.lineEdit().setPlaceholderText("*.ext;*.ext  or a folder name" if filters else "Folder name or pattern")
        self.pat.activated.connect(self._preset)
        self.pat.editTextChanged.connect(lambda *_: self._changed())
        h.addWidget(self.pat, 1)
        if filters:
            self.dirs = QCheckBox("Folders")
            self.dirs.setToolTip("Only folders (dir:)")
            self.dirs.setChecked(bool(row.get("dirs")))
            self.dirs.toggled.connect(self._changed)
            h.addWidget(self.dirs)
        self.b_fg = QToolButton()
        self.b_fg.setAutoRaise(True)
        self.b_fg.setIconSize(swatch_size())
        self.b_fg.setToolTip("Text color" if filters else "Folder color")
        self.b_fg.clicked.connect(lambda: self._pick("fg"))
        h.addWidget(self.b_fg)
        if filters:
            self.b_bg = QToolButton()
            self.b_bg.setAutoRaise(True)
            self.b_bg.setIconSize(swatch_size())
            self.b_bg.setToolTip("Background (optional)")
            self.b_bg.clicked.connect(self._bg_menu)
            h.addWidget(self.b_bg)
        x = QToolButton()
        x.setText("✕")
        x.setAutoRaise(True)
        x.setToolTip("Remove this rule")
        x.clicked.connect(lambda: editor.remove_row(self))
        h.addWidget(x)
        self.on.toggled.connect(self._changed)
        self._paint()

    def _preset(self, i):
        pat = self.pat.itemData(i)
        if pat:
            self.pat.setEditText(pat)
            if self.filters and pat == "_input":
                self.dirs.setChecked(True)

    def _pick(self, which):
        cur = getattr(self, which) or ("#e6e6e6" if which == "fg" else "#3a3f47")
        c = QColorDialog.getColor(QColor(cur), self, "Text color" if which == "fg" else "Background color")
        if c.isValid():
            setattr(self, which, c.name())
            self._changed()

    def _bg_menu(self):
        m = QMenu(self)
        m.addAction("Pick a color…", lambda: self._pick("bg"))
        n = m.addAction("No background", lambda: (setattr(self, "bg", ""), self._changed()))
        n.setEnabled(bool(self.bg))
        m.exec(self.b_bg.mapToGlobal(self.b_bg.rect().bottomLeft()))

    def _changed(self, *_):
        self._paint()
        self.editor.mark_dirty()

    def _paint(self):
        self.b_fg.setIcon(swatch_icon(self.fg))
        if self.filters:
            self.b_bg.setIcon(swatch_icon(self.bg))
        fg = self.fg if self.on.isChecked() else "#6f747a"
        bg = self.bg if (self.filters and self.bg and self.on.isChecked()) else ""
        # el QLineEdit de adentro sin el padding/borde global (si no, el texto queda cortado)
        self.pat.lineEdit().setStyleSheet("QLineEdit{background:transparent; border:none; padding:0; margin:0;"
                                          + (f"color:{fg};" if fg else "") + "}")
        self.pat.setStyleSheet("QComboBox{" + (f"color:{fg};" if fg else "") + (f"background:{bg};" if bg else "") + "}")

    def value(self):
        return {"on": self.on.isChecked(), "pat": self.pat.currentText().strip(),
                "dirs": self.filters and self.dirs.isChecked(), "fg": self.fg, "bg": self.bg}


def swatch_size():
    from PySide6.QtCore import QSize
    return QSize(18, 18)


class RuleEditor(QWidget):
    """Name rules (filters=False) o Color filters (filters=True). text() devuelve siempre el texto a guardar."""

    def __init__(self, text, defaults, filters, mode="visual", text_font=None):
        super().__init__()
        self.filters = filters
        self.defaults = defaults
        self._text = text or ""
        self._dirty = False
        self._drag = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(0)
        self.grp = QButtonGroup(self)
        self.b_vis, self.b_txt = QToolButton(), QToolButton()
        for i, (b, t) in enumerate(((self.b_vis, "Visual"), (self.b_txt, "Text"))):
            b.setText(t)
            b.setCheckable(True)
            b.setStyleSheet("QToolButton{padding:2px 12px; border:1px solid #44464b; color:#9aa0a6;}"
                            "QToolButton:checked{background:#3a3f47; color:#ffffff;}")
            self.grp.addButton(b, i)
            top.addWidget(b)
        top.addSpacing(12)
        tip = QLabel("First rule that matches wins · drag the dots to reorder" if filters
                     else "Drag the dots to reorder · manual color always wins")
        tip.setStyleSheet("color:#80868b; font-size:8pt;")
        top.addWidget(tip)
        top.addStretch(1)
        v.addLayout(top)
        self.stack = QStackedWidget()
        # visual
        vis = QWidget()
        vl = QVBoxLayout(vis)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea{border:1px solid #3a3b3f; background:#1b1c1f;}")
        self.box = QWidget()
        self.box.setStyleSheet("background:#1b1c1f;")
        self.rows_l = QVBoxLayout(self.box)
        self.rows_l.setContentsMargins(0, 0, 0, 0)
        self.rows_l.setSpacing(0)
        self.rows_l.addStretch(1)
        self.scroll.setWidget(self.box)
        vl.addWidget(self.scroll, 1)
        self.add_b = QPushButton("＋ Add rule")
        self.add_b.clicked.connect(self._add)
        self._vis_bar = QHBoxLayout()
        self._vis_bar.addWidget(self.add_b)
        vl.addLayout(self._vis_bar)
        self.stack.addWidget(vis)
        # texto
        self.edit = QPlainTextEdit()
        if text_font is not None:
            self.edit.setFont(text_font)
        else:
            self.edit.setStyleSheet(MONO_CSS + " font-size:9pt;")
        self.stack.addWidget(self.edit)
        v.addWidget(self.stack, 1)
        bot = QHBoxLayout()
        rb = QPushButton("Restore default " + ("filters" if filters else "rules"))
        rb.clicked.connect(self.restore)
        self._vis_bar.addWidget(rb)
        self._vis_bar.addStretch(1)
        self.rb_txt = QPushButton(rb.text())
        self.rb_txt.clicked.connect(self.restore)
        bot.addWidget(self.rb_txt)
        bot.addStretch(1)
        v.addLayout(bot)
        self.grp.idClicked.connect(lambda i: self.set_mode("text" if i else "visual"))
        self.mode = None
        self.set_mode(mode if mode in ("visual", "text") else "visual")

    # ---------------- modos
    def set_mode(self, mode):
        if mode == self.mode:
            return
        if mode == "text":
            self.edit.setPlainText(self.text())
        else:
            if self.mode == "text":
                self._text = self.edit.toPlainText()
            self._load_rows(parse_rows(self._text, self.filters))
        self.mode = mode
        self._dirty = False
        self.stack.setCurrentIndex(1 if mode == "text" else 0)
        self.rb_txt.setVisible(mode == "text")
        (self.b_txt if mode == "text" else self.b_vis).setChecked(True)

    def text(self):
        if self.mode == "text":
            return self.edit.toPlainText()
        if self._dirty:                           # sin tocar nada en el visual: el texto tal cual (con comentarios)
            self._text = rows_to_text(self.rows(), self.filters)
            self._dirty = False
        return self._text

    def restore(self):
        self._text = self.defaults
        if self.mode == "text":
            self.edit.setPlainText(self.defaults)
        else:
            self._load_rows(parse_rows(self.defaults, self.filters))
            self._dirty = False

    def mark_dirty(self):
        self._dirty = True

    # ---------------- filas
    def rows(self):
        return [w.value() for w in self._row_widgets()]

    def _row_widgets(self):
        out = []
        for i in range(self.rows_l.count()):
            w = self.rows_l.itemAt(i).widget()
            if isinstance(w, _Row):
                out.append(w)
        return out

    def _load_rows(self, rows):
        for w in self._row_widgets():
            self.rows_l.removeWidget(w)
            w.deleteLater()
        for r in rows:
            self.rows_l.insertWidget(self.rows_l.count() - 1, _Row(self, r, self.filters))

    def _add(self):
        w = _Row(self, {"on": True, "pat": "", "fg": "#4cc2ff", "bg": ""}, self.filters)
        self.rows_l.insertWidget(self.rows_l.count() - 1, w)
        self.mark_dirty()
        w.pat.setFocus()
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: self.scroll.ensureWidgetVisible(w))

    def remove_row(self, w):
        self.rows_l.removeWidget(w)
        w.deleteLater()
        self.mark_dirty()

    # ---------------- arrastrar ⋮⋮ para ordenar
    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
            self._drag = obj.parent()
            return True
        if t == QEvent.MouseMove and self._drag is not None:
            y = self.box.mapFromGlobal(ev.globalPosition().toPoint()).y()
            rows = self._row_widgets()
            cur = rows.index(self._drag)
            target = len(rows) - 1
            for i, w in enumerate(rows):
                if y < w.geometry().center().y():
                    target = i
                    break
            if target != cur:
                self.rows_l.removeWidget(self._drag)
                self.rows_l.insertWidget(target, self._drag)
                self.mark_dirty()
            return True
        if t == QEvent.MouseButtonRelease and self._drag is not None:
            self._drag = None
            return True
        return super().eventFilter(obj, ev)
