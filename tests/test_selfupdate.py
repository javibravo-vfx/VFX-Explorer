"""Auto update: versiones, elección del ZIP, descarga, validación del paquete, instalación y rollback."""
import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vfxexplorer import selfupdate as su


def release(tag="v0.66.10", name=None, digest="sha256:" + "a" * 64, **kw):
    v = tag.lstrip("v")
    r = {"tag_name": tag, "body": "## What's changed\n- x", "prerelease": False, "draft": False,
         "html_url": "https://github.com/x", "assets": [
             {"name": "deps-ffmpeg.zip", "size": 10, "browser_download_url": "https://github.com/a/b.zip",
              "digest": digest},
             {"name": name or f"VFXExplorer_{v}_Windows_x64_Portable.zip", "size": 1234,
              "browser_download_url": f"https://github.com/javibravo-vfx/VFX-Explorer/releases/download/{tag}/x.zip",
              "digest": digest}]}
    r.update(kw)
    return r


def make_zip(path, entries, links=()):
    with zipfile.ZipFile(path, "w") as z:
        for n, data in entries.items():
            z.writestr(n, data)
        for n in links:
            i = zipfile.ZipInfo(n)
            i.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(i, "target")


GOOD = {"VFXExplorer/VFXExplorer.exe": b"exe-new", "VFXExplorer/README.md": b"new readme",
        "VFXExplorer/_internal/python312.dll": b"dll", "VFXExplorer/_internal/PySide6/Qt6Core.dll": b"qt",
        "VFXExplorer/licenses/THIRD-PARTY-NOTICES.md": b"lic", "VFXExplorer/bin/ffmpeg.exe": b"ff"}


class FakeResp(io.BytesIO):
    def __init__(self, data, status=200):
        super().__init__(data)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Versions(unittest.TestCase):
    def test_numeric(self):
        self.assertTrue(su.is_newer("0.64.9", "0.64.10"))
        self.assertFalse(su.is_newer("0.64.10", "0.64.9"))
        self.assertFalse(su.is_newer("0.66.2", "0.66.2"))
        self.assertTrue(su.is_newer("0.66.2-update-beta", "0.66.3"))
        self.assertFalse(su.is_newer("0.66.2", "0.67.0-beta"))
        self.assertEqual(su.parse_version("v1.2.3"), (1, 2, 3))
        self.assertIsNone(su.parse_version("0.65.3-startup-beta"))

    def test_choose(self):
        o = su.choose_update(release(), "0.66.2")
        self.assertEqual((o.version, o.name, o.size, o.sha256), ("0.66.10", "VFXExplorer_0.66.10_Windows_x64_Portable.zip",
                                                                 1234, "a" * 64))
        self.assertIsNone(su.choose_update(release(), "0.66.10"))
        self.assertIsNone(su.choose_update(release(prerelease=True), "0.1.0"))
        self.assertIsNone(su.choose_update(release(draft=True), "0.1.0"))
        self.assertIsNone(su.choose_update(release(tag="v0.70.0-beta"), "0.1.0"))
        with self.assertRaises(su.UpdateError):                         # sin SHA-256: no se actualiza
            su.choose_update(release(digest=""), "0.1.0")
        with self.assertRaises(su.UpdateError):                         # ZIP de otra versión / otro nombre
            su.choose_update(release(name="VFXExplorer_0.66.9_Windows_x64_Portable.zip"), "0.1.0")
        with self.assertRaises(su.UpdateError):
            su.choose_update(release(name="VFXExplorer-win64.zip"), "0.1.0")

    def test_urls(self):
        self.assertTrue(su.allowed_url("https://api.github.com/repos/x"))
        self.assertTrue(su.allowed_url("https://release-assets.githubusercontent.com/x"))
        self.assertFalse(su.allowed_url("http://github.com/x"))
        self.assertFalse(su.allowed_url("https://evil.com/x"))
        self.assertFalse(su.allowed_url("https://user@github.com/x"))
        self.assertFalse(su.allowed_url("https://github.com:444/x"))

    def test_github_unreachable(self):
        import urllib.error
        with patch.object(su, "_get", side_effect=urllib.error.URLError("offline")):
            with self.assertRaises(su.UpdateError):
                su.check("0.66.2", timeout=1)

    def test_prefs_due(self):
        self.assertFalse(su.prefs_due({"update_auto": False, "update_last_check": 0}))
        self.assertTrue(su.prefs_due({"update_auto": True, "update_last_check": 0}))
        self.assertFalse(su.prefs_due({"update_auto": True, "update_last_check": time.time() - 3600}))


class Download(unittest.TestCase):
    def offer(self, data):
        return su.Offer("9.9.9", "x.zip", len(data), "https://github.com/x.zip", hashlib.sha256(data).hexdigest(), "", "")

    def test_ok_bad_sha_interrupted(self):
        data = os.urandom(300_000)
        with tempfile.TemporaryDirectory() as d:
            dest = os.path.join(d, "u.zip")
            with patch.object(su, "_get", return_value=FakeResp(data)):
                su.download(self.offer(data), dest)
            self.assertEqual(open(dest, "rb").read(), data)
            o = self.offer(data)
            o.sha256 = "0" * 64
            with patch.object(su, "_get", return_value=FakeResp(data)), self.assertRaises(su.UpdateError):
                su.download(o, os.path.join(d, "bad.zip"))
            with patch.object(su, "_get", return_value=FakeResp(data[:1000])), self.assertRaises(su.UpdateError):
                su.download(self.offer(data), os.path.join(d, "cut.zip"))
            with patch.object(su, "_get", return_value=FakeResp(data + b"x")), self.assertRaises(su.UpdateError):
                su.download(self.offer(data), os.path.join(d, "big.zip"))
            self.assertEqual(sorted(os.listdir(d)), ["u.zip"])          # nada a medio bajar queda


class Package(unittest.TestCase):
    def check_bad(self, entries, links=()):
        with tempfile.TemporaryDirectory() as d:
            z = os.path.join(d, "p.zip")
            make_zip(z, entries, links)
            with self.assertRaises(su.UpdateError):
                su.extract(z, os.path.join(d, "stage"))
            self.assertFalse(os.path.exists(os.path.join(d, "stage")))

    def test_good(self):
        with tempfile.TemporaryDirectory() as d:
            z = os.path.join(d, "p.zip")
            make_zip(z, GOOD)
            rels = su.extract(z, os.path.join(d, "stage"))
            self.assertIn("_internal/PySide6/Qt6Core.dll", rels)
            self.assertEqual(open(os.path.join(d, "stage", "VFXExplorer", "VFXExplorer.exe"), "rb").read(), b"exe-new")

    def test_rejected(self):
        self.check_bad({**GOOD, "VFXExplorer/../evil.txt": b"x"})                 # path traversal
        self.check_bad({**GOOD, "VFXExplorer/_internal/../../evil.txt": b"x"})
        self.check_bad({**GOOD, "/abs/evil.txt": b"x"})
        self.check_bad({**GOOD, "C:/evil.txt": b"x"})
        self.check_bad({**GOOD, "VFXExplorer/VFXExplorer_data/config.json": b"{}"})   # nunca datos de usuario
        self.check_bad({**GOOD, "Other/file.txt": b"x"})
        self.check_bad({**GOOD, "VFXExplorer/unexpected.dll": b"x"})
        self.check_bad({k: v for k, v in GOOD.items() if not k.endswith(".exe") or "bin" in k})  # sin el exe
        self.check_bad(GOOD, links=["VFXExplorer/_internal/link.dll"])            # enlace simbólico

    def test_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            z = os.path.join(d, "p.zip")
            with open(z, "wb") as f:
                f.write(b"PK\x03\x04 this is not a zip")
            with self.assertRaises(su.UpdateError):
                su.extract(z, os.path.join(d, "stage"))
            make_zip(z, GOOD)
            raw = bytearray(open(z, "rb").read())
            i = raw.find(b"exe-new")
            raw[i:i + 7] = b"XXXXXXX"                                            # CRC ya no coincide
            open(z, "wb").write(bytes(raw))
            with self.assertRaises(su.UpdateError):
                su.extract(z, os.path.join(d, "stage"))


def make_install(root, version="old"):
    os.makedirs(os.path.join(root, "_internal", "PySide6"))
    os.makedirs(os.path.join(root, "licenses"))
    open(os.path.join(root, "VFXExplorer.exe"), "w").write(f"exe-{version}")
    open(os.path.join(root, "README.md"), "w").write(f"readme {version}")
    open(os.path.join(root, "_internal", "old_only.dll"), "w").write("obsolete")
    data = os.path.join(root, "VFXExplorer_data")
    os.makedirs(os.path.join(data, "thumbs"))
    json.dump({"workspaces": [{"name": "WS"}], "pipeline_root": "T:\\"}, open(os.path.join(data, "config.json"), "w"))
    open(os.path.join(data, "thumbs", "cache.db"), "w").write("thumbs")
    open(os.path.join(root, "my notes.txt"), "w").write("user file next to the app")


class Install(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.target = os.path.join(self.d, "VFXExplorer")
        make_install(self.target)
        self.stage = os.path.join(su.update_dir(self.target), "stage")
        z = os.path.join(self.d, "p.zip")
        make_zip(z, GOOD)
        su.extract(z, self.stage)
        self.new = os.path.join(self.stage, "VFXExplorer")
        self.backup = os.path.join(su.update_dir(self.target), "previous")

    def data_intact(self):
        data = os.path.join(self.target, "VFXExplorer_data")
        self.assertEqual(json.load(open(os.path.join(data, "config.json")))["pipeline_root"], "T:\\")
        self.assertEqual(open(os.path.join(data, "thumbs", "cache.db")).read(), "thumbs")
        self.assertEqual(open(os.path.join(self.target, "my notes.txt")).read(), "user file next to the app")

    def test_install_preserves_data(self):
        su.install(self.target, self.new, self.backup)
        self.assertEqual(open(os.path.join(self.target, "VFXExplorer.exe")).read(), "exe-new")
        self.assertFalse(os.path.exists(os.path.join(self.target, "_internal", "old_only.dll")))   # obsoleto fuera
        self.assertTrue(os.path.exists(os.path.join(self.target, "bin", "ffmpeg.exe")))
        self.assertEqual(open(os.path.join(self.backup, "VFXExplorer.exe")).read(), "exe-old")
        self.data_intact()
        su.rollback(self.target, self.backup)                                    # y se puede volver atrás
        self.assertEqual(open(os.path.join(self.target, "VFXExplorer.exe")).read(), "exe-old")
        self.assertFalse(os.path.exists(os.path.join(self.target, "bin")))
        self.data_intact()

    def test_locked_file_rolls_back(self):
        real = os.rename

        def locked(a, b):
            if os.path.basename(a) == "licenses":
                raise PermissionError("in use")
            return real(a, b)
        with patch.object(su.os, "rename", side_effect=locked), self.assertRaises(OSError):
            su.install(self.target, self.new, self.backup, lock_wait=0.5)
        self.assertEqual(open(os.path.join(self.target, "VFXExplorer.exe")).read(), "exe-old")
        self.assertTrue(os.path.exists(os.path.join(self.target, "_internal", "old_only.dll")))
        self.data_intact()

    def test_copy_failure_rolls_back(self):
        with patch.object(su, "_copy", side_effect=OSError("disk full")), self.assertRaises(OSError):
            su.install(self.target, self.new, self.backup)
        self.assertEqual(open(os.path.join(self.target, "VFXExplorer.exe")).read(), "exe-old")
        self.data_intact()

    @unittest.skipIf(sys.platform.startswith("win"), "the Windows build test runs the real exe")
    def test_helper_end_to_end(self):
        sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1)"])
        import threading
        threading.Thread(target=sleeper.wait, daemon=True).start()            # (que no quede zombie)
        rc = su.run_helper(["x", "--apply-update", "--target", self.target, "--pid", str(sleeper.pid),
                            "--token", "t1", "--version", "9.9.9", "--no-relaunch", "--stage-root", self.new])
        self.assertEqual(rc, 0)
        self.assertEqual(open(os.path.join(self.target, "VFXExplorer.exe")).read(), "exe-new")
        self.assertEqual(su.read_state(self.target)["status"], "ok")
        self.data_intact()

    @unittest.skipIf(sys.platform.startswith("win"), "needs a runnable fake exe")
    def test_new_version_that_doesnt_start_is_rolled_back(self):
        exe = os.path.join(self.new, "VFXExplorer.exe")
        open(exe, "w").write("#!/bin/sh\nexit 1\n")                              # la nueva se cae al abrir
        os.chmod(exe, 0o755)
        old = os.path.join(self.target, "VFXExplorer.exe")
        open(old, "w").write("#!/bin/sh\nexit 0\n")
        os.chmod(old, 0o755)
        with patch.object(su, "_alert"):
            rc = su.run_helper(["x", "--apply-update", "--target", self.target, "--pid", "0", "--token", "t2",
                                "--version", "9.9.9", "--stage-root", self.new, "--confirm-wait", "10"])
        self.assertEqual(rc, 5)
        self.assertIn("exit 0", open(old).read())                                  # volvió la anterior
        self.assertEqual(su.read_state(self.target)["status"], "rolled_back")
        self.data_intact()

    def test_refuses_foreign_folder(self):
        with patch.object(su, "_alert"):
            rc = su.run_helper(["x", "--apply-update", "--target", self.d, "--pid", "0", "--stage-root", self.new])
        self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
