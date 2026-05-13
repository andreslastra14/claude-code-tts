# Instalador one-shot para Claude Code TTS Feedback.
#
# Hace TODO lo necesario en una PC nueva:
#   1. Crea venv y instala dependencias Python (Edge-TTS).
#   2. Registra el MCP server `tts` en ~/.claude.json.
#   3. Agrega hook Notification a ~/.claude/settings.local.json.
#   4. Inserta sección "Feedback Audible" en ~/.claude/CLAUDE.md (si no está).
#   5. Arranca el servidor en background.
#
# Después de ejecutar, REINICIA Claude Code para que cargue el MCP `tts`.
#
# Uso:
#   git clone https://github.com/andreslastra14/claude-code-tts.git $HOME\.claude\tts-server
#   cd $HOME\.claude\tts-server
#   .\install.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path $root ".venv"
$claudeDir = Join-Path $HOME ".claude"
$claudeJson = Join-Path $HOME ".claude.json"
$settingsLocal = Join-Path $claudeDir "settings.local.json"
$claudeMd = Join-Path $claudeDir "CLAUDE.md"

function Step([string]$msg) { Write-Host "`n[install] $msg" -ForegroundColor Cyan }
function OK([string]$msg)   { Write-Host "  ✓ $msg" -ForegroundColor Green }
function Warn([string]$msg) { Write-Host "  ! $msg" -ForegroundColor Yellow }

# --- 1. Verificar Python y crear venv -------------------------------------
Step "Verificando Python..."
$pythonCmd = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $pythonCmd) { throw "Python no está en PATH. Instala Python 3.10+ desde python.org" }
$pyVer = & python --version
OK "Python encontrado: $pyVer"

if (-not (Test-Path $venv)) {
    Step "Creando venv..."
    & python -m venv $venv
    OK "venv creado en .venv"
} else {
    OK "venv ya existe"
}

$venvPython = Join-Path $venv "Scripts\python.exe"
$venvPip = Join-Path $venv "Scripts\pip.exe"

Step "Instalando dependencias..."
& $venvPip install --upgrade pip --quiet 2>&1 | Out-Null
& $venvPip install -r (Join-Path $root "requirements.txt") --quiet
OK "Dependencias instaladas"

# --- 2. Asegurar que ~/.claude/ existe ------------------------------------
if (-not (Test-Path $claudeDir)) {
    New-Item -ItemType Directory -Path $claudeDir | Out-Null
    OK "Creado $claudeDir"
}

# --- 3. Registrar MCP server `tts` en ~/.claude.json ----------------------
Step "Registrando MCP server `tts` en ~/.claude.json..."
$mcpServerScript = Join-Path $root "mcp-server.py"
$pyScript = @"
import json, os, sys
from pathlib import Path
p = Path(r'$claudeJson')
data = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
data.setdefault('mcpServers', {})['tts'] = {
    'type': 'stdio',
    'command': r'$venvPython',
    'args': [r'$mcpServerScript'],
    'env': {}
}
p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
print('OK')
"@
$result = & $venvPython -c $pyScript
if ($result -eq "OK") { OK "MCP `tts` registrado" } else { Warn "Algo raro: $result" }

# --- 4. Hooks en settings.local.json --------------------------------------
Step "Configurando hooks (Notification + TaskUpdate completado)..."
$clientScript = Join-Path $root "client.py"
$hookCommand = "python `"$clientScript`""
$pyHook = @"
import json
from pathlib import Path
p = Path(r'$settingsLocal')
data = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
hooks = data.setdefault('hooks', {})
cmd = r'$hookCommand'

def has_client_hook(group_list):
    return any(
        h.get('command', '').replace('\\', '/').endswith('client.py') or 'tts-server' in h.get('command', '')
        for grp in group_list for h in grp.get('hooks', [])
    )

added = []

# Notification (sin matcher)
notif = hooks.setdefault('Notification', [])
if not has_client_hook(notif):
    notif.append({'hooks': [{'type': 'command', 'command': cmd, 'timeout': 2}]})
    added.append('Notification')

# PostToolUse con matcher TaskUpdate
post = hooks.setdefault('PostToolUse', [])
task_groups = [g for g in post if g.get('matcher') == 'TaskUpdate']
if not any(has_client_hook([g]) for g in task_groups):
    post.append({
        'matcher': 'TaskUpdate',
        'hooks': [{'type': 'command', 'command': cmd, 'timeout': 2}]
    })
    added.append('PostToolUse:TaskUpdate')

if added:
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    print('ADDED:' + ','.join(added))
else:
    print('EXISTS')
"@
$hookResult = & $venvPython -c $pyHook
if ($hookResult -like "ADDED:*") { OK "Hooks agregados: $($hookResult.Substring(6))" }
elseif ($hookResult -eq "EXISTS") { OK "Hooks ya estaban configurados" }
else { Warn "Estado raro: $hookResult" }

# --- 5. Sección "Feedback Audible" en CLAUDE.md ---------------------------
Step "Verificando CLAUDE.md..."
$claudeMdSection = Get-Content (Join-Path $root "claude-md-section.md") -Raw -ErrorAction SilentlyContinue
if (-not $claudeMdSection) {
    Warn "No se encontró claude-md-section.md (skipping)"
} else {
    if (Test-Path $claudeMd) {
        $current = Get-Content $claudeMd -Raw
        if ($current -match "Feedback Audible \(MCP ``tts``\)") {
            OK "Sección ya existe en CLAUDE.md"
        } else {
            Add-Content -Path $claudeMd -Value "`n$claudeMdSection"
            OK "Sección 'Feedback Audible' agregada a CLAUDE.md"
        }
    } else {
        Set-Content -Path $claudeMd -Value $claudeMdSection -Encoding UTF8
        OK "CLAUDE.md creado con sección 'Feedback Audible'"
    }
}

# --- 6. Arrancar el servidor ----------------------------------------------
Step "Arrancando servidor TTS en background..."
& (Join-Path $root "start.ps1")

# --- 7. Mensaje final -----------------------------------------------------
Write-Host ""
Write-Host "═══════════════════════════════════════════════════════════════" -ForegroundColor Green
Write-Host " ✓ Instalación completa" -ForegroundColor Green
Write-Host "═══════════════════════════════════════════════════════════════" -ForegroundColor Green
Write-Host ""
Write-Host "  Próximo paso: REINICIA Claude Code para que cargue el MCP 'tts'."
Write-Host ""
Write-Host "  Verificar servidor:    curl http://127.0.0.1:7777/health"
Write-Host "  Probar voz:            .\test-speak.ps1"
Write-Host "  Probar pitches:        & .\.venv\Scripts\python.exe .\test-pitch.py"
Write-Host "  Auto-arranque login:   ver README.md sección 'Auto-arranque'"
Write-Host ""
