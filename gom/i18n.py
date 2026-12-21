"""Tłumaczenia interfejsu Go Meter: polski (PL) i angielski (EN)."""

LANGUAGES = ("pl", "en")
METER_KEYS = ("rolling", "weekly", "monthly")

STRINGS = {
    # Stany i nazwy okien
    "state_online": {"pl": "ONLINE", "en": "ONLINE"},
    "state_demo": {"pl": "DEMO", "en": "DEMO"},
    "state_connecting": {"pl": "ŁĄCZENIE", "en": "CONNECTING"},
    "state_error": {"pl": "BŁĄD", "en": "ERROR"},
    "state_reset": {"pl": "RESET", "en": "RESET"},
    "meter_rolling": {"pl": "5 godzin", "en": "5 hours"},
    "meter_weekly": {"pl": "Tydzień", "en": "Week"},
    "meter_monthly": {"pl": "Miesiąc", "en": "Month"},
    "meter_maximum": {"pl": "Najwyższy %", "en": "Highest %"},

    # Zakładki i pomoc
    "tab_models": {"pl": "Modele", "en": "Models"},
    "tab_api": {"pl": "API · agenci", "en": "API · agents"},
    "tab_app": {"pl": "App · osobiste", "en": "App · personal"},
    "tab_multimedia": {"pl": "Multimedia", "en": "Multimedia"},
    "tab_costs": {"pl": "Koszty", "en": "Costs"},
    "tab_history": {"pl": "Historia", "en": "History"},
    "tab_forecast": {"pl": "Prognoza", "en": "Forecast"},
    "help_0": {
        "pl": "Udział w liczbie wywołań. Raport nie podaje procentu puli zużytego przez model.",
        "en": "Share of request count. The report does not give the pool percentage used by a model.",
    },
    "help_1": {
        "pl": "Konta serwisowe. Kliknij dwukrotnie konto, aby zobaczyć jego modele.",
        "en": "Service accounts. Double-click an account to see its models.",
    },
    "help_2": {
        "pl": "Konta osobiste obejmują aplikację i API osobiste. Dwuklik pokazuje modele konta.",
        "en": "Personal accounts cover the app and personal API. Double-click to see the account models.",
    },
    "help_3": {
        "pl": "Generowanie obrazów i wideo. Liczba wywołań może różnić się od liczby zwróconych plików.",
        "en": "Image and video generation. The request count can differ from returned files.",
    },
    "help_4": {
        "pl": "Tylko wiersze z kosztem powyżej zera. Kwota z raportu nie obejmuje abonamentu ani salda.",
        "en": "Only rows with cost above zero. Report amounts do not include the subscription or balance.",
    },
    "help_5": {
        "pl": "Dni według UTC, bez dni o zerowym ruchu. Kliknij nagłówek, aby zmienić sortowanie.",
        "en": "Days in UTC, with no-traffic days omitted. Click a header to change sorting.",
    },
    "help_6": {
        "pl": "Tempo w punktach procentowych na godzinę. Szacunek od 30 minut obserwacji w tym samym oknie.",
        "en": "Rate in percentage points per hour. Estimated from 30 minutes of observations in the same window.",
    },

    # Panel szczegółów
    "refresh": {"pl": "Odśwież", "en": "Refresh"},
    "pin": {"pl": "Przypnij", "en": "Pin"},
    "pin_tip": {"pl": "Zachowaj to okno nad innymi", "en": "Keep this window on top"},
    "settings": {"pl": "Ustawienia", "en": "Settings"},
    "quit": {"pl": "Zakończ", "en": "Quit"},
    "activity": {"pl": "Aktywność", "en": "Activity"},
    "period_1": {"pl": "Dzisiaj · UTC", "en": "Today · UTC"},
    "period_7": {"pl": "7 dni", "en": "7 days"},
    "period_30": {"pl": "30 dni", "en": "30 days"},
    "period_90": {"pl": "90 dni", "en": "90 days"},
    "all_accounts": {"pl": "Wszystkie konta", "en": "All accounts"},
    "all_service": {"pl": "Wszystkie serwisowe", "en": "All service accounts"},
    "all_personal": {"pl": "Wszystkie osobiste", "en": "All personal accounts"},
    "tile_usage": {"pl": "ZUŻYCIE", "en": "USAGE"},
    "tile_reset_in": {"pl": "RESET ZA", "en": "RESET IN"},
    "tile_reset": {"pl": "Reset", "en": "Reset"},
    "stat_requests": {"pl": "WYWOŁANIA", "en": "REQUESTS"},
    "stat_tokens": {"pl": "WEJŚCIE + WYJŚCIE", "en": "INPUT + OUTPUT"},
    "stat_cache": {"pl": "ODCZYT CACHE", "en": "CACHE READ"},
    "stat_cost": {"pl": "KOSZT W RAPORCIE", "en": "REPORT COST"},
    "col_account": {"pl": "Konto", "en": "Account"},
    "col_day": {"pl": "Dzień UTC", "en": "UTC day"},
    "col_model": {"pl": "Model", "en": "Model"},
    "col_requests": {"pl": "Wywołania", "en": "Requests"},
    "col_input": {"pl": "Wejście", "en": "Input"},
    "col_output": {"pl": "Wyjście", "en": "Output"},
    "col_share": {"pl": "Udział", "en": "Share"},
    "cache_write": {"pl": "Zapis cache: ", "en": "Cache write: "},
    "no_report": {"pl": "Brak raportu kont. ", "en": "No account report. "},
    "no_filter": {"pl": "Brak wywołań w tym filtrze. ", "en": "No calls in this filter. "},
    "forecast_limit": {"pl": "Limit Go", "en": "Go limit"},
    "forecast_usage": {"pl": "Zużycie", "en": "Usage"},
    "forecast_rate": {"pl": "Tempo • pp/h", "en": "Rate • pp/h"},
    "forecast_at": {"pl": "Przy obecnym tempie", "en": "At current rate"},
    "collecting": {"pl": "Zbieram próbki…", "en": "Collecting samples…"},
    "no_reading": {"pl": "Brak odczytu", "en": "No reading"},
    "limit_reached": {"pl": "Limit osiągnięty", "en": "Limit reached"},
    "no_growth": {"pl": "Bez wzrostu", "en": "No increase"},
    "reset_first": {"pl": "Najpierw reset", "en": "Reset first"},
    "exhausted_in": {"pl": "Wyczerpanie za ", "en": "Exhausted in "},

    # Widget pulpitu Conky
    "pool_usage": {"pl": "Zużycie puli", "en": "Pool usage"},
    "account_balance": {"pl": "SALDO KONTA", "en": "ACCOUNT BALANCE"},
    "today": {"pl": "DZIŚ", "en": "TODAY"},
    "days_7": {"pl": "7 DNI", "en": "7 DAYS"},
    "days_30": {"pl": "30 DNI", "en": "30 DAYS"},
    "requests": {"pl": "WYWOŁANIA", "en": "REQUESTS"},
    "today_utc": {"pl": "DZIŚ · UTC", "en": "TODAY · UTC"},
    "limits_read": {"pl": "Odczyt limitów", "en": "Limits read"},
    "most_used": {"pl": "NAJCZĘŚCIEJ UŻYWANE", "en": "MOST USED"},
    "no_calls": {"pl": "Brak wywołań", "en": "No calls"},
    "delta_new": {"pl": "NOWE", "en": "NEW"},
    "label_api_agents": {"pl": "Agenci API", "en": "API agents"},
    "label_personal": {"pl": "Osobiste", "en": "Personal"},
    "label_tokens": {"pl": "Tokeny", "en": "Tokens"},
    "watched": {"pl": "OBSERWOWANE", "en": "WATCHED"},
    "col_count": {"pl": "LICZBA", "en": "COUNT"},
    "no_report_short": {"pl": "Brak raportu kont", "en": "No account report"},
    "unknown_conky": {"pl": "Nieznany placeholder Conky: ", "en": "Unknown Conky placeholder: "},

    # Dymek i menu zasobnika
    "tooltip_usage": {"pl": "Zużycie Go", "en": "Go usage"},
    "tooltip_in": {"pl": "za", "en": "in"},
    "tooltip_balance": {"pl": "Saldo konta", "en": "Account balance"},
    "tooltip_from_account": {"pl": "Z konta ponad limit Go", "en": "From account over Go limit"},
    "today_word": {"pl": "dziś", "en": "today"},
    "days_7_lower": {"pl": "7 dni", "en": "7 days"},
    "days_30_lower": {"pl": "30 dni", "en": "30 days"},
    "tooltip_today_utc_api": {
        "pl": "Dziś UTC   ·   API {api}   ·   osobiste {member}",
        "en": "Today UTC   ·   API {api}   ·   personal {member}",
    },
    "tooltip_go_read": {"pl": "Odczyt Go", "en": "Go read"},
    "tray_show": {"pl": "Pokaż widżet", "en": "Show widget"},
    "tray_meter_menu": {"pl": "Procent przy zegarku", "en": "Tray percentage"},
    "tray_language": {"pl": "Język", "en": "Language"},
    "tray_only_main_screen": {"pl": "Tylko główny ekran", "en": "Show only main screen"},
    "tray_quit": {"pl": "Zakończ Go Meter", "en": "Quit Go Meter"},

    # Okna dialogowe i ustawienia
    "key_title": {"pl": "Go Meter  ·  Dostęp do OpenCode", "en": "Go Meter  ·  OpenCode access"},
    "key_header": {"pl": "Połącz z OpenCode Go", "en": "Connect to OpenCode Go"},
    "key_blurb": {
        "pl": "Użyj klucza abonenta lub konta serwisowego w tym samym workspace. Do raportu kont wymagane jest uprawnienie Usage → Read. Monitor nie wywołuje modeli.",
        "en": "Use a subscriber or service account key in the same workspace. The account report requires Usage → Read permission. The monitor never calls models.",
    },
    "key_placeholder": {"pl": "Wklej klucz API na tym komputerze", "en": "Paste the API key on this computer"},
    "key_remember": {"pl": "Zapamiętaj w systemowym pęku kluczy", "en": "Remember in the system keyring"},
    "key_session_only": {
        "pl": "Bez tej opcji klucz będzie użyty tylko w tej sesji.",
        "en": "Without this option the key is used only in this session.",
    },
    "key_session_mode": {
        "pl": "Tryb sesji. Zapis wymaga libsecret-tools i systemowego pęku kluczy.",
        "en": "Session mode. Saving requires libsecret-tools and a system keyring.",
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
        "pl": "Autostart wymaga zapamiętanego klucza, pliku api-key 0600 lub zmiennej OPENCODE_API_KEY.",
        "en": "Autostart requires a saved key, a 0600 api-key file, or the OPENCODE_API_KEY variable.",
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
    "history_unavailable": {"pl": "Historia lokalna niedostępna", "en": "Local history unavailable"},
    "history_error": {"pl": "Błąd historii lokalnej", "en": "Local history error"},
    "demo_offline": {"pl": "Dane przykładowe • bez połączenia", "en": "Sample data • offline"},
    "reset_report": {"pl": "Reset lokalnie • raport UTC", "en": "Reset locally • report UTC"},
    "no_tray": {"pl": "Brak ikony w panelu", "en": "No tray icon in panel"},
    "warn_used": {"pl": "{name} · zużyto {used}%", "en": "{name} · {used}% used"},
    "note_limits": {"pl": "Limity Go   •   ", "en": "Go limits   •   "},
    "note_report": {"pl": "      /      Raport kont   •   ", "en": "      /      Account report   •   "},
    "err_401": {"pl": "401 · sprawdź klucz", "en": "401 · check key"},
    "err_403_go": {"pl": "403 · brak dostępu do Go", "en": "403 · no access to Go"},
    "err_403_report": {
        "pl": "403 · potrzebne Usage → Read i konto uprawnione do eksportu",
        "en": "403 · Usage → Read and an authorized account required",
    },
    "err_403_balance": {"pl": "403 · brak dostępu do salda", "en": "403 · no access to balance"},
    "err_429": {"pl": "429 · zbyt wiele odczytów", "en": "429 · too many requests"},
    "err_conn": {"pl": "brak połączenia z OpenCode", "en": "no connection to OpenCode"},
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


def meter_label(lang, meter):
    if meter == "maximum":
        return tr(lang, "meter_maximum")
    return meter_names(lang).get(meter, meter)


def meter_modes(lang):
    return {"maximum": tr(lang, "meter_maximum"), **meter_names(lang)}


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
