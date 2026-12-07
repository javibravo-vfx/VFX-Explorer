"""Generate original demo media and capture the released Windows application.

All demo files, configuration and the temporary virtual drive are confined to
the disposable screenshot runner. No real project files or app code are used.
"""
import argparse
import ctypes
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.request import Request, urlopen

import numpy as np
import OpenImageIO as oiio
from PIL import Image, ImageGrab
import win32api
import win32con
import win32gui
import win32process

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
DEMO = ROOT / "screenshot-demo"
ASSETS = [
    ("mirrored_hall", 0),
    ("autumn_forest_02", 0),
    ("kloppenheim_06", 0),
    ("abandoned_construction", 0),
    ("entrance_hall", 0),
    ("old_hall", 0),
]
USER_AGENT = "VFX Explorer README demo"
W, H = 960, 540
# Linear Rec.709/sRGB primaries to ACEScg (AP1, D60).
TO_AP1 = np.array([[.6130974, .3395231, .0473795],
                   [.0701942, .9163539, .0134519],
                   [.0206156, .1095698, .8698146]], dtype=np.float32)


def download(url, target):
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=90) as r:
        with target.open("wb") as f:
            shutil.copyfileobj(r, f)
    if not target.stat().st_size:
        raise RuntimeError("Empty download")
    return target


def read_hdr(path):
    inp = oiio.ImageInput.open(str(path))
    if inp is None:
        raise RuntimeError(oiio.geterror())
    try:
        a = np.asarray(inp.read_image(format=oiio.FLOAT), dtype=np.float32)
        return a[:, :, :3]
    finally:
        inp.close()


def perspective(a, yaw=0):
    """Sample a genuine lat-long HDR environment into a camera plate."""
    u = np.linspace(-1, 1, W, dtype=np.float32) * math.tan(math.radians(42))
    v = np.linspace(1, -1, H, dtype=np.float32) * math.tan(math.radians(42)) * H / W
    x, y = np.meshgrid(u, v)
    lon = np.arctan2(x, 1) + math.radians(yaw)
    lat = np.arctan2(y, np.sqrt(x*x+1))
    h, w = a.shape[:2]
    xx = ((lon/(2*math.pi)+.5)*w).astype(np.int32) % w
    yy = np.clip(((.5-lat/math.pi)*h).astype(np.int32), 0, h-1)
    return np.maximum(a[yy, xx], 0)


def srgb_to_linear(a):
    return np.where(a <= .04045, a/12.92, ((a+.055)/1.055)**2.4)


def jpg(a, dest):
    # Filmic preview of linear source; originals remain HDR/EXR.
    a = np.maximum(a, 0)
    a = a / (1 + a)
    a = np.where(a <= .0031308, a*12.92, 1.055*np.power(a, 1/2.4)-.055)
    Image.fromarray((np.clip(a, 0, 1)*255).astype(np.uint8), "RGB").save(dest, quality=95)


def exr(a, dest):
    data = np.ascontiguousarray(a @ TO_AP1.T, dtype=np.float32)
    spec = oiio.ImageSpec(data.shape[1], data.shape[0], 3, oiio.HALF)
    spec.channelnames = ("R", "G", "B")
    spec.attribute("compression", "zip")
    spec.attribute("oiio:ColorSpace", "ACEScg")
    spec.attribute("chromaticities", oiio.TypeDesc("float[8]"),
                   (.713, .293, .165, .830, .128, .044, .32168, .33767))
    out = oiio.ImageOutput.create(str(dest))
    if out is None or not out.open(str(dest), spec):
        raise RuntimeError("Could not open EXR: " + str(dest))
    try:
        if not out.write_image(data):
            raise RuntimeError(out.geterror())
    finally:
        out.close()


def sequence(a, dest, name, frames=12):
    dest.mkdir(parents=True, exist_ok=True)
    for i in range(frames):
        # A short pan through the demo plate; each frame is a real linear EXR.
        exr(np.roll(a, i // 2, axis=1), dest / f"{name}.{1001+i}.exr")


def create_media(root):
    cache = DEMO / "source"
    cache.mkdir(parents=True, exist_ok=True)
    project = root / "VFX-ORBIT" / "010" / "ORBIT_010_0100"
    review = project / "Comp" / "2_review"
    plates = root / "VFX Library" / "Plates"
    hdris = root / "VFX Library" / "HDRI"
    for p in (review, plates, hdris, project / "3D" / "1_lighting", project / "_input" / "plates",
              root / "VFX Library" / "FX", root / "VFX Library" / "References",
              project / "Comp" / "1_projects", project / "Comp" / "3_publish"):
        p.mkdir(parents=True, exist_ok=True)
    source = download("https://raw.githubusercontent.com/javibravo-vfx/PhotoLiteFast/main/docs/demo/observatory.jpg",
                      cache / "observatory.jpg")
    obs = np.asarray(Image.open(source).convert("RGB").resize((W,H)), dtype=np.float32)/255
    obs = srgb_to_linear(obs)
    sequence(obs, review, "orb_010_0100_comp_v003")
    sequence(obs, plates, "01_observatory_v003")
    for i, (asset, yaw) in enumerate(ASSETS):
        file = download(f"https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/2k/{asset}_2k.hdr",
                        hdris / f"{asset}_2k.hdr")
        linear = perspective(read_hdr(file), yaw)
        # Keep the library varied: real HDRIs, EXR sequences and reference stills.
        if i < 3:
            sequence(linear, plates, f"{i+2:02d}_{asset}_plate", frames=8)
            sequence(linear, review, f"orb_010_{(i+2)*100:04d}_plate_v001", frames=8)
        else:
            jpg(linear, plates / f"{i+2:02d}_{asset}_reference.jpg")
            jpg(linear, review / f"{asset}_reference.jpg")
    shutil.copy2(source, review / "observatory_reference.jpg")
    shutil.copy2(source, plates / "08_observatory_reference.jpg")
    (review / "review_notes.txt").write_text("ORBIT / Shot 0100\nReview pass v003\n", encoding="utf-8")
    return review, plates, hdris


def use_display():
    # Increase the virtual desktop if a higher-resolution mode is advertised.
    try:
        modes = {}
        i = 0
        while True:
            try:
                mode = win32api.EnumDisplaySettings(None, i)
            except Exception:
                break
            modes[(mode.PelsWidth, mode.PelsHeight)] = mode
            i += 1
        for size in ((1600, 900), (1920, 1080), (1440, 900), (1280, 800)):
            if size in modes:
                result = win32api.ChangeDisplaySettings(modes[size], 0)
                if result == 0:
                    break
    except Exception as e:
        print("Display mode:", e, flush=True)
    print("Desktop:", win32api.GetSystemMetrics(0), win32api.GetSystemMetrics(1), flush=True)


def config(exe, review, plates, hdris, mode):
    root = review.parents[4]
    library = plates.parent
    def state(path, sel=None):
        t = {"path": str(path)}
        if sel:
            t["sel"] = [sel]
        return {"tabs": [t], "current": 0, "view": "grid", "group": "none"}
    def view(path, library=False):
        return ("lib:" if library else "") + os.path.normcase(os.path.normpath(str(path)))
    size = 165 if win32api.GetSystemMetrics(0) > 1250 else 126
    cfg = {
        "cfg_version": 14, "mode": mode, "ws_continue": True,
        "ws_reset_default": False, "workspace_current": "Default",
        "pipeline_root": root.drive, "pipeline_prefix": "VFX-",
        "favorites": [str(review.parents[2]), str(review)],
        "lib_favorites": [str(plates), str(hdris)],
        "library_roots": [str(library)], "library_pane": state(plates, "01_observatory_v003.####.exr"),
        "panes": [state(review, "orb_010_0100_comp_v003.####.exr"), state(review)],
        "folder_views": {view(review): {"view":"grid", "size":size, "sort":0,"order":0,"group":"none","details":True},
                         view(plates, True): {"view":"grid", "size":size, "sort":0,"order":0,"group":"none","details":True}},
        "thumb_size": size, "details_explorer": True, "details_library": True,
        "dual": False, "hide_extensions": False, "viewer_autoplay": False,
        "viewer_loop": True, "hover_box": False, "update_auto": False,
        "color_mode": "project", "tree_trace": True, "folder_color": "yellow",
    }
    data = exe.parent / "VFXExplorer_data"
    data.mkdir(exist_ok=True)
    (data / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def find_window(pid):
    matches = []
    def enum(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and "VFX Explorer" in win32gui.GetWindowText(hwnd):
            _, owner = win32process.GetWindowThreadProcessId(hwnd)
            if owner == pid:
                matches.append(hwnd)
    win32gui.EnumWindows(enum, None)
    return matches[0] if matches else None


def capture(exe, review, plates, hdris, mode, dest):
    config(exe, review, plates, hdris, mode)
    p = subprocess.Popen([str(exe)], cwd=exe.parent)
    try:
        hwnd = None
        for _ in range(120):
            hwnd = find_window(p.pid)
            if hwnd:
                break
            if p.poll() is not None:
                raise RuntimeError(f"Explorer exited: {p.returncode}")
            time.sleep(.25)
        if not hwnd:
            raise RuntimeError("VFX Explorer window did not open")
        win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
        try:
            win32gui.SetForegroundWindow(hwnd)
        except Exception:
            pass
        win32api.SetCursorPos((1, 1))
        time.sleep(18)
        # Grab the actual app pixels, excluding desktop/taskbar.
        rect = win32gui.GetWindowRect(hwnd)
        sw, sh = win32api.GetSystemMetrics(0), win32api.GetSystemMetrics(1)
        l,t,r,b = rect
        bbox = max(0,l), max(0,t), min(sw,r), min(sh,b)
        image = ImageGrab.grab(bbox=bbox).convert("RGB")
        a = np.asarray(image)
        if min(a.shape[:2]) < 600 or a.std() < 15:
            raise RuntimeError("Screenshot is blank or too small")
        image.save(dest, quality=95, subsampling=0)
        print("Captured", mode, image.size, dest, flush=True)
    finally:
        if p.poll() is None:
            if hwnd:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    args = parser.parse_args()
    exe = args.exe.resolve()
    if not exe.is_file():
        raise RuntimeError("Portable exe missing")
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    use_display()
    OUT.mkdir(parents=True, exist_ok=True)
    project = DEMO / "show"
    project.mkdir(parents=True, exist_ok=True)
    # A real local drive alias keeps the demo pipeline paths short and realistic.
    drive = next((c + ":" for c in "VQY" if not Path(c + ":\\").exists()), None)
    if drive is None:
        raise RuntimeError("No free demo drive")
    subprocess.run(["subst", drive, str(project)], check=True)
    try:
        review, plates, hdris = create_media(Path(drive + "\\"))
        capture(exe, review, plates, hdris, "explorer", OUT / "file-explorer-vfx.jpg")
        capture(exe, review, plates, hdris, "library", OUT / "vfx-library-player.jpg")
    finally:
        subprocess.run(["subst", drive, "/d"], check=False)


if __name__ == "__main__":
    main()
