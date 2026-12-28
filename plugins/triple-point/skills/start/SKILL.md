---
name: start
description: This skill should be used when the user asks to "set up Triple Point", "install the ticket board", "start the workflow", "show the Triple Point guide", or runs /triple-point:start. It puts the board, gate and playbooks into the current project and shows the one-page guide.
metadata:
  version: "0.1.0"
---

# Set up Triple Point in this project

1. Confirm the current folder is the project. If it is the home folder or an unrelated folder, ask which folder to use.
2. If the folder already has `control/board.py`, skip to step 6.
3. Tell the user in one line that files will be added and nothing overwritten. Then run:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/install.py" .`
4. If the folder has no git repository, ask before running `git init`. Reviews check a commit, so git is needed.
5. Ask two things, one at a time:
   - "What is the goal, in one or two sentences?" Write the answer to `control/GOAL.md`.
   - "Which command runs your tests?" Look at the project first and suggest one. Put it in `control/checks.sh`, run `bash control/gate.sh`, and show the last line. If there are no tests yet, say that the gate stays red until one check exists, and offer to make the first ticket "add a first test".
6. Show the user the whole of `START_HERE.md`, unchanged.
7. Offer to write the first three tickets with them, as the strategist (see the `board` skill). Do not approve tickets yourself.

Do not start building anything in this skill.
