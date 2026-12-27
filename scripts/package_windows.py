"""Smoke-test, license and ZIP an already frozen Windows onedir bundle."""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

from tubecraft import __version__


def main():
    if os.name != "nt":
        raise SystemExit("Run with Windows Python (native Windows or Wine).")
    bundle = Path(sys.argv[1]).resolve()
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    worker = bundle / "TubeCraft-worker.exe"
    with tempfile.TemporaryDirectory(prefix="tubecraft-smoke-") as data:
        subprocess.run([str(worker), "--self-test"],
                       env={**env, "TUBECRAFT_DATA_DIR": data}, check=True, timeout=90)
    subprocess.run([str(worker), "--worker", "--version"], env=env, check=True, timeout=60)
    subprocess.run([sys.executable, "scripts/verify_windows.py", str(bundle)], env=env, check=True, timeout=150)
    subprocess.run([sys.executable, "scripts/collect_licenses.py", str(bundle / "licenses")], check=True)
    (bundle / "licenses/windows-build.json").write_text(json.dumps({
        "python": sys.version.split()[0],
        "build_method": os.environ.get("TUBECRAFT_BUILD_METHOD", "Windows Python"),
        "dependencies": {
            dist.metadata["Name"]: dist.version
            for dist in importlib.metadata.distributions()
        },
    }, indent=2, sort_keys=True), encoding="utf-8")
    (bundle / "START-HERE.txt").write_text(
        "TubeCraft " + __version__ + " — Windows x64 portable\n\n"
        "Extract the entire ZIP into a writable folder and run TubeCraft.exe.\n"
        "Keep TubeCraft-worker.exe and _internal beside it. No Python install needed.\n"
        "Install ffmpeg and ffprobe separately, then select their folder in Preferences.\n"
        "No installer/admin rights required. Settings are stored in your Windows profile.\n"
        "Pause/resume is not supported on Windows. Use Cancel / Retry instead.\n"
        "Unsigned build: Windows may display a SmartScreen warning.\n"
        "Only save media you have permission to download.\n", encoding="utf-8")
    target = Path("dist") / f"TubeCraft-{__version__}-windows-x64-portable.zip"
    target.parent.mkdir(exist_ok=True)
    # Construct only after all smoke tests pass. Do not remove any user folders.
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(bundle.rglob("*")):
            if path.is_file():
                archive.write(path, Path(target.stem) / path.relative_to(bundle))
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    Path(str(target) + ".sha256").write_text(f"{digest}  {target.name}\n", encoding="ascii")
    print(f"Built {target} ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
