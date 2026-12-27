"""Opt-in live service checks. Saves short public test media in a temporary folder.

Spotify metadata uses the in-app importer; no Spotify audio requests are made.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from tubecraft.core import DEFAULTS, FILE, validate_job
from tubecraft.music import music_download_options, music_links


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("appimage", type=Path)
    parser.add_argument("--youtube-url", default="https://music.youtube.com/watch?v=Kx9NHWUghfA")
    parser.add_argument("--soundcloud-url", default="https://soundcloud.com/ethmusic/lostin-powers-she-so-heavy")
    args = parser.parse_args()
    image = args.appimage.resolve()
    with tempfile.TemporaryDirectory(prefix="tubecraft-live-music-", dir="/tmp/opencode") as tmp:
        for label, url in (("YouTube Music", args.youtube_url), ("SoundCloud", args.soundcloud_url)):
            link, = music_links(url)
            assert link.downloadable
            options = music_download_options({**DEFAULTS, "music_folder": tmp, "music_format": "MP3",
                                              "music_keep_thumbnail": True})
            cmd = validate_job(options, link.url)
            # Bound a network test; these flags don't change audio/cover behavior.
            cmd = cmd[:-2] + ["--socket-timeout", "20", "--retries", "1",
                             "--extractor-retries", "1", "--no-playlist"] + cmd[-2:]
            result = subprocess.run([str(image), "--worker", "--music-job", *cmd],
                                    env={**os.environ, "APPIMAGE_EXTRACT_AND_RUN": "1"},
                                    capture_output=True, text=True, timeout=180)
            assert result.returncode == 0, result.stdout + result.stderr
            files = [json.loads(line[len(FILE):]) for line in
                     (result.stdout + "\n" + result.stderr).splitlines() if line.startswith(FILE)]
            assert files, result.stdout + result.stderr
            file = Path(files[-1]["filepath"])
            assert file.suffix == ".mp3" and file.stat().st_size > 0
            probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                                    "-of", "json", str(file)], capture_output=True, text=True, check=True)
            data = json.loads(probe.stdout)
            assert any(s["codec_type"] == "audio" for s in data["streams"])
            assert any(s.get("disposition", {}).get("attached_pic") for s in data["streams"]), data
            assert data["format"].get("tags", {}).get("title"), data
            print(f"PASS {label}: actual MP3 download, embedded cover and title metadata", flush=True)
        spotify, = music_links("https://open.spotify.com/track/Example")
        assert not spotify.downloadable
        print("PASS Spotify: separate metadata-import flow; no direct Spotify audio extraction", flush=True)


if __name__ == "__main__":
    main()
