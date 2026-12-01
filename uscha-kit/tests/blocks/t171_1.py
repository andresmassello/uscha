import io, json, os, re, shutil, signal, subprocess, sys, tempfile, time
kit, root, bash = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, os.path.join(kit, "tests"))
import _harness
from _harness import sidecar
SUITE = __import__("_harness").inflated_suite(kit)
JOBS = os.path.join(kit, "tests", "_jobs.sh")
PREV_TAG = "v2.7.0"
NL, D, LT, BS = chr(10), chr(36), chr(60), chr(92)
SQ, DQ = chr(39), chr(34)
TMPS = []
res, why = {}, {}


def tmp(prefix):
    d = tempfile.mkdtemp(prefix=prefix)
    TMPS.append(d)
    return d


def fwd(p):
    return p.replace(BS, "/")


def read(p):
    with io.open(p, encoding="utf-8") as fh:
        return fh.read()


def write(p, text):
    with io.open(p, "w", encoding="utf-8", newline=NL) as fh:
        fh.write(text)


def dfl_int():
    # A unit of a parallel run is a background child, so this program starts with SIGINT
    # ignored on POSIX, and bash cannot trap a signal that was ignored on entry. Children get
    # the default back, so the INT trap probe and the no-trap serial check mean what they say.
    signal.signal(signal.SIGINT, signal.SIG_DFL)


def sh(script, args, env_extra, merged, bound=180):
    env = dict(os.environ)
    for k in ("USCHA_JOBS", "USCHA_COVERAGE"):
        env.pop(k, None)
    env.update(env_extra)
    try:
        return subprocess.run([bash, fwd(script)] + [fwd(a) for a in args],
                              stdout=subprocess.PIPE,
                              stderr=(subprocess.STDOUT if merged else subprocess.PIPE),
                              env=env, text=True, encoding="utf-8", errors="replace",
                              timeout=bound,
                              preexec_fn=(dfl_int if os.name != "nt" else None))
    except subprocess.TimeoutExpired as exc:
        # a library that hangs is a red, never a hung suite
        return subprocess.CompletedProcess(exc.cmd, 124, stdout="TIMEOUT", stderr="")


# --- the mini-suite: four units, uneven durations (U1 is the slowest, so a parallel run FINISHES
# in another order than it launches), stdout and stderr, PASS and FAIL increments, and two units
# that merge into ONE sidecar through the real _harness.sidecar -- the .top-cases.json shape.
W = tmp("uscha-pj-")
MERGE = os.path.join(W, "merge.py")
write(MERGE, "import sys" + NL + "sys.path.insert(0, sys.argv[1])" + NL
      + "from _harness import sidecar" + NL
      + "sidecar(sys.argv[2], " + DQ + ".m-cases.json" + DQ
      + ", {sys.argv[3]: True}, merge=True)" + NL)
MINI = os.path.join(W, "mini.sh")


def unit(name, body):
    return name.lower() + "() { echo " + DQ + "== " + name + DQ + "; " + body + " echo " + name \
        + " >> " + DQ + D + "OUT/order.txt" + DQ + "; }"


INC = D + "((PASS+1))"
write(MINI, NL.join([
    "set -u",
    ". " + DQ + D + "1" + DQ,
    "OUT=" + DQ + D + "2" + DQ,
    "PASS=0; FAIL=0",
    "pj_init",
    "merge() { " + DQ + D + "PY" + DQ + " " + DQ + D + "MERGE" + DQ + " " + DQ + D + "TESTS" + DQ
    + " " + DQ + D + "OUT/kit" + DQ + " " + DQ + D + "1" + DQ + "; }",
    unit("U1", "sleep 0.6; PASS=" + INC + "; echo " + DQ + "  ok   u1" + DQ + "; echo "
         + DQ + "u1 on stderr" + DQ + " >&2;"),
    unit("U2", "PASS=" + INC + "; FAIL=" + D + "((FAIL+1)); echo " + DQ + "  FAIL u2 deliberate"
         + DQ + ";"),
    unit("U3", "sleep 0.3; merge u3; PASS=" + D + "((PASS+2)); echo " + DQ + "  ok   u3" + DQ + ";"),
    unit("U4", "merge u4; PASS=" + INC + "; echo " + DQ + "  ok   u4" + DQ + ";"),
    "pj_unit U1 u1", "pj_unit U2 u2", "pj_unit U3 u3", "pj_unit U4 u4",
    "pj_collect",
    "echo " + DQ + "RESULT: " + D + "PASS ok " + D + "FAIL fail" + DQ,
    "printf " + SQ + "%s|%s" + SQ + " " + DQ + D + "PJ_JOBS" + DQ + " " + DQ + D + "PJ_DIR" + DQ
    + " > " + DQ + D + "OUT/meta.txt" + DQ,
    "pj_finish", ""]))


def mini(lib, env_extra, merged=True):
    d = tmp("uscha-pj-run-")
    os.makedirs(os.path.join(d, "kit"))
    extra = {"PY": fwd(sys.executable), "MERGE": fwd(MERGE),
             "TESTS": fwd(os.path.join(kit, "tests"))}
    extra.update(env_extra)
    r = sh(MINI, [lib, d], extra, merged)

    def opt(p):
        return read(p) if os.path.isfile(p) else None
    side = opt(os.path.join(d, "kit", "reports", "junit", ".m-cases.json"))
    return {"rc": r.returncode, "out": r.stdout, "err": r.stderr or "",
            "order": (opt(os.path.join(d, "order.txt")) or "").split(),
            "meta": opt(os.path.join(d, "meta.txt")) or "",
            "side": json.loads(side) if side else None}


def tally(out):
    m = re.search(r"RESULT: (\d+) ok (\d+) fail", out)
    return m.groups() if m else None


def equivalent(a, b):
    """The comparator AC-PJ-02 passes and AC-PJ-05 must fail: same log, same tallies, same
    sidecar. The acceptance XML is a pure function of the sidecars and the tallies, so equal
    sidecars and equal tallies are equal acceptance."""
    return (tally(a["out"]) is not None and tally(a["out"]) == tally(b["out"])
            and a["out"] == b["out"] and a["side"] == b["side"])


def jobs_of(r):
    head = r["meta"].split("|")[0]
    return int(head) if head.isdigit() else None


def measure():
    # --- AC-PJ-01: 1, 0, a non-number, and coverage mode are ALL the serial path ---------------
    base = mini(JOBS, {"USCHA_JOBS": "1"}, merged=False)
    p = []
    if tally(base["out"]) != ("5", "1") or base["rc"] != 0:
        p.append("the serial mini-suite did not count 5 ok / 1 fail: %r rc=%s"
                 % (tally(base["out"]), base["rc"]))
    if base["meta"] != "1|":
        p.append("USCHA_JOBS=1 resolved to %r (want 1 job, no scratch dir)" % base["meta"])
    if base["order"] != ["U1", "U2", "U3", "U4"]:
        p.append("serial units did not run in launch order: %r" % base["order"])
    if "u1 on stderr" in base["out"] or "u1 on stderr" not in base["err"]:
        p.append("serial buffered a unit: its stderr did not reach stderr directly")
    for label, extra in (("USCHA_JOBS=0", {"USCHA_JOBS": "0"}),
                         ("USCHA_JOBS=abc", {"USCHA_JOBS": "abc"}),
                         ("USCHA_JOBS=8 under USCHA_COVERAGE=1",
                          {"USCHA_JOBS": "8", "USCHA_COVERAGE": "1"})):
        r = mini(JOBS, extra, merged=False)
        if (r["out"], r["err"], r["meta"], r["order"]) != (base["out"], base["err"], base["meta"],
                                                           base["order"]):
            p.append("%s is not byte-identical to USCHA_JOBS=1 (meta %r)" % (label, r["meta"]))
    res["AC-PJ-01"] = not p
    why["AC-PJ-01"] = "; ".join(p[:3]) or "the serial path is one path"

    # --- AC-PJ-02: a parallel run of the same units is EQUIVALENT to the serial one -----------
    ser = mini(JOBS, {"USCHA_JOBS": "1"}, merged=True)
    par = mini(JOBS, {"USCHA_JOBS": "3"}, merged=True)
    p = []
    jp = jobs_of(par)
    if jp is None or jp < 2:
        res["AC-PJ-02"] = None
        why["AC-PJ-02"] = "one core reported: the parallel path cannot be exercised here"
    else:
        if not equivalent(ser, par):
            p.append("serial and parallel differ: tallies %r vs %r; log equal %s; sidecar %r vs %r"
                     % (tally(ser["out"]), tally(par["out"]), ser["out"] == par["out"],
                        ser["side"], par["side"]))
        if ser["side"] != {"u3": True, "u4": True}:
            p.append("the two merging units did not both land in the sidecar: %r" % ser["side"])
        if par["order"] == ["U1", "U2", "U3", "U4"]:
            p.append("the parallel units finished in launch order -- nothing was reordered")
        if sorted(par["order"]) != ["U1", "U2", "U3", "U4"]:
            p.append("a parallel unit did not run: %r" % par["order"])
        cap = subprocess.run([bash, "-c", ". " + DQ + D + "1" + DQ + "; pj_resolve_jobs", "x",
                              fwd(JOBS)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, env=dict(os.environ, USCHA_JOBS="9999"))
        got = cap.stdout.strip()
        if not got.isdigit() or not 1 <= int(got) <= max(os.cpu_count() or 1, 1):
            p.append("USCHA_JOBS=9999 was not capped at the cores: %r" % got)
        res["AC-PJ-02"] = not p
        why["AC-PJ-02"] = "; ".join(p[:3]) or "equivalent"

    # --- AC-PJ-03: the bash-3.2 floor, pinned by a static scan of the suite and the library ----
    heredoc = re.compile(LT + LT + r"-?\s*(?:" + SQ + "|" + DQ + r")?([A-Za-z_]+)")
    pats = [("wait -n", r"\bwait\s+-n\b"),
            ("associative array", r"\b(?:declare|local|typeset)\s+-[a-zA-Z]*A"),
            ("nameref", r"\b(?:declare|local|typeset)\s+-[a-zA-Z]*n\b"),
            ("mapfile", r"\bmapfile\b"), ("readarray", r"\breadarray\b"),
            ("coproc", r"\bcoproc\b"),
            ("case-modifying expansion", re.escape(D + "{") + r"[^}]*(?:,,|\^\^)"),
            ("case-modifying expansion", re.escape(D + "{") + r"[A-Za-z_]\w*[,^]\}"),
            ("append-both redirect", r"&>>"), ("pipe-both", r"\|&")]

    def shell_lines(text):
        term = None
        for n, ln in enumerate(text.split(NL), 1):
            if term is not None:
                if ln.strip() == term:
                    term = None
                continue
            if not ln.lstrip().startswith("#"):
                yield n, ln
            m = heredoc.search(ln)
            if m and LT * 3 not in ln:
                term = m.group(1)

    def scan(text):
        return [(label, n) for n, ln in shell_lines(text) for label, rx in pats
                if re.search(rx, ln)]
    hits = ["%s:%s at line %d" % (os.path.basename(f), label, n)
            for f in (SUITE, JOBS) for label, n in scan(read(f))]
    teeth = ["wait -n", "declare -A m", "local -n r=x", "mapfile -t a", "readarray a",
             "coproc cat", "echo " + D + "{v,,}", "echo " + D + "{v^}", "cmd &>> log", "a |& b"]
    blind = [t for t in teeth if not scan(t)]
    p = hits + ["the scanner misses " + repr(t) for t in blind]
    res["AC-PJ-03"] = not p
    why["AC-PJ-03"] = "; ".join(p[:4]) or "clean"

    # --- AC-PJ-04: the coverage spool is unique under concurrency; the sidecar merge is locked --
    src = read(SUITE).split(NL)
    start = [i for i, ln in enumerate(src) if re.match(r"\s*pyin\(\) \{ local spool", ln)]
    p = []

    def spool_harness(defn):
        h = tmp("uscha-pj-spool-")
        pyin_dir = os.path.join(h, "spool")
        os.makedirs(pyin_dir)
        prog = NL.join([
            "set -u",
            "PYIN_DIR=" + DQ + D + "1" + DQ + "; COV_SRC=unused",
            "pystub() { sleep 1; printf " + SQ + "%s" + BS + "n" + SQ + " " + DQ + D + "6" + DQ
            + "; cat " + DQ + D + "6" + DQ + "; }",
            "PY=pystub", defn,
            "printf " + SQ + "program-A" + BS + "n" + SQ + " | pyin > " + DQ + D + "2/a.out"
            + DQ + " 2>&1 &",
            "printf " + SQ + "program-B" + BS + "n" + SQ + " | pyin > " + DQ + D + "2/b.out"
            + DQ + " 2>&1 &",
            "wait", ""])
        script = os.path.join(h, "spool.sh")
        write(script, prog)
        sh(script, [pyin_dir, h], {}, True)
        a = read(os.path.join(h, "a.out")).split(NL) if os.path.isfile(os.path.join(h, "a.out")) else []
        b = read(os.path.join(h, "b.out")).split(NL) if os.path.isfile(os.path.join(h, "b.out")) else []
        left = os.listdir(pyin_dir)
        return a, b, left
    if len(start) != 1:
        p.append("the coverage-mode pyin (one mktemp spool per call) was not found exactly once")
    else:
        end = next((j for j in range(start[0], len(src)) if re.search(r"return " + re.escape(D) + r"rc; \}", src[j])), None)
        defn = NL.join(src[start[0]:(end or start[0]) + 1])
        if "mktemp" not in defn:
            p.append("the coverage pyin spools to a fixed name")
        a, b, left = spool_harness(defn)
        if len(a) < 2 or len(b) < 2 or a[0] == b[0]:
            p.append("two concurrent pyin calls shared a spool path: %r / %r" % (a[:1], b[:1]))
        if a[1:2] != ["program-A"] or b[1:2] != ["program-B"]:
            p.append("a concurrent pyin call ran the other call's program: %r / %r" % (a[1:2], b[1:2]))
        if left:
            p.append("pyin left spool entries behind: %r" % left)
    # the merge lock: six writers, fifteen merges each, disjoint keys -> all ninety land
    lk = tmp("uscha-pj-lock-")
    stress = os.path.join(lk, "stress.py")
    write(stress, "import sys" + NL + "sys.path.insert(0, sys.argv[1])" + NL
          + "from _harness import sidecar" + NL + "for i in range(15):" + NL
          + "    sidecar(sys.argv[2], " + DQ + ".lock-cases.json" + DQ
          + ", {sys.argv[3] + str(i): True}, merge=True)" + NL)
    procs = [subprocess.Popen([sys.executable, stress, os.path.join(kit, "tests"), lk, "w%d-" % k])
             for k in range(6)]
    codes = [pr.wait() for pr in procs]
    side = os.path.join(lk, "reports", "junit", ".lock-cases.json")
    got = json.loads(read(side)) if os.path.isfile(side) else {}
    if codes != [0] * 6 or len(got) != 90:
        p.append("concurrent sidecar merges lost keys: %d of 90 (exit codes %r)" % (len(got), codes))
    if os.path.exists(side + ".lock"):
        p.append("the merge lock was left behind")
    res["AC-PJ-04"] = not p
    why["AC-PJ-04"] = "; ".join(p[:3]) or "unique spool, locked merge"

    # --- AC-PJ-05: RED PROBE -- drop ONE unit's result file and the tallies must diverge -------
    p = []
    anchor = "  for pid in " + D + "PJ_PIDS; do wait " + DQ + D + "pid" + DQ + " || :; done" + NL
    lib = read(JOBS)
    red = None
    if lib.count(anchor) != 1:
        p.append("the probe's anchor (the wait loop in pj_collect) is gone: update the probe")
    else:
        red_lib = os.path.join(W, "_jobs-red.sh")
        write(red_lib, lib.replace(anchor, anchor + "  rm -f " + DQ + D + "PJ_DIR" + DQ
                                   + "/*-U3.res" + NL))
        red = mini(red_lib, {"USCHA_JOBS": "3"}, merged=True)
    if red is not None and (jobs_of(red) or 0) < 2:
        res["AC-PJ-05"] = None
        why["AC-PJ-05"] = "one core reported: the parallel path cannot be exercised here"
    else:
        if red is not None:
            if equivalent(ser, red):
                p.append("the comparator stayed green with a unit's result dropped")
            if tally(red["out"]) != ("3", "2"):
                p.append("a dropped result was not counted as one FAIL: %r" % (tally(red["out"]),))
            if "parallel unit U3 left no result" not in red["out"]:
                p.append("the dropped unit was not named")
        res["AC-PJ-05"] = not p
        why["AC-PJ-05"] = "; ".join(p[:3]) or "red as designed"

    # --- AC-PJ-06: SHIPPED PROBE -- v2.7.0 out of git has no USCHA_JOBS handling ---------------
    g = subprocess.run(["git", "-C", root, "show", PREV_TAG + ":uscha-kit/tests/smoke-engine.sh"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if g.returncode != 0 or not g.stdout:
        res["AC-PJ-06"] = None
        why["AC-PJ-06"] = "no git or %s not fetched: UNMEASURED" % PREV_TAG
    else:
        old = g.stdout.decode("utf-8", "replace")
        lib_old = subprocess.run(["git", "-C", root, "cat-file", "-e",
                                  PREV_TAG + ":uscha-kit/tests/_jobs.sh"],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p = []
        if "USCHA_JOBS" in old or "pj_unit" in old:
            p.append("%s already handles USCHA_JOBS" % PREV_TAG)
        if lib_old.returncode == 0:
            p.append("%s already ships tests/_jobs.sh" % PREV_TAG)
        ol = old.split(NL)
        o0 = next((i for i, ln in enumerate(ol) if re.match(r"\s*pyin\(\) \{ local prog rc", ln)),
                  None)
        o1 = None if o0 is None else next(
            (j for j in range(o0, len(ol)) if re.search(r"return " + re.escape(D) + r"rc; \}", ol[j])),
            None)
        if o0 is None or o1 is None:
            p.append("%s has no coverage-mode pyin to run under the spool harness" % PREV_TAG)
        else:
            a, b, _left = spool_harness(NL.join(ol[o0:o1 + 1]))
            if not (a and b and a[0] == b[0]):
                p.append("the %s pyin did not collide: %r / %r" % (PREV_TAG, a[:1], b[:1]))
        res["AC-PJ-06"] = not p
        why["AC-PJ-06"] = "; ".join(p[:3]) or "%s had no parallel path" % PREV_TAG

    # --- AC-PJ-07: the suite's wiring -- every unit is collected before a serial reader --------
    def wiring(lines):
        prob, open_units, defined = [], False, set()
        readers = (("the first bench-cache consumer", lambda s: s.startswith("echo " + DQ + "== T128 ")),
                   ("the serial tail", lambda s: s.startswith("echo " + DQ + "== T112 ")),
                   ("the teardown", lambda s: s.startswith("cd / && rm -rf " + DQ + D + "SB" + DQ)),
                   ("the acceptance emitter", lambda s: ("PYACC" + SQ) in s and LT + LT in s))
        seen = set()
        for n, ln in shell_lines(NL.join(lines)):
            m = re.match(r"(\w+)\(\) \{", ln)
            if m:
                defined.add(m.group(1))
            m = re.match(r"\s*pj_unit\s+(\S+)\s+(\w+)\s*$", ln)
            if m:
                open_units = True
                if m.group(2) not in defined:
                    prob.append("pj_unit %s calls %s before it is defined" % (m.group(1), m.group(2)))
            if re.match(r"\s*pj_collect\s*$", ln):
                open_units = False
            for label, hit in readers:
                if hit(ln):
                    seen.add(label)
                    if open_units:
                        prob.append("units still running at %s (line %d)" % (label, n))
        for label, _ in readers:
            if label not in seen:
                prob.append("%s not found" % label)
        return prob
    lines = read(SUITE).split(NL)
    p = wiring(lines)
    if sum(1 for ln in lines if ln == ". " + DQ + D + "KIT/tests/_jobs.sh" + DQ) != 1 \
            or sum(1 for ln in lines if ln == "pj_init") != 1:
        p.append("the suite does not source _jobs.sh and call pj_init exactly once")
    if "_merge_lock(" not in read(os.path.join(kit, "tests", "_harness.py")):
        p.append("_harness.sidecar merges without the lock")
    # teeth: the same walk over a copy with the teardown barrier removed must go red
    tear = next((i for i, ln in enumerate(lines)
                 if ln.startswith("cd / && rm -rf " + DQ + D + "SB" + DQ)), None)
    bar = max((i for i, ln in enumerate(lines[:tear or 0]) if ln.strip() == "pj_collect"),
              default=None)
    if bar is None or not wiring(lines[:bar] + lines[bar + 1:]):
        p.append("the wiring walk stays green with the barrier before the teardown removed")
    # the exit code reflects every counted failure: after the final RESULT and before the
    # exit, FAIL raises a zero status (the status is frozen at the teardown)
    def exit_raised(lines):
        last = max((i for i, ln in enumerate(lines)
                    if ln.startswith("printf " + SQ + "RESULT: ")), default=None)
        tail = lines[last + 1:] if last is not None else []
        ri = next((i for i, ln in enumerate(tail) if ln.startswith("if ")
                   and (D + "FAIL") in ln and "-ne 0" in ln and "SMOKE_STATUS=1" in ln), None)
        ei = next((i for i, ln in enumerate(tail)
                   if ln == "exit " + DQ + D + "{SMOKE_STATUS:-0}" + DQ), None)
        return ri is not None and ei is not None and ri < ei
    if not exit_raised(lines):
        p.append("the exit code does not reflect a FAIL counted after the teardown")
    if exit_raised([ln for ln in lines if "SMOKE_STATUS=1" not in ln]):
        p.append("the exit-code walk stays green with the FAIL raise removed")
    units = sum(1 for ln in lines if re.match(r"\s*pj_unit\s", ln))
    res["AC-PJ-07"] = not p
    why["AC-PJ-07"] = "; ".join(p[:3]) or "%d units, every one collected" % units

    # --- AC-PJ-08 and AC-PJ-09 (2.8.1): a unit killed from outside, and an interrupted run -----
    # Shell text below uses the at-sign where a dollar belongs (shtext swaps them): the heredoc
    # that carries this program must never show bash a dollar-brace, a backtick or a bracketed
    # quote (CLAUDE.md, known gotchas). Every run is bounded by a Python timeout; no timeout
    # binary is needed (macOS has none).
    def shtext(t):
        return t.replace(chr(64), D)

    def eff_jobs(lib):
        c = subprocess.run([bash, "-c", ". " + DQ + D + "1" + DQ + "; pj_resolve_jobs", "x",
                            fwd(lib)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           text=True, env=dict(os.environ, USCHA_JOBS="3"))
        g = c.stdout.strip()
        return int(g) if g.isdigit() else 0

    def run_dir(prefix, name, text):
        d = tmp(prefix)
        script = os.path.join(d, name)
        write(script, shtext(text))
        return d, script

    def free(d):
        # let any orphaned test unit see its release file and stop on its own
        write(os.path.join(d, "release"), "go" + NL)

    HOLD = (
        'hold() { local i=0; : > "@OUT/@1.started"; '
        'while [ ! -f "@OUT/release" ] && [ "@i" -lt 600 ]; do sleep 0.1; i=@((i+1)); done; }')
    HEAD = NL.join([
        "set -u",
        '. "@1"',
        'OUT="@2"',
        'export TMPDIR="@OUT/tmp"',
        'mkdir -p "@TMPDIR"',
        "PASS=0; FAIL=0"])
    # K is killed with SIGKILL from outside before it can write its marker; B is held until the
    # main shell releases it; C is the unit launched AFTER the kill. With the old throttle K
    # counts as running forever, B waits for a release that only comes once C has launched, and
    # pj_unit C never returns.
    MINI08 = NL.join([
        HEAD,
        "pj_init",
        'echo "@PJ_JOBS" > "@OUT/jobs.txt"',
        'if [ "@PJ_JOBS" -lt 2 ]; then pj_finish; exit 0; fi',
        HOLD,
        "k() { hold K; exit 0; }",
        'b() { hold B; PASS=@((PASS+1)); echo "  ok   b"; }',
        'c() { PASS=@((PASS+1)); echo "  ok   c"; }',
        "pj_unit K k",
        'kpid="@{PJ_PIDS# }"',
        'i=0; while [ ! -f "@OUT/K.started" ] && [ "@i" -lt 100 ]; do sleep 0.1; i=@((i+1)); done',
        'kill -9 "@kpid" 2>/dev/null || :',
        'i=0; while kill -0 "@kpid" 2>/dev/null && [ "@i" -lt 100 ]; do sleep 0.05; i=@((i+1)); done',
        "pj_unit B b",
        "pj_unit C c",
        'echo reached > "@OUT/launched.txt"',
        'echo go > "@OUT/release"',
        "pj_collect",
        'echo "RESULT: @PASS ok @FAIL fail"',
        "pj_finish", ""])

    def run08(lib, bound):
        # the output goes to a file, never a pipe: a hung run leaves orphans holding the pipe
        # open, and reading it back would wait for them long after the bound
        d, script = run_dir("uscha-pj-kill-", "mini08.sh", MINI08)
        env = dict(os.environ, USCHA_JOBS="2")
        env.pop("USCHA_COVERAGE", None)
        logf = os.path.join(d, "run.log")
        rc = 124
        with open(logf, "w") as lg:
            try:
                rc = subprocess.run([bash, fwd(script), fwd(lib), fwd(d)], stdout=lg,
                                    stderr=subprocess.STDOUT, env=env, timeout=bound).returncode
            except subprocess.TimeoutExpired:
                rc = 124
        free(d)
        txt = read(logf) if rc != 124 else "TIMEOUT"
        r = subprocess.CompletedProcess([], rc, stdout=txt, stderr="")
        jf = os.path.join(d, "jobs.txt")
        j = read(jf).strip() if os.path.isfile(jf) else ""
        return r, d, (int(j) if j.isdigit() else None)

    p = []
    if eff_jobs(JOBS) < 2:
        res["AC-PJ-08"] = None
        why["AC-PJ-08"] = "one core reported: the parallel path cannot be exercised here"
    else:
        r, d, j = run08(JOBS, 60)
        if r.returncode != 0 or r.stdout == "TIMEOUT":
            p.append("a unit killed from outside stalled the next pj_unit (rc %s)" % r.returncode)
        elif tally(r.stdout) != ("2", "1"):
            p.append("the killed unit was not counted as one FAIL: %r" % (tally(r.stdout),))
        if r.stdout != "TIMEOUT" and "parallel unit K left no result" not in r.stdout:
            p.append("the killed unit was not named")
        if not os.path.isfile(os.path.join(d, "launched.txt")):
            p.append("pj_unit never returned for the unit launched after the kill")
        # teeth: the same driver over a copy whose liveness check always answers alive must hang
        gate = "if kill -0 " + DQ + D + "{e#*:}" + DQ + " 2>/dev/null; then PJ_RUNNING"
        lib = read(JOBS)
        if lib.count(gate) != 1:
            p.append("the probe anchor (the liveness check in pj__count_running) is gone")
        else:
            blind = os.path.join(W, "_jobs-blind.sh")
            write(blind, lib.replace(gate, "if true; then PJ_RUNNING"))
            r2, d2, _j2 = run08(blind, 8)
            if r2.stdout != "TIMEOUT":
                p.append("without the liveness check the throttle still returned (rc %s)"
                         % r2.returncode)
        res["AC-PJ-08"] = not p
        why["AC-PJ-08"] = "; ".join(p[:3]) or "a killed unit is a finished unit, and the teeth hang"

    # AC-PJ-09 drives a real SIGTERM. SIGTERM, not SIGINT: a background child of a script
    # ignores SIGINT, Python cannot deliver either signal to a git-bash process on Windows
    # (terminate() is a hard kill that never runs a trap), and only the shell kill builtin
    # reaches a bash trap on Linux, macOS and git-bash alike. So an outer bash script starts the
    # mini-suite in the background, waits until its units are demonstrably running (each one
    # appends to a heartbeat file), sends the TERM and records the exit status.
    MINI09 = NL.join([
        HEAD,
        'trap "echo ran > @OUT/exit-trap.txt" EXIT',
        "pj_init",
        'echo "@PJ_JOBS" > "@OUT/jobs.txt"',
        'trap -p INT TERM > "@OUT/traps.txt"',
        'if [ "@PJ_JOBS" -lt 2 ]; then pj_finish; exit 0; fi',
        'beat() { local i=0; while [ ! -f "@OUT/release" ] && [ "@i" -lt 600 ]; do '
        'echo x >> "@OUT/@1.beat"; sleep 0.1; i=@((i+1)); done; }',
        "h1() { beat H1; }",
        "h2() { beat H2; }",
        "pj_unit H1 h1",
        "pj_unit H2 h2",
        'echo go > "@OUT/ready"',
        "pj_collect",
        'echo "RESULT: @PASS ok @FAIL fail" > "@OUT/result.txt"',
        "pj_finish", ""])
    OUTER09 = NL.join([
        "set -u",
        'LIB="@1"; OUT="@2"; MINI="@3"; BASHBIN="@4"',
        '"@BASHBIN" "@MINI" "@LIB" "@OUT" > "@OUT/main.out" 2>&1 &',
        "mp=@!",
        "i=0",
        'while [ "@i" -lt 300 ]; do',
        '  if [ -f "@OUT/ready" ] && [ -f "@OUT/H1.beat" ] && [ -f "@OUT/H2.beat" ]; then break; fi',
        "  sleep 0.1; i=@((i+1))",
        "done",
        'if [ "@i" -ge 300 ]; then kill -9 "@mp" 2>/dev/null; echo NOTREADY > "@OUT/rc.txt"; exit 0; fi',
        'kill -TERM "@mp"',
        'wait "@mp"',
        'echo "@?" > "@OUT/rc.txt"', ""])

    def beats(d):
        n = 0
        for u in ("H1", "H2"):
            f = os.path.join(d, u + ".beat")
            n += os.path.getsize(f) if os.path.isfile(f) else 0
        return n

    def run09(lib):
        d, mini9 = run_dir("uscha-pj-term-", "mini09.sh", MINI09)
        outer = os.path.join(d, "outer09.sh")
        write(outer, shtext(OUTER09))
        out = {}
        try:
            sh(outer, [lib, d, mini9, bash], {"USCHA_JOBS": "3"}, True, 90)
            rf = os.path.join(d, "rc.txt")
            out["rc"] = read(rf).strip() if os.path.isfile(rf) else "none"
            tdir = os.path.join(d, "tmp")
            out["left"] = os.listdir(tdir) if os.path.isdir(tdir) else ["no scratch root"]
            out["exit_trap"] = os.path.isfile(os.path.join(d, "exit-trap.txt"))
            tf = os.path.join(d, "traps.txt")
            out["traps"] = read(tf) if os.path.isfile(tf) else ""
            time.sleep(0.5)
            a = beats(d)
            time.sleep(0.8)
            out["alive"] = beats(d) > a
        finally:
            free(d)
        return out

    p = []
    if eff_jobs(JOBS) < 2:
        res["AC-PJ-09"] = None
        why["AC-PJ-09"] = "one core reported: the parallel path cannot be exercised here"
    else:
        o = run09(JOBS)
        if o["rc"] != "143":
            p.append("a SIGTERM to a parallel run exited %s, not 143" % o["rc"])
        if o["left"]:
            p.append("the scratch directory was left behind: %r" % (o["left"],))
        if o["alive"]:
            p.append("a unit was still running after the interrupt")
        if not o["exit_trap"]:
            p.append("the suite EXIT trap did not run after the interrupt")
        if "pj__abort 143" not in o["traps"]:
            p.append("the interrupted run had no TERM cleanup trap: %r" % o["traps"])
        # INT is ignored when a shell is started in the background, and bash cannot trap an
        # ignored signal, so the INT handler is read from a direct run of the library
        dp = tmp("uscha-pj-trap-")
        probe = os.path.join(dp, "probe.sh")
        write(probe, shtext(NL.join([
            "set -u", '. "@1"', "pj_init", 'trap -p INT TERM > "@2/on.txt"',
            "pj_finish", 'trap -p INT TERM > "@2/off.txt"', ""])))
        sh(probe, [JOBS, dp], {"USCHA_JOBS": "3"}, True, 60)
        on = read(os.path.join(dp, "on.txt")) if os.path.isfile(os.path.join(dp, "on.txt")) else ""
        off = read(os.path.join(dp, "off.txt")) if os.path.isfile(os.path.join(dp, "off.txt")) else "x"
        if "pj__abort 130" not in on or "pj__abort 143" not in on:
            p.append("pj_init did not install the INT and TERM traps: %r" % on)
        # the claim is "no pj__abort handler left", not "an empty trap table": bash also lists a
        # signal ignored on entry (an empty-string handler for SIGINT): the state of the runner,
        # not of the library
        if "pj__abort" in off:
            p.append("pj_finish left a trap behind: %r" % off)
        # serial: no trap at all
        ds, mini_s = run_dir("uscha-pj-ser-", "mini09.sh", MINI09)
        rs = sh(mini_s, [JOBS, ds], {"USCHA_JOBS": "1"}, True, 60)
        tf = os.path.join(ds, "traps.txt")
        trapped = read(tf).strip() if os.path.isfile(tf) else "no traps.txt pj__abort"
        if rs.returncode != 0 or "pj__abort" in trapped:
            p.append("the serial path installed a trap or failed: rc %s, %r" % (rs.returncode, trapped))
        # teeth: the same driver over a copy without the two trap lines must leave the mess
        t_int = "    trap " + SQ + "pj__abort 130" + SQ + " INT" + NL
        t_term = "    trap " + SQ + "pj__abort 143" + SQ + " TERM" + NL
        lib = read(JOBS)
        if lib.count(t_int) != 1 or lib.count(t_term) != 1:
            p.append("the probe anchor (the INT/TERM trap lines in pj_init) is gone")
        else:
            bare = os.path.join(W, "_jobs-bare.sh")
            write(bare, lib.replace(t_int, "").replace(t_term, ""))
            o2 = run09(bare)
            if not o2["left"] and not o2["alive"]:
                p.append("without the traps the interrupt left no scratch dir and no live unit")
        res["AC-PJ-09"] = not p
        why["AC-PJ-09"] = "; ".join(p[:3]) or "TERM cleans up in parallel, serial has no trap, teeth red"


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".pj-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
