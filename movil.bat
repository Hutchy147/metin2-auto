@echo off
rem Panel para el celular (auto_m2/movil.py). Sin consola; la dirección con el código queda en control\movil_url.txt.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m auto_m2.movil
