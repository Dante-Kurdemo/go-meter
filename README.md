# Go Meter 1.6 • Kai • OpenCode Go na Linuksie

## Uruchomienie

Pakiet dla MX Linux, Debiana i Ubuntu. W folderze z pobranym instalatorem otwórz terminal i wykonaj

    sudo apt install ./go-meter-1.1.deb
    go-meter --demo

Zamknij demo przyciskiem „Zakończ”. Uruchom Go Meter z menu aplikacji lub wpisz `go-meter` bez sudo. Demo działa bez sieci i bez klucza. Dwa tryby mogą pracować osobno, dlatego zamknij demo przed normalną pracą, aby panele nie nakładały się.

Alternatywnie rozpakuj ZIP. Otwórz terminal w katalogu zawierającym start.sh, a następnie wykonaj

    sudo apt install python3-pyqt5 conky-all fonts-dejavu-core libsecret-tools
    bash start.sh --demo
    bash start.sh

Wersja z ZIP wymaga systemowego Pythona 3.9 lub nowszego oraz PyQt5. W tej wersji nie przenoś folderu po ustawieniu autostartu. Uruchomienie drugiej kopii w tym samym trybie przywołuje widżet.

## Pierwsze połączenie

W [OpenCode Console](https://opencode.ai/console) wybierz ten sam workspace, w którym działa Go. Utwórz osobny klucz z minimalnym dostępem do odczytu. Do raportu wymagane jest Usage → Read oraz konto serwisowe lub osobisty klucz właściciela albo administratora. W Go indywidualnym do odczytu limitów użyj klucza abonenta lub konta serwisowego tego workspace. Na Go Teams limity są indywidualne i wymagają osobistego klucza użytkownika.

Wklej klucz wyłącznie w lokalnym oknie. Domyślnie pozostaje w pamięci. Zaznaczenie „Zapamiętaj” wymaga secret-tool i odblokowanego systemowego pęku kluczy. Możesz również przekazać OPENCODE_API_KEY przez środowisko procesu. Ma pierwszeństwo przed pękiem. Nie wpisuj sekretu do pliku INI. Zmiana klucza bez zaznaczenia opcji zapisu nie usuwa poprzedniej wartości w pęku. W Ustawieniach znajdziesz „Usuń zapis klucza”. W tej wersji (Kai) program czyta też opcjonalny klucz z prywatnego pliku `~/.config/go-meter/api-key` (tylko właściciel, uprawnienia 0600, bez nowej linii w środku); to wygodne dla autostartu, a nie zastępuje pęku kluczy.

Go Meter korzysta z trzech odczytów HTTPS. Nie wywołuje modeli, nie doładowuje konta i nie przełącza Extra Usage. W OpenCode Console sprawdź samodzielnie, czy Use balance jest wyłączone, jeśli zależy Ci na braku automatycznych dopłat.

- [Limity Go](https://opencode.ai/docs/console/go/#usage) co 60 sekund. Wspólne dla modeli, z lokalnym odliczaniem co sekundę. Każdy pasek jest procentem zużytym w swoim oknie. 5 h przed pierwszym użyciem może być ruchomą datą zwracaną przez API.
- [Saldo konta](https://opencode.ai/console) (`GET /console/api/billing/status`) co 60 sekund. `availableMicroCents` lub `balanceMicroCents` jest przeliczane na USD (mikrocenty to dolary × 10⁸) i pokazywane w karcie „SALDO KONTA” oraz w dymku zasobnika. To odczyt tylko do czytania.
- [Raport](https://opencode.ai/docs/console/api/usage-export/) co 120 sekund. Raport całego workspace może być opóźniony, nie uwzględnia np. web search. Odświeżanie ręczne pobiera ponownie 90 dni.
- Niepowodzenie jednego odczytu nie blokuje drugiego. HTTP 401 oznacza problem z kluczem, 403 oznacza niedostępne uprawnienia lub abonament. Po zmianie klucza użyj „Odśwież”.

## Obsługa

- Przy zegarku widać najwyższy procent zużycia (zielony 0–74%, pomarańczowy 75–89%, czerwony 90–100%). Najedź, aby zobaczyć wszystkie resety. Lewy klik otwiera okno, środkowy odświeża, prawy otwiera menu wyboru licznika. Obsługa dymków i pozycja ikony zależą od panelu. W XFCE dodaj do panelu „Wtyczkę zasobnika stanu” i przesuń ją obok zegarka. W KDE ustaw ikonę Go Meter jako zawsze widoczną. Przy małej ikonie spróbuj `percent_sign = no` albo `dark_tile = yes` w sekcji tray.
- X zamyka okno do zasobnika, jeśli jest dostępny. „Zakończ” kończy monitor i jego własną instancję Conky.
- Conky na X11 z Imlib2 wyświetla osobny panel. Nie modyfikujemy Twojego ~/.conkyrc. Program rysuje PNG w prywatnym katalogu sesji. Na Waylandzie i po nieudanym starcie Conky działa panel Qt. Gdy nic nie widać lub przeszkadza tło, ustaw `mode = window` lub spróbuj `transparent = no`. Panel Qt można przeciągać i otwierać dwuklikiem. Na Waylandzie o położeniu decyduje kompozytor.
- Ustawienia → edytuj wartości → Zastosuj. Zmiany w demo dotyczą tylko sesji. Trwały plik to ~/.config/go-meter/settings.ini. Zmień corner, gap_x, gap_y, scale, top_models lub watch. `language = pl` lub `language = en` przełącza interfejs na polski albo angielski (menu zasobnika: Język / Language, pozycje PL i EN). `show_only_main_screen = yes` (domyślnie, również w menu „Tylko główny ekran” / „Show only main screen”) pokazuje widżet tylko na głównym ekranie i nie przykleja go do pozostałych workspace’ów; `no` przywraca widżet na wszystkich. W [colors] zmienisz kolory progów. W [aliases] nadaj nazwy kontom. Sekcja [models] pozwala dodawać własne wzorce multimediów. Działa bez przebudowy aplikacji.
- API · agenci oznacza konta serwisowe. App · osobiste obejmuje cały ruch kont osobistych, także programy używające ich kluczy. Eksport nie ma pola aplikacji ani klucza. Użyj osobnego konta serwisowego dla każdego agenta, którego chcesz śledzić, a konto osobiste zostaw aplikacji. Kilka kluczy jednego konta nadal pojawi się razem. Dwuklik w konto pokazuje używane modele.
- Filtry dotyczą raportu. Conky i dymek zawsze pokazują dzisiaj UTC. Limity na górze pozostają wspólne. Daty resetów wyświetlają się według zegara systemowego. Dni w Historii są liczone według UTC. Wybierz 7, 30 lub 90 dni nad tabelą. Kliknięcie nagłówka sortuje. Cache R to odczyt, najedź na liczbę, aby sprawdzić zapis. Przy wąskim oknie kolumna Cache R jest ukryta.
- Modele, konta, multimedia i koszty to różne przekroje tych samych danych. Nie dodawaj ich do siebie. Udział to procent wywołań widocznego zestawu. Koszt to cost_usd z raportu, nie saldo. Modele w abonamencie mogą mieć koszt 0 USD. Nie ma pewnego podziału wykorzystania procentowego puli Go na modele w tym eksporcie. Multimedia to rozpoznawanie nazw generujących obraz lub wideo, a nie liczby plików lub liczby analiz obrazów.
- Widget pulpitu 1.6 (Conky) ma kartę „SALDO KONTA”: duża kwota to dostępne saldo konta z `GET /console/api/billing/status` (`availableMicroCents` lub `balanceMicroCents`), a obok są dzisiejsze, 7- i 30-dniowe faktyczne obciążenia konta ponad limit Go (extra usage z salda), a nie szacunkowy `cost_usd` z raportu. Obciążenia czyta odczytowo z lokalnej bazy OpenCode `~/.local/share/opencode/opencode.db` (`session_message`, pole `cost` > 0 dla providera `opencode-go`, ścieżkę można nadpisać `GO_METER_OPENCODE_DB`). Karta zawiera zmianę dzisiejszych obciążeń względem wczoraj i pulsujący mini-wykres 7 dni (dzisiejszy słupek jest złoty). Kwoty są w USD, a format liczb zależy od wybranego języka (PL/EN). W dymku zasobnika też są saldo i te sumy; przy braku danych widget pokazuje „—”.
- Prognoza to liniowe oszacowanie spadku w punktach procentowych na godzinę z maks. 6 h historii, po co najmniej 30 min w jednym oknie. To szacunek na podstawie zaokrąglonych danych. Lokalne SQLite w ~/.local/state/go-meter przechowuje wyłącznie czas, reset, rodzaj limitu, procent oraz skrócony skrót SHA-256 klucza do izolowania serii. Nazwy kont i treść raportu nie trafiają do bazy.

## Usunięcie

Wyłącz autostart w Ustawieniach, usuń opcjonalny zapis klucza i kliknij „Zakończ”. Dla pakietu wykonaj `sudo apt remove go-meter`. Dla ZIP usuń rozpakowany katalog. Plik ustawień i historia zostają u użytkownika. Jeśli ich nie potrzebujesz, usuń wyłącznie katalogi go-meter z ~/.config oraz ~/.local/state. Własne ścieżki XDG mają pierwszeństwo przed domyślnymi.

## Kod (przebudowa Kai 1.2)

Kod jest w pakiecie `gom/`, a `meter.py` to cienki punkt wejścia (zachowuje zgodność uruchamiania `python3 -B meter.py`):

- `gom/constants.py` • nazwy, ścieżki API, wersja, wzorce multimediów
- `gom/paths.py` • ścieżki XDG, atomowy zapis plików, prywatny plik klucza 0600
- `gom/format.py` • zegary, liczby, skróty i kwoty
- `gom/models.py` • Meter, Row, Totals, agregacje, wybór licznika dla zasobnika
- `gom/config.py` • walidacja INI, migracja z 1.0, edycja z komentarzami
- `gom/api.py` • bezpieczne pobieranie HTTPS, parsowanie JSON/CSV, błędy bez treści HTTP
- `gom/history.py` • SQLite z indeksem, próbki rezerwy i tempo
- `gom/render.py` • rysowanie widgetu, ikony i logo w jednej palecie
- `gom/ui.py` • motyw, karty, tabele, kolumny, zakładki i widżet szczegółów
- `gom/desktop.py` • zasobnik, dialog klucza, autostart .desktop, Conky i panel Qt
- `gom/app.py` • koordynator odczytów, scalanie raportu, pętla Qt, `--demo/--autostart`
- `conky.conf.in` • szablon konfiguracji prywatnej instancji Conky

Najważniejsze poprawki względem 1.1: atomowy zapis bez kolizji nazw tymczasowych, ścisła walidacja JSON/CSV/INI, bezpieczne scalanie raportu 7/90 dni bez duplikatów wierszy, „Odśwież” w trakcie pobierania nie gubi żądania, indeks i sprzątanie historii SQLite, ochrona pliku ustawień 0600, opcjonalny klucz z pliku 0600, poprawione formatowanie `tys.`/`mln`, solidne cytowanie `Exec` w autostarcie, bezpieczniejsze domykanie zasobów i Conky.

Testy offline z katalogu projektu: `QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m unittest discover -s tests` (31 testów: logika, API, CSV, saldo, historia, render offscreen, UI, autostart).

## English

Go Meter 1.6 is a Linux desktop monitor for OpenCode Go limits, account balance and actual account charges. The user interface is available in Polish and English: open the tray menu and choose **Language → PL / EN**. The `language` option in `settings.ini` stores the choice, and number/currency formatting follows it. The default `show_only_main_screen = yes` keeps the Conky widget on the main screen/workspace only instead of pinning it to every workspace; toggle it with **Show only main screen** in the tray menu. The widget card shows the USD account balance from `GET /console/api/billing/status` together with today's, 7-day and 30-day charges from the local OpenCode database, plus the daily activity chart. The tray tooltip mirrors the balance and charges.
