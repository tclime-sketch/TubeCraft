#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export SOURCE_DATE_EPOCH=1797724800
export PYTHONHASHSEED=0
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
UV="${UV:-uv}"
"$UV" sync --frozen --extra build --python 3.13.18
PY="${UV_PROJECT_ENVIRONMENT:-$PWD/.venv}/bin/python"
"$PY" scripts/fetch_tools.py
"$PY" scripts/export_icons.py
"$PY" -m pytest -q
# onedir is intentional: no repeated onefile extraction per concurrent worker.
"$PY" -m PyInstaller --noconfirm --clean --onedir --name TubeCraft \
    --collect-all yt_dlp --collect-all yt_dlp_ejs \
    --collect-all secretstorage --collect-all certifi \
    --hidden-import PySide6.QtSvg --hidden-import concurrent.futures.thread \
    --add-data "assets:assets" --add-data "LICENSE:licenses" \
    --add-data "THIRD_PARTY_NOTICES.md:licenses" \
    --add-binary ".tools/deno:bin" \
    tubecraft/__main__.py
APPDIR="$PWD/build/TubeCraft.AppDir"
# Only remove the build-owned AppDir, never user output or unknown directories.
if [[ -d "$APPDIR" ]]; then
    "$PY" -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "$APPDIR"
fi
mkdir -p "$APPDIR/usr/lib" "$APPDIR/usr/bin" "$APPDIR/usr/share/applications"
cp -a dist/TubeCraft "$APPDIR/usr/lib/"
cp packaging/AppRun "$APPDIR/AppRun"
chmod +x "$APPDIR/AppRun"
ln -s ../lib/TubeCraft/TubeCraft "$APPDIR/usr/bin/TubeCraft"
cp packaging/tubeCraft.desktop "$APPDIR/tubeCraft.desktop"
cp packaging/tubeCraft.desktop "$APPDIR/usr/share/applications/tubeCraft.desktop"
cp assets/icons/256x256/tubecraft.png "$APPDIR/tubecraft.png"
ln -s tubecraft.png "$APPDIR/.DirIcon"
for size in 16 32 64 128 256 512; do
    target="$APPDIR/usr/share/icons/hicolor/${size}x${size}/apps"
    mkdir -p "$target"
    cp "assets/icons/${size}x${size}/tubecraft.png" "$target/"
done
mkdir -p "$APPDIR/usr/share/icons/hicolor/scalable/apps"
cp assets/tubecraft.svg "$APPDIR/usr/share/icons/hicolor/scalable/apps/"
# Preserve installed dependency licensing inside the distributed artifact.
"$PY" scripts/collect_licenses.py "$APPDIR/usr/share/doc/tubecraft"
version=$("$PY" -c 'from tubecraft import __version__; print(__version__)')
output="$PWD/dist/TubeCraft-${version}-x86_64.AppImage"
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 .tools/appimagetool.AppImage \
    --no-appstream --runtime-file .tools/runtime-x86_64 --comp zstd "$APPDIR" "$output"
chmod +x "$output"
echo "$version" > dist/TubeCraft.version
"$PY" -c 'import hashlib,pathlib,sys; p=pathlib.Path(sys.argv[1]); pathlib.Path(str(p)+".sha256").write_text(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.name+"\n")' "$output"
QT_QPA_PLATFORM=offscreen APPIMAGE_EXTRACT_AND_RUN=1 "$output" --self-test
du -h "$output"
tar --exclude='__pycache__' -czf "dist/TubeCraft-${version}-source.tar.gz" \
    tubecraft tests scripts assets packaging docs screenshots .github pyproject.toml uv.lock \
    README.md TESTING.md LICENSE THIRD_PARTY_NOTICES.md .gitignore
