# 🔊 Claude Code TTS — Feedback Audible Conversacional

Convierte a Claude Code en un colega que **te habla**. En vez de leer el chat
mientras programas, escuchas un resumen breve y conversacional al inicio, en
medio y al final de cada bloque de trabajo — incluso si estás en otra ventana.

```
Tú: "Refactoriza el módulo de auth"
🔊  "Listo, déjame ver. Voy a empezar por entender la estructura, después separo
     la validación, y al final actualizo los tests. Arranco."
     [trabajo silencioso por unos minutos]
🔊  "Oye, vi que ya tenías un helper en otro lado, lo voy a reutilizar."
     [más trabajo]
🔊  "Listo, quedó refactorizado y los tests siguen verdes. Échale un ojo cuando puedas."
```

## ¿Cómo funciona?

```
┌────────────┐   stdio JSON-RPC   ┌──────────────┐   POST /speak    ┌──────────────┐
│ Claude     │ ─── MCP `tts` ───► │ mcp-server.py│ ───────────────► │  server.py   │
│ Code       │                    │              │                  │  FastAPI +   │
│ (decide    │   stdin JSON       │  client.py   │   POST /speak    │  Edge-TTS    │
│  cuándo y  │ ─── hooks ──────► │  (fallback)  │ ───────────────► │  (Salomé CO) │
│  qué decir)│                    └──────────────┘                  └──────┬───────┘
└────────────┘                                                              │
                                                                            ▼
                                                                       🔊 sounddevice
```

- **MCP `tts.say(text)`** → Claude lo invoca con un resumen contextual real.
- **Hook `Notification`** → cuando Claude pide tu atención.
- **Servidor TTS** → corre en `127.0.0.1:7777`, voz neuronal Edge-TTS gratis.

## Instalación (1 minuto)

Requisitos: Windows + PowerShell + Python 3.10+ + Claude Code.

```powershell
git clone https://github.com/andreslastra14/claude-code-tts.git "$HOME\.claude\tts-server"
cd "$HOME\.claude\tts-server"
.\install.ps1
```

El instalador hace **todo**:
- Crea venv + instala Edge-TTS
- Registra el MCP `tts` en `~/.claude.json`
- Agrega hook `Notification` a `~/.claude/settings.local.json`
- Inserta la sección "Feedback Audible" en `~/.claude/CLAUDE.md`
- Arranca el servidor en background

**Después: reinicia Claude Code** una vez para que cargue el MCP `tts`.

## Configuración por defecto

| Parámetro | Valor | Cómo cambiarlo |
|---|---|---|
| Voz | `es-CO-SalomeNeural` (femenina, colombiana) | Editar `DEFAULT_VOICE` en `server.py` |
| Velocidad | `+25%` | Env `TTS_RATE` (rango `-50%` a `+100%`) |
| Tono | `-12Hz` (cálido) | Env `TTS_PITCH` (rango `-50Hz` a `+50Hz`) |
| Volumen | `+0%` | Env `TTS_VOLUME` (rango `-50%` a `+50%`) |
| Puerto | `7777` | Editar `PORT` en `server.py` |

### Probar otras voces

```powershell
# Listar todas las voces en español
& .\.venv\Scripts\python.exe -c "import asyncio, edge_tts; asyncio.run((async lambda: [print(v['ShortName'], v['Gender'], v['Locale']) for v in await edge_tts.list_voices() if v['Locale'].startswith('es')])())"

# Probar 5 pitches espaciados (-12, -6, 0, +6, +12 Hz)
& .\.venv\Scripts\python.exe .\test-pitch.py
```

Recomendaciones:
- 🇲🇽 `es-MX-DaliaNeural` — femenina mexicana, neutra
- 🇨🇴 `es-CO-SalomeNeural` — femenina colombiana, cálida (default)
- 🇪🇸 `es-ES-ElviraNeural` — femenina castellana
- 🇦🇷 `es-AR-ElenaNeural` — femenina rioplatense

## Uso diario

Una vez instalado, no haces nada. En cada nueva sesión de Claude Code:
1. El servidor TTS corre en background.
2. Claude lee la guía en tu `CLAUDE.md` y decide cuándo hablar.
3. Tú escuchas conversación, no notificaciones.

Verificar que está vivo:
```powershell
curl http://127.0.0.1:7777/health     # {"status":"ok","engine":"edge",...}
```

Si no responde:
```powershell
~/.claude/tts-server/start.ps1
```

## Auto-arranque al login (recomendado)

```powershell
$action  = New-ScheduledTaskAction -Execute "powershell.exe" `
            -Argument "-WindowStyle Hidden -File `"$HOME\.claude\tts-server\start.ps1`""
$trigger = New-ScheduledTaskTrigger -AtLogOn
Register-ScheduledTask -TaskName "ClaudeTTS" -Action $action -Trigger $trigger -RunLevel Highest
```

Quitar:
```powershell
Unregister-ScheduledTask -TaskName "ClaudeTTS" -Confirm:$false
```

## Comandos útiles

| Acción | Comando |
|---|---|
| Arrancar servidor | `~/.claude/tts-server/start.ps1` |
| Parar servidor | `~/.claude/tts-server/stop.ps1` |
| Probar frase | `~/.claude/tts-server/test-speak.ps1 "Hola mundo"` |
| Ver logs | `Get-Content ~/.claude/tts-server/server.log -Tail 30 -Wait` |
| Silenciar temporal | `$env:TTS_DISABLED = "1"` (en la sesión) |
| Vaciar cola actual | `curl -X POST http://127.0.0.1:7777/stop` |

## Variables de entorno

| Variable | Default | Descripción |
|---|---|---|
| `TTS_DISABLED` | _(off)_ | `1` para silenciar el cliente |
| `TTS_ENGINE` | _(auto)_ | `edge` o `chatterbox` |
| `TTS_RATE` | `+25%` | Velocidad de voz |
| `TTS_PITCH` | `-12Hz` | Tono |
| `TTS_VOLUME` | `+0%` | Volumen |
| `TTS_SERVER_URL` | `http://127.0.0.1:7777/speak` | URL del servidor |
| `TTS_CLIENT_TIMEOUT` | `0.4` | Timeout fire-and-forget del hook (segundos) |

## Endpoints HTTP

- `GET /health` → `{"status":"ok","engine":"edge","queue_size":0}`
- `POST /speak` body `{"text":"...", "voice":"opcional"}` → `202`
- `POST /stop` → vacía cola y silencia reproducción actual

## Clonar tu propia voz (opcional, ~3GB)

Para usar [Chatterbox](https://github.com/resemble-ai/chatterbox) y que hable
con tu voz real:

```powershell
& .\.venv\Scripts\pip.exe install -r requirements-chatterbox.txt
# Graba 6-10s de tu voz hablando natural, guarda como WAV en:
#   voices/default.wav
.\stop.ps1; .\start.ps1
```

⚠️ Chatterbox requiere Python 3.9–3.12. En Python 3.13 puede fallar — el
servidor cae automáticamente a Edge-TTS.

## Troubleshooting

| Síntoma | Solución |
|---|---|
| No suena nada | `curl http://127.0.0.1:7777/health` — si no responde, `.\start.ps1` |
| Claude no usa `mcp__tts__say` | Reiniciar Claude Code; verificar `~/.claude.json` tiene `mcpServers.tts` |
| Hook bloquea Claude | Cliente tiene timeout 0.4s + hook timeout 2s; revisar `server.log.err` |
| Frases muy seguidas | Dedupe de 3s + cola max 5 ya filtra; si pasa, revisar guía en `CLAUDE.md` |
| Voz robótica/lenta | Ajustar `TTS_RATE`/`TTS_PITCH` y reiniciar servidor |

## Estructura del repo

```
claude-code-tts/
├── server.py                    # FastAPI + Edge-TTS + cola
├── mcp-server.py                # MCP server (tool `say`)
├── client.py                    # Cliente del hook Notification
├── requirements.txt             # Edge-TTS + FastAPI + audio
├── requirements-chatterbox.txt  # Opcional: clonación de voz
├── install.ps1                  # Instalador one-shot
├── start.ps1 / stop.ps1         # Control del servidor
├── test-speak.ps1               # Prueba rápida
├── test-pitch.py                # Compara 5 pitches
├── claude-md-section.md         # Guía conversacional para CLAUDE.md
├── voices/                      # Muestras para clonar voz (gitignored)
└── README.md
```

## Licencia

MIT — ver [LICENSE](./LICENSE).
