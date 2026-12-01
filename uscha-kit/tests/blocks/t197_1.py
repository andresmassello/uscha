import ast, importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
TOOLS = os.path.join(root, "tools")
PACE = os.path.join(TOOLS, "ledger-pace.py")
CLA = os.path.join(TOOLS, "bench-compile-claude.py")
COD = os.path.join(TOOLS, "bench-compile-codex.py")
COMMON = os.path.join(TOOLS, "_bench_common.py")
SHARED = ("_sha256_bytes", "_read_text", "_write_lf", "ir_node_ids", "render_prompt", "output_schema",
          "oracle_strings", "leaks")
TMPS, res, why = [], {}, {}


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def write(path, text):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def tmpdir(prefix):
    d = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    TMPS.append(d)
    return d


def fixture():
    """A ledger with two work sessions 8 h apart, 3 test runs, 3 QA iterations, one production finding."""
    d = tmpdir("uscha-lp-")
    day = "2026-01-01T"
    led = {
        "config": {"project": "fixture-proj"},
        "steps": [
            {"kind": "qa-step", "at": day + "10:00:00Z", "repo": "a"},
            {"kind": "qa-step", "at": day + "10:30:00Z", "repo": "a"},
            {"kind": "static-gate", "at": day + "11:00:00Z", "repo": "b"},
            {"kind": "qa-step", "at": day + "19:00:00Z", "repo": "a"},
        ],
        "test_runs": [
            {"started_at": day + "10:10:00Z", "wall_ms": 60000, "status": "pass", "repo": "a", "command": "t"},
            {"started_at": day + "10:40:00Z", "wall_ms": 120000, "status": "fail", "repo": "a", "command": "t"},
            {"started_at": day + "19:05:00Z", "wall_ms": 180000, "status": "pass", "repo": "a", "command": "t"},
        ],
        "repos": {
            "a": {"iterations": [
                {"category": "review", "tool": "code-review", "reported": 5, "gated_reported": 2,
                 "fixed": 2, "deferred": 0, "suppressed": 1, "new_regressions": 0},
                {"category": "review", "tool": "code-review", "reported": 3, "gated_reported": 0,
                 "fixed": 0, "deferred": 3, "suppressed": 0, "new_regressions": 0}]},
            "b": {"iterations": [
                {"category": "static", "tool": "semgrep", "reported": 1, "gated_reported": 1,
                 "fixed": 1, "deferred": 0, "suppressed": 0, "new_regressions": 0}]},
        },
        "production_findings": [{"at": day + "10:20:00Z", "repo": "a", "note": "late bug"}],
    }
    write(os.path.join(d, "QA-LEDGER.json"), json.dumps(led, indent=2))
    write(os.path.join(d, ".uscha", "telemetry.jsonl"),
          json.dumps({"tokens_in": 1000, "tokens_out": 10, "ms": 1000}) + chr(10)
          + "not json" + chr(10)
          + json.dumps({"tokens_in": 2000, "tokens_out": 20, "ms": 2000}) + chr(10))
    return d


def run_pace(script, target, *extra):
    return subprocess.run([sys.executable, script, target] + list(extra), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")


def pace_problems(script):
    """Everything that must hold on the fixture; an empty list means the instrument is intact."""
    d = fixture()
    out_json = os.path.join(d, "pace.json")
    p = run_pace(script, d, "--no-git", "--json", out_json)
    if p.returncode != 0:
        return ["exit %s: %s" % (p.returncode, (p.stderr.strip().splitlines() or ["?"])[-1])]
    bad = []
    txt = p.stdout
    for head in ("# Pace report -- fixture-proj", "## 1. Overview", "## 2. Work sessions", "## 3. QA yield per tool",
                 "## 4. Test runs", "## 5. Escapes and escalations", "## 6. Token and wall cost"):
        if head not in txt:
            bad.append("missing heading " + head)
    for want in ("9h05m", "3 runs (fail 1, pass 2)", "median 2m00s, p90 2m48s, total 6m00s",
                 "Production findings recorded: 1. Escalations: 0.", "2 session(s)"):
        if want not in txt:
            bad.append("missing text " + want)
    try:
        with io.open(out_json, encoding="utf-8") as fh:
            j = json.load(fh)
    except (OSError, ValueError) as exc:
        return bad + ["no readable --json: %s" % exc]
    ov = j.get("overview", {})
    if ov.get("events") != {"qa-step": 3, "test-run": 3, "static-gate": 1, "production_findings": 1}:
        bad.append("events by kind %r" % (ov.get("events"),))
    ss = j.get("sessions") or []
    if len(ss) != 2:
        bad.append("%d sessions, wanted 2" % len(ss))
    else:
        want0 = {"events": 6, "qa_rounds": 3, "test_runs": 2, "duration_s": 3600.0, "test_wall_s": 180.0,
                 "commits": None}
        want1 = {"events": 2, "qa_rounds": 1, "test_runs": 1, "duration_s": 300.0, "test_wall_s": 180.0}
        for i, w in ((0, want0), (1, want1)):
            for k, v in w.items():
                if ss[i].get(k) != v:
                    bad.append("session %d %s = %r, wanted %r" % (i + 1, k, ss[i].get(k), v))
    qy = j.get("qa_yield") or {}
    if qy.get("review/code-review") != {"rounds": 2, "reported": 8, "gated": 2, "fixed": 2, "deferred": 3,
                                        "suppressed": 1, "regressions": 0, "empty_gated": 1, "repos": ["a"]}:
        bad.append("review/code-review yield %r" % (qy.get("review/code-review"),))
    if (qy.get("static/semgrep") or {}).get("gated") != 1:
        bad.append("static/semgrep yield %r" % (qy.get("static/semgrep"),))
    if j.get("tests", {}).get("runs") != 3 or j.get("tests", {}).get("status") != {"pass": 2, "fail": 1}:
        bad.append("tests %r" % (j.get("tests"),))
    if j.get("escapes") != {"production_findings": 1, "escalations": 0}:
        bad.append("escapes %r" % (j.get("escapes"),))
    if j.get("telemetry") != {"sessions": 2, "tokens_in": 3000, "tokens_out": 30, "ms": 3000}:
        bad.append("telemetry %r" % (j.get("telemetry"),))
    return bad


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def case20():
    if not os.path.isfile(PACE):
        return None, "tools/ledger-pace.py not present (an extracted kit)"
    bad = pace_problems(PACE)
    if bad:
        return False, "; ".join(bad[:4])
    pm = load(PACE, "ledger_pace_t197")
    if pm.fmt_dur(3725) != "1h02m" or pm.fmt_dur(None) != "-" or pm.pct([1, 2, 3], 0.5) != 2 or pm.pct([], 0.5) is not None:
        return False, "fmt_dur / pct drifted"
    return True, "two sessions, yield, test wall, escapes and telemetry equal the hand-computed numbers"


def case21():
    if not os.path.isfile(PACE):
        return None, "tools/ledger-pace.py not present (an extracted kit)"
    src = read(PACE)
    d = tmpdir("uscha-lp-red-")
    probes = (("a required function removed", "def qa_yield(", "def _qa_yield_gone("),
              ("a counter damaged", 'a["rounds"] += 1', 'a["rounds"] += 2'),
              ("the session split damaged", "> gap_s:", "> gap_s * 1000:"))
    miss = []
    for label, old, new in probes:
        if src.count(old) != 1:
            return False, "probe anchor not found once: " + old
        cp = os.path.join(d, "ledger-pace.py")
        write(cp, src.replace(old, new))
        if not pace_problems(cp):
            miss.append(label)
    if miss:
        return False, "the fixture checks did not notice: " + ", ".join(miss)
    return True, "removing qa_yield, changing a counter and widening the session gap each turn the checks red"


def case22():
    if not os.path.isfile(PACE):
        return None, "tools/ledger-pace.py not present (an extracted kit)"
    d = fixture()
    led = os.path.join(d, "QA-LEDGER.json")
    before = read(led)
    listing = sorted(os.listdir(d))
    p = run_pace(PACE, d, "--no-git")
    if p.returncode != 0 or read(led) != before or sorted(os.listdir(d)) != listing:
        return False, "a plain run changed the ledger or the folder (exit %s)" % p.returncode
    e = tmpdir("uscha-lp-empty-")
    write(os.path.join(e, "QA-LEDGER.json"), json.dumps({"steps": [], "test_runs": []}))
    q = run_pace(PACE, e, "--no-git")
    if q.returncode != 0 or "nothing to measure" not in q.stdout:
        return False, "an empty ledger did not say so (exit %s)" % q.returncode
    return True, "read-only on the fixture; an empty ledger prints that there is nothing to measure"


def top_level_defs(text):
    return [n.name for n in ast.parse(text).body if isinstance(n, ast.FunctionDef)]


def imports_common(text):
    return any(isinstance(n, ast.ImportFrom) and n.module == "_bench_common" for n in ast.parse(text).body)


def case23():
    if not (os.path.isfile(CLA) and os.path.isfile(COD)):
        return None, "tools/bench-compile-*.py not present (an extracted kit)"
    if not os.path.isfile(COMMON):
        return False, "tools/_bench_common.py is missing"
    common = top_level_defs(read(COMMON))
    miss = [n for n in SHARED if n not in common]
    if miss:
        return False, "the common module does not define " + ", ".join(miss)
    for path in (CLA, COD):
        text = read(path)
        if not imports_common(text):
            return False, os.path.basename(path) + " does not import _bench_common"
        again = [n for n in SHARED if n in top_level_defs(text)]
        if again:
            return False, os.path.basename(path) + " defines again: " + ", ".join(again)
    # the detector itself must see a copy: a temp arm that redefines leaks is flagged
    mutated = read(COD) + chr(10) + "def leaks(text, canonical_text, strings):" + chr(10) + "    return []" + chr(10)
    if [n for n in SHARED if n in top_level_defs(mutated)] != ["leaks"]:
        return False, "the duplicate detector did not flag a redefined leaks"
    return True, "both arms import _bench_common and define none of its eight functions"


def case24():
    if not (os.path.isfile(CLA) and os.path.isfile(COD) and os.path.isfile(COMMON)):
        return None, "tools/bench-compile-*.py or _bench_common.py not present"
    cwd = os.getcwd()
    other = tmpdir("uscha-bc-cwd-")
    try:
        os.chdir(other)            # a path load must not depend on the working directory
        sys.dont_write_bytecode = True
        cla = load(CLA, "bench_claude_t197")
        cod = load(COD, "bench_codex_t197")
    finally:
        os.chdir(cwd)
    if cla.render_prompt is not cod.render_prompt or cla.leaks is not cod.leaks:
        return False, "the two arms hold different functions where they must hold the same"
    slots = json.loads(read(cla.SLOTS))["entries"]
    name = "guard"
    prompts = set()
    for mod in (cla, cod):
        text, canon = mod.render_prompt(cla.DEFAULT_BENCH, name, slots[name], "return")
        prompts.add(mod._sha256_bytes(text.encode("utf-8")))
    if len(prompts) != 1:
        return False, "the arms render different prompts for the same entry"
    if not callable(cla._engine) or not callable(cod._engine):
        return False, "an arm lost its engine loader"
    return True, "both load by path from another cwd, and one prompt sha256 for both"


try:
    for key, fn in (("AC-SM-20", case20), ("AC-SM-21", case21), ("AC-SM-22", case22),
                    ("AC-SM-23", case23), ("AC-SM-24", case24)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".tools-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T197_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
