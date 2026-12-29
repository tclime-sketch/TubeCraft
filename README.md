<div align="center">

<a href="https://github.com/tclime-sketch/TubeCraft/releases/latest">
  <img src="assets/tubecraft.svg" width="144" height="144" alt="TubeCraft — original silverback gorilla on a vermilion tile">
</a>

# TubeCraft

### Your links. Your library. A little more yours.

A native desktop home for video, music, and playlists.<br>
Powered by **yt-dlp** · Built with **Python + Qt** · No Electron

![Version](https://img.shields.io/badge/version-1.5.0-ed542e?style=flat-square)
![License](https://img.shields.io/badge/license-GPL--3.0--or--later-262c27?style=flat-square)
![Windows](https://img.shields.io/badge/Windows-x64_portable-262c27?style=flat-square)
![Linux](https://img.shields.io/badge/Linux-AppImage-262c27?style=flat-square)

[Get started](#get-started) · [Features](#made-for-your-library) · [Build it](#build-it-yourself) · [User guide](docs/USER_GUIDE.md)

[**Download Windows portable or Linux AppImage →**](https://github.com/tclime-sketch/TubeCraft/releases/latest)

</div>

---

## A fresh coat of glass · 1.5

Cocoon-inspired surfaces, glossy icon tiles, a clearer Activity dashboard and
a calmer Library—available in **Dark and Light**.

| Dark | Light |
| :---: | :---: |
| ![TubeCraft 1.5 dark interface](screenshots/TubeCraft-1.5-dark.png) | ![TubeCraft 1.5 light interface](screenshots/TubeCraft-1.5-light.png) |

- **Motion with purpose:** a sliding navigation highlight, staggered page and
  card entrances, tactile buttons, flowing waves and smoothly eased progress.
- **A little feedback:** original soft interface sounds and completion chimes.
  Sounds and animations can each be turned off in Preferences.
- **One track or a whole list:** download individual music links or choose
  **Download this track** from a reviewed playlist.
- **The details stay visible:** per-track errors, retry failed, optional lyrics
  sidecars, saved-file milestones and a seven-day activity chart.

## Made for your library

| Watch later | Listen anywhere |
| :--- | :--- |
| Video quality and container choices | MP3, M4A, and FLAC audio |
| Covers, subtitles, and metadata controls | Remembered Music format and destination |
| A shared download queue and local Library | Playlist review before any download |
| Clear progress, output paths, and errors | Automatic music-name recovery |

### Bring your playlist

**Music → Bring your playlist** keeps playlist import where it belongs.
Review Spotify public metadata, YouTube / YouTube Music playlists, SoundCloud
sets, and other playlists supported by yt-dlp. Select the tracks you want,
then download. Lists are capped at **400 tracks**, with a visible limit notice.

Original recording URLs are tried first when available. If matching or a
recoverable lookup fails, TubeCraft automatically tries bounded artist/title
variants. This recovery is always on. It does not bypass login, DRM, private
content, or access restrictions—and no match is still an honest failure.

Optional **LRCLIB lyrics sidecars** run after audio is saved. Missing lyrics
never turn a successful audio download into a failed one.

## Get started

### Windows · portable ZIP

1. Download `TubeCraft-1.5.0-windows-x64-portable.zip` from
   [**Releases**](https://github.com/tclime-sketch/TubeCraft/releases).
2. **Extract the entire ZIP** into a writable folder.
3. Open **`TubeCraft.exe`**. Keep `TubeCraft-worker.exe` and `_internal` beside it.
4. Install ffmpeg + ffprobe separately and choose their folder in Preferences.

No Python installation, installer, or administrator access is required.
“Portable” means an extract-and-run app; settings still live in your Windows
user profile. Builds are unsigned, so Windows may show a SmartScreen warning.
Windows pause/resume is not supported; use Cancel and Retry.

### Linux · AppImage

Download `TubeCraft-1.5.0-x86_64.AppImage` from
[**Releases**](https://github.com/tclime-sketch/TubeCraft/releases), then run:

```sh
chmod +x TubeCraft-1.5.0-x86_64.AppImage
./TubeCraft-1.5.0-x86_64.AppImage
```

Tested Linux target: x86_64, glibc 2.39+ (Ubuntu 24.04 or newer).
If FUSE is unavailable, prefix the launch command with
`APPIMAGE_EXTRACT_AND_RUN=1`.

> **Media tools:** ffmpeg and ffprobe are detected, not bundled. On Ubuntu /
> Debian: `sudo apt install ffmpeg`. Missing tools produce a visible setup
> notice rather than a silent conversion failure.

## Three steps, no command-line puzzle

**01 · Paste** a supported link—or bring a playlist into Music.  
**02 · Choose** your format, destination, and finishing touches.  
**03 · Save** and follow the queue into your Library.

For platform limitations, Spotify public-route fallbacks, lyrics behavior,
privacy details, and all settings, see the [full user guide](docs/USER_GUIDE.md).

## Build it yourself

Dependencies are recorded in [`pyproject.toml`](pyproject.toml) and
[`uv.lock`](uv.lock). Deno and packaging tools have pinned checksums.

**Windows 10/11 x64 · PowerShell**

```powershell
# Install uv first: https://docs.astral.sh/uv/
powershell -ExecutionPolicy Bypass -File scripts/build_windows.ps1
```

The script runs the source tests, builds a windowed GUI plus a separate piped
worker, runs frozen smoke tests, collects licenses, and creates the portable ZIP
and its SHA256 sidecar in `dist/`. ffmpeg remains external.

**Linux · isolated Ubuntu builder**

```sh
export UV="$(command -v uv)"
bash scripts/linux_sandbox.sh prepare
bash scripts/linux_sandbox.sh build
bash scripts/linux_sandbox.sh test
```

**Source tests**

```sh
uv run --extra build pytest -q
```

See [`TESTING.md`](TESTING.md) for verification scope and limitations.
Wine build checks are not a substitute for testing on native Windows.

## A few honest boundaries

- Spotify import reads public metadata; it does **not** extract Spotify audio.
- Service support depends on what the provider and yt-dlp expose.
- Name matching is heuristic; another recording is not guaranteed identical.
- No cloud account is required by TubeCraft. Requests still go to the selected
  media provider and, if enabled, LRCLIB.
- Download only material you are authorized to save. Laws and service terms vary.
  Do not redistribute protected media.

## Open source, independent

**GPL-3.0-or-later** · [License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)

TubeCraft is an independent project, not affiliated with YouTube, Spotify,
SoundCloud, or Artcraft. The original gorilla artwork pairs an ivory/charcoal
engraving with a vermilion tile; the visual direction was inspired by
animal-illustration desktop icons.

The interface takes visual cues from [Cocoon Shell](https://github.com/KansoMirai/CocoonFE).
TubeCraft's UI sound effects are original synthesized assets, not copied Cocoon
recordings. No background music is bundled.
