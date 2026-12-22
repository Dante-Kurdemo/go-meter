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
from .api import fetch_provider_snapshot, safe_error
from .config import Settings, SettingsError, edit_value, load_config, system_language
from .constants import APP_NAME, VERSION
from .desktop import Desktop, Tray, configure, key_dialog, save_key
from .i18n import state_label, tr
from .models import Usage, desk_stats, today
from .ui import Dashboard, theme


def display_name(provider_id, info=None):
    name = (info or {}).get("name")
    if name and name != provider_id:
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
    """Sample data lives only in memory, without HTTP or writes."""
    rows = []
    names = ["gpt-5.2", "deepseek-v4.1", "claude-sonnet-4.6"]
    ref = today()
    prices = {
        "gpt-5.2": {
            "input": Decimal("1.25"), "output": Decimal("10.00"), "cache_read": Decimal("0.125"),
            "currency": "USD", "unit": "1M", "source": "demo",
        },
        "deepseek-v4.1": {
            "input": Decimal("0.28"), "output": Decimal("0.42"), "cache_read": Decimal("0.028"),
            "currency": "USD", "unit": "1M", "source": "demo",
        },
        "claude-sonnet-4.6": {
            "input": Decimal("3.00"), "output": Decimal("15.00"), "cache_read": Decimal("0.30"),
            "currency": "USD", "unit": "1M", "source": "demo",
        },
    }
    per_call = {
        "gpt-5.2": (10000, 2000, 12000),
        "deepseek-v4.1": (15000, 1500, 18000),
        "claude-sonnet-4.6": (8000, 2500, 10000),
    }
    base_calls = [72, 36, 20]
    for i in range(30):
        factor = 0.45 + 0.55 * (29 - i) / 29
        for j, model in enumerate(names):
            calls = max(1, round(base_calls[j] * factor))
            tin, tout, cached = per_call[model]
            tin *= calls
            tout *= calls
            cached *= calls
            rate = prices[model]
            usd = (rate["input"] * tin + rate["output"] * tout + rate["cache_read"] * cached) / 1_000_000
            rows.append(Usage(
                ref - timedelta(days=i), "getvibe", model, calls,
                tin, tout, cached, 0, 90 * calls, usd,
            ))
    summary = {
        "balance": Decimal("42.50"),
        "account_balance": Decimal("42.50"),
        "balance_kind": "account",
        "allowance": False,
        "key_allowance": True,
        "key_remaining": Decimal("37.50"),
        "spend_limit": Decimal("50.00"),
        "today_cost": sum((r.usd for r in rows if r.day == ref), Decimal(0)),
        "month_cost": sum((r.usd for r in rows if r.day.month == ref.month), Decimal(0)),
        "currency": "USD",
        "source": "demo",
        "prices": prices,
        "prices_source": "demo",
    }
    return rows, summary


class Monitor:
    """GUI działa w wątku Qt; odczyt API dostawcy i lokalnej bazy ma osobny wątek."""

    def __init__(self, qt, args, root):
        self.qt = qt
        self.demo = args.demo
        self.local_only = getattr(args, "local_only", False)
        self.root = root

        def warn(msg):
            QMessageBox.warning(None, "Go Meter", tr(system_language(), "bad_settings") + msg)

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
        self.local_responses = queue.SimpleQueue()
        self.local_pending = False
        self.local_issue = ""
        self.local_time = 0
        self.local_due = 0
        self.last_written = 0
        self.state_cache = None
        self.session_keys = {}
        self._config_sig = None
        self.reset_state()
        if self.demo:
            self.active_pid = "getvibe"
            self.active_model = "gpt-5.2"
            self.providers_cfg = {"getvibe": {"name": "GetVibeAPI"}}
        self.window.tray_ok = self.cfg.tray and QSystemTrayIcon.isSystemTrayAvailable()
        self.tick()
        if self.demo or (self.cfg.show and not args.autostart) or not self.window.tray_ok:
            self.window.show()
        self.timer.start(1000)
        qt.aboutToQuit.connect(self.close)

    # --- OpenCode i wybór dostawcy ---
    def _config_mtime(self):
        try:
            path = opencode.config_path()
            st = path.stat()
            return (path, st.st_ino, st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _load_opencode(self, force=False):
        sig = self._config_mtime()
        if not force and sig == self._config_sig:
            return False
        self._config_sig = sig
        cfg = opencode.load_config()
        previous = self.providers_cfg
        # File and environment key references are resolved by the API worker
        # only for an allowed request, never while populating the menu.
        self.providers_cfg = opencode.providers(cfg, resolve_keys=False)
        for pid in list(self.session_keys):
            if previous.get(pid, {}).get("base_url") != self.providers_cfg.get(pid, {}).get("base_url"):
                del self.session_keys[pid]
        if previous.get(self.selected_provider) != self.providers_cfg.get(self.selected_provider):
            self.reset_state()
        self.active_pid, self.active_model, _ = opencode.active_model(cfg)
        return True

    def auto_provider(self):
        if self.active_pid:
            return self.active_pid
        if self.local_all:
            return self.local_all[-1].provider
        if self.local_pending and self.local_all is None and not self.local_issue:
            return ""
        return next(iter(self.providers_cfg), "")

    def _select_provider(self):
        wanted = self.cfg.provider if self.cfg.provider != "auto" else self.auto_provider()
        if self.demo:
            wanted = self.active_pid
        if wanted != self.selected_provider:
            self.selected_provider = wanted
            self.reset_state()
        self.provider_name = display_name(wanted, self.providers_cfg.get(wanted))
        self.model_name = self.active_model if wanted == self.active_pid else ""

    def _update_local_rows(self):
        pid = self.selected_provider
        self.local_rows = (None if self.local_all is None else
                           [r for r in self.local_all if r.provider == pid])
        providers = set(self.providers_cfg)
        providers.update(r.provider for r in self.local_all or [])
        providers.update(p for p in (pid, self.active_pid) if p)
        self.provider_list = [(p, display_name(p, self.providers_cfg.get(p))) for p in sorted(providers)]

    def reset_state(self):
        self.version += 1
        self.pending = False
        self.rerun = False
        self.provider_rows = None
        self.snapshot = None
        self.error = ""
        self.due = 0
        self.last_ok = 0
        self.desktop.next = 0
        self._update_local_rows()

    def _poll_local(self, now):
        """One SQLite reader at a time. Only the GUI thread updates the selection."""
        if self.local_pending:
            try:
                rows, issue = self.local_responses.get_nowait()
            except queue.Empty:
                return
            self.local_pending = False
            self.local_all = rows
            self.local_issue = issue
            self.local_time = now if rows is not None else 0
            self.local_due = now + 10
            self.desktop.next = 0
            self._update_local_rows()
        if now < self.local_due:
            return

        results = self.local_responses
        self.local_pending = True

        def read():
            try:
                rows = opencode.local_usage(days=30)
                issue = "" if rows is not None else (
                    "db_unreadable" if paths.OPENCODE_DB.expanduser().is_file() else "no_local_db")
            except Exception:
                rows, issue = None, "db_unreadable"
            results.put((rows, issue))

        threading.Thread(target=read, daemon=True, name="read-opencode").start()

    # --- Odczyt API dostawcy ---
    def request_snapshot(self, now):
        pid = self.selected_provider
        network = self.cfg.network
        if self.demo or self.local_only or self.pending or not pid or network == "off":
            return
        info = dict(self.providers_cfg.get(pid) or {})
        if pid in self.session_keys:
            info["session_key"] = self.session_keys[pid]
        self.pending = True
        generation, results = self.version, self.responses
        lang = self.cfg.language

        def read():
            try:
                summary, rows, err = fetch_provider_snapshot(pid, info, lang=lang, network=network)
            except Exception as exc:
                summary, rows, err = None, None, safe_error(exc, lang=lang)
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
            # A partial response replaces the whole snapshot. Never join a new
            # balance with stale activity (or a new report with an old balance).
            self.snapshot = summary
            self.provider_rows = rows
            self.last_ok = now if summary is not None or rows is not None else 0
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
        try:
            (self.root / "show").unlink()
        except OSError:
            pass
        else:
            w.bring()
        if not self.demo:
            if self._load_opencode():
                self._update_local_rows()
            self._poll_local(now)
        self._select_provider()
        self.accept(now)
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
        stats = desk_stats(rows, summary)
        lang = self.cfg.language
        if rows is None:
            stats["db_message"] = tr(lang, self.local_issue or "db_loading")
        stats["error"] = self.error
        if self.demo:
            source = "demo"
        elif self.provider_rows is not None:
            source = "api"
        elif self.local_rows is not None:
            source = "local"
        else:
            source = ""
        stats["usage_source"] = source
        stamp_read = self.local_time if source == "local" else self.last_ok
        if self.error:
            err_txt = self.error
            if err_txt == tr(lang, "err_nokey") or err_txt.startswith("401"):
                stats["hint"] = tr(lang, "hint_key")
        color = (self.cfg.green if state in ("ONLINE", "LOCAL") else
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

        notes = []
        if source:
            notes.append(tr(lang, "tooltip_source_" + source) + "   " + stamp(stamp_read))
        else:
            notes.append(stats["db_message"])
        if self.error:
            notes.append("API   " + self.error)
            if stats.get("hint"):
                notes.append(stats["hint"])
        elif self.last_ok and source != "api" and not self.demo:
            notes.append(tr(lang, "api_read") + "   " + stamp(self.last_ok))
        if stats.get("partial"):
            notes.append(tr(lang, "note_partial"))
        w.note.setText("   •   ".join(notes))
        self.tray.set_providers(self.provider_list, self.cfg.provider)
        self.tray.update(self.cfg, stats, state, stamp_read, self.provider_name, self.model_name)
        self.desktop.update(stats, now, state, stamp_read, self.provider_name, self.model_name)
        w.refresh.setEnabled(not self.pending)
        details = [self.desktop.label]
        if self.demo:
            details.append(tr(lang, "demo_offline"))
        else:
            details.append(tr(lang, "reset_report"))
            if self.local_only or self.cfg.network == "off":
                details.append(tr(lang, "network_off"))
        if not w.tray_ok:
            details.append(tr(lang, "no_tray"))
        w.sync.setText("    /    ".join(details))
        self._write_status(stats, state, summary, now)

    def _state(self, rows):
        if self.provider_rows is not None or self.snapshot is not None:
            # Częściowe pokrycie lub błąd odczytu są opisane w stopce/dymku,
            # a nie jako mylący główny status zamiast ONLINE.
            return "ONLINE"
        if rows is not None:
            return "LOCAL"
        if self.pending or not self.local_issue:
            return "CONNECTING"
        return "ERROR"

    def _write_status(self, stats, state, summary, now):
        known = stats["rows_known"]
        source = stats["usage_source"]
        payload = {
            "usage_source": source or None,
            "partial": bool(stats.get("partial")),
            "rows_known": known,
            "provider": self.selected_provider,
            "provider_name": self.provider_name,
            "model": self.model_name,
            "status": state,
            "balance": float(stats["balance"]) if stats.get("balance") is not None else None,
            "account_balance": float(stats["account_balance"]) if stats.get("account_balance") is not None else None,
            "key_remaining": float(stats["key_remaining"]) if stats.get("key_remaining") is not None else None,
            "key_allowance": bool(stats.get("key_allowance", stats.get("allowance", False))),
            "allowance": bool(stats.get("allowance", False)),
            "balance_kind": str(stats.get("balance_kind") or "account"),
            "spend_limit": float(stats["spend_limit"]) if stats.get("spend_limit") is not None else None,
            "today_cost": float(stats.get("today")) if stats.get("use_cost") and stats.get("today") is not None else None,
            "month_cost": float(stats.get("month")) if stats.get("use_cost") and stats.get("month") is not None else None,
            "use_cost": bool(stats.get("use_cost")),
            "calls_today": stats["calls_today"] if known else None,
            "tokens_today": stats["tokens_today"] if known else None,
            "cache_today": stats["cache_today"] if known else None,
            "limits": stats.get("limits") or [],
            "updated": (self.local_time if source == "local" else self.last_ok) or None,
            "api_updated": self.last_ok if self.last_ok and not self.demo else None,
        }
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        if text == self.state_cache and now - self.last_written < 10:
            return
        try:
            paths.atomic_write(self.root / "status.json", text.encode("utf-8"), mode=0o600)
            self.state_cache = text
            self.last_written = now
        except OSError:
            pass

    def refresh(self):
        self.due = 0
        self.local_due = 0
        self.rerun = self.pending
        self.desktop.next = 0
        self.tick()

    def apply(self, raw):
        cfg = Settings.from_text(raw)
        if not self.demo:
            paths.atomic_write(paths.SETTINGS, raw.encode("utf-8"))
        self.raw, self.cfg = raw, cfg
        w = self.window
        self.desktop.close()
        self.desktop = Desktop(cfg, w.bring, self.root)
        prior = w.cfg
        w.cfg = cfg
        w.badge.setStyleSheet("")
        if prior.network != cfg.network or prior.language != cfg.language:
            self.reset_state()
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

    def login(self, pid=None, parent=None):
        pid = pid or self.selected_provider
        if not pid:
            return
        base = self.providers_cfg.get(pid, {}).get("base_url")
        token, remember = key_dialog(parent or self.window, self.cfg.language, pid)
        if not token:
            return
        if base != self.providers_cfg.get(pid, {}).get("base_url"):
            QMessageBox.warning(parent or self.window, tr(self.cfg.language, "keyring_title"),
                                tr(self.cfg.language, "key_origin_changed"))
            return
        if remember:
            try:
                save_key(pid, token)
                self.session_keys.pop(pid, None)
            except (OSError, ValueError):
                QMessageBox.warning(self.window, tr(self.cfg.language, "keyring_title"),
                                    tr(self.cfg.language, "keyring_save_failed"))
                self.session_keys[pid] = token
        else:
            self.session_keys[pid] = token
        if pid == self.selected_provider:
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
    parser = argparse.ArgumentParser(prog="go-meter", description="Go Meter • OpenCode usage monitor")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    parser.add_argument("--demo", action="store_true", help="Use sample data without reading OpenCode or contacting providers")
    parser.add_argument("--local-only", action="store_true", help="Disable all provider and price requests for this run")
    parser.add_argument("--autostart", action="store_true", help="Start hidden when a system tray is available")
    args = parser.parse_args(argv)
    os.umask(0o077)
    if not os.getenv("DISPLAY") and not os.getenv("WAYLAND_DISPLAY") and not os.getenv("QT_QPA_PLATFORM"):
        sys.exit("Run Go Meter in a Linux desktop session.")
    if sys.platform == "linux" and os.geteuid() == 0:
        sys.exit("Run Go Meter without sudo.")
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
        sys.exit("Expected a private runtime directory: " + str(root))
    lock = QLockFile(str(root / "lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        (root / "show").touch()
        return 0
    try:
        app = Monitor(qt, args, root)
    except (OSError, SettingsError) as exc:
        lock.unlock()
        sys.exit(f"Go Meter: {exc}")
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: qt.quit())
    try:
        return qt.exec_()
    finally:
        app.close()
        lock.unlock()


if __name__ == "__main__":
    sys.exit(main())
