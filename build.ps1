# Build dist\TurboDL.exe (single file, no Python needed on the target PC).
#   powershell -ExecutionPolicy Bypass -File build.ps1 [-dist <output folder>]
# Re-run it whenever you want a newer yt-dlp inside the exe (it upgrades yt-dlp first).
param([string]$dist = "dist")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Run setup.ps1 first." }

& $py -m pip install -q --upgrade pyinstaller "yt-dlp[default]"
& $py tools\make_icons.py

# Qt modules the app doesn't use (keeps the exe much smaller)
$excludes = @(
  "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel",
  "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.Qt3DCore", "PySide6.QtCharts",
  "PySide6.QtDataVisualization", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtPdf",
  "PySide6.QtPdfWidgets", "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtSensors",
  "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
  "PySide6.QtGraphs", "PySide6.QtSpatialAudio", "PySide6.QtRemoteObjects", "PySide6.QtScxml",
  "tkinter", "unittest", "pydoc"
) | ForEach-Object { "--exclude-module"; $_ }

& $py -m PyInstaller --noconfirm --clean --onefile --windowed --distpath $dist `
  --name TurboDL `
  --icon assets\icon.ico `
  --add-data "assets;assets" `
  --collect-data yt_dlp_ejs `
  --collect-submodules yt_dlp_ejs `
  @excludes `
  TurboDL.pyw
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# ship the browser extension next to the exe so dist\ can be copied as-is
Remove-Item $dist\extension -Recurse -ErrorAction SilentlyContinue
Copy-Item extension $dist\extension -Recurse

Write-Host ""
Write-Host ("Built: " + (Resolve-Path $dist\TurboDL.exe) + "  (" + [math]::Round((Get-Item $dist\TurboDL.exe).Length / 1MB) + " MB)") -ForegroundColor Green

