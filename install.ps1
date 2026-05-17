# Instalador one-shot para Claude Code TTS Feedback.
#
# Hace TODO lo necesario en una PC nueva:
#   1. Detecta Python 3.10+ (probando python, py -3.13, py -3.12, py -3.11, py -3.10).
#   2. Crea venv y instala dependencias (Edge-TTS + MCP SDK).
#   3. Registra el MCP server `tts` en ~/.claude.json.
#   4. Agrega hooks Notification + PostToolUse:TaskUpdate a ~/.claude/settings.local.json.
#   5. Inserta sección "Feedback Audible" en ~/.claude/CLAUDE.md (si no esta).
#   6. Arranca el servidor en background.
#
# Despues de ejecutar, REINICIA Claude Code para que cargue el MCP `tts`.
#
# Uso:
#   git clone https://github.com/andreslastra14/claude-code-tts.git $HOME\.claude\tts-server
#   cd $HOME\.claude\tts-server
#   .\install.ps1
#
# Compatible con PowerShell 5.1 y 7+. Toda la logica que toca JSON vive en
# scripts/*.py para evitar parser issues con here-strings en PS 5.1.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path $root ".venv"
$claudeDir = Join-Path $HOME ".claude"
$claudeMd = Join-Path $claudeDir "CLAUDE.md"

function Step([string]$msg) { Write-Host ""; Write-Host "[install] $msg" -ForegroundColor Cyan }
function OK([string]$msg)   { Write-Host "  [ok] $msg" -ForegroundColor Green }
function Warn([string]$msg) { Write-Host "  [!] $msg" -ForegroundColor Yellow }

# --- 1. Detectar Python 3.10+ ---------------------------------------------
Step "Detectando Python 3.10+..."

function Find-Python {
    # Probar 'python' primero (solo si existe y no es el alias Store de Windows)
    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCmd -and $pythonCmd.Source -notlike "*WindowsApps*python.exe") {
        $ver = & $pythonCmd.Source --version 2>&1
        if ($ver -match "Python (\d+)\.(\d+)") {
            $major = [int]$matches[1]; $minor = [int]$matches[2]
            if ($major -eq 3 -and $minor -ge 10) { return $pythonCmd.Source }
        }
    }
    # Probar el launcher 'py' con versiones especificas
    $pyLauncher = (Get-Command py -ErrorAction SilentlyContinue).Source
    if ($pyLauncher) {
        foreach ($v in @("3.13", "3.12", "3.11", "3.10")) {
            $test = & $pyLauncher "-$v" --version 2>&1
            if ($test -match "Python") { return "$pyLauncher|-$v" }
        }
    }
    return $null
}

$pythonSpec = Find-Python
if (-not $pythonSpec) {
    throw "No se encontro Python 3.10+. Instala desde https://www.python.org/downloads/ y reintenta."
}

if ($pythonSpec -like "*|*") {
    $parts = $pythonSpec -split '\|'
    $pythonCmd = $parts[0]; $pythonArg = $parts[1]
    $pyVer = & $pythonCmd $pythonArg --version
} else {
    $pythonCmd = $pythonSpec; $pythonArg = $null
    $pyVer = & $pythonCmd --version
}
OK "Python encontrado: $pyVer"

# --- 2. Crear venv + instalar dependencias --------------------------------
if (-not (Test-Path $venv)) {
    Step "Creando venv..."
    if ($pythonArg) { & $pythonCmd $pythonArg -m venv $venv }
    else { & $pythonCmd -m venv $venv }
    OK "venv creado en .venv"
} else {
    OK "venv ya existe"
}

$venvPython = Join-Path $venv "Scripts\python.exe"
$venvPip = Join-Path $venv "Scripts\pip.exe"

Step "Instalando dependencias..."
& $venvPython -m pip install --upgrade pip --quiet
& $venvPip install -r (Join-Path $root "requirements.txt") --quiet
OK "Dependencias instaladas (incluye MCP SDK)"

# --- 3. Asegurar que ~/.claude/ existe ------------------------------------
if (-not (Test-Path $claudeDir)) {
    New-Item -ItemType Directory -Path $claudeDir | Out-Null
    OK "Creado $claudeDir"
}

# --- 4. Registrar MCP server `tts` en ~/.claude.json ----------------------
Step "Registrando MCP server tts en ~/.claude.json..."
$mcpServer = Join-Path $root "mcp-server.py"
$registerScript = Join-Path $root "scripts\register-mcp.py"
$result = & $venvPython $registerScript $venvPython $mcpServer
if ($result -eq "OK") { OK "MCP tts registrado" } else { Warn "Estado raro: $result" }

# --- 5. Hooks en settings.local.json --------------------------------------
Step "Configurando hooks (Notification + PostToolUse:TaskUpdate)..."
$clientScript = Join-Path $root "client.py"
# Usar el python del venv directamente — depender de 'python' en PATH
# rompe en Windows cuando el alias del Microsoft Store no esta deshabilitado.
$hookCommand = "`"$venvPython`" `"$clientScript`""
$hooksScript = Join-Path $root "scripts\install-hooks.py"
$hookResult = & $venvPython $hooksScript $hookCommand
if ($hookResult -like "ADDED:*") { OK "Hooks agregados: $($hookResult.Substring(6))" }
elseif ($hookResult -eq "EXISTS") { OK "Hooks ya estaban configurados" }
else { Warn "Estado raro: $hookResult" }

# --- 6. Seccion "Feedback Audible" en CLAUDE.md ---------------------------
Step "Verificando CLAUDE.md..."
$sectionFile = Join-Path $root "claude-md-section.md"
if (-not (Test-Path $sectionFile)) {
    Warn "No se encontro claude-md-section.md (skipping)"
} else {
    $sectionContent = Get-Content $sectionFile -Raw
    if (Test-Path $claudeMd) {
        $current = Get-Content $claudeMd -Raw
        if ($current -match "Feedback Audible") {
            OK "Seccion ya existe en CLAUDE.md"
        } else {
            Add-Content -Path $claudeMd -Value "`n$sectionContent"
            OK "Seccion 'Feedback Audible' agregada a CLAUDE.md"
        }
    } else {
        Set-Content -Path $claudeMd -Value $sectionContent -Encoding UTF8
        OK "CLAUDE.md creado con seccion 'Feedback Audible'"
    }
}

# --- 7. Arrancar el servidor ----------------------------------------------
Step "Arrancando servidor TTS en background..."
& (Join-Path $root "start.ps1")

# --- 8. Mensaje final -----------------------------------------------------
Write-Host ""
Write-Host "===============================================================" -ForegroundColor Green
Write-Host " [ok] Instalacion completa" -ForegroundColor Green
Write-Host "===============================================================" -ForegroundColor Green
Write-Host ""
Write-Host "  Proximo paso: REINICIA Claude Code para que cargue el MCP 'tts'."
Write-Host ""
Write-Host "  Verificar servidor:    curl http://127.0.0.1:7777/health"
Write-Host "  Probar voz:            .\test-speak.ps1"
Write-Host "  Auto-arranque login:   ver README.md seccion 'Auto-arranque'"
Write-Host ""
