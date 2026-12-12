import io, json, os, re, shutil, subprocess, sys, tempfile, time
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
NL = chr(10)
CR, JD, IM = "code-review", "judgment-day", "improve"
FLOOR = (CR, JD, IM)
OWN = tempfile.mkdtemp(prefix="uscha-pr-")           # everything this block makes lives under one directory it removes at the end
HOME_ISO = os.path.join(OWN, "home")
os.makedirs(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER"):
    ENV.pop(_k, None)
res, why = {}, {}
N = [0]
BEFORE = [None]
# ADR: review-precision -- see docs/adr/ADR-077-review-precision.md


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def sh(d, *argv):
    return subprocess.run(list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                          encoding="utf-8", errors="replace", env=ENV)


def q(d, *argv):
    return run_q(d, *argv, eng=ENG, env=ENV, merge=False)


def project(label, order=FLOOR):
    """a git repo `api` (python) with the real engine's ledger; the three floor tools are declared external so they resolve"""
    N[0] += 1
    d = os.path.join(OWN, "%s-%d" % (label, N[0]))
    os.makedirs(d)
    write(os.path.join(d, "a.py"), "v = 0" + NL)
    write(os.path.join(d, "VERSION"), "1.0.0" + NL)
    write(os.path.join(d, ".gitignore"), "__pycache__/" + NL + ".uscha/" + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL)
    cfg = {"defaults": {"qa_tools_external": list(FLOOR), "qa_tools_order": list(order), "acceptance_file": "ACCEPTANCE.md"},
           "repos": [{"name": "api", "path": ".", "type": "python"}], "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"],
                 ["git", "config", "commit.gpgsign", "false"], ["git", "add", "-A"], ["git", "commit", "-qm", "base"]):
        sh(d, *argv)
    r = q(d, "init", "--config", "uscha.config.json")
    assert r.returncode == 0, r.stdout + r.stderr
    return d


def report(tool, rid, ids, gated=0):
    """a minimal real report in the ADR-070 format: a header, a scope, one heading per finding id and the counts line"""
    out = "# %s report %s%s%s" % (tool, rid, NL, NL)
    out += ("Scope: the diff under review, read end to end, with the callers of every changed function and the tests that "
            "cover them. Every finding below names its file:line and a reproduction." + NL + NL)
    for i in ids:
        out += "## %s -- MEDIUM -- a finding%sEvidence: file:line and a reproduction.%s%s" % (i, NL, NL, NL)
    return out + "reported: %d, gated (BLOCKER+CRITICAL+HIGH): %d%s" % (len(ids), gated, NL)


def n_steps(d, tool):
    its = read_ledger(d)["repos"]["api"]["iterations"]
    return sum(1 for s in its if s.get("tool") == tool and s.get("category", "agent") == "agent")


def rv_pass(d, tool, ids=None, rejected_ids=None, rejected=None, fixed=0, deferred=0, gated=0, gated_ids=None, extra=(), reported=None):
    """one witnessed pass with a report naming `ids` (no report when `ids` is None); returns the log-step process"""
    it = n_steps(d, tool) + 1
    r = q(d, "review-start", "--repo", "api", "--tool", tool, "--iteration", str(it), "--json")
    rid = json.loads(r.stdout)["id"]
    BEFORE[0] = raw(d)                    # the ledger as log-step finds it: a refused log-step must leave exactly these bytes
    argv = ["log-step", "--repo", "api", "--tool", tool, "--iteration", str(it), "--reported",
            str(len(ids) if ids is not None else (reported or 0)), "--gated-reported", str(gated), "--tests-passed", "true",
            "--review", rid, "--fixed", str(fixed), "--deferred", str(deferred)]
    if ids is not None:
        full = os.path.join(d, ".uscha", "reviews", "%s-%d.md" % (tool, it))
        write(full, report(tool, rid, ids, gated))
        argv += ["--findings", full]
    if gated_ids:
        argv += ["--gated-ids", ",".join(gated_ids)]
    if rejected_ids is not None:
        argv += ["--rejected-ids", ",".join(rejected_ids)]
    if rejected is not None:
        argv += ["--rejected", str(rejected)]
    return q(d, *argv, *extra)


def steps(d, tool=None):
    return [s for s in read_ledger(d)["repos"]["api"]["iterations"]
            if s.get("category", "agent") == "agent" and (tool is None or s.get("tool") == tool)]


def prec(d, *flags):
    """(exit code, parsed JSON, raw text) of `review-precision --json`"""
    r = q(d, "review-precision", "--json", *flags)
    try:
        return r.returncode, json.loads(r.stdout), r.stdout
    except ValueError:
        return r.returncode, {}, r.stdout + r.stderr


def row(doc, tool, period):
    for x in (doc.get("tools") or {}).get(tool) or []:
        if x.get("period") == period:
            return x
    return {}


def raw(d):
    with io.open(os.path.join(d, "QA-LEDGER.json"), "rb") as fh:
        return fh.read()


def near(x, want):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x - want) < 0.0006


# ------------------------------------------------------------------------------------------------------------------------------
def case01():
    """--rejected-ids records the ids on the step; an id absent from the pass's report is exit 2 and nothing is written"""
    p = []
    d = project("c1")
    r = rv_pass(d, CR, ["CR-01", "CR-02", "CR-03"], rejected_ids=["CR-02"])
    if r.returncode != 0:
        return False, "a valid --rejected-ids was refused: rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-200:])
    s = steps(d, CR)[-1]
    if s.get("rejected_ids") != ["CR-02"]:
        p.append("the step records rejected_ids=%r" % (s.get("rejected_ids"),))
    r = rv_pass(d, JD, ["JD-01", "JD-02"], rejected_ids=["JD-09"])
    before = BEFORE[0]
    if r.returncode != 2:
        p.append("an id that is not in the report: rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-160:]))
    if "JD-09" not in (r.stdout + r.stderr):
        p.append("the refusal does not name the id: %r" % ((r.stdout + r.stderr)[-160:],))
    if raw(d) != before:
        p.append("a refused log-step wrote the ledger")
    # a pass whose report did not count has no id an id could be in
    r = rv_pass(d, IM, None, rejected_ids=["IM-01"], reported=1)
    if r.returncode != 2:
        p.append("--rejected-ids on a pass with no report was not refused: rc=%s" % r.returncode)
    if raw(d) != BEFORE[0]:
        p.append("a refused log-step with no report wrote the ledger")
    # JD-13: an EMPTY --rejected-ids names no id to find absent, but a pass with no counted report still has no verdict to record
    r = rv_pass(d, IM, None, rejected_ids=[], reported=1)
    if r.returncode != 2 or "findings report" not in (r.stdout + r.stderr):
        p.append("--rejected-ids \"\" on a pass with no counted report: rc=%s %r" % (r.returncode, (r.stdout + r.stderr)[-160:]))
    if raw(d) != BEFORE[0]:
        p.append("a refused empty --rejected-ids wrote the ledger")
    return not p, "; ".join(p) or "--rejected-ids lands on the step; an id outside the report, or a pass with no report, is exit 2 with the ledger untouched"


def case02():
    """--rejected N with a different number of ids is exit 2; --rejected N alone is recorded as before and its pass does not count"""
    p = []
    d = project("c2")
    r = rv_pass(d, CR, ["CR-01", "CR-02", "CR-03"], rejected_ids=["CR-02"], rejected=2)
    before = BEFORE[0]
    if r.returncode != 2:
        p.append("--rejected 2 with one id: rc=%s" % r.returncode)
    if raw(d) != before:
        p.append("the refused pass wrote the ledger")
    r = rv_pass(d, CR, ["CR-01", "CR-02", "CR-03"], rejected_ids=["CR-02"], rejected=1)
    if r.returncode != 0:
        p.append("--rejected 1 with one id was refused: rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-160:]))
    d2 = project("c2b")
    r = rv_pass(d2, CR, ["CR-01", "CR-02", "CR-03"], rejected=2)
    if r.returncode != 0:
        return False, "--rejected 2 alone was refused: rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-160:])
    s = steps(d2, CR)[-1]
    if s.get("rejected") != 2 or s.get("rejected_ids"):
        p.append("--rejected 2 alone records rejected=%r rejected_ids=%r" % (s.get("rejected"), s.get("rejected_ids")))
    code, doc, txt = prec(d2)
    pr = row(doc, CR, "current")
    if pr.get("precision") != "UNMEASURED":
        p.append("a pass with only --rejected N counts toward precision: %r" % (pr.get("precision"),))
    return not p, "; ".join(p) or "a count that disagrees with the ids is exit 2, nothing written; --rejected N alone is recorded and does not count toward precision"


def case03():
    """a pass with a findings report and no --rejected-ids records rejected_ids: []; a pass without a report records no field"""
    p = []
    d = project("c3")
    rv_pass(d, CR, ["CR-01"])
    rv_pass(d, JD, None, reported=2, fixed=1)
    a, b = steps(d, CR)[-1], steps(d, JD)[-1]
    if a.get("rejected_ids") != []:
        p.append("a pass with a report and no flag records rejected_ids=%r" % (a.get("rejected_ids", "<absent>"),))
    if "rejected_ids" in b:
        p.append("a pass with no report records rejected_ids=%r" % (b.get("rejected_ids"),))
    return not p, "; ".join(p) or "a pass with a findings report records an empty rejected_ids; one without a report records no field"


def case04():
    """a rejected gated id does not close its debt: converged and pr-ready still name it until a fix"""
    p = []
    d = project("c4", order=(CR,))
    r = rv_pass(d, CR, ["CR-01", "CR-02"], rejected_ids=["CR-01"], gated=1, gated_ids=["CR-01"])
    if r.returncode != 0:
        return False, "the gated pass was refused: rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-200:])
    c = q(d, "converged", "--repo", "api")
    out = c.stdout + c.stderr
    if c.returncode == 0:
        p.append("converged holds although the only gated id was rejected")
    if "CR-01" not in out and "gated" not in out.lower():
        p.append("converged does not name the open debt: %r" % (out[-240:],))
    ph = q(d, "phase", "--repo", "api", "--require", "pr-ready")
    if ph.returncode == 0:
        p.append("phase --require pr-ready holds with an open rejected gated id")
    for what, o in (("converged", out), ("phase --require pr-ready", ph.stdout + ph.stderr)):
        if "CR-01" not in o:
            p.append("%s does not name the rejected gated id CR-01: %r" % (what, o[-240:]))
    return not p, "; ".join(p) or "converged and pr-ready keep refusing, naming code-review/CR-01, while the only gated id is merely rejected"


def case05():
    """precision = 1 - distinct rejected / distinct reported over the passes carrying the field; no reported finding reads n/a"""
    p = []
    d = project("c5")
    rv_pass(d, CR, ["CR-01", "CR-02", "CR-03", "CR-04"], rejected_ids=["CR-03"])
    rv_pass(d, CR, ["CR-05", "CR-06"])
    rv_pass(d, JD, [])
    code, doc, txt = prec(d)
    if code != 0:
        return False, "review-precision exited %s: %s" % (code, txt[-200:])
    pr = row(doc, CR, "current")
    if not near(pr.get("precision"), 1 - 1 / 6.0):
        p.append("code-review precision is %r, expected %.3f (1 - 1/6)" % (pr.get("precision"), 1 - 1 / 6.0))
    if (pr.get("reported_ids"), pr.get("rejected_ids")) != (6, 1):
        p.append("the counts behind it are %r/%r, expected 6 reported and 1 rejected" % (pr.get("reported_ids"), pr.get("rejected_ids")))
    if row(doc, JD, "current").get("precision") != "n/a":
        p.append("a tool with no reported finding reads %r, expected n/a" % (row(doc, JD, "current").get("precision"),))
    return not p, "; ".join(p) or "precision is 1 - 1/6 over six distinct reported ids; a tool with nothing reported reads n/a"


def case06():
    """passes without the field count only toward the action rate; a period with none reads precision UNMEASURED"""
    p = []
    d = project("c6")
    rv_pass(d, IM, None, reported=4, fixed=2, deferred=1)
    rv_pass(d, JD, ["JD-01", "JD-02"], fixed=1)
    code, doc, txt = prec(d)
    pi = row(doc, IM, "current")
    if pi.get("precision") != "UNMEASURED":
        p.append("a period whose passes all lack the field reads precision %r" % (pi.get("precision"),))
    if not near(pi.get("action_rate"), 0.75):
        p.append("the action rate of improve is %r, expected 0.75 ((2 + 1) / 4)" % (pi.get("action_rate"),))
    pj = row(doc, JD, "current")
    if not near(pj.get("precision"), 1.0) or not near(pj.get("action_rate"), 0.5):
        p.append("a pass with the field: precision %r action rate %r, expected 1.0 and 0.5" % (pj.get("precision"), pj.get("action_rate")))
    r = q(d, "review-precision")
    if "action rate" not in r.stdout or "UNMEASURED" not in r.stdout:
        p.append("the text does not name `action rate` and UNMEASURED: %r" % (r.stdout[-300:],))
    if re.search(r"precision[^\n]*75", r.stdout) and not re.search(r"action rate[^\n]*75", r.stdout):
        p.append("the action rate is printed under the word precision: %r" % (r.stdout[-300:],))
    return not p, "; ".join(p) or "a pass without the field feeds the action rate (3/4) only; its period reads precision UNMEASURED; the text labels it `action rate`"


def case07():
    """an id repeated across passes of a tool counts once per period"""
    p = []
    d = project("c7")
    rv_pass(d, CR, ["CR-01", "CR-02"], rejected_ids=["CR-01"])
    rv_pass(d, CR, ["CR-01", "CR-02", "CR-03"], rejected_ids=["CR-01"])
    code, doc, txt = prec(d)
    pr = row(doc, CR, "current")
    if (pr.get("reported_ids"), pr.get("rejected_ids")) != (3, 1):
        p.append("distinct reported/rejected are %r/%r, expected 3/1" % (pr.get("reported_ids"), pr.get("rejected_ids")))
    if not near(pr.get("precision"), 1 - 1 / 3.0):
        p.append("precision is %r, expected %.3f" % (pr.get("precision"), 1 - 1 / 3.0))
    return not p, "; ".join(p) or "CR-01 reported and rejected twice counts once: 3 distinct reported, 1 rejected"


def case08():
    """only the review tools of qa_tools_order appear; a static-run / ingest-gate step and a tool outside the order do not"""
    p = []
    d = project("c8")
    rv_pass(d, CR, ["CR-01"])
    write(os.path.join(d, "reports", "ruff.json"), "[]")
    r = q(d, "ingest-gate", "--repo", "api", "--iteration", "1", "--ruff", os.path.join(d, "reports", "ruff.json"))
    if r.returncode != 0:
        p.append("fixture: ingest-gate rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-160:]))
    # a step of a tool the order does not name (an agent step, so only the order keeps it out)
    rv_pass(d, "my-linter", ["ML-01"])
    code, doc, txt = prec(d)
    tools = sorted((doc.get("tools") or {}).keys())
    if tools != [CR]:
        p.append("the tools listed are %r, expected only %r (ruff and my-linter are not review tools of qa_tools_order)" % (tools, [CR]))
    return not p, "; ".join(p) or "only code-review appears: the ruff gate record and the agent step of a tool outside qa_tools_order are not measured"


def bump(d, version):
    write(os.path.join(d, "VERSION"), version + NL)
    r = q(d, "release-bump", "--version", version, "--version-path", "VERSION")
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", "release " + version)
    time.sleep(1.1)                                   # the timestamps have a one-second grain: the next pass must read as AFTER this bump
    return r


def case09():
    """a pass belongs to the first release_bumps record after it; passes after the last one are in `current`"""
    p = []
    d = project("c9")
    rv_pass(d, CR, ["CR-01", "CR-02"], rejected_ids=["CR-01"])                 # -> 1.0.1
    r = bump(d, "1.0.1")
    if r.returncode != 0:
        return False, "fixture: release-bump rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-200:])
    rv_pass(d, CR, ["CR-03", "CR-04", "CR-05", "CR-06"], rejected_ids=["CR-03"])   # -> 1.0.2
    r = bump(d, "1.0.2")
    if r.returncode != 0:
        return False, "fixture: release-bump rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-200:])
    rv_pass(d, CR, ["CR-07"])                                                # -> current
    code, doc, txt = prec(d)
    periods = [x.get("period") for x in (doc.get("tools") or {}).get(CR) or []]
    if periods != ["1.0.1", "1.0.2", "current"]:
        p.append("the periods are %r, expected ['1.0.1', '1.0.2', 'current']" % (periods,))
    for per, want in (("1.0.1", 0.5), ("1.0.2", 0.75), ("current", 1.0)):
        if not near(row(doc, CR, per).get("precision"), want):
            p.append("%s precision is %r, expected %.2f" % (per, row(doc, CR, per).get("precision"), want))
    return not p, "; ".join(p) or "the three passes land in 1.0.1, 1.0.2 and current by the first release record after each"


def readiness_view(d):
    r = q(d, "readiness", "--json")
    try:
        j = json.loads(r.stdout)
    except ValueError:
        return r.returncode, None, r.stdout + r.stderr
    return r.returncode, j, r.stdout


def case10():
    """readiness prints one advisory line for `current` and carries it in --json; score, caps and exit codes do not move with verdicts"""
    p = []
    a = project("c10a")                                                      # verdicts: none rejected (field [])
    b = project("c10b")                                                      # the same passes with verdicts
    for d, rej in ((a, None), (b, ["CR-02"])):
        rv_pass(d, CR, ["CR-01", "CR-02"], rejected_ids=rej)
        rv_pass(d, JD, ["JD-01"], rejected_ids=rej and ["JD-01"])
    ra, ja, _ = readiness_view(a)
    rb, jb, _ = readiness_view(b)
    if ja is None or jb is None:
        return False, "readiness --json did not parse"
    for key in ("score", "raw", "status", "cap_reason", "cap_source"):
        if ja.get(key) != jb.get(key):
            p.append("%s moved with verdicts: %r vs %r" % (key, ja.get(key), jb.get(key)))
    if ra != rb:
        p.append("the readiness exit code moved with verdicts: %s vs %s" % (ra, rb))
    ph = [q(d, "phase", "--repo", "api", "--require", "pr-ready").returncode for d in (a, b)]
    cv = [q(d, "converged", "--repo", "api").returncode for d in (a, b)]
    if ph[0] != ph[1] or cv[0] != cv[1]:
        p.append("phase/converged exit codes moved with verdicts: %r %r" % (ph, cv))
    rp = jb.get("review_precision") or {}
    cur = (rp.get("current") or {}) if isinstance(rp, dict) else {}
    if not cur or CR not in cur:
        p.append("readiness --json carries no review_precision.current for code-review: %r" % (rp,))
    elif not near((cur.get(CR) or {}).get("precision"), 0.5):
        p.append("the JSON precision of code-review is %r, expected 0.5" % ((cur.get(CR) or {}).get("precision"),))
    t = q(b, "readiness").stdout
    lines = [x for x in t.splitlines() if x.startswith("--- review precision")]
    if len(lines) != 1 or "current" not in lines[0] or "advisory" not in lines[0]:
        p.append("readiness prints %r, expected one advisory `--- review precision` line naming `current`" % (lines,))
    # read-only: neither verb moves the ledger
    before = raw(b)
    q(b, "review-precision")
    q(b, "review-precision", "--json")
    q(b, "readiness")
    if raw(b) != before:
        p.append("review-precision / readiness wrote the ledger")
    return not p, "; ".join(p) or "one advisory line and a JSON field for `current`; score, raw, status, caps and the exit codes of readiness, phase and converged are the same with and without verdicts; nothing is written"


for ac, fn in (("AC-PR-01", case01), ("AC-PR-02", case02), ("AC-PR-03", case03), ("AC-PR-04", case04), ("AC-PR-05", case05),
               ("AC-PR-06", case06), ("AC-PR-07", case07), ("AC-PR-08", case08), ("AC-PR-09", case09), ("AC-PR-10", case10)):
    try:
        v, w = fn()
    except Exception as exc:                     # a broken case is RED, never a silent pass
        v, w = False, "case raised %s: %s" % (type(exc).__name__, exc)
    res[ac], why[ac] = v, w
st.rmtree_robust(OWN)
sidecar(kit, ".review-precision-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T233_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
