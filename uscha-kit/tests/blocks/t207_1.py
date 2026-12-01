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
HOME_ISO = tempfile.mkdtemp(prefix="uscha-sec4-home-")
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
        self.root = tmp("u207p")
        self.ctl = os.path.join(self.root, "ctl")
        self.svc = self.ctl if inrepo else os.path.join(self.root, "svc")
        self.tools = tmp("u207t")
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



def clean_repo(mode="advisory"):
    """a repo whose ledger folder IS the work tree: scanner declared and committed, one clean scan, the ledger and
    the exceptions file committed -- the state in which pr-gate reads the security block CLEAR"""
    r = Proj(inrepo=True)
    r.set_security({"mode": mode, "scanners": {"secrets": r.report(gl_sarif([]), 0)}})
    git(r.ctl, "add", "uscha.config.json")
    git(r.ctl, "commit", "-q", "-m", "declare the scanner")
    r.run("security-scan")
    git(r.ctl, "add", "QA-LEDGER.json", "SECURITY-EXCEPTIONS.json")
    git(r.ctl, "commit", "-q", "-m", "the ledger and the exceptions")
    return r


def stale_blocked(s):
    return s.get("state") == "UNMEASURED" and bool(s.get("stale")) and s.get("pr_blocks") is True


AWS = "AKIAIOSFODNN7" + "EXAMPLE secret"


def put_ledger(path, doc):
    """write a ledger with its integrity seal recomputed, as an engine write would leave it"""
    body = dict((k, v) for k, v in doc.items() if k != "integrity")
    blob = json.dumps(body, sort_keys=True, ensure_ascii=False)
    doc["integrity"] = {"sha256": hashlib.sha256(blob.encode("utf-8")).hexdigest()}
    write(path, json.dumps(doc, indent=2, ensure_ascii=False))



V3_CRIT = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"
TS = "2026-11-30T00:00:00+00:00"


def osv_one(lock):
    v = {"schema_version": "1.7.3", "id": "GHSA-fixt-0001", "aliases": ["CVE-2026-0001"], "summary": "synthetic",
         "severity": [{"type": "CVSS_V3", "score": V3_CRIT}],
         "affected": [{"package": {"ecosystem": "npm", "name": "pkg-crit"},
                       "ranges": [{"type": "SEMVER", "events": [{"introduced": "0"}, {"fixed": "1.2.6"}]}]}]}
    p = {"package": {"name": "pkg-crit", "version": "1.0.0", "ecosystem": "npm"}, "vulnerabilities": [v],
         "groups": [{"ids": [v["id"], "CVE-2026-0001"], "aliases": ["CVE-2026-0001"], "max_severity": "9.8"}]}
    return {"results": [{"source": {"path": lock, "type": "lockfile"}, "packages": [p]}]}


def findings_repo():
    """a repo whose ledger folder IS the work tree, scanned with a secret scanner AND a dependency scanner that both
    found something: the scan records carry findings of both kinds, every shape the engine writes into them"""
    r = Proj(inrepo=True)
    write(os.path.join(r.ctl, "package-lock.json"), "{}" + NL)
    r.set_security({"mode": "advisory", "scanners": {"secrets": r.report(gl_sarif([GL1]), 1),
                                                      "dependencies": r.report(osv_one("package-lock.json"), 1)}})
    git(r.ctl, "add", ".")
    git(r.ctl, "commit", "-q", "-m", "declare the scanners")
    r.run("security-scan")
    return r


def fresh(s):
    return not s.get("stale")


def reload_ledger(r):
    with io.open(os.path.join(r.ctl, "QA-LEDGER.json"), encoding="utf-8") as fh:
        return json.load(fh)


# ---- AC-SEC-28: the ledger fields the stamp does not hash are validated by SHAPE ---------------------------------
def case28():
    notes, oks = [], []
    lp_of = lambda r: os.path.join(r.ctl, "QA-LEDGER.json")
    # what the engine really writes keeps the scan current: a record of readiness, scans with findings of both kinds
    r = clean_repo()
    r.run("readiness", "--record")
    r.run("readiness", "--record")
    s = r.sec()
    oks.append(s.get("state") == "CLEAR" and fresh(s))
    notes.append("readiness --record twice: %s / %s" % (s.get("state"), s.get("stale")))
    f = findings_repo()
    s = f.sec()
    oks.append(fresh(s) and len(s.get("secrets") or []) == 1)
    notes.append("scan records with findings: stale=%s" % s.get("stale"))
    f.run("readiness", "--record")
    f.run("security-scan")
    s = f.sec()
    oks.append(fresh(s))
    notes.append("rescan + readiness --record on findings: stale=%s" % s.get("stale"))
    # foreign content in an excluded field stales the scan
    good_measured = {"at": TS, "score": 50.0, "band": "IN PROGRESS", "acceptance_done": 0, "acceptance_total": 0,
                     "next": {"id": "AC-01", "text": "x"}, "repos": {"svc": {"phase": "build", "loops": 0,
                                                                          "stalled": False}}}

    def m_hist_str(d): d["readiness_history"] = [AWS]
    def m_hist_key(d): d["readiness_history"] = [{"at": TS, "score": 50.0, "note": AWS}]
    def m_hist_deep(d): d["readiness_history"] = [{"at": TS, "score": 50.0, "stale_discarded": {"count": 1, "reports": [AWS * 40]}}]
    def m_meas_key(d): d["measured"] = {"k": AWS}
    def m_meas_extra(d): d["measured"] = dict(good_measured, memo=AWS)
    def m_meas_text(d): d["measured"] = dict(good_measured, next={"id": "AC-01", "text": AWS * 40})
    def m_meas_repo(d): d["measured"] = dict(good_measured, repos={"svc": {"phase": AWS, "loops": 0, "stalled": False}})
    def m_updated(d): d["updated_at"] = AWS
    def m_scans_key(d): d["security_scans"][-1]["note"] = AWS
    def m_scans_reason(d): d["security_scans"][-1]["scanners"][0]["reason"] = AWS * 100
    def m_scans_finding(d): d["security_scans"][-1]["findings"] = [{"fingerprint": "ab" * 32, "kind": "secret", "rule": "r", "path": "p", "line": 1, "memo": AWS}]
    def m_scans_list(d): d["security_scans"].append(AWS)
    for name, mut in (("history element is a string", m_hist_str), ("history entry key", m_hist_key),
                      ("history long report", m_hist_deep), ("measured unknown key", m_meas_key),
                      ("measured extra key", m_meas_extra), ("measured long next text", m_meas_text),
                      ("measured repo phase", m_meas_repo), ("updated_at free text", m_updated),
                      ("scan record unknown key", m_scans_key), ("scan reason too long", m_scans_reason),
                      ("scan finding unknown key", m_scans_finding), ("scan list holds a string", m_scans_list)):
        r = clean_repo()
        doc = reload_ledger(r)
        mut(doc)
        put_ledger(lp_of(r), doc)
        s = r.sec()
        ok = bool(s.get("stale")) and s.get("pr_blocks") is True and "ledger" in (s.get("stale") or "")
        oks.append(ok)
        if not ok:
            notes.append("%s: %s / %s" % (name, s.get("state"), s.get("stale")))
    # a valid measured block of the shape the engine writes is not foreign
    r = clean_repo()
    doc = reload_ledger(r)
    doc["measured"] = good_measured
    put_ledger(lp_of(r), doc)
    s = r.sec()
    oks.append(fresh(s))
    notes.append("a well-shaped measured block: stale=%s" % s.get("stale"))
    # the seal object itself: an extra key in `integrity` is foreign (the seal hashes the body without it)
    r = clean_repo()
    doc = reload_ledger(r)
    doc["integrity"]["memo"] = AWS
    write(lp_of(r), json.dumps(doc, indent=2, ensure_ascii=False))
    s = r.sec()
    oks.append(stale_blocked(s))
    notes.append("integrity with a foreign key: %s" % bool(s.get("stale")))
    # committed, the same
    r = clean_repo()
    doc = reload_ledger(r)
    doc["readiness_history"] = [AWS]
    put_ledger(lp_of(r), doc)
    git(r.ctl, "add", "QA-LEDGER.json")
    git(r.ctl, "commit", "-q", "-m", "commit the history with the secret")
    oks.append(stale_blocked(r.sec()))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-29: salt and kdf of the exceptions file are validated by shape ---------------------------------------
def case29():
    notes, oks = [], []
    r = clean_repo()
    d = r.exfile()
    oks.append(bool(re.match(r"^[0-9a-f]{32}\Z", d.get("salt") or "")))
    notes.append("the engine's own salt: %s" % d.get("salt"))
    for name, patch in (("salt free text", {"salt": "ZZZsecret" + "ZZZ"}), ("salt AWS", {"salt": AWS}),
                        ("salt 31 hex", {"salt": "a" * 31}), ("salt 33 hex", {"salt": "a" * 33}),
                        ("salt upper hex", {"salt": "A" * 32}), ("salt not a string", {"salt": 12345}),
                        ("kdf free text", {"kdf": "AKIA" + "IOSFODNN7EXAMPLE"}), ("kdf prefix", {"kdf": "scrypt"}),
                        ("kdf not a string", {"kdf": ["x"]})):
        q = clean_repo()
        doc = q.exfile()
        doc.update(patch)
        write(q.excp, json.dumps(doc, indent=2))
        s = q.sec()
        ok = stale_blocked(s) and "exceptions" in (s.get("stale") or "")
        oks.append(ok)
        if not ok:
            notes.append("%s: %s / %s" % (name, s.get("state"), s.get("stale")))
    # both kdf names the engine knows are fine (a change of kdf moves fingerprints, not the stamp)
    for kdf in ("scrypt-n16384-r8-p1", "pbkdf2-sha256-600000"):
        q = clean_repo()
        doc = q.exfile()
        doc["kdf"] = kdf
        write(q.excp, json.dumps(doc, indent=2))
        s = q.sec()
        oks.append(fresh(s))
        notes.append("kdf %s: stale=%s" % (kdf, s.get("stale")))
    # a fresh salt written by the engine for a ledger with no exceptions file is accepted
    q = Proj(inrepo=True)
    q.set_security({"mode": "advisory", "scanners": {"secrets": q.report(gl_sarif([]), 0)}})
    git(q.ctl, "add", ".")
    git(q.ctl, "commit", "-q", "-m", "declare")
    q.run("security-scan")
    oks.append(fresh(q.sec()))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-30: a committed lock is exactly what the engine writes, or it counts ---------------------------------
def case30():
    notes, oks = [], []
    q = clean_repo()
    lock = os.path.join(q.ctl, "QA-LEDGER.json.lock")
    base = '{"pid": 4242, "command": "security-scan", "since": "2026-11-30T00:00:00+00:00"}'
    write(lock, base + NL)
    git(q.ctl, "add", "-f", "QA-LEDGER.json.lock")
    git(q.ctl, "commit", "-q", "-m", "a committed lock")
    q.run("security-scan")
    good = (base + NL, base, base.replace("4242", "7"), base.replace("security-scan", "test-run"),
            base.replace("00:00:00", "23:59:59"), "")
    for v in good:
        write(lock, v)
        s = q.sec()
        ok = fresh(s)
        oks.append(ok)
        if not ok:
            notes.append("engine shape refused: %r / %s" % (v[:60], s.get("stale")))
    bad = (
        ('{"pid": 1234567890, "command": "a9f86d081884c7d659a2feaa0c55ad015a3bf4f1", "since": "2026-01-01T00:00:00Z"}' + NL, "free command and Z"),
        (base.replace("security-scan", "a9f86d081884c7d659a2feaa0c55ad015a3bf4f1") + NL, "free command"),
        (base.replace("security-scan", "not-a-subcommand") + NL, "unknown command"),
        (base.replace("security-scan", "security-scans") + NL, "near-miss command"),
        (base.replace("+00:00", "Z") + NL, "since in Z form"),
        (base.replace("+00:00", ".123456+00:00") + NL, "since with microseconds"),
        (base.replace("2026-11-30T00:00:00+00:00", "2026-13-45T99:99:99+00:00") + NL, "since that is no date"),
        (base.replace("2026-11-30T00:00:00+00:00", "9999999999-0-0T0:0:0+00:00") + NL, "since out of shape"),
        (base.replace("4242", "12345678901") + NL, "pid of 11 digits"),
        (base.replace("4242", "0004242") + NL, "pid with leading zeros"),
        (base + NL + NL, "two trailing newlines"),
        (base + " " + NL, "trailing space"),
        (base + NL + "x", "trailing text"),
        (base.replace('"pid": 4242, "command": "security-scan"', '"command": "security-scan", "pid": 4242') + NL, "keys reordered"),
        (base.replace("}", ', "memo": "x"}') + NL, "an extra key"),
        (base.replace(", ", ",") + NL, "other whitespace"),
        (base + NL.replace(NL, chr(13) + NL), "CRLF"),
        (AWS + NL, "free text"),
    )
    for v, name in bad:
        write(lock, v)
        s = q.sec()
        ok = stale_blocked(s)
        oks.append(ok)
        if not ok:
            notes.append("%s accepted: %s / %s" % (name, s.get("state"), s.get("stale")))
    # the command set is the engine's own: every subcommand the parser knows is accepted, derived (not copied)
    fdir = tmp("u207f")
    sh(fdir, [sys.executable, ENG, "facts", "--out", os.path.join(fdir, "f.json")])
    try:
        with io.open(os.path.join(fdir, "f.json"), encoding="utf-8") as fh:
            subs = json.load(fh)["subcommands"]["list"]
    except (OSError, ValueError, KeyError, TypeError):
        subs = []
    oks.append(len(subs) > 20 and "test-run" in subs and "security-scan" in subs)
    for cmd in ("init", "log-step", "pr-gate", "readiness"):
        write(lock, base.replace("security-scan", cmd) + NL)
        oks.append(fresh(q.sec()))
    notes.append("%d subcommands known to the parser" % len(subs))
    return all(oks), "; ".join(notes)



# ---- AC-SEC-31: the docs claim exactly that, limits included -----------------------------------------------------
def case31():
    notes, oks = [], []
    acc = os.path.join(root, "ACCEPTANCE.md")
    if not os.path.isfile(acc) or not os.path.isdir(os.path.join(root, "docs")):
        return None, "the repo root is not here (extracted kit): UNMEASURED"

    def text(*parts):
        path = os.path.join(root, *parts)
        return io.open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
    need = (
        (("uscha-kit", "REFERENCE.md"), ("byte for byte", "shape the engine writes", "free-text leaf")),
        (("docs", "adr", "ADR-068-security-gate-secrets-supply-chain.md"), ("Third adversarial review", "byte for byte",
                                                                            "free-text leaf")),
        (("docs", "security-gate", "SPEC.md"), ("AC-SEC-28", "AC-SEC-31", "free-text leaf")),
        (("uscha-kit", "CHANGELOG-2.22.0.md"), ("third security review", "byte for byte", "free-text leaf")),
        (("ACCEPTANCE.md",), ("AC-SEC-28", "AC-SEC-29", "AC-SEC-30", "AC-SEC-31", "byte for byte", "free-text leaves")),
    )
    banned = ("holds only the engine's own", "holds only what the engine writes", "a command name and a time with no free text")
    miss = []
    for parts, subs in need:
        t = text(*parts)
        for s_ in subs:
            if s_ not in t:
                miss.append("%s lacks %r" % ("/".join(parts[-2:]), s_))
    for parts in (("uscha-kit", "REFERENCE.md"), ("docs", "security-gate", "SPEC.md"), ("ACCEPTANCE.md",),
                  ("uscha-kit", "CHANGELOG-2.22.0.md"), ("docs", "adr", "ADR-068-security-gate-secrets-supply-chain.md")):
        t = text(*parts)
        for b_ in banned:
            if b_ in t:
                miss.append("%s still says %r" % ("/".join(parts[-2:]), b_))
    # the engine's own docstring does not wrap mid-sentence any more
    eng = io.open(os.path.join(SK, "_qa_ledger_impl.py"), encoding="utf-8").read()
    if "because a committed lock is rewritten by every writer. `_is_ledger_footprint`" in eng:
        miss.append("the _sec_skip_factory docstring still has its line-wrap glitch")
    oks.append(not miss)
    notes.append("; ".join(miss) or "REFERENCE, the ADR, the SPEC, ACCEPTANCE and the changelog state the shape check, the exact lock and the limits")
    return all(oks), "; ".join(notes)



try:
    for key, fn in (("AC-SEC-28", case28), ("AC-SEC-29", case29), ("AC-SEC-30", case30),
                    ("AC-SEC-31", case31)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".security4-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T207_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
