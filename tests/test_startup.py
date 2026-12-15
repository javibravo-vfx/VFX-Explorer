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
    def test_pipeline_placeholder_widths(self):
        from types import SimpleNamespace
        from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionComboBox
        from vfxexplorer.widgets import Icons
        from vfxexplorer.pipebar import PipelineBar
        app = QApplication.instance() or QApplication([])
        with patch.object(PipelineBar, "reload"):
            bar = PipelineBar(SimpleNamespace(icons=Icons(), pipeline=None))
        bar.setStyleSheet("QComboBox {border:1px solid gray; padding:4px 8px;}"
                          "QComboBox::drop-down {border:none; width:20px;}")
        bar.show()
        for width in (704, 620, bar.minimumSizeHint().width()):
            bar.resize(width, 34)
            app.processEvents()
            for cb in bar.cbs.values():
                option = QStyleOptionComboBox()
                cb.initStyleOption(option)
                rect = cb.style().subControlRect(QStyle.CC_ComboBox, option,
                                                 QStyle.SC_ComboBoxEditField, cb)
                label = cb.placeholderText()
                self.assertGreaterEqual(rect.width(), cb.fontMetrics().horizontalAdvance(label) + 4, label)
        bar.close()

    def test_address_bar_overflow(self):
        from PySide6.QtWidgets import QApplication
        from vfxexplorer.widgets import BreadcrumbBar, path_segments
        app = QApplication.instance() or QApplication([])
        bar = BreadcrumbBar()
        bar.setMinimumWidth(140)
        path = r"\\server\share\R&D\105\ERSO_5027_2500_WAN\3D\1_matchmove\1_projects\import"
        segments = [("This PC", "::thispc")] + path_segments(path)
        targets = []
        bar.navigate.connect(targets.append)
        bar.set_path(path)
        bar.show()
        with patch("os.scandir", side_effect=AssertionError("unexpected disk access")):
            for width in (2000, 520, 300, 740, 2000):
                bar.resize(width, 36)
                app.processEvents()
                app.processEvents()
                visible = [(b.text().replace("&&", "&"), b.toolTip()) for b, a in bar._parts if b.isVisible()]
                self.assertTrue(visible)
                self.assertEqual(visible, segments[-len(visible):])
                for button, arrow in bar._parts:
                    if button.isVisible():
                        self.assertGreaterEqual(button.width(), button.sizeHint().width())
                        self.assertTrue(arrow.isVisible())
                        self.assertLess(arrow.geometry().right(), width)
                hidden = segments[:-len(visible)]
                self.assertEqual(bar._more.isVisible(), bool(hidden))
                if width == 2000:
                    self.assertFalse(hidden)
                if width == 300:
                    self.assertTrue(hidden)
                if hidden:
                    self.assertEqual(bar._more.text(), "…")
                    menu = bar._more.menu()
                    menu.aboutToShow.emit()
                    targets.clear()
                    for action in menu.actions():
                        action.trigger()
                    self.assertEqual(targets, [p for _, p in reversed(hidden)])
        bar.resize(260, 36)
        bar.set_path(path, root=segments[4][1])
        bar._more.menu().aboutToShow.emit()
        self.assertEqual([a.toolTip() for a in bar._more.menu().actions()],
                         [p for _, p in reversed(segments[4:4 + bar._first])])
        bar.start_edit()
        self.assertEqual(bar.edit.text(), path)
        bar.close()

    def test_hover_after_proxy_reset(self):
        from unittest.mock import Mock
        from PySide6.QtCore import QEvent, QPointF, QSortFilterProxyModel, Qt
        from PySide6.QtGui import QMouseEvent, QStandardItem, QStandardItemModel
        from PySide6.QtWidgets import QApplication, QListView
        from shiboken6 import delete
        from vfxexplorer.core import Entry
        from vfxexplorer.hoverbox import HoverBox, ROLE_ENTRY

        app = QApplication.instance() or QApplication([])
        owner = Mock(cfg={"hover_box": True})
        owner.isActiveWindow.return_value = True
        owner.thumbs.can_thumb.return_value = True
        owner.thumbs.get.return_value = None
        owner.sys_icon.return_value = None
        owner.icons.folder.return_value = None
        box = HoverBox(owner)
        view = QListView()
        source = QStandardItemModel()
        proxy = QSortFilterProxyModel()
        proxy.setSourceModel(source)
        view.setModel(proxy)

        def populate(name):
            item = QStandardItem(name)
            item.setData(Entry("file", "", name, name, ext=".jpg"), ROLE_ENTRY)
            source.appendRow(item)

        populate("before.jpg")
        view.show()
        app.processEvents()
        pos = view.visualRect(proxy.index(0, 0)).center()
        point = view.viewport().mapToGlobal(pos)
        event = QMouseEvent(QEvent.MouseMove, QPointF(pos), QPointF(point),
                            Qt.NoButton, Qt.NoButton, Qt.NoModifier)
        with patch("vfxexplorer.hoverbox.QCursor") as cursor:
            cursor.pos.return_value = point
            box._event(view.viewport(), event)
            self.assertTrue(box.timer.isActive())
            source.clear()
            populate("after.jpg")
            view.doItemsLayout()
            box.timer.timeout.emit()
            self.assertEqual(owner.thumbs.get.call_args.args[0].name, "after.jpg")
            box.hide_box()
            box._event(view.viewport(), event)
            source.clear()
            box.timer.timeout.emit()
            owner.thumbs.get.assert_called_once()
            delete(view)
            box._fire()
            owner.thumbs.get.assert_called_once()
        box.close()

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

    def test_font_engine_args(self):
        import sys
        from unittest.mock import patch
        from vfxexplorer import startup_boost as sb
        with patch.object(sys, "platform", "win32"):
            self.assertEqual(sb.font_engine_args(["x"], {}), [])
            self.assertEqual(sb.font_engine_args(["x"], {}, setting="gdi"), ["-platform", "windows:fontengine=gdi"])
            self.assertEqual(sb.font_session(["x"], {}), ("qt default", "Default"))
            self.assertEqual(sb.font_session(["x"], {}, setting="gdi"), ("gdi", "Saved preference"))
            self.assertEqual(sb.font_session(["x"], {"VFX_FONT_ENGINE": "directwrite"}, setting="gdi"),
                             ("qt default", "Environment override"))
            self.assertEqual(sb.font_session(["x"], {"QT_QPA_PLATFORM": "offscreen"}),
                             ("qt platform override", "Qt platform override"))
            self.assertEqual(sb.font_engine_args(["x", "-platform=windows"], {}, setting="gdi"), [])
            self.assertEqual(sb.font_engine_args(["x"], {"VFX_FONT_ENGINE": "directwrite"}), [])
            self.assertEqual(sb.font_engine_args(["x"], {"QT_QPA_PLATFORM": "offscreen"}), [])
            self.assertEqual(sb.font_engine_args(["x", "-platform", "windows"], {}), [])
            self.assertEqual(sb.font_engine_args(["x"], {}, setting="directwrite"), [])
            self.assertEqual(sb.font_engine_args(["x"], {"VFX_FONT_ENGINE": "gdi"}, setting="directwrite"),
                             ["-platform", "windows:fontengine=gdi"])
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(sb.font_engine_args(["x"], {}), [])

    def test_settings_geometry_clamps_on_secondary_screens(self):
        from PySide6.QtCore import QRect, QPoint
        from vfxexplorer.settings_geometry import clamp_frame
        for area in (QRect(0, 0, 1920, 1040), QRect(-1600, -200, 1600, 860),
                     QRect(1920, 100, 1280, 720)):
            for corner in (area.topLeft(), area.topRight(), area.bottomLeft(), area.bottomRight()):
                target = clamp_frame(QRect(0, 0, 700, 600), area, corner)
                self.assertTrue(area.contains(target), (area, target))
            self.assertEqual(clamp_frame(QRect(0, 0, 700, 600), area, area.center()).size(),
                             QRect(0, 0, 700, 600).size())

    def test_settings_geometry_small_screen_scrolls_tabs(self):
        from PySide6.QtCore import QRect
        from PySide6.QtWidgets import QApplication, QDialog, QTabWidget, QVBoxLayout, QWidget, QLabel, QScrollArea
        from vfxexplorer.settings_geometry import fit_dialog_to_parent_screen
        app = QApplication.instance() or QApplication([])
        dlg = QDialog()
        layout = QVBoxLayout(dlg)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        for title in ("General", "Advanced"):
            page = QWidget()
            page.setMinimumSize(650, 700)
            tabs.addTab(page, title)
        tabs.setCurrentIndex(1)
        dlg.setMinimumWidth(600)
        footer = QLabel("OK / Cancel")
        layout.addWidget(footer)
        dlg.show()
        app.processEvents()
        area = QRect(0, 0, 800, 480)
        fit_dialog_to_parent_screen(dlg, tabs, area)
        app.processEvents()
        fit_dialog_to_parent_screen(dlg, tabs, area)
        self.assertTrue(area.contains(dlg.frameGeometry()), dlg.frameGeometry())
        self.assertEqual(tabs.currentIndex(), 1)
        self.assertEqual(tabs.tabText(1), "Advanced")
        self.assertIsInstance(tabs.widget(0), QScrollArea)
        self.assertTrue(footer.isVisible())
        dlg.close()

    def test_style_on_first_show(self):
        from PySide6.QtWidgets import QApplication, QLabel
        from vfxexplorer import startup_boost as sb
        QApplication.instance() or QApplication([])
        lbl = QLabel("x")
        sb.style_on_first_show(lbl, "color:red;")
        self.assertEqual(lbl.styleSheet(), "")
        lbl.show()
        QApplication.processEvents()
        self.assertEqual(lbl.styleSheet(), "color:red;")
        lbl.close()

    def test_missing_glyphs_reports_widget_text(self):
        from PySide6.QtWidgets import QApplication, QWidget, QToolButton, QHBoxLayout
        from vfxexplorer import startup_boost as sb
        QApplication.instance() or QApplication([])
        w = QWidget()
        QHBoxLayout(w).addWidget(QToolButton(text="+ \uff0b"))
        found = sb.missing_glyphs(w, has=lambda ch: ch != "\uff0b")
        self.assertEqual(list(found), ["U+FF0B \uff0b"])
        self.assertEqual(sb.missing_glyphs(w, has=lambda ch: True), {})


if __name__ == "__main__":
    unittest.main()
