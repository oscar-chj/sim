#!/usr/bin/env python3
"""SIM loop storage for one agent harness (arXiv 2611.18856, section 3).

Framework: this folder. Holds sim.py, protocol.md and rules.example.md. No data.
Data:      the folder named by the SIM_DATA environment variable, a private repo.
Harness:   the rule lines between the SIM markers in <data>/rules.md.
Memory:    <data>/memory.json, one entry per root cause, every attempt kept (Eq. 2).
Feedback:  <data>/feedback.jsonl, append-only session, correction and round events.

All data files live in the data repo, never in project repos. The project a
session runs in is recorded as its domain (the working directory's name).

Only the selected edit of a round is recorded. An edit is judged on WINDOW
completed sessions after it was deployed, compared with WINDOW sessions before.
A session is completed when its last event is older than SIM_IDLE_HOURS (default 12).
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

WINDOW = 3
ROOT = Path(__file__).resolve().parent
START, END = "<!-- sim:rules:start -->", "<!-- sim:rules:end -->"
STEERING = Path.home() / ".kiro" / "steering"


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def data_dir():
    raw = os.environ.get("SIM_DATA", "").strip()
    if not raw:
        die("SIM_DATA is not set. Point it at your private data repo folder.")
    path = Path(raw).expanduser()
    if not path.is_dir():
        die(f"SIM_DATA is not an existing folder: {raw}")
    return path.resolve()


DATA = data_dir()
MEMORY = DATA / "memory.json"
FEEDBACK = DATA / "feedback.jsonl"
HARNESS = DATA / "rules.md"


def install_targets():
    """Folders named by SIM_INSTALL_DIR (os.pathsep-separated), or Kiro's steering folder when unset."""
    raw = os.environ.get("SIM_INSTALL_DIR", "").strip()
    if raw:
        return [Path(p.strip()).expanduser() for p in raw.split(os.pathsep) if p.strip()]
    return [STEERING] if STEERING.parent.exists() else []


def install():
    """Copy the protocol and rules into each install folder (symlinks need admin on Windows).

    The protocol comes from this framework folder. The rules come from SIM_DATA.
    """
    if os.environ.get("SIM_NO_INSTALL"):
        return
    for folder in install_targets():
        if not folder.parent.exists():
            print(f"warning: skipped {folder}: parent folder does not exist", file=sys.stderr)
            continue
        folder.mkdir(exist_ok=True)
        for s, d in ((ROOT / "protocol.md", folder / "sim.md"), (HARNESS, folder / "sim-rules.md")):
            if not s.exists():
                continue
            text = s.read_text(encoding="utf-8")
            if not d.exists() or d.read_text(encoding="utf-8") != text:
                write_atomic(d, text)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def write_atomic(path, text):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def load_memory():
    if not MEMORY.exists() or not MEMORY.read_text(encoding="utf-8").strip():
        return {"entries": []}
    return json.loads(MEMORY.read_text(encoding="utf-8"))


def save_memory(m):
    write_atomic(MEMORY, json.dumps(m, indent=2, ensure_ascii=False) + "\n")


def events():
    if not FEEDBACK.exists():
        return []
    rows = [json.loads(l) for l in FEEDBACK.read_text(encoding="utf-8").splitlines() if l.strip()]
    return sorted(rows, key=lambda e: e["ts"])


def append(event):
    with open(FEEDBACK, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def git(args):
    if os.environ.get("SIM_NO_GIT") or not (DATA / ".git").exists():
        return True
    r = subprocess.run(["git", "-C", str(DATA), *args], capture_output=True, text=True)
    return r.returncode == 0


def sync(msg):
    """Commit only the SIM files and push, so other devices see them."""
    if os.environ.get("SIM_NO_GIT") or not (DATA / ".git").exists():
        return
    git(["add", "-A"])
    git(["commit", "-q", "-m", msg])
    if not git(["push", "-q"]):
        print("warning: git push failed; SIM changes are committed locally only", file=sys.stderr)


def pending(m):
    for entry in m["entries"]:
        for att in entry["attempts"]:
            if att["observed"] is None:
                return entry, att
    return None


def session_starts(evts):
    seen = {}
    for e in evts:
        if e["type"] == "session" and e["session"] not in seen:
            seen[e["session"]] = e["ts"]
    return sorted(seen.items(), key=lambda kv: kv[1])


def completed(evts):
    """Session ids whose last event (session, correction or round) is older than the idle threshold."""
    last = {}
    for e in evts:
        last[e["session"]] = e["ts"]
    idle = float(os.environ.get("SIM_IDLE_HOURS") or 12)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=idle)
    return {s for s, ts in last.items() if datetime.fromisoformat(ts) < cutoff}


def windows(evts, att):
    """Completed sessions before and after a deployment, excluding the deploying session."""
    starts = session_starts(evts)
    done = completed(evts)
    t, dep = att["deployed_ts"], att["provenance"]["session"]
    before = [s for s, ts in starts if ts < t and s != dep and s in done][-WINDOW:]
    after = [s for s, ts in starts if ts > t and s != dep and s in done][:WINDOW]
    return before, after


def counts(evts, sids, cause):
    corr = [e for e in evts if e["type"] == "correction" and e["session"] in sids]
    return sum(e["cause"] == cause for e in corr), len(corr)


def rules():
    text = HARNESS.read_text(encoding="utf-8")
    i, j = text.find(START), text.find(END)
    if i < 0 or j < i:
        die("rules.md is missing the SIM rule markers")
    body = text[i + len(START):j]
    return text, i, j, [l[2:].strip() for l in body.splitlines() if l.startswith("- ")]


def edit_rules(op, rule, old):
    text, i, j, rs = rules()
    if op == "add":
        if rule in rs:
            die(f"rule already present: {rule}")
        rs.append(rule)
    elif op == "remove":
        if rule not in rs:
            die(f"rule not found: {rule}")
        rs.remove(rule)
    else:
        if old not in rs:
            die(f"rule to revise not found: {old}")
        rs[rs.index(old)] = rule
    body = "\n" + "".join(f"- {r}\n" for r in rs)
    write_atomic(HARNESS, text[: i + len(START)] + body + text[j:])


def status_text(m, evts):
    out = []
    p = pending(m)
    rounds = [e for e in evts if e["type"] == "round"]
    last = rounds[-1]["ts"] if rounds else ""
    new = [e for e in evts if e["type"] == "correction" and e["ts"] > last]
    if p:
        entry, att = p
        _, after = windows(evts, att)
        if len(after) >= WINDOW:
            out.append("ROUND DUE: run observe for the pending attempt, then propose.")
        else:
            out.append(f"NO ROUND: pending attempt has {len(after)}/{WINDOW} completed sessions of evidence.")
        mod = att["modification"]
        out.append(f"pending: [{entry['root_cause']}] {mod['op']}: {mod['rule']}")
    elif new:
        out.append(f"ROUND DUE: {len(new)} correction(s) since the last round.")
    else:
        out.append("NO ROUND: no corrections since the last round.")
    out.append(f"rounds completed: {len(rounds)}")
    causes = [e["root_cause"] for e in m["entries"]]
    causes += [e["cause"] for e in evts if e["type"] == "correction" and e["cause"] not in causes]
    causes = list(dict.fromkeys(causes))
    if causes:
        out.append("root causes (reuse word for word):")
        for c in causes:
            n = sum(e["type"] == "correction" and e["cause"] == c for e in evts)
            out.append(f"  - {c} ({n} correction(s))")
    return "\n".join(out)


def cmd_start(a):
    if not git(["pull", "--ff-only", "-q"]):
        print("warning: git pull failed; using local SIM files", file=sys.stderr)
    install()
    sid = a.session or "s-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if not any(e["type"] == "session" and e["session"] == sid for e in events()):
        append({"type": "session", "session": sid, "model": a.model, "domain": a.domain, "ts": now()})
        sync(f"sim: start session {sid}")
    print(f"session: {sid}")
    print(status_text(load_memory(), events()))


def cmd_correct(a):
    if not a.cause.strip() or not a.text.strip():
        die("cause and text are required")
    append({"type": "correction", "session": a.session, "cause": a.cause.strip(),
            "text": a.text.strip(), "ts": now()})
    sync(f"sim: correction [{a.cause.strip()}]")
    print("logged")


def cmd_status(a):
    print(status_text(load_memory(), events()))


def cmd_show(a):
    print(json.dumps(load_memory(), indent=2, ensure_ascii=False))
    print("current rules:")
    for r in rules()[3]:
        print(f"  - {r}")
    print(status_text(load_memory(), events()))


def cmd_observe(a):
    m = load_memory()
    p = pending(m)
    if not p:
        die("no pending attempt")
    entry, att = p
    evts = events()
    before, after = windows(evts, att)
    if len(after) < WINDOW:
        die(f"only {len(after)}/{WINDOW} completed sessions since deployment")
    cb, tb = counts(evts, set(before), entry["root_cause"])
    ca, ta = counts(evts, set(after), entry["root_cause"])
    obs = {
        "sessions_before": before, "sessions_after": after,
        "cause_corrections_before": cb, "cause_corrections_after": ca,
        "all_corrections_before": tb, "all_corrections_after": ta,
    }
    print(f"prediction: {att['predicted']}")
    print(json.dumps(obs, indent=2, ensure_ascii=False))
    if a.held is None:
        print("not recorded: rerun with --held yes|no|partial after judging the prediction")
        return
    obs.update({"prediction_held": a.held, "regressed": a.regressed or [], "note": a.note or "", "ts": now()})
    att["observed"] = obs
    save_memory(m)
    sync(f"sim: observe round {att['round']} [{entry['root_cause']}]")
    print("recorded")


def cmd_deploy(a):
    m = load_memory()
    if pending(m):
        die("observe the pending attempt before deploying another edit")
    cause, rule = a.cause.strip(), a.rule.strip()
    if "\n" in rule or not rule:
        die("a rule must be one non-empty line")
    if a.op == "revise" and not a.old:
        die("--old is required for revise")
    if a.external and not a.target:
        die("--target is required with --external")
    if not a.external:
        edit_rules(a.op, rule, (a.old or "").strip())
        install()
    rnd = sum(e["type"] == "round" for e in events()) + 1
    ts = now()
    att = {
        "round": rnd,
        "modification": {"op": a.op, "rule": rule, "old": a.old, "target": a.target or "rules.md"},
        "rationale": a.rationale,
        "predicted": a.predict,
        "observed": None,
        "deployed_ts": ts,
        "provenance": {"domain": a.domain, "benchmark": "owner sessions", "policy": a.model,
                       "round": rnd, "session": a.session},
    }
    entry = next((e for e in m["entries"] if e["root_cause"] == cause), None)
    if entry is None:
        entry = {"root_cause": cause, "attempts": []}
        m["entries"].append(entry)
    entry["attempts"].append(att)
    save_memory(m)
    append({"type": "round", "accepted": True, "cause": cause, "session": a.session, "ts": ts})
    sync(f"sim: round {rnd} {a.op} [{cause}]")
    print(f"deployed round {rnd}")


def cmd_reject(a):
    if pending(load_memory()):
        die("observe the pending attempt first")
    append({"type": "round", "accepted": False, "note": a.note, "session": a.session, "ts": now()})
    sync("sim: round with no accepted edit")
    print("recorded round with no edit")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("start", help="record a session and print whether a round is due")
    s.add_argument("--session")
    s.add_argument("--model", default="unknown")
    s.add_argument("--domain", default=Path.cwd().name)
    s.set_defaults(fn=cmd_start)

    s = sub.add_parser("correct", help="log one owner correction")
    s.add_argument("--session", required=True)
    s.add_argument("--cause", required=True)
    s.add_argument("--text", required=True)
    s.set_defaults(fn=cmd_correct)

    sub.add_parser("status").set_defaults(fn=cmd_status)
    sub.add_parser("install", help="copy protocol and rules into each SIM_INSTALL_DIR folder (default ~/.kiro/steering)").set_defaults(
        fn=lambda a: (install(), print("installed")))
    sub.add_parser("show", help="print the full memory and rules").set_defaults(fn=cmd_show)

    s = sub.add_parser("observe", help="measure the pending attempt; record with --held")
    s.add_argument("--held", choices=["yes", "no", "partial"])
    s.add_argument("--regressed", nargs="*")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_observe)

    s = sub.add_parser("deploy", help="apply the selected edit and record it")
    s.add_argument("--session", required=True)
    s.add_argument("--model", default="unknown")
    s.add_argument("--cause", required=True)
    s.add_argument("--op", choices=["add", "remove", "revise"], required=True)
    s.add_argument("--rule", required=True)
    s.add_argument("--old")
    s.add_argument("--rationale", required=True)
    s.add_argument("--predict", required=True)
    s.add_argument("--domain", default=Path.cwd().name)
    s.add_argument("--external", action="store_true", help="record an edit made outside rules.md")
    s.add_argument("--target")
    s.set_defaults(fn=cmd_deploy)

    s = sub.add_parser("reject", help="record a round where no candidate was accepted")
    s.add_argument("--session", required=True)
    s.add_argument("--note", default="")
    s.set_defaults(fn=cmd_reject)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
