# TurboDL setup: creates the Python environment and installs ffmpeg.
# Run once:  powershell -ExecutionPolicy Bypass -File setup.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "== Python environment ==" -ForegroundColor Cyan
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

Write-Host "== ffmpeg (merges video+audio, converts to MP3) ==" -ForegroundColor Cyan
$ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $ff -and -not (Test-Path "bin\ffmpeg.exe")) {
    winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
} else {
    Write-Host "ffmpeg already installed."
}

Write-Host "== Node.js (needed by yt-dlp to solve YouTube's JS challenges) ==" -ForegroundColor Cyan
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    winget install --id OpenJS.NodeJS.LTS -e --accept-source-agreements --accept-package-agreements
} else {
    Write-Host "Node.js already installed."
}

Write-Host "== Icons ==" -ForegroundColor Cyan
.\.venv\Scripts\python.exe tools\make_icons.py

Write-Host ""
Write-Host "Done. Start the app with run.bat (or double-click TurboDL.pyw)." -ForegroundColor Green
Write-Host "Then load the browser extension: chrome://extensions -> Developer mode -> Load unpacked -> the 'extension' folder."
