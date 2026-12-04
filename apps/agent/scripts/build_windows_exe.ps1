$ErrorActionPreference = "Stop"

$AgentDir = Split-Path -Parent $PSScriptRoot
Push-Location $AgentDir

try {
    if (-not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
        throw "PyInstaller is not installed in the active environment. Install pyinstaller to build nexttrace-agent.exe."
    }

    pyinstaller --clean --noconfirm nexttrace-agent.spec
    Write-Host "Built executable at: $AgentDir\dist\nexttrace-agent.exe"
}
finally {
    Pop-Location
}
