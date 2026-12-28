# Triple Point: the one-page guide

**Three seats on the board:** you, plus two AI models from different companies (strategist and third seat).
**Two or more runners:** AI coding tools that build and review. A runner never reviews its own work.
**One gate:** nothing is reviewed until your tests are green. The board tool checks it.

## Every day, three steps

**1. Brief.** In a chat with your strategist:

    Brief me. What do I need to decide?

**2. Decide.** Big decisions need all three votes. Your vote:

    python3 control/board.py vote D-001 agree --seat owner --note "why"

Approve the next work (only you can):

    python3 control/board.py move T-001 ready --runner owner

**3. Run.** Open two AI coding tools in this folder. Say the same line to both:

    Resume from NEXT.md

The board gives each one its work: its own open ticket first, then a review of the other's work, then the top approved ticket.

## Your part in a review

- Read the brief and the open decision before you vote. Ask one question if something is unclear.
- Say what you would not defend yourself. That is what the reviews are for.
- After two rounds of changes the ticket comes to you. Accept it, or ask for one more fix.

## First time

1. `control/GOAL.md`: your goal in one or two sentences.
2. `control/checks.sh`: the command that runs your tests.
3. Ask your strategist: `Write the first three tickets with me.`

Use the best model and the highest effort for the two AI seats. The runners can be cheaper.
