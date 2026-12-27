"""Public metadata only. No Spotify audio, credentials or protected endpoints."""
from dataclasses import asdict, dataclass
import base64
from html.parser import HTMLParser
import csv
import html
import io
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlsplit

from tubecraft.net import PublicHTTP

LIMIT = 400


@dataclass
class Track:
    title: str
    artist: str
    duration: float
    album: str = ""
    uri: str = ""
    source_url: str = ""

    def __post_init__(self):
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("Track has no title")
        if not isinstance(self.artist, str) or not self.artist.strip():
            raise ValueError("Track has no artist")
        self.title, self.artist = self.title.strip(), self.artist.strip()
        self.album = str(self.album or "")
        self.uri = str(self.uri or "")
        self.source_url = str(self.source_url or "")
        if self.source_url:
            p = urlsplit(self.source_url)
            if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
                raise ValueError("Invalid source recording URL.")
        self.duration = float(self.duration or 0)
        if not 0 <= self.duration < 86400:
            raise ValueError("Invalid track duration")

    def data(self):
        return asdict(self)


@dataclass
class Playlist:
    title: str
    tracks: list
    total: int
    route: str
    total_known: bool = True

    @property
    def notice(self):
        if not self.total_known and self.total > LIMIT:
            return "showing the first 400 tracks (the provider did not disclose the total)"
        return f"showing the first 400 of {self.total} tracks" if self.total > LIMIT else ""


def playlist_id(url):
    p = urlsplit(url.strip())
    m = re.fullmatch(r"/(?:intl-[a-zA-Z-]+/)?(?:embed/)?playlist/([A-Za-z0-9]{22})/?", p.path)
    if (p.scheme not in ("http", "https") or p.hostname != "open.spotify.com"
            or p.username or p.password or p.port or not m):
        raise ValueError("Enter a public Spotify playlist URL (open.spotify.com/playlist/…).")
    return m[1]


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.parts = []
        self.current = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            attrs = dict(attrs)
            self.active = (attrs.get("type") in ("application/json", "application/ld+json")
                           or attrs.get("id") in ("__NEXT_DATA__", "initialState"))
            self.encoded = attrs.get("id") == "initialState"
            self.current = []

    def handle_data(self, data):
        if self.active:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.active:
            self.parts.append(("".join(self.current), self.encoded))
            self.active = False


def documents(body):
    try:
        return [json.loads(body)]
    except ValueError:
        parser = Scripts()
        parser.feed(body)
        result = []
        for part, encoded in parser.parts:
            try:
                if encoded:
                    part = base64.b64decode(part, validate=True).decode("utf-8")
                result.append(json.loads(html.unescape(part)))
            except (ValueError, UnicodeError):
                continue
        return result


def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def track_from_data(item):
    if "itemV3" in item:
        entity = item["itemV3"].get("data", {})
        identity = entity.get("identityTrait", {})
        return Track(identity.get("name"),
                     ", ".join(a["name"] for a in identity.get("contributors", {}).get("items", [])),
                     entity.get("consumptionExperienceTrait", {}).get("duration", {}).get("seconds", 0),
                     identity.get("contentHierarchyParent", {}).get("identityTrait", {}).get("name", ""),
                     entity.get("uri", ""))
    item = item.get("track", item.get("item", item))
    if isinstance(item.get("data"), dict):
        item = item["data"]
    title = item.get("title") or item.get("name")
    artists = item.get("artists") or item.get("artist") or item.get("subtitle")
    if isinstance(artists, dict):
        artists = artists.get("items") or artists.get("name")
    if isinstance(artists, list):
        artists = ", ".join(str(a.get("name") or a.get("profile", {}).get("name") or "")
                            if isinstance(a, dict) else str(a) for a in artists)
    album = item.get("album") or item.get("albumOfTrack") or ""
    if isinstance(album, dict):
        album = album.get("name", "")
    duration = item.get("duration_ms") or item.get("durationMs") or item.get("duration") or 0
    if isinstance(duration, dict):
        duration = duration.get("totalMilliseconds", 0)
    elif isinstance(duration, str) and ":" in duration:
        duration = sum(float(n) * 60 ** i for i, n in enumerate(reversed(duration.split(":")))) * 1000
    if "duration_seconds" in item:
        seconds = item["duration_seconds"]
    else:
        seconds = float(duration) / 1000
    return Track(title, artists, seconds, album, item.get("uri", ""))


def parse_playlist(body, route):
    candidates = []
    docs = documents(body) if isinstance(body, str) else body
    known_totals, enrichment, by_uri = [], {}, {}
    for doc in docs:
        for node in walk(doc):
            items = node.get("items")
            if isinstance(items, list) and items and isinstance(items[0], dict) and "itemV3" in items[0]:
                if node.get("totalCount"):
                    known_totals.append(int(node["totalCount"]))
                for item in items[:LIMIT]:
                    try:
                        track = track_from_data(item)
                        enrichment[(track.title.casefold(), track.artist.casefold())] = track
                        if track.uri:
                            by_uri[track.uri] = track
                    except (ValueError, TypeError, AttributeError, KeyError):
                        continue
    for doc in docs:
        for node in walk(doc):
            raw = node.get("trackList") or node.get("tracks")
            if isinstance(raw, dict):
                total = raw.get("total", raw.get("totalCount", 0))
                raw = raw.get("items", [])
            else:
                total = node.get("totalTracks") or node.get("trackCount") or 0
            if not isinstance(raw, list) or not raw:
                continue
            tracks = []
            try:
                if not total:
                    total = node.get("totalCount") or node.get("totalTrackCount") or (
                        max(known_totals) if known_totals else 0)
                if not total:
                    raise ValueError("Public route omitted the playlist's total track count.")
                for entry in raw[:LIMIT]:
                    track = track_from_data(entry)
                    extra = by_uri.get(track.uri) or enrichment.get((track.title.casefold(), track.artist.casefold()))
                    if extra and not track.album:
                        track.album = extra.album
                    tracks.append(track)
                total = max(int(total), len(raw))
            except (TypeError, ValueError, AttributeError):
                continue  # Incomplete/unavailable track metadata is not silently discarded.
            if len(tracks) < min(total, LIMIT):
                continue
            candidates.append(Playlist(str(node.get("name") or node.get("title") or "Spotify playlist"),
                                       tracks, total, route))
    if not candidates:
        raise ValueError("No complete public track list was exposed (the playlist may be private, "
                         "unavailable, or only partially published by Spotify).")
    return max(candidates, key=lambda p: len(p.tracks))


def enrich_albums(playlist, http, report):
    missing = [t for t in playlist.tracks if not t.album and re.fullmatch(r"spotify:track:[A-Za-z0-9]{22}", t.uri)]
    if not missing:
        return playlist
    report(f"Resolving album metadata for {len(missing)} tracks from public track pages…")

    def enrich(track):
        ident = track.uri.rsplit(":", 1)[1]
        try:
            for doc in documents(http.get("https://open.spotify.com/track/" + ident)):
                for node in walk(doc):
                    if node.get("uri") != track.uri and node.get("id") != ident:
                        continue
                    album = node.get("albumOfTrack") or node.get("album") or (
                        node.get("identityTrait", {}).get("contentHierarchyParent", {}).get("identityTrait"))
                    if isinstance(album, dict) and album.get("name"):
                        track.album = album["name"]
                        return
        except InterruptedError:
            raise
        except Exception:
            pass  # An unavailable album is shown as Not supplied, never fabricated.
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(enrich, missing))
    unavailable = sum(not t.album for t in playlist.tracks)
    if unavailable:
        report(f"Public pages did not supply album names for {unavailable} track(s); those cells show Not supplied.")
    return playlist


def resolve_playlist(url, report=lambda message: None, http=None):
    ident = playlist_id(url)
    http = http or PublicHTTP()
    canonical = f"https://open.spotify.com/playlist/{ident}"
    routes = (
        ("Public embed", f"https://open.spotify.com/embed/playlist/{ident}"),
        ("Official oEmbed", "https://open.spotify.com/oembed?url=" + quote(canonical, safe="")),
        ("Public playlist page", canonical),
    )
    failures = []
    accumulated = []
    for name, endpoint in routes:
        report(f"Trying {name}…")
        try:
            body = http.get(endpoint)
            accumulated.extend(documents(body))
            if name == "Official oEmbed":
                data = json.loads(body)
                try:
                    return enrich_albums(parse_playlist(body, name), http, report)
                except ValueError:
                    # oEmbed normally returns an iframe, not a track list.
                    iframe = str(data.get("html", ""))
                    if re.search(rf'src=["\']https://open\.spotify\.com/embed/playlist/{ident}(?:[?"\'])', iframe):
                        return enrich_albums(parse_playlist(http.get(routes[0][1]), name + " → embed"), http, report)
                    raise ValueError("oEmbed returned presentation metadata only, not a track list.")
            return enrich_albums(parse_playlist(accumulated, name + (
                " (combined public metadata)" if len(accumulated) > 1 else "")), http, report)
        except InterruptedError:
            raise
        except Exception as exc:
            message = f"{name} failed: {exc}"
            failures.append(message)
            report(message)
    raise ValueError("\n".join(failures) +
                     "\nRetry, or import a CSV/JSON track list. No login or developer app is required; "
                     "public routes cannot guarantee access to private or partially exposed playlists.")


def import_track_file(path):
    """Documented local fallback, seconds in duration; CSV: title,artist,duration,album."""
    from pathlib import Path
    text = Path(path).read_text(encoding="utf-8-sig")
    if str(path).lower().endswith(".json"):
        data = json.loads(text)
        rows = data.get("tracks", []) if isinstance(data, dict) else data
    else:
        rows = list(csv.DictReader(io.StringIO(text)))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Track list is empty; expected title, artist, duration (seconds), album.")
    tracks = [Track(r.get("title"), r.get("artist"), r.get("duration", 0), r.get("album", ""))
              for r in rows[:LIMIT]]
    return Playlist(Path(path).stem, tracks, len(rows), "Local CSV/JSON fallback")
