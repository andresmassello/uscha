import io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_in, run_q, findings_file
from _witness import floor_complete
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
PREV_TAG = "v2.10.1"
NL, DQ = chr(10), chr(34)
TMPS = []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-nv-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS"):
    ENV.pop(_k, None)
XPY = sys.executable.replace(chr(92), "/")
# a declared test command that writes a fresh JUnit report on every run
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
    d = tempfile.mkdtemp(prefix="uscha-nv-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


sh = lambda d, *argv: run_in(d, *argv, env=ENV)


q = lambda d, *argv, **kw: run_q(d, *argv, eng=kw.get('eng', ENG), env=ENV, merge=True)


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8",
                           errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def commit_all(d, msg):
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", msg)


def project(prefix, repos=(("api", "api"),), order=("cr",)):
    d = tmp(prefix)
    for name, path in repos:
        write(os.path.join(d, path, "mod.py"), "v = 0" + NL)
        write(os.path.join(d, path, "run.py"), EMIT)
    defaults = {"qa_tools_external": list(order), "test_command_python": [XPY, "run.py"]}
    if order:
        defaults["qa_tools_order"] = list(order)       # none -> window mode
    write(os.path.join(d, "uscha.config.json"), json.dumps(
        {"defaults": defaults,
         "repos": [{"name": n, "path": p, "type": "python"} for n, p in repos],
         "integration": {"enabled": False}}, indent=2) + NL)
    write(os.path.join(d, ".gitignore"), "__pycache__/" + NL)
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"],
                 ["git", "config", "user.name", "t"]):
        sh(d, *argv)
    commit_all(d, "base")
    q(d, "init", "--config", "uscha.config.json")
    return d


def setv(d, v, path="api"):
    write(os.path.join(d, path, "mod.py"), "v = %d" % v + NL)


def review(d, it, repo="api", tool="cr"):
    r = q(d, "review-start", "--repo", repo, "--tool", tool, "--iteration", str(it), "--json")
    return json.loads(r.stdout)["id"]


def log(d, it, gated, rv=None, repo="api", tool="cr", eng=ENG, ids=None):
    argv = ["log-step", "--repo", repo, "--tool", tool, "--iteration", str(it), "--reported",
            str(gated), "--gated-reported", str(gated), "--tests-passed", "true"]
    if rv:
        argv += ["--review", rv, "--findings", findings_file(d, tool, rv, gated, gated)]
    if ids:
        argv += ["--gated-ids", ids]
    return q(d, *argv, eng=eng)


def defer_by_id(d, fid, repo="api"):
    """2.14.0 (ADR-060): a deferral names its id and a HUMAN confirms it -- the whole-file rule
    these cases were first written against no longer closes a debt for a step with ids"""
    write(os.path.join(d, "ISSUES-DEFERRED.md"), "- defers: " + fid + " -- accepted" + NL)
    return q(d, "confirm-deferral", "--repo", repo, "--id", fid, "--human", "tester",
             "--note", "accepted")


def phase(d, repo="api", eng=ENG):
    return q(d, "phase", "--repo", repo, "--require", "pr-ready", eng=eng)


def trun(d, repo="api", eng=ENG, order=False, floor=True):
    r = q(d, "test-run", "--repo", repo, eng=eng)
    if floor and eng == ENG and "PASSED" in r.stdout:
        # 2.25.0 (ADR-070): the completion floor; `order` also gives the loop's own tool a clean real pass (seal cases)
        floor_complete(ENG, d, "QA-LEDGER.json", repo, ENV, include_order=order)
    return r


ledger = read_ledger


def measure():
    prev = git_show(PREV_TAG + ":uscha-kit/skills/uscha-devloop/qa_ledger.py")
    pe = None
    if prev is not None:
        pe = os.path.join(tmp("prev-eng"), "qa_ledger.py")
        write(pe, __import__("_legacy_en").to_english(prev))

    # --- AC-GI-50: TLC path M1 -- flag v0, fix, log, review v1 clean, revert to v0, re-test.
    # The v2.10.1 engine, driven the same way without --review, reaches pr-ready (SHIPPED PROBE).
    d = project("m1")
    trun(d)
    rv = review(d, 1); setv(d, 1); log(d, 1, 1, rv)
    rv = review(d, 2); log(d, 2, 0, rv)
    setv(d, 0); trun(d)
    ph = phase(d)
    ok = (ph.returncode == 1 and "saw a different source than the tree now" in ph.stdout
          and "api/mod.py" in ph.stdout)
    if pe is None:
        res["AC-GI-50"] = None
        why["AC-GI-50"] = PREV_TAG + " engine not reachable (no git, or the tag is absent)"
    else:
        o = project("m1-prev")
        trun(o, eng=pe)
        setv(o, 1); log(o, 1, 1, eng=pe); log(o, 2, 0, eng=pe)
        setv(o, 0); trun(o, eng=pe)
        old = phase(o, eng=pe)
        res["AC-GI-50"] = bool(ok and old.returncode == 0)
        why["AC-GI-50"] = "current rc=%s %r | %s rc=%s (want 0)" % (
            ph.returncode, ph.stdout[-200:], PREV_TAG, old.returncode)

    # --- AC-GI-51: TLC path M2 -- the review saw v1, the agent reverts BEFORE logging: the step
    # carries the REVIEWED tree, so Anchor refuses the clean verdict on v0
    d = project("m2")
    trun(d)
    rv = review(d, 1); setv(d, 1); log(d, 1, 1, rv)
    rv = review(d, 2); setv(d, 0); log(d, 2, 0, rv); trun(d, floor=False)
    st = ledger(d)["repos"]["api"]["iterations"][-1]
    ph = phase(d)
    res["AC-GI-51"] = bool(ph.returncode == 1 and st.get("review") == rv
                           and (st.get("reviewed") or {}).get("tree")
                           and "saw a different source than the tree now" in ph.stdout)
    why["AC-GI-51"] = "rc=%s step=%r %r" % (ph.returncode, st.get("review"), ph.stdout[-200:])

    # --- AC-GI-52: TLC path Lies -- after the debt closed on v1, a clean verdict on the flagged
    # content (v0) contradicts the record: Memory
    d = project("lies")
    rv = review(d, 1); setv(d, 1); log(d, 1, 1, rv)
    rv = review(d, 2); log(d, 2, 0, rv)
    setv(d, 0); rv = review(d, 3); log(d, 3, 0, rv); trun(d)
    ph = phase(d)
    res["AC-GI-52"] = bool(ph.returncode == 1 and "the record contradicts itself" in ph.stdout)
    why["AC-GI-52"] = "rc=%s %r" % (ph.returncode, ph.stdout[-200:])

    # --- AC-GI-53: the audit's A-F2 -- the same tool+iteration re-logged clean with no review
    d = project("af2")
    trun(d)
    rv = review(d, 1); log(d, 1, 1, rv); log(d, 1, 0)
    st = ledger(d)["repos"]["api"]["iterations"][-1]
    ph = phase(d)
    res["AC-GI-53"] = bool(ph.returncode == 1 and st.get("unwitnessed")
                           and "is unwitnessed" in ph.stdout)
    why["AC-GI-53"] = "rc=%s unwitnessed=%r" % (ph.returncode, st.get("unwitnessed"))

    # --- AC-GI-54: vacuity -- a real fix still converges
    d = project("fix")
    rv = review(d, 1); setv(d, 2); trun(d); log(d, 1, 1, rv)
    rv = review(d, 2); log(d, 2, 0, rv)
    ph = phase(d)
    res["AC-GI-54"] = ph.returncode == 0
    why["AC-GI-54"] = "rc=%s %r" % (ph.returncode, ph.stdout[-200:])

    # --- AC-GI-55: a deferral closes the debt and is printed as a deferral
    d = project("defer")
    trun(d)
    rv = review(d, 1); log(d, 1, 1, rv, ids="F-1")
    defer_by_id(d, "cr/F-1")
    rv = review(d, 2); log(d, 2, 0, rv)
    ph = phase(d)
    rd = q(d, "readiness")
    res["AC-GI-55"] = bool(ph.returncode == 0
                           and "1 gated finding(s) deferred, not fixed" in rd.stdout)
    why["AC-GI-55"] = "rc=%s readiness=%r" % (ph.returncode, rd.stdout[-300:])

    # --- AC-GI-56: a docs-only commit after convergence leaves it converged (Anchor compares
    # source-relevant content only)
    commit_all(d, "evidence")
    write(os.path.join(d, "NOTES.md"), "notes" + NL)
    write(os.path.join(d, "api", "NOTES.md"), "notes inside the repo" + NL)
    commit_all(d, "docs only")
    ph = phase(d)
    res["AC-GI-56"] = ph.returncode == 0
    why["AC-GI-56"] = "rc=%s %r" % (ph.returncode, ph.stdout[-200:])

    # --- AC-GI-57: a v2.10.1 ledger (steps with no review) loads and converges as before;
    # readiness names the steps that predate witnessed reviews
    if pe is None:
        res["AC-GI-57"] = None
        why["AC-GI-57"] = PREV_TAG + " engine not reachable (no git, or the tag is absent)"
    else:
        lg = project("legacy")
        trun(lg, eng=pe)
        log(lg, 1, 0, eng=pe)
        floor_complete(ENG, lg, "QA-LEDGER.json", "api", ENV, include_order=True)   # 2.25.0: the floor, on the upgraded ledger
        ph = phase(lg)
        rd = q(lg, "readiness")
        res["AC-GI-57"] = bool(ph.returncode == 0
                               and "predate witnessed reviews" in rd.stdout)
        why["AC-GI-57"] = "rc=%s readiness=%r" % (ph.returncode, rd.stdout[-300:])

    # --- AC-GI-58: --review naming an unknown, an already-logged or another tool's review is
    # recorded unwitnessed, named, and never counts
    d = project("badrv", order=("cr", "jd"))
    trun(d)
    other = review(d, 1, tool="jd")
    log(d, 1, 0, "RV-99")
    s1 = ledger(d)["repos"]["api"]["iterations"][-1].get("unwitnessed") or ""
    log(d, 1, 0, other)
    s2 = ledger(d)["repos"]["api"]["iterations"][-1].get("unwitnessed") or ""
    rv = review(d, 2); log(d, 2, 0, rv)
    log(d, 2, 0, rv)
    s3 = ledger(d)["repos"]["api"]["iterations"][-1].get("unwitnessed") or ""
    cv = q(d, "converged", "--repo", "api")
    res["AC-GI-58"] = bool("unknown review RV-99" in s1 and "was started for" in s2
                           and "already logged" in s3 and cv.returncode != 0)
    why["AC-GI-58"] = "s1=%r s2=%r s3=%r cv=%s" % (s1, s2, s3, cv.returncode)

    # ------------- the 2.11.0 fresh review: four more paths, each now a RED case -------------
    # --- AC-GI-59: window mode (no qa_tools_order) -- a tool's debt does not leave with the
    # window: cr flags v0, then jd reviews v0 clean three times
    d = project("window", order=())
    cfg = json.loads(io.open(os.path.join(d, "uscha.config.json"), encoding="utf-8").read())
    cfg["defaults"]["qa_tools_external"] = ["cr", "jd"]
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    trun(d)
    rv = review(d, 1); log(d, 1, 3, rv)
    for it in (1, 2, 3):
        rv = review(d, it, tool="jd"); log(d, it, 0, rv, tool="jd")
    ph = phase(d)
    res["AC-GI-59"] = bool(ph.returncode == 1 and "cr: 3 gated finding(s)" in ph.stdout)
    why["AC-GI-59"] = "rc=%s %r" % (ph.returncode, ph.stdout[-250:])

    # --- AC-GI-60: a GATED step logged without --review still opens a debt (on the state it was
    # logged at), and log-step says on stderr that the step is unwitnessed
    d = project("unwit-gated")
    trun(d)
    lg = log(d, 1, 3)
    rv = review(d, 1); log(d, 1, 0, rv)
    ph = phase(d)
    res["AC-GI-60"] = bool(ph.returncode == 1 and "is UNWITNESSED" in lg.stdout
                           and "cr: 3 gated finding(s)" in ph.stdout)
    why["AC-GI-60"] = "rc=%s log=%r" % (ph.returncode, lg.stdout[-200:])

    # --- AC-GI-61: removing a deferral after it closed a debt un-defers it -- Anchor compares
    # ISSUES-DEFERRED.md too
    d = project("undefer")
    trun(d)
    rv = review(d, 1); log(d, 1, 1, rv, ids="F-1")
    defer_by_id(d, "cr/F-1")
    rv = review(d, 2); log(d, 2, 0, rv)
    before = phase(d).returncode
    os.remove(os.path.join(d, "ISSUES-DEFERRED.md"))
    ph = phase(d)
    res["AC-GI-61"] = bool(before == 0 and ph.returncode == 1
                           and "ISSUES-DEFERRED.md changed since the last review" in ph.stdout)
    why["AC-GI-61"] = "before=%s after=%s %r" % (before, ph.returncode, ph.stdout[-200:])

    # --- AC-GI-62: what a review saw is wider than ADR-039's source filter: an honest fix of a
    # flagged tracked template converges, and an unreviewed .py edit under a reports/ package
    # after convergence is refused
    d = project("content")
    write(os.path.join(d, "api", "templates", "page.html"), "<p>bug</p>" + NL)
    commit_all(d, "template")
    trun(d)
    rv = review(d, 1)
    write(os.path.join(d, "api", "templates", "page.html"), "<p>fixed</p>" + NL)
    log(d, 1, 1, rv)
    rv = review(d, 2); log(d, 2, 0, rv)
    commit_all(d, "fix the template")
    trun(d)                       # 2.25.0: the template fix is code for the floor, so the tests run on it (a stamp of a
    #                               test-run holds no non-source file, so it is committed first: REFERENCE names the limit)
    fixed = phase(d)
    write(os.path.join(d, "api", "reports", "service.py"), "x = 1" + NL)
    commit_all(d, "service under a reports package")
    unreviewed = phase(d)
    res["AC-GI-62"] = bool(fixed.returncode == 0 and unreviewed.returncode == 1
                           and "api/reports/service.py" in unreviewed.stdout)
    why["AC-GI-62"] = "fixed rc=%s %r | unreviewed rc=%s %r" % (
        fixed.returncode, fixed.stdout[-150:], unreviewed.returncode, unreviewed.stdout[-150:])

    # ------- the 2.11.0 model extension (Undefer, LogUnwitnessedGated): two more TLC paths -------
    # --- AC-GI-64: removing ISSUES-DEFERRED.md is not deferring -- a gated step logged while a
    # deferral was on disk is not closed by a clean review of the same source once it is gone
    d = project("undefer-close")
    write(os.path.join(d, "ISSUES-DEFERRED.md"), "- cr: deferred" + NL)
    trun(d)
    log(d, 1, 1)
    os.remove(os.path.join(d, "ISSUES-DEFERRED.md"))
    rv = review(d, 2); log(d, 2, 0, rv)
    ph = phase(d)
    res["AC-GI-64"] = bool(ph.returncode == 1 and "still open" in ph.stdout)
    why["AC-GI-64"] = "rc=%s %r" % (ph.returncode, ph.stdout[-250:])

    # --- AC-GI-65: TLC's shortest path once the closure rule held -- a stale review of v1 closes
    # the v0 debt, the deferral is removed, and a clean verdict on v0 must still contradict the
    # gated one (Memory: with no deferral on disk, removing one is not new content)
    d = project("undefer-memory")
    write(os.path.join(d, "ISSUES-DEFERRED.md"), "- cr: deferred" + NL)
    setv(d, 1); rv1 = review(d, 1); setv(d, 0)
    trun(d)
    log(d, 1, 1); log(d, 1, 0, rv1)
    os.remove(os.path.join(d, "ISSUES-DEFERRED.md"))
    rv = review(d, 2); log(d, 2, 0, rv)
    ph = phase(d)
    res["AC-GI-65"] = bool(ph.returncode == 1 and "the record contradicts itself" in ph.stdout)
    why["AC-GI-65"] = "rc=%s %r" % (ph.returncode, ph.stdout[-250:])

    # ------------------------------ the seal, every repo (ADR-057) ------------------------------
    two = (("backend-api", "backend-api"), ("mobile-app", "mobile-app"))
    t = project("seal-one-snap", repos=two)
    trun(t, "backend-api", order=True)
    commit_all(t, "evidence")
    ct = q(t, "check-terminado")
    # --- AC-GI-33: only the first repo was ever snapshotted -> UNMEASURED, naming the second
    res["AC-GI-33"] = bool(ct.returncode in (1, 2) and "mobile-app: UNMEASURED" in ct.stdout
                           and "[mobile-app] no snapshot recorded yet" in ct.stdout)
    why["AC-GI-33"] = "rc=%s %r" % (ct.returncode, ct.stdout[-300:])
    trun(t, "mobile-app", order=True)
    commit_all(t, "evidence 2")
    ct = q(t, "check-terminado")
    top = json.loads(q(t, "top", "--json").stdout or "{}")
    sealed = (top.get("terminado") or {}).get("sealed") or {}
    # --- AC-GI-32: both sealed -> exit 0, one line per repo, repos[] of two
    res["AC-GI-32"] = bool(ct.returncode == 0 and "backend-api: SEALED" in ct.stdout
                           and "mobile-app: SEALED" in ct.stdout and sealed.get("ok") is True
                           and len(sealed.get("repos") or []) == 2)
    why["AC-GI-32"] = "rc=%s keys=%r %r" % (ct.returncode, sorted(sealed), ct.stdout[-200:])
    # --- AC-GI-36: a docs-only commit keeps both sealed, with ADR-039's note
    write(os.path.join(t, "NOTES.md"), "n" + NL)
    commit_all(t, "docs only")
    j = json.loads(q(t, "check-terminado", "--json").stdout or "{}")
    res["AC-GI-36"] = bool(j.get("ok") is True
                           and all(b.get("ok") is True and b.get("note")
                                   for b in j.get("repos") or [{}]))
    why["AC-GI-36"] = "ok=%r notes=%r" % (j.get("ok"),
                                          [b.get("note") for b in j.get("repos") or []])
    # --- AC-GI-30: the audit's A-F9 -- a crash committed into the SECOND repo after its evidence
    setv(t, 1, "mobile-app")
    write(os.path.join(t, "mobile-app", "mod.py"), "v = 1 / 0" + NL)
    commit_all(t, "crash")
    ct = q(t, "check-terminado")
    res["AC-GI-30"] = bool(ct.returncode == 1 and "mobile-app: UNSEALED" in ct.stdout
                           and "backend-api: SEALED" in ct.stdout
                           and "[mobile-app] stale seal: source changed" in ct.stdout)
    why["AC-GI-30"] = "rc=%s %r" % (ct.returncode, ct.stdout[-300:])

    # --- AC-GI-63: the summary line names the repo that decided the aggregate -- the broken one,
    # not an unmeasured one listed before it
    u = project("seal-lead", repos=two)
    trun(u, "mobile-app", order=True)
    commit_all(u, "evidence")
    write(os.path.join(u, "mobile-app", "mod.py"), "v = 9" + NL)
    commit_all(u, "change")
    ct = q(u, "check-terminado")
    res["AC-GI-63"] = bool(ct.returncode == 1 and "backend-api: UNMEASURED" in ct.stdout
                           and "check-terminado: UNSEALED" in ct.stdout
                           and "(repo mobile-app)" in ct.stdout)
    why["AC-GI-63"] = "rc=%s %r" % (ct.returncode, ct.stdout[-250:])

    # --- AC-GI-34: one repo -> the 2.10 shape, byte for byte: no repos key, no prefix
    one = project("seal-single")
    trun(one, order=True)
    commit_all(one, "evidence")
    j = json.loads(q(one, "check-terminado", "--json").stdout or "{}")
    res["AC-GI-34"] = bool(sorted(j) == ["commit", "note", "ok", "reasons", "repo"]
                           and not any(str(r).startswith("[") for r in j.get("reasons") or []))
    why["AC-GI-34"] = "keys=%r" % (sorted(j),)

    # --- AC-GI-35: nested paths -- a repo at "." and another under it: the inner repo's reports
    # are not the outer repo's dirt, and an inner source change breaks both, named per repo
    n = project("nested", repos=(("backend-api", "."), ("mobile-app", "mobile-app")))
    trun(n, "backend-api", order=True)
    trun(n, "mobile-app", order=True)
    commit_all(n, "evidence")
    first = q(n, "check-terminado")
    write(os.path.join(n, "mobile-app", "mod.py"), "v = 7" + NL)
    commit_all(n, "inner change")
    second = q(n, "check-terminado")
    res["AC-GI-35"] = bool(first.returncode == 0 and second.returncode == 1
                           and "backend-api: UNSEALED" in second.stdout
                           and "mobile-app: UNSEALED" in second.stdout)
    why["AC-GI-35"] = "first rc=%s %r | second rc=%s %r" % (
        first.returncode, first.stdout[-200:], second.returncode, second.stdout[-200:])


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".nv-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
