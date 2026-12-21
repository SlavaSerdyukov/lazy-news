"""Check local capabilities without fetching packages or opening the pilot database."""
import os
import platform
import sqlite3
import sys
from contextlib import closing
from importlib.metadata import PackageNotFoundError, version


def require(name, expected, lock):
    try:
        if version(name) == expected:
            return
    except PackageNotFoundError:
        pass
    raise SystemExit(f"Install {name}=={expected} using the pinned {lock} file.")


def runtime():
    if os.name != "posix" or sys.version_info < (3, 12):
        raise SystemExit("Use macOS or Linux with Python 3.12 or newer.")
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            if sqlite3.sqlite_version_info < (3, 38, 0) or db.execute(
                    "SELECT json_extract('[1]', '$[0]')").fetchone() != (1,):
                raise ValueError()
    except (sqlite3.Error, ValueError):
        raise SystemExit("Use Python linked to SQLite 3.38+ with JSON support.") from None


def reader():
    runtime()
    require("waitress", "3.0.2", "requirements.txt")


def jpeg():
    if (sys.platform != "linux" or platform.machine() != "x86_64"
            or sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 12)
            or not hasattr(os, "memfd_create")):
        raise SystemExit("JPEG approval requires Linux x86-64 CPython 3.12 with memfd support.")
    import ctypes
    try:
        ctypes.CDLL("libseccomp.so.2")
    except OSError:
        raise SystemExit("Install libseccomp.so.2 on the Linux editor host.") from None
    require("simplejpeg", "1.10.1", "requirements-jpeg.txt")
    require("numpy", "2.5.5", "requirements-jpeg.txt")


if __name__ == "__main__":
    reader()
    if sys.argv[1:] == ["--jpeg"]:
        jpeg()
    elif sys.argv[1:]:
        raise SystemExit("Usage: python -m lazy_news.prerequisites [--jpeg]")
    print("Prerequisites found")
