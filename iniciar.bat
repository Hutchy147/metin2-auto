@echo off
rem Abre el bot como administrador (keyboard lo necesita para mandarle teclas al juego).
rem Sin consola: solo el panel chico «Auto M2» y el panel del celular. El registro queda en automatizador.log.
rem La configuración (qué ventana mira) se abre aparte con configuracion.bat.

net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo No encuentro .venv. Crealo con:
    echo   python -m venv .venv
    echo   .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

start "" ".venv\Scripts\pythonw.exe" -m auto_m2.automatizador
rem El panel del celular, con los mismos permisos: su botón «Iniciar bot» abre el bot como administrador. Si ya estaba abierto,
rem el segundo no puede usar el puerto y se cierra solo; el bot tampoco abre una segunda instancia.
start "" ".venv\Scripts\pythonw.exe" -m auto_m2.movil
