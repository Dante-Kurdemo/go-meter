"""Widżet szczegółów: zakładki, tabele, filtry i motyw Qt."""
import time
from datetime import datetime

from PyQt5.QtCore import QPointF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QTabBar,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .constants import NAMES
from .format import clock, compact, money, number
from .models import (
    Totals, account, group, multimedia, today, total, within,
)
from .render import (
    ACCENT, BLUE, FG, SUB, TRACK, bar, box, countdown, font, logo, text,
)

STYLE = """
QWidget {background:#0C111A; color:#E9F0F9; font:13px 'DejaVu Sans';}
QLabel {background:transparent;}
QLabel[muted="true"] {color:#9AACC2; font-size:11px;}
QLabel#brand {font:bold 20px 'DejaVu Sans';}
QLabel#name {font:bold 16px 'DejaVu Sans';}
QPushButton, QComboBox {border:1px solid #2D3B4D; border-radius:7px; padding:7px 12px;
    background:#182331; font-size:12px;}
QPushButton:hover, QComboBox:hover {background:#233348;border-color:#528577;}
QPushButton:checked, QPushButton#main {background:#55E5AE; color:#10272A;font-weight:bold;}
QPushButton#main:hover {background:#8EF4CE;}
QPushButton:disabled {color:#778495;}
QPushButton:focus, QComboBox:focus {border-color:#55E5AE;}
QComboBox {padding-right:20px;}
QComboBox::drop-down {width:18px;}
QComboBox QAbstractItemView,QMenu {background:#172232; border:1px solid #334455; color:#EFF5FF;selection-background-color:#235145;}
QMenu::item {padding:8px 20px;}
QMenu::item:selected {background:#225044;}
QMenu::separator {height:1px;margin:3px 12px;background:#344556;}
QTabBar::tab {padding:10px 12px; color:#A0AFC4; border-bottom:2px solid #263041; font-size:12px;}
QTabBar::tab:selected {color:#62E5B5; border-bottom:2px solid #55E5AE; font-weight:bold;}
QTabBar::tab:hover {background:#142131;}
QTableWidget {border:0; background:#101823; alternate-background-color:#131E2B;
   selection-background-color:#1B403B;selection-color:#FFFFFF; outline:none; }
QTableWidget::item {border:0; padding:0 6px;}
QTableWidget::item:hover {background:#213245;}
QHeaderView::section {background:#1C2939; color:#B4C4D7; font-size:11px; font-weight:bold;
   border:0; padding:7px 5px;}
QScrollBar:vertical {width:9px; background:#111A25;}
QScrollBar:horizontal {height:9px; background:#111A25;}
QScrollBar::handle {background:#43556B; border-radius:4px; min-height:20px; min-width:20px;}
QScrollBar::add-line, QScrollBar::sub-line {width:0; height:0;}
QLineEdit, QPlainTextEdit {background:#141F2F; border:1px solid #384A60; border-radius:7px; padding:7px;selection-background-color:#256560;}
QToolTip {color:#EEF6FF;background:#162433; padding:6px; border:1px solid #3D5568;}
QCheckBox {spacing:8px; padding:4px 0;}
"""

TABS = ("Modele", "API · agenci", "App · osobiste", "Multimedia", "Koszty", "Historia", "Prognoza")
HELP = (
    "Udział w liczbie wywołań. Raport nie podaje procentu puli zużytego przez model.",
    "Konta serwisowe. Kliknij dwukrotnie konto, aby zobaczyć jego modele.",
    "Konta osobiste obejmują aplikację i API osobiste. Dwuklik pokazuje modele konta.",
    "Generowanie obrazów i wideo. Liczba wywołań może różnić się od liczby zwróconych plików.",
    "Tylko wiersze z kosztem powyżej zera. Kwota z raportu nie obejmuje abonamentu ani salda.",
    "Dni według UTC, bez dni o zerowym ruchu. Kliknij nagłówek, aby zmienić sortowanie.",
    "Tempo w punktach procentowych na godzinę. Szacunek od 30 minut obserwacji w tym samym oknie.",
)
METER_MODES = {"maximum": "Najwyższy %", **NAMES}


def theme(app):
    app.setStyle("Fusion")
    pal = app.palette()
    for role, hexcode in (
        (QPalette.Window, "#0C111A"), (QPalette.WindowText, FG),
        (QPalette.Base, "#101823"), (QPalette.Text, FG),
        (QPalette.Button, "#182331"), (QPalette.ButtonText, FG),
        (QPalette.Highlight, "#225044"), (QPalette.HighlightedText, FG),
        (QPalette.ToolTipText, FG), (QPalette.ToolTipBase, "#162433"),
    ):
        pal.setColor(role, QColor(hexcode))
    app.setPalette(pal)
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(QPixmap.fromImage(logo())))


def row(layout, space=10):
    line = QHBoxLayout()
    line.setSpacing(space)
    layout.addLayout(line)
    return line


def label(s="", muted=False):
    w = QLabel(s)
    w.setTextFormat(Qt.PlainText)
    if muted:
        w.setProperty("muted", True)
    return w


def button(s, fn, main=False):
    b = QPushButton(s)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda checked=False: fn())
    if main:
        b.setObjectName("main")
    return b


class Tile(QWidget):
    """Karta jednego okna limitów. Wartość zmienia się po odczycie API."""

    def __init__(self, key):
        super().__init__()
        self.key = key
        self.setFixedHeight(135)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.m = None
        self.now = 0.0
        self.color = SUB

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        box(p, 0, 0, w, 135, 13, "#263446")
        box(p, 1, 1, w - 2, 133, 12, "#141F2C")
        text(p, 16, 10, w - 32, 21, NAMES[self.key], 13, FG, True)
        text(p, w - 114, 10, 98, 21, "ZUŻYCIE", 10, SUB, True, True)
        m = self.m
        left = m.used if m and m.reset > self.now else None
        text(p, 14, 32, 115, 41, "—" if left is None else str(left) + "%", 31, self.color, True)
        text(p, 106, 38, w - 122, 14, "RESET ZA", 9, SUB, True, True)
        text(p, 100, 54, w - 116, 19, countdown(m, self.now), 12, FG, True, True)
        bar(p, 16, 82, w - 32, 8, left, self.color)
        stamp = datetime.fromtimestamp(m.reset).strftime("%d.%m.%Y  ·  %H:%M") if m else "—"
        text(p, 16, 100, w - 32, 23, "Reset   " + stamp, 11, SUB)
        p.end()


class Item(QTableWidgetItem):
    """Osobny klucz liczbowy zapobiega sortowaniu napisów '10' przed '2'."""

    def __init__(self, title, value, tip="", numeric=True):
        super().__init__(title)
        self.value = value
        if numeric:
            self.setTextAlignment(int(Qt.AlignRight | Qt.AlignVCenter))
        if tip:
            self.setToolTip(tip)

    def __lt__(self, other):
        return self.value < other.value


class Share(QStyledItemDelegate):
    def paint(self, p, option, index):
        p.save()
        r = option.rect
        if option.state & QStyle.State_Selected:
            p.fillRect(r, QColor("#1B403B"))
        elif index.row() % 2:
            p.fillRect(r, QColor("#131E2B"))
        percent = index.data(Qt.UserRole) or 0
        width = max(0, r.width() - 70)
        x, y = r.left() + 8, r.center().y() - 2
        box(p, x, y, width, 5, 2.5, TRACK)
        box(p, x, y, percent * width / 100, 5, 2.5, ACCENT)
        text(p, r.right() - 58, r.top(), 51, r.height(), index.data(), 11, FG, False, True)
        p.restore()


class Stats(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(58)
        self.values = []

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width() / 4
        for i, k in enumerate(("WYWOŁANIA", "WEJŚCIE + WYJŚCIE", "ODCZYT CACHE", "KOSZT W RAPORCIE")):
            x = i * w
            if i:
                box(p, x, 8, 1, 41, 0, TRACK)
            x += 13 if i else 0
            text(p, x, 3, w - 16, 16, k, 10, SUB, True)
            text(p, x, 22, w - 16, 29, self.values[i] if self.values else "—", 18, FG, True)
        p.end()


class Dashboard(QWidget):
    want_settings = pyqtSignal()
    want_refresh = pyqtSignal()
    want_exit = pyqtSignal()

    def __init__(self, cfg, demo):
        super().__init__()
        self.cfg = cfg
        self.demo = demo
        self.tray_ok = False
        self.data = None
        self.meters = {}
        self.rates = {}
        self.now = time.time()
        self.setWindowTitle("Go Meter  ·  OpenCode Go" + ("  [DEMO]" if demo else ""))
        self.setMinimumSize(740, 535)
        screen = QApplication.primaryScreen()
        rect = screen.availableGeometry() if screen else None
        if rect:
            self.resize(min(980, max(740, rect.width() - 36)), min(700, max(535, rect.height() - 62)))
        self.setWindowFlag(Qt.WindowStaysOnTopHint, cfg.top)
        v = QVBoxLayout(self)
        v.setContentsMargins(21, 16, 21, 13)
        v.setSpacing(10)
        head = row(v)
        icon = label()
        icon.setPixmap(QPixmap.fromImage(logo(38)))
        head.addWidget(icon)
        brand = label("Go Meter")
        brand.setObjectName("brand")
        head.addWidget(brand)
        head.addWidget(label("OpenCode Go", True))
        self.badge = label("DEMO" if demo else "ŁĄCZENIE")
        head.addWidget(self.badge)
        head.addStretch()
        self.refresh = button("Odśwież", self.want_refresh.emit)
        head.addWidget(self.refresh)
        self.pin = button("Przypnij", self.toggle_pin)
        self.pin.setCheckable(True)
        self.pin.setChecked(cfg.top)
        self.pin.setToolTip("Zachowaj to okno nad innymi")
        head.addWidget(self.pin)
        head.addWidget(button("Ustawienia", self.want_settings.emit))
        cards = row(v, 12)
        self.tiles = {k: Tile(k) for k in NAMES}
        for tile in self.tiles.values():
            cards.addWidget(tile, 1)
        self.note = label("", True)
        self.note.setWordWrap(True)
        v.addWidget(self.note)

        # Filtry dotyczą raportu workspace; nigdy nie przeliczają wspólnych limitów.
        header = row(v)
        title = label("Aktywność")
        title.setObjectName("name")
        header.addWidget(title)
        header.addStretch()
        self.accounts = QComboBox()
        self.accounts.setMinimumWidth(175)
        self.accounts.setMaximumWidth(289)
        self.period = QComboBox()
        for d, name in [(1, "Dzisiaj · UTC"), (7, "7 dni"), (30, "30 dni"), (90, "90 dni")]:
            self.period.addItem(name, d)
        header.addWidget(self.accounts)
        header.addWidget(self.period)
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        for name in TABS:
            self.tabs.addTab(name)
        v.addWidget(self.tabs)
        self.stats = Stats()
        v.addWidget(self.stats)
        self.table = QTableWidget(0, 7)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.delegate = Share(self.table)
        self.table.setItemDelegateForColumn(6, self.delegate)
        self.table.cellDoubleClicked.connect(self.drill)
        v.addWidget(self.table, 1)
        self.help = label("", True)
        self.help.setWordWrap(True)
        v.addWidget(self.help)
        footer = row(v)
        self.sync = label("", True)
        self.sync.setWordWrap(True)
        footer.addWidget(self.sync, 1)
        footer.addWidget(button("Zakończ", self.want_exit.emit))
        self.tabs.currentChanged.connect(self.tab_changed)
        self.accounts.currentIndexChanged.connect(self.render)
        self.period.currentIndexChanged.connect(self.render)
        self.set_rows(None)
        self.tab_changed()

    def toggle_pin(self):
        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.pin.isChecked())
        self.show()

    def bring(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.tray_ok:
            event.ignore()
            self.hide()
        else:
            event.accept()
            self.want_exit.emit()

    def update_clock(self, now):
        self.now = now
        for k, tile in self.tiles.items():
            tile.m = self.meters.get(k)
            tile.now = now
            tile.color = self.cfg.color(tile.m.used if tile.m and tile.m.reset > now else None)
            tile.update()

    def set_rows(self, rows):
        self.data = rows
        self.ids = {r.uid: r for r in rows or []}
        current = self.accounts.currentData()
        self.accounts.blockSignals(True)
        self.accounts.clear()
        self.accounts.addItem("Wszystkie konta", "")
        self.accounts.addItem("Wszystkie serwisowe", "service_account")
        self.accounts.addItem("Wszystkie osobiste", "member")
        for uid, r in sorted(self.ids.items(), key=lambda i: i[1].who.lower()):
            self.accounts.addItem(account(r, self.cfg), uid)
        index = self.accounts.findData(current)
        self.accounts.setCurrentIndex(max(0, index))
        self.accounts.blockSignals(False)
        self.render()

    def tab_changed(self, *args):
        i = self.tabs.currentIndex()
        self.accounts.setEnabled(i not in (1, 2, 6))
        self.accounts.setVisible(i not in (1, 2, 6))
        self.period.setVisible(i != 6)
        self.stats.setVisible(i != 6)
        self.help.setText(HELP[i])
        self.render(reset=True)

    def drill(self, n, col):
        if self.tabs.currentIndex() in (1, 2):
            item = self.table.item(n, 0)
            if item is None:
                return
            uid = item.data(Qt.UserRole)
            self.accounts.setCurrentIndex(max(0, self.accounts.findData(uid)))
            self.tabs.setCurrentIndex(0)

    def render(self, *args, reset=False):
        t = self.table
        i = self.tabs.currentIndex()
        header = t.horizontalHeader()
        oldcol, order = header.sortIndicatorSection(), header.sortIndicatorOrder()
        scroll = t.verticalScrollBar().value()
        t.setUpdatesEnabled(False)
        try:
            t.setSortingEnabled(False)
            t.clearContents()
            if i == 6:
                self.show_rates()
                return
            t.setColumnCount(7)
            t.setHorizontalHeaderLabels([
                ("Konto" if i in (1, 2) else "Dzień UTC" if i == 5 else "Model"),
                "Wywołania", "Wejście", "Wyjście", "Cache R", "USD", "Udział",
            ])
            header.setSectionResizeMode(QHeaderView.Interactive)
            header.setSectionResizeMode(0, QHeaderView.Stretch)
            header.setMinimumSectionSize(65)
            self.fit_columns()
            filt = self.accounts.currentData()
            data = within(self.data or [], self.period.currentData())
            if i in (1, 2):
                typ = "member" if i == 2 else "service_account"
                data = [r for r in data if r.kind == typ]
            elif filt:
                data = [r for r in data if filt in (r.uid, r.kind)]
            if i == 3:
                data = [r for r in data if multimedia(r.model, self.cfg)]
            if i == 4:
                data = [r for r in data if r.usd > 0]
            s = total(data)
            self.stats.values = [] if self.data is None else [
                number(s.calls), compact(s.tin + s.tout), compact(s.read), money(s.usd) + " USD"
            ]
            self.stats.update()
            chunks = group(data, "uid" if i in (1, 2) else "day" if i == 5 else "model")
            if i == 3 and self.data is not None:
                existing = {k.split("/")[-1] for k, v in chunks}
                chunks.extend((k, Totals()) for k in self.cfg.pins if k not in existing)
            providers = {}
            for r in data:
                providers.setdefault(r.model, set()).add(r.provider)
            t.setRowCount(len(chunks))
            for n, (key, z) in enumerate(chunks):
                row_data = self.ids.get(key)
                name = (account(row_data, self.cfg) if row_data else str(key)) if i in (1, 2) else str(key)
                tip = str(key) if i in (1, 2, 5) else name + "  ·  " + ", ".join(sorted(providers.get(key, ())))
                first = Item(name, name.casefold(), tip, False)
                first.setData(Qt.UserRole, key)
                t.setItem(n, 0, first)
                for col, val in enumerate((z.calls, z.tin, z.tout, z.read, z.usd), 1):
                    title = number(val) if col != 5 else (money(val) if val else "0,00")
                    hint = ("Zapis cache: " + number(z.write)) if col == 4 else title
                    t.setItem(n, col, Item(title, val, hint))
                frac = z.calls * 100 / max(1, s.calls)
                item = Item(f"{frac:.1f}%".replace(".", ","), frac)
                item.setData(Qt.UserRole, frac)
                t.setItem(n, 6, item)
            if not chunks:
                self.help.setText(
                    ("Brak raportu kont. " if self.data is None else "Brak wywołań w tym filtrze. ") + HELP[i]
                )
            else:
                self.help.setText(HELP[i])
            t.setSortingEnabled(True)
            t.sortItems(
                (0 if i == 5 else 5 if i == 4 else 1) if reset or oldcol < 0 else oldcol,
                Qt.DescendingOrder if reset else order,
            )
            t.verticalScrollBar().setValue(0 if reset else scroll)
        finally:
            t.setUpdatesEnabled(True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "table") and self.table.columnCount() == 7:
            self.fit_columns()

    def fit_columns(self):
        # Przy małym ekranie koszt oraz udział są ważniejsze niż cache.
        narrow = self.width() < 865
        self.table.setColumnHidden(4, narrow)
        widths = (99, 91, 91, 91, 86, 109) if narrow else (106, 104, 104, 104, 106, 138)
        for col, width in enumerate(widths, 1):
            self.table.setColumnWidth(col, width)

    def show_rates(self):
        t = self.table
        t.setColumnCount(4)
        t.setHorizontalHeaderLabels(["Limit Go", "Zużycie", "Tempo • pp/h", "Przy obecnym tempie"])
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.setRowCount(3)
        for i, (k, name) in enumerate(NAMES.items()):
            m = self.meters.get(k)
            rate = self.rates.get(k)
            msg = "Zbieram próbki…"
            left = "—"
            speed = "—"
            if not m or m.reset <= self.now:
                msg = "Brak odczytu"
            else:
                left = str(m.used) + "%"
                if not m.left:
                    msg = "Limit osiągnięty"
                elif rate is not None:
                    speed = f"{rate:.2f}".replace(".", ",")
                    if rate <= 0:
                        msg = "Bez wzrostu"
                    else:
                        sec = m.left / rate * 3600
                        msg = "Najpierw reset" if sec >= m.reset - self.now else "Wyczerpanie za " + clock(sec)
            for j, value in enumerate((name, left, speed, msg)):
                t.setItem(i, j, Item(value, value, value, False))
