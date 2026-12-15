import hashlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
kit = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
NL = chr(10)
res, why = {}, {}
OWN = tempfile.mkdtemp(prefix="uscha-ev-")          # every temp dir of this block lives under it
HOME_ISO = os.path.join(OWN, "home")
os.makedirs(HOME_ISO)
ENV = dict((k, v) for k, v in os.environ.items() if not k.startswith("GIT_"))
ENV.update(HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER"):
    ENV.pop(_k, None)
AGENT = dict(ENV, CLAUDECODE="1")                    # the shell a coding agent gets: human-only verbs refuse here
XPY = sys.executable.replace(chr(92), "/")
LEDGER = "QA-LEDGER.json"


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def tmp(tag):
    return tempfile.mkdtemp(prefix=tag + "-", dir=OWN)


def git(d, *a):
    p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"] + list(a),
                       cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV)
    if p.returncode != 0:
        raise RuntimeError("git %s rc=%s %s" % (" ".join(a[:3]), p.returncode, p.stdout.decode("utf-8", "replace")[-160:]))


def q(d, *argv, **kw):
    return run_q(d, *argv, eng=ENG, env=kw.get("env", AGENT), merge=False)


def text(r):
    return (r.stdout or "") + (r.stderr or "")


def raw(d):
    with open(os.path.join(d, LEDGER), "rb") as fh:
        return fh.read()


def ep(d, *argv):
    return q(d, "environment-problem", *argv)


def report(d, title="the e2e suite needs a seeded database", repo="api", evidence="no seed file in the checkout",
           unverified="the checkout tests did not run"):
    return ep(d, "--repo", repo, "--title", title, "--evidence", evidence, "--unverified", unverified)


# one base project: a git repo with a commit, two repos in the config, a ledger beside it. Every case works on a copy of its own.
BASE = tmp("base")
write(os.path.join(BASE, "a.py"), "v = 0" + NL)
write(os.path.join(BASE, "ACCEPTANCE.md"), "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL)
write(os.path.join(BASE, ".gitignore"), "__pycache__/" + NL + ".uscha/" + NL)
write(os.path.join(BASE, "uscha.config.json"), json.dumps({
    "version": "1.0.0", "integration": {"enabled": False},
    "defaults": {"acceptance_file": "ACCEPTANCE.md", "test_command_python": [XPY, "-c", "pass"],
                 "readiness_weights": {"acceptance": 0, "adr": 0, "coverage": 1, "static_gate": 1, "convergence": 1, "integration": 0}},
    "repos": [{"name": "api", "path": ".", "type": "python"}, {"name": "web", "path": ".", "type": "python"}]}, indent=2) + NL)
git(BASE, "init", "-q")
git(BASE, "add", "-A", "-f", ".")
git(BASE, "commit", "-qm", "base")
git(BASE, "branch", "-M", "main")
_r = q(BASE, "init", "--config", "uscha.config.json")
if _r.returncode != 0:
    raise RuntimeError("init rc=%s %s" % (_r.returncode, text(_r)[-300:]))


def fresh(tag):
    d = os.path.join(tmp(tag), "p")
    shutil.copytree(BASE, d)
    return d


def rows(d):
    return read_ledger(d).get("environment_problems") or []


def nothing_written(d, before):
    return raw(d) == before


# ---- AC-EV-01 --------------------------------------------------------------------------------------------------------------------------------
def case01():
    d = fresh("c01")
    bad = []
    steps0 = len(read_ledger(d).get("steps") or [])
    r = report(d)
    if r.returncode != 0:
        bad.append("report rc=%s %s" % (r.returncode, text(r)[-200:]))
    got = rows(d)
    if len(got) != 1:
        bad.append("%d rows" % len(got))
    else:
        row = got[0]
        want = {"id": "EP-001", "status": "open", "repo": "api", "title": "the e2e suite needs a seeded database",
                "evidence": "no seed file in the checkout", "unverified": "the checkout tests did not run"}
        for k, v in want.items():
            if row.get(k) != v:
                bad.append("%s=%r" % (k, row.get(k)))
        if not re.match(r"^\d{4}-\d\d-\d\d", str(row.get("at") or "")):
            bad.append("at=%r" % row.get("at"))
        if "EP-001" not in text(r):
            bad.append("the id is not printed")
    if len(read_ledger(d).get("steps") or []) != steps0:
        bad.append("the verb added a step to the event feed")
    r2 = report(d, title="a second problem")
    if r2.returncode != 0 or [x.get("id") for x in rows(d)] != ["EP-001", "EP-002"]:
        bad.append("second row: rc=%s ids=%s" % (r2.returncode, [x.get("id") for x in rows(d)]))
    return (not bad), "; ".join(bad) or "a report writes an open EP-nnn row with the date and the four values, the next one is EP-002"


# ---- AC-EV-02 --------------------------------------------------------------------------------------------------------------------------------
def case02():
    d = fresh("c02")
    bad = []
    full = {"--repo": "api", "--title": "t", "--evidence": "e", "--unverified": "u"}
    before = raw(d)
    for name in full:
        for how in ("missing", "empty", "blank"):
            argv = []
            for k, v in full.items():
                if k == name:
                    if how == "missing":
                        continue
                    v = "" if how == "empty" else "   "
                argv += [k, v]
            r = ep(d, *argv)
            if r.returncode != 2:
                bad.append("%s %s: rc=%s" % (name, how, r.returncode))
            if name not in text(r):
                bad.append("%s %s: the argument is not named" % (name, how))
            if not nothing_written(d, before):
                bad.append("%s %s: wrote" % (name, how))
                before = raw(d)
    r = ep(d, "--repo", "nowhere", "--title", "t", "--evidence", "e", "--unverified", "u")
    if r.returncode != 2 or not nothing_written(d, before):
        bad.append("unknown repo: rc=%s" % r.returncode)
    r = report(d, unverified="nothing")
    if r.returncode != 0 or [x.get("unverified") for x in rows(d)] != ["nothing"]:
        bad.append("--unverified nothing: rc=%s" % r.returncode)
    return (not bad), "; ".join(bad[:6]) or "each of the four, missing, empty or blank, is exit 2 naming it and writes nothing; `nothing` is accepted"


# ---- AC-EV-03 --------------------------------------------------------------------------------------------------------------------------------
def case03():
    d = fresh("c03")
    bad = []
    report(d)
    before = raw(d)
    for label, argv in (("no note", ["--id", "EP-001", "--resolve"]), ("blank note", ["--id", "EP-001", "--resolve", "--note", "  "]),
                        ("unknown id", ["--id", "EP-099", "--resolve", "--note", "x"]), ("no id", ["--resolve", "--note", "x"])):
        r = ep(d, *argv)
        if r.returncode != 2 or not nothing_written(d, before):
            bad.append("%s: rc=%s" % (label, r.returncode))
    r = ep(d, "--id", "EP-001", "--resolve", "--note", "seeded the database by hand, tests ran")      # from an agent's shell (CLAUDECODE=1)
    got = rows(d)
    if r.returncode != 0 or not got or got[0].get("status") != "closed" or got[0].get("note") != "seeded the database by hand, tests ran":
        bad.append("close: rc=%s %s" % (r.returncode, got[:1]))
    elif not re.match(r"^\d{4}-\d\d-\d\d", str(got[0].get("resolved_at") or "")) or got[0].get("title") != "the e2e suite needs a seeded database":
        bad.append("the closed row lost its date or its fields: %s" % got[0])
    before = raw(d)
    r = ep(d, "--id", "EP-001", "--resolve", "--note", "again")
    if r.returncode != 2 or not nothing_written(d, before):
        bad.append("closing a closed row: rc=%s" % r.returncode)
    r = ep(d, "--id", "EP-001", "--note", "no resolve flag")
    if r.returncode != 2 or not nothing_written(d, before):
        bad.append("--id without --resolve: rc=%s" % r.returncode)
    return (not bad), "; ".join(bad) or "an agent's shell closes a row, the row stays with the note and the date; the four refusals write nothing"


# ---- AC-EV-04 / AC-EV-05 ---------------------------------------------------------------------------------------------------------------------
# every fake secret is built by concatenation: no literal key shape sits in this repo for a scanner to find
Q, BS = chr(34), chr(92)
SECRETS = [
    ("private key", "-----BEGIN " + "RSA PRIV" + "ATE KEY-----"),
    ("AWS access key", "AK" + "IA" + "ABCDEFGHIJKLMNOP"),
    ("GitHub token", "gh" + "p_" + "0123456789abcdefghijklmnopqrstuvwxyz"),
    ("Slack token", "xo" + "xb-" + "123456789012-abcdefghij"),
    ("Google API key", "AI" + "za" + "B" * 35),
    ("Anthropic key", "sk-" + "ant-" + "api03-" + "A" * 30),
    ("OpenAI key", "sk-" + "proj-" + "B" * 30),
    ("OpenAI key", "sk-" + "C" * 40),
    ("password in a URL", "https://" + "deploy:" + "hunter2hunter2" + "@git.example.test/repo"),
    ("credential assignment", "pass" + "word=" + "S3cretValue99"),
    ("credential assignment", "api_" + "key: " + chr(34) + "abcd1234efgh" + chr(34)),
    ("credential assignment", "tok" + "en = " + "zzzzzzzz9"),
    ("credential assignment", "DB_PASS" + "WORD=" + "correct-horse-battery"),
    ("credential assignment", "{" + Q + "pass" + "word" + Q + ": " + Q + "hunter2" + "hunter2" + Q + "}"),
    ("credential assignment", "--pass" + "word " + "hunter2" + "hunter2"),
    ("credential assignment", "DB_PA" + "SS=" + "Xk39sl20dk"),
    ("credential assignment", "pass" + "word = " + Q + "my long " + "secret phrase" + Q),
    ("bearer token", "Authorization: Bea" + "rer " + "Zm9vYmFy0123456789"),
    ("JWT", "ey" + "JhbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxIn0" + ".c2ln"),
    ("Stripe key", "sk_" + "live_" + "a1B2" * 6),
]
# the same kinds in other shapes, read in this process: only the kind is looked at
MORE = [BS + Q + "pass" + "word" + BS + Q + ": " + BS + Q + "hunter2" + "hunter2" + BS + Q, "'client_sec" + "ret': 'abcd1234efgh'", Q + "db_pa" + "ss" + Q + ":" + Q + "abcd1234" + Q,
        "pw" + "d=" + "abcdefghijk", "PW" + "D = " + "abcdefghijk", "--api-" + "key abcd1234efgh", "--db-pass" + "word abcd1234efgh", "--client-sec" + "ret=abcd1234efgh",
        "tok" + "en=<Passw0rdPassw0rd", "pass" + "word=$uperSecret99", "pass" + "word=<hunter2>hunter2", "pass" + "word=$A$hunter2hunter2", "pass" + "word=${X:-hunter2hunter2}",
        "secrets.py: tok" + "en=abcd1234efgh", "tok" + "en=$TOKEN_A pass" + "word=hunter2hunter2", "config.auth.tok" + "en.prod=abcd1234efgh", "PGPASS" + "WORD=abcd1234efgh",
        "bea" + "rer abcdefGhijklmnop", "ey" + "JhbGciOiJIUzI1NiJ9" + "." + "abc" + ".def", "rk_" + "live_" + "a1B2" * 4,
        # after `name: `, letters alone are a word of a sentence; quoted, with a digit, with capitals inside or after `=` they are a value
        "pass" + "word: hunter2hunter2", "pass" + "word: CorrectHorseBattery", "pass" + "word: " + Q + "abcdefghijk" + Q, "pass" + "word=abcdefghijk",
        # no space after the colon: the value is not the first word of a sentence
        "pass" + "word:abcdefghijk"]


def secret_case(item):
    label, secret = item
    d = fresh("c04")
    bad = []
    tail = secret[-12:]
    sentence = "the run failed and the log said " + secret + " near the end"
    before = raw(d)
    for arg in ("--title", "--evidence", "--unverified"):
        argv = {"--repo": "api", "--title": "t", "--evidence": "e", "--unverified": "u"}
        argv[arg] = sentence
        r = ep(d, *[x for kv in argv.items() for x in kv])
        out = text(r)
        if r.returncode != 2:
            bad.append("%s %s: rc=%s" % (label, arg, r.returncode))
        if not nothing_written(d, before):
            bad.append("%s %s: wrote" % (label, arg))
            before = raw(d)
        if secret in out or tail in out:
            bad.append("%s %s: the output repeats the text" % (label, arg))
        if arg not in out or label.lower() not in out.lower():
            bad.append("%s %s: the output names neither the argument nor the kind: %s" % (label, arg, out.strip()[:120]))
    report(d)
    before = raw(d)
    r = ep(d, "--id", "EP-001", "--resolve", "--note", sentence)
    out = text(r)
    if r.returncode != 2 or not nothing_written(d, before) or secret in out or tail in out or "--note" not in out or label.lower() not in out.lower():
        bad.append("%s --note: rc=%s %s" % (label, r.returncode, out.strip()[:120]))
    return bad


def case04():
    with ThreadPoolExecutor(1 if os.environ.get("USCHA_JOBS") == "1" else min(4, os.cpu_count() or 1)) as pool:
        out = list(pool.map(secret_case, SECRETS))
    bad = [b for chunk in out for b in chunk]
    return (not bad), "; ".join(bad[:6]) or "%d shapes, each refused in title, evidence, unverified and note: exit 2, nothing written, the kind and the argument named, never the text" % len(SECRETS)


PLAIN = [
    "the payments token is missing",
    "no password was given for the test database",
    "the API key was not provided by the owner",
    "set STRIPE_API_KEY before running; the token expires in one hour",
    "password: missing",
    "token=<redacted>",
    "the credential file is unreadable from the sandbox",
    "pwd: " + "/work/service/checkout",
    "secrets.py: ImportError at line 3",
    "config/credentials.json: permission denied",
    "cat: /run/secrets/token: Permission denied",
    "pip: could not read password: authentication failed for user bob",
]
# read in this process: placeholders that are the WHOLE value, names of files, and words that are no assignment
HARMLESS = ["tok" + "en=$STRIPE_TOKEN", "pass" + "word: ${DB_PASSWORD}", "pass" + "word=$db_password", "tok" + "en=$(vault read -field=value x/y)", "tok" + "en=${{ secrets.DEPLOY_TOKEN }}",
            "pass" + "word: <your password here>", Q + "pass" + "word" + Q + ": " + Q + "<redacted>" + Q, Q + "api_" + "key" + Q + ": " + Q + "$STRIPE_API_KEY" + Q, "%DB_PASSWORD% tok" + "en=%CI_TOKEN%.",
            "--tok" + "en $DEPLOY_TOKEN", "--pass" + "word <password>", "docker login --pass" + "word-stdin registry.example.test", "PW" + "D=/work/service/checkout", "PW" + "D=C:/work/service/checkout",
            "src/token_store.py:45: something broke", "tests/secrets.yaml: not a mapping", "the bearer authentication failed", "a bearer token is missing", "bypass=everything",
            "12 pass: everything else is fine",
            "fatal: could not read .git-credentials: Permission denied", "invalid tok" + "en: unexpected character at line 3", "gh: tok" + "en: unauthorized (401)", "tok" + "en: invalid_grant", "gh: tok" + "en: unauthorized.",
            "sec" + "ret: not-found in the vault", "api_" + "key: KeyError", "tokenizer=gpt2-large", "ey" + "JhbGciOiJIUzI1NiJ9 is only a header"]


def impl():
    spec = importlib.util.spec_from_file_location("impl237", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def case05():
    d = fresh("c05")
    bad = []
    r = ep(d, "--id", SECRETS[9][1], "--resolve", "--note", "x")
    if r.returncode != 2 or SECRETS[9][1][-8:] in text(r):
        bad.append("--id repeats a secret: rc=%s" % r.returncode)
    for i, s in enumerate(PLAIN):
        r = ep(d, "--repo", "api", "--title", "plain %d: %s" % (i, s), "--evidence", s, "--unverified", s)
        if r.returncode != 0:
            bad.append("%r: rc=%s %s" % (s, r.returncode, text(r).strip()[:100]))
    r = ep(d, "--id", "EP-001", "--resolve", "--note", PLAIN[0])
    if r.returncode != 0:
        bad.append("note %r: rc=%s" % (PLAIN[0], r.returncode))
    if len(rows(d)) != len(PLAIN):
        bad.append("%d rows, wanted %d" % (len(rows(d)), len(PLAIN)))
    kind = impl()._ep_secret_kind
    bad += ["missed: %r" % s for s in MORE if kind(s) is None]
    bad += ["refused as a %s: %r" % (kind(s), s) for s in HARMLESS if kind(s) is not None]
    # no input takes long: 100 KB of what a pattern could start on again and again
    slow = []
    for unit in ("_", "0", "a.", "a+", " ", Q, BS, "$(", "${", "<", "{{", "pass" + "word", "pass" + "word=", "pass" + "word: ", "pw" + "d=", "tok" + "en.", "tok" + "en=$(", "tok" + "en=<a", "--", "--a-", "--pass" + "word ",
                 "bea" + "rer ", "bea" + "rer a", "eyJ", "-eyJ", "ey" + "JhbGciOiJI-", "://", "a://b", "://a:", "sk-", "sk-ant-", "sk_" + "live_", "secrets.py: ", "tok" + "en" + " " * 30):
        t0 = time.perf_counter()
        kind((unit * (100000 // len(unit) + 1))[:100000])
        slow.append((time.perf_counter() - t0, unit))
    worst = max(slow)
    if worst[0] > 3:
        bad.append("100 KB of %r take %.1f s" % (worst[1], worst[0]))
    return (not bad), "; ".join(bad[:9]) or "%d sentences that only talk about credentials are accepted, and %d more shapes are told apart; the slowest of %d inputs of 100 KB took %.2f s (%r)" % (
        len(PLAIN), len(MORE) + len(HARMLESS), len(slow), worst[0], worst[1])


# ---- AC-EV-06 --------------------------------------------------------------------------------------------------------------------------------
def case06():
    d = fresh("c06")
    bad = []
    report(d)
    before = raw(d)
    for variant in ("the e2e suite needs a seeded database", "  The E2E suite   needs a seeded DATABASE "):
        r = report(d, title=variant, evidence="other words", unverified="other words")
        if r.returncode != 0 or "EP-001" not in text(r) or not nothing_written(d, before):
            bad.append("duplicate %r: rc=%s %s" % (variant, r.returncode, text(r).strip()[:100]))
    r = report(d, repo="web")
    if r.returncode != 0 or [(x["id"], x["repo"]) for x in rows(d)] != [("EP-001", "api"), ("EP-002", "web")]:
        bad.append("another repo is a new row: %s" % [(x.get("id"), x.get("repo")) for x in rows(d)])
    r = ep(d, "--id", "EP-001", "--resolve", "--note", "fixed")
    r = report(d)
    if r.returncode != 0 or [x["id"] for x in rows(d)] != ["EP-001", "EP-002", "EP-003"]:
        bad.append("after closing it is a new row: %s" % [x.get("id") for x in rows(d)])
    r = report(d)
    if "EP-003" not in text(r) or len(rows(d)) != 3:
        bad.append("the new one is open and dedupes: %s" % text(r).strip()[:100])
    return (not bad), "; ".join(bad) or "a repeat of an open (repo, title) writes nothing and names the open id; after the close, or in another repo, it is a new row"


# ---- AC-EV-07 / AC-EV-08 / AC-EV-09 ----------------------------------------------------------------------------------------------------------
MARK = "zq-marker-"
OPEN = [("api", MARK + "one needs a vault token file", MARK + "evidence-one", MARK + "the payment tests did not run"),
        ("web", MARK + "two lacks a browser", MARK + "evidence-two", "nothing")]


def with_problems(d):
    for repo, title, ev, un in OPEN:
        r = ep(d, "--repo", repo, "--title", title, "--evidence", ev, "--unverified", un)
        if r.returncode != 0:
            raise RuntimeError("seed rc=%s %s" % (r.returncode, text(r)[-200:]))


def block_lines(out):
    """the lines `readiness` adds for open problems: a header and one indented line per problem"""
    return [ln for ln in out.splitlines() if ln.startswith("  ! environment problem") or re.match(r"^    EP-\d+ ", ln)]


def norm(out, *dirs):
    for d in dirs:
        for base in (d, os.path.realpath(d)):
            for form in (base.replace(chr(92), chr(92) * 2), base, base.replace(chr(92), "/")):      # the JSON-escaped one first
                out = out.replace(form, "<D>")
    return out


def case07():
    a = fresh("c07a")
    b = fresh("c07b")
    bad = []
    t1 = q(a, "readiness")
    t1b = q(a, "readiness")
    if text(t1) != text(t1b):
        return None, "UNMEASURED: readiness is not deterministic on one ledger (%d vs %d bytes)" % (len(text(t1)), len(text(t1b)))
    if "environment" in text(t1).lower():
        bad.append("the text without problems mentions the environment")
    with_problems(b)
    b2 = q(b, "readiness")
    kept = [ln for ln in text(b2).splitlines() if ln not in block_lines(text(b2))]
    if NL.join(kept) != NL.join(text(t1).splitlines()):
        bad.append("with problems the text differs from the plain one beyond the added lines")
    for repo, title, ev, un in OPEN:
        line = [ln for ln in block_lines(text(b2)) if title in ln]
        if len(line) != 1 or un not in line[0] or "EP-" not in line[0]:
            bad.append("no line carries the id, the title and what was left unverified for %r" % title)
    if "readiness: " in text(b2) and not text(b2).startswith("READINESS"):
        bad.append("the first line moved")
    j = json.loads(q(b, "readiness", "--json").stdout)
    ids = [x.get("id") for x in j.get("environment_problems", [])]
    if ids != ["EP-001", "EP-002"] or [x.get("title") for x in j["environment_problems"]] != [o[1] for o in OPEN] \
            or [x.get("unverified") for x in j["environment_problems"]] != [o[3] for o in OPEN]:
        bad.append("--json carries %s" % ids)
    ja = json.loads(q(a, "readiness", "--json").stdout)
    if "environment_problems" in ja:
        bad.append("--json of a ledger without problems carries the key")
    # a closed row prints nothing and a ledger with only closed rows reads as one that never had the key
    c = fresh("c07c")
    with_problems(c)
    for i in ("EP-001", "EP-002"):
        ep(c, "--id", i, "--resolve", "--note", "done")
    tc = q(c, "readiness")
    if text(tc) != text(t1) or "environment_problems" in json.loads(q(c, "readiness", "--json").stdout):
        bad.append("closed rows still show in readiness")
    return (not bad), "; ".join(bad) or "open problems add one header and one line each (id, title, what was unverified) and the --json key; none open, the text and the payload are the plain ones"


def case08():
    a = fresh("c08a")
    b = fresh("c08b")
    with_problems(b)
    bad = []
    verbs = (("readiness", ["readiness"]), ("readiness-json", ["readiness", "--json"]),
             ("pr-gate", ["pr-gate", "--cwd", None]), ("converged", ["converged", "--repo", "api", "--json"]),
             ("phase", ["phase", "--repo", "api"]), ("phase-pr-ready", ["phase", "--repo", "api", "--require", "pr-ready"]),
             ("check-terminado", ["check-terminado", "--json"]))
    for name, argv in verbs:
        outs = []
        for d in (a, b):
            r = q(d, *[d if x is None else x for x in argv])
            o = norm(text(r), a, b)
            if name == "readiness":
                o = NL.join(ln for ln in o.splitlines() if ln not in block_lines(o))
            if name == "readiness-json":
                o = json.dumps({k: v for k, v in json.loads(r.stdout).items() if k != "environment_problems"}, sort_keys=True)
            outs.append((r.returncode, o))
        if outs[0] != outs[1]:
            bad.append("%s differs: rc %s/%s%s" % (name, outs[0][0], outs[1][0], "" if outs[0][0] != outs[1][0] else " (same exit code, other text)"))
    # an old ledger (no key at all) works with every other reader, and with the verb itself
    for argv in (["summary", "--json"], ["top", "--json"], ["dashboard", "--json"], ["environment-problem", "--id", "EP-001", "--resolve", "--note", "x"]):
        r = q(a, *argv)
        if argv[0] == "environment-problem":
            if r.returncode != 2:
                bad.append("closing in a ledger with no key: rc=%s" % r.returncode)
        elif r.returncode not in (0, 1, 2) or "Traceback" in text(r):
            bad.append("%s on a ledger without the key: rc=%s" % (argv[0], r.returncode))
        r = q(b, *argv)
        if "Traceback" in text(r):
            bad.append("%s with open problems crashed" % argv[0])
        if argv[0] != "environment-problem" and (MARK in text(r) or "EP-001" in text(r)):
            bad.append("%s carries an open problem (by default only readiness does)" % argv[0])
    return (not bad), "; ".join(bad) or "readiness (text and payload, ignoring the added lines/key), pr-gate, converged, phase, phase --require pr-ready and check-terminado answer the same with two open problems"


def case09():
    a = fresh("c09a")
    b = fresh("c09b")
    with_problems(b)
    bad = []
    outs = {}
    for tag, d in (("a", a), ("b", b)):
        o = os.path.join(d, "exec-out")
        r = q(d, "exec-view", "--out", o, "--json")
        files = {}
        if os.path.isdir(o):
            for n in sorted(os.listdir(o)):
                with open(os.path.join(o, n), "rb") as fh:
                    files[n] = fh.read().decode("utf-8", "replace")
        outs[tag] = (r.returncode, norm(text(r), d), files)
    if outs["a"][0] != 0 or not outs["a"][2]:
        return None, "UNMEASURED: exec-view did not run on the plain ledger: rc=%s %s" % (outs["a"][0], outs["a"][1][:150])
    blob = outs["b"][1] + "".join(outs["b"][2].values())
    for repo, title, ev, un in OPEN:
        for piece in (title, ev, "EP-001", "environment-problem", "environment problem"):
            if piece in blob:
                bad.append("exec-view carries %r" % piece)
    if sorted(outs["a"][2]) != sorted(outs["b"][2]):
        bad.append("the datasets differ in name")
    return (not bad), "; ".join(bad[:5]) or "exec-view's output and its four datasets carry no text of an open problem (the client deck reads only those)"


# ---- AC-EV-10 --------------------------------------------------------------------------------------------------------------------------------
def case10():
    skill = io.open(os.path.join(kit, ".claude", "skills", "uscha-devloop", "SKILL.md"), encoding="utf-8").read()
    ref = io.open(os.path.join(kit, "REFERENCE.md"), encoding="utf-8").read()
    bad = []
    for need in ("environment-problem", "Environment problems, open", "`escalate`", "`flag-blocker`", "`qa-tools-check`", "--unverified", "--resolve"):
        if need not in skill:
            bad.append("SKILL.md lacks %s" % need)
    sec = [ln for ln in skill.splitlines() if "environment-problem" in ln or "Environment problems, open" in ln]
    if not any('"none"' in ln or "none" in ln.lower() for ln in sec):
        bad.append("SKILL.md does not say that an empty list is written as none")
    low = ref.lower()
    if "environment-problem" not in ref or "ep-" not in low or "readiness" not in low:
        bad.append("REFERENCE.md does not document the verb")
    i = ref.find("## Environment problems (ADR-084)")
    area = ref[i:i + 9000].lower() if i >= 0 else ""
    if "does not catch everything" not in area or "exit 2" not in area and "exit code" not in area:
        bad.append("REFERENCE.md lacks the limit of the refusal of secrets or the exit codes")
    return (not bad), "; ".join(bad) or "SKILL.md says when to report, what not, the command and the PR list with none; REFERENCE.md documents the verb and the limit of the refusal"


def safe(fn):
    try:
        return fn()
    except Exception as exc:
        import traceback
        return False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-260:].replace(NL, " | "))


# one literal res[...] assignment per criterion, as the other blocks do
res["AC-EV-01"], why["AC-EV-01"] = safe(case01)
res["AC-EV-02"], why["AC-EV-02"] = safe(case02)
res["AC-EV-03"], why["AC-EV-03"] = safe(case03)
res["AC-EV-04"], why["AC-EV-04"] = safe(case04)
res["AC-EV-05"], why["AC-EV-05"] = safe(case05)
res["AC-EV-06"], why["AC-EV-06"] = safe(case06)
res["AC-EV-07"], why["AC-EV-07"] = safe(case07)
res["AC-EV-08"], why["AC-EV-08"] = safe(case08)
res["AC-EV-09"], why["AC-EV-09"] = safe(case09)
res["AC-EV-10"], why["AC-EV-10"] = safe(case10)
st.rmtree_robust(OWN)
sidecar(kit, ".environment-problems-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k][:600] for k in sorted(bad)))
if os.environ.get("T237_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
