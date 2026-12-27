"""One metadata-only playlist importer for Spotify and yt-dlp-supported sites."""
import re
from urllib.parse import parse_qs, urlsplit, urlunsplit

from tubecraft.core import arguments
from tubecraft.spotify_import import LIMIT, Playlist, Track, playlist_id, resolve_playlist


def playlist_url(url):
    p = urlsplit(url.strip())
    if (p.scheme.lower() not in ("http", "https") or not p.hostname
            or p.username or p.password):
        raise ValueError("Paste a complete http(s) playlist URL.")
    if p.hostname in ("open.spotify.com", "www.open.spotify.com"):
        playlist_id(url)
    if p.port is not None and not 1 <= p.port <= 65535:
        raise ValueError("Invalid playlist URL port.")
    return url.strip()


def looks_like_playlist(url):
    try:
        p = urlsplit(playlist_url(url))
    except ValueError:
        return False
    host = p.hostname
    if host in ("open.spotify.com", "www.open.spotify.com"):
        return True
    if host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"):
        return p.path == "/playlist" or bool(parse_qs(p.query).get("list"))
    if host in ("soundcloud.com", "www.soundcloud.com", "m.soundcloud.com"):
        return "/sets/" in p.path or p.path.rstrip("/").endswith(("/albums", "/sets", "/likes", "/tracks"))
    return False


def track_from_entry(entry, service=""):
    """Keep the original provider URL; do not replace a known source with a search."""
    title = str(entry.get("track") or entry.get("title") or "Unavailable track")
    artist = str(entry.get("artist") or entry.get("creator") or entry.get("uploader")
                 or entry.get("channel") or "Unknown artist")
    artist = re.sub(r"\s+-\s+Topic$", "", artist, flags=re.I)
    if not entry.get("track"):
        split = re.split(r"\s+[-–—]\s+", title, maxsplit=1)
        version_suffix = len(split) == 2 and re.match(
            r"(?i)(?:remaster|live\b|radio edit\b|remix\b|mono\b|stereo\b|acoustic\b|instrumental\b)", split[1])
        if (len(split) == 2 and split[0].strip() and split[1].strip()
                and not entry.get("artist") and not version_suffix):
            artist, title = split[0].strip(), split[1].strip()
    source = entry.get("webpage_url") or entry.get("url") or ""
    if not str(source).startswith(("https://", "http://")):
        ident = str(entry.get("id") or source)
        source = f"https://www.youtube.com/watch?v={ident}" if (
            "youtube" in service.lower() and re.fullmatch(r"[\w-]{11}", ident)) else ""
    duration = entry.get("duration")
    return Track(title, artist, duration if isinstance(duration, (int, float)) else 0,
                 entry.get("album") or "", source_url=str(source))


def resolve_music_playlist(url, report=lambda message: None, http=None, settings=None, cancel=None):
    url = playlist_url(url)
    if urlsplit(url).hostname in ("open.spotify.com", "www.open.spotify.com"):
        return resolve_playlist(url, report, http)
    import yt_dlp
    from tubecraft.core import DEFAULTS
    # A watch URL carrying a playlist ID must resolve the list, not just its video.
    p = urlsplit(url)
    if p.hostname in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"):
        ident = parse_qs(p.query).get("list", [])
        if ident:
            from urllib.parse import urlencode
            url = urlunsplit(("https", p.hostname if p.hostname != "youtu.be" else "www.youtube.com",
                             "/playlist", urlencode({"list": ident[0]}), ""))
    opts = yt_dlp.parse_options(arguments(settings or DEFAULTS, url, listing=True)).ydl_opts

    class Logger:
        def debug(self, message):
            if cancel and cancel.is_set():
                raise InterruptedError("Cancelled")
        def info(self, message):
            self.debug(message)
        def warning(self, message):
            report(f"Provider: {message}")
        def error(self, message):
            report(f"Provider: {message}")

    opts.update(extract_flat="in_playlist", skip_download=True, simulate=True,
                listformats=False, forceprint={}, postprocessors=[], noplaylist=False,
                playlist_items=None, playliststart=1, playlistend=LIMIT + 1,
                playlist_reverse=False, playlist_random=False, lazy_playlist=False,
                socket_timeout=12, retries=1, extractor_retries=1, logger=Logger())
    report("Reading playlist metadata with yt-dlp. No media is being downloaded…")
    with yt_dlp.YoutubeDL(opts) as ydl:
        result = ydl.extract_info(url, download=False)
    if cancel and cancel.is_set():
        raise InterruptedError("Cancelled")
    if not result or result.get("_type") not in ("playlist", "multi_video"):
        raise ValueError("This link is not a readable playlist. Use Tracks & links for a single recording.")
    entries = list(result.get("entries") or [])
    if not entries:
        raise ValueError("The playlist is empty, private, unavailable, or has no readable entries.")
    if any(entry and entry.get("_type") == "playlist" for entry in entries[:LIMIT]):
        raise ValueError("This link contains nested playlists. Paste one album or playlist URL at a time.")
    declared = result.get("playlist_count")
    known = isinstance(declared, int) and not isinstance(declared, bool) and declared >= len(entries)
    total = declared if known else len(entries)
    known = known or len(entries) <= LIMIT
    service = str(result.get("extractor_key") or result.get("extractor") or urlsplit(url).hostname)
    tracks = [track_from_entry(entry or {}, service) for entry in entries[:LIMIT]]
    return Playlist(str(result.get("title") or "Music playlist"), tracks, total,
                    service + " · yt-dlp metadata", total_known=known)
