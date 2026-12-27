import io
import json
import shutil
from pathlib import Path
from urllib.error import HTTPError

import pytest

from tubecraft.core import DEFAULTS, validate_job
from tubecraft.lyrics import LyricsClient
from tubecraft.net import PublicHTTP, retry_delay
from tubecraft.spotify_import import Track, import_track_file, parse_playlist, playlist_id, resolve_playlist
from tubecraft.track_worker import select_match

ID = "A" * 22
URL = f"https://open.spotify.com/playlist/{ID}"


def fixture(count=3, total=None):
    return json.dumps({"props": {"pageProps": {"entity": {
        "title": "Public test", "trackCount": count if total is None else total,
        "trackList": [{"title": f"Song {i}", "subtitle": "Artist", "duration": 180000,
                       "album": {"name": "Album"}} for i in range(count)]
    }}}})


@pytest.mark.parametrize("count,total,expected", [(3, 3, 3), (400, 400, 400), (500, 500, 400), (400, 900, 400)])
def test_playlist_limit(count, total, expected):
    p = parse_playlist(fixture(count, total), "test")
    assert len(p.tracks) == expected
    assert p.total == total
    assert bool(p.notice) == (total > 400)
    if total > 400:
        assert p.notice == f"showing the first 400 of {total} tracks"
    assert p.tracks[0].duration == 180 and p.tracks[0].album == "Album"


def test_embed_html_json_and_partial_list_rejection():
    p = parse_playlist('<script id="__NEXT_DATA__" type="application/json">' + fixture() + "</script>", "embed")
    assert len(p.tracks) == 3
    with pytest.raises(ValueError, match="complete public"):
        parse_playlist(fixture(100, 350), "embed")
    with pytest.raises(ValueError):
        parse_playlist('{"tracks":[{"name":"Song","artists":[{"name":"Artist"}]}]}', "missing total")


@pytest.mark.parametrize("url", [
    "https://open.spotify.com/track/" + ID, "https://open.spotify.com/playlist/short",
    "https://open.spotify.com.evil.example/playlist/" + ID,
    "file:///playlist/" + ID, "https://user@open.spotify.com/playlist/" + ID,
])
def test_invalid_playlist_urls(url):
    with pytest.raises(ValueError):
        playlist_id(url)


def test_public_route_fallbacks_and_error_reports():
    class HTTP:
        def __init__(self):
            self.urls = []
        def get(self, url):
            self.urls.append(url)
            if "/embed/" in url:
                raise ValueError("private or unavailable")
            if "/oembed?" in url:
                return '{"title":"Presentation only"}'
            return fixture()
    http = HTTP()
    notes = []
    p = resolve_playlist(URL, notes.append, http)
    assert p.route.startswith("Public playlist page") and len(http.urls) == 3
    assert any("Public embed failed" in n for n in notes)
    assert any("Official oEmbed failed" in n for n in notes)


def test_private_playlist_clear_failure():
    class HTTP:
        def get(self, url):
            raise ValueError("404 private")
    with pytest.raises(ValueError, match="Retry, or import a CSV/JSON"):
        resolve_playlist(URL, http=HTTP())


def test_combined_embed_and_encoded_public_page_metadata():
    import base64
    embed = {"trackList": [{"title": "Song", "subtitle": "Artist", "duration": 180000,
                            "uri": "spotify:track:" + "B" * 22}], "title": "Combined"}
    graph = {"content": {"totalCount": 1, "items": [{"itemV3": {"data": {
        "uri": "spotify:track:" + "B" * 22,
        "identityTrait": {"name": "Song", "contributors": {"items": [{"name": "Artist"}]},
                          "contentHierarchyParent": {"identityTrait": {"name": "Album"}}},
        "consumptionExperienceTrait": {"duration": {"seconds": 180}}
    }}}]}}
    encoded = base64.b64encode(json.dumps(graph).encode()).decode()
    from tubecraft.spotify_import import documents
    docs = [embed] + documents(f'<script id="initialState" type="text/plain">{encoded}</script>')
    result = parse_playlist(docs, "combined")
    assert result.total == 1 and result.tracks[0].album == "Album"


def test_album_details_from_public_track_pages():
    from tubecraft.spotify_import import Playlist, enrich_albums
    track = Track("Song", "Artist", 180, uri="spotify:track:" + "B" * 22)
    class HTTP:
        def get(self, url):
            assert url == "https://open.spotify.com/track/" + "B" * 22
            return json.dumps({"uri": track.uri, "albumOfTrack": {"name": "Public album"}})
    p = enrich_albums(Playlist("P", [track], 1, "test"), HTTP(), lambda _: None)
    assert p.tracks[0].album == "Public album"


def test_lyrics_service_failure_is_a_separate_nonfatal_status(tmp_path, monkeypatch):
    import time
    import threading
    from PySide6.QtCore import QCoreApplication
    import tubecraft.lyrics_service as module
    app = QCoreApplication.instance() or QCoreApplication([])
    service = module.LyricsService()
    class Broken:
        def __init__(self, http): pass
        def save(self, *args): raise OSError("test outage")
    monkeypatch.setattr(module, "LyricsClient", Broken)
    service.http.wait = lambda seconds: None
    statuses = []
    service.status.connect(lambda ident, text: statuses.append((ident, text)))
    service.add("saved-job", str(tmp_path / "song.mp3"), {"title": "Song", "artist": "Artist", "duration": 180})
    try:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and not any("test outage" in text for _, text in statuses):
            app.processEvents()
            threading.Event().wait(.01)
        assert statuses[-1] == ("saved-job", "lyrics unavailable: test outage")
    finally:
        service.tasks.shutdown()


def test_csv_fallback_limit(tmp_path):
    p = tmp_path / "list.csv"
    p.write_text("title,artist,duration,album\n" + "".join(f"Song {i},Artist,180,Album\n" for i in range(450)))
    result = import_track_file(p)
    assert len(result.tracks) == 400 and result.total == 450
    assert result.tracks[0].duration == 180


def test_match_uses_artist_title_and_duration():
    track = Track("One Song", "An Artist", 180)
    entries = [
        {"title": "An Artist One Song live", "duration": 240},
        {"title": "Wrong Artist One Song", "duration": 180},
        {"title": "An Artist One Song official", "duration": 182, "id": "match"},
    ]
    assert select_match(entries, track)["id"] == "match"
    with pytest.raises(ValueError, match="No YouTube match"):
        select_match([{"title": "Something unrelated", "duration": 180}], track)


def test_search_job_is_valid_only_with_matching_metadata():
    track = Track("Song", "Artist", 180)
    assert validate_job({**DEFAULTS, "profile": "Audio only · MP3", "_track": track.data()},
                        "ytsearch5:Artist - Song")
    with pytest.raises(ValueError):
        validate_job(DEFAULTS, "ytsearch5:arbitrary")


class LyricsHTTP:
    def __init__(self, exact=None, results=None):
        self.exact, self.results = exact, results or []
        self.calls = []
    def json(self, url):
        self.calls.append(url)
        if "/get?" in url:
            if self.exact is None:
                raise HTTPError(url, 404, "not found", {}, None)
            return self.exact
        return self.results
    def wait(self, delay):
        pass


def test_synced_lyrics_sidecar_and_existing_file(tmp_path):
    http = LyricsHTTP({"syncedLyrics": "[00:01.00] line", "plainLyrics": "line"})
    audio = tmp_path / "track.mp3"
    audio.write_bytes(b"audio")
    client = LyricsClient(http)
    assert "lyrics saved" in client.save(audio, Track("Song", "Artist", 180, "Album"))
    assert audio.with_suffix(".lrc").read_text() == "[00:01.00] line\n"
    assert "album_name=Album" in http.calls[0] and "duration=180" in http.calls[0]
    client.save(audio, Track("Song", "Artist", 180))
    assert audio.read_bytes() == b"audio"


def test_search_plain_lyrics_and_reject_wrong_record(tmp_path):
    records = [
        {"trackName": "Song", "artistName": "Other", "duration": 180, "plainLyrics": "wrong"},
        {"trackName": "Song", "artistName": "Artist", "duration": 180, "plainLyrics": "right"},
    ]
    client = LyricsClient(LyricsHTTP(results=records))
    audio = tmp_path / "track.flac"
    assert "lyrics saved" in client.save(audio, Track("Song", "Artist", 180))
    assert audio.with_suffix(".txt").read_text() == "right\n"
    assert LyricsClient(LyricsHTTP()).save(tmp_path / "missing.mp3", Track("Song", "Artist", 180)) == "no lyrics found"


@pytest.mark.parametrize("code", [429, 503])
def test_retry_after_honored_with_identifying_header(code):
    requests, delays = [], []
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, size): return b'{"ok":true}'
    def opener(request, timeout):
        requests.append(request)
        if len(requests) == 1:
            raise HTTPError(request.full_url, code, "busy", {"Retry-After": "12"}, io.BytesIO())
        return Response()
    client = PublicHTTP(opener=opener)
    client.wait = delays.append
    assert client.json("https://lrclib.net/api/search?q=test") == {"ok": True}
    assert delays[0] >= 12
    assert requests[0].get_header("User-agent").startswith("TubeCraft/")
    assert retry_delay("invalid") == 2


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="Integration needs host ffmpeg")
def test_track_worker_real_conversion_metadata_and_already_exists(tmp_path, monkeypatch):
    import functools
    import threading
    import wave
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    import yt_dlp
    from tubecraft.track_worker import run
    with wave.open(str(tmp_path / "source.wav"), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(8000)
        file.writeframes(b"\0\0" * 8000)
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *_): pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/source.wav"
    original = yt_dlp.YoutubeDL.extract_info
    def extract(ydl, source, *args, **kwargs):
        if source.startswith("ytsearch5:"):
            return {"entries": [{"id": "test", "title": "Artist Song", "uploader": "Artist",
                                 "duration": 1, "url": url, "ext": "wav",
                                 "formats": [{"format_id": "audio", "url": url, "ext": "wav",
                                              "vcodec": "none", "acodec": "pcm_s16le"}]}]}
        return original(ydl, source, *args, **kwargs)
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    track = Track("Song", "Artist", 1, "Test album")
    options = {**DEFAULTS, "profile": "Audio only · MP3", "_track": track.data(),
               "folder": str(tmp_path / "out"), "metadata": True}
    args = validate_job(options, "ytsearch5:Artist - Song")
    try:
        run(track.data(), args)
        files = list((tmp_path / "out").glob("*.mp3"))
        assert len(files) == 1 and files[0].stat().st_size > 0
        from mutagen.easyid3 import EasyID3
        tags = EasyID3(files[0])
        assert tags["artist"] == ["Artist"] and tags["album"] == ["Test album"]
        with pytest.raises(FileExistsError, match="Already exists"):
            run(track.data(), args)
    finally:
        server.shutdown()
        server.server_close()
