"""Testy renderowania (offscreen), widgetu i integracji UI."""
import sys
import tempfile
import time
import unittest
from decimal import Decimal
from pathlib import Path

from PyQt5.QtWidgets import QApplication

from gom import paths
from gom.app import sample_data
from gom.config import Settings
from gom.desktop import conky_text, desktop_exec_arg, startup, tooltip, tray_badge
from gom.models import desk_stats
from gom.render import desk_height, desk_image, png, tray_image
from gom.ui import Dashboard, theme

class RenderAndUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        theme(cls.app)
        cls.raw = (paths.APP_DIR / "settings.ini").read_text(encoding="utf-8")
        cls.cfg = Settings.from_text(cls.raw.replace("# language = auto", "language = pl"))

    def stats(self, limits=None):
        rows, summary = sample_data(time.time())
        if limits:
            summary["limits"] = limits
        return desk_stats(rows, summary)

    def test_desk_and_tray(self):
        stamp = time.time()
        stats = self.stats()
        image = desk_image(self.cfg, stats, stamp, "DEMO", stamp, "GetVibeAPI", "gpt-5.2")
        self.assertEqual(image.width(), 336)
        self.assertEqual(image.height(), desk_height(self.cfg))
        self.assertEqual(desk_height(self.cfg), 436)
        self.assertTrue(png(image).startswith(b"\x89PNG"))
        no_models = Settings.from_text(self.raw.replace("top_models = 3", "top_models = 0"))
        self.assertEqual(
            desk_image(no_models, stats, stamp, "ONLINE", stamp, "OpenCode", "").height(),
            desk_height(no_models),
        )
        self.assertEqual(desk_height(no_models), 286)
        limits = [
            {"key": k, "used": used, "reset": stamp + 3600, "blocked": False}
            for k, used in (("rolling", 12), ("weekly", 40), ("monthly", 80))
        ]
        lim_stats = self.stats(limits)
        lim_img = desk_image(self.cfg, lim_stats, stamp, "ONLINE", stamp, "OpenCode Go", "glm-5.3")
        self.assertEqual(lim_img.height(), desk_height(self.cfg, 3))
        self.assertEqual(lim_img.height(), 578)
        for scale in (0.65, 0.9, 1.5):
            scaled = Settings.from_text(self.raw.replace("scale = 1.0", f"scale = {scale}"))
            im = desk_image(scaled, {}, stamp, "ŁĄCZENIE", 0, "OpenCode", "")
            self.assertEqual(im.width(), round(336 * scale))
            self.assertEqual(im.height(), round(desk_height(scaled) * scale))
        for value in ("—", "$5", "$4,94", "144,3 tys."):
            self.assertFalse(tray_image(self.cfg, value, size=22).isNull())

    def test_cost_fallback_and_badge(self):
        stamp = time.time()
        tokens = {"calls_today": 5, "tokens_today": 12000, "cache_today": 0,
                  "tokens_week": 50000, "tokens_month": 90000, "use_cost": False,
                  "series": [Decimal(0)] * 6 + [Decimal(1)], "token_series": [0] * 6 + [12000],
                  "labels": ["1"] * 7, "models": {}, "limits": [], "prev": Decimal(0)}
        image = desk_image(self.cfg, tokens, stamp, "ONLINE", stamp, "Dostawca X", "")
        self.assertTrue(png(image).startswith(b"\x89PNG"))
        self.assertEqual(tray_badge(self.cfg, tokens)[0], "12.0k")
        self.assertEqual(tray_badge(self.cfg, {"balance": Decimal("4.94")})[0], "$4.94")
        self.assertEqual(tray_badge(self.cfg, {}), ("—", self.cfg.secondary))

    def test_balance_tile_tooltip_and_tray_distinguish_zero_key_budget(self):
        summary = {"balance": Decimal("12.34"), "account_balance": Decimal("12.34"),
                   "key_allowance": True, "key_remaining": Decimal(0), "spend_limit": Decimal(5)}
        stats = desk_stats([], summary)
        w = Dashboard(self.cfg, True)
        w.set_data([], stats, summary, "GetVibeAPI", "")
        tile = w.tiles["balance"]
        self.assertEqual((tile.title, tile.value, tile.sub), ("BALANCE", "$12.34", "Key left $0.00 / $5.00"))
        self.assertEqual(tray_badge(self.cfg, stats)[0], "$0.00")
        tip = tooltip(self.cfg, stats, "ONLINE", 0)
        self.assertIn("Balance   ·   $12.34", tip)
        self.assertIn("Key limit left   ·   $0.00", tip)
        self.assertIn("Key limit   ·   $5.00", tip)
        self.assertFalse(desk_image(self.cfg, stats, time.time(), "ONLINE", 0).isNull())
        limited = {"balance": Decimal(0), "allowance": True, "spend_limit": Decimal(5)}
        stats = desk_stats([], limited)
        w.set_data([], stats, limited, "GetVibeAPI", "")
        self.assertEqual((tile.title, tile.value, tile.sub), ("KEY LIMIT LEFT", "$0.00", "Key limit $5.00"))
        self.assertNotIn("Balance", tooltip(self.cfg, stats, "ONLINE", 0))

    def test_compact_and_empty_error_states(self):
        stamp = time.time()
        compact = Settings.from_text(self.raw.replace("# compact = no", "compact = yes"))
        self.assertEqual(desk_height(compact), 230)
        image = desk_image(compact, self.stats(), stamp, "ONLINE", stamp, "GetVibeAPI", "model")
        self.assertEqual(image.height(), 230)
        self.assertTrue(png(image).startswith(b"\x89PNG"))
        err_stats = dict(self.stats())
        err_stats.update({"error": "401 · check key", "hint": "Settings → Change key"})
        err_image = desk_image(self.cfg, err_stats, stamp, "ERROR", stamp, "GetVibeAPI", "model")
        self.assertTrue(png(err_image).startswith(b"\x89PNG"))
        empty = desk_stats([], {})
        empty.update({"error": "", "hint": ""})
        self.assertTrue(png(desk_image(self.cfg, empty, stamp, "ONLINE", 0, "OpenCode", "")).startswith(b"\x89PNG"))
        tip = tooltip(self.cfg, {**self.stats(), "usage_source": "local", "partial": True},
                      "ONLINE", stamp, "Dostawca", "model")
        self.assertIn("local OpenCode database", tip)
        self.assertIn("Partial data", tip)

    def test_conky_and_tooltip(self):
        text = conky_text(self.cfg, 336, 436)
        self.assertNotIn("@", text)
        self.assertIn("minimum_width = 336, maximum_width = 336", text)
        self.assertIn("minimum_height = 436", text)
        self.assertNotIn("sticky", text)
        self.assertIn("xinerama_head = 0", text)
        sticky = Settings.from_text(self.raw.replace("# show_only_main_screen = yes", "show_only_main_screen = no"))
        sticky_text = conky_text(sticky, 336, 436)
        self.assertIn("sticky", sticky_text)
        self.assertNotIn("xinerama_head = 0", sticky_text)
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "bad.in"
            template.write_text("x = @UNKNOWN@", encoding="utf-8")
            with self.assertRaises(ValueError):
                conky_text(self.cfg, 1, 1, template)
        stamp = time.time()
        sample_rows, sample_summary = sample_data(stamp)
        sample_summary["balance"] = Decimal("4.94")
        sample_summary["account_balance"] = Decimal("4.94")
        sample_summary["prices"] = {
            name: {"input": Decimal("0.0185"), "output": Decimal("0.0629"), "source": "getvibe"}
            for name in ("gpt-5.2", "deepseek-v4.1", "claude-sonnet-4.6")
        }
        stats = desk_stats(sample_rows, sample_summary)
        tip = tooltip(self.cfg, stats, "ONLINE", stamp, "GetVibeAPI", "gpt-5.2")
        self.assertIn("OpenCode", tip)
        self.assertIn("GetVibeAPI", tip)
        self.assertIn("Balance", tip)
        self.assertIn("$4.94", tip)
        self.assertIn("Today UTC", tip)
        self.assertIn("Prices / 1M", tip)
        self.assertIn("out $0.0629", tip)
        en = Settings.from_text(self.raw.replace("# language = auto", "language = en"))
        tip_en = tooltip(en, stats, "ONLINE", stamp, "GetVibeAPI", "model")
        self.assertIn("Balance", tip_en)
        self.assertIn("$4.94", tip_en)
        self.assertIn("Provider", tip_en)
        lim = self.stats([{"key": "rolling", "used": 50, "reset": stamp + 1800, "blocked": False}])
        self.assertIn("50%", tooltip(self.cfg, lim, "ONLINE", stamp, "OpenCode Go", ""))

    def test_startup_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            auto = Path(tmp) / "autostart" / "go-meter.desktop"
            startup(True, autostart_path=auto, meter_path="/opt/go meter/meter.py")
            content = auto.read_text(encoding="utf-8")
            self.assertIn(f'Exec="{sys.executable}" -B "/opt/go meter/meter.py" --autostart', content)
            self.assertEqual(auto.stat().st_mode & 0o777, 0o600)
            startup(False, autostart_path=auto, meter_path="/opt/go meter/meter.py")
            self.assertFalse(auto.exists())
        self.assertEqual(desktop_exec_arg("/home/user/x"), '"/home/user/x"')
        self.assertEqual(desktop_exec_arg("/a b/$x%"), '"/a b/\\\\$x%%"')
        with self.assertRaises(ValueError):
            desktop_exec_arg("line\nbreak")

    def test_dashboard_tabs(self):
        w = Dashboard(self.cfg, True)
        self.assertEqual(w.tabs.count(), 3)
        self.assertEqual(w.tabs.tabText(0), "Models")
        self.assertEqual(w.tabs.tabText(1), "Days")
        self.assertEqual(w.period.count(), 3)
        rows, summary = sample_data(time.time())
        summary["prices"] = {
            name: {"input": Decimal("0.0185"), "output": Decimal("0.0629"), "source": "getvibe"}
            for name in ("gpt-5.2", "deepseek-v4.1", "claude-sonnet-4.6")
        }
        stats = desk_stats(rows, summary)
        w.set_data(rows, stats, summary, "GetVibeAPI", "gpt-5.2")
        self.assertEqual(w.provider_label.text(), "GetVibeAPI")
        self.assertGreater(w.table.rowCount(), 0)
        self.assertEqual(w.table.columnCount(), 8)
        self.assertTrue(any("/" in (w.table.item(r, 6).text() if w.table.item(r, 6) else "")
                            for r in range(w.table.rowCount())))
        self.assertEqual(w.stats_bar.values[0], "128")
        w.tabs.setCurrentIndex(1)
        self.assertEqual(w.table.rowCount(), 1)
        w.period.setCurrentIndex(1)
        self.assertEqual(w.table.rowCount(), 7)
        w.tabs.setCurrentIndex(2)
        self.assertGreater(w.table.rowCount(), 0)
        w.set_language("en")
        self.assertEqual(w.tabs.tabText(0), "Models")
        self.assertEqual(w.tiles["balance"].title, "BALANCE")


if __name__ == "__main__":
    unittest.main()
