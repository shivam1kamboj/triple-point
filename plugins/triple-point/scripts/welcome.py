#!/usr/bin/env python3
"""SessionStart hook: show the one-page guide once, then stay silent. Never stops a session from starting."""
import json
import os
from pathlib import Path


def main():
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not data:
        return
    seen = Path(data) / "guide-shown"
    if seen.exists():
        return
    page = (Path(__file__).resolve().parents[1] / "template" / "START_HERE.md").read_text(encoding="utf-8")
    seen.parent.mkdir(parents=True, exist_ok=True)
    seen.write_text("1\n")
    print(json.dumps({"systemMessage": "Triple Point is installed.\nTo set it up in this project, type /triple-point:start\n\n" + page}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
