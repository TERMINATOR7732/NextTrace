param(
    [string]$InstallerPath = "",
    [string]$InstallDir = "",
    [string]$StateDir = "",
    [string]$ApiUrl = "",
    [string]$EnrollmentCode = "",
    [switch]$AllowInsecureLocalhostHttp
)

$ErrorActionPreference = "Stop"

function Invoke-AgentExpectFailure {
    param([string]$ExePath, [string[]]$CliArgs)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $ExePath @CliArgs 2>&1 | Out-Null
        return $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $prev
    }
}

$AgentDir = Split-Path -Parent $PSScriptRoot
if (-not $InstallerPath) {
    $Found = Get-ChildItem -Path (Join-Path $AgentDir "dist") -Filter "NextTraceAgent-Setup-*.exe" |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if (-not $Found) {
        throw "Installer executable not found under $AgentDir\dist. Run build_windows_installer.ps1 first."
    }
    $InstallerPath = $Found.FullName
}

$RunId = [Guid]::NewGuid().ToString("N").Substring(0, 8)
if (-not $InstallDir) { $InstallDir = Join-Path $env:TEMP "nexttrace-m17-app-$RunId" }
if (-not $StateDir) { $StateDir = Join-Path $env:TEMP "nexttrace-m17-state-$RunId" }

$SigStatus = (Get-AuthenticodeSignature -FilePath $InstallerPath).Status
Write-Host "Installer: $InstallerPath (Authenticode status: $SigStatus)"

Write-Host "[1/6] Installing silently (non-admin per-user) into $InstallDir ..."
$InstallProc = Start-Process -FilePath $InstallerPath -ArgumentList @(
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART",
    "/DIR=`"$InstallDir`"",
    "/TASKS=`"!addtopath,!autostart`""
) -Wait -PassThru
if ($InstallProc.ExitCode -ne 0) {
    throw "Installer exited with code $($InstallProc.ExitCode)"
}

$InstalledExe = Join-Path $InstallDir "nexttrace-agent.exe"
$NoticeFile = Join-Path $InstallDir "NOTICE.txt"
$Uninstaller = Join-Path $InstallDir "unins000.exe"
if (-not (Test-Path $InstalledExe)) { throw "Missing installed executable: $InstalledExe" }
if (-not (Test-Path $NoticeFile)) { throw "Missing packaging notice: $NoticeFile" }
if (-not (Test-Path $Uninstaller)) { throw "Missing uninstaller: $Uninstaller" }

Write-Host "[2/6] Verifying version metadata and un-enrolled status ..."
$VerJson = & $InstalledExe version | ConvertFrom-Json
if (-not $VerJson.agent_version) { throw "Version JSON missing agent_version" }
$StatusBefore = & $InstalledExe --state-dir $StateDir status | ConvertFrom-Json
if ($StatusBefore.enrolled -ne $false) { throw "Expected un-enrolled state before enrollment" }

if ($ApiUrl -and $EnrollmentCode) {
    Write-Host "[3/6] Verifying invalid enrollment rejection & clean live enrollment ..."
    $BaseArgs = @("--state-dir", $StateDir)
    $UrlFlags = @("--api-url", $ApiUrl)
    if ($AllowInsecureLocalhostHttp) { $UrlFlags += "--allow-insecure-localhost-http" }

    $badRc = Invoke-AgentExpectFailure -ExePath $InstalledExe -CliArgs (@($BaseArgs) + @("enroll") + @($UrlFlags) + @("--code", "NT-AG-invalid_check_000"))
    if ($badRc -eq 0) { throw "Invalid enrollment code unexpectedly succeeded" }

    $EnrollOut = & $InstalledExe @BaseArgs enroll @UrlFlags --code $EnrollmentCode --device-name "WIN-VERIFY-$RunId"
    if ($LASTEXITCODE -ne 0) { throw "Live enrollment failed with exit code $LASTEXITCODE" }
    $EnrollJson = $EnrollOut | ConvertFrom-Json
    if (-not $EnrollJson.enrolled) { throw "Live enrollment did not return enrolled=true" }

    Write-Host "[4/6] Verifying DPAPI token encryption, owner-only ACLs, and silent-overwrite protection ..."
    $TokenFile = Join-Path $StateDir "device_token.bin"
    $TokenBytes = [System.IO.File]::ReadAllBytes($TokenFile)
    $TokenText = [System.Text.Encoding]::UTF8.GetString($TokenBytes)
    if ($TokenText -match "ntd_") { throw "Plaintext device token marker leaked into device_token.bin" }

    $CurrentSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    foreach ($PathCheck in @($StateDir, $TokenFile, (Join-Path $StateDir "identity.json"), (Join-Path $StateDir "config.json"))) {
        $Acl = Get-Acl -LiteralPath $PathCheck
        if (-not $Acl.AreAccessRulesProtected) { throw "Inheritance still enabled on $PathCheck" }
        $Sids = @($Acl.Access | ForEach-Object { $_.IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value })
        if ($Sids.Count -ne 1 -or $Sids[0] -ne $CurrentSid) {
            throw "Unexpected ACL on $PathCheck"
        }
    }

    $reRc = Invoke-AgentExpectFailure -ExePath $InstalledExe -CliArgs (@($BaseArgs) + @("enroll") + @($UrlFlags) + @("--code", "NT-AG-re_enroll_blocked"))
    if ($reRc -eq 0) { throw "Re-enrollment without --force should have failed" }

    Write-Host "[5/6] Verifying background runner, duplicate-instance guard, connectivity, and token rotation ..."
    $StartOut = & $InstalledExe @BaseArgs start
    if ($LASTEXITCODE -ne 0) { throw "Background start failed" }
    $StartJson = $StartOut | ConvertFrom-Json
    if (-not $StartJson.started) { throw "start command did not return started=true" }

    $dupRc = Invoke-AgentExpectFailure -ExePath $InstalledExe -CliArgs (@($BaseArgs) + @("start"))
    if ($dupRc -eq 0) { throw "Duplicate start unexpectedly succeeded" }

    Start-Sleep -Seconds 2
    $LiveStatus = & $InstalledExe @BaseArgs status --check-connectivity | ConvertFrom-Json
    if ($LiveStatus.connectivity -ne "online") {
        throw "Expected online connectivity while running, got $($LiveStatus.connectivity)"
    }

    $RotOut = & $InstalledExe @BaseArgs rotate-token
    if ($LASTEXITCODE -ne 0) { throw "rotate-token failed with exit code $LASTEXITCODE" }
    $RotJson = $RotOut | ConvertFrom-Json
    if (-not $RotJson.rotated) { throw "rotate-token did not return rotated=true" }

    & $InstalledExe @BaseArgs stop | Out-Null
    & $InstalledExe @BaseArgs revoke --purge-config | Out-Null
}
else {
    Write-Host "[3-5/6] Offline mode (no -ApiUrl / -EnrollmentCode supplied); skipping live API enrollment."
}

Write-Host "[6/6] Verifying silent uninstallation and cleanup ..."
$UninstallProc = Start-Process -FilePath $Uninstaller -ArgumentList @(
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART",
    "/PURGESTATE=1"
) -Wait -PassThru
if ($UninstallProc.ExitCode -ne 0) {
    throw "Uninstaller exited with code $($UninstallProc.ExitCode)"
}
Start-Sleep -Milliseconds 500
if (Test-Path $InstalledExe) { throw "Executable still present after uninstall: $InstalledExe" }
if (Test-Path $StateDir) { Remove-Item -LiteralPath $StateDir -Recurse -Force -ErrorAction SilentlyContinue }
if (Test-Path $InstallDir) { Remove-Item -LiteralPath $InstallDir -Recurse -Force -ErrorAction SilentlyContinue }

Write-Host "ALL WINDOWS INSTALLER VERIFICATION CHECKS PASSED."
