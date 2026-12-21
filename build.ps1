# Genera dist\TiempoConsolas.exe y dist\TiempoConsolas.zip (el .exe con las carpetas keys y titles vacías, listo para compartir)
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt pyinstaller }
.venv\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed --name TiempoConsolas `
  --exclude-module tkinter --exclude-module numpy --exclude-module PIL --exclude-module lxml `
  --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick app.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
# El .zip se monta aparte, solo con los README: nunca con las claves que haya en dist\keys
$z = 'build\zip\TiempoConsolas'
if (Test-Path build\zip) { Remove-Item build\zip -Recurse -Force }
foreach ($c in 'keys', 'titles') {
  New-Item -ItemType Directory -Force "$z\$c", "dist\$c" | Out-Null
  Copy-Item "$c\README.txt" "$z\$c"; Copy-Item "$c\README.txt" "dist\$c"
}
Copy-Item dist\TiempoConsolas.exe, LICENSE, README.md, README.es.md $z
Compress-Archive -Path $z -DestinationPath dist\TiempoConsolas.zip -Force
