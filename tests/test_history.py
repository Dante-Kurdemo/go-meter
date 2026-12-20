"""Testy lokalnej historii próbek (SQLite)."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from gom.history import History
from gom.models import Meter


class HistoryTests(unittest.TestCase):
    def test_rates_and_reset_scope(self):
        history = History(":memory:")
        history.add("a", {"rolling": Meter(90, 5000)}, 100, 6)
        self.assertEqual(
            history.rates("a", {"rolling": Meter(80, 5000)}, 3700, 6),
            {"rolling": 10},
        )
        self.assertFalse(history.rates("a", {"rolling": Meter(80, 8000)}, 3700, 6))
        self.assertFalse(history.rates("b", {"rolling": Meter(80, 5000)}, 3700, 6))
        self.assertEqual(history.rates("a", {"rolling": Meter(80, 5000)}, 3700, 0), {})
        history.close()
        history.close()  # idempotentne

    def test_short_sample_ignored(self):
        history = History(":memory:")
        history.add("a", {"rolling": Meter(90, 5000)}, 100, 6)
        self.assertEqual(history.rates("a", {"rolling": Meter(70, 5000)}, 1000, 6), {})
        history.close()

    def test_prune_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.sqlite3"
            history = History(path)
            history.add("scope", {"weekly": Meter(80, 10_000)}, 0, 1)
            history.add("scope", {"weekly": Meter(70, 10_000)}, 7200, 1)
            rows = history.db.execute("SELECT ts, remaining FROM samples ORDER BY ts").fetchall()
            self.assertEqual(rows, [(7200, 70)])
            history.close()
            reopened = History(path)
            self.assertEqual(reopened.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 1)
            indexes = {row[0] for row in reopened.db.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            )}
            self.assertIn("idx_samples_scope_meter_reset_ts", indexes)
            reopened.close()

    def test_expired_not_saved(self):
        history = History(":memory:")
        history.add("scope", {"rolling": Meter(90, 50)}, 100, 6)
        self.assertEqual(history.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 0)
        history.close()

    def test_invalid_path_raises(self):
        with self.assertRaises((sqlite3.Error, OSError)):
            History("/nie/ma/takiego/katalogu/h.sqlite3")


if __name__ == "__main__":
    unittest.main()
