@echo off
rem Reinicia solo el panel del celular (auto_m2/movil.py), para que tome cambios. El bot y el juego siguen como estaban.
rem Como administrador, igual que iniciar.bat: el panel abierto asi puede abrir el bot con los permisos que necesita.

net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

cd /d "%~dp0"
rem El panel es el que escucha en el puerto (8766, o movil.puerto de config.json).
powershell -NoProfile -Command "$p = 8766; try { $c = (Get-Content config.json -Raw -Encoding UTF8 | ConvertFrom-Json).movil.puerto; if ($c) { $p = [int]$c } } catch {}; Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | Where-Object { (Get-Process -Id $_).ProcessName -like 'python*' } | ForEach-Object { Stop-Process -Id $_ -Force }; Start-Sleep 1"
start "" ".venv\Scripts\pythonw.exe" -m auto_m2.movil
