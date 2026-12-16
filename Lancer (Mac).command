#!/bin/bash
# Lance l'anonymiseur depuis le code source. La première fois, installe ce qu'il faut dans un dossier .venv.
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi
.venv/bin/python lancer.py
