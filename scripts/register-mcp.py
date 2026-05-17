"""Registra el MCP server `tts` en ~/.claude.json.

Uso: python scripts/register-mcp.py <python_path> <mcp_server_path>
"""

import json
import os
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: register-mcp.py <python_path> <mcp_server_path>", file=sys.stderr)
        return 2

    venv_python, mcp_server = sys.argv[1], sys.argv[2]
    claude_json = Path(os.path.expanduser("~/.claude.json"))

    data = json.loads(claude_json.read_text(encoding="utf-8")) if claude_json.exists() else {}
    data.setdefault("mcpServers", {})["tts"] = {
        "type": "stdio",
        "command": venv_python,
        "args": [mcp_server],
        "env": {},
    }
    claude_json.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
