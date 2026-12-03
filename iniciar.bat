@echo off
rem Abre el HUD y el automatizador como administrador.
rem (keyboard necesita permisos de administrador para mandarle teclas al juego)

net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo No encuentro .venv. Crealo con:
    echo   python -m venv .venv
    echo   .venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

rem cmd /k deja la consola abierta si algo falla, para ver el error.
start "Auto M2 - HUD" cmd /k ".venv\Scripts\python.exe -m ui.hud_app"
start "Auto M2 - Automatizador" cmd /k ".venv\Scripts\python.exe -m auto_m2.automatizador"
