import json
import pytest
from tubecraft.core import DEFAULTS, PROFILES, Store, arguments, human_bytes, urls_from_text, validate_job


def test_urls():
    assert urls_from_text("# comment\nhttps://a.com https://b.com\n") == [
        "https://a.com", "https://b.com"]
    with pytest.raises(ValueError):
        urls_from_text("--exec rm")
    with pytest.raises(ValueError):
        urls_from_text("")


@pytest.mark.parametrize("profile", PROFILES)
def test_profiles(profile):
    a = arguments({**DEFAULTS, "profile": profile, "custom": "best"}, "https://example.com")
    assert a[-2:] == ["--", "https://example.com"]
    assert "--no-simulate" in a
    from yt_dlp import parse_options
    parsed = parse_options(a)
    assert parsed.ydl_opts["format"]


def test_all_options_use_upstream_parser():
    options = {**DEFAULTS, "thumbnail": True, "subtitles": True, "auto_subs": True,
               "sponsor": "sponsor,intro", "items": "1:5", "cookies": "firefox",
               "rate": "2M", "proxy": "socks5://127.0.0.1:1080",
               "extra": '--write-description --merge-output-format "mkv"'}
    from yt_dlp import parse_options
    p = parse_options(arguments(options, "https://example.com"))
    assert p.ydl_opts["ratelimit"] == 2 * 1024 * 1024
    assert p.ydl_opts["cookiesfrombrowser"][0] == "firefox"
    assert p.ydl_opts["concurrent_fragment_downloads"] == 4
    # --embed-subs is a postprocessor; yt-dlp downloads its subtitles without
    # retaining standalone files (writesubtitles remains False).
    assert p.ydl_opts["writeautomaticsub"] is True
    processors = [pp["key"] for pp in p.ydl_opts["postprocessors"]]
    assert "EmbedThumbnail" in processors
    assert "FFmpegEmbedSubtitle" in processors
    assert "ModifyChapters" in processors


def test_manual_overrides_profile():
    a = arguments({**DEFAULTS, "profile": "Audio only · MP3", "manual": "137+140"}, "https://a.com")
    assert a[a.index("-f") + 1] == "137+140"
    assert "-x" not in a


def test_listing():
    a = arguments(DEFAULTS, "https://a.com", listing=True)
    assert "--list-formats" in a
    assert "--skip-download" in a
    assert "--progress-template" not in a


def test_store(tmp_path):
    s = Store(tmp_path / "state.db")
    s.save_settings({**DEFAULTS, "theme": "Light"})
    ident = s.new_job("https://a.com", DEFAULTS)
    s.state(ident, "Running")
    s.completed_file(ident, {"filepath": "/test.mp4", "title": "Test"}, "https://a.com")
    s.completed_file(ident, {"filepath": "/test.mp4", "title": "Test"}, "https://a.com")
    reopened = Store(tmp_path / "state.db")
    assert reopened.jobs()[0]["state"] == "Interrupted"
    assert reopened.settings()["theme"] == "Light"
    assert len(reopened.history()) == 1


def test_extra_quoting():
    with pytest.raises(ValueError):
        arguments({**DEFAULTS, "extra": '"unterminated'}, "https://a.com")


@pytest.mark.parametrize("extra", [
    "--skip-download", "-F", "--list-subs", "--list-thumbnails",
    "--list-extractors", "--extractor-descriptions", "--list-impersonate-targets",
    "--help", "--version", "--update", "--batch-file urls.txt", "--batch-file -",
    "https://second.example/video", "-- --skip-download",
    "--limit-rate not-a-rate", "--unknown-tubecraft-option",
])
def test_reject_non_download_modes_and_invalid_args(extra):
    with pytest.raises(ValueError):
        validate_job({**DEFAULTS, "extra": extra}, "https://example.com/video")


def test_reject_stdout_template():
    with pytest.raises(ValueError, match="stdout"):
        validate_job({**DEFAULTS, "template": "-"}, "https://example.com/video")


def test_unchecked_options_override_raw_embedding_flags():
    from yt_dlp import parse_options
    settings = {**DEFAULTS, "metadata": False, "chapters": False,
                "extra": "--embed-thumbnail --embed-metadata --embed-chapters --embed-subs --write-auto-subs"}
    p = parse_options(validate_job(settings, "https://example.com/video"))
    assert not p.ydl_opts["writeautomaticsub"]
    keys = [pp["key"] for pp in p.ydl_opts["postprocessors"]]
    assert "EmbedThumbnail" not in keys
    assert "FFmpegEmbedSubtitle" not in keys
    assert "FFmpegMetadata" not in keys


@pytest.mark.parametrize("changes", [
    {"profile": "missing"}, {"extra": None}, {"folder": []},
    {"concurrency": 0}, {"concurrency": True}, {"fragments": 100},
])
def test_invalid_settings_are_reported(changes):
    with pytest.raises(ValueError):
        arguments({**DEFAULTS, **changes}, "https://example.com")


def test_dependency_directory_expands_home(monkeypatch, tmp_path):
    from tubecraft.core import binary_path
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    import os
    expected = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    assert binary_path("ffmpeg", {"ffmpeg": "~/tools"}) == str(tmp_path / "tools" / expected)


@pytest.mark.parametrize("value", [None, "NA", float("nan"), float("inf"), -1, 10**400])
def test_bad_size_values_are_unknown(value):
    assert human_bytes(value) == "Unknown"


def test_invalid_history_event_not_persisted(tmp_path):
    s = Store(tmp_path / "state.db")
    ident = s.new_job("https://a.com", DEFAULTS)
    assert not s.completed_file(ident, {"filepath": None}, "https://a.com")
    assert not s.completed_file(ident, {"filepath": ""}, "https://a.com")
    assert not s.history()


def test_url_requires_hostname():
    with pytest.raises(ValueError):
        urls_from_text("https://")
    assert urls_from_text("HTTPS://example.com/video") == ["HTTPS://example.com/video"]


@pytest.mark.parametrize("container", ["MP4", "MKV", "Original"])
def test_video_container_selection(container):
    a = validate_job({**DEFAULTS, "video_container": container}, "https://example.com")
    if container == "Original":
        assert "--remux-video" not in a
    else:
        assert a[a.index("--remux-video") + 1] == container.lower()


@pytest.mark.parametrize("embed,keep", [(False, False), (True, False), (False, True), (True, True)])
def test_thumbnail_switches_independent(embed, keep):
    from yt_dlp import parse_options
    p = parse_options(arguments({**DEFAULTS, "thumbnail": embed, "keep_thumbnail": keep}, "https://a.com"))
    assert bool(p.ydl_opts["writethumbnail"]) == (embed or keep)
    processors = [pp for pp in p.ydl_opts["postprocessors"] if pp["key"] == "EmbedThumbnail"]
    assert bool(processors) == embed
    if embed:
        assert processors[0]["already_have_thumbnail"] == keep


def test_migrate_old_audio_preferences(tmp_path):
    s = Store(tmp_path / "state.db")
    s.db.execute("INSERT INTO settings VALUES (1, ?)", (json.dumps({"profile": "Audio only · M4A"}),))
    s.db.commit()
    assert s.settings()["media_type"] == "Audio"
    assert s.settings()["audio_format"] == "M4A"
