"""Koordynator Go Meter: uniwersalny monitor OpenCode dla dowolnych dostawców."""
import argparse
import json
import os
import queue
import signal
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from PyQt5.QtCore import QLockFile, Qt, QTimer
from PyQt5.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import opencode, paths
from .api import fetch_provider_snapshot
from .config import edit_value, load_config
from .constants import APP_NAME, VERSION
from .desktop import Desktop, Tray, configure, key_dialog, save_key
from .i18n import state_label, tr
from .models import Usage, desk_stats, today
from .ui import Dashboard, theme


def display_name(provider_id, info=None):
    name = (info or {}).get("name")
    if name:
        return str(name)
    known = {
        "opencode-go": "OpenCode Go",
        "opencode": "OpenCode",
        "getvibe": "GetVibeAPI",
        "openrouter": "OpenRouter",
        "openai": "OpenAI",
        "anthropic": "Anthropic",
        "google": "Google",
    }
    pid = str(provider_id or "").strip()
    return known.get(pid.lower(), pid[:1].upper() + pid[1:] if pid else "OpenCode")


def sample_data(now, lang="pl"):
    """Przykładowe dane żyją tylko w pamięci, bez HTTP i bez zapisu."""
    rows = []
    names = ["deepseek-v4.1-flash-1214-fast", "deepseek-v4.1-flash-1214", "glm-5.3-flash"]
    for i in range(30):
        for j, model in enumerate(names):
            calls = max(1, (24 - i) // (j + 2) + (j == 0) * 6)
            tin = 4200 * calls
            tout = 310 * calls
            cached = 2800 * calls
            usd = Decimal("0.0000006") * (tin + tout + cached) * (j + 1)
            rows.append(Usage(
                today() - timedelta(days=i), "getvibe", model, calls,
                tin, tout, cached, 0, 90 * calls, usd,
            ))
    summary = {
        "balance": Decimal("12.50"),
        "today_cost": sum((r.usd for r in rows if r.day == today()), Decimal(0)),
        "month_cost": sum((r.usd for r in rows), Decimal(0)),
        "currency": "USD",
        "source": "demo",
    }
    return rows, summary


class Monitor:
    """GUI działa w wątku Qt; odczyt API dostawcy i lokalnej bazy ma osobny wątek."""

    def __init__(self, qt, args, root):
        self.qt = qt
        self.demo = args.demo
        self.root = root

        def warn(msg):
            QMessageBox.warning(None, "Go Meter", tr("pl", "bad_settings") + msg)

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
        self.closed = False
        self.dialog = False
        self.version = 0
        self.pending = False
        self.rerun = False
        self.selected_provider = ""
        self.provider_name = "OpenCode"
        self.model_name = ""
        self.active_pid = ""
        self.active_model = ""
        self.providers_cfg = {}
        self.provider_list = []
        self.local_all = None
        self.local_rows = None
        self.provider_rows = None
        self.snapshot = None
        self.error = ""
        self.last_ok = 0
        self.local_time = 0
        self.local_due = 0
        self.last_written = 0
        self.state_cache = None
        self.session_key = ("", "")
        self._config_sig = None
        self._load_opencode(force=True)
        self.reset_state()
        self._load_local()
        self.window.tray_ok = self.cfg.tray and QSystemTrayIcon.isSystemTrayAvailable()
        self.tick()
        if self.demo or (self.cfg.show and not args.autostart) or not self.window.tray_ok:
            self.window.show()
        self.timer.start(1000)
        qt.aboutToQuit.connect(self.close)

    # --- OpenCode i wybór dostawcy ---
    def _config_mtime(self):
        try:
            st = paths.OPENCODE_CONFIG.stat()
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _load_opencode(self, force=False):
        sig = self._config_mtime()
        if not force and sig == self._config_sig:
            return False
        self._config_sig = sig
        cfg = opencode.load_config()
        self.providers_cfg = opencode.providers(cfg)
        self.active_pid, self.active_model, _ = opencode.active_model(cfg)
        return True

    def _select_provider(self):
        wanted = self.cfg.provider if self.cfg.provider != "auto" else self.active_pid
        if not wanted:
            if self.providers_cfg:
                wanted = next(iter(self.providers_cfg))
            elif self.local_all:
                wanted = self.local_all[-1].provider
            else:
                wanted = "opencode"
        if wanted != self.selected_provider:
            self.selected_provider = wanted
            info = self.providers_cfg.get(wanted) or {}
            self.provider_name = display_name(wanted, info)
            self.model_name = self.active_model if wanted == self.active_pid else ""
            self.reset_state()
            return True
        info = self.providers_cfg.get(wanted) or {}
        self.provider_name = display_name(wanted, info)
        self.model_name = self.active_model if wanted == self.active_pid else ""
        return False

    def reset_state(self):
        self.version += 1
        self.pending = False
        self.rerun = False
        self.provider_rows = None
        self.snapshot = None
        self.error = ""
        self.due = 0
        self.last_ok = 0

    def _load_local(self):
        self.local_all = opencode.local_usage(days=31)
        self.local_time = time.time()
        self.local_due = self.local_time + 10
        providers = set(self.providers_cfg)
        if self.local_all:
            providers.update(r.provider for r in self.local_all)
        if self.selected_provider:
            providers.add(self.selected_provider)
        if self.active_pid:
            providers.add(self.active_pid)
        names = []
        for pid in sorted(providers):
            info = self.providers_cfg.get(pid) or {}
            names.append((pid, display_name(pid, info)))
        self.provider_list = names
        if self.local_all is not None:
            if self.selected_provider:
                self.local_rows = [r for r in self.local_all if r.provider == self.selected_provider]
            else:
                self.local_rows = []

    # --- Odczyt API dostawcy ---
    def request_snapshot(self, now):
        if self.demo or self.pending:
            if self.pending and not self.demo:
                self.rerun = True
            return
        pid = self.selected_provider
        info = dict(self.providers_cfg.get(pid) or {})
        if self.session_key[0] == pid and self.session_key[1]:
            info["api_key"] = self.session_key[1]
        self.pending = True
        generation, results = self.version, self.responses
        lang = self.cfg.language

        def read():
            try:
                summary, rows, err = fetch_provider_snapshot(pid, info, lang=lang)
            except Exception as exc:
                summary, rows, err = None, None, str(exc)[:120]
            results.put((generation, pid, summary, rows, err))

        threading.Thread(target=read, daemon=True, name="read-provider").start()

    def accept(self, now):
        while True:
            try:
                generation, pid, summary, rows, err = self.responses.get_nowait()
            except queue.Empty:
                break
            if generation != self.version or pid != self.selected_provider:
                continue
            self.pending = False
            self.error = err or ""
            self.due = now + (max(self.cfg.interval, 120) if err else self.cfg.interval)
            if self.rerun:
                self.rerun = False
                self.due = 0
            if summary is not None or rows is not None:
                if summary is not None:
                    self.snapshot = summary
                if rows is not None:
                    self.provider_rows = rows
                self.last_ok = now
            elif err:
                self.snapshot = None
                self.provider_rows = None
            else:
                self.last_ok = now
            self.desktop.next = 0

    # --- Pętla ---
    def current_rows(self):
        if self.provider_rows is not None:
            return self.provider_rows
        return self.local_rows

    def tick(self):
        if self.closed:
            return
        now = time.time()
        w = self.window
        w.tray_ok = self.cfg.tray and QSystemTrayIcon.isSystemTrayAvailable()
        if self._load_opencode():
            if self._select_provider():
                self.desktop.next = 0
        else:
            self._select_provider()
        self.accept(now)
        if not self.demo and now >= self.local_due:
            self._load_local()
            self.desktop.next = 0
        if not self.demo and now >= self.due:
            self.request_snapshot(now)

        if self.demo:
            rows, summary = sample_data(now, self.cfg.language)
            self.provider_rows = rows
            self.snapshot = summary
            self.last_ok = now
            self.local_time = now
            state = "DEMO"
        else:
            rows = self.current_rows()
            summary = self.snapshot or {}
            state = self._state(rows)
        rows_for_stats = rows if rows is not None else []
        stats = desk_stats(rows_for_stats, summary)
        if rows is None:
            stats["no_local_db"] = True

        lang = self.cfg.language
        color = (self.cfg.green if state == "ONLINE" else
                 self.cfg.yellow if state == "DEMO" else self.cfg.orange)
        state_text = state_label(lang, state)
        if w.badge.text() != state_text or not w.badge.styleSheet():
            w.badge.setText(state_text)
            w.badge.setStyleSheet(
                "font:bold 10px 'DejaVu Sans'; color:" + color +
                "; padding:5px 9px; background:#1D2A38; border-radius:9px"
            )
        w.update_clock(now)
        w.set_data(rows, stats, summary, self.provider_name, self.model_name)

        def stamp(t):
            return datetime.fromtimestamp(t).strftime("%H:%M:%S") if t else "—"

        w.note.setText(
            tr(lang, "note_usage") + (self.error or stamp(self.last_ok)) +
            tr(lang, "note_report") + (self.error if self.local_all is None and not self.demo else stamp(self.local_time))
        )
        self.tray.set_providers(self.provider_list, self.cfg.provider)
        self.tray.update(self.cfg, stats, state, self.last_ok, self.provider_name, self.model_name)
        self.desktop.update(stats, now, state, self.last_ok, self.provider_name, self.model_name)
        w.refresh.setEnabled(not self.pending)
        details = [self.desktop.label]
        if self.demo:
            details.append(tr(lang, "demo_offline"))
        else:
            details.append(tr(lang, "reset_report"))
        if not w.tray_ok:
            details.append(tr(lang, "no_tray"))
        w.sync.setText("    /    ".join(details))
        self._write_status(stats, state, summary, now)

    def _state(self, rows):
        if self.error:
            if self.snapshot is not None or rows:
                return "ONLINE"
            return "ERROR"
        if self.snapshot is not None or rows is not None:
            return "ONLINE"
        return "CONNECTING"

    def _write_status(self, stats, state, summary, now):
        payload = {
            "provider": self.selected_provider,
            "provider_name": self.provider_name,
            "model": self.model_name,
            "status": state,
            "balance": float(stats["balance"]) if stats.get("balance") is not None else None,
            "spend_limit": float(stats["spend_limit"]) if stats.get("spend_limit") is not None else None,
            "today_cost": float(stats.get("today")) if stats.get("use_cost") and stats.get("today") is not None else None,
            "month_cost": float(stats.get("month")) if stats.get("use_cost") and stats.get("month") is not None else None,
            "use_cost": bool(stats.get("use_cost")),
            "calls_today": int(stats.get("calls_today") or 0),
            "tokens_today": int(stats.get("tokens_today") or 0),
            "cache_today": int(stats.get("cache_today") or 0),
            "limits": stats.get("limits") or [],
            "updated": self.last_ok or now,
        }
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        if text == self.state_cache and now - self.last_written < 10:
            return
        self.state_cache = text
        self.last_written = now
        try:
            paths.atomic_write(self.root / "status.json", text.encode("utf-8"), mode=0o600)
        except OSError:
            pass

    def refresh(self):
        self.due = 0
        self.local_due = 0
        self.rerun = self.pending
        self.desktop.next = 0
        self.tick()

    def apply(self, raw):
        tmp = self.root / "check.ini"
        try:
            paths.atomic_write(tmp, raw.encode("utf-8"))
            cfg = __import__("gom.config", fromlist=["Settings"]).Settings.from_text(raw)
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
        self.due = 0
        self.desktop.next = 0
        self.tick()

    def set_opt(self, section, key, value):
        try:
            self.apply(edit_value(self.raw, section, key, value))
        except Exception as exc:
            QMessageBox.warning(self.window, tr(self.cfg.language, "settings"), str(exc)[:250])

    def set_provider(self, value):
        self.set_opt("monitor", "provider", value or "auto")

    def settings(self):
        if self.dialog:
            return
        self.dialog = True
        try:
            configure(self)
        finally:
            self.dialog = False

    def login(self):
        token, remember = key_dialog(self.window, self.cfg.language, self.selected_provider)
        if not token:
            return
        if remember:
            try:
                save_key(self.selected_provider, token)
                self.session_key = ("", "")
            except OSError as exc:
                QMessageBox.warning(self.window, tr(self.cfg.language, "keyring_title"), str(exc)[:200])
                self.session_key = (self.selected_provider, token)
        else:
            self.session_key = (self.selected_provider, token)
        self.reset_state()
        self.tick()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.timer.stop()
        self.tray.obj.hide()
        self.desktop.close()
        try:
            (self.root / "status.json").unlink(missing_ok=True)
        except OSError:
            pass

    def quit(self):
        self.qt.quit()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Go Meter • uniwersalny monitor OpenCode")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    parser.add_argument("--demo", action="store_true", help="Bez API, tylko przykładowe dane")
    parser.add_argument("--autostart", action="store_true", help="Ukryj okno po starcie, jeśli jest zasobnik")
    args = parser.parse_args(argv)
    os.umask(0o077)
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
    app = Monitor(qt, args, root)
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
