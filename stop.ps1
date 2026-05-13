# Para el TTS Server.
# Uso:  .\stop.ps1

$ErrorActionPreference = "SilentlyContinue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pidFile = Join-Path $root ".pid"

if (-not (Test-Path $pidFile)) {
    Write-Host "[stop] No hay .pid — el servidor no fue arrancado con start.ps1."
    exit 0
}

$serverPid = Get-Content $pidFile
if ($serverPid -and (Get-Process -Id $serverPid -ErrorAction SilentlyContinue)) {
    Stop-Process -Id $serverPid -Force
    Write-Host "[stop] Proceso $serverPid detenido."
} else {
    Write-Host "[stop] El proceso $serverPid ya no existía."
}
Remove-Item $pidFile -Force
