# Triple Point: rules for every runner

A runner is any AI coding tool, or a person, working in this folder. These rules are the same for all of them.

## "Resume from NEXT.md"
1. `git pull` if there is a remote. Read `control/GOAL.md` and the Direction in `NEXT.md`.
2. Your runner name is your tool, in one lowercase word: `claude`, `antigravity`, `codex`, `gemini`.
3. Run `python3 control/board.py start --runner <you>` and do what it prints. It resumes your own ticket, or gives you a review of someone else's work, or the top approved ticket, and claims it for you.
4. If it prints "FIRST", do that first. If it prints "NOTHING", tell the owner in one line and stop.
5. Say in one line which ticket you have and your first action. Then start.

## Hats
The ticket says which hat to wear. Read its playbook in `control/playbooks/`: `builder.md`, `reviewer.md`, `researcher.md`.

## Rules
- One ticket per runner. One builder at a time. One runner at a time on a shared resource (`shared: yes`, for example a cloud account).
- Nobody reviews a ticket they worked on. The reviewer never fixes the work.
- Ask the owner in the session before spending money, publishing, deleting, or sending anything.
- Only the owner approves a ticket (backlog to ready). The strategist may do it when the owner says so.
- Only `control/board.py` changes a ticket's header. The text below it you edit by hand.
- Commit only your own files, by name. Never `git add -A`.
- Every result is a test, a file or a number written down. Nothing lives only in chat.

## Before you stop
1. `bash control/gate.sh` must say GREEN. The board tool runs it again on your commit and refuses the review if it is red.
2. Update the ticket's Handoff, so another runner could continue from it alone.
3. Commit your files, then: `python3 control/board.py move T-NNN review --runner <you> --commit <hash> --note "check first: ..."`
4. `python3 control/board.py sync --runner <you>`
