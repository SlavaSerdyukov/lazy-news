"""Exercise the portable shell launcher without package downloads."""
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import urlopen

import intake
import rehearse



class Launcher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for file in ("reader.sh", "prerequisites.py"):
            shutil.copy(file, self.root)
        (self.root / "dirname").symlink_to(shutil.which("dirname"))

    def test_discovery(self):
        env = dict(PATH=str(self.root), REAL=sys.executable)
        versioned = self.root / "python3.12"
        versioned.write_text("""#!/bin/sh
if [ "$1" = -c ]; then exec "$REAL" "$@"; fi
echo "$0 $*"
exit 42
""")
        versioned.chmod(0o700)

        def setup(**override):
            return subprocess.run(["/bin/sh", "reader.sh", "setup"], cwd=self.root,
                                  env=dict(env, **override), capture_output=True, text=True, timeout=10)

        for default in ("missing", "old"):
            if default == "old":
                old = self.root / "python3"
                old.write_text("#!/bin/sh\nexit 1\n")
                old.chmod(0o700)
            result = setup()
            self.assertEqual(result.returncode, 42, result.stderr)
            self.assertIn("python3.12 -m venv .reader", result.stdout)
        result = setup(PYTHON="python3")
        self.assertEqual(result.returncode, 1)
        self.assertIn("brew --prefix", result.stderr)
        override = self.root / "custom python"
        override.symlink_to(versioned)
        self.assertIn("custom python -m venv", setup(PYTHON=str(override)).stdout)

    def test_yesterday_is_a_current_fixture_selection(self):
        path = self.root / "prior.sqlite3"
        rehearse.make_yesterday(path)
        self.assertTrue(rehearse.yesterday_edition(path)["synthetic"])
        tomorrow = (intake.now() + timedelta(days=1)).replace(hour=0, minute=0, second=0)
        with patch("intake.now", return_value=tomorrow), self.assertRaises(ValueError):
            rehearse.yesterday_edition(path)
        with intake.database(path) as db:
            intake.decide(db, 1, "withdraw")
        with self.assertRaises(ValueError):
            rehearse.yesterday_edition(path)

    def test_ports(self):
        for path in Path(__file__).resolve().parent.iterdir():
            if path.suffix in {".html", ".css", ".js"} or path.name in {"app.py", "rehearse.py"}:
                (self.root / path.name).symlink_to(path)
        bin_dir = self.root / ".reader/bin"
        bin_dir.mkdir(parents=True)
        py = bin_dir / "python"
        py.write_text('#!/bin/sh\nexec "$REAL" "$@"\n')
        py.chmod(0o700)
        options = dict(cwd=self.root, env=dict(os.environ, REAL=sys.executable))
        cmd = ["/bin/sh", "reader.sh", "rehearse", "--port"]
        for bad in ("-1", "65536", "1_2", "localhost:80"):
            result = subprocess.run(cmd + [bad], timeout=10, capture_output=True, **options)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertNotIn(b"Fictional rehearsal", result.stdout)
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", 0))
            busy.listen()
            result = subprocess.run(cmd + [str(busy.getsockname()[1])], timeout=10,
                                    capture_output=True, **options)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"rehearse --port 0", result.stderr)
        with subprocess.Popen(cmd + ["0"], stdout=subprocess.PIPE, start_new_session=True,
                              **options) as process, selectors.DefaultSelector() as selector:
            try:
                selector.register(process.stdout, selectors.EVENT_READ)
                output = b""
                while not (match := re.search(rb"http://127[.]0[.]0[.]1:[1-9][0-9]*/", output)):
                    self.assertTrue(selector.select(10))
                    chunk = os.read(process.stdout.fileno(), 4096)
                    self.assertTrue(chunk, output)
                    output += chunk
                base = match.group().decode()
                with urlopen(base + "api/pilot", timeout=4) as response:
                    data = json.load(response)
                self.assertTrue(data["synthetic"])
                card, = data["cards"]
                self.assertTrue(card["ru"] and card["en"])
                with urlopen(base + "api/yesterday", timeout=4) as response:
                    prior = json.load(response)
                self.assertTrue(prior["synthetic"])
                earlier, = prior["cards"]
                self.assertEqual(date.fromisoformat(prior["date"]) + timedelta(days=1),
                                 date.fromisoformat(data["date"]))
                self.assertEqual(earlier["published"], prior["date"])
                self.assertNotIn("image", earlier)
                for key in ("ru", "en", "source"):
                    self.assertNotEqual(earlier[key], card[key])
                with urlopen(base + "media/" + card["image"]["id"], timeout=4) as response:
                    self.assertEqual(response.read(8), b"\x89PNG\r\n\x1a\n")
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGINT)
                    process.wait(timeout=5)
