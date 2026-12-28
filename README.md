# Triple Point

A workflow for building a project with AI tools that check each other. You stay in charge.

In physics, the triple point is the one condition where ice, water and vapor exist together. Here, a big decision is final when all three seats agree. If they do not, you decide, and the board records it.

- **Three seats on the board:** you and two AI models vote on the big decisions.
- **Two or more runners:** AI coding tools that build and review. A runner cannot review its own work.
- **One gate:** the board tool runs your tests on the recorded commit and refuses the review if they fail.

I built [Circuit Breaker](https://github.com/shivam1kamboj/circuit-breaker) with the first version of it. This [3 minute video](https://shivam1kamboj.github.io/circuit-breaker/video/workflow.mp4) shows how it works there.

## Install (Claude Code)

```
/plugin marketplace add shivam1kamboj/triple-point
/plugin install triple-point@triple-point
```

Open a new session in your project. The one-page guide appears once. Then type:

```
/triple-point:start
```

It adds the board to your project and asks for your goal and your test command. It never overwrites your files.

## Install (any other tool)

```bash
git clone https://github.com/shivam1kamboj/triple-point
python3 triple-point/plugins/triple-point/scripts/install.py your-project
```

Then open your project in your tools and say `Resume from NEXT.md`. The rules are in `AGENTS.md`. If your tool does not read that file by itself, tell it to.

## Update from 0.1.0

In version 0.1.0 the board tool did not run the gate. The installer never overwrites files, so a project with an older install keeps its old board. Replace its `control/board.py` by hand with [this one](plugins/triple-point/template/control/board.py).

## Use it

The daily routine is three steps: ask for a brief, vote or approve, and say `Resume from NEXT.md` to your runners. It fits on [one page](plugins/triple-point/template/START_HERE.md).

`/triple-point:board` gives Claude one of the AI seats. For the other seat, use a model from a different company if you can, because it is less likely to make the same mistake.

## What the board tool enforces

| Rule | Why |
|---|---|
| One ticket per runner | Work gets finished before new work starts |
| One builder at a time | Two tools can share one folder |
| A review needs a recorded commit | The reviewer checks exactly that version |
| A review needs a green gate | Broken work never reaches the reviewer |
| Nobody reviews a ticket they worked on | A second pair of eyes, every time |
| Two rounds of changes, then you decide | Two AI tools can otherwise polish forever |
| Only the owner approves work | Nothing starts without you |

## Limits

- The tool trusts the names it is given. It keeps honest runners in order, and it is not a security control.
- The board files are plain text. A runner that edits them by hand can skip the checks.
- It does not start your AI tools or call any model. You open them yourself, with your own accounts.
- This general version is new. The ticket board and the reviews come from one real project; the vote commands were added afterwards.
- It needs git and Python 3.9 or newer. On Windows it needs Git Bash or WSL.

## License

MIT. Copyright (c) 2026 Shivam Kamboj.
