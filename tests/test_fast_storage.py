"""Fast-path regressions without Qt; real Qt and OpenImageIO run in the EXE selftest."""
import ast
import hashlib
import multiprocessing as mp
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vfxexplorer import core, media_process

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = {'cs': 'lin709', 'chroma': False, 'sidecar': True, 'ffmpeg': None}

class FakeImage:
    reads = []
    hits = set()
    def __init__(self, path=None):
        self.path = path
        self.reads.append(path)
    def isNull(self):
        return self.path not in self.hits


def thumbnail_functions():
    tree = ast.parse((ROOT / 'vfxexplorer/imaging.py').read_text())
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('_thumb_cache_path', 'load_thumbnail')]
    ns = {'os': os, 'hashlib': hashlib, 'QImage': FakeImage, 'net_root': core.net_root,
          'VIDEO_EXTS': core.VIDEO_EXTS, 'QT_FAST': set(), 'OIIO_EXTS': set(), 'HAS_OIIO': False}
    exec(compile(ast.Module(body=functions, type_ignores=[]), '<thumbnail functions>', 'exec'), ns)
    return ns


def _no_qt_init():
    pass


class FastPathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        core.NET_FAKE_ROOTS.add(self.tmp.name)
        self.addCleanup(core.NET_FAKE_ROOTS.discard, self.tmp.name)
        FakeImage.reads = []
        FakeImage.hits = set()
        self.ns = thumbnail_functions()

    def check_cached(self, e, mt, size):
        sig = f"{e.thumb_source()}|{mt}|{size}|{SETTINGS['cs']}|{SETTINGS['chroma']}|v2"
        cache = os.path.join('cache', hashlib.sha1(sig.encode('utf-8')).hexdigest() + '.jpg')
        FakeImage.hits.add(cache)
        with patch('os.stat', side_effect=AssertionError('cached hit accessed source')):
            image = self.ns['load_thumbnail'](e, SETTINGS, 'cache', None)
        self.assertEqual(image.path, cache)
        self.assertEqual(FakeImage.reads, [cache])

    def test_cached_file_without_stat(self):
        e = core.group_files(self.tmp.name, [('sky.hdr', 123, 100.0)])[0]
        self.check_cached(e, 100.0, 123)

    def test_sequence_uses_middle_frame_not_aggregate_stamp(self):
        e = core.group_files(self.tmp.name, [('p.1001.exr', 1, 300.), ('p.1002.exr', 2, 200.), ('p.1003.exr', 3, 400.)])[0]
        self.assertEqual((e.thumb_mtime, e.thumb_size), (200., 2))
        self.check_cached(e, 200., 2)

    def test_miss_does_not_repeat_same_cache_read(self):
        p = Path(self.tmp.name) / 'x.png'
        p.write_bytes(b'x')
        st = p.stat()
        e = core.group_files(self.tmp.name, [(p.name, st.st_size, st.st_mtime)])[0]
        self.ns['load_thumbnail'](e, SETTINGS, 'cache', None)
        self.assertEqual(len([r for r in FakeImage.reads if r is not None]), 1)

    def test_local_source_retains_original_stat(self):
        e = core.group_files(self.tmp.name, [('local.png', 1, 1.)])[0]
        core.NET_FAKE_ROOTS.discard(self.tmp.name)
        with patch('os.stat', side_effect=OSError('missing')) as stat:
            self.ns['load_thumbnail'](e, SETTINGS, 'cache', None)
        stat.assert_called_once_with(e.path)
        self.assertEqual(FakeImage.reads, [None])

    def test_known_online_does_not_wait_or_report_offline(self):
        with core._NET_LOCK:
            core._NET[self.tmp.name] = {'ok': True, 't': time.monotonic() - 31, 'busy': False, 'ev': threading.Event()}
        gate = threading.Event()
        entered = threading.Event()
        def slow(path):
            entered.set(); gate.wait(3); return True
        try:
            with patch('os.path.isdir', side_effect=slow):
                start = time.monotonic()
                self.assertTrue(core.reachable(self.tmp.name))
                self.assertLess(time.monotonic() - start, .2)
                self.assertTrue(entered.wait(1))
                self.assertTrue(core.reachable(self.tmp.name))
                gate.set()
                self.assertTrue(core._NET[self.tmp.name]['ev'].wait(1))
        finally:
            gate.set()
            with core._NET_LOCK:
                core._NET.pop(self.tmp.name, None)

    def test_one_task_no_cache_handoff(self):
        tree = ast.parse((ROOT / 'vfxexplorer/imaging.py').read_text())
        manager = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ThumbManager')
        get = next(n for n in manager.body if isinstance(n, ast.FunctionDef) and n.name == 'get')
        names = [n.id for n in ast.walk(get) if isinstance(n, ast.Name)]
        self.assertEqual(names.count('ThumbTask'), 1)
        attrs = [n.attr for n in ast.walk(manager) if isinstance(n, ast.Attribute)]
        self.assertNotIn('cache_pool', attrs)
        self.assertNotIn('_cache_miss', attrs)

    def test_z_four_preview_workers_without_native_dependencies(self):
        # Real processes, simultaneous jobs on one remote root.
        root = self.tmp.name
        results, errors = [], []
        barrier = threading.Barrier(4)
        media_process.configure_preview_threads(4)
        def run():
            try:
                barrier.wait(3)
                results.append(media_process.call('time', 'sleep', (1.5,), preview=True, storage=root, _timeout=15))
            except Exception as e:
                errors.append(e)
        with patch.object(media_process, '_init', _no_qt_init):
            threads = [threading.Thread(target=run) for _ in range(4)]
            for t in threads: t.start()
            try:
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and media_process.worker_counts()['preview'] < 4:
                    time.sleep(.02)
                self.assertEqual(media_process.worker_counts()['preview'], 4)
                for t in threads: t.join(16)
                self.assertFalse(errors)
                self.assertEqual(len(results), 4)
            finally:
                media_process.shutdown()
                for t in threads: t.join(3)
        self.assertFalse(mp.active_children())

if __name__ == '__main__':
    mp.freeze_support()
    unittest.main(verbosity=2)
