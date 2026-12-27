"""The same frozen executable runs the GUI and isolated yt-dlp workers."""
import os
import sys


def main():
    # Windowed Windows executables have no attached standard streams.
    # Workers use a separate console-subsystem executable with piped output.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        # PyInstaller's loader has already loaded bundled libraries. External
        # programs (notably system ffmpeg) must not inherit that library path:
        # a newer host ffmpeg may require a newer libstdc++ than bundled Qt.
        original = os.environ.get("LD_LIBRARY_PATH_ORIG")
        if original is None:
            os.environ.pop("LD_LIBRARY_PATH", None)
        else:
            os.environ["LD_LIBRARY_PATH"] = original
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        # GUI workers already have a private session created by QProcess.
        # CLI callers keep their existing process group for normal Ctrl-C.
        if len(sys.argv) > 3 and sys.argv[2] == "--track-job":
            import json
            from tubecraft.track_worker import run
            try:
                run(json.loads(sys.argv[3]), sys.argv[4:])
            except Exception as exc:
                print(f"ERROR: {exc}", file=sys.stderr, flush=True)
                sys.exit(1)
        elif len(sys.argv) > 2 and sys.argv[2] == "--music-job":
            from tubecraft.track_worker import run_direct
            try:
                run_direct(sys.argv[3:])
            except Exception as exc:
                print(f"ERROR: {exc}", file=sys.stderr, flush=True)
                sys.exit(1)
        else:
            import yt_dlp
            yt_dlp.main(sys.argv[2:])
        return
    from tubecraft.app import run
    run()


if __name__ == "__main__":
    main()
