# TubeCraft 1.4 · User guide

A simpler way to save videos and audio. Native Linux desktop UI, powered by
**[yt-dlp](https://github.com/yt-dlp/yt-dlp)**.

## Open it

```sh
chmod +x dist/TubeCraft-1.4.0-x86_64.AppImage
./dist/TubeCraft-1.4.0-x86_64.AppImage
```

No Python, pip or installed yt-dlp required. Linux x86_64, glibc 2.39+
(Ubuntu 24.04 or newer) is the tested release target. A normal Linux desktop
supplies the display server, graphics libraries, fonts and optional browser
keyring services.

If FUSE is unavailable:

```sh
APPIMAGE_EXTRACT_AND_RUN=1 ./dist/TubeCraft-1.4.0-x86_64.AppImage
```

### One-time media setup

ffmpeg and ffprobe are **detected**, not bundled. Missing tools produce a visible
setup banner and a one-click explanation. Download is blocked until both are
available, rather than starting an audio conversion that cannot finish.

On Ubuntu / Debian:

```sh
sudo apt install ffmpeg
```

Or select their directory under **Preferences → Choose ffmpeg folder**, then
**Check again**. Both executables must be present in that directory.

## A three-step download

1. **Paste your links.** A video, playlist, channel or several links. Import a
   `.txt` list if you prefer.
2. **Choose Video + audio or Audio only.** Pick the format and quality from menus.
3. **Choose the finishing touches**, check the folder, and press **Download**.

No raw commands, format IDs, custom selectors, proxy fields or filename-template
syntax in the interface.

## Music

The **Music** sidebar page handles individual audio links and playlists in one
place. **Tracks & links** accepts YouTube Music, YouTube and SoundCloud audio
links. **Bring your playlist** reviews playlists from your music platform before
anything is downloaded.

| Service / input | Action |
|---|---|
| YouTube Music / YouTube | Download available audio as MP3, M4A or FLAC |
| SoundCloud | Download available tracks/sets using the upstream extractor |
| Spotify playlists | Resolve public track metadata, review, then find matching recordings in-app |
| YouTube / YouTube Music / SoundCloud / other supported playlists | Read playlist metadata with yt-dlp (no media download), review, then download selected rows |

Music has its own remembered audio format, folder, cover-art and song-detail
switches, independent of the video form. The default destination is
`~/Music/TubeCraft`. Paste several links or import a `.txt` list. A single
playlist URL opens **Bring your playlist** for review after a short debounce.
Mixed batches queue direct audio links; review playlist links in Music before
downloading. No Spotify URL is opened in an external player.

Audio jobs share the regular progress queue, pause/cancel/retry and Library.
Artist/album/track tags are embedded when supplied by the source. User playlist
size, rate and browser-cookie preferences also apply. Downloads are limited to
available content that the user is authorized to save; access restrictions,
missing tracks and service changes remain visible as errors.

### Automatic name-variant retries

When a music match or download lookup fails, TubeCraft automatically tries other
name variants. This is always enabled and cannot be changed. For a row that
already has an original recording URL (for example a YouTube/SoundCloud playlist
entry), TubeCraft tries that original source first, then falls back to bounded
name variants if needed. For name-only rows (such as Spotify public metadata),
it tries bounded variants derived from the artist/title (punctuation/spacing
cleanup, accent-folded forms, and safe presentation-word removal) while keeping
version markers such as live/remix/remaster/radio edit.

Retries are bounded and never repeat a bad recording. Fatal cases are not
retried as alternatives: already-existing final files, permission/disk-space
errors, and DRM/login/private/unavailable restrictions. If all attempts are
exhausted, the row fails with a clear visible error instead of downloading a
random wrong song.

### Bring your playlist (all platforms)

Open **Music → Bring your playlist** and paste a playlist URL. Supported inputs
include Spotify public playlist URLs, YouTube/YouTube Music playlists (including
a watch URL that contains a `list=`), SoundCloud sets, and other playlists whose
metadata yt-dlp can read without downloading media. The resolver runs off the GUI
thread and shows an indeterminate progress bar. No downloads begin until you
review the list and choose **Download selected**.

For YouTube/YouTube Music/SoundCloud/other yt-dlp playlists, TubeCraft reads
metadata only (`extract_flat`, no download) and preserves original entry URLs
when available. For Spotify, it uses keyless public routes only:

1. Public `/embed/playlist/{id}` page and its JSON blob.
2. Official `/oembed?url=…`; follow its official embed presentation if useful.
3. Public `/playlist/{id}` page's JSON/encoded JSON metadata, combined with
   already received embed data. Missing album names are looked up on public
   track pages when available. No cookies, access tokens or account endpoints
   are used by the metadata resolver.
4. Documented local fallback: **Import CSV / JSON**, with fields
   `title,artist,duration,album`; duration is in seconds.

Each failed route/provider attempt is visible in the status area and its
tooltip. Retry uses the same route. Private/unavailable playlists return a clear
error. Spotify public page shapes are not a guaranteed API: some pages expose
only 30/100 tracks, omit totals or fail entirely. TubeCraft refuses an incomplete
Spotify list rather than silently presenting it as complete. In that case retry
or use a complete local track list.

Complete lists are capped at 400 tracks. A larger declared total produces the
visible notice **“showing the first 400 of N tracks”**. If a provider does not
disclose a total, TubeCraft also caps at 400 and states that the total was not
disclosed. The limit is also applied to local fallback files. Missing public
album names appear as **Not supplied**.

Rows show selection, title, artist, duration, album, status and output path/error.
The statuses are Pending, Resolving, Downloading (percentage), Downloaded and
Failed; completed/failed rows have green/red marks. During automatic recovery the
status shows the current name variant attempt. The summary, **Retry failed** and
**Copy failed tracks** operate only on the current reviewed list. Review,
selection and job associations persist across runs.

Selected rows become ordinary Music queue jobs. Rows with an original source URL
try that source first; rows without one (or after a non-fatal source failure)
search recordings by name variants. Candidates must match title/artist tokens
and, when known, duration within max(8 seconds, 5%). The closest suitable
duration is selected; an unmatched recording fails visibly rather than
downloading a random result. Search matching finds recordings, not guaranteed
platform-specific audio identity; versions can differ. The selected
MP3/M4A/FLAC profile, bitrate, cover/metadata switches and filename style apply.
Existing final paths fail visibly with “Already exists” instead of overwriting.

### Optional lyrics

**Include lyrics** is available on Audio, Music and the playlist importer.
After audio is saved, a separate sequential background worker requests LRCLIB:
`/api/get` with artist, title, album and duration, then `/api/search` if missing.
It sends a descriptive TubeCraft User-Agent and honors `Retry-After` on
429/503, with bounded retries, pacing and cancellation. No API key or account.

Synced lyrics are saved as a same-basename `.lrc`, otherwise plain lyrics as
`.txt`. Existing sidecars are not overwritten. The row reports **no lyrics
found** or a lookup/write error without changing Downloaded into Failed.
The audio file is not rewritten: “Include lyrics” saves a sidecar, not an
embedded audio lyrics tag. No MusicBrainz integration is required; MusicBrainz
is a metadata database, not a lyrics provider.

### Private-use legal note

A permanent muted line directly below the import URL says that some countries
permit private personal-use copies in limited circumstances, that laws and
service terms vary, and that users must not share/redistribute downloads.
This is not a blanket legal permission or legal advice. The note is neither
dismissible nor a modal and does not gate the Download selected button.

### Clear choices

| Choice | What it does |
|---|---|
| Video format | MP4, MKV or Original |
| Video quality | Best available, up to 1080p or up to 720p |
| Audio format | MP3, M4A or FLAC |
| Embed cover art | Stores the source thumbnail inside the media file |
| Save thumbnail | Keeps a separate image beside the media file |
| Include subtitles | Embeds published subtitles when available; video only |
| Subtitle language | Language selection appears when subtitles are enabled |
| Automatic captions | Also request machine-generated captions if needed |
| Keep media details | Embeds title/creator metadata and available chapters |
| Save to | A folder picker, always visible above the Download button |

MP4 prefers H.264/AAC for compatibility and remuxes into an MP4 container; it
does not promise to transcode every source codec. MKV is more flexible for
metadata/subtitles. Original lets yt-dlp choose the source container. Quality
choices are ceilings, not upscaling. A site with no known resolution may not
match a strict 1080p/720p ceiling: select Best available for that source.

FLAC is lossless storage, not a way to restore quality missing from the source.
Cover art, subtitles and metadata depend on what the source supplies and what
the chosen container supports. Missing content cannot be invented.

### Downloads and Library

Each download gets a card with a real progress bar, percentage, speed, remaining
size and time estimate. Pause/resume, cancel and retry are on the card itself.
Filter by In progress, Finished or Needs attention. Finished files appear in a
searchable Library; double-click to open or use Show folder.

Pause suspends the entire worker process group, including ffmpeg, and retains
its concurrency slot. Cancel resumes a paused group before terminating it;
after 2.5 seconds, remaining children are killed. Partial files are kept.
Retry uses the job's saved options and yt-dlp's normal resume behavior.

Progress is per current stream/item. Separate video/audio streams and playlist
entries can reset it. Completion waits for the worker and its postprocessors,
not just the last network transfer. Unknown totals show an indeterminate bar.
Playlist entries within one link are processed sequentially; other link jobs
can run concurrently.

Identical requests sharing a folder/template are serialized to prevent
simultaneous writes to the same partial file. Literal filenames are also
serialized. Alias URLs and overlapping playlists can still target the same
content; avoid overlapping requests. The default **Title + ID** naming keeps
unrelated videos with the same title distinct.

### Preferences

All choices are menus or switches:

- Dark/light appearance, one to four simultaneous downloads.
- Interface sounds: soft taps, navigation blips, playlist-ready and completion cues.
- Smooth animations: a sliding navigation pill, staggered page/card entrances,
  tactile buttons, floating hero tiles, rolling counters, waves and eased progress.
- File names: Title + ID, Title, or Numbered playlist.
- Playlist size: all items or first 10/25/50.
- Speed: unlimited, 500 KB/s, 2/5/10 MB/s per download.
- Browser sign-in: off by default, or select a supported installed browser.
- Skip sponsored segments: uses community SponsorBlock data when available.

No account is needed for TubeCraft. Browser cookies are accessed only when
you select a browser; its local profile must be readable and its keyring may
need to be unlocked. SponsorBlock uses its external API.

The current source UI takes visual cues from Cocoon Shell. Sounds are original
short synthesized effects, not copied Cocoon recordings. Sounds and animations
can each be turned off in Preferences, and both choices are remembered.
Transitions are interruptible: rapid navigation starts from the current state,
and resizing or turning motion off clears temporary animation layers immediately.
Windows uses built-in WAV playback; Linux uses an available `paplay`, `pw-play`,
`aplay` or `ffplay` helper. A missing audio backend never blocks downloads.
Offscreen tests stay silent; `TUBECRAFT_SILENT=1` also suppresses playback.

**Activity** retains the latest 10,000 lines of real engine output, with Save
and Clear controls, for troubleshooting. It is not necessary for normal use.

Batch lists accept UTF-8/UTF-8-BOM text, spaces/newlines and whole-line `#`
comments. Every imported URL gets the same selected settings.

## Existing users / privacy

The UI remembers choices automatically. Queue, file history and preferences are
stored in SQLite under `QStandardPaths.AppDataLocation`, typically:

```text
~/.local/share/TubeCraft/TubeCraft/tubecraft.sqlite3
```

Only one GUI can open that data directory, preventing a second launch from
resetting live jobs. Interrupted jobs remain visible for explicit retry.
Bad settings are reported without silently resetting the database.

Existing history and job snapshots are retained. The simple UI never uses
old raw arguments, custom selectors or manual IDs for **new** downloads.
To retry an old advanced job, add its link again using the new controls.

No telemetry. Files stay on the selected filesystem. Cookies, private URLs or
credentials appearing in activity/history are not encrypted; share logs with
care. Only save content you are authorized to download.

## Stack and icon

Python + PySide6 provides mature native Qt widgets, accessible switches,
keyboard navigation and responsive QProcess workers without a browser engine.
The AppImage bundles CPython, Qt, yt-dlp 2026.12.12 and its default dependencies,
SecretStorage for Linux browser keyrings, and Deno 2.9.10/EJS for YouTube support.
Workers share one PyInstaller onedir runtime.

The gorilla in `assets/tubecraft.svg` is original vector art, not a traced
ArtCraft icon. Qt exports transparent PNGs at 16/32/64/128/256/512px:

```sh
uv run python scripts/export_icons.py
```

TubeCraft is independent of ArtCraft and yt-dlp. Upstream is the source of truth
for supported sites, [format selection](https://github.com/yt-dlp/yt-dlp#format-selection),
and [output templates](https://github.com/yt-dlp/yt-dlp#output-template).
The app's built-in choices translate to those documented options.

## Development and tests

Install [uv](https://docs.astral.sh/uv/) and normal Qt desktop libraries:

```sh
uv sync --frozen --extra build --python 3.13.18
uv run python -m tubecraft
uv run --extra build pytest -q
QT_QPA_PLATFORM=offscreen uv run python -m tubecraft --self-test
uv run python scripts/verify_release.py dist/TubeCraft-1.4.0-x86_64.AppImage
# Optional live network tests; temporary public audio downloads:
uv run python scripts/verify_music.py dist/TubeCraft-1.4.0-x86_64.AppImage
```

The tests use the real upstream parser and real worker processes with local
HTTP media. The release verifier needs host ffmpeg/ffprobe and checks actual
audio conversion, containers, cover images, embedded subtitles/metadata and
the frozen worker's process controls. No browser login or YouTube account is
used for tests.

## Reproducible AppImage build

Preferred: rootless Ubuntu 24.04 build and clean-runtime test. Host prerequisites:
`bash`, `bubblewrap` (`bwrap`), `curl`, `tar`, `sha256sum` and `uv`, with
unprivileged user namespaces enabled.

```sh
export UV="$(command -v uv)"
bash scripts/linux_sandbox.sh prepare
bash scripts/linux_sandbox.sh build
bash scripts/linux_sandbox.sh test
```

The default rootfs is `/tmp/opencode/tubecraft-clean`; override with the absolute
path `TUBECRAFT_SANDBOX`. No host packages are installed or changed.

For an already prepared Ubuntu 24.04 builder:

```sh
bash scripts/build_appimage.sh
```

The builder runs tests, freezes Python/Qt/yt-dlp, assembles
`build/TubeCraft.AppDir`, then runs appimagetool 1.9.1 with the pinned type-2
runtime and zstd compression. Qt plugins are collected by PyInstaller; no
linuxdeployqt is needed.

Outputs:

```text
dist/TubeCraft-1.4.0-x86_64.AppImage
dist/TubeCraft-1.4.0-x86_64.AppImage.sha256
dist/TubeCraft-1.4.0-source.tar.gz
dist/TubeCraft.version
```

AppDir contains `AppRun`, `tubeCraft.desktop`, `.DirIcon`, the executable under
`usr/lib/TubeCraft`, `usr/bin/TubeCraft`, and icons under
`usr/share/icons/hicolor/{16x16,32x32,64x64,128x128,256x256,512x512}/apps`.
The SVG is at the corresponding `scalable/apps` path.

Python dependencies are version/hash-locked in `uv.lock`; appimagetool, the
AppImage runtime and Deno are checksum-locked in `packaging/tools.lock.json`.
The Ubuntu package manifest is retained. Fixed `SOURCE_DATE_EPOCH` and
`PYTHONHASHSEED` reduce variability. This is a repeatable, version-locked build,
not a claim of byte-identical results across system package updates/build paths.

**Python + yt-dlp adds a few tens of MB** relative to an external downloader
dependency; Qt and Deno add more. Expect **100–150 MiB**, about **110 MiB**
for this build.

The clean-runtime script hides all build Python installs/caches and mounts only
`dist/`. It asserts there is no system Python/pip/yt-dlp/ffmpeg, then starts the
actual AppImage offscreen and through xcb/Xvfb. No-argument startup must stay
running. It uses `APPIMAGE_EXTRACT_AND_RUN=1` because a rootless sandbox has no
FUSE mount device. See `TESTING.md` for exact results and limitations.

## Windows / other platforms

Windows binaries require Windows Python and Windows dependency wheels.
The portable package can be built natively or with Windows Python under Wine;
Wine smoke tests are not a substitute for native Windows verification.

Windows build (PowerShell, Windows 10/11 x64):

```powershell
$env:UV = "uv"
powershell -ExecutionPolicy Bypass -File scripts/build_windows.ps1
```

The Windows Deno URL and SHA256 are pinned in `packaging/tools.lock.json`.
The script produces `dist/TubeCraft-1.4.0-windows-x64-portable.zip` and a
SHA256 sidecar. Extract the complete ZIP and run `TubeCraft.exe`; keep
`TubeCraft-worker.exe` and `_internal` beside it. ffmpeg/ffprobe remain external.
The app is installer-free; settings use your Windows profile by default.
Set `TUBECRAFT_DATA_DIR` to a writable directory to override the settings location.

Windows limitation: POSIX pause/resume is Linux-only (not faked on Windows);
cancel targets the worker's Windows Job Object, including attached child
processes. macOS still needs native packaging, `.icns`, Deno/ffmpeg
binaries, and signing/notarization. Non-Linux platforms are not release-tested.

GPL-3.0-or-later; see `LICENSE` and `THIRD_PARTY_NOTICES.md`. Dynamic Qt libraries
can be replaced in an extracted AppDir for LGPL compliance. Dependency license
files and build metadata are included. Release publishers must satisfy
corresponding-source obligations. To update yt-dlp, change its pin, regenerate
`uv.lock`, test and rebuild; no in-place update of the read-only AppImage.
