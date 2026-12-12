@echo off
rem Ventana de configuración: qué ventana o monitor mira el bot. Guarda en config.json.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m ui.hud_app
