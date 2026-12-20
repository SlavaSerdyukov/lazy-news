"""Start the disposable, explicitly fictional reader for a local walkthrough."""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    import prerequisites
    prerequisites.reader()

from test_reader import fixture


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--port", default="8080", help="Loopback port (0 chooses a free port)")
    port = parser.parse_args().port
    if not (port.isascii() and port.isdecimal() and len(port) <= 5 and int(port) <= 65535):
        parser.error("use a decimal port from 0 to 65535")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "fiction.sqlite3"
        # Only the built-in fiction can enter this disposable rehearsal.
        import assets
        import intake
        from test_assets import metadata, png
        row = fixture(path)
        with intake.database(path) as db:
            assets.approve(db, 1, metadata(row), png())
        print("Fictional rehearsal only", flush=True)
        try:
            sys.exit(subprocess.call([sys.executable, Path(__file__).with_name("app.py"),
                                      "--rehearsal-db", path, "--port", port]))
        except KeyboardInterrupt:
            pass
