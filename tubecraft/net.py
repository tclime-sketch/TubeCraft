"""Small bounded public HTTP client; no cookies, credentials or anonymous tokens."""
import json
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from tubecraft import __version__

USER_AGENT = f"TubeCraft/{__version__} (desktop music and lyrics client; local application)"


def retry_delay(value, now=None):
    try:
        return max(0, float(value))
    except (ValueError, TypeError):
        try:
            return max(0, (parsedate_to_datetime(value) -
                           (now or datetime.now(timezone.utc))).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return 2.0


class PublicHTTP:
    def __init__(self, cancel=None, opener=urlopen):
        self.cancel = cancel
        self.opener = opener

    def wait(self, seconds):
        if self.cancel:
            if self.cancel.wait(seconds):
                raise InterruptedError("Cancelled")
        else:
            time.sleep(seconds)

    def get(self, url):
        for attempt in range(3):
            if self.cancel and self.cancel.is_set():
                raise InterruptedError("Cancelled")
            try:
                with self.opener(Request(url, headers={"User-Agent": USER_AGENT,
                                                       "Accept": "application/json,text/html"}),
                                 timeout=15) as response:
                    body = response.read(12 * 1024 * 1024 + 1)
                    if len(body) > 12 * 1024 * 1024:
                        raise ValueError("Public response is too large")
                    return body.decode("utf-8")
            except HTTPError as exc:
                if exc.code not in (429, 503) or attempt == 2:
                    raise
                # Never retry early; cancellation can interrupt a long wait.
                self.wait(retry_delay(exc.headers.get("Retry-After")) + 0.1)
        raise RuntimeError("HTTP retry exhausted")

    def json(self, url):
        return json.loads(self.get(url))
