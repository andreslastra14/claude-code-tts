"""Cliente del hook TTS para Claude Code.

Genera narración contextual (~5-10 segundos por mensaje) basada en el evento
del hook. Diseñado para PreToolUse (anuncia antes de actuar) y Stop.

Variables de entorno:
- TTS_DISABLED=1   silencia el cliente
- TTS_SERVER_URL   default http://127.0.0.1:7777/speak
- TTS_CLIENT_TIMEOUT  default 0.4 (fire-and-forget, no bloquea Claude)
"""
from __future__ import annotations

import json
import os
import random
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SERVER_URL = os.environ.get("TTS_SERVER_URL", "http://127.0.0.1:7777/speak")
TIMEOUT = float(os.environ.get("TTS_CLIENT_TIMEOUT", "0.4"))
MAX_LEN = 280

# --- Frases de cierre (Stop) -----------------------------------------------

STOP_PHRASES = [
    "Listo Andrés, ya quedó. Cuando tengas un momento dale un vistazo y me dices qué piensas.",
    "Terminé con eso. Si quieres que ajuste algo me lo dices y lo cambiamos enseguida.",
    "Ya está hecho lo que me pediste. Échale un ojo cuando puedas.",
    "Listo, dejé todo arreglado. Si algo no te cuadra me avisas.",
    "Terminé por mi parte. Te paso la palabra por si quieres seguir con otra cosa.",
]

NOTIFY_PHRASES = [
    "Andrés, necesito que me ayudes con algo.",
    "Oye, ven un momento que ocupo algo de ti.",
    "Andrés, tengo una duda rápida antes de seguir.",
    "¿Me echas un ojo aquí un momento?",
    "Necesito tu input para poder continuar.",
    "Andrés, me detuve aquí porque ocupo algo tuyo.",
    "Oye, ¿podemos definir algo antes de avanzar?",
    "Necesito que me confirmes algo, ven cuando puedas.",
    "Andrés, te necesito un segundo para algo.",
    "Estoy esperando que me digas qué hacer.",
]

TASK_DONE_PHRASES = [
    "Listo un paso, sigo con lo siguiente.",
    "Eso ya quedó, voy con lo que falta.",
    "Otra menos, avanzando con el plan.",
    "Tarea hecha, sigo.",
    "Listo eso, paso al siguiente.",
    "Avanzando, ese punto ya está.",
    "Hecho, voy por el siguiente.",
    "Eso ya está, sigo en orden.",
]

SESSION_PHRASES = [
    "Sesión iniciada, lista para trabajar contigo.",
]

# --- Helpers de extracción -------------------------------------------------


def _short_path(p: str) -> str:
    """Devuelve solo el nombre del archivo, sin ruta."""
    if not p:
        return ""
    try:
        return Path(p).name
    except Exception:
        return p.split("/")[-1].split("\\")[-1]


def _summarize_bash(cmd: str, desc: str) -> str:
    """Frase natural para anunciar comandos shell — sin nombres técnicos."""
    if desc and len(desc) < 80:
        # La descripción que pone Claude suele ser conversacional ya
        return desc.rstrip(".") + "."
    cmd = (cmd or "").strip()
    if not cmd:
        return "Voy a correr algo en la terminal."
    first_word = cmd.split()[0] if cmd.split() else ""
    mappings = {
        "git": "Estoy moviendo cosas en el control de versiones.",
        "npm": "Voy a manejar paquetes del proyecto.",
        "pnpm": "Voy a manejar paquetes del proyecto.",
        "yarn": "Voy a manejar paquetes del proyecto.",
        "python": "Voy a correr un script para que haga lo suyo.",
        "python3": "Voy a correr un script para que haga lo suyo.",
        "pytest": "Voy a correr las pruebas para ver que todo siga bien.",
        "pip": "Voy a instalar algo que necesitamos.",
        "docker": "Voy a trabajar con contenedores.",
        "curl": "Voy a consultar algo en internet.",
        "ls": "Voy a echar un vistazo al directorio.",
        "mkdir": "Voy a armar una carpeta nueva.",
        "rm": "Voy a borrar algo, échale un ojo después por si acaso.",
        "mv": "Voy a mover algo de lugar.",
        "cp": "Voy a hacer una copia.",
    }
    return mappings.get(first_word, "Voy a correr un comando rápido.")


# --- Constructores de mensaje por evento -----------------------------------


EDIT_PHRASES = [
    "Voy a hacer unos ajustes para que esto quede como queremos.",
    "Estoy modificando el código para mejorar lo que tenemos.",
    "Voy a tocar algo aquí, ya casi.",
    "Estoy actualizando una parte para que funcione mejor.",
]

WRITE_PHRASES = [
    "Voy a crear algo nuevo, dame un segundo.",
    "Estoy armando un archivo nuevo para esto.",
    "Voy a dejar listo un archivo que necesitamos.",
]

READ_PHRASES = [
    "Déjame revisar algo para tener mejor contexto.",
    "Estoy echando un vistazo para entender bien el panorama.",
]


def _msg_pre_tool_use(event: dict) -> str:
    tool = event.get("tool_name", "")
    inp = event.get("tool_input", {}) or {}

    if tool in ("Edit", "MultiEdit"):
        return random.choice(EDIT_PHRASES)

    if tool == "Write":
        return random.choice(WRITE_PHRASES)

    if tool == "Bash":
        return _summarize_bash(inp.get("command", ""), inp.get("description", ""))

    if tool == "Read":
        return random.choice(READ_PHRASES)

    if tool in ("Grep", "Glob"):
        return ""  # demasiado frecuentes

    if tool == "TaskCreate":
        return "Voy a anotar esto en la lista para no perder el hilo."

    if tool in ("WebFetch", "WebSearch"):
        return "Déjame buscar algo rápido en internet para tener mejor contexto."

    if tool.startswith("mcp__"):
        return "Voy a usar una herramienta externa para esto."

    return ""  # tools no narrados


def _msg_post_tool_use(event: dict) -> str:
    """Solo narramos algunos PostToolUse — el resto sería ruido."""
    tool = event.get("tool_name", "")
    inp = event.get("tool_input", {}) or {}

    if tool == "TaskUpdate" and inp.get("status") == "completed":
        return random.choice(TASK_DONE_PHRASES)

    return ""


def build_message(event: dict) -> str:
    name = event.get("hook_event_name") or event.get("event") or ""

    if name == "Stop":
        return random.choice(STOP_PHRASES)

    if name == "Notification":
        # El campo `message` viene del sistema (ej. "Permission required for X").
        # Lo ignoramos porque suele ser técnico — usamos frases conversacionales.
        return random.choice(NOTIFY_PHRASES)

    if name == "PreToolUse":
        return _msg_pre_tool_use(event)

    if name == "PostToolUse":
        return _msg_post_tool_use(event)

    if name == "SessionStart":
        return random.choice(SESSION_PHRASES)

    if name == "SubagentStop":
        return "El subagente terminó su parte y me devuelve el control para continuar."

    return ""


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > MAX_LEN:
        text = text[: MAX_LEN - 1].rsplit(" ", 1)[0] + "."
    return text


def send(text: str) -> None:
    text = _clean(text)
    if not text:
        return
    payload = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(
        SERVER_URL,
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=TIMEOUT)
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        pass
    except Exception:
        pass


def main() -> int:
    if os.environ.get("TTS_DISABLED") == "1":
        return 0

    raw = sys.stdin.read().strip()
    if not raw:
        return 0
    try:
        event = json.loads(raw)
    except json.JSONDecodeError:
        return 0

    msg = build_message(event)
    if msg:
        send(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
