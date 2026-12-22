"""Integration tests for the coordinator and Qt with no real user data or HTTP."""
import json
import os
import tempfile
import threading
import time
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt5.QtWidgets import (
    QApplication, QComboBox, QDialog, QPlainTextEdit, QPushButton, QSpinBox, QTabWidget,
)

from gom import paths
from gom.app import Monitor
from gom.config import Settings
from gom.desktop import Desktop, configure, tooltip
from gom.models import Usage, desk_stats, today
from gom.ui import Dashboard


class MonitorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.settings = self.root / "settings/settings.ini"
        self.settings.parent.mkdir()
        self.settings.write_text(
            "[monitor]\nlanguage = en\nnetwork = off\n[tray]\nenabled = no\n[desktop]\nmode = off\n",
            encoding="utf-8")
        for override in (
            patch.multiple(paths, OPENCODE_CONFIG=self.root / "opencode.json",
                           OPENCODE_DB=self.root / "missing.db", AUTOSTART=self.root / "auto.desktop",
                           SETTINGS=self.settings, KEYS_DIR=self.root / "keys", KEY_FILE=self.root / "legacy"),
            patch.dict(os.environ, {"DISPLAY": "", "LANG": "en_US.UTF-8"}),
            patch("gom.app.fetch_provider_snapshot", return_value=(None, None, "")),
            patch("gom.desktop.Tray.update"),
        ):
            override.start()
            self.addCleanup(override.stop)

    def monitor(self, demo=False, local_only=False):
        monitor = Monitor(self.qt, SimpleNamespace(demo=demo, autostart=False, local_only=local_only), self.root)
        monitor.timer.stop()
        self.addCleanup(monitor.window.hide)
        self.addCleanup(monitor.close)
        return monitor

    def wait_for_local(self, monitor):
        stop = time.monotonic() + 3
        while monitor.local_pending and time.monotonic() < stop:
            time.sleep(0.005)
            monitor.tick()
        self.assertFalse(monitor.local_pending)

    @patch("gom.app.opencode.load_config")
    @patch("gom.app.opencode.local_usage")
    def test_demo_is_isolated_and_second_launch_shows_window(self, usage, config):
        paths.OPENCODE_CONFIG.write_text('{"model":"personal/secret"}', encoding="utf-8")
        m = self.monitor(demo=True)
        with patch.object(m.window, "bring") as bring:
            (self.root / "show").touch()
            m.tick()
            m.tick()
            bring.assert_called_once()
        usage.assert_not_called()
        config.assert_not_called()
        self.assertFalse((self.root / "show").exists())
        status = json.loads((self.root / "status.json").read_text(encoding="utf-8"))
        self.assertEqual((status["provider"], status["usage_source"]), ("getvibe", "demo"))
        self.assertNotIn("personal", str(status))
        self.assertIsNone(status["api_updated"])

    def test_local_read_in_background_and_failure_clears_previous_rows(self):
        waiting, release = threading.Event(), threading.Event()

        def read(days):
            waiting.set()
            release.wait(2)
            return [Usage(today(), "p", "m", calls=1, tin=3, tout=4)]

        with patch("gom.app.opencode.local_usage", side_effect=read) as usage:
            m = self.monitor()
            self.assertTrue(waiting.wait(2))
            self.assertTrue(m.local_pending)
            m.tick()
            usage.assert_called_once_with(days=30)
            release.set()
            self.wait_for_local(m)
        self.assertEqual(m.window.badge.text(), "LOCAL")
        self.assertEqual(m.window.table.item(0, 5).text(), "—")
        self.assertEqual(m.window.stats_bar.values[-1], "—")
        self.assertIn("Tokens", m.window.tiles["today"].title)
        self.assertIn("local OpenCode database", m.window.note.text())
        status_file = self.root / "status.json"
        status = json.loads(status_file.read_text(encoding="utf-8"))
        self.assertEqual(status["tokens_today"], 7)
        self.assertEqual(status["updated"], m.local_time)
        self.assertIsNone(status["today_cost"])
        self.assertEqual(status_file.stat().st_mode & 0o777, 0o600)
        m.refresh()
        self.wait_for_local(m)
        self.assertIsNone(m.current_rows())
        self.assertEqual(m.window.badge.text(), "ERROR")
        self.assertEqual(m.window.tiles["today"].value, "—")
        self.assertIsNone(json.loads(status_file.read_text())["calls_today"])
        self.assertIn("GO_METER_OPENCODE_DB", m.window.note.text())

    def test_switch_drops_late_responses_and_partial_results(self):
        rows = [Usage(today(), p, "model", calls=n) for n, p in enumerate(("a", "b"), 1)]
        with patch("gom.app.opencode.local_usage", return_value=rows):
            m = self.monitor()
            self.wait_for_local(m)
        m.set_provider("a")
        old_version = m.version
        self.assertEqual(m.current_rows()[0].provider, "a")
        m.set_provider("b")
        m.responses.put((old_version, "a", {"balance": Decimal(999)}, rows[:1], ""))
        m.accept(time.time())
        self.assertIsNone(m.snapshot)
        self.assertEqual(m.current_rows()[0].provider, "b")
        m.provider_rows = [Usage(today(), "b", "stale", calls=42)]
        m.responses.put((m.version, "b", {"balance": Decimal(2)}, None, "HTTP 500"))
        m.tick()
        self.assertEqual(m.current_rows(), rows[1:])
        self.assertEqual(m.window.badge.text(), "ONLINE")
        m.responses.put((m.version, "b", None, [], "HTTP 500"))
        m.tick()
        self.assertEqual(m.current_rows(), [])
        self.assertIsNone(m.snapshot)
        self.assertEqual(m.window.tiles["balance"].value, "—")

    def test_config_reload_invalidates_pending_request_for_same_provider(self):
        paths.OPENCODE_CONFIG.write_text('{"model":"a/m","provider":{"a":{}}}', encoding="utf-8")
        m = self.monitor()
        self.wait_for_local(m)
        version = m.version
        m.session_keys = {"a": "test", "b": "other"}
        paths.OPENCODE_CONFIG.write_text(json.dumps({
            "model": "a/m", "provider": {"a": {"options": {"baseURL": "https://new.test/v1"}}},
        }))
        m.responses.put((version, "a", {"balance": Decimal(42)}, None, ""))
        m.tick()
        self.assertGreater(m.version, version)
        self.assertIsNone(m.snapshot)
        self.assertEqual(m.session_keys, {"b": "other"})

    def test_session_keys_stay_separate_and_are_not_persisted(self):
        m = self.monitor()
        self.wait_for_local(m)
        with patch("gom.app.key_dialog", side_effect=[("first", False), ("second", False)]):
            m.login("a")
            m.login("b")
        self.assertEqual(m.session_keys, {"a": "first", "b": "second"})
        self.assertFalse(paths.KEYS_DIR.exists())
        self.assertNotIn("first", self.settings.read_text())
        self.assertNotIn("second", (self.root / "status.json").read_text())

    def test_local_only_overrides_saved_settings_without_reading_keys(self):
        self.settings.write_text("[monitor]\nlanguage=en\nnetwork=all\n[desktop]\nmode=off\n")
        paths.OPENCODE_CONFIG.write_text(json.dumps({
            "model": "getvibe/m", "provider": {"getvibe": {"options": {"apiKey": "{file:secret}"}}},
        }))
        with patch("gom.app.fetch_provider_snapshot") as fetch, patch("gom.opencode._plain_secret") as secret:
            m = self.monitor(local_only=True)
            self.wait_for_local(m)
            m.refresh()
            self.wait_for_local(m)
            self.assertEqual(m.cfg.network, "all")
            self.assertIn("local usage only", m.window.sync.text())
            self.assertFalse(m.pending)
            fetch.assert_not_called()
            secret.assert_not_called()
        self.assertIn("network=all", self.settings.read_text())

    def test_settings_tab_sync_and_provider_target(self):
        cfg = Settings.from_text("[monitor]\nlanguage=auto")
        app = SimpleNamespace(
            window=Dashboard(cfg, False), cfg=cfg, raw="[monitor]\nlanguage=auto\n# keep this\n",
            provider_list=[("a", "First"), ("b", "Second")], selected_provider="a", demo=False,
            apply=Mock(), login=Mock(),
        )

        def interact(dialog):
            tabs = dialog.findChild(QTabWidget)
            boxes = dialog.findChildren(QComboBox)
            provider = next(box for box in boxes if box.findData("b") >= 0)
            provider.setCurrentIndex(provider.findData("b"))
            buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
            from gom.i18n import tr
            buttons[tr(cfg.language, "change_key")].click()
            app.login.assert_called_once_with("b", dialog)
            tabs.setCurrentIndex(1)
            raw = dialog.findChild(QPlainTextEdit)
            self.assertIn("provider = b", raw.toPlainText())
            raw.appendPlainText("[desktop]\ntop_models = 7")
            tabs.setCurrentIndex(0)
            self.assertEqual(dialog.findChild(QSpinBox).value(), 7)
            buttons[tr(cfg.language, "apply")].click()

        with patch.object(QDialog, "exec_", interact):
            configure(app)
        saved = app.apply.call_args.args[0]
        self.assertIn("# keep this", saved)
        self.assertEqual(Settings.from_text(saved).language_mode, "auto")
        self.assertEqual(Settings.from_text(saved).count, 7)

    def test_qt_panel_resizes_when_limits_arrive(self):
        desktop = Desktop(Settings(mode="window", language="en"), lambda: None, self.root)
        self.addCleanup(desktop.close)
        now = time.time()
        desktop.update({}, now, "CONNECTING", 0)
        height = desktop.card.height()
        limits = [{"key": "rolling", "reset": now + 60, "used": 50}]
        desktop.update({"limits": limits}, now + 2, "ONLINE", now)
        self.assertGreater(desktop.card.height(), height)
        self.assertEqual(desktop.card.height(), desktop.card.pixmap().height())
        desktop.update({}, now + 4, "ERROR", 0)
        self.assertEqual(desktop.card.height(), height)

    def test_status_distinguishes_account_balance_and_exhausted_key(self):
        monitor = self.monitor()
        summary = {"balance": Decimal("19.75"), "account_balance": Decimal("19.75"),
                   "key_allowance": True, "key_remaining": Decimal(0), "spend_limit": Decimal(5)}
        stats = desk_stats([], summary)
        stats["usage_source"] = "api"
        monitor._write_status(stats, "ONLINE", summary, time.time())
        out = json.loads((self.root / "status.json").read_text())
        self.assertEqual(out["balance"], out["account_balance"])
        self.assertEqual((out["balance"], out["key_remaining"], out["spend_limit"]), (19.75, 0, 5))
        self.assertEqual((out["balance_kind"], out["allowance"], out["key_allowance"]),
                         ("account", False, True))

    def test_missing_activity_never_looks_like_zero_usage(self):
        cfg = Settings(language="en")
        summary = {"today_cost": Decimal(3), "month_cost": Decimal(90)}
        stats = desk_stats(None, summary)
        tip = tooltip(cfg, stats, "PARTIAL", 0)
        self.assertIn("today $3.00", tip)
        self.assertIn("30 days —", tip)
        self.assertNotIn("0 requests", tip)
        self.assertNotIn("$—", tip)
        window = Dashboard(cfg, False)
        window.set_data(None, stats, summary, "Example", "")
        self.assertEqual(window.tiles["month"].value, "—")
        self.assertEqual(window.tiles["today"].value, "$3.00")

    def test_tray_rebuild_does_not_duplicate_provider_changes(self):
        m = self.monitor()
        self.wait_for_local(m)
        m.set_provider = Mock()
        for i in range(4):
            m.tray.set_providers([("a", "Name " + str(i))], "auto")
        m.tray.provider_actions["a"].trigger()
        m.set_provider.assert_called_once_with("a")
