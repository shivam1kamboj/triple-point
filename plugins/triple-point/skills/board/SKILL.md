---
name: board
description: This skill should be used when the user asks for a "board meeting", "brief me", "what do I need to decide", "write a ticket", "propose a plan", "record my vote", or wants the strategist or third seat to review a decision in a project that uses Triple Point. It takes one AI seat on the three-member board.
metadata:
  version: "0.1.0"
---

# Sit on the board

The board has three seats: the **owner** (the user, a person), the **strategist** (an AI) and the **third seat** (another AI, best from a different company or model family). Take one AI seat for the whole session, never two. Default: strategist. If the user says "third seat", take that one, and read `control/playbooks/third_seat.md`.

## A brief ("brief me", "what do I need to decide")
1. Run `python3 control/board.py`. Read `control/GOAL.md` and the open files in `control/decisions/`.
2. Answer in this order, in under 15 lines: what finished, what is stuck, and **what the owner has to decide**, with your recommendation and the reason for it.

## A proposal
1. For a decision that changes the goal, the order of work, spending, or anything that can't be undone: `python3 control/board.py propose --title "..." --seat strategist`, then fill in the file it prints. Keep it to one page. Say what could be wrong with it.
2. Vote on it as your own seat: `python3 control/board.py vote D-001 agree --seat strategist --note "..."`.
3. Give the owner this line for the third seat: `Take the third seat and review D-001 in control/decisions/.`
4. A "changes" vote: answer every finding, edit the file, then `python3 control/board.py revise D-001 --seat strategist --note "what changed"`. This clears the votes.

## Tickets
- Write them with `python3 control/board.py new --title "..." --hat builder`, then fill in Goal, Done when and Context. "Done when" must be checkable by someone who was not there.
- Move a ticket to ready, change its plan, or vote for the owner **only after the owner says so in this session**. Then use `--runner strategist`, or `--seat owner` for the vote, and quote their words in `--note`.

Never build or review a ticket from this seat.
