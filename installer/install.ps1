# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
# install.ps1: installs True 3D for the current user. No administrator rights. Asks before every download.
#   -Source <folder with tools\ and True3D.bat>   -Dest <install folder, default %LOCALAPPDATA%\True3D>   -Yes (answer yes to everything)   -NoTorch (skip PyTorch, for testing)
param([string]$Source = (Split-Path -Parent $PSScriptRoot), [string]$Dest = (Join-Path $env:LOCALAPPDATA 'True3D'), [switch]$Yes, [switch]$NoTorch, [switch]$NoShortcuts)
$ErrorActionPreference = 'Continue'     # every step checks its own exit code; with 'Stop', Windows PowerShell 5 treats any line a program writes to its error stream as a crash (found by the first test install)
function Say($t, $c = 'Gray') { Write-Host $t -ForegroundColor $c }
function Ask($q) { if ($Yes) { return $true }; return ((Read-Host "$q [Y/n]") -notmatch '^[nN]') }
function Stop-Install($t) { Say ''; Say $t 'Red'; Say 'Nothing else was changed. Press Enter to close.'; if (-not $Yes) { [void](Read-Host) }; exit 1 }

Say ''; Say '  TRUE 3D  setup' 'Cyan'; Say '  a 3D object built from pictures, not triangles'; Say ''
Say "  It will be installed for you only, in:  $Dest"
Say '  It needs: Windows 10 or 11, an NVIDIA graphics card, Python 3.10 to 3.13, Blender, FFmpeg.'
Say '  The biggest download is PyTorch (about 2.5 GB). You are asked before each download.'; Say ''
if (-not (Ask 'Install True 3D now?')) { exit 0 }

# 1. the graphics card
$gpu = $null; try { $gpu = (& nvidia-smi --query-gpu=name --format=csv,noheader 2>$null | Select-Object -First 1) } catch {}
if ($gpu) { Say "  graphics card: $gpu" 'Green' } else { Say '  No NVIDIA card was found (nvidia-smi did not answer). True 3D draws on the graphics card and will be very slow or fail without one.' 'Yellow'; if (-not (Ask 'Go on anyway?')) { exit 0 } }

# 2. Python 3.10 to 3.13
function Find-Python {
    foreach ($v in '3.12', '3.11', '3.13', '3.10') {
        try { $p = (& py "-$v" -c 'import sys; print(sys.executable)' 2>$null); if ($LASTEXITCODE -eq 0 -and $p) { return $p.Trim() } } catch {}
    }
    try { $p = (& python -c 'import sys; print(sys.executable if (3,10) <= sys.version_info[:2] <= (3,13) else "")' 2>$null); if ($LASTEXITCODE -eq 0 -and $p) { return $p.Trim() } } catch {}
    return $null
}
$py = Find-Python
if (-not $py) {
    Say '  Python 3.10 to 3.13 was not found.' 'Yellow'
    if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask 'Download and install Python 3.12 from python.org with winget (about 30 MB)?')) {
        & winget install --id Python.Python.3.12 -e --scope user --accept-package-agreements --accept-source-agreements
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine'); $py = Find-Python
    }
    if (-not $py) { Stop-Install 'Python is needed. Install Python 3.12 from https://www.python.org/downloads/ (tick "Add python.exe to PATH") and run this setup again.' }
}
Say "  Python: $py" 'Green'

# 3. the app's files
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
foreach ($d in 'tools', 'docs', 'engines') { if (Test-Path (Join-Path $Source $d)) { Copy-Item (Join-Path $Source $d) $Dest -Recurse -Force } }
foreach ($f in 'True3D.bat', 'README.md', 'LICENSE', 'CITATION.cff', 'requirements.txt') { if (Test-Path (Join-Path $Source $f)) { Copy-Item (Join-Path $Source $f) $Dest -Force } }
foreach ($d in 'in', 'out', 'work') { New-Item -ItemType Directory -Force -Path (Join-Path $Dest $d) | Out-Null }
Get-ChildItem $Dest -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
Say '  app files copied' 'Green'

# 4. its own Python environment (nothing is added to your system Python)
$venv = Join-Path $Dest '.venv'; $vpy = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path $vpy)) { Say '  making the app''s own Python environment ...'; & $py -m venv $venv; if ($LASTEXITCODE -ne 0) { Stop-Install 'The Python environment could not be made.' } }
& $vpy -m pip install --quiet --upgrade pip
Say '  installing NumPy, Pillow, SciPy ...'; & $vpy -m pip install --quiet numpy pillow scipy; if ($LASTEXITCODE -ne 0) { Stop-Install 'NumPy, Pillow or SciPy could not be installed (is the internet reachable?).' }
if ($NoTorch) { Say '  PyTorch skipped (-NoTorch)' 'Yellow' }
else {
    & $vpy -c 'import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)' 2>$null
    if ($LASTEXITCODE -eq 0) { Say '  PyTorch with CUDA is already there' 'Green' }
    elseif (Ask 'Download PyTorch for NVIDIA cards from pytorch.org (about 2.5 GB)?') {
        & $vpy -m pip install torch --index-url https://download.pytorch.org/whl/cu128
        if ($LASTEXITCODE -ne 0) { Stop-Install 'PyTorch could not be installed. See https://pytorch.org/get-started/locally/ and install it into the folder .venv, then run this setup again.' }
    } else { Say '  PyTorch was not installed: True 3D cannot build objects until it is.' 'Yellow' }
}

# 5. Blender and FFmpeg
$blender = Get-ChildItem (Join-Path $env:ProgramFiles 'Blender Foundation') -Filter blender.exe -Recurse -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
if (-not $blender -and (Get-Command blender -ErrorAction SilentlyContinue)) { $blender = Get-Item (Get-Command blender).Source }
if ($blender) { Say "  Blender: $($blender.FullName)" 'Green' }
elseif ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask 'Blender (free) takes the 16 pictures of a model. Download and install it with winget (about 350 MB)?')) { & winget install --id BlenderFoundation.Blender -e --accept-package-agreements --accept-source-agreements }
else { Say '  Blender is missing: get it free from https://www.blender.org/download/ before you build from a model.' 'Yellow' }
if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { Say '  FFmpeg: found' 'Green' }
elseif ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask 'FFmpeg (free) writes the preview clips. Download and install it with winget (about 100 MB)?')) { & winget install --id Gyan.FFmpeg -e --accept-package-agreements --accept-source-agreements }
else { Say '  FFmpeg is missing: get it free from https://ffmpeg.org/download.html and put it on your PATH.' 'Yellow' }

# 6. shortcuts and the uninstaller
$sh = New-Object -ComObject WScript.Shell
$places = if ($NoShortcuts) { @() } else { @([Environment]::GetFolderPath('Desktop'), (Join-Path ([Environment]::GetFolderPath('Programs')) 'True 3D')) }
foreach ($where in $places) {
    New-Item -ItemType Directory -Force -Path $where | Out-Null; $l = $sh.CreateShortcut((Join-Path $where 'True 3D.lnk'))
    $l.TargetPath = (Join-Path $Dest 'True3D.bat'); $l.WorkingDirectory = $Dest; $l.WindowStyle = 7; $l.Description = 'True 3D: a 3D object built from pictures'; $l.Save()
}
@"
@echo off
rem True 3D uninstaller: removes the app folder and its two shortcuts. Your objects are in "$Dest\out": copy them out first if you want to keep them.
set /p OK=Remove True 3D and everything in "$Dest" (including the objects you built)? [y/N] 
if /i not "%OK%"=="y" exit /b
del "%USERPROFILE%\Desktop\True 3D.lnk" 2>nul
rmdir /s /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\True 3D" 2>nul
cd /d "%TEMP%"
start "" /b cmd /c "timeout /t 2 >nul & rmdir /s /q "$Dest""
"@ | Set-Content -Encoding ASCII (Join-Path $Dest 'Uninstall True 3D.cmd')
Say ''; Say '  True 3D is installed. Start it from the "True 3D" icon on your desktop.' 'Cyan'; Say "  Put your .glb models anywhere; your objects are written to $Dest\out"; Say ''
if (-not $Yes) { [void](Read-Host 'Press Enter to close') }
