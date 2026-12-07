# Delta setup for Windows: installs what is missing from skills.json, skips what is already there.
#   .\setup.ps1            install        .\setup.ps1 --check    only show what would be installed
# If Windows blocks the script: powershell -ExecutionPolicy Bypass -File .\setup.ps1 --check
$python = Get-Command python -ErrorAction SilentlyContinue
$ok = $false
if ($python) { & python -c "import sys; sys.exit(sys.version_info < (3, 12))" 2>$null; $ok = ($LASTEXITCODE -eq 0) }
if (-not $ok) {
    Write-Host 'Python 3.12 or newer is needed. Install it, open a new terminal, then run setup again:'
    Write-Host '  winget install --id Python.Python.3.14 -e'
    exit 1
}
& python (Join-Path $PSScriptRoot 'engine\setup_tools.py') @args
exit $LASTEXITCODE
