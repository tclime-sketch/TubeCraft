"""Verify the frozen yt-dlp worker using locally generated media, not a website.

Run on a development machine with ffmpeg/ffprobe and Python, after building.
The release itself still needs no Python installation.
"""
import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

from tubecraft.core import DEFAULTS, FILE, PROFILES, PROGRESS, arguments


def verify_process_controls(image, root, server):
    """Run the actual frozen worker under the GUI's QProcess controller."""
    from PySide6.QtCore import QCoreApplication
    import tubecraft.engine as engine
    from tubecraft.core import Store
    env = dict(os.environ)
    env.pop("APPIMAGE_EXTRACT_AND_RUN", None)
    subprocess.run([str(image), "--appimage-extract"], cwd=root, env=env,
                   check=True, capture_output=True, timeout=60)
    executable = root / "squashfs-root/usr/lib/TubeCraft/TubeCraft"
    original = engine.worker_command
    engine.worker_command = lambda: [str(executable), "--worker"]
    app = QCoreApplication.instance() or QCoreApplication([])
    queue = engine.Queue(Store(root / "queue.sqlite3"), concurrency=2)
    # Padding is fine for a transfer-only fixture; no postprocessing is enabled.
    shutil.copyfile(root / "sample.mp4", root / "large.mp4")
    with (root / "large.mp4").open("ab") as file:
        file.write(b"\0" * (1024 * 1024))
    url = f"http://127.0.0.1:{server.server_port}/large.mp4"
    s = {**DEFAULTS, "folder": str(root / "queue-downloads"),
         "metadata": False, "chapters": False, "rate": "20K"}
    seen = set()
    logs = []
    queue.progress.connect(lambda ident, _: seen.add(ident))
    queue.log.connect(logs.append)

    def wait(predicate):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            app.processEvents()
            if predicate():
                return
            threading.Event().wait(0.01)
        raise AssertionError("Frozen worker timeout\n" + "\n".join(logs))

    try:
        first = queue.add(url, {**s, "template": "one.%(ext)s"})
        second = queue.add(url, {**s, "template": "two.%(ext)s"})
        third = queue.add(url, {**s, "template": "three.%(ext)s"})
        queue.pump()
        assert len(queue.active) == 2 and queue.jobs[third]["state"] == "Queued"
        wait(lambda: first in seen and second in seen)
        queue.pause(first)
        assert queue.jobs[first]["state"] == "Paused"
        if os.sys.platform.startswith("linux"):
            status = Path(f"/proc/{queue.active[first].pid}/status")
            wait(lambda: "\nState:\tT" in status.read_text())
        queue.cancel(first)
        wait(lambda: queue.jobs[first]["state"] == "Cancelled")
        wait(lambda: queue.jobs[third]["state"] == "Running")
        print("PASS frozen QProcess concurrency, pause, cancellation and queue replacement", flush=True)
    finally:
        queue.shutdown()
        engine.worker_command = original
    assert not queue.active


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("appimage", type=Path)
    cli = parser.parse_args()
    image = cli.appimage.resolve()
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise SystemExit("This optional release verification needs host ffmpeg/ffprobe.")
    env = {**os.environ, "APPIMAGE_EXTRACT_AND_RUN": "1"}
    with tempfile.TemporaryDirectory(prefix="tubecraft-release-", dir="/tmp/opencode") as tmp:
        root = Path(tmp)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=green:s=160x90:r=10",
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "1",
                        "-c:v", "libx264", "-c:a", "aac", str(root / "sample.mp4")], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(root / "sample.mp4"),
                        "-c", "copy", "-hls_time", "1", "-hls_playlist_type", "vod",
                        str(root / "stream.m3u8")], check=True)
        (root / "master.m3u8").write_text(
            '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=200000,RESOLUTION=160x90,'
            'CODECS="avc1.64000b,mp4a.40.2"\nstream.m3u8\n')
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(root / "sample.mp4"),
                        "-frames:v", "1", str(root / "cover.jpg")], check=True)
        (root / "captions.vtt").write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nTubeCraft captions\n")
        class Quiet(SimpleHTTPRequestHandler):
            def log_message(self, *_):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(root)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        # Unlike a direct MP4 URL, HLS supplies a known resolution for testing
        # the strict 1080p/720p ceiling selectors without relaxing their syntax.
        url = f"http://127.0.0.1:{server.server_port}/master.m3u8"
        origin = f"http://127.0.0.1:{server.server_port}"
        (root / "index.html").write_text(
            '<html><head><title>TubeCraft test video</title>'
            f'<meta property="og:image" content="{origin}/cover.jpg"></head>'
            '<body><video controls src="master.m3u8">'
            '<track kind="subtitles" srclang="en" label="English" src="captions.vtt">'
            '</video></body></html>')
        count = 0
        try:
            s = {**DEFAULTS, "folder": str(root / "downloads")}
            for profile in PROFILES:
                options = {**s, "profile": profile, "custom": "best",
                           "template": profile.replace("/", "-") + ".%(ext)s"}
                mode = ["--music-job"] if profile.startswith("Audio only") else []
                p = subprocess.run([str(image), "--worker", *mode, *arguments(options, url)],
                                   env=env, capture_output=True, text=True, timeout=120)
                if p.returncode:
                    raise AssertionError(f"{profile}\n{p.stdout}\n{p.stderr}")
                lines = (p.stdout + "\n" + p.stderr).splitlines()
                files = [json.loads(line[len(FILE):]) for line in lines if line.startswith(FILE)]
                assert files and Path(files[-1]["filepath"]).is_file(), p.stdout
                assert any(line.startswith(PROGRESS) for line in lines), p.stderr
                probe = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
                     "-of", "json", files[-1]["filepath"]], capture_output=True, text=True, check=True)
                types = {s["codec_type"] for s in json.loads(probe.stdout)["streams"]}
                assert "audio" in types
                if not profile.startswith("Audio only"):
                    assert "video" in types
                print(f"PASS {profile}: {Path(files[-1]['filepath']).suffix}", flush=True)
                count += 1
            p = subprocess.run([str(image), "--worker", *arguments(s, url, listing=True)],
                               env=env, capture_output=True, text=True, timeout=120)
            assert p.returncode == 0 and "Available formats" in p.stdout, p.stdout + p.stderr
            print(f"PASS frozen format listing; {count} profile downloads and ffprobe checks")
            for container in ("MP4", "MKV"):
                options = {**s, "video_container": container, "thumbnail": True,
                           "keep_thumbnail": True, "subtitles": True, "languages": "en.*",
                           "template": f"covers-{container}.%(ext)s"}
                p = subprocess.run([str(image), "--worker", *arguments(options, origin + "/index.html")],
                                   env=env, capture_output=True, text=True, timeout=120)
                assert p.returncode == 0, p.stdout + p.stderr
                files = [json.loads(line[len(FILE):]) for line in (p.stdout + "\n" + p.stderr).splitlines()
                         if line.startswith(FILE)]
                assert files and Path(files[-1]["filepath"]).suffix == "." + container.lower(), p.stdout
                media = Path(files[-1]["filepath"])
                assert list(media.parent.glob(f"covers-{container}.*jpg")), "Thumbnail not retained"
                probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                                        "-of", "json", str(media)],
                                       capture_output=True, text=True, check=True)
                data = json.loads(probe.stdout)
                assert any(stream["codec_type"] == "subtitle" for stream in data["streams"]), data
                assert any(stream.get("disposition", {}).get("attached_pic") or
                           stream["codec_type"] == "attachment" for stream in data["streams"]), data
                assert data["format"].get("tags", {}).get("title"), data
                print(f"PASS {container}: embedded cover, retained thumbnail, subtitles and metadata", flush=True)
            verify_process_controls(image, root, server)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()
