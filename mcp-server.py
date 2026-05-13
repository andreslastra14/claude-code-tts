"""MCP server `tts` para Claude Code.

Expone una sola tool: `say(text)`. Claude la invoca con un resumen
contextual y conversacional de lo que acaba de hacer (1-2 oraciones,
~10 segundos hablado, ~25-30 palabras).

El server simplemente reenvía a http://127.0.0.1:7777/speak (TTS server
local que ya está corriendo en background).

Registrar en ~/.claude.json bajo `mcpServers.tts` con:
    {
      "type": "stdio",
      "command": "C:\\Users\\andre\\.claude\\tts-server\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Users\\andre\\.claude\\tts-server\\mcp-server.py"]
    }
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from mcp.server.fastmcp import FastMCP

TTS_URL = os.environ.get("TTS_SERVER_URL", "http://127.0.0.1:7777/speak")
TIMEOUT = float(os.environ.get("TTS_CLIENT_TIMEOUT", "1.5"))

mcp = FastMCP("tts")


@mcp.tool()
def say(text: str) -> str:
    """Reproduce en voz alta un resumen breve y conversacional en español.

    Úsalo para narrar al usuario lo que acabas de hacer o lo que vas a hacer
    en cada bloque significativo de trabajo. Mantén el mensaje corto:
    1-2 oraciones, máximo ~30 palabras (~10 segundos hablado), tono natural.

    Cuándo invocar:
    - Al terminar un bloque importante de trabajo (resumen de qué se logró).
    - Antes de iniciar una serie larga de pasos (anuncio del plan).
    - Cuando un proceso largo termina y el usuario podría estar en otra ventana.

    Cuándo NO invocar:
    - Para cada Edit/Read/Bash individual.
    - Si el resumen sería trivial o repetitivo del anterior.
    - Mientras el usuario te está respondiendo activamente.

    Args:
        text: Frase en español, conversacional, sin nombres técnicos de
              archivos ni números de línea. Habla del "qué se logró", no del
              "cómo técnicamente". Máximo ~30 palabras.

    Returns:
        Estado de la operación: "spoken", "queued", "deduped" o un error.
    """
    text = (text or "").strip()
    if not text:
        return "empty"

    payload = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(
        TTS_URL,
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return str(body.get("result", "ok"))
    except urllib.error.URLError as e:
        return f"server_unreachable: {e.reason}"
    except (TimeoutError, ConnectionError) as e:
        return f"timeout: {e}"
    except Exception as e:
        return f"error: {type(e).__name__}: {e}"


if __name__ == "__main__":
    mcp.run()
