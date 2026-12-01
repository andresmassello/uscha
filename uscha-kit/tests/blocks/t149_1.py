import io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
from _witness import witness
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
SUITE = __import__("_harness").inflated_suite(kit)
res = {}
why = {}
TMPS = []


def write(p, body):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)


eng = lambda d, *a: run_engine(ENG, d, *a)


def tmp(prefix):
    d = tempfile.mkdtemp(prefix=prefix)
    TMPS.append(d)
    return d


def init(d, cfg):
    write(os.path.join(d, "c.json"), json.dumps(cfg))
    eng(d, "init", "--config", "c.json", "--out", "L.json")


JAC = ('<?xml version="1.0" encoding="UTF-8"?>' + chr(10)
       + '<report name="%s"><counter type="LINE" missed="%s" covered="%s"/></report>' + chr(10))
MVN_CFG = {"version": "1.0.0", "project": "au-app",
           "defaults": {"acceptance_file": "ACCEPTANCE.md", "coverage_threshold": 60},
           "repos": [{"name": "app", "path": ".", "type": "maven"}],
           "integration": {"enabled": False}}
PY_CFG = {"version": "1.0.0", "project": "au-app",
          "defaults": {"acceptance_file": "ACCEPTANCE.md"},
          "repos": [{"name": "app", "path": ".", "type": "python"}],
          "integration": {"enabled": False}}
INT_CFG = {"version": "1.0.0", "project": "au-app",
           "defaults": {"acceptance_file": "ACCEPTANCE.md", "fast_path": {"enabled": True}},
           "repos": [{"name": "app", "path": ".", "type": "python"}],
           "integration": {"enabled": True}}


def jacoco(d, module, missed, covered):
    write(os.path.join(d, module, "target", "site", "jacoco", "jacoco.xml"),
          JAC % (module, missed, covered))


def measure():
    # --- AC-AU-01: a chk call inside a ( cd ... && ... ) subshell cannot raise the suite's FAIL
    # counter -- the increment lands on a COPY that dies with the subshell, so a red check was
    # reported and then discarded. No self-test is possible for a shell scoping bug (the runner
    # IS the thing under test), so the form is banned by a static scan of this very file: an
    # opening paren, cd, a directory, && and a chk call, all on ONE line. (The pattern is
    # deliberately not spelled out in prose here -- a comment that contained it would make this
    # very block match itself, which is how the first draft went red.)
    SUB_CHK = r"\(\s*cd\s+\S+\s*&&.*\bchk\b"
    lines = io.open(SUITE, encoding="utf-8").read().split(chr(10))
    hits = [str(n + 1) for n, ln in enumerate(lines) if re.search(SUB_CHK, ln)]
    res["AC-AU-01"] = not hits
    why["AC-AU-01"] = "chk inside a subshell at line(s) " + ",".join(hits)

    # --- AC-AU-02: the == T85 header must sit BEFORE the RESULT BASE line. That line is where
    # SMOKE_STATUS freezes the process exit code, and it also precedes the acceptance emitter,
    # so a block above it reaches BOTH readers of the verdict. Below it, T85 reached neither: it
    # sat past the emitter too. ($FAIL itself keeps moving after RESULT BASE -- the P0 roll-ups
    # increment it and the emitter does read those; only SMOKE_STATUS is frozen there.)
    i85 = next((n for n, ln in enumerate(lines)
                if ln.startswith("echo ") and "== T85 " in ln), None)
    ibase = next((n for n, ln in enumerate(lines)
                  if ln.startswith("echo ") and "RESULT BASE" in ln), None)
    res["AC-AU-02"] = bool(i85 is not None and ibase is not None and i85 < ibase)
    why["AC-AU-02"] = "T85 at line %s, RESULT BASE at line %s" % (
        i85 if i85 is None else i85 + 1, ibase if ibase is None else ibase + 1)

    # --- AC-AU-03: one corrupt module report must not be read as a measured (0, 0). Two valid
    # modules sum to a real percentage; truncate one -- a build killed mid-write -- and the WHOLE
    # reading is UNMEASURED, which means 0.0 and not the higher number the survivors produce.
    # Asserted on THREE surfaces on purpose: check-coverage's exit, the snapshot line that prints
    # and persists the pct beside the flag, and readiness -- which scores pct/threshold WITHOUT
    # consulting report_found, so a survivors' pct there would silently become score.
    d3 = tmp("uscha-au-cov-")
    jacoco(d3, "m1", 0, 100)
    jacoco(d3, "m2", 100, 0)
    init(d3, MVN_CFG)
    witness(ENG, d3, "L.json", "app")   # 2.10.0: coverage counts only when born of a test-run
    r3a = eng(d3, "check-coverage", "--ledger", "L.json", "--repo", "app")
    write(os.path.join(d3, "m2", "target", "site", "jacoco", "jacoco.xml"), "<report")
    r3b = eng(d3, "check-coverage", "--ledger", "L.json", "--repo", "app")
    r3s = eng(d3, "snapshot", "--ledger", "L.json", "--repo", "app")
    try:
        app3 = json.loads(eng(d3, "readiness", "--ledger", "L.json",
                              "--json").stdout)["by_repo"]["app"]
    except (ValueError, KeyError):
        app3 = {}
    facts3 = app3.get("facts") or {}
    dims3 = app3.get("dims") or {}
    res["AC-AU-03"] = bool(r3a.returncode == 1 and "50.0%" in r3a.stdout
                           and r3b.returncode != 0
                           and "UNMEASURED" in r3b.stdout
                           and "Traceback" not in r3b.stderr
                           and "coverage=0.0% (found=False)" in r3s.stdout
                           and facts3.get("coverage_pct") == 0.0
                           and facts3.get("coverage_unmeasured") is True
                           and dims3.get("coverage") == 0.0)
    why["AC-AU-03"] = "valid=(%s,%r) truncated=(%s,%r) snap=%r pct=%r dim=%r" % (
        r3a.returncode, r3a.stdout.strip()[-40:], r3b.returncode, r3b.stdout.strip()[-40:],
        r3s.stdout.strip()[:60], facts3.get("coverage_pct"), dims3.get("coverage"))

    # --- AC-AU-04: a well-formed report whose LINE counter is not a number is the same class of
    # absence -- named, never a traceback and never an invented percentage.
    d4 = tmp("uscha-au-cov-na-")
    jacoco(d4, "m1", "N/A", 10)
    init(d4, MVN_CFG)
    r4 = eng(d4, "check-coverage", "--ledger", "L.json", "--repo", "app")
    res["AC-AU-04"] = bool(r4.returncode != 0 and "Traceback" not in r4.stderr
                           and "UNMEASURED" in r4.stdout)
    why["AC-AU-04"] = "rc=%s out=%r err=%r" % (r4.returncode, r4.stdout.strip()[-60:],
                                               r4.stderr.strip()[-80:])

    # --- AC-AU-05: an EXPLICIT linter report the operator named and that is not there is a typo
    # or a build that never wrote it -- not a gate with no findings. It fails closed (exit 2)
    # naming the path, the same treatment an unparseable report already gets; a report that IS
    # there still ingests and exits 0.
    d5 = tmp("uscha-au-ingest-")
    write(os.path.join(d5, "reports", "ruff.json"), "[]" + chr(10))
    init(d5, PY_CFG)
    MISSING = os.path.join("reports", "ruff-typo.json")
    r5a = eng(d5, "ingest-gate", "--ledger", "L.json", "--repo", "app",
              "--iteration", "1", "--ruff", MISSING)
    r5b = eng(d5, "ingest-gate", "--ledger", "L.json", "--repo", "app",
              "--iteration", "1", "--ruff", os.path.join("reports", "ruff.json"))
    res["AC-AU-05"] = bool(r5a.returncode == 2 and "ruff-typo.json" in r5a.stderr
                           and r5b.returncode == 0)
    why["AC-AU-05"] = "missing=(%s,%r) present=%s" % (
        r5a.returncode, r5a.stderr.strip()[-80:], r5b.returncode)

    # --- AC-AU-06: `integration` is the SYNTHETIC scope with no config entry, which is exactly
    # what _scope_path exists for. fastpath-eval and cleanroom still went through _repo_cfg and
    # died with "no config entry for repo 'integration'" -- the third recurrence of a crash class
    # the helper was extracted to end.
    d6 = tmp("uscha-au-integration-")
    init(d6, INT_CFG)
    r6a = eng(d6, "fastpath-eval", "--ledger", "L.json", "--repo", "integration")
    r6b = eng(d6, "cleanroom", "--ledger", "L.json", "--repo", "integration",
              "--run", "echo hi")
    NOCFG = "no config entry"
    res["AC-AU-06"] = bool(NOCFG not in r6a.stderr and NOCFG not in r6b.stderr
                           and "Traceback" not in r6a.stderr
                           and "Traceback" not in r6b.stderr)
    why["AC-AU-06"] = "fastpath=%r cleanroom=%r" % (r6a.stderr.strip()[-70:],
                                                    r6b.stderr.strip()[-70:])


try:
    measure()
finally:
    # the four uscha-au-* temp trees go even if a case raised -- a crashed T-block must not
    # leave the box dirtier than it found it
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".au-cases.json", res, merge=True)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
