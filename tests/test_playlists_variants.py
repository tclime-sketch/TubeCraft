import copy

import pytest

from tubecraft.core import DEFAULTS, validate_job
from tubecraft.playlists import looks_like_playlist, playlist_url, resolve_music_playlist, track_from_entry
from tubecraft.spotify_import import Track
from tubecraft import track_worker as worker


@pytest.mark.parametrize("url", [
    "https://music.youtube.com/playlist?list=PLabc",
    "https://www.youtube.com/watch?v=abc&list=PLabc",
    "https://youtu.be/abc?list=PLabc",
    "https://soundcloud.com/artist/sets/album",
    "https://open.spotify.com/playlist/" + "A" * 22,
])
def test_playlist_link_detection(url):
    assert looks_like_playlist(url)
    assert playlist_url(url) == url


@pytest.mark.parametrize("url", [
    "https://youtube.com/watch?v=abc", "https://soundcloud.com/artist/song",
    "https://example.com/song", "file:///local/playlist", "not a URL",
])
def test_single_track_not_mistaken_for_playlist(url):
    assert not looks_like_playlist(url)


@pytest.mark.parametrize("service", ["YoutubeTab", "SoundcloudSet", "BandcampAlbum"])
def test_generic_playlist_preserves_original_recording_urls(monkeypatch, service):
    import yt_dlp
    captured = []
    def extract(ydl, url, download):
        captured.append((url, dict(ydl.params), download))
        return {"_type": "playlist", "title": "A playlist", "extractor_key": service,
                "playlist_count": 2, "entries": [
                    {"title": "Artist - One", "uploader": "Artist", "duration": 180,
                     "url": "https://media.example/one"},
                    {"title": "Artist - Two", "uploader": "Artist", "duration": 182,
                     "webpage_url": "https://media.example/two"},
                ]}
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    p = resolve_music_playlist("https://media.example/playlist/1",
                               settings={**DEFAULTS, "items": "1:10"})
    assert len(p.tracks) == 2 and p.total == 2
    assert p.tracks[0].artist == "Artist" and p.tracks[0].title == "One"
    assert p.tracks[1].source_url == "https://media.example/two"
    assert captured[0][2] is False and captured[0][1]["skip_download"]
    assert captured[0][1]["playlist_items"] is None
    assert captured[0][1]["playlistend"] == 401


def test_youtube_watch_with_list_is_normalized_to_playlist(monkeypatch):
    import yt_dlp
    urls = []
    def extract(ydl, url, download):
        urls.append(url)
        return {"_type": "playlist", "entries": [{"title": "Song", "uploader": "Artist",
                                                "url": "https://youtu.be/abcdefghijk"}]}
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    resolve_music_playlist("https://music.youtube.com/watch?v=x&list=PLabc")
    assert urls == ["https://music.youtube.com/playlist?list=PLabc"]


def test_generic_cap_unknown_total_is_not_fabricated(monkeypatch):
    import yt_dlp
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", lambda *a, **k: {
        "_type": "playlist", "entries": [{"title": "Song", "uploader": "Artist"}] * 401})
    p = resolve_music_playlist("https://media.example/list")
    assert len(p.tracks) == 400
    assert not p.total_known and "provider did not disclose" in p.notice


def test_spotify_still_uses_keyless_public_metadata(monkeypatch):
    import tubecraft.playlists as module
    calls = []
    monkeypatch.setattr(module, "resolve_playlist", lambda *args: calls.append(args) or "playlist")
    assert module.resolve_music_playlist("https://open.spotify.com/playlist/" + "A" * 22) == "playlist"
    assert len(calls) == 1


def test_name_variants_are_bounded_and_keep_versions():
    track = Track("Café Song (Live) [Official Audio]", "Artist & Guest", 180)
    variants = worker.name_variants(track)
    assert variants[0] == "Artist & Guest - Café Song (Live) [Official Audio]"
    assert any("Cafe" in q for q in variants)
    assert all("live" in q.casefold() for q in variants)
    assert len(variants) == len(set(variants)) <= 6
    assert "Official Audio" not in worker.clean_title(track.title)
    with pytest.raises(ValueError):
        worker.select_match([{"id": "wrong", "title": "Artist & Guest Cafe Song",
                              "duration": 180}], track)


def args_for(track, **extras):
    options = {**DEFAULTS, "profile": "Audio only · MP3", "_track": track.data(), **extras}
    return validate_job(options, f"ytsearch5:{track.artist} - {track.title}")


def result(ident="match"):
    return {"id": ident, "title": "Artist Song official audio", "uploader": "Artist", "duration": 180}


def test_no_match_automatically_tries_another_name(monkeypatch):
    import yt_dlp
    track = Track("Song [Official Audio]", "Artist", 180)
    args = args_for(track, automatic_name_variants=False)  # Unknown legacy flags cannot disable recovery.
    calls, downloads = [], []
    def extract(ydl, query, download):
        calls.append(query)
        return {"entries": [] if len(calls) == 1 else [result()]}
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    monkeypatch.setattr(worker, "download", lambda chosen, *a: downloads.append(chosen["id"]))
    worker.run(track.data(), args)
    assert len(calls) == 2 and downloads == ["match"]
    assert calls[0] != calls[1]


def test_download_failure_tries_next_variant_without_repeating_bad_recording(monkeypatch):
    import yt_dlp
    track = Track("Song [Official Audio]", "Artist", 180)
    args = args_for(track)
    calls, downloads = [], []
    def extract(ydl, query, download):
        calls.append(query)
        return {"entries": [result("bad"), result("good")]}
    def save(chosen, *args):
        downloads.append(chosen["id"])
        if chosen["id"] == "bad":
            raise RuntimeError("Temporary download failure")
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    monkeypatch.setattr(worker, "download", save)
    worker.run(track.data(), args)
    assert downloads == ["bad", "good"] and len(calls) == 2


def test_original_soundcloud_source_is_attempted_before_youtube(monkeypatch):
    import yt_dlp
    track = Track("Song", "Artist", 180, source_url="https://soundcloud.com/artist/song")
    args = args_for(track)
    calls, saved = [], []
    def extract(ydl, query, download):
        calls.append(query)
        return result("original") if not query.startswith("ytsearch") else {"entries": [result("alternative")]}
    def save(chosen, *args):
        saved.append(chosen["id"])
        if chosen["id"] == "original":
            raise RuntimeError("Temporary source error")
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    monkeypatch.setattr(worker, "download", save)
    worker.run(track.data(), args)
    assert calls[0] == track.source_url and calls[1].startswith("ytsearch5:")
    assert saved == ["original", "alternative"]


@pytest.mark.parametrize("error", [
    FileExistsError("Already exists"), PermissionError("Permission denied"),
    RuntimeError("DRM protected content"), RuntimeError("Sign in required"),
])
def test_fatal_errors_do_not_start_alternative_downloads(monkeypatch, error):
    import yt_dlp
    track = Track("Song", "Artist", 180, source_url="https://soundcloud.com/artist/song")
    args = args_for(track)
    queries = []
    def extract(ydl, query, download):
        queries.append(query)
        return result("original")
    def save(*args):
        raise error
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    monkeypatch.setattr(worker, "download", save)
    with pytest.raises(type(error)):
        worker.run(track.data(), args)
    assert queries == [track.source_url]


def test_exhaustion_remains_a_clear_failure_not_a_wrong_song(monkeypatch):
    import yt_dlp
    track = Track("Song", "Artist", 180)
    args = args_for(track)
    calls = []
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info",
                        lambda self, query, **kwargs: calls.append(query) or {"entries": []})
    with pytest.raises(ValueError, match="variants exhausted"):
        worker.run(track.data(), args)
    assert len(calls) == len(worker.name_variants(track)) <= 6
