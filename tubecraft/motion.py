"""Short, interruptible UI motion; never animate layout-owned geometry."""
import math
import re

from PySide6.QtCore import (
    QEasingCurve, QElapsedTimer, QEvent, QPoint, QPointF, QRectF, Qt, QTimer,
    QVariantAnimation, Signal,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap, QRegion
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QProgressBar, QStyle, QStyleOptionButton, QWidget


def enabled(widget):
    check = getattr(widget.window(), "motion_enabled", None)
    return bool(check()) if callable(check) else True


def tween(parent, duration, callback, curve=QEasingCurve.Type.OutCubic):
    anim = QVariantAnimation(parent)
    anim.setDuration(duration)
    anim.setEasingCurve(curve)
    anim.valueChanged.connect(callback)
    return anim


def backdrop_snapshot(view, backdrop):
    """Render only the wallpaper, never a stale backing-store copy of a page."""
    dpr = view.devicePixelRatioF()
    image = QPixmap(round(view.width() * dpr), round(view.height() * dpr))
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    origin = view.mapTo(backdrop, QPoint())
    backdrop.render(painter, -origin, QRegion(), QWidget.RenderFlag.DrawWindowBackground)
    painter.end()
    return image


class MotionButton(QPushButton):
    """Native button semantics with eased hover, tactile compression and a ripple."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._hover = 0.0
        self._depth = 0.0
        self._ripple = 1.0
        self._origin = QPointF()
        self._hover_anim = tween(self, 170, self._set_hover)
        self._press_anim = tween(self, 110, self._set_depth)
        self._ripple_anim = tween(self, 460, self._set_ripple)
        self.pressed.connect(self._press)
        self.released.connect(self._release)

    def _set_hover(self, value):
        self._hover = float(value)
        self.update()

    def _set_depth(self, value):
        self._depth = float(value)
        self.update()

    def _set_ripple(self, value):
        self._ripple = float(value)
        self.update()

    def _to(self, anim, start, end):
        anim.stop()
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.start()

    def settle(self):
        for anim in (self._hover_anim, self._press_anim, self._ripple_anim):
            anim.stop()
        self._hover = float(self.underMouse())
        self._depth = float(self.isDown())
        self._ripple = 1.0
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        if enabled(self):
            self._to(self._hover_anim, self._hover, 1.0)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        if enabled(self):
            self._to(self._hover_anim, self._hover, 0.0)

    def mousePressEvent(self, event):
        self._origin = event.position()
        super().mousePressEvent(event)

    def _press(self):
        if not enabled(self):
            return
        if self._origin.isNull():
            self._origin = QPointF(self.rect().center())
        self._press_anim.setDuration(90)
        self._to(self._press_anim, self._depth, 1.0)
        self._to(self._ripple_anim, 0.0, 1.0)

    def _release(self):
        if enabled(self):
            self._press_anim.setDuration(220)
            self._to(self._press_anim, self._depth, 0.0)

    def hideEvent(self, event):
        self.settle()
        super().hideEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        if enabled(self):
            scale = 1.0 - 0.025 * self._depth
            center = QRectF(self.rect()).center()
            p.translate(center)
            p.scale(scale, scale)
            p.translate(-center)
        self.style().drawControl(QStyle.ControlElement.CE_PushButton, opt, p, self)
        if self.isEnabled() and enabled(self):
            rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            clip = QPainterPath()
            clip.addRoundedRect(rect, min(16, rect.height() / 2), min(16, rect.height() / 2))
            p.setClipPath(clip)
            sheen = QLinearGradient(0, 0, 0, self.height())
            sheen.setColorAt(0, QColor(255, 255, 255, int(25 * self._hover)))
            sheen.setColorAt(1, QColor(255, 255, 255, 0))
            p.fillRect(rect, sheen)
            if self._ripple < 1:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, int(40 * (1 - self._ripple))))
                radius = math.hypot(self.width(), self.height()) * self._ripple
                p.drawEllipse(self._origin, radius, radius)
        p.end()


class SmoothProgressBar(QProgressBar):
    """Keep the real value synchronous; ease only its painted representation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._shown = 0.0
        self._phase = 0.0
        self._clock = QElapsedTimer()
        self._clock.start()
        self._anim = tween(self, 230, self._set_shown)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def _set_shown(self, value):
        self._shown = float(value)
        self.update()

    def setValue(self, value):
        super().setValue(value)
        target = self._fraction()
        if abs(target - self._shown) < 0.0001:
            return
        self._anim.stop()
        if not enabled(self) or not self.isVisible() or target < self._shown:
            self._set_shown(target)
            return
        self._anim.setStartValue(self._shown)
        self._anim.setEndValue(target)
        self._anim.start()

    def _fraction(self):
        span = self.maximum() - self.minimum()
        return max(0.0, min(1.0, (self.value() - self.minimum()) / span)) if span else 0.0

    def setRange(self, minimum, maximum):
        super().setRange(minimum, maximum)
        if hasattr(self, "_anim"):
            self._anim.stop()
            self._shown = self._fraction()
            self.sync_motion()

    def sync_motion(self):
        if enabled(self) and self.isVisible() and self.maximum() == self.minimum():
            self._timer.start()
        else:
            self._timer.stop()
        if not enabled(self):
            self._anim.stop()
            self._shown = self._fraction()
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.sync_motion()

    def hideEvent(self, event):
        self._timer.stop()
        self._anim.stop()
        self._shown = self._fraction()
        super().hideEvent(event)

    def _tick(self):
        self._phase = (self._phase + min(0.1, self._clock.restart() / 1000) * 0.56) % 1.0
        self.update()

    def paintEvent(self, _event):
        c = getattr(self.window(), "c", {})
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        radius = rect.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        track = QColor(c.get("muted", "#9ec3b9"))
        track.setAlpha(42)
        p.setBrush(track)
        p.drawRoundedRect(rect, radius, radius)
        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)
        if self.maximum() == self.minimum():
            travel = 0.5 - 0.5 * math.cos(self._phase * math.tau) if enabled(self) else 0.5
            fill = QRectF((self.width() * 1.3) * travel - self.width() * 0.3,
                          0, self.width() * 0.3, self.height())
        else:
            fill = QRectF(0, 0, self.width() * self._shown, self.height())
        grad = QLinearGradient(fill.topLeft(), fill.topRight())
        grad.setColorAt(0, QColor(c.get("accent_lo", "#36bfa1")))
        grad.setColorAt(1, QColor(c.get("accent_hi", "#a6f5e0")))
        p.setBrush(grad)
        p.drawRoundedRect(fill, radius, radius)
        p.end()


class PageTransition(QWidget):
    """Animate cached page bands rather than re-rendering live shadows each frame."""

    interrupted = Signal()

    def __init__(self, parent, background, incoming, outgoing, cuts, direction=1):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setGeometry(parent.rect())
        self.background = background
        self.incoming = incoming
        self.outgoing = outgoing
        self.cuts = cuts
        self.direction = direction
        self.progress = 0.0
        self.anim = tween(self, 390, self._advance, QEasingCurve.Type.Linear)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, watched, event):
        if (self.isVisible() and event.type() in
                (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.Wheel)
                and isinstance(watched, QWidget)
                and self.parentWidget().isAncestorOf(watched)):
            self.interrupted.emit()
        return False

    def _advance(self, value):
        self.progress = float(value)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        p.drawPixmap(rect, self.background, QRectF(self.background.rect()))
        t = self.progress
        if self.outgoing is not None and t < 0.25:
            p.setOpacity((1 - min(1, t * 4)) ** 2)
            p.drawPixmap(rect.translated(-self.direction * 12 * t, 0),
                         self.outgoing, QRectF(self.outgoing.rect()))
        count = len(self.cuts) - 1
        for i in range(count):
            delay = 0.06 + i * 0.065
            local = max(0.0, min(1.0, (t - delay) / max(0.1, 1 - delay)))
            ease = 1 - (1 - local) ** 4
            top, bottom = self.cuts[i:i + 2]
            band = QRectF(0, top, self.width(), bottom - top)
            dpr = self.incoming.devicePixelRatio()
            source = QRectF(band.x() * dpr, band.y() * dpr,
                            band.width() * dpr, band.height() * dpr)
            p.setOpacity(ease)
            p.drawPixmap(band.translated(self.direction * 24 * (1 - ease), 10 * (1 - ease)),
                         self.incoming, source)
        p.end()


class MotionCounter(QLabel):
    """Animate only painted numbers; .text() always exposes the real new value."""

    def __init__(self, text=""):
        super().__init__(text)
        self._shown = 0.0
        self._target = 0
        self._suffix = ""
        self._anim = tween(self, 420, self._advance)

    def setText(self, text):
        super().setText(text)
        match = re.fullmatch(r"(\d+)(.*)", text)
        if not match:
            self._anim.stop()
            return
        target = int(match[1])
        self._suffix = match[2]
        if target == self._target:
            return
        self._target = target
        self._anim.stop()
        if not enabled(self) or not self.isVisible():
            self._shown = float(target)
            return
        self._anim.setStartValue(self._shown)
        self._anim.setEndValue(float(target))
        self._anim.start()

    def _advance(self, value):
        self._shown = float(value)
        self.update()

    def settle(self):
        self._anim.stop()
        self._shown = float(self._target)
        self.update()

    def hideEvent(self, event):
        self.settle()
        super().hideEvent(event)

    def paintEvent(self, event):
        if self._anim.state() != QVariantAnimation.State.Running:
            super().paintEvent(event)
            return
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.palette().color(self.foregroundRole()))
        p.drawText(self.contentsRect(), int(self.alignment()), f"{round(self._shown)}{self._suffix}")
        p.end()


class AccentPulse(QWidget):
    """A one-shot glass sweep to celebrate a save without blinking the content."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(parent.rect())
        self.progress = 0.0
        self.anim = tween(self, 620, self._advance)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)

    def _advance(self, value):
        self.progress = float(value)
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 15, 15)
        p.setClipPath(clip)
        x = -80 + (self.width() + 160) * self.progress
        sheen = QLinearGradient(x - 50, 0, x + 50, self.height())
        sheen.setColorAt(0, QColor(255, 255, 255, 0))
        sheen.setColorAt(0.5, QColor(255, 255, 255, int(75 * (1 - self.progress))))
        sheen.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(rect, sheen)
        color = QColor(getattr(self.window(), "c", {}).get("accent", "#6fe7c8"))
        color.setAlpha(int(220 * (1 - self.progress)))
        p.setPen(color)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 15, 15)
        p.end()
