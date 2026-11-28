# Builds dist\InstinctSetup.exe  (run from this folder:  powershell -ExecutionPolicy Bypass -File build.ps1)
param(
    [string]$Models = "$PSScriptRoot\..\instinct-voice\instinct-voice\models",
    [switch]$SkipDeps
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$root = $PSScriptRoot
$work = Join-Path $root "build"

if (-not $SkipDeps) { python -m pip install -q -r requirements.txt }
python tools\make_icon.py

if (-not (Test-Path (Join-Path $Models "vosk-model-small-en-us-0.15"))) {
    Write-Host "Speech model not found in $Models - the app will download it on first run." -ForegroundColor Yellow
    $Models = $null
}

Write-Host "== Building Instinct.exe" -ForegroundColor Cyan
$pyArgs = @(
    "--noconfirm", "--clean", "--windowed", "--name", "Instinct",
    "--icon", "$root\app\assets\icon.ico",
    "--distpath", "$work\dist", "--workpath", "$work\work", "--specpath", "$work",
    "--paths", "$root\app",
    "--add-data", "$root\app\ui;ui",
    "--add-data", "$root\app\assets;assets",
    "--collect-all", "vosk",
    "--collect-data", "imageio_ffmpeg",
    "--collect-all", "webview",
    "--collect-binaries", "sounddevice",
    "--hidden-import", "pystray._win32",
    "--hidden-import", "clr",
    "--hidden-import", "cryptg",
    "--collect-all", "edge_tts",
    "--collect-submodules", "python_socks",
    "--collect-data", "certifi",
    "--version-file", "$root\installer\version.txt",
    "$root\app\main.py"
)
if ($Models) { $pyArgs = @("--add-data", "$((Resolve-Path $Models).Path);models") + $pyArgs }
python -m PyInstaller @pyArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (app) failed" }

Write-Host "== Packing payload" -ForegroundColor Cyan
New-Item -ItemType Directory -Force "$work\payload" | Out-Null
python -c "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', sys.argv[2])" "$work\payload\app" "$work\dist\Instinct"

Write-Host "== Building InstinctSetup.exe" -ForegroundColor Cyan
python -m PyInstaller --noconfirm --onefile --windowed --name InstinctSetup `
    --icon "$root\app\assets\icon.ico" `
    --distpath "$root\dist" --workpath "$work\work-setup" --specpath "$work" `
    --paths "$root\app" `
    --add-data "$work\payload\app.zip;." `
    --add-data "$root\app\assets\icon.ico;." `
    --splash "$root\app\assets\splash.png" `
    --version-file "$root\installer\version.txt" `
    "$root\installer\setup.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller (setup) failed" }

$setup = Get-Item "$root\dist\InstinctSetup.exe"
Write-Host ("== Done: {0}  ({1:N1} MB)" -f $setup.FullName, ($setup.Length / 1MB)) -ForegroundColor Green
