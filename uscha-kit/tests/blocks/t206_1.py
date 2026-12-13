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
HOME_ISO = tempfile.mkdtemp(prefix="uscha-sec3-home-")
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
        self.root = tmp("u206p")
        self.ctl = os.path.join(self.root, "ctl")
        self.svc = self.ctl if inrepo else os.path.join(self.root, "svc")
        self.tools = tmp("u206t")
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


# ---- AC-SEC-22: a ledger-folder file counts unless it is an exact engine-written name AND not tracked --------
def case22():
    notes, oks = [], []
    r = clean_repo()
    s = r.sec()
    oks.append(s.get("state") == "CLEAR" and not s.get("stale"))
    notes.append("baseline: %s" % s.get("state"))
    names = ("QA-LEDGER.json.lock", "QA-LEDGER.json.x1y2z3w4.tmp",
             "QA-LEDGER.json.recovery-security-scan-20261130T000000Z-4242.json", "QA-LEDGER.json.evil.tmp",
             "QA-LEDGER.json.recovery-x")
    for n in names:
        q = clean_repo()
        write(os.path.join(q.ctl, n), AWS + NL)
        git(q.ctl, "add", "-f", n)
        git(q.ctl, "commit", "-q", "-m", "a file named like the footprint")
        s = q.sec()
        oks.append(stale_blocked(s))
        notes.append("%s committed: %s / %s" % (n, s.get("state"), bool(s.get("stale"))))
    # untracked, not the engine's shape: counts too
    q = clean_repo()
    write(os.path.join(q.ctl, "QA-LEDGER.json.evil.tmp"), AWS + NL)
    oks.append(stale_blocked(q.sec()))
    notes.append("untracked, not an engine name: %s" % oks[-1])
    # untracked and exactly what the engine writes: still not the tree under scan
    q = clean_repo()
    for n in ("QA-LEDGER.json.lock", "QA-LEDGER.json.x1y2z3w4.tmp",
              "QA-LEDGER.json.recovery-security-scan-20261130T000000Z-4242.json"):
        write(os.path.join(q.ctl, n), "x" + NL)
    s = q.sec()
    oks.append(s.get("state") == "CLEAR" and not s.get("stale"))
    notes.append("untracked engine names stay out: %s" % s.get("state"))
    # a COMMITTED lock that holds only what the engine writes into it (git add -A takes it) is rewritten by every
    # writer: it is not the tree under scan; the same file holding free text counts
    q = clean_repo()
    info = json.dumps({"pid": 4242, "command": "security-scan", "since": "2026-11-30T00:00:00+00:00"}) + NL
    write(os.path.join(q.ctl, "QA-LEDGER.json.lock"), info)
    git(q.ctl, "add", "-f", "QA-LEDGER.json.lock")
    git(q.ctl, "commit", "-q", "-m", "a committed lock")
    q.run("security-scan")
    write(os.path.join(q.ctl, "QA-LEDGER.json.lock"), info.replace("4242", "4243"))
    s = q.sec()
    oks.append(s.get("state") == "CLEAR" and not s.get("stale"))
    notes.append("a committed lock holding only the engine's own fields: %s" % s.get("state"))
    write(os.path.join(q.ctl, "QA-LEDGER.json.lock"), info.replace("security-scan", "security-scan\\n" + AWS))
    oks.append(stale_blocked(q.sec()))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-23: the ledger is hashed without its engine-written fields -----------------------------------------
def case23():
    notes, oks = [], []
    r = clean_repo()
    for argv in (["readiness"], ["pr-gate", "--cwd", r.ctl], ["doctor"], ["check-terminado"]):
        r.run(*argv)
        s = r.sec()
        oks.append(s.get("state") == "CLEAR" and not s.get("stale"))
        notes.append("%s then pr-gate: %s" % (argv[0], s.get("state")))
    # a plain rescan does not stale itself either
    r.run("security-scan")
    s = r.sec()
    oks.append(s.get("state") == "CLEAR" and not s.get("stale"))
    lp = os.path.join(r.ctl, "QA-LEDGER.json")
    with io.open(lp, encoding="utf-8") as fh:
        doc = json.load(fh)
    # engine-written fields may move without a rescan
    doc["readiness_history"] = list(doc.get("readiness_history") or []) + [{"at": "2026-11-30T00:00:00+00:00", "score": 50.0}]
    doc["security_scans"][-1]["wall_ms"] = 12345
    put_ledger(lp, doc)
    s = r.sec()
    oks.append(s.get("state") == "CLEAR" and not s.get("stale"))
    notes.append("engine-written fields edited: %s" % s.get("state"))
    # a secret added anywhere else in the ledger stales the scan
    doc["scratch_note"] = AWS
    put_ledger(lp, doc)
    s = r.sec()
    oks.append(stale_blocked(s) and "ledger" in (s.get("stale") or ""))
    notes.append("a secret in the ledger: %s" % s.get("stale"))
    git(r.ctl, "add", "QA-LEDGER.json")
    git(r.ctl, "commit", "-q", "-m", "commit the ledger with the secret")
    s = r.sec()
    oks.append(stale_blocked(s) and "ledger" in (s.get("stale") or ""))
    notes.append("the same, committed: %s" % s.get("stale"))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-24: the exceptions file is hashed without salt, kdf and the entries' own fields -----------------
def case24():
    notes, oks = [], []
    r = clean_repo()
    entry = dict(GOOD, fingerprint="ab" * 32)
    # the normal workflow: entries are edited after the scan without a rescan
    r.exc([entry])
    s = r.sec()
    oks.append(s.get("state") == "CLEAR" and not s.get("stale"))
    notes.append("entries edited: %s" % s.get("state"))
    # an unknown top-level field with a secret stales
    keep = r.exfile()
    keep["note"] = AWS
    write(r.excp, json.dumps(keep, indent=2))
    s = r.sec()
    oks.append(stale_blocked(s) and "exceptions" in (s.get("stale") or ""))
    notes.append("unknown top-level field: %s" % s.get("stale"))
    # so does an unknown field inside an entry
    keep = r.exfile()
    keep.pop("note", None)
    keep["exceptions"] = [dict(entry, memo=AWS)]
    write(r.excp, json.dumps(keep, indent=2))
    s = r.sec()
    oks.append(stale_blocked(s) and "exceptions" in (s.get("stale") or ""))
    notes.append("unknown entry field: %s" % s.get("stale"))
    # and the same when committed
    git(r.ctl, "add", "SECURITY-EXCEPTIONS.json")
    git(r.ctl, "commit", "-q", "-m", "commit the exceptions with the secret")
    s = r.sec()
    oks.append(stale_blocked(s))
    # a bare-list file: an entry's unknown field stales too
    q = clean_repo()
    write(q.excp, json.dumps([dict(entry, memo=AWS)], indent=2))
    s = q.sec()
    oks.append(stale_blocked(s))
    notes.append("bare list, unknown entry field: %s" % bool(s.get("stale")))
    return all(oks), "; ".join(notes)


# ---- AC-SEC-25: a secret survives a renamed or broken scanner until a measured secret scan clears it -----------
def case25():
    notes, oks = [], []
    p = Proj()
    p.set_security({"mode": "advisory", "scanners": {"secrets": p.report(gl_sarif([GL1]), 1)}})
    p.run("security-scan")
    # renamed and broken: the secret stays, in advisory mode too
    p.set_security({"mode": "advisory", "scanners": {"secrets2": p.report(None, 0)}})
    rc, doc, err = p.jrun("security-scan", "--json")
    s = p.sec()
    oks.append(len((doc or {}).get("secrets") or []) == 1 and s.get("pr_blocks") is True and rc == 1)
    notes.append("renamed + broken: rc=%s blocks=%s" % (rc, s.get("pr_blocks")))
    p.run("security-scan")
    oks.append(p.sec().get("pr_blocks") is True and len(p.sec().get("secrets") or []) == 1)
    notes.append("and again: %s" % oks[-1])
    # a measured, clean secret scan under any name clears it
    p.set_security({"mode": "advisory", "scanners": {"secrets3": p.report(gl_sarif([]), 0)}})
    rc, doc, err = p.jrun("security-scan", "--json")
    s = p.sec()
    oks.append(rc == 0 and not (doc or {}).get("secrets") and s.get("pr_blocks") is False)
    notes.append("measured clean scan clears it: rc=%s" % rc)
    # two scanners: the failing one keeps its own findings while the other measures
    q = Proj()
    q.set_security({"mode": "advisory", "scanners": {"a": q.report(gl_sarif([]), 0),
                                                      "b": q.report(gl_sarif([GL1]), 1)}})
    q.run("security-scan")
    q.set_security({"mode": "advisory", "scanners": {"a": q.report(gl_sarif([]), 0), "b": q.report(None, 0)}})
    q.run("security-scan")
    s = q.sec()
    oks.append(s.get("pr_blocks") is True and len(s.get("secrets") or []) == 1)
    notes.append("scanner b broken, a clean: %s" % oks[-1])
    # an osv-only declaration measured ok is not a secret scan: it clears nothing
    o = Proj()
    o.set_security({"mode": "advisory", "scanners": {"secrets": o.report(gl_sarif([GL1]), 1)}})
    o.run("security-scan")
    o.set_security({"mode": "advisory", "scanners": {"deps": o.report({"results": []}, 0)}})
    o.run("security-scan")
    s = o.sec()
    oks.append(s.get("pr_blocks") is True and len(s.get("secrets") or []) == 1)
    notes.append("an osv scan does not clear a secret: %s" % oks[-1])
    return all(oks), "; ".join(notes)


# ---- AC-SEC-26: accepted_on is mandatory on an exception ----------------------------------------------------
def case26():
    notes, oks = [], []
    p = Proj()
    p.set_security({"mode": "advisory", "scanners": {"secrets": p.report(gl_sarif([GL1]), 1)}})
    p.run("security-scan")
    fp = fp_secret(p, GL1[0], GL1[1], GL1[3])
    base = dict(GOOD, fingerprint=fp)
    bare = dict((k, v) for k, v in base.items() if k != "accepted_on")
    p.exc([bare])
    s = p.sec()
    ign = (s.get("exceptions") or {}).get("ignored") or []
    oks.append(s.get("pr_blocks") is True and any("accepted_on" in (i.get("reason") or "") for i in ign)
               and not s.get("excepted"))
    notes.append("without accepted_on: blocks=%s ignored=%d" % (s.get("pr_blocks"), len(ign)))
    rr, o, e = p.run("readiness")
    oks.append("accepted_on" in o)
    p.exc([dict(base, accepted_on=iso(-3))])
    s = p.sec()
    oks.append(s.get("pr_blocks") is False and fp in (s.get("excepted") or []))
    p.exc([dict(base, accepted_on="")])
    oks.append(p.sec().get("pr_blocks") is True)
    p.exc([dict(base, accepted_on=iso(-100), expires=iso(30))])
    oks.append(p.sec().get("pr_blocks") is True)
    notes.append("dated entries: counts, empty blocks, 100 days old lapses")
    return all(oks), "; ".join(notes)


# ---- AC-SEC-27: the nits -- no system temp, a bounded fingerprinting, honest limits --------------------------
def case27():
    notes, oks = [], []
    # an unwritable .uscha: the scanner reads UNMEASURED and the system temp gets no report folder
    priv = tmp("u206tmp")
    env = dict(ENV, TMPDIR=priv, TEMP=priv, TMP=priv)
    p = Proj()
    p.set_security({"mode": "advisory", "scanners": {"secrets": p.report(gl_sarif([GL1]), 1)}})
    write(os.path.join(p.ctl, ".uscha"), "not a folder" + NL)
    rc, out, err = p.run("security-scan", "--json", env=env)
    try:
        doc = json.loads(out)
    except ValueError:
        doc = {}
    sc = (doc.get("scanners") or [{}])[0]
    left = [n for n in os.listdir(priv) if n.startswith("uscha-sec-")]
    oks.append(sc.get("status") == "unmeasured" and ".uscha" in (sc.get("reason") or "") and not left
               and not doc.get("secrets"))
    notes.append("unwritable .uscha: %s, system temp holds %d" % (sc.get("status"), len(left)))
    # the fingerprinting of secrets is inside the scanner's budget
    q = Proj()
    items = [("generic-api-key", "config/f%d.env" % i, 1, SECRET + str(i), "a" * 40, None) for i in range(300)]
    q.set_security({"mode": "advisory", "timeout_s": 2, "scanners": {"secrets": q.report(gl_sarif(items), 1)}})
    t0 = time.time()
    rc, doc, err = q.jrun("security-scan", "--json")
    took = time.time() - t0
    sc = ((doc or {}).get("scanners") or [{}])[0]
    oks.append(sc.get("status") == "unmeasured" and "timeout" in (sc.get("reason") or "").lower() and took < 30)
    notes.append("300 secrets, 2s budget: %s in %.1fs (%s)" % (sc.get("status"), took, sc.get("reason")))
    # the limits are written down
    acc = os.path.join(root, "ACCEPTANCE.md")
    if not os.path.isfile(acc) or not os.path.isdir(os.path.join(root, "docs")):
        return None, "the repo root is not here (extracted kit): UNMEASURED"

    def text(*parts):
        path = os.path.join(root, *parts)
        return io.open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
    need = (
        (("uscha-kit", "REFERENCE.md"), ("engine-written fields", "unsalted", "local `main`", "does not track",
                                         "accepted_on is mandatory")),
        (("docs", "adr", "ADR-068-security-gate-secrets-supply-chain.md"), ("second adversarial review", "accepted_on")),
        (("docs", "security-gate", "SPEC.md"), ("AC-SEC-22", "AC-SEC-27")),
        (("uscha-kit", "CHANGELOG-2.22.0.md"), ("second adversarial review", "mandatory")),
        (("uscha-kit", ".claude", "skills", "uscha-devloop", "references", "security-gate.md"), ("accepted_on",)),
    )
    banned = ("today when absent", "today when it names none")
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
    atxt = text("ACCEPTANCE.md")
    for i in range(22, 28):
        if "AC-SEC-%02d" % i not in atxt:
            miss.append("ACCEPTANCE.md lacks AC-SEC-%02d" % i)
    oks.append(not miss)
    notes.append("; ".join(miss) or "the limits are in REFERENCE, the ADR, the SPEC and the changelog")
    return all(oks), "; ".join(notes)


try:
    for key, fn in (("AC-SEC-22", case22), ("AC-SEC-23", case23), ("AC-SEC-24", case24), ("AC-SEC-25", case25),
                    ("AC-SEC-26", case26), ("AC-SEC-27", case27)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".security3-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T206_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
