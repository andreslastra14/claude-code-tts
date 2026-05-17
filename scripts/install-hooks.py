"""Agrega hooks Notification y PostToolUse:TaskUpdate a ~/.claude/settings.local.json.

Uso: python scripts/install-hooks.py <client_command>
  donde <client_command> es el comando exacto a ejecutar en el hook,
  por ejemplo: python "C:/Users/andre/.claude/tts-server/client.py"
"""

import json
import os
import sys
from pathlib import Path


def has_client_hook(group_list: list) -> bool:
    for grp in group_list:
        for h in grp.get("hooks", []):
            cmd = h.get("command", "")
            if cmd.replace("\\", "/").endswith("client.py") or "tts-server" in cmd:
                return True
    return False


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: install-hooks.py <client_command>", file=sys.stderr)
        return 2

    cmd = sys.argv[1]
    settings = Path(os.path.expanduser("~/.claude/settings.local.json"))

    data = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    hooks = data.setdefault("hooks", {})
    added = []

    notif = hooks.setdefault("Notification", [])
    if not has_client_hook(notif):
        notif.append({"hooks": [{"type": "command", "command": cmd, "timeout": 2}]})
        added.append("Notification")

    post = hooks.setdefault("PostToolUse", [])
    task_groups = [g for g in post if g.get("matcher") == "TaskUpdate"]
    if not any(has_client_hook([g]) for g in task_groups):
        post.append({
            "matcher": "TaskUpdate",
            "hooks": [{"type": "command", "command": cmd, "timeout": 2}],
        })
        added.append("PostToolUse:TaskUpdate")

    if added:
        settings.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print("ADDED:" + ",".join(added))
    else:
        print("EXISTS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
