"""Koordynator Go Meter: wątki odczytu, scalanie raportu, pętla Qt i start programu."""
import argparse
import hashlib
import os
import queue
import signal
import sqlite3
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from PyQt5.QtCore import QLockFile, Qt, QTimer
from PyQt5.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import paths
from .api import decode_billing, decode_csv, decode_go, download, safe_error
from .billing import actual_spend_stats
from .config import Settings, SettingsError, load_config
from .constants import APP_NAME, BILLING, GO, EXPORT, VERSION
from .desktop import Desktop, Tray, configure, key_dialog, vault
from .history import History
from .i18n import meter_names, state_label, tr
from .models import Meter, Row, desk_stats, group, today, total, within
from .ui import Dashboard, theme


def sample_data(now, lang="pl"):
    """Przykładowe dane żyją tylko w pamięci, z osobną historią i bez HTTP."""
    limits = {
        k: Meter(left, now + offset)
        for k, left, offset in (("rolling", 87, 8402), ("weekly", 23, 145193), ("monthly", 7, 1501924))
    }
    names_en = {
        "Orkiestrator": "Orchestrator", "Przegląd kodu": "Code review",
        "Dokumenty": "Documents", "Wideo": "Video", "Selekcja": "Selection",
        "Obrazy": "Images", "OpenCode": "OpenCode",
    }
    rows = []
    for i in range(90):
        for name, model, count, fee in [
            ("Orkiestrator", "deepseek-v4.1-flash", 524, "0"),
            ("Przegląd kodu", "glm-5.3-flash", 206, "0"),
            ("Dokumenty", "qwen3.8-flash", 141, "0"),
            ("OpenCode", "glm-5.3", 93, "0"),
            ("OpenCode", "deepseek-v4.1-flash", 45, "0"),
            ("Wideo", "mimo-v2.6-flash", 51, "0"),
            ("Selekcja", "jev-1.14", 38, "0"),
            ("Obrazy", "seedream-5.5", 9, "0.035"),
            ("Obrazy", "gemini-nano-banana-3", 5, "0.034"),
        ]:
            kind = "member" if name == "OpenCode" else "service_account"
            uid = ("user_" if kind == "member" else "svcacct_") + hashlib.sha256(name.encode()).hexdigest()[:10]
            calls = count if not i else round(count * (0.6 + (17 * i) % 30 / 25))
            display = names_en.get(name, name) if lang == "en" else name
            rows.append(Row(
                today() - timedelta(days=i), kind, uid, display, "opencode", model, calls,
                8951 * calls, 0 if model.startswith("jev") else 1324 * calls,
                3921 * calls, 35 * calls, Decimal(fee) * calls,
            ))
    return limits, rows


def merge_report(existing, incoming, ref, days):
    """Połącz świeży raport z poprzednim bez podwajania dni ani sum częściowych.

    - range=90d zastępuje cały raport,
    - range=7d zastępuje dni 0..6 i zostawia starsze dni z poprzedniego 90d,
    - klucz wiersza (dzień, typ, konto, dostawca, model) deduplikuje granicę.
    """
    existing = list(existing or [])
    incoming = list(incoming or [])
    if days >= 90:
        base = []
    else:
        base = [
            r for r in existing
            if 90 > (ref - r.day).days >= days
        ]
    merged = {r.key: r for r in base}
    for r in incoming:
        merged[r.key] = r
    return sorted(merged.values(), key=lambda r: (r.day, r.kind, r.uid, r.provider, r.model))


class Monitor:
    """GUI działa w wątku Qt; pobieranie CSV i limitów ma osobne wątki i stan."""

    def __init__(self, qt, args, root, token):
        self.qt = qt
        self.demo = args.demo
        self.root = root

        def warn(msg):
            QMessageBox.warning(
                None, "Go Meter",
                tr("pl", "bad_settings") + msg,
            )

        self.raw, self.cfg = load_config(self.demo, warn=warn)
        self.window = Dashboard(self.cfg, self.demo)
        self.window.want_refresh.connect(self.refresh)
        self.window.want_settings.connect(self.settings)
        self.window.want_exit.connect(self.quit)
        self.tray = Tray(self)
        self.desktop = Desktop(self.cfg, self.window.bring, root)
        self.responses = queue.Queue()
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.history = None
        self.closed = False
        self.dialog = False
        self.version = 0
        self.state_msg = ""
        self.state_msg_key = ""
        try:
            if not self.demo:
                paths.prepare_private_dir(paths.STATE)
            self.history = History(":memory:" if self.demo else paths.STATE / "history.sqlite3")
        except (sqlite3.Error, OSError):
            self.state_msg_key = "history_unavailable"
        self.reset(token)
        self.tick()
        if self.demo or (self.cfg.show and not args.autostart) or not self.window.tray_ok:
            self.window.show()
        self.timer.start(1000)
        qt.aboutToQuit.connect(self.close)

    def reset(self, token):
        # Nie mieszaj wyników z dwóch kluczy, także przy zmianie w trakcie pobierania.
        self.version += 1
        self.token = token
        self.scope = hashlib.sha256(("go-meter/" + token).encode()).hexdigest()[:24]
        self.pending = set()
        self.rerun = set()
        self.due = {"pool": 0, "report": 0, "balance": 0}
        self.errors = {"pool": "", "report": "", "balance": ""}
        self.pool_time = self.report_time = self.full = 0
        self.expired = None
        self.day = today()
        self.window.meters = {}
        self.window.rates = {}
        self.window.set_rows(None)
        self.stats = None
        self.actual = None
        self.balance = None
        self.actual_due = 0
        self.desktop.next = 0
        if self.demo:
            now = time.time()
            meters, rows = sample_data(now, self.cfg.language)
            self.window.meters = meters
            self.window.rates = {"rolling": 5.1, "weekly": 1.6, "monthly": 0.21}
            self.balance = {
                "available": Decimal("12.50"), "balance": Decimal("12.50"),
                "billing_mode": "prepaid", "mode": "pay-as-you-go",
                "currency": "USD", "source": "demo",
            }
            self.set_data(rows)
            self.pool_time = self.report_time = now

    def set_data(self, rows):
        self.stats = desk_stats(rows, self.actual, self.balance)
        self.window.set_rows(rows)
        self.desktop.next = 0

    def request(self, kind, now):
        """Jedno równoległe żądanie danego rodzaju; Odśwież w trakcie kolejkuje powtórkę."""
        if self.demo or not self.token:
            return
        if kind in self.pending:
            self.rerun.add(kind)
            return
        self.pending.add(kind)
        generation, token, results = self.version, self.token, self.responses
        # Pierwszy odczyt: 90 dni. Później 7 dni, a co pół godziny pełna synchronizacja.
        days = 90 if now - self.full >= 1800 or not self.full else 7
        ref = today()
        go = kind == "pool"
        path = GO if go else BILLING if kind == "balance" else EXPORT + str(days) + "d"

        def read():
            try:
                payload = download(path, token)
                if go:
                    value = decode_go(payload)
                elif kind == "balance":
                    value = decode_billing(payload)
                else:
                    value = decode_csv(payload)
                error = ""
            except Exception as exc:
                value, error = None, safe_error(exc, go, self.cfg.language, kind == "balance")
            results.put((generation, kind, value, error, days, ref))

        threading.Thread(target=read, daemon=True, name="read-" + kind).start()

    def accept(self, now):
        while True:
            try:
                generation, kind, data, err, days, ref = self.responses.get_nowait()
            except queue.Empty:
                break
            if generation != self.version:
                continue
            self.pending.discard(kind)
            self.errors[kind] = err
            duration = self.cfg.interval if kind in ("pool", "balance") else self.cfg.report
            self.due[kind] = now + (max(duration, 120) if err else duration)
            if kind in self.rerun:
                self.rerun.discard(kind)
                self.due[kind] = 0  # użytkownik poprosił o świeży odczyt w trakcie
            if err:
                # Po awarii nie pokazujemy historycznych danych jako bieżących.
                if kind == "pool":
                    self.window.meters = {}
                    self.window.rates = {}
                    if self.window.tabs.currentIndex() == 6:
                        self.window.render()
                elif kind == "balance":
                    self.balance = None
                    if self.stats is not None:
                        self.stats["balance"] = None
                else:
                    self.set_data(None)
                self.desktop.next = 0
                continue
            if kind == "pool":
                self.set_pool(data, now)
            elif kind == "balance":
                self.balance = data
                if self.stats is not None:
                    self.stats["balance"] = data
                self.desktop.next = 0
            else:
                if days == 90:
                    self.full = now
                self.set_data(merge_report(self.window.data or [], data, ref, days))
                self.report_time = now

    def set_pool(self, data, now):
        old = self.window.meters
        if self.cfg.notifications:
            for kind, meter in data.items():
                prev = old.get(kind)
                if prev and meter.reset == prev.reset and any(
                    meter.left <= n < prev.left for n in self.cfg.alerts
                ):
                    self.tray.warn(tr(
                        self.cfg.language, "warn_used",
                        name=meter_names(self.cfg.language)[kind], used=meter.used,
                    ))
        self.pool_time = now
        self.window.meters = data
        self.desktop.next = 0
        if self.history:
            try:
                self.history.add(self.scope, data, now, self.cfg.history)
                self.window.rates = self.history.rates(self.scope, data, now, self.cfg.forecast)
            except sqlite3.Error:
                self.state_msg_key = "history_error"
                self.window.rates = {}
        if self.window.tabs.currentIndex() == 6:
            self.window.render()

    def tick(self):
        if self.closed:
            return
        now = time.time()
        w = self.window
        self.accept(now)
        if not self.demo and now >= self.actual_due:
            self.actual = actual_spend_stats()
            self.actual_due = now + 10
            if self.stats is not None:
                self.stats["actual"] = self.actual
                self.desktop.next = 0
        if self.day != today():
            self.day = today()
            self.due["report"] = 0
            self.due["balance"] = 0
            self.actual = None if self.demo else actual_spend_stats()
            self.set_data(w.data)
        if not self.demo:
            # Po resecie zaczekaj na serwer; nie wpisuj lokalnie fikcyjnych 100%.
            expired = tuple(m.reset for m in w.meters.values() if m.reset <= now)
            if expired and expired != self.expired:
                self.due["pool"] = 0
                self.expired = expired
            for kind, due in self.due.items():
                if now >= due:
                    self.request(kind, now)
        w.tray_ok = self.cfg.tray and QSystemTrayIcon.isSystemTrayAvailable()
        if not w.tray_ok and not w.isVisible() and not self.dialog:
            w.show()
        trigger = self.root / "show"
        if trigger.exists():
            trigger.unlink(missing_ok=True)
            w.bring()
        lang = self.cfg.language
        state = (
            "DEMO" if self.demo else "ERROR" if self.errors["pool"] else
            "ONLINE" if w.meters else "CONNECTING"
        )
        if not self.demo and w.meters and any(m.reset <= now for m in w.meters.values()):
            state = "RESET"
        color = (self.cfg.green if state == "ONLINE" else
                 self.cfg.yellow if self.demo else self.cfg.orange)
        state_text = state_label(lang, state)
        if w.badge.text() != state_text or not w.badge.styleSheet():
            w.badge.setText(state_text)
            w.badge.setStyleSheet(
                "font:bold 10px 'DejaVu Sans'; color:" + color +
                "; padding:5px 9px; background:#1D2A38; border-radius:9px"
            )
        w.update_clock(now)

        def stamp(t):
            return datetime.fromtimestamp(t).strftime("%H:%M:%S") if t else "—"

        w.note.setText(
            tr(lang, "note_limits") + (self.errors["pool"] or stamp(self.pool_time)) +
            tr(lang, "note_report") + (self.errors["report"] or stamp(self.report_time))
        )
        self.tray.update(self.cfg, w.meters, now, self.stats, state, self.pool_time)
        self.desktop.update(w.meters, now, self.stats, state, self.pool_time)
        w.refresh.setEnabled(not self.pending)
        details = [self.desktop.label]
        if self.demo:
            details.append(tr(lang, "demo_offline"))
        else:
            details.append(tr(lang, "reset_report"))
        if not w.tray_ok:
            details.append(tr(lang, "no_tray"))
        if self.state_msg_key:
            details.append(tr(lang, self.state_msg_key))
        elif self.state_msg:
            details.append(self.state_msg)
        w.sync.setText("    /    ".join(details))
        if w.tabs.currentIndex() == 6 and w.isVisible() and int(now) % 10 == 0:
            w.render()

    def refresh(self):
        self.due = {"pool": 0, "report": 0, "balance": 0}
        self.full = 0
        self.rerun.update(self.pending)
        self.desktop.next = 0
        self.tick()

    def apply(self, raw):
        # Walidacja pliku przed zapisem. Nie przerywaj odczytów, kiedy zmienia się kolor.
        tmp = self.root / "check.ini"
        try:
            paths.atomic_write(tmp, raw.encode("utf-8"))
            cfg = Settings.from_text(raw)
            if not self.demo:
                paths.atomic_write(paths.SETTINGS, raw.encode("utf-8"))
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
        self.raw, self.cfg = raw, cfg
        w = self.window
        self.desktop.close()
        self.desktop = Desktop(cfg, w.bring, self.root)
        prior = w.cfg
        w.cfg = cfg
        w.badge.setStyleSheet("")
        if prior.language != cfg.language:
            w.set_language(cfg.language)
        self.tray.retranslate(cfg)
        if prior.top != cfg.top:
            w.pin.setChecked(cfg.top)
            w.toggle_pin()
        w.set_rows(w.data)
        for key, delay in (("pool", cfg.interval), ("report", cfg.report), ("balance", cfg.interval)):
            self.due[key] = min(self.due[key], time.time() + delay)
        self.desktop.next = 0
        self.tick()

    def set_opt(self, section, key, value):
        from .config import edit_value
        try:
            self.apply(edit_value(self.raw, section, key, value))
        except Exception as exc:
            QMessageBox.warning(self.window, tr(self.cfg.language, "settings"), str(exc)[:250])

    def settings(self):
        if self.dialog:
            return
        self.dialog = True
        try:
            configure(self)
        finally:
            self.dialog = False

    def login(self):
        key = key_dialog(self.window, self.cfg.language)
        if key:
            self.reset(key)
            self.tick()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        self.tray.obj.hide()
        self.desktop.close()
        if self.history:
            self.history.close()
            self.history = None

    def quit(self):
        self.qt.quit()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Go Meter • lokalny monitor OpenCode")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    parser.add_argument("--demo", action="store_true", help="Bez API, tylko przykładowe dane")
    parser.add_argument("--autostart", action="store_true", help="Ukryj okno po starcie, jeśli jest zasobnik")
    args = parser.parse_args(argv)
    # Nie przekazuj tokenu do procesów potomnych (Conky, przeglądarka).
    os.umask(0o077)
    token = os.environ.pop("OPENCODE_API_KEY", "").strip()
    if not os.getenv("DISPLAY") and not os.getenv("WAYLAND_DISPLAY") and not os.getenv("QT_QPA_PLATFORM"):
        sys.exit("Uruchom w sesji graficznej Linux, jako zwykły użytkownik.")
    if sys.platform == "linux" and os.geteuid() == 0:
        sys.exit("Go Meter uruchamiaj bez sudo.")
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    qt = QApplication([sys.argv[0]])
    qt.setQuitOnLastWindowClosed(False)
    qt.setApplicationName(APP_NAME)
    qt.setDesktopFileName("go-meter")
    theme(qt)
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or "/run/user/" + str(os.getuid()))
    if (not runtime.is_dir() or not os.access(runtime, os.W_OK)
            or any(c in str(runtime) for c in " $}{\n")):
        runtime = Path(tempfile.gettempdir())
    root = runtime / ("go-meter-" + str(os.getuid()) + ("-demo" if args.demo else ""))
    root.mkdir(exist_ok=True, mode=0o700)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        sys.exit("Wymagany własny prywatny katalog: " + str(root))
    lock = QLockFile(str(root / "lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        (root / "show").touch()
        return 0
    if not args.demo:
        try:
            lang = Settings.from_file().language
        except Exception:
            lang = "pl"
        token = (token if paths.valid_token(token) else "") or paths.read_api_key_file() or vault("lookup") or key_dialog(None, lang)
        if not token:
            lock.unlock()
            return 0
    app = Monitor(qt, args, root, "" if args.demo else token)
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: qt.quit())
    try:
        return qt.exec_()
    finally:
        app.close()
        (root / "check.ini").unlink(missing_ok=True)
        lock.unlock()


if __name__ == "__main__":
    sys.exit(main())
