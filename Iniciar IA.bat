@echo off
rem Arranca la IA de la 3060: el servidor de visión (detector YOLO en la placa) para las dos cuentas.
rem El juez (Ollama) corre aparte como servicio de Ollama. Dejá esta ventana abierta mientras juega el bot.
cd /d "%~dp0"
if not exist ".venv-ia\Scripts\python.exe" (
    echo Falta .venv-ia: corre primero «Instalar IA.bat».
    pause
    exit /b 1
)
".venv-ia\Scripts\python.exe" -m ia.servidor_vision
pause
