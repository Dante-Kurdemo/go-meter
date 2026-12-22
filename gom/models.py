"""Modele danych i agregacje użycia. Bez Qt, sieci i zapisu."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

from .constants import UTC


def today():
    """Dzień w UTC, zgodny z podziałem dni w OpenCode i API dostawców."""
    return datetime.now(UTC).date()


@dataclass(frozen=True)
class Usage:
    """Zagregowane użycie dla dnia UTC, dostawcy i modelu."""
    day: date
    provider: str
    model: str
    calls: int = 0
    tin: int = 0
    tout: int = 0
    cached: int = 0
    cache_write: int = 0
    reasoning: int = 0
    usd: Optional[Decimal] = None

    def __post_init__(self):
        for name in ("calls", "tin", "tout", "cached", "cache_write", "reasoning"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"Usage.{name}: wymagana nieujemna liczba całkowita")
        if self.usd is not None and (
                not isinstance(self.usd, Decimal) or not self.usd.is_finite() or self.usd < 0):
            raise ValueError("Usage.usd: wymagana nieujemna kwota skończona")
        if not isinstance(self.day, date):
            raise ValueError("Usage.day: wymagana data")

    @property
    def key(self):
        return (self.day, self.provider, self.model)

    @property
    def tokens(self):
        return self.tin + self.tout


@dataclass
class Totals:
    calls: int = 0
    tin: int = 0
    tout: int = 0
    cached: int = 0
    cache_write: int = 0
    reasoning: int = 0
    usd: Optional[Decimal] = Decimal(0)

    def add(self, row):
        self.calls += row.calls
        self.tin += row.tin
        self.tout += row.tout
        self.cached += row.cached
        self.cache_write += row.cache_write
        self.reasoning += row.reasoning
        if row.usd is None or self.usd is None:
            self.usd = None
        else:
            self.usd += row.usd
        return self

    @property
    def tokens(self):
        return self.tin + self.tout


def group(rows, by="model"):
    """Grupuj wiersze po atrybucie (model/provider/day/all), malejąco po wywołaniach."""
    sums = {}
    for row in rows:
        key = getattr(row, by) if by != "all" else "all"
        sums.setdefault(key, Totals()).add(row)
    return sorted(sums.items(), key=lambda item: (-item[1].calls, str(item[0])))


def total(rows):
    result = Totals()
    for row in rows:
        result.add(row)
    return result


def within(rows, days=1, ref=None):
    """Wiersze z ostatnich `days` dni UTC (dziś włącznie)."""
    ref = ref or today()
    return [row for row in rows or [] if 0 <= (ref - row.day).days < days]


def desk_stats(rows, summary=None, ref=None):
    """Statystyki dla widgetu, dymka i kafelków dashboardu.

    rows to lista Usage dla wybranego dostawcy (z API dostawcy lub lokalnej bazy).
    summary to słownik adaptera (saldo, limity, koszty dziś/miesiąc).
    """
    ref = ref or today()
    rows_known = rows is not None
    rows = list(rows or [])
    summary = summary if isinstance(summary, dict) else {}
    data_today = within(rows, 1, ref)
    data_week = within(rows, 7, ref)
    data_month = within(rows, 30, ref)
    t_today, t_week, t_month = total(data_today), total(data_week), total(data_month)

    by_day = {}
    tokens_by_day = {}
    for row in data_week:
        if row.usd is not None:
            by_day[row.day] = by_day.get(row.day, Decimal(0)) + row.usd
        tokens_by_day[row.day] = tokens_by_day.get(row.day, 0) + row.tokens
    series, token_series, labels = [], [], []
    for offset in range(6, -1, -1):
        day = ref - timedelta(days=offset)
        series.append(by_day.get(day, Decimal(0)))
        token_series.append(tokens_by_day.get(day, 0))
        labels.append(day.strftime("%d"))
    prev_day = ref - timedelta(days=1)
    prev = by_day.get(prev_day, Decimal(0))

    # Keep one unit across the chart and its three totals. A missing cost
    # makes the sum unknown, while an explicitly recorded zero is valid.
    if rows_known:
        today_usd, week_usd, month_usd = t_today.usd, t_week.usd, t_month.usd
        use_cost = month_usd is not None and (
            bool(data_month) or summary.get("today_cost") == 0)
    else:
        today_usd = summary.get("today_cost")
        prev = week_usd = month_usd = None
        use_cost = today_usd is not None
    models_week = {name: z.calls for name, z in group(data_week, "model")}
    models_today = {name: z.calls for name, z in group(data_today, "model")}
    balance = summary.get("balance")
    return {
        "calls_today": t_today.calls,
        "calls_week": t_week.calls,
        "calls_month": t_month.calls,
        "tokens_today": t_today.tokens,
        "tokens_week": t_week.tokens,
        "tokens_month": t_month.tokens,
        "cache_today": t_today.cached,
        "input_today": t_today.tin,
        "output_today": t_today.tout,
        "requests_today_api": summary.get("requests_today"),
        "models": models_week,
        "models_today": models_today,
        "today": today_usd,
        "prev": prev,
        "week": week_usd,
        "month": month_usd,
        "calendar_month_cost": summary.get("month_cost"),
        "series": series,
        "token_series": token_series,
        "labels": labels,
        "use_cost": use_cost,
        "balance": balance,
        "allowance": bool(summary.get("allowance", False)),
        "balance_kind": str(summary.get("balance_kind") or ("key_allowance" if summary.get("allowance") else "account")),
        "account_balance": summary.get("account_balance"),
        "key_balance": summary.get("key_balance", balance if summary.get("allowance") else None),
        "key_remaining": summary.get("key_remaining", balance if summary.get("allowance") else None),
        "key_allowance": bool(summary.get("key_allowance", summary.get("allowance", False))),
        "limits": list(summary.get("limits") or []),
        "spend_limit": summary.get("spend_limit"),
        "prices": dict(summary.get("prices") or {}),
        "prices_source": str(summary.get("prices_source") or ""),
        "partial": bool(summary.get("partial")),
        "rows_known": rows_known,
    }


def price_for(prices, model):
    """Cena modelu z cennika wybranego dostawcy; dopasowanie tylko po pełnym ID."""
    if not isinstance(prices, dict):
        return None
    name = str(model or "")
    entry = prices.get(name)
    if isinstance(entry, dict):
        return entry
    return None


def date_days_ago(days):
    """Pomocnicza data sprzed N dni UTC (do testów i danych demo)."""
    return today() - timedelta(days=days)
