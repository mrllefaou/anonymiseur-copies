@echo off
rem Lance l'anonymiseur depuis le code source. La premiere fois, installe ce qu'il faut dans un dossier .venv.
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv || python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
)
start "" .venv\Scripts\pythonw lancer.py
