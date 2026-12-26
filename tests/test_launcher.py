"""Exercise the portable shell launcher without package downloads."""
from contextlib import contextmanager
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

from lazy_news import intake, operations
from tests.test_operations import prepare
from tools import rehearse



class Launcher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        checkout = Path(__file__).resolve().parents[1]
        shutil.copy(checkout / "reader.sh", self.root)
        for package in ("lazy_news", "tests", "tools"):
            (self.root / package).symlink_to(checkout / package, target_is_directory=True)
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
        with patch("lazy_news.intake.now", return_value=tomorrow), self.assertRaises(ValueError):
            rehearse.yesterday_edition(path)
        with intake.database(path) as db:
            intake.decide(db, 1, "withdraw")
        with self.assertRaises(ValueError):
            rehearse.yesterday_edition(path)

    def launcher(self):
        bin_dir = self.root / ".reader/bin"
        bin_dir.mkdir(parents=True)
        py = bin_dir / "python"
        py.write_text('#!/bin/sh\nexec "$REAL" "$@"\n')
        py.chmod(0o700)
        return dict(cwd=self.root, env=dict(os.environ, REAL=sys.executable))

    def test_ports(self):
        options = self.launcher()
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
        with self.running(cmd + ["0"], options) as base:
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

    def test_pilot_port(self):
        options = self.launcher()
        path = self.root / "signed fixture.sqlite3"
        cmd = ["/bin/sh", "reader.sh", "pilot"]

        def refuse(*args):
            result = subprocess.run([*cmd, *args], timeout=8, capture_output=True, **options)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(b"http://", result.stdout + result.stderr)
            return result.stderr

        refuse(path, "--port", "0")
        self.assertFalse(path.exists())
        invalid = self.root / "invalid.sqlite3"
        invalid.write_bytes(b"not a database")
        invalid.chmod(0o600)
        self.assertIn(b"Pilot unavailable", refuse(invalid, "--port", "0"))
        row, _ = prepare(path)
        self.assertIn(b"Pilot unavailable", refuse(path))
        self.assertIn(b"Pilot unavailable", refuse(path, "--port", "0"))
        with intake.database(path, readonly=True) as db:
            token = operations.candidate(db, *intake.preview(db, include_ids=True), full=True)
        operations.signoff(path, token)
        for args in ((), (path.name, "--port", "0"), (path, "--port"), (path, "--port=0"),
                     (path, "--host", "0"), (path, "--port", "0", "--rehearsal-db", path)):
            self.assertIn(b"Usage:", refuse(*args))
        for bad in ("", "-1", "+1", "1_2", "65536", "localhost:80", "1 2"):
            self.assertIn(b"Usage:", refuse(path, "--port", bad))
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", 0))
            busy.listen()
            message = refuse(path, "--port", str(busy.getsockname()[1]))
            self.assertIn(b"busy", message)
            self.assertIn(b"--port 0", message)
            self.assertNotIn(b"rehearse", message)
        before = path.read_bytes()
        with self.running([*cmd, path, "--port", "0"], options) as base:
            with urlopen(base + "api/pilot", timeout=4) as response:
                self.assertEqual(json.load(response)["cards"][0]["source"], row["url"])
        self.assertEqual(before, path.read_bytes())
        with intake.database(path) as db:
            intake.decide(db, 1, "revoke")
        self.assertIn(b"Pilot unavailable", refuse(path, "--port", "0"))

    @contextmanager
    def running(self, cmd, options):
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, start_new_session=True,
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
                yield base
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGINT)
                    process.wait(timeout=5)
