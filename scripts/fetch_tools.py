"""Download pinned packaging/runtime inputs and verify committed SHA256 values."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import urllib.request
import zipfile

root = Path(__file__).resolve().parent.parent
tools = root / ".tools"
tools.mkdir(exist_ok=True)
lock = json.loads((root / "packaging/tools.lock.json").read_text())
windows = os.name == "nt" or sys.platform.startswith("win")

def fetch(name, entry, target=None):
    path = tools / (target or name)
    if not path.exists():
        print(f"Downloading {name}", flush=True)
        with urllib.request.urlopen(entry["url"]) as response, path.open("wb") as out:
            shutil.copyfileobj(response, out)
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
        raise SystemExit(f"Checksum mismatch: {path}. Remove this file and retry.")
    return path

if windows:
    deno_key = "deno-windows-x86_64.zip"
    if deno_key not in lock:
        raise SystemExit(
            f"Missing {deno_key} in packaging/tools.lock.json. Add the pinned Windows Deno URL+sha256 before building.")
    fetch(deno_key, lock[deno_key])
    with zipfile.ZipFile(tools / deno_key) as archive:
        (tools / "deno.exe").write_bytes(archive.read("deno.exe"))
else:
    fetch("deno.zip", lock["deno.zip"])
    with zipfile.ZipFile(tools / "deno.zip") as archive:
        (tools / "deno").write_bytes(archive.read("deno"))
    (tools / "deno").chmod(0o755)
    if "appimagetool.AppImage" in lock:
        fetch("appimagetool.AppImage", lock["appimagetool.AppImage"])
        (tools / "appimagetool.AppImage").chmod(0o755)
    if "runtime-x86_64" in lock:
        fetch("runtime-x86_64", lock["runtime-x86_64"])
