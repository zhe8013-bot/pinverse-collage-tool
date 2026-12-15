#!/bin/sh
set -eu
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
if ! .venv/bin/python -c 'import tkinter, PIL, numpy, scipy'; then
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python app.py
