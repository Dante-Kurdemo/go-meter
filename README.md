# Go Meter 2.1 • Kai • uniwersalny monitor OpenCode

Go Meter to widget pulpitu (Conky albo panel Qt) i okno szczegółów pokazujące zużycie OpenCode dla **dowolnych dostawców**: aktywny dostawca jest brany z konfiguracji OpenCode (`model` w `~/.config/opencode/opencode.json`), a użycie z lokalnej bazy OpenCode (`~/.local/share/opencode/opencode.db`). Gdy dostawca udostępnia API salda lub limitów, widget pokazuje też saldo i limity.

## Co pokazuje

- **Saldo** — jeśli dostawca ma znane API salda (GetVibeAPI, OpenCode Go, OpenRouter lub typowe API OpenAI-compatible).
- **Limity** — jeśli dostawca je udostępnia (np. OpenCode Go: 5 godzin, tydzień, miesiąc).
- **Dziś / 7 dni / 30 dni** — koszt w USD, gdy dostawca lub OpenCode go zapisuje; w przeciwnym razie liczba tokenów. Mini-wykres 7 dni z pulsującym słupkiem dnia dzisiejszego.
- **Wywołania, tokeny i cache dziś (UTC)** oraz **najczęściej używane modele z 7 dni z ceną IN/OUT za 1M tokenów**.
- **Ceny modeli** pochodzą wyłącznie z cennika właściwego dostawcy (GetVibeAPI: `GET /v1/pricing` z wariantami tras; OpenCode Go/OpenCode: katalog `models.opencode.ai` z fallbackiem `models.dev`; OpenRouter: `GET /models`). Cennik jest cache'owany 30 minut, a jego błąd nigdy nie psuje salda ani użycia. Brak ceny jest pokazywany jako „—”, bez zgadywania. Modele z mnożnikami godzin szczytu (np. OpenCode Go) mają `*` i opis w dymku.
- **Okno szczegółów**: kafelki salda/dzisiaj/30 dni, filtry okresu (dziś, 7, 30 dni), zakładki Modele / Dni / Koszty, kolumna CENA IN/OUT, sortowanie i udziały procentowe.
- **Zasobnik**: ikona z saldem (albo dzisiejszym użyciem), dymek z pełnym podsumowaniem, menu wyboru dostawcy (`Auto (OpenCode)` lub konkretny dostawca), języka PL/EN i „Tylko główny ekran”.
- Interfejs PL/EN (`language = pl|en`), `show_only_main_screen = yes` (domyślnie widget tylko na głównym pulpicie), skalowanie, kolory i liczba modeli w `settings.ini`.

## Dostawcy

| Dostawca | Rozpoznanie | Saldo / użycie |
|---|---|---|
| GetVibeAPI | `getvibe` lub host `getvibeapi.com` | `GET /api/key/usage` (saldo, dziś, miesiąc, limit klucza) + `GET /v1/usage?group_by=day,model&period=30d` (wiersze z kosztem) |
| OpenCode Go | `opencode-go` / `opencode` lub host `opencode.ai` | `GET /inference/go/v1/usage` (limity) + `GET /console/api/billing/status` (saldo); użycie z lokalnej bazy |
| OpenRouter | `openrouter` lub host `openrouter.ai` | `GET /api/v1/credits` |
| Dowolny OpenAI-compatible | inny dostawca z `baseURL` | próba `GET {base}/balance`, `{base}/dashboard/billing/subscription` + `/usage`; brak salda nie jest błędem — zostaje użycie z lokalnej bazy |

Wybór dostawcy: `[monitor] provider = auto` (domyślnie — podąża za `model` z konfiguracji OpenCode) albo konkretne ID, np. `provider = getvibe`. Lista dostawców w menu zasobnika zawiera konfigurację OpenCode, dostawców znalezionych w lokalnej bazie oraz aktywnego dostawcę.

## Klucze API

Klucze nigdy nie trafiają do INI ani do logów. Kolejność odczytu dla dostawcy `<id>`:

1. `~/.config/go-meter/keys/<id>` (plik 0600, właściciel = użytkownik),
2. zmienna środowiskowa `<ID>_API_KEY` (np. `GETVIBE_API_KEY`),
3. `provider.<id>.options.apiKey` z `~/.config/opencode/opencode.json` (obsługa `{env:NAZWA}` i `{file:ścieżka}`),
4. dla dostawców `opencode*` dodatkowo zgodnościowy plik `~/.config/go-meter/api-key` (0600).

Klucz można też wpisać w Ustawieniach → „Zmień klucz” (zapis do `keys/<id>` albo tylko bieżąca sesja). Monitor wyłącznie odczytuje dane (GET); nie wywołuje modeli, nie doładowuje konta i nie przełącza ustawień dostawcy.

## Źródła danych

- **Lokalna baza OpenCode** (`GO_METER_OPENCODE_DB` może wskazać inną ścieżkę) — czytana tylko do odczytu (`mode=ro`) co 10 s. Z tabeli `session_message` (wiadomości asystenta z `tokens`) liczone są wywołania, tokeny wejścia/wyjścia, reasoning, cache read/write oraz `cost` (jeśli OpenCode go zapisał), pogrupowane po dniu UTC, dostawcy i modelu. Działa dla każdego dostawcy i modelu użytego w OpenCode.
- **API dostawcy** — czytane co `interval` sekund (domyślnie 60). Przekierowania HTTP są blokowane, klucz wysyłany tylko pod skonfigurowany adres HTTPS (HTTP dozwolone tylko dla localhost), odpowiedzi ograniczone do 8 MB. Błędy nie ujawniają treści odpowiedzi.
- **Zgodność w tył**: GetVibe zwraca dane użycia tylko za dostępny okres (ich `/v1/usage` oznacza to jako `complete: false`); wtedy widget pokazuje to, co dostarczył dostawca i lokalna baza nie jest mieszana z serwerowymi wierszami tego dostawcy.

## Uruchomienie

    ~/bin/go-meter-run            # normalnie (albo python3 -B meter.py)
    ~/bin/go-meter-run --demo     # dane przykładowe, bez sieci
    ~/bin/go-meter-run --autostart

Wymagania: systemowy Python 3.9+, PyQt5, Conky z Imlib2 (opcjonalnie; jest zapasowy panel Qt), `wmctrl` (przypinanie do pulpicie), `fonts-dejavu-core`. Ustawienia: `~/.config/go-meter/settings.ini` (0600). Runtime: `/run/user/<uid>/go-meter-<uid>/` (`status.json` dla HUD, `go.png`/`go.conf` dla Conky, `lock`). HUD `~/bin/kai-side-hud.py` czyta `status.json` i pokazuje dzisiejsze użycie oraz saldo bez własnych zapytań do API.

## Kod

Pakiet `gom/`, cienki punkt wejścia `meter.py`:

- `gom/constants.py` • nazwy, hosty, wersja
- `gom/paths.py` • ścieżki XDG, OpenCode, prywatne pliki kluczy
- `gom/format.py` • liczby, skróty, USD, czas
- `gom/models.py` • `Usage`, `Totals`, grupowanie, `desk_stats`
- `gom/opencode.py` • konfiguracja OpenCode, aktywny model/dostawca, klucze, lokalna baza użycia
- `gom/api.py` • adaptery dostawców (GetVibe, OpenCode Go, OpenRouter, generic), dekodery i bezpieczne pobieranie
- `gom/config.py` • walidacja INI i edycja z zachowaniem komentarzy
- `gom/render.py` • widget Conky (rysunek PNG), ikona zasobnika, logo
- `gom/ui.py` • okno szczegółów: kafelki, zakładki, tabela, motyw
- `gom/desktop.py` • zasobnik, menu dostawcy, dialog klucza, autostart, Conky/panel Qt, dymek
- `gom/app.py` • koordynator: wykrywanie zmian konfiguracji OpenCode, wątki odczytu, pętla Qt, `status.json`
- `conky.conf.in` • szablon prywatnej instancji Conky

Testy offline:

    cd ~/projekty/go-meter && QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m unittest discover -s tests

## English

Go Meter 2.1 is a universal Linux desktop monitor for OpenCode usage with any provider. It follows the active provider/model from `~/.config/opencode/opencode.json`, aggregates calls, tokens, cache and recorded cost from the local OpenCode SQLite database, and enhances them with balance/limits when the provider exposes a known API (GetVibeAPI, OpenCode Go, OpenRouter, generic OpenAI-compatible endpoints). The Conky/Qt widget shows balance, today/7/30-day spend or tokens, a 7-day chart, today's calls/tokens/cache and top models with input/output prices per 1M tokens. Prices come only from the selected provider's own catalog (GetVibeAPI `/v1/pricing`, OpenCode catalog/models.dev for OpenCode Go, OpenRouter `/models`), are cached for 30 minutes and never fall back to another provider's price list; missing prices show as “—” and peak-hour multipliers are marked with `*`. The tray menu lets you switch provider (Auto or explicit ID), language (PL/EN) and main-screen-only mode. The dashboard offers balance/today/30-day tiles, period filters, Models/Days/Costs tabs and a PRICE IN/OUT column. Keys are read from `~/.config/go-meter/keys/<id>`, `<ID>_API_KEY`, or OpenCode provider configuration; nothing is written to logs and the monitor only performs read-only requests.
