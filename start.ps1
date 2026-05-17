# Arranca el TTS Server en background sin ventana visible.
# Uso:  .\start.ps1
# El PID se guarda en .pid para poder pararlo luego con stop.ps1.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$server = Join-Path $root "server.py"
$pidFile = Join-Path $root ".pid"
$logFile = Join-Path $root "server.log"

if (-not (Test-Path $venvPython)) {
    Write-Host "[start] No hay venv. Ejecuta primero: .\install.ps1" -ForegroundColor Red
    exit 1
}

# Si ya hay un PID guardado y el proceso vive, no arrancar otro
if (Test-Path $pidFile) {
    $existingPid = Get-Content $pidFile -ErrorAction SilentlyContinue
    if ($existingPid -and (Get-Process -Id $existingPid -ErrorAction SilentlyContinue)) {
        Write-Host "[start] Ya esta corriendo (PID $existingPid). Para parar: .\stop.ps1"
        exit 0
    }
}

Write-Host "[start] Arrancando server.py en background..."
$proc = Start-Process -FilePath $venvPython `
    -ArgumentList $server `
    -WorkingDirectory $root `
    -WindowStyle Hidden `
    -RedirectStandardOutput $logFile `
    -RedirectStandardError "$logFile.err" `
    -PassThru

$proc.Id | Out-File -FilePath $pidFile -Encoding ascii -NoNewline
Write-Host "[start] PID $($proc.Id) - log en $logFile"
$healthUrl = "http://127.0.0.1:7777/health"
Write-Host "[start] Health check: curl $healthUrl"
