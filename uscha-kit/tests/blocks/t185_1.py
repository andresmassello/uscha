import contextlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_q, qf_norm, findings_file
root = os.path.dirname(kit)
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
PREV_TAG = "v2.18.1"
NL = chr(10)
TOOLS = ["code-review", "judgment-day", "improve"]
TMPS = []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-pf2-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS"):
    ENV.pop(_k, None)
BAD = []
REPOS = ["api", "web"]
XML = "<testsuite tests='2' failures='0' errors='0'><testcase classname='t' name='test_AC_01_x'/><testcase classname='t' name='test_AC_02_y'/></testsuite>"
RUNNER = NL.join(["import os", "os.makedirs('reports', exist_ok=True)", "x = " + repr(XML),
                  "open(os.path.join('reports', 'junit.xml'), 'w').write(x + chr(10))"]) + NL
PHASE = ["phase", "--repo", "api", "--require", "pr-ready"]
READ_CMDS = (PHASE, ["readiness", "--json"], ["dashboard", "--json"], ["converged", "--repo", "api"])


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def git(d, *argv):
    p = subprocess.run(["git"] + list(argv), cwd=d, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                       env=ENV)
    if p.returncode != 0:
        BAD.append("git %s rc=%s %s" % (" ".join(argv[:2]), p.returncode, p.stdout[-100:]))
    return p


q = lambda d, *argv, **kw: run_q(d, *argv, eng=kw.get('eng', ENG), env=ENV)


def sig(p):
    # the dashboard stamps the second it was produced; that one field is the only clock in the
    # output of the four commands, so it is masked and everything else is compared byte for byte
    return (p.returncode, re.sub("(?s)" + chr(34) + "generated" + chr(34) + ": " + chr(34) + ".*?" + chr(34), "GENERATED", qf_norm(p.stdout), count=1), p.stderr)     # 2.25.0 (ADR-070): minus the floor's own additions


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def fixture():
    """one git repo, two python repos (api, web), each with a recorded test-run, a snapshot and
    one clean review step per QA tool: every gate has evidence to read, so every command walks
    the witness, the content state and the tree stamp for each repo."""
    d = tempfile.mkdtemp(prefix="uscha-pf2-")
    TMPS.append(d)
    for r in REPOS:
        write(os.path.join(d, r, "mod.py"), "v = 0" + NL)
        write(os.path.join(d, r, "run_tests.py"), RUNNER)
    conf = {"defaults": {"acceptance_file": "ACCEPTANCE.md", "qa_tools_order": TOOLS,
                         "qa_tools_external": TOOLS,
                         "test_command_python": [sys.executable.replace(chr(92), "/"), "run_tests.py"]},
            "repos": [{"name": r, "path": r, "type": "python"} for r in REPOS],
            "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), json.dumps(conf, indent=2) + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL + NL + "- [ ] AC-01 - x" + NL + "- [ ] AC-02 - y" + NL)
    write(os.path.join(d, ".gitignore"), "reports/" + NL + "__pycache__/" + NL)
    for argv in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                 ["add", "-A"], ["commit", "-qm", "base"]):
        git(d, *argv)
    q(d, "init", "--config", "uscha.config.json")
    for r in REPOS:
        for argv in (["test-run", "--repo", r], ["snapshot", "--repo", r, "--phase", "post"]):
            p = q(d, *argv)
            if p.returncode != 0:
                BAD.append("%s rc=%s %s" % (argv[0], p.returncode, p.stderr[-120:]))
        for t in TOOLS:
            try:
                rv = json.loads(q(d, "review-start", "--repo", r, "--tool", t, "--iteration", "1",
                                  "--json").stdout)["id"]
            except (ValueError, KeyError):
                BAD.append("review-start %s %s" % (r, t))
                continue
            p = q(d, "log-step", "--repo", r, "--tool", t, "--iteration", "1", "--reported", "0", "--gated-reported", "0",
                  "--files-changed", "0", "--tests-passed", "true", "--review", rv, "--findings", findings_file(d, t, rv))
            if p.returncode != 0:
                BAD.append("log-step rc=%s %s" % (p.returncode, p.stderr[-120:]))
    # ADR-073 amendment D: a lint-capable repo needs a witnessed static run to reach the completion floor
    from _witness import static_complete
    for r in REPOS:
        static_complete(ENG, d, "QA-LEDGER.json", r)
    return d


def load(eng, name):
    impl = os.path.join(os.path.dirname(eng), "_qa_ledger_impl.py")
    spec = importlib.util.spec_from_file_location(name, impl if os.path.isfile(impl) else eng)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_inproc(d, argv, mod=None):
    """the engine main(), in this process: (exit code, stdout, git argvs launched, the module)."""
    mod = mod or load(ENG, "uscha_engine_pf2")
    real_run = subprocess.run
    calls = []

    def counting(cmd, *a, **k):
        if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "git":
            calls.append(list(cmd))
        return real_run(cmd, *a, **k)
    cwd, out, rc = os.getcwd(), io.StringIO(), 0
    subprocess.run = counting
    try:
        os.chdir(d)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                mod.main(list(argv))
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 1
    finally:
        subprocess.run = real_run
        os.chdir(cwd)
    return rc, out.getvalue(), calls, mod


def n_of(calls, word):
    return len([c for c in calls if word in c])


def measure():
    d = fixture()
    BASE = len(BAD)
    # 2.25.0 (ADR-070): the completion floor reads the tree once more per repo (the git toplevel and HEAD, the diff and the
    # status against a stamp) -- a constant, not a growth with files or gates; the ceilings moved by what it measured.
    # 2.25.0 round 3 (ADR-070, AC-QF-40): ONE more launch per git work tree for the index flags (`git ls-files -v`, shared by
    # every configured repo in the tree; `git status` cannot print them), so the clean ceilings moved by exactly one and the
    # dirty ones by one where they were at the measured value (phase dirty has room): (7, 9) -> (8, 9), (10, 14) -> (11, 15),
    # (12, 15) -> (13, 16)
    # 2.25.0 round 4 (ADR-070, AC-QF-56): ONE more launch per read, the `git cat-file --batch` of the committed .gitignore files (the
    # flags and the untracked listing are the SAME `git ls-files`, and the content hashes are computed in the engine, so a dirty tree
    # costs nothing more): the clean ceilings moved by exactly one again, the dirty ones did not: (8, 9) -> (9, 9), (11, 15) -> (12, 15),
    # (13, 16) -> (14, 16)
    ceilings = {"phase": (9, 9), "readiness": (12, 15), "dashboard": (14, 16)}
    got = {}
    for tag in ("clean", "dirty"):
        if tag == "dirty":
            write(os.path.join(d, "api", "mod.py"), "v = 5" + NL)
        for name, argv in (("phase", PHASE), ("readiness", ["readiness", "--json"]),
                           ("dashboard", ["dashboard", "--json"])):
            rc, out, calls, _m = run_inproc(d, argv)
            got[(tag, name)] = (len(calls), n_of(calls, "status"), n_of(calls, "rev-parse"), rc, out)
    ok_run = bool(len(BAD) == BASE and all(v[4] for v in got.values()))
    # --- AC-PF-09 / 10 / 11: one command reads the tree once per repo, whatever the number of
    # gates it walks. 2.18.1 launched 10 / 28 / 46 git processes on this clean fixture.
    for ac, name in (("AC-PF-09", "phase"), ("AC-PF-10", "readiness"), ("AC-PF-11", "dashboard")):
        c_clean, c_dirty = got[("clean", name)][0], got[("dirty", name)][0]
        lim = ceilings[name]
        res[ac] = bool(ok_run and c_clean <= lim[0] and c_dirty <= lim[1])
        why[ac] = "%s launched %d git processes clean (ceiling %d), %d dirty (ceiling %d) bad=%r" % (
            name, c_clean, lim[0], c_dirty, lim[1], BAD[:2])
    # dashboard runs the readiness inside it: it costs what readiness costs, not half as much again
    res["AC-PF-11"] = bool(res["AC-PF-11"]
                           and got[("clean", "dashboard")][0] <= got[("clean", "readiness")][0] + 2
                           and got[("dirty", "dashboard")][0] <= got[("dirty", "readiness")][0] + 2)
    # --- AC-PF-12: the state questions are asked once per repo: git status and the toplevel / HEAD
    # rev-parse (2 per repo) are bounded by the number of repos, for all three commands.
    bad12 = [(k, v[1], v[2]) for k, v in got.items()
             if v[1] > len(REPOS) or v[2] > 2 * len(REPOS)]
    res["AC-PF-12"] = bool(ok_run and not bad12)
    why["AC-PF-12"] = "status/rev-parse over the bounds (repos=%d): %r" % (len(REPOS), bad12[:3])
    # --- AC-PF-13: the same bytes as v2.18.1, clean and dirty, on all four read-only commands.
    prev = git_show(PREV_TAG + ":uscha-kit/skills/uscha-devloop/qa_ledger.py")
    if prev is None:
        res["AC-PF-13"] = None
        why["AC-PF-13"] = PREV_TAG + " engine not reachable (no git, or a shallow clone)"
        res["AC-PF-14"] = None
        why["AC-PF-14"] = "needs the " + PREV_TAG + " engine as the reference"
    else:
        old = os.path.join(d, "prev_engine.py")
        write(old, __import__("_legacy_en").to_english(prev))
        diffs = []

        def same_everywhere(tag):
            # ADR-073 amendment D: a lint-capable repo's static run is bound to the tree it ran on, like the test-run;
            # re-witness it on the tree under comparison, so the new engine's extra gate reads the same as the old one's
            from _witness import floor_complete
            for r in REPOS:
                # everything the completion floor needs on THIS tree: tests, the three passes, the static run
                q(d, "test-run", "--repo", r)
                floor_complete(ENG, d, "QA-LEDGER.json", r, ENV, include_order=True)
            for argv in READ_CMDS:
                a, b = q(d, *argv, eng=old), q(d, *argv)
                if sig(a) != sig(b):
                    diffs.append(tag + ":" + argv[0])
                if not a.stdout:
                    diffs.append(tag + ":" + argv[0] + ":empty")
        same_everywhere("dirty")
        git(d, "checkout", "-q", "--", "api/mod.py")
        same_everywhere("clean")
        write(os.path.join(d, "web", "untracked " + chr(0xf1) + ".py"), "v = 1" + NL)
        os.remove(os.path.join(d, "web", "mod.py"))
        same_everywhere("untracked-and-deleted")
        git(d, "checkout", "-q", "--", "web/mod.py")
        os.remove(os.path.join(d, "web", "untracked " + chr(0xf1) + ".py"))
        res["AC-PF-13"] = bool(not diffs and len(BAD) == BASE)
        why["AC-PF-13"] = "differs from %s: %r bad=%r" % (PREV_TAG, diffs, BAD[:2])
        # --- AC-PF-14: the scope does not survive a command. One process, one module: read, edit
        # the source, run test-run (a command that writes), read again -- a read in a LATER command
        # sees the new state (it prints what a fresh v2.18.1 process prints on the same tree, not
        # what the earlier reads printed). This is not a claim about freshness inside one scoped
        # command: there, the tree is a single snapshot by design.
        mod = load(ENG, "uscha_engine_pf2_fresh")
        rc1, out1, _c, _m = run_inproc(d, ["readiness", "--json"], mod)
        write(os.path.join(d, "api", "mod.py"), "v = 9" + NL)
        rc2, out2, _c, _m = run_inproc(d, ["readiness", "--json"], mod)
        rc3, out3, _c, _m = run_inproc(d, ["test-run", "--repo", "api"], mod)
        # ADR-070 / ADR-073 amendment D: the edited tree is brought to what the floor needs (passes, static run), so the
        # engine under test is not capped by a floor the fixture never completed
        from _witness import floor_complete
        for r in REPOS:
            q(d, "test-run", "--repo", r)
            floor_complete(ENG, d, "QA-LEDGER.json", r, ENV, include_order=True)
        rc4, out4, _c, _m = run_inproc(d, ["readiness", "--json"], mod)
        rc5, out5, _c, _m = run_inproc(d, PHASE, mod)
        want4, want5 = q(d, "readiness", "--json", eng=old), q(d, *PHASE, eng=old)
        res["AC-PF-14"] = bool(len(BAD) == BASE and out1 and out2 != out1 and out4 != out2
                               and (rc4, qf_norm(out4)) == (want4.returncode, qf_norm(want4.stdout))
                               and (rc5, out5) == (want5.returncode, want5.stdout)
                               and getattr(mod, "_GIT_READS", None) is None)
        why["AC-PF-14"] = ("edit seen=%s test-run seen=%s readiness-equal=%s phase-equal=%s scope-closed=%s bad=%r"
                           % (out2 != out1, out4 != out2, qf_norm(out4) == qf_norm(want4.stdout), out5 == want5.stdout,
                              getattr(mod, "_GIT_READS", None) is None, BAD[:2]))
    # --- AC-PF-15: the scope is one command. Open for phase / readiness / dashboard / converged,
    # CLOSED for readiness --record and for every command that writes or runs the test command; a
    # return, an exit 0 and an exit 1 (phase-exit1 probe) all close it; _save drops it; a failed read and a shape that is not one of
    # the four state reads are never kept.
    seen = {}
    mod = load(ENG, "uscha_engine_pf2_scope")

    def probe(label, code=None):
        def f(args):
            seen[label] = getattr(mod, "_GIT_READS", None) is not None
            if code is not None:
                sys.exit(code)
        return f
    table = (("phase", PHASE), ("phase-exit1", PHASE), ("readiness", ["readiness", "--json"]),
             ("readiness-record", ["readiness", "--json", "--record"]),
             ("dashboard", ["dashboard", "--json"]), ("converged", ["converged", "--repo", "api"]),
             ("test-run", ["test-run", "--repo", "api"]),
             ("snapshot", ["snapshot", "--repo", "api", "--phase", "post"]),
             ("review-start", ["review-start", "--repo", "api", "--tool", "code-review", "--iteration", "2"]))
    fn = {"phase": "cmd_phase", "phase-exit1": "cmd_phase", "readiness": "cmd_readiness", "readiness-record": "cmd_readiness",
          "dashboard": "cmd_dashboard", "converged": "cmd_converged", "test-run": "cmd_test_run",
          "snapshot": "cmd_snapshot", "review-start": "cmd_review_start"}
    real = {n: getattr(mod, n) for n in set(fn.values())}
    cwd = os.getcwd()
    try:
        os.chdir(d)
        for label, argv in table:
            setattr(mod, fn[label], probe(label, 1 if label.endswith("exit1") else None))
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    mod.main(list(argv))
            except SystemExit:
                pass
            setattr(mod, fn[label], real[fn[label]])
            if getattr(mod, "_GIT_READS", None) is not None:
                seen[label + ":left-open"] = True
        want = {"phase": True, "phase-exit1": True, "readiness": True, "readiness-record": False, "dashboard": True,
                "converged": True, "test-run": False, "snapshot": False, "review-start": False}
        scope_ok = bool(all(seen.get(k) is v for k, v in want.items())
                        and not any(k.endswith(":left-open") for k in seen))
        # _save drops what a read kept; failed and foreign reads are not kept
        with mod._ledger_lock(os.path.join(d, "scope-probe.json"), "scope-probe"):
            mod._GIT_READS = {("k", "v"): 1}      # the lock is never taken INSIDE a read scope; _save clears it
            mod._save(os.path.join(d, "scope-probe.json"), {"x": 1})
        saved_clears = getattr(mod, "_GIT_READS", None) == {}
        mod._GIT_READS = {}
        n_launch = [0]
        real_run = subprocess.run

        def spy(cmd, *a, **k):
            if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "git":
                n_launch[0] += 1
            return real_run(cmd, *a, **k)
        subprocess.run = spy
        try:
            mod._seal_git(os.path.join(d, "no-such-dir"), "rev-parse", "HEAD")
            mod._seal_git(os.path.join(d, "no-such-dir"), "rev-parse", "HEAD")
            mod._seal_git(d, "log", "-1", "--format=%H")
            mod._seal_git(d, "log", "-1", "--format=%H")
            mod._seal_git(d, "rev-parse", "HEAD")
            mod._seal_git(d, "rev-parse", "HEAD")
        finally:
            subprocess.run = real_run
        kept = len(getattr(mod, "_GIT_READS", None) or {})
        mod._GIT_READS = None
    finally:
        os.chdir(cwd)
    res["AC-PF-15"] = bool(scope_ok and saved_clears and kept == 1)
    why["AC-PF-15"] = "scope-by-command=%r save-clears=%s kept=%d (want 1: only the successful HEAD read) launches=%d" % (
        seen, saved_clears, kept, n_launch[0])


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".perf-reads-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
