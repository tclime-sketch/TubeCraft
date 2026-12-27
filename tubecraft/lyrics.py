"""Read-only LRCLIB client; sequential requests and cancellable Retry-After."""
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlencode

from tubecraft.net import PublicHTTP


def normalized(text):
    return re.sub(r"\W+", " ", str(text).casefold()).strip()


class LyricsClient:
    def __init__(self, http=None):
        self.http = http or PublicHTTP()

    def fetch(self, track):
        query = {"artist_name": track.artist, "track_name": track.title}
        if track.album:
            query["album_name"] = track.album
        if 1 <= track.duration <= 3600:
            query["duration"] = track.duration
        record = None
        try:
            record = self.http.json("https://lrclib.net/api/get?" + urlencode(query))
        except HTTPError as exc:
            if exc.code != 404:
                raise
        if not isinstance(record, dict) or not (record.get("syncedLyrics") or record.get("plainLyrics")):
            self.http.wait(0.35)
            results = self.http.json("https://lrclib.net/api/search?" + urlencode(
                {"artist_name": track.artist, "track_name": track.title}))
            matches = [r for r in results if isinstance(r, dict)
                       and normalized(r.get("trackName")) == normalized(track.title)
                       and normalized(r.get("artistName")) == normalized(track.artist)
                       and (not track.duration or abs(float(r.get("duration") or 0) - track.duration)
                            <= max(3, track.duration * .03))]
            matches.sort(key=lambda r: (normalized(r.get("albumName")) != normalized(track.album),
                                        not bool(r.get("syncedLyrics"))))
            record = next((r for r in matches if r.get("syncedLyrics") or r.get("plainLyrics")), None)
        if not record:
            return None
        if record.get("syncedLyrics"):
            return ".lrc", record["syncedLyrics"]
        if record.get("plainLyrics"):
            return ".txt", record["plainLyrics"]
        return None

    def save(self, audio, track):
        result = self.fetch(track)
        if not result:
            return "no lyrics found"
        suffix, content = result
        target = Path(audio).with_suffix(suffix)
        if target.exists():
            return f"lyrics sidecar already exists: {target}"
        # Exclusive final creation avoids overwriting a user's existing text file.
        with target.open("x", encoding="utf-8") as file:
            file.write(content.rstrip() + "\n")
        return f"lyrics saved: {target}"
