"""Tiny Cocoon-style glass UI sounds with graceful system playback.

TubeCraft ships small original synthesized WAVs. They are played through the
best lightweight system helper available, without adding a multimedia
dependency or ever blocking the interface. Headless/offscreen sessions simply
record the intent so tests stay silent and fast.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading

from tubecraft.core import resource

NAMES = ("tap", "nav", "toggle", "success", "alert", "jingle")


class SoundEffects:
    def __init__(self, window):
        self.window = window
        self.last = None
        self.history = []
        self._resolved = False
        self._kind = None
        self._exe = None
        self._active = []

    def enabled(self):
        fields = getattr(self.window, "fields", {})
        field = fields.get("sounds") if isinstance(fields, dict) else None
        if field is not None:
            return bool(field.isChecked())
        return bool(getattr(self.window, "saved", {}).get("sounds", True))

    @staticmethod
    def silent_environment():
        return (os.environ.get("TUBECRAFT_SILENT") == "1"
                or os.environ.get("QT_QPA_PLATFORM", "").startswith("offscreen")
                or os.environ.get("QT_QPA_PLATFORM", "").startswith("minimal"))

    def _resolve(self):
        if self._resolved:
            return
        self._resolved = True
        if os.name == "nt":
            self._kind = "winsound"
            return
        candidates = (("afplay",) if sys.platform == "darwin" else
                      ("paplay", "pw-play", "aplay", "ffplay"))
        for name in candidates:
            exe = shutil.which(name)
            if exe:
                self._kind, self._exe = name, exe
                return

    def _command(self, path):
        if self._kind == "paplay":
            return [self._exe, str(path)]
        if self._kind == "pw-play":
            return [self._exe, str(path)]
        if self._kind == "aplay":
            return [self._exe, "-q", str(path)]
        if self._kind == "ffplay":
            return [self._exe, "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)]
        if self._kind == "afplay":
            return [self._exe, str(path)]
        return None

    def asset(self, name):
        return resource(f"assets/sounds/{name}.wav")

    def play(self, name, force=False):
        if name not in NAMES:
            return False
        if not force and not self.enabled():
            return False
        self.last = name
        self.history.append(name)
        if len(self.history) > 40:
            del self.history[:-40]
        if self.silent_environment():
            return True
        path = self.asset(name)
        if not Path(path).is_file():
            return False
        self._resolve()
        try:
            if self._kind == "winsound":
                import winsound
                winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC
                                   | winsound.SND_NODEFAULT)
                return True
            command = self._command(path)
            if not command:
                return False
            self._active = [proc for proc in self._active if proc.poll() is None]
            if len(self._active) >= 4:
                return False
            proc = subprocess.Popen(
                command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
            self._active.append(proc)
            threading.Thread(target=proc.wait, daemon=True).start()
            return True
        except (OSError, RuntimeError, ImportError):
            return False

    def close(self):
        for proc in self._active:
            if proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass
        self._active.clear()
