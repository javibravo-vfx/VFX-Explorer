"""Tests sin GUI: python tests/test_core.py"""
import os, sys, tempfile, shutil
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from vfxexplorer.core import scan_dir, group_files, parse_query, entry_matches, compress_ranges, resolve_refs
from vfxexplorer.library import Library
from vfxexplorer.pipeline import Pipeline
from vfxexplorer import fileops


def touch(p, data=b"x"):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


def names(d):
    return {e.name: e for e in scan_dir(d)}


def test_grouping():
    g = {e.name: e for e in group_files("/x", [(n, 1, 0) for n in [
        "shot_v001.exr", "shot_v002.exr", "a.0998.dpx", "a.0999.dpx", "frame0001.exr", "frame0002.exr",
        "render.1001.exr", "clip_001.mov", "clip_002.mov", "p.8.png", "p.9.png", "p.10.png"]])}
    assert "shot_v001.exr" in g and "shot_v002.exr" in g, "versiones no son frames"
    assert g["a.####.dpx"].frames == [998, 999]
    assert "frame####.exr" in g and "render.1001.exr" in g and "clip_001.mov" in g
    # de fábrica una secuencia necesita 4 dígitos: p.8.png… y foto_12.jpg quedan sueltos
    assert "p.8.png" in g and "p.10.png" in g
    from vfxexplorer import core
    core.set_seq_pads("#, ##, ###")              # Settings › Sequences: también 1, 2 y 3 dígitos
    try:
        g1 = {e.name: e for e in group_files("/x", [(n, 1, 0) for n in ["p.8.png", "p.9.png", "p.10.png",
                                                                          "f_001.png", "f_002.png"]])}
        assert g1["p.#.png"].pad == 0 and g1["p.#.png"].frames == [8, 9, 10]
        assert "f_###.png" in g1
    finally:
        core.set_seq_pads("####, #####")
    assert compress_ranges([1, 2, 3, 5, 7, 8]) == "1-3, 5, 7-8"


def test_query():
    q = parse_query("plate #fuego ★3")
    assert q.names == ["plate"] and q.tags == ["fuego"] and q.min_rating == 3
    e = group_files("/x", [("plate.1001.exr", 1, 0), ("plate.1002.exr", 1, 0)])[0]
    meta = {e.key(): {"tags": ["Fuego", "exterior"], "rating": 4}}.get
    assert entry_matches(e, q, "all", meta=meta)
    assert not entry_matches(e, parse_query("#agua"), "all", meta=meta)
    assert not entry_matches(e, parse_query("★5"), "all", meta=meta)
    assert entry_matches(e, parse_query("*pla*"), "seq")
    assert not entry_matches(e, parse_query(""), "video")


def test_library_and_refs(tmp):
    d = os.path.join(tmp, "lib")
    for i in range(1, 4):
        touch(os.path.join(d, f"fire.{i:04d}.exr"))
    touch(os.path.join(d, "rock.fbx"))
    ents = names(d)
    lib = Library(os.path.join(tmp, "library.json"))
    fire, rock = ents["fire.####.exr"], ents["rock.fbx"]
    lib.edit_tags([(fire.key(), fire.ref()), (rock.key(), rock.ref())], ["fuego", "vfx"], [])
    lib.edit_tags([(rock.key(), rock.ref())], ["roca"], ["fuego", "vfx"])
    assert lib.tags(fire.key()) == ["fuego", "vfx"] and lib.tags(rock.key()) == ["roca"]
    lib.set_rating([(fire.key(), fire.ref())], 4)
    lib.add_to_collection("Elementos", [(fire.key(), fire.ref())])
    lib.save()
    lib2 = Library(os.path.join(tmp, "library.json"))
    found, missing = resolve_refs(lib2.refs_in_collection("Elementos"))
    assert [e.name for e in found] == ["fire.####.exr"] and not missing
    assert dict(lib2.all_tags()) == {"fuego": 1, "vfx": 1, "roca": 1}
    lib2.set_rating([(fire.key(), fire.ref())], 0)
    lib2.edit_tags([(fire.key(), fire.ref())], [], ["fuego", "vfx"])
    lib2.remove_from_collection("Elementos", [fire.key()])
    assert fire.key() not in lib2.items, "se limpian ítems vacíos"


def test_rename_renumber(tmp):
    d = os.path.join(tmp, "ren")
    for i in range(1, 6):
        touch(os.path.join(d, f"plate_v001.{i:04d}.exr"), str(i).encode())
    e = names(d)["plate_v001.####.exr"]
    # renumerar 1-5 -> 3-7 (se pisa: requiere dos fases)
    fileops.apply_renames(fileops.rename_plan(e, "plate_v001", start_frame=3))
    e = names(d)["plate_v001.####.exr"]
    assert e.frames == [3, 4, 5, 6, 7]
    assert open(os.path.join(d, "plate_v001.0003.exr")).read() == "1"
    fileops.apply_renames(fileops.rename_plan(e, "sh010_plate_v002", start_frame=1001))
    e = names(d)["sh010_plate_v002.####.exr"]
    assert e.first == 1001 and e.last == 1005
    touch(os.path.join(d, "otro.exr"))
    try:
        fileops.apply_renames(fileops.rename_plan(names(d)["otro.exr"], "sh010_plate_v002.1001.exr"))
        raise AssertionError("debía fallar")
    except FileExistsError:
        pass


def test_rename_inline(tmp):
    d = os.path.join(tmp, "inl")
    for i in (1001, 1002, 1003):
        touch(os.path.join(d, f"plate_v001.{i}.exr"))
    e = names(d)["plate_v001.####.exr"]
    fileops.apply_renames(fileops.seq_rename_from_text(e, "sh020_plate_v002_#####.exr"))
    assert sorted(os.listdir(d)) == ["sh020_plate_v002_01001.exr", "sh020_plate_v002_01002.exr",
                                     "sh020_plate_v002_01003.exr"]
    e = names(d)["sh020_plate_v002_#####.exr"]
    fileops.apply_renames(fileops.seq_rename_from_text(e, "final"))
    assert "final_01001.exr" in os.listdir(d)
    try:
        fileops.seq_rename_from_text(names(d)["final_#####.exr"], "x.####.jpg")
        raise AssertionError("debía fallar: cambio de extensión")
    except ValueError:
        pass


def run_worker(op, sources, dest, overwrite=False):
    w = fileops.FileOpWorker(op, sources, dest, overwrite)
    res = {}
    w.done.connect(lambda ok, err, c: res.update(ok=ok, err=err, c=c))
    w.run()   # sincrónico para el test
    return res


def test_copy_move(tmp):
    src = os.path.join(tmp, "src")
    dst = os.path.join(tmp, "dst")
    os.makedirs(dst)
    for i in range(1, 4):
        touch(os.path.join(src, "asset", "tex", f"t.{i:04d}.exr"), b"a" * 1000)
    touch(os.path.join(src, "single.mov"), b"m" * 20000)
    assert fileops.validate_transfer([os.path.join(src, "asset")], os.path.join(src, "asset", "tex"), "copy")
    assert fileops.validate_transfer([os.path.join(src, "single.mov")], src, "copy")
    r = run_worker("copy", [os.path.join(src, "asset"), os.path.join(src, "single.mov")], dst)
    assert r["ok"] == 4 and not r["err"], r
    assert os.path.getsize(os.path.join(dst, "single.mov")) == 20000
    assert len(fileops.plan_conflicts([os.path.join(src, "asset")], dst)) == 3
    r = run_worker("copy", [os.path.join(src, "asset")], dst, overwrite=False)
    assert r["ok"] == 0
    dst2 = os.path.join(tmp, "dst2")
    os.makedirs(dst2)
    r = run_worker("move", [os.path.join(dst, "asset"), os.path.join(dst, "single.mov")], dst2)
    assert not os.path.exists(os.path.join(dst, "asset")) and os.path.isfile(os.path.join(dst2, "asset", "tex", "t.0002.exr"))
    # mover fusionando con carpeta existente
    os.makedirs(os.path.join(dst, "asset", "tex"))
    touch(os.path.join(dst, "asset", "tex", "t.0009.exr"))
    r = run_worker("move", [os.path.join(dst, "asset")], dst2)
    assert sorted(os.listdir(os.path.join(dst2, "asset", "tex"))) == ["t.0001.exr", "t.0002.exr", "t.0003.exr", "t.0009.exr"]
    assert not os.path.exists(os.path.join(dst, "asset"))
    paths, cut = fileops.read_clip_mime(fileops.make_clip_mime([os.path.join(dst2, "single.mov")], cut=True))
    assert cut and paths


def test_pipeline(tmp):
    root = os.path.join(tmp, "T")
    sd = os.path.join(root, "VFX-MOR", "101", "MOR_1001A_930", "3D", "8_lighting", "1_projects")
    os.makedirs(sd)
    os.makedirs(os.path.join(root, "VFX-MOR", "AUDIO"))
    os.makedirs(os.path.join(root, "VFX-MOR", "102", "MOR_1002A_010", "2D"))

    class C(dict):
        def __getitem__(self, k):
            return self.get(k)
    p = Pipeline(C(pipeline_use_stm=False, pipeline_root=root, pipeline_prefix="VFX-", pipeline_seq_exclude="AUDIO",
                   pipeline_depts=""))
    assert p.projects() == ["MOR"]
    assert p.sequences("MOR") == ["101", "102"]
    assert p.shots("MOR", "101") == ["MOR_1001A_930"]
    os.makedirs(os.path.join(root, "VFX-MOR", "101", "MOR_1001A_930", "Comp", "v001"))
    os.makedirs(os.path.join(root, "VFX-MOR", "101", "MOR_1001A_930", "DMP"))
    assert p.depts("MOR", "101", "MOR_1001A_930") == ["3D", "Comp", "DMP"]
    assert p.tasks("MOR", "101", "MOR_1001A_930", "3D") == ["8_lighting"]
    assert p.tasks("MOR", "101", "MOR_1001A_930", "Comp") == ["v001"]
    info = p.parse(sd)
    assert info == {"project": "MOR", "seq": "101", "shot": "MOR_1001A_930", "dept": "3D", "task": "8_lighting"}, info
    # tipos de departamento: con tasks (3D), directo a stages (Comp), carpetas sueltas (_input)
    shot = os.path.join(root, "VFX-MOR", "101", "MOR_1001A_930")
    os.makedirs(os.path.join(shot, "Comp", "2_review"))
    os.makedirs(os.path.join(shot, "_input", "plates"))
    assert p.dept_kind("MOR", "101", "MOR_1001A_930", "3D") == "task"
    assert p.dept_kind("MOR", "101", "MOR_1001A_930", "Comp") == "stage"
    assert p.dept_kind("MOR", "101", "MOR_1001A_930", "_input") == "folder"


def test_pipeline_any_names(tmp):
    """Sequence / Episode y shots con cualquier nombre; los filtros de Settings solo acotan."""
    root = os.path.join(tmp, "D")
    proj = os.path.join(root, "VFX-DEMO")
    for d in ("EP01/shot 01/Comp", "EP01/shot 02", "EP01/_editorial", "Episode_2/SH010", "SOURCE", "_docs",
              "101/DEMO_101_010", "101/otro"):
        os.makedirs(os.path.join(proj, *d.split("/")))

    class C(dict):
        def __getitem__(self, k):
            return self.get(k)
    base = dict(pipeline_root=root, pipeline_prefix="VFX-", pipeline_seq_exclude="SOURCE,_*",
                pipeline_shot_hide="_*")
    p = Pipeline(C(base))
    assert p.sequences("DEMO") == ["101", "EP01", "Episode_2"], p.sequences("DEMO")
    assert p.shots("DEMO", "EP01") == ["shot 01", "shot 02"]
    assert p.shots("DEMO", "Episode_2") == ["SH010"]
    assert p.depts("DEMO", "EP01", "shot 01") == ["Comp"]
    info = p.parse(os.path.join(proj, "EP01", "shot 01", "Comp"))
    assert info["seq"] == "EP01" and info["shot"] == "shot 01" and info["dept"] == "Comp"
    # filtros estilo Wanka: secuencias numéricas, shots PROYECTO_*
    p = Pipeline(C(base, pipeline_seq_show="[0-9]*", pipeline_shot_show="{project}_*"))
    assert p.sequences("DEMO") == ["101"]
    assert p.shots("DEMO", "101") == ["DEMO_101_010"]
    # varios patrones, sin mayúsculas
    p = Pipeline(C(base, pipeline_seq_show="ep*, episode*", pipeline_shot_show="SHOT*"))
    assert p.sequences("DEMO") == ["EP01", "Episode_2"]
    assert p.shots("DEMO", "EP01") == ["shot 01", "shot 02"]
    # sin prefijo (default): toda carpeta del root es un proyecto, menos las del sistema
    os.makedirs(os.path.join(root, "$RECYCLE.BIN"), exist_ok=True)
    p = Pipeline(C(pipeline_root=root))
    assert p.prefix == "" and "VFX-DEMO" in p.projects() and "$RECYCLE.BIN" not in p.projects(), p.projects()
    assert "SOURCE" in p.sequences("VFX-DEMO")
    info = p.parse(os.path.join(proj, "EP01", "shot 01", "Comp"))
    assert info["project"] == "VFX-DEMO" and info["seq"] == "EP01" and info["shot"] == "shot 01", info
    assert p.parse(os.path.join(tmp, "elsewhere", "VFX-DEMO", "EP01")) is None      # fuera del root


def test_config_v15_keeps_old_pipeline(tmp):
    """Una config que ya existía conserva departamentos y plates de antes; una nueva usa los de ahora."""
    import json as _j
    from vfxexplorer.core import Config
    from vfxexplorer.pipeline import Pipeline
    old = os.path.join(tmp, "old.json")
    _j.dump({"cfg_version": 14, "pipeline_departments": None, "pipeline_plates": None, "pipeline_input": None,
             "pipeline_input_subs": None, "pipeline_templates": {}}, open(old, "w"))
    c = Config(old); p = Pipeline(c)
    assert "8_lighting: textures, cache, import" in p.departments()[0]["tasks"] and p.plates_rel() == "_input/plates"
    c = Config(os.path.join(tmp, "new.json")); p = Pipeline(c)
    assert "8_lighting: textures, hdri, lightrig, import, refs, cache" in p.departments()[0]["tasks"] and p.plates_rel() == "_input"


def test_hidden_like_windows_explorer(tmp):
    """Con «Hidden items» apagado se esconde lo mismo que en el Explorador de Windows."""
    import vfxexplorer.core as core
    win = core.IS_WIN
    try:
        core.IS_WIN = True
        assert core.hidden_entry("Proyecto", 0x2)                 # oculto
        assert core.hidden_entry("Proyecto", 0x6)                 # oculto + sistema
        assert not core.hidden_entry("Proyecto", 0x4)             # solo sistema: el Explorador la muestra
        assert not core.hidden_entry("Proyecto", 0x1)             # solo lectura
        assert not core.hidden_entry(".nuke", 0)                  # punto, sin atributo: se ve
        assert not core.hidden_entry("$build", 0)
        assert core.hidden_entry("desktop.ini", 0) and core.hidden_entry("@eaDir", 0)
        # Settings › Hidden items: sistema y punto también, sin @eaDir, con patrones propios
        core.set_hide_rules(True, True, True, "#recycle, _old, *.tmp")
        assert core.hidden_entry("Proyecto", 0x4) and core.hidden_entry(".nuke", 0)
        assert not core.hidden_entry("@eaDir", 0) and core.hidden_entry("_OLD", 0) and core.hidden_entry("a.tmp", 0)
        core.set_hide_rules(False, False, False, "")
        assert not core.hidden_entry("Proyecto", 0x2) and not core.hidden_entry("desktop.ini", 0)
        core.set_hide_rules()
        core.IS_WIN = False
        assert core.hidden_entry(".nuke") and not core.hidden_entry("nuke")
    finally:
        core.IS_WIN = win
        core.set_hide_rules()
    # un ítem que no se puede leer (vínculo roto) se lista igual
    os.makedirs(os.path.join(tmp, "ok"))
    try:
        os.symlink(os.path.join(tmp, "no_existe"), os.path.join(tmp, "roto"))
    except (OSError, NotImplementedError):
        return
    names = {e.name for e in core.scan_dir(tmp)}
    assert {"ok", "roto"} <= names, names


def test_quick_tag_pills():
    from vfxexplorer.core import parse_pill, parse_query, entry_matches, Entry, fold
    label, kws = parse_pill("Explosión: explosion, Blast")
    assert label == "Explosión" and kws == ["explosion", "blast"]
    assert fold("Explosión") == "explosion"
    root = os.path.join("lib")
    e_name = Entry(kind="file", dirpath=os.path.join(root, "misc"), name="big_blast_01.mov",
                   path=os.path.join(root, "misc", "big_blast_01.mov"), ext=".mov")
    e_dir = Entry(kind="file", dirpath=os.path.join(root, "Explosions", "ground"), name="elem_01.mov",
                  path=os.path.join(root, "Explosions", "ground", "elem_01.mov"), ext=".mov")
    e_no = Entry(kind="file", dirpath=os.path.join(root, "smoke"), name="wisp.mov",
                 path=os.path.join(root, "smoke", "wisp.mov"), ext=".mov")
    q = parse_query("")
    q.any_of, q.any_root = kws, root
    assert entry_matches(e_name, q, "all", recursive=True)
    assert entry_matches(e_dir, q, "all", recursive=True)
    assert not entry_matches(e_no, q, "all", recursive=True)
    # por tag
    meta = {e_no.key(): {"tags": ["Explosion grande"]}}
    assert entry_matches(e_no, q, "all", recursive=True, meta=meta.get)
    # la raíz no cuenta: si la librería se llama "explosiones" no entra todo
    q.any_root = os.path.join(root, "Explosions")
    assert not entry_matches(e_dir, q, "all", recursive=True)


def test_date_groups():
    import datetime as dt, time
    from vfxexplorer.core import date_group
    today = dt.date(2026, 11, 23)       # lunes
    ts = lambda d: time.mktime(d.timetuple()) + 3600
    assert date_group(ts(today), today) == 0
    assert date_group(ts(today - dt.timedelta(days=1)), today) == 1
    assert date_group(ts(dt.date(2026, 11, 18)), today) == 3       # semana pasada
    assert date_group(ts(dt.date(2026, 11, 3)), today) == 4        # antes este mes
    assert date_group(ts(dt.date(2026, 10, 5)), today) == 5        # mes pasado
    assert date_group(ts(dt.date(2026, 2, 1)), today) == 6
    assert date_group(ts(dt.date(2024, 2, 1)), today) == 7
    thu = dt.date(2026, 11, 26)
    assert date_group(ts(dt.date(2026, 11, 24)), thu) == 2         # antes esta semana


def test_network_no_freeze(tmp):
    """Un share caído no traba: reachable() vuelve en el tiempo máximo y después contesta al instante."""
    import time
    from vfxexplorer import core
    root = os.path.join(tmp, "nas")
    os.makedirs(os.path.join(root, "lib"))
    core.NET_FAKE_ROOTS.add(root)
    core.NET_FAKE_OFFLINE.add(root)
    try:
        t = time.time()
        assert core.reachable(os.path.join(root, "lib"), 0.3) is False
        assert time.time() - t < 1.0
        t = time.time()
        assert core.safe_isdir(os.path.join(root, "lib")) is False
        assert time.time() - t < 0.1
        assert core.reachable(tmp) is True                     # local
    finally:
        core.NET_FAKE_ROOTS.discard(root)
        core.NET_FAKE_OFFLINE.discard(root)


def test_pipeline_departments(tmp):
    from vfxexplorer.pipeline import Pipeline, DEFAULT_DEPTS

    class C(dict):
        def __getitem__(self, k):
            return self.get(k)
    shot = os.path.join(tmp, "VFX-MOR", "101", "MOR_101_010")
    os.makedirs(shot)
    deps = [dict(d) for d in DEFAULT_DEPTS] + [{"name": "FX", "has_tasks": True, "tasks": "1_sim: cache",
                                                 "folders": "work, out"}]
    p = Pipeline(C(pipeline_root=tmp, pipeline_prefix="VFX-", pipeline_seq_exclude="", pipeline_departments=deps))
    p.create_task("MOR", "101", "MOR_101_010", "3D", "7_fx")
    p.create_dept("MOR", "101", "MOR_101_010", "Comp")
    p.create_task("MOR", "101", "MOR_101_010", "FX", "1_sim")
    assert os.path.isdir(os.path.join(shot, "3D", "7_fx", "1_projects", "cache"))
    assert os.path.isdir(os.path.join(shot, "Comp", "2_prerenders"))
    assert os.path.isdir(os.path.join(shot, "FX", "1_sim", "work", "cache"))
    assert p.dept_kind("MOR", "101", "MOR_101_010", "Comp") == "stage"
    assert p.dept_kind("MOR", "101", "MOR_101_010", "FX") == "task"


def test_pipeline_plates_refs(tmp):
    """Plates y references: rutas dentro del shot con subcarpetas; migración de la config vieja."""
    from vfxexplorer.pipeline import Pipeline

    class C(dict):
        def __getitem__(self, k):
            return self.get(k)
    shot = os.path.join(tmp, "VFX-MOR", "101", "MOR_101_010")
    os.makedirs(shot)
    # instalación nueva: plates directo en _input, sin references
    p = Pipeline(C(pipeline_root=tmp, pipeline_prefix="VFX-", pipeline_seq_exclude=""))
    assert p.plates_rel() == "_input" and p.refs_rel() == "", (p.plates_rel(), p.refs_rel())
    # config vieja: _input con plates, refs
    p = Pipeline(C(pipeline_root=tmp, pipeline_prefix="VFX-", pipeline_seq_exclude="", pipeline_input="_input",
                   pipeline_input_subs="plates, refs"))
    assert p.plates_rel() == "_input/plates" and p.refs_rel() == "_input/refs"
    p = Pipeline(C(pipeline_root=tmp, pipeline_prefix="VFX-", pipeline_seq_exclude="", pipeline_input="IN",
                   pipeline_input_subs=""))
    assert p.plates_rel() == "IN" and p.refs_rel() == ""
    # nueva: subcarpetas, references aparte y vacías
    p = Pipeline(C(pipeline_root=tmp, pipeline_prefix="VFX-", pipeline_seq_exclude="",
                   pipeline_plates="_input\\footage/plates", pipeline_refs=""))
    assert p.plates_rel() == "_input/footage/plates" and p.refs_dir("MOR", "101", "MOR_101_010") == ""
    d = p.create_input("MOR", "101", "MOR_101_010")
    assert d == os.path.join(shot, "_input", "footage", "plates") and os.path.isdir(d)
    assert p.dept_kind("MOR", "101", "MOR_101_010", "_input") == "folder"
    # respeta las mayúsculas de lo que ya existe en cada nivel
    os.makedirs(os.path.join(shot, "REF", "Stills"))
    p = Pipeline(C(pipeline_root=tmp, pipeline_prefix="VFX-", pipeline_seq_exclude="",
                   pipeline_plates="_input/plates", pipeline_refs="ref/stills"))
    assert p.refs_dir("MOR", "101", "MOR_101_010") == os.path.join(shot, "REF", "Stills")
    assert [x.lower() for x in p.input_names()] == ["_input", "ref"]
    assert p.dept_kind("MOR", "101", "MOR_101_010", "REF") == "folder"


def test_pipeline_dropdown_names():
    from vfxexplorer.pipebar import PipelineBar

    class C(dict):
        def __getitem__(self, k):
            return self.get(k)

    class B:
        pretty = PipelineBar.pretty
        apply_case = staticmethod(PipelineBar.apply_case)
    b = B()
    b.app = type("A", (), {})()
    b.app.cfg = C()                                       # de fábrica: Dept en mayúsculas, Task como ahora
    assert b.pretty("dept", "_input") == "INPUT" and b.pretty("dept", "Comp") == "COMP"
    assert b.pretty("task", "8_lighting") == "Lighting" and b.pretty("task", "1_matchmove") == "Matchmove"
    b.app.cfg = C(pipeline_dept_case="as_is", pipeline_task_case="upper", pipeline_hide_prefix=False)
    assert b.pretty("dept", "_input") == "_input" and b.pretty("task", "8_lighting") == "8_LIGHTING"
    b.app.cfg = C(pipeline_dept_case="cap", pipeline_task_case="lower")
    assert b.pretty("dept", "DMP") == "DMP" and b.pretty("dept", "3D") == "3D"
    assert b.pretty("dept", "comp") == "Comp" and b.pretty("task", "8_Lighting") == "lighting"


def test_rule_editor_roundtrip():
    from vfxexplorer.ruleedit import parse_rows, rows_to_text
    from vfxexplorer.core import DEFAULT_COLOR_FILTERS, parse_color_filters
    from vfxexplorer.colors import DEFAULT_NAME_RULES, parse_rules
    rows = parse_rows(DEFAULT_COLOR_FILTERS, True)
    assert [r["on"] for r in rows][:3] == [True, True, False]           # los # de ejemplo quedan apagados
    assert any(r["dirs"] and r["pat"] == "_input" for r in rows)
    assert any(r["bg"] == "#5a1f1f" for r in rows)
    txt = rows_to_text(rows, True)
    assert parse_color_filters(txt) == parse_color_filters(DEFAULT_COLOR_FILTERS)
    assert parse_rows(txt, True) == rows
    nr = parse_rows(DEFAULT_NAME_RULES, False)
    assert parse_rules(rows_to_text(nr, False)) == parse_rules(DEFAULT_NAME_RULES)


def test_scan_hint_after_paste(tmp):
    """Carpeta de red con el listado viejo guardado: lo recién pegado aparece igual y lo movido se va."""
    import vfxexplorer.core as C
    d = os.path.join(tmp, "smb")
    os.makedirs(d)
    for n in ("keep.nk", "moved.nk"):
        open(os.path.join(d, n), "w").close()
    real = os.scandir
    old = list(real(d))                                    # el listado «guardado» antes de pegar/mover
    os.remove(os.path.join(d, "moved.nk"))
    open(os.path.join(d, "pasted.nk"), "w").close()

    class Stale:
        def __enter__(self):
            return iter(old)

        def __exit__(self, *a):
            pass
    C.os.scandir = lambda p: Stale()
    try:
        got = sorted(e.name for e in C.scan_dir(d, hint=({"pasted.nk"}, {"moved.nk"})))
    finally:
        C.os.scandir = real
    assert got == ["keep.nk", "pasted.nk"], got


def test_move_progress_and_skips(tmp):
    dest = os.path.join(tmp, "dst")
    files = [os.path.join(tmp, name) for name in ("a.mov", "b.mov", "skip.mov")]
    for path in files:
        touch(path)
    touch(os.path.join(dest, "skip.mov"))
    worker = fileops.FileOpWorker("move", files, dest, False)
    events = []
    worker.progress.connect(lambda *args: events.append(args))
    worker.run()
    assert worker.by_item and events[-1][:2] == (2, 2), events
    assert worker.moved == set(files[:2])
    assert os.path.exists(files[2])


def test_hint_reversal(tmp):
    from types import SimpleNamespace
    from unittest.mock import patch
    from vfxexplorer.pane import FilePane
    pane = SimpleNamespace(tab_path=lambda: tmp)
    FilePane.expect_changes(pane, tmp, added=["one.mov"])
    FilePane.expect_changes(pane, tmp, gone=["one.mov"])
    hint = FilePane._paste_hint(pane)
    assert hint == (set(), {"one.mov"})
    with patch("os.path.lexists", side_effect=AssertionError("unnecessary stat")):
        assert scan_dir(tmp, hint=hint) == []
    FilePane.expect_changes(pane, tmp, added=["one.mov"])
    assert FilePane._paste_hint(pane) == ({"one.mov"}, set())


def test_archive_commands():
    from vfxexplorer import archives
    src, out = "input 01.rar", "output folder"
    assert archives.extract("WinRAR", src, out) == ["x", "-o-", src, os.path.join(out, "")]
    assert archives.extract("7-Zip", src, out) == ["x", "-aos", "-o" + out, src]
    assert archives.extract("Bandizip", src, out) == ["x", "-aos", "-o:" + out, src]
    for tool in ("WinRAR", "7-Zip", "Bandizip"):
        args = archives.compress(tool, "file.zip", ["shot 1.exr", "shot 2.exr"])
        assert "-ibck" not in args and args[-2:] == ["shot 1.exr", "shot 2.exr"]


def test_version_label(*_):
    from vfxexplorer.core import version_label as v
    for name, want in (("ERSO_FX_v001_vs_v002.mp4", "v001 vs v002"), ("a_v012.fbx", "v012"), ("sh10v02.nk", "v02"),
                       ("plate_v001_comp_V03.####.exr", "v03"), ("v2.png", "v2"), ("mov123.mov", ""),
                       ("clip_v1080p.mp4", ""), ("dev01.txt", ""), ("plate_vs_3D.jpg", "")):
        assert v(name) == want, name


def test_heif(tmp):
    """HEIC / HEIF: thumbnail derecho (orientación de la foto), transparencia, info y filtro."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from vfxexplorer import imaging
    from vfxexplorer.core import Entry, entry_matches, IMAGE_EXTS
    imaging.init_formats()
    data = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    assert ".heic" in IMAGE_EXTS and imaging.can_decode(".HEIC")
    im = imaging.qt_thumb(os.path.join(data, "sample.heic"), 320)
    assert (im.width(), im.height()) == (320, 200)
    im = imaging.qt_thumb(os.path.join(data, "sample_rot.heif"), 320)
    assert (im.width(), im.height()) == (200, 320)          # venía «acostada»
    im = imaging.qt_thumb(os.path.join(data, "sample_alpha.heic"), 320)
    assert not im.isNull() and not im.hasAlphaChannel()
    assert dict(imaging.qt_info(os.path.join(data, "sample.heic")))["Resolution"] == "640 × 400"
    assert imaging.qt_thumb(os.path.join(tmp, "missing.heic")).isNull()
    # miniatura embebida (como las del iPhone): se usa para el thumb, derecha y sin decodificar la foto entera
    st = os.path.join(data, "sample_thumb.heic")
    t = imaging.heif_embedded_thumb(st, 320)
    assert t is not None and (t.width(), t.height()) == (240, 320)
    c = t.pixelColor(t.width() - 20, 20)                   # la esquina roja quedó arriba a la derecha
    assert c.red() > 180 and c.green() < 90, c.name()
    assert imaging.heif_embedded_thumb(st, 1000) is None    # no alcanza: decodifica entera
    big = imaging.heif_image(st, 1000)
    assert (big.width(), big.height()) == (750, 1000)
    e = Entry(kind="file", dirpath=data, name="sample.heic", path=os.path.join(data, "sample.heic"), ext=".heic")
    f = Entry(kind="file", dirpath=data, name="x.jpg", path=os.path.join(data, "x.jpg"), ext=".jpg")
    from vfxexplorer.core import parse_query
    q = parse_query("")
    assert entry_matches(e, q, "heif") and not entry_matches(f, q, "heif")


def test_lightrig_folder():
    from vfxexplorer.pipeline import add_lightrig_folder
    d = [{"name": "3D", "has_tasks": True, "tasks": "7_fx: cache\n8_lighting: textures, hdri, import, refs, cache"},
         {"name": "Comp", "has_tasks": False, "tasks": ""}]
    assert add_lightrig_folder(d)
    assert d[0]["tasks"] == "7_fx: cache\n8_lighting: textures, hdri, lightrig, import, refs, cache", d[0]["tasks"]
    assert not add_lightrig_folder(d)


if __name__ == "__main__":
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication([])
    tmp = tempfile.mkdtemp()
    try:
        for name, fn in list(globals().items()):
            if name.startswith("test_"):
                args = [os.path.join(tmp, name)] if fn.__code__.co_argcount else []
                if args:
                    os.makedirs(args[0])
                fn(*args)
                print("ok ", name)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("TODOS LOS TESTS OK")

