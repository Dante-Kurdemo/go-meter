"""Faktyczne obciążenia konta (extra usage poza limitem Go) z lokalnej bazy OpenCode.

Raport Usage export podaje cost_usd (wycenę zużycia, także w ramach planu Go).
Pole `cost` w odpowiedziach OpenCode Go to kwota faktycznie pobrana z konta:
0 w ramach limitów Go, >0 przy użyciu salda (Use balance). OpenCode zapisuje ją
przy każdej wiadomości asystenta w ~/.local/share/opencode/opencode.db.
Czytamy tylko odczytowo (mode=ro), wyłącznie model/provider opencode-go.
"""
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from .constants import UTC
from .models import today


def db_path():
    return Path(os.environ.get("GO_METER_OPENCODE_DB") or (Path.home() / ".local/share/opencode/opencode.db")).expanduser()


def _dec(value):
    if value is None:
        return Decimal(0)
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal(0)


def actual_spend_stats(db_file=None, ref=None):
    """Zwraca slownik z faktycznymi obciazeniami konta (USD) lub None gdy brak bazy."""
    path = Path(db_file).expanduser() if db_file else db_path()
    if not path.is_file():
        return None
    ref = ref or today()
    start_day = ref - timedelta(days=29)
    start_ms = int(datetime(start_day.year, start_day.month, start_day.day, tzinfo=UTC).timestamp() * 1000)
    by_day = {}
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=3)
        try:
            cur = con.execute(
                "SELECT date(time_created/1000,'unixepoch') AS day, "
                "COALESCE(SUM(CAST(json_extract(data,'$.cost') AS REAL)),0) AS usd "
                "FROM session_message "
                "WHERE type='assistant' AND time_created >= ? "
                "AND CAST(COALESCE(json_extract(data,'$.cost'),0) AS REAL) > 0 "
                "AND COALESCE(json_extract(data,'$.model.providerID'),'') LIKE 'opencode-go%' "
                "GROUP BY day",
                (start_ms,),
            )
            for day, usd in cur.fetchall():
                by_day[str(day)] = _dec(usd)
        finally:
            con.close()
    except Exception:
        return None

    def day_usd(day):
        return by_day.get(day.isoformat(), Decimal(0))

    prev_day = ref - timedelta(days=1)
    series = []
    labels = []
    for offset in range(6, -1, -1):
        day = ref - timedelta(days=offset)
        series.append(day_usd(day))
        labels.append(day.strftime("%d"))
    week = sum((day_usd(ref - timedelta(days=offset)) for offset in range(7)), Decimal(0))
    month = sum((day_usd(ref - timedelta(days=offset)) for offset in range(30)), Decimal(0))
    return {
        "available": True,
        "currency": "USD",
        "today": day_usd(ref),
        "prev": day_usd(prev_day),
        "week": week,
        "month": month,
        "series": series,
        "labels": labels,
        "source": "opencode-db",
    }
