"""Testy czystej logiki: ustawienia, OpenCode, adaptery API, model, formatowanie."""
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch

from gom import opencode, paths
from gom.api import (
    NoRedirect, decode_catalog_pricing, decode_generic_balance, decode_getvibe_key_usage,
    decode_getvibe_pricing, decode_getvibe_usage, decode_opencode_billing,
    decode_opencode_limits, decode_openrouter_credits, decode_openrouter_pricing,
    provider_kind, safe_error, _subscription_balance,
)
from gom.app import display_name, sample_data
from gom.config import Settings, SettingsError, edit_value, load_config
from gom.constants import UTC
from gom.i18n import requests_phrase
from gom.format import compact, number, price, price_short, usd
from gom.models import Usage, desk_stats, group, price_for, total, within

class SettingsTests(unittest.TestCase):
    def raw_default(self):
        return (paths.APP_DIR / "settings.ini").read_text(encoding="utf-8")

    @patch.dict(os.environ, {"LANG": "pl_PL.UTF-8", "LC_ALL": "", "LC_MESSAGES": ""})
    def test_defaults(self):
        cfg = Settings.from_text(self.raw_default())
        self.assertEqual(cfg.interval, 60)
        self.assertEqual(cfg.provider, "auto")
        self.assertEqual(cfg.language, "pl")
        self.assertEqual(cfg.scale, 1.0)
        self.assertEqual(cfg.count, 3)
        self.assertTrue(cfg.show_only_main_screen)
        self.assertFalse(cfg.compact)
        self.assertEqual(cfg.levels, (75, 90))

    def test_provider_language_and_main_screen(self):
        base = self.raw_default()
        explicit = Settings.from_text(base.replace("# provider = auto", "provider = getvibe"))
        self.assertEqual(explicit.provider, "getvibe")
        en = Settings.from_text(base.replace("# language = auto", "language = en"))
        self.assertEqual(en.language, "en")
        off = Settings.from_text(base.replace("# show_only_main_screen = yes", "show_only_main_screen = no"))
        self.assertFalse(off.show_only_main_screen)
        for bad in ("de", "zly provider", "a" * 100):
            with self.assertRaises(SettingsError):
                Settings.from_text(base.replace("# language = auto", "language = " + bad))
        with self.assertRaises(SettingsError):
            Settings.from_text(base.replace("# provider = auto", "provider = zly provider"))

    def test_language_auto_and_compact(self):
        base = self.raw_default()
        with patch.dict(os.environ, {"LANG": "en_US.UTF-8", "LC_ALL": "", "LC_MESSAGES": ""}):
            cfg = Settings.from_text(base)
            self.assertEqual(cfg.language, "en")
        with patch.dict(os.environ, {"LANG": "pl_PL.UTF-8", "LC_ALL": "", "LC_MESSAGES": ""}):
            cfg = Settings.from_text(base)
            self.assertEqual(cfg.language, "pl")
        compact = Settings.from_text(base.replace("# compact = no", "compact = yes"))
        self.assertTrue(compact.compact)

    def test_colors_and_invalid(self):
        cfg = Settings.from_text(self.raw_default())
        self.assertEqual(cfg.color(0), cfg.green)
        self.assertEqual(cfg.color(80), cfg.orange)
        self.assertEqual(cfg.color(95), cfg.red)
        self.assertEqual(cfg.color(None), cfg.secondary)
        base = self.raw_default()
        for text in (
            base.replace("interval = 60", "interval = 5"),
            base.replace("used_levels = 75,90", "used_levels = 90,75"),
            base.replace("green = #55E5AE", "green = zielony"),
            base.replace("scale = 1.0", "scale = 9.0"),
        ):
            with self.assertRaises(SettingsError):
                Settings.from_text(text)

    def test_edit_and_load(self):
        src = "# komentarz\n[monitor]\nprovider = auto\n"
        out = edit_value(src, "monitor", "provider", "getvibe")
        self.assertIn("provider = getvibe", out)
        self.assertIn("# komentarz", out)
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "go-meter" / "settings.ini"
            settings.parent.mkdir(mode=0o700)
            settings.write_text(self.raw_default(), encoding="utf-8")
            raw, cfg = load_config(demo=False, settings_path=settings)
            self.assertEqual(cfg.provider, "auto")
            self.assertEqual(settings.stat().st_mode & 0o777, 0o600)
            settings.write_text("[monitor]\ninterval = 1\n", encoding="utf-8")
            messages = []
            raw, cfg = load_config(demo=False, settings_path=settings, warn=messages.append)
            self.assertEqual(cfg.interval, 60)
            self.assertEqual(cfg.network, "off")
            self.assertTrue(messages)


class OpenCodeTests(unittest.TestCase):
    def test_active_model_and_provider_names(self):
        cfg = {
            "model": "getvibe/deepseek-v4.1-flash-1214-fast",
            "provider": {
                "getvibe": {
                    "name": "GetVibeAPI",
                    "options": {"baseURL": "https://getvibeapi.com/v1", "apiKey": "{env:TEST_GETVIBE_KEY}"},
                },
                "moj": {"options": {"baseURL": "https://example.test/v1", "apiKey": ""}},
            },
        }
        pid, model, full = opencode.active_model(cfg)
        self.assertEqual(pid, "getvibe")
        self.assertEqual(model, "deepseek-v4.1-flash-1214-fast")
        self.assertEqual(full, cfg["model"])
        with tempfile.TemporaryDirectory() as tmp, patch.object(paths, "KEYS_DIR", Path(tmp)), \
                patch.dict(os.environ, {"TEST_GETVIBE_KEY": "", "GETVIBE_API_KEY": ""}):
            provs = opencode.providers(cfg)
            self.assertEqual(provs["getvibe"]["api_key"], "")
            self.assertEqual(provs["getvibe"]["base_url"], "https://getvibeapi.com/v1")
            self.assertEqual(provs["moj"]["api_key"], "")
            self.assertEqual(opencode.provider_key("getvibe", provs["getvibe"]), "")

    def test_load_config_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "opencode.json"
            path.write_text(json.dumps({"model": "a/b", "provider": {"a": {}}}), encoding="utf-8")
            cfg = opencode.load_config(path)
            self.assertEqual(cfg["model"], "a/b")
            self.assertEqual(opencode.load_config(Path(tmp) / "missing.json"), {})

    def test_local_usage_any_provider(self):
        ref = date(2026, 12, 22)
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "opencode.db"
            con = sqlite3.connect(str(db))
            con.execute("CREATE TABLE session_message(type TEXT, time_created INTEGER, data TEXT)")

            def add(day, provider, model, tokens, cost=0, typ="assistant", hour=12):
                ts = int(datetime(day.year, day.month, day.day, hour, tzinfo=UTC).timestamp() * 1000)
                data = {"model": {"providerID": provider, "id": model}, "cost": cost, "tokens": tokens}
                con.execute("INSERT INTO session_message VALUES(?,?,?)", (typ, ts, json.dumps(data)))

            tok = {"input": 100, "output": 20, "reasoning": 5, "cache": {"read": 40, "write": 7}}
            add(ref, "getvibe", "m1", tok)
            add(ref, "getvibe", "m1", tok)
            add(ref, "openai", "gpt", {"input": 10, "output": 2})
            add(ref, "another", "latest", tok, hour=22)
            add(ref - timedelta(days=1), "getvibe", "m1", tok, cost=0.5)
            add(ref, "getvibe", "m1", None)
            add(ref, "getvibe", "m1", tok, typ="user")
            add(ref - timedelta(days=40), "getvibe", "old", tok)
            con.commit()
            con.close()
            self.assertEqual(opencode.local_usage(db, ref=ref)[-1].provider, "another")
            rows = opencode.local_usage(db, ref=ref, days=30, provider="getvibe")
            self.assertEqual(len(rows), 2)
            today_rows = [r for r in rows if r.day == ref]
            self.assertEqual(len(today_rows), 1)
            self.assertEqual(today_rows[0].calls, 2)
            self.assertEqual(today_rows[0].tin, 200)
            self.assertEqual(today_rows[0].cached, 80)
            self.assertEqual(today_rows[0].cache_write, 14)
            self.assertIsNone(opencode.local_usage(Path(tmp) / "none.db", ref=ref))
            broken = Path(tmp) / "bad.db"
            broken.write_text("x", encoding="utf-8")
            self.assertIsNone(opencode.local_usage(broken, ref=ref))


class ApiDecodeTests(unittest.TestCase):
    def test_getvibe_key_usage(self):
        raw = json.dumps({
            "balanceUsd": 4.94, "spendTodayUsd": 0.06, "spendMonthUsd": 0.06,
            "requestsToday": 47, "currency": "USD", "spendLimit": 10,
            "limitWindow": "month",
        })
        out = decode_getvibe_key_usage(raw)
        self.assertEqual(out["balance"], Decimal("4.94"))
        self.assertEqual(out["today_cost"], Decimal("0.06"))
        self.assertEqual(out["month_cost"], Decimal("0.06"))
        self.assertEqual(out["requests_today"], 47)
        self.assertEqual(out["spend_limit"], Decimal("10"))
        with self.assertRaises(ValueError):
            decode_getvibe_key_usage("{}")
        with self.assertRaises(ValueError):
            decode_getvibe_key_usage(json.dumps({"balanceUsd": -1}))

    def test_getvibe_usage_rows(self):
        raw = json.dumps({"statistics": {
            "range": {"complete": False},
            "groups": [
                {"day": "2026-12-22", "model": "m1", "requests": 2, "input_tokens": 100,
                 "cached_tokens": 10, "output_tokens": 20, "reasoning_tokens": 5, "cost": 0.1},
                {"day": "2026-12-22", "model": "m1", "requests": 1, "input_tokens": 50,
                 "cached_tokens": 0, "output_tokens": 5, "reasoning_tokens": 0, "cost": 0.05},
                {"day": "2026-12-21", "model": "m2", "requests": 1, "input_tokens": 5,
                 "cached_tokens": 0, "output_tokens": 1, "reasoning_tokens": 0, "cost": 0},
            ],
        }})
        rows, complete = decode_getvibe_usage(raw, provider="getvibe")
        self.assertFalse(complete)
        self.assertEqual(len(rows), 2)
        m1 = [r for r in rows if r.model == "m1"][0]
        self.assertEqual((m1.calls, m1.tin, m1.usd), (3, 150, Decimal("0.15")))
        with self.assertRaises(ValueError):
            decode_getvibe_usage("{}")

    def test_opencode_limits_and_billing(self):
        raw = json.dumps({"usage": {
            "rolling": {"percent": 12, "resetsAt": "2026-12-22T12:00:00Z"},
            "weekly": {"percent": 40, "resetsAt": "2026-12-25T12:00:00Z", "status": "rate-limited"},
            "monthly": {"percent": 80, "resetsAt": "2027-01-01T12:00:00Z"},
        }})
        limits = decode_opencode_limits(raw)
        self.assertEqual([x["key"] for x in limits], ["rolling", "weekly", "monthly"])
        self.assertEqual(limits[0]["used"], 12)
        self.assertEqual(limits[1]["used"], 100)
        billing = decode_opencode_billing(json.dumps({"availableMicroCents": 352000000, "balanceMicroCents": 400000000}))
        self.assertEqual(billing["balance"], Decimal("3.52"))
        self.assertEqual(billing["available"], Decimal("3.52"))

    def test_openrouter_generic_and_subscription(self):
        credits = decode_openrouter_credits(json.dumps({"data": {"total_credits": 10, "total_usage": 2.5}}))
        self.assertEqual(credits["balance"], Decimal("7.5"))
        self.assertEqual(decode_generic_balance(json.dumps({"balance_usd": 3.2})), Decimal("3.2"))
        self.assertEqual(decode_generic_balance(json.dumps({"balance_infos": [{"total_balance": "5.00"}]})), Decimal("5"))
        self.assertEqual(
            _subscription_balance(json.dumps({"hard_limit_usd": 5}), json.dumps({"total_usage": 39.713})),
            Decimal("4.60287"),
        )

    def test_getvibe_pricing_variants(self):
        raw = json.dumps({"currency": "USD", "data": [
            {"model": "m1", "variants": [
                {"addressAs": "m1", "inputUsd": 0.0185, "outputUsd": 0.0629,
                 "cacheReadUsd": 0.003032, "isDefault": True},
                {"addressAs": "m1:private", "inputUsd": 0.05, "outputUsd": 0.2,
                 "isDefault": False},
            ]},
            {"model": "m2", "variants": [],
             "pricing": {"priceTypical": {"input": 1.5, "output": 4.0}}},
        ]})
        prices = decode_getvibe_pricing(raw)
        self.assertEqual(prices["m1"]["input"], Decimal("0.0185"))
        self.assertEqual(prices["m1"]["output"], Decimal("0.0629"))
        self.assertEqual(prices["m1:private"]["output"], Decimal("0.2"))
        self.assertEqual(prices["m2"]["output"], Decimal("4.0"))
        with self.assertRaises(ValueError):
            decode_getvibe_pricing("{}")

    def test_catalog_pricing_both_schemas(self):
        flat = json.dumps({"opencode-go": {"models": {
            "deepseek-v4.1-flash": {"cost": {
                "input": 0.15, "output": 0.6, "cache_read": 0.003, "cache_write": 0.3,
            }},
        }}})
        prices = decode_catalog_pricing(flat, "opencode-go")
        self.assertEqual(prices["deepseek-v4.1-flash"]["input"], Decimal("0.15"))
        self.assertEqual(prices["deepseek-v4.1-flash"]["cache_read"], Decimal("0.003"))
        nested = json.dumps({"opencode-go": {"models": {
            "glm-5.3": {
                "cost": {"text": {
                    "input": {"price": 1.4, "cache": {"read": 0.26}},
                    "output": {"price": 4.4},
                }},
            },
            "fast": {
                "cost": {"text": {
                    "input": {"price": 0.3, "cache": {"read": 0.006}},
                    "output": {"price": 1.2},
                }},
                "multipliers": [{"factor": 2}],
            },
        }}})
        prices = decode_catalog_pricing(nested, "opencode-go")
        self.assertEqual(prices["glm-5.3"]["output"], Decimal("4.4"))
        self.assertEqual(prices["glm-5.3"]["cache_read"], Decimal("0.26"))
        self.assertTrue(prices["fast"].get("peak"))
        self.assertNotIn("peak", prices["glm-5.3"])

    def test_openrouter_pricing(self):
        raw = json.dumps({"data": [{
            "id": "vendor/model",
            "pricing": {"prompt": "0.000002", "completion": "0.000006",
                        "input_cache_read": "0.0000005"},
        }]})
        prices = decode_openrouter_pricing(raw)
        self.assertEqual(prices["vendor/model"]["input"], Decimal("2.000000"))
        self.assertEqual(prices["vendor/model"]["output"], Decimal("6.000000"))
        self.assertEqual(prices["vendor/model"]["cache_read"], Decimal("0.500000"))

    def test_price_lookup_and_format(self):
        prices = {"m1": {"input": Decimal("0.0185"), "output": Decimal("0.0629")}}
        self.assertIs(price_for(prices, "m1"), prices["m1"])
        self.assertIsNone(price_for(prices, "m1:variant"))
        prices["m1:variant"] = {"input": Decimal("0"), "output": Decimal("0")}
        self.assertIs(price_for(prices, "m1:variant"), prices["m1:variant"])
        self.assertIsNone(price_for(prices, "other"))
        self.assertIsNone(price_for({}, "m1"))
        self.assertEqual(price_short(Decimal("0.0185"), "en"), "$0.0185")
        self.assertEqual(price_short(Decimal("0.0185"), "pl"), "$0,0185")
        self.assertEqual(price_short(Decimal("0.5"), "en"), "$0.50")
        self.assertEqual(price_short(Decimal("2.8"), "en"), "$2.80")
        self.assertEqual(price(Decimal("0"), "en"), "0.00")

    def test_provider_kind_and_errors(self):
        self.assertEqual(provider_kind("getvibe", {}), "getvibe")
        self.assertEqual(provider_kind("x", {"base_url": "https://getvibeapi.com/v1"}), "getvibe")
        self.assertEqual(provider_kind("opencode-go", {}), "opencode-go")
        self.assertEqual(provider_kind("openrouter", {}), "openrouter")
        self.assertEqual(provider_kind("moj", {"base_url": "https://api.example.com/v1"}), "generic")
        self.assertEqual(provider_kind("x", {"base_url": "https://evilgetvibeapi.com/v1"}), "generic")
        self.assertEqual(provider_kind("x", {"base_url": "https://evilopencode.ai/v1"}), "generic")
        self.assertEqual(provider_kind("x", {"base_url": "https://evilopenrouter.ai/v1"}), "generic")
        self.assertEqual(provider_kind("x", {"base_url": "https://api.getvibeapi.com/v1"}), "getvibe")
        err = HTTPError("https://x", 402, "no", {}, None)
        self.assertIn("402", safe_error(err, lang="pl"))
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.test/"))


class ModelsTests(unittest.TestCase):
    def test_usage_and_desk_stats(self):
        ref = date(2026, 12, 22)
        rows = [
            Usage(ref, "getvibe", "m1", 2, 100, 20, 40, 0, 5, Decimal("0.10")),
            Usage(ref, "getvibe", "m2", 1, 50, 5, 0, 0, 0, Decimal("0.05")),
            Usage(ref - timedelta(days=1), "getvibe", "m1", 3, 300, 30, 100, 0, 0, Decimal("0.30")),
            Usage(ref - timedelta(days=10), "getvibe", "m1", 4, 400, 40, 0, 0, 0, Decimal("0.40")),
        ]
        stats = desk_stats(rows, {"balance": Decimal("4.94"), "today_cost": Decimal("0.15")}, ref)
        self.assertEqual(stats["calls_today"], 3)
        self.assertEqual(stats["tokens_today"], 175)
        self.assertEqual(stats["cache_today"], 40)
        self.assertEqual(stats["today"], Decimal("0.15"))
        self.assertEqual(stats["prev"], Decimal("0.30"))
        self.assertEqual(stats["week"], Decimal("0.45"))
        self.assertEqual(stats["month"], Decimal("0.85"))
        self.assertTrue(stats["use_cost"])
        self.assertEqual(stats["models"]["m1"], 5)
        self.assertEqual(stats["series"][-1], Decimal("0.15"))
        self.assertEqual(stats["series"][-2], Decimal("0.30"))
        self.assertEqual(stats["balance"], Decimal("4.94"))
        self.assertEqual(len(stats["labels"]), 7)

        no_cost = [Usage(ref, "p", "m", 1, 1000)]
        st = desk_stats(no_cost, {}, ref)
        self.assertFalse(st["use_cost"])
        self.assertIsNone(st["balance"])
        self.assertEqual(st["tokens_today"], 1000)
        self.assertEqual(st["limits"], [])
        free = Usage(ref, "p", "free", calls=1, usd=Decimal(0))
        self.assertTrue(desk_stats([free], {}, ref)["use_cost"])
        self.assertFalse(desk_stats([free] + no_cost, {}, ref)["use_cost"])
        self.assertIsNone(total([free] + no_cost).usd)

    def test_cost_known_zero_and_rows_win_over_calendar_summary(self):
        ref = date(2026, 12, 22)
        zero = desk_stats([], {"today_cost": Decimal("0"), "month_cost": Decimal("0")}, ref)
        self.assertTrue(zero["use_cost"])
        self.assertEqual(zero["today"], Decimal("0"))
        self.assertEqual(zero["month"], Decimal("0"))
        rows = [Usage(ref, "p", "m", 1, 100, 10, 0, 0, 0, Decimal("0.10"))]
        mixed = desk_stats(rows, {"today_cost": Decimal("9"), "month_cost": Decimal("99")}, ref)
        self.assertEqual(mixed["today"], Decimal("0.10"))
        self.assertEqual(mixed["month"], Decimal("0.10"))
        fallback = desk_stats(None, {"today_cost": Decimal("9"), "month_cost": Decimal("99")}, ref)
        self.assertEqual(fallback["today"], Decimal("9"))
        self.assertIsNone(fallback["month"])
        self.assertIsNone(fallback["week"])
        self.assertEqual(fallback["calendar_month_cost"], Decimal("99"))
        partial = desk_stats([], {"partial": True}, ref)
        self.assertTrue(partial["partial"])

    def test_requests_phrase(self):
        self.assertEqual(requests_phrase("pl", 0), "0 wywołań")
        self.assertEqual(requests_phrase("pl", 1), "1 wywołanie")
        self.assertEqual(requests_phrase("pl", 2), "2 wywołania")
        self.assertEqual(requests_phrase("pl", 12), "12 wywołań")
        self.assertEqual(requests_phrase("pl", 22), "22 wywołania")
        self.assertEqual(requests_phrase("en", 1), "1 request")
        self.assertEqual(requests_phrase("en", 2), "2 requests")

    def test_group_within_total_and_sample(self):
        ref = date(2026, 12, 22)
        rows = [Usage(ref, "p", "a", 2), Usage(ref, "p", "b", 1), Usage(ref - timedelta(days=2), "p", "a", 5)]
        self.assertEqual(len(within(rows, 1, ref)), 2)
        self.assertEqual(group(rows, "model")[0][0], "a")
        self.assertEqual(total(rows).calls, 8)
        sample_rows, summary = sample_data(0)
        self.assertTrue(sample_rows)
        self.assertIn("balance", summary)
        self.assertEqual(display_name("opencode-go"), "OpenCode Go")
        self.assertEqual(display_name("moj", {"name": "Mój"}), "Mój")

    def test_format(self):
        self.assertEqual(number(1234, "pl"), "1 234")
        self.assertEqual(number(1234, "en"), "1,234")
        self.assertEqual(compact(15000, "en"), "15.0k")
        self.assertEqual(usd(Decimal("0.0043"), lang="en"), "0.0043")
        self.assertEqual(usd(Decimal("4.94"), 2, "pl"), "4,94")


if __name__ == "__main__":
    unittest.main()
