import importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
SKILL = os.path.join(kit, ".claude", "skills", "uscha-devloop")
PREV_TAG = "v2.18.2"
IMPL = "_qa_ledger_impl.py"
NL = chr(10)
CACHEFILE = "_qa_ledger_impl.cpython-%d%d.pyc" % sys.version_info[:2]
TMPS, res, why = [], {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-pf3-home-")
TMPS.append(HOME_ISO)
HOOK = tempfile.mkdtemp(prefix="uscha-pf3-hook-")
TMPS.append(HOOK)
# a sitecustomize that (a) logs every compile of the impl source and (b) lets a case pretend a
# directory is not writable: the shim makes its dir and the importer writes its pyc through the two
# hooked calls, and chmod does not bind on Windows
HOOK_SRC = NL.join([
    "import importlib._bootstrap_external as b, os",
    "_o = b.SourceLoader.source_to_code",
    "def _w(self, data, path, *a, **k):",
    "    if os.path.basename(str(path)) == " + repr(IMPL) + " and os.environ.get(" + repr("PF_LOG") + "):",
    "        with open(os.environ[" + repr("PF_LOG") + "], " + repr("a") + ") as fh:",
    "            fh.write(" + repr("c") + " + chr(10))",
    "    return _o(self, data, path, *a, **k)",
    "b.SourceLoader.source_to_code = _w",
    "def _under(p):",
    "    ro = os.environ.get(" + repr("PF_RO") + ")",
    "    return bool(ro) and any(os.path.realpath(str(p)).startswith(os.path.realpath(r)) for r in ro.split(os.pathsep))",
    "_om = os.makedirs",
    "def _mk(p, *a, **k):",
    "    if _under(p):",
    "        raise PermissionError(13, " + repr("injected: not writable") + ")",
    "    return _om(p, *a, **k)",
    "os.makedirs = _mk",
    "_wa = b._write_atomic",
    "def _wr(path, data, *a, **k):",
    "    if _under(path):",
    "        raise OSError(13, " + repr("injected: not writable") + ")",
    "    return _wa(path, data, *a, **k)",
    "b._write_atomic = _wr", ""])
with io.open(os.path.join(HOOK, "sitecustomize.py"), "w", encoding="utf-8", newline="") as fh:
    fh.write(HOOK_SRC)


def env(**extra):
    e = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8",
             PYTHONDONTWRITEBYTECODE="1")
    for k in ("COVERAGE_PROCESS_START", "COVERAGE_FILE", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT",
              "USCHA_JOBS", "PYTHONPYCACHEPREFIX", "PYTHONPATH", "PF_LOG", "PF_RO"):
        e.pop(k, None)
    e.update(extra)
    return e


def sandbox(src):
    d = tempfile.mkdtemp(prefix="uscha-pf3-")
    TMPS.append(d)
    for name in ("qa_ledger.py", IMPL):
        p = os.path.join(src, name)
        if os.path.isfile(p):
            shutil.copyfile(p, os.path.join(d, name))
    return d


def call(eng_dir, argv, cwd=None, hook=False, ro=None, log=None):
    extra = {}
    if hook:
        extra["PYTHONPATH"] = HOOK
        extra["PF_LOG"] = log or os.path.join(HOME_ISO, "compiles.log")
    if ro:
        extra["PF_RO"] = os.pathsep.join(ro)
    return subprocess.run([sys.executable, os.path.join(eng_dir, "qa_ledger.py")] + list(argv),
                          cwd=cwd or eng_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace", env=env(**extra))


def compiles(log):
    try:
        with io.open(log, encoding="utf-8") as fh:
            return len(fh.read().split())
    except OSError:
        return 0


def fresh_log(name):
    p = os.path.join(HOME_ISO, name)
    if os.path.exists(p):
        os.remove(p)
    return p


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def sig(p):
    return (p.returncode, re.sub("(?s)" + chr(34) + "generated" + chr(34) + ": " + chr(34) + ".*?" + chr(34),
                                 "GENERATED", p.stdout, count=1), p.stderr)


def slurp(path):
    with io.open(path, "rb") as fh:
        return fh.read()


def measure():
    sb = sandbox(SKILL)
    pyc = os.path.join(sb, "__pycache__", CACHEFILE)
    has_impl = os.path.isfile(os.path.join(sb, IMPL))
    # --- AC-PF-16: the first call writes the impl bytecode next to it, although the environment
    # asked for no bytecode (PYTHONDONTWRITEBYTECODE=1 is set by the sandbox, as on this machine).
    log = fresh_log("c1.log")
    r1 = call(sb, ["--help"], hook=True, log=log)
    n1 = compiles(log)
    res["AC-PF-16"] = bool(has_impl and r1.returncode == 0 and os.path.isfile(pyc) and n1 == 1)
    why["AC-PF-16"] = "impl present=%s rc=%s pyc written=%s first-call compiles=%d (want 1)" % (
        has_impl, r1.returncode, os.path.isfile(pyc), n1)
    # --- AC-PF-17: the second call compiles nothing: no compile of the impl source, and the pyc
    # file is not rewritten (same bytes, same mtime_ns).
    before = (os.stat(pyc).st_mtime_ns, slurp(pyc)) if os.path.isfile(pyc) else None
    log = fresh_log("c2.log")
    r2 = call(sb, ["--help"], hook=True, log=log)
    n2 = compiles(log)
    after = (os.stat(pyc).st_mtime_ns, slurp(pyc)) if os.path.isfile(pyc) else None
    res["AC-PF-17"] = bool(before and before == after and n2 == 0 and r2.returncode == 0
                           and sig(r1) == sig(r2))
    why["AC-PF-17"] = "second-call compiles=%d (want 0) pyc untouched=%s" % (
        n2, before == after and before is not None)
    # --- AC-PF-18: editing the impl source recompiles exactly once, then the cache is warm again.
    p18 = []
    if has_impl:
        with io.open(os.path.join(sb, IMPL), "a", encoding="utf-8", newline="") as fh:
            fh.write("# edited" + NL)
        log = fresh_log("c3.log")
        call(sb, ["--help"], hook=True, log=log)
        n3 = compiles(log)
        log = fresh_log("c4.log")
        call(sb, ["--help"], hook=True, log=log)
        n4 = compiles(log)
        if (n3, n4) != (1, 0):
            p18.append("after an edit: %d compile(s) then %d (want 1 then 0)" % (n3, n4))
    else:
        p18.append("no impl file next to the shim")
    res["AC-PF-18"] = not p18
    why["AC-PF-18"] = "; ".join(p18) or "edit -> one recompile -> warm"
    # --- AC-PF-19: the shim prints what the impl prints. Permanent and version independent: for
    # --help, phase, dashboard --json (the second the dashboard was produced is masked, the only
    # clock), facts and the calls that fail, running qa_ledger.py equals running the impl source as
    # __main__ with argv[0] set to the qa_ledger.py path. While uscha-kit/VERSION is 2.18.3 the same
    # calls are also compared with the v2.18.2 engine (the release that moved the body); after that
    # tag the second comparison is skipped and the criterion stays measured by the first.
    try:
        kit_version = slurp(os.path.join(kit, "VERSION")).decode("utf-8").split()[-1]
    except (OSError, IndexError):
        kit_version = ""
    prev_src = git_show(PREV_TAG + ":uscha-kit/skills/uscha-devloop/qa_ledger.py")
    use_prev = kit_version == "2.18.3"
    if use_prev and prev_src is None:
        res["AC-PF-19"] = None
        why["AC-PF-19"] = PREV_TAG + " engine not reachable (no git, or a shallow clone)"
    else:
        new = sandbox(SKILL)
        fx = tempfile.mkdtemp(prefix="uscha-pf3-fx-")
        TMPS.append(fx)
        conf = {"defaults": {"acceptance_file": "ACCEPTANCE.md"},
                "repos": [{"name": "api", "path": "api", "type": "python"}],
                "integration": {"enabled": False}}
        os.makedirs(os.path.join(fx, "api"))
        for rel, body in (("api/mod.py", "v = 0" + NL),
                          ("ACCEPTANCE.md", "# A" + NL + NL + "- [ ] AC-01 - x" + NL),
                          ("uscha.config.json", json.dumps(conf, indent=2) + NL)):
            with io.open(os.path.join(fx, rel), "w", encoding="utf-8", newline="") as fh:
                fh.write(body)
        for argv in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                     ["add", "-A"], ["commit", "-qm", "base"]):
            subprocess.run(["git"] + argv, cwd=fx, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env=env())
        call(new, ["init", "--config", "uscha.config.json"], cwd=fx)
        runner = NL.join([
            "import os, sys",
            "impl, entry, args = sys.argv[1], sys.argv[2], sys.argv[3:]",
            "sys.argv = [entry] + args",
            "sys.path.insert(0, os.path.dirname(impl))",
            "g = {chr(95) * 2 + chr(110) + chr(97) + chr(109) + chr(101) + chr(95) * 2: chr(95) * 2 + chr(109) + chr(97) + chr(105) + chr(110) + chr(95) * 2,",
            "     chr(95) * 2 + chr(102) + chr(105) + chr(108) + chr(101) + chr(95) * 2: impl}",
            "with open(impl, encoding=chr(117) + chr(116) + chr(102) + chr(45) + chr(56)) as fh:",
            "    code = compile(fh.read(), impl, chr(101) + chr(120) + chr(101) + chr(99))",
            "exec(code, g)", ""])

        def direct(eng_dir, argv, cwd):
            return subprocess.run([sys.executable, "-c", runner, os.path.join(eng_dir, IMPL),
                                   os.path.join(eng_dir, "qa_ledger.py")] + list(argv), cwd=cwd,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                  encoding="utf-8", errors="replace", env=env())
        calls19 = (["--help"], ["phase", "--repo", "api"], ["dashboard", "--json"],
                   ["phase", "--repo", "no-such-repo"], ["no-such-subcommand"], ["log-step"])
        diffs = []
        for argv in calls19:
            a, b = direct(new, argv, fx), call(new, argv, cwd=fx)
            if sig(a) != sig(b):
                diffs.append("shim-vs-impl:" + argv[0])
            if not (a.stdout or a.stderr):
                diffs.append(argv[0] + ":empty")
        old = None
        if use_prev:
            old = tempfile.mkdtemp(prefix="uscha-pf3-old-")
            TMPS.append(old)
            with io.open(os.path.join(old, "qa_ledger.py"), "w", encoding="utf-8", newline="") as fh:
                fh.write(prev_src)
            for argv in calls19:
                if sig(call(old, argv, cwd=fx)) != sig(call(new, argv, cwd=fx)):
                    diffs.append(PREV_TAG + ":" + argv[0])

        # facts derives from the kit around the engine: identical throwaway kits, one per run mode
        def facts_run(mode):
            k = tempfile.mkdtemp(prefix="uscha-pf3-kit-")
            TMPS.append(k)
            edir = os.path.join(k, "uscha-kit", ".claude", "skills", "uscha-devloop")
            os.makedirs(edir)
            with io.open(os.path.join(k, "uscha-kit", "VERSION"), "w", encoding="utf-8",
                         newline="") as fh:
                fh.write("uscha-kit 9.9.9" + NL)
            src = old if mode == "old" else new
            for name in ("qa_ledger.py", IMPL):
                if os.path.isfile(os.path.join(src, name)):
                    shutil.copyfile(os.path.join(src, name), os.path.join(edir, name))
            fargv = ["facts", "--out", os.path.join(k, "f.json")]
            r = direct(edir, fargv, k) if mode == "direct" else call(edir, fargv, cwd=k)
            try:
                body = slurp(os.path.join(k, "f.json"))
            except OSError:
                body = b""
            return (r.returncode, r.stdout.replace(k, "K"), r.stderr, body)
        f_shim, f_direct = facts_run("shim"), facts_run("direct")
        if f_shim != f_direct or not f_shim[3]:
            diffs.append("shim-vs-impl:facts")
        if use_prev and facts_run("old") != f_shim:
            diffs.append(PREV_TAG + ":facts")
        res["AC-PF-19"] = bool(not diffs)
        why["AC-PF-19"] = "differs: %r" % (diffs,)
    # --- AC-PF-20: an engine directory that cannot take a cache uses a stable per-user prefix,
    # and when that is not writable either the engine still runs and prints the same bytes.
    p20 = []
    base = call(sandbox(SKILL), ["--help"])
    ro = sandbox(SKILL)
    log = fresh_log("c5.log")
    cache = os.path.join(HOME_ISO, ".cache", "uscha", "pycache")
    r = call(ro, ["--help"], hook=True, ro=[ro], log=log)
    found = []
    for dp, _dn, fns in os.walk(cache):
        found += [os.path.join(dp, f) for f in fns if f == CACHEFILE]
    if r.returncode != 0 or sig(r) != sig(base):
        p20.append("read-only engine dir: rc=%s or output differs" % r.returncode)
    if not found:
        p20.append("no %s under the per-user prefix %s" % (CACHEFILE, cache))
    if os.path.isfile(os.path.join(ro, "__pycache__", CACHEFILE)):
        p20.append("the pyc went into the unwritable engine dir")
    call(ro, ["--help"], hook=True, ro=[ro], log=fresh_log("c6.log"))
    if compiles(os.path.join(HOME_ISO, "c6.log")) != 0:
        p20.append("the second read-only call compiled the impl again")
    nowhere = sandbox(SKILL)
    r = call(nowhere, ["--help"], hook=True, ro=[nowhere, HOME_ISO], log=fresh_log("c7.log"))
    if r.returncode != 0 or sig(r) != sig(base):
        p20.append("no writable cache anywhere: rc=%s or output differs" % r.returncode)
    n7 = compiles(os.path.join(HOME_ISO, "c7.log"))
    call(nowhere, ["--help"], hook=True, ro=[nowhere, HOME_ISO], log=os.path.join(HOME_ISO, "c7.log"))
    if (n7, compiles(os.path.join(HOME_ISO, "c7.log"))) != (1, 2):
        p20.append("no cache anywhere should compile on every call (1 then 2 in one log): got %d then %d" % (
            n7, compiles(os.path.join(HOME_ISO, "c7.log"))))
    res["AC-PF-20"] = bool(not p20 and has_impl)
    why["AC-PF-20"] = "; ".join(p20) or ("no impl file" if not has_impl else "prefix fallback + no-cache run")
    # --- AC-PF-21: the shape. qa_ledger.py is a shim of at most 34 lines, (2.21.0: one skill tree --
    # the Codex mirror that carried identical bytes is gone), the impl loads by path with build_parser,
    # and import qa_ledger hands back the impl (attributes and monkeypatching reach it).
    p21 = []
    for nm in ("qa_ledger.py", IMPL):
        if not os.path.isfile(os.path.join(SKILL, nm)):
            p21.append(nm + " missing")
    n_lines = len(slurp(os.path.join(SKILL, "qa_ledger.py")).decode("utf-8").splitlines())
    if n_lines > 34:
        p21.append("qa_ledger.py is %d lines (want <= 34)" % n_lines)
    impl_path = os.path.join(SKILL, IMPL)
    if os.path.isfile(impl_path):
        spec = importlib.util.spec_from_file_location("pf3_impl", impl_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if not callable(getattr(mod, "build_parser", None)):
            p21.append("the impl has no build_parser")
    else:
        p21.append("no impl file")
    probe = NL.join([
        "import sys",
        "sys.path.insert(0, sys.argv[1])",
        "import qa_ledger as q",
        "def boom(*a, **k):",
        "    raise RuntimeError(chr(112))",
        "q.build_parser = boom",
        "try:",
        "    q.main([chr(45) + chr(45) + chr(104) + chr(101) + chr(108) + chr(112)])",
        "    print(chr(110))",
        "except RuntimeError:",
        "    print(chr(121))", ""])
    pr = subprocess.run([sys.executable, "-c", probe, sandbox(SKILL)], stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, text=True, env=env())
    if pr.stdout.strip() != "y":
        p21.append("a patch made through the imported module did not reach the engine: %r %r" % (
            pr.stdout[-60:], pr.stderr[-120:]))
    res["AC-PF-21"] = not p21
    why["AC-PF-21"] = "; ".join(p21[:4]) or (
        "shim %d lines, import and patch reach the impl" % n_lines)
    # --- AC-PF-22: doctor through a LINK install (junction on Windows, symlink elsewhere) judges the
    # install by the entry path the user ran, not by the impl realpath: the shim hands the impl its
    # own path. Permanent: the report says global install and names the link path. While
    # uscha-kit/VERSION is 2.18.3 it must also equal what the v2.18.2 engine prints, path-normalised.
    # A host that cannot make a link reads UNMEASURED, never a silent pass.
    def link_install(target):
        home = tempfile.mkdtemp(prefix="uscha-pf3-lh-")
        TMPS.append(home)
        skills_root = os.path.join(home, ".claude", "skills")
        os.makedirs(skills_root)
        lk = os.path.join(skills_root, "uscha-devloop")
        try:
            if os.name == "nt":
                r = subprocess.run(["cmd", "/c", "mklink", "/J", lk, target], stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
                made = r.returncode == 0
            else:
                os.symlink(target, lk, target_is_directory=True)
                made = True
        except OSError:
            made = False
        return (home, lk) if made and os.path.isdir(lk) else (home, None)

    def doctor_via(target):
        home, lk = link_install(target)
        if lk is None:
            return None
        r = subprocess.run([sys.executable, os.path.join(lk, "qa_ledger.py"), "doctor"], cwd=home,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                           errors="replace", env=env(HOME=home, USERPROFILE=home))
        # the doctor also names the link TARGET (where it looked for a VERSION): mask it
        tgt = os.path.realpath(target)
        return (r.returncode, r.stdout.replace(home, "HOME").replace(tgt, "TARGET"),
                r.stderr.replace(home, "HOME").replace(tgt, "TARGET"))
    got22 = doctor_via(sandbox(SKILL))
    if got22 is None:
        res["AC-PF-22"] = None
        why["AC-PF-22"] = "this host cannot create a directory link"
    else:
        p22 = []
        if not (got22[1].count("HOME") and "global" in got22[1]):
            p22.append("doctor did not classify the link install as global: %r" % got22[1][:200])
        if use_prev and prev_src is not None:
            old22 = tempfile.mkdtemp(prefix="uscha-pf3-old22-")
            TMPS.append(old22)
            with io.open(os.path.join(old22, "qa_ledger.py"), "w", encoding="utf-8", newline="") as fh:
                fh.write(prev_src)
            want22 = doctor_via(old22)

            def norm22(t):
                # 2.19.0 (ADR-065): doctor gains one advisory line, so its RESULT counts move with it
                t = NL.join(l for l in t.split(NL) if not l.strip().startswith("[OK] ledger writers: "))
                return re.sub(r"^RESULT: .*$", "RESULT", t, flags=re.M)
            if want22 is None or norm22(want22[1]) != norm22(got22[1]) or want22[0] != got22[0] \
                    or want22[2] != got22[2]:
                p22.append("differs from %s through the same link install" % PREV_TAG)
        res["AC-PF-22"] = not p22
        why["AC-PF-22"] = "; ".join(p22) or "link install classified like a real one"


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".perf-pyc-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
