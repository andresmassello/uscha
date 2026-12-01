import json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
GUARD = os.path.join(kit, "hooks", "guard-pr-gate.py")
STUB = 'import json\nprint(json.dumps({"ok": True, "repos": []}))\n'
NOT_FOUND = "engine was not found"
TMPS, res, why = [], {}, {}


def tmp(prefix):
    d = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    TMPS.append(d)
    return d


def layout(guard_src, engine_sub):
    """A kit root holding hooks/guard-pr-gate.py and, when engine_sub is given, a stub engine under it."""
    base = tmp("u203k")
    os.makedirs(os.path.join(base, "hooks"))
    shutil.copy2(guard_src, os.path.join(base, "hooks", "guard-pr-gate.py"))
    if engine_sub:
        d = os.path.join(base, *engine_sub, "uscha-devloop")
        os.makedirs(d)
        with open(os.path.join(d, "qa_ledger.py"), "w", encoding="utf-8") as fh:
            fh.write(STUB)
    return base


def run_guard(base):
    """Run the layout's guard on a ready-for-review `gh pr create` inside a uscha project (a ledger up the cwd)."""
    proj = tmp("u203p")
    with open(os.path.join(proj, "QA-LEDGER.json"), "w", encoding="utf-8") as fh:
        fh.write("{}")
    payload = json.dumps({"tool_name": "Bash", "cwd": proj, "tool_input": {"command": "gh pr create --title x --body y"}})
    env = {k: v for k, v in os.environ.items() if k not in ("USCHA_LEDGER", "USCHA_QA_LEDGER")}
    r = subprocess.run([sys.executable, os.path.join(base, "hooks", "guard-pr-gate.py")], input=payload,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                       errors="replace", timeout=60, env=env)
    return r.returncode, (r.stderr or "")


def case40():
    rc, err = run_guard(layout(GUARD, (".claude", "skills")))
    return rc == 0 and NOT_FOUND not in err, "plugin layout: exit %s, %s" % (rc, err.strip()[:160])


def case41():
    rc, err = run_guard(layout(GUARD, ("skills",)))
    return rc == 0 and NOT_FOUND not in err, "codex layout: exit %s, %s" % (rc, err.strip()[:160])


def case42():
    r = subprocess.run(["git", "-C", root, "show", "65955cc:uscha-kit/hooks/guard-pr-gate.py"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    if r.returncode != 0:
        return None, "git or commit 65955cc unavailable"
    old = os.path.join(tmp("u203o"), "guard-pr-gate.py")
    with open(old, "wb") as fh:
        fh.write(r.stdout)
    rc, err = run_guard(layout(old, (".claude", "skills")))
    return rc == 2 and NOT_FOUND in err, "old guard in the plugin layout: exit %s, %s" % (rc, err.strip()[:160])


def case43():
    rc, err = run_guard(layout(GUARD, None))
    return rc == 2 and NOT_FOUND in err, "no engine anywhere: exit %s, %s" % (rc, err.strip()[:160])


try:
    for key, fn in (("AC-UX-40", case40), ("AC-UX-41", case41), ("AC-UX-42", case42), ("AC-UX-43", case43)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".guardlayout-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T203_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
