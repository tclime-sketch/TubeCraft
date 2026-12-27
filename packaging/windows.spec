"""Two Windows entry points sharing one runtime: windowed GUI + piped worker."""
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH).parent
datas = [(str(root / "assets"), "assets"),
         (str(root / "LICENSE"), "licenses"),
         (str(root / "THIRD_PARTY_NOTICES.md"), "licenses")]
binaries = [(str(root / ".tools/deno.exe"), "bin")]
hiddenimports = ["PySide6.QtSvg", "concurrent.futures.thread"]
for name in ("yt_dlp", "yt_dlp_ejs", "certifi"):
    data, binary, hidden = collect_all(name)
    datas += data
    binaries += binary
    hiddenimports += hidden
a = Analysis([str(root / "tubecraft/__main__.py")], pathex=[str(root)],
             binaries=binaries, datas=datas, hiddenimports=hiddenimports)
pyz = PYZ(a.pure)
common = dict(exclude_binaries=True, icon=str(root / "assets/icons/tubecraft.ico"),
              upx=False)
gui = EXE(pyz, a.scripts, [], name="TubeCraft", console=False, **common)
worker = EXE(pyz, a.scripts, [], name="TubeCraft-worker", console=True, **common)
coll = COLLECT(gui, worker, a.binaries, a.datas, name="TubeCraft", upx=False)
