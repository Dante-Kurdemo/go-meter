"""Odczyt OpenCode: konfiguracja dostawców, aktywny model i lokalna baza użycia.

Wszystko tylko do odczytu, bez sieci i bez zapisywania sekretów.
"""
import json
import os
import re
import sqlite3
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import paths
from .constants import UTC
from .models import Usage, today

ENV_REF = re.compile(r"^\{env:([A-Za-z_][A-Za-z0-9_]*)\}$")
FILE_REF = re.compile(r"^\{file:([^}]+)\}$")


# Keep quoted strings intact when stripping JSONC comments and trailing commas.
_STRING = r'"(?:[^"\\]|\\.)*"'
_COMMENTS = re.compile(_STRING + r"|//[^\r\n]*|/\*[\s\S]*?\*/")
_COMMAS = re.compile(_STRING + r"|,(?=\s*[}\]])")
OPENCODE_IDS = ("opencode", "opencode-go")


def config_path():
    path = paths.OPENCODE_CONFIG.expanduser()
    if not os.environ.get("GO_METER_OPENCODE_CONFIG") and not path.exists():
        jsonc = path.with_suffix(".jsonc")
        if jsonc.is_file():
            return jsonc
    return path


def load_config(path=None):
    """Read the selected global JSON/JSONC file, never a project in the cwd."""
    path = Path(path or config_path()).expanduser()
    try:
        text = path.read_text(encoding="utf-8-sig")
        text = _COMMENTS.sub(lambda m: " " if m[0].startswith("/") else m[0], text)
        text = _COMMAS.sub(lambda m: "" if m[0] == "," else m[0], text)
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def _plain_secret(value):
    if not isinstance(value, str):
        return ""
    value = value.strip()
    match = ENV_REF.match(value)
    if match:
        value = os.environ.get(match.group(1), "").strip()
    elif match := FILE_REF.match(value):
        try:
            secret = Path(match.group(1)).expanduser()
            if not secret.is_absolute():
                secret = config_path().parent / secret
            return paths.read_api_key_file(secret)
        except (RuntimeError, ValueError):
            return ""
    return value if paths.valid_token(value) else ""


def provider_id_from_model(model):
    """'getvibe/deepseek-v4.1' -> 'getvibe'; None dla pustego."""
    if not isinstance(model, str) or not model.strip():
        return ""
    return model.strip().split("/", 1)[0]


def active_model(cfg=None):
    """Aktywny model i dostawca z konfiguracji OpenCode."""
    cfg = load_config() if cfg is None else cfg
    model = cfg.get("model") if isinstance(cfg, dict) else ""
    if not isinstance(model, str) or "/" not in model:
        return "", "", ""
    provider, model_id = model.split("/", 1)
    if not paths.valid_provider(provider.strip()) or not model_id.strip():
        return "", "", ""
    return provider.strip(), model_id.strip(), model.strip()


def _provider_name(pid, item):
    name = item.get("name") if isinstance(item, dict) else ""
    return str(name).strip() if name else pid


def providers(cfg=None, *, resolve_keys=True):
    """Słownik dostawców z konfiguracji: nazwa, baseURL, klucz API (bez logowania)."""
    cfg = load_config() if cfg is None else cfg
    result = {}
    raw = cfg.get("provider") if isinstance(cfg, dict) else None
    if isinstance(raw, dict):
        for pid, item in raw.items():
            if not paths.valid_provider(pid) or not isinstance(item, dict):
                continue
            opts = item.get("options") if isinstance(item.get("options"), dict) else {}
            base = str(opts.get("baseURL") or opts.get("baseUrl") or "").strip()
            key = opts.get("apiKey") or opts.get("api_key") or ""
            result[pid] = {
                "id": pid,
                "name": _provider_name(pid, item),
                "base_url": base,
                "configured": True,
            }
            if resolve_keys:
                result[pid]["api_key"] = _plain_secret(key)
            else:
                result[pid]["key_ref"] = key
    return result


def provider_key(provider_id, info=None):
    """A session override wins over the private file, environment and config."""
    pid = str(provider_id or "").strip()
    if not paths.valid_provider(pid):
        return ""
    info = info or {}
    session_key = info.get("session_key")
    if session_key:
        return session_key if paths.valid_token(session_key) else ""
    token = "" if paths.KEYS_DIR.is_symlink() else paths.read_api_key_file(paths.key_path(pid))
    if token:
        return token
    env_name = re.sub(r"[^A-Za-z0-9]", "_", pid).upper() + "_API_KEY"
    # Punctuation and case can map several provider IDs to the account secret.
    token = "" if env_name == "GETVIBE_ACCOUNT_API_KEY" else os.environ.get(env_name, "").strip()
    token = token or str(info.get("api_key") or "").strip()
    if not token:
        token = _plain_secret(info.get("key_ref"))
    if token:
        return token if paths.valid_token(token) else ""
    if pid in OPENCODE_IDS:
        return paths.read_api_key_file(paths.KEY_FILE)
    return ""


def _dec(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return amount if amount.is_finite() and 0 <= amount <= 10**15 else None


def _int(value):
    if isinstance(value, bool):
        return 0
    try:
        n = int(value or 0)
    except (TypeError, ValueError, OverflowError):
        return 0
    return n if 0 <= n < 2**63 else 0


def local_usage(db_file=None, ref=None, days=30, provider=None):
    """Użycie z lokalnej bazy OpenCode dla dowolnego dostawcy.

    Czyta wiadomości asystenta (model.providerID, model.id, cost, tokens)
    i zwraca listę Usage pogrupowaną po dniu UTC, dostawcy i modelu.
    Brak bazy lub błąd SQLite zwraca None.
    """
    path = Path(db_file or paths.OPENCODE_DB).expanduser()
    if not path.is_file():
        return None
    ref = ref or today()
    start_day = ref - timedelta(days=max(0, int(days)) - 1)
    start_ms = int(datetime(start_day.year, start_day.month, start_day.day, tzinfo=UTC).timestamp() * 1000)
    sums = {}
    try:
        con = sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=3)
        try:
            # OpenCode has used two layouts. Never count the same history twice.
            legacy = not con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='session_message'"
            ).fetchone()
            query = ("SELECT time_created, data FROM message WHERE time_created >= ?" if legacy else
                     "SELECT time_created, data FROM session_message "
                     "WHERE type='assistant' AND time_created >= ?")
            cur = con.execute(query, (start_ms,))
            for created, raw in cur:
                try:
                    data = json.loads(raw)
                except (TypeError, ValueError, RecursionError):
                    continue
                if not isinstance(data, dict) or (legacy and data.get("role") != "assistant"):
                    continue
                tokens = data.get("tokens")
                if not isinstance(tokens, dict):
                    continue
                model = data.get("model") if isinstance(data.get("model"), dict) else {}
                pid = str(model.get("providerID") or data.get("providerID") or "").strip()
                if not paths.valid_provider(pid) or (provider and pid != provider):
                    continue
                mid = str(model.get("id") or data.get("modelID") or "").strip()
                if not mid:
                    continue
                try:
                    day = datetime.fromtimestamp(int(created) / 1000, tz=UTC).date()
                except (TypeError, ValueError, OSError, OverflowError):
                    continue
                if day < start_day or day > ref:
                    continue
                cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}
                key = (day, pid, mid)
                item = sums.setdefault(key, [0, 0, 0, 0, 0, 0, Decimal(0), 0])
                item[0] += 1
                item[1] += _int(tokens.get("input"))
                item[2] += _int(tokens.get("output"))
                item[3] += _int(cache.get("read"))
                item[4] += _int(cache.get("write"))
                item[5] += _int(tokens.get("reasoning"))
                cost = _dec(data.get("cost"))
                item[6] = item[6] + cost if item[6] is not None and cost is not None else None
                item[7] = max(item[7], int(created))
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return None
    # Auto uses the last active provider when no default model is configured.
    return [
        Usage(*key, *sums[key][:-1])
        for key in sorted(sums, key=lambda k: (sums[k][-1], k))
    ]


def local_providers(db_file=None, days=30):
    """Lista dostawców widocznych w lokalnej bazie OpenCode."""
    rows = local_usage(db_file=db_file, days=days)
    if not rows:
        return []
    return sorted({r.provider for r in rows})
