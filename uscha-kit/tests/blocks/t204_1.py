import hashlib, io, json, os, shutil, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone
ACC_ON = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, qf_norm
root = os.path.dirname(kit)
SK = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(SK, "qa_ledger.py")
INST = os.path.join(kit, "install-uscha.py")
IMPL_REL = "uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py"
BASE_REFS = ("v2.21.0", "d9d6e72")
NL = chr(10)
# a fixture secret: built from pieces so no scanner of this repo trips on the source line
SECRET = "uscha-fixture-" + "secret-" + "0a1b2c3d4e5f6071"
TMPS, res, why = [], {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-sec-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8", USCHA_PROFILE="0")
for _k in ("CLAUDECODE", "USCHA_JOBS", "USCHA_LEDGER", "SEC_STUB_LOG", "SEC_STUB_SECRET"):
    ENV.pop(_k, None)

# The stand-in for a scanner: writes a prepared report to the path it is given and exits with the code it is told.
# It prints the secret on stdout AND stderr when SEC_STUB_SECRET is set, like a scanner that logs what it found.
STUB_SRC = NL.join([
    "import os, shutil, sys, time",
    "out, fixture, code = sys.argv[1], sys.argv[2], int(sys.argv[3])",
    "extra = sys.argv[4] if len(sys.argv) > 4 else ''",
    "log = os.environ.get('SEC_STUB_LOG')",
    "if log:",
    "    open(log, 'a').write(os.path.dirname(out) + chr(10))",
    "leak = os.environ.get('SEC_STUB_SECRET', '')",
    "print(leak)",
    "sys.stderr.write(leak + chr(10))",
    "if extra == 'sleep':",
    "    time.sleep(30)",
    "if fixture != '-':",
    "    shutil.copyfile(fixture, out)",
    "sys.exit(code)",
    ""])


def tmp(prefix):
    d = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    TMPS.append(d)
    return d


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline=NL) as fh:
        fh.write(text)


def sh(cwd, argv, env=None, timeout=300):
    p = subprocess.run(argv, cwd=cwd, env=env or ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def git(cwd, *a):
    return sh(cwd, ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false"]
              + list(a))


def head(cwd):
    return git(cwd, "rev-parse", "HEAD")[1].strip()


# ---- fixtures: the shapes of the scanners real reports -------------------------------------------------------
# gitleaks SARIF modeled on gitleaks testdata/expected/report/sarif_simple.sarif (gitleaks v8.30.1, read 2026-11-30):
# ruleId, message, locations[0].physicalLocation with artifactLocation.uri and a region carrying snippet.text = the
# plaintext secret, partialFingerprints with commit metadata, and NO level.
def gl_sarif(items):
    results = []
    for rule, path, line, secret, commit, extra in items:
        r = {"message": {"text": "%s has detected secret for file %s." % (rule, path)},
             "ruleId": rule,
             "locations": [{"physicalLocation": {
                 "artifactLocation": {"uri": path},
                 "region": {"startLine": line, "startColumn": 8, "endLine": line, "endColumn": 8 + len(secret),
                            "snippet": {"text": secret}}}}],
             "partialFingerprints": {"commitSha": commit, "email": "dev@example.com", "author": "dev",
                                     "date": "2026-11-01T00:00:00Z", "commitMessage": "add config"}}
        r.update(extra or {})
        results.append(r)
    return {"version": "2.1.0", "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
            "runs": [{"tool": {"driver": {"name": "gitleaks", "semanticVersion": "v8.30.1",
                                          "rules": [{"id": i[0], "name": i[0]} for i in items]}},
                      "results": results}]}


# osv-scanner --format json modeled on its documented results shape (osv-scanner v2.7.1, read 2026-11-30):
# results[].source, results[].packages[].package{name,version,ecosystem}, vulnerabilities[] as full OSV records
# (id, aliases, severity[] CVSS vectors, affected[].ranges[].events[].fixed), groups[].max_severity.
V3_CRIT = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"        # 9.8
V3_HIGH = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N"        # 7.5
V3_MED = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N"         # 5.3
V3_LOW = "CVSS:3.1/AV:L/AC:H/PR:L/UI:N/S:U/C:L/I:N/A:N"         # 2.5
V4_ONLY = "CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N"


def vuln(vid, name, eco="npm", vectors=(), fixed="__none__", ranges=True, db_sev=None, aliases=()):
    v = {"schema_version": "1.7.3", "id": vid, "modified": "2026-10-01T00:00:00Z",
         "published": "2026-09-01T00:00:00Z", "aliases": list(aliases), "summary": "synthetic " + vid,
         "details": "synthetic record for the smoke suite"}
    if vectors:
        v["severity"] = [{"type": t, "score": s} for t, s in vectors]
    aff = {"package": {"ecosystem": eco, "name": name}}
    if ranges:
        events = [{"introduced": "0"}]
        if fixed != "__none__":
            events.append({"fixed": fixed})
        aff["ranges"] = [{"type": "SEMVER", "events": events}]
    else:
        aff["versions"] = ["1.0.0", "1.0.1"]
    v["affected"] = [aff]
    if db_sev:
        v["database_specific"] = {"severity": db_sev}
    return v


def osv_doc(entries, lock):
    """entries: (name, version, vuln_dict, max_severity or None)"""
    pkgs = []
    for name, version, v, mx in entries:
        p = {"package": {"name": name, "version": version, "ecosystem": "npm"}, "vulnerabilities": [v]}
        if mx is not None:
            p["groups"] = [{"ids": [v["id"]] + list(v.get("aliases") or []), "aliases": list(v.get("aliases") or []),
                            "max_severity": mx}]
        pkgs.append(p)
    return {"results": [{"source": {"path": lock, "type": "lockfile"}, "packages": pkgs}],
            "experimental_config": {"licenses": {"summary": False, "allowlist": None}}}


class Proj(object):
    def __init__(self, security=None, defaults=None, inrepo=False):
        self.root = tmp("u204p")
        self.ctl = os.path.join(self.root, "ctl")
        self.svc = self.ctl if inrepo else os.path.join(self.root, "svc")
        self.tools = tmp("u204t")
        self.n = 0
        os.makedirs(self.ctl, exist_ok=True)
        os.makedirs(self.svc, exist_ok=True)
        write(os.path.join(self.svc, "app.txt"), "one" + NL)
        write(os.path.join(self.tools, "stub.py"), STUB_SRC)
        self.stub = os.path.join(self.tools, "stub.py")
        self.cfg = {"defaults": dict(defaults or {}),
                    "repos": [{"name": "svc", "path": "." if inrepo else "../svc", "type": "python"}]}
        if security is not None:
            self.cfg["security"] = security
        self.write_cfg()
        git(self.svc, "init", "-q", ".")
        git(self.svc, "add", ".")
        git(self.svc, "commit", "-q", "-m", "init")
        self.init = self.run("init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
        self.lock = os.path.join(self.svc, "package-lock.json")

    def write_cfg(self):
        write(os.path.join(self.ctl, "uscha.config.json"), json.dumps(self.cfg, indent=2))

    def set_security(self, block):
        self.cfg["security"] = block
        self.write_cfg()

    def run(self, *args, **kw):
        return sh(self.ctl, [sys.executable, ENG] + list(args), env=kw.get("env"))

    def jrun(self, *args):
        rc, out, err = self.run(*args)
        try:
            return rc, json.loads(out), err
        except ValueError:
            return rc, None, out + err

    def report(self, doc, code, extra=None):
        """a scanner command (argv list) that leaves doc (an object, a str written verbatim, or None for no
        report) at the path the engine hands it and exits with code"""
        self.n += 1
        fx = "-"
        if doc is not None:
            fx = os.path.join(self.tools, "fx%d.json" % self.n)
            write(fx, doc if isinstance(doc, str) else json.dumps(doc, indent=2))
        cmd = [sys.executable, self.stub, "{out}", fx, str(code)]
        return cmd + ([extra] if extra else [])

    def ledger(self):
        with io.open(os.path.join(self.ctl, "QA-LEDGER.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def exfile(self):
        with io.open(os.path.join(self.ctl, "SECURITY-EXCEPTIONS.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def exc(self, entries):
        """the exceptions file with these entries, keeping the salt and kdf the first scan wrote (S3, 2.22.0)"""
        doc = {}
        try:
            doc = self.exfile()
        except (OSError, ValueError):
            doc = {}
        keep = dict((k, v) for k, v in (doc.items() if isinstance(doc, dict) else []) if k in ("salt", "kdf"))
        keep["exceptions"] = entries
        write(os.path.join(self.ctl, "SECURITY-EXCEPTIONS.json"), json.dumps(keep, indent=2))


def fp_secret(p, rule, path, secret):
    """sha256(rule, path, scrypt(secret, salt = the project salt from the exceptions file)) -- 2.22.0 (S3)"""
    d = p.exfile()
    inner = hashlib.scrypt(secret.encode("utf-8"), salt=d["salt"].encode("utf-8"), n=2 ** 14, r=8, p=1, dklen=32).hex()
    return hashlib.sha256((rule + NL + path + NL + inner).encode("utf-8")).hexdigest()


def fp_osv(vid, path, name):
    return hashlib.sha256((vid + NL + path + NL + name).encode("utf-8")).hexdigest()


GL1 = ("generic-api-key", "config/app.env", 3, SECRET, "a" * 40, None)


# ---- AC-SEC-01 -----------------------------------------------------------------------------------------------
def case01():
    notes = []
    p = Proj()
    p.set_security({"mode": "advisory", "scanners": {"secrets": p.report(gl_sarif([GL1]), 1)}})
    rc, doc, err = p.jrun("security-scan", "--json")
    if doc is None:
        return False, "security-scan --json: no JSON (rc %s): %s" % (rc, err[:200])
    led = p.ledger()
    runs = led.get("security_scans") or []
    rec = runs[-1] if runs else {}
    sc = (rec.get("scanners") or [{}])[0]
    ok1 = (rc == 1 and rec.get("id") == "SS-1" and sc.get("status") == "ok" and sc.get("exit_code") == 1
           and len(rec.get("findings") or []) == 1 and head(p.svc) in json.dumps(rec.get("tree")))
    notes.append("scan rc=%s id=%s scanner=%s exit=%s findings=%s tree has HEAD=%s" % (
        rc, rec.get("id"), sc.get("status"), sc.get("exit_code"), len(rec.get("findings") or []),
        head(p.svc) in json.dumps(rec.get("tree"))))
    # a stale clean report left at a fixed path is NOT born of the run: the scanner writes nothing to its path
    write(os.path.join(p.ctl, "old-report.json"), json.dumps(gl_sarif([])))
    p2 = Proj()
    write(os.path.join(p2.ctl, "old-report.json"), json.dumps(gl_sarif([])))
    p2.set_security({"mode": "gate", "scanners": {"secrets": p2.report(None, 0)}})
    rc2, doc2, err2 = p2.jrun("security-scan", "--json")
    sc2 = ((doc2 or {}).get("scanners") or [{}])[0]
    ok2 = (rc2 == 2 and doc2 is not None and doc2.get("state") == "UNMEASURED" and sc2.get("status") == "unmeasured"
           and "report" in (sc2.get("reason") or ""))
    notes.append("no report born: rc=%s state=%s reason=%s" % (rc2, (doc2 or {}).get("state"), sc2.get("reason")))
    # the report path is the engine's own and it is gone afterwards (the report holds the plaintext secret)
    log = os.path.join(p.tools, "outdirs.log")
    env = dict(ENV, SEC_STUB_LOG=log)
    p.run("security-scan", env=env)
    dirs = [x for x in io.open(log, encoding="utf-8").read().split(NL) if x] if os.path.isfile(log) else []
    ok3 = bool(dirs) and not any(os.path.exists(d) for d in dirs)
    notes.append("engine-owned report dirs gone: %s" % ok3)
    # the declared block is validated like every other key: a live config that breaks it is refused, exit 2
    bad = ({"mode": "strict", "scanners": {"a": ["x", "{out}"]}}, {"scanners": {"a": ["x", "report.json"]}},
           {"scanners": "gitleaks"}, {"scanners": {"a": ["x", "{out}"]}, "timeout_s": 0},
           {"scanners": {"a": ["x", "{out}"]}, "bogus": 1}, {"scanners": {"a": ["x", "{out}"]}, "exceptions": ""})
    refused = 0
    for b in bad:
        p.set_security(b)
        r, o, e = p.run("readiness")
        if r == 2 and "security" in (o + e):
            refused += 1
    ok4 = refused == len(bad)
    notes.append("invalid security blocks refused: %d/%d" % (refused, len(bad)))
    # and init refuses it too
    p3 = tmp("u204i")
    write(os.path.join(p3, "uscha.config.json"), json.dumps({"defaults": {}, "repos": [], "security": bad[0]}))
    r, o, e = sh(p3, [sys.executable, ENG, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json"])
    ok5 = r != 0 and "security" in (o + e)
    notes.append("init refuses: rc=%s" % r)
    # the shell form (a string, {out} quoted by the engine) works like the argv form
    ps = Proj()
    py = "python" if shutil.which("python") else "python3"
    fxs = os.path.join(ps.tools, "fxs.json")
    write(fxs, json.dumps(gl_sarif([GL1])))
    ps.set_security({"mode": "advisory", "scanners": {"secrets": '%s "%s" {out} "%s" 1' % (py, ps.stub, fxs)}})
    rcs, ds, es = ps.jrun("security-scan", "--json")
    ok6 = rcs == 1 and ds is not None and len(ds.get("secrets") or []) == 1
    notes.append("string-form scanner: rc=%s secrets=%s" % (rcs, len((ds or {}).get("secrets") or [])))
    return ok1 and ok2 and ok3 and ok4 and ok5 and ok6, "; ".join(notes)


# ---- AC-SEC-02 -----------------------------------------------------------------------------------------------
def case02():
    notes, oks = [], []
    for mode in ("advisory", "gate"):
        p = Proj()
        p.set_security({"mode": mode, "scanners": {"secrets": p.report(gl_sarif([GL1]), 1)}})
        rc, doc, err = p.jrun("security-scan", "--json")
        rg, g, eg = p.jrun("pr-gate", "--cwd", p.ctl)
        sec = (g or {}).get("security") or {}
        okg = bool(g) and rg == 1 and g.get("ok") is False and sec.get("pr_blocks") is True and len(sec.get("secrets") or []) == 1
        rt, ot, et = p.run("check-terminado")
        rr, orr, er = p.run("readiness")
        if mode == "gate":
            okt = rt == 1 and "security" in ot.lower()
        else:
            okt = "security" not in ot.lower()      # advisory: check-terminado does not read the gate
        okr = "security" in orr.lower() and "BLOCKING" in orr
        oks.append(okg and okt and okr and rc == 1)
        notes.append("%s: scan rc=%s pr-gate rc=%s blocks=%s check-terminado rc=%s readiness line=%s" % (
            mode, rc, rg, sec.get("pr_blocks"), rt, okr))
    # a clean scan does not block PR in either mode
    p = Proj()
    p.set_security({"mode": "gate", "scanners": {"secrets": p.report(gl_sarif([]), 0)}})
    p.run("security-scan")
    rg, g, eg = p.jrun("pr-gate", "--cwd", p.ctl)
    sec = (g or {}).get("security") or {}
    oks.append(sec.get("pr_blocks") is False and sec.get("state") == "CLEAR")
    notes.append("clean: state=%s blocks=%s" % (sec.get("state"), sec.get("pr_blocks")))
    # INV-SECRET-02: a rescan whose scanner crashes does not erase the secret the last scan found
    q = Proj()
    q.set_security({"mode": "advisory", "scanners": {"secrets": q.report(gl_sarif([GL1]), 1)}})
    q.run("security-scan")
    q.set_security({"mode": "advisory", "scanners": {"secrets": q.report(gl_sarif([]), 3)}})
    rc, doc, err = q.jrun("security-scan", "--json")
    rg, g, eg = q.jrun("pr-gate", "--cwd", q.ctl)
    sec = (g or {}).get("security") or {}
    oks.append(rc == 1 and sec.get("pr_blocks") is True and len(sec.get("secrets") or []) == 1)
    q.set_security({"mode": "advisory", "scanners": {"secrets": q.report(gl_sarif([]), 0)}})
    q.run("security-scan")
    rg, g, eg = q.jrun("pr-gate", "--cwd", q.ctl)
    sec = (g or {}).get("security") or {}
    oks.append(sec.get("pr_blocks") is False and sec.get("state") == "CLEAR")
    notes.append("crashed rescan keeps the secret, a measured clean rescan clears it: %s" % oks[-2:])
    return all(oks), "; ".join(notes)


# ---- AC-SEC-03 / 04 -------------------------------------------------------------------------------------------
def osv_project(mode):
    p = Proj()
    lock = os.path.join(p.svc, "package-lock.json")
    entries = [
        ("pkg-crit", "1.0.0", vuln("GHSA-crit-0001", "pkg-crit", vectors=[("CVSS_V3", V3_CRIT)], fixed="1.2.6",
                                   aliases=["CVE-2026-0001"]), "9.8"),
        ("pkg-high", "1.0.0", vuln("GHSA-high-0002", "pkg-high", vectors=[("CVSS_V3", V3_HIGH)], fixed="2.0.1"), "7.5"),
        ("pkg-high-nofix", "1.0.0", vuln("GHSA-high-0003", "pkg-high-nofix", vectors=[("CVSS_V3", V3_HIGH)]), "7.5"),
        ("pkg-med", "1.0.0", vuln("GHSA-med-0004", "pkg-med", vectors=[("CVSS_V3", V3_MED)], fixed="3.1.0"), "5.3"),
        ("pkg-low", "1.0.0", vuln("GHSA-low-0005", "pkg-low", vectors=[("CVSS_V3", V3_LOW)], fixed="4.0.0"), "2.5"),
        # no group: the severity is computed from the CVSS v3 vector (9.8 = critical)
        ("pkg-vec", "1.0.0", vuln("GHSA-vec-0006", "pkg-vec", vectors=[("CVSS_V3", V3_CRIT)], fixed="5.0.0"), None),
        # CVSS v4 only and no group: the database severity label is the only source
        ("pkg-v4", "1.0.0", vuln("GHSA-v4-0007", "pkg-v4", vectors=[("CVSS_V4", V4_ONLY)], fixed="6.0.0",
                                 db_sev="HIGH"), None),
    ]
    p.set_security({"mode": mode, "scanners": {"dependencies": p.report(osv_doc(entries, lock), 1)}})
    return p


def ids(items):
    return sorted(i.get("rule") or i.get("id") or "?" for i in items or [])


def case03():
    notes, oks = [], []
    BLOCK = ["GHSA-crit-0001", "GHSA-high-0002", "GHSA-v4-0007", "GHSA-vec-0006"]
    ADV = ["GHSA-high-0003", "GHSA-low-0005", "GHSA-med-0004"]
    pg = osv_project("gate")
    rc, doc, err = pg.jrun("security-scan", "--json")
    if doc is None:
        return False, "gate: no JSON (rc %s): %s" % (rc, err[:200])
    b, a = ids(doc.get("blocking")), ids(doc.get("advisory"))
    rg, g, eg = pg.jrun("pr-gate", "--cwd", pg.ctl)
    oks.append(rc == 1 and b == BLOCK and a == ADV and doc.get("state") == "BLOCKING"
               and ((g or {}).get("security") or {}).get("pr_blocks") is True)
    notes.append("gate: rc=%s blocking=%s advisory=%s" % (rc, b, a))
    pa = osv_project("advisory")
    rc, doc, err = pa.jrun("security-scan", "--json")
    rg, g, eg = pa.jrun("pr-gate", "--cwd", pa.ctl)
    b, a = ids((doc or {}).get("blocking")), ids((doc or {}).get("advisory"))
    oks.append(rc == 0 and b == [] and a == sorted(BLOCK + ADV)
               and ((g or {}).get("security") or {}).get("pr_blocks") is False)
    notes.append("advisory: rc=%s blocking=%s advisory=%d" % (rc, b, len(a)))
    # in gate mode, only what advises: no block
    p = Proj()
    lock = os.path.join(p.svc, "package-lock.json")
    entries = [("pkg-high-nofix", "1.0.0", vuln("GHSA-high-0003", "pkg-high-nofix", vectors=[("CVSS_V3", V3_HIGH)]), "7.5"),
               ("pkg-med", "1.0.0", vuln("GHSA-med-0004", "pkg-med", vectors=[("CVSS_V3", V3_MED)], fixed="3.1.0"), "5.3")]
    p.set_security({"mode": "gate", "scanners": {"dependencies": p.report(osv_doc(entries, lock), 1)}})
    rc, doc, err = p.jrun("security-scan", "--json")
    rg, g, eg = p.jrun("pr-gate", "--cwd", p.ctl)
    oks.append(rc == 0 and (doc or {}).get("state") == "ADVISORY"
               and ((g or {}).get("security") or {}).get("pr_blocks") is False)
    notes.append("gate, nothing fixable-and-severe: rc=%s state=%s" % (rc, (doc or {}).get("state")))
    return all(oks), "; ".join(notes)


def case04():
    notes, oks = [], []
    for mode in ("gate", "advisory"):
        p = Proj()
        lock = os.path.join(p.svc, "package-lock.json")
        entries = [
            ("pkg-nosev", "1.0.0", vuln("GHSA-nosev-0001", "pkg-nosev", fixed="1.0.1"), None),
            ("pkg-nofixinfo", "1.0.0", vuln("GHSA-nofix-0002", "pkg-nofixinfo", vectors=[("CVSS_V3", V3_HIGH)],
                                            ranges=False), "7.5"),
        ]
        p.set_security({"mode": mode, "scanners": {"dependencies": p.report(osv_doc(entries, lock), 1)}})
        rc, doc, err = p.jrun("security-scan", "--json")
        rg, g, eg = p.jrun("pr-gate", "--cwd", p.ctl)
        if doc is None:
            return False, "%s: no JSON (rc %s): %s" % (mode, rc, err[:200])
        un = {(u.get("rule") or u.get("id") or "?"): (u.get("reason") or "") for u in doc.get("unmeasured") or []}
        sev_ok = "severity" in un.get("GHSA-nosev-0001", "")
        fix_ok = "fix" in un.get("GHSA-nofix-0002", "")
        never = not doc.get("blocking") and not doc.get("advisory")
        blocks = ((g or {}).get("security") or {}).get("pr_blocks")
        oks.append(sev_ok and fix_ok and never and doc.get("state") == "UNMEASURED" and rc == 2
                   and blocks is (mode == "gate"))
        notes.append("%s: state=%s rc=%s unmeasured=%s counted-as-neither=%s pr_blocks=%s" % (
            mode, doc.get("state"), rc, sorted(un), never, blocks))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-05 ------------------------------------------------------------------------------------------------
def case05():
    p = Proj()
    lock = os.path.join(p.svc, "package-lock.json")
    clean_sarif = gl_sarif([])
    clean_osv = osv_doc([], lock)
    scanners = {
        "missing": ["uscha-no-such-scanner-binary", "{out}"],
        "slow": p.report(clean_sarif, 0, "sleep"),
        "crash": p.report(clean_sarif, 3),
        "badsarif": p.report("{ this is not json", 1),
        "badosv": p.report({"unrelated": 1}, 1),
        "nopkgs": p.report(clean_osv, 128),
        "fine": p.report(clean_sarif, 0),
    }
    p.set_security({"mode": "gate", "timeout_s": 2, "scanners": scanners})
    rc, doc, err = p.jrun("security-scan", "--json")
    if doc is None:
        return False, "no JSON (rc %s): %s" % (rc, err[:300])
    by = dict((s.get("name"), s) for s in doc.get("scanners") or [])
    want = {"missing": ("not installed", "cannot start", "not on PATH", "no report"),
            "slow": ("timed out",), "crash": ("exit 3",), "badsarif": ("invalid",), "badosv": ("invalid",),
            "nopkgs": ("128",)}
    bad = []
    for n, subs in want.items():
        s = by.get(n) or {}
        if s.get("status") != "unmeasured" or not any(x in (s.get("reason") or "") for x in subs):
            bad.append("%s=%s/%s" % (n, s.get("status"), s.get("reason")))
    fine_ok = (by.get("fine") or {}).get("status") == "ok"
    rg, g, eg = p.jrun("pr-gate", "--cwd", p.ctl)
    blocks = ((g or {}).get("security") or {}).get("pr_blocks")
    ok = (not bad and fine_ok and rc == 2 and doc.get("state") == "UNMEASURED" and blocks is True)
    return ok, "rc=%s state=%s fine=%s pr_blocks=%s unexpected: %s" % (rc, doc.get("state"), fine_ok, blocks, bad)


# ---- AC-SEC-06 ------------------------------------------------------------------------------------------------
def case06():
    notes, oks = [], []
    p = Proj()
    p.set_security({"mode": "gate", "scanners": {"secrets": p.report(gl_sarif([]), 0)}})
    rc, doc, err = p.jrun("security-scan", "--json")
    r, j, e = p.jrun("readiness", "--json")
    sec = (j or {}).get("security") or {}
    oks.append(rc == 0 and sec.get("state") == "CLEAR")
    notes.append("fresh: scan rc=%s state=%s" % (rc, sec.get("state")))

    def state():
        r, j, e = p.jrun("readiness", "--json")
        rg, g, eg = p.jrun("pr-gate", "--cwd", p.ctl)
        return (j or {}).get("security") or {}, ((g or {}).get("security") or {})

    extra = os.path.join(p.svc, "added.txt")
    write(extra, "x" + NL)
    s, g = state()
    oks.append(s.get("state") == "UNMEASURED" and bool(s.get("stale")) and g.get("pr_blocks") is True)
    notes.append("untracked file: state=%s stale=%s pr_blocks=%s" % (s.get("state"), s.get("stale"), g.get("pr_blocks")))
    os.remove(extra)
    s, g = state()
    oks.append(s.get("state") == "CLEAR" and g.get("pr_blocks") is False)
    notes.append("restored: state=%s" % s.get("state"))
    # a tracked file edited
    write(os.path.join(p.svc, "app.txt"), "two" + NL)
    s, g = state()
    oks.append(s.get("state") == "UNMEASURED")
    notes.append("edited tracked file: state=%s" % s.get("state"))
    write(os.path.join(p.svc, "app.txt"), "one" + NL)
    # a lockfile committed after the scan
    write(p.lock, '{"lockfileVersion": 3}' + NL)
    git(p.svc, "add", "package-lock.json")
    git(p.svc, "commit", "-q", "-m", "lock")
    s, g = state()
    oks.append(s.get("state") == "UNMEASURED" and "package-lock.json" in (s.get("stale") or ""))
    notes.append("lockfile committed: %s" % s.get("stale"))
    p.run("security-scan")
    s, g = state()
    oks.append(s.get("state") == "CLEAR")
    write(p.lock, '{"lockfileVersion": 3, "x": 1}' + NL)
    s, g = state()
    oks.append(s.get("state") == "UNMEASURED" and "package-lock.json" in (s.get("stale") or ""))
    notes.append("lockfile edited: %s" % s.get("stale"))
    # the ledger itself and the exceptions file are not the tree the scan measured
    write(p.lock, '{"lockfileVersion": 3}' + NL)
    p.exc([])
    s, g = state()
    oks.append(s.get("state") == "CLEAR")
    # the ledger lives IN the repo (profiler on): committing it, and writing the exceptions file, are not the tree
    # the scan measured; committing a code file is
    r = Proj(inrepo=True)
    r.set_security({"mode": "gate", "scanners": {"secrets": r.report(gl_sarif([]), 0)}})
    git(r.ctl, "add", "uscha.config.json", "app.txt")
    git(r.ctl, "commit", "-q", "-m", "declare the scanner")
    env = dict(ENV)
    env.pop("USCHA_PROFILE", None)
    sh(r.ctl, [sys.executable, ENG, "security-scan"], env=env)

    def rstate():
        rr, j, e = r.jrun("readiness", "--json")
        return ((j or {}).get("security") or {})
    s0 = rstate()
    git(r.ctl, "add", "-A")
    git(r.ctl, "commit", "-q", "-m", "commit the config and the ledger")
    r.exc([])
    s1 = rstate()
    write(os.path.join(r.ctl, "code.py"), "x = 1" + NL)
    git(r.ctl, "add", "-A")
    git(r.ctl, "commit", "-q", "-m", "a code file")
    s2 = rstate()
    oks.append(s0.get("state") == "CLEAR" and s1.get("state") == "CLEAR" and s2.get("state") == "UNMEASURED")
    notes.append("ledger in the repo: before commit %s, ledger+config committed %s, code committed %s" % (
        s0.get("state"), s1.get("state"), s2.get("state")))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-07 ------------------------------------------------------------------------------------------------
def case07():
    notes, oks = [], []
    items = [GL1,
             ("generic-api-key", "config/other.env", 9, "second-" + SECRET, "b" * 40,
              {"suppressions": [{"kind": "inSource", "justification": "accepted in the report"}]}),
             ("generic-api-key", "config/third.env", 4, "third-" + SECRET, "c" * 40,
              {"locations": [{"physicalLocation": {
                  "artifactLocation": {"uri": "config/third.env"},
                  "region": {"startLine": 4, "snippet": {"text": "third-" + SECRET}},
                  "contextRegion": {"startLine": 4, "snippet": {"text": "key = x  # gitleaks:allow"}}}}]})]
    p = Proj()
    p.set_security({"mode": "gate", "scanners": {"secrets": p.report(gl_sarif(items), 1)}})
    rc, doc, err = p.jrun("security-scan", "--json")
    if doc is None:
        return False, "no JSON (rc %s): %s" % (rc, err[:200])
    fp1 = fp_secret(p, GL1[0], GL1[1], GL1[3])

    def sec():
        r, j, e = p.jrun("pr-gate", "--cwd", p.ctl)
        return (j or {}).get("security") or {}

    s = sec()
    # native suppressions and gitleaks:allow do not count: all three findings still block
    oks.append(len(s.get("secrets") or []) == 3 and s.get("pr_blocks") is True)
    notes.append("native suppression / allow comment: %d blocking" % len(s.get("secrets") or []))
    good = {"fingerprint": fp1, "reason": "test key rotated, fixture only", "accepted_by": "owner", "expires": "2099-12-31", "origin": "human", "accepted_on": ACC_ON}
    p.exc([good])
    s = sec()
    oks.append(len(s.get("secrets") or []) == 2 and fp1 in (s.get("excepted") or []) and s.get("pr_blocks") is True)
    notes.append("valid entry covers only its fingerprint: %d left" % len(s.get("secrets") or []))
    # all three covered -> no block
    fps = [fp_secret(p, i[0], i[1], i[3]) for i in items]
    p.exc([dict(good, fingerprint=f) for f in fps])
    s = sec()
    oks.append(s.get("pr_blocks") is False and len(s.get("excepted") or []) == 3)
    notes.append("three valid entries: blocks=%s" % s.get("pr_blocks"))
    only = [items[0]]
    q = Proj()
    q.set_security({"mode": "gate", "scanners": {"secrets": q.report(gl_sarif(only), 1)}})
    q.run("security-scan")
    good = dict(good, fingerprint=fp_secret(q, GL1[0], GL1[1], GL1[3]))      # q has its own salt (2.22.0, S3)

    def qsec():
        r, j, e = q.jrun("pr-gate", "--cwd", q.ctl)
        return (j or {}).get("security") or {}
    # expired -> blocks again
    q.exc([dict(good, expires="2020-01-01")])
    s = qsec()
    oks.append(s.get("pr_blocks") is True and good["fingerprint"] in ((s.get("exceptions") or {}).get("expired") or []))
    notes.append("expired: blocks=%s expired=%s" % (s.get("pr_blocks"), (s.get("exceptions") or {}).get("expired")))
    # agent origin without a human confirmation does not count, with one it does
    q.exc([dict(good, origin="agent")])
    s = qsec()
    ign = (s.get("exceptions") or {}).get("ignored") or []
    oks.append(s.get("pr_blocks") is True and any("agent" in (i.get("reason") or "") for i in ign))
    notes.append("agent unconfirmed: blocks=%s ignored=%s" % (s.get("pr_blocks"), [i.get("reason") for i in ign]))
    q.exc([dict(good, origin="agent", confirmed="2026-11-30")])
    s = qsec()
    oks.append(s.get("pr_blocks") is False)
    notes.append("agent confirmed: blocks=%s" % s.get("pr_blocks"))
    # an entry without an expiry, or without a reason or an author, is no exception
    bad_entries = [{k: v for k, v in good.items() if k != "expires"}, {k: v for k, v in good.items() if k != "reason"},
                   {k: v for k, v in good.items() if k != "accepted_by"}, dict(good, expires="someday")]
    allbad = True
    for be in bad_entries:
        q.exc([be])
        s = qsec()
        allbad = allbad and s.get("pr_blocks") is True and bool((s.get("exceptions") or {}).get("ignored"))
    oks.append(allbad)
    notes.append("incomplete entries all ignored: %s" % allbad)
    # an unreadable exceptions file is no exception either
    write(os.path.join(q.ctl, "SECURITY-EXCEPTIONS.json"), "{ not json")
    s = qsec()
    oks.append(s.get("pr_blocks") is True)
    # a vulnerability exception works the same way
    pv = osv_project("gate")
    pv.run("security-scan")
    r, j, e = pv.jrun("pr-gate", "--cwd", pv.ctl)
    vs = ((j or {}).get("security") or {})
    crit = [b for b in vs.get("blocking") or [] if b.get("rule") == "GHSA-crit-0001"]
    if crit:
        pv.exc([dict(good, fingerprint=crit[0]["fingerprint"])])
        r, j, e = pv.jrun("pr-gate", "--cwd", pv.ctl)
        vs2 = ((j or {}).get("security") or {})
        oks.append("GHSA-crit-0001" not in ids(vs2.get("blocking")) and len(vs2.get("blocking") or []) == 3)
    else:
        oks.append(False)
    notes.append("vulnerability exception: %s" % bool(crit))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-08 ------------------------------------------------------------------------------------------------
def case08():
    p = Proj()
    lock = os.path.join(p.svc, "package-lock.json")
    leaky = '{"runs": [{"results": [{"locations": [{"physicalLocation": {"region": {"snippet": {"text": "' + SECRET + '"'
    p.set_security({"mode": "gate", "timeout_s": 5, "scanners": {
        "secrets": p.report(gl_sarif([GL1]), 1),
        "broken": p.report(leaky, 1),
        "deps": p.report(osv_doc([], lock), 0),
        "gone": ["uscha-no-such-scanner-binary", "{out}"]}})
    log = os.path.join(p.tools, "outdirs.log")
    env = dict(ENV, SEC_STUB_LOG=log, SEC_STUB_SECRET=SECRET)
    runs = (["security-scan"], ["security-scan", "--json"], ["readiness"], ["readiness", "--json"],
            ["readiness", "--verbose"], ["pr-gate", "--cwd", p.ctl], ["check-terminado"], ["check-terminado", "--json"],
            ["doctor"], ["doctor", "--json"], ["qa-tools-check", "--repo", "svc"])
    seen = []
    for argv in runs:
        r, o, e = p.run(*argv, env=env)
        seen.append((argv, o, e))
    p.exc([{"fingerprint": fp_secret(p, GL1[0], GL1[1], GL1[3]), "reason": "r", "accepted_by": "o", "expires": "2099-01-01", "origin": "human", "accepted_on": ACC_ON}])
    for argv in (["readiness"], ["pr-gate", "--cwd", p.ctl]):
        r, o, e = p.run(*argv, env=env)
        seen.append((argv, o, e))
    needle = SECRET.encode("utf-8")
    hits = []
    for argv, o, e in seen:
        if SECRET in o or SECRET in e:
            hits.append("stdout/stderr of " + " ".join(argv))
    for base in (p.ctl, p.svc):
        for dp, dns, fns in os.walk(base):
            if ".git" in dns:
                dns.remove(".git")
            for fn in fns:
                fp = os.path.join(dp, fn)
                try:
                    with io.open(fp, "rb") as fh:
                        if needle in fh.read():
                            hits.append(os.path.relpath(fp, p.root))
                except OSError:
                    pass
    dirs = [x for x in io.open(log, encoding="utf-8").read().split(NL) if x] if os.path.isfile(log) else []
    leftover = [d for d in dirs if os.path.exists(d)]
    scanned = p.ledger().get("security_scans") or []
    ran = bool(scanned) and any(f for f in scanned[-1].get("findings") or [])
    ok = not hits and not leftover and bool(dirs) and ran
    return ok, "secret bytes found in: %s; engine-owned dirs left: %d of %d; findings recorded: %s" % (
        hits or "nowhere", len(leftover), len(dirs), ran)


# ---- AC-SEC-09 ------------------------------------------------------------------------------------------------
def case09():
    notes, oks = [], []
    p = Proj()
    p.set_security({"mode": "gate", "scanners": {"secrets": p.report(gl_sarif([GL1]), 1)}})
    r1, d1, e1 = p.jrun("security-scan", "--json")
    r2, d2, e2 = p.jrun("security-scan", "--json")
    f1 = ((d1 or {}).get("secrets") or [{}])[0].get("fingerprint")
    f2 = ((d2 or {}).get("secrets") or [{}])[0].get("fingerprint")
    want = fp_secret(p, GL1[0], GL1[1], GL1[3])
    oks.append(f1 == f2 == want)
    notes.append("gitleaks fingerprint stable and = sha256(rule, path, scrypt(secret, project salt)): %s" % (f1 == f2 == want))
    other = ("generic-api-key", "config/app.env", 3, SECRET + "x", "a" * 40, None)
    p.set_security({"mode": "gate", "scanners": {"secrets": p.report(gl_sarif([other]), 1)}})
    r3, d3, e3 = p.jrun("security-scan", "--json")
    f3 = ((d3 or {}).get("secrets") or [{}])[0].get("fingerprint")
    oks.append(bool(f3) and f3 != f1)
    # the fingerprint carries no part of the secret
    oks.append(SECRET not in json.dumps(d1) and SECRET not in json.dumps(p.ledger()))
    # osv: sha256 of the vulnerability id, the lockfile path and the package; an absolute path inside a repo is
    # taken relative to it, a relative path stays as given
    q = Proj()
    lock_abs = os.path.join(q.svc, "package-lock.json")
    v = vuln("GHSA-fp-0001", "pkg-fp", vectors=[("CVSS_V3", V3_CRIT)], fixed="9.9.9")
    q.set_security({"mode": "gate", "scanners": {
        "abs": q.report(osv_doc([("pkg-fp", "1.0.0", v, "9.8")], lock_abs), 1),
        "rel": q.report(osv_doc([("pkg-fp", "1.0.0", v, "9.8")], "sub/yarn.lock"), 1)}})
    r4, d4, e4 = q.jrun("security-scan", "--json")
    got = sorted(b.get("fingerprint") for b in (d4 or {}).get("blocking") or [])
    exp = sorted([fp_osv("GHSA-fp-0001", "package-lock.json", "pkg-fp"), fp_osv("GHSA-fp-0001", "sub/yarn.lock", "pkg-fp")])
    oks.append(got == exp)
    notes.append("osv fingerprints as pinned: %s" % (got == exp))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-10 ------------------------------------------------------------------------------------------------
def base_engine():
    for ref in BASE_REFS:
        r = subprocess.run(["git", "-C", root, "show", ref + ":" + IMPL_REL], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE)
        if r.returncode == 0 and r.stdout:
            d = tmp("u204o")
            shutil.copytree(os.path.dirname(SK), os.path.join(d, "skills"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            dest = os.path.join(d, "skills", "uscha-devloop")
            with io.open(os.path.join(dest, "_qa_ledger_impl.py"), "wb") as fh:
                fh.write(r.stdout)
            return os.path.join(dest, "qa_ledger.py")
    return None


def case10():
    old = base_engine()
    if old is None:
        return None, "git or the 2.21.0 engine unavailable: UNMEASURED"
    p = Proj()
    notes, oks = [], []
    lines_new_total = 0
    for argv in (["readiness"], ["readiness", "--verbose"], ["readiness", "--json"], ["pr-gate", "--cwd", p.ctl],
                 ["check-terminado"]):
        rn, on, en = p.run(*argv)
        ro, oo, eo = sh(p.ctl, [sys.executable, old] + argv)
        if argv[-1] == "--json" or argv[0] in ("pr-gate",):
            same = (rn, qf_norm(on), en) == (ro, qf_norm(oo), eo)     # 2.25.0 (ADR-070): minus the floor's own additions
            oks.append(same)
            notes.append("%s identical: %s" % (" ".join(argv[:2]), same))
        else:
            nl, ol = on.split(NL), oo.split(NL)
            extra = [x for x in nl if "security" in x.lower()]
            rest = [x.replace("no witnessed static run in:", "static gate NEVER ran in:") for x in nl   # 2.28.0 (ADR-073): the renamed static sentence
                    if "security" not in x.lower() and not x.startswith(("--- completion floor",) + ('--- architecture:', '--- review precision'))]   # ADR-077 / ADR-078: their lines
            same = (rn == ro and rest == ol and en == eo)
            if argv[0] == "readiness":
                same = same and len(extra) == 1 and extra[0].strip().endswith("security: not declared")
            else:
                same = same and not extra
            oks.append(same)
            notes.append("%s: one added line only: %s" % (" ".join(argv), same))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-11 ------------------------------------------------------------------------------------------------
def case11():
    notes, oks = [], []
    p = Proj(defaults={"qa_tools_order": ["code-review"], "qa_tools_external": ["code-review"]})
    p.set_security({"mode": "advisory", "scanners": {
        "secrets": ["uscha-no-such-scanner-binary", "{out}"],
        "deps": [sys.executable, p.stub, "{out}", "-", "0"]}})
    r, o, e = p.run("doctor")
    low = [x for x in o.split(NL) if "security" in x.lower()]
    miss = [x for x in low if "secrets" in x and "not installed" in x]
    present = [x for x in low if "deps" in x and "not installed" in x]
    oks.append(bool(miss) and not present)
    notes.append("doctor: missing named=%s, installed not flagged=%s" % (bool(miss), not present))
    rj, dj, ej = p.jrun("doctor", "--json")
    r2, j2, e2 = p.jrun("qa-tools-check", "--repo", "svc", "--json")
    sc = {s.get("name"): s.get("status") for s in (j2 or {}).get("security_scanners") or []}
    oks.append(sc.get("secrets") == "missing" and sc.get("deps") == "ok")
    notes.append("qa-tools-check json: %s" % sc)
    r3, o3, e3 = p.run("qa-tools-check", "--repo", "svc")
    oks.append("secrets" in o3 and "not installed" in o3)
    # with no qa_tools_order declared the scanners are still reported
    q = Proj()
    q.set_security({"mode": "advisory", "scanners": {"secrets": ["uscha-no-such-scanner-binary", "{out}"]}})
    r4, o4, e4 = q.run("qa-tools-check", "--repo", "svc")
    oks.append("secrets" in o4 and "not installed" in o4)
    # init proposes declaring the two scanners, advisory, and installs nothing: the generated config carries it
    # under a key the engine ignores, so a fresh project still reads "not declared"
    repo = os.path.join(tmp("u204g"), "backend-api")
    write(os.path.join(repo, "pyproject.toml"), "[project]" + NL + "name = 1" + NL)
    r5, o5, e5 = sh(repo, [sys.executable, INST, "init", "--repo", repo, "--json"])
    cfgp = os.path.join(repo, "uscha.config.json")
    prop = {}
    if os.path.isfile(cfgp):
        with io.open(cfgp, encoding="utf-8") as fh:
            prop = json.load(fh).get("_security") or {}
    txt = json.dumps(prop)
    oks.append(r5 == 0 and prop.get("mode") == "advisory" and "gitleaks" in txt and "osv-scanner" in txt)
    r6, o6, e6 = sh(repo, [sys.executable, ENG, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json"])
    r7, o7, e7 = sh(repo, [sys.executable, ENG, "readiness"])
    oks.append(r6 == 0 and "security: not declared" in o7)
    notes.append("init proposal: rc=%s mode=%s, engine still says not declared=%s" % (
        r5, prop.get("mode"), "security: not declared" in o7))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-12 ------------------------------------------------------------------------------------------------
def case12():
    need = (("README.md", ("security-scan",)), ("REFERENCE.md", ("security-scan", "SECURITY-EXCEPTIONS.json")),
            (os.path.join(".claude", "skills", "uscha-devloop", "SKILL.md"), ("security-scan", "INV-SECRET")))
    miss = []
    for rel, subs in need:
        path = os.path.join(kit, rel)
        txt = io.open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
        for s in subs:
            if s not in txt:
                miss.append("%s lacks %s" % (rel, s))
    acc = os.path.join(root, "ACCEPTANCE.md")
    spec = os.path.join(root, "docs", "security-gate", "SPEC.md")
    if not os.path.isfile(acc) or not os.path.isfile(spec):
        return None, "ACCEPTANCE.md or the SPEC is not here (extracted kit): UNMEASURED"
    atxt = io.open(acc, encoding="utf-8").read()
    for i in range(1, 13):
        if "AC-SEC-%02d" % i not in atxt:
            miss.append("ACCEPTANCE.md lacks AC-SEC-%02d" % i)
    if "promoted" not in io.open(spec, encoding="utf-8").read().lower():
        miss.append("the SPEC is not marked promoted")
    return not miss, "; ".join(miss) or "README, REFERENCE, SKILL, ACCEPTANCE and the SPEC carry the gate"


try:
    for key, fn in (("AC-SEC-01", case01), ("AC-SEC-02", case02), ("AC-SEC-03", case03), ("AC-SEC-04", case04),
                    ("AC-SEC-05", case05), ("AC-SEC-06", case06), ("AC-SEC-07", case07), ("AC-SEC-08", case08),
                    ("AC-SEC-09", case09), ("AC-SEC-10", case10), ("AC-SEC-11", case11), ("AC-SEC-12", case12)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".security-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T204_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
