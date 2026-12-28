#!/usr/bin/env python3
"""Put the Triple Point files into a project. Never overwrites a file that is already there.

    python3 install.py [project folder]        (default: the current folder)

Without Claude Code it works the same way: clone the repository and run this script.
"""
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "template"
MARK = "<!-- triple-point -->"


def install(target: Path):
    done, kept = [], []
    for src in sorted(TEMPLATE.rglob("*")):
        if not src.is_file() or "__pycache__" in src.parts:
            continue
        rel = src.relative_to(TEMPLATE)
        dst, text = target / rel, src.read_text(encoding="utf-8")
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            if rel.name == "AGENTS.md":  # our mark, so a second install does not add the rules again
                text = f"{MARK}\n{text}"
            dst.write_text(text, encoding="utf-8")
            if dst.suffix == ".sh":
                dst.chmod(0o755)
            done.append(str(rel))
        elif rel.name in ("AGENTS.md", "CLAUDE.md"):  # these belong to the project: add our part at the end, once
            old = dst.read_text(encoding="utf-8")
            if MARK in old or (rel.name == "CLAUDE.md" and "@AGENTS.md" in old):
                kept.append(str(rel))
            else:
                dst.write_text(old.rstrip("\n") + f"\n\n{MARK}\n{text}", encoding="utf-8")
                done.append(f"{rel} (added at the end)")
        else:
            kept.append(str(rel))
    return done, kept


def main():
    target = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    if not target.is_dir():
        sys.exit(f"not a folder: {target}")
    done, kept = install(target)
    print(f"Triple Point in {target}")
    for x in done:
        print("  added ", x)
    for x in kept:
        print("  kept  ", x, "(already there)")
    if not (target / ".git").exists():
        print("NEXT: run `git init` here. Reviews check a commit, so the project needs git.")
    print("NEXT: put your test command in control/checks.sh, and your goal in control/GOAL.md. Guide: START_HERE.md")


if __name__ == "__main__":
    main()
