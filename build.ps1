# Genera dist\TiempoConsolas.exe (un solo archivo, sin instalar nada)
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt pyinstaller }
.venv\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed --name TiempoConsolas `
  --exclude-module tkinter --exclude-module numpy --exclude-module PIL --exclude-module lxml `
  --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick app.py
