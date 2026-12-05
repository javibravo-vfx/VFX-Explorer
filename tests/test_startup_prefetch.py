"""Pure-stdlib tests of the opt-in startup prefetch diagnostic."""
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vfxexplorer import startup_boost as sb


class PrefetchTests(unittest.TestCase):
    def test_default_and_off_flag(self):
        self.assertTrue(sb.prefetch_enabled(["VFXExplorer.exe", "--startup-timing"]))
        self.assertFalse(sb.prefetch_enabled(["VFXExplorer.exe", "--startup-no-prefetch"]))
        with patch.object(sb, "native_lib_files") as discover, patch.object(sb, "_read_all") as read:
            self.assertIsNone(sb.prefetch_native_libs(enabled=False, detailed=True))
            discover.assert_not_called()
            read.assert_not_called()
        summary, details, current = sb.prefetch_snapshot()
        self.assertEqual((summary["enabled"], summary["done"], summary["files"]), (False, True, 0))
        self.assertEqual(details, ())
        self.assertIsNone(current)
        self.assertIn("Disabled", sb.prefetch_report((summary, details, current)))

    def test_strategy_flags_and_legacy_order(self):
        self.assertEqual(sb.prefetch_strategy(["x"]), "priority")
        for mode in sb.PREFETCH_STRATEGIES:
            self.assertEqual(sb.prefetch_strategy(["x", "--startup-prefetch=" + mode]), mode)
        self.assertEqual(sb.prefetch_strategy(["x", "--startup-prefetch=legacy", "--startup-no-prefetch"]), "off")
        self.assertEqual(sb.prefetch_strategy(["x", "--startup-prefetch=unknown"]), "priority")
        root = "package"
        names = [
            os.path.join(root, "numpy", "random", "_generator.pyd"),
            os.path.join(root, "numpy", "_core", "_multiarray_umath.pyd"),
            os.path.join(root, "numpy.libs", "libscipy_openblas64_-hash.dll"),
            os.path.join(root, "OpenImageIO", "bin", "OpenImageIO.dll"),
            os.path.join(root, "OpenImageIO", "bin", "OpenEXR_v_3_5_2_OpenImageIO_v3_2.dll"),
            os.path.join(root, "OpenImageIO", "bin", "tiff.dll"),
        ]
        self.assertEqual(sb.select_prefetch_paths(names, "legacy"), names)
        self.assertEqual(sb.select_prefetch_paths(names, "priority"),
                         [names[i] for i in (2, 1, 3, 4, 0, 5)])
        self.assertEqual(sb.select_prefetch_paths(names, "selective"),
                         [names[i] for i in (2, 1, 3, 4)])
        self.assertEqual(sb.select_prefetch_paths(names, "off"), [])

    def test_selective_worker_never_opens_unselected_files(self):
        with tempfile.TemporaryDirectory() as d:
            paths = [os.path.join(d, name) for name in
                     ("_generator.pyd", "_multiarray_umath.pyd", "libscipy_openblas64_hash.dll", "OpenImageIO.dll")]
            for path in paths:
                with open(path, "wb") as f:
                    f.write(b"x" * 131072)
            t = sb.prefetch_native_libs(detailed=True, paths=paths, strategy="selective")
            t.join(5)
            self.assertFalse(t.is_alive())
            summary, rows, _ = sb.prefetch_snapshot()
            self.assertEqual(summary["strategy"], "selective")
            self.assertEqual(summary["candidates"], 4)
            self.assertEqual(summary["planned"], 3)
            self.assertEqual(summary["first_path"], paths[2])
            self.assertEqual([row[0] for row in rows], [paths[i] for i in (2, 1, 3)])
            self.assertEqual(summary["files"], 3)

    def test_detailed_report_includes_success_skip_and_error(self):
        with tempfile.TemporaryDirectory() as d:
            large = os.path.join(d, "numpy.dll")
            small = os.path.join(d, "small.dll")
            missing = os.path.join(d, "missing.dll")
            for path, data in [(large, b"x" * 131072), (small, b"x")]:
                with open(path, "wb") as f:
                    f.write(data)
            t = sb.prefetch_native_libs(detailed=True, paths=[large, small, missing])
            t.join(5)
            self.assertFalse(t.is_alive())
            snapshot = sb.prefetch_snapshot()
            summary, entries, current = snapshot
            self.assertTrue(summary["done"])
            self.assertEqual((summary["files"], summary["bytes"]), (1, 131072))
            self.assertEqual(len(entries), 3)
            self.assertEqual(entries[0][0], large)
            self.assertEqual(entries[0][1], 131072)
            self.assertEqual(entries[0][-1], "ok")
            self.assertEqual(entries[1][-1], "small/skip")
            self.assertEqual(entries[2][-1], "stat: FileNotFoundError")
            self.assertTrue(all(x >= 0 for row in entries for x in row[2:5]))
            self.assertIsNone(current)
            report = sb.prefetch_report(snapshot)
            self.assertIn("numpy.dll", report)
            self.assertIn("not loader or AV-exclusive", report)

    def test_no_wait_when_open_stalls(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "slow.dll")
            with open(p, "wb") as f:
                f.write(b"x" * 131072)
            waiting, release = threading.Event(), threading.Event()
            real_open = open

            def slow_open(*args, **kwargs):
                waiting.set()
                if not release.wait(5):
                    raise OSError("test timed out")
                return real_open(*args, **kwargs)

            with patch.object(sb, "open", slow_open, create=True):
                t = sb.prefetch_native_libs(detailed=True, paths=[p])
                try:
                    self.assertTrue(waiting.wait(2))
                    snapshot = sb.prefetch_snapshot()
                    self.assertFalse(snapshot[0]["done"])
                    self.assertEqual(snapshot[2][:2], (p, "open"))
                    self.assertIn("In progress", sb.prefetch_report(snapshot))
                    self.assertIn("Partial", sb.prefetch_report(snapshot))
                finally:
                    release.set()
                    t.join(5)
            self.assertFalse(t.is_alive())
            self.assertTrue(sb.prefetch_snapshot()[0]["done"])

    def test_normal_prefetch_has_no_per_file_details(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "native.dll")
            with open(p, "wb") as f:
                f.write(b"x" * 131072)
            t = sb.prefetch_native_libs(paths=[p])
            t.join(5)
            self.assertFalse(t.is_alive())
            self.assertEqual(sb.prefetch_snapshot()[0]["files"], 1)
            self.assertEqual(sb.prefetch_snapshot()[1], ())


if __name__ == "__main__":
    unittest.main()
