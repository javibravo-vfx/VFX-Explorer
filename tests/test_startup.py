"""Focused startup checks, run in a separate Python process by CI."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from vfxexplorer.core import Config
from vfxexplorer import imaging, startup_trace


class StartupTests(unittest.TestCase):
    def test_pdf_is_lazy_and_works(self):
        self.assertNotIn("pypdfium2", sys.modules)
        self.assertTrue(imaging.HAS_PDF)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(imaging.pdf_page_count(os.path.join(d, "missing.pdf")), 0)
            self.assertIn("pypdfium2", sys.modules)
            import pypdfium2 as pdfium
            p = os.path.join(d, "test.pdf")
            doc = pdfium.PdfDocument.new()
            doc.new_page(400, 300).close()
            doc.save(p)
            doc.close()
            self.assertEqual(imaging.pdf_page_count(p), 1)
            img = imaging.pdf_render(p, 0, 200)
            self.assertFalse(img.isNull())
            self.assertEqual(img.width(), 200)

    def test_config_write_only_when_needed(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "config.json")
            cfg = Config(p)
            with patch.object(cfg, "save", wraps=cfg.save) as save:
                cfg.save_if_changed()
                self.assertEqual(save.call_count, 1)
                cfg.save_if_changed()
                self.assertEqual(save.call_count, 1)
                cfg["workspace_current"] = "Changed"
                cfg.save_if_changed()
                self.assertEqual(save.call_count, 2)
                self.assertEqual(Config(p)["workspace_current"], "Changed")
                cfg.save_if_changed()
                self.assertEqual(save.call_count, 2)
                with open(p, "w", encoding="utf-8") as f:
                    f.write("invalid")
                cfg.save_if_changed()
                self.assertEqual(save.call_count, 3)
                self.assertEqual(Config(p)["workspace_current"], "Changed")

    def test_stack_helper_does_not_change_return_or_order(self):
        class Stack:
            def __init__(self):
                self.pages = []
            def addWidget(self, page):
                self.pages.append(page)
                return len(self.pages) - 1
        for enabled in (False, True):
            s = Stack()
            with patch.object(startup_trace, "_ENABLED", enabled), patch.object(startup_trace, "_STACK_TIMINGS", []):
                self.assertEqual(startup_trace.add_page(s, "a", "first"), 0)
                self.assertEqual(startup_trace.add_page(s, "b", "second"), 1)
                self.assertEqual(s.pages, ["a", "b"])
                self.assertEqual(len(startup_trace._STACK_TIMINGS), 2 if enabled else 0)
                if enabled:
                    self.assertIn("first", startup_trace.stack_report())
                    self.assertIn("second", startup_trace.stack_report())


    def test_hover_box_is_lazy_and_hands_off_first_event(self):
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication, QMainWindow, QListView
        from vfxexplorer import hoverbox
        app = QApplication.instance() or QApplication([])
        window = QMainWindow()
        window.cfg = {"hover_box": False}
        view = QListView(window)
        proxy = hoverbox.LazyHoverBox(window)
        proxy.attach(view)
        evt = QMouseEvent(QEvent.MouseMove, QPointF(2, 2), QPointF(2, 2),
                          Qt.NoButton, Qt.NoButton, Qt.NoModifier)
        with patch.object(hoverbox, "HoverBox") as create:
            proxy.hide_box()
            proxy.eventFilter(view.viewport(), evt)
            create.assert_not_called()
            window.cfg["hover_box"] = True
            proxy.eventFilter(view.viewport(), evt)
            create.assert_called_once_with(window)
            create.return_value.attach.assert_called_once_with(view)
            create.return_value._event.assert_called_once_with(view.viewport(), evt)
            proxy.hide_box()
            create.return_value.hide_box.assert_called_once_with(keep_timer=False)
        window.close()

    def test_ui_font_pick_matches_full_font_list(self):
        from PySide6.QtGui import QFontDatabase
        from PySide6.QtWidgets import QApplication
        from vfxexplorer import widgets
        QApplication.instance() or QApplication([])
        fams = set(QFontDatabase.families())
        expected = next((f for f in widgets.UI_FONTS if f in fams), None)
        self.assertEqual(widgets.pick_ui_font(), expected)
        self.assertIsNone(widgets.pick_ui_font(("VFX Explorer no such font 123",)))

    def test_native_lib_prefetch_finds_numpy_and_only_reads(self):
        import sys
        from vfxexplorer import startup_boost as sb
        files = sb.native_lib_files()
        low = [f.lower() for f in files]
        self.assertTrue(any("multiarray_umath" in f for f in low), files[:5])
        self.assertTrue(any("openimageio" in f for f in low), files[:5])
        first_oiio = next(i for i, f in enumerate(low) if "openimageio" in f)
        self.assertTrue(all("openimageio" not in f for f in low[:first_oiio]))   # NumPy primero
        before = set(sys.modules)
        t = sb.prefetch_native_libs()
        t.join(60)
        self.assertTrue(sb.stats["done"])
        self.assertGreater(sb.stats["bytes"], 1 << 20)
        self.assertFalse({m for m in set(sys.modules) - before if m.split(".")[0] in ("numpy", "OpenImageIO")})

    def test_warm_ui_font_matches_pick(self):
        from PySide6.QtWidgets import QApplication
        from vfxexplorer import startup_boost as sb
        QApplication.instance() or QApplication([])
        self.assertEqual(sb.warm_ui_font(), sb.pick_ui_font())
        self.assertEqual(sb.ui_font(), sb.pick_ui_font())

    def test_startup_window_text_is_in_ui_font(self):
        """Un carácter que la fuente no tiene obliga a Qt a buscar en otras fuentes (lento en frío)."""
        import sys
        if sys.platform != "win32":
            self.skipTest("Segoe UI only on Windows")
        from PySide6.QtGui import QFont, QFontMetrics
        from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QAbstractButton, QTabBar, QLineEdit,
                                       QGroupBox, QComboBox)
        app = QApplication.instance() or QApplication([])
        from vfxexplorer.widgets import apply_dark, ui_font
        apply_dark(app)
        from vfxexplorer.mainwindow import MainWindow
        w = MainWindow()
        fm = QFontMetrics(QFont(ui_font() or "Segoe UI", 9))
        missing = {}
        for c in w.findChildren(QWidget):
            texts = []
            if isinstance(c, (QLabel, QAbstractButton)):
                texts.append(c.text())
            if isinstance(c, QTabBar):
                texts += [c.tabText(i) for i in range(c.count())]
            if isinstance(c, QLineEdit):
                texts += [c.placeholderText(), c.text()]
            if isinstance(c, QGroupBox):
                texts.append(c.title())
            if isinstance(c, QComboBox):
                texts += [c.itemText(i) for i in range(c.count())]
            for t in texts:
                for ch in t or "":
                    if ord(ch) > 0x7e and not ch.isspace() and not fm.inFontUcs4(ord(ch)):
                        missing.setdefault(f"U+{ord(ch):04X} {ch}", f"{type(c).__name__} {t[:30]!r}")
        w.close()
        self.assertEqual(missing, {})


if __name__ == "__main__":
    unittest.main()
