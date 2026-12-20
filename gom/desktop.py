"""Zasobnik, okno ustawień, klucz API, autostart i prywatna instancja Conky."""
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from PyQt5.QtCore import QUrl, Qt
from PyQt5.QtGui import QDesktopServices, QIcon, QPixmap
from PyQt5.QtWidgets import (
    QActionGroup, QApplication, QCheckBox, QDialog, QLabel, QLineEdit, QMenu,
    QMessageBox, QPlainTextEdit, QSystemTrayIcon, QVBoxLayout,
)

from . import paths
from .constants import NAMES
from .format import number, usd
from .models import selected
from .render import countdown, desk_image, png, tray_image
from .ui import METER_MODES, button, label, row


def vault(command, token=""):
    """Systemowy pęk kluczy przez secret-tool; sekret nigdy nie trafia do argv."""
    if command not in ("store", "lookup", "clear"):
        return ""
    exe = shutil.which("secret-tool")
    if not exe:
        return ""
    args = [exe, command]
    if command == "store":
        args += ["--label=Go Meter · OpenCode"]
    args += ["application", "go-meter", "service", "opencode.ai"]
    try:
        proc = subprocess.run(
            args,
            input=token.encode("utf-8") if command == "store" else None,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=20,
            check=True,
        )
        if command == "lookup":
            return proc.stdout.decode("utf-8").strip()
        return "ok"
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""


def key_dialog(owner):
    d = QDialog(owner)
    d.setWindowTitle("Go Meter  ·  Dostęp do OpenCode")
    d.setMinimumWidth(440)
    layout = QVBoxLayout(d)
    layout.setContentsMargins(23, 21, 23, 21)
    layout.setSpacing(12)
    header = label("Połącz z OpenCode Go")
    header.setObjectName("brand")
    layout.addWidget(header)
    blurb = label(
        "Użyj klucza abonenta lub konta serwisowego w tym samym workspace. "
        "Do raportu kont wymagane jest uprawnienie Usage → Read. Monitor nie wywołuje modeli."
    )
    blurb.setWordWrap(True)
    layout.addWidget(blurb)
    edit = QLineEdit()
    edit.setEchoMode(QLineEdit.Password)
    edit.setPlaceholderText("Wklej klucz API na tym komputerze")
    layout.addWidget(edit)
    remember = QCheckBox("Zapamiętaj w systemowym pęku kluczy")
    remember.setEnabled(bool(shutil.which("secret-tool")))
    layout.addWidget(remember)
    info = label(
        "Bez tej opcji klucz będzie użyty tylko w tej sesji." if remember.isEnabled()
        else "Tryb sesji. Zapis wymaga libsecret-tools i systemowego pęku kluczy.", True
    )
    layout.addWidget(info)
    foot = row(layout)
    foot.addWidget(button(
        "OpenCode Console",
        lambda: QDesktopServices.openUrl(QUrl("https://opencode.ai/console")),
    ))
    foot.addStretch()
    foot.addWidget(button("Anuluj", d.reject))
    ok = button("Połącz", d.accept, True)
    ok.setDefault(True)
    ok.setEnabled(False)
    edit.textChanged.connect(
        lambda t: ok.setEnabled(paths.valid_token(t.strip()))
    )
    foot.addWidget(ok)
    edit.setFocus()
    if not d.exec_():
        return ""
    token = edit.text().strip()
    if remember.isChecked() and not vault("store", token):
        QMessageBox.warning(owner, "Pęk kluczy",
                            "Nie udało się zapisać. Klucz będzie użyty tylko w tej sesji.")
    edit.clear()
    return token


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
    d = QDialog(app.window)
    d.setWindowTitle("Go Meter  ·  Ustawienia")
    d.resize(710, 560)
    v = QVBoxLayout(d)
    v.setContentsMargins(18, 18, 18, 18)
    v.setSpacing(10)
    path_label = label(
        "Tryb demo • zmiany tylko do zamknięcia" if app.demo else str(paths.SETTINGS), True
    )
    path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    v.addWidget(path_label)
    editor = QPlainTextEdit()
    editor.setPlainText(app.raw)
    editor.setStyleSheet("font: 12px 'DejaVu Sans Mono';")
    v.addWidget(editor, 1)
    auto = QCheckBox("Uruchamiaj po zalogowaniu do systemu")
    auto.setChecked(paths.AUTOSTART.exists() and not app.demo)
    auto.setEnabled(not app.demo)
    v.addWidget(auto)
    v.addWidget(label("Autostart wymaga zapamiętanego klucza, pliku api-key 0600 lub zmiennej OPENCODE_API_KEY.", True))

    def save():
        try:
            app.apply(editor.toPlainText() + "\n")
            if not app.demo and auto.isChecked() != paths.AUTOSTART.exists():
                startup(auto.isChecked())
            d.accept()
        except Exception as exc:
            QMessageBox.warning(d, "Sprawdź ustawienia", str(exc)[:300])

    def forget():
        if QMessageBox.question(
            d, "Klucz",
            "Usunąć zapis Go Meter z systemowego pęku kluczy? Bieżąca sesja pozostanie aktywna.",
        ) == QMessageBox.Yes:
            msg = "Usunięto zapis." if vault("clear") else "Nie znaleziono zapisu albo pęk jest niedostępny."
            QMessageBox.information(d, "Pęk kluczy", msg)

    buttons = row(v)
    buttons.addWidget(button(
        "Domyślne",
        lambda: editor.setPlainText((paths.APP_DIR / "settings.ini").read_text(encoding="utf-8")),
    ))
    if not app.demo:
        buttons.addWidget(button("Zmień klucz", lambda: (d.reject(), app.login())))
        buttons.addWidget(button("Usuń zapis klucza", forget))
    buttons.addStretch()
    buttons.addWidget(button("Anuluj", d.reject))
    buttons.addWidget(button("Zastosuj", save, True))
    d.exec_()


def tooltip(cfg, meters, now, stats, state, stamp):
    """Zwykły tekst, bo część paneli X11 nie interpretuje HTML."""
    lines = ["Zużycie Go · " + state + " · " + METER_MODES[cfg.meter]]
    for k, title in NAMES.items():
        m = meters.get(k)
        if not m or m.reset <= now:
            lines.append(title + "   —")
            continue
        dt = datetime.fromtimestamp(m.reset).strftime("%d.%m %H:%M")
        lines.append(f"{title}   {m.used}%   ·   za {countdown(m, now)}   ·   {dt}")
    if stats:
        balance = stats.get("balance")
        available = balance.get("available") if isinstance(balance, dict) else None
        if available is None and isinstance(balance, dict):
            available = balance.get("balance")
        lines.append(
            "Stan hajsu (saldo)   ·   "
            + ("$" + usd(available, 2) if available is not None else "—")
        )
        actual = stats.get("actual")
        if actual:
            spend_line = (
                f"Z konta ponad limit Go   ·   dziś ${usd(actual.get('today'))}"
                f"   ·   7 dni ${usd(actual.get('week'), 2)}   ·   30 dni ${usd(actual.get('month'), 2)}"
            )
        else:
            spend_line = "Z konta ponad limit Go   ·   dziś —   ·   7 dni —   ·   30 dni —"
        lines.append(spend_line)
        lines.append(
            f"Dziś UTC   ·   API {number(stats['api'])}   ·   osobiste {number(stats['member'])}"
        )
    if stamp:
        lines.append("Odczyt Go   " + datetime.fromtimestamp(stamp).strftime("%H:%M:%S"))
    return "\n".join(lines)


class Tray:
    def __init__(self, app):
        self.app = app
        self.obj = QSystemTrayIcon(app.window)
        self.obj.activated.connect(self.click)
        self.obj.messageClicked.connect(app.window.bring)
        self.menu = QMenu(app.window)
        self.menu.addAction("Pokaż widżet", app.window.bring)
        self.menu.addAction("Odśwież", app.refresh)
        sub = self.menu.addMenu("Procent przy zegarku")
        self.opts = QActionGroup(sub)
        for k, title in METER_MODES.items():
            action = sub.addAction(title)
            action.setCheckable(True)
            action.setData(k)
            self.opts.addAction(action)
        self.opts.triggered.connect(lambda act: app.set_opt("tray", "meter", act.data()))
        self.menu.addAction("Ustawienia", app.settings)
        self.menu.addSeparator()
        self.menu.addAction("Zakończ Go Meter", app.quit)
        self.obj.setContextMenu(self.menu)
        self.icon_key = None

    def click(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.app.window.bring()
        elif reason == QSystemTrayIcon.MiddleClick:
            self.app.refresh()

    def update(self, cfg, meters, now, stats, state, stamp):
        if not cfg.tray:
            self.obj.hide()
            return
        value = selected(meters, cfg.meter, now) if state in ("ONLINE", "DEMO") else None
        key = (value, cfg.meter, cfg.sign, cfg.tile, cfg.color(value))
        if self.icon_key != key:
            for action in self.opts.actions():
                action.setChecked(action.data() == cfg.meter)
            icon = QIcon()
            for px in (16, 20, 22, 24, 32, 48, 64, 96):
                icon.addPixmap(QPixmap.fromImage(tray_image(cfg, value, px)))
            self.obj.setIcon(icon)
            self.icon_key = key
        self.obj.setToolTip(tooltip(cfg, meters, now, stats, state, stamp))
        if not self.obj.isVisible():
            self.obj.show()

    def warn(self, message):
        if self.obj.isVisible() and self.obj.supportsMessages():
            self.obj.showMessage("OpenCode Go", message, QSystemTrayIcon.Warning, 6500)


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
    }

    def replace(match):
        key = match.group(1)
        if key not in fields:
            raise ValueError("Nieznany placeholder Conky: " + key)
        return str(fields[key])

    return re.sub(r"@([A-Z_]+)@", replace, text)


class FloatCard(QLabel):
    """Zapasowy panel Qt na systemach bez Conky. Można go przeciągać myszą."""

    def __init__(self, show_details):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnBottomHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        self.details = show_details
        self.setToolTip("Dwuklik otwiera pełny widżet")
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
        self.label = "Pulpit wyłączony"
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

    def update(self, meters, now, stats, state, stamp):
        if self.cfg.mode == "off" or now < self.next:
            return
        cfg = self.cfg
        self.next = int(now) + cfg.repaint
        image = desk_image(cfg, meters, now, stats, state, stamp)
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
                    env = dict(os.environ, GO_METER_PNG=str(self.path))
                    env.pop("OPENCODE_API_KEY", None)
                    self.process = subprocess.Popen(
                        [self.exe, "-c", str(self.conf)], env=env,
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                self.label = "Conky"
                return
            except OSError:
                self.close()
                self.use_conky = False
        if self.card is None:
            self.card = FloatCard(self.launch)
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
        self.label = "Panel Qt" if cfg.mode == "window" else "Panel Qt zamiast Conky"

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
