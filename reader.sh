#!/bin/sh
# Local portable reader only. No editor packages or database migration.
set -eu
umask 077
cd "$(dirname "$0")"
case "${1:-rehearse}" in
    setup|test|rehearse) ;;
    pilot) test "$#" = 2 && test "${2#/}" != "$2" || {
        echo 'Usage: sh reader.sh pilot /absolute/path/to/pilot.sqlite3' >&2
        exit 2
    } ;;
    *) echo 'Use setup, test, rehearse or pilot.' >&2; exit 2 ;;
esac
py=.reader/bin/python
if [ "${1:-}" = setup ]; then
    compatible_python() {
        "$1" -c 'import ensurepip, venv, prerequisites; prerequisites.runtime()' 2>/dev/null
    }
    chosen=
    if [ "${PYTHON+x}" = x ]; then
        compatible_python "$PYTHON" && chosen=$PYTHON
    else
        for candidate in python3 python3.14 python3.13 python3.12 python3.15; do
            if compatible_python "$candidate"; then
                chosen=$candidate
                break
            fi
        done
    fi
    if [ -z "$chosen" ]; then
        echo 'Need Python 3.12+ with venv, ensurepip and SQLite 3.38+ with JSON. Check PYTHON or unset it for discovery.' >&2
        echo 'On macOS install Python from python.org, or for an existing Homebrew python@3.12 run:' >&2
        echo 'PYTHON="$(brew --prefix python@3.12)/bin/python3.12" sh reader.sh setup' >&2
        exit 1
    fi
    "$chosen" -m venv .reader
    "$py" -m pip install --disable-pip-version-check --only-binary=:all: --require-hashes -r requirements.txt
    "$py" -m pip check
fi
test -x "$py" || { echo 'Run sh reader.sh setup first.' >&2; exit 1; }
"$py" prerequisites.py
case "${1:-rehearse}" in
    setup) exit 0 ;;
    test) exec "$py" -m unittest -v test_app test_reader test_operations test_packet test_facts test_handoff test_launcher ;;
    pilot) exec "$py" app.py --pilot-db "$2" ;;
    rehearse)
        if [ "$#" -gt 0 ]; then shift; fi
        exec "$py" rehearse.py "$@" ;;
esac
