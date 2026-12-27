"""Opt-in live import/search/download check using public metadata and test video."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from tubecraft.core import DEFAULTS, FILE, validate_job
from tubecraft.music import music_download_options
from tubecraft.spotify_import import Track, resolve_playlist

image = Path(sys.argv[1]).resolve()
p = resolve_playlist("https://open.spotify.com/playlist/37i9dQZF1DX4Wsb4d7NKfP",
                     lambda message: print(message, flush=True))
assert len(p.tracks) == min(400, p.total)
assert all(t.title and t.artist and t.duration and t.album for t in p.tracks)
print(f"PASS public Spotify playlist: {len(p.tracks)}/{p.total} complete track records", flush=True)
with tempfile.TemporaryDirectory(prefix="tubecraft-import-test-", dir="/tmp/opencode") as tmp:
    # A publicly indexed music track, rather than a Shorts-only clip (which
    # YouTube may omit from normal search). No predetermined URL is substituted.
    track = Track("Boomer Text", "Matt Storer", 112)
    options = music_download_options({**DEFAULTS, "music_folder": tmp})
    options["_track"] = track.data()
    args = validate_job(options, f"ytsearch5:{track.artist} - {track.title}")
    result = subprocess.run([str(image), "--worker", "--track-job", json.dumps(track.data()), *args],
                            env={**os.environ, "APPIMAGE_EXTRACT_AND_RUN": "1"},
                            capture_output=True, text=True, timeout=180)
    assert result.returncode == 0, result.stdout + result.stderr
    files = [json.loads(line[len(FILE):]) for line in (result.stdout + "\n" + result.stderr).splitlines()
             if line.startswith(FILE)]
    assert files and Path(files[-1]["filepath"]).is_file(), result.stdout
    file = Path(files[-1]["filepath"])
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-of", "json", str(file)],
                           capture_output=True, text=True, check=True)
    tags = json.loads(probe.stdout)["format"].get("tags", {})
    assert tags.get("artist") == "Matt Storer", tags
    print("PASS frozen ytsearch5 matching, audio download and imported artist metadata", flush=True)
