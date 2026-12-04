# Build PocketLog for Windows on a Windows PC.
# Run from the project folder in PowerShell:
#   powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
# Produces dist\PocketLog\PocketLog.exe, dist\PocketLog-<version>-windows-portable.zip
# and, if Inno Setup 6 is installed, dist\PocketLog-Setup-<version>.exe.
$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..\..")

if (-not (Test-Path ".venv\Scripts\python.exe")) { py -3 -m venv .venv }
$py = ".venv\Scripts\python.exe"
& $py -m pip install --upgrade pip
& $py -m pip install -r requirements.txt -r requirements-build.txt

& $py -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }

& $py -m PyInstaller --noconfirm packaging\pocketlog.spec
$version = & $py -c "import pocketlog; print(pocketlog.__version__)"

# Prove the packaged app starts (uses a throwaway database).
$env:POCKETLOG_DB = Join-Path $env:TEMP "pocketlog-selftest-$([guid]::NewGuid()).db"
$proc = Start-Process "dist\PocketLog\PocketLog.exe" -ArgumentList "--self-test" -Wait -PassThru
Remove-Item Env:POCKETLOG_DB
if ($proc.ExitCode -ne 0) { throw "Packaged app self-test failed ($($proc.ExitCode))" }

Compress-Archive -Force -Path "dist\PocketLog" -DestinationPath "dist\PocketLog-$version-windows-portable.zip"

$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    & $iscc "/DAppVersion=$version" "packaging\windows\pocketlog.iss"
} else {
    Write-Host "Inno Setup 6 not found: skipped the installer. The portable zip is ready."
}
Write-Host "Done. See the dist folder."
