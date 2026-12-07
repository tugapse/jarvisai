# ==============================================================================
# Script: setup-dependencies.ps1
# Description: Self-Bootstrapping Python Virtual Environment Loader (PowerShell)
# Features: Silent Execution, Auto-Venv Creation, UI-Consistent Status
# Author: Fábio Almeida
# ==============================================================================

$ErrorActionPreference = "Stop"

# --- ANSI COLORS & SYMBOLS ---
$ESC    = [char]27
$BOLD   = "$ESC[1m"
$GREEN  = "$ESC[0;32m"
$CYAN   = "$ESC[0;36m"
$NC     = "$ESC[0m"

$CHECK  = [char]0x2714
$CROSS  = [char]0x2716
$CIRCLE = [char]0x25CB

# --- PATH CONFIGURATION ---
$FOLDER = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$VENV_PATH = Join-Path -Path $FOLDER -ChildPath ".venv"
$VENV_PYTHON = Join-Path -Path $VENV_PATH -ChildPath "Scripts\python.exe"

# --- 1. VIRTUAL ENVIRONMENT BOOTSTRAP ---
# A Python JARVIS supports (3.10-3.13, newest first): through the py launcher when it has one,
# else 'python' on PATH when its version fits. Returns the command and its arguments.
function Find-SupportedPython {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($version in "3.13", "3.12", "3.11", "3.10") {
            & py "-$version" -c "pass" *> $null
            if ($LASTEXITCODE -eq 0) { return @("py", "-$version") }
        }
    }
    if (Get-Command python -ErrorAction SilentlyContinue) {
        & python -c "import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 13) else 1)" *> $null
        if ($LASTEXITCODE -eq 0) { return @("python") }
    }
    return $null
}

if (-not (Test-Path -LiteralPath $VENV_PATH)) {
    Write-Host "${CYAN}${CIRCLE}${NC} Initializing new virtual environment..."

    $PYTHON = Find-SupportedPython
    if (-not $PYTHON) {
        Write-Host "${BOLD}${CYAN}${CROSS}${NC} No Python 3.10-3.13 found. Install one, e.g.: py install 3.13"
        exit 1
    }
    $PYTHON_ARGS = @($PYTHON | Select-Object -Skip 1)

    # '*> $null' is the PowerShell equivalent of '> /dev/null 2>&1'
    & $PYTHON[0] @PYTHON_ARGS -m venv $VENV_PATH *> $null
    
    if ($LASTEXITCODE -ne 0) {
        Write-Host "${BOLD}${CYAN}${CROSS}${NC} Failed to create virtual environment."
        exit 1
    }
}

Write-Host "${CYAN}${CIRCLE}${NC} Synchronizing dependencies..."

# --- 2. SILENT PIP UPGRADE ---
& $VENV_PYTHON -m pip install --upgrade pip *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "${BOLD}${CYAN}${CROSS}${NC} Pip upgrade failed."
    exit 1
}

# --- 3. EXECUTE DEPENDENCY INSTALLER ---
$INSTALLER_SCRIPT = Join-Path -Path $FOLDER -ChildPath "scripts/dependency_installer.py"
& $VENV_PYTHON $INSTALLER_SCRIPT

if ($LASTEXITCODE -ne 0) {
    Write-Host "${BOLD}${CYAN}${CROSS}${NC} Synchronization failed. Check logic manually."
    exit 1
}

Write-Host "${GREEN}${CHECK}${NC} System dependencies synchronized."