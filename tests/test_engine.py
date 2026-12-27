"""Network-independent integration tests against real yt-dlp subprocesses."""
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import threading
import time
import subprocess

import pytest
from PySide6.QtCore import QCoreApplication

from tubecraft.core import DEFAULTS, Store
from tubecraft.engine import Queue, Worker


@pytest.fixture(scope="module")
def qt():
    return QCoreApplication.instance() or QCoreApplication([])


@pytest.fixture
def media_server(tmp_path):
    # A generic extractor accepts a direct media URL. The data need not be
    # decoded because these tests intentionally disable postprocessing.
    (tmp_path / "sample.mp4").write_bytes(b"TUBECRAFT-TEST\n" * 32768)
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(tmp_path)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/sample.mp4"
    server.shutdown()
    server.server_close()


def wait(qt, predicate, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qt.processEvents()
        if predicate():
            return
        threading.Event().wait(0.01)
    raise AssertionError("Timed out waiting for Qt worker")


def settings(tmp_path, **extra):
    return {**DEFAULTS, "folder": str(tmp_path / "output"),
            "metadata": False, "chapters": False, **extra}


def test_real_download_progress_history_and_retry(qt, tmp_path, media_server):
    store = Store(tmp_path / "state.db")
    queue = Queue(store)
    progress = []
    logs = []
    queue.progress.connect(lambda ident, p: progress.append(p))
    queue.log.connect(logs.append)
    ident = queue.add(media_server, settings(tmp_path))
    queue.pump()
    wait(qt, lambda: not queue.active)
    assert queue.jobs[ident]["state"] == "Completed", "\n".join(logs)
    assert progress and any(p.get("downloaded_bytes") for p in progress)
    assert len(store.history()) == 1
    assert Path(store.history()[0][1]).stat().st_size == len(b"TUBECRAFT-TEST\n") * 32768
    queue.retry(ident)
    wait(qt, lambda: not queue.active)
    assert queue.jobs[ident]["state"] == "Completed"
    assert len(store.history()) == 1
    queue.shutdown()


@pytest.mark.skipif(os.name != "posix", reason="POSIX group suspension")
def test_concurrency_pause_cancel(qt, tmp_path, media_server):
    store = Store(tmp_path / "state.db")
    queue = Queue(store, concurrency=2)
    first = queue.add(media_server, settings(tmp_path, rate="20K", template="one.%(ext)s"))
    second = queue.add(media_server, settings(tmp_path, rate="20K", template="two.%(ext)s"))
    third = queue.add(media_server, settings(tmp_path, rate="20K", template="three.%(ext)s"))
    seen = []
    queue.progress.connect(lambda ident, p: seen.append(ident))
    queue.pump()
    try:
        assert len(queue.active) == 2
        assert queue.jobs[third]["state"] == "Queued"
        wait(qt, lambda: first in seen and second in seen)
        queue.pause(first)
        assert queue.jobs[first]["state"] == "Paused"
        if os.sys.platform.startswith("linux"):
            status = Path(f"/proc/{queue.active[first].pid}/status")
            wait(qt, lambda: "\nState:\tT" in status.read_text())
        queue.pause(first)
        assert queue.jobs[first]["state"] == "Running"
        if os.sys.platform.startswith("linux"):
            wait(qt, lambda: "\nState:\tT" not in status.read_text())
        queue.cancel(first)
        wait(qt, lambda: queue.jobs[first]["state"] == "Cancelled")
        wait(qt, lambda: queue.jobs[third]["state"] == "Running")
        assert len(queue.active) == 2
    finally:
        queue.shutdown()
    assert not queue.active


def test_failed_job_can_retry(qt, tmp_path):
    store = Store(tmp_path / "state.db")
    queue = Queue(store)
    ident = queue.add("http://127.0.0.1:1/missing.mp4",
                      settings(tmp_path, extra="--retries 0 --socket-timeout 1"))
    queue.pump()
    wait(qt, lambda: not queue.active)
    assert queue.jobs[ident]["state"] == "Failed"
    queue.retry(ident)
    wait(qt, lambda: not queue.active)
    assert queue.jobs[ident]["state"] == "Failed"
    queue.shutdown()


def test_cancel_immediately_after_start(qt):
    worker = Worker(["--version"])
    output = []
    worker.line.connect(output.append)
    worker.start()
    worker.cancel()
    wait(qt, lambda: worker.finished)
    assert worker.process.exitCode() != 0, output
    assert not any(line == "2026.12.12" for line in output)
    worker.kill_timer.stop()


def test_cancel_before_start_never_spawns_worker(qt):
    worker = Worker(["--version"])
    codes = []
    worker.done.connect(codes.append)
    worker.cancel()
    worker.start()
    assert worker.finished and codes == [-1] and worker.pid is None


def test_invalid_protocol_objects_are_ignored(qt):
    from tubecraft.core import PROGRESS, FILE, ITEM
    worker = Worker([])
    events = []
    for event in (worker.progress, worker.completed, worker.item):
        event.connect(events.append)
    for prefix in (PROGRESS, FILE, ITEM):
        for value in ("null", "[]", '"text"', "3", "{not-json"):
            worker.handle(prefix + value)
    assert not events
    worker.handle(PROGRESS + '{"status":"downloading"}')
    assert events == [{"status": "downloading"}]


def test_invalid_saved_job_does_not_stall_queue(qt, tmp_path, media_server):
    store = Store(tmp_path / "state.db")
    bad = store.new_job(media_server, settings(tmp_path, extra='"unterminated'))
    good = store.new_job(media_server, settings(tmp_path))
    queue = Queue(store)
    logs = []
    queue.log.connect(logs.append)
    try:
        queue.pump()
        wait(qt, lambda: not queue.active)
        assert queue.jobs[bad]["state"] == "Failed"
        assert queue.jobs[good]["state"] == "Completed"
        assert any("Invalid saved job" in line for line in logs)
    finally:
        queue.shutdown()


def test_duplicate_jobs_do_not_share_partial_files(qt, tmp_path, media_server):
    store = Store(tmp_path / "state.db")
    queue = Queue(store, concurrency=2)
    first = queue.add(media_server, settings(tmp_path, rate="20K"))
    duplicate = queue.add(media_server, settings(tmp_path, rate="20K"))
    unrelated = queue.add(media_server, settings(tmp_path, rate="20K", template="different.%(ext)s"))
    try:
        queue.pump()
        assert queue.jobs[first]["state"] == "Running"
        assert queue.jobs[duplicate]["state"] == "Queued"
        assert queue.jobs[unrelated]["state"] == "Running"
        queue.cancel(first)
        wait(qt, lambda: queue.jobs[first]["state"] == "Cancelled")
        wait(qt, lambda: queue.jobs[duplicate]["state"] == "Running")
    finally:
        queue.shutdown()


def test_shutdown_while_process_is_starting(qt, tmp_path, media_server):
    store = Store(tmp_path / "state.db")
    queue = Queue(store)
    ident = queue.add(media_server, settings(tmp_path, rate="20K"))
    queue.pump()
    queue.shutdown()
    assert not queue.active
    assert queue.jobs[ident]["state"] == "Cancelled"


@pytest.mark.skipif(os.name != "posix", reason="POSIX group suspension")
def test_pause_then_cancel_during_startup(qt, tmp_path, media_server):
    queue = Queue(Store(tmp_path / "state.db"))
    ident = queue.add(media_server, settings(tmp_path, rate="20K"))
    queue.pump()
    queue.pause(ident)
    try:
        assert queue.jobs[ident]["state"] == "Paused"
        worker = queue.active[ident]
        wait(qt, lambda: worker.pid is not None)
        assert os.getsid(worker.pid) == worker.pid
        queue.cancel(ident)
        wait(qt, lambda: not queue.active)
        assert queue.jobs[ident]["state"] == "Cancelled"
    finally:
        queue.shutdown()


def test_worker_start_failure_reported_once(qt, monkeypatch):
    import tubecraft.engine as engine
    monkeypatch.setattr(engine, "worker_command", lambda: ["/missing/tubecraft-executable"])
    worker = Worker([])
    codes = []
    logs = []
    worker.done.connect(codes.append)
    worker.line.connect(logs.append)
    worker.start()
    wait(qt, lambda: worker.finished)
    assert codes == [-1] and logs


@pytest.mark.skipif(os.name != "posix", reason="POSIX process groups")
def test_cli_worker_as_foreground_process_group_leader():
    from tubecraft.core import worker_command
    result = subprocess.run([*worker_command(), "--version"], process_group=0,
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "2026.12.12"
