"""Testy renderowania (offscreen) i widgetu szczegółów."""
import tempfile
import time
import unittest
from decimal import Decimal
from pathlib import Path

from PyQt5.QtWidgets import QApplication

from gom import paths
from gom.app import sample_data
from gom.config import Settings
from gom.desktop import conky_text, desktop_exec_arg, startup, tooltip
from gom.models import desk_stats
from gom.render import desk_height, desk_image, png, tray_image
from gom.ui import Dashboard, theme


class RenderAndUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        theme(cls.app)
        cls.cfg = Settings.from_text((paths.APP_DIR / "settings.ini").read_text(encoding="utf-8"))
        cls.meters, cls.data = sample_data(time.time())

    def test_desk_and_tray(self):
        stamp = time.time()
        actual = {"available": True, "currency": "USD", "today": Decimal("0.25"), "prev": Decimal("0"),
                  "week": Decimal("0.25"), "month": Decimal("0.25"),
                  "series": [Decimal("0")] * 6 + [Decimal("0.25")],
                  "labels": ["14", "15", "16", "17", "18", "19", "20"], "source": "test"}
        balance = {"available": Decimal("3.52"), "balance": Decimal("3.52"),
                   "billing_mode": "prepaid", "mode": "pay-as-you-go",
                   "currency": "USD", "source": "test"}
        stats = desk_stats(self.data, actual, balance)
        self.assertEqual(stats["api"] + stats["member"], 1112)
        image = desk_image(self.cfg, self.meters, stamp, stats, "DEMO", stamp)
        self.assertEqual(image.width(), 336)
        self.assertEqual(image.height(), desk_height(self.cfg))
        self.assertEqual(desk_height(self.cfg), 622)
        self.assertTrue(png(image).startswith(b"\x89PNG"))
        no_models = Settings.from_text(
            (paths.APP_DIR / "settings.ini").read_text(encoding="utf-8").replace(
                "top_models = 3", "top_models = 0"
            )
        )
        self.assertEqual(desk_image(no_models, self.meters, stamp, stats, "ONLINE", stamp).height(), 507)
        for value in (None, 0, 9, 10, 11, 100):
            self.assertFalse(tray_image(self.cfg, value, 22).isNull())
        for scale in (0.65, 0.9, 1.5):
            scaled = Settings.from_text(
                (paths.APP_DIR / "settings.ini").read_text(encoding="utf-8").replace(
                    "scale = 1.0", f"scale = {scale}"
                )
            )
            im = desk_image(scaled, {}, stamp, None, "ŁĄCZĘ", 0)
            self.assertEqual(im.width(), round(336 * scale))
            self.assertEqual(im.height(), round(desk_height(scaled) * scale))

    def test_conky_and_helpers(self):
        text = conky_text(self.cfg, 336, 622)
        self.assertNotIn("@", text)
        self.assertIn("minimum_width = 336, maximum_width = 336", text)
        self.assertIn("minimum_height = 622", text)
        self.assertNotIn("sticky", text)
        self.assertIn("xinerama_head = 0", text)
        sticky = Settings.from_text(
            (paths.APP_DIR / "settings.ini").read_text(encoding="utf-8").replace(
                "# show_only_main_screen = yes", "show_only_main_screen = no"
            )
        )
        sticky_text = conky_text(sticky, 336, 622)
        self.assertIn("sticky", sticky_text)
        self.assertNotIn("xinerama_head = 0", sticky_text)
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "bad.in"
            template.write_text("x = @UNKNOWN@", encoding="utf-8")
            with self.assertRaises(ValueError):
                conky_text(self.cfg, 1, 1, template)
        tooltip_text = tooltip(self.cfg, self.meters, time.time(),
                               desk_stats(self.data, None, {"available": Decimal("3.52")}),
                               "DEMO", time.time())
        self.assertIn("93%", tooltip_text)
        self.assertIn("Saldo konta", tooltip_text)
        self.assertIn("$3,52", tooltip_text)
        self.assertIn("Z konta", tooltip_text)
        self.assertNotIn("@", tooltip_text)
        en = Settings.from_text(
            (paths.APP_DIR / "settings.ini").read_text(encoding="utf-8").replace(
                "# language = pl", "language = en"
            )
        )
        en_text = tooltip(en, self.meters, time.time(),
                          desk_stats(self.data, None, {"available": Decimal("3.52")}),
                          "DEMO", time.time())
        self.assertIn("Account balance", en_text)
        self.assertIn("$3.52", en_text)
        self.assertIn("Go usage", en_text)
        stamp = time.time()
        en_stats = desk_stats(self.data, None, {"available": Decimal("3.52")})
        en_image = desk_image(en, self.meters, stamp, en_stats, "DEMO", stamp)
        self.assertEqual(en_image.width(), 336)
        self.assertEqual(en_image.height(), desk_height(en))
        self.assertTrue(png(en_image).startswith(b"\x89PNG"))
        self.assertEqual(desktop_exec_arg("/home/kai/x"), '"/home/kai/x"')
        self.assertEqual(desktop_exec_arg("/a b/$x%"), '"/a b/\\$x%%"')

    def test_startup_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            auto = Path(tmp) / "autostart" / "go-meter.desktop"
            startup(True, autostart_path=auto, meter_path="/opt/go meter/meter.py")
            content = auto.read_text(encoding="utf-8")
            self.assertIn('Exec=/usr/bin/python3 -B "/opt/go meter/meter.py" --autostart', content)
            self.assertEqual(auto.stat().st_mode & 0o777, 0o600)
            startup(False, autostart_path=auto, meter_path="/opt/go meter/meter.py")
            self.assertFalse(auto.exists())

    def test_dashboard_tabs(self):
        w = Dashboard(self.cfg, True)
        w.set_rows(self.data)
        w.meters = self.meters
        w.update_clock(time.time())
        for i, count in enumerate([8, 6, 1, 6, 2, 1, 3]):
            w.tabs.setCurrentIndex(i)
            self.assertEqual(w.table.rowCount(), count)
            self.assertFalse(w.grab().isNull())
        w.tabs.setCurrentIndex(5)
        w.period.setCurrentIndex(3)
        self.assertEqual(w.table.rowCount(), 90)
        w.tabs.setCurrentIndex(1)
        w.drill(0, 0)
        self.assertEqual(w.tabs.currentIndex(), 0)
        self.assertEqual(w.table.rowCount(), 1)
        w.set_language("en")
        self.assertEqual(w.tabs.tabText(0), "Models")
        self.assertEqual(w.refresh.text(), "Refresh")
        self.assertEqual(w.period.itemText(0), "Today · UTC")
        w.set_language("pl")
        self.assertEqual(w.tabs.tabText(0), "Modele")
        w.set_rows(None)
        self.assertEqual(w.table.rowCount(), 0)
        w.close()
        w.deleteLater()


if __name__ == "__main__":
    unittest.main()
