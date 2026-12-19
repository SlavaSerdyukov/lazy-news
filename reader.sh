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
    "${PYTHON:-python3}" -c 'import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)' || {
        echo 'Set PYTHON to a Python 3.12+ interpreter with venv.' >&2
        exit 1
    }
    "${PYTHON:-python3}" -m venv .reader
    "$py" -m pip install --disable-pip-version-check --only-binary=:all: --require-hashes -r requirements.txt
    "$py" -m pip check
fi
test -x "$py" || { echo 'Run sh reader.sh setup first.' >&2; exit 1; }
"$py" prerequisites.py
case "${1:-rehearse}" in
    setup) exit 0 ;;
    test) exec "$py" -m unittest -v test_app test_reader test_operations test_packet test_facts test_handoff ;;
    pilot) exec "$py" app.py --pilot-db "$2" ;;
    rehearse) exec "$py" rehearse.py ;;
esac
