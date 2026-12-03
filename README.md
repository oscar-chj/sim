# sim

sim is a framework for the Self-Improvement Memory loop from [arXiv 2611.18856](https://arxiv.org/abs/2611.18856), section 3. An agent logs the corrections its owner makes. Each round, it proposes one edit to its own rules. Later, it checks whether that edit stopped the corrections it predicted.

## How it works

```mermaid
flowchart TD
    S([Session starts]) --> ST["sim.py start<br/>pull data repo, copy rules into the harness"]
    ST --> Q{ROUND DUE?}
    Q -- no --> W[Agent works with the owner]
    W -- owner corrects the agent --> C["sim.py correct<br/>log the mistake and its root cause"]
    C --> W
    Q -- "yes: new corrections" --> P["Agent reads memory,<br/>proposes 5 edits, picks at most 1"]
    P -- picked one --> D["sim.py deploy<br/>write rule to rules.md, record a prediction"]
    P -- none good enough --> R[sim.py reject]
    D --> H["Rule is live in every harness<br/>from the next session"]
    H --> X["3 completed sessions pass<br/>(idle for SIM_IDLE_HOURS)"]
    Q -- "yes: pending edit has 3 sessions" --> O["sim.py observe<br/>corrections before vs after; did the prediction hold?"]
    X -.-> Q
    O --> P

    subgraph data["Data repo (private, synced with git)"]
        F[(feedback.jsonl<br/>sessions, corrections, rounds)]
        M[(memory.json<br/>every edit and its result)]
        RU[(rules.md<br/>the live rules)]
    end
    C -.-> F
    D -.-> M
    D -.-> RU
    O -.-> M
```

1. **Correct.** The owner corrects the agent. The agent runs `correct` with a root cause, a short name for the mistake.
2. **Round.** When corrections build up, `start` prints `ROUND DUE`. The agent reads the memory, proposes candidate edits, and selects at most one.
3. **Deploy.** `deploy` writes the selected edit to `rules.md`, copies the rules into the install folders, and records the prediction. `reject` records a round with no edit instead.
4. **Judge.** After `WINDOW` completed sessions, `observe` counts the corrections for the root cause in the sessions before and after the edit. `WINDOW` is 3 in `sim.py`. You record whether the prediction held with `observe --held`.

A session counts as completed once its last event (start, correction, or round) is older than `SIM_IDLE_HOURS`, which defaults to 12. The session that deployed an edit never counts in its own windows.

Only one edit can be pending at a time. `deploy` and `reject` refuse to run until `observe` records the pending edit.

## What is in this repo

- `sim.py`: the command-line tool. It is the only program that writes the data files.
- `protocol.md`: the loop instructions the agent reads. `install` copies it to each install folder as `sim.md`.
- `rules.example.md`: a template for the rules file. It has no rules.
- `.githooks/`: git hooks. `pre-commit` compiles `sim.py`. `post-commit` pushes each commit.
- `.gitignore`: keeps data files out of this repo.
- `LICENSE`: MIT license.

The system uses two folders:

- **Framework** (this repo): code and templates. It holds no data.
- **Data repo** (yours): `rules.md`, `memory.json`, and `feedback.jsonl`. Keep it private. `SIM_DATA` points to it.

## Requirements

- **Python 3.7 or later.** `sim.py` calls `subprocess.run(..., capture_output=True, text=True)`, which needs 3.7. Tested on Windows with Python 3.14 only.
- **git** on your PATH.
- **An agent harness** that can run shell commands and load a global instructions file.

On Linux and macOS, the `python` command may not exist. Use `python3` there. The examples below use `python`.

## Setup

Each step shows PowerShell (Windows) and bash or zsh (Linux and macOS). The paths `~/code/sim` and `~/code/sim-data` are examples. Use any folders you like.

### 1. Clone the framework

PowerShell:

```powershell
git clone https://github.com/<your-github-user>/sim.git "$HOME\code\sim"
```

bash or zsh:

```bash
git clone https://github.com/<your-github-user>/sim.git ~/code/sim
```

### 2. Link the framework at `~/.sim`

The protocol and the commands use `~/.sim`. The link must not exist yet.

PowerShell (a junction needs no admin rights):

```powershell
New-Item -ItemType Junction -Path "$HOME\.sim" -Target "$HOME\code\sim"
```

bash or zsh:

```bash
ln -s ~/code/sim ~/.sim
```

### 3. Create the private data repo

First, create an empty private repository named `sim-data` on GitHub. Then run `init`, which writes the SIM files, runs `git init`, and makes the first commit. It does not push.

PowerShell:

```powershell
python "$HOME/.sim/sim.py" init "$HOME\code\sim-data"
Set-Location "$HOME\code\sim-data"
git remote add origin https://github.com/<your-github-user>/sim-data.git
git push -u origin HEAD
```

bash or zsh:

```bash
python3 "$HOME/.sim/sim.py" init ~/code/sim-data
cd ~/code/sim-data
git remote add origin https://github.com/<your-github-user>/sim-data.git
git push -u origin HEAD
```

The data repo must track `rules.md`, `memory.json`, and `feedback.jsonl`. Do not copy this repo's `.gitignore` into it.

### 4. Set `SIM_DATA` to the data repo

PowerShell sets the variable for your user account. Open a new terminal after you run it.

```powershell
[Environment]::SetEnvironmentVariable("SIM_DATA", "$HOME\code\sim-data", "User")
```

bash or zsh, for example `~/.bashrc` or `~/.zshrc`. Open a new terminal, or run `source` on the file.

```bash
echo 'export SIM_DATA="$HOME/code/sim-data"' >> ~/.bashrc
```

### 5. Enable the git hooks

Run this in the framework clone. Skip it if you do not own the framework's `origin` remote. The `post-commit` hook pushes every commit to `origin`. If the push fails, the hook prints a warning and the commit stays local.

PowerShell:

```powershell
Set-Location "$HOME\code\sim"
git config core.hooksPath .githooks
```

bash or zsh:

```bash
cd ~/code/sim
git config core.hooksPath .githooks
```

### 6. Check the setup

PowerShell:

```powershell
python "$HOME/.sim/sim.py" status
```

bash or zsh:

```bash
python3 "$HOME/.sim/sim.py" status
```

A new setup prints `NO ROUND: no corrections since the last round.` and `rounds completed: 0`.

## Connect your agent harness

`install` copies two files into each folder listed in `SIM_INSTALL_DIR`:

- `protocol.md` becomes `sim.md`.
- `rules.md` becomes `sim-rules.md`.

`start` runs `install`, and so does `deploy` unless you pass `--external`. The copies stay current. `install` copies a file only when its content changed.

The harness must load both `sim.md` and `sim-rules.md` in every session. Reference both files from your harness's global instructions file. For example, add this to that file:

```text
Follow sim.md and sim-rules.md in the folder <your steering folder> in every session.
```

Set `SIM_INSTALL_DIR` to the folders your harness reads. Separate folders with `;` on Windows and `:` on Linux and macOS.

PowerShell:

```powershell
[Environment]::SetEnvironmentVariable("SIM_INSTALL_DIR", "$HOME\harness-a\steering;$HOME\harness-b\rules", "User")
```

bash or zsh:

```bash
echo 'export SIM_INSTALL_DIR="$HOME/harness-a/steering:$HOME/harness-b/rules"' >> ~/.bashrc
```

Run `install` once to copy the files. The command is the same in both shells:

```powershell
python "$HOME/.sim/sim.py" install
```

```bash
python "$HOME/.sim/sim.py" install
```

Each folder's parent must already exist. Otherwise `install` prints a warning and skips that folder.

## Environment variables

| Variable | Required | Default | Effect |
|---|---|---|---|
| `SIM_DATA` | Yes, for every command except `init` and `--help` | None | Path to the data repo folder. It must exist. |
| `SIM_INSTALL_DIR` | No | `~/.kiro/steering`, only if `~/.kiro` exists | Folders that `install` copies into. Separate them with `;` on Windows and `:` elsewhere. If the variable is unset and `~/.kiro` is missing, nothing is copied. |
| `SIM_IDLE_HOURS` | No | `12` | Hours of inactivity before a session counts as completed. Read as a number, so decimals work. |
| `SIM_NO_GIT` | No | Unset | Any non-empty value skips the pull, commit, and push in the data repo. `SIM_NO_GIT=0` also counts as set. |
| `SIM_NO_INSTALL` | No | Unset | Any non-empty value stops `install` from copying files. `start` and `deploy` skip the copy too. |

## Commands

Run each command with `python "$HOME/.sim/sim.py" <command>`. On Linux and macOS, use `python3`.

### init

Creates a data repo folder with `rules.md` (copied from `rules.example.md`), an empty `memory.json`, and an empty `feedback.jsonl`. If the folder is not already a git repo, it runs `git init` and makes one commit of the three files. It never pushes, and it does not read `SIM_NO_GIT`. It refuses to overwrite any of the three files. It works with `SIM_DATA` unset. Flags:

- `path`: the folder to create or use. Required.

```bash
python "$HOME/.sim/sim.py" init "$HOME/code/sim-data"
```

### start

Records a session, pulls the data repo, copies the files, and prints whether a round is due. Flags:

- `--session ID`: session ID. If omitted, `sim.py` generates one such as `s-20260101T120000Z` and prints it.
- `--model NAME`: model ID to store. Default `unknown`.
- `--domain NAME`: project name to store. Default is the name of the current folder.

```bash
python "$HOME/.sim/sim.py" start --session sess-001 --model your-model-id
```

### correct

Logs one owner correction. Flags, all required:

- `--session ID`: the session in which the correction happened.
- `--cause TEXT`: the root cause. Reuse a cause from `status` word for word when one fits.
- `--text TEXT`: what the owner corrected.

```bash
python "$HOME/.sim/sim.py" correct --session sess-001 --cause "explanations are too dense" --text "Asked for a shorter answer"
```

### status

Prints the pending edit, the round state, and every known root cause with its correction count. It takes no flags.

```bash
python "$HOME/.sim/sim.py" status
```

### show

Prints the full memory as JSON, the current rule lines, and the status. It takes no flags.

```bash
python "$HOME/.sim/sim.py" show
```

### report

Read-only. It runs no git command, copies no files, and writes nothing. It prints two sections. The first gives, for each ISO week of session start, the session count, the corrections in those sessions, and the rounds deployed that week (`r2`, for example). The second gives each deployed edit in round order: its sessions and corrections in the windows before and after it, and whether its prediction held, or that it is still pending. It takes no flags.

```bash
python "$HOME/.sim/sim.py" report
```

### observe

Measures the pending edit. Without `--held`, it prints the counts and records nothing. It fails until `WINDOW` completed sessions exist after the deployment. Flags:

- `--held yes|no|partial`: whether the prediction held. Required to record the result.
- `--regressed NAME [NAME ...]`: causes that got worse. Stored as given.
- `--note TEXT`: a short note.

```bash
python "$HOME/.sim/sim.py" observe --held partial --note "Only one session matched the cause"
```

### deploy

Applies one rule edit and records it. It fails if an earlier edit is still pending. Flags:

- `--session ID` and `--model NAME`: the session that deployed the edit, and the model.
- `--cause TEXT`: the root cause the edit targets.
- `--op add|revise|remove`: the kind of edit.
- `--rule TEXT`: the new rule line. Must be one non-empty line.
- `--old TEXT`: the existing line to replace. Required with `revise`. It must match exactly.
- `--rationale TEXT`: why you chose this edit.
- `--predict TEXT`: which corrections the edit should stop.
- `--domain NAME`: project name to store. Default is the name of the current folder.
- `--external`: record an edit made outside `rules.md`. Nothing is written to `rules.md` or copied, and `--target` is required.
- `--target TEXT`: where an external edit was made. Used only with `--external`.

`add` fails if the rule is already present. `remove` and `revise` fail if the line is not in `rules.md`. The rules file must keep its two marker lines, `<!-- sim:rules:start -->` and `<!-- sim:rules:end -->`.

```bash
python "$HOME/.sim/sim.py" deploy --session sess-002 --model your-model-id --cause "explanations are too dense" --op add --rule "Explain in short sentences with one example." --rationale "Three corrections asked for plainer explanations" --predict "Corrections asking for plainer explanations"
```

### reject

Records a round in which no edit was selected. It fails if an edit is pending. Flags:

- `--session ID`: the session that ran the round.
- `--note TEXT`: why no edit was selected.

```bash
python "$HOME/.sim/sim.py" reject --session sess-002 --note "No candidate beat the current rules"
```

### install

Copies `protocol.md` and `rules.md` into each folder in `SIM_INSTALL_DIR`. It takes no flags. With `SIM_NO_INSTALL` set, it prints `installed` and copies nothing.

```bash
python "$HOME/.sim/sim.py" install
```

## Syncing across devices

- `start` runs `git pull --ff-only` in the data repo first. If the pull fails, it prints a warning and uses the local files.
- Each command that writes data commits and pushes it: `start` (when it records a new session), `correct`, `observe --held`, `deploy`, and `reject`. The commit runs `git add -A`, so the data repo should hold only SIM files.
- If the push fails, `sim.py` prints a warning. The commit stays local. The next successful push sends it.
- If the data folder is not a git repo, or `SIM_NO_GIT` is set, nothing is committed or pushed.

## Privacy

The data repo describes how you work. It holds your corrections, your session history, and your rules. Each event also records the project name (the folder name of the working directory). Keep the data repo private, and do not place it in a public repo.

This repo holds no data. Its `.gitignore` blocks `memory.json`, `feedback.jsonl`, `rules.md`, and `sim-data/`, so data files do not get committed here by mistake.

## License

MIT. See [LICENSE](LICENSE).
