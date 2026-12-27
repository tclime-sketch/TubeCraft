"""TubeCraft's deliberately simple, selection-only desktop interface."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

from PySide6.QtCore import QLockFile, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPainter, QColor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QMainWindow,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
    QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from tubecraft import __version__
from tubecraft.core import (
    AUDIO_FORMATS, DEFAULTS, VIDEO_CONTAINERS, VIDEO_QUALITIES, Store,
    dependencies, human_bytes, number, resource, urls_from_text, validate_job,
)
from tubecraft.engine import Queue
from tubecraft.music import music_download_options, music_links
from tubecraft.playlists import looks_like_playlist, playlist_url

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


def label(text, style="", wrap=False):
    w = QLabel(text)
    if style:
        w.setObjectName(style)
    w.setWordWrap(wrap)
    w.setTextFormat(Qt.TextFormat.PlainText)
    return w


def button(text, callback, style=""):
    w = QPushButton(text)
    if style:
        w.setObjectName(style)
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    # Never forward clicked(bool) to optional application parameters.
    w.clicked.connect(lambda _checked=False: callback())
    return w


def card(title, description=""):
    w = QFrame()
    w.setObjectName("card")
    layout = QVBoxLayout(w)
    layout.setContentsMargins(22, 18, 22, 18)
    layout.setSpacing(14)
    if title:
        layout.addWidget(label(title, "section"))
    if description:
        layout.addWidget(label(description, "muted", True))
    return w, layout


def scroll_body(parent_layout):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    body = QWidget()
    layout = QVBoxLayout(body)
    layout.setContentsMargins(0, 0, 8, 0)
    layout.setSpacing(16)
    area.setWidget(body)
    parent_layout.addWidget(area, 1)
    return layout


class Toggle(QCheckBox):
    """Keyboard/accessibility-compatible switch with a restrained painted track."""
    def __init__(self, title):
        super().__init__()
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setFixedSize(44, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setOpacity(1 if self.isEnabled() else 0.35)
        p.setBrush(QColor("#549d80" if self.isChecked() else "#65736d"))
        p.drawRoundedRect(1, 2, 42, 22, 11, 11)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(24 if self.isChecked() else 4, 5, 16, 16)
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QColor("#b1c9bd"))
            p.drawRoundedRect(0, 0, 43, 25, 12, 12)
        p.end()


class JobCard(QFrame):
    def __init__(self, job, window):
        super().__init__()
        self.job = job
        self.setObjectName("card")
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(20, 17, 20, 17)
        self.layout.setSpacing(10)
        top = QHBoxLayout()
        self.title = label(job["url"], "jobTitle", True)
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        top.addWidget(self.title, 1)
        self.badge = label("", "badge")
        top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        self.layout.addLayout(top)
        options = job["options"]
        profile = options.get("profile", DEFAULTS["profile"])
        summary = profile.replace("Best video + best audio", "Video · Best available")
        self.summary = label(summary, "muted")
        self.layout.addWidget(self.summary)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.layout.addWidget(self.progress)
        bottom = QHBoxLayout()
        self.transfer = label("Waiting to start", "muted")
        self.transfer.setWordWrap(True)
        bottom.addWidget(self.transfer, 1)
        ident = job["id"]
        self.pause = button("Pause", lambda: window.queue.pause(ident), "small")
        self.cancel = button("Cancel", lambda: window.queue.cancel(ident), "small")
        self.retry = button("Retry", lambda: window.retry_job(ident), "small")
        self.folder = button("Show folder", lambda: window.open_job_folder(ident), "small")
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
        self.fields = {}
        self.job_widgets = {}
        self.setWindowTitle("TubeCraft")
        self.setWindowIcon(QIcon(str(resource("assets/tubecraft.svg"))))
        self.resize(1160, 920)
        self.setMinimumSize(900, 650)
        self.queue = Queue(store, self.saved["concurrency"], self)
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.persist)

        shell = QWidget()
        main = QHBoxLayout(shell)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(194)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(18, 30, 18, 22)
        sl.addWidget(label("TubeCraft", "brand"))
        sl.addWidget(label("A little less complicated.", "muted", True))
        sl.addSpacing(34)
        self.nav = QListWidget()
        self.nav.setAccessibleName("Main navigation")
        self.nav.setObjectName("navigation")
        self.nav.addItems([name for name, _page in NAV_PAGES])
        sl.addWidget(self.nav)
        sl.addWidget(label("LOCAL. PRIVATE. YOURS.", "eyebrow"))
        sl.addWidget(label(f"TubeCraft {__version__}", "muted"))
        main.addWidget(side)
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(30, 27, 24, 24)
        cl.setSpacing(16)
        self.warning = QFrame()
        self.warning.setObjectName("warning")
        wl = QHBoxLayout(self.warning)
        wl.setContentsMargins(14, 10, 14, 10)
        self.warning_text = label("", wrap=True)
        wl.addWidget(self.warning_text, 1)
        wl.addWidget(button("Set up", self.fix_dependencies, "small"))
        cl.addWidget(self.warning)
        self.pages = QStackedWidget()
        cl.addWidget(self.pages, 1)
        main.addWidget(content, 1)
        self.setCentralWidget(shell)
        self.build_download()
        self.build_queue()
        self.build_history()
        self.build_settings()
        self.build_log()
        self.build_music()
        from tubecraft.import_ui import PlaylistImportPage
        self.playlist_import = PlaylistImportPage(self)
        self.spotify_import = self.playlist_import  # Saved import compatibility.
        self.music_tabs.addTab(self.playlist_import, "Bring your playlist")
        self.music_import_timer = QTimer(self)
        self.music_import_timer.setSingleShot(True)
        self.music_import_timer.setInterval(650)
        self.music_import_timer.timeout.connect(self.auto_import_playlist)
        self.music_urls.textChanged.connect(lambda: self.music_import_timer.start())
        self.nav.currentRowChanged.connect(lambda row: self.pages.setCurrentIndex(NAV_PAGES[row][1]))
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

    def navigate(self, page):
        if page == 6:  # Older code/extensions used a separate import page.
            self.music_tabs.setCurrentIndex(1)
            page = 5
        self.nav.setCurrentRow(next(row for row, (_name, index) in enumerate(NAV_PAGES) if index == page))

    def page(self, title, description):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)
        layout.addWidget(label(title, "heading"))
        layout.addWidget(label(description, "muted", True))
        self.pages.addWidget(page)
        return layout

    def select(self, key, choices, current=None):
        combo = QComboBox()
        combo.setMinimumHeight(40)
        combo.setAccessibleName(key.replace("_", " "))
        for text, value in (choices.items() if isinstance(choices, dict) else ((s, s) for s in choices)):
            combo.addItem(text, value)
        value = self.saved.get(key) if current is None else current
        index = combo.findData(value)
        combo.setCurrentIndex(max(0, index))
        self.fields[key] = combo
        return combo

    def toggle(self, key, title, description, parent, row=None, col=0):
        box = QWidget()
        box.setObjectName("optionRow")
        layout = QHBoxLayout(box)
        layout.setContentsMargins(0, 6, 0, 6)
        text = QVBoxLayout()
        text.setSpacing(3)
        text.addWidget(label(title, "optionTitle"))
        text.addWidget(label(description, "muted", True))
        layout.addLayout(text, 1)
        switch = Toggle(title)
        switch.setChecked(bool(self.saved.get(key)))
        self.fields[key] = switch
        layout.addWidget(switch)
        if row is None:
            parent.addWidget(box)
        else:
            parent.addWidget(box, row, col)
        return box

    def build_download(self):
        layout = self.page("Make it yours.", "Save a video or just the audio. No commands. No guesswork.")
        body = scroll_body(layout)
        source, sl = card("1   Add your links")
        sl.setSpacing(10)
        source_top = QHBoxLayout()
        source_top.addWidget(label("Videos, playlists or channels. One link per line.", "muted"), 1)
        source_top.addWidget(button("Import list", self.import_batch, "small"))
        source_top.addWidget(button("Paste links", self.paste_links, "small"))
        sl.addLayout(source_top)
        self.urls = QPlainTextEdit()
        self.urls.setAccessibleName("Video or audio links")
        self.urls.setPlaceholderText("Paste a link here…")
        self.urls.setFixedHeight(68)
        self.urls.textChanged.connect(self.source_changed)
        sl.addWidget(self.urls)
        self.source_note = label("You can add more than one link.", "muted")
        sl.addWidget(self.source_note)
        body.addWidget(source)

        output, ol = card("2   Choose what to save")
        mode = QHBoxLayout()
        self.video_button = button("Video + audio", lambda: self.set_media("Video"), "segment")
        self.audio_button = button("Audio only", lambda: self.set_media("Audio"), "segment")
        for b in (self.video_button, self.audio_button):
            b.setCheckable(True)
            b.setMinimumHeight(44)
            mode.addWidget(b, 1)
        ol.addLayout(mode)
        self.media_type = self.saved["media_type"]
        grid = QGridLayout()
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(7)
        self.quality_label = label("Quality", "optionTitle")
        grid.addWidget(self.quality_label, 0, 0)
        grid.addWidget(label("File format", "optionTitle"), 0, 1)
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

        extras, el = card("3   The finishing touches")
        toggles = QGridLayout()
        toggles.setHorizontalSpacing(30)
        toggles.setColumnStretch(0, 1)
        toggles.setColumnStretch(1, 1)
        self.toggle("thumbnail", "Embed cover art", "Put the thumbnail inside the file.", toggles, 0, 0)
        self.toggle("keep_thumbnail", "Save thumbnail", "Keep a separate image beside the file.", toggles, 0, 1)
        self.subtitle_box = self.toggle("subtitles", "Include subtitles", "Embed them when available.", toggles, 1, 0)
        self.toggle("metadata", "Keep media details", "Save the title, creator and chapters.", toggles, 1, 1)
        self.lyrics_box = self.toggle("include_lyrics", "Include lyrics", "Save optional LRCLIB .lrc / .txt beside audio.", toggles, 2, 0)
        el.addLayout(toggles)
        self.language_row = QWidget()
        self.language_row.setObjectName("optionRow")
        lr = QHBoxLayout(self.language_row)
        lr.setContentsMargins(0, 0, 0, 0)
        lr.addWidget(label("Subtitle language", "muted"))
        lr.addWidget(self.select("languages", LANGUAGES), 1)
        self.toggle("auto_subs", "Automatic captions", "Use them if published subtitles are missing.", lr)
        el.addWidget(self.language_row)
        body.addWidget(extras)

        body.addStretch()

        destination = QWidget()
        dl = QVBoxLayout(destination)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(8)
        folder_row = QHBoxLayout()
        folder_row.addWidget(label("Save to", "muted"))
        self.folder_display = QLineEdit(self.saved["folder"])
        self.folder_display.setReadOnly(True)
        self.folder_display.setAccessibleName("Download folder")
        self.fields["folder"] = self.folder_display
        folder_row.addWidget(self.folder_display, 1)
        folder_row.addWidget(button("Change folder", self.choose_folder, "small"))
        dl.addLayout(folder_row)
        layout.addWidget(destination)

        footer = QHBoxLayout()
        info = QVBoxLayout()
        info.setSpacing(4)
        self.review = label("", "section")
        info.addWidget(self.review)
        info.addWidget(label("Files stay on your device.", "muted"))
        footer.addLayout(info, 1)
        self.download_button = button("Download", self.enqueue, "primary")
        self.download_button.setMinimumSize(172, 48)
        footer.addWidget(self.download_button)
        layout.addLayout(footer)

    def build_queue(self):
        layout = self.page("Your downloads", "A clear view of what is downloading, waiting or ready.")
        top = QHBoxLayout()
        self.queue_count = label("", "muted")
        top.addWidget(self.queue_count, 1)
        self.queue_filter = QComboBox()
        self.queue_filter.addItems(["All downloads", "In progress", "Finished", "Needs attention"])
        self.queue_filter.currentIndexChanged.connect(self.refresh_queue)
        top.addWidget(self.queue_filter)
        top.addWidget(button("New download", lambda: self.navigate(0), "small"))
        layout.addLayout(top)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        self.queue_body = QWidget()
        self.queue_layout = QVBoxLayout(self.queue_body)
        self.queue_layout.setContentsMargins(0, 0, 8, 0)
        self.queue_layout.setSpacing(12)
        self.queue_empty = label("Nothing here yet.\nAdd a link and your downloads will appear here.", "empty", True)
        self.queue_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.queue_layout.addWidget(self.queue_empty)
        self.queue_layout.addStretch()
        area.setWidget(self.queue_body)
        layout.addWidget(area, 1)

    def build_history(self):
        layout = self.page("Your library", "Everything you have saved, ready to open.")
        top = QHBoxLayout()
        self.history_search = QLineEdit()
        self.history_search.setPlaceholderText("Find a saved download…")
        self.history_search.setClearButtonEnabled(True)
        self.history_search.textChanged.connect(self.filter_history)
        top.addWidget(self.history_search, 1)
        top.addWidget(button("Open file", self.open_history_file, "small"))
        top.addWidget(button("Show folder", lambda: self.open_history_file(folder=True), "small"))
        layout.addLayout(top)
        self.history_empty = label("Your saved files will live here.\nFinish your first download to get started.", "empty", True)
        self.history_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.history_empty, 1)
        self.history_table = QTableWidget(0, 3)
        self.history_table.setHorizontalHeaderLabels(["Name", "Location", "Saved"])
        self.history_table.verticalHeader().hide()
        self.history_table.setShowGrid(False)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header = self.history_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.cellDoubleClicked.connect(lambda *_: self.open_history_file())
        layout.addWidget(self.history_table, 1)

    def preference(self, parent, title, widget, description=""):
        row = QHBoxLayout()
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(label(title, "optionTitle"))
        if description:
            text.addWidget(label(description, "muted", True))
        row.addLayout(text, 1)
        widget.setMinimumWidth(170)
        row.addWidget(widget)
        parent.addLayout(row)

    def build_settings(self):
        layout = self.page("A few preferences", "Simple choices. Remembered automatically.")
        body = scroll_body(layout)
        general, gl = card("Make yourself at home")
        self.preference(gl, "Appearance", self.select("theme", ["Dark", "Light"]))
        self.preference(gl, "Download at once", self.select("concurrency", {"1 download": 1, "2 downloads": 2,
                            "3 downloads": 3, "4 downloads": 4}),
                        "Paused downloads keep their place.")
        self.preference(gl, "File names", self.select("name_style", list(TEMPLATES)))
        body.addWidget(general)
        downloads, dl = card("Download preferences")
        self.preference(dl, "Playlist size", self.select("items", PLAYLISTS),
                        "Applies when a link contains more than one video.")
        self.preference(dl, "Speed limit", self.select("rate", RATES), "Limit each download, or leave it unlimited.")
        browsers = {"Do not use cookies": "", "Firefox": "firefox", "Chrome": "chrome",
                    "Chromium": "chromium", "Brave": "brave", "Edge": "edge", "Vivaldi": "vivaldi"}
        self.preference(dl, "Browser sign-in", self.select("cookies", browsers),
                        "Only choose this for content you can access in that browser.")
        self.saved["remove_sponsors"] = bool(self.saved["sponsor"])
        self.toggle("remove_sponsors", "Skip sponsored segments", "Uses community SponsorBlock data when available.", dl)
        body.addWidget(downloads)
        tools, tl = card("Media tools")
        self.dependency_label = label("", "muted", True)
        tl.addWidget(self.dependency_label)
        tr = QHBoxLayout()
        tr.addWidget(button("Choose ffmpeg folder", self.choose_ffmpeg, "small"))
        tr.addWidget(button("Use automatic detection", self.reset_ffmpeg, "small"))
        tr.addWidget(button("Check again", self.check_dependencies, "small"))
        tr.addStretch()
        tl.addLayout(tr)
        body.addWidget(tools)
        about, al = card("TubeCraft", "Built for a quieter way to download. No telemetry. No cloud account.")
        al.addWidget(label(f"Version {__version__} · Python + PySide6 · Powered by yt-dlp", "muted", True))
        link = QLabel(f'<a href="{UPSTREAM}">yt-dlp upstream and supported sites</a>')
        link.setOpenExternalLinks(True)
        al.addWidget(link)
        al.addWidget(label("Only save content you are authorized to download. Browser access depends on "
                           "profile permissions and an unlocked keyring. TubeCraft is independent of yt-dlp and ArtCraft.",
                           "muted", True))
        body.addWidget(about)
        body.addStretch()

    def build_log(self):
        layout = self.page("Activity", "If something does not work, the details are here.")
        row = QHBoxLayout()
        row.addWidget(label("Actual output from the download engine.", "muted"), 1)
        row.addWidget(button("Save activity", self.save_log, "small"))
        row.addWidget(button("Clear", lambda: self.log.clear(), "small"))
        layout.addLayout(row)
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
        outer.addWidget(self.music_tabs, 1)
        tracks_tab = QWidget()
        layout = QVBoxLayout(tracks_tab)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(14)
        self.music_tabs.addTab(tracks_tab, "Tracks & links")
        body = scroll_body(layout)
        source, sl = card("1   Add music links")
        providers = QHBoxLayout()
        for name in ("YouTube Music", "SoundCloud", "Spotify · import"):
            providers.addWidget(label(name, "badge"))
        providers.addStretch()
        providers.addWidget(button("Paste links", self.paste_music_links, "small"))
        providers.addWidget(button("Import list", self.import_music_batch, "small"))
        sl.addLayout(providers)
        self.music_urls = QPlainTextEdit()
        self.music_urls.setAccessibleName("Music links from YouTube Music, SoundCloud or Spotify")
        self.music_urls.setPlaceholderText(
            "https://music.youtube.com/watch?v=…\nhttps://soundcloud.com/artist/track\nhttps://open.spotify.com/track/…")
        self.music_urls.setFixedHeight(110)
        self.music_urls.textChanged.connect(self.music_source_changed)
        sl.addWidget(self.music_urls)
        self.music_note = label("Tracks and playlists welcome. One link per line.", "muted", True)
        sl.addWidget(self.music_note)
        body.addWidget(source)
        options, ol = card("2   Make it your own")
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
        self.toggle("music_thumbnail", "Include cover art", "Embed artwork in the audio file.", grid, 0, 0)
        self.toggle("music_keep_thumbnail", "Save artwork image", "Also save a separate cover image.", grid, 0, 1)
        self.toggle("music_metadata", "Keep song details", "Keep title, artist and album when supplied.", grid, 1, 0)
        self.toggle("music_lyrics", "Include lyrics", "Save synced .lrc or plain .txt if available.", grid, 1, 1)
        ol.addLayout(grid)
        body.addWidget(options)
        spotify, spl = card("Bring a playlist from your platform")
        spl.addWidget(label(
            "Use the Bring your playlist tab for Spotify, YouTube / YouTube Music, SoundCloud and "
            "other supported playlists. Automatic name-variant retries are always enabled.", "muted", True))
        spl.addWidget(button("Bring your playlist", lambda: self.navigate(6), "small"),
                      0, Qt.AlignmentFlag.AlignLeft)
        self.spotify_button = button("Review playlist", self.review_music_playlist, "small")
        self.spotify_button.setVisible(False)
        body.addWidget(spotify)
        body.addStretch()
        folder_row = QHBoxLayout()
        folder_row.addWidget(label("Music folder", "muted"))
        self.music_folder = QLineEdit(self.saved["music_folder"])
        self.music_folder.setReadOnly(True)
        self.music_folder.setAccessibleName("Music download folder")
        self.fields["music_folder"] = self.music_folder
        folder_row.addWidget(self.music_folder, 1)
        folder_row.addWidget(button("Change folder", self.choose_music_folder, "small"))
        outer.addLayout(folder_row)
        footer = QHBoxLayout()
        footer.addWidget(label("Audio downloads appear in Downloads and Library.", "muted", True), 1)
        footer.addWidget(self.spotify_button)
        self.music_download_button = button("Download audio", self.enqueue_music, "primary")
        self.music_download_button.setMinimumSize(180, 48)
        footer.addWidget(self.music_download_button)
        layout.addLayout(footer)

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
        text = self.music_urls.toPlainText().strip()
        if not text:
            self.music_note.setText("Tracks and playlists welcome. One link per line.")
            return
        try:
            source_urls = urls_from_text(text)
            if len(source_urls) == 1 and looks_like_playlist(source_urls[0]):
                self.music_note.setText("This playlist will open for review inside Music before downloading.")
                self.spotify_button.setVisible(True)
                self.music_download_button.setVisible(False)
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
            if spotify:
                details.append("Review playlist links in Music → Bring your playlist.")
                self.spotify_button.setVisible(True)
                self.music_download_button.setVisible(bool(downloadable))
                self.spotify_button.setText("Review playlist")
            self.music_note.setText("\n".join(details))
        except ValueError as exc:
            self.music_note.setText(str(exc))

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
            lists = [url for url in candidates if looks_like_playlist(url)]
            if lists:
                self.navigate(6)
                self.playlist_import.set_url(lists[0])
                return
            links = music_links(self.music_urls.toPlainText())
            audio = [link for link in links if link.downloadable]
            if not audio:
                self.music_source_changed()
                return
            options = self.music_options()
            for link in audio:
                validate_job(options, link.url)
            deps = dependencies(options)
            if not deps["ffmpeg"] or not deps["ffprobe"]:
                self.fix_dependencies()
                return
            for link in audio:
                ident = self.queue.add(link.url, options)
                self.add_queue_row(ident)
            if not self.persist():
                self.queue.pump()
            # Keep Spotify links available for the playlist review action.
            self.music_urls.setPlainText("\n".join(link.url for link in links if not link.downloadable))
            self.navigate(1)
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.error(str(exc))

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
            if len(links) == 1 and looks_like_playlist(links[0]):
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
            return
        try:
            urls = urls_from_text(text)
            self.source_note.setText(f"{len(urls)} link{'s' if len(urls) != 1 else ''} ready. Playlists are handled automatically.")
            self.download_button.setText("Download" if len(urls) == 1 else f"Download {len(urls)} links")
            self.download_button.setEnabled(True)
        except ValueError:
            self.source_note.setText("Use complete links starting with https:// or http://.")
            self.download_button.setEnabled(False)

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

    def job_state(self, ident, state):
        self.job_widgets[ident].state(state)
        if state == "Completed" and ident in self.queue.lyrics_results:
            self.show_lyrics_status(ident, self.queue.lyrics_results[ident])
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
        self.filter_history()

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

    def error(self, text):
        QMessageBox.warning(self, "TubeCraft", text)

    def apply_theme(self, *_):
        dark = self.fields["theme"].currentData() == "Dark"
        c = dict(bg="#151a19", panel="#1e2522", sidebar="#101513", fg="#e8eee9",
                 muted="#9baaa1", border="#303d35", alt="#252f29", accent="#b7e3c9",
                 input="#171e1a", warning="#3b3424", selected="#283c31") if dark else dict(
                 bg="#f4f6f2", panel="#ffffff", sidebar="#e9eee7", fg="#24382c",
                 muted="#607369", border="#dce4da", alt="#edf2eb", accent="#2e674a",
                 input="#f8faf6", warning="#fff0cf", selected="#d8e9da")
        c["chevron"] = str(resource("assets/chevron.svg"))
        c.update(error_bg="#422d2a" if dark else "#fae5df", error_fg="#efb6a7" if dark else "#9a3926",
                 paused_bg="#3d3726" if dark else "#f5ecd0", paused_fg="#dbce9d" if dark else "#756024")
        self.setStyleSheet("""
            QWidget { background: %(bg)s; color: %(fg)s; font-family: "Inter", "Noto Sans", sans-serif; font-size: 13px; }
            QFrame#sidebar, QListWidget#navigation { background: %(sidebar)s; }
            QLabel { background: transparent; }
            QLabel#brand { font-size: 25px; font-weight: 750; letter-spacing: -0.5px; }
            QLabel#heading { font-size: 32px; font-weight: 700; letter-spacing: -0.6px; }
            QLabel#section { font-size: 15px; font-weight: 650; }
            QLabel#optionTitle { font-size: 13px; font-weight: 550; }
            QLabel#jobTitle { font-size: 15px; font-weight: 600; }
            QLabel#muted { color: %(muted)s; font-size: 12px; }
            QLabel#eyebrow { color: %(muted)s; font-size: 10px; letter-spacing: 1.1px; }
            QLabel#empty { color: %(muted)s; font-size: 15px; padding: 48px; }
            QLabel#badge { background: %(selected)s; color: %(fg)s; border-radius: 5px; padding: 5px 9px; font-size: 11px; }
            QLabel#badge[status="error"] { background: %(error_bg)s; color: %(error_fg)s; }
            QLabel#badge[status="paused"] { background: %(paused_bg)s; color: %(paused_fg)s; }
            QFrame#card { background: %(panel)s; border: 1px solid %(border)s; border-radius: 12px; }
            QWidget#optionRow { background: transparent; }
            QLineEdit, QPlainTextEdit, QComboBox {
                background: %(input)s; border: 1px solid %(border)s; border-radius: 7px; padding: 10px; selection-background-color: #46775b;
            }
            QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border-color: %(accent)s; }
            QComboBox { padding-right: 28px; }
            QComboBox::drop-down { border: none; width: 25px; }
            QComboBox::down-arrow { image: url("%(chevron)s"); width: 16px; height: 16px; }
            QComboBox QAbstractItemView { background: %(panel)s; selection-background-color: %(selected)s; padding: 4px; }
            QComboBox:disabled { color: %(muted)s; }
            QPlainTextEdit#console { font-family: "DejaVu Sans Mono", monospace; font-size: 12px; }
            QPushButton { background: %(panel)s; border: 1px solid %(border)s; border-radius: 7px; padding: 10px 15px; font-weight: 550; }
            QPushButton:hover { background: %(alt)s; border-color: %(accent)s; }
            QPushButton:focus { border-color: %(accent)s; }
            QPushButton:disabled { color: %(muted)s; background: %(alt)s; }
            QPushButton#small { padding: 7px 11px; font-size: 12px; }
            QPushButton#primary { background: %(accent)s; color: %(bg)s; border: none; font-size: 14px; font-weight: 650; }
            QPushButton#primary:disabled { background: %(alt)s; color: %(muted)s; }
            QPushButton#segment { background: %(input)s; }
            QPushButton#segment:checked { background: %(selected)s; border: 1px solid %(accent)s; color: %(fg)s; }
            QListWidget#navigation { border: none; outline: none; font-size: 13px; }
            QListWidget#navigation::item { padding: 14px 12px; margin-bottom: 5px; border-radius: 7px; }
            QListWidget#navigation::item:selected { background: %(selected)s; color: %(fg)s; }
            QListWidget#navigation::item:hover { background: %(alt)s; }
            QScrollArea { border: none; background: transparent; }
            QScrollBar:vertical { width: 7px; background: transparent; margin: 3px 0; }
            QScrollBar::handle:vertical { background: %(border)s; border-radius: 3px; min-height: 28px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QTableWidget { border: 1px solid %(border)s; border-radius: 9px; background: %(panel)s; selection-background-color: %(selected)s; }
            QHeaderView::section { background: %(panel)s; padding: 14px 10px; border: none; border-bottom: 1px solid %(border)s; color: %(muted)s; }
            QTableWidget::item { padding: 10px; border-bottom: 1px solid %(border)s; }
            QProgressBar { background: %(border)s; border: none; border-radius: 3px; }
            QProgressBar::chunk { background: #64ae8a; border-radius: 3px; }
            QFrame#warning { background: %(warning)s; border-radius: 8px; }
            QToolTip { background: %(panel)s; color: %(fg)s; border: 1px solid %(border)s; padding: 6px; }
            QTabWidget::pane { border: none; }
            QTabBar::tab { background: %(panel)s; color: %(muted)s; padding: 11px 20px; border-bottom: 2px solid %(border)s; }
            QTabBar::tab:selected { color: %(fg)s; border-bottom: 2px solid %(accent)s; }
        """ % c)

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
