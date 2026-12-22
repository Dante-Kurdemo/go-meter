"""Zasobnik, okno ustawień, klucz API, autostart i prywatna instancja Conky."""
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon, QPixmap
from PyQt5.QtWidgets import (
    QActionGroup, QApplication, QCheckBox, QDialog, QLabel, QLineEdit, QMenu,
    QMessageBox, QPlainTextEdit, QSystemTrayIcon, QVBoxLayout,
)

from . import paths
from .format import clock, compact, number, price_short, usd
from .i18n import meter_names, state_label, tr
from .models import price_for
from .render import desk_image, png, tray_image
from .ui import button, label, row


def key_path(provider_id):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(provider_id or "default"))
    return Path(paths.KEYS_DIR) / safe


def save_key(provider_id, token):
    paths.prepare_private_dir(paths.KEYS_DIR)
    paths.atomic_write(key_path(provider_id), token.strip().encode("utf-8"), mode=0o600)
    return key_path(provider_id)


def forget_key(provider_id):
    removed = False
    for path in (key_path(provider_id), paths.KEY_FILE):
        if path.exists():
            path.unlink(missing_ok=True)
            removed = True
    return removed


def key_dialog(owner, lang="pl", provider_id=""):
    d = QDialog(owner)
    d.setWindowTitle(tr(lang, "key_title"))
    d.setMinimumWidth(440)
    layout = QVBoxLayout(d)
    layout.setContentsMargins(23, 21, 23, 21)
    layout.setSpacing(12)
    header = label(tr(lang, "key_header") + (f" · {provider_id}" if provider_id else ""))
    header.setObjectName("brand")
    layout.addWidget(header)
    blurb = label(tr(lang, "key_blurb"))
    blurb.setWordWrap(True)
    layout.addWidget(blurb)
    edit = QLineEdit()
    edit.setEchoMode(QLineEdit.Password)
    edit.setPlaceholderText(tr(lang, "key_placeholder"))
    layout.addWidget(edit)
    remember = QCheckBox(tr(lang, "key_remember"))
    remember.setChecked(True)
    layout.addWidget(remember)
    info = label(tr(lang, "key_session_only") if remember.isChecked() else tr(lang, "key_session_mode"), True)
    info.setWordWrap(True)
    layout.addWidget(info)
    foot = row(layout)
    foot.addStretch()
    foot.addWidget(button(tr(lang, "cancel"), d.reject))
    ok = button(tr(lang, "key_connect"), d.accept, True)
    ok.setDefault(True)
    ok.setEnabled(False)
    edit.textChanged.connect(lambda t: ok.setEnabled(paths.valid_token(t.strip())))
    foot.addWidget(ok)
    edit.setFocus()
    if not d.exec_():
        return "", False
    token = edit.text().strip()
    edit.clear()
    return token, remember.isChecked()


def desktop_exec_arg(value):
    """Bezpieczna wartość pola Exec wpisu .desktop (specyfikacja XDG)."""
    value = str(value).replace("%", "%%")
    for char in ("\\", '"', "`", "$"):
        value = value.replace(char, "\\" + char)
    return '"' + value + '"'


def startup(enable, autostart_path=None, meter_path=None):
    """Wpis XDG autostartu uruchamiany bez sekretów w polu Exec."""
    autostart_path = Path(autostart_path or paths.AUTOSTART)
    if not enable:
        autostart_path.unlink(missing_ok=True)
        return
    autostart_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    meter_path = Path(meter_path or (paths.APP_DIR / "meter.py"))
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Go Meter\n"
        f"Exec=/usr/bin/python3 -B {desktop_exec_arg(meter_path)} --autostart\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )
    paths.atomic_write(autostart_path, content.encode("utf-8"))


def configure(app):
    """Edytor czyta pełny plik, waliduje i dopiero wtedy zapisuje zmiany."""
    lang = getattr(app.cfg, "language", "pl")
    d = QDialog(app.window)
    d.setWindowTitle(tr(lang, "settings_title"))
    d.resize(710, 560)
    v = QVBoxLayout(d)
    v.setContentsMargins(18, 18, 18, 18)
    v.setSpacing(10)
    path_label = label(tr(lang, "demo_edits") if app.demo else str(paths.SETTINGS), True)
    path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    v.addWidget(path_label)
    editor = QPlainTextEdit()
    editor.setPlainText(app.raw)
    editor.setStyleSheet("font: 12px 'DejaVu Sans Mono';")
    v.addWidget(editor, 1)
    auto = QCheckBox(tr(lang, "autostart_check"))
    auto.setChecked(paths.AUTOSTART.exists() and not app.demo)
    auto.setEnabled(not app.demo)
    v.addWidget(auto)
    v.addWidget(label(tr(lang, "autostart_hint"), True))

    def save():
        try:
            app.apply(editor.toPlainText() + "\n")
            if not app.demo and auto.isChecked() != paths.AUTOSTART.exists():
                startup(auto.isChecked())
            d.accept()
        except Exception as exc:
            QMessageBox.warning(d, tr(lang, "warning_settings"), str(exc)[:300])

    def forget():
        if QMessageBox.question(
            d, tr(lang, "keyring_title"), tr(lang, "keyring_forget_q"),
        ) == QMessageBox.Yes:
            msg = tr(lang, "keyring_removed") if forget_key(app.selected_provider) else tr(lang, "keyring_not_found")
            QMessageBox.information(d, tr(lang, "keyring_title"), msg)

    buttons = row(v)
    buttons.addWidget(button(
        tr(lang, "defaults"),
        lambda: editor.setPlainText((paths.APP_DIR / "settings.ini").read_text(encoding="utf-8")),
    ))
    if not app.demo:
        buttons.addWidget(button(tr(lang, "change_key"), lambda: (d.reject(), app.login())))
        buttons.addWidget(button(tr(lang, "remove_key"), forget))
    buttons.addStretch()
    buttons.addWidget(button(tr(lang, "cancel"), d.reject))
    buttons.addWidget(button(tr(lang, "apply"), save, True))
    d.exec_()


def _limit_lines(cfg, stats, lang, now):
    names = meter_names(lang)
    lines = []
    for item in (stats or {}).get("limits") or []:
        title = names.get(item.get("key"), item.get("key"))
        reset = float(item.get("reset") or 0)
        used = item.get("used")
        if reset and reset <= now:
            lines.append(f"{title}   —")
            continue
        when = datetime.fromtimestamp(reset).strftime("%d.%m %H:%M") if reset else "—"
        left = clock(reset - now) if reset > now else "—"
        lines.append(f"{title}   {used}%   ·   {left}   ·   {when}")
    return lines


def _spend_text(stats, lang):
    if not stats:
        return "—"
    if stats.get("use_cost"):
        today = "$" + usd(stats.get("today"), lang=lang)
        week = "$" + usd(stats.get("week"), 2, lang)
        month = "$" + usd(stats.get("month"), 2, lang)
    else:
        today = compact(int(stats.get("tokens_today") or 0), lang)
        week = compact(int(stats.get("tokens_week") or 0), lang)
        month = compact(int(stats.get("tokens_month") or 0), lang)
    return (
        f"{tr(lang, 'today_word')} {today}"
        f"   ·   {tr(lang, 'days_7_lower')} {week}"
        f"   ·   {tr(lang, 'days_30_lower')} {month}"
    )


def tooltip(cfg, stats, state, stamp, provider_name="", model_name=""):
    """Zwykły tekst, bo część paneli X11 nie interpretuje HTML."""
    lang = getattr(cfg, "language", "pl")
    stats = stats if isinstance(stats, dict) else {}
    lines = [f"{tr(lang, 'tooltip_title')} · {state_label(lang, state)}"]
    if provider_name:
        lines.append(f"{tr(lang, 'tooltip_provider')}   {provider_name}")
    if model_name:
        lines.append(f"{tr(lang, 'tooltip_model')}   {model_name}")
    balance = stats.get("balance")
    lines.append(
        tr(lang, "tooltip_balance") + "   ·   "
        + ("$" + usd(balance, 2, lang) if balance is not None else "—")
    )
    lines.append(tr(lang, "tooltip_spend") + "   ·   " + _spend_text(stats, lang))
    limits = _limit_lines(cfg, stats, lang, stamp)
    if limits:
        lines.append(tr(lang, "tooltip_limits"))
        lines.extend(limits)
    prices = stats.get("prices") or {}
    model_names = list(stats.get("models") or {})
    priced = [(name, price_for(prices, name)) for name in model_names]
    priced = [(name, entry) for name, entry in priced if entry]
    if priced:
        lines.append(tr(lang, "tooltip_prices"))
        for name, entry in priced[:3]:
            suffix = " *" if entry.get("peak") else ""
            lines.append(
                f"{name}   in {price_short(entry.get('input'), lang)}"
                f" · out {price_short(entry.get('output'), lang)} / 1M{suffix}"
            )
    lines.append(tr(
        lang, "tooltip_today_utc",
        calls=number(stats.get("calls_today") or 0, lang),
        tokens=compact(stats.get("tokens_today") or 0, lang),
        cache=compact(stats.get("cache_today") or 0, lang),
    ))
    if stamp:
        lines.append(f"{tr(lang, 'tooltip_read')}   " + datetime.fromtimestamp(stamp).strftime("%H:%M:%S"))
    return "\n".join(lines)


def tray_badge(cfg, stats):
    """Krótki napis i kolor ikony zasobnika."""
    lang = getattr(cfg, "language", "pl")
    if not stats:
        return "—", cfg.secondary
    balance = stats.get("balance")
    if balance is not None:
        digits = 2 if balance < 100 else 0
        return "$" + usd(balance, digits, lang), cfg.yellow
    if stats.get("use_cost"):
        return "$" + usd(stats.get("today"), 2, lang), cfg.green
    return compact(int(stats.get("tokens_today") or 0), lang), cfg.green


class Tray:
    def __init__(self, app):
        self.app = app
        self.obj = QSystemTrayIcon(app.window)
        self.obj.activated.connect(self.click)
        self.obj.messageClicked.connect(app.window.bring)
        self.menu = QMenu(app.window)
        self.show_action = self.menu.addAction("", app.window.bring)
        self.refresh_action = self.menu.addAction("", app.refresh)
        self.provider_menu = self.menu.addMenu("")
        self.provider_group = QActionGroup(self.provider_menu)
        self.provider_actions = {}
        self.provider_sig = None
        self.language_menu = self.menu.addMenu("")
        self.lang_group = QActionGroup(self.language_menu)
        self.lang_actions = {}
        for code in ("pl", "en"):
            action = self.language_menu.addAction(code.upper())
            action.setCheckable(True)
            action.setData(code)
            self.lang_actions[code] = action
            self.lang_group.addAction(action)
        self.lang_group.triggered.connect(lambda act: app.set_opt("monitor", "language", act.data()))
        self.main_screen_action = self.menu.addAction("")
        self.main_screen_action.setCheckable(True)
        self.main_screen_action.triggered.connect(
            lambda checked: app.set_opt("desktop", "show_only_main_screen", "yes" if checked else "no")
        )
        self.settings_action = self.menu.addAction("", app.settings)
        self.menu.addSeparator()
        self.quit_action = self.menu.addAction("", app.quit)
        self.obj.setContextMenu(self.menu)
        self.icon_key = None
        self.retranslate(app.cfg)

    def set_providers(self, providers, current):
        """providers: lista (id, nazwa). current: 'auto' albo ID dostawcy."""
        sig = (tuple(providers), current)
        if sig == self.provider_sig:
            return
        self.provider_sig = sig
        self.provider_menu.clear()
        self.provider_actions = {}
        for act in list(self.provider_group.actions()):
            self.provider_group.removeAction(act)
        lang = getattr(self.app.cfg, "language", "pl")
        for pid, name in [("auto", tr(lang, "tray_auto"))] + list(providers):
            action = self.provider_menu.addAction(name if pid == "auto" else f"{name} ({pid})")
            action.setCheckable(True)
            action.setData(pid)
            action.setChecked(pid == (current or "auto"))
            self.provider_group.addAction(action)
            self.provider_actions[pid] = action
        self.provider_group.triggered.connect(lambda act: self.app.set_provider(act.data()))

    def retranslate(self, cfg):
        lang = getattr(cfg, "language", "pl")
        self.provider_sig = None
        self.show_action.setText(tr(lang, "tray_show"))
        self.refresh_action.setText(tr(lang, "refresh"))
        self.provider_menu.setTitle(tr(lang, "tray_provider_menu"))
        self.language_menu.setTitle(tr(lang, "tray_language"))
        for code, action in self.lang_actions.items():
            action.setChecked(code == lang)
        self.main_screen_action.setText(tr(lang, "tray_only_main_screen"))
        self.main_screen_action.setChecked(bool(getattr(cfg, "show_only_main_screen", True)))
        self.settings_action.setText(tr(lang, "settings"))
        self.quit_action.setText(tr(lang, "tray_quit"))

    def click(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.app.window.bring()
        elif reason == QSystemTrayIcon.MiddleClick:
            self.app.refresh()

    def update(self, cfg, stats, state, stamp, provider_name="", model_name=""):
        if not cfg.tray:
            self.obj.hide()
            return
        label_txt, color = tray_badge(cfg, stats) if state in ("ONLINE", "DEMO") else ("—", cfg.secondary)
        key = (label_txt, color, cfg.tile)
        if self.icon_key != key:
            icon = QIcon()
            for px in (16, 20, 22, 24, 32, 48, 64, 96):
                icon.addPixmap(QPixmap.fromImage(tray_image(cfg, label_txt, color, px)))
            self.obj.setIcon(icon)
            self.icon_key = key
        self.obj.setToolTip(tooltip(cfg, stats, state, stamp, provider_name, model_name))
        if not self.obj.isVisible():
            self.obj.show()

    def warn(self, message):
        if self.obj.isVisible() and self.obj.supportsMessages():
            self.obj.showMessage("Go Meter", message, QSystemTrayIcon.Warning, 6500)


def conky_text(cfg, w, h, template_path=None):
    """Wstaw zweryfikowane wartości INI do szablonu Lua Conky."""
    template_path = Path(template_path or paths.APP_DIR / "conky.conf.in")
    text = template_path.read_text(encoding="utf-8")
    fields = {
        "INTERVAL": cfg.repaint,
        "KIND": cfg.kind,
        "TRANSPARENT": str(cfg.transparent).lower(),
        "ALPHA": 0 if cfg.transparent else 255,
        "BG": cfg.background[1:],
        "CORNER": cfg.corner,
        "X": cfg.x,
        "Y": cfg.y,
        "WIDTH": w,
        "HEIGHT": h,
        "HINTS": (
            "undecorated,below,skip_taskbar,skip_pager"
            if getattr(cfg, "show_only_main_screen", True)
            else "undecorated,below,sticky,skip_taskbar,skip_pager"
        ),
        "XINERAMA": (
            "xinerama_head = 0," if getattr(cfg, "show_only_main_screen", True) else ""
        ),
    }

    def replace(match):
        key = match.group(1)
        if key not in fields:
            raise ValueError(tr(getattr(cfg, "language", "pl"), "unknown_conky") + key)
        return str(fields[key])

    return re.sub(r"@([A-Z_]+)@", replace, text)


class FloatCard(QLabel):
    """Zapasowy panel Qt na systemach bez Conky. Można go przeciągać myszą."""

    def __init__(self, show_details, lang="pl"):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnBottomHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        self.details = show_details
        self.setToolTip(tr(lang, "float_tip"))
        self.origin = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.origin = event.globalPos() - self.pos()
            if self.windowHandle() and hasattr(self.windowHandle(), "startSystemMove"):
                if self.windowHandle().startSystemMove():
                    self.origin = None

    def mouseMoveEvent(self, event):
        if self.origin is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self.origin)

    def mouseDoubleClickEvent(self, event):
        self.details()


class Desktop:
    def __init__(self, cfg, show_details, runtime):
        self.cfg = cfg
        self.launch = show_details
        self.process = None
        self.card = None
        self.next = 0
        self.label = tr(getattr(cfg, "language", "pl"), "desktop_off")
        self.folder = Path(runtime)
        self.path = self.folder / "go.png"
        self.conf = self.folder / "go.conf"
        self.exe = shutil.which("conky")
        self.use_conky = cfg.mode in ("auto", "conky") and bool(self.exe) and bool(os.getenv("DISPLAY"))
        if cfg.mode == "auto" and os.getenv("XDG_SESSION_TYPE") == "wayland":
            self.use_conky = False
        if self.use_conky:
            try:
                details = subprocess.check_output(
                    [self.exe, "-v"], stderr=subprocess.STDOUT, timeout=3
                )
                self.use_conky = b"imlib" in details.lower()
            except (OSError, subprocess.SubprocessError):
                self.use_conky = False

    def update(self, stats, now, state, stamp, provider_name="", model_name=""):
        if self.cfg.mode == "off" or now < self.next:
            return
        cfg = self.cfg
        self.next = int(now) + cfg.repaint
        image = desk_image(cfg, stats, now, state, stamp, provider_name, model_name)
        if self.process is not None and self.process.poll() is not None:
            self.process = None
            self.use_conky = False
        if self.use_conky:
            try:
                paths.atomic_write(self.path, png(image))
                if self.process is None:
                    paths.atomic_write(
                        self.conf, conky_text(cfg, image.width(), image.height()).encode("utf-8")
                    )
                    env = dict(os.environ)
                    env["GO_METER_PNG"] = str(self.path)
                    env.pop("OPENCODE_API_KEY", None)
                    env.pop("GETVIBE_API_KEY", None)
                    self.process = subprocess.Popen(
                        [self.exe, "-c", str(self.conf)], env=env,
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    if getattr(cfg, "show_only_main_screen", True):
                        try:
                            subprocess.Popen(
                                ["sh", "-c",
                                 "for i in 1 2 3 4 5 6; do wmctrl -r 'Go Meter' -t 0 "
                                 "2>/dev/null && exit 0; sleep 0.2; done"],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                            )
                        except OSError:
                            pass
                self.label = "Conky"
                return
            except OSError:
                self.close()
                self.use_conky = False
        if self.card is None:
            self.card = FloatCard(self.launch, getattr(cfg, "language", "pl"))
            screen = QApplication.primaryScreen()
            area = screen.availableGeometry() if screen else None
            self.card.setFixedSize(image.width(), image.height())
            if area:
                x = (area.width() - image.width() - cfg.x if cfg.corner.endswith("right") else cfg.x)
                y = (area.height() - image.height() - cfg.y if cfg.corner.startswith("bottom") else cfg.y)
                x = area.x() + max(0, x)
                y = area.y() + max(0, y)
            else:
                x = y = 0
            self.card.move(x, y)
            self.card.show()
        self.card.setPixmap(QPixmap.fromImage(image))
        lang = getattr(cfg, "language", "pl")
        self.label = tr(lang, "panel_qt") if cfg.mode == "window" else tr(lang, "panel_qt_fallback")

    def close(self):
        if self.card is not None:
            self.card.close()
            self.card.deleteLater()
            self.card = None
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.process = None
        self.path.unlink(missing_ok=True)
        self.conf.unlink(missing_ok=True)
