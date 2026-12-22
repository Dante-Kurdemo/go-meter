"""GetVibe billing tests with isolated credentials and mocked HTTP."""
import json
import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from gom import api, opencode, paths
from gom.desktop import forget_key, save_key
from gom.models import desk_stats


class BalanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for override in (
            patch.object(paths, "KEYS_DIR", Path(tmp.name) / "keys"),
            patch.dict(os.environ, {}, clear=True),
            patch.dict(api._PRICING_CACHE, {}, clear=True),
            patch("gom.api.download_url", side_effect=self.download),
        ):
            override.start()
            self.addCleanup(override.stop)
        self.calls = []
        self.primary = {"allowance": True, "balanceUsd": "1.25", "spendLimit": 10, "limitWindow": "day",
                        "spendMonthUsd": 20, "spendTodayUsd": 2, "requestsToday": 7}
        self.account = {"allowance": False, "balanceUsd": "40.50", "spendTodayUsd": 99, "spendLimit": 100}

    def download(self, url, token, timeout):
        self.calls.append((url, token))
        if url.endswith("/api/key/usage"):
            payload = self.primary if token == "primary" else self.account
            if isinstance(payload, Exception):
                raise payload
            return json.dumps(payload)
        if "/v1/usage?" in url:
            return '{"statistics":{"groups":[]}}'
        return "{}"

    def snapshot(self, network="known", **info):
        summary, rows, error = api.fetch_provider_snapshot(
            "getvibe", dict(info, session_key="primary"), network=network)
        self.assertEqual((rows, error), ([], ""))
        return summary

    def test_account_balance_does_not_replace_primary_usage_or_key_budget(self):
        paths.atomic_write(paths.KEYS_DIR / "getvibe-account", "account")
        summary = self.snapshot()
        self.assertEqual(self.calls[1], ("https://getvibeapi.com/api/key/usage", "account"))
        self.assertEqual([token for url, token in self.calls], ["primary", "account", "primary", "primary"])
        self.assertEqual(summary["limit_window"], "day")
        stats = desk_stats(None, summary)
        self.assertEqual(stats["balance_kind"], "account")
        self.assertFalse(stats["allowance"])
        self.assertTrue(stats["key_allowance"])
        self.assertEqual(stats["account_balance"], Decimal("40.50"))
        self.assertEqual(stats["balance"], stats["account_balance"])
        self.assertEqual(stats["key_remaining"], Decimal("1.25"))
        self.assertEqual(stats["spend_limit"], Decimal(10))
        self.assertEqual(stats["requests_today_api"], 7)
        self.assertEqual((stats["today"], stats["calendar_month_cost"]), (Decimal(2), Decimal(20)))

    def test_zero_account_and_zero_key_left_are_known(self):
        os.environ["GETVIBE_ACCOUNT_API_KEY"] = "account"
        self.primary["balanceUsd"] = self.account["balanceUsd"] = 0
        summary = self.snapshot()
        self.assertEqual(summary["account_balance"], Decimal(0))
        self.assertEqual(summary["key_remaining"], Decimal(0))

    def test_missing_duplicate_or_unsafe_key_skips_the_extra_request(self):
        for token in ("", "primary", "invalid value"):
            with self.subTest(token=token):
                self.calls.clear()
                os.environ["GETVIBE_ACCOUNT_API_KEY"] = token
                summary = self.snapshot()
                self.assertIsNone(summary["account_balance"])
                self.assertEqual(summary["key_remaining"], Decimal("1.25"))
                self.assertEqual(len(self.calls), 3)
        path = paths.KEYS_DIR / "getvibe-account"
        paths.atomic_write(path, "public", mode=0o644)
        del os.environ["GETVIBE_ACCOUNT_API_KEY"]
        self.assertIsNone(self.snapshot()["account_balance"])

    def test_primary_account_balance_needs_no_override(self):
        os.environ["GETVIBE_ACCOUNT_API_KEY"] = "account"
        self.primary = {"balanceUsd": "0", "allowance": False}
        summary = self.snapshot()
        self.assertEqual(summary["account_balance"], Decimal(0))
        self.assertIsNone(summary["key_remaining"])
        self.assertFalse(summary["key_allowance"])
        self.assertEqual(len(self.calls), 3)

    def test_optional_failure_or_second_allowance_keeps_the_primary_limit(self):
        os.environ["GETVIBE_ACCOUNT_API_KEY"] = "account"
        for response in (OSError("private"), {}, {"balanceUsd": "NaN"},
                         {"balanceUsd": 50, "currency": "EUR"},
                         {"balanceUsd": 50, "allowance": True, "spendLimit": 100},
                         {"balanceUsd": 50, "allowance": "false"}):
            with self.subTest(response=response):
                self.account = response
                summary = self.snapshot()
                self.assertIsNone(summary["account_balance"])
                self.assertTrue(summary["allowance"])
                self.assertEqual(summary["balance_kind"], "key_allowance")
                self.assertEqual(summary["balance"], Decimal("1.25"))
                self.assertNotIn("private", str(summary))

    def test_account_lookup_is_restricted_even_with_custom_network_enabled(self):
        paths.atomic_write(paths.KEYS_DIR / "getvibe-account", "file")
        with patch.object(paths, "read_api_key_file") as read_key:
            self.assertEqual(api.fetch_provider_snapshot("getvibe", network="off"), (None, None, ""))
            self.assertFalse(self.calls)
            for url in ("https://custom.test", "https://getvibeapi.com:444", "http://localhost:8000"):
                self.assertIsNone(self.snapshot(network="all", base_url=url)["account_balance"])
            read_key.assert_not_called()
        os.environ["GETVIBE_ACCOUNT_API_KEY"] = "account"
        self.snapshot(network="all", base_url="https://getvibeapi.com.example.test")
        self.assertEqual({token for url, token in self.calls}, {"primary"})
        self.snapshot(network="all", base_url="https://api.getvibeapi.com/v1")
        self.assertIn(("https://api.getvibeapi.com/api/key/usage", "account"), self.calls)

    def test_provider_ids_do_not_claim_the_reserved_account_credentials(self):
        os.environ["GETVIBE_ACCOUNT_API_KEY"] = "account"
        path = paths.KEYS_DIR / "getvibe-account"
        paths.atomic_write(path, "private")
        for pid in ("getvibe-account", "getvibe_account", "GetVibe.Account"):
            self.assertEqual(opencode.provider_key(pid), "")
        save_key("getvibe-account", "ordinary")
        self.assertEqual(opencode.provider_key("getvibe-account"), "ordinary")
        forget_key("getvibe-account")
        self.assertEqual(path.read_text(), "private")
