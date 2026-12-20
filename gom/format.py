"""Formatowanie liczb, czasu i kosztów (czysta logika, bez Qt)."""
import math
from decimal import Decimal, ROUND_HALF_UP


def clock(seconds):
    """Czas trwania jako HH:MM:SS z pełną liczbą dni (bez modulo 24)."""
    d, rest = divmod(max(0, math.ceil(seconds)), 86400)
    h, rest = divmod(rest, 3600)
    m, s = divmod(rest, 60)
    return (f"{d}d " if d else "") + f"{h:02}:{m:02}:{s:02}"


def number(n):
    """Liczba całkowita z separatorem tysięcy jako spacją."""
    return f"{int(n):,}".replace(",", " ")


def compact(n):
    """Skrót dla dużych liczb w UI: mln / tys. z polskim separatorem."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}".replace(".", ",") + " mln"
    if n >= 10000:
        return f"{n / 1000:.1f}".replace(".", ",") + " tys."
    return number(n)


def money(value):
    """Koszt raportowany przez Console (USD) bez zbędnych zer."""
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    s = f"{value:.8f}".rstrip("0").rstrip(".")
    return (f"{value:.2f}" if len(s.partition(".")[2]) < 2 else s).replace(".", ",")


def usd(value, digits=None):
    """Kwota USD do widgetu: $0,84 / $26,31, z polskim separatorem."""
    if value is None:
        return "—"
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    if not value.is_finite():
        return "—"
    a = abs(value)
    if digits is None:
        if a >= Decimal("0.01") or a == 0:
            digits = 2
        elif a >= Decimal("0.0001"):
            digits = 4
        else:
            digits = 6
    q = value.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    return f"{q:,.{digits}f}".replace(",", " ").replace(".", ",")
