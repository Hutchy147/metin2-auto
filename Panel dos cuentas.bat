@echo off
rem Panel con botones para las dos cuentas (A = ventana izquierda, B = derecha). Pide administrador.
cd /d "%~dp0"
start "" .venv\Scripts\pythonw.exe -m ui.panel_dual
