import hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timedelta, timezone
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
SK = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(SK, "qa_ledger.py")
GUARD = os.path.join(kit, "hooks", "guard-pr-gate.py")
INST = os.path.join(kit, "install-uscha.py")
NL = chr(10)
SECRET = "uscha-fixture-" + "secret-" + "9f8e7d6c5b4a3921"
TMPS, res, why = [], {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-sec2-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8", USCHA_PROFILE="0")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "SEC_STUB_LOG"):
    ENV.pop(_k, None)
TODAY = datetime.now(timezone.utc).date()


def iso(delta):
    return (TODAY + timedelta(days=delta)).isoformat()


# The stand-in for a scanner: writes a prepared report to the path it is given and exits with the code it is told.
STUB_SRC = NL.join([
    "import os, shutil, sys, time",
    "out, fixture, code = sys.argv[1], sys.argv[2], int(sys.argv[3])",
    "extra = sys.argv[4] if len(sys.argv) > 4 else ''",
    "log = os.environ.get('SEC_STUB_LOG')",
    "if log:",
    "    open(log, 'a').write(os.path.dirname(out) + chr(10))",
    "if extra == 'sleep':",
    "    time.sleep(30)",
    "if fixture != '-':",
    "    shutil.copyfile(fixture, out)",
    "sys.exit(code)",
    ""])
# The stand-in for the engine, as the guard sees it: prints the verdict it is handed and exits with its code.
ENGINE_STUB = NL.join([
    "import os, sys",
    "sys.stdout.write(os.environ['GUARD_STUB_VERDICT'])",
    "sys.exit(int(os.environ.get('GUARD_STUB_CODE', '0')))",
    ""])


def tmp(prefix):
    d = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    TMPS.append(d)
    return d


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline=NL) as fh:
        fh.write(text)


def sh(cwd, argv, env=None, timeout=300, stdin=None):
    p = subprocess.run(argv, cwd=cwd, env=env or ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       input=stdin, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def git(cwd, *a):
    return sh(cwd, ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false"]
              + list(a))


def head(cwd):
    return git(cwd, "rev-parse", "HEAD")[1].strip()


def gl_sarif(items, invocations=None):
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
    run = {"tool": {"driver": {"name": "gitleaks", "semanticVersion": "v8.30.1",
                               "rules": [{"id": i[0], "name": i[0]} for i in items]}},
           "results": results}
    if invocations is not None:
        run["invocations"] = invocations
    return {"version": "2.1.0", "$schema": "https://json.schemastore.org/sarif-2.1.0.json", "runs": [run]}


class Proj(object):
    def __init__(self, security=None, inrepo=False, trunk="main"):
        self.root = tmp("u205p")
        self.ctl = os.path.join(self.root, "ctl")
        self.svc = self.ctl if inrepo else os.path.join(self.root, "svc")
        self.tools = tmp("u205t")
        self.n = 0
        os.makedirs(self.ctl, exist_ok=True)
        os.makedirs(self.svc, exist_ok=True)
        write(os.path.join(self.svc, "app.txt"), "one" + NL)
        write(os.path.join(self.tools, "stub.py"), STUB_SRC)
        self.stub = os.path.join(self.tools, "stub.py")
        self.cfg = {"defaults": {}, "repos": [{"name": "svc", "path": "." if inrepo else "../svc",
                                               "type": "python"}]}
        if security is not None:
            self.cfg["security"] = security
        self.write_cfg()
        git(self.svc, "init", "-q", ".")
        git(self.svc, "add", ".")
        git(self.svc, "commit", "-q", "-m", "init")
        git(self.svc, "branch", "-M", trunk)
        self.init = self.run("init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
        self.excp = os.path.join(self.ctl, "SECURITY-EXCEPTIONS.json")

    def write_cfg(self):
        write(os.path.join(self.ctl, "uscha.config.json"), json.dumps(self.cfg, indent=2))

    def set_security(self, block):
        if block is None:
            self.cfg.pop("security", None)
        else:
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
        self.n += 1
        fx = "-"
        if doc is not None:
            fx = os.path.join(self.tools, "fx%d.json" % self.n)
            write(fx, doc if isinstance(doc, str) else json.dumps(doc, indent=2))
        cmd = [sys.executable, self.stub, "{out}", fx, str(code)]
        return cmd + ([extra] if extra else [])

    def sec(self):
        rg, g, eg = self.jrun("pr-gate", "--cwd", self.ctl)
        return (g or {}).get("security") or {}

    def exfile(self):
        with io.open(self.excp, encoding="utf-8") as fh:
            return json.load(fh)

    def exc(self, entries):
        """the exceptions file with these entries, keeping the salt the first scan wrote"""
        doc = {}
        if os.path.isfile(self.excp):
            try:
                doc = self.exfile()
            except ValueError:
                doc = {}
        keep = dict((k, v) for k, v in doc.items() if k in ("salt", "kdf"))
        keep["exceptions"] = entries
        write(self.excp, json.dumps(keep, indent=2))


def fp_secret(p, rule, path, secret, kdf=None, salt=None):
    d = p.exfile()
    salt = (salt or d["salt"]).encode("utf-8")
    kdf = kdf or d.get("kdf") or "scrypt-n16384-r8-p1"
    if kdf.startswith("scrypt"):
        inner = hashlib.scrypt(secret.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32).hex()
    else:
        inner = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, 600000, 32).hex()
    return hashlib.sha256((rule + NL + path + NL + inner).encode("utf-8")).hexdigest()


GL1 = ("generic-api-key", "config/app.env", 3, SECRET, "a" * 40, None)
GOOD = {"reason": "test key rotated, fixture only", "accepted_by": "owner", "expires": "2099-12-31", "origin": "human",
        "accepted_on": iso(-1)}


def reasons(s):
    return " | ".join(str(x) for x in s.get("reasons") or [])


# ---- AC-SEC-13: B1 -- a SARIF scanner that exits 1 without findings did not scan -----------------------------
def case13():
    notes, oks = [], []
    p = Proj()
    p.set_security({"mode": "advisory", "scanners": {"secrets": p.report(gl_sarif([]), 1)}})
    rc, doc, err = p.jrun("security-scan", "--json")
    sc = ((doc or {}).get("scanners") or [{}])[0]
    oks.append(doc is not None and rc == 2 and doc.get("state") == "UNMEASURED" and sc.get("status") == "unmeasured"
               and "scan error" in (sc.get("reason") or ""))
    notes.append("exit 1, empty report: rc=%s state=%s reason=%s" % (rc, (doc or {}).get("state"), sc.get("reason")))
    # a clean exit 0 with an empty report is the one clean run
    q = Proj()
    q.set_security({"mode": "advisory", "scanners": {"secrets": q.report(gl_sarif([]), 0)}})
    rc, doc, err = q.jrun("security-scan", "--json")
    oks.append(doc is not None and rc == 0 and doc.get("state") == "CLEAR")
    notes.append("exit 0, empty report: state=%s" % (doc or {}).get("state"))
    # executionSuccessful false, with no finding: unmeasured; with a finding: the finding still blocks
    r = Proj()
    r.set_security({"mode": "advisory", "scanners": {"secrets": r.report(
        gl_sarif([], invocations=[{"executionSuccessful": False}]), 0)}})
    rc, doc, err = r.jrun("security-scan", "--json")
    sc = ((doc or {}).get("scanners") or [{}])[0]
    oks.append(doc is not None and rc == 2 and sc.get("status") == "unmeasured"
               and "executionSuccessful" in (sc.get("reason") or ""))
    notes.append("executionSuccessful false: state=%s reason=%s" % ((doc or {}).get("state"), sc.get("reason")))
    s = Proj()
    s.set_security({"mode": "advisory", "scanners": {"secrets": s.report(
        gl_sarif([GL1], invocations=[{"executionSuccessful": False}]), 1)}})
    rc, doc, err = s.jrun("security-scan", "--json")
    oks.append(doc is not None and rc == 1 and len(doc.get("secrets") or []) == 1 and s.sec().get("pr_blocks") is True)
    notes.append("executionSuccessful false with a finding: rc=%s secrets=%s" % (rc, len((doc or {}).get("secrets") or [])))
    t = Proj()
    t.set_security({"mode": "advisory", "scanners": {"secrets": t.report(
        gl_sarif([], invocations=[{"executionSuccessful": True}]), 0)}})
    rc, doc, err = t.jrun("security-scan", "--json")
    oks.append(doc is not None and rc == 0 and doc.get("state") == "CLEAR")
    # a secret found earlier is not erased by a rescan that reads as a scan error
    u = Proj()
    u.set_security({"mode": "advisory", "scanners": {"secrets": u.report(gl_sarif([GL1]), 1)}})
    u.run("security-scan")
    u.set_security({"mode": "advisory", "scanners": {"secrets": u.report(gl_sarif([]), 1)}})
    rc, doc, err = u.jrun("security-scan", "--json")
    oks.append(rc == 1 and u.sec().get("pr_blocks") is True and len(u.sec().get("secrets") or []) == 1)
    notes.append("the carried secret survives the failed rescan: %s" % oks[-1])
    return all(oks), "; ".join(notes)


# ---- AC-SEC-14: B2 -- the security stamp skips only the exact files the engine owns -------------------------
def case14():
    notes, oks = [], []
    r = Proj(inrepo=True)
    r.set_security({"mode": "gate", "scanners": {"secrets": r.report(gl_sarif([]), 0)}})
    git(r.ctl, "add", "uscha.config.json")
    git(r.ctl, "commit", "-q", "-m", "declare the scanner")
    rc, doc, err = r.jrun("security-scan", "--json")

    def state():
        return r.sec()

    oks.append(state().get("state") == "CLEAR")
    hidden = ("sub/.uscha/x.txt", "deep/er/.uscha/profile.jsonl", "sub/QA-LEDGER.json.lock",
              "sub/QA-LEDGER-x.json.recovery-1")
    for rel in hidden:
        path = os.path.join(r.ctl, rel.replace("/", os.sep))
        write(path, "x" + NL)
        s = state()
        oks.append(s.get("state") == "UNMEASURED" and bool(s.get("stale")))
        notes.append("%s: stale=%s" % (rel, bool(s.get("stale"))))
        os.remove(path)
    oks.append(state().get("state") == "CLEAR")
    # the exact files stay out of the stamp
    owned = (".uscha/profile.jsonl", ".uscha/profile.jsonl.1", "QA-LEDGER.json.lock",
             "QA-LEDGER.json.recovery-security-scan-20261130T000000Z-4242.json", "QA-LEDGER.json.ab12cd34.tmp")
    for rel in owned:
        path = os.path.join(r.ctl, rel.replace("/", os.sep))
        write(path, "x" + NL)
        oks.append(state().get("state") == "CLEAR")
        os.remove(path)
    # committing a file in a nested .uscha moves HEAD by real content
    r.run("security-scan")
    write(os.path.join(r.ctl, "sub", ".uscha", "y.txt"), "y" + NL)
    git(r.ctl, "add", "-f", "sub/.uscha/y.txt")
    git(r.ctl, "commit", "-q", "-m", "a nested .uscha file")
    s = state()
    oks.append(s.get("state") == "UNMEASURED" and "HEAD moved" in (s.get("stale") or ""))
    notes.append("nested .uscha committed: %s" % s.get("stale"))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-15: B3 -- a gitleaks command without --ignore-gitleaks-allow is UNMEASURED ----------------------
def case15():
    notes, oks = [], []
    gdir = tmp("u205g")
    write(os.path.join(gdir, "gitleaks"), STUB_SRC)
    gl = os.path.join(gdir, "gitleaks")

    def variant(p, doc, code, flag=None):
        cmd = p.report(doc, code)
        cmd[1] = gl
        return cmd + ([flag] if flag else [])

    def scan(flag, doc=None, form="list"):
        p = Proj()
        if form == "list":
            cmd = variant(p, doc or gl_sarif([]), 0, flag)
        else:
            fx = os.path.join(p.tools, "fxs.json")
            write(fx, json.dumps(doc or gl_sarif([])))
            py = sys.executable
            cmd = '"%s" "%s" {out} "%s" 0 %s' % (py, gl, fx, flag or "")
        p.set_security({"mode": "gate", "scanners": {"secrets": cmd}})
        rc, d, err = p.jrun("security-scan", "--json")
        sc = ((d or {}).get("scanners") or [{}])[0]
        return rc, d, sc

    rc, d, sc = scan(None)
    oks.append(rc == 2 and sc.get("status") == "unmeasured" and "--ignore-gitleaks-allow" in (sc.get("reason") or ""))
    notes.append("no flag: rc=%s reason=%s" % (rc, sc.get("reason")))
    rc, d, sc = scan("--ignore-gitleaks-allow")
    oks.append(rc == 0 and sc.get("status") == "ok" and (d or {}).get("state") == "CLEAR")
    rc, d, sc = scan("--ignore-gitleaks-allow=true")
    oks.append(rc == 0 and sc.get("status") == "ok")
    rc, d, sc = scan("--ignore-gitleaks-allow=false")
    oks.append(rc == 2 and sc.get("status") == "unmeasured")
    rc, d, sc = scan(None, form="string")
    oks.append(rc == 2 and sc.get("status") == "unmeasured" and "--ignore-gitleaks-allow" in (sc.get("reason") or ""))
    rc, d, sc = scan("--ignore-gitleaks-allow", form="string")
    oks.append(rc == 0 and sc.get("status") == "ok")
    notes.append("string form without / with the flag: %s" % oks[-2:])
    # a scanner that is not gitleaks is not asked for the flag
    q = Proj()
    q.set_security({"mode": "gate", "scanners": {"other": q.report(gl_sarif([]), 0)}})
    rc, d, err = q.jrun("security-scan", "--json")
    oks.append(rc == 0 and (d or {}).get("state") == "CLEAR")
    # a finding in a report of a command that lacks the flag is not trusted as a clean verdict, and does not hide
    p = Proj()
    p.set_security({"mode": "gate", "scanners": {"secrets": variant(p, gl_sarif([GL1]), 1)}})
    rc, d, err = p.jrun("security-scan", "--json")
    oks.append(rc == 2 and (d or {}).get("state") == "UNMEASURED")
    # the proposal that init writes carries the flag on every gitleaks command (a root persistent flag of gitleaks 8.30.1)
    repo = os.path.join(tmp("u205i"), "backend-api")
    write(os.path.join(repo, "pyproject.toml"), "[project]" + NL + "name = 1" + NL)
    r5, o5, e5 = sh(repo, [sys.executable, INST, "init", "--repo", repo, "--json"])
    cfgp = os.path.join(repo, "uscha.config.json")
    cmds = []
    if os.path.isfile(cfgp):
        with io.open(cfgp, encoding="utf-8") as fh:
            sc_ = (json.load(fh).get("_security") or {}).get("scanners") or {}
        cmds = [c for c in sc_.values() if isinstance(c, str) and "gitleaks" in c]
    oks.append(r5 == 0 and len(cmds) == 2 and all("--ignore-gitleaks-allow" in c for c in cmds))
    notes.append("init proposal gitleaks commands carrying the flag: %d" % len([c for c in cmds if "--ignore-gitleaks-allow" in c]))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-16: S3 -- the gitleaks fingerprint is salted and slow ------------------------------------------
def case16():
    notes, oks = [], []
    p = Proj()
    p.set_security({"mode": "gate", "scanners": {"secrets": p.report(gl_sarif([GL1]), 1)}})
    r0, o0, e0 = p.run("readiness")
    r00, o00, e00 = p.run("pr-gate", "--cwd", p.ctl)
    oks.append(not os.path.exists(p.excp))
    notes.append("reads create no file: %s" % oks[-1])
    r1, d1, e1 = p.jrun("security-scan", "--json")
    ex = p.exfile() if os.path.isfile(p.excp) else {}
    salt = ex.get("salt") or ""
    oks.append(bool(re.fullmatch(r"[0-9a-f]{32,}", salt)) and str(ex.get("kdf") or "").startswith(("scrypt", "pbkdf2")))
    f1 = ((d1 or {}).get("secrets") or [{}])[0].get("fingerprint")
    r2, d2, e2 = p.jrun("security-scan", "--json")
    f2 = ((d2 or {}).get("secrets") or [{}])[0].get("fingerprint")
    want = fp_secret(p, GL1[0], GL1[1], GL1[3])
    legacy = hashlib.sha256((GL1[0] + NL + GL1[1] + NL + hashlib.sha256(SECRET.encode("utf-8")).hexdigest())
                            .encode("utf-8")).hexdigest()
    oks.append(f1 == f2 == want and f1 != legacy and p.exfile().get("salt") == salt)
    notes.append("salted scrypt fingerprint, stable across scans, not the old unsalted one: %s" % (f1 == f2 == want and f1 != legacy))
    oks.append((d2 or {}).get("stale") in (None, "") and SECRET not in json.dumps(p.exfile()))
    # another project, another salt, another fingerprint for the same secret
    q = Proj()
    q.set_security({"mode": "gate", "scanners": {"secrets": q.report(gl_sarif([GL1]), 1)}})
    r3, d3, e3 = q.jrun("security-scan", "--json")
    f3 = ((d3 or {}).get("secrets") or [{}])[0].get("fingerprint")
    oks.append(bool(f3) and f3 != f1 and q.exfile().get("salt") != salt)
    # a bare-list exceptions file keeps its entries and gains the salt
    b = Proj()
    entry = dict(GOOD, fingerprint="f" * 64)
    write(b.excp, json.dumps([entry]))
    b.set_security({"mode": "gate", "scanners": {"secrets": b.report(gl_sarif([GL1]), 1)}})
    b.run("security-scan")
    bx = b.exfile()
    oks.append(isinstance(bx, dict) and bx.get("salt") and bx.get("exceptions") == [entry])
    # an unparseable file is never overwritten, and the secret still blocks
    c = Proj()
    write(c.excp, "{ not json")
    c.set_security({"mode": "gate", "scanners": {"secrets": c.report(gl_sarif([GL1]), 1)}})
    rc, dc, ec = c.jrun("security-scan", "--json")
    with io.open(c.excp, encoding="utf-8") as fh:
        kept = fh.read()
    oks.append(kept == "{ not json" and rc == 1 and c.sec().get("pr_blocks") is True)
    # the kdf the file names is the kdf used: pbkdf2 (the fallback) works, an unknown one reads UNMEASURED
    d = Proj()
    d.set_security({"mode": "gate", "scanners": {"secrets": d.report(gl_sarif([GL1]), 1)}})
    write(d.excp, json.dumps({"salt": "ab" * 16, "kdf": "pbkdf2-sha256-600000", "exceptions": []}))
    rc, dd, ed = d.jrun("security-scan", "--json")
    fd = ((dd or {}).get("secrets") or [{}])[0].get("fingerprint")
    oks.append(fd == fp_secret(d, GL1[0], GL1[1], GL1[3]))
    e = Proj()
    e.set_security({"mode": "gate", "scanners": {"secrets": e.report(gl_sarif([GL1]), 1)}})
    write(e.excp, json.dumps({"salt": "ab" * 16, "kdf": "bogus-kdf", "exceptions": []}))
    rc, de, ee = e.jrun("security-scan", "--json")
    sc = ((de or {}).get("scanners") or [{}])[0]
    oks.append(rc == 2 and sc.get("status") == "unmeasured" and "kdf" in (sc.get("reason") or ""))
    notes.append("pbkdf2 file ok, unknown kdf unmeasured: %s" % oks[-2:])
    # an exception written for the salted fingerprint silences exactly that finding
    p.exc([dict(GOOD, fingerprint=want)])
    oks.append(p.sec().get("pr_blocks") is False)
    return all(oks), "; ".join(notes)


# ---- AC-SEC-17: S4 -- the report lives under the .uscha of the ledger folder and a leftover is cleaned -------------------
def case17():
    notes, oks = [], []
    p = Proj()
    log = os.path.join(p.tools, "outdirs.log")
    env = dict(ENV, SEC_STUB_LOG=log)
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    ud = os.path.join(p.ctl, ".uscha")
    gone = os.path.join(ud, "sec-tmp-%d-dead" % dead.pid)
    live_young = os.path.join(ud, "sec-tmp-%d-young" % os.getpid())
    live_old = os.path.join(ud, "sec-tmp-%d-old" % os.getpid())
    other = os.path.join(ud, "keep-me")
    for d in (gone, live_young, live_old, other):
        write(os.path.join(d, "report.json"), "{}")
    longago = time.time() - 3 * 86400
    os.utime(live_old, (longago, longago))
    p.set_security({"mode": "advisory", "timeout_s": 30, "scanners": {"secrets": p.report(gl_sarif([]), 0)}})
    p.run("security-scan", env=env)
    dirs = [x for x in io.open(log, encoding="utf-8").read().split(NL) if x] if os.path.isfile(log) else []
    under = bool(dirs) and all(os.path.realpath(x).startswith(os.path.realpath(ud) + os.sep + "sec-tmp-") for x in dirs)
    oks.append(under and not any(os.path.exists(x) for x in dirs))
    notes.append("report dir under .uscha and removed: %s (%s)" % (under, dirs[:1]))
    oks.append(not os.path.exists(gone) and not os.path.exists(live_old))
    oks.append(os.path.isdir(live_young) and os.path.isdir(other))
    notes.append("leftovers: dead pid gone=%s, old gone=%s, young kept=%s, other kept=%s" % (
        not os.path.exists(gone), not os.path.exists(live_old), os.path.isdir(live_young), os.path.isdir(other)))
    gi = os.path.join(ud, ".gitignore")
    oks.append(os.path.isfile(gi) and io.open(gi, encoding="utf-8").read().strip() == "*")
    # a timeout kills the scanner and the report dir is still removed
    q = Proj()
    log2 = os.path.join(q.tools, "outdirs.log")
    q.set_security({"mode": "advisory", "timeout_s": 1, "scanners": {"secrets": q.report(gl_sarif([]), 0, "sleep")}})
    q.run("security-scan", env=dict(ENV, SEC_STUB_LOG=log2))
    time.sleep(0.5)
    dirs2 = [x for x in io.open(log2, encoding="utf-8").read().split(NL) if x] if os.path.isfile(log2) else []
    oks.append(bool(dirs2) and not any(os.path.exists(x) for x in dirs2))
    notes.append("timeout dir removed: %s" % oks[-1])
    return all(oks), "; ".join(notes)


# ---- AC-SEC-18: point 1 -- a fresh scan is required in every mode ------------------------------------------
def case18():
    notes, oks = [], []
    NEED = "security scan stale/absent: run security-scan"
    for mode in ("advisory", "gate"):
        p = Proj()
        p.set_security({"mode": mode, "scanners": {"secrets": p.report(gl_sarif([]), 0)}})
        s = p.sec()
        oks.append(s.get("pr_blocks") is True and NEED in reasons(s))
        p.run("security-scan")
        s = p.sec()
        oks.append(s.get("pr_blocks") is False and s.get("state") == "CLEAR")
        write(os.path.join(p.svc, "added.txt"), "x" + NL)
        s = p.sec()
        oks.append(s.get("pr_blocks") is True and NEED in reasons(s))
        os.remove(os.path.join(p.svc, "added.txt"))
        oks.append(p.sec().get("pr_blocks") is False)
        notes.append("%s: absent/stale block, fresh does not: %s" % (mode, oks[-4:]))
    # the guard blocks on it and names it
    g = Proj()
    g.set_security({"mode": "advisory", "scanners": {"secrets": g.report(gl_sarif([]), 0)}})
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "gh pr create --title t --body b"},
                          "cwd": g.ctl}).encode("utf-8")
    rc, out, err = sh(g.ctl, [sys.executable, GUARD], stdin=payload)
    oks.append(rc == 2 and NEED in err)
    notes.append("guard: rc=%s names it=%s" % (rc, NEED in err))
    # a declared scanner that is not installed, with a FRESH scan: blocks in gate mode only (the ADR rule)
    for mode, want in (("advisory", False), ("gate", True)):
        q = Proj()
        q.set_security({"mode": mode, "scanners": {"secrets": ["uscha-no-such-scanner-binary", "{out}"]}})
        q.run("security-scan")
        s = q.sec()
        oks.append(s.get("state") == "UNMEASURED" and s.get("pr_blocks") is want and NEED not in reasons(s))
        notes.append("%s mode, scanner not installed, fresh scan: pr_blocks=%s" % (mode, s.get("pr_blocks")))
    # a secret still blocks in advisory, fresh
    r = Proj()
    r.set_security({"mode": "advisory", "scanners": {"secrets": r.report(gl_sarif([GL1]), 1)}})
    r.run("security-scan")
    oks.append(r.sec().get("pr_blocks") is True)
    return all(oks), "; ".join(notes)


# ---- AC-SEC-19: point 2 -- the security changes on the branch are listed, not blocking ---------------------
def paths_of(s):
    return sorted(x.get("path") for x in s.get("changed_on_branch") or [])


def case19():
    notes, oks = [], []
    p = Proj(inrepo=True)
    base_blk = {"mode": "advisory", "scanners": {"secrets": p.report(gl_sarif([]), 0)}}
    p.set_security(base_blk)
    git(p.ctl, "add", "uscha.config.json")
    git(p.ctl, "commit", "-q", "-m", "declare the scanner")
    p.run("security-scan")
    git(p.ctl, "add", "SECURITY-EXCEPTIONS.json")
    git(p.ctl, "commit", "-q", "-m", "the salt")
    git(p.ctl, "checkout", "-q", "-b", "feature")
    s = p.sec()
    oks.append(s.get("changed_on_branch") == [] and s.get("branch_base") == "main" and s.get("pr_blocks") is False)
    notes.append("nothing changed yet: %s base=%s" % (s.get("changed_on_branch"), s.get("branch_base")))
    # the security block edited and committed, three scanner config files, the exceptions file, and an unrelated file
    new_blk = dict(base_blk, mode="gate")
    p.set_security(new_blk)
    write(os.path.join(p.ctl, "other.py"), "x = 1" + NL)
    git(p.ctl, "add", "uscha.config.json", "other.py")
    git(p.ctl, "commit", "-q", "-m", "gate mode, and code")
    write(os.path.join(p.ctl, ".gitleaksignore"), "abc:def:1" + NL)
    write(os.path.join(p.ctl, "sub", ".osv-scanner.toml"), "x = 1" + NL)
    git(p.ctl, "add", ".gitleaksignore")
    git(p.ctl, "commit", "-q", "-m", "ignore file")
    write(os.path.join(p.ctl, ".gitleaks.toml"), "title = 'x'" + NL)
    p.exc([dict(GOOD, fingerprint="e" * 64)])
    s = p.sec()
    want = sorted([".gitleaks.toml", ".gitleaksignore", "SECURITY-EXCEPTIONS.json", "sub/.osv-scanner.toml",
                   "uscha.config.json"])
    oks.append(paths_of(s) == want and s.get("pr_blocks") is not None)
    cfgs = [x for x in s.get("changed_on_branch") or [] if x.get("path") == "uscha.config.json"]
    oks.append(bool(cfgs) and "security" in (cfgs[0].get("change") or ""))
    notes.append("listed: %s" % paths_of(s))
    # the security block put back, another part of the config edited: the config is not listed
    p.cfg["defaults"] = {"x": 1}
    p.set_security(base_blk)
    s = p.sec()
    oks.append("uscha.config.json" not in paths_of(s))
    notes.append("block restored, config otherwise edited: %s" % ("uscha.config.json" not in paths_of(s)))
    # removing the declaration is itself a security change, and the payload still says so
    p.cfg["defaults"] = {}
    p.set_security(None)
    rg, g, eg = p.jrun("pr-gate", "--cwd", p.ctl)
    s = (g or {}).get("security") or {}
    cfgs = [x for x in s.get("changed_on_branch") or [] if x.get("path") == "uscha.config.json"]
    oks.append(bool(s) and s.get("declared") is False and bool(cfgs) and s.get("pr_blocks") is False)
    notes.append("declaration removed: payload=%s listed=%s" % (bool(s), bool(cfgs)))
    # the config deleted or renamed away, a scanner file renamed away, the file name osv-scanner reads: all listed
    d = Proj(inrepo=True)
    d.set_security({"mode": "advisory", "scanners": {"secrets": d.report(gl_sarif([]), 0)}})
    write(os.path.join(d.ctl, ".gitleaks.toml"), "title = 1" + NL)
    d.run("security-scan")
    git(d.ctl, "add", "uscha.config.json", ".gitleaks.toml", "SECURITY-EXCEPTIONS.json")
    git(d.ctl, "commit", "-q", "-m", "base")
    git(d.ctl, "checkout", "-q", "-b", "feature")
    git(d.ctl, "rm", "-q", "uscha.config.json")
    s = d.sec()
    cf = [x for x in s.get("changed_on_branch") or [] if x.get("path") == "uscha.config.json"]
    oks.append(bool(cf) and "removed" in (cf[0].get("change") or ""))
    git(d.ctl, "reset", "-q", "--hard")
    git(d.ctl, "mv", "uscha.config.json", "renamed.json")
    cf = [x for x in d.sec().get("changed_on_branch") or [] if x.get("path") == "uscha.config.json"]
    oks.append(bool(cf))
    git(d.ctl, "mv", "renamed.json", "uscha.config.json")
    git(d.ctl, "mv", ".gitleaks.toml", "x.toml")
    gl = [x for x in d.sec().get("changed_on_branch") or [] if x.get("path") == ".gitleaks.toml"]
    oks.append(bool(gl) and gl[0].get("change") == "deleted")
    git(d.ctl, "mv", "x.toml", ".gitleaks.toml")
    write(os.path.join(d.ctl, "sub", "osv-scanner.toml"), "x = 1" + NL)
    oks.append("sub/osv-scanner.toml" in paths_of(d.sec()))
    notes.append("config deleted / renamed, scanner file renamed, osv-scanner.toml: %s" % oks[-4:])
    # no base: say so instead of guessing; the uncommitted changes are still listed
    q = Proj(inrepo=True, trunk="trunk")
    q.set_security({"mode": "advisory", "scanners": {"secrets": q.report(gl_sarif([]), 0)}})
    write(os.path.join(q.ctl, ".gitleaksignore"), "x" + NL)
    q.run("security-scan")
    s = q.sec()
    oks.append(s.get("branch_base") is None and s.get("base_unknown") is True
               and ".gitleaksignore" in paths_of(s))
    notes.append("no base branch: base_unknown=%s listed=%s" % (s.get("base_unknown"), paths_of(s)))
    # a ledger folder outside any git tree: nothing to compare, nothing breaks
    o = Proj()
    o.set_security({"mode": "advisory", "scanners": {"secrets": o.report(gl_sarif([]), 0)}})
    o.run("security-scan")
    s = o.sec()
    oks.append(s.get("changed_on_branch") == [] and s.get("pr_blocks") is False)
    # the guard: the listing is printed under its heading when it passes, and in the block message when it does not
    stubdir = tmp("u205e")
    write(os.path.join(stubdir, "engine.py"), ENGINE_STUB)
    sec = {"pr_blocks": False, "state": "CLEAR", "reasons": [], "branch_base": "main",
           "changed_on_branch": [{"path": ".gitleaksignore", "change": "changed"},
                                 {"path": "uscha.config.json", "change": "security block changed"}],
           "excepted_detail": [{"fingerprint": "ab" * 32, "reason": "fixture key", "accepted_by": "owner",
                                "expires": "2026-12-31", "origin": "human"}]}
    HEADING = "Security configuration changed on this branch - review before merging:"
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "gh pr create --title t --body b"},
                          "cwd": p.ctl}).encode("utf-8")
    genv = dict(ENV, USCHA_QA_LEDGER=os.path.join(stubdir, "engine.py"),
                GUARD_STUB_VERDICT=json.dumps({"ok": True, "repos": [], "security": sec}))
    rc, out, err = sh(p.ctl, [sys.executable, GUARD], env=genv, stdin=payload)
    ctxt = ""
    try:
        ctxt = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    except (ValueError, KeyError, TypeError):
        pass
    oks.append(rc == 0 and HEADING in ctxt and ".gitleaksignore" in ctxt and "fixture key" in ctxt)
    notes.append("guard passes and lists: rc=%s" % rc)
    genv2 = dict(genv, GUARD_STUB_VERDICT=json.dumps({"ok": False, "repos": [{"repo": "svc", "ready": False,
                                                                           "phase": "qa", "missing": ["x"]}],
                                                      "security": sec}), GUARD_STUB_CODE="1")
    rc, out, err = sh(p.ctl, [sys.executable, GUARD], env=genv2, stdin=payload)
    oks.append(rc == 2 and HEADING in err and ".gitleaksignore" in err)
    genv3 = dict(genv, GUARD_STUB_VERDICT=json.dumps({"ok": True, "repos": [], "security": dict(
        sec, changed_on_branch=[], excepted_detail=[])}))
    rc, out, err = sh(p.ctl, [sys.executable, GUARD], env=genv3, stdin=payload)
    oks.append(rc == 0 and out.strip() == "")
    notes.append("guard blocked lists it, and says nothing when there is nothing: %s" % oks[-2:])
    return all(oks), "; ".join(notes)


# ---- AC-SEC-20: point 3 -- exceptions: a 90-day cap, a visible list, an origin that is never assumed ---------
def case20():
    notes, oks = [], []
    p = Proj()
    p.set_security({"mode": "advisory", "scanners": {"secrets": p.report(gl_sarif([GL1]), 1)}})
    p.run("security-scan")
    fp = fp_secret(p, GL1[0], GL1[1], GL1[3])

    def with_entry(**kw):
        e = {"fingerprint": fp, "reason": "fixture key", "accepted_by": "owner", "expires": "2099-12-31",
             "origin": "human", "accepted_on": iso(-1)}
        e.update(kw)
        e = dict((k, v) for k, v in e.items() if v is not None)
        p.exc([e])
        return p.sec()

    s = with_entry()
    ex = s.get("exceptions") or {}
    cap = [c for c in ex.get("capped") or [] if c.get("fingerprint") == fp]
    det = [d for d in s.get("excepted_detail") or [] if d.get("fingerprint") == fp]
    oks.append(s.get("pr_blocks") is False and bool(cap) and cap[0].get("expires") == iso(89)
               and bool(det) and det[0].get("expires") == iso(89) and det[0].get("reason") == "fixture key"
               and det[0].get("accepted_by") == "owner" and "capped" in reasons(s))
    notes.append("accepted yesterday, declared 2099: capped to accepted_on+90=%s" % bool(cap))
    s = with_entry(accepted_on=iso(-30))
    det = [d for d in s.get("excepted_detail") or [] if d.get("fingerprint") == fp]
    oks.append(s.get("pr_blocks") is False and bool(det) and det[0].get("expires") == iso(60))
    s = with_entry(accepted_on=iso(-100), expires=iso(30))
    oks.append(s.get("pr_blocks") is True and fp in ((s.get("exceptions") or {}).get("expired") or []))
    notes.append("accepted 100 days ago: expired by the cap=%s" % oks[-1])
    s = with_entry(accepted_on=iso(-10), expires=iso(20))
    oks.append(s.get("pr_blocks") is False and not (s.get("exceptions") or {}).get("capped"))
    s = with_entry(accepted_on=iso(400))
    det = [d for d in s.get("excepted_detail") or [] if d.get("fingerprint") == fp]
    oks.append(bool(det) and det[0].get("expires") == iso(90))
    s = with_entry(accepted_on="last tuesday")
    oks.append(s.get("pr_blocks") is True and bool((s.get("exceptions") or {}).get("ignored")))
    # the origin is never assumed human
    s = with_entry(origin=None)
    ign = (s.get("exceptions") or {}).get("ignored") or []
    oks.append(s.get("pr_blocks") is True and any("origin" in (i.get("reason") or "") for i in ign))
    s = with_entry(origin=None, confirmed=iso(-1))
    oks.append(s.get("pr_blocks") is False)
    s = with_entry(origin="agent")
    oks.append(s.get("pr_blocks") is True)
    s = with_entry(origin="agent", confirmed=iso(-1))
    oks.append(s.get("pr_blocks") is False)
    notes.append("origin missing: blocks, with confirmed: counts")
    # every valid exception is listed in readiness (text and JSON), with what it silences
    with_entry(accepted_on=iso(-5))
    rr, o, e = p.run("readiness")
    rj, j, ej = p.jrun("readiness", "--json")
    det = [d for d in ((j or {}).get("security") or {}).get("excepted_detail") or [] if d.get("fingerprint") == fp]
    oks.append(fp[:12] in o and "fixture key" in o and "owner" in o and bool(det)
               and det[0].get("rule") == GL1[0] and det[0].get("path") == GL1[1])
    notes.append("readiness lists the exception: %s" % (fp[:12] in o))
    # a hundred exceptions are all still listed, past the cap on reasons
    many = []
    items = [("generic-api-key", "config/f%d.env" % i, 1, SECRET + str(i), "a" * 40, None) for i in range(9)]
    q = Proj()
    q.set_security({"mode": "advisory", "scanners": {"secrets": q.report(gl_sarif(items), 1)}})
    q.run("security-scan")
    for it in items:
        many.append(dict(GOOD, fingerprint=fp_secret(q, it[0], it[1], it[3]), expires=iso(30)))
    q.exc(many)
    s = q.sec()
    oks.append(s.get("pr_blocks") is False and len(s.get("excepted_detail") or []) == 9)
    rr, o, e = q.run("readiness")
    oks.append(all(m["fingerprint"][:12] in o for m in many))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-21: point 4 -- the claims say what the code does ------------------------------------------------
def case21():
    acc = os.path.join(root, "ACCEPTANCE.md")
    if not os.path.isfile(acc) or not os.path.isdir(os.path.join(root, "docs")):
        return None, "the repo root is not here (extracted kit): UNMEASURED"

    def text(*parts):
        path = os.path.join(root, *parts)
        return io.open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
    need = (
        (("CONSTITUTION.md",), ("trace", "reviewer")),
        (("docs", "adr", "ADR-068-security-gate-secrets-supply-chain.md"),
         ("Amendment", "2026-11-30", "marker, not proof", "empty-results report", "ignore-gitleaks-allow", "draft")),
        (("docs", "security-gate", "SPEC.md"), ("empty-results report", "ignore-gitleaks-allow", "salt", "AC-SEC-21")),
        (("uscha-kit", "REFERENCE.md"), ("stale/absent", "salt", "accepted_on", "marker, not proof", "draft", "changed on this branch")),
        (("uscha-kit", ".claude", "skills", "uscha-devloop", "references", "security-gate.md"), ("stale/absent", "marker, not proof")),
        (("uscha-kit", "README.md"), ("security-scan",)),
        (("uscha-kit", "CHANGELOG-2.22.0.md"), ("empty-results report", "stale/absent", "persistent", "scrypt", "draft")),
    )
    banned = ("writes no report", "writes no file", "an agent cannot unblock itself", "agent cannot unblock itself")
    miss = []
    for parts, subs in need:
        t = text(*parts)
        for s_ in subs:
            if s_ not in t:
                miss.append("%s lacks %r" % ("/".join(parts[-2:]), s_))
        for b_ in banned:
            if b_ in t.lower():
                miss.append("%s still says %r" % ("/".join(parts[-2:]), b_))
    atxt = text("ACCEPTANCE.md")
    for i in range(13, 22):
        if "AC-SEC-%02d" % i not in atxt:
            miss.append("ACCEPTANCE.md lacks AC-SEC-%02d" % i)
    return not miss, "; ".join(miss) or "the constitution, the ADR, the SPEC, REFERENCE, SKILL and the changelog state the limits"


try:
    for key, fn in (("AC-SEC-13", case13), ("AC-SEC-14", case14), ("AC-SEC-15", case15), ("AC-SEC-16", case16),
                    ("AC-SEC-17", case17), ("AC-SEC-18", case18), ("AC-SEC-19", case19), ("AC-SEC-20", case20),
                    ("AC-SEC-21", case21)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".security2-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T205_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
