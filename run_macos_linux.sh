#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install --upgrade pip
else
    source .venv/bin/activate
fi

if ! python build_tools/check_runtime.py >/dev/null 2>&1; then
    python -m pip install -e .
    python build_tools/check_runtime.py --repair-qt
fi

python -m travel_photo_mapper
