"""Ustawienia INI: walidacja, migracja z 1.0 i edycja z zachowaniem komentarzy."""
import configparser
import io
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import paths


class SettingsError(ValueError):
    """Czytelny błąd pliku ustawień."""


def system_language():
    """Wybierz język interfejsu z locale systemowego (pl -> polski, reszta -> angielski)."""
    for key in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(key)
        if value:
            return "pl" if re.split(r"[_@.-]", value.lower())[0] == "pl" else "en"
    return "en"


@dataclass
class Settings:
    interval: int = 60
    report: int = 120
    history: int = 168
    forecast: int = 6
    notifications: bool = True
    alerts: tuple = (0, 10, 25)
    show: bool = True
    top: bool = False
    language: str = field(default_factory=system_language)
    language_mode: str = "auto"
    network: str = "known"
    provider: str = "auto"
    show_only_main_screen: bool = True
    compact: bool = False
    mask: bool = True
    tray: bool = True
    sign: bool = True
    tile: bool = False
    meter: str = "maximum"
    mode: str = "auto"
    corner: str = "top_right"
    x: int = 24
    y: int = 56
    scale: float = 1.0
    count: int = 3
    repaint: int = 1
    transparent: bool = True
    kind: str = "normal"
    font: str = "DejaVu Sans"
    levels: tuple = (75, 90)
    green: str = "#55E5AE"
    yellow: str = "#F5D263"
    orange: str = "#FF9752"
    red: str = "#FF676F"
    background: str = "#101722"
    primary: str = "#F1F6FC"
    secondary: str = "#9AACC2"
    aliases: dict = field(default_factory=dict)
    pins: tuple = ()
    media: tuple = ()
    watch: tuple = ()

    @classmethod
    def from_text(cls, text):
        parser = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=(";",))
        parser.optionxform = str  # identyfikatory kont są wrażliwe na wielkość liter
        try:
            parser.read_file(io.StringIO(text))
        except configparser.Error as exc:
            raise SettingsError(str(exc)) from exc

        def opt(section, key, default, choices=()):
            value = parser.get(section, key, fallback=str(default)).strip()
            if choices and value not in choices:
                raise SettingsError(f"{section}.{key}: " + ", ".join(choices))
            return value

        def num(section, key, default, lo, hi):
            raw = opt(section, key, default)
            try:
                value = float(raw) if isinstance(default, float) else int(raw)
            except ValueError as exc:
                raise SettingsError(f"{section}.{key}: expected a number") from exc
            if not lo <= value <= hi:
                raise SettingsError(f"{key}: expected {lo}–{hi}")
            return value

        def yes(section, key, default=True):
            try:
                return parser.getboolean(section, key, fallback=default)
            except ValueError as exc:
                raise SettingsError(f"{section}.{key}: expected yes/no") from exc

        def parts(value):
            return tuple(x.strip() for x in str(value).split(",") if x.strip())

        try:
            alerts_raw = parts(opt("monitor", "alert_at", "25,10,0"))
            alerts = tuple(sorted(set(int(x) for x in alerts_raw)))
            if any(x < 0 or x > 99 for x in alerts):
                raise SettingsError("alert_at: 0–99")
            levels_raw = parts(opt("colors", "used_levels", "75,90"))
            levels = tuple(int(x) for x in levels_raw)
            if len(levels) != 2 or not 0 < levels[0] < levels[1] <= 100:
                raise SettingsError("used_levels: expected two increasing thresholds, e.g. 75,90")
            meter = opt("tray", "meter", "maximum", ("maximum", "minimum", *NAMES_KEYS))
            if meter == "minimum":
                meter = "maximum"  # zgodność z 1.0
            colors = {}
            for key, default in (
                ("green", "55E5AE"), ("yellow", "F5D263"), ("orange", "FF9752"), ("red", "FF676F"),
                ("background", "101722"), ("primary", "F1F6FC"), ("secondary", "9AACC2"),
            ):
                color = opt("colors", key, "#" + default)
                if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                    raise SettingsError(f"{key}: expected #RRGGBB")
                colors[key] = color
            aliases = dict(parser.items("aliases")) if parser.has_section("aliases") else {}
            pins = parts(opt("models", "pinned", ""))
            media = parts(opt("models", "extra_media", "")) + pins
            watch = parts(opt("models", "watch", ""))
            language_mode = opt("monitor", "language", "auto").lower()
            language = system_language() if language_mode == "auto" else language_mode
            if language not in ("pl", "en"):
                raise SettingsError("monitor.language: auto, pl, en")
            provider = opt("monitor", "provider", "auto").strip()
            if provider != "auto" and not paths.valid_provider(provider):
                raise SettingsError("monitor.provider: expected auto or a provider ID")
        except ValueError as exc:
            if isinstance(exc, SettingsError):
                raise
            raise SettingsError(str(exc)) from exc

        return cls(
            interval=num("monitor", "interval", 60, 15, 3600),
            report=num("monitor", "report_interval", 120, 60, 86400),
            history=num("monitor", "history_hours", 168, 1, 2160),
            forecast=num("monitor", "forecast_hours", 6, 1, 72),
            notifications=yes("monitor", "notifications"),
            alerts=alerts,
            show=yes("monitor", "show_on_start"),
            top=yes("monitor", "topmost", False),
            language=language,
            language_mode=language_mode,
            network=opt("monitor", "network", "known", ("known", "all", "off")),
            provider=provider,
            show_only_main_screen=yes("desktop", "show_only_main_screen", True),
            compact=yes("desktop", "compact", False),
            mask=yes("monitor", "hide_emails"),
            tray=yes("tray", "enabled"),
            sign=yes("tray", "percent_sign"),
            tile=yes("tray", "dark_tile", False),
            meter=meter,
            mode=opt("desktop", "mode", "auto", ("auto", "conky", "window", "off")),
            corner=opt("desktop", "corner", "top_right",
                       ("top_right", "top_left", "bottom_right", "bottom_left")),
            x=num("desktop", "gap_x", 24, 0, 9999),
            y=num("desktop", "gap_y", 56, 0, 9999),
            scale=num("desktop", "scale", 1.0, 0.65, 3),
            count=num("desktop", "top_models", 3, 0, 8),
            repaint=num("desktop", "repaint", 1, 1, 60),
            transparent=yes("desktop", "transparent"),
            kind=opt("desktop", "window_type", "normal", ("normal", "desktop", "dock")),
            font=opt("colors", "font", "DejaVu Sans"),
            levels=levels,
            aliases=aliases,
            pins=pins,
            media=media,
            watch=watch,
            **colors,
        )

    @classmethod
    def from_file(cls, path=None):
        path = Path(path or paths.SETTINGS)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SettingsError(f"Nie można odczytać ustawień: {exc}") from exc
        return cls.from_text(text)

    def color(self, used):
        """Kolor progu wg procentu ZUŻYCIA (None = brak danych)."""
        if used is None:
            return self.secondary
        orange, red = self.levels
        if used >= red:
            return self.red
        if used >= orange:
            return self.orange
        return self.green


NAMES_KEYS = ("rolling", "weekly", "monthly")


def migrate_legacy(raw):
    """Migracja tekstu ustawień 1.0 (levels/rezerwa/minimum) do 1.1+.

    Wykonywana tylko dla wyświetlenia w edytorze, gdy brak used_levels.
    """
    raw = re.sub(r"(?m)^\s*levels\s*=.*$", "used_levels = 75,90", raw)
    raw = raw.replace(
        "# Kolor licznika i paska zależy od tego, ile ZOSTAŁO, nie od zużycia.",
        "# Progi zużycia, od których pasek staje się pomarańczowy i czerwony.",
    )
    raw = raw.replace(
        "# Zielony od 50%, żółty od 25%, pomarańcz od 10%, czerwony poniżej.",
        "# Poniżej pierwszego progu kolor jest zielony.",
    )
    raw = raw.replace("# minimum = najniższy POZOSTAŁY procent.",
                      "# maximum = najwyższy procent zużycia.")
    raw = re.sub(r"(?m)^meter\s*=\s*minimum\s*$", "meter = maximum", raw)
    raw = raw.replace(
        "# alert_at = 25,10,0",
        "# Alerty liczone jako pozostała rezerwa (25% = zużyto 75%).\n# alert_at = 25,10,0",
    )
    return raw


def load_config(demo=False, settings_path=None, default_path=None, warn=None):
    """Wczytaj konfigurację; w demo użyj domyślnej; przy błędzie awaryjnej.

    Zwraca (tekst_do_edytora, Settings). `warn` dostaje komunikat błędu.
    """
    settings_path = Path(settings_path or paths.SETTINGS)
    default_path = Path(default_path or paths.APP_DIR / "settings.ini")
    default = default_path.read_text(encoding="utf-8")
    if demo:
        return default, Settings.from_text(default)
    paths.prepare_private_dir(settings_path.parent)
    if settings_path.is_symlink() or (settings_path.exists() and not settings_path.is_file()):
        raise SettingsError(f"Expected a regular settings file: {settings_path}")
    if not settings_path.exists():
        paths.atomic_write(settings_path, default.encode("utf-8"))
    elif settings_path.stat().st_mode & 0o077:
        os.chmod(settings_path, 0o600)
    raw = settings_path.read_text(encoding="utf-8", errors="replace")
    try:
        cfg = Settings.from_text(raw)
        if "used_levels" not in raw:
            raw = migrate_legacy(raw)
            cfg = Settings.from_text(raw)
        return raw, cfg
    except (SettingsError, configparser.Error) as exc:
        if warn:
            warn(str(exc)[:300])
        cfg = Settings.from_text(default)
        cfg.network = "off"  # A broken INI must not silently enable provider requests.
        return raw, cfg


def edit_value(raw, section, name, value):
    """Zmień pojedynczą opcję INI bez utraty komentarzy i kolejności linii."""
    section = str(section).strip()
    name = str(name).strip()
    value = str(value)
    if not section or any(c in section for c in "\r\n[]"):
        raise ValueError("Niepoprawna nazwa sekcji")
    if not name or any(c in name for c in "\r\n=#") or name.startswith((";", "[")):
        raise ValueError("Niepoprawna nazwa opcji")
    if any(c in value for c in "\r\n"):
        raise ValueError("Wartość nie może zawierać nowej linii")
    lines = raw.splitlines()
    current = None
    start = -1
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            current = stripped[1:-1]
            if current == section:
                start = i
        elif current == section and line.partition("=")[0].strip() == name:
            lines[i] = name + " = " + value
            return "\n".join(lines) + "\n"
    if start == -1:
        lines += ["", "[" + section + "]", name + " = " + value]
    else:
        lines.insert(start + 1, name + " = " + value)
    return "\n".join(lines) + "\n"
