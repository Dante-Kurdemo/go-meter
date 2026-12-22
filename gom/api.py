"""Adaptery dostawców: saldo, limity i użycie. Odczyty HTTPS tylko do odczytu.

Każdy dostawca może mieć własny adapter (GetVibeAPI, OpenCode Go, OpenRouter)
albo korzystać z uniwersalnego czytnika lokalnej bazy OpenCode. Klucze nigdy
nie trafiają do logów, a przekierowania HTTP nie zmieniają hosta.
"""
import json
import math
import os
import time
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import paths
from .constants import (
    BILLING, GETVIBE_HOST, GO, MODELS_DEV_CATALOG, NAMES, OPENCODE_CATALOG,
    OPENCODE_HOST, VERSION,
)
from .i18n import tr
from .models import Usage
from .opencode import provider_key, provider_id_from_model  # noqa: F401 (re-eksport)
from .paths import valid_token

MAX_RESPONSE_BYTES = 8 * 1024 * 1024
CATALOG_MAX_BYTES = 16 * 1024 * 1024
PRICING_TTL = 1800  # ceny zmieniają się rzadko; odświeżaj co 30 minut
_PRICING_CACHE = {}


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
    if not amount.is_finite() or not 0 <= amount <= 10**15:
        raise ValueError(message)
    return amount


def _int(value, message="Niepoprawna liczba"):
    if isinstance(value, bool):
        raise ValueError(message)
    try:
        result = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(message) from None
    if not 0 <= result < 2**63:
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
    allowance = payload.get("allowance", False)
    if not isinstance(allowance, bool):
        raise ValueError("Invalid GetVibe allowance flag")
    balance = _decimal(raw_balance, "Niepoprawne saldo")
    summary = {
        "balance": balance,
        "account_balance": None if allowance else balance,
        "key_balance": balance,
        "key_remaining": balance if allowance else None,
        "key_allowance": allowance,
        "currency": str(payload.get("currency") or "USD"),
        "source": "getvibe",
        "requests_today": None,
        # GetVibeAPI with a key spend limit returns the key's remaining
        # allowance in balanceUsd, not the account balance (allowance=true).
        "allowance": allowance,
        "balance_kind": "key_allowance" if allowance else "account",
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
                _decimal(item["cost"]) if item.get("cost") is not None else None,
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
                prev.reasoning + row.reasoning,
                prev.usd + row.usd if prev.usd is not None and row.usd is not None else None,
            )
        else:
            rows[key] = row
    complete = (stats.get("range") or {}).get("complete", True) is True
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
        amount = _decimal(raw, "Niepoprawne saldo") / Decimal("100000000")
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
    used = _decimal(item.get("total_usage"), "Niepoprawne saldo")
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
        keys = ["balance_usd", "balanceUsd"]
        if str(source.get("currency") or payload.get("currency") or "USD").upper() == "USD":
            keys.extend(("total_balance", "balance", "available"))
        for key in keys:
            if source.get(key) is not None:
                candidates.append(source.get(key))
    infos = payload.get("balance_infos")
    if isinstance(infos, list):
        for info in infos:
            if isinstance(info, dict) and str(info.get("currency", "USD")).upper() == "USD":
                candidates.append(info.get("total_balance"))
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
    raw_usage = usage.get("total_usage")
    if isinstance(raw_usage, bool) or raw_usage is None:
        raise ValueError("Niepoprawne saldo")
    used_cents = _decimal(raw_usage)
    # endpoint /dashboard/billing/usage zwraca total_usage w centach USD
    used = used_cents / Decimal(100)
    return max(Decimal(0), limit - used)


def _price_entry(inp, out, cache_read=None, cache_write=None, source="", peak=False):
    """Jedna cena modelu w USD za 1M tokenów (None gdy brak ceny wejścia/wyjścia)."""
    if inp is None or out is None:
        return None
    try:
        input_usd = _decimal(inp, "Niepoprawna cena")
        output_usd = _decimal(out, "Niepoprawna cena")
    except ValueError:
        return None
    entry = {
        "input": input_usd,
        "output": output_usd,
        "cache_read": None,
        "cache_write": None,
        "currency": "USD",
        "unit": "1M",
        "source": source,
    }
    for key, raw in (("cache_read", cache_read), ("cache_write", cache_write)):
        if raw is None:
            continue
        try:
            entry[key] = _decimal(raw, "Niepoprawna cena")
        except ValueError:
            pass
    if peak:
        entry["peak"] = True
    return entry


def decode_getvibe_pricing(data):
    """Zdekoduj GET /v1/pricing GetVibeAPI (USD za 1M tokenów, warianty tras)."""
    payload = _loads(data)
    items = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise ValueError("Niepoprawny cennik")
    prices = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        model = str(item.get("model") or "").strip()
        if not model:
            continue
        variants = item.get("variants") if isinstance(item.get("variants"), list) else []
        default = None
        for variant in variants:
            if not isinstance(variant, dict):
                continue
            address = str(variant.get("addressAs") or "").strip()
            if not address:
                continue
            entry = _price_entry(
                variant.get("inputUsd"), variant.get("outputUsd"),
                variant.get("cacheReadUsd"), variant.get("cacheWriteUsd"),
                source="getvibe",
            )
            if entry is not None:
                prices[address] = entry
            if address == model or variant.get("isDefault"):
                if default is None or address == model:
                    default = entry
        if default is not None:
            prices.setdefault(model, default)
        else:
            pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
            typical = pricing.get("priceTypical") if isinstance(pricing.get("priceTypical"), dict) else pricing.get("priceFrom")
            if isinstance(typical, dict):
                entry = _price_entry(
                    typical.get("input"), typical.get("output"),
                    source="getvibe",
                )
                if entry is not None:
                    prices.setdefault(model, entry)
    if not prices:
        raise ValueError("Brak cen w odpowiedzi")
    return prices


def _catalog_model_cost(model):
    """Wyciągnij cenę z wpisu katalogu models.dev albo models.opencode.ai v2."""
    if not isinstance(model, dict):
        return None
    cost = model.get("cost")
    if not isinstance(cost, dict):
        return None
    peak = bool(model.get("multipliers"))
    text = cost.get("text") if isinstance(cost.get("text"), dict) else None
    if text is not None:
        inp = text.get("input")
        out = text.get("output")
        input_usd = inp.get("price") if isinstance(inp, dict) else inp
        output_usd = out.get("price") if isinstance(out, dict) else out
        cache = inp.get("cache") if isinstance(inp, dict) and isinstance(inp.get("cache"), dict) else {}
        cache_read = cache.get("read")
        cache_write = cache.get("write")
    else:
        input_usd = cost.get("input")
        output_usd = cost.get("output")
        cache_read = cost.get("cache_read")
        cache_write = cost.get("cache_write")
    return _price_entry(input_usd, output_usd, cache_read, cache_write, source="opencode", peak=peak)


def decode_catalog_pricing(data, provider_id="opencode-go"):
    """Zdekoduj katalog modeli (models.opencode.ai v2 lub models.dev)."""
    payload = _loads(data)
    if not isinstance(payload, dict):
        raise ValueError("Niepoprawny katalog")
    provider = payload.get(provider_id)
    if not isinstance(provider, dict) or not isinstance(provider.get("models"), dict):
        raise ValueError("Brak dostawcy w katalogu")
    prices = {}
    for model_id, model in provider["models"].items():
        entry = _catalog_model_cost(model)
        if entry is not None:
            prices[str(model_id)] = entry
    if not prices:
        raise ValueError("Brak cen w katalogu")
    return prices


def decode_openrouter_pricing(data):
    """Zdekoduj GET /models OpenRouter (ceny za token -> USD za 1M)."""
    payload = _loads(data)
    items = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise ValueError("Niepoprawny cennik")
    prices = {}
    million = Decimal(1000000)

    def per_million(raw):
        if raw is None:
            return None
        try:
            value = _decimal(raw)
        except ValueError:
            return None
        return value * million

    for item in items:
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id") or "").strip()
        pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else None
        if not model_id or not pricing:
            continue
        entry = _price_entry(
            per_million(pricing.get("prompt")), per_million(pricing.get("completion")),
            per_million(pricing.get("input_cache_read")),
            per_million(pricing.get("input_cache_write")),
            source="openrouter",
        )
        if entry is not None:
            prices[model_id] = entry
    if not prices:
        raise ValueError("Brak cen w odpowiedzi")
    return prices


def _host_matches(host, domain):
    host = str(host or "").lower().rstrip(".")
    domain = str(domain or "").lower()
    return bool(host and domain) and (host == domain or host.endswith("." + domain))


def provider_kind(provider_id, info=None):
    """Rozpoznaj adapter po ID dostawcy lub adresie baseURL (dokładna domena)."""
    pid = str(provider_id or "").strip().lower()
    info = info or {}
    base = str(info.get("base_url") or "").strip()
    try:
        host = (urlsplit(base).hostname or "").lower()
    except ValueError:
        host = ""
    if pid in ("opencode-go", "opencode"):
        return "opencode-go"
    if pid in ("getvibe", "openrouter"):
        return pid
    if _host_matches(host, GETVIBE_HOST):
        return "getvibe"
    if _host_matches(host, OPENCODE_HOST):
        return "opencode-go"
    if _host_matches(host, "openrouter.ai"):
        return "openrouter"
    return "generic"


def _origin(url, *, allow_query=False):
    """Validate before routing an authenticated request, including the final URL."""
    if not url or "\\" in url or "#" in url or ("?" in url and not allow_query):
        return ""
    if any(ord(c) <= 32 or ord(c) == 127 for c in url):
        return ""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return ""
    scheme = (parts.scheme or "").lower()
    host = parts.hostname or ""
    if not host or "@" in parts.netloc or "%" in parts.netloc or port == 0:
        return ""
    if scheme == "https":
        pass
    elif scheme == "http" and host in ("localhost", "127.0.0.1", "::1"):
        pass
    else:
        return ""
    if ":" in host:
        host = "[" + host + "]"
    return f"{scheme}://{host}" + (f":{port}" if port else "")


_DEFAULT_BASE = {
    "getvibe": "https://getvibeapi.com/v1",
    "opencode-go": "https://opencode.ai",
    "openrouter": "https://openrouter.ai/api/v1",
}


def _api_base(kind, info, network):
    """An explicit, invalid base must never send a key to the default host."""
    if network == "off":
        return ""
    base = str(info.get("base_url") or _DEFAULT_BASE.get(kind, "")).strip().rstrip("/")
    if not base:
        return ""
    origin = _origin(base)
    if not origin:
        raise ValueError("Invalid API base URL")
    if network != "all":
        if kind not in _DEFAULT_BASE:
            return ""
        domain = urlsplit(_DEFAULT_BASE[kind]).hostname
        parts = urlsplit(origin)
        if (parts.scheme != "https" or parts.port not in (None, 443)
                or parts.hostname not in (domain, "api." + domain)):
            return ""
    return base


def download_url(url, token, timeout=15, max_bytes=MAX_RESPONSE_BYTES):
    """Pobierz JSON z dozwolonego adresu HTTPS (bez przekierowań)."""
    if not _origin(url, allow_query=True) or (token and not valid_token(token)):
        raise ValueError("Niedozwolony adres API")
    headers = {
        "User-Agent": "GoMeter/" + VERSION,
        "Accept": "application/json",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(url, headers=headers)
    with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
        payload = response.read(max_bytes + 1)
    if len(payload) > max_bytes:
        raise ValueError("Odpowiedź API zbyt duża")
    return payload.decode("utf-8-sig")


def _get_json(url, token, timeout=15):
    return download_url(url, token, timeout=timeout)


def fetch_pricing(provider_id, info=None, lang="pl", timeout=15, refresh=False, network="known"):
    """Pobierz ceny modeli właściwe dla dostawcy (USD za 1M tokenów).

    GetVibeAPI: /v1/pricing z kluczem (warianty tras). OpenCode (Go): publiczny
    katalog models.opencode.ai z fallbackiem models.dev. OpenRouter: /models.
    Wynik jest cache'owany w pamięci 30 minut. Błąd cennika nigdy nie psuje
    salda ani użycia — zwraca pusty słownik.
    """
    info = dict(info or {})
    pid = str(provider_id or "").strip()
    kind = provider_kind(pid, info)
    try:
        base = _api_base(kind, info, network)
    except ValueError:
        return {}, "", False
    if not base or kind == "generic":
        return {}, "", False
    cache_key = (kind, pid, base)
    now = time.time()
    cached = _PRICING_CACHE.get(cache_key)
    if cached and not refresh and now - cached[0] < PRICING_TTL:
        return cached[1], cached[2], cached[3]
    token = provider_key(pid, info)
    source = ""
    prices = {}
    try:
        if kind == "getvibe":
            origin = _origin(base)
            if token:
                prices = decode_getvibe_pricing(_get_json(origin + "/v1/pricing", token, timeout))
                source = "getvibe"
        elif kind in ("opencode-go", "opencode"):
            for url in (OPENCODE_CATALOG, MODELS_DEV_CATALOG):
                try:
                    raw = download_url(url, "", timeout=timeout, max_bytes=CATALOG_MAX_BYTES)
                    prices = decode_catalog_pricing(raw, pid)
                    source = "opencode" if url == OPENCODE_CATALOG else "models.dev"
                    break
                except Exception:
                    continue
        elif kind == "openrouter":
            prices = decode_openrouter_pricing(
                _get_json(base + "/models", token, timeout)
            )
            source = "openrouter"
    except Exception:
        prices, source = {}, ""
    if prices:
        _PRICING_CACHE[cache_key] = (now, prices, source, True)
    return prices, source, bool(prices)


def _with_prices(summary, provider_id, info, lang, timeout, network):
    prices, source, _ = fetch_pricing(provider_id, info, lang, timeout, network=network)
    if not prices:
        return summary
    if summary is None:
        summary = {"currency": "USD", "source": provider_kind(provider_id, info)}
    summary["prices"] = prices
    summary["prices_source"] = source
    return summary


def _add_getvibe_account_balance(summary, info, token, timeout):
    """Keep usage and limit data tied to the primary key, even in custom URL mode."""
    if not summary["key_allowance"]:
        return
    trusted_base = _api_base("getvibe", info, "known")
    if not trusted_base:
        return
    account_token = os.environ.get("GETVIBE_ACCOUNT_API_KEY", "").strip()
    if not account_token and not paths.KEYS_DIR.is_symlink():
        account_token = paths.read_api_key_file(paths.KEYS_DIR / "getvibe-account")
    if not valid_token(account_token) or account_token == token:
        return
    try:
        raw = _get_json(_origin(trusted_base) + "/api/key/usage", account_token, timeout)
        account = decode_getvibe_key_usage(raw)
    except Exception:
        # Optional lookup failed. The primary key's allowance is still usable.
        return
    if account["account_balance"] is None or account["currency"] != summary["currency"]:
        return
    summary.update(account_balance=account["balance"], balance=account["balance"],
                   balance_kind="account", allowance=False)


def fetch_provider_snapshot(provider_id, info=None, lang="pl", timeout=15, ref=None, network="known"):
    """Pobierz saldo/limity i (gdy API je daje) użycie dla dostawcy.

    Zwraca (summary, rows, error). summary/rows mogą być None, a error pusty,
    gdy dostawca po prostu nie udostępnia salda (wtedy działa lokalna baza).
    """
    info = dict(info or {})
    pid = str(provider_id or "").strip()
    kind = provider_kind(pid, info)
    try:
        raw_base = _api_base(kind, info, network)
    except ValueError:
        return None, None, tr(lang, "err_url")
    if not raw_base:
        return None, None, ""
    origin = _origin(raw_base)
    token = provider_key(pid, info)
    summary, rows, errors = None, None, []

    def note(exc):
        text = safe_error(exc, lang=lang)
        if text and text not in errors:
            errors.append(text)

    if kind == "getvibe":
        if not token:
            return None, None, tr(lang, "err_nokey")
        try:
            raw = _get_json(origin + "/api/key/usage", token, timeout)
            summary = decode_getvibe_key_usage(raw, pid)
            _add_getvibe_account_balance(summary, info, token, timeout)
        except Exception as exc:
            note(exc)
        try:
            raw = _get_json(origin + "/v1/usage?group_by=day,model&period=30d", token, timeout)
            rows, complete = decode_getvibe_usage(raw, pid)
            if not complete:
                if summary is None:
                    summary = {"source": "getvibe", "currency": "USD"}
                summary["partial"] = True
        except Exception as exc:
            note(exc)
        summary = _with_prices(summary, pid, info, lang, timeout, network)
        return summary, rows, " · ".join(errors)

    if kind == "opencode-go":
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
            note(exc)
        if len(summary) == 2:
            summary = None
        summary = _with_prices(summary, pid, info, lang, timeout, network)
        return summary, None, " · ".join(errors)

    if kind == "openrouter":
        if not token:
            return None, None, tr(lang, "err_nokey")
        try:
            raw = _get_json(raw_base + "/credits", token, timeout)
            summary = _with_prices(decode_openrouter_credits(raw), pid, info, lang, timeout, network)
            return summary, None, ""
        except Exception as exc:
            note(exc)
            return None, None, " · ".join(errors)

    # Uniwersalny adapter OpenAI-compatible: próbuje typowych endpointów salda.
    if not token:
        return None, None, ""
    attempts = dict.fromkeys((raw_base + "/balance", origin + "/v1/balance"))
    for url in attempts:
        try:
            raw = _get_json(url, token, timeout=8)
            summary = decode_generic_balance(raw)
            summary = {"balance": summary, "currency": "USD", "source": "generic"}
            return summary, None, ""
        except HTTPError as exc:
            if exc.code in (401, 402, 403, 429):
                return None, None, safe_error(exc, lang=lang)
        except Exception:
            pass
    sub_url = raw_base + "/dashboard/billing/subscription"
    usage_url = raw_base + "/dashboard/billing/usage"
    try:
        sub_raw = _get_json(sub_url, token, timeout=8)
        usage_raw = _get_json(usage_url, token, timeout=8)
        balance = _subscription_balance(sub_raw, usage_raw)
        return {"balance": balance, "currency": "USD", "source": "generic"}, None, ""
    except HTTPError as exc:
        if exc.code in (401, 402, 403, 429):
            return None, None, safe_error(exc, lang=lang)
        return None, None, ""
    except Exception:
        return None, None, ""


def safe_error(err, lang="pl"):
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
