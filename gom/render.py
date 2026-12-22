"""Rysowanie widgetu, ikony zasobnika i logo. Jedna paleta, brak sieci i Qt-owych okien."""
import math
from datetime import datetime

from PyQt5.QtCore import QBuffer, QIODevice, QRectF, Qt
from PyQt5.QtGui import (
    QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter, QPainterPath,
    QPen,
)

from .format import clock, compact, number, price_short, usd
from .i18n import meter_names, state_label, tr
from .models import price_for

INK = "#101722"
FG = "#F1F6FC"
SUB = "#9AACC2"
TRACK = "#2B394A"
ACCENT = "#55E5AE"
BLUE = "#83B8FF"
GOLD = "#F5D263"


def font(size, bold=False, family="DejaVu Sans"):
    f = QFont(family)
    f.setPixelSize(size)
    f.setWeight(QFont.Bold if bold else QFont.Normal)
    return f


def canvas(w, h, scale=1):
    im = QImage(max(1, round(w * scale)), max(1, round(h * scale)),
                QImage.Format_ARGB32_Premultiplied)
    im.fill(Qt.transparent)
    return im


def png(im):
    stream = QBuffer()
    stream.open(QIODevice.WriteOnly)
    if not im.save(stream, "PNG"):
        raise OSError("Nie udało się zapisać PNG")
    return bytes(stream.data())


def box(p, x, y, w, h, r, fill):
    if w <= 0 or h <= 0:
        return
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(fill) if isinstance(fill, str) else fill)
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def text(p, x, y, w, h, s, size, color=FG, bold=False, right=False,
         family="DejaVu Sans", center=False):
    """Przytnij napis do szerokości faktycznym fontem, nie liczbą znaków."""
    if w <= 0:
        return
    f = font(size, bold, family)
    p.setFont(f)
    p.setPen(QColor(color))
    align = Qt.AlignHCenter if center else (Qt.AlignRight if right else Qt.AlignLeft)
    label = QFontMetrics(f).elidedText(str(s), Qt.ElideRight, int(w))
    p.drawText(QRectF(x, y, w, h), int(align | Qt.AlignVCenter | Qt.TextSingleLine), label)


def mark(p, x, y, s, accent=ACCENT):
    """Logo: trzy pionowe wskaźniki w zaokrąglonym kwadracie."""
    p.save()
    p.translate(x, y)
    p.scale(s / 40, s / 40)
    box(p, 0, 0, 40, 40, 12, accent)
    for i, h in enumerate((12, 23, 17)):
        box(p, 9 + i * 8, 30 - h, 5.5, h, 2.7, "#10272A")
    p.restore()


def logo(size=64):
    img = canvas(size, size)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    mark(p, 0, 0, size)
    p.end()
    return img


def bar(p, x, y, w, h, used, color):
    """Pasek zużycia 0..100%. Przy 0% nie rysuj zielonego minimum."""
    box(p, x, y, w, h, h / 2, TRACK)
    used = max(0, min(100, float(used or 0)))
    if used:
        grad = QLinearGradient(x, y, x + w, y)
        grad.setColorAt(0, QColor(color).darker(123))
        grad.setColorAt(1, QColor(color))
        fill = max(1, w * used / 100)
        box(p, x, y, fill, h, min(h, fill) / 2, grad)
    for i in range(1, 10):
        box(p, x + w * i / 10 - 1, y, 2, h, 0, "#101722")


def tray_image(cfg, label, color=None, size=64):
    """Ikona zasobnika: krótki napis (saldo albo dzisiejsze użycie), kolor wg stanu."""
    img = canvas(size, size)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    if cfg.tile:
        box(p, 0, 0, size, size, size * 0.2, "#111925")
    label = "—" if label is None or label == "" else str(label)
    f = font(max(6, int(size)), True, "DejaVu Sans")
    path = QPainterPath()
    path.addText(0, 0, f, label)
    bounds = path.boundingRect()
    if bounds.width() <= 0 or bounds.height() <= 0:
        p.end()
        return img
    scale = min((size * 0.94) / bounds.width(), (size * 0.84) / bounds.height())
    p.translate(size * 0.5, size * 0.50)
    p.scale(scale, scale)
    p.translate(-bounds.center())
    p.setPen(QPen(QColor("#B0121822"), size * 0.046 / scale,
                  Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)
    p.fillPath(path, QColor(color or cfg.green))
    p.end()
    return img


def _metric(stats, key, lang, cost=True):
    value = stats.get(key) if stats else None
    if value is None:
        return "—"
    if cost:
        return "$" + usd(value, lang=lang)
    return compact(int(value), lang)


def _column_value(stats, key, lang, use_cost):
    if use_cost:
        return _metric(stats, key, lang, True)
    if not stats.get("rows_known", True):
        return "—"
    tokens_key = {"today": "tokens_today", "week": "tokens_week", "month": "tokens_month"}.get(key)
    return _metric(stats, tokens_key, lang, False)


MODEL_ROW_H = 40


def desk_height(cfg, limit_count=0):
    if getattr(cfg, "compact", False):
        return 230
    card_y = 62 + (46 * limit_count + 4 if limit_count else 0)
    models = (30 + MODEL_ROW_H * cfg.count) if cfg.count else 0
    return card_y + 134 + 10 + 48 + models + 32


def desk_image(cfg, stats, now, status, last, provider_name="OpenCode", model_name="", scale=None):
    """Rysunek widgetu: saldo (jeśli API je daje), limity (jeśli są), użycie i modele."""
    lang = getattr(cfg, "language", "pl")
    stats = stats if isinstance(stats, dict) else {}
    limits = [] if cfg.compact else list(stats.get("limits") or [])
    known = stats.get("rows_known", True)
    names = meter_names(lang)
    width, height = 336, desk_height(cfg, len(limits))
    img = canvas(width, height, scale or cfg.scale)
    p = QPainter(img)
    p.scale(img.width() / width, img.height() / height)
    p.setRenderHint(QPainter.Antialiasing)

    grad = QLinearGradient(0, 0, 260, 230)
    grad.setColorAt(0, QColor(cfg.background).lighter(143))
    grad.setColorAt(1, QColor(cfg.background))
    radius = 18 if cfg.transparent else 0
    box(p, 0, 0, width, height, radius, "#334452")
    box(p, 1, 1, width - 2, height - 2, max(0, radius - 1), grad)
    ink, sub = cfg.primary, cfg.secondary

    def label(x, y, w, h, s, px=12, color=ink, strong=False, right=False):
        text(p, x, y, w, h, s, px, color, strong, right, cfg.font)

    mark(p, 20, 18, 32, cfg.green)
    label(62, 12, 86, 22, "Go Meter", 15, ink, True)
    label(152, 15, 74, 19, provider_name, 10, BLUE, True)
    label(62, 34, 173, 15, model_name or tr(lang, "pool_usage"), 10, sub)
    statecol = cfg.green if status in ("ONLINE", "LOCAL") else cfg.yellow if status == "DEMO" else cfg.orange
    pill = QColor(statecol)
    pill.setAlpha(23)
    box(p, 230, 20, 85, 24, 11, pill)
    box(p, 239, 29, 5, 5, 2.5, statecol)
    text(p, 247, 19, 64, 24, state_label(lang, status), 10, statecol, True, center=True)

    y = 62
    for item in limits:
        key = item.get("key")
        name = names.get(key, key)
        used = item.get("used")
        reset = float(item.get("reset") or 0)
        if reset and reset <= now:
            used = None
        color = cfg.color(used)
        label(21, y, 98, 20, name, 12, ink, True)
        left_txt = clock(reset - now) if reset > now else "—"
        label(122, y, 100, 20, left_txt, 10, sub, False, True)
        label(230, y - 1, 80, 21, f"{used}%" if used is not None else "—",
              15, color, True, True)
        bar(p, 21, y + 24, 294, 6, used, color)
        y += 46
    card_y = y + (4 if limits else 0)

    use_cost = bool(stats.get("use_cost"))
    gold = cfg.yellow
    card = QLinearGradient(21, card_y, 315, card_y + 134)
    card.setColorAt(0, QColor(cfg.background).lighter(178))
    card.setColorAt(1, QColor(cfg.background).lighter(138))
    box(p, 21, card_y, 294, 134, 14, card)
    p.setPen(QPen(QColor(255, 255, 255, 26), 1))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(21.5, card_y + 0.5, 293, 133), 14, 14)

    balance = stats.get("balance")
    error_now = bool(stats.get("error"))
    card_title_px = 9
    if balance is not None:
        card_title = tr(lang, "account_allowance" if stats.get("allowance") else "account_balance")
        key_remaining = stats.get("key_remaining")
        spend_limit = stats.get("spend_limit")
        if stats.get("balance_kind") == "account" and key_remaining is not None:
            card_title = tr(lang, "card_balance_limit" if spend_limit is not None else "card_balance_left",
                            left="$" + usd(key_remaining, 2, lang),
                            limit="$" + usd(spend_limit, 2, lang))
            card_title_px = 8
        elif stats.get("allowance") and spend_limit is not None:
            card_title = tr(lang, "card_allowance_limit", limit="$" + usd(spend_limit, 2, lang))
        main_value = "$" + usd(balance, lang=lang)
        main_color = gold
        symbol = "$"
    elif not known and not use_cost:
        card_title = tr(lang, "card_no_data")
        main_value = "—"
        main_color = cfg.orange
        symbol = "!"
    elif use_cost:
        card_title = tr(lang, "usage_today")
        main_value = "$" + usd(stats.get("today"), lang=lang)
        main_color = gold
        symbol = "$"
    else:
        card_title = tr(lang, "usage_today")
        main_value = compact(int(stats.get("tokens_today") or 0), lang)
        main_color = BLUE
        symbol = "#"
    label(35, card_y + 7, 188, 14, card_title, card_title_px, sub, True)

    # Zmiana względem wczoraj: koszt albo tokeny, zależnie od dostępnych danych.
    today_val = stats.get("today") if use_cost else stats.get("tokens_today")
    if use_cost:
        prev_val = stats.get("prev")
    else:
        series_tokens = list(stats.get("token_series") or [])
        prev_val = series_tokens[-2] if len(series_tokens) > 1 else 0
    if known and today_val is not None and prev_val is not None and not (error_now and balance is None and not today_val):
        if prev_val and float(prev_val) > 0:
            pct = (float(today_val - prev_val) * 100.0) / float(prev_val)
            if pct <= -0.5:
                delta_txt, delta_col = f"▼ {abs(pct):.0f}%", cfg.green
            elif pct >= 0.5:
                delta_txt, delta_col = f"▲ {abs(pct):.0f}%", cfg.orange
            else:
                delta_txt, delta_col = "= 0%", sub
        elif today_val and today_val > 0:
            if use_cost:
                delta_txt = "▲ +$" + usd(today_val, lang=lang)
            else:
                delta_txt = "▲ +" + compact(int(today_val), lang)
            delta_col = cfg.orange
        else:
            delta_txt, delta_col = "= 0%", sub
        dpill = QColor(delta_col)
        dpill.setAlpha(26)
        box(p, 228, card_y + 4, 72, 16, 8, dpill)
        text(p, 228, card_y + 4, 72, 16, delta_txt, 8, delta_col, True, center=True)

    cx, cy, cr = 49, card_y + 40, 12
    p.setPen(QPen(QColor(main_color), 1.8))
    coin_fill = QColor(main_color)
    coin_fill.setAlpha(30)
    p.setBrush(coin_fill)
    p.drawEllipse(QRectF(cx - cr, cy - cr, cr * 2, cr * 2))
    p.setPen(QPen(QColor(main_color), 1.0))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QRectF(cx - cr + 3, cy - cr + 3, (cr - 3) * 2, (cr - 3) * 2))
    text(p, cx - cr, cy - cr, cr * 2, cr * 2, symbol, 14, main_color, True,
         center=True, family=cfg.font)
    # Keep a long balance out of the three date columns.
    size = 23
    while size > 11 and QFontMetrics(font(size, True, cfg.font)).horizontalAdvance(main_value) > 99:
        size -= 1
    label(68, card_y + 22, 99, 34, main_value, size, main_color, True)
    for xpos, key, title_key in ((172, "today", "today"), (217, "week", "days_7"), (262, "month", "days_30")):
        label(xpos, card_y + 21, 46, 11, tr(lang, title_key), 9, sub, True)
        val = _column_value(stats, key, lang, use_cost)
        label(xpos, card_y + 32, 46, 17, val, 10, ink, True)

    series = list(stats.get("series" if use_cost else "token_series") or [])
    day_labels = list(stats.get("labels") or [])
    max_val = max((float(v or 0) for v in series), default=0.0)
    bar_col = gold if use_cost else BLUE
    if max_val <= 0:
        error = str(stats.get("error") or stats.get("db_message") or "")
        if error:
            text(p, 35, card_y + 61, 266, 17, error, 10, cfg.orange, True,
                 center=True, family=cfg.font)
            hint = str(stats.get("hint") or "")
            if hint:
                text(p, 40, card_y + 79, 256, 14, hint, 9, sub, False,
                     center=True, family=cfg.font)
        else:
            empty_text = "zero_cost" if use_cost and stats.get("calls_week") else "no_usage_7d"
            text(p, 35, card_y + 69, 266, 15, tr(lang, empty_text), 9, sub,
                 False, center=True, family=cfg.font)
        for i in range(7):
            if i < len(day_labels):
                lx = 35 + 38 * i
                text(p, lx, card_y + 97, 38, 11, day_labels[i], 8, sub,
                     False, center=True, family=cfg.font)
    for i in range(7 if max_val > 0 else 0):
        sx = 42 + 38 * i
        top = card_y + 58
        box(p, sx, top, 24, 36, 5, "#1B2A3A")
        val = float(series[i]) if i < len(series) else 0.0
        if val > 0:
            bh = max(4.0, 36 * val / max_val)
            by = top + 36 - bh
            if i == 6:
                pulse = 0.5 + 0.5 * math.sin(float(now or 0) * 2 * math.pi)
                glow = QColor(bar_col)
                glow.setAlpha(int(42 + 58 * pulse))
                box(p, sx - 3, by - 3, 30, bh + 3, min(8, (bh + 6) / 2), glow)
            grad_bar = QLinearGradient(sx, by, sx, top + 36)
            grad_bar.setColorAt(0, QColor(bar_col).lighter(118))
            grad_bar.setColorAt(1, QColor(bar_col).darker(115))
            box(p, sx, by, 24, bh, min(6.0, bh / 2), grad_bar)
        if i < len(day_labels):
            lx = 35 + 38 * i
            text(p, lx, card_y + 97, 38, 11, day_labels[i], 8,
                 bar_col if i == 6 else sub, i == 6, center=True, family=cfg.font)

    def footer(y):
        box(p, 21, y + 3, 294, 1, 0, TRACK)
        key = {"local": "local_read", "demo": "tooltip_source_demo"}.get(stats.get("usage_source"), "api_read")
        title = tr(lang, "note_partial") if stats.get("partial") else tr(lang, key)
        warning = stats.get("error") or stats.get("db_message")
        label(21, y + 11, 218, 19, warning or title, 10, cfg.orange if warning or stats.get("partial") else sub)
        stamp = datetime.fromtimestamp(last).strftime("%H:%M:%S") if last else "—"
        label(240, y + 11, 75, 19, stamp, 10, sub, True, True)

    if cfg.compact:
        footer(card_y + 134 + 2)
        p.end()
        return img

    stats_y = card_y + 134 + 12
    for i, (title_key, value, color) in enumerate((
        ("label_requests", number(int(stats.get("calls_today") or 0), lang), ink),
        ("label_tokens", compact(int(stats.get("tokens_today") or 0), lang), BLUE),
        ("label_cache", compact(int(stats.get("cache_today") or 0), lang), cfg.green),
    )):
        x = 21 + 101 * i
        label(x, stats_y, 96, 16, tr(lang, title_key), 10, sub, True)
        label(x, stats_y + 18, 96, 24, value if known else "—", 16, color, True)

    y = stats_y + 48
    if cfg.count:
        box(p, 21, y, 294, 1, 0, TRACK)
        title = tr(lang, "most_used")
        label(21, y + 8, 225, 19, title, 10, sub, True)
        label(244, y + 8, 71, 19, tr(lang, "col_count"), 10, sub, True, True)
        y += 30
        entries = stats.get("models") or {}
        prices = stats.get("prices") or {}
        model_names = list(cfg.watch) if cfg.watch else list(entries)
        for i in range(cfg.count):
            if i < len(model_names):
                name = model_names[i]
                label(21, y, 208, 18, name, 12)
                count = number(int(entries.get(name, 0)), lang) if known else "—"
                label(232, y, 83, 18, count, 12, ink, True, True)
                entry = price_for(prices, name)
                if entry:
                    price_line = tr(
                        lang, "price_per_m",
                        inp=price_short(entry.get("input"), lang),
                        out=price_short(entry.get("output"), lang),
                    )
                    if entry.get("peak"):
                        price_line += " *"
                    label(21, y + 17, 294, 15, price_line, 10, sub)
                else:
                    label(21, y + 17, 294, 15, tr(lang, "price_none"), 10, sub)
            elif i == 0:
                label(21, y, 290, 21, tr(lang, "no_calls"), 11, sub)
            y += MODEL_ROW_H
    footer(y)
    p.end()
    return img
