"""Service routing and audio options. Spotify metadata is reviewed in-app."""
from dataclasses import dataclass
import re
from urllib.parse import parse_qs, urlsplit, urlunsplit


@dataclass(frozen=True)
class MusicLink:
    url: str
    service: str

    @property
    def downloadable(self):
        return self.service != "Spotify"


HOSTS = {
    "music.youtube.com": "YouTube Music", "youtube.com": "YouTube",
    "www.youtube.com": "YouTube", "m.youtube.com": "YouTube",
    "youtu.be": "YouTube",
    "soundcloud.com": "SoundCloud", "www.soundcloud.com": "SoundCloud",
    "m.soundcloud.com": "SoundCloud", "on.soundcloud.com": "SoundCloud",
    "open.spotify.com": "Spotify", "www.open.spotify.com": "Spotify",
    "spotify.link": "Spotify",
}


def has_single_video(url):
    """True when a YouTube link names one specific video (even beside a list)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.hostname in ("music.youtube.com", "youtube.com", "www.youtube.com", "m.youtube.com"):
        return parts.path == "/watch" and bool(parse_qs(parts.query).get("v"))
    if parts.hostname == "youtu.be":
        return bool(parts.path.strip("/"))
    return False


def music_download_options(settings):
    from tubecraft.core import checked_settings
    data = checked_settings(settings)
    data.update(media_type="Audio", profile="Audio only · " + data["music_format"],
                audio_format=data["music_format"], folder=data["music_folder"],
                thumbnail=data["music_thumbnail"], keep_thumbnail=data["music_keep_thumbnail"],
                metadata=data["music_metadata"], chapters=data["music_metadata"],
                include_lyrics=data["music_lyrics"],
                subtitles=False, auto_subs=False, extra="", custom="", manual="", proxy="")
    return data


def music_links(text):
    """Validate every entry before taking any action; don't trust substring hosts."""
    links = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        for token in line.split():
            uri = re.fullmatch(r"spotify:(track|album|playlist|artist|episode|show):([A-Za-z0-9]+)", token)
            if uri:
                token = f"https://open.spotify.com/{uri[1]}/{uri[2]}"
            try:
                parts = urlsplit(token)
                service = HOSTS.get(parts.hostname)
                if (parts.scheme.lower() not in ("https", "http") or not service
                        or parts.username or parts.password or parts.port is not None
                        or not parts.path.strip("/") or any(ord(c) < 32 for c in token)):
                    raise ValueError
            except ValueError:
                raise ValueError(
                    "Paste a complete YouTube Music, YouTube, SoundCloud or Spotify link. "
                    "Other sites belong on New download.") from None
            links.append(MusicLink(urlunsplit(("https", parts.hostname, parts.path, parts.query, "")), service))
    if not links:
        raise ValueError("Paste at least one music link.")
    return links
