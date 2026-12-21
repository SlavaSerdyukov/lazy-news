"""Compatibility launcher for python3 app.py and existing pilot commands."""
from runpy import run_module


if __name__ == "__main__":
    run_module("lazy_news.app", run_name="__main__", alter_sys=True)
