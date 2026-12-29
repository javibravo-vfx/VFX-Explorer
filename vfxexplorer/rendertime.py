# -*- coding: utf-8 -*-
"""Show render time: cuánto tardó una secuencia y el promedio por cuadro. Se calcula solo al pedirlo.

Si los EXR traen el tiempo de cada cuadro en el header (Blender, por ejemplo), sale de ahí. Si no, de las fechas:
cada cuadro tardó lo que pasó desde que se guardó el anterior."""

import os
import re
import struct
import time

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QDialog, QVBoxLayout, QGridLayout, QLabel, QDialogButtonBox, QApplication


def fmt_dur(s):
    """8.4 s · 3 min 05 s · 2 h 14 min · 1 d 03 h"""
    if s < 59.95:
        return f"{s:.2f} s" if s < 1 else f"{s:.1f} s"
    s = int(round(s))
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s"
    m = int(round(s / 60))
    if m < 1440:
        return f"{m // 60} h {m % 60:02d} min"
    h = int(round(s / 3600))
    return f"{h // 24} d {h % 24:02d} h"


def parse_dur(v):
    """«00:01:12.5», «01:12.50», «1h 2m 3s» → segundos. Un número suelto no dice la unidad: None."""
    v = str(v).strip().lower()
    m = re.fullmatch(r"(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)", v)
    if m:
        return int(m[1] or 0) * 3600 + int(m[2]) * 60 + float(m[3])
    m = re.fullmatch(r"(?:(\d+)\s*h\w*)?\s*(?:(\d+)\s*m(?:in\w*)?)?\s*(?:(\d+(?:\.\d+)?)\s*s\w*)?", v)
    if m and any(m.groups()):
        return int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + float(m[3] or 0)
    return None


def exr_render_time(path):
    """Segundos que tardó el cuadro según el header del EXR, o None. Lee solo el principio del archivo."""
    try:
        with open(path, "rb") as f:
            b = f.read(65536)
    except OSError:
        return None
    if b[:4] != b"\x76\x2f\x31\x01":
        return None
    i = 8
    try:
        while b[i] != 0:
            j = b.index(b"\0", i)
            k = b.index(b"\0", j + 1)
            size = struct.unpack_from("<i", b, k + 1)[0]
            name, typ, a = b[i:j].decode("latin-1"), b[j + 1:k], k + 5
            if size < 0 or a + size > len(b):
                return None
            if typ == b"string" and re.sub(r"[^a-z]", "", name.lower()).endswith("rendertime"):
                return parse_dur(b[a:a + size].decode("utf-8", "replace").strip("\0"))
            i = a + size
    except (IndexError, ValueError, struct.error):
        pass
    return None


def median(v):
    v = sorted(v)
    n = len(v)
    return (v[n // 2] + v[(n - 1) // 2]) / 2 if n else 0.0


def analyze(times, header=None):
    """times = {frame: fecha de guardado}; header = {frame: segundos} si los archivos lo dicen."""
    n = len(times)
    out = {"n": n, "source": "header" if header else "dates", "total": None, "avg": None, "pauses": 0, "paused": 0.0,
           "slow": None, "fast": None, "farm": False, "copied": False,
           "start": min(times.values()), "end": max(times.values())}
    seq = sorted(times.items(), key=lambda x: (x[1], x[0]))          # en el orden en que se guardaron
    steps = [b[0] - a[0] for a, b in zip(seq, seq[1:])]
    if len(steps) >= 4:                                                # varias máquinas: terminan salteados
        out["farm"] = sum(s == max(set(steps), key=steps.count) for s in steps) < len(steps) * .8
    if header:
        out["total"] = sum(header.values())
        out["avg"] = out["total"] / len(header)
        per = dict(header)
    else:
        if n < 2:
            return out
        gaps = {b[0]: b[1] - a[1] for a, b in zip(seq, seq[1:])}
        med = median(gaps.values())
        out["copied"] = (out["end"] - out["start"]) / (n - 1) < .1
        limit = max(10 * med, med + 120)                               # se cortó y siguió después, o se rehízo un cuadro
        per = {f: g for f, g in gaps.items() if g <= limit}
        out["pauses"], out["paused"] = len(gaps) - len(per), sum(g for g in gaps.values() if g > limit)
        # el primero (y el primero después de cada pausa) no dice cuándo empezó: cuenta como uno típico
        out["total"] = sum(per.values()) + med * (n - len(per))
        out["avg"] = out["total"] / n
    if len(per) >= 2 and (header or not out["farm"]):
        out["slow"] = max(per.items(), key=lambda x: x[1])
        out["fast"] = min(per.items(), key=lambda x: x[1])
    return out


class RenderTimeWorker(QThread):
    done = Signal(object, str)

    def __init__(self, folder, frames, files):
        super().__init__()
        self.folder, self.want = folder, dict(zip(files, frames))
        self.stop = False

    def run(self):
        try:
            times, paths = {}, {}
            with os.scandir(self.folder) as it:                       # una sola lectura de la carpeta, también en el NAS
                for d in it:
                    if self.stop:
                        return
                    f = self.want.get(d.name)
                    if f is not None:
                        times[f], paths[f] = d.stat().st_mtime, d.path
            if not times:
                raise OSError("The files are no longer there")
            header, frames = {}, sorted(paths)
            if paths[frames[0]].lower().endswith(".exr") and exr_render_time(paths[frames[0]]) is not None:
                for f in frames:
                    if self.stop:
                        return
                    s = exr_render_time(paths[f])
                    if s is not None:
                        header[f] = s
            self.done.emit(analyze(times, header if len(header) == len(times) else None), "")
        except Exception as ex:
            self.done.emit(None, str(ex))


def rows(r):
    """[(título, valor)] y las notas, para la ventana y para copiar."""
    def when(t):
        return time.strftime("%d/%m/%Y %H:%M", time.localtime(t))
    out, notes = [], []
    out.append(("Frames", str(r["n"])))
    if r["slow"]:
        out.append(("Slowest", f"{fmt_dur(r['slow'][1])}   ·   frame {r['slow'][0]}"))
        out.append(("Fastest", f"{fmt_dur(r['fast'][1])}   ·   frame {r['fast'][0]}"))
    out.append(("First saved", when(r["start"])))
    out.append(("Last saved", when(r["end"])))
    if r["pauses"]:
        out.append(("Not counted", f"{fmt_dur(r['paused'])} in {r['pauses']} pause{'s' if r['pauses'] > 1 else ''}"))
    if r["source"] == "header":
        notes.append("From the render time stored in each EXR.")
        if r["farm"]:
            notes.append("Frames were not saved in order: with several machines this is the sum of all of them.")
    else:
        notes.append("Estimated from the dates of the files: each frame took the time since the previous one was saved.")
        if r["farm"]:
            notes.append("Frames were not saved in order, probably several machines: the average is real time per frame, "
                         "not what each machine took.")
    if r["copied"]:
        notes.append("⚠ The dates are almost identical: they look like the dates of a copy, not of the render.")
    return out, notes


_closing = []                    # hilos de ventanas cerradas antes de terminar: no se sueltan mientras corren


class RenderTimeDialog(QDialog):
    def __init__(self, parent, e):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Render time")
        self.setMinimumWidth(460)
        self.e = e
        self.text = ""
        self.lay = QVBoxLayout(self)
        self.lay.setSpacing(12)
        name = QLabel(e.name)
        name.setTextFormat(Qt.PlainText)
        name.setWordWrap(True)
        name.setStyleSheet("color:#9d9d9d;")
        self.lay.addWidget(name)
        self.head = QLabel("Reading…")
        self.lay.addWidget(self.head)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(22)
        self.grid.setVerticalSpacing(6)
        self.grid.setColumnStretch(1, 1)
        self.lay.addLayout(self.grid)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color:#8a8f98;")
        self.note.hide()
        self.lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        self.copy = bb.addButton("Copy", QDialogButtonBox.ActionRole)
        self.copy.setEnabled(False)
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.text))
        bb.rejected.connect(self.reject)
        self.lay.addWidget(bb)
        _closing[:] = [w for w in _closing if not w.isFinished()]
        self.w = RenderTimeWorker(e.dirpath, e.frames, e.files)
        self.w.done.connect(self._show)
        self.w.start()

    def _show(self, r, err):
        if err or not r or r["total"] is None:
            self.head.setText(err or "At least two frames are needed to calculate it.")
            return
        self.head.setText(
            f"<table cellspacing='0'><tr><td style='color:#9d9d9d; padding-right:34px;'>Total</td>"
            f"<td style='color:#9d9d9d;'>Average per frame</td></tr>"
            f"<tr><td style='font-size:19pt; font-weight:600; padding-right:34px;'>{fmt_dur(r['total'])}</td>"
            f"<td style='font-size:19pt; font-weight:600; color:#4cc2ff;'>{fmt_dur(r['avg'])}</td></tr></table>")
        lines, notes = rows(r)
        for i, (k, v) in enumerate(lines):
            a, b = QLabel(k), QLabel(v)
            a.setStyleSheet("color:#9d9d9d;")
            b.setTextInteractionFlags(Qt.TextSelectableByMouse)
            for x in (a, b):
                x.setFixedHeight(self.fontMetrics().height() + 4)
            self.grid.addWidget(a, i, 0)
            self.grid.addWidget(b, i, 1)
        self.note.setText("\n".join(notes))
        self.note.show()
        self.text = "\n".join([self.e.name, f"Total: {fmt_dur(r['total'])}", f"Average per frame: {fmt_dur(r['avg'])}"] +
                              [f"{k}: {v}" for k, v in lines] + notes)
        self.copy.setEnabled(True)
        self.lay.activate()                                           # las notas ocupan más de una línea
        w = max(self.width(), self.minimumWidth())
        self.resize(w, max(self.lay.totalHeightForWidth(w), self.lay.totalMinimumSize().height()))

    def done(self, code):
        if self.w.isRunning():
            self.w.stop = True
            self.w.done.disconnect(self._show)
            _closing.append(self.w)                                   # un NAS colgado no traba la ventana al cerrar
        super().done(code)
