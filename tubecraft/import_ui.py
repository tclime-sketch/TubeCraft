"""In-app public playlist review and per-row queue/lyrics status."""
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
    QHeaderView, QComboBox,
)

from tubecraft.background import Tasks
from tubecraft.net import PublicHTTP
from tubecraft.spotify_import import Track, import_track_file
from tubecraft.playlists import playlist_url, resolve_music_playlist
from tubecraft.theme import ProgressRing, add_shadow, symbol_icon
from tubecraft.motion import SmoothProgressBar

LEGAL_NOTE = ("Some countries permit private, personal-use copies of copyrighted music in limited circumstances. "
              "Laws and service terms vary. Only save music you are authorized to download; "
              "you are responsible for not sharing or redistributing it.")


class PlaylistImportPage(QWidget):
    def __init__(self, window):
        super().__init__()
        from tubecraft.app import button, label, symbol_tile
        self.window = window
        self.rows = []
        self.title = ""
        self.total = 0
        self.notice = ""
        self.route = ""
        self.busy = False
        self.notes = []
        self.tasks = Tasks(self)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 8, 10, 4)
        layout.setSpacing(8)
        header_row = QHBoxLayout()
        header_row.setSpacing(12)
        header_row.addWidget(symbol_tile("playlist", "pink", 42), 0, Qt.AlignmentFlag.AlignTop)
        header_text = QVBoxLayout()
        header_text.setSpacing(2)
        header_text.addWidget(label("Bring your playlist.", "headingSmall"))
        header_text.addWidget(label("Spotify, YouTube / YouTube Music, SoundCloud and other yt-dlp-supported playlists.",
                                    "muted", True))
        header_row.addLayout(header_text, 1)
        layout.addLayout(header_row)
        url_panel = QFrame()
        url_panel.setObjectName("inlinePanel")
        url_row = QHBoxLayout(url_panel)
        url_row.setContentsMargins(10, 6, 10, 6)
        url_row.setSpacing(8)
        self.url = QLineEdit()
        self.url.setMinimumHeight(40)
        self.url.setPlaceholderText("Paste a playlist link from your music platform…")
        self.url.addAction(symbol_icon("link", "pink", 20), QLineEdit.ActionPosition.LeadingPosition)
        self.resolve_button = button("Resolve / retry", self.resolve, "tonal", "refresh", "blue")
        self.resolve_button.setMinimumHeight(40)
        url_row.addWidget(self.url, 1)
        url_row.addWidget(self.resolve_button)
        layout.addWidget(url_panel)
        self.legal_note = label(LEGAL_NOTE, "legalNote", True)
        self.legal_note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.legal_note)  # Permanent; never hidden or replaced by an error.
        self.spinner = SmoothProgressBar()
        self.spinner.setRange(0, 0)
        self.spinner.setFixedHeight(6)
        self.spinner.hide()
        layout.addWidget(self.spinner)
        self.message = label("Paste a public playlist link. The list resolves before anything downloads.", "muted", True)
        layout.addWidget(self.message)
        choices_panel = QFrame()
        choices_panel.setObjectName("inlinePanel")
        choices = QHBoxLayout(choices_panel)
        choices.setContentsMargins(12, 6, 12, 6)
        choices.setSpacing(10)
        choices.addWidget(label("Audio format", "optionLabel"))
        self.format = QComboBox()
        self.format.setMinimumWidth(96)
        self.format.addItems(["MP3", "M4A", "FLAC"])
        self.format.setCurrentText(window.fields["music_format"].currentText())
        self.format.currentTextChanged.connect(window.fields["music_format"].setCurrentText)
        window.fields["music_format"].currentTextChanged.connect(self.format.setCurrentText)
        choices.addWidget(self.format)
        self.bitrate = QComboBox()
        self.bitrate.setMinimumWidth(190)
        self.bitrate.addItem("Best available bitrate", "0")
        self.bitrate.addItem("192 kbps", "192K")
        self.bitrate.addItem("320 kbps", "320K")
        self.bitrate.setCurrentIndex(max(0, self.bitrate.findData(window.saved["audio_quality"])))
        self.bitrate.currentIndexChanged.connect(self.save_bitrate)
        choices.addWidget(self.bitrate)
        self.lyrics = QCheckBox("Include lyrics")
        self.lyrics.setChecked(window.fields["music_lyrics"].isChecked())
        self.lyrics.toggled.connect(window.fields["music_lyrics"].setChecked)
        window.fields["music_lyrics"].toggled.connect(self.lyrics.setChecked)
        choices.addWidget(self.lyrics)
        choices.addStretch()
        layout.addWidget(choices_panel)
        layout.addWidget(label("Automatic music-name variants are always on when a recording cannot be matched or saved.",
                               "muted", True))
        self.table = QTableWidget(0, 7)
        self.table.setMinimumHeight(190)
        self.table.setHorizontalHeaderLabels(["Save", "Track", "Artist", "Duration", "Album", "Status", "File / details"])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setIconSize(QSize(22, 22))
        table_header = self.table.horizontalHeader()
        table_header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        table_header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table_header.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.table.itemChanged.connect(self.selected_changed)
        table_wrap = QFrame()
        table_wrap.setObjectName("tableWrap")
        add_shadow(table_wrap, blur=26, dy=8, alpha=48)
        wrap_layout = QVBoxLayout(table_wrap)
        wrap_layout.setContentsMargins(1, 1, 1, 1)
        wrap_layout.addWidget(self.table)
        layout.addWidget(table_wrap, 1)
        dock = QFrame()
        dock.setObjectName("dock")
        add_shadow(dock, blur=30, dy=10, alpha=74)
        dock_layout = QVBoxLayout(dock)
        dock_layout.setContentsMargins(16, 8, 16, 10)
        dock_layout.setSpacing(7)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(button("Select all", lambda: self.select_all(True), "small", "select_all", "mint"))
        actions.addWidget(button("Deselect all", lambda: self.select_all(False), "small", "deselect_all", "slate"))
        self.single_button = button("Download this track", self.queue_one, "small", "download", "blue")
        self.single_button.setToolTip("Select one row in the table to download just that track.")
        actions.addWidget(self.single_button)
        actions.addStretch()
        dock_layout.addLayout(actions)
        secondary = QHBoxLayout()
        secondary.setSpacing(8)
        secondary.addWidget(button("Import CSV / JSON", self.import_file, "small", "upload", "indigo"))
        self.retry_button = button("Retry failed", self.retry_failed, "small", "refresh", "amber")
        secondary.addWidget(self.retry_button)
        secondary.addWidget(button("Copy failed tracks", self.copy_failed, "small", "copy", "coral"))
        secondary.addStretch()
        dock_layout.addLayout(secondary)
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.progress_ring = ProgressRing(46)
        bottom.addWidget(self.progress_ring, 0, Qt.AlignmentFlag.AlignVCenter)
        self.summary = label("", "summary")
        bottom.addWidget(self.summary, 1)
        self.download_button = button("Download selected", self.queue_selected, "primary", "download", "coral")
        self.download_button.setMinimumSize(176, 44)
        bottom.addWidget(self.download_button)
        dock_layout.addLayout(bottom)
        layout.addWidget(dock)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(650)
        self.debounce.timeout.connect(self.resolve)
        self.generation = 0
        self.url.textChanged.connect(self.url_changed)
        self.table.itemSelectionChanged.connect(self.update_summary)
        window.queue.changed.connect(self.job_changed)
        window.queue.progress.connect(self.progress)
        window.queue.item.connect(self.downloading)
        window.queue.file_saved.connect(self.file_saved)
        window.queue.lyrics_status.connect(self.lyrics_status)
        saved = window.store.load_import()
        if saved:
            self.rows = saved.get("rows", [])[:400]
            self.title, self.total = saved.get("title", ""), saved.get("total", 0)
            self.notice = saved.get("notice", "") or (
                f"showing the first 400 of {self.total} tracks" if self.total > 400 else "")
            self.route = saved.get("route", "Restored playlist")
            self.message.setText(f"{self.title} · {self.route}\n" +
                                 (self.notice or f"{len(self.rows)} tracks restored."))
            self.url.blockSignals(True)
            self.url.setText(saved.get("url", ""))
            self.url.blockSignals(False)
            for row in self.rows:
                job = window.queue.jobs.get(row.get("job"), {})
                if row.get("job") and job.get("state") in ("Failed", "Cancelled"):
                    row.update(status="Failed", error=row.get("error") or job.get("state"))
                elif (row.get("status") in ("Resolving", "Downloading")
                      or row.get("job") and job.get("state") == "Interrupted"):
                    row.update(status="Failed", error="Interrupted. Retry this track.")
                elif row.get("job") and job.get("state") == "Completed" and row.get("path"):
                    row["status"] = "Downloaded"
                if str(row.get("lyrics", "")).startswith("looking"):
                    row["lyrics"] = "lyrics unavailable: previous lookup was interrupted"
            self.render()
        else:
            self.update_summary()

    def save_bitrate(self):
        self.window.saved["audio_quality"] = self.bitrate.currentData()
        self.window.save_timer.start(400)

    def url_changed(self):
        # A late response for the old URL must never replace a newer review.
        self.generation += 1
        self.busy = False
        self.spinner.hide()
        self.resolve_button.setEnabled(True)
        self.download_button.setEnabled(False)
        self.debounce.start()

    def set_url(self, url):
        self.url.setText(url)
        self.debounce.stop()
        self.resolve()

    def resolve(self):
        self.debounce.stop()
        try:
            playlist_url(self.url.text())
        except ValueError as exc:
            self.message.setText(str(exc))
            return
        if self.has_active_jobs():
            self.message.setText("Finish or cancel the current playlist downloads before loading another list.")
            return
        self.generation += 1
        generation = self.generation
        url = self.url.text()
        settings = self.window.music_options()
        self.busy = True
        self.spinner.show()
        self.resolve_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.notes = []
        self.message.setText("Resolving public playlist metadata…")

        def report(text):
            if generation == self.generation:
                self.notes.append(text)
                self.message.setText(text)
                self.message.setToolTip("\n".join(self.notes))

        def success(playlist):
            if generation != self.generation:
                return
            self.set_playlist(playlist)

        def error(text):
            if generation != self.generation:
                return
            self.busy = False
            self.spinner.hide()
            self.resolve_button.setEnabled(True)
            self.message.setText(text)
            self.update_summary()

        self.tasks.submit(lambda emit: resolve_music_playlist(
            url, emit, PublicHTTP(self.tasks.cancel), settings=settings, cancel=self.tasks.cancel),
                          success, error, report)

    def set_playlist(self, playlist):
        self.busy = False
        self.spinner.hide()
        self.resolve_button.setEnabled(True)
        self.title, self.total = playlist.title, playlist.total
        self.notice, self.route = playlist.notice, playlist.route
        self.rows = [dict(track=t.data(), selected=True, status="Pending", job=None,
                          path="", error="", lyrics="") for t in playlist.tracks]
        self.message.setText(f"{playlist.title} · {playlist.route}\n" +
                             (playlist.notice or f"{len(self.rows)} tracks ready to review."))
        self.render()
        self.persist()
        sound = getattr(self.window, "sound", None)
        if sound is not None:
            sound.play("jingle")
        notifier = getattr(self.window, "notify", None)
        if callable(notifier) and self.window.isVisible():
            count = len(self.rows)
            notifier(f"Playlist ready · {count} track{'s' if count != 1 else ''}", "playlist", "pink")

    def render(self):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.rows))
        for index, row in enumerate(self.rows):
            track = Track(**row["track"])
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            check.setCheckState(Qt.CheckState.Checked if row["selected"] else Qt.CheckState.Unchecked)
            self.table.setItem(index, 0, check)
            track_item = QTableWidgetItem(track.title)
            track_item.setIcon(symbol_icon("music", ("coral", "orange", "amber", "green",
                                                    "teal", "blue", "indigo", "pink")[index % 8], 22))
            self.table.setItem(index, 1, track_item)
            values = [track.artist,
                      f"{int(track.duration)//60}:{int(track.duration)%60:02}" if track.duration else "Unknown",
                      track.album or "Not supplied", "", ""]
            for col, value in enumerate(values, 2):
                self.table.setItem(index, col, QTableWidgetItem(value))
            self.table.setRowHeight(index, 44)
            self.refresh_row(index)
        self.table.blockSignals(False)
        self.update_summary()

    def refresh_row(self, index):
        from PySide6.QtGui import QColor
        row = self.rows[index]
        status = row["status"]
        text = ("✓ Downloaded" if status == "Downloaded" else "✗ Failed" if status == "Failed" else status)
        if status == "Downloaded" and row.get("lyrics"):
            note = row["lyrics"]
            if note.startswith("no lyrics found"):
                text += " · no lyrics found"
            elif note.startswith("lyrics unavailable"):
                text += " · lyrics unavailable"
            elif note.startswith("lyrics saved"):
                text += " · lyrics saved"
            elif note.startswith("looking"):
                text += " · lyrics pending"
        if row.get("percent") and status == "Downloading":
            text += f" · {row['percent']}%"
        self.table.item(index, 5).setText(text)
        colors = getattr(self.window, "c", {})
        self.table.item(index, 5).setForeground(QColor(
            colors.get("success", "#6fe7c8") if status == "Downloaded"
            else colors.get("error", "#ff9f90") if status == "Failed"
            else colors.get("status_muted", "#9ec3b9")))
        detail = row.get("path") if status == "Downloaded" else row.get("error", "")
        if status == "Resolving":
            detail = row.get("search", "Reading metadata and finding a matching recording…")
        if row.get("lyrics"):
            detail = (detail or "") + "\n" + row["lyrics"]
        self.table.item(index, 6).setText(detail or "")
        self.table.item(index, 6).setToolTip(detail or "")

    def update_summary(self):
        done = sum(r["status"] == "Downloaded" for r in self.rows)
        failed = sum(r["status"] == "Failed" for r in self.rows)
        pending = len(self.rows) - done - failed
        self.summary.setText(f"{done} downloaded · {failed} failed · {pending} pending")
        total = len(self.rows)
        self.progress_ring.set_progress(done / total if total else 0.0,
                                        getattr(self.window, "c", None))
        self.retry_button.setEnabled(failed > 0 and not self.busy)
        self.download_button.setEnabled(not self.busy and any(
            r["selected"] and r["status"] == "Pending" and not r.get("job") for r in self.rows))
        single = self.single_candidate()
        self.single_button.setEnabled(not self.busy and single is not None)

    def single_candidate(self):
        if not hasattr(self, "table"):
            return None
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            return None
        index = selected[0].row()
        if not 0 <= index < len(self.rows):
            return None
        row = self.rows[index]
        if row["status"] == "Pending" and not row.get("job"):
            return row
        if row["status"] == "Failed":
            return row
        return None

    def queue_one(self):
        row = self.single_candidate()
        if row is not None:
            self.queue_rows([row])

    def selected_changed(self, item):
        if item.column() == 0 and item.row() < len(self.rows):
            self.rows[item.row()]["selected"] = item.checkState() == Qt.CheckState.Checked
            self.persist()
            self.update_summary()

    def select_all(self, checked):
        for row in self.rows:
            if row["status"] == "Pending":
                row["selected"] = checked
        self.render()
        self.persist()

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import a track list", "", "Track lists (*.csv *.json)")
        if path:
            try:
                if self.has_active_jobs():
                    raise ValueError("Finish or cancel active playlist jobs first.")
                self.set_playlist(import_track_file(path))
            except Exception as exc:
                self.message.setText(str(exc))

    def has_active_jobs(self):
        return any(self.window.queue.jobs.get(r.get("job"), {}).get("state")
                   in ("Queued", "Running", "Paused", "Cancelling") for r in self.rows)

    def queue_selected(self):
        self.queue_rows([r for r in self.rows if r["selected"] and r["status"] == "Pending" and not r.get("job")])

    def retry_failed(self):
        self.queue_rows([r for r in self.rows if r["status"] == "Failed"])

    def queue_rows(self, rows):
        from tubecraft.core import dependencies
        if not rows or self.busy:
            return
        options = self.window.music_options()
        deps = dependencies(options)
        if not deps["ffmpeg"] or not deps["ffprobe"]:
            self.window.fix_dependencies()
            return
        for row in rows:
            try:
                track = Track(**row["track"])
                opts = {**options, "_track": track.data()}
                opts.update(_track_index=self.rows.index(row) + 1, _track_count=len(self.rows))
                url = f"ytsearch5:{track.artist} - {track.title}"
                ident = self.window.queue.add(url, opts)
                row.update(job=ident, status="Pending", path="", error="", lyrics="", percent=0)
                self.window.add_queue_row(ident)
            except Exception as exc:
                row.update(status="Failed", error=str(exc), job=None)
        self.persist()
        self.render()
        self.window.queue.pump()

    def for_job(self, ident):
        return [(index, row) for index, row in enumerate(self.rows) if row.get("job") == ident]

    def job_changed(self, ident, state):
        for index, row in self.for_job(ident):
            if state == "Running":
                row["status"] = "Resolving"
            elif state in ("Failed", "Cancelled", "Interrupted"):
                row.update(status="Failed", error=self.window.queue.errors.get(ident) or state)
            elif state == "Completed":
                if row.get("path"):
                    row["status"] = "Downloaded"
                else:
                    row.update(status="Failed", error="No output file was produced.")
            self.refresh_row(index)
        self.persist()
        self.update_summary()

    def downloading(self, ident, data):
        for index, row in self.for_job(ident):
            row["status"] = "Downloading"
            self.refresh_row(index)

    def progress(self, ident, data):
        from tubecraft.core import number
        for index, row in self.for_job(ident):
            total = number(data.get("total_bytes")) or number(data.get("total_bytes_estimate"))
            got = number(data.get("downloaded_bytes")) or 0
            if data.get("status") == "resolving":
                row["status"] = "Resolving"
                row["search"] = (
                    f"Name variant {data['attempt']}/{data.get('attempts', '?')}: {data.get('query', '')}"
                    if data.get("attempt") else data.get("query", "Original source"))
            else:
                row["status"] = "Downloading"
                row["percent"] = int(min(got, total) / total * 100) if total else 0
            self.refresh_row(index)

    def file_saved(self, ident, data):
        for index, row in self.for_job(ident):
            row["path"] = data["filepath"]
            self.refresh_row(index)
        self.persist()

    def lyrics_status(self, ident, text):
        for index, row in self.for_job(ident):
            row["lyrics"] = text
            self.refresh_row(index)
        self.persist()

    def copy_failed(self):
        failed = [r for r in self.rows if r["status"] == "Failed"]
        QApplication.clipboard().setText("\n".join(
            f'{r["track"]["artist"]} - {r["track"]["title"]}' for r in failed))
        if failed:
            sound = getattr(self.window, "sound", None)
            if sound is not None:
                sound.play("success")
            notifier = getattr(self.window, "notify", None)
            if callable(notifier):
                notifier("Failed tracks copied", "copy", "coral")

    def persist(self):
        if self.rows:
            self.window.store.save_import(dict(title=self.title, total=self.total, rows=self.rows, url=self.url.text(),
                                              notice=self.notice, route=self.route))

    def shutdown(self):
        self.debounce.stop()
        self.tasks.shutdown()


# Existing data/tests/extensions can keep the old name; the UI is now generic.
SpotifyImportPage = PlaylistImportPage
