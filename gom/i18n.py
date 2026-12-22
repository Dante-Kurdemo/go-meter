"""Tłumaczenia interfejsu Go Meter: polski (PL) i angielski (EN)."""

LANGUAGES = ("pl", "en")
METER_KEYS = ("rolling", "weekly", "monthly")

STRINGS = {
    # Stany i nazwy limitów
    "state_online": {"pl": "ONLINE", "en": "ONLINE"},
    "state_local": {"pl": "LOKALNIE", "en": "LOCAL"},
    "state_partial": {"pl": "CZĘŚĆ", "en": "PARTIAL"},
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
    "tile_no_balance": {"pl": "Saldo niedostępne", "en": "Balance unavailable"},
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
    "col_price": {"pl": "CENA WEJ/WYJ /1M", "en": "PRICE IN/OUT /1M"},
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
    "no_local_db": {
        "pl": "Brak bazy OpenCode. Uruchom OpenCode lub ustaw GO_METER_OPENCODE_DB.",
        "en": "No OpenCode database. Run OpenCode or set GO_METER_OPENCODE_DB.",
    },
    "db_loading": {"pl": "Odczyt bazy OpenCode…", "en": "Reading the OpenCode database…"},
    "db_unreadable": {
        "pl": "Nie można odczytać bazy OpenCode. Sprawdź uprawnienia i format bazy.",
        "en": "Cannot read the OpenCode database. Check file permissions and database format.",
    },

    # Widget pulpitu Conky
    "pool_usage": {"pl": "Zużycie OpenCode", "en": "OpenCode usage"},
    "account_balance": {"pl": "SALDO", "en": "BALANCE"},
    "usage_today": {"pl": "ZUŻYCIE DZIŚ", "en": "USAGE TODAY"},
    "card_no_data": {"pl": "BRAK DANYCH", "en": "NO DATA"},
    "today": {"pl": "DZIŚ", "en": "TODAY"},
    "days_7": {"pl": "7 DNI", "en": "7 DAYS"},
    "days_30": {"pl": "30 DNI", "en": "30 DAYS"},
    "requests": {"pl": "WYWOŁANIA", "en": "REQUESTS"},
    "today_utc": {"pl": "DZIŚ · UTC", "en": "TODAY · UTC"},
    "api_read": {"pl": "Odczyt API", "en": "API read"},
    "local_read": {"pl": "Odczyt lokalny", "en": "Local read"},
    "most_used": {"pl": "NAJCZĘŚCIEJ UŻYWANE · 7 DNI", "en": "MOST USED · 7 DAYS"},
    "price_per_m": {"pl": "wej {inp} · wyj {out} / 1M", "en": "in {inp} · out {out} / 1M"},
    "no_usage_7d": {"pl": "Brak użycia w 7 dniach", "en": "No usage in 7 days"},
    "zero_cost": {"pl": "Brak opłat w ciągu 7 dni", "en": "No charges in the last 7 days"},
    "hint_key": {"pl": "Ustawienia → Zmień klucz", "en": "Settings → Change key"},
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
        "pl": "Dziś UTC   ·   {requests}   ·   {tokens} tokenów   ·   cache {cache}",
        "en": "Today UTC   ·   {requests}   ·   {tokens} tokens   ·   cache {cache}",
    },
    "tooltip_source_api": {"pl": "Użycie: API dostawcy", "en": "Usage: provider API"},
    "tooltip_source_local": {"pl": "Użycie: lokalna baza OpenCode", "en": "Usage: local OpenCode database"},
    "tooltip_source_demo": {"pl": "Dane przykładowe", "en": "Sample data"},
    "tooltip_partial": {"pl": "Dane częściowe (zakres dostawcy)", "en": "Partial data (provider coverage)"},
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
    "keyring_title": {"pl": "Klucz API", "en": "API key"},
    "no_provider": {"pl": "Najpierw wybierz dostawcę.", "en": "Select a provider first."},
    "key_origin_changed": {
        "pl": "Adres API zmienił się podczas edycji. Sprawdź adres i wpisz klucz ponownie.",
        "en": "The API URL changed during editing. Check the URL and enter the key again.",
    },
    "keyring_save_failed": {
        "pl": "Nie udało się zapisać. Klucz będzie użyty tylko w tej sesji.",
        "en": "Could not save. The key will be used only in this session.",
    },
    "settings_title": {"pl": "Go Meter  ·  Ustawienia", "en": "Go Meter  ·  Settings"},
    "settings_general": {"pl": "Ogólne", "en": "General"},
    "settings_advanced": {"pl": "Zaawansowane (INI)", "en": "Advanced (INI)"},
    "set_provider": {"pl": "Dostawca", "en": "Provider"},
    "set_language": {"pl": "Język", "en": "Language"},
    "language_auto": {"pl": "Automatycznie (system)", "en": "Auto (system)"},
    "set_network": {"pl": "Dostęp do API", "en": "Live API access"},
    "network_known": {"pl": "Tylko znane serwery", "en": "Built-in hosts only"},
    "network_all": {"pl": "Także własne adresy API", "en": "Include custom API URLs"},
    "network_off": {"pl": "Wyłączony (tylko lokalnie)", "en": "Off (local usage only)"},
    "local_override": {"pl": "Wyłączony przez --local-only", "en": "Off for this run (--local-only)"},
    "set_corner": {"pl": "Pozycja widgetu", "en": "Widget position"},
    "set_scale": {"pl": "Skala widgetu", "en": "Widget scale"},
    "set_models": {"pl": "Modele w widżecie (0 ukrywa)", "en": "Models in widget (0 hides)"},
    "set_compact": {"pl": "Kompaktowy widget (saldo i wykres)", "en": "Compact widget (balance and chart)"},
    "set_show_on_start": {"pl": "Pokaż okno po uruchomieniu", "en": "Show window on start"},
    "set_help": {
        "pl": "Lokalne statystyki działają bez klucza. Go Meter może użyć klucza z OpenCode. Włącz własne adresy API tylko wtedy, gdy ufasz adresom baseURL wszystkich dostawców.",
        "en": "Local usage works without a key. Go Meter can use your OpenCode key. Enable custom API URLs only if you trust every provider’s configured baseURL.",
    },
    "corner_bottom_right": {"pl": "Prawy dolny", "en": "Bottom right"},
    "corner_top_right": {"pl": "Prawy górny", "en": "Top right"},
    "corner_bottom_left": {"pl": "Lewy dolny", "en": "Bottom left"},
    "corner_top_left": {"pl": "Lewy górny", "en": "Top left"},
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
        "pl": "Usunąć plik klucza Go Meter dla {provider}? Pozostałe źródła kluczy będą nadal dostępne.",
        "en": "Delete the Go Meter key file for {provider}? Other key sources will remain available.",
    },
    "keyring_removed": {"pl": "Usunięto zapis.", "en": "Entry removed."},
    "keyring_not_found": {
        "pl": "Brak zapisanego pliku klucza dla tego dostawcy.",
        "en": "No saved key file for this provider.",
    },
    "float_tip": {"pl": "Dwuklik otwiera pełny widżet", "en": "Double-click to open the full widget"},
    "desktop_off": {"pl": "Pulpit wyłączony", "en": "Desktop disabled"},
    "panel_qt": {"pl": "Panel Qt", "en": "Qt panel"},
    "panel_qt_fallback": {"pl": "Panel Qt zamiast Conky", "en": "Qt panel instead of Conky"},

    # Komunikaty aplikacji
    "bad_settings": {
        "pl": "Niepoprawne ustawienia. Użyję ustawień domyślnych bez sieci do czasu poprawki.\n",
        "en": "Invalid settings. Using defaults with API requests disabled until fixed.\n",
    },
    "demo_offline": {"pl": "Dane przykładowe • bez połączenia", "en": "Sample data • offline"},
    "reset_report": {"pl": "Dni według UTC", "en": "Days in UTC"},
    "no_tray": {"pl": "Brak ikony w panelu", "en": "No tray icon in panel"},
    "note_usage": {"pl": "Saldo i użycie   •   ", "en": "Balance and usage   •   "},
    "note_report": {"pl": "      /      Użycie   •   ", "en": "      /      Usage   •   "},
    "note_partial": {"pl": "dane częściowe", "en": "partial data"},
    "note_hint": {"pl": "Sprawdź klucz API w Ustawieniach (Zmień klucz).", "en": "Check the API key in Settings (Change key)."},
    "err_nokey": {"pl": "brak klucza API", "en": "no API key"},
    "err_401": {"pl": "401 · sprawdź klucz", "en": "401 · check key"},
    "err_402": {"pl": "402 · brak środków", "en": "402 · insufficient balance"},
    "err_403": {"pl": "403 · brak dostępu", "en": "403 · access denied"},
    "err_429": {"pl": "429 · zbyt wiele odczytów", "en": "429 · too many requests"},
    "err_conn": {"pl": "brak połączenia z API", "en": "no connection to API"},
    "err_url": {"pl": "nieprawidłowy adres API", "en": "invalid API URL"},
    "err_format": {"pl": "nieoczekiwany format odpowiedzi", "en": "unexpected response format"},
}


def tr(lang, key, **kwargs):
    entry = STRINGS.get(key)
    if not entry:
        return key
    text = entry.get(lang) or entry.get("pl") or key
    return text.format(**kwargs) if kwargs else text


def _fmt_count(n, lang):
    return f"{int(n):,}".replace(",", " " if lang == "pl" else ",")


def requests_phrase(lang, n):
    """Poprawna odmiana: 1 wywołanie / 2 wywołania / 5 wywołań (EN: request/requests)."""
    n = max(0, int(n or 0))
    s = _fmt_count(n, lang)
    if lang == "pl":
        if n == 1:
            return s + " wywołanie"
        if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
            return s + " wywołania"
        return s + " wywołań"
    return s + (" request" if n == 1 else " requests")


def meter_names(lang):
    return {key: tr(lang, "meter_" + key) for key in METER_KEYS}


def state_label(lang, state):
    key = {
        "ONLINE": "state_online",
        "LOCAL": "state_local",
        "PARTIAL": "state_partial",
        "DEMO": "state_demo",
        "CONNECTING": "state_connecting",
        "ŁĄCZĘ": "state_connecting",
        "ŁĄCZENIE": "state_connecting",
        "ERROR": "state_error",
        "BŁĄD": "state_error",
        "RESET": "state_reset",
    }.get(state)
    return tr(lang, key) if key else state
