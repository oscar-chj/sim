# SIM loop

The owner runs the Self-Improvement Memory loop from arXiv 2611.18856 (section 3) on how they and the agent work together, across all projects.

- Harness: the rule lines in `sim-rules.md`. Only the loop changes them, through `sim.py deploy`.
- Feedback and memory: `feedback.jsonl` and `memory.json` in the private data repo, the folder named by the `SIM_DATA` environment variable. Never write SIM files into a project repo.
- Never edit the memory, the feedback log, this file, or `sim-rules.md` by hand.
- Edits to the owner's global instructions file (for example AGENTS.md or CLAUDE.md) still need the owner's approval.
- Run this loop only in the main conversation with the owner. A subagent skips every step here.
- Commands below are written for PowerShell and bash: `python "$HOME/.sim/sim.py" <command>`. Use `python3` if `python` is not available.

## Every session

1. Before answering the first message, run `python "$HOME/.sim/sim.py" start --session <session id> --model <model id>`. Use the IDs your client shows you. If it shows none, omit them and reuse the session id the command prints.
2. If the output starts with `ROUND DUE`, run the round below before the owner's task.
3. When the owner corrects you, run `python "$HOME/.sim/sim.py" correct --session <id> --cause "<root cause>" --text "<what the owner corrected>"`. A correction is the owner saying you got something wrong, or asking you to undo, redo, simplify, or stop something you did. A new request or a change of mind is not a correction. Reuse a root cause listed by `status` word for word when it fits; otherwise name a new one.
4. Count corrections only from the owner's messages, never from your own assessment.

## Round

1. If the status says to run observe, run `python "$HOME/.sim/sim.py" observe`, compare the counts with the prediction, then rerun it with `--held yes|no|partial` and a `--note`.
2. Run `python "$HOME/.sim/sim.py" show` and read all of it.
3. Propose 5 candidate edits. Each edit adds, revises, or removes one rule line. Each cites a root cause from memory or names a new one, and predicts which corrections it will stop.
4. Select at most one. Weigh the evidence in memory, how simple and general the rule is, and the risk of regressions. If none beats the current rules, select none.
5. Run `python "$HOME/.sim/sim.py" deploy --session <id> --model <model> --cause "<root cause>" --op add|revise|remove --rule "<rule>" [--old "<rule being revised>"] --rationale "<why>" --predict "<what will stop>"`, or `python "$HOME/.sim/sim.py" reject --session <id> --note "<why>"`.
6. Tell the owner in one line what changed and what it predicts. The owner can revert any change with git in the data repo.
