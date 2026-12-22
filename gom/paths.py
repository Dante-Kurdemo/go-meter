"""Ścieżki XDG, bezpieczny zapis atomowy i prywatne pliki klucza."""
import os
import re
import stat
import tempfile
from pathlib import Path
from urllib.parse import quote

HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "go-meter"
SETTINGS = CONFIG / "settings.ini"
KEY_FILE = CONFIG / "api-key"
KEYS_DIR = CONFIG / "keys"
AUTOSTART = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "autostart/go-meter.desktop"
STATE = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "go-meter"

# Dane OpenCode (tylko odczyt): konfiguracja dostawców i lokalna baza użycia.
OPENCODE_CONFIG = Path(os.environ.get("GO_METER_OPENCODE_CONFIG") or (Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "opencode/opencode.json"))
OPENCODE_DB = Path(os.environ.get("GO_METER_OPENCODE_DB") or (
    Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local/share") / "opencode/opencode.db"))

# Katalog zasobów (settings.ini, conky.conf.in) leży obok pakietu gom/.
APP_DIR = Path(os.environ.get("GO_METER_HOME") or Path(__file__).resolve().parent.parent)


def desktop_exec_arg(value):
    """Quote one Exec argument, including the desktop file's own escape layer."""
    value = str(value).replace("%", "%%")
    if "\n" in value or "\r" in value:
        raise ValueError("Invalid launcher path")
    for char in ("\\", '"', "`", "$"):
        value = value.replace(char, "\\" + char)
    return '"' + value.replace("\\", "\\\\") + '"'


def valid_provider(name):
    return (isinstance(name, str) and name not in (".", "..", "auto")
            and bool(re.fullmatch(r"[A-Za-z0-9_.@/-]{1,80}", name)))


def key_path(provider_id):
    """Map provider IDs to distinct filenames, including IDs with / or @."""
    name = str(provider_id or "").strip()
    if not valid_provider(name):
        raise ValueError("Invalid provider ID")
    # The unescaped filename is reserved for the optional balance-only key.
    if name == "getvibe-account":
        return KEYS_DIR / "getvibe%2Daccount"
    return KEYS_DIR / quote(name, safe="")


def atomic_write(path, data, mode=0o600, fsync=False):
    """Atomowo podmień plik: czytelnik nigdy nie widzi połowy zapisu.

    Plik tymczasowy powstaje w tym samym katalogu co cel, ma unikalną nazwę
    i jest usuwany przy błędzie. Uprawnienia ustawiane są przed podmianą.
    """
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            if fsync:
                handle.flush()
                os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def prepare_private_dir(path):
    """Utwórz katalog 0700 i sprawdź, czy należy do bieżącego użytkownika."""
    path = Path(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode):
        raise OSError("Not a directory: " + str(path))
    if st.st_uid != os.getuid():
        raise OSError("Directory belongs to a different user: " + str(path))
    if st.st_mode & 0o077:
        os.chmod(path, 0o700)
    return path


def read_api_key_file(path=None):
    """Odczytaj opcjonalny klucz z prywatnego pliku 0600 (właściciel = ja).

    Plik jest tylko wygodnym źródłem dla autostartu; klucz nie trafia do INI
    ani do argumentów procesu. Nieprawidłowe lub zbyt szerokie uprawnienia
    oznaczają ignorowanie pliku.
    """
    path = Path(path or KEY_FILE)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                return ""
            data = handle.read(4097)
            if len(data) > 4096:
                return ""
            token = data.decode("utf-8").strip()
    except (OSError, ValueError):
        return ""
    return token if valid_token(token) else ""


def valid_token(token):
    """Klucz API: drukowalne ASCII bez spacji i znaków sterujących."""
    return bool(token) and len(token) <= 4096 and all(32 < ord(c) < 127 for c in token)
