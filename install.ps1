# Tasmee3 (سمّع) — one-command installer for Windows (PowerShell).
#
# Run from a cloned repository:
#   .\install.ps1
# Or directly from GitHub:
#   powershell -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/mobadawyx4/tasmee3-quran/main/install.ps1 | iex"
#
# Safe to re-run. Installs into %LOCALAPPDATA%\Tasmee3, downloads and verifies
# the offline model, and creates a Desktop + Start Menu shortcut named «سمّع».

$ErrorActionPreference = "Stop"

function Write-Step([string]$Message) {
    Write-Host "==> $Message" -ForegroundColor Yellow
}

$RepoUrl = "https://github.com/mobadawyx4/tasmee3-quran"
$ZipUrl = "$RepoUrl/archive/refs/heads/main.zip"

$InstallDir = if ($env:TASMEE3_INSTALL_DIR) { $env:TASMEE3_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA "Tasmee3" }
$VenvDir = Join-Path $InstallDir "venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

function Test-PythonCandidate {
    param([string]$Exe, [string[]]$PrefixArgs = @())
    try {
        & $Exe @PrefixArgs -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Find-Python {
    if ($env:TASMEE3_PYTHON) {
        if (Test-PythonCandidate -Exe $env:TASMEE3_PYTHON) {
            return @{ Exe = $env:TASMEE3_PYTHON; Prefix = @() }
        }
    }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        foreach ($ver in @("-3.13", "-3.12", "-3.11", "-3")) {
            if (Test-PythonCandidate -Exe $py.Source -PrefixArgs @($ver)) {
                return @{ Exe = $py.Source; Prefix = @($ver) }
            }
        }
    }
    foreach ($name in @("python", "python3")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and (Test-PythonCandidate -Exe $cmd.Source)) {
            return @{ Exe = $cmd.Source; Prefix = @() }
        }
    }
    return $null
}

$Python = Find-Python
if (-not $Python) {
    Write-Error @"
Python 3.11 or newer was not found.

Install Python 3.11+ and re-run this installer:
  • Microsoft Store: search for "Python 3.12"
  • Or download from: https://www.python.org/downloads/windows/
  • Or run: winget install Python.Python.3.12
During the Python installer, tick "Add python.exe to PATH".
"@
    exit 1
}

$pyPrefix = @($Python.Prefix)
$pyVersion = (& $Python.Exe @pyPrefix --version 2>&1 | Out-String).Trim()
Write-Step "Using $pyVersion ($($Python.Exe))"

$TempDir = $null
$SourceDir = $null
$ScriptDir = $PSScriptRoot
if ($ScriptDir -and (Test-Path (Join-Path $ScriptDir "pyproject.toml")) -and (Test-Path (Join-Path $ScriptDir "tasmee3"))) {
    $SourceDir = $ScriptDir
} else {
    $TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("tasmee3-install-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $TempDir -Force | Out-Null
    $zipPath = Join-Path $TempDir "tasmee3.zip"
    Write-Step "Downloading Tasmee3 source from GitHub..."
    Invoke-WebRequest -UseBasicParsing -Uri $ZipUrl -OutFile $zipPath
    Expand-Archive -Path $zipPath -DestinationPath $TempDir -Force
    $SourceDir = Get-ChildItem -Path $TempDir -Directory | Select-Object -First 1 -ExpandProperty FullName
}

try {
    Write-Step "Installing Tasmee3 into $InstallDir ..."
    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null

    if (-not (Test-Path $VenvPython)) {
        Write-Step "Creating virtual environment..."
        & $Python.Exe @pyPrefix -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { throw "Failed to create the Python virtual environment." }
    }

    Write-Step "Installing dependencies (first run may take a minute)..."
    & $VenvPython -m pip install --disable-pip-version-check --upgrade $SourceDir
    if ($LASTEXITCODE -ne 0) { throw "pip install failed." }

    Write-Step "Downloading and verifying the offline Quran speech model (~78 MiB)..."
    & $VenvPython -m tasmee3 --download-model
    if ($LASTEXITCODE -ne 0) { throw "Model download failed. Check your internet connection and re-run install.ps1." }

    # Copy the app icon from the installed package.
    $iconDest = Join-Path $InstallDir "tasmee3.ico"
    $iconSrc = (& $VenvPython -c "from pathlib import Path; import tasmee3; print(Path(tasmee3.__file__).parent / 'static' / 'brand' / 'favicon.ico')").Trim()
    if (Test-Path $iconSrc) { Copy-Item -Path $iconSrc -Destination $iconDest -Force }

    # Console launcher (for PowerShell / cmd users).
    $cmdLauncher = Join-Path $InstallDir "tasmee3.cmd"
    @"
@echo off
"$VenvPython" -m tasmee3 %*
"@ | Set-Content -Path $cmdLauncher -Encoding ASCII

    # Shortcuts on Desktop and Start Menu named «سمّع».
    $pythonw = Join-Path $VenvDir "Scripts\pythonw.exe"
    if (-not (Test-Path $pythonw)) { $pythonw = $VenvPython }
    $shell = New-Object -ComObject WScript.Shell
    $shortcutTargets = @(
        [Environment]::GetFolderPath("Desktop"),
        [Environment]::GetFolderPath("Programs")
    ) | Where-Object { $_ } | Select-Object -Unique

    foreach ($dir in $shortcutTargets) {
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        $lnkPath = Join-Path $dir "سمّع.lnk"
        # WScript.Shell is ANSI-only and cannot save a Unicode filename on a
        # non-Arabic Windows locale, so save under an ASCII temp name and rename.
        $tmpLnkPath = Join-Path $dir "tasmee3-shortcut.lnk"
        if (Test-Path -LiteralPath $tmpLnkPath) { Remove-Item -LiteralPath $tmpLnkPath -Force }
        $shortcut = $shell.CreateShortcut($tmpLnkPath)
        $shortcut.TargetPath = $pythonw
        $shortcut.Arguments = "-m tasmee3"
        $shortcut.WorkingDirectory = $InstallDir
        if (Test-Path $iconDest) { $shortcut.IconLocation = "$iconDest,0" }
        $shortcut.Description = "Tasmee3 - Offline Quran recitation checker"
        $shortcut.Save()
        if (Test-Path -LiteralPath $lnkPath) { Remove-Item -LiteralPath $lnkPath -Force }
        Move-Item -LiteralPath $tmpLnkPath -Destination $lnkPath -Force
        Write-Step "Created shortcut: $lnkPath"
    }

    Write-Host ""
    Write-Host "Done! Tasmee3 is installed." -ForegroundColor Green
    Write-Host "  Open from your Desktop/Start Menu shortcut:  سمّع"
    Write-Host "  Or run:  `"$cmdLauncher`""
    Write-Host "  Then open: http://127.0.0.1:8765"
} finally {
    if ($TempDir -and (Test-Path $TempDir)) {
        Remove-Item -Path $TempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
