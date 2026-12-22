<#
.SYNOPSIS
    One-click build script for SmoothMirror-Setup-x64.msi (WiX v4/v5).
.DESCRIPTION
    1. Verifies WiX Toolset CLI (`wix`) and WixToolset.UI.wixext / WixToolset.Util.wixext.
    2. Stages scrcpy (official GitHub release) and Android Platform-Tools into installer/vendor/.
    3. Builds a self-contained --onedir SmoothMirror.exe (with Tkinter) via PyInstaller.
    4. Compiles dist/SmoothMirror-Setup-x64.msi.
#>
[CmdletBinding()]
param(
    [switch]$SkipDownloads
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VendorDir = Join-Path $PSScriptRoot "vendor"
$ScrcpyStage = Join-Path $VendorDir "scrcpy"
$PlatformToolsStage = Join-Path $VendorDir "platform-tools"
$DistDir = Join-Path $RepoRoot "dist"
$AppDistDir = Join-Path $RepoRoot "build\pyinstaller_dist\SmoothMirror"

Write-Host "=== SmoothMirror MSI Build Pipeline ===" -ForegroundColor Cyan

# 1. Check WiX Toolset v4/v5
$wixCmd = Get-Command wix -ErrorAction SilentlyContinue
if (-not $wixCmd) {
    Write-Error @"
WiX Toolset v4/v5 CLI ('wix') was not found on PATH.
Install it with:
  dotnet tool install --global wix
  wix extension add -g WixToolset.UI.wixext
  wix extension add -g WixToolset.Util.wixext
"@
}

# 2. Locate Python 3.10+
$pythonExe = $null
foreach ($candidate in @(
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python315\python.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe")
)) {
    if (Test-Path $candidate) { $pythonExe = $candidate; break }
}
if (-not $pythonExe) {
    $pyCmd = Get-Command py -ErrorAction SilentlyContinue
    if ($pyCmd) { $pythonExe = $pyCmd.Source }
}
if (-not $pythonExe) {
    Write-Error "Python 3.10+ not found. Please install Python 64-bit."
}
Write-Host "[OK] Python: $pythonExe"

# 3. Stage vendor/scrcpy
New-Item -ItemType Directory -Force -Path $ScrcpyStage | Out-Null
$localScrcpy = Join-Path $RepoRoot "scrcpy\scrcpy.exe"
if (-not (Test-Path (Join-Path $ScrcpyStage "scrcpy.exe"))) {
    if (Test-Path $localScrcpy) {
        Write-Host "[STAGE] Copying local scrcpy/ into installer/vendor/scrcpy/..."
        Copy-Item -Path (Join-Path $RepoRoot "scrcpy\*") -Destination $ScrcpyStage -Recurse -Force
    } elseif (-not $SkipDownloads) {
        Write-Host "[DOWNLOAD] Fetching latest official scrcpy Windows x64 from GitHub..."
        $release = Invoke-RestMethod -Uri "https://api.github.com/repos/Genymobile/scrcpy/releases/latest"
        $asset = $release.assets | Where-Object { $_.name -match "scrcpy-win64-.*\.zip$" } | Select-Object -First 1
        if (-not $asset) { Write-Error "Could not locate scrcpy-win64 zip in latest GitHub release." }
        $zipPath = Join-Path $VendorDir $asset.name
        Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zipPath
        $tmpExtract = Join-Path $VendorDir "_tmp_scrcpy"
        if (Test-Path $tmpExtract) { Remove-Item $tmpExtract -Recurse -Force }
        Expand-Archive -Path $zipPath -DestinationPath $tmpExtract -Force
        $inner = Get-ChildItem $tmpExtract -Directory | Select-Object -First 1
        Copy-Item -Path (Join-Path $inner.FullName "*") -Destination $ScrcpyStage -Recurse -Force
        Remove-Item $tmpExtract -Recurse -Force
    } else {
        Write-Error "scrcpy.exe not found in installer/vendor/scrcpy or ./scrcpy."
    }
}
Write-Host "[OK] Staged scrcpy: $ScrcpyStage"

# 4. Stage vendor/platform-tools (Optional MSI Feature)
New-Item -ItemType Directory -Force -Path $PlatformToolsStage | Out-Null
if (-not (Test-Path (Join-Path $PlatformToolsStage "fastboot.exe"))) {
    if (-not $SkipDownloads) {
        Write-Host "[DOWNLOAD] Fetching official Google Android Platform-Tools..."
        $ptZip = Join-Path $VendorDir "platform-tools-latest-windows.zip"
        Invoke-WebRequest -Uri "https://dl.google.com/android/repository/platform-tools-latest-windows.zip" -OutFile $ptZip
        $tmpPt = Join-Path $VendorDir "_tmp_pt"
        if (Test-Path $tmpPt) { Remove-Item $tmpPt -Recurse -Force }
        Expand-Archive -Path $ptZip -DestinationPath $tmpPt -Force
        Copy-Item -Path (Join-Path $tmpPt "platform-tools\*") -Destination $PlatformToolsStage -Recurse -Force
        Remove-Item $tmpPt -Recurse -Force
    }
}
Write-Host "[OK] Staged platform-tools: $PlatformToolsStage"

# 5. Build self-contained --onedir SmoothMirror.exe with PyInstaller
Write-Host "[BUILD] Packaging SmoothMirror.exe (--onedir with Tkinter)..."
& $pythonExe -m PyInstaller --version *> $null
if ($LASTEXITCODE -ne 0) {
    & $pythonExe -m pip install --upgrade pyinstaller
}

$pyiDist = Join-Path $RepoRoot "build\pyinstaller_dist"
$pyiWork = Join-Path $RepoRoot "build\pyinstaller_work"
& $pythonExe -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name SmoothMirror `
    --icon (Join-Path $RepoRoot "assets\smoothmirror.ico") `
    --distpath $pyiDist `
    --workpath $pyiWork `
    --specpath (Join-Path $RepoRoot "build") `
    (Join-Path $RepoRoot "smoothmirror_gui.py")

if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller build failed."
}

# 6. Compile SmoothMirror-Setup-x64.msi via WiX
New-Item -ItemType Directory -Force -Path $DistDir | Out-Null
$msiOut = Join-Path $DistDir "SmoothMirror-Setup-x64.msi"
Write-Host "[WIX] Compiling $msiOut..."

Push-Location $PSScriptRoot
try {
    wix build SmoothMirror.wxs `
        -ext WixToolset.UI.wixext `
        -ext WixToolset.Util.wixext `
        -d AppDistDir="$AppDistDir" `
        -d VendorDir="$VendorDir" `
        -o "$msiOut"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "wix build failed with exit code $LASTEXITCODE."
    }
} finally {
    Pop-Location
}

Write-Host "[SUCCESS] Built MSI installer: $msiOut" -ForegroundColor Green
