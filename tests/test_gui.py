import os
import subprocess
import sys


def gui_env(tmp_path):
    return {**os.environ, "QT_QPA_PLATFORM": "offscreen",
            "TUBECRAFT_DATA_DIR": str(tmp_path / "data"),
            "XDG_DATA_HOME": str(tmp_path / "data"),
            "XDG_CONFIG_HOME": str(tmp_path / "config")}


def run_gui_script(script, tmp_path):
    p = subprocess.run([sys.executable, "-c", script, str(tmp_path)],
                       env=gui_env(tmp_path), capture_output=True, text=True, timeout=45)
    assert p.returncode == 0, p.stdout + p.stderr


def test_gui_smoke_in_separate_process(tmp_path):
    p = subprocess.run([sys.executable, "-m", "tubecraft", "--self-test"],
                       env=gui_env(tmp_path), capture_output=True, text=True, timeout=45)
    assert p.returncode == 0, p.stdout + p.stderr
    assert '"gui": "ok"' in p.stdout
    assert '"checks_passed": true' in p.stdout


def test_simple_selection_controls_and_persistence(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import sys
from PySide6.QtWidgets import QApplication, QScrollArea
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from yt_dlp import parse_options
from tubecraft.core import DEFAULTS, Store, validate_job
from tubecraft.app import Window
app = QApplication([])
store = Store(Path(sys.argv[1]) / "state.db")
# Previously saved advanced commands must not silently affect new downloads.
store.save_settings({**DEFAULTS, "extra": "--exec dangerous", "manual": "137", "custom": "all"})
w = Window(store)
assert not hasattr(w, "command") and "extra" not in w.fields and "manual" not in w.fields
assert not w.download_button.isEnabled()
w.urls.setPlainText("https://")
assert not w.download_button.isEnabled()
w.urls.setPlainText("https://example.com/one\nhttps://example.com/two")
assert w.download_button.isEnabled() and w.download_button.text() == "Download 2 links"
w.audio_button.click()
assert w.media_type == "Audio" and not w.quality.isEnabled()
w.fields["audio_format"].setCurrentText("FLAC")
QTest.mouseClick(w.fields["thumbnail"], Qt.MouseButton.LeftButton)
assert w.fields["thumbnail"].isChecked()
w.fields["keep_thumbnail"].setChecked(True)
s = w.settings()
assert s["profile"] == "Audio only · FLAC" and s["extra"] == s["manual"] == s["custom"] == ""
p = parse_options(validate_job(s, "https://example.com/video"))
assert p.ydl_opts["writethumbnail"]
assert any(pp["key"] == "FFmpegExtractAudio" and pp["preferredcodec"] == "flac"
           for pp in p.ydl_opts["postprocessors"])
w.video_button.click()
w.quality.setCurrentText("720p")
w.video_format.setCurrentText("MKV")
w.fields["subtitles"].setChecked(True)
w.fields["auto_subs"].setChecked(True)
w.fields["languages"].setCurrentText("Portuguese")
w.fields["remove_sponsors"].setChecked(True)
w.fields["name_style"].setCurrentText("Numbered playlist")
s = w.settings()
assert s["profile"] == "720p" and s["languages"] == "pt.*" and s["sponsor"] == "all"
assert s["video_container"] == "MKV" and "%(playlist_index" in s["template"]
assert s["subtitles"] and s["auto_subs"]
w.fields["theme"].setCurrentText("Light")
w.persist()
assert store.settings()["theme"] == "Light"
w.saved["ffmpeg"] = "/missing/custom/path"
w.reset_ffmpeg()
assert w.settings()["ffmpeg"] == ""
w.navigate(3)
w.resize(900, 650)
w.show()
app.processEvents()
assert w.pages.widget(3).findChild(QScrollArea) is not None
w.close()
assert not w.save_timer.isActive() and w.queue.closing
reopened = Store(Path(sys.argv[1]) / "state.db")
assert reopened.settings()["video_container"] == "MKV"
assert reopened.settings()["video_quality"] == "720p"
''', tmp_path)


def test_job_cards_progress_and_library_search(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import sys
from PySide6.QtWidgets import QApplication
from tubecraft.core import DEFAULTS, Store
from tubecraft.app import Window
app = QApplication([])
store = Store(Path(sys.argv[1]) / "state.db")
w = Window(store)
ident = w.queue.add("https://example.com/video", DEFAULTS)
w.add_queue_row(ident)
w.queue.set_state(ident, "Interrupted")
card = w.job_widgets[ident]
bar = card.progress
w.job_progress(ident, {"status": "processing"})
assert bar.maximum() == 0
w.queue.set_state(ident, "Completed")
assert bar.maximum() == 1000 and bar.value() == 1000
assert card.folder.isHidden() is False and card.retry.isHidden()
w.job_progress(ident, {"status": "downloading", "total_bytes": "NA", "eta": float("inf"),
                      "downloaded_bytes": None, "speed": "NA"})
assert bar.maximum() == 0
w.queue.set_state(ident, "Failed")
assert bar.maximum() == 1000 and card.retry.isHidden() is False
w.queue.set_state(ident, "Queued")
assert bar.value() == 0 and card.transfer.text() == "Waiting to start"
w.job_progress(ident, {"total_bytes": 100, "downloaded_bytes": 100})
w.job_item(ident, {"title": "Next", "playlist_index": 2, "playlist_count": 3})
assert bar.value() == 0 and card.title.text() == "2/3 · Next"
w.queue.set_state(ident, "Completed")
w.queue_filter.setCurrentText("In progress")
assert card.isHidden()
w.queue_filter.setCurrentText("Finished")
assert not card.isHidden()
store.completed_file(ident, {"filepath": "/test/File.mp4", "title": "A test video"}, "https://example.com")
w.refresh_history()
w.history_search.setText("not found")
assert w.history_table.isRowHidden(0)
w.history_search.setText("TEST")
assert not w.history_table.isRowHidden(0)
w.close()
assert not w.save_timer.isActive() and not w.queue.active
''', tmp_path)


def test_second_instance_cannot_interrupt_live_jobs(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import os, subprocess, sys
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication
from tubecraft.core import DEFAULTS, Store
from tubecraft.app import instance_lock
app = QApplication([])
app.setApplicationName("TubeCraft")
app.setOrganizationName("TubeCraft")
path = Path(os.environ["TUBECRAFT_DATA_DIR"])
lock = instance_lock(path)
assert lock is not None
store = Store(path / "tubecraft.sqlite3")
ident = store.new_job("https://example.com/video", DEFAULTS)
store.state(ident, "Running")
child = subprocess.run([sys.executable, "-m", "tubecraft", "--self-test"],
                       capture_output=True, text=True, timeout=20)
assert child.returncode == 2, child.stdout + child.stderr
assert "already running" in child.stderr
assert store.db.execute("SELECT state FROM jobs WHERE id=?", (ident,)).fetchone()[0] == "Running"
lock.unlock()
''', tmp_path)


def test_corrupt_settings_reported_without_reset(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import os, subprocess, sys
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication
from tubecraft.core import Store
app = QApplication([])
app.setApplicationName("TubeCraft")
app.setOrganizationName("TubeCraft")
path = Path(os.environ["TUBECRAFT_DATA_DIR"])
store = Store(path / "tubecraft.sqlite3")
store.db.execute("INSERT INTO settings VALUES (1, ?)", ("{invalid-json",))
store.db.commit()
child = subprocess.run([sys.executable, "-m", "tubecraft", "--self-test"],
                       capture_output=True, text=True, timeout=20)
assert child.returncode == 1
assert "Existing data has not been reset" in child.stderr
assert store.db.execute("SELECT data FROM settings WHERE id=1").fetchone()[0] == "{invalid-json"
''', tmp_path)


def test_download_button_real_transfer_and_missing_tools_guard(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import functools, sys, threading, time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from PySide6.QtWidgets import QApplication
import tubecraft.app as gui
from tubecraft.core import Store
app = QApplication([])
root = Path(sys.argv[1])
(root / "sample.mp4").write_bytes(b"test media\n" * 32768)
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass
server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
threading.Thread(target=server.serve_forever, daemon=True).start()
w = gui.Window(Store(root / "state.db"))
w.urls.setPlainText(f"http://127.0.0.1:{server.server_port}/sample.mp4")
w.folder_display.setText(str(root / "downloads"))
w.fields["metadata"].setChecked(False)
w.video_format.setCurrentText("Original")
gui.dependencies = lambda _settings: {"ffmpeg": None, "ffprobe": None, "deno": None}
warnings = []
w.fix_dependencies = lambda: warnings.append(True)
w.enqueue()
assert warnings and not w.queue.jobs
# Transfer-only fixture: dependency availability is controlled, no transcoding.
gui.dependencies = lambda _settings: {"ffmpeg": "/test", "ffprobe": "/test", "deno": "/test"}
try:
    w.download_button.click()
    assert w.pages.currentIndex() == 1
    deadline = time.monotonic() + 20
    while w.queue.active and time.monotonic() < deadline:
        app.processEvents()
        threading.Event().wait(0.01)
    assert len(w.queue.jobs) == 1
    ident = next(iter(w.queue.jobs))
    assert w.queue.jobs[ident]["state"] == "Completed", w.log.toPlainText()
    assert w.job_widgets[ident].progress.value() == 1000
    assert len(w.history_data) == 1
    assert Path(w.history_data[0][1]).is_file()
    assert not w.urls.toPlainText() and not w.download_button.isEnabled()
    assert "1 finished" in w.queue_count.text()
finally:
    w.queue.shutdown()
    w.close()
    server.shutdown()
    server.server_close()
''', tmp_path)


def test_music_page_routes_spotify_and_queues_only_supported_audio(tmp_path):
    run_gui_script(r'''
from pathlib import Path
import sys
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
import tubecraft.app as gui
from tubecraft.core import Store, DEFAULTS
app = QApplication([])
store = Store(Path(sys.argv[1]) / "state.db")
w = gui.Window(store)
w.navigate(5)
assert w.pages.currentIndex() == 5 and w.nav.currentItem().text() == "Music"
assert not w.music_download_button.isEnabled()
w.music_urls.setPlainText("https://open.spotify.com/track/AbC123")
assert not w.music_download_button.isEnabled()
assert not w.spotify_button.isHidden()
opened = []
gui.QDesktopServices.openUrl = lambda url: opened.append(url.toString()) or True
w.spotify_button.click()
assert opened == []
assert "playlist URL" in w.music_note.text()
assert not w.queue.jobs
w.music_urls.setPlainText("https://music.youtube.com/watch?v=BaW_jenozKc\n"
                         "https://soundcloud.com/artist/track\n"
                         "spotify:album:AbC123")
assert w.music_download_button.isEnabled() and not w.spotify_button.isHidden()
w.fields["music_format"].setCurrentText("FLAC")
w.fields["music_keep_thumbnail"].setChecked(True)
w.music_folder.setText(str(Path(sys.argv[1]) / "music"))
assert w.music_options()["profile"] == "Audio only · FLAC"
assert w.music_options()["thumbnail"] and w.music_options()["keep_thumbnail"]
assert not w.music_options()["subtitles"]
assert w.media_type == "Video", "Music must not change the separate video form"
# Queue integration, without accessing third-party networks.
gui.dependencies = lambda options: {"ffmpeg": "/test", "ffprobe": "/test", "deno": "/test"}
w.queue.pump = lambda: None
w.music_download_button.click()
assert len(w.queue.jobs) == 2
assert all("spotify" not in job["url"] for job in w.queue.jobs.values())
assert all(job["options"]["profile"] == "Audio only · FLAC" for job in w.queue.jobs.values())
assert all(job["options"]["folder"] == str(Path(sys.argv[1]) / "music") for job in w.queue.jobs.values())
assert w.music_urls.toPlainText() == "https://open.spotify.com/album/AbC123"
assert w.pages.currentIndex() == 1
assert store.settings()["music_format"] == "FLAC"
w.navigate(5)
w.music_urls.setPlainText("https://not-supported.example/track")
assert not w.music_download_button.isEnabled() and w.spotify_button.isHidden()
w.close()
''', tmp_path)
