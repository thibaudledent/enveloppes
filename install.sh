#!/bin/sh
# Installe les dépendances dans .venv
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/pip install --quiet -r requirements.txt
echo "Installé. Essayez : .venv/bin/python enveloppes.py --test"
