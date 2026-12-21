"""Testy czystej logiki: ustawienia, API, model, formatowanie, scalanie raportu."""
import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError, URLError

from gom import paths
from gom.api import (
    NoRedirect, _allowed_path, decode_billing, decode_csv, decode_go, download, safe_error,
)
from gom.app import merge_report, sample_data
from gom.config import (
    Settings, SettingsError, edit_value, load_config, migrate_legacy,
)
from gom.constants import BILLING, IMAGES, NAMES, PINS
from gom.format import clock, compact, money, number, usd
from gom.models import (
    Meter, Row, Totals, account, date_days_ago, decode_meter_left, desk_stats,
    group, multimedia, selected, today, total, within,
)


def row(day, uid="svcacct_abcde", model="m1", calls=1, usd="0", **kw):
    return Row(day, kw.pop("kind", "service_account"), uid, kw.pop("who", "Agent"),
               kw.pop("provider", "opencode"), model, calls, 10 * calls, 5 * calls,
               2 * calls, 0, Decimal(usd))


class SettingsTests(unittest.TestCase):
    def raw_default(self):
        return (paths.APP_DIR / "settings.ini").read_text(encoding="utf-8")

    def test_defaults(self):
        cfg = Settings.from_text(self.raw_default())
        self.assertEqual(cfg.interval, 60)
        self.assertEqual(cfg.report, 120)
        self.assertEqual(cfg.meter, "maximum")
        self.assertEqual(cfg.levels, (75, 90))
        self.assertEqual(cfg.scale, 1.0)
        self.assertEqual(cfg.language, "pl")
        self.assertTrue(cfg.show_only_main_screen)
        self.assertIn(IMAGES[0], cfg.media)
        self.assertEqual(cfg.pins, PINS)
        self.assertEqual(cfg.font, "DejaVu Sans")

    def test_language_and_main_screen(self):
        base = self.raw_default()
        en = Settings.from_text(base.replace("# language = pl", "language = en"))
        self.assertEqual(en.language, "en")
        self.assertTrue(en.show_only_main_screen)
        off = Settings.from_text(base.replace("# show_only_main_screen = yes", "show_only_main_screen = no"))
        self.assertFalse(off.show_only_main_screen)
        with self.assertRaises(SettingsError):
            Settings.from_text(base.replace("# language = pl", "language = de"))

    def test_colors(self):
        cfg = Settings.from_text(self.raw_default())
        for value in (0, 50, 74):
            self.assertEqual(cfg.color(value), cfg.green)
        for value in (75, 89):
            self.assertEqual(cfg.color(value), cfg.orange)
        for value in (90, 100):
            self.assertEqual(cfg.color(value), cfg.red)
        self.assertEqual(cfg.color(None), cfg.secondary)

    def test_invalid(self):
        base = self.raw_default()
        cases = [
            base.replace("interval = 60", "interval = 5"),
            base.replace("used_levels = 75,90", "used_levels = 90,75"),
            base.replace("green = #55E5AE", "green = zielony"),
            base.replace("meter = maximum", "meter = inny"),
            base.replace("# notifications = yes", "notifications = maybe"),
            base.replace("scale = 1.0", "scale = 9.0"),
            base.replace("# alert_at = 25,10,0", "alert_at = -1"),
        ]
        for text in cases:
            with self.assertRaises(SettingsError):
                Settings.from_text(text)

    def test_legacy_alias(self):
        cfg = Settings.from_text("[tray]\nmeter = minimum\n")
        self.assertEqual(cfg.meter, "maximum")

    def test_migrate_legacy(self):
        raw = self.raw_default().replace(
            "used_levels = 75,90", "levels = 50,25,10"
        ).replace("meter = maximum", "meter = minimum")
        migrated = migrate_legacy(raw)
        self.assertIn("used_levels = 75,90", migrated)
        self.assertNotIn("levels = 50,25,10", migrated)
        self.assertIn("meter = maximum", migrated)
        cfg = Settings.from_text(migrated)
        self.assertEqual(cfg.meter, "maximum")
        self.assertEqual(cfg.levels, (75, 90))

    def test_load_config_demo_and_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            demo_raw, demo_cfg = load_config(demo=True)
            self.assertEqual(demo_cfg.interval, 60)
            self.assertEqual(demo_raw, self.raw_default())
            settings = Path(tmp) / "go-meter" / "settings.ini"
            settings.parent.mkdir(mode=0o700)
            legacy = self.raw_default().replace(
                "used_levels = 75,90", "levels = 50,25,10"
            ).replace("meter = maximum", "meter = minimum")
            settings.write_text(legacy, encoding="utf-8")
            raw, cfg = load_config(demo=False, settings_path=settings)
            self.assertIn("used_levels = 75,90", raw)
            self.assertEqual(cfg.meter, "maximum")
            self.assertEqual(settings.stat().st_mode & 0o777, 0o600)

    def test_load_config_invalid_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "go-meter" / "settings.ini"
            settings.parent.mkdir(mode=0o700)
            settings.write_text("[monitor]\ninterval = 1\n", encoding="utf-8")
            messages = []
            raw, cfg = load_config(demo=False, settings_path=settings, warn=messages.append)
            self.assertEqual(cfg.interval, 60)
            self.assertTrue(messages)
            self.assertIn("interval = 1", raw)

    def test_edit_value(self):
        src = "# komentarz\n[tray]\nmeter = minimum\n"
        out = edit_value(src, "tray", "meter", "weekly")
        self.assertIn("# komentarz", out)
        self.assertIn("meter = weekly", out)
        self.assertNotIn("minimum", out)
        out2 = edit_value(out, "monitor", "interval", "30")
        self.assertIn("[monitor]\ninterval = 30", out2)
        for bad in (("tray\n[x]", "meter", "weekly"), ("tray", "a=b", "x"), ("tray", "meter", "a\nb")):
            with self.assertRaises(ValueError):
                edit_value(src, *bad)


class FormatAndModelTests(unittest.TestCase):
    def test_format(self):
        self.assertEqual(clock(0), "00:00:00")
        self.assertEqual(clock(90123), "1d 01:02:03")
        self.assertEqual(clock(-5), "00:00:00")
        self.assertEqual(number(1234567), "1 234 567")
        self.assertEqual(compact(9999), "9 999")
        self.assertEqual(compact(12345), "12,3 tys.")
        self.assertEqual(compact(1234567), "1,23 mln")
        self.assertEqual(money(Decimal("0.008")), "0,008")
        self.assertEqual(money(Decimal("12.5")), "12,50")
        self.assertEqual(usd(Decimal("0.83596824")), "0,84")
        self.assertEqual(usd(Decimal("26.31013158"), 2), "26,31")
        self.assertEqual(usd(Decimal("0.0000485")), "0,000049")
        self.assertEqual(usd(None), "—")
        self.assertEqual(number(1234567, "en"), "1,234,567")
        self.assertEqual(compact(12345, "en"), "12.3k")
        self.assertEqual(compact(1234567, "en"), "1.23M")
        self.assertEqual(money(Decimal("0.008"), "en"), "0.008")
        self.assertEqual(usd(Decimal("0.83596824"), lang="en"), "0.84")
        self.assertEqual(usd(Decimal("26.31013158"), 2, "en"), "26.31")

    def test_meter_and_selected(self):
        self.assertEqual(decode_meter_left(12.4), 88)
        self.assertEqual(decode_meter_left(12.4, True), 0)
        with self.assertRaises(ValueError):
            Meter(101, 1)
        with self.assertRaises(ValueError):
            Meter(10, float("nan"))
        raw = json.dumps({"usage": {
            k: dict(percent=20, resetsAt="2030-01-01T10:00:00Z") for k in NAMES
        }})
        meters = decode_go(raw)
        self.assertEqual(selected(meters, "maximum", 0), 20)
        self.assertEqual(selected(meters, "weekly", 0), 20)
        self.assertIsNone(selected(meters, "maximum", 10**12))
        self.assertIsNone(selected({}, "maximum", 0))
        self.assertIsNone(selected(meters, "brak", 0))

    def test_row_and_agg(self):
        day = date_days_ago(0)
        rows = [
            row(day, uid="svcacct_11111", who="a@example.com", calls=2, usd="0.5"),
            row(day, uid="user_22222", kind="member", calls=3),
            row(day - timedelta(days=2), calls=5),
            row(day - timedelta(days=10), calls=7),
        ]
        with self.assertRaises(ValueError):
            Row(day, "member", "u", "", "p", "m", -1, 0, 0, 0, 0, Decimal(0))
        with self.assertRaises(ValueError):
            Row(day, "member", "u", "", "p", "m", 1, 0, 0, 0, 0, Decimal("-1"))
        self.assertEqual(len(within(rows, 1)), 2)
        self.assertEqual(len(within(rows, 7)), 3)
        sums = total(rows)
        self.assertEqual(sums.calls, 17)
        self.assertEqual(sums.usd, Decimal("0.5"))
        grouped = dict(group(rows, "uid"))
        self.assertEqual(grouped["svcacct_11111"].calls, 2)
        self.assertEqual(grouped["svcacct_abcde"].calls, 12)
        self.assertEqual(group(rows, "all")[0][0], "all")
        actual = {"today": Decimal("0.25"), "week": Decimal("0.25"), "month": Decimal("0.25"),
                  "prev": Decimal("0"), "series": [Decimal("0")] * 7, "labels": ["14"] * 7}
        balance = {"available": Decimal("3.52"), "balance": Decimal("3.52"), "currency": "USD"}
        stats = desk_stats(rows, actual, balance)
        self.assertEqual(stats["api"], 2)
        self.assertEqual(stats["member"], 3)
        self.assertEqual(stats["tokens"], sum(15 * r.calls for r in within(rows, 1)))
        self.assertEqual(stats["actual"], actual)
        self.assertEqual(stats["balance"], balance)
        self.assertIsNone(stats["actual"] if False else desk_stats(rows)["actual"])
        self.assertIsNone(desk_stats(rows)["balance"])
        self.assertIsNone(desk_stats(None))
        cfg = Settings.from_text((paths.APP_DIR / "settings.ini").read_text(encoding="utf-8"))
        self.assertEqual(account(rows[0], cfg), "a••• · 11111")
        self.assertTrue(multimedia("openai/gpt-image-2.5-sunburst", cfg))
        self.assertFalse(multimedia("openai/text", cfg))
        self.assertIsInstance(Totals(), Totals)


class ApiTests(unittest.TestCase):
    def test_decode_go(self):
        good = {"usage": {
            k: dict(percent=10, resetsAt="2030-01-01T10:00:00Z") for k in NAMES
        }}
        meters = decode_go(json.dumps(good))
        self.assertEqual(meters["rolling"].used, 10)
        blocked = {"usage": {
            k: dict(percent=85, resetsAt="2030-01-01T10:00:00Z", status="rate-limited")
            for k in NAMES
        }}
        self.assertEqual(decode_go(json.dumps(blocked))["rolling"], Meter(0, meters["rolling"].reset, True))
        bad_cases = [
            "nie json",
            json.dumps({"usage": {}}),
            json.dumps({"usage": {k: dict(percent=True, resetsAt="2030-01-01T10:00:00Z")
                                     for k in NAMES}}),
            json.dumps({"usage": {k: dict(percent=101, resetsAt="2030-01-01T10:00:00Z")
                                     for k in NAMES}}),
            json.dumps({"usage": {k: dict(percent=10, resetsAt="2030-01-01T10:00:00")
                                     for k in NAMES}}),
            json.dumps({"usage": {k: dict(percent=float("nan"), resetsAt="2030-01-01T10:00:00Z")
                                     for k in NAMES}}),
        ]
        for raw in bad_cases:
            with self.assertRaises(ValueError):
                decode_go(raw)

    def test_decode_billing(self):
        good = {
            "billingMode": "prepaid",
            "mode": "pay-as-you-go",
            "balanceMicroCents": "352005741",
            "availableMicroCents": "352005741",
            "creditLimitMicroCents": None,
        }
        data = decode_billing(json.dumps(good))
        self.assertEqual(data["available"], Decimal("3.52005741"))
        self.assertEqual(data["balance"], Decimal("3.52005741"))
        self.assertEqual(data["billing_mode"], "prepaid")
        self.assertEqual(data["mode"], "pay-as-you-go")
        self.assertEqual(data["currency"], "USD")
        fallback = decode_billing(json.dumps({"balanceMicroCents": "100000000"}))
        self.assertEqual(fallback["available"], Decimal("1"))
        self.assertEqual(fallback["balance"], Decimal("1"))
        for raw in (
            "nie json",
            "[]",
            "{}",
            json.dumps({"availableMicroCents": True}),
            json.dumps({"availableMicroCents": "-1"}),
            json.dumps({"availableMicroCents": "NaN"}),
        ):
            with self.assertRaises(ValueError):
                decode_billing(raw)

    def test_csv(self):
        csvdata = (
            "day,user_type,user_id,user_name,provider,model,requests,input_tokens,"
            "output_tokens,cost_usd\r\n"
        )
        data = csvdata + f'{today()},service_account,svcacct_a,"Agent, test",opencode,x,2,123,50,0.008'
        rows = decode_csv(data)
        self.assertEqual(len(rows), 1)
        self.assertEqual(desk_stats(rows)["api"], 2)
        self.assertEqual(total(rows).usd, Decimal("0.008"))
        self.assertEqual(decode_csv(csvdata), [])
        self.assertEqual(decode_csv("\ufeff" + data)[0].calls, 2)
        for bad in (
            'error',
            csvdata + 'zly,service_account,id,name,p,m,1,1,1,1',
            csvdata + f'{today()},service_account,id,name,p,m,-1,1,1,1',
            csvdata + f'{today()},service_account,id,name,p,m,1,1,1,abc',
            csvdata + f'{today()},service_account,id,name,p,m,1,1,1,NaN',
            csvdata + f'{today()},service_account,,name,p,m,1,1,1,1',
        ):
            with self.assertRaises(ValueError):
                decode_csv(bad)

    def test_network_helpers(self):
        self.assertTrue(_allowed_path("/inference/go/v1/usage"))
        self.assertTrue(_allowed_path(BILLING))
        self.assertTrue(_allowed_path("/console/api/v2/usage/export?range=7d"))
        for bad in ("https://evil", "/console/api/v2/usage/export?range=7x",
                    "/console/api/v2/usage/export?range=99999d", "/other"):
            self.assertFalse(_allowed_path(bad))
        with self.assertRaises(ValueError):
            download("/other", "token")
        self.assertIsNone(NoRedirect().redirect_request(None))
        err = HTTPError("https://opencode.ai", 401, "x", {}, None)
        self.assertEqual(safe_error(err, True), "401 · sprawdź klucz")
        err = HTTPError("https://opencode.ai", 403, "x", {}, None)
        self.assertIn("Usage → Read", safe_error(err, False))
        self.assertEqual(safe_error(URLError("x"), True), "brak połączenia z OpenCode")
        self.assertEqual(safe_error(ValueError("x"), True), "nieoczekiwany format odpowiedzi")

    def test_merge_report(self):
        old = [
            row(today(), uid="a", calls=1),
            row(today() - timedelta(days=3), uid="b", calls=2),
            row(today() - timedelta(days=7), uid="c", calls=3),
            row(today() - timedelta(days=10), uid="d", calls=4),
        ]
        incoming = [
            row(today(), uid="a", calls=9),
            row(today() - timedelta(days=3), uid="b", calls=5),
            row(today() - timedelta(days=1), uid="e", calls=6),
        ]
        merged = merge_report(old, incoming, today(), 7)
        calls = {(r.uid, (today() - r.day).days): r.calls for r in merged}
        self.assertEqual(calls[("a", 0)], 9)
        self.assertEqual(calls[("b", 3)], 5)
        self.assertEqual(calls[("e", 1)], 6)
        self.assertEqual(calls[("c", 7)], 3)
        self.assertEqual(calls[("d", 10)], 4)
        self.assertEqual(len(merged), 5)
        only = merge_report(old, incoming, today(), 90)
        self.assertEqual(len(only), 3)
        self.assertNotIn("c", {r.uid for r in only})

    def test_sample_data(self):
        meters, rows = sample_data(1_700_000_000)
        self.assertEqual(len(meters), 3)
        self.assertEqual(len(rows), 90 * 9)
        stats = desk_stats(rows)
        self.assertEqual(stats["api"] + stats["member"], 1112)


class PathTests(unittest.TestCase):
    def test_atomic_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "file.bin"
            paths.atomic_write(path, b"abc")
            self.assertEqual(path.read_bytes(), b"abc")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            paths.atomic_write(path, "żółć")
            self.assertEqual(path.read_text(encoding="utf-8"), "żółć")
            self.assertEqual([p.name for p in path.parent.iterdir()], ["file.bin"])

    def test_key_file_and_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "api-key"
            path.write_text("oc_sk_test\n", encoding="utf-8")
            os.chmod(path, 0o600)
            self.assertEqual(paths.read_api_key_file(path), "oc_sk_test")
            os.chmod(path, 0o644)
            self.assertEqual(paths.read_api_key_file(path), "")
            os.chmod(path, 0o600)
            target = Path(tmp) / "target"
            target.write_text("x", encoding="utf-8")
            link = Path(tmp) / "link"
            link.symlink_to(target)
            self.assertEqual(paths.read_api_key_file(link), "")
            self.assertTrue(paths.valid_token("oc_sk_abc"))
            self.assertFalse(paths.valid_token(""))
            self.assertFalse(paths.valid_token("abc def"))
            self.assertFalse(paths.valid_token("abc\n"))


if __name__ == "__main__":
    unittest.main()
