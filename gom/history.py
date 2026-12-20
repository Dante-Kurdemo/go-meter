"""Lokalna historia próbek limitów w SQLite (tylko procenty i znaczniki czasu)."""
import sqlite3


class History:
    """Zapisuje wyłącznie resztę procentową, czasy i skrócony zakres klucza (scope)."""

    def __init__(self, path):
        self.path = path
        self.db = sqlite3.connect(str(path), timeout=5.0)
        with self.db:
            self.db.execute(
                """CREATE TABLE IF NOT EXISTS samples
                   (scope TEXT, meter TEXT, ts INTEGER, reset INTEGER, remaining INTEGER,
                    PRIMARY KEY (scope, meter, ts))"""
            )
            self.db.execute(
                "CREATE INDEX IF NOT EXISTS idx_samples_scope_meter_reset_ts "
                "ON samples(scope, meter, reset, ts)"
            )

    def add(self, scope, meters, now, keep):
        """Dopisz aktualne próbki i usuń starsze niż `keep` godzin."""
        keep = max(1, int(keep))
        with self.db:
            self.db.executemany(
                "INSERT OR REPLACE INTO samples VALUES(?,?,?,?,?)",
                [
                    (scope, key, int(now), int(meter.reset), int(meter.left))
                    for key, meter in meters.items()
                    if meter.reset > now
                ],
            )
            self.db.execute("DELETE FROM samples WHERE ts < ?", (int(now - keep * 3600),))

    def rates(self, scope, meters, now, hours):
        """Tempo spadku rezerwy w punktach procentowych na godzinę.

        Liczone tylko w obrębie tego samego okna (ten sam reset) i po co
        najmniej 30 minutach obserwacji. Brak danych oznacza brak wpisu.
        """
        if hours <= 0:
            return {}
        out = {}
        threshold = int(now - hours * 3600)
        for key, meter in meters.items():
            first = self.db.execute(
                """SELECT ts, remaining FROM samples
                   WHERE scope=? AND meter=? AND ts>=? AND reset=?
                   ORDER BY ts LIMIT 1""",
                (scope, key, threshold, int(meter.reset)),
            ).fetchone()
            if first and now - first[0] >= 1800 and first[1] >= meter.left:
                out[key] = (first[1] - meter.left) * 3600 / (now - first[0])
        return out

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None
