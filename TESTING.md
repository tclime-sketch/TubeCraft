# TubeCraft 1.5 verification

## Current source verification · December 29, 2026

The 1.5 source suite passes **164 tests**, with **2 Windows-only tests skipped**
on Linux. Motion regression tests also pass at 2× scaling. Dark and Light
interfaces were inspected down to 900×650.

New coverage includes interruptible navigation and tab transitions, resize/input
cancellation, eased progress with synchronous real values, button-animation
ownership, numeric counters, reduced motion, mute settings and bundled PCM
sound assets. Offscreen tests never play audio.

Release workflows rerun the source suite and frozen-runtime checks on native
Windows Server 2022 and Ubuntu 24.04 before attaching binaries to a draft
release. See [Actions](https://github.com/tclime-sketch/TubeCraft/actions) for
the results for the current release. Native desktop hardware and every audio
backend are not exhaustively tested.

## Historical verification

The dated sections below record earlier releases; their counts and run links
are not claims about the 1.5 binaries.

## Linux AppImage release verification · December 27, 2026

The published AppImage was rebuilt from the same `v1.4.0` source tag on
**Ubuntu 24.04 x86_64** with CPython 3.13.18 and frozen dependencies.
[Successful Linux build](https://github.com/tclime-sketch/TubeCraft/actions/runs/52140645549):
**154 tests passed, 2 Windows-only tests skipped**. Frozen GUI self-tests passed
both offscreen and through the native xcb plugin under Xvfb.
The downloaded AppImage's SHA256, ELF format, embedded new gorilla SVG and
corresponding source archive were checked before adding it to the release.
Target: Linux x86_64, glibc 2.39+; ffmpeg/ffprobe are external.

## Native Windows release verification · December 27, 2026

The published Windows portable ZIP was built on **GitHub Actions Windows
Server 2022**, with CPython **3.13.18**, frozen locked dependencies,
PySide6 6.10.1 and PyInstaller 6.17.0—not with Wine.

[Successful native build and test log](https://github.com/tclime-sketch/TubeCraft/actions/runs/52139688937)
for source commit `4bf696ef942f5a4771341588355f4f25b41caa45`:

- **152 source tests passed, 4 skipped** (POSIX-only signaling and external
  ffmpeg conversion).
- Frozen worker version and GUI self-test passed, including bundled Deno
  detection and the expected missing-ffmpeg setup notice.
- Frozen QProcess local transfer, progress, history and byte integrity passed.
- The windowed GUI executable passed its self-test and produced a screenshot.
- The downloaded artifact was independently checked for ZIP integrity,
  SHA256, x64 Windows PE binaries, bundled Deno and the Python license.

The release is unsigned. Native Windows 10/11 hardware, every GPU/compositor,
browser-cookie integration and live provider downloads were not exhaustively
tested. ffmpeg and ffprobe remain external.

## Windows portable verification · December 27, 2026

The Windows x64 package was built using Windows CPython 3.13.11 (official
embedded distribution), PyInstaller 6.17.0, PySide6 6.10.1 and Windows dependency
wheels under isolated Wine 12.0-rc2. No host system packages were installed.
This is not a native Windows certification.

- Windows-Python source tests: **152 passed, 4 skipped**. Skips cover POSIX-only
  process signaling and the unavailable external ffmpeg conversion fixture.
- Frozen console worker: `--worker --version` and offscreen `--self-test` passed.
- Frozen self-test finds the bundled Windows Deno executable and correctly
  reports missing external ffmpeg/ffprobe.
- The ZIP has separate windowed GUI and console worker executables sharing
  `_internal`; progress is not lost to a `--noconsole` bootloader.
- The new ICO contains unique 16/32/64/128/256 pixel PNG entries; it does not
  incorrectly label a 512-pixel image as a second 256-pixel entry.
- `scripts/verify_windows.py` exercises the frozen worker through QProcess,
  using only a local synthetic byte fixture, and verifies progress, history and
  byte integrity. It also checks the windowed executable with a screenshot.

Run the complete native build on Windows using `scripts/build_windows.ps1`.
It stops on any failed native command and only packages after smoke tests pass.
The GitHub workflow builds on Windows Server 2022 and can create a draft release.
No live music download or private browser credentials are used by these checks.

The sections below describe the earlier Linux release's verification scope.

## Reproduce

```sh
export UV="$(command -v uv)"
bash scripts/linux_sandbox.sh prepare
bash scripts/linux_sandbox.sh build
bash scripts/linux_sandbox.sh test
uv run --extra build pytest -q
uv run python scripts/verify_release.py dist/TubeCraft-1.5.0-x86_64.AppImage
uv run python scripts/verify_music.py dist/TubeCraft-1.5.0-x86_64.AppImage
# Opt-in public network test: resolve a Spotify playlist and search/download a test clip.
uv run python scripts/verify_playlist.py dist/TubeCraft-1.5.0-x86_64.AppImage
```

In this workspace uv is `/tmp/opencode/tubecraft-tools/uv` and the isolated
Ubuntu rootfs is `/tmp/opencode/tubecraft-clean/rootfs`.

## Environment and automated coverage

Linux x86_64; Ubuntu Base 24.04.3 builder, glibc 2.39. CPython 3.13.18,
PySide6 6.10.1, PyInstaller 6.17.0, yt-dlp 2026.12.12, Deno 2.9.10.
Download checksums and system package versions are under `packaging/`.

The source suite contains 153 tests. The host has ffmpeg and runs all tests;
the minimal Ubuntu builder skips the one ffmpeg-dependent track-worker
conversion test. Download/conversion tests are also run against the frozen
artifact on the host.

Coverage includes:

- Real HTTP downloads, upstream option parsing, audio profiles and containers.
- Cover/subtitle/metadata controls, separate thumbnails and GUI persistence.
- Startup pause/cancel, concurrent workers, retries, descendant termination,
  launch failures, malformed protocol values and duplicate output serialization.
- Single-instance locking before database recovery; corrupted settings are
  reported without reset.
- GUI Download button initiating a real transfer and populating Library,
  missing-media-tool guard, card progress and filters.
- Spotify embed JSON, encoded public-page JSON, combined metadata and album
  enrichment; fallback ordering/errors, invalid/private playlists, incomplete
  list rejection, CSV fallback and 400/500/900-track caps/notices.
- Generic playlist detection/normalization (YouTube/YouTube Music list URLs,
  SoundCloud sets, other yt-dlp playlists) and metadata-only extraction with
  original source URLs preserved. Provider totals are not fabricated when
  undisclosed.
- Playlist review lives inside Music → Bring your playlist (no separate import
  nav page), routes playlist URLs for review before queueing, and never
  auto-downloads on resolve.
- Per-row selection, no duplicate queueing, status transitions, percentage
  progress, output paths, retry-only-failed and clipboard.
- Permanent legal note and no Spotify browser opening.
- Duration/title/artist search matching; a real local WAV→MP3 conversion through
  the track worker; imported artist/album tags and Already exists detection.
- Automatic name-variant retries are always enabled (no UI/config switch):
  original source first when known, bounded name variants on no-match/download
  failure, no repeated bad recording, fatal errors not retried as alternatives,
  and clear exhaustion failure.
- LRCLIB exact/search paths, synchronized/plain/no lyrics, wrong-result rejection,
  existing sidecar preservation, identifying headers and Retry-After on 429/503.
- Lyrics task failures produce a separate status, never a failed audio download.

## Live checks and public-route limitations

Source verification resolved the public playlist
`37i9dQZF1DX4Wsb4d7NKfP` into **50/50 tracks with title, artist, duration and
album**. The embed lacked a total count, so resolution proceeded through
oEmbed to combined public-page metadata, then enriched missing albums from
public track pages. No login, bearer token or developer app was used.

Another Spotify sample returned Page not available and an oEmbed gateway error.
This is why the importer surfaces route failures and refuses to call a partial
30/100-track response a complete playlist. Neither the tests nor documentation
promise arbitrary Spotify playlists will be fully exposed by keyless pages.
Complete local CSV/JSON lists remain the documented fallback.

Generic playlist metadata resolution was also smoke-checked live with yt-dlp
metadata extraction (no media download): a public YouTube playlist
(`PLt5yu3-wZAlSLRHmI1qNm0wjyVNWw1pCU`, including the `music.youtube.com` form)
resolved to 1/1 rows with source URL, and a public SoundCloud set
(`the-royal-concept-ep`) resolved to 6/6 rows with source URLs.

A read-only LRCLIB lookup for a known record returned synced `.lrc` text.
Lyrics text is not printed in test logs. No publishing/proof-of-work endpoints
are used. Unit tests cover rate limits without hitting the live service.

The live YouTube Music and SoundCloud test script downloads small public
fixtures to temporary files, verifies MP3/embedded artwork/title metadata with
ffprobe, and removes the files. No user browser accounts or private cookies are
used by tests.

## Packaged runtime checks

The clean sandbox hides build Python installations/caches and mounts only
release artifacts. It verifies there is no system Python/pip/yt-dlp/ffmpeg,
then executes the actual AppImage offscreen and through xcb/Xvfb. The missing
media-tools banner and executable bundled Deno are checked. No-argument
startup must remain alive for five seconds.

`verify_release.py` checks seven audio/video profiles, real ffmpeg conversions,
MP4/MKV cover/subtitle/metadata embedding and frozen QProcess pause/cancel/
concurrency. `verify_playlist.py` additionally runs the frozen track-job worker
through real `ytsearch5` matching, download and imported artist metadata.
The SHA256 sidecar identifies the exact final artifact.

## Limits

This is clean isolated userland, not a separate VM or all GPU/compositor
combinations. Windows/macOS are not release-tested. Spotify and other services
can change public page schemas or expose insufficient metadata. Search matching
is heuristic and may find a different recording; unmatched duration/title/artist
combinations fail visibly after bounded name-variant retries. Public album
metadata may be unavailable and is never fabricated. Private content, user
browser accounts, SponsorBlock and every lyrics service record are not
comprehensively tested. Audio quality depends on the source; converting to FLAC
does not restore lost information.
