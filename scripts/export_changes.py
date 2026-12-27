"""Export complete changed/new source files and the current source tree.

Usage: python scripts/export_changes.py dist/TubeCraft-1.2.0-source.tar.gz
"""
import hashlib
from pathlib import Path
import tarfile
import zipfile
import sys

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
from tubecraft import __version__

baseline_path = Path(sys.argv[1])
with tarfile.open(baseline_path) as archive:
    baseline = {m.name: archive.extractfile(m).read() for m in archive.getmembers() if m.isfile()}
paths = []
for folder in ("tubecraft", "tests", "scripts", "assets", "packaging"):
    paths.extend(p for p in (root / folder).rglob("*")
                 if p.is_file() and "__pycache__" not in p.parts)
paths.extend(root / name for name in (
    "README.md", "TESTING.md", "THIRD_PARTY_NOTICES.md", "LICENSE",
    "pyproject.toml", "uv.lock", ".gitignore"))
paths = sorted(paths, key=lambda p: str(p.relative_to(root)))
changed = [p for p in paths if baseline.get(p.relative_to(root).as_posix()) != p.read_bytes()]
target = root / "deliverables"
target.mkdir(exist_ok=True)
report = target / f"TubeCraft-{__version__}-full-files.md"
bundle = target / f"TubeCraft-{__version__}-changed-files.zip"
nodes = {}
for path in paths:
    node = nodes
    parts = path.relative_to(root).parts
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = None


def render_tree(node, prefix=""):
    entries = sorted(node.items(), key=lambda pair: (pair[1] is None, pair[0]))
    lines = []
    for index, (name, children) in enumerate(entries):
        last = index == len(entries) - 1
        lines.append(prefix + ("└── " if last else "├── ") + name + ("/" if children is not None else ""))
        if children is not None:
            lines.extend(render_tree(children, prefix + ("    " if last else "│   ")))
    return lines


tree = "\n".join(render_tree(nodes))
with report.open("w", encoding="utf-8") as file, zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as zipped:
    file.write(f"# TubeCraft {__version__}: complete changed/new files\n\n"
               f"Compared against {baseline_path.name}. No patches or omitted file sections.\n\n"
               "## Modified project tree (source files)\n\n```text\nTubeCraft/\n" +
               "\n".join("  " + name for name in tree.splitlines()) + "\n```\n\n")
    for path in changed:
        relative = path.relative_to(root).as_posix()
        data = path.read_bytes()
        zipped.writestr(relative, data)
        try:
            text = data.decode("utf-8")
        except UnicodeError:
            file.write(f"## {relative}\n\nBinary file; complete bytes in ZIP. SHA256: {hashlib.sha256(data).hexdigest()}\n\n")
            continue
        lang = "python" if path.suffix == ".py" else path.suffix.lstrip(".")
        file.write(f"## {relative}\n\n````{lang}\n{text}")
        if not text.endswith("\n"):
            file.write("\n")
        file.write("````\n\n")
(target / "project-tree.txt").write_text("TubeCraft/\n" + tree + "\n", encoding="utf-8")
print(f"{len(changed)} complete files\n{report}\n{bundle}")
