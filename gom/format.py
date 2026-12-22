"""Formatowanie liczb, czasu i kosztów (czysta logika, bez Qt)."""
import math
from decimal import Decimal, ROUND_HALF_UP


def clock(seconds):
    """Czas trwania jako HH:MM:SS z pełną liczbą dni (bez modulo 24)."""
    d, rest = divmod(max(0, math.ceil(seconds)), 86400)
    h, rest = divmod(rest, 3600)
    m, s = divmod(rest, 60)
    return (f"{d}d " if d else "") + f"{h:02}:{m:02}:{s:02}"


def number(n, lang="pl"):
    """Liczba całkowita z separatorem tysięcy (PL: spacja, EN: przecinek)."""
    if lang == "en":
        return f"{int(n):,}"
    return f"{int(n):,}".replace(",", " ")


def compact(n, lang="pl"):
    """Skrót dla dużych liczb w UI: mln / M, tys. / k."""
    if n >= 1_000_000:
        if lang == "en":
            return f"{n / 1_000_000:.2f}M"
        return f"{n / 1_000_000:.2f}".replace(".", ",") + " mln"
    if n >= 10000:
        if lang == "en":
            return f"{n / 1000:.1f}k"
        return f"{n / 1000:.1f}".replace(".", ",") + " tys."
    return number(n, lang)


def money(value, lang="pl"):
    """Koszt raportowany przez Console (USD) bez zbędnych zer."""
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    s = f"{value:.8f}".rstrip("0").rstrip(".")
    if lang == "en":
        return f"{value:.2f}" if len(s.partition(".")[2]) < 2 else s
    return (f"{value:.2f}" if len(s.partition(".")[2]) < 2 else s).replace(".", ",")


def price(value, lang="pl"):
    """Cena za 1M tokenów zwięźle: $0.0185, $0.3099, $2.80 (PL z przecinkiem)."""
    if value is None:
        return "—"
    if not isinstance(value, Decimal):
        try:
            value = Decimal(str(value))
        except Exception:
            return "—"
    if not value.is_finite():
        return "—"
    a = abs(value)
    if a == 0:
        digits = 2
    elif a >= 1:
        digits = 2
    elif a >= Decimal("0.01"):
        digits = 4
    else:
        digits = 5
    q = value.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    s = f"{q:.{digits}f}"
    whole, _, frac = s.partition(".")
    frac = frac.rstrip("0")
    if len(frac) < 2:
        frac = (frac + "00")[:2]
    s = whole + "." + frac
    return s.replace(".", ",") if lang == "pl" else s


def price_short(value, lang="pl"):
    """Cena w USD za 1M tokenów, np. $0,0185."""
    if value is None:
        return "—"
    return "$" + price(value, lang)


def usd(value, digits=None, lang="pl"):
    """Kwota USD do widgetu: $0,84 / $26,31 (PL) albo $0.84 / $26.31 (EN)."""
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
    if lang == "en":
        return f"{q:,.{digits}f}"
    return f"{q:,.{digits}f}".replace(",", " ").replace(".", ",")
