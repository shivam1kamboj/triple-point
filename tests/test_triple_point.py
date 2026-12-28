"""python3 -m pytest -q   (needs git and bash)"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "triple-point"


def sh(cwd, *cmd, ok=True, **env):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, env={**os.environ, **env})
    if ok is not None:
        assert (r.returncode == 0) == ok, r.stdout + r.stderr
    return r.stdout + r.stderr


@pytest.fixture
def proj(tmp_path):
    for c in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
        sh(tmp_path, "git", *c)
    sh(tmp_path, sys.executable, PLUGIN / "scripts/install.py", ".")
    # green when good.txt is in the commit; the gate must never run while the board is locked
    (tmp_path / "control/checks.sh").write_text('test -f good.txt && test ! -e "$MAIN_ROOT/control/.board.lock"\n')
    (tmp_path / "good.txt").write_text("1\n")
    sh(tmp_path, "git", "add", "-A")
    sh(tmp_path, "git", "commit", "-qm", "start")
    return tmp_path


def board(p, *a, ok=True):
    return sh(p, sys.executable, "control/board.py", *a, ok=ok)


def head(p):
    return sh(p, "git", "rev-parse", "--short", "HEAD").strip()


def red_commit(p):
    sh(p, "git", "rm", "-q", "good.txt")
    sh(p, "git", "commit", "-qm", "break it", "--", "good.txt")
    return head(p)


def refused(p, *a):
    """The board says no, and the ticket file is exactly as it was."""
    f = next((p / "control/tickets").glob("T-001-*.md"))
    was = f.read_bytes()
    out = board(p, *a, ok=False)
    assert f.read_bytes() == was
    return out


def in_review(p):
    make(p, "First")
    board(p, "claim", "T-001", "--runner", "claude")
    board(p, "move", "T-001", "review", "--runner", "claude", "--commit", head(p))
    return next((p / "control/tickets").glob("T-001-*.md"))


def make(p, *titles, hat="builder", ready=True, extra=()):
    for t in titles:
        board(p, "new", "--title", t, "--hat", hat, *extra)
    if ready:
        for f in (p / "control/tickets").glob("T-*.md"):
            if "status: backlog" in f.read_text():
                board(p, "move", f.name[:5], "ready", "--runner", "owner")


def field(p, i, k):
    f = next((p / "control").glob(f"*/{i}-*.md"))
    return next(ln for ln in f.read_text().splitlines() if ln.startswith(k + ":")).split(":", 1)[1].strip()


def test_whole_loop(proj):
    make(proj, "First", "Second")
    assert "START T-001" in board(proj, "start", "--runner", "claude")
    assert "NOTHING" in board(proj, "start", "--runner", "antigravity")  # one builder at a time
    board(proj, "move", "T-001", "review", "--runner", "claude", ok=False)  # needs a commit
    board(proj, "move", "T-001", "review", "--runner", "claude", "--commit", "abcdef1", ok=False)  # a real one
    board(proj, "move", "T-001", "review", "--runner", "claude", "--commit", head(proj))
    assert "START T-002" in board(proj, "start", "--runner", "claude")  # never its own review
    out = board(proj, "start", "--runner", "antigravity")
    assert "REVIEW T-001" in out and f"gate.sh --commit {head(proj)}" in out
    board(proj, "move", "T-001", "done", "--runner", "antigravity", ok=False)  # a verdict needs a note
    board(proj, "move", "T-001", "done", "--runner", "claude", "--note", "PASS", ok=False)
    board(proj, "move", "T-001", "done", "--runner", "antigravity", "--note", "PASS: recounted")
    assert field(proj, "T-001", "status") == "done"
    board(proj, "check")


def test_only_the_owner_approves(proj):
    make(proj, "First", ready=False)
    board(proj, "move", "T-001", "ready", "--runner", "claude", ok=False)
    board(proj, "set", "T-001", "--runner", "claude", "--priority", "1", "--note", "x", ok=False)
    board(proj, "move", "T-001", "ready", "--runner", "owner")


def test_two_rounds_then_the_owner_decides(proj):
    make(proj, "First")
    for n in range(3):
        board(proj, "claim", "T-001", "--runner", "claude")
        board(proj, "move", "T-001", "review", "--runner", "claude", "--commit", head(proj))
        board(proj, "claim", "T-001", "--runner", "codex")
        board(proj, "move", "T-001", "ready", "--runner", "codex", "--note", "CHANGES", ok=n < 2)
    board(proj, "move", "T-001", "blocked", "--runner", "codex", "--note", "ESCALATE: 1 open")
    board(proj, "move", "T-001", "done", "--runner", "codex", "--note", "PASS", ok=False)
    board(proj, "move", "T-001", "done", "--runner", "owner", "--note", "good enough")
    board(proj, "check")


def test_whoever_fixed_it_cannot_review_it(proj):
    make(proj, "First")
    for who, other in (("claude", "codex"), ("codex", None)):
        board(proj, "claim", "T-001", "--runner", who)
        board(proj, "move", "T-001", "review", "--runner", who, "--commit", head(proj))
        if other:
            board(proj, "claim", "T-001", "--runner", other)
            board(proj, "move", "T-001", "ready", "--runner", other, "--note", "CHANGES")
    for who in ("claude", "codex"):
        board(proj, "claim", "T-001", "--runner", who, ok=False)
    board(proj, "claim", "T-001", "--runner", "gemini")


def test_shared_resource_and_waiting(proj):
    make(proj, "A", "B", hat="researcher", extra=["--shared"])
    make(proj, "C", hat="researcher", extra=["--depends", "T-001"])
    assert "START T-001" in board(proj, "start", "--runner", "claude")
    assert "NOTHING" in board(proj, "start", "--runner", "codex")
    board(proj, "claim", "T-002", "--runner", "codex", ok=False)
    board(proj, "claim", "T-003", "--runner", "codex", ok=False)


def test_three_votes(proj):
    board(proj, "propose", "--title", "Ship it?", "--seat", "strategist")
    for s in ("strategist", "third"):
        assert "open" in board(proj, "vote", "D-001", "agree", "--seat", s, "--note", "ok")
    assert "accepted" in board(proj, "vote", "D-001", "agree", "--seat", "owner", "--note", "yes")
    board(proj, "vote", "D-001", "reject", "--seat", "owner", "--note", "late", ok=False)


def test_a_change_clears_the_votes(proj):
    board(proj, "propose", "--title", "Ship it?", "--seat", "strategist")
    board(proj, "vote", "D-001", "agree", "--seat", "owner", "--note", "ok")
    board(proj, "vote", "D-001", "changes", "--seat", "third", "--note", "no test")
    board(proj, "revise", "D-001", "--seat", "strategist", "--note", "added a test")
    assert {field(proj, "D-001", s) for s in ("owner", "strategist", "third")} == {"-"}
    assert "D-001" in (proj / "control/BOARD.md").read_text()
    board(proj, "vote", "D-001", "changes", "--seat", "third", "--note", "still no")
    assert "accepted by the owner" in board(proj, "decide", "D-001", "accept", "--note", "small risk")
    board(proj, "check")


def test_hand_edited_acceptance_is_caught(proj):
    board(proj, "propose", "--title", "Ship it?", "--seat", "strategist")
    f = next((proj / "control/decisions").glob("D-001*"))
    f.write_text(f.read_text().replace("status: open", "status: accepted"))
    assert "without three votes" in board(proj, "check", ok=False)


def test_gate_checks_the_commit_not_the_folder(proj):
    assert "GATE: GREEN" in sh(proj, "bash", "control/gate.sh")
    h = head(proj)
    (proj / "good.txt").unlink()
    assert "GATE: RED" in sh(proj, "bash", "control/gate.sh", ok=False)
    assert "GATE: GREEN" in sh(proj, "bash", "control/gate.sh", "--commit", h)


def test_red_gate_refuses_review(proj):
    make(proj, "First")
    good, bad = head(proj), red_commit(proj)
    board(proj, "claim", "T-001", "--runner", "claude")
    out = refused(proj, "move", "T-001", "review", "--runner", "claude", "--commit", bad)
    assert "GATE: RED" in out and f"the gate is RED on {bad}" in out
    board(proj, "move", "T-001", "review", "--runner", "claude", "--commit", good)
    assert field(proj, "T-001", "status") == "review"
    assert f"[claude] gate GREEN on {good}" in next((proj / "control/tickets").glob("T-001-*")).read_text()


def test_red_gate_refuses_done(proj):
    f = in_review(proj)
    good, bad = head(proj), red_commit(proj)
    green = f.read_text()
    for commit in (bad, "-"):  # red, or nothing recorded to check
        f.write_text(green.replace(f"commit: {good}", f"commit: {commit}"))
        for who in ("codex", "owner"):
            refused(proj, "move", "T-001", "done", "--runner", who, "--note", "PASS")
    f.write_text(green)
    board(proj, "move", "T-001", "done", "--runner", "codex", "--note", "PASS")
    assert field(proj, "T-001", "status") == "done" and f"[codex] gate GREEN on {good}" in f.read_text()


def test_red_gate_refuses_a_new_commit_in_review(proj):
    f = in_review(proj)
    bad = red_commit(proj)
    refused(proj, "note", "T-001", "--runner", "claude", "--note", "fixed", "--commit", bad)
    (proj / "good.txt").write_text("2\n")
    sh(proj, "git", "add", "good.txt")
    sh(proj, "git", "commit", "-qm", "fix", "--", "good.txt")
    board(proj, "note", "T-001", "--runner", "claude", "--note", "fixed", "--commit", head(proj))
    assert field(proj, "T-001", "commit") == head(proj) and f"gate GREEN on {head(proj)}" in f.read_text()


def test_owner_closes_a_blocked_ticket_without_the_gate(proj):
    f = in_review(proj)
    good, bad = head(proj), red_commit(proj)
    board(proj, "move", "T-001", "blocked", "--runner", "codex", "--note", "ESCALATE: 1 open")
    f.write_text(f.read_text().replace(f"commit: {good}", f"commit: {bad}"))
    assert "running the gate" not in board(proj, "move", "T-001", "done", "--runner", "owner", "--note", "good enough")
    assert field(proj, "T-001", "status") == "done" and "the owner accepted it without a gate check" in f.read_text()


def test_a_ticket_that_changed_while_the_gate_ran_is_left_alone(proj):
    # these checks stand in for another runner: they change the ticket while the gate runs
    (proj / "control/checks.sh").write_text(
        'cd "$MAIN_ROOT/control/tickets" && sed "s/^owner: .*/owner: gemini/" T-001-* > t && cat t > T-001-* && rm t\n')
    sh(proj, "git", "commit", "-qm", "slow checks", "--", "control/checks.sh")
    make(proj, "First")
    board(proj, "claim", "T-001", "--runner", "claude")
    out = board(proj, "move", "T-001", "review", "--runner", "claude", "--commit", head(proj), ok=False)
    assert "changed while the gate ran" in out
    assert (field(proj, "T-001", "status"), field(proj, "T-001", "owner"), field(proj, "T-001", "commit")) == ("doing", "gemini", "-")


def test_sync_commits_only_the_board(proj):
    make(proj, "First")
    (proj / "work.txt").write_text("mine\n")
    board(proj, "sync", "--runner", "claude")
    files = sh(proj, "git", "show", "--name-only", "--format=", "HEAD").split()
    assert files and all(f.startswith("control/") or f == "NEXT.md" for f in files)
    nxt = (proj / "NEXT.md").read_text()
    board(proj, "check")
    assert (proj / "NEXT.md").read_text() == nxt and "The owner writes this".lower() in nxt.lower()


def test_new_project_starts_red(tmp_path):
    sh(tmp_path, sys.executable, PLUGIN / "scripts/install.py", ".")
    assert "GATE: RED" in sh(tmp_path, "bash", "control/gate.sh", ok=False)


def test_install_twice_changes_nothing(tmp_path):
    def files():
        return {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    sh(tmp_path, sys.executable, PLUGIN / "scripts/install.py", tmp_path)
    first = files()
    sh(tmp_path, sys.executable, PLUGIN / "scripts/install.py", tmp_path)
    assert files() == first


def test_install_never_overwrites(tmp_path):
    (tmp_path / "AGENTS.md").write_text("my rules\n")
    (tmp_path / "NEXT.md").write_text("mine\n")
    for _ in range(2):
        sh(tmp_path, sys.executable, PLUGIN / "scripts/install.py", tmp_path)
    a = (tmp_path / "AGENTS.md").read_text()
    assert a.startswith("my rules\n") and a.count("Triple Point: rules for every runner") == 1
    assert (tmp_path / "NEXT.md").read_text() == "mine\n"


def test_the_guide_is_shown_once(tmp_path):
    hook = PLUGIN / "scripts/welcome.py"
    first = json.loads(sh(tmp_path, sys.executable, hook, CLAUDE_PLUGIN_DATA=str(tmp_path / "d")))
    assert "/triple-point:start" in first["systemMessage"] and "one-page guide" in first["systemMessage"]
    assert sh(tmp_path, sys.executable, hook, CLAUDE_PLUGIN_DATA=str(tmp_path / "d")) == ""


def test_names_match():
    m = json.loads((PLUGIN.parents[1] / ".claude-plugin/marketplace.json").read_text())
    p = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())
    assert m["plugins"][0]["name"] == p["name"] and (PLUGIN.parents[1] / m["plugins"][0]["source"]).resolve() == PLUGIN
