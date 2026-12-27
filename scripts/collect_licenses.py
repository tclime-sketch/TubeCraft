"""Retain every installed distribution's supplied license/notice files."""
import importlib.metadata
from pathlib import Path
import shutil
import sys
import sysconfig

target = Path(sys.argv[1])
target.mkdir(parents=True, exist_ok=True)
root = Path(__file__).resolve().parent.parent
for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "README.md", "TESTING.md", "uv.lock", "pyproject.toml"):
    shutil.copy2(root / name, target / name)
shutil.copytree(root / "docs", target / "docs", dirs_exist_ok=True)
shutil.copy2(root / "packaging/tools.lock.json", target / "tools.lock.json")
manifest = root / "packaging/build-system-packages.txt"
if manifest.is_file():
    shutil.copy2(manifest, target / manifest.name)
shutil.copytree(root / "packaging/licenses", target / "third-party/runtime", dirs_exist_ok=True)
python_license = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
if not python_license.is_file():
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
if python_license.is_file():
    shutil.copy2(python_license, target / "third-party/runtime/CPython-LICENSE.txt")
# Include notices for native libraries collected from the Ubuntu builder too.
for copyright_file in Path("/usr/share/doc").glob("*/copyright"):
    dest = target / "third-party/system" / copyright_file.parent.name / "copyright"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(copyright_file, dest)
for dist in importlib.metadata.distributions():
    for file in dist.files or []:
        if any(s in str(file).lower() for s in ("license", "copying", "notice")):
            source = Path(dist.locate_file(file))
            if source.is_file():
                dest = target / "third-party" / dist.metadata["Name"] / str(file)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, dest)
