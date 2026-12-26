#!/bin/sh
# Local portable reader only. No editor packages or database migration.
set -eu
umask 077
CDPATH= cd "$(dirname "$0")"
pilot_usage() {
    echo 'Usage: sh reader.sh pilot /absolute/path/to/pilot.sqlite3 [--port PORT]' >&2
    echo 'Use a decimal port from 0 to 65535. Zero selects a free port.' >&2
    exit 2
}

case "${1:-rehearse}" in
    setup|test|rehearse) ;;
    pilot)
        case "${2:-}" in /*) ;; *) pilot_usage ;; esac
        if [ "$#" -eq 4 ] && [ "$3" = --port ]; then
            case "$4" in ''|*[!0123456789]*|??????*) pilot_usage ;; esac
            [ "$4" -le 65535 ] || pilot_usage
        elif [ "$#" -ne 2 ]; then
            pilot_usage
        fi ;;
    *) echo 'Use setup, test, rehearse or pilot.' >&2; exit 2 ;;
esac
py=.reader/bin/python
if [ "${1:-}" = setup ]; then
    compatible_python() {
        "$1" -c 'import ensurepip, venv; from lazy_news import prerequisites; prerequisites.runtime()' 2>/dev/null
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
"$py" -m lazy_news.prerequisites
case "${1:-rehearse}" in
    setup) exit 0 ;;
    test) exec "$py" -m unittest -v tests.test_app tests.test_reader tests.test_operations tests.test_packet tests.test_facts tests.test_handoff tests.test_launcher ;;
    pilot)
        if [ "$#" -eq 4 ]; then
            exec "$py" -m lazy_news.app --pilot-db "$2" --port "$4"
        fi
        exec "$py" -m lazy_news.app --pilot-db "$2" ;;
    rehearse)
        if [ "$#" -gt 0 ]; then shift; fi
        exec "$py" -m tools.rehearse "$@" ;;
esac
