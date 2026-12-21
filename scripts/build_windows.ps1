$ErrorActionPreference = "Stop"

$RepoDir = Split-Path -Parent $PSScriptRoot
Push-Location $RepoDir

try {
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        if (-not (Test-Path ".venv")) {
            uv venv --python 3.12 .venv
        }
        uv pip install --python .\.venv\Scripts\python.exe -e ".[dev]" pyinstaller
        $Py = ".\.venv\Scripts\python.exe"
        $PyInstaller = ".\.venv\Scripts\pyinstaller.exe"
    } else {
        if (-not (Test-Path ".venv")) {
            python -m venv .venv
        }
        .\.venv\Scripts\python.exe -m pip install --upgrade pip
        .\.venv\Scripts\python.exe -m pip install -e ".[dev]" pyinstaller
        $Py = ".\.venv\Scripts\python.exe"
        $PyInstaller = ".\.venv\Scripts\pyinstaller.exe"
    }

    & $Py -m pytest -v

    & $PyInstaller --noconfirm --clean --onefile --windowed `
        --name HandySign `
        --icon handysign\assets\icon.ico `
        --add-data "handysign\assets;handysign\assets" `
        --collect-all segno `
        handysign\__main__.py

    Write-Host ""
    Write-Host "Build complete: $RepoDir\dist\HandySign.exe"
}
finally {
    Pop-Location
}
