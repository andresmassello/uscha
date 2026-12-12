import io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import run_in, findings_file
from _witness import floor_complete
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
HOOK = os.path.join(kit, "hooks", "guard-pr-gate.py")
INSTALLER = os.path.join(kit, "install-uscha.py")
NL, DQ = chr(10), chr(34)
TMPS = []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-hp-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_QA_LEDGER",
           "USCHA_LEDGER"):
    ENV.pop(_k, None)
AGENT = dict(ENV, CLAUDECODE="1")
XPY = sys.executable.replace(chr(92), "/")
EMIT = NL.join([
    "import os, time",
    "os.makedirs(" + DQ + "reports" + DQ + ", exist_ok=True)",
    "open(os.path.join(" + DQ + "reports" + DQ + ", " + DQ + "junit.xml" + DQ + "), " + DQ + "w"
    + DQ + ").write(" + DQ + "<testsuite tests=" + DQ + " + chr(34) + " + DQ + "1" + DQ
    + " + chr(34) + " + DQ + " timestamp=" + DQ + " + chr(34) + repr(time.time()) + chr(34) + "
    + DQ + "><testcase name=" + DQ + " + chr(34) + " + DQ + "t" + DQ + " + chr(34) + " + DQ
    + "/></testsuite>" + DQ + ")",
]) + NL


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-hp-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


sh = lambda d, *argv: run_in(d, *argv, env=ENV)


def q(d, *argv, **kw):
    return subprocess.run([sys.executable, ENG] + list(argv), cwd=d,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace", env=kw.get("env", ENV))


def ledger_bytes(d):
    with io.open(os.path.join(d, "QA-LEDGER.json"), "rb") as fh:
        return fh.read()


def ledger(d):
    return json.loads(ledger_bytes(d).decode("utf-8"))


def project(prefix, ready=False):
    d = tmp(prefix)
    write(os.path.join(d, "api", "mod.py"), "v = 0" + NL)
    write(os.path.join(d, "api", "run.py"), EMIT)
    write(os.path.join(d, "uscha.config.json"), json.dumps(
        {"defaults": {"qa_tools_external": ["cr"], "qa_tools_order": ["cr"],
                      "test_command_python": [XPY, "run.py"]},
         "repos": [{"name": "api", "path": "api", "type": "python"}],
         "integration": {"enabled": False}}, indent=2) + NL)
    write(os.path.join(d, ".gitignore"), "__pycache__/" + NL)
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"],
                 ["git", "config", "user.name", "t"]):
        sh(d, *argv)
    sh(d, "git", "add", "-A"); sh(d, "git", "commit", "-qm", "base")
    q(d, "init", "--config", "uscha.config.json")
    if ready:
        q(d, "test-run", "--repo", "api")
        rv = json.loads(q(d, "review-start", "--repo", "api", "--tool", "cr", "--iteration", "1",
                          "--json").stdout)["id"]
        q(d, "log-step", "--repo", "api", "--tool", "cr", "--iteration", "1", "--reported", "0",
          "--gated-reported", "0", "--tests-passed", "true", "--review", rv, "--findings", findings_file(d, "cr", rv))
        floor_complete(ENG, d, "QA-LEDGER.json", "api", dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO))   # ADR-070
    return d


def phase(d):
    return q(d, "phase", "--repo", "api", "--require", "pr-ready")


def hook(payload, env=None, raw=None):
    data = raw if raw is not None else json.dumps(payload)
    return subprocess.run([sys.executable, HOOK], input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8",
                          errors="replace", env=env or dict(ENV, USCHA_QA_LEDGER=ENG))


def bash(cmd, cwd):
    return {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd}


def mcp(name, cwd, **inp):
    return {"tool_name": name, "tool_input": dict({"owner": "o", "repo": "r", "title": "t",
                                                   "head": "h", "base": "main"}, **inp),
            "cwd": cwd}


def measure():
    # --- AC-GI-40: the A-F6 reproduction -- no actor, no lift; with one, the actor is recorded
    d = project("af6", ready=True)
    q(d, "escalate", "--repo", "api", "--reason", "touches a fast-path protected path")
    before = ledger_bytes(d)
    bare = q(d, "resolve-escalation", "--repo", "api", "--note", "reviewed")
    still = phase(d)
    unchanged = ledger_bytes(d) == before
    ok = q(d, "resolve-escalation", "--repo", "api", "--human", "Ana", "--note", "ADR-9 written")
    e = ledger(d)["escalations"][-1]
    res["AC-GI-40"] = bool(bare.returncode == 2 and "--human" in bare.stdout and unchanged
                           and still.returncode == 1 and ok.returncode == 0
                           and e.get("resolved_by") == "Ana" and e.get("human_declared") is True
                           and e.get("resolution_note") == "ADR-9 written"
                           and phase(d).returncode == 0)
    why["AC-GI-40"] = "bare rc=%s %r unchanged=%s | ok rc=%s rec=%r" % (
        bare.returncode, bare.stdout[-160:], unchanged, ok.returncode, e)

    # --- AC-GI-41: the four commands that lift `escalated` refuse in the agent's shell
    d = project("marker")
    q(d, "escalate", "--repo", "api", "--reason", "r")
    q(d, "production-finding", "--repo", "api", "--title", "t", "--evidence", "log:1")
    q(d, "spec-doubt", "--repo", "api", "--note", "n")
    q(d, "spec-change-request", "--repo", "api", "--source", "PF-001",
      "--requested-change", "c", "--evidence", "log:2")
    hn = ["--human", "Ana", "--note", "decided"]
    calls = [["resolve-escalation", "--repo", "api"] + hn,
             ["production-finding", "--id", "PF-001", "--resolve"] + hn,
             ["spec-doubt", "--id", "SD-001", "--resolve", "--decision", "SPEC amended"] + hn,
             ["spec-change-request", "--id", "SCR-001", "--resolve", "--decision", "rejected"]
             + hn]
    refused = []
    for argv in calls:
        b = ledger_bytes(d)
        r = q(d, *argv, env=AGENT)
        refused.append(r.returncode == 2 and ledger_bytes(d) == b and "CLAUDECODE" in r.stdout)
    # an EMPTY marker is still the agent's shell, and a zero-width "name" is not a declaration
    b = ledger_bytes(d)
    empty = q(d, *calls[0], env=dict(ENV, CLAUDECODE=""))
    zw = q(d, "resolve-escalation", "--repo", "api", "--human", chr(0x200b), "--note", chr(0x200b))
    refused.append(empty.returncode == 2 and zw.returncode == 2 and ledger_bytes(d) == b)
    human = [q(d, *argv).returncode for argv in calls]
    res["AC-GI-41"] = bool(all(refused) and human == [0, 0, 0, 0])
    why["AC-GI-41"] = "refused=%r human rc=%r" % (refused, human)

    # --- AC-GI-42: legacy resolved escalations read "actor not recorded"; curate records where
    # its human came from
    d = project("legacy")
    q(d, "escalate", "--repo", "api", "--reason", "r")
    led = ledger(d)
    led["escalations"][-1]["resolved_at"] = "2026-01-01T00:00:00Z"
    led.pop("integrity", None)        # a ledger an older engine wrote, edited as data
    write(os.path.join(d, "QA-LEDGER.json"), json.dumps(led, indent=2) + NL)
    rd = q(d, "readiness")
    write(os.path.join(d, "narr.json"), json.dumps([
        {"type": "decision_trace", "statement": "totals are never rounded", "files": []},
        {"type": "decision_trace", "statement": "ids are never reused", "files": []}]))
    q(d, "discover", "--repo", "api", "--narrated", os.path.join(d, "narr.json"))
    delta = json.load(io.open(os.path.join(d, "api", "discovery", "CANDIDATE-DELTA.json"),
                              encoding="utf-8"))
    oids = [o["id"] for o in delta["observations"]]
    q(d, "curate", "--repo", "api", "--obs", oids[0], "--verdict", "preserve", "--human", "Ana")
    q(d, "curate", "--repo", "api", "--obs", oids[1], "--verdict", "preserve")
    cur = ledger(d).get("curation") or []
    src = [c.get("human_source") for c in cur]
    res["AC-GI-42"] = bool(rd.returncode in (0, 1) and "actor not recorded" in rd.stdout
                           and src == ["flag", "os-user"])
    why["AC-GI-42"] = "readiness=%r sources=%r" % (rd.stdout[-200:], src)

    # --- AC-GI-43: while red, the hook blocks a ready-for-review PR in every shape it can read
    red = project("red")
    blocked = {
        "gh pr create": hook(bash("gh pr create --title t --body b", red)),
        "gh pr ready": hook(bash("git push && gh pr ready 12", red)),
        "mcp create": hook(mcp("mcp__github__create_pull_request", red)),
        "mcp create draft=false": hook(mcp("mcp__github__create_pull_request", red, draft=False)),
        "mcp update draft=false": hook(mcp("mcp__github__update_pull_request", red, draft=False,
                                           pullNumber=3)),
        # the 2.12.0 fresh review's bypasses, each one a shape gh accepts
        "gh pr new": hook(bash("gh pr new -t x", red)),
        "global flag first": hook(bash("gh --repo o/r pr create -t x", red)),
        "--draft=0": hook(bash("gh pr create --draft=0 -t x", red)),
        "draft as a value": hook(bash("gh pr create --body --draft -t x", red)),
        "undo in a comment": hook(bash("gh pr ready 5 # --undo", red)),
        "second line": hook(bash("echo hi" + NL + "gh pr create -t x", red)),
        "env prefix": hook(bash("GH_TOKEN=x command gh pr create -t x", red)),
        # quoted, as a shell needs it on Windows (unquoted, bash itself eats the backslashes)
        "cd into the project": hook(bash("cd " + chr(39) + red + chr(39) + " && gh pr create -t x",
                                         HOME_ISO)),
        "PowerShell": hook({"tool_name": "PowerShell", "tool_input": {"command": "gh pr create"},
                            "cwd": red}),
        "mcp update draft string": hook(mcp("mcp__github__update_pull_request", red,
                                            draft="false", pullNumber=3)),
        "mcp mark ready": hook(mcp("mcp__github__mark_pr_ready_for_review", red, pullNumber=3)),
    }
    bad = {k: (r.returncode, r.stderr[-120:]) for k, r in blocked.items()
           if not (r.returncode == 2 and "pr-ready" in r.stderr)}
    res["AC-GI-43"] = not bad
    why["AC-GI-43"] = "not blocked: %r" % bad

    # --- AC-GI-44: drafts pass while red; anything passes when pr-ready; other calls pass
    green = project("green", ready=True)
    passes = {
        "draft --draft": hook(bash("gh pr create --draft --title t", red)),
        "draft -d": hook(bash("gh pr create -d -t t", red)),
        "mcp draft": hook(mcp("mcp__github__create_pull_request", red, draft=True)),
        "mcp update title": hook(mcp("mcp__github__update_pull_request", red, pullNumber=3)),
        "push": hook(bash("git push -u origin feature", red)),
        "read": hook({"tool_name": "Read", "tool_input": {"file_path": "x"}, "cwd": red}),
        "green create": hook(bash("gh pr create --title t", green)),
        "green ready": hook(bash("gh pr ready 12", green)),
        "green mcp": hook(mcp("mcp__github__create_pull_request", green)),
        # the review's false positives: a draft whose body holds shell punctuation, prose that
        # mentions the command, and MCP tools whose names merely contain the operation
        "draft body with a pipe": hook(bash("gh pr create -t x --body " + chr(39) + "a | b; c"
                                            + chr(39) + " --draft", red)),
        "draft multi-line body": hook(bash("gh pr create -t x --body " + DQ + "l1" + NL + "l2"
                                           + DQ + " --draft", red)),
        "draft heredoc body": hook(bash("gh pr create --title t --body " + DQ + "$(cat <<"
                                        + chr(39) + "EOF" + chr(39) + NL + "x | y; z" + NL
                                        + "EOF" + NL + ")" + DQ + " --draft", red)),
        "commit message": hook(bash("git commit -m " + chr(39) + "docs: explain gh pr create"
                                    + chr(39), red)),
        "grep": hook(bash("grep -rn " + chr(39) + "gh pr ready" + chr(39) + " docs/", red)),
        "mcp review": hook(mcp("mcp__github__create_pull_request_review", red, pullNumber=3)),
        "mcp update branch": hook(mcp("mcp__github__update_pull_request_branch", red,
                                      draft=False, pullNumber=3)),
        "ready --undo": hook(bash("gh pr ready 5 --undo", red)),
    }
    bad = {k: (r.returncode, r.stderr[-120:]) for k, r in passes.items() if r.returncode != 0}
    res["AC-GI-44"] = bool(not bad and phase(green).returncode == 0)
    why["AC-GI-44"] = "blocked: %r" % bad

    # --- AC-GI-45: no ledger up the cwd -> allow; ledger but no engine, or a bad payload -> block
    bare_dir = tmp("noledger")
    nol = hook(bash("gh pr create --title t", bare_dir))
    noeng = hook(bash("gh pr create --title t", red),
                 env=dict(ENV, USCHA_QA_LEDGER=os.path.join(bare_dir, "missing.py")))
    junk = hook(None, raw="{not json")
    sub = os.path.join(red, "api")
    nested = hook(bash("gh pr create --title t", sub))
    # the kit's default layout: the ledger in a control folder BESIDE the repo
    ws = tmp("sibling")
    write(os.path.join(ws, "api", "mod.py"), "v = 0" + NL)
    ctl = os.path.join(ws, "control")
    write(os.path.join(ctl, "c.json"), json.dumps(
        {"defaults": {}, "repos": [{"name": "api", "path": "../api", "type": "python"}],
         "integration": {"enabled": False}}) + NL)
    q(ctl, "init", "--config", "c.json")
    sib = hook(bash("gh pr create -t x", os.path.join(ws, "api")))
    # two repos, one green and one red: the cwd decides which one the gate reads
    two = project("two-repos", ready=True)
    write(os.path.join(two, "web", "mod.py"), "v = 0" + NL)
    led = ledger(two)
    led["config"]["repos"].append({"name": "web", "path": "web", "type": "python"})
    led["repos"]["web"] = {"type": "python", "path": "web", "snapshots": [], "iterations": []}
    led.pop("integrity", None)
    write(os.path.join(two, "QA-LEDGER.json"), json.dumps(led, indent=2) + NL)
    in_green = hook(bash("gh pr create -t x", os.path.join(two, "api")))
    in_red = hook(bash("gh pr create -t x", os.path.join(two, "web")))
    at_root = hook(bash("gh pr create -t x", two))
    # a ledger WAS found and it configures no repo: the gate has no verdict, so it is not green (the old `all([])` was True)
    emp = tmp("norepos")
    write(os.path.join(emp, "uscha.config.json"), json.dumps({"repos": []}) + NL)
    q(emp, "init", "--config", "uscha.config.json")
    emp_before = ledger_bytes(emp)
    emp_gate = q(emp, "pr-gate", "--cwd", ".")
    try:
        emp_doc = json.loads(emp_gate.stdout)
    except ValueError:
        emp_doc = {}
    emp_ready = hook(bash("gh pr create --title t", emp))
    emp_draft = hook(bash("gh pr create --draft --title t", emp))
    nol_gate = q(bare_dir, "pr-gate", "--cwd", ".")
    empty_ok = bool(emp_gate.returncode == 1 and emp_doc.get("ok") is False and emp_doc.get("repos") == []
                    and "init --add-repo" in str(emp_doc.get("reason"))
                    and ledger_bytes(emp) == emp_before
                    and emp_ready.returncode == 2 and "init --add-repo" in emp_ready.stderr
                    and emp_draft.returncode == 0
                    and nol_gate.returncode == 0 and '"ok": true' in nol_gate.stdout)
    res["AC-GI-45"] = bool(empty_ok and nol.returncode == 0 and noeng.returncode == 2
                           and "missing.py" in noeng.stderr and junk.returncode == 2
                           and nested.returncode == 2 and sib.returncode == 2
                           and in_green.returncode == 0 and in_red.returncode == 2
                           and "web" in in_red.stderr and at_root.returncode == 2)
    why["AC-GI-45"] = ("empty-config gate: rc=%s %r ready=%s %r draft=%s nogate=%s; " % (
        emp_gate.returncode, emp_doc, emp_ready.returncode, emp_ready.stderr[-120:], emp_draft.returncode, nol_gate.returncode)
                       + "noledger=%s noengine=%s %r junk=%s nested=%s sibling=%s %r green=%s %r "
                       "red=%s root=%s") % (
        nol.returncode, noeng.returncode, noeng.stderr[-120:], junk.returncode,
        nested.returncode, sib.returncode, sib.stderr[-120:], in_green.returncode,
        in_green.stderr[-160:], in_red.returncode, at_root.returncode)

    # --- AC-GI-46: a draft opened while red is recorded as an exception and changes nothing
    d = project("exception")
    ph_before = phase(d)
    nobody = q(d, "pr-opened-not-ready", "--repo", "api")
    r = q(d, "pr-opened-not-ready", "--repo", "api", "--requested-by", "Ana",
          "--note", "draft for early feedback")
    ev = [e for e in ledger(d).get("events") or [] if e.get("kind") == "pr-opened-not-ready"]
    rd = q(d, "readiness")
    ph_after = phase(d)
    res["AC-GI-46"] = bool(nobody.returncode == 2 and r.returncode == 0 and len(ev) == 1 and ev[0].get("origin") == "agent"
                           and ev[0].get("missing") and ev[0].get("phase")
                           and "exception" in rd.stdout.lower()
                           and "pr-opened-not-ready" in rd.stdout
                           and ph_before.stdout == ph_after.stdout
                           # 2.14.0: the retrospective prints it too (owed since 2.12.0)
                           and "EXCEPTION pr-opened-not-ready" in q(d, "summary").stdout)
    why["AC-GI-46"] = "rc=%s %r ev=%r readiness=%r" % (r.returncode, r.stdout[-150:], ev,
                                                      rd.stdout[-200:])

    # --- AC-GI-49: the review's fifth way out -- re-running `init` erased open escalations from
    # the agent's shell. A ledger that holds an open human gate is not re-initialised.
    d = project("reinit", ready=True)
    q(d, "escalate", "--repo", "api", "--reason", "r")
    b = ledger_bytes(d)
    again = q(d, "init", "--config", "uscha.config.json", env=AGENT)
    kept = ledger_bytes(d) == b and phase(d).returncode == 1
    q(d, "resolve-escalation", "--repo", "api", "--human", "Ana", "--note", "closed")
    after = q(d, "init", "--config", "uscha.config.json")
    res["AC-GI-49"] = bool(again.returncode == 2 and "open human gate" in again.stdout and kept
                           and after.returncode == 0)
    why["AC-GI-49"] = "again rc=%s %r kept=%s after rc=%s" % (
        again.returncode, again.stdout[-160:], kept, after.returncode)

    # --- AC-GI-48: install / doctor / uninstall handle guard-pr-gate.py like the golden hook
    h = tmp("install")
    claude = os.path.join(h, ".claude")
    write(os.path.join(claude, "settings.json"), json.dumps({"hooks": {"PreToolUse": [
        {"matcher": "Bash", "hooks": [{"type": "command", "command": "foreign-guard"}]}]}}))

    def inst(*argv):
        return subprocess.run([sys.executable, INSTALLER] + list(argv) + ["--home", h, "--json"],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              encoding="utf-8", errors="replace", env=ENV)
    i = inst("install", "--target", "claude")
    files = [os.path.isfile(os.path.join(claude, "hooks", n))
             for n in ("block-approved-writes.py", "guard-pr-gate.py")]
    st = json.load(io.open(os.path.join(claude, "settings.json"), encoding="utf-8"))
    cmds = [it.get("command", "") for g in st["hooks"]["PreToolUse"] for it in g.get("hooks", [])]
    doc = inst("doctor", "--target", "claude")
    u = inst("uninstall", "--target", "claude")
    st2 = json.load(io.open(os.path.join(claude, "settings.json"), encoding="utf-8"))
    cmds2 = [it.get("command", "") for g in st2.get("hooks", {}).get("PreToolUse", [])
             for it in g.get("hooks", [])]
    res["AC-GI-48"] = bool(i.returncode == 0 and all(files)
                           and any("guard-pr-gate.py" in c for c in cmds)
                           and "foreign-guard" in cmds
                           and doc.returncode == 0 and DQ + "pr_guard" + DQ + ": " + DQ
                           + "enforced" + DQ in doc.stdout
                           and u.returncode == 0 and cmds2 == ["foreign-guard"]
                           and not os.path.exists(os.path.join(claude, "hooks",
                                                               "guard-pr-gate.py")))
    why["AC-GI-48"] = "install rc=%s files=%r cmds=%r doctor=%r uninstall rc=%s after=%r" % (
        i.returncode, files, cmds, doc.stdout[-200:], u.returncode, cmds2)


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
sidecar(kit, ".hp-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
