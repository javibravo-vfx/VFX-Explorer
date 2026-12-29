# -*- coding: utf-8 -*-
"""Copia segura, deshacer, orden de la lista y exportar para revisión.   python tests/test_operations.py"""
import json
import os
import random
import subprocess
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from PySide6.QtCore import Qt, QItemSelectionModel, QPersistentModelIndex
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication

from vfxexplorer import fileops, imaging, review_export as rx
from vfxexplorer.core import scan_dir, norm_key, find_tool, natural_key
from vfxexplorer.undo import UndoCopyWorker, UndoStack, split_created

app = QApplication.instance() or QApplication([])
MB = 1 << 20


def put(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def get(path):
    with open(path, "rb") as f:
        return f.read()


def run(w):
    r = {}
    w.done.connect(lambda ok, err, c: r.update(ok=ok, err=err, c=c), Qt.DirectConnection)
    w.run()
    return r


def temps(d):
    return [f for _, _, fs in os.walk(d) for f in fs if f.startswith(fileops.TMP_PREFIX)]


# ---------------------------------------------------------------- copia
def test_replace_interrupted_keeps_old(tmp):
    src, dst = put(tmp + "/s/a.exr", b"N" * (20 * MB)), put(tmp + "/d/a.exr", b"OLD")
    for how in ("cancel", "read error"):
        w = fileops.FileOpWorker("copy", [src], tmp + "/d", True)
        real = w._progress

        def hook(s, final=False, w=w, real=real):
            if not final and 0 < w.done_bytes < 20 * MB:
                if how == "cancel":
                    w.cancelled = True
                else:
                    raise OSError("network is gone")
            real(s, final)
        w._progress = hook
        r = run(w)
        assert get(dst) == b"OLD", how
        assert not temps(tmp), how
        assert r["c"] == (how == "cancel") and bool(r["err"]) == (how != "cancel"), r
    w = fileops.FileOpWorker("copy", [src], tmp + "/d", True)
    assert run(w)["ok"] == 1 and get(dst)[:1] == b"N" and w.replaced == 1 and not w.created


def test_parallel_and_verify(tmp):
    data = {f"p.{i:04d}.exr": os.urandom(40_000 + i) for i in range(1, 81)}
    for n, b in data.items():
        put(f"{tmp}/s/seq/{n}", b)
    os.makedirs(tmp + "/s/seq/empty")
    os.utime(tmp + "/s/seq/p.0001.exr", (1e9, 1e9))
    for op in ("copy", "move"):
        d = f"{tmp}/{op}"
        os.makedirs(d)
        w = fileops.FileOpWorker(op, [tmp + "/s/seq"], d, False, verify=True, threads=6)
        w._same_dev = lambda *a: False                       # como si fuera otro disco
        r = run(w)
        assert r == dict(ok=80, err=[], c=False), r
        assert w.verified == 80 and w.done_bytes == w.total == sum(map(len, data.values()))
        assert {n: get(f"{d}/seq/{n}") for n in data} == data
        assert os.path.getmtime(d + "/seq/p.0001.exr") == 1e9 and os.path.isdir(d + "/seq/empty")
        assert not temps(tmp)
    assert not os.path.exists(tmp + "/s/seq") and w.moved == {tmp + "/s/seq"}


def test_verify_catches_bad_copy(tmp):
    src, dst = put(tmp + "/s/a.exr", b"N" * 1000), put(tmp + "/d/a.exr", b"OLD")
    w = fileops.FileOpWorker("move", [src], tmp + "/d", True, verify=True)
    w._same_dev = lambda *a: False
    w._hash_back = lambda p: b"different"
    r = run(w)
    assert r["ok"] == 0 and "verification" in r["err"][0]
    assert get(dst) == b"OLD" and os.path.exists(src) and not temps(tmp)       # el original no se borra


def test_hidden_temp(tmp):
    t = put(tmp + "/~vfxcopy_abc.tmp")
    put(tmp + "/a.txt")
    assert [e.name for e in scan_dir(tmp)] == ["a.txt"]
    os.utime(t, (time.time() - 3600,) * 2)
    assert len(scan_dir(tmp)) == 2                           # uno viejo se ve, para poder borrarlo


def test_rename_rollback(tmp):
    for i in range(1, 6):
        put(f"{tmp}/a.{i:04d}.exr", str(i).encode())
    before = {f: get(f"{tmp}/{f}") for f in os.listdir(tmp)}
    real = os.rename
    for fail_at in range(1, 11):                             # renumerar +1: dos pasos, falla en cualquier punto
        n = [0]

        def bad(a, b):
            n[0] += 1
            if n[0] == fail_at:
                raise OSError("locked")
            real(a, b)
        os.rename = bad
        try:
            fileops.apply_renames([(f"{tmp}/a.{i:04d}.exr", f"{tmp}/a.{i + 1:04d}.exr") for i in range(1, 6)])
            raise AssertionError("debía fallar")
        except OSError:
            pass
        finally:
            os.rename = real
        assert {f: get(f"{tmp}/{f}") for f in os.listdir(tmp)} == before, (fail_at, os.listdir(tmp))


# ---------------------------------------------------------------- deshacer
def window(tmp):
    from vfxexplorer import mainwindow
    cfg = tmp + "/_settings"                                 # cada prueba con su configuración, no la del repo
    os.makedirs(cfg, exist_ok=True)
    mainwindow.data_dir = lambda: cfg
    w = mainwindow.MainWindow(tmp + "/data")
    w.resize(1300, 800)
    w.show()
    return w


def pump(cond, secs=15):
    end = time.time() + secs
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(.002)
    raise AssertionError("no terminó a tiempo")


def listed(w, d):
    m = w.active.model
    return norm_key(m.root or "") == norm_key(d)


def tree(d):
    return {os.path.relpath(os.path.join(r, f), d).replace("\\", "/"): get(os.path.join(r, f))
            for r, _, fs in os.walk(d) for f in fs}


def test_undo_window(tmp):
    a, b = tmp + "/a", tmp + "/b"
    for i in range(1, 6):
        put(f"{a}/sh_v001.{i:04d}.exr", str(i).encode())
    put(a + "/asset/tex/t.jpg", b"T")
    put(a + "/one.txt", b"1")
    os.makedirs(b)
    orig = tree(a)
    w = window(tmp)
    asked = []
    w._ask = lambda title, text, buttons, default=None: asked.append((title, text)) or default
    from PySide6.QtWidgets import QMessageBox
    boxes = []
    QMessageBox.warning = staticmethod(lambda *x: boxes.append(x[2]))
    QMessageBox.information = staticmethod(lambda *x: boxes.append(x[2]))
    p = w.active
    p.navigate(a)
    pump(lambda: listed(w, a) and len(p.model.items()) == 3)
    idle = lambda: w.op_worker is None

    # renombrar una secuencia (con color) y una carpeta
    seq = next(e for e in p.model.items() if e.kind == "seq")
    w.set_color([(seq.key(), seq.ref())], "#ff0000")
    assert w.rename_inline(seq, "sh_v002.####.exr") and "sh_v002.0001.exr" in tree(a)
    d = next(e for e in p.model.items() if e.kind == "dir")
    assert w.rename_inline(d, "asset2")
    w.op_undo()
    w.op_undo()
    assert tree(a) == orig and w.lib.color(seq.key()) == "#ff0000"

    # mover (carpeta + secuencia + archivo) y deshacer
    pump(lambda: listed(w, a) and {e.kind for e in p.model.items()} == {"dir", "seq", "file"})
    ents = p.model.items()
    paths = [x for e in ents for x in e.all_paths()]
    assert w.start_transfer("move", paths, b, ents)
    pump(idle)
    assert tree(a) == {} and tree(b) == orig
    assert w.undo_label() == "move of 3 items"
    w.op_undo()
    pump(idle)
    assert tree(a) == orig and tree(b) == {} and w.lib.color(seq.key()) == "#ff0000", (tree(a), tree(b))

    # si en el lugar original ya hay algo, no se pisa
    w.start_transfer("move", [a + "/one.txt"], b)
    pump(idle)
    put(a + "/one.txt", b"other")
    w.op_undo()
    pump(idle)
    assert get(a + "/one.txt") == b"other" and get(b + "/one.txt") == b"1" and boxes
    os.remove(a + "/one.txt")
    w.op_undo()                                              # quedó pendiente: ahora sí
    pump(idle)
    assert tree(a) == orig and tree(b) == {}

    # copiar: se borran las copias, menos la que se modificó
    trash, fileops.trash = fileops.trash, fileops.delete_permanently
    try:
        w.start_transfer("copy", paths, b)
        pump(idle)
        assert tree(b) == orig
        put(b + "/one.txt", b"edited after copying")
        w.op_undo()
        pump(idle)
    finally:
        fileops.trash = trash
    assert tree(b) == {"one.txt": b"edited after copying"} and os.listdir(b) == ["one.txt"] and tree(a) == orig

    # reemplazar no se puede deshacer: avisa y no toca nada
    boxes.clear()
    w._ask = lambda title, text, buttons, default=None: "Replace"
    w.start_transfer("copy", [a + "/one.txt"], b)
    pump(idle)
    assert get(b + "/one.txt") == b"1"
    w.op_undo()
    assert boxes and "can't be restored" in boxes[0] and get(b + "/one.txt") == b"1"

    # carpeta nueva
    w.op_new_folder(p)
    pump(lambda: any(e.name == "New folder" for e in p.model.items()))
    w.op_undo()
    assert not os.path.exists(a + "/New folder")
    while w.undo_stack.items:
        w.undo_stack.pop()
    w.op_undo()
    assert w.status._full == "Nothing to undo", w.status._full
    w.close()


def test_pin_tasks(tmp):
    from vfxexplorer.quicklist import parse_pin_tasks, pin_meta_width, ROLE_META
    t = parse_pin_tasks("")
    names = [x[0] for x in t if x]
    assert names[:3] == ["Plate", "References", "Matchmove"] and ("Comp", "COMP") in t and t.count(None) == 3
    assert parse_pin_tasks("\n\nLookdev\n\n\nComp=CMP\ncomp = X\n\n") == [("Lookdev", "LOOKD"), None, ("Comp", "CMP")]
    w = window(tmp)
    pump(lambda: getattr(w, "_ready", False))
    d = tmp + "/ERSO_5027_2500_WAN"
    os.makedirs(d)
    w.cfg["workspaces"] = [{"name": "AMB", "state": None, "pins": [d]}]
    w._ws_entry = lambda: w.cfg["workspaces"][0]
    w.set_pin_meta(d, status="in_progress", task="Matchmove")
    assert w.pin_meta(d) == {"status": "in_progress", "task": "Matchmove", "task_short": "MM"}
    assert w._ws_entry()["pin_meta"][norm_key(d)] == {"status": "in_progress", "task": "Matchmove"}
    w._fill_wpins()
    it = w.wpins.item(0)
    assert it.data(ROLE_META)["task_short"] == "MM" and "Task: Matchmove" in it.toolTip()
    f = w.wpins.font()
    assert pin_meta_width(w.pin_meta(d), f) > pin_meta_width({"status": "in_progress"}, f) > pin_meta_width({"pct": 50}, f) == 0
    w.cfg["pin_tasks"] = "Comp"                                # la sacan de la lista: el pin la conserva
    assert w.pin_meta(d)["task_short"] == "MATCH"
    w.set_pin_meta(d, task=None)
    w.set_pin_meta(d, status=None)
    assert w.pin_meta(d) is None
    w.close()


def test_render_time(tmp):
    from vfxexplorer import rendertime as rt
    t0 = 1_800_000_000
    r = rt.analyze({1001 + i: t0 + i * 90 for i in range(100)})
    assert (r["total"], r["avg"], r["pauses"], r["farm"], r["copied"]) == (9000, 90, 0, False, False)
    # un cuadro pesado cuenta; una noche parada, no; y rehacer un cuadro al otro día tampoco infla el total
    times = {1001 + i: t0 + i * 90 + (400 if i >= 50 else 0) + (36000 if i >= 70 else 0) for i in range(100)}
    times[1010] += 200_000
    r = rt.analyze(times)
    assert r["pauses"] == 2 and r["slow"] == (1051, 490) and abs(r["total"] - 9400) <= 180, r
    # reversa: en orden igual; cuatro máquinas: salteados
    assert not rt.analyze({1100 - i: t0 + i * 90 for i in range(100)})["farm"]
    random.seed(5)
    r = rt.analyze({1001 + i: t0 + i * 25 + random.randint(0, 300) for i in range(100)})
    assert r["farm"] and r["slow"] is None
    assert rt.analyze({i: t0 + i * .01 for i in range(50)})["copied"]
    assert rt.analyze({1: t0})["total"] is None
    for v, s in (("00:01.50", 1.5), ("01:02:03.5", 3723.5), ("1h 2m 3s", 3723), ("12.5s", 12.5), ("85.2", None), ("", None)):
        assert rt.parse_dur(v) == s, v
    for s, v in ((.42, "0.42 s"), (8.44, "8.4 s"), (59.97, "1 min 00 s"), (185, "3 min 05 s"), (8040, "2 h 14 min"), (97200, "1 d 03 h")):
        assert rt.fmt_dur(s) == v, (s, rt.fmt_dur(s))

    d = tmp + "/r"
    os.makedirs(d)
    import OpenImageIO as oiio
    for i in range(5):
        spec = oiio.ImageSpec(8, 8, 3, "half")
        spec.attribute("RenderTime", f"00:{10 + i}.00")            # como lo escribe Blender
        o = oiio.ImageOutput.create(f"{d}/a.{1001 + i}.exr")
        o.open(f"{d}/a.{1001 + i}.exr", spec)
        o.write_image(np.zeros((8, 8, 3), np.float32))
        o.close()
        put(f"{d}/b.{1001 + i}.exr")
        os.utime(f"{d}/b.{1001 + i}.exr", (t0 + i * 60,) * 2)
    w = window(tmp)
    es = {e.head: e for e in scan_dir(d)}
    for head, total, avg in (("a.", "1 min 00 s", "12.0 s"), ("b.", "5 min 00 s", "1 min 00 s")):
        dlg = rt.RenderTimeDialog(w, es[head])
        dlg.show()
        pump(lambda: dlg.text)
        assert f"Total: {total}\n" in dlg.text and f"Average per frame: {avg}\n" in dlg.text, dlg.text
        dlg.close()
    w.close()


def test_file_notes(tmp):
    from PySide6.QtWidgets import QMenu
    from vfxexplorer import marks as tk
    from vfxexplorer.library import Library
    d = tmp + "/t"
    for n in ("a_v001.mp4", "b.nk", "c.txt"):
        put(f"{d}/{n}")
    os.makedirs(d + "/dir")
    w = window(tmp)
    p = w.active
    p.navigate(d)
    pump(lambda: listed(w, d) and len(p.model.items()) == 4)
    p.set_view("list")
    es = {e.name: e for e in p.model.items()}
    T = lambda *n: w._targets([es[x] for x in n])
    notes = lambda n: w.lib.notes(es[n].key())

    def menu(*names):
        m = QMenu()
        tk.fill_menu(w, m, T(*names))
        sub = m.actions()[0].menu()
        menu.keep = m, sub
        return {a.text(): a for a in sub.actions()}
    menu("a_v001.mp4", "dir")["Rendered"].trigger()
    menu("a_v001.mp4")["OK"].trigger()
    assert notes("a_v001.mp4") == ["Rendered", "OK"] and notes("dir") == ["Rendered"]
    menu("a_v001.mp4", "b.nk", "dir")["Rendered"].trigger()     # no la tenían todos: se pone en los que faltan
    assert notes("b.nk") == ["Rendered"] and notes("a_v001.mp4").count("Rendered") == 1
    menu("a_v001.mp4", "b.nk", "dir")["Rendered"].trigger()     # la tenían todos: se saca
    assert notes("a_v001.mp4") == ["OK"] and notes("b.nk") == notes("dir") == []

    # renombrar el archivo y deshacer: la nota lo sigue
    assert w.rename_inline(es["a_v001.mp4"], "z_v001.mp4")
    new = next(e for e in scan_dir(d) if e.name == "z_v001.mp4")
    assert w.lib.notes(new.key()) == ["OK"]
    w.op_undo()
    assert notes("a_v001.mp4") == ["OK"]

    # editor: intercambiar dos nombres, agregar, borrar una en uso
    w.lib.set_note(T("b.nk"), "CBB", True)
    w.lib.set_note(T("c.txt"), "Fix", True)
    w._ask = lambda title, text, buttons, default=None: default
    ed = tk.NoteEditor(w)
    row = lambda n: next(ed.list.item(i) for i in range(ed.list.count()) if ed.list.item(i).text() == n)
    ok, cbb = row("OK"), row("CBB")
    ok.setText("CBB")
    cbb.setText("OK")
    ed.list.setCurrentItem(row("Fix"))
    ed.delete()
    ed.add()
    ed.list.currentItem().setText("  Client   notes ")
    ed.accept()
    assert notes("a_v001.mp4") == ["CBB"] and notes("b.nk") == ["OK"] and notes("c.txt") == []
    names = tk.note_list(w.cfg)
    assert "Fix" not in names and names[-1] == "Client notes"

    # el resaltador y la pastilla se ven de verdad en la lista
    w.set_color(T("c.txt"), "#f5d90a")
    p.refresh()
    pump(lambda: len(p.model.items()) == 4)
    end = time.time() + .5
    pump(lambda: time.time() > end)
    img = p.list.viewport().grab().toImage()

    def has(name, color):
        r = p.list.visualRect(next(p.proxy.index(i, 0) for i in range(4) if p.proxy.index(i, 0).data(Qt.EditRole) == name
                                   or p.proxy.index(i, 0).data() == name))
        k, c = img.devicePixelRatio(), QColor(color)
        return any(img.pixelColor(int(x * k), int(r.center().y() * k + dy)) == c
                   for x in range(r.left(), r.right()) for dy in (-7, -6, -5, 5, 6))
    vis = {e.name: p.proxy.index(i, 0).data() for i in range(4) for e in [p.model.entries[p.proxy.mapToSource(p.proxy.index(i, 0)).row()]]}
    assert has(vis["c.txt"], "#f5d90a") and not has(vis["dir"], "#f5d90a")
    assert has(vis["b.nk"], "#50545c") and not has(vis["c.txt"], "#50545c")

    # queda guardado
    w.lib.save()
    assert Library(w.lib.path).notes(es["b.nk"].key()) == ["OK"]
    menu("a_v001.mp4", "b.nk")["Remove all"].trigger()
    assert notes("b.nk") == [] and es["b.nk"].key() not in w.lib.items
    w.close()


def test_undo_stack_limit(tmp):
    s = UndoStack()
    for i in range(80):
        s.push("rename", str(i))
    assert len(s.items) == 50 and s.top()["label"] == "79"


# ---------------------------------------------------------------- orden y selección
def test_sorting(tmp):
    random.seed(3)
    d = tmp + "/f"
    for i in range(300):
        put(f"{d}/{random.choice('AbcD')}{random.randint(1, 120)}_{i}.{random.choice(['jpg', 'txt', 'mov'])}",
            b"x" * random.randint(1, 9))
    for i in range(5):
        os.makedirs(f"{d}/dir{i * 3}")
    w = window(tmp)
    p = w.active
    p.navigate(d)
    pump(lambda: listed(w, d) and len(p.model.items()) == 305)
    px, m = p.proxy, p.model
    vis = lambda: [m.entries[px.mapToSource(px.index(r, 0)).row()] for r in range(px.rowCount())]

    def expect(key, asc):
        dirs, files = [e for e in m.items() if e.kind == "dir"], [e for e in m.items() if e.kind != "dir"]
        k = lambda e: (key(e), natural_key(e.name))
        return [e.name for g in (dirs, files) for e in sorted(g, key=k, reverse=not asc)]
    for col, key in ((0, lambda e: 0), (5, lambda e: e.size), (6, lambda e: e.mtime), (1, lambda e: e.type_label())):
        for asc in (True, False):
            pick = QPersistentModelIndex(px.index(17, 0))
            sm = p.list.selectionModel()
            sm.select(px.index(17, 0), QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
            name = vis()[17].name
            px.sort(col, Qt.AscendingOrder if asc else Qt.DescendingOrder)
            assert [e.name for e in vis()] == expect(key, asc), (col, asc)
            assert m.key_rows[vis()[50].thumb_source()] == [px.mapToSource(px.index(50, 0)).row()]
            assert vis()[pick.row()].name == name              # la selección sigue al archivo
            assert [vis()[i.row()].name for i in sm.selectedRows(0)] == [name]
    for mode in ("type", "date"):                             # con grupos: el título siempre arriba de los suyos
        for asc in (True, False):
            m.regroup(mode)
            px.refresh_groups()
            px.sort(5, Qt.AscendingOrder if asc else Qt.DescendingOrder)
            rows = vis()
            assert rows[0].kind == "header"
            gs = [r._g for r in rows]
            assert gs == sorted(gs) and all(r.kind == "header" for r, q in zip(rows[1:], rows) if r._g != q._g)
            sizes = [r.size for r in rows if r.kind == "file" and r._g == rows[-1]._g]
            assert sizes == sorted(sizes, reverse=not asc)
    m.regroup("none")
    px.refresh_groups()
    for v in (p.list, p.grid):
        v.selectAll()
    assert len(p.selected_entries()) == 305
    w.close()


def test_auto_view(tmp):
    cases = {"videos": (["a.mp4", "b.mov"], "grid"), "half": (["a.mp4", "b.nk"], "grid"),
             "work": (["a.mp4", "b.nk", "c.max"], "list"), "image": (["a.jpg", "b.nk", "c.max"], "grid"),
             "docs": (["a.txt"], "list"), "empty": ([], "list")}
    for d, (names, _) in cases.items():
        os.makedirs(f"{tmp}/v/{d}/sub")
        for n in names:
            put(f"{tmp}/v/{d}/{n}")
    w = window(tmp)
    p = w.active
    pump(lambda: getattr(w, "_ready", False))
    for d, (names, want) in cases.items():
        p.navigate(f"{tmp}/v/{d}")
        pump(lambda: listed(w, f"{tmp}/v/{d}") and len(p.model.items()) == len(names) + 1)
        assert p.view_mode == want, (d, p.view_mode)
    p.navigate(f"{tmp}/v/videos")                             # la vista elegida a mano manda
    pump(lambda: listed(w, f"{tmp}/v/videos"))
    p.set_view("list")
    p.navigate(f"{tmp}/v/image")
    pump(lambda: listed(w, f"{tmp}/v/image"))
    p.navigate(f"{tmp}/v/videos")
    pump(lambda: listed(w, f"{tmp}/v/videos"))
    assert p.view_mode == "list"
    w.close()


def test_big_folder_speed(tmp):
    d = tmp + "/big"
    os.makedirs(d)
    for i in range(6000):
        open(f"{d}/{'abcdef'[i % 6]}_{i * 7919 % 10007}k.jpg", "w").close()
    w = window(tmp)
    p = w.active
    pump(lambda: True)
    t = time.perf_counter()
    p.navigate(d)
    pump(lambda: listed(w, d) and len(p.model.items()) == 6000, 40)
    opened = time.perf_counter() - t
    t = time.perf_counter()
    p.view().selectAll()
    assert len(p.selected_entries()) == 6000
    sel = time.perf_counter() - t
    print(f"  6000 archivos: abrir {opened:.2f} s · seleccionar todo {sel:.2f} s")
    assert opened < 3 and sel < 2                             # antes: ~3,8 s y ~5 s (con margen para el CI)
    w.close()


# ---------------------------------------------------------------- exportar
def settings():
    ff = find_tool("", "ffmpeg")
    return {"cs": "acescg", "chroma": True, "ffmpeg": ff, "ffprobe": find_tool("", "ffprobe"), "sidecar": False}


def seq(tmp, frames, w=321, h=181):
    for f in frames:
        img = QImage(w, h, QImage.Format_RGB888)
        img.fill(QColor(200, 60, 30))
        os.makedirs(tmp, exist_ok=True)
        assert img.save(f"{tmp}/sh010_comp_v003.{f:04d}.png")
    return next(e for e in scan_dir(tmp) if e.kind == "seq")


def test_frames_plan(tmp):
    e = seq(tmp, [1001, 1002, 1004, 1005])
    assert [(f, bool(p)) for f, p in rx.seq_frames(e)] == [(1001, True), (1002, True), (1003, False), (1004, True), (1005, True)]
    assert [f for f, _ in rx.seq_frames(e, 1002, 1004)] == [1002, 1003, 1004]
    e = seq(tmp + "/x10", [1001, 1011, 1031])
    assert [f for f, _ in rx.seq_frames(e)] == [1001, 1011, 1021, 1031]
    assert rx.spread(list(range(100)), 4) == [0, 33, 66, 99] and rx.spread([1, 2], 9) == [1, 2]
    assert rx.base_name(e) == "sh010_comp_v003"


def test_mp4(tmp):
    st = settings()
    if not st["ffmpeg"]:
        print("  (sin ffmpeg: se saltea)")
        return
    imaging.init_formats()
    e = seq(tmp, [1001, 1002, 1004, 1005, 1006])
    put(e.path[:-8] + "1005.png", b"broken")
    out = tmp + "/out.mp4"
    for label in ("", e.name):
        j = rx.Mp4Job(out, rx.seq_frames(e), st, st["ffmpeg"], "23.976", 0, 0, label)
        r = []
        j.done.connect(lambda *a: r.append(a), Qt.DirectConnection)
        j.run()
        assert r == [(out, "")], r
        assert j.bad == [1003, 1005] and "1003" in j.note
    q = json.loads(subprocess.run([st["ffprobe"], "-v", "error", "-count_frames", "-show_streams", "-of", "json", out],
                                  capture_output=True).stdout)["streams"][0]
    assert (q["width"], q["height"], q["nb_read_frames"]) == (320, 180, "6"), q
    assert q["r_frame_rate"] == "24000/1001" and q["pix_fmt"] == "yuv420p"
    raw = subprocess.run([st["ffmpeg"], "-v", "error", "-i", out, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    c = np.frombuffer(raw, np.uint8).reshape(180, 320, 3)[60, 160].astype(int)
    assert abs(c - [200, 60, 30]).max() <= 8, c               # el color llega igual
    print("  codificador:", j.encoder)
    j = rx.Mp4Job(tmp + "/no.mp4", rx.seq_frames(e), st, st["ffmpeg"])
    j.progress.connect(lambda i, n, x: setattr(j, "cancelled", True), Qt.DirectConnection)
    r = []
    j.done.connect(lambda *a: r.append(a), Qt.DirectConnection)
    j.run()
    assert r == [("", "")] and not os.path.exists(tmp + "/no.mp4") and not temps(tmp), r


def test_exr_frame(tmp):
    if not imaging.HAS_OIIO:
        return
    import OpenImageIO as oiio
    imaging.init_formats()
    spec = oiio.ImageSpec(40, 20, 4, "half")                 # data window chica dentro de un display de 100×60
    spec.x, spec.y, spec.full_width, spec.full_height = 30, 10, 100, 60
    path = tmp + "/a.exr"
    o = oiio.ImageOutput.create(path)
    o.open(path, spec)
    o.write_image(np.dstack([np.full((20, 40, 3), .18, np.float32), np.full((20, 40, 1), .5, np.float32)]))
    o.close()
    img = rx.frame_image(path, dict(settings(), cs="lin709"), 0)
    assert (img.width(), img.height()) == (100, 60)
    assert img.pixelColor(5, 5) == QColor(0, 0, 0) and abs(img.pixelColor(50, 20).red() - 118) <= 2
    raw = rx.oiio_frame_raw(path, dict(settings(), cs="lin709"), 50)
    assert raw[:2] == (50, 30) and len(raw[2]) == 50 * 30 * 3


def test_contact_sheet(tmp):
    imaging.init_formats()
    e = seq(tmp + "/s", range(1001, 1041))
    cells = rx.sheet_cells([e], 12, settings())
    assert [c[0] for c in cells][::11] == ["1001", "1040"]
    for ext in (".jpg", ".png"):
        out = tmp + "/sheet" + ext
        j = rx.SheetJob(out, cells, e.name, cols=4, cell=200)
        r = []
        j.done.connect(lambda *a: r.append(a), Qt.DirectConnection)
        j.run()
        assert r == [(out, "")], r
        img = QImage(out)
        assert img.width() == 4 * 200 + 5 * 6 and img.height() > 3 * 113
    put(tmp + "/s/broken.png", b"no")
    both = scan_dir(tmp + "/s")
    cells = rx.sheet_cells(both, 0, settings())
    assert len(cells) == 2 and rx.exportable(e)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
                fn(t.replace("\\", "/") if os.name != "nt" else os.path.normpath(t))
            print("ok ", name, flush=True)
    print("TODOS LOS TESTS OK", flush=True)
    os._exit(0)
