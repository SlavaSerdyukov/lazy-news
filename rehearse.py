"""Start the disposable, explicitly fictional reader for a local walkthrough."""
import subprocess
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    import prerequisites
    prerequisites.reader()

from test_reader import fixture


if __name__ == "__main__":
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
                                      "--rehearsal-db", path]))
        except KeyboardInterrupt:
            pass
