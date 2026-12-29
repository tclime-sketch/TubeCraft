"""TubeCraft's deliberately simple, selection-only desktop interface."""
import json
import math
import os
from datetime import date, timedelta
from pathlib import Path
import re
import sqlite3
import sys
import time

from PySide6.QtCore import (
    QEasingCurve, QElapsedTimer, QLockFile, QPoint, QPropertyAnimation, QRectF, QSize,
    QStandardPaths, Qt, QTimer, QUrl, QVariantAnimation,
)
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPalette,
    QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGraphicsOpacityEffect,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPlainTextEdit, QScrollArea, QSizePolicy,
    QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from tubecraft import __version__
from tubecraft.core import (
    AUDIO_FORMATS, DEFAULTS, VIDEO_CONTAINERS, VIDEO_QUALITIES, Store,
    dependencies, human_bytes, number, resource, urls_from_text, validate_job,
)
from tubecraft.engine import Queue
from tubecraft.music import has_single_video, music_download_options, music_links
from tubecraft.motion import (
    AccentPulse, MotionButton, MotionCounter, PageTransition, SmoothProgressBar, backdrop_snapshot,
)
from tubecraft.playlists import looks_like_playlist, playlist_url
from tubecraft.sounds import SoundEffects
from tubecraft.theme import (
    PALETTES, Backdrop, HeroTile, NavList, add_shadow, cover_pixmap, nav_tile_icon,
    stylesheet, symbol_icon, symbol_pixmap,
)

UPSTREAM = "https://github.com/yt-dlp/yt-dlp"
LANGUAGES = {"English": "en.*", "Spanish": "es.*", "Portuguese": "pt.*",
             "French": "fr.*", "German": "de.*", "Italian": "it.*",
             "Japanese": "ja.*", "Korean": "ko.*", "Chinese": "zh.*", "All languages": "all,-live_chat"}
PLAYLISTS = {"All items": "", "First 10": "1:10", "First 25": "1:25", "First 50": "1:50"}
RATES = {"Unlimited": "", "500 KB/s": "500K", "2 MB/s": "2M", "5 MB/s": "5M", "10 MB/s": "10M"}
TEMPLATES = {"Title + ID": "%(title)s [%(id)s].%(ext)s", "Title": "%(title)s.%(ext)s",
             "Numbered playlist": "%(playlist_index|0)03d - %(title)s [%(id)s].%(ext)s"}
ACTIVE = ("Queued", "Running", "Paused", "Cancelling")
NAV_PAGES = (("New download", 0), ("Music", 5), ("Downloads", 1),
             ("Library", 2), ("Preferences", 3), ("Activity", 4))
PAGE_EYEBROWS = {0: "NEW DOWNLOAD", 1: "DOWNLOADS", 2: "LIBRARY",
                 3: "PREFERENCES", 4: "ACTIVITY", 5: "MUSIC"}
PAGE_SYMBOLS = {0: ("plus", "coral"), 1: ("download", "blue"), 2: ("library", "amber"),
                3: ("sliders", "indigo"), 4: ("activity", "mint"), 5: ("music", "orange")}
STEP_TONES = ("coral", "amber", "mint", "blue", "indigo", "pink")
PAGE_STATS = {
    0: [("links", "link", "coral")],
    1: [("active", "gauge", "blue"), ("saved", "check", "mint")],
    2: [("library", "library", "amber")],
    3: [],
    4: [("attention", "alert", "coral")],
    5: [("tracks", "music", "orange")],
}
SERVICE_SYMBOLS = {
    "YouTube Music": ("music", "coral"), "YouTube": ("film", "coral"),
    "SoundCloud": ("cloud", "orange"),
}


def label(text, style="", wrap=False):
    w = MotionCounter(text) if style in ("bannerValue", "statText") else QLabel(text)
    if style:
        w.setObjectName(style)
    if style in ("heading", "brand", "headingSmall"):
        font = w.font()
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,
                              -0.7 if style == "heading" else -0.35)
        w.setFont(font)
    w.setWordWrap(wrap)
    w.setTextFormat(Qt.TextFormat.PlainText)
    return w


def _button_icon_size(style):
    if style == "segment":
        return 30
    return 22 if style == "primary" else 18 if style in ("small", "tonal") else 16


def apply_symbol(widget, symbol, tone="mint", size=None):
    size = size or _button_icon_size(widget.objectName())
    widget.setIcon(symbol_icon(symbol, tone, size))
    widget.setIconSize(QSize(size, size))
    if widget.property("withIcon") is not True:
        widget.setProperty("withIcon", True)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def _play_button_sound(widget):
    sound = getattr(widget.window(), "sound", None)
    if sound is not None:
        sound.play("tap")


def button(text, callback, style="", symbol=None, tone="mint"):
    w = MotionButton(text)
    if style:
        w.setObjectName(style)
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    if symbol:
        apply_symbol(w, symbol, tone)
    # Never forward clicked(bool) to optional application parameters.
    w.clicked.connect(lambda _checked=False: _play_button_sound(w))
    w.clicked.connect(lambda _checked=False: callback())
    return w


def symbol_tile(symbol, tone="mint", size=32):
    tile = QLabel()
    tile.setFixedSize(size, size)
    tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
    tile.setPixmap(symbol_pixmap(symbol, tone, size))
    return tile


def provider_chip(text, symbol, tone):
    chip = QFrame()
    chip.setObjectName("providerChip")
    row = QHBoxLayout(chip)
    row.setContentsMargins(7, 4, 10, 4)
    row.setSpacing(6)
    row.addWidget(symbol_tile(symbol, tone, 20))
    row.addWidget(label(text, "chipText"))
    return chip


def stat_pill(symbol, tone="blue", text=""):
    """Cocoon-style status chip: tiny glossy tile + tinted counter pill."""
    pill = QFrame()
    pill.setObjectName("statPill")
    pill.setProperty("tone", tone)
    row = QHBoxLayout(pill)
    row.setContentsMargins(5, 3, 10, 3)
    row.setSpacing(6)
    row.addWidget(symbol_tile(symbol, tone, 20))
    value = label(text, "statText")
    value.setProperty("tone", tone)
    row.addWidget(value)
    return pill, value


def cover_tile(symbol, tone="blue", width=62, height=46):
    tile = QLabel()
    tile.setFixedSize(width, height)
    tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
    tile.setPixmap(cover_pixmap(symbol, tone, width, height))
    return tile


def card(title, description="", symbol=None, tone="mint"):
    w = QFrame()
    w.setObjectName("card")
    layout = QVBoxLayout(w)
    layout.setContentsMargins(24, 20, 24, 20)
    layout.setSpacing(14)
    if title:
        match = re.match(r"^(\d+)\s+(.+)$", title)
        if match:
            header = QHBoxLayout()
            header.setSpacing(11)
            step = label(match.group(1).zfill(2), "stepBadge")
            step.setAlignment(Qt.AlignmentFlag.AlignCenter)
            step.setFixedSize(34, 34)
            step.setProperty("tone", STEP_TONES[(int(match.group(1)) - 1) % len(STEP_TONES)])
            header.addWidget(step, 0, Qt.AlignmentFlag.AlignVCenter)
            header.addWidget(label(match.group(2), "section"), 1, Qt.AlignmentFlag.AlignVCenter)
            if symbol:
                header.addWidget(symbol_tile(symbol, tone, 34), 0, Qt.AlignmentFlag.AlignVCenter)
            layout.addLayout(header)
        else:
            header = QHBoxLayout()
            header.setSpacing(11)
            if symbol:
                header.addWidget(symbol_tile(symbol, tone, 34), 0, Qt.AlignmentFlag.AlignVCenter)
            header.addWidget(label(title, "section"), 1, Qt.AlignmentFlag.AlignVCenter)
            layout.addLayout(header)
    if description:
        layout.addWidget(label(description, "muted", True))
    add_shadow(w, blur=24, dy=7, alpha=56)
    return w, layout


def scroll_body(parent_layout):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(8, 8, 18, 22)
    layout.setSpacing(20)
    area.setWidget(body)
    parent_layout.addWidget(area, 1)
    return layout


class Toggle(QCheckBox):
    """Keyboard/accessibility-compatible switch with a soft painted track."""
    def __init__(self, title):
        super().__init__()
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setFixedSize(44, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_colors("#6fe7c8", "#34534c", "#f1fdf9", "#a6f5e0")
        self._pos = 1.0 if self.isChecked() else 0.0
        self._anim = None
        self.motion_check = None
        self.toggled.connect(self._animate_toggle)

    def set_colors(self, on, off, knob, focus):
        self._on, self._off, self._knob, self._focus = on, off, knob, focus
        self.update()

    def set_motion_check(self, check):
        self.motion_check = check
        if check is not None and not check():
            if self._anim is not None:
                self._anim.stop()
            self._pos = 1.0 if self.isChecked() else 0.0
            self.update()

    def _animate_toggle(self, checked):
        target = 1.0 if checked else 0.0
        if self._anim is not None:
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        if not self.isVisible() or (self.motion_check is not None and not self.motion_check()):
            self._pos = target
            self.update()
            return
        anim = QVariantAnimation(self)
        anim.setDuration(230)
        anim.setStartValue(self._pos)
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._set_pos)
        self._anim = anim
        anim.start()

    def _set_pos(self, value):
        self._pos = float(value)
        self.update()

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setOpacity(1 if self.isEnabled() else 0.35)
        on, off = QColor(self._on), QColor(self._off)
        mix = max(0.0, min(1.0, self._pos))
        p.setBrush(QColor(*(round(a + (b - a) * mix) for a, b in
                           zip(off.getRgb(), on.getRgb()))))
        p.drawRoundedRect(1, 2, 42, 22, 11, 11)
        knob_x = 4.0 + 20.0 * self._pos
        p.setBrush(QColor(0, 0, 0, 38))
        p.drawEllipse(QRectF(knob_x, 6, 16, 16))
        p.setBrush(QColor(self._knob))
        p.drawEllipse(QRectF(knob_x, 5, 16, 16))
        if self.hasFocus():
            p.setOpacity(1)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QColor(self._focus))
            p.drawRoundedRect(0, 1, 43, 24, 12, 12)
        p.end()


class WaveBanner(QFrame):
    """Vivid blue-to-mint Log Pod-style summary banner with drifting waves."""

    def __init__(self):
        super().__init__()
        self.setObjectName("waveBanner")
        self.setMinimumHeight(82)
        self.motion = True
        self._phase = 0.0
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def set_motion(self, enabled):
        self.motion = bool(enabled)
        if self.motion and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if self.motion:
            self._timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self):
        self._phase = (self._phase + min(0.1, self._clock.restart() / 1000) * 0.5) % math.tau
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 24.0, 24.0)
        p.setClipPath(clip)
        phase = self._phase if self.motion else 0.0
        grad = QLinearGradient(0, 0, self.width(), self.height())
        grad.setColorAt(0.0, QColor("#3d8dff"))
        grad.setColorAt(0.5, QColor("#2fb8d6"))
        grad.setColorAt(1.0, QColor("#3ed9b8"))
        p.fillRect(self.rect(), grad)
        # Moving specular sheen across the glass banner.
        sheen_x = self.width() * (0.5 + 0.4 * math.sin(phase))
        sheen = QLinearGradient(sheen_x - 120, 0, sheen_x + 120, self.height())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
        sheen.setColorAt(0.5, QColor(255, 255, 255, 40))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(self.rect(), sheen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for layer, (offset, alpha, width) in enumerate(((0.60, 54, 14.0), (0.73, 40, 10.0), (0.87, 28, 6.0))):
            p.setPen(QPen(QColor(255, 255, 255, alpha), width,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            drift = math.sin(phase + layer * 0.9)
            oval = QRectF(self.width() * offset + drift * 8.0 - self.height() * 0.9,
                          -self.height() * 1.2 + math.cos(phase + layer) * 4.0,
                          self.height() * 1.8, self.height() * 2.5)
            p.drawArc(oval, int((108 + math.sin(phase + layer) * 7) * 16), 152 * 16)
        # Continuous layered ribbons: smooth at the loop boundary.
        for layer in range(3):
            wave = QPainterPath()
            wave.moveTo(-2, self.height() + 2)
            for x in range(-2, self.width() + 19, 16):
                y = self.height() * (0.78 + 0.08 * layer)
                y += math.sin(x / max(1, self.width()) * math.tau + phase + layer) * 9
                wave.lineTo(x, y)
            wave.lineTo(self.width() + 18, self.height() + 2)
            wave.closeSubpath()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 12 + layer * 3))
            p.drawPath(wave)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 48))
        for bx, by, size, lag in ((0.42, 0.20, 15.0, 0.0), (0.55, 0.62, 8.0, 1.7),
                                  (0.63, 0.30, 5.0, 3.1)):
            p.drawEllipse(QRectF(self.width() * bx + math.sin(phase + lag) * 6.0,
                                 self.height() * by + math.cos(phase + lag) * 3.0,
                                 size, size))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor(255, 255, 255, 70))
        p.drawRoundedRect(rect, 24.0, 24.0)
        p.end()


class Toast(QFrame):
    """Transient glass notification that slides up and fades, Cocoon-style."""

    def __init__(self, parent, window):
        super().__init__(parent)
        self.window_ref = window
        self.last_message = ""
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 16, 8)
        layout.setSpacing(9)
        self.icon = QLabel()
        self.icon.setFixedSize(24, 24)
        layout.addWidget(self.icon)
        self.text = label("", "toastText")
        layout.addWidget(self.text)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._opacity_anim = None
        self._pos_anim = None
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(2300)
        self._hide_timer.timeout.connect(self._fade_out)
        self.hide()

    def _motion(self):
        check = getattr(self.window_ref, "motion_enabled", None)
        return check() if callable(check) else True

    def reposition(self):
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        width = min(max(self.sizeHint().width(), 210), max(210, parent.width() - 50))
        height = self.sizeHint().height()
        self.resize(width, height)
        x = int((parent.width() - self.width()) / 2)
        y = parent.height() - self.height() - 26
        self.move(x, y)

    def show_message(self, text, symbol="check", tone="mint"):
        self.stop_animations()
        self.last_message = text
        self.text.setText(text)
        self.icon.setPixmap(symbol_pixmap(symbol, tone, 24))
        self.show()
        self.raise_()
        self.reposition()
        self._hide_timer.stop()
        if not self._motion():
            self._opacity_anim = None
            self._pos_anim = None
            self._effect.setOpacity(1.0)
            self._hide_timer.start()
            return
        self._effect.setOpacity(0.0)
        self._opacity_anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._opacity_anim.setDuration(200)
        self._opacity_anim.setStartValue(0.0)
        self._opacity_anim.setEndValue(1.0)
        self._opacity_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._opacity_anim.start()
        target = self.pos()
        start = QPoint(target.x(), target.y() + 28)
        self.move(start)
        self._pos_anim = QPropertyAnimation(self, b"pos", self)
        self._pos_anim.setDuration(380)
        self._pos_anim.setStartValue(start)
        self._pos_anim.setEndValue(target)
        self._pos_anim.setEasingCurve(QEasingCurve.Type.OutBack)
        self._pos_anim.start()
        self._hide_timer.start()

    def _fade_out(self):
        self.stop_animations()
        if not self.isVisible():
            return
        if not self._motion():
            self.hide()
            return
        self._opacity_anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._opacity_anim.setDuration(220)
        self._opacity_anim.setStartValue(self._effect.opacity())
        self._opacity_anim.setEndValue(0.0)
        self._opacity_anim.setEasingCurve(QEasingCurve.Type.InCubic)
        self._opacity_anim.finished.connect(self.hide)
        self._opacity_anim.start()
        self._pos_anim = QPropertyAnimation(self, b"pos", self)
        self._pos_anim.setDuration(220)
        self._pos_anim.setStartValue(self.pos())
        self._pos_anim.setEndValue(self.pos() + QPoint(0, 10))
        self._pos_anim.setEasingCurve(QEasingCurve.Type.InCubic)
        self._pos_anim.start()

    def stop_animations(self):
        for attr in ("_opacity_anim", "_pos_anim"):
            anim = getattr(self, attr)
            if anim is not None:
                anim.stop()
                anim.deleteLater()
                setattr(self, attr, None)


class WeekChart(QWidget):
    """Rounded seven-day bar graph styled after Cocoon's Activity Log."""

    def __init__(self):
        super().__init__()
        self.counts = [0] * 7
        self.c = PALETTES["Dark"]
        self.motion = True
        self._progress = 1.0
        self._anim = None
        self.setMinimumHeight(92)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_motion(self, enabled):
        self.motion = bool(enabled)
        if not self.motion:
            if self._anim is not None:
                self._anim.stop()
            self._progress = 1.0
            self.update()

    def set_data(self, counts, colors, animate=False):
        counts = list(counts)
        if counts == self.counts and not animate:
            self.c = colors
            self.update()
            return
        if self._anim is not None:
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        self.counts = list(counts)
        self.c = colors
        if animate and self.motion and self.isVisible():
            self._progress = 0.0
            self._anim = QVariantAnimation(self)
            self._anim.setDuration(680)
            self._anim.setStartValue(0.0)
            self._anim.setEndValue(1.0)
            self._anim.setEasingCurve(QEasingCurve.Type.Linear)
            self._anim.valueChanged.connect(self._animate)
            self._anim.start()
        else:
            self._progress = 1.0
        self.update()

    def _animate(self, value):
        self._progress = float(value)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        left, right, top, bottom = 6.0, 6.0, 8.0, 22.0
        plot_h = max(24.0, h - top - bottom)
        slot = (w - left - right) / 7.0
        bar_w = min(24.0, max(10.0, slot * 0.5))
        peak = max(1, max(self.counts))
        today = date.today()
        days = tuple((today - timedelta(days=6 - i)).strftime("%a") for i in range(7))
        track = QColor(self.c["muted"])
        track.setAlpha(42)
        for i in range(7):
            cx = left + slot * i + slot / 2.0
            x = cx - bar_w / 2.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(track)
            p.drawRoundedRect(QRectF(x, top, bar_w, plot_h), bar_w / 2.0, bar_w / 2.0)
            count = self.counts[i]
            # A short cascade lets the seven bars settle independently.
            local = max(0.0, min(1.0, (self._progress - i * 0.045) / (1 - i * 0.045)))
            local = 1 - (1 - local) ** 3
            if count and local > 0.01:
                full_h = min(plot_h, max(bar_w * 0.9, plot_h * count / peak))
                bar_h = max(3.0, full_h * local)
                rect = QRectF(x, top + plot_h - bar_h, bar_w, bar_h)
                radius = min(bar_w / 2.0, bar_h / 2.0)
                grad = QLinearGradient(0, rect.top(), 0, rect.bottom())
                grad.setColorAt(0.0, QColor(self.c["accent_hi"]))
                grad.setColorAt(1.0, QColor(self.c["accent_lo"]))
                p.setBrush(grad)
                p.drawRoundedRect(rect, radius, radius)
                if bar_h > bar_w * 0.65:
                    p.setBrush(QColor(255, 255, 255, 76))
                    p.drawEllipse(QRectF(x + bar_w * 0.24, rect.top() + bar_w * 0.24,
                                         bar_w * 0.28, bar_w * 0.28))
            p.setPen(QColor(self.c["accent"]) if i == 6 else QColor(self.c["muted"]))
            label_font = p.font()
            label_font.setPointSizeF(8.2)
            label_font.setBold(i == 6)
            p.setFont(label_font)
            p.drawText(QRectF(left + slot * i, h - 18.0, slot, 16.0),
                       Qt.AlignmentFlag.AlignCenter, days[i])
        p.end()


class JobCard(QFrame):
    def __init__(self, job, window):
        super().__init__()
        self.job = job
        self.setObjectName("jobCard")
        add_shadow(self, blur=22, dy=7, alpha=50)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(22, 18, 22, 18)
        self.layout.setSpacing(10)
        options = job["options"]
        profile = options.get("profile", DEFAULTS["profile"])
        audio = "Audio" in profile
        top = QHBoxLayout()
        top.setSpacing(13)
        self.media_tile = cover_tile("music" if audio else "film", "orange" if audio else "blue")
        top.addWidget(self.media_tile, 0, Qt.AlignmentFlag.AlignTop)
        self.title = label(job["url"], "jobTitle", True)
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        top.addWidget(self.title, 1)
        self.badge = label("", "badge")
        top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        self.layout.addLayout(top)
        summary = profile.replace("Best video + best audio", "Video · Best available")
        self.summary = label(summary, "muted")
        self.layout.addWidget(self.summary)
        self.progress = SmoothProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        self.layout.addWidget(self.progress)
        bottom = QHBoxLayout()
        self.transfer = label("Waiting to start", "muted")
        self.transfer.setWordWrap(True)
        bottom.addWidget(self.transfer, 1)
        ident = job["id"]
        self.pause = button("Pause", lambda: window.queue.pause(ident), "small", "pause", "amber")
        self.cancel = button("Cancel", lambda: window.queue.cancel(ident), "small", "close", "coral")
        self.retry = button("Retry", lambda: window.retry_job(ident), "small", "refresh", "blue")
        self.folder = button("Show folder", lambda: window.open_job_folder(ident), "small", "folder", "amber")
        for w in (self.pause, self.cancel, self.retry, self.folder):
            bottom.addWidget(w)
        self.layout.addLayout(bottom)
        self.state(job["state"])

    def state(self, state):
        self.badge.setText({"Running": "Downloading", "Queued": "Waiting"}.get(state, state))
        self.badge.setProperty("status", "error" if state == "Failed" else
                               "success" if state == "Completed" else
                               "paused" if state == "Paused" else "neutral")
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)
        self.pause.setVisible(state in ("Running", "Paused") and os.name == "posix")
        self.pause.setText("Resume" if state == "Paused" else "Pause")
        apply_symbol(self.pause, "play" if state == "Paused" else "pause", "amber", 18)
        self.cancel.setVisible(state in ("Queued", "Running", "Paused"))
        self.retry.setVisible(state in ("Failed", "Cancelled", "Interrupted"))
        self.folder.setVisible(state == "Completed")
        if state == "Completed":
            self.progress.setRange(0, 1000)
            self.progress.setValue(1000)
            self.transfer.setText("Saved to your folder")
        elif state == "Queued":
            self.progress.setRange(0, 1000)
            self.progress.setValue(0)
            self.title.setText(self.job["url"])
            self.transfer.setText("Waiting to start")
        elif state in ("Failed", "Cancelled", "Interrupted"):
            if self.progress.maximum() == 0:
                self.progress.setRange(0, 1000)
                self.progress.setValue(0)
            self.transfer.setText("Could not finish. Open Activity for details." if state == "Failed"
                                  else "Partial files are kept. Retry to continue.")
        elif state == "Paused":
            self.transfer.setText("Paused · your progress is kept")
        elif state == "Cancelling":
            self.transfer.setText("Stopping safely…")


class Window(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.saved = store.settings()
        self.sound = SoundEffects(self)
        self.fields = {}
        self.job_widgets = {}
        self._clock_labels = []
        self._hero_stats = {}
        self._hero_tiles = []
        self._page_heroes = {}
        self._job_states = {}
        self._transient_anims = []
        self._page_fx = None
        self._ui_ready = False
        self._startup_done = False
        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(15000)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start()
        self.theme_name = "Dark" if self.saved.get("theme") == "Dark" else "Light"
        self.c = PALETTES[self.theme_name]
        self.setWindowTitle("TubeCraft")
        self.setWindowIcon(QIcon(str(resource("assets/tubecraft.svg"))))
        self.resize(1260, 920)
        self.setMinimumSize(900, 650)
        self.queue = Queue(store, self.saved["concurrency"], self)
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.persist)

        shell = Backdrop()
        self.backdrop = shell
        self.backdrop.set_palette(self.theme_name)
        main = QHBoxLayout(shell)
        main.setContentsMargins(18, 18, 18, 18)
        main.setSpacing(14)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        add_shadow(side, blur=36, dy=12, alpha=78)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(18, 22, 18, 18)
        sl.setSpacing(0)
        brand_row = QHBoxLayout()
        brand_row.setSpacing(11)
        brand_mark = symbol_tile("download", "coral", 46)
        brand_mark.setAccessibleName("TubeCraft")
        brand_row.addWidget(brand_mark)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_text.addWidget(label("TubeCraft", "brand"))
        brand_text.addWidget(label("A little more yours.", "sidebarTag", True))
        brand_row.addLayout(brand_text, 1)
        sl.addLayout(brand_row)
        sl.addSpacing(24)
        sl.addWidget(label("WORKSPACE", "navSection"))
        sl.addSpacing(8)
        self.nav = NavList()
        self.nav.setAccessibleName("Main navigation")
        self.nav.setObjectName("navigation")
        self.nav.setIconSize(QSize(32, 32))
        self.nav.setSpacing(0)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.addItems([name for name, _page in NAV_PAGES])
        sl.addWidget(self.nav, 1)
        sl.addSpacing(10)
        side_card = QFrame()
        side_card.setObjectName("sideCard")
        scl = QVBoxLayout(side_card)
        scl.setContentsMargins(13, 11, 13, 11)
        scl.setSpacing(6)
        status_row = QHBoxLayout()
        status_row.setSpacing(7)
        status_row.addWidget(symbol_tile("shield", "mint", 20))
        status_row.addWidget(label("Local & private", "sideTitle"), 1)
        scl.addLayout(status_row)
        scl.addWidget(label("No account. No telemetry.", "sideMuted", True))
        rule = QFrame()
        rule.setObjectName("sideRule")
        rule.setFixedHeight(1)
        scl.addWidget(rule)
        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)
        meta_row.addWidget(label(f"TubeCraft {__version__}", "versionPill"))
        meta_row.addStretch()
        scl.addLayout(meta_row)
        self.theme_quick = button("Light mode", self.toggle_theme, "ghostPill", "sun", "amber")
        self.theme_quick.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        scl.addWidget(self.theme_quick)
        sl.addWidget(side_card)
        main.addWidget(side)
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(4, 4, 8, 4)
        cl.setSpacing(12)
        self.warning = QFrame()
        self.warning.setObjectName("warning")
        wl = QHBoxLayout(self.warning)
        wl.setContentsMargins(12, 8, 12, 8)
        wl.setSpacing(10)
        wl.addWidget(symbol_tile("alert", "amber", 26))
        self.warning_text = label("", wrap=True)
        wl.addWidget(self.warning_text, 1)
        wl.addWidget(button("Set up", self.fix_dependencies, "small", "wrench", "amber"))
        cl.addWidget(self.warning)
        self.pages = QStackedWidget()
        cl.addWidget(self.pages, 1)
        main.addWidget(content, 1)
        self.setCentralWidget(shell)
        self.toast = Toast(self, self)
        self.build_download()
        self.build_queue()
        self.build_history()
        self.build_settings()
        self.build_log()
        self.build_music()
        from tubecraft.import_ui import PlaylistImportPage
        self.playlist_import = PlaylistImportPage(self)
        self.spotify_import = self.playlist_import  # Saved import compatibility.
        self.music_tabs.addTab(self.playlist_import, symbol_icon("playlist", "pink", 18), "Bring your playlist")
        self.music_import_timer = QTimer(self)
        self.music_import_timer.setSingleShot(True)
        self.music_import_timer.setInterval(650)
        self.music_import_timer.timeout.connect(self.auto_import_playlist)
        self.music_urls.textChanged.connect(lambda: self.music_import_timer.start())
        self.nav.currentRowChanged.connect(self.nav_changed)
        self.music_tabs.currentChanged.connect(self._music_tab_changed)
        self.nav.setCurrentRow(0)
        self.queue.changed.connect(self.job_state)
        self.queue.progress.connect(self.job_progress)
        self.queue.item.connect(self.job_item)
        self.queue.log.connect(self.log.appendPlainText)
        self.queue.history_changed.connect(self.refresh_history)
        self.queue.lyrics_status.connect(self.show_lyrics_status)
        for ident in self.queue.jobs:
            self.add_queue_row(ident)
        self.refresh_history()
        self.refresh_queue()
        for field in self.fields.values():
            if isinstance(field, QLineEdit):
                field.textChanged.connect(self.edited)
            elif isinstance(field, QComboBox):
                field.currentIndexChanged.connect(self.edited)
            elif isinstance(field, QCheckBox):
                field.toggled.connect(self.edited)
        self.update_choices()
        self.apply_theme()
        self.check_dependencies()
        self._ui_ready = True

    def showEvent(self, event):
        super().showEvent(event)
        if not self._startup_done:
            self._startup_done = True
            QTimer.singleShot(0, lambda: self._animate_page(self.pages.currentIndex()))

    def navigate(self, page):
        if page == 6:  # Older code/extensions used a separate import page.
            self.music_tabs.setCurrentIndex(1)
            page = 5
        self.nav.setCurrentRow(next(row for row, (_name, index) in enumerate(NAV_PAGES) if index == page))

    def nav_changed(self, row):
        page_index = None
        if 0 <= row < len(NAV_PAGES):
            page_index = NAV_PAGES[row][1]
            previous = self.pages.currentIndex()
            self._cancel_page_transition()
            outgoing = (self.pages.grab() if self.motion_enabled() and self.isVisible()
                        and previous != page_index else None)
            self.pages.setCurrentIndex(page_index)
            self._animate_page(page_index, outgoing, 1 if page_index > previous else -1)
        self.update_nav_icons()
        if getattr(self, "_ui_ready", False):
            self.sound.play("nav")

    def motion_enabled(self):
        field = self.fields.get("animations")
        if field is not None:
            return bool(field.isChecked())
        return bool(self.saved.get("animations", True))

    def _music_tab_changed(self, _index):
        if self._ui_ready and self.pages.currentIndex() == 5:
            self._animate_page(5)
            self.sound.play("nav")

    def apply_motion(self):
        enabled = self.motion_enabled()
        if hasattr(self, "backdrop"):
            self.backdrop.set_motion(enabled)
        for tile in getattr(self, "_hero_tiles", []):
            tile.set_motion(enabled)
        if hasattr(self, "week_chart"):
            self.week_chart.set_motion(enabled)
        if hasattr(self, "wave_banner"):
            self.wave_banner.set_motion(enabled)
        if hasattr(self, "nav"):
            self.nav.set_motion(enabled)
        for toggle in self.findChildren(Toggle):
            toggle.set_motion_check(self.motion_enabled)
        for bar in self.findChildren(SmoothProgressBar):
            bar.sync_motion()
        if not enabled:
            for control in self.findChildren(MotionButton):
                control.settle()
            for counter in self.findChildren(MotionCounter):
                counter.settle()
        importer = getattr(self, "playlist_import", None)
        if importer is not None:
            importer.progress_ring.set_motion(enabled)
        if not enabled:
            for anim, cleanup in list(getattr(self, "_transient_anims", [])):
                anim.stop()
                cleanup()
            self._cancel_page_transition()
            if hasattr(self, "toast") and self.toast.isVisible():
                self.toast.stop_animations()
                self.toast._effect.setOpacity(1.0)

    def _cancel_page_transition(self):
        if self._page_fx is not None:
            layer = self._page_fx
            self._page_fx = None
            layer.anim.stop()
            layer.hide()
            layer.deleteLater()
            if self.pages.currentIndex() == 4:
                self.week_chart._progress = 1.0
                self.week_chart.update()

    def _animate_page(self, page_index, outgoing=None, direction=1):
        page = self.pages.widget(page_index)
        if page is None:
            return
        self._cancel_page_transition()
        hero = self._page_heroes.get(page_index)
        if not self.motion_enabled() or not self.isVisible():
            return
        if page_index == 4 and hasattr(self, "week_chart"):
            self.week_chart.set_data(self.week_chart.counts, self.c, animate=True)
            if self.week_chart._anim is not None:
                self.week_chart._anim.stop()
        page.layout().activate()
        incoming = self.pages.grab()
        background = backdrop_snapshot(self.pages, self.backdrop)
        # Split the cached page between visible cards: each section settles a
        # little after the preceding one, without moving any real controls.
        height = self.pages.height()
        starts = []
        for frame in page.findChildren(QFrame):
            if frame.objectName() not in ("pageHero", "card", "dock", "pulseCard", "waveBanner"):
                continue
            if frame.isVisible():
                top = frame.mapTo(self.pages, QPoint(0, 0)).y()
                if 0 < top < height - 35:
                    starts.append(max(0, top - 8))
        cuts = [0]
        for top in sorted(set(starts)):
            if top - cuts[-1] > 45:
                cuts.append(top)
            if len(cuts) == 5:
                break
        cuts.append(height)
        layer = PageTransition(self.pages, background, incoming, outgoing, cuts, direction)

        def cleanup():
            if self._page_fx is layer:
                self._page_fx = None
            layer.hide()
            layer.deleteLater()
            if page_index == 4 and self.motion_enabled() and self.pages.currentIndex() == 4:
                self.week_chart.set_data(self.week_chart.counts, self.c, animate=True)

        layer.anim.finished.connect(cleanup)
        layer.interrupted.connect(self._cancel_page_transition)
        self._page_fx = layer
        layer.show()
        layer.raise_()
        layer.anim.start()
        if hero is not None:
            hero.pulse()

    def notify(self, text, symbol="check", tone="mint"):
        toast = getattr(self, "toast", None)
        if toast is not None and self.isVisible():
            toast.show_message(text, symbol, tone)

    def _pulse_tile(self, widget):
        if not self.motion_enabled() or not widget.isVisible():
            return
        layer = AccentPulse(widget)
        anim = layer.anim

        def cleanup():
            entry = (anim, cleanup)
            if entry in self._transient_anims:
                self._transient_anims.remove(entry)
            layer.hide()
            layer.deleteLater()

        anim.finished.connect(cleanup)
        self._transient_anims.append((anim, cleanup))
        layer.show()
        layer.raise_()
        anim.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_page_fx"):
            self._cancel_page_transition()
        toast = getattr(self, "toast", None)
        if toast is not None and toast.isVisible():
            toast.reposition()

    def update_nav_icons(self):
        if not hasattr(self, "nav"):
            return
        current = self.nav.currentRow()
        for row, (name, _page) in enumerate(NAV_PAGES):
            item = self.nav.item(row)
            if item is None:
                continue
            item.setIcon(nav_tile_icon(name, 32, selected=row == current))

    def update_clock(self):
        text = time.strftime("%I:%M %p").lstrip("0")
        for clock in getattr(self, "_clock_labels", []):
            clock.setText(text)

    def set_stat(self, key, text):
        stat = getattr(self, "_hero_stats", {}).get(key)
        if stat is not None:
            stat.setText(text)

    def toggle_theme(self):
        combo = self.fields.get("theme")
        if combo is None:
            return
        target = "Light" if combo.currentData() == "Dark" else "Dark"
        self.set_theme(target)

    def set_theme(self, target):
        combo = self.fields.get("theme")
        if combo is None:
            return
        index = combo.findData(target)
        if index >= 0:
            combo.setCurrentIndex(index)
        self.apply_theme()

    def page(self, title, description):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        index = self.pages.count()
        section = PAGE_EYEBROWS.get(index, "WORKSPACE")
        symbol, tone = PAGE_SYMBOLS.get(index, ("sparkles", "mint"))
        hero = QFrame()
        hero.setObjectName("pageHero")
        add_shadow(hero, blur=24, dy=7, alpha=46)
        header = QHBoxLayout(hero)
        header.setContentsMargins(16, 10, 16, 11)
        header.setSpacing(14)
        hero_tile = HeroTile(symbol, tone, 50, 5)
        self._hero_tiles.append(hero_tile)
        self._page_heroes[index] = hero_tile
        header.addWidget(hero_tile, 0, Qt.AlignmentFlag.AlignVCenter)
        text = QVBoxLayout()
        text.setSpacing(0)
        pill_row = QHBoxLayout()
        pill_row.setSpacing(7)
        pill_row.addWidget(label("●  " + section, "eyebrowPill"), 0, Qt.AlignmentFlag.AlignLeft)
        pill_row.addStretch()
        for key, stat_symbol, stat_tone in PAGE_STATS.get(index, []):
            stat, stat_value = stat_pill(stat_symbol, stat_tone, "—")
            self._hero_stats[key] = stat_value
            pill_row.addWidget(stat)
        clock_pill = QFrame()
        clock_pill.setObjectName("topPill")
        clock_layout = QHBoxLayout(clock_pill)
        clock_layout.setContentsMargins(4, 3, 10, 3)
        clock_layout.setSpacing(6)
        clock_layout.addWidget(symbol_tile("clock", "blue", 20))
        clock = label(time.strftime("%I:%M %p").lstrip("0"), "clockText")
        self._clock_labels.append(clock)
        clock_layout.addWidget(clock)
        pill_row.addWidget(clock_pill)
        text.addLayout(pill_row)
        text.addSpacing(7)
        text.addWidget(label(title, "heading"))
        text.addSpacing(2)
        text.addWidget(label(description, "pageSub", True))
        header.addLayout(text, 1)
        layout.addWidget(hero)
        self.pages.addWidget(page)
        return layout

    def select(self, key, choices, current=None):
        combo = QComboBox()
        combo.setMinimumHeight(42)
        combo.setAccessibleName(key.replace("_", " "))
        for text, value in (choices.items() if isinstance(choices, dict) else ((s, s) for s in choices)):
            combo.addItem(text, value)
        value = self.saved.get(key) if current is None else current
        index = combo.findData(value)
        combo.setCurrentIndex(max(0, index))
        self.fields[key] = combo
        return combo

    def toggle(self, key, title, description, parent, row=None, col=0, symbol=None, tone="mint"):
        box = QFrame()
        box.setObjectName("optionRow")
        layout = QHBoxLayout(box)
        layout.setContentsMargins(13, 10, 13, 10)
        layout.setSpacing(12)
        if symbol:
            layout.addWidget(symbol_tile(symbol, tone, 28), 0, Qt.AlignmentFlag.AlignVCenter)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label(title, "optionTitle"))
        text.addWidget(label(description, "muted", True))
        layout.addLayout(text, 1)
        switch = Toggle(title)
        switch.setChecked(bool(self.saved.get(key)))
        switch.toggled.connect(lambda checked, name=key: self._toggle_sound(name, checked))
        self.fields[key] = switch
        layout.addWidget(switch, 0, Qt.AlignmentFlag.AlignVCenter)
        if row is None:
            parent.addWidget(box)
        else:
            parent.addWidget(box, row, col)
        return box

    def _toggle_sound(self, key, checked):
        if key == "sounds" and not checked:
            return
        self.sound.play("toggle")
        if key == "animations":
            self.apply_motion()

    def build_download(self):
        layout = self.page("Make it yours.", "Save a video or just the audio. No commands. No guesswork.")
        body = scroll_body(layout)
        source, sl = card("1   Add your links", symbol="link", tone="coral")
        sl.setSpacing(11)
        source_top = QHBoxLayout()
        source_top.setSpacing(8)
        source_top.addWidget(label("Videos, playlists or channels. One link per line.", "muted"), 1)
        source_top.addWidget(button("Import list", self.import_batch, "small", "import", "blue"))
        source_top.addWidget(button("Paste links", self.paste_links, "small", "paste", "mint"))
        sl.addLayout(source_top)
        self.urls = QPlainTextEdit()
        self.urls.setAccessibleName("Video or audio links")
        self.urls.setPlaceholderText("Paste a link here…")
        self.urls.setFixedHeight(82)
        self.urls.textChanged.connect(self.source_changed)
        sl.addWidget(self.urls)
        self.source_note = label("You can add more than one link.", "muted")
        sl.addWidget(self.source_note)
        body.addWidget(source)

        output, ol = card("2   Choose what to save", symbol="film", tone="blue")
        segmented = QFrame()
        segmented.setObjectName("segmented")
        mode = QHBoxLayout(segmented)
        mode.setContentsMargins(4, 4, 4, 4)
        mode.setSpacing(4)
        self.video_button = button("Video + audio", lambda: self.set_media("Video"), "segment", "film", "blue")
        self.audio_button = button("Audio only", lambda: self.set_media("Audio"), "segment", "headphones", "orange")
        for b in (self.video_button, self.audio_button):
            b.setCheckable(True)
            b.setMinimumHeight(58)
            mode.addWidget(b, 1)
        ol.addWidget(segmented)
        self.media_type = self.saved["media_type"]
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        self.quality_label = label("Quality", "optionLabel")
        grid.addWidget(self.quality_label, 0, 0)
        grid.addWidget(label("File format", "optionLabel"), 0, 1)
        self.quality = self.select("video_quality", VIDEO_QUALITIES)
        self.video_format = self.select("video_container", VIDEO_CONTAINERS)
        self.audio_format = self.select("audio_format", AUDIO_FORMATS)
        self.format_stack = QStackedWidget()
        self.format_stack.addWidget(self.video_format)
        self.format_stack.addWidget(self.audio_format)
        grid.addWidget(self.quality, 1, 0)
        grid.addWidget(self.format_stack, 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        ol.addLayout(grid)
        self.format_hint = label("", "muted", True)
        ol.addWidget(self.format_hint)
        body.addWidget(output)

        extras, el = card("3   The finishing touches", symbol="sparkles", tone="mint")
        toggles = QGridLayout()
        toggles.setHorizontalSpacing(12)
        toggles.setVerticalSpacing(12)
        toggles.setColumnStretch(0, 1)
        toggles.setColumnStretch(1, 1)
        self.toggle("thumbnail", "Embed cover art", "Put the thumbnail inside the file.", toggles, 0, 0,
                    symbol="image", tone="amber")
        self.toggle("keep_thumbnail", "Save thumbnail", "Keep a separate image beside the file.", toggles, 0, 1,
                    symbol="image", tone="pink")
        self.subtitle_box = self.toggle("subtitles", "Include subtitles", "Embed them when available.",
                                        toggles, 1, 0, symbol="captions", tone="indigo")
        self.toggle("metadata", "Keep media details", "Save the title, creator and chapters.", toggles, 1, 1,
                    symbol="save", tone="mint")
        self.lyrics_box = self.toggle("include_lyrics", "Include lyrics",
                                      "Save optional LRCLIB .lrc / .txt beside audio.", toggles, 2, 0,
                                      symbol="music", tone="orange")
        el.addLayout(toggles)
        self.language_row = QWidget()
        language_layout = QVBoxLayout(self.language_row)
        language_layout.setContentsMargins(0, 0, 0, 0)
        language_layout.setSpacing(12)
        language_tile = QFrame()
        language_tile.setObjectName("optionRow")
        lr = QHBoxLayout(language_tile)
        lr.setContentsMargins(13, 10, 13, 10)
        lr.setSpacing(12)
        lr.addWidget(label("Subtitle language", "optionLabel"))
        lr.addWidget(self.select("languages", LANGUAGES), 1)
        language_layout.addWidget(language_tile)
        self.toggle("auto_subs", "Automatic captions", "Use them if published subtitles are missing.",
                    language_layout, symbol="captions", tone="teal")
        el.addWidget(self.language_row)
        body.addWidget(extras)

        body.addStretch()

        dock = QFrame()
        dock.setObjectName("dock")
        add_shadow(dock, blur=30, dy=10, alpha=78)
        dl = QVBoxLayout(dock)
        dl.setContentsMargins(18, 12, 18, 14)
        dl.setSpacing(10)
        folder_row = QHBoxLayout()
        folder_row.setSpacing(10)
        folder_row.addWidget(label("Save to", "optionLabel"))
        self.folder_display = QLineEdit(self.saved["folder"])
        self.folder_display.setReadOnly(True)
        self.folder_display.setAccessibleName("Download folder")
        self.fields["folder"] = self.folder_display
        folder_row.addWidget(self.folder_display, 1)
        folder_row.addWidget(button("Change folder", self.choose_folder, "small", "folder", "amber"))
        dl.addLayout(folder_row)
        footer = QHBoxLayout()
        footer.setSpacing(12)
        info = QVBoxLayout()
        info.setSpacing(2)
        self.review = label("", "review")
        info.addWidget(self.review)
        info.addWidget(label("Files stay on your device.", "muted"))
        footer.addLayout(info, 1)
        self.download_button = button("Download", self.enqueue, "primary", "download", "coral")
        self.download_button.setMinimumSize(176, 48)
        footer.addWidget(self.download_button)
        dl.addLayout(footer)
        layout.addWidget(dock)

    def build_queue(self):
        layout = self.page("Your downloads", "A clear view of what is downloading, waiting or ready.")
        topbar = QFrame()
        topbar.setObjectName("inlinePanel")
        tl = QHBoxLayout(topbar)
        tl.setContentsMargins(12, 7, 10, 7)
        tl.setSpacing(9)
        tl.addWidget(symbol_tile("gauge", "blue", 26))
        self.queue_count = label("", "summary")
        tl.addWidget(self.queue_count)
        tl.addStretch(1)
        self.queue_filter = QComboBox()
        self.queue_filter.addItems(["All downloads", "In progress", "Finished", "Needs attention"])
        self.queue_filter.setMinimumWidth(168)
        self.queue_filter.currentIndexChanged.connect(self.refresh_queue)
        tl.addWidget(self.queue_filter)
        tl.addWidget(button("New download", lambda: self.navigate(0), "small", "plus", "coral"))
        layout.addWidget(topbar)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.queue_body = QWidget()
        self.queue_layout = QVBoxLayout(self.queue_body)
        self.queue_layout.setContentsMargins(8, 8, 18, 16)
        self.queue_layout.setSpacing(14)
        self.queue_empty = label("Nothing here yet.\nAdd a link and your downloads will appear here.", "empty", True)
        self.queue_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.queue_layout.addWidget(self.queue_empty, 1)
        self.queue_layout.addStretch()
        area.setWidget(self.queue_body)
        layout.addWidget(area, 1)

    def build_history(self):
        layout = self.page("Your library", "Everything you have saved, ready to open.")
        topbar = QFrame()
        topbar.setObjectName("inlinePanel")
        top = QHBoxLayout(topbar)
        top.setContentsMargins(10, 8, 10, 8)
        top.setSpacing(8)
        self.history_search = QLineEdit()
        self.history_search.setPlaceholderText("Find a saved download…")
        self.history_search.setClearButtonEnabled(True)
        self.history_search.addAction(symbol_icon("search", "indigo", 20),
                                      QLineEdit.ActionPosition.LeadingPosition)
        self.history_search.setMinimumHeight(40)
        self.history_search.textChanged.connect(self.filter_history)
        top.addWidget(self.history_search, 1)
        top.addWidget(button("Open file", self.open_history_file, "small", "play", "mint"))
        top.addWidget(button("Show folder", lambda: self.open_history_file(folder=True), "small", "folder", "amber"))
        layout.addWidget(topbar)
        milestone_bar = QFrame()
        milestone_bar.setObjectName("milestoneBar")
        ml = QHBoxLayout(milestone_bar)
        ml.setContentsMargins(12, 9, 12, 9)
        ml.setSpacing(8)
        self.milestones = []
        for title, symbol, tone, threshold in (
                ("First save", "download", "mint", 1), ("Rising", "library", "blue", 5),
                ("Collector", "sparkles", "amber", 25), ("Century", "check", "pink", 100)):
            tile = QFrame()
            tile.setObjectName("milestoneTile")
            tile.setProperty("tone", tone)
            tile.setProperty("unlocked", "false")
            tile_layout = QHBoxLayout(tile)
            tile_layout.setContentsMargins(8, 6, 10, 6)
            tile_layout.setSpacing(8)
            icon = symbol_tile(symbol, "slate", 26)
            tile_layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)
            tile_text = QVBoxLayout()
            tile_text.setSpacing(0)
            tile_text.addWidget(label(title, "milestoneTitle"))
            caption = label(f"0 / {threshold}", "milestoneCaption")
            tile_text.addWidget(caption)
            tile_layout.addLayout(tile_text, 1)
            ml.addWidget(tile, 1)
            self.milestones.append({"tile": tile, "icon": icon, "symbol": symbol, "tone": tone,
                                    "caption": caption, "threshold": threshold})
        layout.addWidget(milestone_bar)
        self.history_empty = label("Your saved files will live here.\nFinish your first download to get started.", "empty", True)
        self.history_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.history_empty, 1)
        self.history_table = QTableWidget(0, 3)
        self.history_table.setHorizontalHeaderLabels(["Name", "Location", "Saved"])
        self.history_table.verticalHeader().hide()
        self.history_table.setShowGrid(False)
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header = self.history_table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.cellDoubleClicked.connect(lambda *_: self.open_history_file())
        self.history_wrap = QFrame()
        self.history_wrap.setObjectName("tableWrap")
        add_shadow(self.history_wrap, blur=26, dy=8, alpha=48)
        wrap_layout = QVBoxLayout(self.history_wrap)
        wrap_layout.setContentsMargins(1, 1, 1, 1)
        wrap_layout.addWidget(self.history_table)
        layout.addWidget(self.history_wrap, 1)

    def preference(self, parent, title, widget, description="", symbol=None, tone="mint"):
        box = QFrame()
        box.setObjectName("optionRow")
        row = QHBoxLayout(box)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(13)
        if symbol:
            row.addWidget(symbol_tile(symbol, tone, 28), 0, Qt.AlignmentFlag.AlignVCenter)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label(title, "optionTitle"))
        if description:
            text.addWidget(label(description, "muted", True))
        row.addLayout(text, 1)
        widget.setMinimumWidth(170)
        row.addWidget(widget)
        parent.addWidget(box)

    def build_settings(self):
        layout = self.page("A few preferences", "Simple choices. Remembered automatically.")
        body = scroll_body(layout)
        general, gl = card("Make yourself at home", symbol="sliders", tone="indigo")
        self.preference(gl, "Appearance", self.select("theme", ["Dark", "Light"]),
                        symbol="sun", tone="amber")
        preview = QFrame()
        preview.setObjectName("optionRow")
        preview_row = QHBoxLayout(preview)
        preview_row.setContentsMargins(14, 8, 14, 8)
        preview_row.setSpacing(10)
        preview_row.addWidget(label("Quick theme", "optionTitle"))
        preview_row.addStretch(1)
        self.theme_cards = {}
        for theme_name in ("Dark", "Light"):
            theme_card = MotionButton(theme_name)
            theme_card.setObjectName("themeCard")
            theme_card.setProperty("themeName", theme_name)
            theme_card.setProperty("active", "false")
            theme_card.setCursor(Qt.CursorShape.PointingHandCursor)
            theme_card.setMinimumWidth(132)
            theme_card.setToolTip(f"Switch to {theme_name.lower()} mode")
            apply_symbol(theme_card, "moon" if theme_name == "Dark" else "sun",
                         "indigo" if theme_name == "Dark" else "amber", 18)
            theme_card.clicked.connect(lambda _=False, target=theme_name: self.set_theme(target))
            theme_card.clicked.connect(lambda _checked=False: self.sound.play("toggle"))
            preview_row.addWidget(theme_card)
            self.theme_cards[theme_name] = theme_card
        gl.addWidget(preview)
        self.toggle("sounds", "Interface sounds", "Soft glass taps, navigation blips and completion chimes.",
                    gl, symbol="volume", tone="amber")
        self.toggle("animations", "Smooth animations", "Gentle motion for pages, charts, rings and controls.",
                    gl, symbol="sparkles", tone="mint")
        self.preference(gl, "Download at once", self.select("concurrency", {"1 download": 1, "2 downloads": 2,
                            "3 downloads": 3, "4 downloads": 4}),
                        "Paused downloads keep their place.", symbol="download", tone="blue")
        self.preference(gl, "File names", self.select("name_style", list(TEMPLATES)),
                        symbol="captions", tone="teal")
        body.addWidget(general)
        downloads, dl = card("Download preferences", symbol="download", tone="blue")
        self.preference(dl, "Playlist size", self.select("items", PLAYLISTS),
                        "Applies when a link contains more than one video.", symbol="playlist", tone="pink")
        self.preference(dl, "Speed limit", self.select("rate", RATES), "Limit each download, or leave it unlimited.",
                        symbol="gauge", tone="indigo")
        browsers = {"Do not use cookies": "", "Firefox": "firefox", "Chrome": "chrome",
                    "Chromium": "chromium", "Brave": "brave", "Edge": "edge", "Vivaldi": "vivaldi"}
        self.preference(dl, "Browser sign-in", self.select("cookies", browsers),
                        "Only choose this for content you can access in that browser.", symbol="globe", tone="green")
        self.saved["remove_sponsors"] = bool(self.saved["sponsor"])
        self.toggle("remove_sponsors", "Skip sponsored segments", "Uses community SponsorBlock data when available.",
                    dl, symbol="shield", tone="green")
        body.addWidget(downloads)
        tools, tl = card("Media tools", symbol="wrench", tone="mint")
        self.dependency_label = label("", "statusBox", True)
        tl.addWidget(self.dependency_label)
        tr = QHBoxLayout()
        tr.setSpacing(8)
        tr.addWidget(button("Choose ffmpeg folder", self.choose_ffmpeg, "small", "folder", "amber"))
        tr.addWidget(button("Use automatic detection", self.reset_ffmpeg, "small", "sparkles", "blue"))
        tr.addWidget(button("Check again", self.check_dependencies, "small", "refresh", "mint"))
        tr.addStretch()
        tl.addLayout(tr)
        body.addWidget(tools)
        about, al = card("TubeCraft", "Built for a quieter way to download. No telemetry. No cloud account.",
                         symbol="info", tone="slate")
        al.addWidget(label(f"Version {__version__} · Python + PySide6 · Powered by yt-dlp", "muted", True))
        link = QLabel(f'<a href="{UPSTREAM}">yt-dlp upstream and supported sites</a>')
        link.setOpenExternalLinks(True)
        self.upstream_link = link
        al.addWidget(link)
        al.addWidget(label("Only save content you are authorized to download. Browser access depends on "
                           "profile permissions and an unlocked keyring. TubeCraft is independent of yt-dlp and ArtCraft.",
                           "muted", True))
        body.addWidget(about)
        body.addStretch()

    def build_log(self):
        layout = self.page("Activity", "If something does not work, the details are here.")
        topbar = QFrame()
        topbar.setObjectName("inlinePanel")
        row = QHBoxLayout(topbar)
        row.setContentsMargins(14, 8, 10, 8)
        row.setSpacing(8)
        row.addWidget(label("Actual output from the download engine.", "muted"), 1)
        row.addWidget(button("Save activity", self.save_log, "small", "save", "mint"))
        row.addWidget(button("Clear", lambda: self.log.clear(), "small", "trash", "coral"))
        layout.addWidget(topbar)
        banner = WaveBanner()
        self.wave_banner = banner
        add_shadow(banner, blur=24, dy=7, alpha=44)
        banner_row = QHBoxLayout(banner)
        banner_row.setContentsMargins(26, 12, 26, 14)
        banner_row.setSpacing(16)
        self.pulse_labels = {}
        for key, title in (("done", "Finished"), ("active", "In progress"),
                           ("attention", "Needs attention"), ("files", "Files saved")):
            column = QVBoxLayout()
            column.setSpacing(0)
            column.setAlignment(Qt.AlignmentFlag.AlignCenter)
            caption = label(title, "bannerLabel")
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            value = label("0", "bannerValue")
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.pulse_labels[key] = value
            column.addWidget(caption)
            column.addWidget(value)
            banner_row.addLayout(column, 1)
        layout.addWidget(banner)
        pulse = QFrame()
        pulse.setObjectName("pulseCard")
        add_shadow(pulse, blur=24, dy=7, alpha=46)
        pl = QVBoxLayout(pulse)
        pl.setContentsMargins(20, 11, 20, 11)
        pl.setSpacing(4)
        pulse_head = QHBoxLayout()
        pulse_head.setSpacing(9)
        pulse_head.addWidget(symbol_tile("activity", "mint", 26))
        pulse_head.addWidget(label("Download pulse", "pulseTitle"))
        pulse_head.addStretch()
        pulse_head.addWidget(label("Saved over the last 7 days", "pickHint"))
        pl.addLayout(pulse_head)
        self.week_chart = WeekChart()
        self.week_chart.setMinimumHeight(92)
        pl.addWidget(self.week_chart, 1)
        layout.addWidget(pulse)
        self.log = QPlainTextEdit()
        self.log.setObjectName("console")
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Download activity will appear here.")
        self.log.document().setMaximumBlockCount(10000)
        layout.addWidget(self.log, 1)

    def build_music(self):
        outer = self.page("Your music corner.", "Save individual tracks or bring a playlist from your music platform.")
        self.music_tabs = QTabWidget()
        self.music_tabs.setAccessibleName("Music: tracks or playlist")
        self.music_tabs.setIconSize(QSize(18, 18))
        outer.addWidget(self.music_tabs, 1)
        tracks_tab = QWidget()
        layout = QVBoxLayout(tracks_tab)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(14)
        self.music_tabs.addTab(tracks_tab, symbol_icon("music", "orange", 18), "Tracks && links")
        body = scroll_body(layout)
        source, sl = card("1   Add music links", symbol="music", tone="orange")
        providers = QHBoxLayout()
        providers.setSpacing(8)
        providers.addWidget(provider_chip("YouTube Music", "music", "coral"))
        providers.addWidget(provider_chip("SoundCloud", "cloud", "orange"))
        providers.addWidget(provider_chip("Spotify · import", "sparkles", "green"))
        providers.addStretch()
        sl.addLayout(providers)
        links_row = QHBoxLayout()
        links_row.setSpacing(8)
        links_row.addWidget(label("Paste links or import a text list.", "muted"), 1)
        links_row.addWidget(button("Paste links", self.paste_music_links, "small", "paste", "mint"))
        links_row.addWidget(button("Import list", self.import_music_batch, "small", "import", "blue"))
        sl.addLayout(links_row)
        self.music_urls = QPlainTextEdit()
        self.music_urls.setAccessibleName("Music links from YouTube Music, SoundCloud or Spotify")
        self.music_urls.setPlaceholderText(
            "https://music.youtube.com/watch?v=…\nhttps://soundcloud.com/artist/track\nhttps://open.spotify.com/track/…")
        self.music_urls.setFixedHeight(110)
        self.music_urls.textChanged.connect(self.music_source_changed)
        sl.addWidget(self.music_urls)
        self.music_note = label("Tracks and playlists welcome. One link per line.", "muted", True)
        sl.addWidget(self.music_note)
        self.music_picker = QFrame()
        self.music_picker.setObjectName("singlePicker")
        self.music_picker_layout = QVBoxLayout(self.music_picker)
        self.music_picker_layout.setContentsMargins(12, 10, 12, 10)
        self.music_picker_layout.setSpacing(8)
        self.music_pick_buttons = []
        self.music_picker.setVisible(False)
        sl.addWidget(self.music_picker)
        body.addWidget(source)
        options, ol = card("2   Make it your own", symbol="sliders", tone="indigo")
        row = QHBoxLayout()
        row.addWidget(label("Audio format", "optionTitle"))
        row.addWidget(self.select("music_format", AUDIO_FORMATS), 1)
        ol.addLayout(row)
        self.music_hint = label("", "muted", True)
        ol.addWidget(self.music_hint)
        grid = QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.toggle("music_thumbnail", "Include cover art", "Embed artwork in the audio file.", grid, 0, 0,
                    symbol="image", tone="amber")
        self.toggle("music_keep_thumbnail", "Save artwork image", "Also save a separate cover image.", grid, 0, 1,
                    symbol="image", tone="pink")
        self.toggle("music_metadata", "Keep song details", "Keep title, artist and album when supplied.", grid, 1, 0,
                    symbol="save", tone="mint")
        self.toggle("music_lyrics", "Include lyrics", "Save synced .lrc or plain .txt if available.", grid, 1, 1,
                    symbol="captions", tone="indigo")
        ol.addLayout(grid)
        body.addWidget(options)
        spotify, spl = card("Bring a playlist from your platform", symbol="headphones", tone="pink")
        spl.addWidget(label(
            "Use the Bring your playlist tab for Spotify, YouTube / YouTube Music, SoundCloud and "
            "other supported playlists. Automatic name-variant retries are always enabled.", "muted", True))
        spl.addWidget(button("Bring your playlist", lambda: self.navigate(6), "small", "playlist", "pink"),
                      0, Qt.AlignmentFlag.AlignLeft)
        self.spotify_button = button("Review playlist", self.review_music_playlist, "small", "playlist", "pink")
        self.spotify_button.setVisible(False)
        body.addWidget(spotify)
        body.addStretch()

        dock = QFrame()
        dock.setObjectName("dock")
        add_shadow(dock, blur=30, dy=10, alpha=78)
        dl = QVBoxLayout(dock)
        dl.setContentsMargins(18, 12, 18, 14)
        dl.setSpacing(10)
        folder_row = QHBoxLayout()
        folder_row.setSpacing(10)
        folder_row.addWidget(label("Music folder", "optionLabel"))
        self.music_folder = QLineEdit(self.saved["music_folder"])
        self.music_folder.setReadOnly(True)
        self.music_folder.setAccessibleName("Music download folder")
        self.fields["music_folder"] = self.music_folder
        folder_row.addWidget(self.music_folder, 1)
        folder_row.addWidget(button("Change folder", self.choose_music_folder, "small", "folder", "amber"))
        dl.addLayout(folder_row)
        footer = QHBoxLayout()
        footer.setSpacing(12)
        footer.addWidget(label("Audio downloads appear in Downloads and Library.", "muted", True), 1)
        footer.addWidget(self.spotify_button)
        self.music_download_button = button("Download audio", self.enqueue_music, "primary", "music", "orange")
        self.music_download_button.setMinimumSize(180, 48)
        footer.addWidget(self.music_download_button)
        dl.addLayout(footer)
        layout.addWidget(dock)

    def music_source_changed(self):
        if not hasattr(self, "music_download_button"):
            return
        self.music_hint.setText({
            "MP3": "Easy to play on almost any device. Conversion cannot improve the source quality.",
            "M4A": "Efficient, high-quality audio for phones and music players.",
            "FLAC": "Lossless storage with larger files. A lossy source does not become lossless quality.",
        }[self.fields["music_format"].currentData()])
        self.spotify_button.setVisible(False)
        self.music_download_button.setEnabled(False)
        self.music_download_button.setVisible(True)
        self.music_download_button.setText("Download audio")
        self.clear_music_picker()
        text = self.music_urls.toPlainText().strip()
        if not text:
            self.music_note.setText("Tracks and playlists welcome. One link per line.")
            self.set_stat("tracks", "0 links")
            return
        try:
            source_urls = urls_from_text(text)
            if len(source_urls) == 1 and looks_like_playlist(source_urls[0]):
                if has_single_video(source_urls[0]):
                    self.music_note.setText(
                        "This link names one track and a playlist. Download just this track, "
                        "or review the playlist first.")
                    self.spotify_button.setText("Review playlist")
                    self.spotify_button.setVisible(True)
                    self.music_download_button.setText("Download just this track")
                    self.music_download_button.setEnabled(True)
                    self.music_download_button.setVisible(True)
                    self.set_stat("tracks", "1 track")
                    return
                self.music_note.setText("This playlist will open for review inside Music before downloading.")
                self.spotify_button.setVisible(True)
                self.music_download_button.setVisible(False)
                self.set_stat("tracks", "Playlist")
                return
        except ValueError:
            pass
        try:
            links = music_links(text)
            downloadable = [link for link in links if link.downloadable]
            spotify = [link for link in links if not link.downloadable]
            details = []
            if downloadable:
                details.append(f"{len(downloadable)} audio link{'s' if len(downloadable) != 1 else ''} ready; "
                               "automatic music-name retries are always enabled.")
                self.music_download_button.setEnabled(True)
                self.music_download_button.setText(
                    "Download audio" if len(downloadable) == 1 else f"Download {len(downloadable)} audio links")
                self.build_music_picker([
                    link for link in downloadable
                    if not looks_like_playlist(link.url) or has_single_video(link.url)])
            if spotify:
                details.append("Review playlist links in Music → Bring your playlist.")
                self.spotify_button.setVisible(True)
                self.music_download_button.setVisible(bool(downloadable))
                self.spotify_button.setText("Review playlist")
            if downloadable:
                self.set_stat("tracks", f"{len(downloadable)} track{'s' if len(downloadable) != 1 else ''}")
            elif spotify:
                self.set_stat("tracks", "Playlist")
            else:
                self.set_stat("tracks", "0 links")
            self.music_note.setText("\n".join(details))
        except ValueError as exc:
            self.music_note.setText(str(exc))
            self.set_stat("tracks", "0 links")

    def clear_music_picker(self):
        self.music_pick_buttons = []
        while self.music_picker_layout.count():
            item = self.music_picker_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.music_picker.setVisible(False)

    def build_music_picker(self, links):
        self.clear_music_picker()
        if len(links) < 2:
            return
        header = QWidget()
        row = QHBoxLayout(header)
        row.setContentsMargins(2, 0, 2, 2)
        row.setSpacing(8)
        row.addWidget(symbol_tile("music", "amber", 24))
        header_text = QVBoxLayout()
        header_text.setSpacing(0)
        header_text.addWidget(label("Download just one", "optionTitle"))
        header_text.addWidget(label("Pick a single track to download on its own.", "pickHint"))
        row.addLayout(header_text, 1)
        self.music_picker_layout.addWidget(header)
        for index, link in enumerate(links, 1):
            row_frame = QFrame()
            row_frame.setObjectName("pickRow")
            row_layout = QHBoxLayout(row_frame)
            row_layout.setContentsMargins(9, 7, 9, 7)
            row_layout.setSpacing(10)
            symbol, tone = SERVICE_SYMBOLS.get(link.service, ("music", "mint"))
            row_layout.addWidget(cover_tile(symbol, tone, 48, 36))
            text = QVBoxLayout()
            text.setSpacing(1)
            text.addWidget(label(f"{index}. {link.service}", "pickService"))
            url_label = label(link.url, "pickUrl", True)
            url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            text.addWidget(url_label)
            row_layout.addLayout(text, 1)
            pick = button("Download one", lambda _=None, url=link.url: self.download_single_music(url),
                          "small", "download", "mint")
            pick.setAccessibleName(f"Download only {link.service} track: {link.url}")
            self.music_pick_buttons.append(pick)
            row_layout.addWidget(pick, 0, Qt.AlignmentFlag.AlignVCenter)
            self.music_picker_layout.addWidget(row_frame)
        self.music_picker.setVisible(True)

    def paste_music_links(self):
        text = QApplication.clipboard().text().strip()
        if text:
            existing = self.music_urls.toPlainText().strip()
            self.music_urls.setPlainText(existing + "\n" + text if existing else text)
        self.music_urls.setFocus()

    def import_music_batch(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import music links", "", "Text files (*.txt);;All files (*)")
        if path:
            try:
                links = music_links(Path(path).read_text(encoding="utf-8-sig"))
                self.music_urls.setPlainText("\n".join(link.url for link in links))
            except (OSError, UnicodeError, ValueError) as exc:
                self.error(str(exc))

    def choose_music_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Where should music go?", self.music_folder.text())
        if path:
            self.music_folder.setText(path)

    def music_options(self):
        return music_download_options(self.settings())

    def enqueue_music(self):
        try:
            try:
                candidates = urls_from_text(self.music_urls.toPlainText())
            except ValueError:
                candidates = [link.url for link in music_links(self.music_urls.toPlainText())]
            lists = [url for url in candidates
                     if looks_like_playlist(url) and not has_single_video(url)]
            if lists:
                self.navigate(6)
                self.playlist_import.set_url(lists[0])
                return
            links = music_links(self.music_urls.toPlainText())
            audio = [link for link in links if link.downloadable]
            if not audio:
                self.music_source_changed()
                return
            self.queue_music_links(links, audio)
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.error(str(exc))

    def download_single_music(self, url):
        try:
            links = music_links(self.music_urls.toPlainText())
            audio = [link for link in links if link.url == url and link.downloadable]
            if not audio or (looks_like_playlist(url) and not has_single_video(url)):
                return
            self.queue_music_links(links, audio)
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.error(str(exc))

    def queue_music_links(self, links, audio):
        base = self.music_options()
        planned = []
        for link in audio:
            options = dict(base)
            if looks_like_playlist(link.url) and has_single_video(link.url):
                options["_single_track"] = True
            validate_job(options, link.url)
            planned.append((link, options))
        deps = dependencies(base)
        if not deps["ffmpeg"] or not deps["ffprobe"]:
            self.fix_dependencies()
            return
        for link, options in planned:
            ident = self.queue.add(link.url, options)
            self.add_queue_row(ident)
        if not self.persist():
            self.queue.pump()
        # Keep Spotify and any unselected links available in the links box.
        remaining = [link.url for link in links if link not in audio]
        self.music_urls.setPlainText("\n".join(remaining))
        self.navigate(1)

    def review_music_playlist(self):
        try:
            try:
                links = urls_from_text(self.music_urls.toPlainText())
            except ValueError:
                links = [link.url for link in music_links(self.music_urls.toPlainText())]
            if len(links) != 1:
                raise ValueError("Review one playlist at a time in Bring your playlist.")
            playlist_url(links[0])
            self.navigate(6)
            self.playlist_import.set_url(links[0])
        except ValueError as exc:
            self.music_note.setText(str(exc))

    def open_spotify(self):
        self.review_music_playlist()

    def auto_import_playlist(self):
        if self.pages.currentIndex() != 5:
            return
        try:
            links = urls_from_text(self.music_urls.toPlainText())
            if (len(links) == 1 and looks_like_playlist(links[0])
                    and not has_single_video(links[0])):
                self.review_music_playlist()
        except ValueError:
            pass

    def settings(self):
        data = dict(self.saved)
        for key, w in self.fields.items():
            if isinstance(w, QLineEdit):
                data[key] = w.text()
            elif isinstance(w, QComboBox):
                data[key] = w.currentData()
            elif isinstance(w, QCheckBox):
                data[key] = w.isChecked()
        # No legacy raw commands or hidden manual options may affect new jobs.
        data.update(media_type=self.media_type, extra="", custom="", manual="", proxy="", fragments=4)
        data["profile"] = ("Audio only · " + data["audio_format"] if self.media_type == "Audio"
                           else "Best video + best audio" if data["video_quality"] == "Best available"
                           else data["video_quality"])
        data["template"] = TEMPLATES[data["name_style"]]
        data["sponsor"] = "all" if data.pop("remove_sponsors", False) else ""
        data["chapters"] = data["metadata"]
        if self.media_type == "Audio":
            data["subtitles"] = False
            data["auto_subs"] = False
        return data

    def edited(self, *_):
        self.save_timer.start(400)
        self.update_choices()
        self.apply_theme()

    def persist(self):
        try:
            data = self.settings()
            self.store.save_settings(data)
        except (sqlite3.Error, ValueError) as exc:
            self.error(f"Could not save your preferences: {exc}")
            return False
        self.saved = data
        self.queue.concurrency = data["concurrency"]
        self.queue.pump()
        return True

    def set_media(self, media):
        self.media_type = media
        self.edited()

    def update_choices(self):
        audio = self.media_type == "Audio"
        self.video_button.setChecked(not audio)
        self.audio_button.setChecked(audio)
        self.quality.setEnabled(not audio)
        self.quality_label.setEnabled(not audio)
        self.format_stack.setCurrentIndex(1 if audio else 0)
        self.subtitle_box.setEnabled(not audio)
        self.lyrics_box.setEnabled(audio)
        self.language_row.setVisible(not audio and self.fields["subtitles"].isChecked())
        fmt = self.audio_format.currentData() if audio else self.video_format.currentData()
        quality = self.quality.currentData()
        self.review.setText(f"{fmt} audio" if audio else f"{fmt} video · {quality}")
        hints = {
            "MP3": "Small, widely compatible audio files.",
            "M4A": "Efficient audio, great for phones and music players.",
            "FLAC": "Larger, lossless files. This cannot improve the original audio quality.",
            "MP4": "A familiar video format for most devices. Audio is always included.",
            "MKV": "A flexible format, great for keeping subtitles and metadata.",
            "Original": "Keep the best source format without changing the container.",
        }
        self.format_hint.setText(hints[fmt] + ("" if audio else " Quality depends on the source."))
        self.source_changed()
        self.music_source_changed()

    def source_changed(self):
        if not hasattr(self, "download_button"):
            return
        text = self.urls.toPlainText().strip()
        if not text:
            self.source_note.setText("You can add more than one link.")
            self.download_button.setText("Download")
            self.download_button.setEnabled(False)
            self.set_stat("links", "0 links")
            return
        try:
            urls = urls_from_text(text)
            self.source_note.setText(f"{len(urls)} link{'s' if len(urls) != 1 else ''} ready. Playlists are handled automatically.")
            self.download_button.setText("Download" if len(urls) == 1 else f"Download {len(urls)} links")
            self.download_button.setEnabled(True)
            self.set_stat("links", f"{len(urls)} link{'s' if len(urls) != 1 else ''}")
        except ValueError:
            self.source_note.setText("Use complete links starting with https:// or http://.")
            self.download_button.setEnabled(False)
            self.set_stat("links", "0 links")

    def paste_links(self):
        text = QApplication.clipboard().text().strip()
        if text:
            existing = self.urls.toPlainText().strip()
            self.urls.setPlainText(existing + "\n" + text if existing else text)
        self.urls.setFocus()

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Where should downloads go?", self.folder_display.text())
        if path:
            self.folder_display.setText(path)

    def choose_ffmpeg(self):
        path = QFileDialog.getExistingDirectory(self, "Choose the folder containing ffmpeg and ffprobe")
        if path:
            self.saved["ffmpeg"] = path
            self.save_timer.start(400)
            self.check_dependencies()

    def reset_ffmpeg(self):
        self.saved["ffmpeg"] = ""
        self.save_timer.start(400)
        self.check_dependencies()

    def import_batch(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import a list of links", "", "Text files (*.txt);;All files (*)")
        if path:
            try:
                urls = urls_from_text(Path(path).read_text(encoding="utf-8-sig"))
                self.urls.setPlainText("\n".join(urls))
            except (OSError, UnicodeError, ValueError) as exc:
                self.error(str(exc))

    def enqueue(self):
        try:
            urls = urls_from_text(self.urls.toPlainText())
            spotify = []
            for url in urls:
                try:
                    link, = music_links(url)
                    if not link.downloadable:
                        spotify.append(link.url)
                except ValueError:
                    pass
            if spotify:
                self.music_urls.setPlainText("\n".join(spotify))
                self.navigate(5)
                return
            s = self.settings()
            for url in urls:
                validate_job(s, url)
            deps = dependencies(s)
            if not deps["ffmpeg"] or not deps["ffprobe"]:
                self.fix_dependencies()
                return  # Do not silently run a broken conversion.
            for url in urls:
                ident = self.queue.add(url, s)
                self.add_queue_row(ident)
            if not self.persist():
                self.queue.pump()
            self.urls.clear()
            self.navigate(1)
            self.refresh_queue()
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.error(str(exc))

    def retry_job(self, ident):
        # Legacy advanced snapshots are never run through a hidden --exec.
        options = self.queue.jobs[ident]["options"]
        if options.get("extra") or options.get("manual") or options.get("custom"):
            self.error("This download uses settings from the older advanced interface. "
                       "Add its link again to use the new simple controls.")
            return
        self.queue.retry(ident)

    def add_queue_row(self, ident):
        if ident not in self.job_widgets:
            widget = JobCard(self.queue.jobs[ident], self)
            self.job_widgets[ident] = widget
            self.queue_layout.insertWidget(self.queue_layout.count() - 1, widget)
            self.refresh_queue()

    def refresh_queue(self, *_):
        active = sum(job["state"] in ACTIVE for job in self.queue.jobs.values())
        done = sum(job["state"] == "Completed" for job in self.queue.jobs.values())
        self.queue_count.setText(f"{active} in progress · {done} finished")
        self.nav.item(2).setText(f"Downloads  ·  {active}" if active else "Downloads")
        self.set_stat("active", f"{active} active")
        self.set_stat("saved", f"{done} saved")
        mode = self.queue_filter.currentIndex()
        visible = 0
        for ident, widget in self.job_widgets.items():
            state = self.queue.jobs[ident]["state"]
            show = (mode == 0 or mode == 1 and state in ACTIVE or mode == 2 and state == "Completed"
                    or mode == 3 and state in ("Failed", "Cancelled", "Interrupted"))
            widget.setVisible(show)
            visible += bool(show)
        self.queue_empty.setText("No downloads match this view." if self.queue.jobs else
                                 "Nothing here yet.\nAdd a link and your downloads will appear here.")
        self.queue_empty.setVisible(visible == 0)
        self.refresh_activity()

    def job_state(self, ident, state):
        previous = self._job_states.get(ident)
        self._job_states[ident] = state
        self.job_widgets[ident].state(state)
        if state == "Completed" and ident in self.queue.lyrics_results:
            self.show_lyrics_status(ident, self.queue.lyrics_results[ident])
        if previous != state and getattr(self, "_ui_ready", False):
            if state == "Completed":
                self.sound.play("success")
                self._pulse_tile(self.job_widgets[ident])
                title = self.job_widgets[ident].title.text() or "Download complete"
                if len(title) > 42:
                    title = title[:39].rstrip() + "…"
                self.notify(f"Saved · {title}", "check", "mint")
            elif state in ("Failed", "Cancelled", "Interrupted"):
                self.sound.play("alert")
                self.notify("Needs attention · open Activity for details", "alert", "amber")
        self.refresh_queue()

    def show_lyrics_status(self, ident, text):
        if ident in self.job_widgets:
            self.job_widgets[ident].transfer.setText("Audio saved · " + text)

    def job_item(self, ident, data):
        widget = self.job_widgets[ident]
        title = str(data.get("title") or self.queue.jobs[ident]["url"])
        if data.get("playlist_index"):
            title = f'{data["playlist_index"]}/{data.get("playlist_count") or "?"} · {title}'
        widget.title.setText(title)
        widget.title.setToolTip(self.queue.jobs[ident]["url"])
        widget.progress.setRange(0, 1000)
        widget.progress.setValue(0)
        widget.transfer.setText("Preparing your download…")

    def job_progress(self, ident, p):
        widget = self.job_widgets[ident]
        if p.get("status") == "resolving":
            widget.progress.setRange(0, 1000)
            widget.progress.setRange(0, 0)
            widget.transfer.setText(
                f"Trying name variant {p['attempt']}/{p.get('attempts', '?')}: {p.get('query', '')}"
                if p.get("attempt") else p.get("query", "Finding your music…"))
            return
        total = number(p.get("total_bytes")) or number(p.get("total_bytes_estimate"))
        downloaded = number(p.get("downloaded_bytes")) or 0
        bar = widget.progress
        if total:
            bar.setRange(0, 1000)
            bar.setValue(int(min(downloaded, total) / total * 1000))
        elif p.get("status") == "finished":
            bar.setRange(0, 1000)
            bar.setValue(1000)
        else:
            bar.setRange(0, 0)
        eta = number(p.get("eta"))
        eta_text = f"{int(eta) // 60}:{int(eta) % 60:02} left" if eta is not None else "Calculating time…"
        speed = human_bytes(p["speed"]) + "/s" if number(p.get("speed")) is not None else ""
        percent = f"{bar.value() / 10:.0f}%" if total else ""
        remaining = human_bytes(max(0, total - downloaded)) + " remaining" if total else ""
        widget.transfer.setText(" · ".join(s for s in (percent, speed, eta_text, remaining) if s))
        if p.get("status") in ("finished", "processing"):
            widget.transfer.setText("Finishing your file…" if p.get("postprocessor") else "Preparing the next part…")
        if self.queue.jobs[ident]["state"] == "Paused":
            widget.transfer.setText("Paused · your progress is kept")

    def open_job_folder(self, ident):
        path = Path(self.queue.jobs[ident]["options"]["folder"]).expanduser().resolve()
        self.open_path(path)

    def refresh_history(self):
        self.history_data = self.store.history()
        self.history_table.setRowCount(len(self.history_data))
        for row, (title, path, _url, completed) in enumerate(self.history_data):
            for col, value in enumerate((title, str(Path(path).parent),
                                        time.strftime("%d %b %Y, %H:%M", time.localtime(completed)))):
                item = QTableWidgetItem(value)
                item.setToolTip(path if col == 1 else value)
                self.history_table.setItem(row, col, item)
            self.history_table.setRowHeight(row, 54)
        self.history_empty.setVisible(not self.history_data)
        self.history_table.setVisible(bool(self.history_data))
        self.history_wrap.setVisible(bool(self.history_data))
        count = len(self.history_data)
        self.set_stat("library", f"{count} file{'s' if count != 1 else ''}")
        for milestone in getattr(self, "milestones", []):
            reached = count >= milestone["threshold"]
            state = "true" if reached else "false"
            tile = milestone["tile"]
            was_unlocked = milestone.get("unlocked", False)
            if tile.property("unlocked") != state:
                tile.setProperty("unlocked", state)
                tile.style().unpolish(tile)
                tile.style().polish(tile)
            if reached and not was_unlocked and getattr(self, "_ui_ready", False):
                self._pulse_tile(tile)
            milestone["unlocked"] = reached
            milestone["icon"].setPixmap(symbol_pixmap(
                milestone["symbol"], milestone["tone"] if reached else "slate", 26))
            milestone["caption"].setText(f"{min(count, milestone['threshold'])} / {milestone['threshold']}")
        self.filter_history()
        self.refresh_activity()

    def refresh_activity(self):
        if not hasattr(self, "pulse_labels"):
            return
        states = [job["state"] for job in self.queue.jobs.values()]
        done = sum(state == "Completed" for state in states)
        active = sum(state in ACTIVE for state in states)
        attention = sum(state in ("Failed", "Cancelled", "Interrupted") for state in states)
        history = self.store.history()
        self.pulse_labels["done"].setText(str(done))
        self.pulse_labels["active"].setText(str(active))
        self.pulse_labels["attention"].setText(str(attention))
        self.pulse_labels["files"].setText(str(len(history)))
        self.set_stat("attention", f"{attention} to review" if attention else "All clear")
        today = date.today()
        counts = [0] * 7
        for _title, _path, _url, completed in history:
            try:
                days = (today - date.fromtimestamp(completed)).days
            except (OSError, OverflowError, ValueError):
                continue
            if 0 <= days < 7:
                counts[6 - days] += 1
        changed = counts != self.week_chart.counts and getattr(self, "_ui_ready", False)
        self.week_chart.set_data(counts, self.c, animate=changed)

    def filter_history(self, *_):
        query = self.history_search.text().casefold()
        for row, (title, path, _url, _date) in enumerate(self.history_data):
            self.history_table.setRowHidden(row, query not in (title + " " + path).casefold())

    def open_history_file(self, folder=False):
        row = self.history_table.currentRow()
        if row >= 0:
            path = Path(self.history_data[row][1])
            self.open_path(path.parent if folder else path)

    def open_path(self, path):
        if not path.exists():
            self.error(f"This file or folder has moved or was deleted:\n{path}")
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.error(f"Your desktop could not open:\n{path}")

    def check_dependencies(self):
        deps = dependencies(self.settings())
        missing = [k for k, v in deps.items() if not v]
        self.warning.setVisible(bool(missing))
        self.warning_text.setText("One quick setup before you download. Missing tools: " + ", ".join(missing) + ".")
        self.dependency_label.setText("\n".join(
            f"{'Ready' if v else 'Not found'} · {k}" for k, v in deps.items()))

    def fix_dependencies(self):
        QMessageBox.information(self, "Set up media tools",
            "TubeCraft needs ffmpeg and ffprobe to save audio and combine video.\n\n"
            "Ubuntu / Debian: sudo apt install ffmpeg\n"
            "Arch Linux: sudo pacman -S ffmpeg\n"
            "Fedora: install ffmpeg from your enabled multimedia repository.\n\n"
            "Already have them? In Preferences, choose the folder containing both programs, then Check again.\n\n"
            "The AppImage includes Deno for YouTube support. Source installs can get it from https://deno.com/. "
            "Nothing is installed automatically.")

    def save_log(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save download activity", "tubecraft.log", "Logs (*.log)")
        if path:
            try:
                Path(path).write_text(self.log.toPlainText(), encoding="utf-8")
            except OSError as exc:
                self.error(str(exc))
                return
            self.sound.play("success")
            self.notify("Activity saved", "save", "mint")

    def error(self, text):
        self.sound.play("alert")
        QMessageBox.warning(self, "TubeCraft", text)

    def apply_theme(self, *_):
        combo = self.fields.get("theme")
        name = "Dark" if combo is not None and combo.currentData() == "Dark" else "Light"
        if name != self.theme_name:
            self._cancel_page_transition()
        self.theme_name = name
        base = PALETTES[name]
        c = dict(base)
        c["chevron"] = str(resource(f"assets/chevron_{name.lower()}.svg"))
        c["check"] = str(resource(f"assets/check_{name.lower()}.svg"))
        self.c = c
        self.setStyleSheet(stylesheet(c))
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(base["bg1"]))
        palette.setColor(QPalette.ColorRole.WindowText, QColor(base["fg"]))
        palette.setColor(QPalette.ColorRole.Base, QColor(base["menu_bg"]))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(base["menu_bg"]))
        palette.setColor(QPalette.ColorRole.Text, QColor(base["fg"]))
        palette.setColor(QPalette.ColorRole.Button, QColor(base["menu_bg"]))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(base["fg"]))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(base["accent"]))
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor(base["accent_fg"]))
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(base["faint"]))
        palette.setColor(QPalette.ColorRole.Link, QColor(base["accent"]))
        palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(base["menu_bg"]))
        palette.setColor(QPalette.ColorRole.ToolTipText, QColor(base["fg"]))
        self.setPalette(palette)
        if hasattr(self, "backdrop"):
            self.backdrop.set_palette(name)
        if hasattr(self, "nav"):
            self.nav.set_colors(c)
        if hasattr(self, "theme_quick"):
            self.theme_quick.setText("Light mode" if name == "Dark" else "Dark mode")
            apply_symbol(self.theme_quick, "sun" if name == "Dark" else "moon",
                         "amber" if name == "Dark" else "indigo", 16)
            self.theme_quick.setToolTip(f"Switch to {name.replace('Dark', 'light').replace('Light', 'dark')} mode")
        for toggle in self.findChildren(Toggle):
            toggle.set_colors(base["accent"], base["toggle_off"], base["toggle_knob"], base["accent_hi"])
        if hasattr(self, "week_chart"):
            self.week_chart.set_data(self.week_chart.counts, self.c)
        for target, theme_card in getattr(self, "theme_cards", {}).items():
            active = "true" if target == name else "false"
            if theme_card.property("active") != active:
                theme_card.setProperty("active", active)
                theme_card.style().unpolish(theme_card)
                theme_card.style().polish(theme_card)
        self.update_nav_icons()
        if hasattr(self, "upstream_link"):
            self.upstream_link.setText(
                f'<a href="{UPSTREAM}" style="color: {base["accent"]}; text-decoration: none;">'
                'yt-dlp upstream and supported sites</a>')
        importer = getattr(self, "playlist_import", None)
        if importer is not None:
            importer.progress_ring.set_colors(base)
            for index in range(len(importer.rows)):
                importer.refresh_row(index)
        self.apply_motion()

    def closeEvent(self, event):
        if self.queue.active and QMessageBox.question(
                self, "Close TubeCraft?", "Stop active downloads and close? Partial files are kept for retry.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            event.ignore()
            return
        self.save_timer.stop()
        self.queue.closing = True
        if not self.persist():
            self.queue.closing = False
            event.ignore()
            return
        self.queue.shutdown()
        self.music_import_timer.stop()
        self.spotify_import.shutdown()
        self.sound.close()
        self._cancel_page_transition()
        for anim, cleanup in list(self._transient_anims):
            anim.stop()
            cleanup()
        if hasattr(self, "toast"):
            self.toast._hide_timer.stop()
            self.toast.stop_animations()
        event.accept()


def instance_lock(path):
    """Lock before Store recovery can change a running instance's job states."""
    path.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(path / "instance.lock"))
    lock.setStaleLockTime(0)
    return lock if lock.tryLock(0) else None


def run():
    app = QApplication(sys.argv)
    app.setApplicationName("TubeCraft")
    app.setOrganizationName("TubeCraft")
    app.setStyle("Fusion")
    path = Path(os.environ.get("TUBECRAFT_DATA_DIR") or
                QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    try:
        lock = instance_lock(path)
        if lock is None:
            message = "TubeCraft is already running. Use the existing window."
            if "--self-test" in sys.argv:
                print(message, file=sys.stderr)
            else:
                QMessageBox.information(None, "TubeCraft", message)
            sys.exit(2)
        store = Store(path / "tubecraft.sqlite3")
        window = Window(store)
    except (OSError, sqlite3.Error, ValueError, TypeError) as exc:
        message = f"Could not open TubeCraft's local data at {path}:\n{exc}\n\nExisting data has not been reset."
        if "--self-test" in sys.argv:
            print(message, file=sys.stderr)
        else:
            QMessageBox.critical(None, "TubeCraft", message)
        sys.exit(1)
    incoming = [arg for arg in sys.argv[1:] if arg.lower().startswith(("http://", "https://"))]
    if incoming:
        text = "\n".join(incoming)
        try:
            links = music_links(text)
        except ValueError:
            links = []
        if links and any(link.service != "YouTube" for link in links):
            window.music_urls.setPlainText(text)
            window.navigate(5)
        else:
            window.urls.setPlainText(text)
    window.show()
    if "--self-test" in sys.argv:
        def finish():
            screenshot = os.environ.get("TUBECRAFT_SCREENSHOT")
            if screenshot:
                window.grab().save(screenshot)
            deps = dependencies(window.settings())
            valid = (window.pages.count() == 6 and window.music_tabs.count() == 2 and not window.windowIcon().isNull()
                     and window.warning.isVisible() == any(not p for p in deps.values()))
            print(json.dumps({"gui": "ok", "python": sys.version.split()[0],
                              "frozen": bool(getattr(sys, "frozen", False)), "dependencies": deps,
                              "dependency_warning": window.warning.isVisible(), "checks_passed": valid}), flush=True)
            window.close()
            if not valid:
                app.exit(1)
        QTimer.singleShot(500, finish)
    sys.exit(app.exec())
