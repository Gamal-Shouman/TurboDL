# Installs a standalone Android SDK (no Android Studio needed) for building TurboDL Android.
#   powershell -ExecutionPolicy Bypass -File android\tools\setup-sdk.ps1 [-SdkRoot D:\android-sdk]
# Running it means you accept the Android SDK License Agreement.
param([string]$SdkRoot = "D:\android-sdk")
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

# Some Windows builds break Java's internal sockets under a long TEMP path; give it a short one.
New-Item -ItemType Directory -Force "$env:SystemDrive\tmp" | Out-Null
$env:JAVA_TOOL_OPTIONS = "-Djdk.net.unixdomain.tmpdir=$env:SystemDrive/tmp"

New-Item -ItemType Directory -Force "$SdkRoot\cmdline-tools" | Out-Null
$tools = "$SdkRoot\cmdline-tools\latest"
if (-not (Test-Path "$tools\bin\android.exe")) {
    $zip = "$SdkRoot\cmdline-tools.zip"
    Write-Host "Downloading Android command-line tools..."
    Invoke-WebRequest "https://dl.google.com/android/repository/commandlinetools-win-17093898_latest.zip" -OutFile $zip
    Expand-Archive $zip "$SdkRoot\cmdline-tools\tmp" -Force
    Move-Item "$SdkRoot\cmdline-tools\tmp\cmdline-tools" $tools
    Remove-Item "$SdkRoot\cmdline-tools\tmp", $zip -Recurse -Force
}

Write-Host "Installing platform + build tools..."
& "$tools\bin\android.exe" --sdk=$SdkRoot sdk install "platforms;android-36" "build-tools;36.0.0" "platform-tools"

# tell Gradle where the SDK is
$props = Join-Path $PSScriptRoot "..\local.properties"
"sdk.dir=" + ($SdkRoot -replace '\\', '/' -replace ':', '\:') | Set-Content $props -Encoding ascii
Write-Host "SDK ready at $SdkRoot"
