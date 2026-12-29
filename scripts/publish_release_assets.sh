#!/usr/bin/env bash
# Shared by the two native builders. Keep the release a draft until reviewed.
set -euo pipefail
version=$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
tag="v${version}"
if [[ "$GITHUB_REF" == refs/tags/* && "${GITHUB_REF#refs/tags/}" != "$tag" ]]; then
    echo "Tag does not match package version" >&2
    exit 1
fi
if ! gh release view "$tag" >/dev/null 2>&1; then
    # A simultaneous platform build may create the same draft first.
    gh release create "$tag" --draft --target "$GITHUB_SHA" \
        --title "TubeCraft ${version} · Glass, sound & motion" \
        --notes "Native Windows portable ZIP and Linux AppImage. See README for setup, media-tool requirements and limitations." \
        || gh release view "$tag" >/dev/null
fi
gh release upload "$tag" "${1:?artifact directory required}"/* --clobber
