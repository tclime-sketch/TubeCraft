import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.skipif(os.name != "nt", reason="Windows-specific executable layout")
def test_frozen_windows_uses_console_worker(monkeypatch, tmp_path):
    from tubecraft.core import worker_command
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "TubeCraft.exe"))
    assert worker_command() == [str(tmp_path / "TubeCraft-worker.exe"), "--worker"]


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Objects")
def test_windows_job_terminates_worker():
    from tubecraft.windows_process import Job
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    job = None
    try:
        job = Job(process.pid)
        job.terminate()
        assert process.wait(timeout=10) != 0
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        if job:
            job.close()


def test_icon_has_only_valid_ico_sizes():
    import struct
    icon = Path(__file__).resolve().parents[1] / "assets/icons/tubecraft.ico"
    if not icon.is_file():
        pytest.skip("Generate icons first")
    data = icon.read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", data)
    assert (reserved, kind) == (0, 1)
    sizes = []
    for i in range(count):
        w, h, _, _, planes, bits, size, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        assert (planes, bits) == (1, 32)
        assert w == h and offset + size <= len(data)
        sizes.append(w or 256)
        assert data[offset:offset + 8] == b"\x89PNG\r\n\x1a\n"
    assert sizes == [16, 32, 64, 128, 256]
