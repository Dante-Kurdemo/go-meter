"""Widżet szczegółów: zakładki, tabele, filtry i motyw Qt."""
import time
from datetime import datetime

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QHBoxLayout, QHeaderView,
    QLabel, QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QTabBar,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .format import compact, number, price_short, usd
from .i18n import requests_phrase, state_label, tr
from .models import group, price_for, today, total, within
from .render import ACCENT, BLUE, FG, SUB, TRACK, bar, box, font, logo, text

STYLE = """
QWidget {background:#0C111A; color:#E9F0F9; font:13px 'DejaVu Sans';}
QLabel {background:transparent;}
QLabel[muted="true"] {color:#9AACC2; font-size:11px;}
QLabel#brand {font:bold 20px 'DejaVu Sans';}
QLabel#name {font:bold 16px 'DejaVu Sans';}
QLabel#provider {color:#83B8FF; font-weight:bold; font-size:12px;}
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

TAB_KEYS = ("tab_models", "tab_days", "tab_costs")
PERIOD_ITEMS = ((1, "period_1"), (7, "period_7"), (30, "period_30"))


def tabs_for(lang):
    return [tr(lang, key) for key in TAB_KEYS]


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
    """Karta podsumowania: saldo, dzisiejsze zużycie albo 30 dni."""

    def __init__(self, key, lang="pl"):
        super().__init__()
        self.key = key
        self.lang = lang
        self.setFixedHeight(118)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.title = ""
        self.value = "—"
        self.sub = ""
        self.fraction = None
        self.color = SUB

    def set_data(self, title, value, sub, color=SUB, fraction=None):
        self.title, self.value, self.sub = title, value, sub
        self.color, self.fraction = color, fraction
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        box(p, 0, 0, w, 118, 13, "#263446")
        box(p, 1, 1, w - 2, 116, 12, "#141F2C")
        text(p, 15, 9, w - 30, 18, self.title, 10, SUB, True)
        text(p, 15, 29, w - 30, 38, self.value, 25, self.color, True)
        text(p, 15, 68, w - 30, 18, self.sub, 10, SUB)
        if self.fraction is not None:
            shown = max(0.0, min(100.0, float(self.fraction)))
            bar(p, 15, 95, w - 30, 6, shown, self.color)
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
    def __init__(self, lang="pl"):
        super().__init__()
        self.lang = lang
        self.setFixedHeight(58)
        self.values = []

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width() / 4
        for i, key in enumerate(("stat_requests", "stat_tokens", "stat_cache", "stat_cost")):
            x = i * w
            if i:
                box(p, x, 8, 1, 41, 0, TRACK)
            x += 13 if i else 0
            text(p, x, 3, w - 16, 16, tr(self.lang, key), 10, SUB, True)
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
        self.lang = getattr(cfg, "language", "pl")
        self.tray_ok = False
        self.data = None
        self.stats = None
        self.summary = {}
        self.provider_name = "OpenCode"
        self.model_name = ""
        self.now = time.time()
        self.setWindowTitle("Go Meter  ·  OpenCode" + ("  [DEMO]" if demo else ""))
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
        self.provider_label = label("OpenCode", True)
        self.provider_label.setObjectName("provider")
        self.provider_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        head.addWidget(self.provider_label, 1)
        self.badge = label(state_label(self.lang, "DEMO" if demo else "CONNECTING"))
        head.addWidget(self.badge)
        self.refresh = button(tr(self.lang, "refresh"), self.want_refresh.emit)
        head.addWidget(self.refresh)
        self.pin = button(tr(self.lang, "pin"), self.toggle_pin)
        self.pin.setCheckable(True)
        self.pin.setChecked(cfg.top)
        self.pin.setToolTip(tr(self.lang, "pin_tip"))
        head.addWidget(self.pin)
        self.settings_btn = button(tr(self.lang, "settings"), self.want_settings.emit)
        head.addWidget(self.settings_btn)
        cards = row(v, 12)
        self.tiles = {k: Tile(k, self.lang) for k in ("balance", "today", "month")}
        for tile in self.tiles.values():
            cards.addWidget(tile, 1)
        self.note = label("", True)
        self.note.setWordWrap(True)
        v.addWidget(self.note)

        header = row(v)
        self.activity_title = label(tr(self.lang, "activity"))
        self.activity_title.setObjectName("name")
        header.addWidget(self.activity_title)
        header.addStretch()
        self.period = QComboBox()
        for days, key in PERIOD_ITEMS:
            self.period.addItem(tr(self.lang, key), days)
        header.addWidget(self.period)
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        for name in tabs_for(self.lang):
            self.tabs.addTab(name)
        v.addWidget(self.tabs)
        self.stats_bar = Stats(self.lang)
        v.addWidget(self.stats_bar)
        self.table = QTableWidget(0, 8)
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
        self.table.setItemDelegateForColumn(7, self.delegate)
        v.addWidget(self.table, 1)
        self.help = label("", True)
        self.help.setWordWrap(True)
        v.addWidget(self.help)
        footer = row(v)
        self.sync = label("", True)
        self.sync.setWordWrap(True)
        footer.addWidget(self.sync, 1)
        self.quit_btn = button(tr(self.lang, "quit"), self.want_exit.emit)
        footer.addWidget(self.quit_btn)
        self.tabs.currentChanged.connect(self.tab_changed)
        self.period.currentIndexChanged.connect(self.render)
        self.refresh_tiles()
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

    def set_context(self, provider_name, model_name, summary=None):
        self.provider_name = provider_name or "OpenCode"
        self.model_name = model_name or ""
        self.summary = summary if isinstance(summary, dict) else {}
        self.provider_label.setText(self.provider_name)
        if hasattr(self, "setWindowTitle"):
            title = "Go Meter  ·  " + self.provider_name
            if self.demo:
                title += "  [DEMO]"
            self.setWindowTitle(title)

    def set_data(self, rows, stats, summary=None, provider_name=None, model_name=None):
        # A clock tick shouldn't rebuild the table and discard the user's selection.
        day = today()
        if (self.data == rows and self.stats == stats and self.summary == summary
                and self.provider_name == provider_name and self.model_name == model_name
                and getattr(self, "_data_day", None) == day):
            return
        self._data_day = day
        self.data = rows
        self.stats = stats
        if summary is not None or provider_name is not None:
            self.set_context(provider_name or self.provider_name,
                             model_name if model_name is not None else self.model_name,
                             summary if summary is not None else self.summary)
        self.refresh_tiles()
        self.render()

    def refresh_tiles(self):
        lang = self.lang
        stats = self.stats or {}
        summary = self.summary or {}
        use_cost = bool(stats.get("use_cost"))
        known = stats.get("rows_known", False)
        balance = stats.get("balance", summary.get("balance"))
        limit = stats.get("spend_limit", summary.get("spend_limit"))
        balance_label = "tile_allowance" if stats.get("allowance") else "tile_balance"

        if balance is not None:
            value = "$" + usd(balance, lang=lang)
            color = self.cfg.yellow
            fraction = None
            sub = self.provider_name
            left = stats.get("key_remaining")
            if left is not None and not stats.get("allowance"):
                sub = tr(lang, "tile_key_limit" if limit is not None else "tile_key_left",
                         left="$" + usd(left, 2, lang), limit="$" + usd(limit, 2, lang))
            elif limit is not None:
                sub = tr(lang, "tile_limit", limit="$" + usd(limit, 2, lang))
        else:
            value = "—"
            color = SUB
            fraction = None
            sub = stats.get("error") or tr(lang, "tile_no_balance")
        self.tiles["balance"].set_data(tr(lang, balance_label), value, sub, color, fraction)

        if use_cost:
            today_val = "$" + usd(stats["today"], lang=lang)
            month_val = "$" + usd(stats["month"], lang=lang) if known else "—"
            today_color = self.cfg.yellow
            month_color = FG
        else:
            today_val = compact(int(stats.get("tokens_today") or 0), lang) if known else "—"
            month_val = compact(int(stats.get("tokens_month") or 0), lang) if known else "—"
            today_color = BLUE
            month_color = BLUE
        unit = "" if use_cost or not known else " · " + tr(lang, "label_tokens_widget")
        self.tiles["today"].set_data(
            tr(lang, "tile_today") + unit, today_val,
            requests_phrase(lang, stats["calls_today"]) if known else "",
            today_color,
        )
        self.tiles["month"].set_data(
            tr(lang, "tile_month") + unit, month_val,
            requests_phrase(lang, stats["calls_month"]) if known else "",
            month_color,
        )

    def set_language(self, lang):
        if lang == self.lang:
            return
        self.lang = lang
        self.stats_bar.lang = lang
        self.stats_bar.update()
        self.refresh.setText(tr(lang, "refresh"))
        self.pin.setText(tr(lang, "pin"))
        self.pin.setToolTip(tr(lang, "pin_tip"))
        self.settings_btn.setText(tr(lang, "settings"))
        self.quit_btn.setText(tr(lang, "quit"))
        self.activity_title.setText(tr(lang, "activity"))
        for idx, (_, key) in enumerate(PERIOD_ITEMS):
            self.period.setItemText(idx, tr(lang, key))
        for idx, name in enumerate(tabs_for(lang)):
            self.tabs.setTabText(idx, name)
        self.refresh_tiles()
        self.render(reset=True)

    def tab_changed(self, *args):
        i = self.tabs.currentIndex()
        self.help.setText(tr(self.lang, f"help_{i}"))
        self.render(reset=True)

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
            lang = self.lang
            t.setColumnCount(8)
            t.setHorizontalHeaderLabels([
                tr(lang, "col_day") if i == 1 else tr(lang, "col_model"),
                tr(lang, "col_requests"), tr(lang, "col_input"), tr(lang, "col_output"),
                tr(lang, "col_cache"), tr(lang, "col_usd"), tr(lang, "col_price"),
                tr(lang, "col_share"),
            ])
            header.setSectionResizeMode(QHeaderView.Interactive)
            header.setSectionResizeMode(0, QHeaderView.Stretch)
            header.setMinimumSectionSize(65)
            self.fit_columns()
            data = within(self.data or [], self.period.currentData() or 1)
            if i == 2:
                data = [r for r in data if r.usd is not None and r.usd > 0]
            s = total(data)
            if self.data is None:
                self.stats_bar.values = []
            else:
                self.stats_bar.values = [
                    number(s.calls, lang), compact(s.tokens, lang),
                    compact(s.cached, lang), "$" + usd(s.usd, lang=lang) if data and s.usd is not None else "—",
                ]
            self.stats_bar.update()
            chunks = group(data, "day" if i == 1 else "model")
            prices = (self.stats or {}).get("prices") or self.summary.get("prices") or {}
            t.setRowCount(len(chunks))
            for n, (key, z) in enumerate(chunks):
                name = str(key)
                tip = (key.strftime("%Y-%m-%d") if i == 1 else self.provider_name + "  ·  " + name)
                first = Item(name, name.casefold(), tip, False)
                t.setItem(n, 0, first)
                for col, val in enumerate((z.calls, z.tin, z.tout, z.cached, z.usd), 1):
                    if col == 5:
                        title = usd(val, lang=lang)
                        if val is None:
                            val = -1
                    else:
                        title = number(val, lang)
                    hint = (tr(lang, "cache_write") + number(z.cache_write, lang)) if col == 4 else title
                    t.setItem(n, col, Item(title, val, hint))
                if i == 1:
                    t.setItem(n, 6, Item("", 0, "", True))
                else:
                    entry = price_for(prices, key)
                    if entry:
                        title = price_short(entry.get("input"), lang) + " / " + price_short(entry.get("output"), lang)
                        if entry.get("peak"):
                            title += " *"
                        hint = tr(
                            lang, "price_tip",
                            inp=price_short(entry.get("input"), lang).lstrip("$"),
                            out=price_short(entry.get("output"), lang).lstrip("$"),
                        )
                        if entry.get("cache_read") is not None:
                            hint += tr(lang, "price_cache_tip", cache=price_short(entry.get("cache_read"), lang).lstrip("$"))
                        if entry.get("peak"):
                            hint += tr(lang, "price_peak_note")
                        sort_val = float(entry.get("input") or 0)
                        t.setItem(n, 6, Item(title, sort_val, hint, True))
                    else:
                        t.setItem(n, 6, Item("—", -1.0, tr(lang, "price_none"), True))
                frac = z.calls * 100 / max(1, s.calls)
                sep = "." if lang == "en" else ","
                item = Item(f"{frac:.1f}%".replace(".", sep), frac)
                item.setData(Qt.UserRole, frac)
                t.setItem(n, 7, item)
            if not chunks:
                if self.data is None:
                    self.help.setText((self.stats or {}).get("db_message") or tr(lang, "no_local_db"))
                elif i == 2:
                    self.help.setText(tr(lang, "no_filter") + tr(lang, f"help_{i}"))
                else:
                    self.help.setText(tr(lang, "no_data") + tr(lang, f"help_{i}"))
            else:
                self.help.setText(tr(lang, f"help_{i}"))
            t.setSortingEnabled(True)
            t.sortItems(
                (0 if i == 1 else 5 if i == 2 else 1) if reset or oldcol < 0 else oldcol,
                Qt.DescendingOrder if reset else order,
            )
            t.verticalScrollBar().setValue(0 if reset else scroll)
        finally:
            t.setUpdatesEnabled(True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "table") and self.table.columnCount() == 8:
            self.fit_columns()

    def fit_columns(self):
        narrow = self.width() < 930
        self.table.setColumnHidden(4, narrow)
        self.table.setColumnHidden(6, self.tabs.currentIndex() == 1)
        widths = (82, 70, 70, 70, 78, 136, 86) if narrow else (92, 92, 92, 86, 104, 148, 104)
        for col, width in enumerate(widths, 1):
            self.table.setColumnWidth(col, width)
