from test_gui import run_gui_script


def test_motion_interrupt_resize_and_live_values(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import sys
from PySide6.QtCore import QAbstractAnimation, QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from tubecraft.app import Window
from tubecraft.core import DEFAULTS, Store
from tubecraft.motion import MotionButton, SmoothProgressBar
app = QApplication([])
w = Window(Store(Path(sys.argv[1]) / "state.db"))
w.show()
QTest.qWait(100)
start = w.nav._cursor.top()
w.navigate(3)
assert w.pages.currentIndex() == 3
assert w._page_fx is not None
assert len(w._page_fx.cuts) >= 3
w.nav._slide.setCurrentTime(80)
assert start < w.nav._cursor.top() < w.nav._target().top()
# Rapid reversal begins at the current position, not at an endpoint.
mid = w.nav._cursor.top()
w.navigate(0)
assert abs(w.nav._cursor.top() - mid) < 1
w.navigate(4)
w.resize(900, 650)
QTest.qWait(50)
assert w._page_fx is None
QTest.qWait(400)
assert abs(w.nav._cursor.top() - w.nav._target().top()) < 1
w.navigate(5)
w.music_tabs.setCurrentIndex(1)
assert w._page_fx is not None
QTest.qWait(450)
assert w._page_fx is None
w.navigate(0)
assert w._page_fx is not None
QTest.keyClick(w.urls, Qt.Key.Key_A)
assert w._page_fx is None, "Typing must reveal the live page immediately"
w.queue.pump = lambda: None
ident = w.queue.add("https://example.com/fixture", DEFAULTS)
w.add_queue_row(ident)
w.navigate(1)
QTest.qWait(450)
bar = w.job_widgets[ident].progress
assert isinstance(bar, SmoothProgressBar)
bar.setValue(100)
bar.setValue(700)
assert bar.value() == 700
bar._anim.setCurrentTime(100)
assert 0 < bar._shown < .7
bar.setValue(900)
QTest.qWait(300)
assert abs(bar._shown - .9) < .001
bar.setRange(0, 0)
assert bar._timer.isActive()
w.fields["animations"].setChecked(False)
assert not bar._timer.isActive()
w.navigate(0)
assert w._page_fx is None
assert w.nav._cursor == w.nav._target()
assert all(not b._ripple_anim.state() == QAbstractAnimation.State.Running
           for b in w.findChildren(MotionButton))
w.close()
''', tmp_path)


def test_button_feedback_counters_and_animation_ownership(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import sys
from PySide6.QtCore import QPointF, Qt, QVariantAnimation
from PySide6.QtGui import QEnterEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from tubecraft.app import Window
from tubecraft.core import Store
from tubecraft.motion import MotionCounter
app = QApplication([])
w = Window(Store(Path(sys.argv[1]) / "state.db"))
w.show()
QTest.qWait(120)
b = w.video_button
# Offscreen cursors can be clamped by the virtual screen at 2x scaling.
pos = QPointF(b.rect().center())
QApplication.sendEvent(b, QEnterEvent(pos, pos, pos))
QTest.qWait(200)
assert b._hover > .95
QTest.mousePress(b, Qt.MouseButton.LeftButton)
QTest.qWait(100)
assert b._depth > .9 and b._ripple < 1
QTest.mouseRelease(b, Qt.MouseButton.LeftButton)
QTest.qWait(280)
assert b._depth < .01
before = len(b.findChildren(QVariantAnimation))
for _ in range(20):
    b.click()
assert len(b.findChildren(QVariantAnimation)) == before == 3
w.navigate(4)
QTest.qWait(450)
counter = w.pulse_labels["done"]
assert isinstance(counter, MotionCounter)
counter.setText("25")
assert counter.text() == "25"
counter._anim.setCurrentTime(150)
assert 0 < counter._shown < 25
w.fields["animations"].setChecked(False)
assert counter._shown == 25
assert not b._press_anim.state() == QVariantAnimation.State.Running
w.close()
''', tmp_path)
