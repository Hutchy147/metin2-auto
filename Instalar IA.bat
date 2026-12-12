@echo off
rem Instala la IA de la 3060 en su propio Python (.venv-ia, 3.12): PyTorch con CUDA y ultralytics.
rem El bot sigue en .venv (Python 3.14) y no necesita PyTorch: le habla a la IA por 127.0.0.1.
cd /d "%~dp0"
py -3.12 -V >nul 2>&1
if errorlevel 1 (
    echo Falta Python 3.12. Instalalo con:  winget install Python.Python.3.12
    pause
    exit /b 1
)
if not exist ".venv-ia\Scripts\python.exe" py -3.12 -m venv .venv-ia
".venv-ia\Scripts\python.exe" -m pip install --upgrade pip
".venv-ia\Scripts\pip.exe" install torch torchvision --index-url https://download.pytorch.org/whl/cu128
".venv-ia\Scripts\pip.exe" install -r requirements-detector.txt
".venv-ia\Scripts\python.exe" -c "import torch;print('CUDA:', torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else '')"
echo.
echo Juez: instala Ollama (winget install Ollama.Ollama) y despues:  ollama pull qwen2.5vl:3b
pause
