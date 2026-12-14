$ErrorActionPreference = "Stop"

$AgentDir = Split-Path -Parent $PSScriptRoot
Push-Location $AgentDir

try {
    $venvPython = Join-Path $AgentDir ".venv-build\Scripts\python.exe"
    $venvPyInstaller = Join-Path $AgentDir ".venv-build\Scripts\pyinstaller.exe"

    if (Test-Path $venvPyInstaller) {
        $PyInstallerCmd = $venvPyInstaller
        $PythonCmd = $venvPython
    }
    elseif (Get-Command pyinstaller -ErrorAction SilentlyContinue) {
        $PyInstallerCmd = (Get-Command pyinstaller).Source
        $PythonCmd = (Get-Command python).Source
    }
    else {
        throw "PyInstaller is not installed. Create apps\agent\.venv-build and install pyinstaller to build nexttrace-agent.exe."
    }

    $IconScript = Join-Path $AgentDir "packaging\windows\generate_icon.py"
    $IconOut = Join-Path $AgentDir "packaging\windows\nexttrace-agent.ico"
    if ((-not (Test-Path $IconOut)) -and (Test-Path $IconScript)) {
        & $PythonCmd $IconScript
    }

    & $PyInstallerCmd --clean --noconfirm nexttrace-agent.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE"
    }

    $ExePath = Join-Path $AgentDir "dist\nexttrace-agent.exe"
    if (-not (Test-Path $ExePath)) {
        throw "Expected executable not found at: $ExePath"
    }

    $Hash = (Get-FileHash -Path $ExePath -Algorithm SHA256).Hash.ToLowerInvariant()
    Set-Content -Path "$ExePath.sha256" -Value "$Hash  nexttrace-agent.exe" -Encoding Ascii

    Write-Host "Built executable (unsigned): $ExePath"
    Write-Host "SHA-256: $Hash"
}
finally {
    Pop-Location
}
