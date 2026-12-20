#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Testy odczytu faktycznych obciążeń konta z lokalnej bazy OpenCode."""
import json
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from gom.billing import actual_spend_stats
from gom.constants import UTC


def ms(day, hour=12):
    return int(datetime(day.year, day.month, day.day, hour, tzinfo=UTC).timestamp() * 1000)


def insert(con, day, cost, provider="opencode-go", typ="assistant", hour=12):
    data = {"model": {"providerID": provider, "id": "deepseek-v4.1-flash"}, "cost": cost}
    con.execute("INSERT INTO session_message(type, time_created, data) VALUES(?,?,?)",
                (typ, ms(day, hour), json.dumps(data)))


class BillingTests(unittest.TestCase):
    def test_actual_spend_from_db(self):
        ref = date(2026, 12, 20)
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "opencode.db"
            con = sqlite3.connect(str(db))
            con.execute("CREATE TABLE session_message(type TEXT, time_created INTEGER, data TEXT)")
            insert(con, ref, 0.25)
            insert(con, ref, 0)                      # w ramach planu Go = 0
            insert(con, ref, 9.99, provider="openai")  # inny provider
            insert(con, ref, 9.99, typ="user")         # nie wiadomość asystenta
            insert(con, ref - timedelta(days=1), 0.10)
            insert(con, ref - timedelta(days=8), 1.50)
            insert(con, ref - timedelta(days=31), 7.0)  # poza oknem 30 dni
            con.commit()
            con.close()
            stats = actual_spend_stats(db, ref)
            self.assertEqual(stats["today"], Decimal("0.25"))
            self.assertEqual(stats["prev"], Decimal("0.10"))
            self.assertEqual(stats["week"], Decimal("0.35"))
            self.assertEqual(stats["month"], Decimal("1.85"))
            self.assertEqual(stats["series"][-1], Decimal("0.25"))
            self.assertEqual(stats["series"][-2], Decimal("0.10"))
            self.assertEqual(len(stats["labels"]), 7)
            self.assertEqual(stats["labels"][-1], "20")
            self.assertEqual(stats["source"], "opencode-db")

    def test_missing_or_broken_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(actual_spend_stats(Path(tmp) / "none.db"))
            bad = Path(tmp) / "bad.db"
            bad.write_text("not sqlite", encoding="utf-8")
            self.assertIsNone(actual_spend_stats(bad))


if __name__ == "__main__":
    unittest.main()
