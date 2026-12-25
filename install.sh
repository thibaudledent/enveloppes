#!/bin/sh
# Install the dependencies into .venv
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/pip install --quiet -r requirements.txt
echo "Installed. Try: .venv/bin/python enveloppes.py --test"
