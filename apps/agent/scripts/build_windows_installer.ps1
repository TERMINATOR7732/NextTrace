$ErrorActionPreference = "Stop"

$AgentDir = Split-Path -Parent $PSScriptRoot
Push-Location $AgentDir

try {
    & (Join-Path $PSScriptRoot "build_windows_exe.ps1")

    $IsccCandidates = @(
        @(
            (Get-Command "ISCC.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
            (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
            (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
            (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
        ) | Where-Object { $_ -and (Test-Path $_) }
    )

    if (-not $IsccCandidates) {
        throw "Inno Setup 6 compiler (ISCC.exe) not found. Install JRSoftware.InnoSetup to build NextTraceAgent-Setup.exe."
    }

    $IsccExe = $IsccCandidates[0]
    $IssFile = Join-Path $AgentDir "packaging\windows\nexttrace-agent.iss"
    & $IsccExe $IssFile
    if ($LASTEXITCODE -ne 0) {
        throw "Inno Setup compilation failed with exit code $LASTEXITCODE"
    }

    $SetupPath = Get-ChildItem -Path (Join-Path $AgentDir "dist") -Filter "NextTraceAgent-Setup-*.exe" |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1

    if (-not $SetupPath) {
        throw "Expected installer output missing under $AgentDir\dist"
    }

    $Hash = (Get-FileHash -Path $SetupPath.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    Set-Content -Path "$($SetupPath.FullName).sha256" -Value "$Hash  $($SetupPath.Name)" -Encoding Ascii

    Write-Host "Built Windows installer (unsigned): $($SetupPath.FullName)"
    Write-Host "SHA-256: $Hash"
}
finally {
    Pop-Location
}
