"""Modele danych i agregacje raportu. Bez Qt, sieci i zapisu."""
import fnmatch
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from .constants import NAMES, UTC


def today():
    """Dzień w UTC, zgodny z podziałem dni w eksporcie OpenCode."""
    return datetime.now(UTC).date()


@dataclass(frozen=True)
class Meter:
    left: int
    reset: float
    blocked: bool = False

    def __post_init__(self):
        if isinstance(self.left, bool) or not isinstance(self.left, int):
            raise ValueError("Meter.left musi być liczbą całkowitą")
        if not 0 <= self.left <= 100:
            raise ValueError("Meter.left poza zakresem 0..100")
        if not math.isfinite(float(self.reset)):
            raise ValueError("Meter.reset musi być skończonym czasem")

    @property
    def used(self):
        # Widoki używają zużycia; historyczne pole left oznacza pozostałą rezerwę.
        return 100 - self.left


def decode_meter_left(percent, blocked=False):
    """Zamień procent zużycia z API na zaokrągloną rezerwę."""
    return 0 if blocked else round(100 - percent)


def selected(meters, mode, now):
    """Wartość procentowa dla zasobnika.

    Dla trybu maximum wymagamy, aby wszystkie trzy okna miały aktualny odczyt;
    inaczej ikona pokazywałaby niepełny obraz. Dla konkretnego okna wystarczy ono.
    """
    if not meters:
        return None
    if mode == "maximum":
        if any(v.reset <= now for v in meters.values()):
            return None
        value = max(meters.values(), key=lambda m: m.used)
    else:
        value = meters.get(mode)
        if value is None:
            return None
    return value.used if value.reset > now else None


@dataclass(frozen=True)
class Row:
    day: date
    kind: str
    uid: str
    who: str
    provider: str
    model: str
    calls: int
    tin: int
    tout: int
    read: int
    write: int
    usd: Decimal

    def __post_init__(self):
        for name in ("calls", "tin", "tout", "read", "write"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"Row.{name}: wymagana nieujemna liczba całkowita")
        if not isinstance(self.usd, Decimal) or not self.usd.is_finite() or self.usd < 0:
            raise ValueError("Row.usd: wymagana nieujemna kwota skończona")
        if not isinstance(self.day, date):
            raise ValueError("Row.day: wymagana data")

    @property
    def key(self):
        """Tożsamość wiersza raportu do bezpiecznego scalania dni."""
        return (self.day, self.kind, self.uid, self.provider, self.model)


@dataclass
class Totals:
    calls: int = 0
    tin: int = 0
    tout: int = 0
    read: int = 0
    write: int = 0
    usd: Decimal = Decimal(0)

    def add(self, row):
        self.calls += row.calls
        self.tin += row.tin
        self.tout += row.tout
        self.read += row.read
        self.write += row.write
        self.usd += row.usd
        return self


def group(rows, by="model"):
    """Grupuj wiersze po atrybucie (model/uid/day/all), malejąco po wywołaniach."""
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
    return [row for row in rows if 0 <= (ref - row.day).days < days]


def account(row, cfg):
    """Czytelna nazwa konta: alias, nazwa lub typ + końcówka ID."""
    if row.uid in cfg.aliases:
        return cfg.aliases[row.uid]
    label = row.who or ("Agent" if row.kind == "service_account" else "Konto")
    if cfg.mask and "@" in label:
        label = label[0] + "•••"
    suffix = row.uid[-5:] if row.uid else "—"
    return label + " · " + suffix


def multimedia(name, cfg):
    """Czy nazwa modelu pasuje do wzorca modeli multimedialnych."""
    base = str(name).split("/")[-1].lower()
    return any(fnmatch.fnmatchcase(base, pattern.lower()) for pattern in cfg.media)


def desk_stats(rows, actual=None, balance=None):
    """Statystyki dzisiejsze (UTC) dla widgetu i dymka. None = brak raportu.

    actual to opcjonalny slownik z gom.billing.actual_spend_stats() z faktycznymi
    obciazeniami konta (poza limitem Go); trafia do stats["actual"].
    balance to opcjonalny slownik z gom.api.decode_billing() ze stanem hajsu
    (saldo konta); trafia do stats["balance"].
    """
    if rows is None:
        return None
    ref = today()
    data = within(rows, 1, ref)
    sums = total(data)
    return {
        "api": sum(r.calls for r in data if r.kind == "service_account"),
        "member": sum(r.calls for r in data if r.kind == "member"),
        "tokens": sums.tin + sums.tout,
        "models": {name: values.calls for name, values in group(data)},
        "actual": actual,
        "balance": balance,
    }


def date_days_ago(days):
    """Pomocnicza data sprzed N dni UTC (do testów i danych demo)."""
    return today() - timedelta(days=days)
