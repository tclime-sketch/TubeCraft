from PySide6.QtCore import QObject, Signal
from tubecraft.background import Tasks
from tubecraft.lyrics import LyricsClient
from tubecraft.net import PublicHTTP
from tubecraft.spotify_import import Track


class LyricsService(QObject):
    status = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tasks = Tasks(self)
        self.http = PublicHTTP(self.tasks.cancel)

    def add(self, ident, audio, metadata):
        try:
            track = Track(metadata.get("track") or metadata.get("title"),
                          metadata.get("artist") or metadata.get("uploader"),
                          metadata.get("duration") or 0, metadata.get("album") or "")
        except (ValueError, TypeError):
            self.status.emit(ident, "no lyrics found (artist/title metadata unavailable)")
            return
        self.status.emit(ident, "looking for lyrics…")

        def fetch(_report):
            self.http.wait(.35)
            return LyricsClient(self.http).save(audio, track)

        self.tasks.submit(fetch, lambda text: self.status.emit(ident, text),
                          lambda error: self.status.emit(ident, f"lyrics unavailable: {error}"))
