# -*- coding: utf-8 -*-
"""Para mandar a revisión: MP4 desde una secuencia y contact sheet (hoja con miniaturas).

Los frames se decodifican con los mismos colores que se ven en la app (ACES, chromaticities, sRGB…) y se pasan
crudos a FFmpeg. El archivo se escribe con un nombre temporal y toma el final recién cuando está completo."""

import math
import os
import re
import subprocess
import tempfile
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PySide6.QtCore import Qt, QThread, Signal, QRect, QTimer
from PySide6.QtGui import QImage, QPainter, QColor, QFont, QFontMetrics, QImageReader
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QHBoxLayout, QLabel, QComboBox, QSpinBox, QCheckBox,
                               QLineEdit, QPushButton, QDialogButtonBox, QFileDialog, QMessageBox, QProgressDialog)

from . import imaging
from .core import VIDEO_EXTS, compress_ranges, human_size
from .imaging import NO_WINDOW

FPS = ("23.976", "24", "25", "29.97", "30", "48", "50", "60")
FPS_RATE = {"23.976": "24000/1001", "29.97": "30000/1001"}
SIZES = (("Original", 0), ("2K  (2048)", 2048), ("HD  (1920)", 1920), ("1280", 1280), ("960", 960))
QUALITY = (("High", 17, 24), ("Medium", 21, 12), ("Small file", 27, 5))        # nombre, crf/cq, Mbps en HD
MAX_SIDE = 8192


# ----------------------------------------------------------------------------
# Un frame, listo para exportar
# ----------------------------------------------------------------------------

def frame_image(path, settings, maxdim):
    """QImage RGB del frame completo (display window), sin transparencia (sobre negro) y achicado a maxdim."""
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    maxdim = maxdim or MAX_SIDE
    if ext in imaging.HEIF_EXTS:
        return _on_black(imaging.heif_image(path, maxdim))
    if ext in imaging.QT_FAST:
        r = QImageReader(path)
        r.setAutoTransform(True)
        sz = r.size()
        if sz.isValid() and max(sz.width(), sz.height()) > maxdim:
            r.setScaledSize(sz.scaled(maxdim, maxdim, Qt.KeepAspectRatio))
        return _on_black(r.read())
    if ext in imaging.OIIO_EXTS and imaging.HAS_OIIO:
        return oiio_frame(path, settings, maxdim)
    return QImage()


def _on_black(img):
    if img.isNull():
        return img
    if img.hasAlphaChannel():
        bg = QImage(img.size(), QImage.Format_RGB888)
        bg.fill(Qt.black)
        p = QPainter(bg)
        p.drawImage(0, 0, img)
        p.end()
        return bg
    return img.convertToFormat(QImage.Format_RGB888)


def oiio_frame(path, settings, maxdim):
    from .media_process import isolated, call, decode_path
    path = decode_path(path)
    if isolated(path):
        r = call(__name__, "oiio_frame_raw", (path, settings, maxdim), storage=path)
        return QImage(r[2], r[0], r[1], r[0] * 3, QImage.Format_RGB888).copy() if r else QImage()
    inp = imaging.oiio_open(path, whole=True)
    if not inp:
        return QImage()
    try:
        spec = inp.spec()
        names = list(spec.channelnames)
        idx = imaging.pick_channels(names)[:3]
        cb, ce = min(idx), max(idx) + 1
        chroma = spec.getattribute("chromaticities")
        is_float = imaging._is_float(spec.format)
        cs_attr = (spec.get_string_attribute("oiio:ColorSpace") or "").lower()
        x, y = spec.x - spec.full_x, spec.y - spec.full_y
        fw, fh = spec.full_width or spec.width, spec.full_height or spec.height
        a = inp.read_image(0, 0, cb, ce, "float")
    finally:
        inp.close()
    if a is None:
        return QImage()
    a = np.asarray(a)
    if a.ndim == 2:
        a = a[..., None]
    a = a[..., [i - cb for i in idx]]
    cs = imaging._oiio_cs(path, settings, chroma, is_float, cs_attr)
    if a.shape[2] < 3:
        a = np.repeat(a[..., :1], 3, axis=2)
        cs = "lin709" if cs in ("acescg", "aces") else cs
    img = imaging.to_qimage(a, None, cs, premult=False, maxdim=1 << 30)
    if (x, y, img.width(), img.height()) != (0, 0, fw, fh):      # data window ≠ display window (autocrop, overscan)
        full = QImage(fw, fh, QImage.Format_RGB888)
        full.fill(Qt.black)
        p = QPainter(full)
        p.drawImage(x, y, img)
        p.end()
        img = full
    if max(img.width(), img.height()) > maxdim:
        img = img.scaled(maxdim, maxdim, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return img


def oiio_frame_raw(path, settings, maxdim):
    """Lo mismo para el proceso aparte de los archivos de red: (ancho, alto, RGB) o None (QImage no viaja)."""
    img = oiio_frame(path, settings, maxdim)
    return None if img.isNull() else (img.width(), img.height(), raw_rgb(img.convertToFormat(QImage.Format_RGB888)))


def fit(img, w, h):
    """img centrada en w×h sobre negro, sin deformar."""
    if img.width() == w and img.height() == h:
        return img.convertToFormat(QImage.Format_RGB888)
    out = QImage(w, h, QImage.Format_RGB888)
    out.fill(Qt.black)
    s = img.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    p = QPainter(out)
    p.drawImage((w - s.width()) // 2, (h - s.height()) // 2, s)
    p.end()
    return out


def raw_rgb(img):
    w, h, bpl = img.width(), img.height(), img.bytesPerLine()
    a = np.frombuffer(img.constBits(), np.uint8)[:bpl * h].reshape(h, bpl)
    return a[:, :w * 3].tobytes()


def burn_in(img, name, frame, missing=False):
    h = max(20, round(img.height() * .034))
    f = QFont("Segoe UI")
    f.setPixelSize(max(11, round(h * .62)))
    p = QPainter(img)
    p.fillRect(0, img.height() - h, img.width(), h, QColor(0, 0, 0, 165))
    p.setFont(f)
    pad = round(h * .45)
    fw = QFontMetrics(f).horizontalAdvance(frame) + pad
    p.setPen(QColor("#ff6b6b" if missing else "#e6e6e6"))
    p.drawText(QRect(0, img.height() - h, img.width() - pad, h), Qt.AlignRight | Qt.AlignVCenter, frame)
    p.setPen(QColor("#c9ccd1"))
    p.drawText(QRect(pad, img.height() - h, img.width() - 2 * pad - fw, h), Qt.AlignLeft | Qt.AlignVCenter,
               QFontMetrics(f).elidedText(name, Qt.ElideMiddle, img.width() - 2 * pad - fw))
    p.end()
    return img


# ----------------------------------------------------------------------------
# FFmpeg
# ----------------------------------------------------------------------------

_ENCODER = {}


def _enc_args(enc, q, w, h):
    _, crf, mbps = QUALITY[q]
    rate = max(1.0, mbps * (w * h) / (1920 * 1080))
    kb = f"{int(rate * 1000)}k"
    if enc == "libx264":
        return ["-preset", "medium", "-crf", str(crf)]
    if enc == "h264_nvenc":
        return ["-preset", "p5", "-rc", "vbr", "-cq", str(crf + 2), "-b:v", "0"]
    if enc == "mpeg4":
        return ["-q:v", str((2, 4, 7)[q])]
    return ["-b:v", kb]


def pick_encoder(ffmpeg, w, h):
    """El primer codificador H.264 que funciona de verdad en esta PC a ese tamaño (placa, Windows, OpenH264)."""
    k = (ffmpeg, w, h)
    if k not in _ENCODER:
        _ENCODER[k] = None
        for enc in ("libx264", "h264_nvenc", "h264_qsv", "h264_amf", "h264_mf", "libopenh264", "mpeg4"):
            try:
                r = subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", f"color=gray:s={w}x{h}:r=24", "-frames:v",
                                    "3", "-pix_fmt", "yuv420p", "-c:v", enc, *_enc_args(enc, 1, w, h), "-f", "null", "-"],
                                   capture_output=True, stdin=subprocess.DEVNULL, timeout=25, creationflags=NO_WINDOW)
            except Exception:
                continue
            if r.returncode == 0:
                _ENCODER[k] = enc
                break
    return _ENCODER[k]


def even(n):
    return max(2, int(n) // 2 * 2)


class _Job(QThread):
    progress = Signal(int, int, str)
    done = Signal(str, str)                 # archivo creado ("" si no), error ("" = bien o cancelado)

    def __init__(self, out):
        super().__init__()
        self.out = out
        self.cancelled = False
        self.note = ""

    def run(self):
        folder, name = os.path.split(self.out)
        tmp = os.path.join(folder, f"~vfxcopy_{uuid.uuid4().hex[:12]}.tmp" + os.path.splitext(name)[1])
        err = ""
        try:
            self.work(tmp)
            if self.cancelled:
                raise InterruptedError()
            os.replace(tmp, self.out)
        except InterruptedError:
            err = " "
        except Exception as ex:
            err = str(ex) or type(ex).__name__
        if err:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
        self.done.emit("" if err else self.out, err.strip())


class Mp4Job(_Job):
    """frames = [(número, ruta o None si falta)]. Un frame que falta (o no se puede leer) repite el anterior y,
    con el texto prendido, lo dice en rojo."""

    def __init__(self, out, frames, settings, ffmpeg, fps="24", size=0, quality=1, label="", threads=4):
        super().__init__(out)
        self.frames, self.settings, self.ffmpeg = frames, settings, ffmpeg
        self.fps, self.size, self.quality, self.label, self.threads = fps, size, quality, label, threads
        self.bad = []
        self.encoder = ""

    def _read(self, path):
        if self.cancelled or not path:
            return None
        try:
            img = frame_image(path, self.settings, self.size)
            return None if img is None or img.isNull() else img
        except Exception:
            return None

    def work(self, tmp):
        first = None
        for _, p in self.frames:                    # el tamaño sale del primer frame que se puede leer
            first = self._read(p)
            if first is not None or self.cancelled:
                break
        if self.cancelled:
            return
        if first is None:
            raise RuntimeError("None of the frames could be read")
        w, h = even(first.width()), even(first.height())
        self.encoder = enc = pick_encoder(self.ffmpeg, w, h)
        if not enc:
            raise RuntimeError(f"FFmpeg could not create a {w}×{h} video on this PC. Try a smaller size.")
        rate = FPS_RATE.get(self.fps, self.fps)
        cmd = [self.ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", rate,
               "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,"
               "format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv",
               "-c:v", enc, *_enc_args(enc, self.quality, w, h), "-colorspace", "bt709", "-color_primaries", "bt709",
               "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart", "-f", "mp4", tmp]
        n = len(self.frames)
        with tempfile.TemporaryFile() as log:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log,
                                    creationflags=NO_WINDOW)
            try:
                with ThreadPoolExecutor(max(1, self.threads), "mp4") as pool:
                    queue, it, last = deque(), iter(self.frames), fit(first, w, h)
                    for i in range(n):
                        while len(queue) < self.threads * 2:         # pocos frames en memoria a la vez
                            nx = next(it, None)
                            if nx is None:
                                break
                            queue.append((nx, pool.submit(self._read, nx[1])))
                        (num, path), fut = queue.popleft()
                        img = fut.result()
                        if self.cancelled:
                            for _, f in queue:
                                f.cancel()
                            break
                        missing = img is None
                        if missing:
                            self.bad.append(num)
                        else:
                            last = fit(img, w, h)
                        out = last
                        if self.label:
                            out = burn_in(QImage(last), self.label, f"{num}  MISSING" if missing else str(num), missing)
                        try:
                            proc.stdin.write(raw_rgb(out))
                        except OSError:
                            break                                    # FFmpeg se cerró: el motivo está en el log
                        self.progress.emit(i + 1, n, str(num))
                try:
                    proc.stdin.close()
                except OSError:
                    pass
                if self.cancelled:
                    proc.kill()
                proc.wait(120)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(10)
            if proc.returncode and not self.cancelled:
                log.seek(0)
                raise RuntimeError("FFmpeg: " + (log.read().decode("utf-8", "replace").strip()[-600:] or "failed"))
        if self.bad:
            self.note = f"missing or unreadable: {compress_ranges(sorted(self.bad))}"


class SheetJob(_Job):
    """cells = [(texto, función que devuelve la QImage)]."""

    def __init__(self, out, cells, title, cols=6, cell=480, labels=True, threads=4):
        super().__init__(out)
        self.cells, self.title, self.cols, self.cell, self.labels = cells, title, cols, cell, labels
        self.threads = threads

    def _get(self, c):
        if self.cancelled:
            return None
        try:
            img = c[1](self.cell)
            r = None if img is None or img.isNull() else img
        except Exception:
            r = None
        self._n += 1
        self.progress.emit(self._n, len(self.cells), c[0])
        return r

    def work(self, tmp):
        self._n = 0
        with ThreadPoolExecutor(max(1, self.threads), "sheet") as pool:
            imgs = list(pool.map(self._get, self.cells))
        if self.cancelled:
            return
        if not any(imgs):
            raise RuntimeError("None of the images could be read")
        sheet = draw_sheet(imgs, [c[0] for c in self.cells] if self.labels else None, self.title, self.cols, self.cell)
        if sheet.isNull():
            raise RuntimeError("The sheet is too big: use fewer images or a smaller size")
        jpg = tmp.lower().endswith((".jpg", ".jpeg"))
        if not sheet.save(tmp, "JPG" if jpg else "PNG", 92 if jpg else -1):
            raise RuntimeError("The sheet could not be saved")


def draw_sheet(imgs, labels, title, cols, cell):
    n = len(imgs)
    cols = max(1, min(cols, n))
    rows = (n + cols - 1) // cols
    ratios = sorted(i.height() / i.width() for i in imgs if i is not None)
    ch = max(16, round(cell * min(1.0, ratios[len(ratios) // 2])))        # alto de celda: la proporción más común
    gap = max(6, cell // 40)
    f = QFont("Segoe UI")
    f.setPixelSize(max(12, cell // 20))
    lh = round(f.pixelSize() * 1.9) if labels else 0
    ft = QFont("Segoe UI")
    ft.setPixelSize(max(15, cell // 16))
    th = round(ft.pixelSize() * 2) if title else 0
    W, H = cols * cell + (cols + 1) * gap, th + rows * (ch + lh) + (rows + 1) * gap
    if W > 30000 or H > 30000 or W * H > 400_000_000:
        return QImage()
    out = QImage(W, H, QImage.Format_RGB888)
    out.fill(QColor("#191919"))
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    if title:
        p.setFont(ft)
        p.setPen(QColor("#e6e6e6"))
        p.drawText(QRect(gap, gap // 2, W - 2 * gap, th), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(ft).elidedText(title, Qt.ElideMiddle, W - 2 * gap))
    p.setFont(f)
    fm = QFontMetrics(f)
    for i, img in enumerate(imgs):
        x, y = gap + (i % cols) * (cell + gap), th + gap + (i // cols) * (ch + lh + gap)
        p.fillRect(x, y, cell, ch, QColor("#0f0f0f"))
        if img is not None:
            s = img.scaled(cell, ch, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawImage(x + (cell - s.width()) // 2, y + (ch - s.height()) // 2, s)
        else:
            p.setPen(QColor("#ff6b6b"))
            p.drawText(QRect(x, y, cell, ch), Qt.AlignCenter, "could not be read")
        if labels:
            p.setPen(QColor("#b8bcc2"))
            p.drawText(QRect(x, y + ch, cell, lh), Qt.AlignHCenter | Qt.AlignVCenter,
                       fm.elidedText(labels[i], Qt.ElideMiddle, cell - 8))
    p.end()
    return out


# ----------------------------------------------------------------------------
# Qué se exporta
# ----------------------------------------------------------------------------

def exportable(e):
    ext = (e.ext or "").lower().lstrip(".")
    return e.kind in ("file", "seq") and (ext in imaging.QT_FAST or ext in imaging.HEIF_EXTS or
                                         (ext in imaging.OIIO_EXTS and imaging.HAS_OIIO) or
                                         (e.kind == "file" and "." + ext in VIDEO_EXTS))


def seq_frames(e, first=None, last=None):
    """[(frame, ruta | None)] de first a last, con los que faltan (según el paso de la secuencia)."""
    have = {f: os.path.join(e.dirpath, n) for f, n in zip(e.frames, e.files)}
    fr = sorted(have)
    step = math.gcd(*(y - x for x, y in zip(fr, fr[1:]))) if len(fr) > 1 else 1
    # 1001, 1011, 1021… es una secuencia cada 10 frames, no una con 9 de cada 10 perdidos
    gone = {f for f in (e.missing or ()) if (f - fr[0]) % step == 0}
    a, b = e.first if first is None else first, e.last if last is None else last
    return [(f, have.get(f)) for f in sorted(set(have) | gone) if a <= f <= b]


def spread(items, n):
    """n elementos repartidos parejo, siempre con el primero y el último."""
    if n >= len(items):
        return list(items)
    if n <= 1:
        return [items[len(items) // 2]]
    return [items[round(i * (len(items) - 1) / (n - 1))] for i in range(n)]


def base_name(e):
    n = e.head if e.kind == "seq" else os.path.splitext(e.name)[0]
    return (n or "sequence").strip(" ._-") or "sequence"


def free_path(folder, stem, ext):
    p, n = os.path.join(folder, stem + ext), 2
    while os.path.exists(p):
        p = os.path.join(folder, f"{stem} ({n}){ext}")
        n += 1
    return p


def sheet_cells(ents, count, settings):
    """Un ítem: count cuadros repartidos. Varios: uno por ítem."""
    ff, fp = settings["ffmpeg"], settings["ffprobe"]

    def still(path):
        return lambda m: frame_image(path, settings, m)

    def video(path, at):
        return lambda m: imaging.video_thumb(path, ff, m, at=at)

    if len(ents) == 1:
        e = ents[0]
        if e.kind == "seq":
            return [(str(f), still(p)) for f, p in spread([x for x in seq_frames(e) if x[1]], count)]
        if e.ext in VIDEO_EXTS:
            dur = imaging.video_duration(e.path, fp)
            ts = [dur * (i + .5) / count for i in range(count)] if dur else [None]
            return [(f"{int(t // 60)}:{t % 60:04.1f}" if t is not None else e.name, video(e.path, t)) for t in ts]
    out = []
    for e in ents:
        if e.kind == "seq":
            out.append((e.name, still(os.path.join(e.dirpath, e.files[len(e.files) // 2]))))
        elif e.ext in VIDEO_EXTS:
            out.append((e.name, lambda m, e=e: imaging.video_thumb(
                e.path, ff, m, at=(imaging.video_duration(e.path, fp) or 0) / 2)))
        else:
            out.append((e.name, still(e.path)))
    return out


# ----------------------------------------------------------------------------
# Ventanas
# ----------------------------------------------------------------------------

class _ExportDialog(QDialog):
    def __init__(self, app, title, what, out, filt):
        super().__init__(app)
        self.app = app
        self.filt = filt
        self.setWindowTitle(title)
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        lab = QLabel(what)
        lab.setWordWrap(True)
        lab.setTextFormat(Qt.PlainText)
        lay.addWidget(lab)
        self.form = QFormLayout()
        self.form.setVerticalSpacing(9)
        lay.addLayout(self.form)
        self.out = QLineEdit(out)
        b = QPushButton("Browse…")
        b.setAutoDefault(False)
        b.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.out, 1)
        row.addWidget(b)
        self._out_row = row
        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.bb.button(QDialogButtonBox.Ok).setText("Create")
        self.bb.accepted.connect(self._ok)
        self.bb.rejected.connect(self.reject)

    def finish(self):
        self.form.addRow("Save as:", self._out_row)
        self.layout().addWidget(self.bb)

    def _browse(self):
        p, _ = QFileDialog.getSaveFileName(self, self.windowTitle(), self.out.text(), self.filt,
                                           options=QFileDialog.DontConfirmOverwrite)
        if p:
            self.out.setText(os.path.normpath(p))

    def _ok(self):
        p = self.out.text().strip().strip('"')
        exts = re.findall(r"\*(\.\w+)", self.filt)
        if p and os.path.splitext(p)[1].lower() not in exts:
            p += exts[0]
        if not p or not os.path.isdir(os.path.dirname(p)):
            QMessageBox.warning(self, self.windowTitle(), "Choose a folder that exists.")
            return
        if os.path.exists(p) and self.app._ask("Existing file", f"{os.path.basename(p)} already exists.",
                                               [("Replace", QMessageBox.DestructiveRole),
                                                ("Cancel", QMessageBox.RejectRole)], default="Cancel") != "Replace":
            return
        self.out.setText(p)
        self.accept()


def _combo(items, cur):
    c = QComboBox()
    for i, it in enumerate(items):
        c.addItem(it, i)
    c.setCurrentIndex(max(0, min(len(items) - 1, int(cur))))
    return c


class Mp4Dialog(_ExportDialog):
    def __init__(self, app, e):
        o = dict(app.cfg["export_opts"] or {})
        n = len(e.frames)
        what = f"{e.name}\n{e.first}-{e.last} · {n} frames" + (f" · {len(e.missing)} missing" if e.missing else "")
        super().__init__(app, "Create MP4", what, free_path(e.dirpath, base_name(e), ".mp4"), "MP4 video (*.mp4)")
        self.fps = QComboBox()
        self.fps.addItems(FPS)
        self.fps.setCurrentText(str(o.get("fps") or f"{float(app.cfg['viewer_fps'] or 24):g}"))
        self.form.addRow("Frame rate:", self.fps)
        self.a, self.b = QSpinBox(), QSpinBox()
        for s, v in ((self.a, e.first), (self.b, e.last)):
            s.setRange(e.first, e.last)
            s.setValue(v)
        r = QHBoxLayout()
        r.setSpacing(10)
        r.addWidget(self.a)
        r.addWidget(QLabel("to"))
        r.addWidget(self.b)
        r.addStretch(1)
        self.form.addRow("Frames:", r)
        self.size = _combo([x[0] for x in SIZES], o.get("size", 2))
        self.form.addRow("Longest side:", self.size)
        self.q = _combo([x[0] for x in QUALITY], o.get("quality", 0))
        self.form.addRow("Quality:", self.q)
        self.burn = QCheckBox("Show the name and the frame number at the bottom")
        self.burn.setChecked(bool(o.get("burn", True)))
        self.form.addRow("", self.burn)
        self.finish()

    def options(self):
        return {"fps": self.fps.currentText(), "size": self.size.currentData(), "quality": self.q.currentData(),
                "burn": self.burn.isChecked()}


class SheetDialog(_ExportDialog):
    def __init__(self, app, ents):
        o = dict(app.cfg["export_opts"] or {})
        e = ents[0]
        self.one = len(ents) == 1
        what = e.name if self.one else f"{len(ents)} items, one image each"
        stem = base_name(e) if self.one else os.path.basename(e.dirpath.rstrip("\\/")) or "folder"
        super().__init__(app, "Contact sheet", what, free_path(e.dirpath, stem + "_contact", ".jpg"),
                         "JPG image (*.jpg);;PNG image (*.png)")
        top = len(e.frames) if e.kind == "seq" else 200
        self.count = QSpinBox()
        self.count.setRange(1, max(1, min(400, top)))
        self.count.setValue(min(int(o.get("count", 24)), top))
        if self.one:
            self.form.addRow("Images:", self.count)
        self.cols = QSpinBox()
        self.cols.setRange(1, 20)
        self.cols.setValue(int(o.get("cols", 6)))
        self.form.addRow("Columns:", self.cols)
        self.cell = QComboBox()
        for name, v in (("Small  (320)", 320), ("Medium  (480)", 480), ("Large  (720)", 720), ("Very large  (1080)", 1080)):
            self.cell.addItem(name, v)
        self.cell.setCurrentIndex(max(0, self.cell.findData(o.get("cell", 480))))
        self.form.addRow("Size of each:", self.cell)
        self.lab = QCheckBox("Title and the frame number or name under each image")
        self.lab.setChecked(bool(o.get("labels", True)))
        self.form.addRow("", self.lab)
        self.finish()

    def options(self):
        d = {"cols": self.cols.value(), "cell": self.cell.currentData(), "labels": self.lab.isChecked()}
        if self.one:
            d["count"] = self.count.value()
        return d


def _start(app, job, title):
    dlg = QProgressDialog("Preparing…", "Cancel", 0, 0, app)
    dlg.setWindowTitle(title)
    dlg.setMinimumDuration(0)
    dlg.setAutoClose(False)
    dlg.setAutoReset(False)
    app.op_worker = app._op_last = job
    QTimer.singleShot(250, lambda: dlg.show() if app.op_worker is job and not job.cancelled else None)

    def prog(i, n, what):
        if job.cancelled or app.op_worker is not job:
            return
        dlg.setMaximum(n)
        dlg.setValue(i)
        dlg.setLabelText(f"{os.path.basename(job.out)}\n{i} of {n}  ·  {what}")

    def fin(out, err):
        dlg.close()
        dlg.deleteLater()
        app.op_worker = None
        if err:
            QMessageBox.warning(app, title, err)
            return
        if not out:
            app.status.setText(f"{title} — cancelled")
            return
        folder, name = os.path.split(out)
        for p in app.all_panes:
            p.expect_changes(folder, added=[name])
            if p is app.active and p.isVisible() and os.path.normcase(p.current_dir() or "") == os.path.normcase(folder):
                p.pending_select = name
        app.refresh_dirs({folder})
        try:
            size = f" · {human_size(os.path.getsize(out))}"
        except OSError:
            size = ""
        app.status.setText(f"Created {name}{size}" + (f" · {job.note}" if job.note else ""))
    job.progress.connect(prog)
    job.done.connect(fin)
    dlg.canceled.connect(lambda: setattr(job, "cancelled", True))
    job.start()


def _ready(app):
    if app.op_worker is not None:
        QMessageBox.information(app, "VFX Explorer", "Another operation is already running.")
        return False
    return True


def create_mp4(app, e):
    if not _ready(app):
        return
    st = dict(app.thumbs.settings)
    if not st["ffmpeg"]:
        QMessageBox.warning(app, "Create MP4", "FFmpeg was not found (Settings › General).")
        return
    d = Mp4Dialog(app, e)
    if not d.exec():
        return
    o = d.options()
    app.cfg["export_opts"] = {**(app.cfg["export_opts"] or {}), **o}
    app.cfg.save()
    a, b = sorted((d.a.value(), d.b.value()))
    _start(app, Mp4Job(d.out.text(), seq_frames(e, a, b), st, st["ffmpeg"], o["fps"], SIZES[o["size"]][1], o["quality"],
                       e.name if o["burn"] else "", threads=max(2, min(8, (os.cpu_count() or 4) // 2))), "Create MP4")


def create_sheet(app, ents):
    if not _ready(app):
        return
    d = SheetDialog(app, ents)
    if not d.exec():
        return
    o = d.options()
    app.cfg["export_opts"] = {**(app.cfg["export_opts"] or {}), **o}
    app.cfg.save()
    e = ents[0]
    title = "" if not o["labels"] else (
        (f"{e.name}   {e.first}-{e.last}" if e.kind == "seq" else e.name) if len(ents) == 1
        else os.path.basename(e.dirpath.rstrip("\\/")))
    st = dict(app.thumbs.settings)
    job = SheetJob(d.out.text(), [], title, o["cols"], o["cell"], o["labels"], threads=4)
    work = job.work

    def prepare(tmp):                      # la duración de los videos se lee en el hilo, no en la ventana
        job.cells = sheet_cells(ents, o.get("count", 24), st)
        work(tmp)
    job.work = prepare
    _start(app, job, "Contact sheet")


def fill_menu(app, m, pane, ents):
    ok = [e for e in ents if exportable(e)]
    if not ok or len(ok) != len(ents):
        return
    seq = len(ok) == 1 and ok[0].kind == "seq"
    if len(ok) == 1 and not seq and ok[0].ext not in VIDEO_EXTS:
        return                             # una sola imagen: no hay nada que armar
    sm = m.addMenu("Create for review")
    if seq:
        sm.addAction("MP4 video…", lambda: create_mp4(app, ok[0]))
    sm.addAction("Contact sheet…", lambda: create_sheet(app, ok))
