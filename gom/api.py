"""Komunikacja z OpenCode: dwa odczyty HTTPS, bez wywołań modeli i sekretów w logach."""
import csv
import io
import json
import math
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .constants import API_HOST, BILLING, EXPORT, GO, NAMES, VERSION
from .models import Meter, Row, decode_meter_left

MAX_RESPONSE_BYTES = 32 * 1024 * 1024
CSV_FIELDS = set(
    "day user_type user_id user_name provider model requests input_tokens "
    "output_tokens cost_usd".split()
)


class NoRedirect(HTTPRedirectHandler):
    """Klucz wysyłamy tylko na opencode.ai; przekierowanie nie może zmienić hosta."""

    def redirect_request(self, *args, **kwargs):
        return None


def decode_go(data):
    """Zdekoduj odpowiedź /inference/go/v1/usage na słownik Meter.

    API zwraca procent ZUŻYCIA, a Meter przechowuje rezerwę, bo historyczne
    próbki i prognoza liczone są od spadku rezerwy.
    """
    try:
        payload = json.loads(data)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Niepoprawny JSON limitów") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("usage"), dict):
        raise ValueError("Niepoprawny limit")
    usage = payload["usage"]
    result = {}
    for kind in NAMES:
        item = usage.get(kind)
        if not isinstance(item, dict):
            raise ValueError("Brak limitu " + kind)
        percent = item.get("percent")
        if isinstance(percent, bool) or not isinstance(percent, (int, float)):
            raise ValueError("Niepoprawny limit")
        if not math.isfinite(float(percent)) or not 0 <= percent <= 100:
            raise ValueError("Niepoprawny limit")
        raw_reset = item.get("resetsAt")
        if not isinstance(raw_reset, str):
            raise ValueError("Niepoprawny czas resetu")
        try:
            reset = datetime.fromisoformat(raw_reset.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Niepoprawny czas resetu") from exc
        if reset.tzinfo is None or reset.utcoffset() is None:
            raise ValueError("Niepoprawny czas resetu")
        blocked = item.get("status") == "rate-limited"
        result[kind] = Meter(
            decode_meter_left(percent, blocked), reset.timestamp(), blocked
        )
    return result


MICROCENTS_PER_USD = Decimal("100000000")


def _microcents_usd(value):
    """Zamień mikrocenty z API Console (dolary x 1e8) na Decimal USD."""
    if isinstance(value, bool):
        raise ValueError("Niepoprawny stan hajsu")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise ValueError("Niepoprawny stan hajsu") from None
    if not amount.is_finite() or amount < 0:
        raise ValueError("Niepoprawny stan hajsu")
    return amount / MICROCENTS_PER_USD


def decode_billing(data):
    """Zdekoduj GET /console/api/billing/status: saldo i dostępny kredyt w USD."""
    try:
        payload = json.loads(data)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Niepoprawny JSON salda") from exc
    if not isinstance(payload, dict):
        raise ValueError("Niepoprawny stan hajsu")
    balance = None
    available = None
    if payload.get("balanceMicroCents") is not None:
        balance = _microcents_usd(payload.get("balanceMicroCents"))
    if payload.get("availableMicroCents") is not None:
        available = _microcents_usd(payload.get("availableMicroCents"))
    if balance is None and available is None:
        raise ValueError("Brak salda w odpowiedzi")
    if available is None:
        available = balance
    if balance is None:
        balance = available
    return {
        "available": available,
        "balance": balance,
        "billing_mode": str(payload.get("billingMode") or ""),
        "mode": str(payload.get("mode") or ""),
        "currency": "USD",
        "source": "opencode-console",
    }


def decode_csv(data):
    """Zdekoduj eksport CSV raportu kont, zachowując pełne ID kont."""
    if not isinstance(data, str):
        raise ValueError("Niepoprawny raport CSV")
    stream = io.StringIO(data.lstrip("\ufeff"), newline="")
    try:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None or not CSV_FIELDS.issubset(set(reader.fieldnames)):
            raise ValueError("Brak pól w CSV")
        rows = []
        for line_no, item in enumerate(reader, start=2):
            try:
                def count(key):
                    raw = item.get(key)
                    if raw is None or str(raw).strip() == "":
                        return 0
                    value = int(str(raw).strip())
                    if value < 0:
                        raise ValueError
                    return value

                raw_cost = str(item.get("cost_usd") or "0").strip() or "0"
                usd = Decimal(raw_cost)
                if not usd.is_finite() or usd < 0:
                    raise ValueError
                day = date.fromisoformat(str(item.get("day") or "").strip())
                uid = str(item.get("user_id") or "").strip()
                model = str(item.get("model") or "").strip()
                if not uid or not model:
                    raise ValueError
                rows.append(Row(
                    day,
                    str(item.get("user_type") or "").strip(),
                    uid,
                    str(item.get("user_name") or ""),
                    str(item.get("provider") or "").strip(),
                    model,
                    count("requests"),
                    count("input_tokens"),
                    count("output_tokens"),
                    count("cache_read_tokens"),
                    count("cache_write_5m_tokens") + count("cache_write_1h_tokens"),
                    usd,
                ))
            except (ValueError, ArithmeticError, InvalidOperation, TypeError) as exc:
                raise ValueError(f"Niepełny wiersz raportu (linia {line_no})") from exc
        return rows
    except csv.Error as exc:
        raise ValueError("Niepoprawny raport CSV") from exc


def _allowed_path(path):
    if path in (GO, BILLING):
        return True
    if isinstance(path, str) and path.startswith(EXPORT):
        suffix = path[len(EXPORT):]
        if not suffix.endswith("d") or not suffix[:-1].isdigit():
            return False
        return 1 <= int(suffix[:-1]) <= 3650
    return False


def download(path, token, timeout=20, max_bytes=MAX_RESPONSE_BYTES):
    """Pobierz JSON limitów albo CSV raportu z opencode.ai (bez przekierowań)."""
    if not _allowed_path(path):
        raise ValueError("Nieznana ścieżka API")
    accept = "text/csv" if path.startswith(EXPORT) else "application/json"
    request = Request(
        "https://" + API_HOST + path,
        headers={
            "Authorization": "Bearer " + token,
            "User-Agent": "GoMeter/" + VERSION,
            "Accept": accept,
        },
    )
    with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
        payload = response.read(max_bytes + 1)
    if len(payload) > max_bytes:
        raise ValueError("Odpowiedź API zbyt duża")
    return payload.decode("utf-8-sig")


def safe_error(err, go):
    """Komunikat błędu bez treści HTTP, która może zawierać dane konta."""
    if isinstance(err, HTTPError):
        if go:
            return {
                401: "401 · sprawdź klucz",
                403: "403 · brak dostępu do Go",
                429: "429 · zbyt wiele odczytów",
            }.get(err.code, f"HTTP {err.code}")
        return {
            401: "401 · sprawdź klucz",
            403: "403 · potrzebne Usage → Read i konto uprawnione do eksportu",
            429: "429 · zbyt wiele odczytów",
        }.get(err.code, f"HTTP {err.code}")
    if isinstance(err, (URLError, TimeoutError, OSError)):
        return "brak połączenia z OpenCode"
    return "nieoczekiwany format odpowiedzi"
