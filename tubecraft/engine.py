import json
import os
from pathlib import Path
import signal

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from tubecraft.core import FILE, ITEM, PROGRESS, checked_settings, validate_job, worker_command


class Worker(QObject):
    line = Signal(str)
    progress = Signal(dict)
    item = Signal(dict)
    completed = Signal(dict)
    done = Signal(int)

    def __init__(self, args, parent=None):
        super().__init__(parent)
        self.args = args
        self.buffer = ""
        self.finished = False
        self.cancelled = False
        self.pause_requested = False
        self.process = QProcess(self)
        if os.name == "posix":
            # Establish the process group before exec, not later in Python:
            # pause/cancel must also work during interpreter startup.
            self.process.setUnixProcessParameters(QProcess.UnixProcessFlag.CreateNewSession)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.started.connect(self.started)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.finished.connect(self.finish)
        self.process.errorOccurred.connect(self.error)
        self.kill_timer = QTimer(self)
        self.kill_timer.setSingleShot(True)
        self.kill_timer.timeout.connect(self.kill)
        self.pid = None
        self.windows_job = None

    def start(self):
        if self.cancelled:
            self.finish(-1)
            return
        cmd = worker_command() + self.args
        self.process.start(cmd[0], cmd[1:])

    def started(self):
        self.pid = int(self.process.processId())
        if os.name == "nt":
            from tubecraft.windows_process import Job
            try:
                self.windows_job = Job(self.pid)
            except OSError as exc:
                self.line.emit(f"Cannot attach Windows process group: {exc}")
        if self.cancelled:
            self.terminate()
        elif self.pause_requested and os.name == "posix":
            self.group_signal(signal.SIGSTOP)

    def read(self):
        # QProcess may split UTF-8 characters across reads.
        if not hasattr(self, "decoder"):
            import codecs
            self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.buffer += self.decoder.decode(bytes(self.process.readAllStandardOutput()))
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            self.handle(line.rstrip("\r"))

    def handle(self, line):
        self.line.emit(line)
        for prefix, event in ((PROGRESS, self.progress), (FILE, self.completed), (ITEM, self.item)):
            if line.startswith(prefix):
                try:
                    data = json.loads(line[len(prefix):])
                    if isinstance(data, dict):
                        event.emit(data)
                except (ValueError, TypeError):
                    pass
                break

    def finish(self, code, _status=None):
        if self.finished:
            return
        self.read()
        if hasattr(self, "decoder"):
            self.buffer += self.decoder.decode(b"", final=True)
        if self.buffer:
            self.handle(self.buffer)
            self.buffer = ""
        self.finished = True
        if self.windows_job and not self.cancelled:
            self.windows_job.close()
        # Keep the kill timer armed after cancellation: child postprocessors
        # might outlive the worker. kill() always targets the original group.
        self.done.emit(-1 if _status == QProcess.ExitStatus.CrashExit and code == 0 else code)

    def error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.line.emit(self.process.errorString())
            self.finish(-1)

    def group_signal(self, sig):
        if self.pid:
            try:
                os.killpg(self.pid, sig)
                return True
            except ProcessLookupError:
                return False
            except PermissionError:
                self.line.emit("Cannot signal worker process group: permission denied.")
        return False

    def pause(self):
        if os.name != "posix" or self.finished or self.cancelled:
            return False
        self.pause_requested = True
        return self.pid is None or self.group_signal(signal.SIGSTOP)

    def resume(self):
        self.pause_requested = False
        if os.name != "posix":
            return False
        return self.pid is None or self.group_signal(signal.SIGCONT)

    def cancel(self):
        if self.cancelled or self.finished:
            return
        self.cancelled = True
        self.pause_requested = False
        if self.pid:
            self.terminate()

    def terminate(self):
        if os.name == "posix":
            self.resume()
            self.group_signal(signal.SIGTERM)
        else:
            self.kill()
        self.kill_timer.start(2500)

    def kill(self):
        if os.name == "posix":
            self.group_signal(signal.SIGKILL)
        else:
            if self.windows_job:
                try:
                    self.windows_job.terminate()
                except OSError as exc:
                    self.line.emit(f"Cannot stop Windows process group: {exc}")
                finally:
                    self.windows_job.close()
            if not self.finished:
                self.process.kill()

    def shutdown(self):
        if not self.finished:
            self.cancel()
            if self.process.state() == QProcess.ProcessState.Starting:
                self.process.waitForStarted(3000)
            self.kill()
            self.process.waitForFinished(3000)
            if not self.finished and self.process.state() == QProcess.ProcessState.NotRunning:
                self.finish(-1)
        elif self.cancelled and self.kill_timer.isActive():
            # A cancelled worker's children may outlive their parent.
            self.kill()
        self.kill_timer.stop()


class Queue(QObject):
    changed = Signal(str, str)
    log = Signal(str)
    progress = Signal(str, dict)
    item = Signal(str, dict)
    history_changed = Signal()
    file_saved = Signal(str, dict)
    lyrics_status = Signal(str, str)

    def __init__(self, store, concurrency=2, parent=None):
        super().__init__(parent)
        self.store = store
        self.concurrency = concurrency
        self.jobs = {j["id"]: j for j in store.jobs()}
        self.active = {}
        self.workers = []  # Keep cancelled workers until escalation timers expire.
        self.closing = False
        self.errors = {}
        self.lyrics_results = {}
        from tubecraft.lyrics_service import LyricsService
        self.lyrics = LyricsService(self)
        self.lyrics.status.connect(self.lyric_status)
        self.reaper = QTimer(self)
        self.reaper.setInterval(3000)
        self.reaper.timeout.connect(self.reap)
        self.reaper.start()

    def set_state(self, ident, state):
        self.jobs[ident]["state"] = state
        self.store.state(ident, state)
        self.changed.emit(ident, state)

    def add(self, url, options):
        options = checked_settings(options)
        validate_job(options, url)  # Validate before saving.
        options["folder"] = str(Path(options["folder"]).expanduser().resolve())
        if options["ffmpeg"]:
            options["ffmpeg"] = str(Path(options["ffmpeg"]).expanduser().resolve())
        ident = self.store.new_job(url, options)
        self.jobs[ident] = {"id": ident, "url": url, "options": dict(options), "state": "Queued"}
        return ident

    def pump(self):
        if self.closing:
            return
        for ident, job in list(self.jobs.items()):
            if len(self.active) >= self.concurrency:
                break
            if job["state"] != "Queued":
                continue
            try:
                args = validate_job(job["options"], job["url"])
                # Identical requests must not write the same .part file concurrently.
                # A literal filename also collides even when URLs differ.
                if any(self.outputs_overlap(job, self.jobs[other]) for other in self.active):
                    continue
            except (ValueError, KeyError, TypeError, OSError) as exc:
                self.log.emit(f"[{ident[:6]}] Invalid saved job: {exc}")
                self.set_state(ident, "Failed")
                continue
            if job["options"].get("_track"):
                metadata = dict(job["options"]["_track"])
                metadata["_position"] = job["options"].get("_track_index")
                metadata["_count"] = job["options"].get("_track_count")
                args = ["--track-job", json.dumps(metadata)] + args
            elif job["options"].get("profile", "").startswith("Audio only"):
                args = ["--music-job"] + args
            w = Worker(args, self)
            self.active[ident] = w
            self.workers.append(w)
            w.line.connect(lambda line, i=ident: self.log.emit(f"[{i[:6]}] {line}"))
            w.line.connect(lambda line, i=ident: self.record_error(i, line))
            w.progress.connect(lambda p, i=ident: self.progress.emit(i, p))
            w.item.connect(lambda p, i=ident: self.item.emit(i, p))
            w.completed.connect(lambda d, i=ident: self.file_done(i, d))
            w.done.connect(lambda code, i=ident: self.finished(i, code))
            self.set_state(ident, "Running")
            w.start()

    def file_done(self, ident, data):
        if self.store.completed_file(ident, data, self.jobs[ident]["url"]):
            self.history_changed.emit()
            self.file_saved.emit(ident, data)
            options = self.jobs[ident]["options"]
            if options.get("include_lyrics") and options.get("profile", "").startswith("Audio only"):
                metadata = dict(data)
                if options.get("_track"):
                    t = options["_track"]
                    metadata.update(
                        track=t["title"] if t["title"] != "Unavailable track" else data.get("track") or data.get("title"),
                        artist=t["artist"] if t["artist"] != "Unknown artist" else data.get("artist") or data.get("uploader"),
                        album=t.get("album") or data.get("album") or "",
                        duration=t.get("duration") or data.get("duration") or 0)
                self.lyrics.add(ident, data["filepath"], metadata)

    def record_error(self, ident, line):
        if "ERROR:" in line:
            self.errors[ident] = line.split("ERROR:", 1)[1].strip()

    def lyric_status(self, ident, text):
        self.lyrics_results[ident] = text
        self.lyrics_status.emit(ident, text)
        self.log.emit(f"[{ident[:6]}] {text}")

    @staticmethod
    def outputs_overlap(first, second):
        from tubecraft.core import DEFAULTS
        a = {**DEFAULTS, **first["options"]}
        b = {**DEFAULTS, **second["options"]}
        if (Path(a["folder"]).expanduser().resolve() != Path(b["folder"]).expanduser().resolve()
                or a["template"] != b["template"]):
            return False
        return first["url"] == second["url"] or "%(" not in a["template"]

    def finished(self, ident, code):
        w = self.active.pop(ident, None)
        if not w:
            return
        self.set_state(ident, "Cancelled" if w.cancelled else "Completed" if code == 0 else "Failed")
        self.pump()

    def reap(self):
        for w in list(self.workers):
            if w.finished and not w.kill_timer.isActive():
                self.workers.remove(w)
                w.deleteLater()

    def pause(self, ident):
        if ident not in self.active:
            return
        if self.jobs[ident]["state"] == "Paused":
            if self.active[ident].resume():
                self.set_state(ident, "Running")
        elif self.jobs[ident]["state"] == "Running":
            if self.active[ident].pause():
                self.set_state(ident, "Paused")

    def cancel(self, ident):
        if ident in self.active:
            self.set_state(ident, "Cancelling")
            self.active[ident].cancel()
        elif self.jobs[ident]["state"] == "Queued":
            self.set_state(ident, "Cancelled")

    def retry(self, ident):
        if self.jobs[ident]["state"] not in ("Running", "Paused", "Queued", "Cancelling"):
            self.set_state(ident, "Queued")
            self.pump()

    def shutdown(self):
        self.closing = True
        self.reaper.stop()
        for ident in list(self.active):
            self.cancel(ident)
        for w in list(self.workers):
            w.shutdown()
        self.lyrics.tasks.shutdown()
