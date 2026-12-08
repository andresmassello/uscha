"""Suite helper (2.10.0, ADR-055): turn a block's hand-placed report fixtures into evidence BORN
of a recorded `test-run`, without re-implementing anything the engine decides.

Since 2.10.0 the gates honor only a JUnit/coverage report that a `test-run` of the repo's
DECLARED command wrote. Most suite blocks build their reports by hand (that is the fixture: a
precise XML shape), so this helper makes the hand-placed bytes the OUTPUT of a declared command:

  prepare  QL LEDGER REPO   -- move the repo's report set (the engine's own `_witness_inventory`)
                               into a stash outside the repo (under the temp dir) and, when the repo declares no test
                               command, declare one (`repos[R].test_command`) that restores the
                               stash. The ledger is re-saved through the engine's own `_save`,
                               so its integrity checksum stays valid -- the same ledger a config
                               that declared the command at `init` would have produced.
  emit     STASH            -- the declared command: move the stash back into the cwd (the
                               repo path), preserving mtimes, and exit 0.

The block then runs `qa_ledger.py test-run`, which hashes before (reports absent) and after
(reports present): born of the run, by the engine's rule, not by this helper's say-so.
"""
import contextlib
import hashlib
import importlib.util
import os
import shutil
import sys
import tempfile


# Importing the engine by path must not drop a __pycache__ beside the shipped kit.
sys.dont_write_bytecode = True


def _engine(ql):
    # qa_ledger.py is a shim (2.18.3): the body to load by path is the impl beside it
    spec = importlib.util.spec_from_file_location(
        "qa_ledger_witness", os.path.join(os.path.dirname(ql), "_qa_ledger_impl.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _stash_for(repo_path):
    # OUTSIDE every repo (a repo at "." would otherwise hold its own stash, where the engine's
    # recursive report globs can see it); keyed by the repo's real path, so concurrent suite
    # units, each with its own temp dirs, never share one
    key = hashlib.sha1(os.path.realpath(repo_path).encode("utf-8")).hexdigest()[:16]
    return os.path.join(tempfile.gettempdir(), "uscha-witness-stash", key)


def prepare(ql, ledger_path, repo):
    eng = _engine(ql)
    ledger = eng._load(ledger_path)
    entry = eng._scope_entry(ledger, repo)
    path, rtype = entry.get("path", "."), entry.get("type", "maven")
    stash = _stash_for(path)
    shutil.rmtree(stash, ignore_errors=True)
    os.makedirs(stash)
    for rel in sorted(eng._witness_inventory(path, rtype)):
        src = os.path.join(path, rel)
        dst = os.path.join(stash, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(src, dst)
    cmd, _origin = eng._resolve_test_command(ledger, repo, ledger_path)
    if cmd is None:
        declared = [sys.executable.replace("\\", "/"),
                    os.path.abspath(__file__).replace("\\", "/"), "emit",
                    stash.replace("\\", "/")]
        if repo == "integration":
            ledger["config"].setdefault("integration", {})["test_command"] = declared
        else:
            for r in ledger["config"].get("repos", []):
                if r.get("name") == repo:
                    r["test_command"] = declared
        # since 2.19.0 (ADR-065) a writer holds the ledger lock; an older engine has no helper
        lock = getattr(eng, "_ledger_lock", None)
        with (lock(ledger_path, "witness-prepare") if lock else contextlib.nullcontext()):
            eng._save(ledger_path, ledger)


def emit(stash):
    if not os.path.isdir(stash):
        return 0
    for base, _dirs, files in os.walk(stash):
        for fn in files:
            src = os.path.join(base, fn)
            rel = os.path.relpath(src, stash)
            dst = os.path.join(os.getcwd(), rel)
            os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
            shutil.move(src, dst)
    shutil.rmtree(stash, ignore_errors=True)
    return 0


def witness(ql, cwd, ledger_path, repo, env=None, floor=True):
    """In-process form for the suite's Python blocks: `prepare` from `cwd` (the directory the
    block runs the engine from), then the engine's own `test-run`. Returns the CompletedProcess."""
    import subprocess
    here = os.getcwd()
    os.chdir(cwd)
    try:
        prepare(ql, ledger_path, repo)
    finally:
        os.chdir(here)
    out = subprocess.run([sys.executable, ql, "test-run", "--ledger", ledger_path,
                          "--repo", repo], cwd=cwd, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", env=env)
    if floor and out.returncode == 0:
        # 2.25.0 (ADR-070): READY, the seal and pr-ready ask for the completion floor too; a fixture that stands for a
        # finished project has it. A block that measures the floor itself passes floor=False.
        floor_complete(ql, cwd, ledger_path, repo, env)
    return out


def ready_repo(ql, cwd, ledger_path, repo, path, env=None):
    """2.25.0 (ADR-070): make a repo of a hand-built fixture COMPLETE for the gates that ask for it -- a green witnessed
    test-run (a one-case JUnit the helper places, then `witness` turns into the output of a declared command) and the
    completion floor. For the control halves of the cap pairs, which need a score a 65 cap can be told apart from."""
    rep = os.path.join(cwd, path, "reports")
    os.makedirs(rep, exist_ok=True)
    with open(os.path.join(rep, "junit.xml"), "w", encoding="utf-8") as fh:
        fh.write('<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase classname="c" name="t"/></testsuite>')
    return witness(ql, cwd, ledger_path, repo, env)


def rstep_argv(ql, cwd, argv, env=None):
    """2.11.0 (ADR-056 R2'): a QA step counts only when it is WITNESSED. Given a `log-step`
    argv (["log-step", "--repo", ...]), run the engine's own `review-start` for the same
    ledger/repo/tool/iteration from `cwd` and return the argv with `--review RV-n` appended (the
    argv unchanged when the start fails, so the step is recorded unwitnessed and says why)."""
    import json
    import subprocess
    want = {"--ledger": None, "--repo": None, "--tool": None, "--iteration": None}
    counts = {"--reported": 0, "--gated-reported": 0}
    for i, a in enumerate(argv[:-1]):
        if a in want:
            want[a] = argv[i + 1]
        if a in counts:
            counts[a] = int(argv[i + 1])
    start = [sys.executable, ql, "review-start", "--json"]
    for k, v in want.items():
        if v is not None:
            start += [k, str(v)]
    r = subprocess.run(start, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env)
    try:
        rv = json.loads(r.stdout)["id"]
    except (ValueError, KeyError, TypeError):
        return list(argv)
    out = list(argv) + ["--review", rv]
    # 2.25.0 (ADR-070): a pass counts at completion only with the report it produced, born after review-start. The
    # helper writes that report (under .uscha/reviews/ beside the ledger) so a fixture's witnessed step is a REAL pass.
    led = want["--ledger"] or "QA-LEDGER.json"
    rdir = os.path.join(os.path.dirname(os.path.abspath(os.path.join(cwd, led))), ".uscha", "reviews")
    try:
        os.makedirs(rdir, exist_ok=True)
        rep = os.path.join(rdir, "%s-%s-%s.md" % (want["--tool"] or "tool", rv, hashlib.sha1(
            ("%s|%s" % (os.path.abspath(rdir), rv)).encode("utf-8")).hexdigest()[:8]))
        with open(rep, "w", encoding="utf-8") as fh:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from _harness import findings_body
            fh.write(findings_body(want["--tool"], rv, counts["--reported"], counts["--gated-reported"]))
        out += ["--findings", rep]
        if "--reported" not in argv:       # ADR-070 round 2: a step that omits --reported is never a real pass
            out += ["--reported", str(counts["--reported"])]
    except OSError:
        pass
    return out


FLOOR_TOOLS = ("code-review", "judgment-day", "improve")


def floor_complete(ql, cwd, ledger_path, repo, env, tools=FLOOR_TOOLS, include_order=False, static=True):
    """2.25.0 (ADR-070): give the repo a REAL pass of every tool of the completion floor (and of any tool in its frozen
    qa_tools_order) over the tree now: the two tools that are not harness built-ins resolve as global skills under the
    isolated HOME (nothing is written into the project tree), each pass is witnessed and carries its born report."""
    import json
    import subprocess
    home = tempfile.mkdtemp(prefix="uscha-floor-home-")       # never the machine's own skills directory
    env = dict(env if env is not None else os.environ, HOME=home, USERPROFILE=home)
    env.pop("CLAUDE_CONFIG_DIR", None)
    led = os.path.abspath(os.path.join(cwd, ledger_path))
    with open(led, encoding="utf-8") as fh:
        data = json.load(fh)
    order = ((data.get("config") or {}).get("defaults") or {}).get("qa_tools_order") or []
    # a tool the fixture itself runs per loop (qa_tools_order) keeps the passes the fixture logged -- the scenario under test
    # is about THEM; `include_order` gives such a tool a clean real pass too
    def has_real(t):
        return any(x.get("tool") == t and x.get("findings") for x in data["repos"][repo]["iterations"])
    # a tool the loop runs (qa_tools_order) gets a pass only when the fixture never gave it a real one
    names = [t for t in tools if include_order or t not in order or not has_real(t)]
    if include_order:
        names += [t for t in order if isinstance(t, str) and t not in names]
    for t in names:
        if t in ("judgment-day", "improve") and home:
            d = os.path.join(home, ".claude", "skills", t)
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8") as fh:
                fh.write("# %s (suite stand-in)\n" % t)
        with open(led, encoding="utf-8") as fh:
            data = json.load(fh)
        its = [s for s in data["repos"][repo]["iterations"]
               if s.get("tool") == t and s.get("category", "agent") == "agent"]
        it = max([s.get("iteration") or 0 for s in its] + [0]) + 1
        argv = rstep_argv(ql, cwd, ["log-step", "--ledger", ledger_path, "--repo", repo, "--tool", t,
                                    "--iteration", str(it), "--reported", "0", "--gated-reported", "0",
                                    "--tests-passed", "true"], env=env)
        subprocess.run([sys.executable, ql] + argv, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    shutil.rmtree(home, ignore_errors=True)
    if static:      # ADR-073 amendment D; a case about the static condition itself passes static=False
        static_complete(ql, cwd, ledger_path, repo, env)


_CLEAN_REPORT = {".json": "[]", ".xml": '<checkstyle version="8"></checkstyle>', ".txt": "",
                 ".sarif": '{"version":"2.1.0","runs":[{"tool":{"driver":{"name":"stand-in"}},"results":[]}]}'}


def static_complete(ql, cwd, ledger_path, repo, env=None):
    """ADR-073 amendment D: static analysis is a condition of the completion floor of every lint-capable repo, so a fixture that
    stands for a finished project has a WITNESSED static run. ONE helper for every block: when the repo's type is lint-capable it
    declares a stand-in analyzer (only when the repo declares none) that writes a CLEAN report where the
    engine looks for it, then runs the engine's own `static-run`. The report has no findings, so it adds none to a fixture that
    had none. Returns True when a run was made; the declaration is frozen in the ledger's config copy, not in a tracked file."""
    import importlib
    import json
    import subprocess
    here = os.path.dirname(os.path.abspath(ql))
    sys.path.insert(0, here)
    impl = importlib.import_module("_qa_ledger_impl")
    led = os.path.abspath(os.path.join(cwd, ledger_path))
    with open(led, encoding="utf-8") as fh:
        data = json.load(fh)
    entry = next((r for r in (data.get("config") or {}).get("repos", []) if r.get("name") == repo), None)
    if not entry or entry.get("type", "maven") not in impl.STATIC_LINT_TYPES:
        return False
    if not entry.get("static_commands"):
        spec = impl._static_specs(entry.get("type", "maven"))[0]
        rel = next((g[3:] if g.startswith("**/") else g for g in spec[1]), spec[1][0]).replace(chr(92), "/")
        body = _CLEAN_REPORT.get(os.path.splitext(rel)[1], "")
        d = tempfile.mkdtemp(prefix="uscha-static-standin-")
        script = os.path.join(d, "standin.py")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write("import os, sys" + chr(10) + "p = sys.argv[1]" + chr(10)
                     + "os.makedirs(os.path.dirname(p) or '.', exist_ok=True)" + chr(10) + "open(p, 'w').write(sys.argv[2])" + chr(10))
        # the declaration goes into the ledger's FROZEN config (resealed by the engine's own save), never into a tracked file:
        # editing uscha.config.json would be a code change that invalidates the passes and the test-run the fixture just made
        here_cwd = os.getcwd()
        os.chdir(cwd)
        try:
            with impl._ledger_lock(led, "static-run"):
                ledger = impl._load(led)
                for r in ledger["config"]["repos"]:
                    if r.get("name") == repo:
                        r["static_commands"] = [[sys.executable, script, rel, body]]
                impl._save(led, ledger)
        finally:
            os.chdir(here_cwd)
    subprocess.run([sys.executable, ql, "static-run", "--ledger", ledger_path, "--repo", repo], cwd=cwd,
                   capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return True


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare(sys.argv[2], sys.argv[3], sys.argv[4])
    elif sys.argv[1] == "static":
        static_complete(sys.argv[2], os.getcwd(), sys.argv[3], sys.argv[4])
    elif sys.argv[1] == "emit":
        sys.exit(emit(sys.argv[2]))
    else:
        sys.exit("usage: _witness.py prepare QL LEDGER REPO | static QL LEDGER REPO | emit STASH")
