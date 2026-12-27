import threading

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class Events(QObject):
    result = Signal(object)
    error = Signal(str)
    progress = Signal(str)


class Task(QRunnable):
    def __init__(self, function, events):
        super().__init__()
        self.function = function
        self.events = events

    def run(self):
        try:
            self.events.result.emit(self.function(self.events.progress.emit))
        except Exception as exc:
            self.events.error.emit(str(exc))


class Tasks(QObject):
    """Own event lifetimes; cancellation never terminates the GUI thread."""
    def __init__(self, parent=None, parallel=1):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(parallel)
        self.cancel = threading.Event()
        self.events = []

    def submit(self, function, result, error, progress=lambda message: None):
        events = Events(self)
        self.events.append(events)
        events.result.connect(result)
        events.error.connect(error)
        events.progress.connect(progress)
        self.pool.start(Task(function, events))

    def shutdown(self):
        self.cancel.set()
        self.pool.clear()
        # HTTP operations have bounded timeouts. Do not delete live signal objects.
        self.pool.waitForDone(20000)
