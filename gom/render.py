"""Rysowanie widgetu, ikony zasobnika i logo. Jedna paleta, brak sieci i Qt-owych okien."""
import math
from datetime import datetime

from PyQt5.QtCore import QBuffer, QIODevice, QLineF, QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter, QPainterPath,
    QPen,
)

from .format import clock, compact, number, usd
from .i18n import meter_names, state_label, tr

INK = "#101722"
FG = "#F1F6FC"
SUB = "#9AACC2"
TRACK = "#2B394A"
ACCENT = "#55E5AE"
BLUE = "#83B8FF"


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


def countdown(m, now):
    if not m:
        return "—"
    if m.reset <= now:
        return "Czekam na API"
    return clock(m.reset - now)


def tray_image(cfg, used, size=64):
    """Ikona zasobnika: tylko procent zużycia, kolor wg progu."""
    img = canvas(size, size)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    if cfg.tile:
        box(p, 0, 0, size, size, size * 0.2, "#111925")
    label = "—" if used is None else str(used) + ("%" if cfg.sign else "")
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
    p.fillPath(path, QColor(cfg.color(used)))
    p.end()
    return img


def desk_height(cfg):
    return 507 + (34 + cfg.count * 27 if cfg.count else 0)


def desk_image(cfg, meters, now, stats, status, last, scale=None):
    """Rysunek widgetu pulpitu: limity, saldo konta, wydatki (dziś + 7/30 dni), wywołania, modele."""
    lang = getattr(cfg, "language", "pl")
    names = meter_names(lang)
    width, height = 336, desk_height(cfg)
    img = canvas(width, height, scale or cfg.scale)
    p = QPainter(img)
    p.scale(img.width() / width, img.height() / height)
    p.setRenderHint(QPainter.Antialiasing)

    # Tło jest niezależne od tapety; tylko narożniki pozostają przezroczyste.
    grad = QLinearGradient(0, 0, 260, 230)
    grad.setColorAt(0, QColor(cfg.background).lighter(143))
    grad.setColorAt(1, QColor(cfg.background))
    radius = 18 if cfg.transparent else 0
    box(p, 0, 0, width, height, radius, "#334452")
    box(p, 1, 1, width - 2, height - 2, max(0, radius - 1), grad)
    ink, sub = cfg.primary, cfg.secondary

    def label(x, y, w, h, s, px=12, color=ink, strong=False, right=False):
        text(p, x, y, w, h, s, px, color, strong, right, cfg.font)

    mark(p, 20, 19, 32, cfg.green)
    label(62, 16, 155, 23, "OpenCode Go", 16, ink, True)
    label(62, 37, 173, 16, tr(lang, "pool_usage"), 11, sub)
    statecol = cfg.green if status == "ONLINE" else cfg.yellow if status == "DEMO" else cfg.orange
    pill = QColor(statecol)
    pill.setAlpha(23)
    box(p, 230, 22, 85, 25, 11, pill)
    box(p, 239, 32, 5, 5, 2.5, statecol)
    text(p, 247, 22, 64, 25, state_label(lang, status), 10, statecol, True, center=True)

    for i, (key, name) in enumerate(names.items()):
        y = 67 + 55 * i
        meter = meters.get(key)
        used = meter.used if meter and meter.reset > now else None
        color = cfg.color(used)
        label(21, y, 90, 25, name, 13, ink, True)
        label(112, y, 133, 25, countdown(meter, now), 12, sub, False, True)
        label(248, y - 1, 67, 26, f"{used}%" if used is not None else "—",
              17, color, True, True)
        bar(p, 21, y + 31, 294, 7, used, color)

    # Karta salda konta: dostępne środki z Console oraz faktyczne obciążenia z lokalnej bazy
    # (dziś/7/30 dni) i mini wykres 7 dni z pulsującym słupkiem.
    gold = cfg.yellow
    card = QLinearGradient(21, 226, 315, 360)
    card.setColorAt(0, QColor(cfg.background).lighter(178))
    card.setColorAt(1, QColor(cfg.background).lighter(138))
    box(p, 21, 226, 294, 134, 14, card)
    p.setPen(QPen(QColor(255, 255, 255, 26), 1))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(21.5, 226.5, 293, 133), 14, 14)
    label(35, 233, 160, 14, tr(lang, "account_balance"), 9, sub, True)
    actual = stats.get("actual") if stats else None
    balance = stats.get("balance") if stats else None
    available = balance.get("available") if isinstance(balance, dict) else None
    if available is None and isinstance(balance, dict):
        available = balance.get("balance")
    today_spend = actual.get("today") if actual else None
    week_spend = actual.get("week") if actual else None
    month_spend = actual.get("month") if actual else None
    prev_spend = actual.get("prev") if actual else None
    if actual is not None and today_spend is not None and prev_spend is not None:
        if prev_spend > 0:
            pct = (today_spend - prev_spend) * 100 / prev_spend
            if pct <= -0.5:
                delta_txt, delta_col = f"▼ {abs(pct):.0f}%", cfg.green
            elif pct >= 0.5:
                delta_txt, delta_col = f"▲ {abs(pct):.0f}%", cfg.orange
            else:
                delta_txt, delta_col = "= 0%", sub
        elif today_spend > 0:
            delta_txt, delta_col = f"▲ {tr(lang, 'delta_new')}", cfg.orange
        else:
            delta_txt, delta_col = "= 0%", sub
        dpill = QColor(delta_col)
        dpill.setAlpha(26)
        box(p, 228, 230, 72, 16, 8, dpill)
        text(p, 228, 230, 72, 16, delta_txt, 8, delta_col, True, center=True)
    # Moneta z $
    cx, cy, cr = 49, 266, 12
    p.setPen(QPen(QColor(gold), 1.8))
    coin_fill = QColor(gold)
    coin_fill.setAlpha(30)
    p.setBrush(coin_fill)
    p.drawEllipse(QRectF(cx - cr, cy - cr, cr * 2, cr * 2))
    p.setPen(QPen(QColor(gold), 1.0))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QRectF(cx - cr + 3, cy - cr + 3, (cr - 3) * 2, (cr - 3) * 2))
    text(p, cx - cr, cy - cr, cr * 2, cr * 2, "$", 14, gold, True, center=True, family=cfg.font)
    balance_txt = "$" + usd(available, lang=lang) if available is not None else "—"
    label(68, 248, 102, 32, balance_txt, 25, gold, True)
    label(172, 247, 46, 11, tr(lang, "today"), 8, sub, True)
    label(172, 258, 46, 17, "$" + usd(today_spend, 2, lang) if today_spend is not None else "—", 10, ink, True)
    label(217, 247, 45, 11, tr(lang, "days_7"), 8, sub, True)
    label(217, 258, 45, 17, "$" + usd(week_spend, 2, lang) if week_spend is not None else "—", 10, ink, True)
    label(262, 247, 46, 11, tr(lang, "days_30"), 8, sub, True)
    label(262, 258, 46, 17, "$" + usd(month_spend, 2, lang) if month_spend is not None else "—", 10, ink, True)
    series = list(actual.get("series") or []) if actual else []
    day_labels = list(actual.get("labels") or []) if actual else []
    max_spend = max((float(v) for v in series), default=0.0)
    for i in range(7):
        sx = 42 + 38 * i
        box(p, sx, 284, 24, 36, 5, "#1B2A3A")
        val = float(series[i]) if i < len(series) else 0.0
        if val > 0 and max_spend > 0:
            bh = max(4.0, 36 * val / max_spend)
            by = 284 + 36 - bh
            if i == 6:
                pulse = 0.5 + 0.5 * math.sin((float(now or 0)) * 2 * math.pi)
                glow = QColor(gold)
                glow.setAlpha(int(42 + 58 * pulse))
                box(p, sx - 3, by - 3, 30, bh + 3, min(8, (bh + 6) / 2), glow)
                bar_col = QLinearGradient(sx, by, sx, 320)
                bar_col.setColorAt(0, QColor(gold).lighter(118))
                bar_col.setColorAt(1, QColor(gold).darker(115))
            else:
                bar_col = QLinearGradient(sx, by, sx, 320)
                bar_col.setColorAt(0, QColor(BLUE).lighter(112))
                bar_col.setColorAt(1, QColor(BLUE).darker(115))
            box(p, sx, by, 24, bh, min(6.0, bh / 2), bar_col)
        elif i == 6 and max_spend == 0:
            box(p, sx, 310, 24, 10, 5, QColor(gold).darker(200))
        if i < len(day_labels):
            lx = 35 + 38 * i
            text(p, lx, 323, 38, 11, day_labels[i], 8, gold if i == 6 else sub,
                 i == 6, center=True, family=cfg.font)
    box(p, 21, 370, 294, 1, 0, TRACK)
    label(21, 380, 209, 18, tr(lang, "requests"), 10, sub, True)
    label(220, 380, 95, 18, tr(lang, "today_utc"), 10, sub, True, True)
    for i, (name, key, color) in enumerate((
        (tr(lang, "label_api_agents"), "api", cfg.green),
        (tr(lang, "label_personal"), "member", BLUE),
        (tr(lang, "label_tokens"), "tokens", ink),
    )):
        x = 21 + 101 * i
        label(x, 408, 95, 18, name, 11, sub)
        label(x, 426, 95, 24, compact(stats[key], lang) if stats else "—", 15, color, True)

    y = 460
    if cfg.count:
        box(p, 21, y, 294, 1, 0, TRACK)
        title = tr(lang, "watched") if cfg.watch else tr(lang, "most_used")
        label(21, y + 9, 225, 20, title, 10, sub, True)
        label(244, y + 9, 71, 20, tr(lang, "col_count"), 10, sub, True, True)
        y += 34
        entries = stats["models"] if stats else {}
        model_names = cfg.watch or tuple(entries)
        for i in range(cfg.count):
            if i < len(model_names) and stats:
                name = model_names[i]
                label(21, y, 214, 21, name, 12)
                label(235, y, 80, 21, number(entries.get(name, 0), lang), 12, ink, True, True)
            elif i == 0:
                label(21, y, 290, 21,
                      tr(lang, "no_calls") if stats else tr(lang, "no_report_short"), 12, sub)
            y += 27
    box(p, 21, y + 3, 294, 1, 0, TRACK)
    label(21, y + 13, 172, 20, tr(lang, "limits_read"), 11, sub)
    label(197, y + 13, 118, 20,
          datetime.fromtimestamp(last).strftime("%H:%M:%S") if last else "—", 11, sub, True, True)
    p.end()
    return img
