import json
import contextlib
import io
import math
import os
from optparse import OptParseError
from pathlib import Path
import shlex
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from urllib.parse import urlsplit

PROFILES = {
    "Best video + best audio": ["-f", "bv*+ba/b"],
    "1080p": ["-f", "bv*[height<=1080]+ba/b[height<=1080]"],
    "720p": ["-f", "bv*[height<=720]+ba/b[height<=720]"],
    "Audio only · MP3": ["-f", "ba/b", "-x", "--audio-format", "mp3"],
    "Audio only · M4A": ["-f", "ba/b", "-x", "--audio-format", "m4a"],
    "Audio only · FLAC": ["-f", "ba/b", "-x", "--audio-format", "flac"],
    "Custom format string": [],
}
DEFAULTS = {
    "folder": str(Path.home() / "Downloads" / "TubeCraft"),
    "template": "%(title)s [%(id)s].%(ext)s",
    "profile": "Best video + best audio", "custom": "", "manual": "",
    "thumbnail": False, "metadata": True, "chapters": True, "subtitles": False,
    "auto_subs": False, "languages": "en", "sponsor": "", "items": "",
    "cookies": "", "rate": "", "fragments": 4, "proxy": "", "extra": "",
    "concurrency": 2, "theme": "Dark", "ffmpeg": "",
    "media_type": "Video", "video_quality": "Best available", "video_container": "MP4",
    "audio_format": "MP3", "keep_thumbnail": False, "name_style": "Title + ID",
    "music_format": "MP3", "music_thumbnail": True, "music_keep_thumbnail": False,
    "music_metadata": True, "music_folder": str(Path.home() / "Music" / "TubeCraft"),
    "include_lyrics": False, "music_lyrics": False, "audio_quality": "0",
    "sounds": True, "animations": True,
}
VIDEO_QUALITIES = ("Best available", "1080p", "720p")
VIDEO_CONTAINERS = ("MP4", "MKV", "Original")
AUDIO_FORMATS = ("MP3", "M4A", "FLAC")
PROGRESS = "TUBECRAFT_PROGRESS:"
FILE = "TUBECRAFT_FILE:"
ITEM = "TUBECRAFT_ITEM:"


def resource(relative):
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return root / relative


def worker_command():
    if getattr(sys, "frozen", False):
        if os.name == "nt":
            return [str(Path(sys.executable).with_name("TubeCraft-worker.exe")), "--worker"]
        return [sys.executable, "--worker"]
    return [sys.executable, "-m", "tubecraft", "--worker"]


def urls_from_text(text):
    result = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        for url in line.split():
            parts = urlsplit(url)
            if parts.scheme.lower() not in ("https", "http") or not parts.hostname:
                raise ValueError(f"Expected an http(s) URL, got: {url}")
            result.append(url)
    if not result:
        raise ValueError("Paste at least one URL.")
    return result


def binary_path(name, settings):
    suffix = ".exe" if os.name == "nt" else ""
    if name in ("ffmpeg", "ffprobe") and settings.get("ffmpeg"):
        return str(Path(settings["ffmpeg"]).expanduser().resolve() / (name + suffix))
    bundled = resource("bin") / (name + suffix)
    return str(bundled) if bundled.is_file() else shutil.which(name)


def dependencies(settings):
    result = {}
    for name in ("ffmpeg", "ffprobe", "deno"):
        path = binary_path(name, settings)
        try:
            p = subprocess.run([path, "-version" if name != "deno" else "--version"],
                               capture_output=True, timeout=8) if path else None
            result[name] = path if p and p.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            result[name] = None
    return result


def checked_settings(settings):
    if not isinstance(settings, dict):
        raise ValueError("Settings must be an object.")
    s = {**DEFAULTS, **settings}
    for key, default in DEFAULTS.items():
        if type(s[key]) is not type(default):
            raise ValueError(f"Invalid value type for setting '{key}'.")
    if s["profile"] not in PROFILES:
        raise ValueError("Unknown format profile.")
    if not 1 <= s["concurrency"] <= 16 or not 1 <= s["fragments"] <= 64:
        raise ValueError("Concurrency must be 1–16 and fragments must be 1–64.")
    if s["theme"] not in ("Dark", "Light"):
        raise ValueError("Unknown theme.")
    for key, choices in (
        ("media_type", ("Video", "Audio")), ("video_quality", VIDEO_QUALITIES),
        ("video_container", VIDEO_CONTAINERS), ("audio_format", AUDIO_FORMATS),
        ("name_style", ("Title + ID", "Title", "Numbered playlist")),
        ("music_format", AUDIO_FORMATS),
        ("audio_quality", ("0", "192K", "320K")),
    ):
        if s[key] not in choices:
            raise ValueError(f"Unknown selection for {key}.")
    return s


def arguments(settings, url, listing=False):
    s = checked_settings(settings)
    args = ["--ignore-config", "--no-color", "--encoding", "utf-8"]
    ffmpeg = binary_path("ffmpeg", s)
    if ffmpeg:
        args += ["--ffmpeg-location", str(Path(ffmpeg).parent)]
    deno = binary_path("deno", s)
    if deno:
        args += ["--js-runtimes", f"deno:{deno}"]
    for key, flag in (("cookies", "--cookies-from-browser"), ("proxy", "--proxy"),
                      ("items", "--playlist-items")):
        if s[key].strip():
            args += [flag, s[key].strip()]
    if s.get("_single_track"):
        args += ["--no-playlist"]
    # Raw arguments are parsed, not executed through a shell. Users explicitly
    # control yt-dlp, including its powerful --exec option.
    args += shlex.split(s["extra"])
    if listing:
        return args + ["--list-formats", "--skip-download", "--", url]
    if not s["folder"].strip() or not s["template"].strip():
        raise ValueError("Output folder and filename template cannot be empty.")
    args += ["--paths", str(Path(s["folder"]).expanduser().resolve()), "-o", s["template"]]
    if s["manual"].strip():
        args += ["-f", s["manual"].strip()]
    elif s["profile"] == "Custom format string":
        if not s["custom"].strip():
            raise ValueError("Enter a custom format selector.")
        args += ["-f", s["custom"].strip()]
    else:
        args += PROFILES[s["profile"]]
    if s["profile"].startswith("Audio only"):
        args += ["--audio-quality", s["audio_quality"]]
    if not s["profile"].startswith("Audio only") and s["video_container"] != "Original":
        container = s["video_container"].lower()
        if container == "mp4":
            # Prefer widely playable codecs without claiming to transcode.
            args += ["-S", "vcodec:h264,acodec:aac"]
        args += ["--merge-output-format", container, "--remux-video", container]
    for key, flag in (("thumbnail", "--embed-thumbnail"), ("metadata", "--embed-metadata"),
                      ("chapters", "--embed-chapters"), ("subtitles", "--embed-subs"),
                       ("auto_subs", "--write-auto-subs")):
        args.append(flag if s[key] else "--no-" + flag[2:])
    args.append("--write-thumbnail" if s["keep_thumbnail"] else "--no-write-thumbnail")
    if s["languages"].strip():
        args += ["--sub-langs", s["languages"].strip()]
    for key, flag in (("sponsor", "--sponsorblock-remove"), ("rate", "--limit-rate")):
        if s[key].strip():
            args += [flag, s[key].strip()]
    args += ["--concurrent-fragments", str(s["fragments"])]
    # Put instrumentation last so normal overrides don't disable the GUI protocol.
    args += [
        "--newline", "--progress", "--progress-delta", "0.3",
        "--progress-template", "download:" + PROGRESS + "%(progress)j",
        "--progress-template", "postprocess:" + PROGRESS + "%(progress)j",
        "--print", "before_dl:" + ITEM + '%(.{title,playlist_index,playlist_count})j',
        "--print", "after_move:" + FILE + '%(.{filepath,title,id,webpage_url,track,artist,album,duration,uploader})j',
        "--no-simulate", "--no-ignore-errors", "--", url,
    ]
    return args


def validate_job(settings, url, listing=False):
    """Preflight with upstream's parser without starting extraction/network I/O."""
    from yt_dlp import parse_options
    from yt_dlp.options import parseOpts
    track = settings.get("_track")
    if track:
        from tubecraft.spotify_import import Track
        t = Track(**track)
        if url != f"ytsearch5:{t.artist} - {t.title}":
            raise ValueError("Invalid imported track search")
    elif urls_from_text(url) != [url]:
        raise ValueError("Each job must contain exactly one http(s) URL.")
    args = arguments(settings, url, listing)
    output = io.StringIO()
    try:
        with contextlib.redirect_stderr(output), contextlib.redirect_stdout(output):
            # parse_options reads batch files, including stdin for "-". Reject
            # that mode before it can block the GUI or read a user's file.
            _parser, opts, _urls = parseOpts(args)
            if opts.batchfile:
                raise ValueError("Use Import .txt instead of --batch-file.")
            parsed = parse_options(args)
    except (SystemExit, ValueError, TypeError, OptParseError) as exc:
        message = output.getvalue().strip()
        raise ValueError(message or f"Invalid yt-dlp arguments: {exc}") from None
    if parsed.urls != [url] or parsed.options.batchfile:
        raise ValueError("Put URLs in the source field or Import .txt, not in extra arguments.")
    if parsed.options.update_self:
        raise ValueError("Update TubeCraft by rebuilding; the bundled yt-dlp cannot self-update.")
    if any(getattr(parsed.options, key) for key in (
            "list_extractors", "list_extractor_descriptions", "list_impersonate_targets", "ap_list_mso")):
        raise ValueError("Informational yt-dlp commands cannot be used as download/format-list jobs.")
    if not listing:
        opts = parsed.ydl_opts
        if opts.get("skip_download") or any(opts.get(key) for key in (
                "listformats", "list_thumbnails", "listsubtitles", "listautomaticcaptions")):
            raise ValueError("Listing/skip-download arguments cannot be used for a download job. "
                             "Use List available formats instead.")
        if opts.get("outtmpl", {}).get("default") == "-":
            raise ValueError("Downloading to stdout is not supported. Choose a filename template.")
    return args


def number(value):
    """Protocol values may be missing, strings, or non-finite estimates."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return value if math.isfinite(value) and value >= 0 else None
    except OverflowError:
        return None


def human_bytes(value):
    if number(value) is None:
        return "Unknown"
    value = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(value) < 1024 or unit == "TiB":
            return f"{value:.1f} {unit}"
        value /= 1024


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, url TEXT, options TEXT, state TEXT, created REAL);
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY, job TEXT, title TEXT, path TEXT,
                url TEXT, completed REAL, UNIQUE(job, path));
            CREATE TABLE IF NOT EXISTS playlist_import (
                id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL);
        """)
        self.db.execute("UPDATE jobs SET state='Interrupted' WHERE state IN ('Running','Paused','Queued','Cancelling')")
        self.db.commit()

    def settings(self):
        row = self.db.execute("SELECT data FROM settings WHERE id=1").fetchone()
        data = json.loads(row[0]) if row else {}
        if isinstance(data, dict) and "media_type" not in data:
            profile = data.get("profile", "")
            if isinstance(profile, str) and profile.startswith("Audio only · "):
                data["media_type"] = "Audio"
                data["audio_format"] = profile.removeprefix("Audio only · ")
            elif profile in ("1080p", "720p"):
                data["video_quality"] = profile
        return checked_settings(data)

    def save_settings(self, data):
        checked_settings(data)
        self.db.execute("INSERT OR REPLACE INTO settings VALUES (1, ?)", (json.dumps(data),))
        self.db.commit()

    def new_job(self, url, options):
        ident = uuid.uuid4().hex
        self.db.execute("INSERT INTO jobs VALUES (?,?,?,?,?)",
                        (ident, url, json.dumps(options), "Queued", time.time()))
        self.db.commit()
        return ident

    def jobs(self):
        return [{"id": row[0], "url": row[1], "options": json.loads(row[2]), "state": row[3]}
                for row in self.db.execute("SELECT id,url,options,state FROM jobs ORDER BY created")]

    def state(self, ident, state):
        self.db.execute("UPDATE jobs SET state=? WHERE id=?", (state, ident))
        self.db.commit()

    def completed_file(self, ident, data, url):
        path = data.get("filepath")
        if not isinstance(path, str) or not path.strip() or "\0" in path:
            return False
        self.db.execute("INSERT OR IGNORE INTO history(job,title,path,url,completed) VALUES (?,?,?,?,?)",
                        (ident, str(data.get("title") or data.get("id") or ""), path,
                         str(data.get("webpage_url") or url), time.time()))
        self.db.commit()
        return True

    def history(self):
        return self.db.execute(
            "SELECT title,path,url,completed FROM history ORDER BY completed DESC").fetchall()

    def save_import(self, data):
        self.db.execute("INSERT OR REPLACE INTO playlist_import VALUES(1,?)", (json.dumps(data),))
        self.db.commit()

    def load_import(self):
        row = self.db.execute("SELECT data FROM playlist_import WHERE id=1").fetchone()
        return json.loads(row[0]) if row else None
