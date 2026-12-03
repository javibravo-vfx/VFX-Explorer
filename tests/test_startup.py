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


if __name__ == "__main__":
    unittest.main()
