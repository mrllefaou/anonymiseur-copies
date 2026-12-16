@echo off
rem Lance l'anonymiseur depuis le code source.
rem Au premier lancement, installe les bibliotheques dans un dossier .venv (quelques minutes).
setlocal
cd /d "%~dp0"

rem Un .venv incomplet (installation interrompue) est refait.
if exist ".venv" if not exist ".venv\Scripts\pythonw.exe" (
  echo Installation precedente incomplete : nouvel essai...
  rmdir /s /q ".venv"
)

if not exist ".venv\Scripts\pythonw.exe" (
  set "PY="
  py -3 --version >nul 2>&1 && set "PY=py -3"
  if not defined PY (
    python --version >nul 2>&1 && set "PY=python"
  )
  if not defined PY goto :pas_de_python
  echo Premier lancement : installation des bibliotheques, patientez quelques minutes...
  %PY% -m venv .venv || goto :echec
  ".venv\Scripts\python.exe" -m pip install --upgrade pip || goto :echec
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :echec
)

start "" ".venv\Scripts\pythonw.exe" lancer.py
exit /b 0

:pas_de_python
echo.
echo Python n'est pas installe sur cet ordinateur.
echo Installez-le depuis https://www.python.org/downloads/ en cochant
echo "Add python.exe to PATH", puis relancez ce fichier.
echo Ou utilisez plutot la version .exe, qui n'a pas besoin de Python.
echo.
pause
exit /b 1

:echec
echo.
echo L'installation a echoue. Le message ci-dessus indique pourquoi.
if exist ".venv" rmdir /s /q ".venv"
echo.
pause
exit /b 1
