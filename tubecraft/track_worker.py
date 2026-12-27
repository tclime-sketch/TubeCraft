"""Audio source download, with bounded, mandatory alternative-name matching."""
import errno
import json
from pathlib import Path
import re
import unicodedata

from tubecraft.core import PROGRESS
from tubecraft.spotify_import import Track


def tokens(text):
    text = "".join(c for c in unicodedata.normalize("NFKD", str(text).casefold())
                   if not unicodedata.combining(c))
    return set(re.findall(r"\w+", text))


def clean_title(title):
    # Only presentation labels are removed. Live/remix/acoustic/version labels
    # identify different recordings and must not disappear during recovery.
    original = title
    presentation = r"(?:official(?:\s+(?:music|audio|video|visualizer))*|lyrics?|lyric video|audio|music video|visuali[sz]er|hd|4k)"
    title = re.sub(r"[\[(]\s*" + presentation + r"\s*[\])]", "", title, flags=re.I)
    title = re.sub(r"\s+[-–—|]\s*" + presentation + r"\s*$", "", title, flags=re.I)
    title = re.sub(r"\s+" + presentation + r"\s*$", "", title, flags=re.I)
    title = re.sub(r"[\[(]\s*(?:feat\.?|ft\.?|featuring)\s+[^)\]]+[\])]", "", title, flags=re.I)
    title = re.sub(r"(?:^|\s)#[\w-]+", "", title)
    return re.sub(r"\s+", " ", title).strip() or original.strip()


def name_variants(track):
    """Always enabled. No setting, CLI switch or persisted preference disables it."""
    title = clean_title(track.title)
    artist = re.sub(r"\s+-\s+Topic$", "", track.artist, flags=re.I).strip()
    plain_title = " ".join(re.findall(r"\w+", unicodedata.normalize("NFKD", title)
                                     .encode("ascii", "ignore").decode())) or title
    plain_artist = " ".join(re.findall(r"\w+", unicodedata.normalize("NFKD", artist)
                                      .encode("ascii", "ignore").decode())) or artist
    choices = [
        f"{track.artist} - {track.title}",
        f"{artist} - {title}",
        f"{plain_artist} {plain_title}",
        f"{title} {artist}",
        f"{artist.replace('&', ' and ')} {title.replace('&', ' and ')} official audio",
        f'"{title}" "{artist}"',
    ]
    return list(dict.fromkeys(re.sub(r"\s+", " ", q).strip() for q in choices))[:6]


def version_markers(text):
    return tokens(text) & {"live", "remix", "karaoke", "instrumental", "acoustic", "sped", "slowed"}


def select_match(entries, track, excluded=()):
    title = tokens(clean_title(track.title))
    artist = tokens(track.artist) - {"the", "a", "and", "feat", "ft", "topic"}
    matches = []
    for item in entries:
        if not isinstance(item, dict) or item.get("id") in excluded:
            continue
        name = tokens(item.get("title", ""))
        credit = name | tokens(item.get("uploader") or "") | tokens(item.get("artist") or "")
        duration = item.get("duration")
        if (len(title & name) / max(1, len(title)) < .6
                or len(artist & credit) / max(1, len(artist)) < .6):
            continue
        if version_markers(track.title) != (version_markers(item.get("title", "")) -
                                            (version_markers(track.artist) - version_markers(track.title))):
            continue
        if track.duration and (not isinstance(duration, (int, float))
                               or abs(duration - track.duration) > max(8, track.duration * .05)):
            continue
        matches.append((abs((duration or track.duration) - track.duration) if track.duration else 0, item))
    if not matches:
        raise ValueError("No YouTube match with a suitable title, artist and duration.")
    return min(matches, key=lambda pair: pair[0])[1]


def fatal_error(exc):
    if isinstance(exc, FileExistsError):
        return True
    if isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, errno.EACCES, errno.EROFS):
        return True
    text = str(exc).casefold()
    return any(s in text for s in (
        "drm", "protected content", "login required", "sign in", "private video",
        "no space left", "permission denied", "read-only file system", "already exists",
    ))


def resolving(query, attempt, total):
    print(PROGRESS + json.dumps({"status": "resolving", "query": query,
                                "attempt": attempt, "attempts": total}), flush=True)


def extraction_options(options):
    search = dict(options)
    search.update(skip_download=True, simulate=True, forceprint={}, postprocessors=[],
                  playlist_items="1:5", extract_flat=False, noplaylist=False,
                  socket_timeout=15, retries=1, extractor_retries=1)
    return search


def download(chosen, track, options, position=None, count=None):
    import yt_dlp
    from yt_dlp.postprocessor import PostProcessor
    chosen = dict(chosen)
    if chosen.get("has_drm") is True:
        raise PermissionError("DRM-protected content cannot be downloaded.")
    if track.artist != "Unknown artist":
        chosen.update(title=f"{track.artist} - {track.title}", artist=track.artist)
    chosen.update(track=track.title)
    if track.album:
        chosen["album"] = track.album
    if position:
        chosen.update(playlist_index=position, playlist_count=count)

    class Metadata(PostProcessor):
        def run(self, info):
            info["track"] = track.title
            if track.artist != "Unknown artist":
                info["artist"] = track.artist
            if track.album:
                info["album"] = track.album
            return [], info

    with yt_dlp.YoutubeDL(options) as ydl:
        ydl.add_post_processor(Metadata(), when="pre_process")
        ext = next((pp["preferredcodec"] for pp in options.get("postprocessors", [])
                    if pp["key"] == "FFmpegExtractAudio"), "mp3")
        path = ydl.prepare_filename({**chosen, "ext": ext})
        if Path(path).exists():
            raise FileExistsError(f"Already exists: {path}")
        ydl.process_ie_result(chosen, download=True)


def run(track_data, args, initial=None):
    import yt_dlp
    track_data = dict(track_data)
    position, count = track_data.pop("_position", None), track_data.pop("_count", None)
    track = Track(**track_data)
    parsed = yt_dlp.parse_options(args)
    tried, errors = set(), []
    if track.source_url or initial is not None:
        resolving("Original source", 0, 0)
        try:
            chosen = initial
            if chosen is None:
                direct = extraction_options(parsed.ydl_opts)
                direct["noplaylist"] = True
                with yt_dlp.YoutubeDL(direct) as ydl:
                    chosen = ydl.extract_info(track.source_url, download=False)
            if not chosen or chosen.get("_type") in ("playlist", "multi_video"):
                raise ValueError("Use Bring your playlist to review a list before downloading.")
            if track.artist == "Unknown artist" or track.title == "Unavailable track" or not track.duration:
                from tubecraft.playlists import track_from_entry
                detailed = track_from_entry(chosen, str(chosen.get("extractor_key") or ""))
                if track.artist == "Unknown artist":
                    track.artist = detailed.artist
                if track.title == "Unavailable track":
                    track.title = detailed.title
                if not track.duration:
                    track.duration = detailed.duration
            if chosen.get("id"):
                tried.add(chosen["id"])
            download(chosen, track, parsed.ydl_opts, position, count)
            return
        except Exception as exc:
            if fatal_error(exc) or "Bring your playlist" in str(exc):
                raise
            errors.append(str(exc))
            print(f"[TubeCraft] Original source failed; trying music-name variants: {exc}", flush=True)
    if track.title == "Unavailable track" or track.artist == "Unknown artist":
        raise ValueError("The provider did not supply a usable title and artist. "
                         "Automatic name search cannot identify this recording.")
    queries = name_variants(track)
    for attempt, query in enumerate(queries, 1):
        resolving(query, attempt, len(queries))
        try:
            with yt_dlp.YoutubeDL(extraction_options(parsed.ydl_opts)) as ydl:
                result = ydl.extract_info("ytsearch5:" + query, download=False)
            chosen = select_match((result or {}).get("entries", []), track, tried)
            if chosen.get("id"):
                tried.add(chosen["id"])
            download(chosen, track, parsed.ydl_opts, position, count)
            return
        except Exception as exc:
            if fatal_error(exc):
                raise
            errors.append(str(exc))
            print(f"[TubeCraft] Name variant {attempt}/{len(queries)} failed: {exc}", flush=True)
    raise ValueError("Automatic music-name variants exhausted. " + " | ".join(errors[-2:]))


def run_direct(args):
    import yt_dlp
    from tubecraft.playlists import track_from_entry
    options = yt_dlp.parse_options(args)
    source = options.urls[0]
    resolving("Original source metadata", 0, 0)
    direct = extraction_options(options.ydl_opts)
    direct["noplaylist"] = True
    with yt_dlp.YoutubeDL(direct) as ydl:
        info = ydl.extract_info(source, download=False)
    if not info or info.get("_type") in ("playlist", "multi_video"):
        raise ValueError("Use Bring your playlist to review a list before downloading.")
    track = track_from_entry(info, str(info.get("extractor_key") or ""))
    track.source_url = source
    run(track.data(), args, initial=info)
