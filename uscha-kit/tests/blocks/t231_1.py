import hashlib, io, json, os, re, subprocess, sys, tempfile
kit = os.path.abspath(sys.argv[1])
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
IMPL = os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py")
NL = chr(10)
PY = sys.executable
OWN = tempfile.mkdtemp(prefix="uscha-tf-")          # everything this block makes lives under one directory it removes at the end
res, why = {}, {}
N = [0]
CLI_FETCHES = []                                     # (home, how it was kept off the network): AC-TF-11 audits it

sys.path.insert(0, os.path.join(kit, ".claude", "skills", "uscha-devloop"))
import importlib
eng = importlib.import_module("_qa_ledger_impl")

# AC-TF-11, in-process half: the one function that opens a connection is replaced by a guard for the whole block. Every
# fetch case below injects its own opener; if any path reached the real one, this raises and counts.
GUARD_HITS = []


def _guard(*a, **k):
    GUARD_HITS.append(1)
    raise RuntimeError("the suite reached the real network opener")


if hasattr(eng, "_mk_open_pinned"):
    eng._mk_open_pinned = _guard

BASE_ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "GIT_DIR", "GIT_WORK_TREE"):
    BASE_ENV.pop(_k, None)


def fresh(label):
    N[0] += 1
    d = os.path.join(OWN, "%s-%d" % (label, N[0]))
    os.makedirs(d)
    return d


def write(path, body, binary=False):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if binary:
        with open(path, "wb") as fh:
            fh.write(body)
    else:
        with io.open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(body)


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def files_under(d):
    return sorted(os.path.relpath(os.path.join(a, f), d) for a, _, fs in os.walk(d) for f in fs)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def home_env(home, extra=None):
    env = dict(BASE_ENV, HOME=home, USERPROFILE=home)
    env.update(extra or {})
    return env


def default_jar(home):
    return os.path.join(home, ".uscha", "tlc", "1.7.4", "tla2tools.jar")


def run(cwd, env, *argv):
    return subprocess.run([PY, ENG] + list(argv), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                          timeout=120)


def out(r):
    return r.stdout.decode("utf-8", "replace")


class Resp(object):
    """A stand-in for the HTTP response: read(n) from a list of chunks, or from a generator, close()."""
    def __init__(self, chunks, then=None):
        self.chunks, self.then, self.closed, self.reads = list(chunks), then, False, 0

    def read(self, n=-1):
        self.reads += 1
        if self.chunks:
            return self.chunks.pop(0)
        if self.then is not None:
            raise self.then
        return b""

    def close(self):
        self.closed = True


class Endless(object):
    def __init__(self):
        self.reads, self.closed = 0, False

    def read(self, n=-1):
        self.reads += 1
        return b"\0" * 65536

    def close(self):
        self.closed = True


def put_config(d, mc):
    write(os.path.join(d, "uscha.config.json"),
          json.dumps({"version": "1.0.0", "project": "backend-api", "defaults": {"acceptance_file": "ACCEPTANCE.md"},
                      "repos": [{"name": "backend-api", "path": ".", "type": "python"}], "model_check": mc}))


def cli_fetch(home, cwd, blocked_by):
    """Run `model-check --fetch-tlc` for real, ONLY in a state where it cannot reach the network (the jar is already there, or the
    destination cannot be made): the precondition is asserted here and recorded for AC-TF-11."""
    if blocked_by == "present":
        assert os.path.isfile(default_jar(home)), "precondition: a jar must already be at the default path"
    elif blocked_by == "unwritable":
        assert os.path.isfile(os.path.join(home, ".uscha")), "precondition: ~/.uscha must be a file"
    else:
        raise AssertionError("a CLI fetch case must name how it is kept off the network")
    CLI_FETCHES.append((home, blocked_by))
    return run(cwd, home_env(home), "model-check", "--fetch-tlc")


PAYLOAD = b"PK-not-a-real-jar-but-bytes-with-a-known-sha" * 50
PIN = sha(PAYLOAD)


def case01():
    """one network entry point, fed only by the pinned https URL; no way to skip verification"""
    p = []
    src = read(IMPL)
    if not hasattr(eng, "_mk_open_pinned"):
        return False, "no _mk_open_pinned in the engine: the fetch is not implemented"
    if len(re.findall(r"\bbuild_opener\(", src)) != 1:
        p.append("expected exactly one build_opener( call, found %d" % len(re.findall(r"\bbuild_opener\(", src)))
    if len(re.findall(r"\.open\(\s*_MK_TLC_URL\b", src)) != 1:
        p.append("expected exactly one .open(_MK_TLC_URL ...) call")
    for rx in (r"\burlopen\(", r"\bsocket\.", r"\bhttp\.client\b", r"create_connection", r"\bHTTPSConnection\b", r"requests\.(get|post)"):
        if re.search(rx, src):
            p.append("another way to reach the network: " + rx)
    for rx in (r"_create_unverified_context", r"CERT_NONE", r"check_hostname\s*=\s*False", r"verify\s*=\s*False",
               r"--(insecure|no-verify|no-check-certificate|no-check-cert)"):
        if re.search(rx, src):
            p.append("an escape hatch: " + rx)
    import ast as _ast
    flags = sorted(c.args[0].value for c in _ast.walk(_ast.parse(src))
                   if isinstance(c, _ast.Call) and isinstance(c.func, _ast.Attribute) and c.func.attr == "add_argument"
                   and isinstance(c.func.value, _ast.Name) and c.func.value.id == "pmk" and c.args
                   and isinstance(c.args[0], _ast.Constant))
    allowed = ["--fetch-tlc", "--from-adr", "--java", "--jar", "--json", "--ledger", "--limit", "--manifest", "--no-record", "--root", "--run",
               "--strict-names", "--suite", "--suite-pattern", "--timeout", "--tier", "--tlc-cmd"]
    if flags != sorted(allowed):
        p.append("model-check flags are %r, expected only %r (no URL, source or TLS option)" % (flags, sorted(allowed)))
    if not str(eng._MK_TLC_URL).startswith("https://"):
        p.append("the pinned URL is not https")
    import ast
    fn = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef) and n.name == "_mk_open_pinned"]
    if len(fn) != 1 or fn[0].args.args or fn[0].args.kwonlyargs or fn[0].args.vararg or fn[0].args.kwarg:
        p.append("_mk_open_pinned must be one function that takes no parameters (the URL is not an input)")
    return not p, "; ".join(p) or "one build_opener, one .open(_MK_TLC_URL), an https pin, no parameter and no TLS escape hatch"


def case02():
    """a source whose sha matches the pin ends at the default path, exit 0"""
    home = fresh("h02")
    old = dict((k, os.environ.get(k)) for k in ("HOME", "USERPROFILE"))
    os.environ["HOME"] = os.environ["USERPROFILE"] = home
    try:
        dest = eng._mk_default_jar()
        resp = Resp([PAYLOAD[:100], PAYLOAD[100:]])
        rc, msg = eng._mk_fetch_tlc(PIN, dest, lambda: resp)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    p = []
    want = default_jar(home)
    if os.path.normcase(os.path.realpath(dest)) != os.path.normcase(os.path.realpath(want)):
        p.append("default path is %r, expected %r" % (dest, want))
    if rc != 0:
        p.append("rc %r (%s)" % (rc, msg))
    if not os.path.isfile(want) or open(want, "rb").read() != PAYLOAD:
        p.append("the jar is not at the default path with the downloaded bytes")
    if files_under(home) != [os.path.relpath(want, home)]:
        p.append("extra files: %r" % (files_under(home),))
    if not resp.closed:
        p.append("the response was not closed")
    return not p, "; ".join(p) or "verified bytes land at ~/.uscha/tlc/1.7.4/tla2tools.jar, nothing else is left"


def case03():
    """a sha mismatch: exit 1, zero files (no destination, no temp)"""
    d = fresh("h03")
    dest = os.path.join(d, "tlc", "1.7.4", "tla2tools.jar")
    rc, msg = eng._mk_fetch_tlc(PIN, dest, lambda: Resp([PAYLOAD + b"tampered"]))
    p = []
    if rc != 1:
        p.append("rc %r (%s)" % (rc, msg))
    if files_under(d):
        p.append("files left: %r" % (files_under(d),))
    if "sha256" not in msg:
        p.append("the reason does not name the sha: %r" % (msg,))
    return not p, "; ".join(p) or "a tampered download is refused and leaves no file"


def case04():
    """already present with the matching sha: no download, exit 0, 'already present' (in-process and through the CLI)"""
    p = []
    d = fresh("h04")
    dest = os.path.join(d, "t", "tla2tools.jar")
    write(dest, PAYLOAD, binary=True)
    calls = []

    def boom():
        calls.append(1)
        raise RuntimeError("must not download")
    rc, msg = eng._mk_fetch_tlc(PIN, dest, boom)
    if rc != 0 or calls or "already present" not in msg:
        p.append("in-process: rc %r calls %r msg %r" % (rc, calls, msg))
    home = fresh("h04h")
    write(default_jar(home), PAYLOAD, binary=True)
    cwd = fresh("c04")
    put_config(cwd, {"jar_sha256": PIN})
    r = cli_fetch(home, cwd, "present")
    if r.returncode != 0 or "already present" not in out(r):
        p.append("cli: rc %r out %r" % (r.returncode, out(r)[:200]))
    if open(default_jar(home), "rb").read() != PAYLOAD or files_under(home) != [os.path.relpath(default_jar(home), home)]:
        p.append("cli: the present jar changed or a file appeared")
    return not p, "; ".join(p) or "a verified jar is left alone, no opener call, exit 0"


def case05():
    """a jar present with a mismatching sha: exit 1, byte-identical afterwards, the path named"""
    p = []
    home = fresh("h05")
    odd = b"somebody else's jar"
    write(default_jar(home), odd, binary=True)
    cwd = fresh("c05")
    r = cli_fetch(home, cwd, "present")
    if r.returncode != 1:
        p.append("cli rc %r out %r" % (r.returncode, out(r)[:200]))
    if open(default_jar(home), "rb").read() != odd:
        p.append("the file was touched")
    if files_under(home) != [os.path.relpath(default_jar(home), home)]:
        p.append("a file appeared: %r" % (files_under(home),))
    if "tla2tools.jar" not in out(r):
        p.append("the path is not named: %r" % (out(r)[:200],))
    d = fresh("h05b")
    dest = os.path.join(d, "x", "tla2tools.jar")
    write(dest, odd, binary=True)
    rc, msg = eng._mk_fetch_tlc(PIN, dest, lambda: (_ for _ in ()).throw(RuntimeError("must not download")))
    if rc != 1 or open(dest, "rb").read() != odd:
        p.append("in-process: rc %r" % (rc,))
    return not p, "; ".join(p) or "a foreign jar is never overwritten; exit 1 names it"


def case06():
    """a network failure, a timeout, a failure mid-stream, an unwritable destination: exit 1, zero files, a reason"""
    import socket
    import urllib.error
    p = []
    for label, opener in (
            ("urlerror", lambda: (_ for _ in ()).throw(urllib.error.URLError("no route"))),
            ("timeout", lambda: (_ for _ in ()).throw(socket.timeout("timed out"))),
            ("tls", lambda: (_ for _ in ()).throw(urllib.error.URLError("[SSL: CERTIFICATE_VERIFY_FAILED] self-signed"))),
            ("midstream", lambda: Resp([PAYLOAD[:50]], then=OSError("connection reset")))):
        d = fresh("h06")
        dest = os.path.join(d, "t", "tla2tools.jar")
        rc, msg = eng._mk_fetch_tlc(PIN, dest, opener)
        if rc != 1 or files_under(d) or not str(msg).strip():
            p.append("%s: rc %r files %r msg %r" % (label, rc, files_under(d), msg))
    home = fresh("h06u")
    write(os.path.join(home, ".uscha"), "a file where the folder should be")
    r = cli_fetch(home, fresh("c06"), "unwritable")
    if r.returncode != 1 or ".uscha" not in out(r):
        p.append("unwritable: rc %r out %r" % (r.returncode, out(r)[:200]))
    if files_under(home) != [".uscha"]:
        p.append("unwritable: files %r" % (files_under(home),))
    return not p, "; ".join(p) or "every failure is exit 1 with a reason and leaves nothing"


def case07():
    """a download over 64 MB is cut: exit 1, zero files, and the cut is early"""
    d = fresh("h07")
    dest = os.path.join(d, "t", "tla2tools.jar")
    src = Endless()
    rc, msg = eng._mk_fetch_tlc(PIN, dest, lambda: src)
    p = []
    if rc != 1:
        p.append("rc %r (%s)" % (rc, msg))
    if files_under(d):
        p.append("files left: %r" % (files_under(d),))
    if src.reads > (64 * 1024 * 1024) // 65536 + 4:
        p.append("kept reading past the cap: %d reads" % src.reads)
    if not src.closed:
        p.append("the response was not closed")
    if "64" not in msg:
        p.append("the reason does not name the cap: %r" % (msg,))
    return not p, "; ".join(p) or "an endless stream is cut at 64 MB, exit 1, nothing left"


def case08():
    """a redirect to a non-https target is refused, an https one is followed"""
    import urllib.error
    import urllib.request
    if not hasattr(eng, "_mk_https_opener"):
        return False, "no _mk_https_opener in the engine: the fetch is not implemented"
    p = []
    opener = eng._mk_https_opener()
    hs = [h for h in opener.handlers if isinstance(h, urllib.request.HTTPRedirectHandler)
          and type(h) is not urllib.request.HTTPRedirectHandler]
    if len(hs) != 1:
        return False, "the opener carries %d custom redirect handler(s), expected 1" % len(hs)
    h = hs[0]
    req = urllib.request.Request("https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar")
    for bad in ("http://example.com/x.jar", "HTTP://example.com/x.jar", "ftp://example.com/x.jar", "file:///c:/x.jar"):
        try:
            h.redirect_request(req, None, 302, "Found", {}, bad)
            p.append("followed %s" % bad)
        except urllib.error.URLError:
            pass
    try:
        nxt = h.redirect_request(req, None, 302, "Found", {}, "https://objects.githubusercontent.com/x.jar")
        if nxt is None:
            p.append("an https redirect was not followed")
    except urllib.error.URLError as exc:
        p.append("an https redirect was refused: %s" % exc)
    return not p, "; ".join(p) or "http, ftp and file targets are refused; an https target is followed"


def case09():
    """--run: --jar, then model_check.jar, then the default path; the sha is checked on whichever won; nothing else is searched"""
    p = []
    cwd = fresh("c09")
    home = fresh("h09")
    good = b"the pinned bytes"
    bad_cfg = b"config jar, wrong bytes"
    bad_cli = b"cli jar, wrong bytes"
    gp = sha(good)
    nojava = os.path.join(cwd, "no-such-java")
    cfgjar = os.path.join(cwd, "cfg.jar")
    clijar = os.path.join(cwd, "cli.jar")

    def go(*extra):
        r = run(cwd, home_env(home), "model-check", "--run", "--java", nojava, *extra)
        return r.returncode, out(r)
    put_config(cwd, {"from_adr": "ADR-001", "jar_sha256": gp})
    rc, o = go()
    if rc != 2 or "no tla2tools.jar" not in o or default_jar(home).replace(chr(92), "/") not in o.replace(chr(92) * 2, "/").replace(chr(92), "/") \
            or "--fetch-tlc" not in o:
        p.append("nothing anywhere: rc %r %r" % (rc, o[:200]))
    write(default_jar(home), good, binary=True)
    rc, o = go()
    if rc != 2 or "no Java" not in o:
        p.append("default path only: rc %r %r (the jar was not found without --jar)" % (rc, o[:200]))
    write(cfgjar, bad_cfg, binary=True)
    put_config(cwd, {"from_adr": "ADR-001", "jar_sha256": gp, "jar": cfgjar})
    rc, o = go()
    if rc != 1 or "cfg.jar" not in o:
        p.append("config over default: rc %r %r" % (rc, o[:200]))
    write(clijar, bad_cli, binary=True)
    rc, o = go("--jar", clijar)
    if rc != 1 or "cli.jar" not in o or "cfg.jar" in o:
        p.append("--jar over config: rc %r %r" % (rc, o[:200]))
    other = os.path.join(home, ".tlc", "tla2tools.jar")
    os.remove(default_jar(home))
    write(other, good, binary=True)
    put_config(cwd, {"from_adr": "ADR-001", "jar_sha256": gp})
    rc, o = go()
    if rc != 2 or "no tla2tools.jar" not in o:
        p.append("a jar in ~/.tlc was searched: rc %r %r" % (rc, o[:200]))
    return not p, "; ".join(p) or "--jar > model_check.jar > ~/.uscha/tlc/1.7.4; ~/.tlc is not searched"


def fake_java(d):
    bindir = os.path.join(d, "bin")
    os.makedirs(bindir)
    if os.name == "nt":
        write(os.path.join(bindir, "java.cmd"), "@echo off" + NL + "echo openjdk version \"17.0.2\" 2022-01-18 1>&2" + NL + "exit /b 0" + NL)
    else:
        write(os.path.join(bindir, "java"), "#!/bin/sh" + NL + "echo 'openjdk version \"17.0.2\" 2022-01-18' >&2" + NL)
        os.chmod(os.path.join(bindir, "java"), 0o755)
    return bindir


def case10():
    """doctor: one row, always, three jar states, the java version, the exact commands; the exit code does not move"""
    p = []
    bindir = fake_java(fresh("b10"))
    good = b"doctor jar bytes"
    rows = {}
    codes = {}
    for label in ("missing", "ok", "mismatch"):
        home = fresh("h10" + label)
        cwd = fresh("c10" + label)
        put_config(cwd, {"jar_sha256": sha(good)})
        if label == "ok":
            write(default_jar(home), good, binary=True)
        elif label == "mismatch":
            write(default_jar(home), b"not the pin", binary=True)
        env = home_env(home, {"PATH": bindir + os.pathsep + os.environ.get("PATH", "")})
        r = run(cwd, env, "doctor", "--json")
        try:
            doc = json.loads(r.stdout.decode("utf-8", "replace"))
        except ValueError:
            p.append("%s: doctor --json is not JSON (rc %r): %r" % (label, r.returncode, out(r)[:200]))
            continue
        hit = [c for c in doc.get("checks", []) if "model checking (optional)" in c.get("title", "")]
        if len(hit) != 1:
            p.append("%s: %d rows named 'model checking (optional)'" % (label, len(hit)))
            continue
        rows[label] = hit[0]
        codes[label] = (r.returncode, doc.get("errors"))
        rtxt = run(cwd, env, "doctor")
        if out(rtxt).count("model checking (optional)") != 1:
            p.append("%s: the text output does not show the row once" % label)
    blob = lambda k: json.dumps(rows.get(k, {}))
    if "missing" in rows and ("missing" not in blob("missing") or "model-check --fetch-tlc" not in blob("missing")):
        p.append("missing: state or command not in the row: %s" % blob("missing")[:300])
    if "ok" in rows and ("ok" not in rows["ok"].get("title", "") or "missing" in blob("ok") or "mismatch" in blob("ok")):
        p.append("ok: %s" % blob("ok")[:300])
    if "mismatch" in rows and "sha mismatch" not in blob("mismatch"):
        p.append("mismatch: %s" % blob("mismatch")[:300])
    for k, row in rows.items():
        if "17.0.2" not in json.dumps(row):
            p.append("%s: the java version is not in the row: %s" % (k, json.dumps(row)[:200]))
    if len(set(codes.values())) > 1:
        p.append("the exit code or the error count moves with the jar state: %r" % (codes,))
    if hasattr(eng, "_mk_java_version"):
        if eng._mk_java_version("definitely-not-a-java-binary-xyz") is not None:
            p.append("a missing java did not read as None")
    else:
        p.append("no _mk_java_version in the engine")
    return not p, "; ".join(p) or "one advisory row in the three jar states, with the java version and the exact fix; same exit code"


def case11():
    """nothing in the suite reaches the network: the real opener was never called, and every CLI fetch ran only in a state that cannot download"""
    p = []
    if GUARD_HITS:
        p.append("the real opener was called %d time(s)" % len(GUARD_HITS))
    if not hasattr(eng, "_mk_open_pinned"):
        p.append("no _mk_open_pinned in the engine to guard")
    if not CLI_FETCHES:
        p.append("no CLI fetch case ran")
    for home, how in CLI_FETCHES:
        if how not in ("present", "unwritable"):
            p.append("a CLI fetch with no network guard: %r" % (how,))
    here = os.path.join(kit, "tests", "blocks")
    for f in sorted(os.listdir(here)):
        if f.endswith(".py") and f != "t231_1.py" and "fetch-tlc" in read(os.path.join(here, f)):
            # a scanner may NAME the flag; none may RUN it
            if re.search(r"model-check[\"', ]+--fetch-tlc", read(os.path.join(here, f))):
                p.append("%s runs --fetch-tlc" % f)
    sh = os.path.join(kit, "tests", "smoke-engine.sh")
    for i, ln in enumerate(read(sh).split(NL), 1):
        s = ln.strip()
        if "fetch-tlc" in s and not (s.startswith("#") or s.startswith("echo") or s.startswith("OK*)")):
            p.append("smoke-engine.sh line %d runs --fetch-tlc" % i)
    return not p, "; ".join(p) or "the real opener was never reached; the CLI fetches ran only where the jar was present or the destination was blocked"


def case12():
    """REFERENCE.md documents --fetch-tlc, the default path, the lookup order and the doctor row (truth-pass)"""
    ref = os.path.join(kit, "REFERENCE.md")
    if not os.path.isfile(ref):
        return None, "REFERENCE.md is not in this tree (an extracted kit): UNMEASURED"
    body = read(ref).replace(chr(92), "/")
    p = []
    for needle in ("--fetch-tlc", "~/.uscha/tlc/1.7.4/tla2tools.jar", "model checking (optional)", "model_check.jar", "64 MB"):
        if needle not in body:
            p.append("REFERENCE.md does not say %r" % needle)
    return not p, "; ".join(p) or "REFERENCE.md names the flag, the default path, the lookup and the doctor row"


for ac, fn in (("AC-TF-01", case01), ("AC-TF-02", case02), ("AC-TF-03", case03), ("AC-TF-04", case04),
               ("AC-TF-05", case05), ("AC-TF-06", case06), ("AC-TF-07", case07), ("AC-TF-08", case08),
               ("AC-TF-09", case09), ("AC-TF-10", case10), ("AC-TF-11", case11), ("AC-TF-12", case12)):
    try:
        v, w = fn()
    except Exception as exc:                     # a broken case is RED, never a silent pass
        v, w = False, "case raised %s: %s" % (type(exc).__name__, exc)
    res[ac], why[ac] = v, w
st.rmtree_robust(OWN)
sidecar(kit, ".tlc-fetch-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T231_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
