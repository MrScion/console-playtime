# Creates dist\ConsolePlaytime.exe and dist\ConsolePlaytime.zip (the .exe with empty keys and titles folders, ready to share)
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { python -m venv .venv; .venv\Scripts\python -m pip install -r requirements.txt pyinstaller }
.venv\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed --name ConsolePlaytime `
  --exclude-module tkinter --exclude-module numpy --exclude-module PIL --exclude-module lxml `
  --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick app.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
# The .zip is put together separately, with the READMEs only: never with the keys that may be in dist\keys
$z = 'build\zip\ConsolePlaytime'
if (Test-Path build\zip) { Remove-Item build\zip -Recurse -Force }
foreach ($c in 'keys', 'titles') {
  New-Item -ItemType Directory -Force "$z\$c", "dist\$c" | Out-Null
  Copy-Item "$c\README.txt" "$z\$c"; Copy-Item "$c\README.txt" "dist\$c"
}
Copy-Item dist\ConsolePlaytime.exe, LICENSE, README.md $z
Compress-Archive -Path $z -DestinationPath dist\ConsolePlaytime.zip -Force
