"""Tłumaczenia interfejsu Go Meter: polski (PL) i angielski (EN)."""

LANGUAGES = ("pl", "en")
METER_KEYS = ("rolling", "weekly", "monthly")

STRINGS = {
    # Stany i nazwy limitów
    "state_online": {"pl": "ONLINE", "en": "ONLINE"},
    "state_demo": {"pl": "DEMO", "en": "DEMO"},
    "state_connecting": {"pl": "ŁĄCZENIE", "en": "CONNECTING"},
    "state_error": {"pl": "BŁĄD", "en": "ERROR"},
    "state_reset": {"pl": "RESET", "en": "RESET"},
    "meter_rolling": {"pl": "5 godzin", "en": "5 hours"},
    "meter_weekly": {"pl": "Tydzień", "en": "Week"},
    "meter_monthly": {"pl": "Miesiąc", "en": "Month"},

    # Zakładki i pomoc
    "tab_models": {"pl": "Modele", "en": "Models"},
    "tab_days": {"pl": "Dni", "en": "Days"},
    "tab_costs": {"pl": "Koszty", "en": "Costs"},
    "help_0": {
        "pl": "Wywołania, tokeny i koszt wg modeli dla wybranego dostawcy i okresu. Cena IN/OUT to USD za 1M tokenów z cennika tego dostawcy (brak ceny nie jest zgadywany).",
        "en": "Requests, tokens and cost by model for the selected provider and period. IN/OUT shows USD per 1M tokens from that provider's price list (missing prices are never guessed).",
    },
    "help_1": {
        "pl": "Dni według UTC, dla wybranego dostawcy. Kliknij nagłówek, aby zmienić sortowanie.",
        "en": "Days in UTC for the selected provider. Click a header to change sorting.",
    },
    "help_2": {
        "pl": "Tylko wiersze z kosztem powyżej zera, jeśli dostawca lub OpenCode go zapisał.",
        "en": "Only rows with cost above zero, when the provider or OpenCode recorded it.",
    },

    # Panel szczegółów
    "refresh": {"pl": "Odśwież", "en": "Refresh"},
    "pin": {"pl": "Przypnij", "en": "Pin"},
    "pin_tip": {"pl": "Zachowaj to okno nad innymi", "en": "Keep this window on top"},
    "settings": {"pl": "Ustawienia", "en": "Settings"},
    "quit": {"pl": "Zakończ", "en": "Quit"},
    "activity": {"pl": "Użycie", "en": "Usage"},
    "period_1": {"pl": "Dzisiaj · UTC", "en": "Today · UTC"},
    "period_7": {"pl": "7 dni", "en": "7 days"},
    "period_30": {"pl": "30 dni", "en": "30 days"},
    "tile_balance": {"pl": "SALDO", "en": "BALANCE"},
    "tile_today": {"pl": "DZIŚ · UTC", "en": "TODAY · UTC"},
    "tile_month": {"pl": "30 DNI", "en": "30 DAYS"},
    "tile_no_balance": {"pl": "Dostawca nie podaje salda", "en": "Provider has no balance API"},
    "tile_requests": {"pl": "{n} wywołań", "en": "{n} requests"},
    "tile_tokens": {"pl": "{n} tokenów", "en": "{n} tokens"},
    "tile_limit": {"pl": "Limit klucza: {limit}", "en": "Key limit: {limit}"},
    "tile_spend_limit": {"pl": "Limit klucza", "en": "Key limit"},
    "stat_requests": {"pl": "WYWOŁANIA", "en": "REQUESTS"},
    "stat_tokens": {"pl": "WEJŚCIE + WYJŚCIE", "en": "INPUT + OUTPUT"},
    "stat_cache": {"pl": "ODCZYT CACHE", "en": "CACHE READ"},
    "stat_cost": {"pl": "KOSZT", "en": "COST"},
    "col_model": {"pl": "Model", "en": "Model"},
    "col_day": {"pl": "Dzień UTC", "en": "UTC day"},
    "col_requests": {"pl": "Wywołania", "en": "Requests"},
    "col_input": {"pl": "Wejście", "en": "Input"},
    "col_output": {"pl": "Wyjście", "en": "Output"},
    "col_cache": {"pl": "Cache R", "en": "Cache R"},
    "col_usd": {"pl": "USD", "en": "USD"},
    "col_price": {"pl": "CENA IN/OUT", "en": "PRICE IN/OUT"},
    "col_share": {"pl": "Udział", "en": "Share"},
    "price_none": {"pl": "brak ceny u dostawcy", "en": "no price from provider"},
    "price_tip": {
        "pl": "Za 1M tokenów: wejście ${inp} · wyjście ${out}",
        "en": "Per 1M tokens: input ${inp} · output ${out}",
    },
    "price_cache_tip": {
        "pl": " · cache read ${cache}",
        "en": " · cache read ${cache}",
    },
    "price_peak_note": {
        "pl": " · mogą obowiązywać mnożniki godzin szczytu",
        "en": " · peak-hour multipliers may apply",
    },
    "cache_write": {"pl": "Zapis cache: ", "en": "Cache write: "},
    "no_data": {"pl": "Brak użycia dla tego dostawcy. ", "en": "No usage for this provider. "},
    "no_filter": {"pl": "Brak wywołań w tym filtrze. ", "en": "No calls in this filter. "},
    "no_local_db": {"pl": "Brak lokalnej bazy OpenCode. ", "en": "No local OpenCode database. "},

    # Widget pulpitu Conky
    "pool_usage": {"pl": "Zużycie OpenCode", "en": "OpenCode usage"},
    "account_balance": {"pl": "SALDO", "en": "BALANCE"},
    "usage_today": {"pl": "ZUŻYCIE DZIŚ", "en": "USAGE TODAY"},
    "today": {"pl": "DZIŚ", "en": "TODAY"},
    "days_7": {"pl": "7 DNI", "en": "7 DAYS"},
    "days_30": {"pl": "30 DNI", "en": "30 DAYS"},
    "requests": {"pl": "WYWOŁANIA", "en": "REQUESTS"},
    "today_utc": {"pl": "DZIŚ · UTC", "en": "TODAY · UTC"},
    "api_read": {"pl": "Odczyt API", "en": "API read"},
    "most_used": {"pl": "NAJCZĘŚCIEJ UŻYWANE · 7 DNI", "en": "MOST USED · 7 DAYS"},
    "price_per_m": {"pl": "in ${inp} · out ${out} / 1M", "en": "in ${inp} · out ${out} / 1M"},
    "no_calls": {"pl": "Brak wywołań", "en": "No calls"},
    "delta_new": {"pl": "NOWE", "en": "NEW"},
    "label_requests": {"pl": "Wywołania dziś", "en": "Calls today"},
    "label_tokens": {"pl": "Tokeny dziś", "en": "Tokens today"},
    "label_cache": {"pl": "Cache dziś", "en": "Cache today"},
    "label_tokens_widget": {"pl": "Tokeny", "en": "Tokens"},
    "col_count": {"pl": "LICZBA", "en": "COUNT"},
    "unknown_conky": {"pl": "Nieznany placeholder Conky: ", "en": "Unknown Conky placeholder: "},
    "no_key": {"pl": "automatycznie", "en": "automatic"},

    # Dymek i menu zasobnika
    "tooltip_title": {"pl": "OpenCode · zużycie", "en": "OpenCode · usage"},
    "tooltip_provider": {"pl": "Dostawca", "en": "Provider"},
    "tooltip_model": {"pl": "Model", "en": "Model"},
    "tooltip_balance": {"pl": "Saldo", "en": "Balance"},
    "tooltip_spend": {"pl": "Wydatki", "en": "Spend"},
    "tooltip_limits": {"pl": "Limity", "en": "Limits"},
    "tooltip_prices": {"pl": "Ceny / 1M tokenów", "en": "Prices / 1M tokens"},
    "today_word": {"pl": "dziś", "en": "today"},
    "days_7_lower": {"pl": "7 dni", "en": "7 days"},
    "days_30_lower": {"pl": "30 dni", "en": "30 days"},
    "tooltip_today_utc": {
        "pl": "Dziś UTC   ·   {calls} wywołań   ·   {tokens} tokenów   ·   cache {cache}",
        "en": "Today UTC   ·   {calls} requests   ·   {tokens} tokens   ·   cache {cache}",
    },
    "tooltip_read": {"pl": "Odczyt API", "en": "API read"},
    "tray_show": {"pl": "Pokaż widżet", "en": "Show widget"},
    "tray_provider_menu": {"pl": "Dostawca", "en": "Provider"},
    "tray_auto": {"pl": "Auto (OpenCode)", "en": "Auto (OpenCode)"},
    "tray_language": {"pl": "Język", "en": "Language"},
    "tray_only_main_screen": {"pl": "Tylko główny ekran", "en": "Show only main screen"},
    "tray_quit": {"pl": "Zakończ Go Meter", "en": "Quit Go Meter"},

    # Okna dialogowe i ustawienia
    "key_title": {"pl": "Go Meter  ·  Klucz API", "en": "Go Meter  ·  API key"},
    "key_header": {"pl": "Połącz z dostawcą", "en": "Connect to provider"},
    "key_blurb": {
        "pl": "Klucze dostawców są czytane z konfiguracji OpenCode (~/.config/opencode/opencode.json). Możesz też zapisać osobny klucz w ~/.config/go-meter/keys/<dostawca> (0600) albo podać zmienną <DOSTAWCA>_API_KEY. Monitor tylko odczytuje saldo i użycie, nie wywołuje modeli.",
        "en": "Provider keys are read from OpenCode config (~/.config/opencode/opencode.json). You can also store a key in ~/.config/go-meter/keys/<provider> (0600) or use <PROVIDER>_API_KEY. The monitor only reads balance and usage; it never calls models.",
    },
    "key_placeholder": {"pl": "Wklej klucz API na tym komputerze", "en": "Paste the API key on this computer"},
    "key_remember": {
        "pl": "Zapisz klucz w ~/.config/go-meter/keys/ (0600)",
        "en": "Save key in ~/.config/go-meter/keys/ (0600)",
    },
    "key_session_only": {
        "pl": "Klucz zostanie zapisany tylko dla tego dostawcy, z uprawnieniami 0600.",
        "en": "The key is stored for this provider only, with 0600 permissions.",
    },
    "key_session_mode": {
        "pl": "Bez zapisu klucz będzie użyty tylko w tej sesji.",
        "en": "Without saving the key is used only in this session.",
    },
    "key_connect": {"pl": "Połącz", "en": "Connect"},
    "cancel": {"pl": "Anuluj", "en": "Cancel"},
    "keyring_title": {"pl": "Pęk kluczy", "en": "Keyring"},
    "keyring_save_failed": {
        "pl": "Nie udało się zapisać. Klucz będzie użyty tylko w tej sesji.",
        "en": "Could not save. The key will be used only in this session.",
    },
    "settings_title": {"pl": "Go Meter  ·  Ustawienia", "en": "Go Meter  ·  Settings"},
    "demo_edits": {"pl": "Tryb demo • zmiany tylko do zamknięcia", "en": "Demo mode • changes only until close"},
    "autostart_check": {"pl": "Uruchamiaj po zalogowaniu do systemu", "en": "Start on login"},
    "autostart_hint": {
        "pl": "Autostart czyta klucze z konfiguracji OpenCode, plików ~/.config/go-meter/keys/ lub zmiennych środowiskowych.",
        "en": "Autostart reads keys from OpenCode config, ~/.config/go-meter/keys/ files or environment variables.",
    },
    "defaults": {"pl": "Domyślne", "en": "Defaults"},
    "change_key": {"pl": "Zmień klucz", "en": "Change key"},
    "remove_key": {"pl": "Usuń zapis klucza", "en": "Remove saved key"},
    "apply": {"pl": "Zastosuj", "en": "Apply"},
    "warning_settings": {"pl": "Sprawdź ustawienia", "en": "Check settings"},
    "keyring_forget_q": {
        "pl": "Usunąć zapis Go Meter z systemowego pęku kluczy? Bieżąca sesja pozostanie aktywna.",
        "en": "Remove the Go Meter entry from the system keyring? The current session will stay active.",
    },
    "keyring_removed": {"pl": "Usunięto zapis.", "en": "Entry removed."},
    "keyring_not_found": {
        "pl": "Nie znaleziono zapisu albo pęk jest niedostępny.",
        "en": "No saved entry found or the keyring is unavailable.",
    },
    "float_tip": {"pl": "Dwuklik otwiera pełny widżet", "en": "Double-click to open the full widget"},
    "desktop_off": {"pl": "Pulpit wyłączony", "en": "Desktop disabled"},
    "panel_qt": {"pl": "Panel Qt", "en": "Qt panel"},
    "panel_qt_fallback": {"pl": "Panel Qt zamiast Conky", "en": "Qt panel instead of Conky"},

    # Komunikaty aplikacji
    "bad_settings": {
        "pl": "Niepoprawne ustawienia. Użyję domyślnych do czasu poprawki.\n",
        "en": "Invalid settings. Using defaults until fixed.\n",
    },
    "demo_offline": {"pl": "Dane przykładowe • bez połączenia", "en": "Sample data • offline"},
    "reset_report": {"pl": "Dni UTC • dostawca z OpenCode", "en": "UTC days • provider from OpenCode"},
    "no_tray": {"pl": "Brak ikony w panelu", "en": "No tray icon in panel"},
    "note_usage": {"pl": "Saldo i użycie   •   ", "en": "Balance and usage   •   "},
    "note_report": {"pl": "      /      Użycie   •   ", "en": "      /      Usage   •   "},
    "err_nokey": {"pl": "brak klucza API", "en": "no API key"},
    "err_401": {"pl": "401 · sprawdź klucz", "en": "401 · check key"},
    "err_402": {"pl": "402 · brak środków", "en": "402 · insufficient balance"},
    "err_403": {"pl": "403 · brak dostępu", "en": "403 · access denied"},
    "err_429": {"pl": "429 · zbyt wiele odczytów", "en": "429 · too many requests"},
    "err_conn": {"pl": "brak połączenia z API", "en": "no connection to API"},
    "err_format": {"pl": "nieoczekiwany format odpowiedzi", "en": "unexpected response format"},
}


def tr(lang, key, **kwargs):
    entry = STRINGS.get(key)
    if not entry:
        return key
    text = entry.get(lang) or entry.get("pl") or key
    return text.format(**kwargs) if kwargs else text


def meter_names(lang):
    return {key: tr(lang, "meter_" + key) for key in METER_KEYS}


def state_label(lang, state):
    key = {
        "ONLINE": "state_online",
        "DEMO": "state_demo",
        "CONNECTING": "state_connecting",
        "ŁĄCZĘ": "state_connecting",
        "ŁĄCZENIE": "state_connecting",
        "ERROR": "state_error",
        "BŁĄD": "state_error",
        "RESET": "state_reset",
    }.get(state)
    return tr(lang, key) if key else state
