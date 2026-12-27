# Distribution notices

TubeCraft and the original SVG mascot are GPL-3.0-or-later.

The bundled runtime includes CPython (PSF license), PySide6/Qt (LGPL-3.0
and other Qt component licenses), yt-dlp (Unlicense), yt-dlp-ejs
(Unlicense with MIT/ISC components), Deno (MIT and third-party licenses),
and yt-dlp's optional dependencies. Mutagen is GPL-2.0-or-later, hence the
combined application is distributed under GPL-3.0-or-later.

Installed Python packages' supplied license files are copied to
`usr/share/doc/tubecraft/third-party` inside the AppImage. Qt libraries
are dynamically linked and can be replaced in an extracted AppDir.
PyInstaller has a GPL bootloader exception permitting distribution.

Deno upstream source, license and third-party notices:
https://github.com/denoland/deno/tree/v2.9.10
https://github.com/denoland/deno/blob/v2.9.10/LICENSE.md
https://github.com/denoland/deno/blob/v2.9.10/Cargo.lock

Qt source: https://download.qt.io/official_releases/qt/6.10/6.10.1/
PySide source: https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.10.1
CPython: https://github.com/python/cpython
yt-dlp: https://github.com/yt-dlp/yt-dlp
yt-dlp-ejs: https://github.com/yt-dlp/ejs

The release publisher must provide the TubeCraft source tree including
`uv.lock`, these build scripts, and corresponding third-party sources as
required by their licenses. These notices do not replace those obligations.
ffmpeg/ffprobe are not bundled; system copies keep their own licenses.
