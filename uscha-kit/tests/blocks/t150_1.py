import io, os, pathlib, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, dogfood_verdict
res, why, TMPS = {}, {}, []
ENG, LED = "eng/qa_ledger.py", "QA-LEDGER.json"


def tmp(prefix):
    d = tempfile.mkdtemp(prefix=prefix)
    TMPS.append(d)
    return d


def sh(d, *a):
    return subprocess.run(list(a), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True)


def write(d, rel, body):
    p = os.path.join(d, rel.replace("/", os.sep))
    dd = os.path.dirname(p)
    if dd and not os.path.isdir(dd):
        os.makedirs(dd)
    with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)


def repo(prefix):
    d = tmp(prefix)
    for a in (["git", "init", "-q", "-b", "main"], ["git", "config", "user.email", "t@t"],
              ["git", "config", "user.name", "t"]):
        sh(d, *a)
    return d


def commit(d, msg):
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", msg)


def measure():
    # --- AC-DF-02: the two shapes that are GREEN. One commit carrying engine and ledger
    # together, and the X -> X+1 ritual where the engine commit is an ancestor of the ledger
    # commit. Neither consults a timestamp.
    d1 = repo("uscha-df-same-")
    write(d1, ENG, "v1" + chr(10)); write(d1, LED, "{}" + chr(10)); commit(d1, "both")
    d2 = repo("uscha-df-ritual-")
    write(d2, ENG, "v1" + chr(10)); write(d2, LED, "{}" + chr(10)); commit(d2, "base")
    write(d2, ENG, "v2" + chr(10)); commit(d2, "X: engine")
    write(d2, LED, chr(123) + '"n":1' + chr(125) + chr(10)); commit(d2, "X+1: ledger")
    v1, v2 = dogfood_verdict(d1, ENG, LED), dogfood_verdict(d2, ENG, LED)
    res["AC-DF-02"] = bool(v1 == "pass" and v2 == "pass")
    why["AC-DF-02"] = "same-commit=%r ritual=%r" % (v1, v2)

    # --- AC-DF-03: HEAD is the code commit X -- the ledger commit is an ANCESTOR of the engine
    # commit, so the evidence has not been recorded yet. That is UNMEASURED, not green and not
    # red: the honest report of a measurement that has not happened. The old rule manufactured a
    # green here with a pre-suite record.
    d3 = repo("uscha-df-headisx-")
    write(d3, ENG, "v1" + chr(10)); write(d3, LED, "{}" + chr(10)); commit(d3, "base")
    write(d3, LED, chr(123) + '"n":1' + chr(125) + chr(10)); commit(d3, "ledger")
    write(d3, ENG, "v2" + chr(10)); commit(d3, "X: engine, now HEAD")
    v3 = dogfood_verdict(d3, ENG, LED)
    res["AC-DF-03"] = bool(v3 == "skip")
    why["AC-DF-03"] = "head-is-X=%r" % (v3,)

    # --- AC-DF-04: the two absences of a good answer. Diverged history (the engine changed on
    # one branch, the ledger was recorded on another, both merged) is a measured FAIL -- the
    # ledger does not contain the engine change, which is exactly what the criterion exists to
    # catch and what a clock could not see. A tree with no git at all is None: UNMEASURED, never
    # a silent pass.
    d4 = repo("uscha-df-diverged-")
    write(d4, ENG, "v1" + chr(10)); write(d4, LED, "{}" + chr(10)); commit(d4, "base")
    sh(d4, "git", "checkout", "-q", "-b", "a")
    write(d4, ENG, "v2" + chr(10)); commit(d4, "engine on a")
    sh(d4, "git", "checkout", "-q", "main")
    sh(d4, "git", "checkout", "-q", "-b", "b")
    write(d4, LED, chr(123) + '"n":1' + chr(125) + chr(10)); commit(d4, "ledger on b")
    sh(d4, "git", "checkout", "-q", "a")
    sh(d4, "git", "merge", "-q", "--no-edit", "b")
    d5 = tmp("uscha-df-nogit-")
    write(d5, ENG, "v1" + chr(10)); write(d5, LED, "{}" + chr(10))
    v4, v5 = dogfood_verdict(d4, ENG, LED), dogfood_verdict(d5, ENG, LED)
    res["AC-DF-04"] = bool(v4 == "fail" and v5 is None)
    why["AC-DF-04"] = "diverged=%r no-git=%r" % (v4, v5)

    # --- AC-DF-05: the shallow guard, MEASURED. At depth 1 `git log -1 -- <path>` returns HEAD
    # for every path that exists, so engine and ledger always look like the same commit and the
    # criterion would read "pass" without measuring anything. The pair is what makes this sharp:
    # the SAME history read in full says "pass" by ancestry, and read at depth 1 must say "skip"
    # -- delete the guard and the shallow clone silently joins the greens.
    d6 = repo("uscha-df-deep-")
    write(d6, ENG, "v1" + chr(10)); write(d6, LED, "{}" + chr(10)); commit(d6, "base")
    write(d6, ENG, "v2" + chr(10)); commit(d6, "X: engine")
    write(d6, LED, chr(123) + '"n":1' + chr(125) + chr(10)); commit(d6, "X+1: ledger")
    d7 = tmp("uscha-df-shallow-")
    shutil.rmtree(d7)
    sh(os.path.dirname(d7), "git", "clone", "-q", "--depth", "1",
       pathlib.Path(d6).as_uri(), d7)
    deep, shallow = dogfood_verdict(d6, ENG, LED), dogfood_verdict(d7, ENG, LED)
    res["AC-DF-05"] = bool(deep == "pass" and shallow == "skip")
    why["AC-DF-05"] = "same history: full=%r depth-1=%r" % (deep, shallow)


try:
    measure()
finally:
    # the five uscha-df-* temp trees go even if a case raised
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".df-cases.json", res, merge=True)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
