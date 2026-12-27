"""Render the original vector source with Qt; no external image service."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import struct
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

app = QGuiApplication([])
root = Path(__file__).resolve().parent.parent
renderer = QSvgRenderer(str(root / "assets/tubecraft.svg"))
if not renderer.isValid():
    raise SystemExit("Invalid SVG")

images = []
for size in (16, 32, 64, 128, 256, 512):
    target = root / "assets/icons" / f"{size}x{size}" / "tubecraft.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    if not image.save(str(target)):
        raise SystemExit(f"Could not write {target}")
    if size <= 256:
        images.append((size, target.read_bytes()))
    print(target)

# Windows .ico with PNG payloads (supported by modern Windows).
ico = root / "assets/icons/tubecraft.ico"
ico.parent.mkdir(parents=True, exist_ok=True)
entries = []
data = b""
offset = 6 + 16 * len(images)
for size, png in images:
    entry = struct.pack("<BBBBHHII", size if size < 256 else 0, size if size < 256 else 0, 0, 0, 1, 32, len(png), offset)
    entries.append(entry)
    data += png
    offset += len(png)
ico.write_bytes(struct.pack("<HHH", 0, 1, len(images)) + b"".join(entries) + data)
print(ico)
