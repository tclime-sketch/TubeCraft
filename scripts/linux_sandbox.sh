#!/usr/bin/env bash
# Rootless Ubuntu 24.04 build + clean runtime test. Requires bwrap, curl, tar,
# sha256sum and uv on the host. It does not install host packages.
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT="$PWD"
BASE="${TUBECRAFT_SANDBOX:-/tmp/opencode/tubecraft-clean}"
ROOT="$BASE/rootfs"
mkdir -p "$BASE"
mode="${1:-test}"
common=(--unshare-user --uid 0 --gid 0 --bind "$ROOT" / --dev /dev --proc /proc
    --setenv PATH /usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
    --setenv HOME /root --setenv LANG C.UTF-8)
case "$mode" in
    prepare)
        archive="$BASE/ubuntu-base.tar.gz"
        if [[ ! -f "$archive" ]]; then
            curl -fL https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.3-base-amd64.tar.gz -o "$archive"
        fi
        echo "6bc2cde3930ad088b3bb46fa45279e96d25bc3810f209850ecbe4722711874f9  $archive" | sha256sum -c -
        if [[ ! -f "$ROOT/etc/os-release" ]]; then
            mkdir -p "$ROOT"
            tar --no-same-owner -xzf "$archive" -C "$ROOT"
        fi
        bwrap "${common[@]}" --ro-bind /etc/resolv.conf /etc/resolv.conf -- /bin/sh -ec '
            mkdir -p /usr/local/share/fonts
            apt-get -o APT::Sandbox::User=root update
            DEBIAN_FRONTEND=noninteractive apt-get -o APT::Sandbox::User=root install -y --no-install-recommends \
                libegl1 libgl1 libxkbcommon0 libdbus-1-3 libxcb-cursor0 \
                libxcb-xinerama0 libxcb-icccm4 libxcb-keysyms1 libxcb-image0 \
                libxcb-render-util0 libxcb-shape0 libxcb-xkb1 libfontconfig1 \
                libnss3 libasound2t64 libxrender1 libx11-xcb1 libglib2.0-0t64 libgssapi-krb5-2 \
                libxkbcommon-x11-0 xvfb \
                fonts-dejavu-core ca-certificates binutils file xz-utils
            test ! -x /usr/bin/python3
            dpkg-query -W > /root/tubecraft-system-packages.txt
        '
        ;;
    build)
        UV_PATH="$(command -v "${UV:-uv}")"
        bwrap "${common[@]}" --ro-bind /etc/resolv.conf /etc/resolv.conf \
            --bind "$PROJECT" /src --ro-bind "$UV_PATH" /tools/uv \
            --setenv UV /tools/uv --setenv UV_PROJECT_ENVIRONMENT /opt/tubecraft-venv \
            --setenv UV_PYTHON_INSTALL_DIR /opt/python --chdir /src \
            -- /bin/bash -ec 'cp /root/tubecraft-system-packages.txt /src/packaging/build-system-packages.txt; bash scripts/build_appimage.sh'
        ;;
    test)
        # Hide all build interpreters and caches. Only dist/ enters the sandbox;
        # neither the source tree, host /usr nor the host Python is reachable.
        bwrap "${common[@]}" --tmpfs /opt --tmpfs /root --tmpfs /tmp \
            --ro-bind "$PROJECT/dist" /artifacts --setenv QT_QPA_PLATFORM offscreen \
            --setenv APPIMAGE_EXTRACT_AND_RUN 1 -- /bin/sh -ec '
                ! command -v python
                ! command -v python3
                ! command -v pip
                ! command -v yt-dlp
                ! command -v ffmpeg
                ! command -v ffprobe
                version=$(cat /artifacts/TubeCraft.version)
                image=/artifacts/TubeCraft-${version}-x86_64.AppImage
                "$image" --worker --version
                "$image" --self-test
                # Exercise the actual xcb display plugin, not just offscreen.
                mkfifo /tmp/tubecraft-x-display
                Xvfb -displayfd 3 -screen 0 1280x900x24 -nolisten tcp 3>/tmp/tubecraft-x-display &
                xvfb=$!
                trap "kill $xvfb 2>/dev/null || true" EXIT
                read display </tmp/tubecraft-x-display
                QT_QPA_PLATFORM=xcb DISPLAY=":$display" "$image" --self-test
                # Exercise the default entry point without application arguments.
                set +e
                timeout 5 "$image"
                code=$?
                set -e
                test "$code" = 124
                echo "PASS: GUI stayed running without arguments; no system Python/pip/yt-dlp/ffmpeg."
            '
        ;;
    *) echo "Usage: $0 prepare|build|test" >&2; exit 2 ;;
esac
