#!/bin/sh
# Starts the MusicRanked server on macOS and Linux. The first run sets up a local virtual environment.
cd "$(dirname "$0")" || exit 1

if [ ! -x .venv/bin/python ]; then
    echo "Creating virtual environment..."
    if ! python3 -m venv .venv; then
        rm -rf .venv   # a half-made environment would be reused next time
        echo "Could not create it. Install Python 3.9+ (on Debian/Ubuntu also: sudo apt install python3-venv)." >&2
        exit 1
    fi
fi

if ! .venv/bin/python -c "import flask, requests" >/dev/null 2>&1; then
    echo "Installing dependencies..."
    .venv/bin/python -m pip install -r requirements.txt || exit 1
fi

echo "Starting MusicRanked at http://127.0.0.1:5000  (press Ctrl+C to stop)"
exec .venv/bin/python app.py
