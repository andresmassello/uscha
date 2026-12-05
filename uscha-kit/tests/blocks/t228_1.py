import io, json, os, re, subprocess, sys, tempfile
kit = os.path.abspath(sys.argv[1])
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
NL = chr(10)
TMPS = []
res, why = {}, {}


def tmp():
    d = tempfile.mkdtemp(prefix="uscha-ex-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def jload(path):
    return json.loads(read(path))


ACC = NL.join([
    "# Fixture criteria", "",
    "## Billing - closes on green `AC-BL-nn`", "",
    "- [ ] AC-BL-01 - an invoice is totalled once.",
    "- [ ] AC-BL-02 - a refund reverses the total.",
    "- [x] AC-BL-03 - a credit note carries its own id.",
    "## Notifications (2.0)", "",
    "- [ ] AC-NT-01 - a mail goes out on payment.",
    "- [ ] AC-NT-02 - a failed mail is retried.",
    "## Audit trail", "",
    "- [ ] AC-AU-01 - every change is logged.",
    "- [ ] a criterion that carries no id at all.",
    ""])
JUNIT = NL.join([
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<testsuite name="fx" tests="6" timestamp="2026-01-02T03:04:05Z">',
    '  <testcase classname="fx" name="AC-BL-01_total"/>',
    '  <testcase classname="fx" name="AC-BL-02_refund_a"/>',
    '  <testcase classname="fx" name="AC-BL-02_refund_b"><failure message="no"/></testcase>',
    '  <testcase classname="fx" name="AC-NT-01_mail"><skipped message="n/a"/></testcase>',
    '  <testcase classname="fx" name="AC-AU-01_log"/>',
    '  <testcase classname="fx" name="AC-ZZ-09_orphan"/>',
    '</testsuite>', ""])
CFG = {"version": "1.0.0", "project": "backend-api",
       "defaults": {"acceptance_file": "ACCEPTANCE.md"},
       "repos": [{"name": "backend-api", "path": ".", "type": "python"}]}


def fixture(junit=True, cfg_extra=None, ledger=True, dirname=None):
    """A real temp git repo: ACCEPTANCE.md, a JUnit report, a config, an initialised ledger."""
    d = tmp()
    if dirname:
        d = os.path.join(d, dirname)
        os.makedirs(d)
    subprocess.run(["git", "init", "-q"], cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    write(os.path.join(d, "pyproject.toml"), "[project]" + NL + 'name = "backend-api"' + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), ACC)
    if junit:
        write(os.path.join(d, "reports", "junit", "acc.xml"), JUNIT)
    cfg = json.loads(json.dumps(CFG))
    cfg.update(cfg_extra or {})
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg) + NL)
    if ledger:
        r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
        assert r.returncode == 0, r.stdout + r.stderr
        led = jload(os.path.join(d, "QA-LEDGER.json"))
        led["measured"] = {"at": "2026-01-02T00:00:00+00:00", "score": 71.5, "band": "IN PROGRESS",
                           "acceptance_done": 3, "acceptance_total": 8,
                           "next": {"id": "AC-BL-1", "text": "an invoice is totalled once."},
                           "repos": {"backend-api": {"phase": "qa", "loops": 4, "stalled": False}}}
        led["test_runs"] = [
            {"id": "TR-1", "repo": "backend-api", "started_at": "2026-01-01T10:00:00+00:00",
             "ended_at": "2026-01-01T10:06:00+00:00", "status": "fail", "wall_ms": 360000},
            {"id": "TR-2", "repo": "backend-api", "started_at": "2026-01-02T10:00:00+00:00",
             "ended_at": "2026-01-02T10:03:00+00:00", "status": "pass", "wall_ms": 180000},
            {"id": "TR-3", "repo": "other", "started_at": "2026-01-02T11:00:00+00:00",
             "ended_at": "2026-01-02T11:01:00+00:00", "status": "pass", "wall_ms": 60000}]
        led["release_bumps"] = [{"id": "RB-1", "at": "2026-01-02T09:00:00+00:00", "version": "1.2.3"}]
        write(os.path.join(d, "QA-LEDGER.json"), json.dumps(led, indent=2) + NL)
    return d


def view(d, out, *extra):
    return run_engine(ENG, d, "exec-view", "--ledger", "QA-LEDGER.json", "--out", out, "--json", *extra)


def rows_of(out, name="exec-acceptance.json"):
    return jload(os.path.join(out, name))["rows"]


def snap(d):
    """Every file of the fixture, by bytes: the verb must leave all of them as they were."""
    s = {}
    for base, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if x not in (".git", ".uscha")]
        for f in files:
            p = os.path.join(base, f)
            with open(p, "rb") as fh:
                s[os.path.relpath(p, d)] = fh.read()
    return s


def case01():
    """every acceptance row carries one of the five statuses, read from the report, by the engine's id grammar"""
    d = fixture()
    out = os.path.join(tmp(), "o")
    r = view(d, out)
    if r.returncode != 0:
        return False, "exit %r: %s" % (r.returncode, (r.stdout + r.stderr)[-200:])
    got = {x["ac"]: x["status"] for x in rows_of(out)}
    want = {"AC-BL-1": "green", "AC-BL-2": "red", "AC-BL-3": "not-reported", "AC-NT-1": "unmeasured",
            "AC-NT-2": "not-reported", "AC-AU-1": "green", "AC-ZZ-9": "unlisted"}
    if got != want:
        return False, "rows %r != %r" % (got, want)
    summ = json.loads(r.stdout)
    c = summ.get("counts") or {}
    if c != {"green": 2, "red": 1, "unmeasured": 1, "not-reported": 2, "unlisted": 1}:
        return False, "counts %r" % (c,)
    if (summ.get("acceptance") or {}).get("without_id") != 1:
        return False, "the criterion with no id is not counted: %r" % (summ.get("acceptance"),)
    return True, "5 statuses, red vetoes green, skipped is unmeasured, the id-less line is counted"


def case02():
    """no grouping configured: one group; configured: first match by section keyword, other and unlisted are named"""
    d = fixture()
    out = os.path.join(tmp(), "o")
    view(d, out)
    caps = rows_of(out, "exec-capabilities.json")
    if [c["capability"] for c in caps] != ["all"] or {x["capability"] for x in rows_of(out)} != {"all"}:
        return False, "no config: groups %r" % ([c["capability"] for c in caps],)
    cfg = {"exec_view": {"capabilities": [
        {"id": "money", "title": "Money is right", "promise": "Totals add up.", "match": ["billing", "refund"]},
        {"id": "mail", "title": "People are told", "promise": "Events send a mail.", "match": ["notification"]}]}}
    d2 = fixture(cfg_extra=cfg)
    out2 = os.path.join(tmp(), "o")
    r = view(d2, out2)
    if r.returncode != 0:
        return False, "configured run exit %r: %s" % (r.returncode, (r.stdout + r.stderr)[-200:])
    got = {x["ac"]: x["capability"] for x in rows_of(out2)}
    want = {"AC-BL-1": "money", "AC-BL-2": "money", "AC-BL-3": "money", "AC-NT-1": "mail", "AC-NT-2": "mail",
            "AC-AU-1": "other", "AC-ZZ-9": "unlisted"}
    if got != want:
        return False, "grouping %r != %r" % (got, want)
    caps2 = [c["capability"] for c in rows_of(out2, "exec-capabilities.json")]
    if caps2 != ["money", "mail", "other", "unlisted"]:
        return False, "capability order %r" % (caps2,)
    first = rows_of(out2, "exec-capabilities.json")[0]
    if first.get("title") != "Money is right" or first.get("promise") != "Totals add up.":
        return False, "title/promise not carried: %r" % (first,)
    return True, "one group by default; the config groups by keyword, first match wins, other/unlisted named"


def case03():
    """a malformed exec_view block is refused with the key named, and nothing is written"""
    bad = {
        "not an object": ("x", "exec_view must be an object"),
        "unknown key": ({"capabilities": [], "zzz": 1}, "unknown key"),
        "capabilities not a list": ({"capabilities": {}}, "capabilities must be a list"),
        "entry not an object": ({"capabilities": ["a"]}, "must be an object"),
        "unknown entry key": ({"capabilities": [{"id": "a", "title": "A", "match": ["x"], "color": "red"}]}, "unknown key"),
        "id missing": ({"capabilities": [{"title": "A", "match": ["x"]}]}, ".id"),
        "id with a space": ({"capabilities": [{"id": "a b", "title": "A", "match": ["x"]}]}, ".id"),
        "reserved id": ({"capabilities": [{"id": "other", "title": "A", "match": ["x"]}]}, "reserved"),
        "duplicate id": ({"capabilities": [{"id": "a", "title": "A", "match": ["x"]},
                                           {"id": "a", "title": "B", "match": ["y"]}]}, "duplicate"),
        "title empty": ({"capabilities": [{"id": "a", "title": " ", "match": ["x"]}]}, ".title"),
        "match empty list": ({"capabilities": [{"id": "a", "title": "A", "match": []}]}, ".match"),
        "match blank word": ({"capabilities": [{"id": "a", "title": "A", "match": [""]}]}, ".match"),
        "promise not text": ({"capabilities": [{"id": "a", "title": "A", "match": ["x"], "promise": 3}]}, ".promise"),
    }
    p = []
    for name, (block, needle) in bad.items():
        d = fixture()
        cfg = jload(os.path.join(d, "uscha.config.json"))
        cfg["exec_view"] = block
        write(os.path.join(d, "uscha.config.json"), json.dumps(cfg) + NL)
        out = os.path.join(tmp(), "o")
        r = view(d, out)
        text = r.stdout + r.stderr
        if r.returncode == 0 or "exec_view" not in text or needle not in text:
            p.append("%s: exit %r, %r" % (name, r.returncode, text[-120:]))
        if os.path.exists(out) and os.listdir(out):
            p.append("%s: wrote files despite the refusal" % name)
    ok_cfg = {"exec_view": {"capabilities": [{"id": "a-1", "title": "A", "match": ["x"]}]}}
    d = fixture(cfg_extra=ok_cfg)
    r = view(d, os.path.join(tmp(), "o"))
    if r.returncode != 0:
        p.append("a minimal valid block (no promise) is refused: %r" % (r.stdout + r.stderr)[-120:])
    # init validates the same block: a reserved id is refused there too, naming exec_view
    d = fixture(ledger=False)
    cfg = jload(os.path.join(d, "uscha.config.json"))
    cfg["exec_view"] = {"capabilities": [{"id": "all", "title": "A", "match": ["x"]}]}
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg) + NL)
    ri = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    ti = ri.stdout + ri.stderr
    if ri.returncode == 0 or "exec_view" not in ti or os.path.exists(os.path.join(d, "QA-LEDGER.json")):
        p.append("init accepted a malformed exec_view block: exit %r, %r" % (ri.returncode, ti[-120:]))
    return not p, "; ".join(p[:3]) or "13 malformed blocks refused naming exec_view by the verb and init, writing nothing; a minimal one passes"


def case04():
    """the status and runs views read the ledger; a missing field is null, a missing ledger is UNMEASURED, never a number"""
    d = fixture(cfg_extra={"exec_view": {"capabilities": [{"id": "a", "title": "A", "match": ["x"]}]}})
    out = os.path.join(tmp(), "o")
    view(d, out)
    st = rows_of(out, "exec-status.json")
    if len(st) != 1:
        return False, "status rows %r" % (st,)
    s = st[0]
    want = {"phase": "qa", "loops": 4, "score": 71.5, "band": "IN PROGRESS", "acceptanceDone": 3,
            "acceptanceTotal": 8, "nextId": "AC-BL-1", "lastRunId": "TR-2", "lastRunStatus": "pass",
            "lastRunMinutes": 3.0, "lastRelease": "1.2.3"}
    bad = {k: (s.get(k), v) for k, v in want.items() if s.get(k) != v}
    if bad:
        return False, "status fields %r" % (bad,)
    runs = rows_of(out, "exec-runs.json")
    if [r["run"] for r in runs] != ["TR-1", "TR-2"]:
        return False, "runs of the repo %r" % ([r["run"] for r in runs],)
    # a ledger that lacks the measured block: null, never 0
    led = jload(os.path.join(d, "QA-LEDGER.json"))
    led.pop("measured")
    led["test_runs"] = []
    led["release_bumps"] = []
    write(os.path.join(d, "QA-LEDGER.json"), json.dumps(led) + NL)
    out2 = os.path.join(tmp(), "o")
    r2 = view(d, out2)
    s2 = rows_of(out2, "exec-status.json")[0]
    nulls = ["phase", "loops", "score", "band", "acceptanceDone", "acceptanceTotal", "nextId", "lastRunId",
             "lastRunMinutes", "lastRelease"]
    inv = {k: s2.get(k) for k in nulls if s2.get(k) is not None}
    if r2.returncode != 0 or inv:
        return False, "missing fields are not null: exit %r %r" % (r2.returncode, inv)
    # no ledger at all
    d3 = fixture(ledger=False)
    out3 = os.path.join(tmp(), "o")
    r3 = view(d3, out3)
    if r3.returncode != 0:
        return False, "no ledger: exit %r %s" % (r3.returncode, (r3.stdout + r3.stderr)[-160:])
    summ = json.loads(r3.stdout)
    lg = summ.get("ledger") or {}
    s3 = rows_of(out3, "exec-status.json")[0]
    if lg.get("status") != "UNMEASURED" or not lg.get("reason") or any(v is not None for v in s3.values()):
        return False, "no ledger is not UNMEASURED with a reason and nulls: %r %r" % (lg, s3)
    if rows_of(out3, "exec-runs.json") != []:
        return False, "runs invented without a ledger"
    return True, "fields read from the ledger; absent fields null; no ledger UNMEASURED with a reason"


def case05():
    """no report is UNMEASURED with a reason, never an empty pass; no acceptance file exits 2 and writes nothing"""
    d = fixture(junit=False)
    out = os.path.join(tmp(), "o")
    r = view(d, out)
    if r.returncode != 0:
        return False, "no report: exit %r %s" % (r.returncode, (r.stdout + r.stderr)[-160:])
    summ = json.loads(r.stdout)
    jr = summ.get("junit") or {}
    sts = {x["status"] for x in rows_of(out)}
    if jr.get("status") != "UNMEASURED" or not jr.get("reason") or sts != {"unmeasured"}:
        return False, "no report: junit %r, row statuses %r" % (jr, sts)
    d2 = fixture()
    os.remove(os.path.join(d2, "ACCEPTANCE.md"))
    out2 = os.path.join(tmp(), "o")
    r2 = view(d2, out2)
    if r2.returncode != 2 or (os.path.exists(out2) and os.listdir(out2)):
        return False, "no acceptance file: exit %r, out %r" % (r2.returncode, os.path.exists(out2))
    # --junit names a report that is not there: refused, not read as 'no failures'
    d3 = fixture()
    r3 = view(d3, os.path.join(tmp(), "o"), "--junit", "reports/junit/missing.xml")
    if r3.returncode == 0:
        return False, "a named missing report was accepted"
    # an unparseable report is refused by the engine's own JUnit reader
    write(os.path.join(d3, "reports", "junit", "bad.xml"), "<not xml")
    r4 = view(d3, os.path.join(tmp(), "o"), "--junit", "reports/junit/bad.xml")
    if r4.returncode == 0:
        return False, "an unparseable report was accepted"
    # a ledger directory whose name holds glob metacharacters still finds its report
    d4 = fixture(dirname="a[1]")
    out4 = os.path.join(tmp(), "o")
    r5 = view(d4, out4)
    sts4 = {x["ac"]: x["status"] for x in rows_of(out4)} if r5.returncode == 0 else {}
    if r5.returncode != 0 or sts4.get("AC-BL-2") != "red" or sts4.get("AC-AU-1") != "green":
        return False, "a ledger under a[1] does not find its report: exit %r %r" % (r5.returncode, sts4)
    return True, "no report -> every row unmeasured + reason; no ACCEPTANCE exit 2; missing/broken --junit refused; a[1] path still finds its report"


def case06():
    """read-only: no byte of the repo, its ledger or its config changes, whatever the options"""
    d = fixture(cfg_extra={"exec_view": {"capabilities": [{"id": "a", "title": "A", "match": ["bill"]}]}})
    before = snap(d)
    out = os.path.join(tmp(), "o")
    view(d, out)
    run_engine(ENG, d, "exec-view", "--ledger", "QA-LEDGER.json", "--out", out)
    view(d, out, "--repo", "backend-api", "--acceptance", "ACCEPTANCE.md", "--junit", "reports/junit/acc.xml")
    after = snap(d)
    if before != after:
        changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        return False, "the verb changed %r" % (changed[:4],)
    files = sorted(os.listdir(out))
    if files != ["exec-acceptance.json", "exec-capabilities.json", "exec-runs.json", "exec-status.json"]:
        return False, "files written %r" % (files,)
    # the text form prints a line and the same four files, no JSON
    r = run_engine(ENG, d, "exec-view", "--ledger", "QA-LEDGER.json", "--out", out)
    if r.returncode != 0 or r.stdout.lstrip().startswith("{"):
        return False, "the text form: exit %r %r" % (r.returncode, r.stdout[:80])
    return True, "four derived files in --out; every file of the repo byte-identical before and after"


def case07():
    """the verb is documented where the engine's verbs are, the ADR is written and indexed, the claims name only what runs"""
    ref = os.path.join(kit, "REFERENCE.md")
    adr_dir = os.path.join(root, "docs", "adr")
    if not os.path.isfile(ref) or not os.path.isdir(adr_dir):
        return None, "REFERENCE.md or docs/adr is not in this tree (an extracted kit): UNMEASURED"
    p = []
    body = read(ref)
    for needle in ("exec-view", "exec_view.capabilities"):
        if needle not in body:
            p.append("REFERENCE.md does not name " + needle)
    adrs = [f for f in os.listdir(adr_dir) if "executive" in f.lower() and f.endswith(".md")]
    if len(adrs) != 1:
        p.append("expected one executive-view ADR, found %r" % (adrs,))
    else:
        text = read(os.path.join(adr_dir, adrs[0]))
        if "model: not-needed" not in text or not re.search(r"\(origin: agent(, confirmed: \d{4}-\d{2}-\d{2})?\)", text):
            p.append("the ADR carries no model decision with an origin mark (origin: agent, optionally confirmed: YYYY-MM-DD)")
        if adrs[0] not in read(os.path.join(adr_dir, "INDEX.md")):
            p.append("the ADR is not in docs/adr/INDEX.md")
    return not p, "; ".join(p[:3]) or "REFERENCE names the verb and the key; the ADR carries its model decision and is indexed"


for ac, fn in (("AC-EX-01", case01), ("AC-EX-02", case02), ("AC-EX-03", case03), ("AC-EX-04", case04),
               ("AC-EX-05", case05), ("AC-EX-06", case06), ("AC-EX-07", case07)):
    try:
        v, w = fn()
    except Exception as exc:                     # a broken case is RED, never a silent pass
        v, w = False, "case raised %s: %s" % (type(exc).__name__, exc)
    res[ac], why[ac] = v, w
for _t in TMPS:
    st.rmtree_robust(_t)
sidecar(kit, ".exec-view-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T228_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
