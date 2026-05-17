"""Reemplaza cualquier hook que use 'python ...client.py' con el path
absoluto del python del venv, evitando depender de 'python' en PATH
(que en Windows puede ser el alias bloqueado del Microsoft Store).

Uso: python scripts/fix-hooks.py
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"
CLIENT = ROOT / "client.py"


def main() -> int:
    settings = Path(os.path.expanduser("~/.claude/settings.local.json"))
    if not settings.exists():
        print("no settings file"); return 0

    data = json.loads(settings.read_text(encoding="utf-8"))
    hooks = data.get("hooks", {})
    new_cmd = f'"{VENV_PY}" "{CLIENT}"'
    changed = []

    for group_name in ("Notification", "PostToolUse", "Stop"):
        for grp in hooks.get(group_name, []):
            for h in grp.get("hooks", []):
                cmd = h.get("command", "")
                if "client.py" in cmd and "tts-server" in cmd and cmd != new_cmd:
                    h["command"] = new_cmd
                    changed.append(group_name)

    if changed:
        settings.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print("FIXED:", ",".join(changed))
    else:
        print("OK (nothing to fix)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
