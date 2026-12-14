#!/usr/bin/env python3
"""Stop hook for ADR-069 -- a turn cannot end over blocking drift from the method.

What it does
------------
When the agent tries to end its turn, the hook asks the engine (`qa_ledger.py drift --json`). Blocking drift is
code changed after the last witnessed `test-run`, or a commit after the last recorded review; the other three
signals only advise. With blocking drift, no confirmed unexpired exit and `method_guard.mode` = `block` (the
default):

  - the FIRST attempt of the turn is blocked (exit 2; stderr is what Claude Code hands back to the agent) and
    names what is missing and the ways out: run `test-run` / the review loop, or leave the method explicitly with
    `method-exit` (a human confirms it, in their own terminal);
  - the SECOND attempt passes and the engine records a `drift_ignored` event, which `readiness` and `uscha-status`
    show until the repo is sealed. One block per turn: never a loop, never a silent pass.

Assumption about the payload (Claude Code, `Stop` event): the JSON on stdin carries `stop_hook_active` (true when
Claude is already continuing because a Stop hook blocked it), `cwd`, `session_id`, `transcript_path` and
`hook_event_name`. "The second attempt of the turn" is `stop_hook_active == true`. It is also true after ANY Stop
hook forced a continuation (another plugin's, not only this one), so a foreign hook that blocks first makes this
one's first attempt look like the second: it then passes and records `drift_ignored`, which errs toward the agent
being let through with a trace, never toward a trap. Exit 2 plus stderr is the documented way to block a Stop.
Only `Stop` is registered, not `SubagentStop`. (Checked against the Claude Code hooks documentation, 2026-12: Stop takes
no matcher; the payload also carries `permission_mode`, `last_assistant_message`, `background_tasks` and `session_crons`;
Claude Code caps consecutive stop-hook continuations at 8, resetting when a tool is called -- far above this hook's one.)

Edges
-----
No `QA-LEDGER.json` up the cwd -> allow (not a uscha project). The engine missing, failing, timing out or printing
no verdict -> block once naming the error; the second attempt passes and records `guard_error` (best effort: it
needs the engine). A payload that cannot be read cannot be told from a second attempt, so it passes with a note on
stderr rather than trap the agent. The doctor probe (`uscha_doctor_probe` in the payload) only proves the hook runs.

What it CANNOT do
-----------------
It runs only where a blocking Stop hook exists (Claude Code); every other target reports `method_guard: advisory`
in `doctor` and shows the drift in `uscha-status` instead. It judges the TREE against the LEDGER, never what the
agent said, and an agent that writes the ledger by hand, or a project whose config lowers the mode, leaves a trace
(`readiness`, `uscha-status` and the PR guard list a lowered mode) but is not stopped.
"""
import json
import os
import subprocess
import sys

TAG = "uscha method guard (ADR-069)"
MAX_ITEMS = 6


def engine_path():
    env = os.environ.get("USCHA_QA_LEDGER")
    if env:
        return env
    here = os.path.dirname(os.path.realpath(__file__))
    root = os.path.dirname(here)
    # installed: ~/.claude/hooks/ beside ~/.claude/skills/; Codex plugin staged up to 2.30.0: <root>/hooks beside <root>/skills;
    # Claude plugin from the marketplace (source ./uscha-kit): <root>/hooks beside <root>/.claude/skills
    candidates = [os.path.join(root, sub, "uscha-devloop", "qa_ledger.py")
                  for sub in ("skills", os.path.join(".claude", "skills"))]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return candidates[0]


def _norm(p):
    return os.path.normcase(os.path.realpath(p))


def _within(child, parent):
    c, pa = _norm(child), _norm(parent)
    return c == pa or c.startswith(pa.rstrip(os.sep) + os.sep)


def _maps(ledger_path, cwd):
    try:
        with open(ledger_path, encoding="utf-8") as fh:
            repos = (json.load(fh).get("config") or {}).get("repos") or []
    except (OSError, ValueError, AttributeError):
        return False
    base = os.path.dirname(ledger_path)
    return any(isinstance(r, dict) and _within(cwd, os.path.join(base, r.get("path") or "."))
               for r in repos)


def find_ledger(start):
    """A copy of the engine's `_find_ledger_up` (as guard-pr-gate.py carries one): USCHA_LEDGER; else an ancestor's
    QA-LEDGER.json; else one in an immediate child folder of an ancestor whose config maps the cwd."""
    env = os.environ.get("USCHA_LEDGER")
    if env:
        return env if os.path.isfile(env) else None
    d = os.path.realpath(start)
    while True:
        if os.path.isfile(os.path.join(d, "QA-LEDGER.json")):
            return os.path.join(d, "QA-LEDGER.json")
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    d = os.path.realpath(start)
    while True:
        parent = os.path.dirname(d)
        if parent == d:
            return None
        try:
            kids = sorted(os.listdir(parent))
        except OSError:
            kids = []
        for k in kids:
            cand = os.path.join(parent, k, "QA-LEDGER.json")
            if os.path.isfile(cand) and _maps(cand, start):
                return cand
        d = parent


def say(text):
    print("%s: %s" % (TAG, text), file=sys.stderr)


def engine(eng, args, cwd, timeout):
    return subprocess.run([sys.executable, eng] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, cwd=cwd)


def record(eng, ledger, kind, note):
    """Best effort: the trace of a pass that was not clean. The engine takes the ledger lock; the hook never writes."""
    try:
        r = engine(eng, ["drift-record", "--ledger", ledger, "--kind", kind, "--note", note[:480]],
                   os.path.dirname(ledger), 60)
        if r.returncode != 0:
            say("could not record %s: %s" % (kind, (r.stderr or r.stdout).strip()[-200:]))
    except (OSError, subprocess.SubprocessError) as exc:
        say("could not record %s: %s" % (kind, exc))


def measure(eng, cwd):
    """(verdict dict, None) or (None, why the guard could not measure)."""
    if not os.path.isfile(eng):
        return None, "the uscha engine was not found at %s" % eng
    try:
        r = engine(eng, ["drift", "--json", "--cwd", cwd], cwd, 120)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, "the engine could not run: %s" % exc
    try:
        verdict = json.loads(r.stdout)
    except ValueError:
        return None, "the engine exited %s without a verdict: %s" % (r.returncode, (r.stderr or r.stdout).strip()[-300:])
    if r.returncode != 0 or not isinstance(verdict, dict):
        return None, "the engine exited %s: %s" % (r.returncode, (r.stderr or r.stdout).strip()[-300:])
    return verdict, None


def explain(verdict):
    lines = []
    for it in (verdict.get("blocking") or [])[:MAX_ITEMS]:
        where = " [%s]" % it["repo"] if it.get("repo") else ""
        paths = " (%s)" % ", ".join(it.get("paths") or []) if it.get("paths") else ""
        lines.append("  - signal %s%s %s: %s%s" % (it.get("signal"), where, it.get("id"), it.get("text"), paths))
    if len(verdict.get("blocking") or []) > MAX_ITEMS:
        lines.append("  - ... and %d more (`qa_ledger.py drift`)" % (len(verdict["blocking"]) - MAX_ITEMS))
    repos = sorted(set(i.get("repo") for i in verdict.get("blocking") or [] if i.get("repo")))
    lines.append("Close the gap, then end the turn: `qa_ledger.py test-run --repo %s` for code changed after the last "
                 "run, the review loop (`review-start` ... `log-step`) for a commit after the last review. To leave "
                 "the method deliberately: `qa_ledger.py method-exit --reason \"...\" --requested-by agent`, and ask "
                 "the human to confirm it in their own terminal (`method-exit --confirm <ID> --by <NAME>`); an exit "
                 "suspends only this block, never pr-gate or check-terminado. Ending the turn again now passes and "
                 "records `drift_ignored` in the ledger, which the human sees in `readiness` until the seal."
                 % (repos[0] if repos else "<REPO>"))
    return "\n".join(lines)


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        say("the hook could not read its input; it cannot tell a first attempt from a second, so it lets the turn end")
        return 0
    if not isinstance(payload, dict):
        say("unexpected hook payload shape; the turn ends")
        return 0
    if payload.get("uscha_doctor_probe") is True:
        return 0
    active = payload.get("stop_hook_active") is True
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) and payload.get("cwd") else os.getcwd()
    ledger = find_ledger(cwd)
    if ledger is None:
        return 0                               # not a uscha project: the hook is global
    eng = engine_path()
    verdict, problem = measure(eng, cwd)
    if verdict is None:
        if not active:
            say("BLOCKED once: the method guard could not measure drift (%s). End the turn again to proceed; the "
                "pass is recorded as guard_error." % problem)
            return 2
        if os.path.isfile(eng):
            record(eng, ledger, "guard_error", problem)
        else:
            say("guard_error not recorded (no engine): %s" % problem)
        return 0
    if not verdict.get("blocks_turn"):
        return 0
    if not active:
        say("BLOCKED: this turn leaves the method with blocking drift and no confirmed exit.\n" + explain(verdict))
        return 2
    items = ", ".join("%s%s" % (i.get("id"), " (%s)" % ", ".join((i.get("paths") or [])[:3]) if i.get("paths") else "")
                      for i in verdict.get("blocking") or [])
    record(eng, ledger, "drift_ignored", "turn ended over blocking drift: " + items)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
