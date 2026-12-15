# -*- coding: utf-8 -*-
"""Barra de pipeline: Proyecto → Sequence / Episode → Shot → Departamento (3D, Comp, DMP…) → Task.
Se puede mostrar arriba (horizontal) o en el panel izquierdo (vertical)."""

import os
import re
import threading

from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QGridLayout, QLabel, QComboBox, QToolButton, QMenu,
                               QSizePolicy)

from .core import norm_key

class _Bridge(QObject):
    done = Signal(object, object)          # (callback, resultado): se entrega en el hilo de la interfaz


def _run_async(bar, fn, cb):
    """fn() en otro hilo (el NAS despertando no traba la ventana); cb(resultado) en el hilo de la interfaz."""
    def work():
        try:
            r = fn()
        except Exception:
            r = None
        try:
            bar._bridge.done.emit(cb, r)
        except RuntimeError:                   # la barra ya no existe
            pass
    threading.Thread(target=work, name="pipebar", daemon=True).start()


LEVELS = (("proj", "Project"), ("seq", "Seq / Ep"), ("shot", "Shot"), ("dept", "Dept"), ("task", "Task"))
TIPS = {"proj": "Project", "seq": "Sequence / Episode: the folders inside the project",
        "shot": "Shot: the folders inside the sequence / episode",
        "dept": "Department: folders at the 3D level (3D, Comp, DMP, 2D…)", "task": "Task"}


class _Combo(QComboBox):
    """Al abrir la lista se vuelve a leer la carpeta: una carpeta recién creada aparece sin cambiar de proyecto."""
    def __init__(self, on_open):
        super().__init__()
        self._on_open = on_open
        self._reopening = False

    def showPopup(self):
        super().showPopup()
        if not self._reopening:
            self._on_open()


class PipelineBar(QWidget):
    def __init__(self, app, vertical=False):
        super().__init__()
        self.app = app
        self.pipe = app.pipeline
        self.vertical = vertical
        self.cbs = {}
        self._gen = 0                          # sync/clear: cada lectura nueva invalida las que siguen en vuelo
        self._rgen = 0                         # lista de proyectos (aparte: salir del pipeline no la cancela)
        self._pgen = 0                         # elegir en un combo
        self._bridge = _Bridge(self)
        self._bridge.done.connect(lambda cb, r: cb(r))
        for key, ph in LEVELS:
            cb = _Combo(lambda k=key: self._refresh(k))
            cb.setPlaceholderText(ph)
            cb.setToolTip(TIPS[key])
            cb.activated.connect(lambda _, k=key: self._pick(k))
            cb.view().viewport().installEventFilter(self)     # botón del medio en la lista: en un tab nuevo
            cb.view().viewport().setProperty("pipe_level", key)
            if vertical:
                cb.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                cb.setMinimumContentsLength(6)
                cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            else:
                # Fusion reserves 20 px for an invisible arrow. The whole field
                # opens the popup, so give that space back to the text.
                cb.setStyleSheet("QComboBox {padding:4px 6px;} QComboBox::drop-down {width:0px;}")
                cb.setMinimumWidth(max({"proj": 60, "seq": 76, "shot": 80, "dept": 52, "task": 60}[key],
                                       cb.fontMetrics().horizontalAdvance(ph) + 22))
                cb.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                cb.setMinimumContentsLength(4)
            self.cbs[key] = cb
        self.add_b = QToolButton()
        self.add_b.setIcon(app.icons.glyph("plus", 16, "#4cc2ff"))
        self.add_b.setToolTip("Create a task or a department folder in this shot")
        self.add_b.setPopupMode(QToolButton.InstantPopup)
        self.add_b.setAutoRaise(True)
        self.add_menu = QMenu(self.add_b)
        self.add_menu.aboutToShow.connect(self._fill_add_menu)
        self.add_b.setMenu(self.add_menu)
        self.folder = QToolButton()
        self.folder.setIcon(app.icons.glyph("folder", 16))
        self.folder.setToolTip("Go to shot / dept / task folders")
        self.folder.setPopupMode(QToolButton.InstantPopup)
        self.folder.setAutoRaise(True)
        self.menu = QMenu(self.folder)
        self.menu.aboutToShow.connect(self._fill_menu)
        self.folder.setMenu(self.menu)

        if vertical:
            g = QGridLayout(self)
            g.setContentsMargins(8, 2, 8, 6)
            g.setHorizontalSpacing(6)
            g.setVerticalSpacing(3)
            for r, (key, ph) in enumerate(LEVELS):
                l = QLabel("Seq / Episode" if key == "seq" else ph)
                l.setStyleSheet("color:#9d9d9d; font-size:8pt;")
                g.addWidget(l, r, 0)
                g.addWidget(self.cbs[key], r, 1)
            g.addWidget(self.add_b, 1, 2)
            g.addWidget(self.folder, 0, 2)
            g.setColumnStretch(1, 1)
        else:
            lay = QHBoxLayout(self)
            lay.setContentsMargins(4, 0, 4, 0)
            lay.setSpacing(2)
            lbl = QLabel("PIPELINE")
            lbl.setStyleSheet("color:#4cc2ff; font-weight:bold; font-size:8pt; letter-spacing:1px;")
            lay.addWidget(lbl)
            lay.addSpacing(4)
            stretch = {"proj": 3, "seq": 2, "shot": 4, "dept": 2, "task": 3}
            for n, (key, _) in enumerate(LEVELS):
                if n:
                    d = QLabel("›")
                    d.setStyleSheet("color:#5f6368; font-size:13pt; padding:0 1px 2px 1px;")
                    lay.addWidget(d)
                lay.addWidget(self.cbs[key], stretch[key])
            lay.addSpacing(4)
            lay.addWidget(self.add_b)
            lay.addWidget(self.folder)
        self.reload()

    # ---------------- util
    @staticmethod
    def apply_case(text, mode):
        """as_is | upper | lower | cap (primera en mayúscula, el resto como está: comp → Comp, DMP y 3D quedan)."""
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "cap":
            return text[:1].upper() + text[1:]
        return text

    def pretty(self, key, name):
        """Solo para mostrar en el dropdown (Settings › Pipeline): _input → INPUT, 8_lighting → Lighting."""
        cfg = self.app.cfg
        hide = cfg["pipeline_hide_prefix"] is not False
        if key == "dept":
            t = re.sub(r"^\d+[_\-. ]+", "", name).lstrip("_") if hide else name
            return self.apply_case(t or name, cfg["pipeline_dept_case"] or "upper")
        if key == "task":
            t = re.sub(r"^\d+[_\-. ]*", "", name).replace("_", " ").strip() if hide else name
            return self.apply_case(t or name, cfg["pipeline_task_case"] or "cap")
        return name

    def _v(self, k):
        cb = self.cbs[k]
        v = cb.currentData()
        return v if v is not None else (cb.currentText() if cb.currentIndex() >= 0 else "")

    def _vals(self):
        return tuple(self._v(k) for k, _ in LEVELS)

    def _fill(self, key, items, current=None):
        cb = self.cbs[key]
        cb.blockSignals(True)
        cb.clear()
        for it in items:
            cb.addItem(self.pretty(key, it), it)
            cb.setItemData(cb.count() - 1, it, Qt.ToolTipRole)
        cb.setCurrentIndex(cb.findData(current) if current in items else -1)
        cb.blockSignals(False)

    def reload(self):
        """Lista de proyectos, leída en otro hilo (el root del pipeline suele estar en el NAS)."""
        self._rgen += 1
        g = self._rgen
        pipe = self.pipe

        def work():
            if not pipe.available():
                return None
            return pipe.projects()

        def done(projects):
            if g != self._rgen:
                return
            ok = projects is not None
            for cb in self.cbs.values():
                cb.setEnabled(ok)
            self.folder.setEnabled(ok)
            self.add_b.setEnabled(ok)
            if not ok:
                self.setToolTip(f"Pipeline root not found: {pipe.base()} (see Settings › Pipeline)")
                return
            self.setToolTip(f"Root: {pipe.base()}  ·  config: {pipe.source}")
            self._fill("proj", projects, self._v("proj"))
            self.relabel()
            if self._pending_sync:
                self.sync(self._pending_sync)
        self._pending_sync = getattr(self, "_pending_sync", "") or self._current_dir()
        _run_async(self, work, done)

    def _current_dir(self):
        try:
            return self.app.explorer_active.current_dir() or ""
        except Exception:                      # todavía armando la ventana
            return ""

    def _items(self, key):
        cb = self.cbs[key]
        return [cb.itemData(i) for i in range(cb.count())]

    def _refresh(self, key):
        """Lista abierta: relee ese nivel en otro hilo y, si cambió (carpeta nueva, borrada, renombrada),
        la actualiza sin perder lo elegido."""
        p, s, sh, d, _t = self._vals()
        pipe = self.pipe
        need = {"proj": True, "seq": p, "shot": p and s, "dept": p and s and sh, "task": p and s and sh and d}
        if not need[key]:
            return

        def work():
            if key == "proj":
                return pipe.projects() if pipe.available() else None
            if key == "seq":
                return pipe.sequences(p)
            if key == "shot":
                return pipe.shots(p, s)
            if key == "dept":
                return pipe.depts(p, s, sh)
            return pipe.tasks(p, s, sh, d)

        def done(items):
            cb = self.cbs[key]
            if items is None or self._vals()[:4] != (p, s, sh, d) or items == self._items(key):
                return
            was_open = cb.view().isVisible()
            if was_open:
                cb._reopening = True
                cb.hidePopup()
            self._fill(key, items, self._v(key))
            if was_open:
                cb.showPopup()
                cb._reopening = False
        _run_async(self, work, done)

    def relabel(self):
        """Mayúsculas / prefijos cambiados en Settings: reescribe lo que muestran Dept y Task."""
        for key in ("dept", "task"):
            cb = self.cbs[key]
            for i in range(cb.count()):
                v = cb.itemData(i)
                if v:
                    cb.setItemText(i, self.pretty(key, v))

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        key = obj.property("pipe_level") if hasattr(obj, "property") else None
        if key and ev.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease) \
                and ev.button() == Qt.MiddleButton:
            if ev.type() == QEvent.MouseButtonRelease:
                cb = self.cbs[key]
                ix = cb.view().indexAt(ev.position().toPoint())
                if ix.isValid():
                    cb.setCurrentIndex(ix.row())
                    cb.hidePopup()
                    self._pick(key, new_tab=True)
            return True
        return super().eventFilter(obj, ev)

    # ---------------- elegir un nivel = navegar ahí
    def _pick(self, level, new_tab=False):
        """Elegir un nivel = navegar ahí. Los listados se leen en otro hilo."""
        p, s, sh, d, t = self._vals()
        pipe = self.pipe
        self._pgen += 1
        g = self._pgen
        cur = self.app.explorer_active.current_dir() or ""

        def work():
            out = {}
            if level == "proj":
                out["seq"] = pipe.sequences(p)
                target = pipe.project_dir(p)
            elif level == "seq":
                out["shot"] = pipe.shots(p, s)
                target = pipe.seq_dir(p, s)
            elif level == "shot":
                out["dept"] = pipe.depts(p, s, sh)
                target = self._same_place(p, s, sh, cur) or pipe.shot_dir(p, s, sh)
            elif level == "dept":
                out["task"] = pipe.tasks(p, s, sh, d)
                out["kind"] = pipe.dept_kind(p, s, sh, d) if d else "task"
                target = pipe.dept_dir(p, s, sh, d)
            else:
                target = pipe.task_dir(p, s, sh, t, d)
            out["target"] = target if target and os.path.isdir(target) else ""
            return out

        def done(out):
            if out is None or g != self._pgen:
                return
            below = [k for k, _ in LEVELS][[k for k, _ in LEVELS].index(level) + 1:]
            for k in below:
                self._fill(k, out.get(k, []))
            if level == "dept":
                self._task_label(p, s, sh, d, out.get("kind"))
            if out["target"]:
                self.app.open_in_explorer(out["target"], new_tab=new_tab)
        _run_async(self, work, done)

    def _same_place(self, p, s, sh, cur=None):
        """Al cambiar de shot, entrar al mismo lugar (depto, task, stage, _input…) si existe en el shot nuevo."""
        cur = cur if cur is not None else self.app.explorer_active.current_dir()
        info = self.pipe.parse(cur) if cur else None
        if not info or not info["shot"] or info["shot"] == sh:
            return ""
        old = self.pipe.shot_dir(info["project"], info["seq"], info["shot"])
        try:
            rel = os.path.relpath(cur, old)
        except ValueError:
            return ""
        if rel in (".", "") or rel.startswith(".."):
            return ""
        new = self.pipe.shot_dir(p, s, sh)
        parts = [x.replace(info["shot"], sh) for x in rel.split(os.sep)]
        while parts:
            cand = os.path.join(new, *parts)
            if os.path.isdir(cand):
                return cand
            parts.pop()
        return ""

    def _task_label(self, p, s, sh, d, kind=None):
        kind = kind or "task"
        cb = self.cbs["task"]
        cb.setPlaceholderText({"task": "Task", "stage": "Stage", "folder": "Shot"}[kind])
        cb.setToolTip({"task": "Tasks of the department",
                       "stage": "This department has no tasks: projects / review / publish",
                       "folder": "Folders of " + d}[kind] if d else "Task")
        return kind

    def sync(self, path):
        """Pone los combos según la carpeta actual (sin navegar). Se lee en otro hilo."""
        if not path:
            return
        self._pending_sync = path
        self._gen += 1
        g = self._gen
        pipe = self.pipe

        def pick(items, want):
            return want if want and want in items else ""

        def work():
            if not pipe.available():
                return None
            info = pipe.parse(path)
            if not info or not norm_key(path).startswith(norm_key(pipe.project_dir(info["project"]))):
                return {"clear": True}
            p = info["project"]
            out = {"info": info, "proj": pipe.projects(), "seq": pipe.sequences(p)}
            s = pick(out["seq"], info["seq"])
            out["shot"] = pipe.shots(p, s) if s else []
            sh = pick(out["shot"], info["shot"])
            out["dept"] = pipe.depts(p, s, sh) if sh else []
            d = pick(out["dept"], info["dept"])
            out["task"] = pipe.tasks(p, s, sh, d) if d else []
            out["kind"] = pipe.dept_kind(p, s, sh, d) if d else "task"
            out["psd"] = (p, s, sh, d)
            return out

        def done(out):
            if out is None or g != self._gen:
                return
            self._pending_sync = ""
            if out.get("clear"):
                self.clear()
                return
            info = out["info"]
            self._fill("proj", out["proj"], info["project"])
            self._fill("seq", out["seq"], info["seq"])
            self._fill("shot", out["shot"], info["shot"])
            self._fill("dept", out["dept"], info["dept"])
            self._fill("task", out["task"], info["task"])
            self._task_label(*out["psd"], out["kind"])
        _run_async(self, work, done)

    def clear(self):
        """Carpeta fuera del pipeline: combos vacíos (la lista de proyectos queda para elegir)."""
        self._gen += 1                         # una lectura que siga en vuelo ya no pisa esto
        self._pending_sync = ""
        cb = self.cbs["proj"]
        cb.blockSignals(True)
        cb.setCurrentIndex(-1)
        cb.blockSignals(False)
        for k in ("seq", "shot", "dept", "task"):
            self._fill(k, [])
        self.cbs["task"].setPlaceholderText("Task")

    # ---------------- ＋ crear 3D task / DMP / Comp
    def _fill_add_menu(self):
        m = self.add_menu
        m.clear()
        p, s, sh, d, t = self._vals()
        pipe = self.pipe
        if not sh:
            m.addAction("Pick a shot first").setEnabled(False)
            return
        pr, rr = pipe.plates_rel(), pipe.refs_rel()
        ex = os.path.isdir(pipe.plates_dir(p, s, sh)) and (not rr or os.path.isdir(pipe.refs_dir(p, s, sh)))
        a = m.addAction(("✓  " if ex else "") + pr + "   (plates" + (" + references)" if rr else ")"))
        a.setEnabled(not ex)
        a.setToolTip(pr.replace("/", " \\ ") + ("\n" + rr.replace("/", " \\ ") if rr else ""))
        a.triggered.connect(lambda: self._create("__input__"))
        m.addSeparator()
        for dep in pipe.departments():
            name = dep["name"].strip()
            path = pipe.dept_path(p, s, sh, name)
            exists = os.path.isdir(path)
            if dep.get("has_tasks"):
                have = {x.lower() for x in pipe.tasks(p, s, sh, os.path.basename(path))} if exists else set()
                sub = m.addMenu(f"{name} task")
                for task, _inner in pipe.dept_tasks(name):
                    a = sub.addAction(("✓  " if task.lower() in have else "     ") + task)
                    a.setEnabled(task.lower() not in have)
                    a.triggered.connect(lambda c=False, n=name, x=task: self._create(n, x))
                if not pipe.dept_tasks(name):
                    sub.addAction("No tasks (Settings › Pipeline)").setEnabled(False)
            else:
                a = m.addAction(("✓  " if exists else "") + name)
                a.setEnabled(not exists)
                a.setToolTip(name + " \\ " + ", ".join(pipe.dept_folders(name)))
                a.triggered.connect(lambda c=False, n=name: self._create(n))
        if not pipe.departments():
            m.addAction("No departments (Settings › Pipeline)").setEnabled(False)
        m.addSeparator()
        m.addAction("Edit departments…", lambda: self.app.open_settings("Pipeline"))
        m.setToolTipsVisible(True)

    def _create(self, dept, task=None):
        p, s, sh, d, t = self._vals()
        try:
            if dept == "__input__":
                target = self.pipe.create_input(p, s, sh)
            elif task:
                target = self.pipe.create_task(p, s, sh, dept, task)
            else:
                target = self.pipe.create_dept(p, s, sh, dept)
        except OSError as ex:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Pipeline", f"Could not create the folders:\n{ex}")
            return
        if target:
            self.app.status.setText(f"Created {target}")
            self.app.open_in_explorer(target)
            self.sync(target)

    def _fill_menu(self):
        m = self.menu
        m.clear()
        p, s, sh, d, t = self._vals()
        pipe = self.pipe

        def add(label, path, indent=0):
            a = m.addAction(("    " * indent) + label)
            ok = bool(path) and os.path.isdir(path)
            a.setEnabled(ok)
            if path:
                a.setToolTip(path)
            a.triggered.connect(lambda c=False, x=path: self.app.open_in_explorer(x))
            return a

        if not p:
            m.addAction("Pick a project").setEnabled(False)
            return
        add(f"Project  {p}", pipe.project_dir(p))
        if s:
            add(f"Seq / Episode  {s}", pipe.seq_dir(p, s))
        if sh:
            m.addSeparator()
            add(f"Shot  {sh}", pipe.shot_dir(p, s, sh))
            pd = pipe.plates_dir(p, s, sh)
            if pd and os.path.isdir(pd):
                add("Plates  ▸  " + os.path.relpath(pd, pipe.shot_dir(p, s, sh)), pd, 1)
            rd = pipe.refs_dir(p, s, sh)
            if rd and os.path.isdir(rd):
                add("References  ▸  " + os.path.relpath(rd, pipe.shot_dir(p, s, sh)), rd, 1)
            for dd in pipe.shot_subdirs(p, s, sh):
                add(dd, os.path.join(pipe.shot_dir(p, s, sh), dd), 1)
        if d:
            m.addSeparator()
            dd = pipe.dept_dir(p, s, sh, d)
            add(f"Dept  {d}", dd)
            for x in pipe.tasks(p, s, sh, d):
                add(x, os.path.join(dd, x), 1)
        kind = pipe.dept_kind(p, s, sh, d) if d else "task"
        if t and kind != "task":
            m.addSeparator()
            td = pipe.task_dir(p, s, sh, t, d)
            add(f"{'Stage' if kind == 'stage' else 'Folder'}  {t}", td)
            for x in pipe.task_subdirs(p, s, sh, t, d):
                add(x, os.path.join(td, x), 1)
        elif t:
            m.addSeparator()
            td = pipe.task_dir(p, s, sh, t, d)
            add(f"Task  {t}", td)
            subs = pipe.dept_folders(d)
            existing = pipe.task_subdirs(p, s, sh, t, d)
            for x in subs + [e for e in existing if e not in subs]:
                add(x, os.path.join(td, x), 1)
            if os.path.isdir(td):
                m.addAction("    ↗ open the task in a new tab", lambda: self.app.open_in_explorer(td, new_tab=True))
        m.setToolTipsVisible(True)
