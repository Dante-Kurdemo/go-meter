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


def load_config(path=None):
    """Wczytaj opencode.json; przy błędzie zwróć pusty słownik."""
    path = Path(path or paths.OPENCODE_CONFIG).expanduser()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, UnicodeError):
        return {}


def _plain_secret(value, base_dir=None):
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if not value:
        return ""
    match = ENV_REF.match(value)
    if match:
        return os.environ.get(match.group(1), "").strip()
    match = FILE_REF.match(value)
    if match:
        secret = Path(match.group(1)).expanduser()
        return read_private_file(secret)
    return value


def read_private_file(path):
    """Odczytaj sekret tylko z pliku regularnego 0600 należącego do użytkownika."""
    import stat
    path = Path(path)
    try:
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
            return ""
        if st.st_uid != os.getuid() or st.st_mode & 0o077 or st.st_size > 4096:
            return ""
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return ""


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
    return provider.strip(), model_id.strip(), model.strip()


def _provider_name(pid, item):
    name = item.get("name") if isinstance(item, dict) else ""
    return str(name).strip() if name else pid


def providers(cfg=None):
    """Słownik dostawców z konfiguracji: nazwa, baseURL, klucz API (bez logowania)."""
    cfg = load_config() if cfg is None else cfg
    result = {}
    raw = cfg.get("provider") if isinstance(cfg, dict) else None
    if isinstance(raw, dict):
        for pid, item in raw.items():
            if not isinstance(pid, str) or not isinstance(item, dict):
                continue
            opts = item.get("options") if isinstance(item.get("options"), dict) else {}
            base = str(opts.get("baseURL") or opts.get("baseUrl") or "").strip().rstrip("/")
            key = _plain_secret(opts.get("apiKey") or opts.get("api_key") or "")
            result[pid] = {
                "id": pid,
                "name": _provider_name(pid, item),
                "base_url": base,
                "api_key": key,
                "configured": True,
            }
    return result


def provider_key(provider_id, info=None):
    """Klucz dostawcy: plik keys/<id> (0600), env <ID>_API_KEY, konfiguracja OpenCode.

    Dla zgodności ze starszą wersją plik ~/.config/go-meter/api-key dotyczy
    dostawców OpenCode (opencode-go / opencode).
    """
    pid = str(provider_id or "").strip()
    if not pid:
        return ""
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", pid)
    token = read_private_file(Path(paths.KEYS_DIR) / safe)
    if token:
        return token
    env_name = re.sub(r"[^A-Za-z0-9]", "_", pid).upper() + "_API_KEY"
    token = os.environ.get(env_name, "").strip()
    if token:
        return token
    info = info or {}
    token = str(info.get("api_key") or "").strip()
    if token:
        return token
    if pid.startswith("opencode"):
        return read_private_file(paths.KEY_FILE)
    return ""


def _dec(value):
    if value is None or isinstance(value, bool):
        return Decimal(0)
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(0)
    return amount if amount.is_finite() and amount >= 0 else Decimal(0)


def _int(value):
    if isinstance(value, bool):
        return 0
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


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
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=3)
        try:
            cur = con.execute(
                "SELECT time_created, data FROM session_message "
                "WHERE type='assistant' AND time_created >= ?",
                (start_ms,),
            )
            for created, raw in cur:
                try:
                    data = json.loads(raw)
                except (TypeError, ValueError):
                    continue
                if not isinstance(data, dict):
                    continue
                tokens = data.get("tokens")
                if not isinstance(tokens, dict):
                    continue
                model = data.get("model") if isinstance(data.get("model"), dict) else {}
                pid = str(model.get("providerID") or "").strip()
                if not pid or (provider and pid != provider):
                    continue
                mid = str(model.get("id") or "").strip()
                if not mid:
                    continue
                try:
                    day = datetime.fromtimestamp(int(created) / 1000, tz=UTC).date()
                except (TypeError, ValueError, OSError):
                    continue
                if day < start_day or day > ref:
                    continue
                cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}
                key = (day, pid, mid)
                item = sums.setdefault(key, [0, 0, 0, 0, 0, 0, Decimal(0)])
                item[0] += 1
                item[1] += _int(tokens.get("input"))
                item[2] += _int(tokens.get("output"))
                item[3] += _int(cache.get("read"))
                item[4] += _int(cache.get("write"))
                item[5] += _int(tokens.get("reasoning"))
                item[6] += _dec(data.get("cost"))
        finally:
            con.close()
    except Exception:
        return None
    rows = [
        Usage(day, pid, mid, calls, tin, tout, cached, cwrite, reasoning, usd)
        for (day, pid, mid), (calls, tin, tout, cached, cwrite, reasoning, usd) in sums.items()
    ]
    return sorted(rows, key=lambda r: (r.day, r.provider, r.model))


def local_providers(db_file=None, days=30):
    """Lista dostawców widocznych w lokalnej bazie OpenCode."""
    rows = local_usage(db_file=db_file, days=days)
    if not rows:
        return []
    return sorted({r.provider for r in rows})
