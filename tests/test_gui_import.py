from test_gui import run_gui_script


def test_playlist_review_status_retry_and_nonfatal_lyrics(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import sys
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
import tubecraft.core as core
from tubecraft.app import Window
from tubecraft.core import Store
from tubecraft.spotify_import import Track, Playlist
app = QApplication([])
w = Window(Store(Path(sys.argv[1]) / "state.db"))
p = w.spotify_import
w.navigate(6)
playlist = Playlist("Review", [Track("First", "Artist", 180, "Album"),
                               Track("Second", "Artist", 181, "Album"),
                               Track("Third", "Artist", 182, "Album")], 3, "test fixture")
p.set_playlist(playlist)
assert p.table.rowCount() == 3 and not w.queue.jobs
assert not p.table.item(0, 1).icon().isNull()
assert p.legal_note.isHidden() is False and "Some countries" in p.legal_note.text()
p.table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
p.lyrics.setChecked(True)
assert w.fields["music_lyrics"].isChecked()
p.bitrate.setCurrentIndex(2)
assert w.saved["audio_quality"] == "320K"
core.dependencies = lambda options: {"ffmpeg": "/test", "ffprobe": "/test", "deno": "/test"}
w.queue.pump = lambda: None
p.queue_selected()
assert len(w.queue.jobs) == 2
assert all(j["options"]["audio_quality"] == "320K" for j in w.queue.jobs.values())
p.queue_selected()
assert len(w.queue.jobs) == 2, "Queued rows must not enqueue twice"
first, failed = p.rows[0]["job"], p.rows[2]["job"]
w.queue.set_state(first, "Running")
assert p.rows[0]["status"] == "Resolving"
w.queue.progress.emit(first, {"status": "resolving", "attempt": 2, "attempts": 6, "query": "Artist First official audio"})
assert "Name variant 2/6" in p.table.item(0, 6).text()
w.queue.item.emit(first, {"title": "Artist First"})
w.queue.progress.emit(first, {"downloaded_bytes": 50, "total_bytes": 100})
assert p.rows[0]["status"] == "Downloading" and p.rows[0]["percent"] == 50
audio = Path(sys.argv[1]) / "first.mp3"
audio.write_bytes(b"audio")
lyric_requests = []
w.queue.lyrics.add = lambda *args: lyric_requests.append(args)
w.queue.file_done(first, {"filepath": str(audio), "title": "First"})
w.queue.set_state(first, "Completed")
assert p.rows[0]["status"] == "Downloaded" and p.rows[0]["path"] == str(audio)
assert lyric_requests
w.queue.lyric_status(first, "lyrics unavailable: test network outage")
assert p.rows[0]["status"] == "Downloaded"
assert "lyrics unavailable" in p.rows[0]["lyrics"]
w.queue.lyric_status(first, "no lyrics found")
assert "no lyrics found" in p.table.item(0, 5).text()
w.queue.errors[failed] = "No YouTube match"
w.queue.set_state(failed, "Failed")
assert p.rows[2]["status"] == "Failed" and p.rows[2]["error"] == "No YouTube match"
assert p.summary.text() == "1 downloaded · 1 failed · 1 pending"
assert abs(p.progress_ring._value - 1 / 3) < 0.01
p.copy_failed()
assert QApplication.clipboard().text() == "Artist - Third"
p.retry_failed()
assert len(w.queue.jobs) == 3
assert p.rows[0]["job"] == first and p.rows[0]["status"] == "Downloaded"
assert p.rows[2]["job"] != failed and p.rows[1]["job"] is None
w.close()
reopened = Window(Store(Path(sys.argv[1]) / "state.db"))
assert reopened.spotify_import.rows[2]["status"] == "Failed", "Interrupted queued imports must remain retryable"
assert reopened.spotify_import.retry_button.isEnabled()
reopened.close()
''', tmp_path)


def test_playlist_review_can_download_one_track(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import sys
from PySide6.QtWidgets import QApplication
import tubecraft.core as core
from tubecraft.app import Window
from tubecraft.core import Store
from tubecraft.spotify_import import Track, Playlist
app = QApplication([])
w = Window(Store(Path(sys.argv[1]) / "state.db"))
p = w.spotify_import
w.navigate(6)
p.set_playlist(Playlist("Singles", [
    Track("First", "Artist", 180, "Album"),
    Track("Second", "Artist", 181, "Album"),
    Track("Third", "Artist", 182, "Album"),
], 3, "test fixture"))
assert p.single_button.text() == "Download this track"
assert not p.single_button.isEnabled()
p.table.selectRow(1)
assert p.single_button.isEnabled()
core.dependencies = lambda options: {"ffmpeg": "/test", "ffprobe": "/test", "deno": "/test"}
w.queue.pump = lambda: None
p.single_button.click()
assert len(w.queue.jobs) == 1
job = next(iter(w.queue.jobs.values()))
assert job["options"]["_track"]["title"] == "Second"
assert p.rows[1]["job"] is not None
assert p.rows[0]["job"] is None and p.rows[2]["job"] is None
assert not p.single_button.isEnabled()
w.close()
''', tmp_path)


def test_playlist_resolver_spinner_cap_and_no_autoqueue(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import sys, time, threading
from PySide6.QtWidgets import QApplication
from tubecraft.app import Window
from tubecraft.core import Store
from tubecraft.spotify_import import Track, Playlist
import tubecraft.import_ui as ui
app = QApplication([])
w = Window(Store(Path(sys.argv[1]) / "state.db"))
p = w.spotify_import
w.navigate(6)
def resolve(url, report, http, **kwargs):
    report("Public embed failed; trying oEmbed")
    threading.Event().wait(.15)
    return Playlist("Large public list", [Track("Track", "Artist", 180)] * 400, 900, "fixture")
ui.resolve_music_playlist = resolve
p.set_url("https://open.spotify.com/playlist/" + "A" * 22)
assert p.busy and not p.spinner.isHidden() and not p.download_button.isEnabled()
deadline = time.monotonic() + 5
while p.busy and time.monotonic() < deadline:
    app.processEvents()
    threading.Event().wait(.01)
assert not p.busy and p.table.rowCount() == 400
assert "showing the first 400 of 900 tracks" in p.message.text()
assert not w.queue.jobs
assert p.legal_note.isHidden() is False
w.close()
''', tmp_path)


def test_playlist_review_is_inside_music_and_accepts_youtube_links(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import sys, time, threading
from PySide6.QtWidgets import QApplication, QCheckBox
from tubecraft.app import Window
from tubecraft.core import Store
from tubecraft.spotify_import import Track, Playlist
import tubecraft.import_ui as ui
app = QApplication([])
w = Window(Store(Path(sys.argv[1]) / "state.db"))
assert w.pages.count() == 6 and w.music_tabs.count() == 2
assert all(w.nav.item(i).text() != "Spotify import" for i in range(w.nav.count()))
assert w.music_tabs.tabText(1) == "Bring your playlist"
assert w.music_tabs.widget(1) is w.playlist_import
assert not any("variant" in c.text().lower() for c in w.findChildren(QCheckBox))
calls = []
def resolve(url, report, http, **kwargs):
    calls.append(url)
    return Playlist("YouTube music playlist", [
        Track("Song", "Artist", 180, source_url="https://youtu.be/abcdefghijk")
    ], 1, "YouTube fixture")
ui.resolve_music_playlist = resolve
w.navigate(5)
w.music_tabs.setCurrentIndex(0)
w.music_urls.setPlainText("https://music.youtube.com/playlist?list=PLabc")
deadline = time.monotonic() + 4
while time.monotonic() < deadline and w.playlist_import.table.rowCount() == 0:
    app.processEvents()
    threading.Event().wait(.01)
assert calls == ["https://music.youtube.com/playlist?list=PLabc"]
assert w.pages.currentIndex() == 5 and w.music_tabs.currentIndex() == 1
assert w.nav.currentItem().text() == "Music"
assert w.playlist_import.rows[0]["track"]["source_url"] == "https://youtu.be/abcdefghijk"
assert not w.queue.jobs
w.close()
''', tmp_path)
