"""Verify frozen Windows GUI and queue using only a local synthetic byte fixture."""
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from PySide6.QtCore import QCoreApplication
from tubecraft.core import DEFAULTS, Store
import tubecraft.engine as engine


def main():
    bundle = Path(sys.argv[1]).resolve()
    app = QCoreApplication([])
    with tempfile.TemporaryDirectory(prefix="tubecraft-frozen-") as directory:
        root = Path(directory)
        payload = b"TUBECRAFT-PORTABLE-TEST\n" * 32768
        (root / "sample.mp4").write_bytes(payload)

        class Handler(SimpleHTTPRequestHandler):
            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(root)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        engine.worker_command = lambda: [str(bundle / "TubeCraft-worker.exe"), "--worker"]
        store = Store(root / "state.db")
        queue = engine.Queue(store)
        logs, progress = [], []
        queue.log.connect(logs.append)
        queue.progress.connect(lambda ident, data: progress.append(data))
        try:
            ident = queue.add(f"http://127.0.0.1:{server.server_port}/sample.mp4",
                              {**DEFAULTS, "folder": str(root / "output"),
                               "metadata": False, "chapters": False})
            queue.pump()
            deadline = time.monotonic() + 60
            while queue.active and time.monotonic() < deadline:
                app.processEvents()
                threading.Event().wait(.01)
            assert queue.jobs[ident]["state"] == "Completed", "\n".join(logs)
            assert progress and any(p.get("downloaded_bytes") for p in progress)
            assert Path(store.history()[0][1]).read_bytes() == payload
            print("PASS frozen worker: QProcess, progress, local transfer, history, byte integrity")
        finally:
            queue.shutdown()
            store.db.close()
            server.shutdown()
            server.server_close()
        screenshot = root / "gui.png"
        subprocess.run([str(bundle / "TubeCraft.exe"), "--self-test"],
                       env={**os.environ, "QT_QPA_PLATFORM": "offscreen",
                            "TUBECRAFT_DATA_DIR": str(root / "gui-data"),
                            "TUBECRAFT_SCREENSHOT": str(screenshot)},
                       check=True, timeout=60)
        assert screenshot.is_file() and screenshot.stat().st_size > 1000
        print("PASS windowed GUI executable: isolated self-test and screenshot")


if __name__ == "__main__":
    main()
