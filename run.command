#!/bin/zsh
# Double-click this file in Finder (or run ./run.command) to run Roblox Wrapped.
# Until the UI exists (step 4+), it imports your logs and looks up game names.

cd "$(dirname "$0")" || exit 1

if [ ! -x .venv/bin/python ]; then
  echo "Setting up the first time (this takes a minute)..."
  /usr/local/bin/python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt || {
    echo "Setup failed. See README / ask Claude for help."; read -k 1 "?Press any key to close..."; exit 1; }
fi

if [ -f main.py ]; then
  .venv/bin/python main.py
else
  .venv/bin/python -m wrapped.data.importer
  echo
  .venv/bin/python -m wrapped.data.roblox_api
fi

echo
read -k 1 "?Done. Press any key to close..."

