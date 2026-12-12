param([switch]$Check, [switch]$Internet, [ValidateRange(1024, 65535)][int]$AdbPort)

$ErrorActionPreference = 'Stop'
$distro = if ($env:PIXEL11_DISTRO) { $env:PIXEL11_DISTRO } else { 'Ubuntu' }
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    Write-Host 'Install WSL 2 and Ubuntu first. See START.md.'
    exit 1
}

Push-Location -LiteralPath $PSScriptRoot
try {
    $version = & wsl.exe --distribution $distro --exec uname -r
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '(?i)wsl2') {
        Write-Host "WSL 2 distribution '$distro' is required. See START.md."
        exit 1
    }
    $launchArgs = @()
    if ($Check) { $launchArgs += '--check' }
    if ($Internet) { $launchArgs += '--internet' }
    if ($AdbPort) { $launchArgs += @('--adb-port', $AdbPort.ToString()) }
    & wsl.exe --distribution $distro --exec bash ./start-pixel11.sh @launchArgs
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
