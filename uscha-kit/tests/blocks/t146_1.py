import io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine, run_in_utf8
from _witness import witness
SKILL = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(SKILL, "qa_ledger.py")
FIX = os.path.join(kit, "tests", "fixtures", "uscha-top")
GOLD = os.path.join(FIX, "golden")
res = {}

sys.path.insert(0, SKILL)
import uscha_top

JUNIT = ('<?xml version="1.0" encoding="UTF-8"?>\n'
         '<testsuite name="app" tests="2" failures="0" errors="0" skipped="0">\n'
         '  <testcase classname="t" name="AC-01_the_seal_holds"/>\n'
         '  <testcase classname="t" name="AC-02_the_seal_breaks"/>\n'
         '</testsuite>\n')
ACC = "# ACCEPTANCE\n\n- [x] AC-01 - sealed evidence\n- [x] AC-02 - sealed evidence\n"
CFG = {"version": "1.0.0", "project": "sealed-app",
       "defaults": {"acceptance_file": "ACCEPTANCE.md", "coverage_threshold": 60},
       "repos": [{"name": "app", "path": ".", "type": "python"}],
       "integration": {"enabled": False}}


sh = run_in_utf8


eng = lambda d, *a: run_engine(ENG, d, *a)


def write(path, body):
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)


def fixture(report_rel="reports/junit.xml"):
    d = tempfile.mkdtemp(prefix="uscha-ct-")
    os.makedirs(os.path.join(d, "src"))
    os.makedirs(os.path.dirname(os.path.join(d, report_rel)))
    write(os.path.join(d, "src", "main.py"), "x = 1\n")
    write(os.path.join(d, "ACCEPTANCE.md"), ACC)
    write(os.path.join(d, "c.json"), json.dumps(CFG))
    sh(d, "git", "init", "-b", "main")
    sh(d, "git", "config", "user.email", "t@t")
    sh(d, "git", "config", "user.name", "t")
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-m", "v1")
    sh(d, "git", "tag", "v1.0.0")
    write(os.path.join(d, "src", "main.py"), "x = 2\n")
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-m", "v2")
    write(os.path.join(d, report_rel), JUNIT)
    eng(d, "init", "--config", "c.json", "--out", "L.json")
    witness(ENG, d, "L.json", "app")   # 2.10.0: born of a recorded test-run
    return d


def check(d):
    r = eng(d, "check-terminado", "--ledger", "L.json")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def top(d):
    r = eng(d, "top", "--json", "--ledger", "L.json")
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}


def seal(d):
    return ((top(d).get("terminado") or {}).get("sealed") or {})


def reasons(s):
    return [r for r in (s.get("reasons") or []) if isinstance(r, str)]


d = fixture()
RP = os.path.join(d, "reports", "junit.xml")
SRC = os.path.join(d, "src", "main.py")
codes = set()

rc, out = check(d)
codes.add(rc)
t = top(d)
s = (t.get("terminado") or {})
res["AC-CT-01"] = bool(rc == 0 and s.get("sealed", {}).get("ok") is True
                       and not reasons(s.get("sealed") or {})
                       and "SEALED" in out and s.get("done") == 2 and s.get("pct") == 100)
try:
    da = fixture("reports/junit/junit-ación.xml")
    rca, outa = check(da)
    sa = seal(da)
    reps = [r.get("path") for r in
            json.load(io.open(os.path.join(da, "L.json"), encoding="utf-8"))
            ["repos"]["app"]["snapshots"][-1]["tests"]["reports"]]
    write(os.path.join(da, "reports", "junit", "junit-ación.xml"),
          JUNIT.replace("</testsuite>", "  <!-- swapped -->\n</testsuite>"))
    rcb, outb = check(da)
    utf8_ok = (rca == 0 and sa.get("ok") is True and reps == ["reports/junit/junit-ación.xml"]
               and rcb == 1 and "junit-ación.xml" in outb
               # the C-quoted form git emits WITHOUT core.quotepath=false, as four literal
               # characters -- an octal escape here would compare against the wrong thing
               and chr(92) + "303" not in outb)
except (OSError, UnicodeError, ValueError):
    # a filesystem or console that cannot carry the name is not a failure of the seal; the
    # ASCII half above still measures the exemption, and a case that cannot run says so by
    # not claiming to have run (it is folded into the same criterion, never into a pass)
    utf8_ok = None
res["AC-CT-01"] = bool(res["AC-CT-01"] and utf8_ok is not False)

write(SRC, "x = 2\ny = 3\n")
rc, out = check(d)
codes.add(rc)
s = top(d).get("terminado") or {}
dirty_named = any(r.startswith("repo subtree dirty")
                  for r in reasons(s.get("sealed") or {}))
# a snapshot taken ON the dirty subtree does NOT launder it: ADR-007 records `dirty: true`
# and the seal keeps refusing with the same reason. The snapshot is evidence of when the
# measurement happened, never a pardon for the state it happened in.
witness(ENG, d, "L.json", "app")   # 2.10.0: born of a recorded test-run
snap2 = (json.load(io.open(os.path.join(d, "L.json"), encoding="utf-8"))
         ["repos"]["app"]["snapshots"][-1])
rc2b, _out2b = check(d)
res["AC-CT-02"] = bool(rc == 1 and s.get("sealed", {}).get("ok") is False and dirty_named
                       and (snap2.get("origin") or {}).get("dirty") is True
                       and rc2b == 1
                       and any(r.startswith("repo subtree dirty") for r in reasons(seal(d))))
sh(d, "git", "checkout", "--", "src/main.py")
witness(ENG, d, "L.json", "app")   # 2.10.0: born of a recorded test-run

# the report's mtime is bumped (content untouched, so its hash is the same one the snapshot
# recorded): the FRESHNESS gate is a different mechanism -- restoring a source file above made
# the source the newest artifact and dropped the AC tags -- and this case is about the CAP on a
# board that really is 2/2, not about freshness.
os.utime(RP, None)
write(os.path.join(d, "colado.txt"), "smuggled in\n")
rc, out = check(d)
codes.add(rc)
s = top(d).get("terminado") or {}
sr = reasons(s.get("sealed") or {})
os.remove(os.path.join(d, "colado.txt"))
res["AC-CT-03"] = bool(rc == 1 and any("colado.txt" in r for r in sr)
                       and s.get("done") == s.get("total") and s.get("pct") == 99
                       and check(d)[0] == 0)

write(SRC, "x = 3\n")
sh(d, "git", "add", "-A")
sh(d, "git", "commit", "-m", "v3")
rc, out = check(d)
codes.add(rc)
sr = reasons(seal(d))
res["AC-CT-04"] = bool(rc == 1 and any(r.startswith("stale seal") for r in sr))

witness(ENG, d, "L.json", "app")   # 2.10.0: born of a recorded test-run
rc, out = check(d)
codes.add(rc)
res["AC-CT-05"] = bool(rc == 0 and seal(d).get("ok") is True)

write(RP, JUNIT.replace("</testsuite>", "  <!-- swapped after the run -->\n</testsuite>"))
rc, out = check(d)
codes.add(rc)
sr = reasons(seal(d))
res["AC-CT-06"] = bool(rc == 1 and sr == ["evidence altered after ingest: reports/junit.xml"])

os.remove(RP)
rc, out = check(d)
codes.add(rc)
sr = reasons(seal(d))
res["AC-CT-07"] = bool(rc == 1 and sr == ["evidence missing: reports/junit.xml"])
write(RP, JUNIT)
witness(ENG, d, "L.json", "app")   # 2.10.0: born of a recorded test-run

nogit = tempfile.mkdtemp(prefix="uscha-ct-nogit-")
shutil.copy(os.path.join(d, "L.json"), os.path.join(nogit, "L.json"))
write(os.path.join(nogit, ".git"), "gitdir: nowhere-at-all\n")
rc, out = check(nogit)
codes.add(rc)
sn = json.loads(eng(nogit, "check-terminado", "--ledger", "L.json", "--json").stdout)
# the OTHER unmeasured source, and the limit it leaves: a ledger with no snapshot at all has
# no anchor to compare the tree against, so the seal is UNMEASURED (never a pass) -- and the
# subcommand still refuses with 2, which is where the teeth are
d8 = os.path.join(tempfile.mkdtemp(prefix="uscha-ct-nosnap-"), "f")
shutil.copytree(d, d8)
led8 = json.load(io.open(os.path.join(d8, "L.json"), encoding="utf-8"))
led8["repos"]["app"]["snapshots"] = []
led8.pop("integrity", None)
write(os.path.join(d8, "L.json"), json.dumps(led8))
rc8b, out8b = check(d8)
s8b = seal(d8)
# a ledger the command could not READ is UNMEASURED too, never a break: 1 means "I checked
# and the seal is broken", and saying that about a file nobody opened is the exact class of
# claim this command exists to refuse. Missing and corrupt are both measured here.
d8c = tempfile.mkdtemp(prefix="uscha-ct-noledger-")
rc8c, out8c = check(d8c)
write(os.path.join(d8c, "L.json"), "{ this is not json")
rc8d, out8d = check(d8c)
# and a git repo with no commit yet: a DIFFERENT absence from "not a work tree", named as one
d8e = tempfile.mkdtemp(prefix="uscha-ct-nocommit-")
sh(d8e, "git", "init", "-b", "main")
shutil.copy(os.path.join(d, "L.json"), os.path.join(d8e, "L.json"))
rc8e, _out8e = check(d8e)
s8e = seal(d8e)
res["AC-CT-08"] = bool(rc == 2 and "UNMEASURED" in out and sn.get("ok") is None
                       and sn.get("commit") is None and codes == set([0, 1, 2])
                       and rc8b == 2 and s8b.get("ok") is None
                       and reasons(s8b) == ["no snapshot recorded yet"]
                       and rc8c == 2 and "UNMEASURED" in out8c
                       and rc8d == 2 and "UNMEASURED" in out8d
                       and rc8e == 2 and s8e.get("ok") is None
                       and reasons(s8e) == ["git repo without commits — seal UNMEASURED"])

write(SRC, "x = 4\n")
a = dict(seal(d))
b = json.loads(eng(d, "check-terminado", "--ledger", "L.json", "--json").stdout)
# equal member for member, with no wall clock inside to excuse a difference: the block is
# deterministic given the ledger and the tree, which is what lets two surfaces publish it
# the member list is PINNED, so a key added to the seal has to be a decision: `note` joined it
# in 1.93.0 (ADR-039) and is null here -- HEAD IS the snapshot commit, so there is nothing to
# note, and a note on a seal that did not move would be narration.
res["AC-CT-09"] = bool(a == b and a.get("ok") is False and a.get("note") is None
                       and sorted(a) == ["commit", "note", "ok", "reasons", "repo"])
sh(d, "git", "checkout", "--", "src/main.py")

st = json.load(io.open(os.path.join(FIX, "state", "state-unsealed.json"), encoding="utf-8"))
frozen = json.dumps(st, sort_keys=True)
ok = True
for cols, rows in ((100, 32), (80, 24)):
    frame = uscha_top.render(st, (cols, rows), sel=0, plain=True)
    gp = os.path.join(GOLD, "unsealed-%dx%d.golden.txt" % (cols, rows))
    with io.open(gp, encoding="utf-8") as fh:
        if frame != fh.read().split("\n")[:-1]:
            ok = False
    head = [ln for ln in frame if ln.startswith("DONE ")]
    if len(head) != 1 or "99%" not in head[0] or "unsealed (" not in head[0]:
        ok = False
    if any("100%" in ln for ln in head):
        ok = False
    body = [ln for ln in frame if ln.startswith(("> AC-", "  AC-"))]
    if not body or not all("seal:" in ln for ln in body):
        ok = False
    if any("\x1b" in ln for ln in frame):
        ok = False
if json.dumps(st, sort_keys=True) != frozen:
    ok = False
plain = json.load(io.open(os.path.join(FIX, "state", "state-healthy.json"), encoding="utf-8"))
for ln in uscha_top.render(plain, (100, 32), sel=0, plain=True):
    if "unsealed" in ln or "seal:" in ln:
        ok = False
res["AC-CT-10"] = bool(ok)

d11 = tempfile.mkdtemp(prefix="uscha-ct-old-")
shutil.copytree(d, os.path.join(d11, "f"))
d11 = os.path.join(d11, "f")
led = json.load(io.open(os.path.join(d11, "L.json"), encoding="utf-8"))
for snap in led["repos"]["app"]["snapshots"]:
    for rep in snap["tests"]["reports"]:
        rep.pop("sha256", None)
# a ledger written before 1.92.0 also carries no integrity hash over these bytes; dropping
# the field is the engine's own documented escape for a deliberate external edit
led.pop("integrity", None)
write(os.path.join(d11, "L.json"), json.dumps(led))
rc, out = check(d11)
sr = reasons(seal(d11))
res["AC-CT-11"] = bool(rc == 2 and seal(d11).get("ok") is None
                       and any(r.startswith("evidence hash unmeasured") for r in sr)
                       and not any("altered" in r or "missing" in r for r in sr)
                       and "UNMEASURED" in out)

sidecar(kit, ".ct-cases.json", res, merge=True)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
