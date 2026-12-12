"""Shared helpers for the smoke suite's heredoc blocks (kit 1.95.0).

`smoke-engine.sh` drives the engine from ~150 `"$PY" - <<'PY'` blocks. Each block is its own
interpreter, so anything they share has to be retyped -- and retyped copies drift. This module
holds the two idioms where that was already costing something real:

  * the four-line tail that persists a block's per-criterion verdicts into the sidecar the
    acceptance emitter reads (`sidecar`), retyped by 31 blocks (24 plain, 7 merging); and
  * the full-fixture diamond-bench pass (`bench_cached`), re-run twelve times across six blocks.

Since 1.96.0 it also holds `dogfood_verdict` (ADR-041) -- not a retyped idiom but the opposite
problem: the AC-DF-01 DECISION, which the acceptance emitter and the block that tests it must
share or the test tests nothing.

Blocks import it with

    sys.path.insert(0, os.path.join(kit, "tests"))
    from _harness import sidecar, bench_cached, dogfood_verdict

It is TEST-ONLY and never shipped: `package.json` excludes `uscha-kit/tests/` from the npm
package, so nothing here can reach an installed kit.

Rule of the refactor that introduced it (1.95.0): only IDENTICAL copies were replaced. The
per-block `eng()` / `run()` / `sh()` / `fixture()` wrappers were left where they are -- they are
NOT identical (different cwd, different env, one returns stdout instead of the CompletedProcess,
another takes the working directory as its first argument), and a helper that flattened them
would be changing what those blocks measure. Deleting duplication is not the same as unifying
semantics.
"""

import atexit
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

# A block run ALONE (outside smoke-engine.sh) makes its temp dirs in a root of its own, removed at exit (2.25.2, AC-TM-04).
# Done here, at import, because every block imports this module before its first mkdtemp; inside the suite it does nothing.
import _suite_tmp
_suite_tmp.ensure_block_root()


# --------------------------------------------------------------------------- #
# diamond-bench cache
# --------------------------------------------------------------------------- #
# The pristine `tests/fixtures/diamond-bench` tree is READ-ONLY for the suite and the engine is
# deterministic over it (ADR-027 pins the r2 classes, ADR-030 the round-trip numbers; T128 keeps
# a scoped re-run as the determinism probe). Six blocks used to launch twelve full-fixture
# passes -- ~51-61 s and ~648 child processes each -- to assert against the SAME numbers.
#
# The suite now runs each of the three passes ONCE, from the shell, into $BENCH_CACHE_DIR, and
# the consumer blocks read the result back. This is not "trusting a cache": a cache hit here is
# one measurement asserted many times, which is what it always was. What it removes is eleven
# re-executions of a measurement nobody disputed.
#
# A bench over a MUTATED or temporary copy of the fixture (T130's guard copy, T133's r2 gap
# rebuild, T134's node-absent and fidelity copies) is a DIFFERENT measurement and is never
# cacheable: those blocks keep their own calls.
#
# Fail-closed: a missing or corrupt cache file raises here, the block dies with a traceback, and
# its shell verdict is FAIL. An absent measurement never degrades to an empty dict.
BENCH_CACHE_FILES = {
    "bench": "bench.json",         # bench --dir <fixture> --json
    "fidelity": "bench-fid.json",  # bench --dir <fixture> --fidelity --json
    "r2": "bench-r2.json",         # bench-r2 --dir <fixture> --json
    "md": "DIAMOND-BENCH.md",      # the --out doc of the same plain pass
}


def bench_cache_path(kind):
    """Absolute path of one cached full-fixture bench artifact."""
    cache = os.environ.get("BENCH_CACHE_DIR")
    if not cache:
        raise RuntimeError(
            "BENCH_CACHE_DIR is unset: smoke-engine.sh must run the pristine diamond-bench "
            "pass before any consumer block")
    return os.path.join(cache, BENCH_CACHE_FILES[kind])


def bench_cached(kind):
    """The cached full-fixture bench report, parsed. Raises if it was never produced."""
    with io.open(bench_cache_path(kind), encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------- #
# sidecars
# --------------------------------------------------------------------------- #
_FIXTURE_COPIES = []


def fixture_tmp(path):
    """A throwaway copy of a committed fixture directory, OUTSIDE every git work tree, removed at
    exit. Since 2.10.0 (ADR-055) a report counts only when it is born of a recorded test-run whose
    tree is still current; a fixture read IN PLACE sits inside the kit's own repository, where the
    engine compares the run's tree with the live checkout and -- correctly -- cannot vouch for a
    run recorded without one. The fixture ledgers record their runs without a tree (they never
    lived in a work tree), so they are read where that is true: a temp directory, no git."""
    import atexit
    import shutil
    import tempfile
    base = tempfile.mkdtemp(prefix="uscha-fixture-")
    if not _FIXTURE_COPIES:
        atexit.register(lambda: [shutil.rmtree(d, ignore_errors=True) for d in _FIXTURE_COPIES])
    _FIXTURE_COPIES.append(base)
    dst = os.path.join(base, os.path.basename(os.path.normpath(path)))
    shutil.copytree(path, dst)
    return dst


def copytree_fresh(src, dst, **kw):
    """`shutil.copytree` whose top-level destination is dated NOW. copytree ends with copystat(src, dst), so a copy of a fixture
    into a direct child of the suite's temp root carries the fixture's mtime (a checkout's age, days old), and `doctor` reads that
    entry as a stale `uscha-*` leftover (2.25.3). Use this for a destination that sits in the temp root; one nested in a directory
    this block made is not listed there (IM14-02; smoke T222 pins that t137 and t151 use it)."""
    out = shutil.copytree(src, dst, **kw)
    os.utime(dst, None)
    return out


def sidecar(kit, name, res, merge=False):
    """Persist a block's per-criterion verdicts where the acceptance emitter reads them.

    `merge=True` reads the existing file first and updates it: the families whose criteria are
    measured by MORE THAN ONE block (`.top-cases.json` -- T137/T138/T141/T145) must not have the
    later block erase the earlier one's keys. The suite deletes every sidecar before T113, so a
    merge can only ever pick up a sidecar written by THIS run.
    """
    side = os.path.join(kit, "reports", "junit")
    os.makedirs(side, exist_ok=True)
    path = os.path.join(side, name)
    if not merge:
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(res))
        return
    # A merge is read-modify-write. Serial, nothing can interleave; with USCHA_JOBS (ADR-053)
    # T137/T138/T141/T145 can merge .top-cases.json at the same moment and one block's keys
    # would vanish -- UNMEASURED in the report, from a race rather than from the code. The lock
    # serializes the merges; their keys are disjoint, so the result does not depend on order.
    with _merge_lock(path + ".lock"):
        try:
            with io.open(path, encoding="utf-8") as fh:
                out = json.load(fh)
        except (OSError, ValueError):
            out = {}
        out.update(res)
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(out))


class _merge_lock(object):
    """A directory lock: `os.mkdir` is atomic on every platform the suite runs on. Fail-closed:
    a lock that cannot be taken in `timeout` seconds raises, the block dies with a traceback and
    its shell verdict is FAIL -- a merge is never written without it."""

    def __init__(self, path, timeout=120.0):
        self.path, self.timeout = path, timeout

    def __enter__(self):
        deadline = time.time() + self.timeout
        while True:
            try:
                os.mkdir(self.path)
                return self
            except (FileExistsError, PermissionError):
                # PermissionError: Windows answers it for a directory another process is
                # still removing (a pending delete), which is the same "busy" as exists.
                if time.time() > deadline:
                    raise RuntimeError("sidecar merge lock held too long: %s" % self.path)
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            os.rmdir(self.path)
        except OSError:
            pass
        return False


# --------------------------------------------------------------------------- #
# dogfooding freshness (ADR-041)
# --------------------------------------------------------------------------- #
# AC-DF-01 asks one question -- was the ledger recorded AFTER the engine changed? -- and until
# 1.96.0 it answered with a wall clock (`readiness_history[-1].at` vs the engine commit's
# committer time). A clock and a commit are different units, and closing that gap cost a
# throwaway `readiness --record` before every suite run: a record taken on a tree whose tests
# had not been re-run, whose only job was to be newer than a commit. It manufactured the green
# it reported, it created the amend trap, and ~46% of readiness_history since 2026-08-18 is that
# step rather than the product.
#
# The question is about ORDER, and git records order exactly. `dogfood_verdict` asks it that way
# and nothing else does: PYACC's emitter and T150 (which drives the four outcomes over a real
# temp repo) call THIS function. A criterion whose test re-implements the criterion tests nothing.
def _git(root, *argv):
    """One git read under `root`, or None when git cannot be run at all.

    git absent, or a path that is not a work tree, is an ordinary state of the world here and
    must degrade to UNMEASURED -- the same posture the engine takes in `_seal_git`."""
    try:
        return subprocess.run(["git"] + list(argv), cwd=root, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, encoding="utf-8",
                              errors="replace")
    except (OSError, UnicodeDecodeError):
        # errors="replace" should make the decode unreachable; the except stays because a
        # verdict function that raises turns UNMEASURED into a crashed block.
        return None


def last_commit(root, rel):
    """The last commit that touched `rel` (a path relative to `root`), or None."""
    r = _git(root, "log", "-1", "--format=%H", "--", rel)
    if r is None or r.returncode != 0:
        return None
    out = r.stdout.split()
    return out[0] if out else None


def _ancestor(root, a, b):
    """True/False when git answers, None when it errors. `merge-base --is-ancestor` exits 0 for
    yes and 1 for no; ANY other code is git failing to answer, and reading that as `no` would
    turn a PASS into a FAIL on a hiccup."""
    r = _git(root, "merge-base", "--is-ancestor", a, b)
    if r is None or r.returncode not in (0, 1):
        return None
    return r.returncode == 0


def dogfood_verdict(root, engine_rel, ledger_rel):
    """AC-DF-01 by git ancestry (ADR-041).

    "pass" -- one commit carried both, or the engine commit is contained in the ledger commit
              (the X -> X+1 ritual);
    "skip" -- UNMEASURED: the ledger commit is contained in the engine commit, i.e. HEAD is the
              code commit X and the evidence lands in the next one; or the clone is shallow;
    "fail" -- diverged: neither commit contains the other, so the ledger was recorded on a
              history that does not contain the engine change;
    None   -- the question could not be asked: no git work tree, or neither path has ever been
              committed. Absence, never a silent pass.

    The shallow guard is kept verbatim from 1.93.0: at depth 1 `git log -1 -- <path>` returns
    HEAD for every path that exists, so engine and ledger always look like the same commit and
    the criterion would pass without measuring anything (reproduced on a local --depth 1 clone).
    CI checks out full history for exactly this reason."""
    shallow = _git(root, "rev-parse", "--is-shallow-repository")
    if shallow is None or shallow.returncode != 0:
        return None
    if shallow.stdout.strip() == "true":
        return "skip"
    engine_c = last_commit(root, engine_rel)
    ledger_c = last_commit(root, ledger_rel)
    if not engine_c or not ledger_c:
        return None
    if engine_c == ledger_c:
        return "pass"
    forward = _ancestor(root, engine_c, ledger_c)
    if forward is None:
        return None
    if forward:
        return "pass"
    backward = _ancestor(root, ledger_c, engine_c)
    if backward is None:
        return None
    return "skip" if backward else "fail"


def rt_infra_faults(*docs):
    """Oracle cases the round trip could not RUN (could not start, timed out, STATUS_DLL_INIT_FAILED
    after one retry), summed over `bench-roundtrip --json` documents. 0 for a healthy run: the
    field is emitted only when non-zero, so an absent field is zero faults."""
    n = 0
    for d in docs:
        n += int(((d or {}).get("aggregate") or {}).get("behaviour_infra_faults") or 0)
    return n


def rt03_decide(recs, agg, d38, uv38_present, want_mean):
    """The AC-RT-03 DECISION (2.20.2), shared by the T136 block and the T193 block that drives its
    outcomes: returns (verdict, why). `verdict` is True / False, or None = UNMEASURED when the
    measured aggregate (this interpreter's or the py3.8 rerun's) carries an infrastructure fault:
    a pinned number that moved because the machine refused a process is not a finding about the
    code, and a fact that could not be measured is never a false red. With zero faults a moved
    mean is RED exactly as before."""
    per_entry_ok = all(r.get("recoverability_mean") == want_mean.get(r["archetype"]) for r in recs)
    agg_ok = (0.81 <= (agg.get("mean_recoverability") or 0) <= 0.82 and agg.get("with_edges") == 1
              and agg.get("behaviour_measured") == 12 and agg.get("measured") == 12)
    beh_measured_ok = bool(recs) and all(
        isinstance(c.get("behaviour"), int) for r in recs for c in r.get("compilations", []))
    uv38_ok = True
    if uv38_present:
        a38 = (d38 or {}).get("aggregate") or {}
        m38 = {r["archetype"]: r.get("recoverability_mean") for r in (d38 or {}).get("raw") or []}
        uv38_ok = (m38 == {r["archetype"]: r.get("recoverability_mean") for r in recs}
                   and a38.get("measured") == agg.get("measured")
                   and a38.get("with_edges") == agg.get("with_edges")
                   and a38.get("behaviour_measured") == agg.get("behaviour_measured")
                   # integer THOUSANDTHS, the unit the engine rounds to: abs(a - b) <= 0.001 is
                   # itself a float trap (0.828 - 0.827 is 0.0010000000000000009)
                   and abs(int(round((a38.get("mean_recoverability") or 0) * 1000))
                           - int(round((agg.get("mean_recoverability") or 0) * 1000))) <= 1
                   and 0.81 <= (a38.get("mean_recoverability") or 0) <= 0.82)
    ok = bool(per_entry_ok and agg_ok and beh_measured_ok and uv38_ok)
    faults = rt_infra_faults({"aggregate": agg}, d38 if uv38_present else None)
    if faults:
        return None, ["UNMEASURED: %d oracle case(s) could not be run (could not start, timed out "
                      "or STATUS_DLL_INIT_FAILED) after one retry -- infrastructure, not a "
                      "measurement" % faults]
    why = [n for n, v in (("per-entry-means", per_entry_ok), ("aggregate", agg_ok),
                          ("behaviour-is-a-count", beh_measured_ok), ("py38-agrees", uv38_ok))
           if not v]
    if not ok:
        why.append("agg=%s" % json.dumps(agg, sort_keys=True))
    if not per_entry_ok:
        why.append("means moved: %s" % "; ".join(
            "%s got %s want %s" % (r["archetype"], r.get("recoverability_mean"),
                                   want_mean.get(r["archetype"]))
            for r in recs if r.get("recoverability_mean") != want_mean.get(r["archetype"])))
    if not uv38_ok:
        why.append("py38=%s (%s)" % (json.dumps((d38 or {}).get("aggregate"), sort_keys=True),
                                     json.dumps(d38["_failed"]) if (d38 or {}).get("_failed")
                                     else "parsed"))
    return ok, why


# --- runner helpers shared by the smoke blocks (2.20.2) ---------------------------------
# Each is the body of a helper that was copied AST-identically into several heredocs; the
# block-local names (engine path, env dict, cwd) arrive as arguments and a block binds them
# late with a one-line lambda, so the call sites stay untouched. The cluster names are
# the old per-block names: run_in = sh(d, *argv) with stderr merged, run_engine = eng/run,
# run_q = q(d, *argv, **kw), run_py = run(args, cwd=None).

def _sp(argv, cwd=None, env=None, merge=False, utf8=True, **extra):
    kw = dict(cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merge else subprocess.PIPE, text=True)
    if utf8:
        kw.update(encoding='utf-8', errors='replace')
    if env is not None:
        kw['env'] = env
    kw.update(extra)
    return subprocess.run(argv, **kw)


def run_in(d, *argv, env=None):
    return _sp(list(argv), cwd=d, env=env, merge=True)


def run_in_utf8(d, *a):
    return _sp(list(a), cwd=d)


def run_in_text(cwd, *a):
    return _sp(list(a), cwd=cwd, utf8=False)


def run_engine(eng, cwd, *a):
    return _sp([sys.executable, eng] + list(a), cwd=cwd)


def run_engine_text(eng, cwd, *a):
    return _sp([sys.executable, eng] + list(a), cwd=cwd, utf8=False)


def run_py(args, cwd=None):
    return _sp([sys.executable] + list(args), cwd=cwd)


def run_q(d, *argv, eng, env, merge=False):
    return _sp([sys.executable, eng] + list(argv), cwd=d, env=env, merge=merge)


def run_q_prof(d, *argv, eng, env, prof=None):
    env = dict(env)
    if prof is False:
        env['USCHA_PROFILE'] = '0'
    return _sp([sys.executable, eng] + list(argv), cwd=d, env=env, timeout=240, stdin=subprocess.DEVNULL)


QF_JSON_KEYS = ('completion', 'verdict', 'advisories', 'cap_key')
# ADR-077 / ADR-078: readiness gains a `--- review precision` line (once reviews exist) and an always-on `--- architecture:`
# line, and `review_precision` / `architecture` in --json; an engine from before them has neither
QF_NEW_LINES = ('--- architecture:', '--- review precision')
QF_JSON_KEYS = QF_JSON_KEYS + ('review_precision', 'architecture')


def qf_norm(text):
    """2.25.0 (ADR-070): the output of an engine from before the quality floor, against the output of this one, differs
    by the floor's own additions only: the `--- completion floor` line and the `completion` / `verdict` / `advisories` /
    `cap_key` keys of `readiness --json`. Drop exactly those from `text` (JSON re-dumped as the engine dumps it) so the
    "unchanged since vX" guards keep measuring what they measured."""
    def clean(o):
        if isinstance(o, dict):
            return dict((k, clean(v)) for k, v in o.items() if k != 'deferred_basis')
        if isinstance(o, list):
            return [clean(x) for x in o if not (isinstance(x, str) and x.startswith('completion gate:'))]
        return o
    try:
        doc = json.loads(text)
    except ValueError:
        return ''.join(ln for ln in text.splitlines(True)
                       if not ln.startswith('--- completion floor') and 'completion gate:' not in ln
                       and not ln.startswith(QF_NEW_LINES))
    if isinstance(doc, dict):
        for k in QF_JSON_KEYS:
            doc.pop(k, None)
    return json.dumps(clean(doc), indent=2, ensure_ascii=False) + '\n'


def findings_body(tool, rid, reported=0, gated=0):
    """The minimal report a real pass carries (ADR-070 amendment of 2026-12-02): a header, a scope, one heading per finding
    and the counts line that agrees with the step's --reported / --gated-reported."""
    # unique bytes per call: two ledgers can share one .uscha/reviews directory, and a byte-identical report is a copy
    out = '# fixture report %s %s (%s)\n\n' % (tool, rid, os.urandom(4).hex())
    out += ('Scope: the fixture diff, read end to end, with the callers of every changed function and the tests that '
            'cover them. Every finding below names its file:line and a reproduction, and the counts line agrees with '
            'what was logged.\n\n')
    for i in range(int(reported)):
        out += '## FX-%02d -- MEDIUM -- fixture finding %d\nEvidence: file:line and the command that reproduces it.\n\n' % (i + 1, i + 1)
    return out + 'reported: %d, gated (BLOCKER+CRITICAL+HIGH): %d\n' % (int(reported), int(gated))


def findings_file(d, tool, rid, reported=0, gated=0):
    """2.25.0 (ADR-070): the report a QA pass produced, written AFTER `review-start` under .uscha/reviews/ beside the
    ledger (d is the ledger's directory) -- what `log-step --findings` takes. Returns its path."""
    p = os.path.join(d, '.uscha', 'reviews', '%s-%s.md' % (tool, rid))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with io.open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(findings_body(tool, rid, reported, gated))
    return p


def read_ledger(d):
    with io.open(os.path.join(d, 'QA-LEDGER.json'), encoding='utf-8') as fh:
        return json.load(fh)


# --- the suite's own text, with its blocks put back (tools/extract-heredocs.py) -----------------
# The Python programs of smoke-engine.sh live in tests/blocks/*.py and the shell reads them with
# `< "$KIT/tests/blocks/<stem>.py"`. A few blocks scan the suite's SOURCE (AC-AU-01, AC-PJ-03..07,
# AC-PD-06/09, AC-UX-10..12): they must keep reading the text they always read, so they ask for
# the INFLATED suite -- every marker put back as `<<'PY'` + the block + `PY`, line for line.
_INFLATED = {}
_MARK = re.compile(r'< "\$KIT/tests/blocks/([A-Za-z0-9_]+)\.py"')


def inflated_suite(kit):
    """Path of a temp copy of smoke-engine.sh with every extracted block inlined again."""
    if kit in _INFLATED:
        return _INFLATED[kit]
    tests = os.path.join(kit, 'tests')
    with io.open(os.path.join(tests, 'smoke-engine.sh'), encoding='utf-8', newline='') as fh:
        text = fh.read()
    out = []
    for ln in text.split('\n'):
        m = _MARK.search(ln)
        if not m:
            out.append(ln)
            continue
        stem = m.group(1)
        delim = stem.split('__', 1)[1] if '__' in stem else 'PY'
        with io.open(os.path.join(tests, 'blocks', stem + '.py'), encoding='utf-8',
                     newline='') as bf:
            body = bf.read()
        out.append(ln[:m.start()] + "<<'%s'" % delim + ln[m.end():])
        out.extend(body[:-1].split('\n'))
        out.append(delim)
    d = tempfile.mkdtemp(prefix='uscha-suite-')
    atexit.register(shutil.rmtree, d, True)
    path = os.path.join(d, 'smoke-engine.sh')
    with io.open(path, 'w', encoding='utf-8', newline='') as fh:
        fh.write('\n'.join(out))
    _INFLATED[kit] = path
    return path
