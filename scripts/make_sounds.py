"""Generate TubeCraft's small original glassy UI sound effects.

The tones are synthesized from scratch with the Python standard library so the
project ships no third-party audio samples. Run from the repository root:

    python scripts/make_sounds.py
"""
import math
from pathlib import Path
import random
import struct
import wave

RATE = 22050
GAIN = 1.25
ROOT = Path(__file__).resolve().parent.parent / "assets" / "sounds"


def write(name, samples):
    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / f"{name}.wav"
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        frames = bytearray()
        for sample in samples:
            value = max(-1.0, min(1.0, sample * GAIN))
            frames += struct.pack("<h", int(value * 32767))
        out.writeframes(bytes(frames))
    print(f"{path.name}: {len(samples) / RATE * 1000:.0f} ms, {path.stat().st_size} bytes")


def tone(seconds, freqs, amp=0.25, attack=0.004, decay=5.5, glide=0.0, noise=0.0):
    """Sine mix with an exponential decay, optional pitch glide and airy noise."""
    count = int(RATE * seconds)
    rng = random.Random(7 + int(freqs[0]))
    out = []
    phases = [0.0] * len(freqs)
    for i in range(count):
        t = i / RATE
        progress = i / max(1, count - 1)
        env = min(1.0, t / max(attack, 1e-4)) * math.exp(-decay * t)
        env *= min(1.0, (count - 1 - i) / max(1, RATE * 0.008))
        value = 0.0
        for index, freq in enumerate(freqs):
            current = freq * (1.0 + glide * index) ** progress if glide else freq
            phases[index] += 2 * math.pi * current / RATE
            value += math.sin(phases[index] + index * 0.6) * (0.75 ** index)
        value /= max(1, len(freqs))
        if noise:
            value += (rng.random() * 2 - 1) * noise * math.exp(-decay * 2.2 * t)
        out.append(value * env * amp)
    return out


def mix(base, extra, at_seconds):
    offset = int(RATE * at_seconds)
    if len(base) < offset + len(extra):
        base = base + [0.0] * (offset + len(extra) - len(base))
    for i, sample in enumerate(extra):
        base[offset + i] += sample
    return base


def main():
    # Soft glass tap: tiny high tick + rounded low body.
    write("tap", tone(0.062, [1180, 590], amp=0.20, decay=22, noise=0.22)
          + tone(0.030, [360], amp=0.12, decay=26))
    # Navigation: airy two-note glass blip.
    nav = tone(0.075, [660, 990], amp=0.18, decay=15, glide=0.06, noise=0.06)
    nav = mix(nav, tone(0.09, [880, 1320], amp=0.12, decay=13), 0.055)
    write("nav", nav)
    # Toggle: quick rising pop.
    write("toggle", tone(0.070, [520, 780], amp=0.22, decay=18, glide=0.12))
    # Success chime: gentle rising E6 / G#6 / B6 arpeggio with soft echo.
    success = tone(0.42, [1318.5, 659.25], amp=0.16, decay=7.5, attack=0.006)
    success = mix(success, tone(0.40, [1661.2, 830.6], amp=0.14, decay=8.0, attack=0.006), 0.085)
    success = mix(success, tone(0.46, [1975.5, 987.8], amp=0.13, decay=7.0, attack=0.006), 0.170)
    success = mix(success, tone(0.35, [2637.0, 1318.5], amp=0.05, decay=10.0), 0.290)
    write("success", success)
    # Alert: soft descending two-note thud, never harsh.
    alert = tone(0.16, [392.0, 196.0], amp=0.20, decay=11, noise=0.04)
    alert = mix(alert, tone(0.25, [293.7, 146.8], amp=0.20, decay=9, noise=0.04), 0.13)
    write("alert", alert)
    # Jingle: a short four-note Cocoon-style flourish when a playlist is ready.
    jingle = tone(0.34, [1046.5, 523.25], amp=0.15, decay=8.5, attack=0.006)
    for at, notes in ((0.08, [1318.5, 659.25]), (0.16, [1568.0, 784.0]),
                      (0.26, [2093.0, 1046.5])):
        jingle = mix(jingle, tone(0.36, notes, amp=0.14, decay=8.0, attack=0.006), at)
    jingle = mix(jingle, tone(0.50, [2637.0, 1318.5], amp=0.06, decay=9.0), 0.40)
    write("jingle", jingle)


if __name__ == "__main__":
    main()
