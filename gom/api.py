"""Adaptery dostawców: saldo, limity i użycie. Odczyty HTTPS tylko do odczytu.

Każdy dostawca może mieć własny adapter (GetVibeAPI, OpenCode Go, OpenRouter)
albo korzystać z uniwersalnego czytnika lokalnej bazy OpenCode. Klucze nigdy
nie trafiają do logów, a przekierowania HTTP nie zmieniają hosta.
"""
import json
import math
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .constants import (
    BILLING, GETVIBE_HOST, GO, NAMES, OPENCODE_HOST, VERSION,
)
from .i18n import tr
from .models import Usage
from .opencode import provider_key, provider_id_from_model  # noqa: F401 (re-eksport)

MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    """Klucz wysyłamy tylko pod skonfigurowany adres; przekierowanie zmieniłoby host."""

    def redirect_request(self, *args, **kwargs):
        return None


def _decimal(value, message="Niepoprawna kwota"):
    if isinstance(value, bool) or value is None:
        raise ValueError(message)
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(message) from None
    if not amount.is_finite() or amount < 0:
        raise ValueError(message)
    return amount


def _int(value, message="Niepoprawna liczba"):
    if isinstance(value, bool):
        raise ValueError(message)
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise ValueError(message) from None
    if result < 0:
        raise ValueError(message)
    return result


def _loads(data):
    try:
        return json.loads(data)
    except (TypeError, ValueError) as exc:
        raise ValueError("Niepoprawny JSON") from exc


def decode_getvibe_key_usage(data, provider="getvibe"):
    """Zdekoduj GET /api/key/usage GetVibeAPI."""
    payload = _loads(data)
    if not isinstance(payload, dict):
        raise ValueError("Niepoprawna odpowiedź salda")
    raw_balance = payload.get("balanceUsd")
    if raw_balance is None:
        raw_balance = payload.get("balance_usd", payload.get("balance"))
    if raw_balance is None:
        raise ValueError("Brak salda w odpowiedzi")
    summary = {
        "balance": _decimal(raw_balance, "Niepoprawne saldo"),
        "currency": str(payload.get("currency") or "USD"),
        "source": "getvibe",
        "requests_today": None,
    }
    if payload.get("spendTodayUsd") is not None:
        summary["today_cost"] = _decimal(payload.get("spendTodayUsd"))
        summary["requests_today"] = _int(payload.get("requestsToday", 0))
    if payload.get("spendMonthUsd") is not None:
        summary["month_cost"] = _decimal(payload.get("spendMonthUsd"))
    limit = payload.get("spendLimit")
    if limit is not None:
        summary["spend_limit"] = _decimal(limit, "Niepoprawny limit")
        summary["limit_window"] = str(payload.get("limitWindow") or "")
        summary["window_resets_at"] = payload.get("windowResetsAt")
    return summary


def decode_getvibe_usage(data, provider="getvibe"):
    """Zdekoduj GET /v1/usage?group_by=day,model (statistics.groups)."""
    payload = _loads(data)
    stats = payload.get("statistics") if isinstance(payload, dict) else None
    if not isinstance(stats, dict) or not isinstance(stats.get("groups"), list):
        raise ValueError("Niepoprawna odpowiedź użycia")
    rows = {}
    for item in stats["groups"]:
        if not isinstance(item, dict):
            raise ValueError("Niepoprawny wiersz użycia")
        try:
            day = date.fromisoformat(str(item.get("day") or ""))
            model = str(item.get("model") or "").strip()
            if not model:
                raise ValueError
            row = Usage(
                day, provider, model,
                _int(item.get("requests", 0)),
                _int(item.get("input_tokens", 0)),
                _int(item.get("output_tokens", 0)),
                _int(item.get("cached_tokens", 0)),
                0,
                _int(item.get("reasoning_tokens", 0)),
                _decimal(item.get("cost", 0)),
            )
        except (ValueError, TypeError):
            raise ValueError("Niepoprawny wiersz użycia") from None
        key = row.key
        if key in rows:
            prev = rows[key]
            rows[key] = Usage(
                prev.day, prev.provider, prev.model,
                prev.calls + row.calls, prev.tin + row.tin, prev.tout + row.tout,
                prev.cached + row.cached, prev.cache_write + row.cache_write,
                prev.reasoning + row.reasoning, prev.usd + row.usd,
            )
        else:
            rows[key] = row
    complete = bool((stats.get("range") or {}).get("complete", True))
    return sorted(rows.values(), key=lambda r: (r.day, r.model)), complete


def decode_opencode_limits(data):
    """Zdekoduj GET /inference/go/v1/usage OpenCode Go na listę limitów."""
    payload = _loads(data)
    if not isinstance(payload, dict) or not isinstance(payload.get("usage"), dict):
        raise ValueError("Niepoprawny limit")
    usage = payload["usage"]
    limits = []
    for key in NAMES:
        item = usage.get(key)
        if not isinstance(item, dict):
            raise ValueError("Brak limitu " + key)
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
        used = 100 if blocked else round(float(percent))
        limits.append({
            "key": key,
            "used": max(0, min(100, used)),
            "reset": reset.timestamp(),
            "blocked": blocked,
        })
    return limits


def decode_opencode_billing(data):
    """Zdekoduj GET /console/api/billing/status OpenCode Go (mikrocenty USD)."""
    payload = _loads(data)
    if not isinstance(payload, dict):
        raise ValueError("Niepoprawne saldo")
    balance = available = None
    for raw, target in (
        (payload.get("balanceMicroCents"), "balance"),
        (payload.get("availableMicroCents"), "available"),
    ):
        if raw is None:
            continue
        if isinstance(raw, bool):
            raise ValueError("Niepoprawne saldo")
        try:
            amount = Decimal(str(raw))
        except (InvalidOperation, TypeError):
            raise ValueError("Niepoprawne saldo") from None
        if not amount.is_finite() or amount < 0:
            raise ValueError("Niepoprawne saldo")
        amount /= Decimal("100000000")
        if target == "balance":
            balance = amount
        else:
            available = amount
    if balance is None and available is None:
        raise ValueError("Brak salda w odpowiedzi")
    return {
        "balance": available if available is not None else balance,
        "available": available if available is not None else balance,
        "currency": "USD",
        "source": "opencode-go",
    }


def decode_openrouter_credits(data):
    """Zdekoduj GET /api/v1/credits OpenRouter."""
    payload = _loads(data)
    item = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(item, dict):
        raise ValueError("Niepoprawne saldo")
    total = _decimal(item.get("total_credits"), "Niepoprawne saldo")
    used = _decimal(item.get("total_usage", 0), "Niepoprawne saldo")
    return {
        "balance": max(Decimal(0), total - used),
        "currency": "USD",
        "source": "openrouter",
    }


def decode_generic_balance(data):
    """Wyciągnij saldo z typowych odpowiedzi OpenAI-compatible (USD)."""
    payload = _loads(data)
    if not isinstance(payload, dict):
        raise ValueError("Niepoprawne saldo")
    candidates = []
    for source in (payload, payload.get("data") if isinstance(payload.get("data"), dict) else {}):
        for key in ("balance_usd", "balanceUsd", "total_balance", "balance", "available"):
            if source.get(key) is not None:
                candidates.append(source.get(key))
    infos = payload.get("balance_infos")
    if isinstance(infos, list) and infos and isinstance(infos[0], dict):
        candidates.append(infos[0].get("total_balance"))
    for raw in candidates:
        try:
            return _decimal(raw)
        except ValueError:
            continue
    raise ValueError("Brak salda w odpowiedzi")


def _subscription_balance(sub_data, usage_data):
    sub = _loads(sub_data)
    usage = _loads(usage_data)
    if not isinstance(sub, dict) or not isinstance(usage, dict):
        raise ValueError("Niepoprawne saldo")
    raw_limit = sub.get("hard_limit_usd")
    if raw_limit is None:
        raw_limit = sub.get("soft_limit_usd")
    if raw_limit is None:
        raise ValueError("Brak limitu w odpowiedzi")
    limit = _decimal(raw_limit, "Niepoprawne saldo")
    raw_usage = usage.get("total_usage", 0)
    if isinstance(raw_usage, bool) or raw_usage is None:
        raise ValueError("Niepoprawne saldo")
    try:
        used_cents = Decimal(str(raw_usage))
    except (InvalidOperation, TypeError):
        raise ValueError("Niepoprawne saldo") from None
    if not used_cents.is_finite() or used_cents < 0:
        raise ValueError("Niepoprawne saldo")
    # endpoint /dashboard/billing/usage zwraca total_usage w centach USD
    used = used_cents / Decimal(100)
    return max(Decimal(0), limit - used)


def provider_kind(provider_id, info=None):
    """Rozpoznaj adapter po ID dostawcy lub adresie baseURL."""
    pid = str(provider_id or "").strip().lower()
    info = info or {}
    base = str(info.get("base_url") or "").strip()
    host = (urlsplit(base).hostname or "").lower()
    if pid == "getvibe" or host.endswith(GETVIBE_HOST):
        return "getvibe"
    if pid in ("opencode-go", "opencode") or host.endswith(OPENCODE_HOST):
        return "opencode-go"
    if pid == "openrouter" or host.endswith("openrouter.ai"):
        return "openrouter"
    return "generic"


def _origin(url, default=""):
    url = str(url or default or "").strip()
    if not url:
        return ""
    parts = urlsplit(url)
    scheme = (parts.scheme or "").lower()
    host = parts.hostname or ""
    if not host or "@" in parts.netloc:
        return ""
    if scheme == "https":
        pass
    elif scheme == "http" and host in ("localhost", "127.0.0.1", "::1"):
        pass
    else:
        return ""
    port = ":" + str(parts.port) if parts.port else ""
    return f"{scheme}://{host}{port}"


def download_url(url, token, timeout=15, max_bytes=MAX_RESPONSE_BYTES):
    """Pobierz JSON z dozwolonego adresu HTTPS (bez przekierowań)."""
    parts = urlsplit(url)
    if (parts.scheme not in ("https", "http") or not parts.hostname
            or "@" in parts.netloc):
        raise ValueError("Niedozwolony adres API")
    request = Request(
        url,
        headers={
            "Authorization": "Bearer " + token,
            "User-Agent": "GoMeter/" + VERSION,
            "Accept": "application/json",
        },
    )
    with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
        payload = response.read(max_bytes + 1)
    if len(payload) > max_bytes:
        raise ValueError("Odpowiedź API zbyt duża")
    return payload.decode("utf-8-sig")


def _get_json(url, token, timeout=15):
    return download_url(url, token, timeout=timeout)


def fetch_provider_snapshot(provider_id, info=None, lang="pl", timeout=15, ref=None):
    """Pobierz saldo/limity i (gdy API je daje) użycie dla dostawcy.

    Zwraca (summary, rows, error). summary/rows mogą być None, a error pusty,
    gdy dostawca po prostu nie udostępnia salda (wtedy działa lokalna baza).
    """
    info = dict(info or {})
    pid = str(provider_id or "").strip()
    kind = provider_kind(pid, info)
    token = provider_key(pid, info)
    summary, rows, errors = None, None, []

    def note(exc, balance=False):
        text = safe_error(exc, lang)
        if text and text not in errors:
            errors.append(text)

    if kind == "getvibe":
        origin = _origin(info.get("base_url"), "https://getvibeapi.com/v1") or "https://getvibeapi.com"
        if not token:
            return None, None, tr(lang, "err_nokey")
        try:
            raw = _get_json(origin + "/api/key/usage", token, timeout)
            summary = decode_getvibe_key_usage(raw, pid)
            summary["source"] = "getvibe"
        except Exception as exc:
            note(exc, True)
        try:
            raw = _get_json(origin + "/v1/usage?group_by=day,model&period=30d", token, timeout)
            rows, complete = decode_getvibe_usage(raw, pid)
            if not complete and summary is not None:
                summary["partial"] = True
        except Exception as exc:
            note(exc)
        return summary, rows, " · ".join(errors)

    if kind == "opencode-go":
        origin = _origin(info.get("base_url"), "https://opencode.ai") or "https://opencode.ai"
        if not token:
            return None, None, tr(lang, "err_nokey")
        limits = None
        try:
            raw = _get_json(origin + GO, token, timeout)
            limits = decode_opencode_limits(raw)
        except Exception as exc:
            note(exc)
        summary = {"source": "opencode-go", "currency": "USD"}
        if limits is not None:
            summary["limits"] = limits
        try:
            raw = _get_json(origin + BILLING, token, timeout)
            billing = decode_opencode_billing(raw)
            summary["balance"] = billing["balance"]
        except Exception as exc:
            note(exc, True)
        if len(summary) == 2:
            summary = None
        return summary, None, " · ".join(errors)

    if kind == "openrouter":
        raw_base = str(info.get("base_url") or "https://openrouter.ai/api/v1").strip().rstrip("/")
        if not _origin(raw_base):
            raw_base = "https://openrouter.ai/api/v1"
        if not token:
            return None, None, tr(lang, "err_nokey")
        try:
            raw = _get_json(raw_base + "/credits", token, timeout)
            return decode_openrouter_credits(raw), None, ""
        except Exception as exc:
            note(exc, True)
            return None, None, " · ".join(errors)

    # Uniwersalny adapter OpenAI-compatible: próbuje typowych endpointów salda.
    base = _origin(info.get("base_url"))
    if not base or not token:
        return None, None, ""
    candidate_base = str(info.get("base_url") or "").strip().rstrip("/")
    attempts = [candidate_base + "/balance", base + "/v1/balance"]
    for url in attempts:
        try:
            raw = _get_json(url, token, timeout=8)
            summary = decode_generic_balance(raw)
            summary = {"balance": summary, "currency": "USD", "source": "generic"}
            return summary, None, ""
        except HTTPError as exc:
            if exc.code in (401, 402, 429):
                return None, None, safe_error(exc, lang)
        except Exception:
            pass
    sub_url = candidate_base + "/dashboard/billing/subscription"
    usage_url = candidate_base + "/dashboard/billing/usage"
    try:
        sub_raw = _get_json(sub_url, token, timeout=8)
        usage_raw = _get_json(usage_url, token, timeout=8)
        balance = _subscription_balance(sub_raw, usage_raw)
        return {"balance": balance, "currency": "USD", "source": "generic"}, None, ""
    except HTTPError as exc:
        if exc.code in (401, 402, 429):
            return None, None, safe_error(exc, lang)
        return None, None, ""
    except Exception:
        return None, None, ""


def safe_error(err, go=False, lang="pl", balance=False):
    """Komunikat błędu bez treści HTTP, która może zawierać dane konta."""
    if isinstance(err, HTTPError):
        if err.code == 401:
            return tr(lang, "err_401")
        if err.code == 402:
            return tr(lang, "err_402")
        if err.code == 403:
            return tr(lang, "err_403")
        if err.code == 429:
            return tr(lang, "err_429")
        return f"HTTP {err.code}"
    if isinstance(err, (URLError, TimeoutError, OSError)):
        return tr(lang, "err_conn")
    return tr(lang, "err_format")
