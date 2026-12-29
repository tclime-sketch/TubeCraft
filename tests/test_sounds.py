from types import SimpleNamespace
import wave

from tubecraft.sounds import NAMES, SoundEffects


def test_bundled_earcons_are_short_pcm():
    sound = SoundEffects(SimpleNamespace(saved={}, fields={}))
    for name in NAMES:
        with wave.open(str(sound.asset(name)), "rb") as audio:
            assert audio.getnchannels() == 1
            assert audio.getsampwidth() == 2
            assert 0 < audio.getnframes() / audio.getframerate() <= 1


def test_silent_mode_mute_and_bounded_history(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    window = SimpleNamespace(saved={"sounds": False}, fields={})
    sound = SoundEffects(window)
    assert not sound.play("tap")
    assert sound.last is None
    window.saved["sounds"] = True
    for _ in range(60):
        assert sound.play("nav")
    assert len(sound.history) == 40
    assert not sound.play("../unknown")
    assert sound._active == []


def test_missing_player_is_nonfatal(monkeypatch):
    monkeypatch.setattr(SoundEffects, "silent_environment", lambda self: False)
    sound = SoundEffects(SimpleNamespace(saved={}, fields={}))
    sound._resolved = True
    assert not sound.play("success")
    sound.close()
