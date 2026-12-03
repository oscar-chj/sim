# sim

A framework for the Self-Improvement Memory loop (arXiv 2611.18856, section 3). An agent uses it to record the corrections its owner makes, to propose one edit to its own rules per round, and to measure whether each edit stopped the corrections it predicted.

This repo holds only the code and the templates. The memory and the rules live in a separate data repo that you keep private.

## What is in this repo

- `sim.py`: the commands. It is the only writer of the data files.
- `protocol.md`: the loop instructions the agent reads. `install` copies it to each install folder as `sim.md`.
- `rules.example.md`: the template for the rules file. It has no rules.

## Environment variable

- `SIM_DATA`: the folder of your data repo. Required. `sim.py` exits with an error if it is unset or is not an existing folder.

Two optional switches:

- `SIM_NO_GIT=1`: skip the git pull, commit, and push that run in the data repo.
- `SIM_NO_INSTALL=1`: skip copying files into the install folders.
- `SIM_INSTALL_DIR`: the folders `install` copies into, separated by `;` on Windows or `:` elsewhere. Unset means `~/.kiro/steering`. Each folder's parent must exist, or `sim.py` warns and skips it. Example: `$HOME\.kiro\steering;$HOME\.claude\sim`. `sim.py` only copies the files; the target harness must read `sim.md` and `sim-rules.md`, for example by referencing them from its global instructions file.

## Commands

Run them as `python "$HOME/.sim/sim.py" <command>`.

- `start`: record a session, pull the data repo, and print whether a round is due.
- `correct`: log one correction from the owner, with a root cause.
- `status`: print the pending edit, the round state, and the known root causes.
- `show`: print the full memory, the current rules, and the status.
- `observe`: measure the pending edit against the sessions before and after it.
- `deploy`: apply one rule edit to `rules.md` and record it.
- `reject`: record a round in which no edit was accepted.
- `install`: copy `protocol.md` and `rules.md` into each folder in `SIM_INSTALL_DIR` (default `~/.kiro/steering`) as `sim.md` and `sim-rules.md`.

## Setup

1. Clone this repo to a folder, for example `C:\Users\<you>\GitHub Repositories\Personal Projects\sim`.
2. Link it at `%USERPROFILE%\.sim`. On Windows, use a junction so no admin rights are needed:
   ```powershell
   New-Item -ItemType Junction -Path "$HOME\.sim" -Target "C:\path\to\sim"
   ```
3. Create a private data repo, for example `sim-data`, and clone it to a folder.
4. In the data repo, start with these files:
   - `rules.md`: a copy of `rules.example.md`, renamed.
   - `memory.json`: empty.
   - `feedback.jsonl`: empty.
5. Set `SIM_DATA` to the data repo folder, for example:
   ```powershell
   [Environment]::SetEnvironmentVariable("SIM_DATA", "C:\path\to\sim-data", "User")
   ```
6. Run `python "$HOME/.sim/sim.py" status` to check the setup.
7. In the framework clone, run this so each commit is compile-checked and pushed:
   ```powershell
   git config core.hooksPath .githooks
   ```

## The data repo must stay private

The data repo holds your corrections, your session history, and your rules. Those files describe how you work. Keep the data repo private, and do not put it in a project repo or a public repo.

This framework repo holds no data. Do not add `memory.json`, `feedback.jsonl`, or `rules.md` to it. `.gitignore` blocks those names as a guard.
