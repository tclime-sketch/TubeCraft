"""Cocoon-inspired glass surfaces, backdrop pattern, and palettes for TubeCraft.

The visual language takes cues from Cocoon Shell: a vivid patterned backdrop,
floating rounded glass surfaces, capsule controls, and a warm secondary accent.
Everything here stays native to PySide6 so the app remains small and keyboard
friendly on both Windows and Linux.
"""
import math

from PySide6.QtCore import QByteArray, QEasingCurve, QElapsedTimer, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import (
    QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QRadialGradient,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QListWidget, QStyle, QStyleOptionViewItem, QWidget


PALETTES = {
    "Dark": {
        "bg0": "#072621", "bg1": "#0b352f", "bg2": "#10483f",
        "glow": "#35d6b6", "glow_alpha": 58,
        "tile": "#8af2dc", "tile_alpha": 16,
        "fg": "#f1fdf9", "muted": "#9ec3b9", "faint": "#6f978d",
        "accent": "#6fe7c8", "accent_hi": "#a6f5e0", "accent_lo": "#36bfa1",
        "accent_fg": "#04241f",
        "accent_btn0": "#9ef3df", "accent_btn1": "#4ed8b8",
        "accent_btn0_hover": "#b8f8ea", "accent_btn1_hover": "#6be3c8",
        "primary_border": "rgba(190, 255, 238, 0.18)",
        "accent_soft": "rgba(111, 231, 200, 0.14)",
        "accent_soft_hi": "rgba(111, 231, 200, 0.24)",
        "hover": "rgba(111, 231, 200, 0.09)",
        "selected": "rgba(111, 231, 200, 0.16)",
        "panel_top": "rgba(20, 54, 49, 0.86)",
        "panel_bottom": "rgba(9, 31, 28, 0.90)",
        "rim": "rgba(190, 255, 238, 0.20)",
        "sidebar_top": "rgba(15, 47, 42, 0.82)",
        "sidebar_bottom": "rgba(5, 26, 23, 0.88)",
        "dock_top": "rgba(19, 52, 47, 0.92)",
        "dock_bottom": "rgba(8, 29, 26, 0.94)",
        "inset": "rgba(255, 255, 255, 0.045)",
        "tile_bg": "rgba(255, 255, 255, 0.035)",
        "empty_bg": "rgba(255, 255, 255, 0.018)",
        "empty_border": "rgba(138, 242, 220, 0.30)",
        "button_bg": "rgba(255, 255, 255, 0.055)",
        "button_border": "rgba(190, 255, 238, 0.16)",
        "disabled_bg": "rgba(255, 255, 255, 0.025)",
        "input": "rgba(3, 23, 20, 0.62)",
        "input_focus": "rgba(3, 25, 22, 0.78)",
        "input_border": "rgba(190, 255, 238, 0.16)",
        "table_bg": "rgba(5, 26, 23, 0.70)",
        "table_alt": "rgba(255, 255, 255, 0.032)",
        "segment_bg": "rgba(3, 23, 20, 0.52)",
        "tab_bg": "rgba(255, 255, 255, 0.045)",
        "menu_bg": "#0e2f2a",
        "nav_fg": "#d6ebe4", "nav_icon": "#9ec3b9",
        "success": "#6fe7c8", "status_muted": "#9ec3b9", "error": "#ff9f90",
        "success_bg": "rgba(111, 231, 200, 0.14)",
        "success_fg": "#9ff3df",
        "success_border": "rgba(111, 231, 200, 0.30)",
        "error_bg": "rgba(255, 132, 118, 0.14)",
        "error_fg": "#ffb5aa",
        "error_border": "rgba(255, 132, 118, 0.30)",
        "paused_bg": "rgba(245, 222, 151, 0.13)",
        "paused_fg": "#f6e4ae",
        "paused_border": "rgba(245, 222, 151, 0.28)",
        "neutral_bg": "rgba(255, 255, 255, 0.07)",
        "neutral_border": "rgba(190, 255, 238, 0.14)",
        "coral_bg": "rgba(255, 132, 118, 0.14)",
        "coral_fg": "#ffb5aa",
        "coral_border": "rgba(255, 132, 118, 0.28)",
        "amber_bg": "rgba(255, 178, 125, 0.14)",
        "amber_fg": "#ffd0a8",
        "amber_border": "rgba(255, 178, 125, 0.30)",
        "blue_bg": "rgba(69, 150, 255, 0.14)",
        "blue_fg": "#b9dcff",
        "blue_border": "rgba(69, 150, 255, 0.32)",
        "orange_bg": "rgba(255, 133, 64, 0.14)",
        "orange_fg": "#ffd0ad",
        "orange_border": "rgba(255, 133, 64, 0.32)",
        "indigo_bg": "rgba(120, 99, 255, 0.16)",
        "indigo_fg": "#d0c6ff",
        "indigo_border": "rgba(120, 99, 255, 0.34)",
        "pink_bg": "rgba(255, 95, 150, 0.15)",
        "pink_fg": "#ffc2da",
        "pink_border": "rgba(255, 95, 150, 0.32)",
        "warning_top": "rgba(96, 62, 31, 0.72)",
        "warning_bottom": "rgba(57, 42, 24, 0.76)",
        "warning_border": "rgba(255, 178, 125, 0.30)",
        "warning_fg": "#ffe0c4",
        "warning_btn_bg": "rgba(255, 178, 125, 0.14)",
        "legal_bg": "rgba(255, 178, 125, 0.09)",
        "legal_fg": "#f0d0b1",
        "legal_border": "rgba(255, 178, 125, 0.22)",
        "console_bg": "rgba(2, 16, 14, 0.90)",
        "console_fg": "#bdf3e4",
        "console_border": "rgba(111, 231, 200, 0.16)",
        "scroll_handle": "rgba(190, 255, 238, 0.22)",
        "track_bg": "rgba(190, 255, 238, 0.14)",
        "toggle_off": "#34534c", "toggle_knob": "#f1fdf9",
        "shadow": "#001814", "shadow_alpha": 112,
    },
    "Light": {
        "bg0": "#c6f7e8", "bg1": "#8fe5cf", "bg2": "#57c9b1",
        "glow": "#ffffff", "glow_alpha": 125,
        "tile": "#ffffff", "tile_alpha": 66,
        "fg": "#0e302b", "muted": "#4f7169", "faint": "#7e9c95",
        "accent": "#0f766e", "accent_hi": "#13a595", "accent_lo": "#0b625c",
        "accent_fg": "#ffffff",
        "accent_btn0": "#11877d", "accent_btn1": "#0c6b64",
        "accent_btn0_hover": "#14a093", "accent_btn1_hover": "#0e7a72",
        "primary_border": "rgba(255, 255, 255, 0.25)",
        "accent_soft": "rgba(15, 118, 110, 0.11)",
        "accent_soft_hi": "rgba(15, 118, 110, 0.18)",
        "hover": "rgba(15, 118, 110, 0.08)",
        "selected": "rgba(15, 118, 110, 0.13)",
        "panel_top": "rgba(255, 255, 255, 0.86)",
        "panel_bottom": "rgba(245, 254, 251, 0.78)",
        "rim": "rgba(255, 255, 255, 0.78)",
        "sidebar_top": "rgba(255, 255, 255, 0.80)",
        "sidebar_bottom": "rgba(238, 252, 247, 0.68)",
        "dock_top": "rgba(255, 255, 255, 0.89)",
        "dock_bottom": "rgba(241, 253, 249, 0.83)",
        "inset": "rgba(15, 118, 110, 0.07)",
        "tile_bg": "rgba(255, 255, 255, 0.48)",
        "empty_bg": "rgba(255, 255, 255, 0.30)",
        "empty_border": "rgba(15, 118, 110, 0.34)",
        "button_bg": "rgba(255, 255, 255, 0.62)",
        "button_border": "rgba(15, 118, 110, 0.16)",
        "disabled_bg": "rgba(15, 118, 110, 0.07)",
        "input": "rgba(255, 255, 255, 0.62)",
        "input_focus": "rgba(255, 255, 255, 0.82)",
        "input_border": "rgba(15, 118, 110, 0.16)",
        "table_bg": "rgba(255, 255, 255, 0.72)",
        "table_alt": "rgba(15, 118, 110, 0.055)",
        "segment_bg": "rgba(15, 118, 110, 0.08)",
        "tab_bg": "rgba(255, 255, 255, 0.46)",
        "menu_bg": "#f4fdf9",
        "nav_fg": "#123e37", "nav_icon": "#4f7169",
        "success": "#0f766e", "status_muted": "#57746d", "error": "#b43b2a",
        "success_bg": "rgba(15, 118, 110, 0.11)",
        "success_fg": "#0c625c",
        "success_border": "rgba(15, 118, 110, 0.24)",
        "error_bg": "rgba(200, 60, 42, 0.10)",
        "error_fg": "#9c2f20",
        "error_border": "rgba(200, 60, 42, 0.22)",
        "paused_bg": "rgba(190, 140, 20, 0.14)",
        "paused_fg": "#77550a",
        "paused_border": "rgba(190, 140, 20, 0.26)",
        "neutral_bg": "rgba(15, 118, 110, 0.08)",
        "neutral_border": "rgba(15, 118, 110, 0.14)",
        "coral_bg": "rgba(214, 72, 52, 0.10)",
        "coral_fg": "#a33425",
        "coral_border": "rgba(214, 72, 52, 0.22)",
        "amber_bg": "rgba(217, 106, 31, 0.11)",
        "amber_fg": "#9a4a12",
        "amber_border": "rgba(217, 106, 31, 0.23)",
        "blue_bg": "rgba(37, 110, 220, 0.10)",
        "blue_fg": "#1c55ad",
        "blue_border": "rgba(37, 110, 220, 0.24)",
        "orange_bg": "rgba(217, 106, 31, 0.10)",
        "orange_fg": "#97440f",
        "orange_border": "rgba(217, 106, 31, 0.24)",
        "indigo_bg": "rgba(86, 62, 205, 0.10)",
        "indigo_fg": "#43309f",
        "indigo_border": "rgba(86, 62, 205, 0.24)",
        "pink_bg": "rgba(201, 46, 107, 0.10)",
        "pink_fg": "#9b2152",
        "pink_border": "rgba(201, 46, 107, 0.24)",
        "warning_top": "rgba(255, 244, 214, 0.90)",
        "warning_bottom": "rgba(255, 235, 194, 0.84)",
        "warning_border": "rgba(217, 150, 40, 0.34)",
        "warning_fg": "#6d430c",
        "warning_btn_bg": "rgba(255, 255, 255, 0.55)",
        "legal_bg": "rgba(255, 246, 226, 0.62)",
        "legal_fg": "#6f4717",
        "legal_border": "rgba(202, 140, 44, 0.28)",
        "console_bg": "rgba(6, 34, 30, 0.94)",
        "console_fg": "#c9f5e6",
        "console_border": "rgba(255, 255, 255, 0.20)",
        "scroll_handle": "rgba(15, 118, 110, 0.22)",
        "track_bg": "rgba(15, 118, 110, 0.13)",
        "toggle_off": "#a9cfc5", "toggle_knob": "#ffffff",
        "shadow": "#0a4038", "shadow_alpha": 58,
    },
}


class Backdrop(QWidget):
    """Painted teal/mint backdrop with Cocoon's diagonal rounded-tile pattern."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.palette_name = "Dark"
        self.colors = PALETTES["Dark"]
        self.motion = True
        self._phase = 0.0
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    def set_palette(self, name):
        self.palette_name = name
        self.colors = PALETTES[name]
        self.update()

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
        self._phase = (self._phase + min(0.1, self._clock.restart() / 1000) * 0.12) % math.tau
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = max(1, self.width()), max(1, self.height())
        c = self.colors

        base = QLinearGradient(0, 0, w, h)
        base.setColorAt(0.0, QColor(c["bg0"]))
        base.setColorAt(0.52, QColor(c["bg1"]))
        base.setColorAt(1.0, QColor(c["bg2"]))
        p.fillRect(self.rect(), base)

        # Soft light bloom behind the upper-right corner.
        glow = QColor(c["glow"])
        glow.setAlpha(c["glow_alpha"])
        clear = QColor(c["glow"])
        clear.setAlpha(0)
        radius = max(w, h) * 0.68
        drift = math.sin(self._phase) if self.motion else 0.0
        drift_y = math.cos(self._phase) if self.motion else 0.0
        bloom = QRadialGradient(w * (0.86 + 0.025 * drift), h * (0.02 + 0.025 * drift_y), radius)
        bloom.setColorAt(0.0, glow)
        bloom.setColorAt(0.55, QColor(glow.red(), glow.green(), glow.blue(), int(c["glow_alpha"] * 0.35)))
        bloom.setColorAt(1.0, clear)
        p.fillRect(self.rect(), bloom)

        # Second, faint warm bloom low on the left echoes the coral tiles.
        warm = QColor(255, 180, 130)
        warm.setAlpha(16 if self.palette_name == "Dark" else 34)
        warm_clear = QColor(255, 180, 130)
        warm_clear.setAlpha(0)
        warm_bloom = QRadialGradient(w * 0.04, h * 1.0, max(w, h) * 0.52)
        warm_bloom.setColorAt(0.0, warm)
        warm_bloom.setColorAt(1.0, warm_clear)
        p.fillRect(self.rect(), warm_bloom)

        # A slow glassy light sweep keeps the backdrop alive, like Cocoon's Glass sheen.
        if self.motion:
            sweep_x = w * (0.5 + 0.4 * math.sin(self._phase))
            sheen = QLinearGradient(sweep_x - w * 0.18, 0, sweep_x + w * 0.18, h)
            sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
            sheen.setColorAt(0.5, QColor(255, 255, 255, 10 if self.palette_name == "Dark" else 26))
            sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(self.rect(), sheen)

        # Diagonal grid of large rounded tiles, like Cocoon's home wallpaper.
        cell = max(96, int(min(w, h) / 6.4))
        gap = cell * 0.25
        tile = cell - gap
        corner = tile * 0.24
        diagonal = math.hypot(w, h) + cell * 2
        tile_color = QColor(c["tile"])
        tile_color.setAlpha(c["tile_alpha"])
        p.save()
        p.translate(w / 2.0, h / 2.0)
        p.rotate(-17.0)
        p.translate(-diagonal / 2.0, -diagonal / 2.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(tile_color)
        y = 0.0
        while y < diagonal:
            x = 0.0
            while x < diagonal:
                p.drawRoundedRect(QRectF(x + gap / 2.0, y + gap / 2.0, tile, tile), corner, corner)
                x += cell
            y += cell
        p.restore()
        p.end()


class NavList(QListWidget):
    """A continuous, interruptible selection pill instead of flashing corner ticks."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.motion = True
        self.colors = PALETTES["Dark"]
        self._cursor = QRectF()
        self._slide = QVariantAnimation(self)
        self._slide.setDuration(330)
        self._slide.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._slide.valueChanged.connect(self._move_cursor)
        self.currentRowChanged.connect(self._row_changed)

    def set_colors(self, colors):
        self.colors = colors
        self.viewport().update()

    def set_motion(self, enabled):
        self.motion = bool(enabled)
        if not self.motion:
            self._slide.stop()
            self._cursor = self._target()
        self.viewport().update()

    def showEvent(self, event):
        super().showEvent(event)
        self._cursor = self._target()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._slide.stop()

    def _row_changed(self, _row):
        self._slide.stop()
        target = self._target()
        if not self.motion or not self.isVisible() or self._cursor.isEmpty():
            self._move_cursor(target)
            return
        self._slide.setStartValue(self._cursor)
        self._slide.setEndValue(target)
        self._slide.start()

    def _target(self):
        item = self.currentItem()
        return (QRectF(self.visualItemRect(item)).adjusted(0.5, 0.5, -0.5, -5.5)
                if item is not None else QRectF())

    def _move_cursor(self, rect):
        self._cursor = QRectF(rect)
        self.viewport().update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._slide.stop()
        self._cursor = self._target()

    def paintEvent(self, event):
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self._cursor if not self._cursor.isEmpty() else self._target()
        if not rect.isEmpty():
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0, QColor(self.colors["accent_btn0"]))
            grad.setColorAt(1, QColor(self.colors["accent_lo"]))
            p.setBrush(grad)
            p.setPen(QColor(self.colors["primary_border"]))
            p.drawRoundedRect(rect, 18, 18)
            # A quiet top rim, not a constantly circling spotlight.
            rim = QColor(255, 255, 255, 50)
            p.setPen(QPen(rim, 1))
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 17, 17)
        for row in range(self.count()):
            index = self.model().index(row, 0)
            option = QStyleOptionViewItem()
            self.initViewItemOption(option)
            option.rect = self.visualRect(index)
            option.state |= QStyle.StateFlag.State_Enabled
            # Keep contrast correct under the travelling pill, not just at its
            # destination. The underlying current/selected item is unchanged.
            if rect.intersected(QRectF(option.rect)).height() > option.rect.height() * 0.55:
                option.state |= QStyle.StateFlag.State_Selected
                if self.hasFocus() and row == self.currentRow():
                    option.state |= QStyle.StateFlag.State_HasFocus
            self.itemDelegate().paint(p, option, index)
        p.end()


NAV_PATHS = {
    "New download": '<circle cx="12" cy="12" r="8"/><path d="M12 8v8M8 12h8"/>',
    "Music": '<path d="M9 18V6.5l10-2V16"/><path d="M9 9.5l10-2"/>'
             '<circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/>',
    "Downloads": '<path d="M12 4v11M8 11l4 4 4-4M5 20h14"/>',
    "Library": '<path d="M4 7.5A2.5 2.5 0 0 1 6.5 5H10l2 2h5.5A2.5 2.5 0 0 1 20 9.5v7'
               'A2.5 2.5 0 0 1 17.5 19h-11A2.5 2.5 0 0 1 4 16.5z"/><path d="M4 10h16"/>',
    "Preferences": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/>'
                   '<circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "Activity": '<path d="M3 12h4l2.2-6 4.2 12 2.2-6H21"/>',
}

SYMBOL_PATHS = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "music": '<path d="M9 17.5V6.5l10-2V15.5"/><path d="M9 9.5l10-2"/>'
             '<circle cx="6.5" cy="17.5" r="2.5"/><circle cx="16.5" cy="15.5" r="2.5"/>',
    "download": '<path d="M12 4v11M8 11l4 4 4-4M5 19.5h14"/>',
    "library": '<path d="M4 7.5A2.5 2.5 0 0 1 6.5 5H10l2 2h5.5A2.5 2.5 0 0 1 20 9.5v7'
               'A2.5 2.5 0 0 1 17.5 19h-11A2.5 2.5 0 0 1 4 16.5z"/><path d="M4 10.5h16"/>',
    "sliders": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/>'
               '<circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "activity": '<path d="M3 12h4l2.2-6 4.2 12 2.2-6H21"/>',
    "playlist": '<path d="M4 6h11M4 12h11M4 18h7"/><path d="M17 9l3.5 3-3.5 3z"/>',
    "paste": '<rect x="5.5" y="5" width="13" height="15" rx="2.5"/>'
             '<path d="M9 5.5V4h6v1.5M9 11h6M9 15h4"/>',
    "import": '<path d="M12 3v10M8 9l4 4 4-4"/>'
              '<path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
    "folder": '<path d="M3.5 7.5A2.5 2.5 0 0 1 6 5h4l2 2h6a2.5 2.5 0 0 1 2.5 2.5v7'
              'A2.5 2.5 0 0 1 18 19H6a2.5 2.5 0 0 1-2.5-2.5z"/>',
    "film": '<rect x="3.5" y="5" width="17" height="14" rx="3"/>'
            '<path d="M10 9.5l5 2.5-5 2.5zM7.5 5v14M16.5 5v14"/>',
    "play": '<path d="M8.5 5.5l10 6.5-10 6.5z"/>',
    "pause": '<path d="M9 5.5v13M15 5.5v13"/>',
    "headphones": '<path d="M4 14.5v-2.3a8 8 0 0 1 16 0v2.3"/>'
                  '<rect x="3" y="13.5" width="4" height="6.5" rx="2"/>'
                  '<rect x="17" y="13.5" width="4" height="6.5" rx="2"/>',
    "close": '<circle cx="12" cy="12" r="8.5"/><path d="M9 9l6 6M15 9l-6 6"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.5-4.5L4 8"/>'
               '<path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.5 4.5L20 16"/>'
               '<path d="M20 20v-4h-4"/>',
    "save": '<path d="M12 4v10M8 10l4 4 4-4"/><path d="M5 19h14"/>',
    "trash": '<path d="M4.5 7h15M9 7V4.5h6V7M7 7l1 12h8l1-12"/>'
             '<path d="M10 10.5v5M14 10.5v5"/>',
    "sparkles": '<path d="M12 3l1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6z"/>'
                '<path d="M18.5 14l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "select_all": '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 12l3 3 5-6"/>',
    "deselect_all": '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8.5 12h7"/>',
    "upload": '<path d="M12 16V6M8 10l4-4 4 4"/>'
              '<path d="M4 17v1.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V17"/>',
    "copy": '<rect x="8" y="8" width="11" height="11" rx="2.5"/>'
            '<path d="M16 8V6.5A2.5 2.5 0 0 0 13.5 4h-7A2.5 2.5 0 0 0 4 6.5v7A2.5 2.5 0 0 0 6.5 16H8"/>',
    "shield": '<path d="M12 3.5l7 2.8v5.2c0 4.4-2.9 7.7-7 9-4.1-1.3-7-4.6-7-9V6.3z"/>'
              '<path d="M8.8 12l2.2 2.2 4.3-4.5"/>',
    "sun": '<circle cx="12" cy="12" r="4"/>'
           '<path d="M12 2.5v2.3M12 19.2v2.3M2.5 12h2.3M19.2 12h2.3'
           'M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M18.7 5.3l-1.6 1.6M6.9 17.1l-1.6 1.6"/>',
    "moon": '<path d="M19.5 14.5A7.5 7.5 0 0 1 9.5 4.5a7.5 7.5 0 1 0 10 10z"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "alert": '<path d="M12 4l8.5 15h-17z"/><path d="M12 9.5V14M12 17h.01"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8h.01"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3A4 4 0 0 0 13 5.3l-1.2 1.2"/>'
            '<path d="M14 10a4 4 0 0 0-5.7 0l-3 3A4 4 0 0 0 11 18.7l1.2-1.2"/>',
    "cloud": '<path d="M7 18.5h10a3.8 3.8 0 0 0 .7-7.5A6 6 0 0 0 6.2 9.8 4.4 4.4 0 0 0 7 18.5z"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L20 20"/>',
    "gauge": '<path d="M4.5 17a8.5 8.5 0 1 1 15 0"/><path d="M12 13l3.5-3.5"/>'
             '<circle cx="12" cy="13" r="1.3"/>',
    "globe": '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17"/>'
             '<path d="M12 3.5c2.7 2.4 4 5.2 4 8.5s-1.3 6.1-4 8.5c-2.7-2.4-4-5.2-4-8.5s1.3-6.1 4-8.5z"/>',
    "image": '<rect x="3.5" y="5" width="17" height="14" rx="3"/>'
             '<circle cx="8.5" cy="10" r="1.5"/><path d="M4 17l4.5-4.5 3.5 3.5 3-2.5L20 18"/>',
    "captions": '<rect x="3.5" y="5.5" width="17" height="13" rx="3"/>'
                '<path d="M7 11h4M13 11h4M7 14.5h6"/>',
    "wrench": '<path d="M14.5 6.5a4 4 0 0 0-5.3 5.3L4 17l3 3 5.2-5.2a4 4 0 0 0 5.3-5.3'
              'l-2.6 2.6-2.4-2.4z"/>',
    "server": '<rect x="4" y="4.5" width="16" height="6" rx="2"/>'
              '<rect x="4" y="13.5" width="16" height="6" rx="2"/>'
              '<path d="M8 7.5h.01M8 16.5h.01M12 7.5h4M12 16.5h4"/>',
    "volume": '<path d="M4.5 9.5h3.2L12 5.8v12.4l-4.3-3.7H4.5z"/>'
              '<path d="M15 9.2a4 4 0 0 1 0 5.6M17.6 6.8a7.2 7.2 0 0 1 0 10.4"/>',
}

# Vivid Cocoon-style squircle icon palettes: (highlight, body, deep edge).
TONES = {
    "mint": ("#9bf7e3", "#42d8ba", "#179b86"),
    "green": ("#bdf592", "#57d36d", "#239b4d"),
    "amber": ("#ffe890", "#ffba2e", "#cf8400"),
    "orange": ("#ffc782", "#ff8540", "#d9591f"),
    "coral": ("#ffb3a3", "#ff6554", "#d23d2d"),
    "pink": ("#ffb7d2", "#ff5f96", "#c92e6b"),
    "blue": ("#a6d8ff", "#4596ff", "#1e63d4"),
    "indigo": ("#c4b7ff", "#7863ff", "#4a37cb"),
    "teal": ("#96eef5", "#24bfcc", "#0f8796"),
    "slate": ("#a9c4cd", "#5d7c86", "#3b525b"),
}

NAV_TONES = {
    "New download": ("plus", "coral"),
    "Music": ("music", "orange"),
    "Downloads": ("download", "blue"),
    "Library": ("library", "amber"),
    "Preferences": ("sliders", "indigo"),
    "Activity": ("activity", "mint"),
}


def _glyph_renderer(name, color, width=2.2, body=None):
    body = body or SYMBOL_PATHS.get(name, SYMBOL_PATHS["info"])
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    )
    return QSvgRenderer(QByteArray(svg.encode("utf-8")))


def nav_icon(name, color, size=20):
    """Backward-compatible flat line icon."""
    glyph, _tone = NAV_TONES.get(name, ("plus", "coral"))
    return line_icon(glyph, color, size)


def line_icon(name, color, size=20):
    renderer = _glyph_renderer(name, color)
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return QIcon(pixmap)


def symbol_pixmap(name, tone="mint", size=26, glyph_color="#ffffff", stroke=2.2, ring=False):
    """Paint a glossy Cocoon-style squircle tile with a bold white symbol."""
    highlight, body, edge = TONES.get(tone, TONES["mint"])
    scale = 2.0
    pixmap = QPixmap(int(size * scale), int(size * scale))
    pixmap.setDevicePixelRatio(scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    tile = QRectF(size * 0.11, size * 0.08, size * 0.78, size * 0.78) if ring else \
        QRectF(size * 0.08, size * 0.05, size * 0.84, size * 0.84)
    radius = size * (0.25 if ring else 0.27)
    p.setPen(Qt.PenStyle.NoPen)

    if ring:
        # Cocoon's selected-tile glow: mint halo with a bright white rim.
        p.setBrush(QColor(218, 255, 246, 42))
        p.drawRoundedRect(tile.adjusted(-size * 0.07, -size * 0.06, size * 0.07, size * 0.08),
                          radius + size * 0.08, radius + size * 0.08)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor(122, 247, 219, 170))
        p.setPen(Qt.PenStyle.SolidLine)
        pen = p.pen()
        pen.setWidthF(size * 0.045)
        p.setPen(pen)
        p.drawRoundedRect(tile.adjusted(-size * 0.045, -size * 0.035, size * 0.045, size * 0.055),
                          radius + size * 0.055, radius + size * 0.055)
        p.setPen(QPen(QColor(255, 255, 255, 236), size * 0.04))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(tile.adjusted(-size * 0.018, -size * 0.012, size * 0.018, size * 0.034),
                          radius + size * 0.02, radius + size * 0.02)
        p.setPen(Qt.PenStyle.NoPen)

    # Soft colored depth beneath the tile.
    p.setBrush(QColor(edge))
    p.setOpacity(0.42)
    p.drawRoundedRect(tile.translated(0, size * 0.06), radius, radius)
    p.setOpacity(1.0)

    gradient = QLinearGradient(0, tile.top(), 0, tile.bottom())
    gradient.setColorAt(0.0, QColor(highlight))
    gradient.setColorAt(0.52, QColor(body))
    gradient.setColorAt(1.0, QColor(edge))
    p.setBrush(gradient)
    p.drawRoundedRect(tile, radius, radius)

    # Glossy upper sheen and a thin rim like Cocoon's app tiles.
    gloss = QLinearGradient(0, tile.top(), 0, tile.top() + tile.height() * 0.54)
    gloss.setColorAt(0.0, QColor(255, 255, 255, 92))
    gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setBrush(gloss)
    p.drawRoundedRect(tile.adjusted(0.8, 0.8, -0.8, -0.8), radius - 0.6, radius - 0.6)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QColor(255, 255, 255, 84))
    p.drawRoundedRect(tile.adjusted(0.7, 0.7, -0.7, -0.7), radius - 0.6, radius - 0.6)

    glyph_size = size * (0.46 if ring else 0.52)
    glyph_rect = QRectF((size - glyph_size) / 2.0, (size - glyph_size) / 2.0 - size * 0.015,
                        glyph_size, glyph_size)
    renderer = _glyph_renderer(name, glyph_color, width=stroke)
    renderer.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
    renderer.render(p, glyph_rect)
    p.end()
    return pixmap


def symbol_icon(name, tone="mint", size=26, glyph_color="#ffffff", ring=False):
    return QIcon(symbol_pixmap(name, tone, size, glyph_color, ring=ring))


def nav_tile_pixmap(name, size=28, selected=False):
    glyph, tone = NAV_TONES.get(name, ("plus", "coral"))
    return symbol_pixmap(glyph, tone, size, stroke=2.35, ring=selected)


def nav_tile_icon(name, size=28, selected=False):
    return QIcon(nav_tile_pixmap(name, size, selected=selected))


def cover_pixmap(name, tone="blue", width=62, height=46, stroke=2.1):
    """Paint a landscape Cocoon-style artwork tile for cards and lists."""
    highlight, body, edge = TONES.get(tone, TONES["blue"])
    scale = 2.0
    pixmap = QPixmap(int(width * scale), int(height * scale))
    pixmap.setDevicePixelRatio(scale)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    inset = 2.0
    rect = QRectF(inset, inset, width - inset * 2, height - inset * 2)
    radius = min(width, height) * 0.28
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(edge))
    p.setOpacity(0.38)
    p.drawRoundedRect(rect.translated(0, 1.8), radius, radius)
    p.setOpacity(1.0)
    gradient = QLinearGradient(0, rect.top(), 0, rect.bottom())
    gradient.setColorAt(0.0, QColor(highlight))
    gradient.setColorAt(0.52, QColor(body))
    gradient.setColorAt(1.0, QColor(edge))
    p.setBrush(gradient)
    p.drawRoundedRect(rect, radius, radius)
    gloss = QLinearGradient(0, rect.top(), 0, rect.top() + rect.height() * 0.55)
    gloss.setColorAt(0.0, QColor(255, 255, 255, 96))
    gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setBrush(gloss)
    p.drawRoundedRect(rect.adjusted(0.8, 0.8, -0.8, -0.8), radius - 0.6, radius - 0.6)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QColor(255, 255, 255, 90))
    p.drawRoundedRect(rect.adjusted(0.7, 0.7, -0.7, -0.7), radius - 0.6, radius - 0.6)
    glyph_size = min(width, height) * 0.48
    glyph_rect = QRectF((width - glyph_size) / 2.0, (height - glyph_size) / 2.0,
                        glyph_size, glyph_size)
    renderer = _glyph_renderer(name, "#ffffff", width=stroke)
    renderer.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
    renderer.render(p, glyph_rect)
    p.end()
    return pixmap


class ProgressRing(QWidget):
    """Compact Cocoon-style completion ring for playlist progress."""

    def __init__(self, size=44):
        super().__init__()
        self.setFixedSize(size, size)
        self._value = 0.0
        self._shown = 0.0
        self.motion = True
        self._anim = None
        self._colors = PALETTES["Dark"]

    def set_colors(self, colors):
        self._colors = colors
        self.update()

    def set_motion(self, enabled):
        self.motion = bool(enabled)
        if not self.motion:
            if self._anim is not None:
                self._anim.stop()
            self._shown = self._value
            self.update()

    def set_progress(self, value, colors=None):
        target = max(0.0, min(1.0, float(value)))
        if colors is not None:
            self._colors = colors
        if target == self._value:
            self.update()
            return
        self._value = target
        if self._anim is not None:
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        if not self.motion or not self.isVisible():
            self._shown = self._value
            self.update()
            return
        anim = QVariantAnimation(self)
        anim.setDuration(420)
        anim.setStartValue(self._shown)
        anim.setEndValue(self._value)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._animate_to)
        self._anim = anim
        anim.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self._anim is not None:
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        self._shown = self._value

    def _animate_to(self, value):
        self._shown = max(0.0, min(1.0, float(value)))
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width()
        stroke = max(4.0, w * 0.11)
        rect = QRectF(stroke / 2.0 + 1.0, stroke / 2.0 + 1.0, w - stroke - 2.0, w - stroke - 2.0)
        track = QColor(self._colors.get("muted", "#9ec3b9"))
        track.setAlpha(70)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(track, stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawEllipse(rect)
        shown = self._shown if self.motion else self._value
        if shown > 0.001:
            p.setPen(QPen(QColor(self._colors.get("accent", "#0f766e")), stroke,
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(rect, 90 * 16, int(-360 * 16 * shown))
        p.setPen(QColor(self._colors.get("fg", "#0e302b")))
        font = p.font()
        font.setPointSizeF(max(7.5, w * 0.19))
        font.setBold(True)
        p.setFont(font)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{round(shown * 100)}%")
        p.end()


class HeroTile(QWidget):
    """A floating tile with a one-shot spring entrance, not an orbiting dot."""

    def __init__(self, symbol, tone="mint", size=56, margin=6):
        super().__init__()
        self.symbol = symbol
        self.tone = tone
        self.tile_size = size
        self.margin = margin
        self.setFixedSize(size + margin * 2, size + margin * 2)
        self._pixmap = symbol_pixmap(symbol, tone, size)
        self.motion = True
        self._phase = 0.0
        self._clock = QElapsedTimer()
        self._clock.start()
        self._entrance = 1.0
        self._spring = QVariantAnimation(self)
        self._spring.setDuration(500)
        self._spring.setEasingCurve(QEasingCurve.Type.OutBack)
        self._spring.valueChanged.connect(self._set_entrance)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def set_motion(self, enabled):
        self.motion = bool(enabled)
        if self.motion and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()
        if not self.motion:
            self._spring.stop()
            self._entrance = 1.0
        self.update()

    def pulse(self):
        self._spring.stop()
        if self.motion and self.isVisible():
            self._spring.setStartValue(0.0)
            self._spring.setEndValue(1.0)
            self._spring.start()
            self._timer.start()
        self.update()

    def _set_entrance(self, value):
        self._entrance = float(value)
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if self.motion:
            self._timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._timer.stop()
        self._spring.stop()
        self._entrance = 1.0

    def _tick(self):
        self._phase += min(0.1, self._clock.restart() / 1000) * 0.75
        if self._phase >= math.tau:
            self._phase -= math.tau
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        size = self.tile_size
        m = self.margin
        highlight, _body, _edge = TONES.get(self.tone, TONES["mint"])
        breath = 0.5 + 0.5 * math.sin(self._phase) if self.motion else 0.5
        level = 0.22 + 0.12 * breath
        center = QRectF(m, m, size, size).center()
        p.translate(center.x(), center.y() + (math.sin(self._phase) * 1.5 if self.motion else 0))
        scale = 0.85 + 0.15 * self._entrance
        p.scale(scale, scale)
        p.translate(-center)
        glow = QColor(highlight)
        glow.setAlpha(min(190, int(24 + 120 * level)))
        clear = QColor(highlight)
        clear.setAlpha(0)
        halo = QRadialGradient(center, size * 0.78)
        halo.setColorAt(0.0, glow)
        halo.setColorAt(0.58, QColor(glow.red(), glow.green(), glow.blue(), int(glow.alpha() * 0.45)))
        halo.setColorAt(1.0, clear)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QRectF(m - 4.0, m - 4.0, size + 8.0, size + 8.0))
        p.drawPixmap(m, m, self._pixmap)
        p.end()


def add_shadow(widget, blur=26, dy=8, alpha=70):
    """Attach a restrained, soft teal-tinted shadow to a floating surface."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, dy)
    effect.setColor(QColor(0, 28, 24, alpha))
    widget.setGraphicsEffect(effect)
    widget._tc_shadow = effect
    return effect


def stylesheet(c):
    """Return the application stylesheet for a palette mapping."""
    return """
        QWidget {
            background: transparent;
            color: %(fg)s;
            font-family: "Inter", "Segoe UI", "Noto Sans", sans-serif;
            font-size: 13px;
        }
        QMainWindow, QDialog, QMessageBox { background: transparent; }
        QMessageBox { background-color: %(menu_bg)s; }
        QMessageBox QLabel { color: %(fg)s; }
        QMenu {
            background-color: %(menu_bg)s; color: %(fg)s;
            border: 1px solid %(accent_soft_hi)s; border-radius: 12px; padding: 6px;
        }
        QMenu::item { padding: 7px 16px; border-radius: 8px; }
        QMenu::item:selected { background: %(accent_soft_hi)s; }
        QToolTip {
            background-color: %(menu_bg)s; color: %(fg)s;
            border: 1px solid %(accent_soft_hi)s; border-radius: 8px; padding: 7px 10px;
        }
        QFrame#sidebar {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 %(sidebar_top)s, stop:1 %(sidebar_bottom)s);
            border: 1px solid %(rim)s;
            border-radius: 28px;
        }
        QFrame#pageHero {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 %(panel_top)s, stop:0.58 %(panel_bottom)s, stop:1 %(accent_soft)s);
            border: 1px solid %(rim)s;
            border-radius: 26px;
        }
        QFrame#topPill {
            background: %(input)s;
            border: 1px solid %(input_border)s;
            border-radius: 15px;
        }
        QLabel#clockText { color: %(fg)s; font-size: 12px; font-weight: 650; }
        QFrame#statPill {
            background: %(neutral_bg)s;
            border: 1px solid %(neutral_border)s;
            border-radius: 15px;
        }
        QLabel#statText { color: %(fg)s; font-size: 12px; font-weight: 650; }
        QFrame#statPill[tone="mint"] { background: %(success_bg)s; border-color: %(success_border)s; }
        QLabel#statText[tone="mint"] { color: %(success_fg)s; }
        QFrame#statPill[tone="coral"] { background: %(error_bg)s; border-color: %(error_border)s; }
        QLabel#statText[tone="coral"] { color: %(error_fg)s; }
        QFrame#statPill[tone="amber"] { background: %(amber_bg)s; border-color: %(amber_border)s; }
        QLabel#statText[tone="amber"] { color: %(amber_fg)s; }
        QFrame#statPill[tone="blue"] { background: %(blue_bg)s; border-color: %(blue_border)s; }
        QLabel#statText[tone="blue"] { color: %(blue_fg)s; }
        QFrame#statPill[tone="orange"] { background: %(orange_bg)s; border-color: %(orange_border)s; }
        QLabel#statText[tone="orange"] { color: %(orange_fg)s; }
        QFrame#statPill[tone="indigo"] { background: %(indigo_bg)s; border-color: %(indigo_border)s; }
        QLabel#statText[tone="indigo"] { color: %(indigo_fg)s; }
        QFrame#statPill[tone="pink"] { background: %(pink_bg)s; border-color: %(pink_border)s; }
        QLabel#statText[tone="pink"] { color: %(pink_fg)s; }
        QFrame#card, QFrame#jobCard {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 %(panel_top)s, stop:1 %(panel_bottom)s);
            border: 1px solid %(rim)s;
            border-radius: 24px;
        }
        QFrame#jobCard { border-radius: 22px; }
        QFrame#dock {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 %(dock_top)s, stop:1 %(dock_bottom)s);
            border: 1px solid %(rim)s;
            border-radius: 28px;
        }
        QFrame#sideCard {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 %(dock_top)s, stop:1 %(dock_bottom)s);
            border: 1px solid %(rim)s;
            border-radius: 20px;
        }
        QFrame#sideRule { background: %(button_border)s; border: none; max-height: 1px; }
        QFrame#inlinePanel {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 %(tile_bg)s, stop:1 %(segment_bg)s);
            border: 1px solid %(button_border)s;
            border-radius: 20px;
        }
        QFrame#segmented {
            background: %(segment_bg)s;
            border: 1px solid %(input_border)s;
            border-radius: 20px;
        }
        QFrame#pulseCard {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 %(panel_top)s, stop:0.62 %(panel_bottom)s, stop:1 %(accent_soft)s);
            border: 1px solid %(rim)s;
            border-radius: 24px;
        }
        QFrame#pulseStat {
            background: %(tile_bg)s;
            border: 1px solid %(button_border)s;
            border-radius: 15px;
        }
        QLabel#pulseValue { font-size: 20px; font-weight: 800; }
        QLabel#pulseValue[tone="mint"] { color: %(success_fg)s; }
        QLabel#pulseValue[tone="blue"] { color: %(blue_fg)s; }
        QLabel#pulseValue[tone="coral"] { color: %(error_fg)s; }
        QLabel#pulseValue[tone="amber"] { color: %(amber_fg)s; }
        QLabel#pulseLabel { color: %(muted)s; font-size: 10px; font-weight: 700; }
        QLabel#pulseTitle { font-size: 14px; font-weight: 750; }
        QLabel#bannerValue { color: #ffffff; font-size: 22px; font-weight: 800; }
        QLabel#bannerLabel { color: rgba(255, 255, 255, 0.90); font-size: 11px; font-weight: 700; }
        QFrame#toast {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 %(dock_top)s, stop:1 %(dock_bottom)s);
            border: 1px solid %(rim)s;
            border-radius: 20px;
        }
        QLabel#toastText { color: %(fg)s; font-size: 12px; font-weight: 650; }
        QFrame#optionRow {
            background: %(tile_bg)s;
            border: 1px solid %(button_border)s;
            border-radius: 16px;
        }
        QFrame#milestoneBar {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 %(tile_bg)s, stop:1 %(segment_bg)s);
            border: 1px solid %(button_border)s;
            border-radius: 20px;
        }
        QFrame#milestoneTile {
            background: %(tile_bg)s;
            border: 1px solid %(button_border)s;
            border-radius: 15px;
        }
        QFrame#milestoneTile[unlocked="true"][tone="mint"] {
            background: %(success_bg)s; border-color: %(success_border)s;
        }
        QFrame#milestoneTile[unlocked="true"][tone="blue"] {
            background: %(blue_bg)s; border-color: %(blue_border)s;
        }
        QFrame#milestoneTile[unlocked="true"][tone="amber"] {
            background: %(amber_bg)s; border-color: %(amber_border)s;
        }
        QFrame#milestoneTile[unlocked="true"][tone="pink"] {
            background: %(pink_bg)s; border-color: %(pink_border)s;
        }
        QLabel#milestoneTitle { font-size: 11px; font-weight: 750; }
        QLabel#milestoneCaption { color: %(muted)s; font-size: 10px; font-weight: 650; }
        QPushButton#themeCard {
            text-align: left;
            padding: 10px 14px;
            min-height: 44px;
            border-radius: 16px;
            font-weight: 700;
            border: 1px solid transparent;
        }
        QPushButton#themeCard[themeName="Dark"] {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 #1a5248, stop:0.55 #0d3a34, stop:1 #07241f);
            color: #f1fdf9;
            border-color: rgba(190, 255, 238, 0.22);
        }
        QPushButton#themeCard[themeName="Light"] {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 #ffffff, stop:0.55 #dffaf1, stop:1 #a9eedd);
            color: #0e302b;
            border-color: rgba(15, 118, 110, 0.22);
        }
        QPushButton#themeCard[active="true"] {
            border: 2px solid %(accent)s;
        }
        QFrame#tableWrap {
            background: %(table_bg)s;
            border: 1px solid %(button_border)s;
            border-radius: 20px;
        }
        QFrame#singlePicker {
            background: %(inset)s;
            border: 1px solid %(button_border)s;
            border-radius: 18px;
        }
        QFrame#pickRow, QFrame#providerChip {
            background: %(tile_bg)s;
            border: 1px solid %(button_border)s;
            border-radius: 14px;
        }
        QLabel#chipText { color: %(fg)s; font-size: 11px; font-weight: 600; }
        QLabel#pickUrl { color: %(fg)s; font-size: 12px; font-weight: 550; }
        QLabel#pickHint { color: %(muted)s; font-size: 11px; }
        QLabel#pickService { color: %(fg)s; font-size: 12px; font-weight: 650; }
        QLabel { background: transparent; }
        QLabel#brand { font-size: 23px; font-weight: 800; }
        QLabel#sidebarTag { color: %(muted)s; font-size: 11px; }
        QLabel#heading { font-size: 34px; font-weight: 800; }
        QLabel#headingSmall { font-size: 21px; font-weight: 750; }
        QLabel#section { font-size: 16px; font-weight: 700; }
        QLabel#review { font-size: 16px; font-weight: 700; }
        QLabel#summary {
            background: %(accent_soft)s; color: %(accent)s;
            border: 1px solid %(accent_soft_hi)s; border-radius: 12px;
            padding: 5px 12px; font-size: 13px; font-weight: 650;
        }
        QLabel#jobTitle { font-size: 15px; font-weight: 650; }
        QLabel#optionTitle { font-size: 13px; font-weight: 600; }
        QLabel#optionLabel { color: %(muted)s; font-size: 12px; font-weight: 600; }
        QLabel#muted { color: %(muted)s; font-size: 12px; }
        QLabel#pageSub { color: %(muted)s; font-size: 13px; }
        QLabel#eyebrow, QLabel#navSection {
            color: %(muted)s; font-size: 10px; font-weight: 700;
        }
        QLabel#navSection { padding-left: 8px; }
        QLabel#eyebrowPill {
            background: %(accent_soft)s; color: %(accent)s;
            border: 1px solid %(accent_soft_hi)s; border-radius: 11px;
            padding: 4px 11px; font-size: 10px; font-weight: 700;
        }
        QLabel#empty {
            color: %(muted)s; font-size: 14px; padding: 54px;
            border: 1px dashed %(empty_border)s; border-radius: 22px;
            background: %(empty_bg)s;
        }
        QLabel#badge {
            background: %(accent_soft)s; color: %(accent)s;
            border: 1px solid %(accent_soft_hi)s; border-radius: 11px;
            padding: 5px 10px; font-size: 11px; font-weight: 600;
        }
        QLabel#badge[status="success"] {
            background: %(success_bg)s; color: %(success_fg)s;
            border: 1px solid %(success_border)s;
        }
        QLabel#badge[status="error"] {
            background: %(error_bg)s; color: %(error_fg)s;
            border: 1px solid %(error_border)s;
        }
        QLabel#badge[status="paused"] {
            background: %(paused_bg)s; color: %(paused_fg)s;
            border: 1px solid %(paused_border)s;
        }
        QLabel#badge[status="neutral"] {
            background: %(neutral_bg)s; color: %(muted)s;
            border: 1px solid %(neutral_border)s;
        }
        QLabel#badge[tone="coral"] {
            background: %(coral_bg)s; color: %(coral_fg)s;
            border: 1px solid %(coral_border)s;
        }
        QLabel#badge[tone="amber"] {
            background: %(amber_bg)s; color: %(amber_fg)s;
            border: 1px solid %(amber_border)s;
        }
        QLabel#stepBadge {
            background: %(accent_soft)s; color: #ffffff;
            border: 1px solid rgba(255, 255, 255, 0.42); border-radius: 13px;
            font-size: 12px; font-weight: 800;
        }
        QLabel#stepBadge[tone="mint"] {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 #9bf7e3, stop:0.55 #42d8ba, stop:1 #179b86);
        }
        QLabel#stepBadge[tone="coral"] {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 #ffb3a3, stop:0.55 #ff6554, stop:1 #d23d2d);
        }
        QLabel#stepBadge[tone="amber"] {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 #ffe890, stop:0.55 #ffba2e, stop:1 #cf8400);
        }
        QLabel#stepBadge[tone="blue"] {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 #a6d8ff, stop:0.55 #4596ff, stop:1 #1e63d4);
        }
        QLabel#stepBadge[tone="indigo"] {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 #c4b7ff, stop:0.55 #7863ff, stop:1 #4a37cb);
        }
        QLabel#statusDot { color: %(accent)s; font-size: 14px; }
        QLabel#sideTitle { font-size: 12px; font-weight: 650; }
        QLabel#sideMuted { color: %(muted)s; font-size: 11px; }
        QLabel#versionPill { color: %(muted)s; font-size: 11px; font-weight: 600; }
        QLabel#legalNote {
            background: %(legal_bg)s; color: %(legal_fg)s;
            border: 1px solid %(legal_border)s; border-radius: 13px;
            padding: 9px 13px; font-size: 11px;
        }
        QLabel#infoLine {
            background: %(input)s; color: %(muted)s;
            border: 1px solid %(input_border)s; border-radius: 14px;
            padding: 10px 14px; font-size: 12px;
        }
        QLabel#statusBox {
            background: %(input)s; color: %(muted)s;
            border: 1px solid %(input_border)s; border-radius: 14px;
            padding: 12px 14px; font-size: 12px;
        }
        QLabel#linkLabel { color: %(accent)s; }
        QFrame#warning {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 %(warning_top)s, stop:1 %(warning_bottom)s);
            border: 1px solid %(warning_border)s;
            border-radius: 16px;
        }
        QFrame#warning QLabel { color: %(warning_fg)s; font-size: 12px; }
        QFrame#warning QPushButton {
            background: %(warning_btn_bg)s; color: %(warning_fg)s;
            border: 1px solid %(warning_border)s;
        }
        QLineEdit, QPlainTextEdit, QComboBox {
            background: %(input)s; color: %(fg)s;
            border: 1px solid %(input_border)s; border-radius: 14px;
            padding: 10px 12px;
            selection-background-color: %(accent)s; selection-color: %(accent_fg)s;
        }
        QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QComboBox:on {
            border: 1px solid %(accent)s; background: %(input_focus)s;
        }
        QLineEdit:read-only { color: %(muted)s; }
        QLineEdit:disabled, QComboBox:disabled {
            color: %(faint)s; background: %(disabled_bg)s;
        }
        QComboBox { padding-right: 32px; }
        QComboBox::drop-down { border: none; width: 30px; }
        QComboBox::down-arrow { image: url("%(chevron)s"); width: 14px; height: 14px; }
        QComboBox QAbstractItemView {
            background-color: %(menu_bg)s; color: %(fg)s;
            border: 1px solid %(accent_soft_hi)s; border-radius: 12px;
            selection-background-color: %(selected)s; selection-color: %(fg)s;
            outline: 0; padding: 6px;
        }
        QPlainTextEdit#console {
            background: %(console_bg)s; color: %(console_fg)s;
            border: 1px solid %(console_border)s; border-radius: 20px;
            padding: 14px; font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
            font-size: 12px;
        }
        QPushButton {
            background: %(button_bg)s; color: %(fg)s;
            border: 1px solid %(button_border)s; border-radius: 18px;
            padding: 9px 16px; font-weight: 600;
        }
        QPushButton:hover { background: %(hover)s; border-color: %(accent)s; }
        QPushButton:pressed { background: %(accent_soft_hi)s; }
        QPushButton:focus { border-color: %(accent)s; }
        QPushButton:disabled {
            color: %(faint)s; background: %(disabled_bg)s; border-color: %(button_border)s;
        }
        QPushButton[withIcon="true"] { padding-left: 10px; }
        QPushButton#small { padding: 6px 13px; border-radius: 14px; font-size: 12px; }
        QPushButton#small[withIcon="true"] { padding-left: 8px; }
        QPushButton#tonal {
            background: %(accent_soft)s; color: %(accent)s;
            border: 1px solid %(accent_soft_hi)s; border-radius: 17px; font-weight: 650;
        }
        QPushButton#tonal[withIcon="true"] { padding-left: 11px; }
        QPushButton#tonal:hover { background: %(accent_soft_hi)s; border-color: %(accent)s; }
        QPushButton#ghostPill {
            background: %(accent_soft)s; color: %(accent)s;
            border: 1px solid %(accent_soft_hi)s; border-radius: 12px;
            padding: 4px 10px; font-size: 11px; font-weight: 650;
        }
        QPushButton#ghostPill[withIcon="true"] { padding-left: 5px; }
        QPushButton#ghostPill:hover { background: %(accent_soft_hi)s; }
        QPushButton#primary {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 %(accent_btn0)s, stop:0.55 %(accent_btn1)s, stop:1 %(accent_lo)s);
            color: %(accent_fg)s; border: 1px solid %(primary_border)s;
            font-size: 14px; font-weight: 750; padding: 10px 22px; border-radius: 22px;
        }
        QPushButton#primary[withIcon="true"] { padding-left: 14px; }
        QPushButton#primary:hover {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 %(accent_btn0_hover)s, stop:0.55 %(accent_btn1_hover)s, stop:1 %(accent_hi)s);
            border-color: %(accent_hi)s;
        }
        QPushButton#primary:pressed { background: %(accent)s; }
        QPushButton#primary:disabled {
            background: %(disabled_bg)s; color: %(faint)s;
            border: 1px solid %(button_border)s;
        }
        QPushButton#iconButton {
            background: %(button_bg)s; border: 1px solid %(button_border)s;
            border-radius: 18px; padding: 6px;
        }
        QPushButton#iconButton:hover { background: %(hover)s; border-color: %(accent)s; }
        QPushButton#segment {
            background: %(tile_bg)s; color: %(fg)s;
            border: 1px solid %(button_border)s; border-radius: 20px;
            padding: 9px 18px; font-size: 14px; font-weight: 650;
        }
        QPushButton#segment[withIcon="true"] { padding-left: 12px; }
        QPushButton#segment:hover { background: %(hover)s; color: %(fg)s; border-color: %(accent)s; }
        QPushButton#segment:checked {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 %(accent_btn0)s, stop:0.55 %(accent_btn1)s, stop:1 %(accent_lo)s);
            color: %(accent_fg)s; border-color: %(primary_border)s; font-weight: 750;
        }
        QListWidget#navigation {
            background: transparent; border: none; outline: 0;
            color: %(nav_fg)s; font-size: 14px; font-weight: 550;
        }
        QListWidget#navigation::item {
            color: %(nav_fg)s; padding: 6px 10px; margin-bottom: 5px; border-radius: 18px;
            border: 1px solid transparent;
        }
        QListWidget#navigation::item:hover { background: %(hover)s; }
        QListWidget#navigation::item:selected,
        QListWidget#navigation::item:selected:!active {
            background: transparent;
            color: %(accent_fg)s; border: 1px solid transparent; font-weight: 750;
        }
        QCheckBox {
            background: transparent; color: %(fg)s; spacing: 9px; font-size: 12px;
        }
        QCheckBox::indicator, QTableView::indicator {
            width: 18px; height: 18px; border-radius: 6px;
            border: 1px solid %(input_border)s; background: %(input)s;
        }
        QCheckBox::indicator:hover, QTableView::indicator:hover { border-color: %(accent)s; }
        QCheckBox::indicator:checked, QTableView::indicator:checked {
            background: %(accent)s; border-color: %(accent)s; image: url("%(check)s");
        }
        QCheckBox:disabled { color: %(faint)s; }
        QScrollArea { background: transparent; border: none; }
        QStackedWidget { background: transparent; }
        QScrollBar:vertical {
            width: 8px; background: transparent; margin: 2px;
        }
        QScrollBar::handle:vertical {
            background: %(scroll_handle)s; border-radius: 4px; min-height: 32px;
        }
        QScrollBar::handle:vertical:hover { background: %(accent_lo)s; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
            background: transparent; height: 0px;
        }
        QScrollBar:horizontal {
            height: 8px; background: transparent; margin: 2px;
        }
        QScrollBar::handle:horizontal {
            background: %(scroll_handle)s; border-radius: 4px; min-width: 32px;
        }
        QScrollBar::handle:horizontal:hover { background: %(accent_lo)s; }
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
            background: transparent; width: 0px;
        }
        QTableWidget {
            background: transparent; alternate-background-color: %(table_alt)s;
            color: %(fg)s; border: none; gridline-color: transparent;
            selection-background-color: %(selected)s; selection-color: %(fg)s;
            outline: 0;
        }
        QTableWidget::item { padding: 9px 10px; border: none; }
        QTableWidget::item:selected { background: %(selected)s; color: %(fg)s; }
        QHeaderView { background: transparent; }
        QHeaderView::section {
            background: transparent; color: %(muted)s;
            padding: 12px 10px; border: none;
            border-bottom: 1px solid %(button_border)s;
            font-size: 11px; font-weight: 700;
        }
        QTableCornerButton::section { background: transparent; border: none; }
        QProgressBar {
            background: %(track_bg)s; border: none; border-radius: 4px;
        }
        QProgressBar::chunk {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 %(accent_lo)s, stop:1 %(accent_hi)s);
            border-radius: 4px;
        }
        QTabWidget { background: transparent; }
        QTabWidget::pane { border: none; background: transparent; top: -1px; }
        QTabWidget::tab-bar { left: 0px; }
        QTabBar { background: transparent; qproperty-drawBase: 0; }
        QTabBar::tab {
            background: %(tab_bg)s; color: %(muted)s;
            border: 1px solid %(button_border)s; border-radius: 18px;
            padding: 8px 20px 8px 11px; margin-right: 8px; font-size: 13px; font-weight: 650;
        }
        QTabBar::tab:hover { background: %(hover)s; color: %(fg)s; }
        QTabBar::tab:selected {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 %(accent_btn0)s, stop:0.55 %(accent_btn1)s, stop:1 %(accent_lo)s);
            color: %(accent_fg)s; border: 1px solid %(primary_border)s; font-weight: 750;
        }
    """ % c
