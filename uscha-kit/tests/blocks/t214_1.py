import importlib.util, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
PRE = os.path.join(kit, "hooks", "guard-pr-gate.py")
res, why = {}, {}

spec = importlib.util.spec_from_file_location("uscha_guard_for_t214", PRE)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

ENG = "python qa_ledger.py "
D = chr(36)
BT = chr(96)


def hook_rc(command):
    """The real hook process, on a payload with no ledger up the cwd: only the method guard can block."""
    payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
               "cwd": tempfile.gettempdir()}
    env = dict(os.environ)
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_LEDGER"):
        env.pop(k, None)
    return subprocess.run([sys.executable, PRE], input=json.dumps(payload), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env).returncode


# --- AC-MG-21: a `$` in a LATER argument of another literal verb is not method-exit intent ---------------
PASSES = [
    ENG + "facts --check " + D + "(cat list)",
    ENG + "facts --check " + D + "A " + D + "B",
    ENG + "test-run --repo " + D + "REPO",
    ENG + "readiness --cwd " + chr(34) + D + "PWD" + chr(34),
    ENG + "--cwd . facts --check " + D + "(cat list)",
    ENG + "--repo=api test-run --note " + BT + "date" + BT,
    "uscha facts --check " + D + "(cat list)",
]


def case21():
    notes = []
    for c in PASSES:
        got = guard.method_exit_intent(c)
        if got is not None:
            notes.append("false positive %r -> %s" % (c, got))
    # end to end through the real hook process
    for c in (PASSES[0], PASSES[1]):
        if hook_rc(c) != 0:
            notes.append("hook refused %r" % c)
    return not notes, "; ".join(notes) or "%d legitimate commands pass" % len(PASSES)


# --- AC-MG-22: every form 2.23.0 blocked stays blocked; the human-only verbs are ONE constant ------------
BLOCKED = [
    ENG + "method-exit --confirm MX-1 --by me",
    ENG + "method-exit --requested-by human --reason x",
    ENG + "method-exit --reason " + chr(34) + "a " + D + "b" + chr(34),
    ENG + D + "M --confirm X",
    ENG + D + "{M:-method}-exit --confirm X",
    ENG + D + "(echo method-exit) --confirm X",
    ENG + "--cwd . " + D + "M --requested-by human",
    ENG + D + "M " + D + "N",
    ENG + D + "M --reason " + BT + "echo --confirm" + BT,
    "env -u CLAUDECODE " + ENG + "method-exit --reason x",
    "bash -c " + chr(39) + ENG + "method-exit --confirm X" + chr(39),
]


def case22():
    notes = []
    for c in BLOCKED:
        if guard.method_exit_intent(c) is None:
            notes.append("now passes: %r" % c)
    if hook_rc(BLOCKED[0]) != 2:
        notes.append("hook does not refuse a literal method-exit --confirm")
    # the agent's own request still passes
    if guard.method_exit_intent(ENG + "method-exit --reason x --requested-by agent") is not None:
        notes.append("an agent request is refused")
    # the human-only verbs are ONE constant: a verb added to it gets the same treatment, nothing else changes
    consts = getattr(guard, "HUMAN_ONLY_VERBS", None)
    if not consts or "method-exit" not in consts:
        notes.append("no HUMAN_ONLY_VERBS constant naming method-exit")
    else:
        extra = "floor-exception-probe"
        before = guard.method_exit_intent(ENG + extra + " --confirm X")
        guard.HUMAN_ONLY_VERBS = tuple(consts) + (extra,)
        try:
            after_confirm = guard.method_exit_intent(ENG + extra + " --confirm X")
            after_req = guard.method_exit_intent(ENG + extra + " --requested-by human")
            after_agent = guard.method_exit_intent(ENG + extra + " --requested-by agent")
            after_built = guard.method_exit_intent(ENG + extra + " --reason " + D + "(x)")
        finally:
            guard.HUMAN_ONLY_VERBS = consts
        if before is not None:
            notes.append("a verb outside the constant is refused (%s)" % before)
        if not after_confirm or not after_req or not after_built:
            notes.append("a verb added to the constant is not human-only")
        if after_agent is not None:
            notes.append("a verb added to the constant refuses the agent's own request")
    return not notes, "; ".join(notes) or "%d forms stay blocked, the verb list is one constant" % len(BLOCKED)


# --- AC-MG-23: floor-exception is a human-only verb, the same refusals as method-exit -------------------------
def case23():
    notes = []
    consts = getattr(guard, "HUMAN_ONLY_VERBS", ())
    if "floor-exception" not in consts:
        notes.append("HUMAN_ONLY_VERBS does not name floor-exception")
    refused = [
        ENG + "floor-exception --confirm FE-1 --by me",
        ENG + "floor-exception --repo r --tool judgment-day --reason x --requested-by human",
        ENG + "floor-exception --reason " + chr(34) + "a " + D + "b" + chr(34),
        ENG + D + "M --confirm FE-1",
        ENG + "--cwd . " + D + "M --requested-by human",
        "env -u CLAUDECODE " + ENG + "floor-exception --reason x",
        "bash -c " + chr(39) + ENG + "floor-exception --confirm FE-1" + chr(39),
    ]
    for c in refused:
        if guard.method_exit_intent(c) is None:
            notes.append("passes: %r" % c)
    if hook_rc(refused[0]) != 2:
        notes.append("hook does not refuse a literal floor-exception --confirm")
    ok = ENG + "floor-exception --repo r --tool judgment-day --reason x --requested-by agent"
    if guard.method_exit_intent(ok) is not None:
        notes.append("an agent floor-exception request is refused")
    if hook_rc(ok) != 0:
        notes.append("hook refuses an agent floor-exception request")
    got = guard.method_exit_intent(ENG + "floor-exception --confirm FE-1 --by me") or ""
    if "floor-exception" not in got:
        notes.append("the refusal does not name the verb: %r" % got)
    return not notes, "; ".join(notes) or "%d floor-exception forms refused, the agent request passes" % len(refused)


def measured(fn):
    try:
        return fn()
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, exc)


res["AC-MG-21"], why["AC-MG-21"] = measured(case21)
res["AC-MG-22"], why["AC-MG-22"] = measured(case22)
res["AC-MG-23"], why["AC-MG-23"] = measured(case23)
sidecar(kit, ".method-guard3-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T214_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
