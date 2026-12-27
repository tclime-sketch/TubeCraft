import pytest
from tubecraft.core import DEFAULTS, arguments, checked_settings
from tubecraft.music import music_download_options, music_links


@pytest.mark.parametrize("url,service,download", [
    ("https://music.youtube.com/watch?v=BaW_jenozKc", "YouTube Music", True),
    ("https://music.youtube.com/playlist?list=PL123", "YouTube Music", True),
    ("https://youtu.be/BaW_jenozKc", "YouTube", True),
    ("https://www.youtube.com/watch?v=BaW_jenozKc", "YouTube", True),
    ("https://soundcloud.com/artist/track", "SoundCloud", True),
    ("https://soundcloud.com/artist/sets/album", "SoundCloud", True),
    ("https://on.soundcloud.com/Example", "SoundCloud", True),
    ("https://open.spotify.com/track/123?si=example", "Spotify", False),
    ("https://open.spotify.com/intl-pt/album/123", "Spotify", False),
    ("https://spotify.link/Example", "Spotify", False),
    ("spotify:playlist:AbC123", "Spotify", False),
])
def test_service_routing(url, service, download):
    link, = music_links(url)
    assert link.service == service and link.downloadable == download
    assert link.url.startswith("https://")


@pytest.mark.parametrize("url", [
    "", "https://soundcloud.com", "https://youtube.com.evil.example/a",
    "https://evil.example/soundcloud.com/a", "https://open.spotify.com.evil.example/a",
    "https://open.spotify.com@evil.example/track/1",
    "https://user@open.spotify.com/track/1", "https://soundcloud.com:8000/a/b",
    "file:///etc/passwd", "--exec touch", "spotify:unknown:abc",
    "https://music.youtube.com:bad/watch?v=x", "https://soundcloud.com//",
])
def test_reject_unsupported_or_misleading_hosts(url):
    with pytest.raises(ValueError):
        music_links(url)


def test_mixed_music_batch_and_tracking_fragments():
    links = music_links("# header\nhttp://SOUNDCLOUD.com/artist/track#fragment\nspotify:track:AbC123")
    assert links[0].url == "https://soundcloud.com/artist/track"
    assert links[1].url == "https://open.spotify.com/track/AbC123"
    assert len([link for link in links if link.downloadable]) == 1


def test_upstream_extractors_accept_music_download_urls():
    from yt_dlp.extractor.youtube import YoutubeIE, YoutubeTabIE
    from yt_dlp.extractor.soundcloud import SoundcloudIE, SoundcloudSetIE
    assert YoutubeIE.suitable("https://music.youtube.com/watch?v=BaW_jenozKc")
    assert YoutubeTabIE.suitable("https://music.youtube.com/playlist?list=PL123")
    assert SoundcloudIE.suitable("https://soundcloud.com/artist/track")
    assert SoundcloudSetIE.suitable("https://soundcloud.com/artist/sets/album")


@pytest.mark.parametrize("fmt", ["MP3", "M4A", "FLAC"])
def test_music_format_settings_use_real_audio_postprocessor(fmt):
    from yt_dlp import parse_options
    s = music_download_options({**DEFAULTS, "music_format": fmt,
                                "extra": "--exec old-command", "manual": "137"})
    assert s["extra"] == s["manual"] == ""
    assert s["folder"] == DEFAULTS["music_folder"] and not s["subtitles"]
    p = parse_options(arguments(s, "https://soundcloud.com/artist/track"))
    assert p.ydl_opts["format"] == "ba/b"
    assert any(pp["key"] == "FFmpegExtractAudio" and pp["preferredcodec"] == fmt.lower()
               for pp in p.ydl_opts["postprocessors"])
