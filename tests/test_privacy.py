"""Offline regression tests for provider isolation, permissions and usage data."""
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from gom import api, opencode, paths
from gom.config import Settings, SettingsError, load_config
from gom.constants import UTC
from gom.desktop import desktop_environment, forget_key, save_key
from gom.models import desk_stats


class PrivacyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for override in (
            patch.multiple(paths, KEYS_DIR=self.root / "keys", KEY_FILE=self.root / "legacy",
                           OPENCODE_CONFIG=self.root / "opencode.json"),
            patch.dict(os.environ, {}, clear=True),
            patch.dict(api._PRICING_CACHE, {}, clear=True),
        ):
            override.start()
            self.addCleanup(override.stop)

    def test_session_precedence_and_per_provider_removal(self):
        paths.atomic_write(paths.KEY_FILE, "legacy")
        os.environ["EXAMPLE_API_KEY"] = "environment"
        saved = save_key("example", "saved")
        self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
        self.assertEqual(saved.parent.stat().st_mode & 0o777, 0o700)
        info = {"session_key": "temporary", "api_key": "config"}
        self.assertEqual(opencode.provider_key("example", info), "temporary")
        info.pop("session_key")
        self.assertEqual(opencode.provider_key("example", info), "saved")
        self.assertTrue(forget_key("example"))
        self.assertFalse(forget_key("example"))
        self.assertEqual(opencode.provider_key("example", info), "environment")
        self.assertEqual(opencode.provider_key("opencode-go"), "legacy")
        self.assertEqual(opencode.provider_key("opencode-other"), "")
        self.assertEqual(opencode.provider_key("opencode"), "legacy")

    def test_keys_are_private_regular_files(self):
        path = save_key("one/two", "first")
        self.assertEqual(path.parent, paths.KEYS_DIR)
        self.assertNotEqual(path, paths.key_path("one_two"))
        path.chmod(0o644)
        self.assertEqual(opencode.provider_key("one/two"), "")
        path.chmod(0o600)
        paths.key_path("link").symlink_to(path)
        self.assertEqual(opencode.provider_key("link"), "")
        for name in ("", ".", "..", "auto", "bad\nname"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                save_key(name, "invalid")
        with self.assertRaises(ValueError):
            save_key("key", "invalid value")
        self.assertFalse(paths.valid_token("x" * 4097))

    def test_global_jsonc_and_relative_file_references(self):
        paths.atomic_write(self.root / "private", "example")
        cfg = paths.OPENCODE_CONFIG.with_suffix(".jsonc")
        cfg.write_text('''{
          // default model
          "model": "one/vendor/model",
          "provider": {"one": {"name": "a,} // b", "options": {
            "apiKey": "{file:private}", /* private file */
            "baseURL": "https://example.test/v1", // keep URL
          },},},
        }''', encoding="utf-8")
        self.assertEqual(opencode.config_path(), cfg)
        value = opencode.load_config()
        self.assertEqual(opencode.active_model(value)[:2], ("one", "vendor/model"))
        provider = opencode.providers(value)["one"]
        self.assertEqual(provider["api_key"], "example")
        self.assertEqual(provider["base_url"], "https://example.test/v1")
        self.assertEqual(provider["name"], "a,} // b")
        os.environ["GO_METER_OPENCODE_CONFIG"] = str(paths.OPENCODE_CONFIG)
        self.assertEqual(opencode.load_config(), {})

    def test_settings_file_and_language_priority(self):
        with patch.dict(os.environ, {"LC_ALL": "fr_FR.UTF-8", "LANG": "pl_PL.UTF-8"}):
            cfg = Settings.from_text("[monitor]\nlanguage = auto ; follow system\n")
        self.assertEqual((cfg.language, cfg.language_mode, cfg.network), ("en", "auto", "known"))
        for setting in ("network = bad", "provider = .."):
            with self.assertRaises(SettingsError):
                Settings.from_text("[monitor]\n" + setting)
        target = self.root / "other"
        target.write_text("unchanged", encoding="utf-8")
        target.chmod(0o644)
        link = self.root / "settings.ini"
        link.symlink_to(target)
        with self.assertRaises(SettingsError):
            load_config(settings_path=link)
        self.assertEqual(target.stat().st_mode & 0o777, 0o644)

    def test_child_environment(self):
        sample = {"DISPLAY": ":1", "LANG": "en_US", "SECRET_API_KEY": "test", "LC_OTHER_API_KEY": "test"}
        with patch.dict(os.environ, sample):
            self.assertEqual(desktop_environment(), {"DISPLAY": ":1", "LANG": "en_US"})

    @patch("gom.api.download_url")
    def test_bad_base_never_falls_back_to_public_provider(self, download):
        for pid in ("opencode", "getvibe", "openrouter", "custom"):
            for url in ("http://example.test/v1", "https://user@example.test", "https://[bad",
                        "https://example.test:0", "https://example.test:99999",
                        "https://example.test/?q=1", "https://example.test/#secret", "file:///tmp/x"):
                info = {"api_key": "test", "base_url": url}
                with self.subTest(provider=pid, url=url):
                    self.assertEqual(api.fetch_provider_snapshot(pid, info, lang="en", network="all"),
                                     (None, None, "invalid API URL"))
                    self.assertEqual(api.fetch_pricing(pid, info, network="all"), ({}, "", False))
        download.assert_not_called()

    @patch("gom.api.build_opener")
    def test_download_checks_url_and_headers_before_io(self, opener):
        for url, key in (("http://example.test/", "test"), ("https://example.test/", "a\nb"),
                         ("https://example.test/\n", "test")):
            with self.assertRaises(ValueError):
                api.download_url(url, key)
        opener.assert_not_called()
        self.assertEqual(api._origin("http://[::1]:8080/v1"), "http://[::1]:8080")
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = b"oversize"
        with self.assertRaises(ValueError):
            api.download_url("https://example.test/", "test", max_bytes=7)
        response.read.assert_called_once_with(8)

    @patch("gom.api.download_url")
    def test_custom_api_is_opt_in_and_confined_to_base(self, download):
        info = {"api_key": "test", "base_url": "https://custom.test/v1"}
        for pid in ("getvibe", "custom", "opencode", "openrouter"):
            api.fetch_provider_snapshot(pid, info)
            api.fetch_provider_snapshot(pid, {"api_key": "test"}, network="off")
            api.fetch_pricing(pid, info, network="off")
        download.assert_not_called()
        download.return_value = '{"balance_usd": "1.25"}'
        summary, rows, error = api.fetch_provider_snapshot("custom", info, network="all")
        self.assertEqual((summary["balance"], rows, error), (Decimal("1.25"), None, ""))
        download.assert_called_once_with("https://custom.test/v1/balance", "test", timeout=8)

    @patch("gom.api.download_url")
    def test_partial_usage_survives_balance_and_pricing_failures(self, download):
        denied = HTTPError("https://example.test", 401, "private details", {}, None)
        download.side_effect = [denied, '{"statistics":{"groups":[],"range":{"complete":false}}}', denied]
        summary, rows, error = api.fetch_provider_snapshot("getvibe", {"api_key": "test"}, lang="en")
        self.assertEqual(rows, [])
        self.assertTrue(summary["partial"])
        self.assertEqual(error, "401 · check key")
        self.assertNotIn("private", error)
        self.assertNotIn("balance", summary)

    def test_currency_catalog_and_missing_fields(self):
        payload = {"balance_infos": [{"currency": "CNY", "total_balance": 9},
                                     {"currency": "USD", "total_balance": 2}]}
        self.assertEqual(api.decode_generic_balance(json.dumps(payload)), Decimal("2"))
        with self.assertRaises(ValueError):
            api.decode_generic_balance('{"balance": 5, "currency":"EUR"}')
        with self.assertRaises(ValueError):
            api._subscription_balance('{"hard_limit_usd":10}', '{}')
        with self.assertRaises(ValueError):
            api.decode_catalog_pricing('{"opencode":{"models":{"m":{"cost":{"input":1,"output":2}}}}}',
                                       "opencode-go")
        with self.assertRaises(ValueError):
            api.decode_generic_balance('{"balance":"1e9999"}')
        rows, _ = api.decode_getvibe_usage('{"statistics":{"groups":[{"model":"m","day":"2026-01-01"}]}}')
        self.assertIsNone(rows[0].usd)

    def test_legacy_message_schema_special_filename_and_mixed_costs(self):
        ref = date(2026, 12, 22)
        now = int(datetime(2026, 12, 22, tzinfo=UTC).timestamp() * 1000)
        db = self.root / "history #1?.db"
        con = sqlite3.connect(str(db))
        try:
            con.execute("CREATE TABLE message(time_created INTEGER, data TEXT)")
            msg = {"role": "assistant", "providerID": "demo", "modelID": "m", "tokens": {"input": 7}}
            for item in (msg, dict(msg, cost=1.5), dict(msg, role="user")):
                con.execute("INSERT INTO message VALUES (?, ?)", (now, json.dumps(item)))
            con.commit()
        finally:
            con.close()
        before = db.read_bytes()
        rows = opencode.local_usage(db, ref=ref)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0].calls, rows[0].tokens, rows[0].usd), (2, 14, None))
        self.assertFalse(desk_stats(rows, {"today_cost": Decimal(9)}, ref)["use_cost"])
        self.assertEqual(db.read_bytes(), before)
