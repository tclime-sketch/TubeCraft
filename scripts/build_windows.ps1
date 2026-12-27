$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$env:QT_QPA_PLATFORM = "offscreen"

# PowerShell does not throw on nonzero native exit codes by default.
function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}
$uv = if ($env:UV) { $env:UV } else { "uv" }
Invoke-Checked $uv @("sync", "--frozen", "--extra", "build", "--python", "3.13.18")
$py = if ($env:UV_PROJECT_ENVIRONMENT) {
    Join-Path $env:UV_PROJECT_ENVIRONMENT "Scripts/python.exe"
} else { ".venv/Scripts/python.exe" }
Invoke-Checked $py @("scripts/fetch_tools.py")
Invoke-Checked $py @("scripts/export_icons.py")
Invoke-Checked $py @("-m", "pytest", "-q")
Invoke-Checked $py @("-m", "PyInstaller", "--noconfirm", "--clean",
    "--distpath", "build/windows-dist", "--workpath", "build/windows-work",
    "packaging/windows.spec")
Invoke-Checked $py @("scripts/package_windows.py", "build/windows-dist/TubeCraft")
