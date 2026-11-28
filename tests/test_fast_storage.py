"""Fast-path regressions without Qt; real Qt and OpenImageIO run in the EXE selftest."""
import ast
import hashlib
import heapq
import importlib.util
import multiprocessing as mp
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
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
    tree = ast.parse((ROOT / 'vfxexplorer/imaging.py').read_text(encoding='utf-8'))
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
        tree = ast.parse((ROOT / 'vfxexplorer/imaging.py').read_text(encoding='utf-8'))
        manager = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ThumbManager')
        # una sola etapa: get() encola el pedido y una sola tarea por thumbnail lo resuelve (cola «lo último
        # primero»: _want_thumb arranca un _PullThumbTask solo para pedidos nuevos, nunca otra etapa de caché)
        want = next(n for n in manager.body if isinstance(n, ast.FunctionDef) and n.name == '_want_thumb')
        names = [n.id for n in ast.walk(want) if isinstance(n, ast.Name)]
        self.assertEqual(names.count('_PullThumbTask'), 1)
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


def methods_from(filename, classname, names, ns):
    """Execute the actual source methods with minimal doubles, no Qt required."""
    tree = ast.parse((ROOT / 'vfxexplorer' / filename).read_text(encoding='utf-8'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == classname)
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert {n.name for n in methods} == set(names)
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(ROOT / 'vfxexplorer' / filename), 'exec'), ns)
    return ns


def queue_harness():
    if importlib.util.find_spec('PySide6') is not None:
        from vfxexplorer import imaging
        manager = imaging.ThumbManager
    else:
        # Headless fallback: exercise precisely the same methods and runnable,
        # not a separately implemented version of the queue.
        tree = ast.parse((ROOT / 'vfxexplorer' / 'imaging.py').read_text(encoding='utf-8'))
        pull = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == '_PullThumbTask')
        ns = {'QRunnable': object, 'time': time, 'heapq': heapq,
              'load_thumbnail': Mock(side_effect=AssertionError('unexpected decode')), 'QImage': object}
        exec(compile(ast.Module(body=[pull], type_ignores=[]), 'imaging.py', 'exec'), ns)
        methods_from('imaging.py', 'ThumbManager', ('_want_thumb', '_take_thumb', 'cancel_pending'), ns)
        manager = type('HeadlessManager', (), {k: ns[k] for k in ('_want_thumb', '_take_thumb', 'cancel_pending')})
    started = []
    class Pool:
        def start(self, task, *a):
            started.append(task)
    pool = Pool()
    m = SimpleNamespace(storage_pools=SimpleNamespace(for_path=lambda p: pool, clear=lambda: None),
                        settings={}, _epoch=0, _prio=0, _pass=0, _pass_t=0.0, _want={}, _heaps={},
                        _want_lock=threading.Lock(), pending=set())
    m._take_thumb = manager._take_thumb.__get__(m)
    want = lambda k, bump=False: manager._want_thumb(m, k, SimpleNamespace(path='/n/' + k), bump)
    take = lambda: manager._take_thumb(m, pool, m._epoch)
    return manager, m, pool, started, want, take


class ThumbQueueTests(unittest.TestCase):
    def test_latest_screen_first_in_paint_order_without_duplicates(self):
        _, _, _, started, want, take = queue_harness()
        for k in ('a', 'b', 'c'):              # primera pantalla
            want(k)
        time.sleep(.06)
        for k in ('x', 'y'):                   # pantalla nueva tras el scroll
            want(k)
        time.sleep(.06)
        want('b', True)                        # «b» vuelve a verse: sube
        want('z', True)                        # «z» ya lo está haciendo un hilo: nada
        self.assertEqual(len(started), 5)      # una tarea por pedido nuevo, ninguna duplicada
        self.assertEqual([take()[0] for _ in range(5)], ['b', 'x', 'y', 'a', 'c'])
        self.assertIsNone(take())

    def test_old_runnable_cannot_steal_new_generation(self):
        manager, m, pool, started, want, take = queue_harness()
        want('old')
        stale = started[0]
        manager.cancel_pending(m)
        want('new')
        m.pending.add('new')
        # A runnable dequeued by Qt before clear() may only now enter run().
        # No cache_dir/signals on m: if it tries to decode or emit, test fails.
        stale.run()
        self.assertIn('new', m._want)
        self.assertIn('new', m.pending)
        self.assertIsNone(manager._take_thumb(m, pool, 0))
        self.assertEqual(take()[0], 'new')
        self.assertIsNone(take())

    def test_old_turn_cannot_steal_same_key_requeued(self):
        manager, m, pool, started, want, take = queue_harness()
        want('same')
        self.assertEqual(take()[0], 'same')  # already running when cancelled
        manager.cancel_pending(m)
        want('same')
        self.assertIsNone(manager._take_thumb(m, pool, 0))
        self.assertEqual(take()[0], 'same')
        self.assertEqual(started[-1].epoch, m._epoch)


class PrewarmTests(unittest.TestCase):
    def test_remote_local_and_unknown_mappings(self):
        from vfxexplorer import storage
        with patch.object(storage, 'IS_WIN', True), \
             patch.object(storage, 'local_names', return_value={'pc', 'pc.example', 'localhost', '127.0.0.1'}), \
             patch.object(storage, '_mapped_unc', side_effect=lambda r: {
                 'T:': r'\\PC\w\folder', 'E:': r'\\nas\library', 'U:': None}[r]), \
             patch.object(storage, '_share_path', side_effect=AssertionError('prewarm must not resolve shares')), \
             patch.object(storage, '_same_file', side_effect=AssertionError('prewarm must not open files')):
            self.assertFalse(storage.should_prewarm('T:'))
            self.assertTrue(storage.should_prewarm('E:'))
            self.assertFalse(storage.should_prewarm('U:'))
            self.assertFalse(storage.should_prewarm(r'\\PC.EXAMPLE.\w'))
            self.assertFalse(storage.should_prewarm(r'\\localhost\w'))
            self.assertTrue(storage.should_prewarm(r'\\nas\library'))
            self.assertFalse(storage.should_prewarm(None))
            self.assertFalse(storage.should_prewarm(r'C:\ordinary-path'))

    def test_prewarm_classification_only_on_background_and_deduplicated(self):
        from vfxexplorer import storage
        ns = methods_from('mainwindow.py', 'MainWindow', ('_prewarm_network_decoders',),
                          {'__package__': 'vfxexplorer'})
        fake = SimpleNamespace(cfg={'library_roots': ['E:/a', 'T:/a', 'C:/a']},
                               all_panes=[SimpleNamespace(tabs=[{'path': 'E:/b'}, {'path': 'T:/b'}])])
        targets = []
        with patch.dict(sys.modules, {'vfxexplorer.imaging': SimpleNamespace(HAS_OIIO=True)}), \
             patch.object(threading, 'Thread', side_effect=lambda **kw: SimpleNamespace(start=lambda: targets.append(kw['target']))), \
             patch.object(core, 'net_root', side_effect=lambda p: None if p.startswith('C:') else p[:2]) as classify, \
             patch.object(storage, 'should_prewarm', side_effect=lambda r: r == 'E:') as should, \
             patch.object(media_process, 'call') as call:
            ns['_prewarm_network_decoders'](fake)
            classify.assert_not_called()
            call.assert_not_called()
            self.assertEqual(len(targets), 1)
            targets[0]()
            self.assertEqual([c.args[0] for c in should.call_args_list], ['E:', 'T:'])
            call.assert_called_once_with('os', 'getpid', (), preview=True, storage='E:/a', _timeout=30)


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.timers = []
        self.path = '/nas/folder'
        self.key = os.path.normcase(os.path.normpath(self.path))
        ns = methods_from('library_ui.py', 'LibrarySidebar',
                          ('_cancel_retry', '_retry_later', '_retry', '_listed', 'reload'),
                          {'_nk': lambda p: os.path.normcase(os.path.normpath(p or '')),
                           'os': os, 'Qt': SimpleNamespace(UserRole=256, gray=0),
                           'QTimer': SimpleNamespace(singleShot=lambda ms, owner, cb: self.timers.append((ms, cb))),
                           'QTreeWidgetItem': lambda *a: Mock()})
        self.it = Mock()
        self.it.childCount.return_value = 0
        self.it.isExpanded.return_value = True
        self.side = SimpleNamespace(_retries={}, _retry_tickets={}, _find=Mock(return_value=self.it),
                                    _lister=SimpleNamespace(request=Mock()),
                                    tree=SimpleNamespace(itemAt=Mock(), _trace_path=None, clear=Mock(), addTopLevelItem=Mock()),
                                    _anchored=lambda top, fn: fn(), _fill=Mock(), roots=lambda: [], sync=Mock())
        for name in ('_cancel_retry', '_retry_later', '_retry', '_listed', 'reload'):
            setattr(self.side, name, ns[name].__get__(self.side))

    def test_success_invalidates_timer_and_marks_loaded(self):
        self.side._listed(self.path, None)
        self.side._listed(self.path, ['child'])
        self.it.setData.assert_called_with(0, 257, True)
        self.side._fill.assert_called_once_with(self.it, self.path, ['child'])
        self.assertFalse(self.side._retries)
        self.assertFalse(self.side._retry_tickets)
        self.timers[0][1]()
        self.side._lister.request.assert_not_called()

    def test_stale_timer_does_not_consume_new_cycle(self):
        self.side._listed(self.path, None)
        old = self.timers[-1][1]
        self.side._listed(self.path, [])
        self.side._listed(self.path, None)
        old()
        self.assertIn(self.key, self.side._retry_tickets)
        self.side._lister.request.assert_not_called()
        self.timers[-1][1]()
        self.side._lister.request.assert_called_once_with(self.path)

    def test_backoff_coalesces_and_stops_after_eight(self):
        for _ in range(8):
            self.side._listed(self.path, None)
            self.side._listed(self.path, None)  # duplicate failure before timer
            self.timers[-1][1]()
        self.side._listed(self.path, None)
        self.assertEqual([ms for ms, cb in self.timers], [2000, 4000, 8000, 16000, 30000, 30000, 30000, 30000])
        self.assertEqual(self.side._lister.request.call_count, 8)
        self.assertFalse(self.side._retries)
        self.assertFalse(self.side._retry_tickets)
        self.it.setData.assert_called_with(0, 257, False)

    def test_reload_and_removed_path_invalidate_pending_timer(self):
        self.side._listed(self.path, None)
        self.side.reload()
        self.timers[-1][1]()
        self.side._lister.request.assert_not_called()
        self.side._listed(self.path, None)
        self.side._find.return_value = None
        self.timers[-1][1]()
        self.side._lister.request.assert_not_called()
        self.assertFalse(self.side._retries)
        self.assertFalse(self.side._retry_tickets)

    def test_collapsed_without_placeholder_clears_retry_state(self):
        self.side._listed(self.path, None)
        self.it.isExpanded.return_value = False
        self.timers[-1][1]()
        self.side._lister.request.assert_not_called()
        self.assertFalse(self.side._retries)
        self.assertFalse(self.side._retry_tickets)


if __name__ == '__main__':
    mp.freeze_support()
    unittest.main(verbosity=2)
