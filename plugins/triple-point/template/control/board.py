#!/usr/bin/env python3
"""The board. It hands out the work, keeps the rules, and counts the votes. Python 3.9+, nothing to install.

Runners
    start --runner R                          pick R's work and claim it (what "Resume from NEXT.md" runs)
    next  --runner R                          show what start would pick
    claim T-001 --runner R
    move  T-001 review --runner R --commit H --note "..."
    note  T-001 --runner R --note "..." [--commit H]
    sync  --runner R                          commit the board files
Owner (or the strategist, when the owner says so)
    new   --title "..." --hat builder [--shared] [--priority 5] [--depends T-001]
    move  T-001 ready --runner owner
    set   T-001 --runner owner --note "why" [--depends "T-002"] [--hat h] [--priority n]
Board members
    propose --title "..." --seat strategist
    vote    D-001 agree|changes|reject --seat owner|strategist|third --note "..."
    revise  D-001 --seat strategist --note "what changed"        (clears the votes)
    decide  D-001 accept|reject --note "..."                      (owner only, when the board can't agree)
    check                                     check everything and write control/BOARD.md

A ticket goes to review, and from review to done, only when control/gate.sh is green on its commit. The tool runs the gate itself.

The tool trusts the names it is given. It keeps honest runners in order; it is not a security control.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys
import time
from pathlib import Path

STATUSES = ["doing", "review", "ready", "blocked", "backlog", "done"]
HATS = ["builder", "researcher"]
OWNERS = {"owner", "strategist"}
SEATS = ["owner", "strategist", "third"]
VOTES = ["agree", "changes", "reject"]
MAX_ROUNDS = 2
T_FIELDS = ["id", "title", "status", "hat", "priority", "owner", "built_by", "reviewer", "commit", "shared", "depends", "updated"]
D_FIELDS = ["id", "title", "status", "by"] + SEATS + ["updated"]
NONE = "-"
BEGIN, END = "<!-- board-status: written by control/board.py -->", "<!-- /board-status -->"
T_BODY = """
## Goal
{title}

## Done when
- [ ] ...

## Context
- ...

## Handoff
_What the next runner needs to know. Keep it current._

## Review
_By a runner that did not build it: PASS, or numbered findings._
"""
D_BODY = """
## Question
{title}

## Proposal
...

## Why
- ...

## What could be wrong with this
- ...

## Findings
_From the other seats. Only what would change the decision, with evidence._
"""


def root():
    return Path(os.environ["TRIPLE_POINT_ROOT"]).resolve() if os.environ.get("TRIPLE_POINT_ROOT") else Path(__file__).resolve().parents[1]


class Lock:
    """Two runners can't change the board at the same moment. A lock older than 60 s is stale."""

    def __enter__(self):
        self.path, deadline = root() / "control" / ".board.lock", time.time() + 15
        while True:
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > 60:
                        self.path.unlink()
                        continue
                except FileNotFoundError:
                    continue
                if time.time() > deadline:
                    sys.exit("the board is busy; try again")
                time.sleep(0.2)

    def __exit__(self, *_):
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass


class Doc:
    """A text file with a small header between two '---' lines: a ticket or a decision."""

    def __init__(self, path, fields, meta=None, body=""):
        self.path, self.fields, self.meta, self.body = path, fields, meta, body
        if meta is None:
            m = re.match(r"^---\n(.*?)\n---\n(.*)$", path.read_text(encoding="utf-8"), re.S)
            if not m:
                sys.exit(f"{path.name}: no header between '---' lines")
            pairs = (ln.partition(":") for ln in m.group(1).splitlines() if ln.strip())
            self.meta, self.body = {k.strip(): v.strip() for k, _, v in pairs}, m.group(2)

    def __getitem__(self, k):
        return self.meta.get(k) or NONE

    def __setitem__(self, k, v):
        self.meta[k] = str(v)

    def names(self, k):
        return [x.strip() for x in self[k].split(",") if x.strip(" -")]

    @property
    def order(self):
        return (int(self["priority"]) if self["priority"].isdigit() else 99, self["id"])

    def log(self, who, text):
        if "\n## Log" not in self.body:
            self.body = self.body.rstrip("\n") + "\n\n## Log\n"
        line = " ".join(text.split())
        self.body = self.body.rstrip("\n") + f"\n- {dt.datetime.now():%Y-%m-%d %H:%M} [{who}] {line}\n"
        self["updated"] = dt.date.today().isoformat()

    def save(self):
        head = "\n".join(f"{k}: {self[k]}" for k in self.fields + [k for k in self.meta if k not in self.fields])
        self.path.write_text(f"---\n{head}\n---\n{self.body}", encoding="utf-8")


def load(kind="T"):
    d, f = ("tickets", T_FIELDS) if kind == "T" else ("decisions", D_FIELDS)
    return [Doc(p, f) for p in sorted((root() / "control" / d).glob(f"{kind}-*.md"))]


def find(docs, i):
    for d in docs:
        if d["id"] == i.upper():
            return d
    sys.exit(f"no {i.upper()}")


def create(kind, title, meta, body):
    folder = root() / "control" / ("tickets" if kind == "T" else "decisions")
    folder.mkdir(parents=True, exist_ok=True)
    n = max([int(d["id"][2:]) for d in load(kind)] or [0]) + 1
    title = " ".join(title.split())
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-")
    i = f"{kind}-{n:03d}"
    d = Doc(folder / f"{i}-{slug or 'x'}.md", T_FIELDS if kind == "T" else D_FIELDS, {"id": i, "title": title, **meta}, body.format(title=title))
    return d


# --- rules -----------------------------------------------------------------------------------------
def holder(ts, test):
    return next((t for t in ts if t["status"] == "doing" and test(t)), None)


def shared_holder(ts):
    return holder(ts, lambda t: t["shared"] == "yes")


def builder_holder(ts):
    return holder(ts, lambda t: t["hat"] == "builder")


def deps_done(t, ts):
    st = {x["id"]: x["status"] for x in ts}
    return all(st.get(d) == "done" for d in t.names("depends"))


def problems(ts, ds):
    out, ids, held = [], [t["id"] for t in ts], {}
    for t in ts:
        i = t["id"]
        if ids.count(i) > 1:
            out.append(f"duplicate id {i}")
        if not t.path.name.startswith(i + "-"):
            out.append(f"{t.path.name}: the file name must start with {i}")
        if t["status"] not in STATUSES:
            out.append(f"{i}: unknown status {t['status']}")
        if t["hat"] not in HATS:
            out.append(f"{i}: unknown hat {t['hat']}")
        if t["status"] == "doing" and t["owner"] == NONE:
            out.append(f"{i}: doing, but nobody holds it")
        if t["reviewer"] in t.names("built_by"):
            out.append(f"{i}: {t['reviewer']} reviewed its own work")
        if t["status"] == "done" and t["reviewer"] == NONE:
            out.append(f"{i}: done without a review")
        out += [f"{i}: waits for unknown {d}" for d in t.names("depends") if d not in ids]
        if t["owner"] != NONE and t["status"] in ("doing", "review"):
            held.setdefault(t["owner"], []).append(i)
    out += [f"{r} holds {len(x)} tickets: {', '.join(x)}" for r, x in held.items() if len(x) > 1]
    for name, test in (("builders", lambda t: t["hat"] == "builder"), ("users of the shared resource", lambda t: t["shared"] == "yes")):
        x = [t["id"] for t in ts if t["status"] == "doing" and test(t)]
        if len(x) > 1:
            out.append(f"two {name} at once: {', '.join(x)}")
    for d in ds:
        if d["status"] not in ("open", "accepted", "rejected"):
            out.append(f"{d['id']}: unknown status {d['status']}")
        if d["status"] == "accepted" and "decided by the owner" not in d.body and any(d[s] != "agree" for s in SEATS):
            out.append(f"{d['id']}: accepted without three votes")
    return out


# --- pages -----------------------------------------------------------------------------------------
def write_board(ts=None, ds=None):
    ts, ds = ts or load("T"), ds or load("D")
    s = shared_holder(ts)
    L = ["# Board", "", "Written by `control/board.py`. Do not edit by hand.", ""]
    opened = [d for d in ds if d["status"] == "open"]
    L += ["## Decisions waiting for votes", ""]
    if opened:
        L += ["| ID | Question | Owner | Strategist | Third seat |", "|---|---|---|---|---|"]
        L += [f"| [{d['id']}](decisions/{d.path.name}) | {d['title']} | " + " | ".join(d[x] for x in SEATS) + " |" for d in opened] + [""]
    else:
        L += ["_none_", ""]
    names = {"doing": "Doing", "review": "Review (by a runner that did not build it)", "ready": "Ready (approved; top first)",
             "blocked": "Blocked (the owner decides)", "backlog": "Backlog (waits for the owner's go)", "done": "Done (latest 10)"}
    for st in STATUSES:
        g = sorted((t for t in ts if t["status"] == st), key=lambda t: t.order)
        if st == "done":
            g = sorted(g, key=lambda t: (t["updated"], t["id"]), reverse=True)[:10]
        L += [f"## {names[st]}", ""]
        if not g:
            L += ["_none_", ""]
            continue
        L += ["| ID | Title | Hat | Held by | Built by | Reviewer | Shared | Waits for |", "|---|---|---|---|---|---|---|---|"]
        L += [f"| [{t['id']}](tickets/{t.path.name}) | {t['title']} | {t['hat']} | {t['owner']} | {t['built_by']} | {t['reviewer']} | "
              f"{'yes' if t['shared'] == 'yes' else ''} | {', '.join(t.names('depends'))} |" for t in g] + [""]
    bad = problems(ts, ds)
    if bad:
        L += ["## Problems", ""] + [f"- {p}" for p in bad] + [""]
    (root() / "control" / "BOARD.md").write_text("\n".join(L), encoding="utf-8")

    def ids(st):
        return ", ".join(t["id"] + (f" ({t['owner']})" if t["owner"] != NONE else "") for t in sorted(ts, key=lambda t: t.order) if t["status"] == st) or "none"
    block = (f"{BEGIN}\n**Now:** doing: {ids('doing')} · review: {ids('review')} · ready: {ids('ready')} · blocked: {ids('blocked')} · "
             f"votes needed: {', '.join(d['id'] for d in opened) or 'none'} · shared resource: {s['owner'] + ' (' + s['id'] + ')' if s else 'free'}\n{END}")
    f = root() / "NEXT.md"
    if f.exists():
        t = f.read_text(encoding="utf-8")
        if BEGIN in t and END in t:
            t = t[:t.index(BEGIN)] + block + t[t.index(END) + len(END):]
        else:
            first, _, rest = t.partition("\n")
            t = f"{first}\n\n{block}\n{rest}" if first.startswith("# ") else f"{block}\n\n{t}"
        f.write_text(t, encoding="utf-8")


# --- runners ---------------------------------------------------------------------------------------
def runner(a):
    if not a.runner or not re.match(r"^[a-z][a-z0-9-]{1,30}$", a.runner):
        sys.exit("give --runner as one lowercase word, for example claude, antigravity, codex, owner")
    return a.runner


def commit_ok(c):
    if not re.match(r"^[0-9a-f]{7,40}$", c):
        return False
    if not (root() / ".git").exists():
        return False
    return subprocess.run(["git", "-C", str(root()), "cat-file", "-e", c + "^{commit}"], capture_output=True).returncode == 0


def gate(commit):
    """Run the project's gate on exactly this commit; stop here if it is red. Never call this inside Lock: tests can be slow."""
    if commit == NONE:
        sys.exit("no commit is recorded, so the gate has nothing to check")
    print(f"running the gate on {commit} (as long as your tests take) ...", flush=True)
    try:
        p = subprocess.run(["bash", str(root() / "control" / "gate.sh"), "--commit", commit], cwd=root(), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    except OSError as e:
        sys.exit(f"the gate could not run ({e}); nothing was changed")
    if p.returncode != 0:
        print("\n".join(p.stdout.splitlines()[-25:]))
        sys.exit(f"the gate is RED on {commit}; nothing was changed")


def state(t):
    return t["status"], t["owner"], t["commit"]


def unchanged(t, before):
    """The gate ran without the lock, so another runner may have changed the ticket meanwhile."""
    if state(t) != before:
        sys.exit(f"{t['id']} changed while the gate ran; look at it and try again")


def plan(ts, r):
    chores = [t for t in ts if t["status"] == "review" and r in t.names("built_by") and t["commit"] == NONE]
    mine = [t for t in ts if t["owner"] == r and t["status"] in ("doing", "review")]
    if mine:
        return "RESUME", mine[0], chores
    rev = sorted((t for t in ts if t["status"] == "review" and t["owner"] == NONE and r not in t.names("built_by") and t["commit"] != NONE), key=lambda t: t.order)
    if rev:
        return "REVIEW", rev[0], chores
    shared, build = shared_holder(ts), builder_holder(ts)
    go = sorted((t for t in ts if t["status"] == "ready" and deps_done(t, ts) and not (t["shared"] == "yes" and shared)
                 and not (t["hat"] == "builder" and build)), key=lambda t: t.order)
    return ("START", go[0], chores) if go else (None, None, chores)


def add_builder(t, r):
    if r not in t.names("built_by"):
        t["built_by"] = ",".join(t.names("built_by") + [r])


def cmd_start(a, claim=True):
    r = runner(a)
    with Lock():
        ts = load()
        kind, t, chores = plan(ts, r)
        if claim and kind == "REVIEW":
            t["owner"] = t["reviewer"] = r
            t.log(r, "claimed the review")
        elif claim and kind == "START":
            t["status"], t["owner"] = "doing", r
            add_builder(t, r)
            t.log(r, "ready -> doing")
        if claim and kind in ("REVIEW", "START"):
            t.save()
            write_board()
    for c in chores:
        print(f"FIRST  record your commit: python3 control/board.py note {c['id']} --runner {r} --commit <hash> --note \"commit\"")
    if not kind:
        opened = [d["id"] for d in load("D") if d["status"] == "open"]
        print("NOTHING for you now: the rest is taken, waits for another ticket, or waits for the owner."
              + (f" Votes needed: {', '.join(opened)}." if opened else ""))
        return 0
    hat = "reviewer" if t["status"] == "review" else t["hat"]
    print(f"{kind} {t['id']}: {t['title']}\n  hat: {hat} -> read control/playbooks/{hat}.md\n  ticket: {t.path}")
    if hat == "reviewer":
        print(f"  built by {t['built_by']}; run: bash control/gate.sh --commit {t['commit']}")
    elif t["shared"] == "yes":
        print("  uses the shared resource: ask the owner before spending anything")
    return 0


def cmd_claim(a):
    r = runner(a)
    with Lock():
        ts = load()
        t = find(ts, a.id)
        held = [x["id"] for x in ts if x["owner"] == r and x["status"] in ("doing", "review") and x is not t]
        if held:
            sys.exit(f"{r} already holds {held[0]}; finish it, or move it back to ready with a note")
        if t["status"] == "ready":
            if not deps_done(t, ts):
                sys.exit(f"{t['id']} waits for {', '.join(t.names('depends'))}")
            if t["shared"] == "yes" and shared_holder(ts):
                sys.exit(f"the shared resource is in use by {shared_holder(ts)['owner']}")
            if t["hat"] == "builder" and builder_holder(ts):
                sys.exit(f"{builder_holder(ts)['owner']} is building; one builder at a time")
            t["status"], t["owner"] = "doing", r
            add_builder(t, r)
            t.log(r, "ready -> doing")
        elif t["status"] == "review":
            if r in t.names("built_by"):
                sys.exit(f"{r} worked on {t['id']}; someone else must review it")
            if t["owner"] not in (NONE, r):
                sys.exit(f"{t['owner']} is already reviewing {t['id']}")
            t["owner"] = t["reviewer"] = r
            t.log(r, "claimed the review")
        elif t["owner"] != r:
            sys.exit(f"{t['id']} is {t['status']}; only ready or review tickets can be claimed")
        t.save()
        write_board()
    print(f"{r} holds {t['id']}: {t.path}")
    return 0


def apply_move(ts, a):
    """Check the rules and change the ticket in memory. cmd_move saves it."""
    r, to = runner(a), a.status
    t = find(ts, a.id)
    frm, boss, ok = t["status"], r in OWNERS, False
    if a.commit:
        if not commit_ok(a.commit):
            sys.exit(f"{a.commit} is not a commit in this project")
        t["commit"] = a.commit
    if frm == "doing" and t["owner"] == r and to in ("review", "ready", "blocked"):
        if to == "review" and t["commit"] == NONE:
            sys.exit("give --commit <hash>: the reviewer checks exactly that commit")
        if to != "review" and not a.note:
            sys.exit("give --note: what is done and what is next")
        ok = True
    elif frm == "review" and to in ("done", "ready", "blocked"):
        if r in t.names("built_by"):
            sys.exit(f"{r} worked on {t['id']}; the verdict must come from someone else")
        if t["owner"] not in (NONE, r) and r != "owner":
            sys.exit(f"{t['owner']} is reviewing {t['id']}")
        if not a.note:
            sys.exit("a verdict needs --note: PASS and what you recomputed, or the findings")
        if to == "ready" and t.body.count("] review -> ready") >= MAX_ROUNDS and r != "owner":
            sys.exit(f"{t['id']} has had {MAX_ROUNDS} rounds; move it to blocked, and the owner decides")
        t["reviewer"], ok = r, True
    elif frm == "blocked" and to in ("ready", "done"):
        if to == "done" and (not boss or not a.note):
            sys.exit("only the owner closes a blocked ticket, with --note")
        ok = boss or t["owner"] == r
        if to == "done" and t["reviewer"] == NONE:
            t["reviewer"] = r
    elif boss and frm != "done" and (to == "backlog" or (frm, to) == ("backlog", "ready")):
        ok = True
    if not ok:
        sys.exit(f"{r} can't move {t['id']} from {frm} to {to}" + ("" if boss else "; approvals are the owner's"))
    if to != "blocked" or frm == "review":
        t["owner"] = NONE
    if to in ("ready", "backlog") and frm in ("review", "blocked"):
        t["reviewer"] = t["commit"] = NONE  # the fix gets a new commit and a fresh review
    t["status"] = to
    return t, frm


def cmd_move(a):
    r, to, ts = runner(a), a.status, load()
    before = state(find(ts, a.id))
    t, frm = apply_move(ts, a)  # a move that breaks a rule stops here, before the gate
    gated = to == "review" or (frm, to) == ("review", "done")
    if gated:
        gate(t["commit"])
    with Lock():
        ts = load()
        unchanged(find(ts, a.id), before)
        t, frm = apply_move(ts, a)
        if gated:
            t.log(r, f"gate GREEN on {t['commit']}")
        by_owner = " (the owner accepted it without a gate check)" if (frm, to) == ("blocked", "done") else ""
        t.log(r, f"{frm} -> {to}{by_owner}" + (f": {a.note}" if a.note else ""))
        t.save()
        write_board()
    print(f"{t['id']}: {frm} -> {to}")
    return 0


def apply_commit(t, a):
    if runner(a) not in t.names("built_by") or t["status"] not in ("doing", "review") or not commit_ok(a.commit):
        sys.exit("only a builder of this open ticket records a real commit")
    t["commit"] = a.commit


def cmd_note(a):
    r = runner(a)
    if not a.note:
        sys.exit("give --note")
    t = find(load(), a.id)
    before, gated = state(t), bool(a.commit) and t["status"] == "review"
    if gated:
        apply_commit(t, a)
        gate(a.commit)
    with Lock():
        t = find(load(), a.id)
        if a.commit:
            unchanged(t, before)
            apply_commit(t, a)
        if gated:
            t.log(r, f"gate GREEN on {a.commit}")
        t.log(r, a.note)
        t.save()
    return 0


def cmd_new(a):
    if a.hat not in HATS:
        sys.exit(f"--hat is one of {', '.join(HATS)}")
    with Lock():
        ids = {t["id"] for t in load()}
        deps = [x.strip().upper() for x in a.depends.split(",") if x.strip()]
        if set(deps) - ids:
            sys.exit(f"unknown: {', '.join(set(deps) - ids)}")
        t = create("T", a.title, dict(status="backlog", hat=a.hat, priority=str(a.priority), shared="yes" if a.shared else "no",
                                      depends=", ".join(deps) or NONE), T_BODY)
        t.log(a.runner or "strategist", "created")
        t.save()
        write_board()
    print(t.path)
    return 0


def cmd_set(a):
    if runner(a) not in OWNERS or not a.note:
        sys.exit("only the owner (or the strategist, when the owner says so) changes a plan, with --note")
    with Lock():
        ts = load()
        t = find(ts, a.id)
        if t["status"] not in ("backlog", "ready"):
            sys.exit(f"{t['id']} is {t['status']}; only backlog and ready tickets can be changed")
        if a.hat and a.hat not in HATS:
            sys.exit(f"--hat is one of {', '.join(HATS)}")
        deps = None if a.depends is None else [x.strip().upper() for x in a.depends.split(",") if x.strip(" -")]
        if deps and (set(deps) - {x["id"] for x in ts} or t["id"] in deps):
            sys.exit("--depends names an unknown ticket, or the ticket itself")
        for k, v in (("depends", None if deps is None else ", ".join(deps) or NONE), ("hat", a.hat), ("priority", a.priority)):
            if v is not None:
                t.log(a.runner, f"{k} {t[k]} -> {v}: {a.note}")
                t[k] = v
        t.save()
        write_board()
    return 0


# --- the three seats --------------------------------------------------------------------------------
def seat(a):
    if a.seat not in SEATS:
        sys.exit(f"--seat is one of {', '.join(SEATS)}")
    return a.seat


def cmd_propose(a):
    s = seat(a)
    with Lock():
        d = create("D", a.title, dict(status="open", by=s), D_BODY)
        d.log(s, "proposed")
        d.save()
        write_board()
    print(d.path)
    return 0


def open_decision(i):
    d = find(load("D"), i)
    if d["status"] != "open":
        sys.exit(f"{d['id']} is already {d['status']}; make a new proposal")
    return d


def cmd_vote(a):
    s = seat(a)
    if a.vote not in VOTES or not a.note:
        sys.exit("vote agree, changes or reject, with --note: your reason in one line")
    with Lock():
        d = open_decision(a.id)
        d[s] = a.vote
        d.log(s, f"votes {a.vote}: {a.note}")
        if all(d[x] == "agree" for x in SEATS):
            d["status"] = "accepted"
            d.log("board", "accepted: all three seats agree")
        elif s == "owner" and a.vote == "reject":
            d["status"] = "rejected"
            d.log("board", "rejected by the owner")
        d.save()
        write_board()
    left = [x for x in SEATS if d[x] != "agree"]
    print(f"{d['id']}: {d['status']}" + (f"; not yet agreed: {', '.join(left)}" if d["status"] == "open" else ""))
    return 0


def cmd_revise(a):
    s = seat(a)
    if not a.note:
        sys.exit("give --note: what changed")
    with Lock():
        d = open_decision(a.id)
        for x in SEATS:
            d[x] = NONE
        d.log(s, f"revised, votes cleared: {a.note}")
        d.save()
        write_board()
    print(f"{d['id']}: votes cleared; all three seats vote again")
    return 0


def cmd_decide(a):
    if a.verdict not in ("accept", "reject") or not a.note:
        sys.exit("decide accept or reject, with --note: why the owner decides without all three votes")
    with Lock():
        d = open_decision(a.id)
        d["status"] = a.verdict + "ed"
        d.log("owner", f"decided by the owner: {d['status']}. Votes: {', '.join(f'{x} {d[x]}' for x in SEATS)}. {a.note}")
        d.save()
        write_board()
    print(f"{d['id']}: {d['status']} by the owner")
    return 0


def cmd_check(a):
    ts, ds = load("T"), load("D")
    if not a.no_write:
        write_board(ts, ds)
    print("  ".join(f"{s}:{sum(t['status'] == s for t in ts)}" for s in STATUSES)
          + f"  votes needed:{sum(d['status'] == 'open' for d in ds)}")
    bad = problems(ts, ds)
    for p in bad:
        print("PROBLEM:", p)
    return 1 if bad else 0


def cmd_sync(a):
    r, git = runner(a), ["git", "-C", str(root())]
    with Lock():
        write_board()
        paths = [p for p in ("control/tickets", "control/decisions", "control/BOARD.md", "NEXT.md") if (root() / p).exists()]
        subprocess.run(git + ["add", "--"] + paths, check=True)
        if subprocess.run(git + ["diff", "--cached", "--quiet", "--"] + paths).returncode == 0:
            print("the board is already committed")
            return 0
        subprocess.run(git + ["commit", "-q", "-m", f"board: {r}", "--"] + paths, check=True)
    print("board committed")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="The board", epilog="Full list of commands: see the top of this file.")
    sub = ap.add_subparsers(dest="cmd")

    def add(name, fn, *pos, **opts):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn, no_write=False)
        for x in pos:
            p.add_argument(x)
        for k, kw in opts.items():
            p.add_argument("--" + k.replace("_", "-"), **kw)
    s, req = dict(default=""), dict(required=True)
    add("check", cmd_check, no_write=dict(action="store_true"))
    add("start", cmd_start, runner=s)
    add("next", lambda a: cmd_start(a, claim=False), runner=s)
    add("claim", cmd_claim, "id", runner=s)
    add("move", cmd_move, "id", "status", runner=s, note=s, commit=s)
    add("note", cmd_note, "id", runner=s, note=s, commit=s)
    add("new", cmd_new, title=req, hat=req, shared=dict(action="store_true"), priority=dict(type=int, default=50), depends=s, runner=s)
    add("set", cmd_set, "id", runner=s, note=s, depends={}, hat={}, priority=dict(type=int))
    add("propose", cmd_propose, title=req, seat=req)
    add("vote", cmd_vote, "id", "vote", seat=req, note=s)
    add("revise", cmd_revise, "id", seat=req, note=s)
    add("decide", cmd_decide, "id", "verdict", note=s)
    add("sync", cmd_sync, runner=s)
    a = ap.parse_args(argv or ["check"])
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
