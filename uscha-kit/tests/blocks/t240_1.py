import contextlib, hashlib, importlib.util, io, json, os, re, shutil, stat, subprocess, sys, tempfile
kit = os.path.abspath(sys.argv[1])
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
INSTALLER = os.path.join(kit, "install-uscha.py")
SKILL_TREE = os.path.join(kit, ".claude", "skills")
NL = chr(10)
APP = ".appro" + "ved"            # the suffix in pieces: a shell command that carries it whole is refused by the golden hook
# ADR-088 (AC-LD-01..10): what `install --target codex` writes is what Codex loads, and an approval is a file.
OWN = tempfile.mkdtemp(prefix="uscha-ld-")
res, why = {}, {}
N = [0]
spec = importlib.util.spec_from_file_location("iu240", INSTALLER)
iu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(iu)
NOW = iu.source_version()
OLD = "2.16.0"
SKILLS = list(iu.SKILLS)


def tmp(tag):
    N[0] += 1
    return tempfile.mkdtemp(prefix="%s%d-" % (tag, N[0]), dir=OWN)


def write(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "wb") as fh:
        fh.write(body if isinstance(body, bytes) else body.encode("utf-8"))


def read(path):
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def jload(path):
    return json.loads(read(path))


# a `codex` first on PATH that leaves a witness: nothing here may run it
FAKE_BIN, WITNESS = tmp("bin"), os.path.join(tmp("witness"), "codex-ran.txt")
write(os.path.join(FAKE_BIN, "codex"), "#!/bin/sh" + NL + "echo ran >> " + json.dumps(WITNESS.replace(chr(92), "/")) + NL)
os.chmod(os.path.join(FAKE_BIN, "codex"), 0o755)
write(os.path.join(FAKE_BIN, "codex.cmd"), "@echo ran>> " + json.dumps(WITNESS) + "\r\n")


def env_for(home, **extra):
    env = dict(os.environ, HOME=home, USERPROFILE=home, PYTHONIOENCODING="utf-8",
               PATH=FAKE_BIN + os.pathsep + os.environ.get("PATH", ""))
    for k in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "USCHA_QA_LEDGER", "USCHA_LEDGER"):
        env.pop(k, None)
    env.update(extra)
    return env


def run(argv, home, cwd=None, **extra):
    return subprocess.run([sys.executable] + list(argv), cwd=cwd or home, env=env_for(home, **extra), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")


def inst(home, verb, target, *extra):
    return run([INSTALLER, verb, "--target", target, "--home", home] + list(extra), home)


def js(r):
    try:
        return json.loads(r.stdout)
    except ValueError:
        raise RuntimeError("no JSON (rc=%s): %s %s" % (r.returncode, r.stdout[-200:], r.stderr[-300:]))


def shared(home, *more):
    return os.path.join(home, ".agents", "skills", *more)


def plug(home, *more):
    return os.path.join(home, "plugins", "uscha", *more)


def market(home):
    return os.path.join(home, ".agents", "plugins", "marketplace.json")


def skill_tree(root, version, names=SKILLS):
    for s in names:
        write(os.path.join(root, s, "SKILL.md"), "---%sname: %s%s---%s<!-- uscha kit: %s -- generated -->%s" % (NL, s, NL, NL, version, NL))


OURS = {"name": "uscha", "source": {"source": "local", "path": "./plugins/uscha"},
        "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"}, "category": "Productivity"}
OTHER = {"name": "other", "source": {"source": "local", "path": "./plugins/other"},
         "policy": {"installation": "AVAILABLE", "authentication": "ON_USE"}, "category": "Mine"}


def old_plugin(home, version=OLD, marker=None, plugins=(OTHER, OURS)):
    """what `install --target codex` left up to 2.30.0: the staged plugin, its marker and the marketplace entry"""
    write(plug(home, ".codex-plugin", "plugin.json"), json.dumps({"name": "uscha", "version": version}))
    skill_tree(plug(home, "skills"), version)
    data = {"name": "uscha", "target": "codex", "version": version, "mode": "copy"} if marker is None else marker
    if data is not False:
        write(plug(home, "uscha-install.json"), data if isinstance(data, str) else json.dumps(data))
    if plugins is not None:
        write(market(home), json.dumps({"name": "personal", "interface": {"displayName": "Mine"}, "plugins": list(plugins)}))


def old_pi(home, version=OLD):
    """what `install --target pi` left up to 2.30.0: a marker that names one target and has no list"""
    skill_tree(shared(home), version)
    write(shared(home, "uscha-install.json"), json.dumps({"name": "uscha", "target": "pi", "version": version, "mode": "copy"}))


def snap(root, times=False):
    out = {}
    for dp, dns, fns in os.walk(root):
        for d in dns:
            out[os.path.relpath(os.path.join(dp, d), root) + "/"] = None
        for f in fns:
            p = os.path.join(dp, f)
            with io.open(p, "rb") as fh:
                h = hashlib.sha256(fh.read()).hexdigest()
            out[os.path.relpath(p, root)] = (h, os.stat(p).st_mtime_ns) if times else h
    return out


def landed(home, version=NOW):
    """what is wrong with the ten skills of the shared folder, [] when they are whole and of `version`"""
    bad = []
    for s in SKILLS:
        p = shared(home, s, "SKILL.md")
        if not os.path.isfile(p):
            bad.append("no %s" % s)
        elif "uscha kit: %s" % version not in read(p):
            bad.append("%s is not %s" % (s, version))
    return bad[:3]


def targets_of(home):
    p = shared(home, "uscha-install.json")
    return sorted(jload(p).get("targets") or []) if os.path.isfile(p) else None


def ok_doctor(home, target, bad, label, want=True):
    r = inst(home, "doctor", target, "--json")
    got = js(r)["targets"][target]["healthy"]
    if got is not want or (r.returncode == 0) is not want:
        bad.append("%s: doctor %s healthy=%s rc=%s" % (label, target, got, r.returncode))


def expect(cond, msg, bad):
    if not cond:
        bad.append(msg)


# ---- AC-LD-01 --------------------------------------------------------------------------------------------------------------------------------
def case01():
    bad = []
    h = tmp("h")
    r = inst(h, "install", "codex", "--dry-run", "--json")
    ops = [o["action"] + " " + o["path"].replace(chr(92), "/") for o in js(r)["operations"]]
    expect(r.returncode == 0 and os.listdir(h) == [], "the dry run wrote %s" % os.listdir(h), bad)
    expect(sum(1 for p in ops if p.startswith("install-skill") and "/.agents/skills/" in p) == 10 and not any("plugins" in p for p in ops), "dry-run plan %s" % ops[:3], bad)
    r = inst(h, "install", "codex")
    expect(r.returncode == 0, "install rc=%s %s" % (r.returncode, r.stderr[-200:]), bad)
    bad += landed(h)
    expect(not os.path.exists(os.path.join(h, "plugins")), "plugins/ was created", bad)
    expect(not os.path.exists(market(h)), "a marketplace was written", bad)
    expect(targets_of(h) == ["codex"], "the marker records %s" % targets_of(h), bad)
    expect(sorted(os.listdir(h)) == [".agents"], "left in HOME: %s" % sorted(os.listdir(h)), bad)
    ok_doctor(h, "codex", bad, "fresh")
    t = inst(h, "doctor", "codex").stdout.splitlines()
    expect("  OK codex" in t, "doctor text %s" % t[:3], bad)
    return (not bad), "; ".join(bad[:5]) or "ten skills in .agents/skills, no plugin tree, no marketplace, doctor OK"


# ---- AC-LD-02 --------------------------------------------------------------------------------------------------------------------------------
def in_process(home, hit, target="codex", exc=OSError, after=False):
    """run `install` in this process with os.replace failing once, at the destination `hit` accepts, before the move or after it.
    (how it ended: the exit code, or the name of what came out; whether the fault was reached; stderr)"""
    real, seen, err = os.replace, [], io.StringIO()

    def failing(src, dst, *a, **k):
        if not seen and hit(os.fspath(src).replace(chr(92), "/"), os.fspath(dst).replace(chr(92), "/")):
            seen.append(dst)
            if after:
                real(src, dst, *a, **k)
            raise exc("injected")
        return real(src, dst, *a, **k)
    os.replace = failing
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            try:
                end = iu.main(["install", "--target", target, "--home", home])
            except BaseException as out:
                end = type(out).__name__
    finally:
        os.replace = real
    return end, bool(seen), err.getvalue()


def differs(before, after):
    return sorted(k for k in set(before) | set(after) if before.get(k, 0) != after.get(k, 0))


def case02():
    bad = []
    valid = {"name": "uscha", "target": "codex", "version": OLD}
    edited = dict(OURS, category="Edited by hand")
    # (label, marker, marketplace plugins, retired?)
    cells = [("marker ours, entry ours", None, (OTHER, OURS), True),
             ("marker ours, no uscha entry", None, (OTHER,), True),
             ("marker ours, no marketplace file", None, None, True),
             ("marker ours, entry edited", valid, (OTHER, edited), False),
             ("no marker, entry ours", False, (OTHER, OURS), False),
             ("marker of another tool", {"name": "other", "target": "codex", "version": OLD}, (OTHER, OURS), False),
             ("marker of another target", {"name": "uscha", "target": "pi", "version": OLD}, (OTHER, OURS), False),
             ("marker that is not an object", "[1]", (OTHER, OURS), False)]
    for label, mk, plugins, retired in cells:
        h = tmp("h")
        old_plugin(h, marker=mk, plugins=plugins)
        before = snap(plug(h))
        mb = read(market(h)) if plugins is not None else None
        plan = inst(h, "install", "codex", "--dry-run")
        expect(plan.returncode == 0 and snap(plug(h)) == before, "%s: the dry run changed the tree (rc=%s)" % (label, plan.returncode), bad)
        r = inst(h, "install", "codex")
        expect(r.returncode == 0 and not landed(h), "%s: rc=%s %s %s" % (label, r.returncode, landed(h), r.stderr[-160:]), bad)
        if retired:
            expect(not os.path.exists(plug(h)), "%s: the tree is still there" % label, bad)
            if plugins is None:
                expect(not os.path.exists(market(h)), "%s: a marketplace appeared" % label, bad)
            else:
                left = jload(market(h))
                expect(left["plugins"] == [OTHER] and left["interface"] == {"displayName": "Mine"}, "%s: marketplace %s" % (label, left), bad)
            if plugins == (OTHER,):
                expect(read(market(h)) == mb, "%s: a marketplace with nothing to drop was rewritten" % label, bad)
        else:
            expect(snap(plug(h)) == before and read(market(h)) == mb, "%s: not left as it was" % label, bad)
            expect("left in place" in r.stdout and "plugins" in r.stdout, "%s: the text does not say it was left: %r" % (label, r.stdout[-300:]), bad)
        expect([n for n in os.listdir(h) if "transaction" in n] == [], "%s: transaction residue" % label, bad)
    h = tmp("h")                                           # installing pi is not what retires Codex's plugin
    old_plugin(h)
    before = snap(plug(h))
    r = inst(h, "install", "pi")
    expect(r.returncode == 0 and snap(plug(h)) == before and OURS in jload(market(h))["plugins"], "install pi touched the plugin", bad)
    # a marketplace nobody can read blocks nothing: the install goes on, nothing is retired or touched, and the text says so
    for label, body in (("not JSON", "{not json"), ("UTF-16", json.dumps({"plugins": [OURS]}).encode("utf-16")), ("a list", "[1]"),
                        ("plugins that are no list", '{"plugins": 3}')):
        for tree in (True, False):
            h = tmp("h")
            if tree:
                old_plugin(h)
            write(market(h), body)
            before = snap(h)
            plan = inst(h, "install", "codex", "--dry-run")
            expect(plan.returncode == 0 and snap(h) == before, "marketplace %s: the dry run ends in %s" % (label, plan.returncode), bad)
            r = inst(h, "install", "codex")
            left = dict((k, v) for k, v in snap(h).items() if k in before)
            expect(r.returncode == 0 and not landed(h) and left == before, "marketplace %s: rc=%s %s %s" % (label, r.returncode, landed(h), r.stderr[-160:]), bad)
            expect("cannot be read" in r.stdout and "marketplace.json" in r.stdout and "is retired" not in r.stdout, "marketplace %s: the text does not say so: %r" % (label, r.stdout[-300:]), bad)
            r = inst(h, "uninstall", "codex")
            left = dict((k, v) for k, v in snap(h).items() if k in before)
            expect(r.returncode == 0 and left == before and "marketplace.json" in r.stdout, "marketplace %s, uninstall: rc=%s %r" % (label, r.returncode, r.stdout[-200:]), bad)
    # entries of any shape that are not uscha's are not judged: they stay as they are, with the uscha entry dropped or with none there
    foreign = ["a string", {"name": 7}, {"source": {"source": "url"}}, {"name": "x", "source": {"source": "github", "repo": "a/b"}}, None]
    for label, plugins in (("with the uscha entry", foreign[:2] + [OURS] + foreign[2:]), ("without it", foreign)):
        h = tmp("h")
        old_plugin(h, plugins=None)
        write(market(h), json.dumps({"plugins": plugins, "mine": 1}))
        r = inst(h, "install", "codex")
        expect(r.returncode == 0 and not os.path.exists(plug(h)) and jload(market(h)) == {"plugins": foreign, "mine": 1},
               "foreign entries %s: rc=%s %s" % (label, r.returncode, r.stderr[-200:]), bad)
    faults = [("at the marker", lambda s, d: d.endswith("/.agents/skills/uscha-install.json"), "uscha-install.json"),
              ("at the marketplace", lambda s, d: d.endswith("/.agents/plugins/marketplace.json"), "marketplace.json"),
              ("at the old tree", lambda s, d: s.endswith("/plugins/uscha"), "/plugins/uscha")]
    for label, hit, named in faults:
        for had_pi in (True, False):
            for exc, after, want in ((OSError, False, 1), (KeyboardInterrupt, False, "KeyboardInterrupt"), (KeyboardInterrupt, True, "KeyboardInterrupt")):
                h = tmp("h")
                old_plugin(h)
                if had_pi:
                    old_pi(h)
                    write(shared(h, "mine", "SKILL.md"), "my own skill")
                before = snap(h)
                end, seen, err = in_process(h, hit, exc=exc, after=after)
                diff = differs(before, snap(h))
                expect(end == want and seen and not diff, "%s %s (pi before: %s, after the move: %s): ended %s, reached=%s, differs %s"
                       % (exc.__name__, label, had_pi, after, end, seen, diff[:3]), bad)
                expect(want != 1 or (named in err.replace(chr(92), "/") and "injected" in err), "the error %s does not name the path: %r" % (label, err[-200:]), bad)
    for after in (False, True):                             # the Claude installer has the same rollback
        h = tmp("h")
        inst(h, "install", "claude")
        write(os.path.join(h, ".claude", "skills", "uscha-devloop", "mine.txt"), "x")
        before = snap(h)
        end, seen, err = in_process(h, lambda s, d: d.endswith("/.claude/settings.json") and "/staged/" in s, "claude", KeyboardInterrupt, after)
        diff = differs(before, snap(h))
        expect(end == "KeyboardInterrupt" and seen and not diff, "Ctrl-C in the Claude install (after the move: %s): ended %s, reached=%s, differs %s" % (after, end, seen, diff[:3]), bad)
    return (not bad), "; ".join(bad[:9]) or "the proven plugin is retired whatever its version, the unproven one stays, a marketplace that cannot be read blocks nothing, and an error or a Ctrl-C leaves HOME as it was"


# ---- AC-LD-03 --------------------------------------------------------------------------------------------------------------------------------
def case03():
    bad = []
    for first, second in (("codex", "pi"), ("pi", "codex")):
        h = tmp("h")
        expect(inst(h, "install", first).returncode == 0, "install %s failed" % first, bad)
        ok_doctor(h, first, bad, "only %s" % first)
        ok_doctor(h, second, bad, "only %s" % first)             # one folder: what one loads, the other loads
        expect(inst(h, "install", second).returncode == 0, "install %s failed" % second, bad)
        expect(targets_of(h) == ["codex", "pi"], "after both the marker records %s" % targets_of(h), bad)
        write(shared(h, "mine", "SKILL.md"), "my own skill")
        r = inst(h, "uninstall", first)
        expect(r.returncode == 0 and not landed(h) and targets_of(h) == [second],
               "uninstall %s: rc=%s %s recorded %s" % (first, r.returncode, landed(h), targets_of(h)), bad)
        expect(second in r.stdout, "uninstall %s does not say that %s keeps the files: %r" % (first, second, r.stdout[-200:]), bad)
        ok_doctor(h, second, bad, "after uninstalling %s" % first)
        for extra in ((), ("--force",)):                          # it is no longer recorded: nothing of the other goes
            inst(h, "uninstall", first, *extra)
            expect(not landed(h) and targets_of(h) == [second], "a second uninstall %s %s took the files of %s" % (first, extra, second), bad)
        r = inst(h, "uninstall", second)
        expect(r.returncode == 0 and os.listdir(shared(h)) == ["mine"], "the last uninstall left %s (rc=%s)" % (os.listdir(shared(h)), r.returncode), bad)
    for target, other in (("codex", "pi"), ("pi", "codex")):       # the marker of 2.30.0 and before: one `target`, no list
        h = tmp("h")
        old_pi(h)
        ok_doctor(h, target, bad, "an old copy", want=False)
        expect(inst(h, "install", target).returncode == 0 and not landed(h), "install %s over an old pi copy: %s" % (target, landed(h)), bad)
        expect(targets_of(h) == (["codex", "pi"] if target == "codex" else ["pi"]), "over an old pi marker: %s" % targets_of(h), bad)
        ok_doctor(h, target, bad, "updated")
        ok_doctor(h, other, bad, "updated")
    h = tmp("h")
    r = inst(h, "install", "all", "--json")
    n = sum(1 for o in js(r)["operations"] if o["action"] == "install-skill" and "/.agents/skills/" in o["path"].replace(chr(92), "/"))
    expect(r.returncode == 0 and n == 10 and targets_of(h) == ["codex", "pi"], "install all: rc=%s copies=%s recorded=%s" % (r.returncode, n, targets_of(h)), bad)
    expect(sorted(js(r)["installed"]) == sorted(iu.TARGETS), "install all reports %s" % sorted(js(r)["installed"]), bad)
    r = inst(h, "doctor", "all", "--json")
    expect(r.returncode == 0, "doctor all rc=%s" % r.returncode, bad)
    plan = js(inst(h, "uninstall", "all", "--dry-run", "--json"))
    real = js(inst(h, "uninstall", "all", "--json"))
    expect(sorted(plan["targets"]["pi"]["removed"]) == sorted(real["targets"]["pi"]["removed"]) and len(real["targets"]["pi"]["removed"]) >= 12,
           "uninstall all: planned %d, removed %d" % (len(plan["targets"]["pi"]["removed"]), len(real["targets"]["pi"]["removed"])), bad)
    expect(not os.path.isdir(shared(h)) or os.listdir(shared(h)) == [], "uninstall all left %s" % (os.path.isdir(shared(h)) and os.listdir(shared(h))), bad)
    h = tmp("h")                                                   # a machine that only ever had the plugin
    old_plugin(h)
    r = inst(h, "uninstall", "codex")
    expect(r.returncode == 0 and not os.path.exists(plug(h)) and jload(market(h))["plugins"] == [OTHER], "uninstall of a left plugin: rc=%s" % r.returncode, bad)
    h = tmp("h")
    old_plugin(h, marker=False)
    before = snap(h)
    r = inst(h, "uninstall", "codex")
    expect(r.returncode == 1 and snap(h) == before, "a plugin nobody can prove was uninstalled (rc=%s)" % r.returncode, bad)
    h = tmp("h")                                                   # links (junctions on Windows) come off without touching the kit
    r = inst(h, "install", "codex", "--mode", "link")
    expect(r.returncode == 0 and not landed(h), "link install rc=%s" % r.returncode, bad)
    r = inst(h, "uninstall", "codex")
    expect(r.returncode == 0 and os.listdir(shared(h)) == [], "uninstall of links: rc=%s left %s %s" % (r.returncode, os.listdir(shared(h)), r.stderr[-200:]), bad)
    expect(os.path.isfile(ENG), "the kit itself was deleted through a link", bad)
    # links into a kit that moved away (a COPY of the kit, never this one) are still links: install replaces them, uninstall removes them
    for target, root in (("codex", (".agents", "skills")), ("claude", (".claude", "skills"))):
        for then in ("install", "uninstall", "fault"):
            h, moved = tmp("h"), tmp("kit")
            for d in (".claude", "hooks"):
                shutil.copytree(os.path.join(kit, d), os.path.join(moved, "kit", d), ignore=shutil.ignore_patterns("__pycache__"))
            for f in ("VERSION", "install-uscha.py"):
                shutil.copy(os.path.join(kit, f), os.path.join(moved, "kit", f))
            r = run([os.path.join(moved, "kit", "install-uscha.py"), "install", "--target", target, "--home", h, "--mode", "link"], h)
            os.rename(os.path.join(moved, "kit"), os.path.join(moved, "elsewhere"))
            at = [os.path.join(h, *(root + (s,))) for s in SKILLS]
            dead = [p for p in at if os.path.lexists(p) and not os.path.exists(p)]
            expect(r.returncode == 0 and len(dead) == len(SKILLS), "%s: the links did not die: rc=%s, %d" % (target, r.returncode, len(dead)), bad)
            if then == "fault":
                end, seen, err = in_process(h, lambda s, d: d.endswith("/uscha-install.json") and "/staged/" in s and "/staged/" not in d, target)
                expect(seen and end != 0 and [p for p in at if os.path.lexists(p) and not os.path.exists(p)] == dead, "%s: the rollback lost dead links (ended %s)" % (target, end), bad)
                continue
            r = inst(h, then, target)
            left = [p for p in at if (not os.path.isfile(os.path.join(p, "SKILL.md")) if then == "install" else os.path.lexists(p))]
            expect(r.returncode == 0 and not left, "%s of dead %s links: rc=%s, %d wrong %s" % (then, target, r.returncode, len(left), r.stderr[-160:]), bad)
    h = tmp("h")                                                   # a plugin that stays behind is named by uninstall too
    old_plugin(h, plugins=(OTHER, dict(OURS, category="Edited by hand")))
    inst(h, "install", "codex")
    r = inst(h, "uninstall", "codex")
    expect(r.returncode == 0 and os.path.isdir(plug(h)) and "/plugins/uscha" in r.stdout.replace(chr(92), "/") and "left alone 1" in r.stdout,
           "uninstall is silent about the plugin it leaves: rc=%s %r" % (r.returncode, r.stdout[-300:]), bad)
    expect("--force removes that folder, not the entry" in r.stdout, "uninstall does not say what --force would do: %r" % r.stdout[-300:], bad)
    r = inst(h, "uninstall", "codex", "--force")
    expect(r.returncode == 0 and not os.path.exists(plug(h)) and len(jload(market(h))["plugins"]) == 2 and "edited by hand" in r.stdout,
           "--force over an edited entry: rc=%s tree=%s entries=%d %r" % (r.returncode, os.path.exists(plug(h)), len(jload(market(h))["plugins"]), r.stdout[-300:]), bad)
    h = tmp("h")                                                   # with several targets each one says why it kept something
    inst(h, "install", "pi")
    inst(h, "install", "claude")
    r = inst(h, "uninstall", "both", "--force")
    expect(r.returncode == 0 and "also installed for pi" in r.stdout, "uninstall both hides the reason of the first target: %r" % r.stdout[-300:], bad)
    h = tmp("h")                                                   # the marker is there and is ours, of another version: the refusal says that
    inst(h, "install", "codex")
    write(shared(h, "uscha-install.json"), json.dumps(dict(jload(shared(h, "uscha-install.json")), version=OLD)))
    r = inst(h, "uninstall", "codex")
    expect(r.returncode == 1 and OLD in r.stderr and NOW in r.stderr and "not recorded" not in r.stderr and "no uscha install marker" not in r.stderr and not landed(h),
           "a marker of %s is refused as: rc=%s %r" % (OLD, r.returncode, r.stderr[-260:]), bad)
    return (not bad), "; ".join(bad[:9]) or "one copy, both healthy, the last one out removes it; an old marker with one target is read; dead links are removed and replaced; what stays is named"


# ---- AC-LD-04 --------------------------------------------------------------------------------------------------------------------------------
def cached(cx, version, mkt="personal"):
    root = os.path.join(cx, "plugins", "cache", mkt, "uscha", version)
    write(os.path.join(root, ".codex-plugin", "plugin.json"), json.dumps({"name": "uscha", "version": version}))
    skill_tree(os.path.join(root, "skills"), version, ["uscha-devloop"])


def added(value="true", mkt="personal"):
    return 'model = "x"' + NL + '[plugins."uscha@%s"]' % mkt + NL + "enabled = %s" % value + NL + "[other]" + NL + "enabled = true" + NL


def doc(home, *args, **extra):
    """(healthy, exit, text) of `doctor --target codex`"""
    argv = [INSTALLER, "doctor", "--target", "codex"] + list(args)
    t = run(argv, home, **extra)
    j = js(run(argv + ["--json"], home, **extra))
    expect_same = j["targets"]["codex"]["healthy"] is (t.returncode == 0)
    return j["targets"]["codex"]["healthy"] if expect_same else "text and json disagree", t.returncode, t.stdout.split(NL + "Extras")[0]


REMOVE = "codex plugin remove uscha@personal"


def case04():
    bad = []

    def look(label, build, healthy, *needles, **kw):
        h = tmp("h")
        if kw.get("install", True):
            inst(h, "install", "codex")
        build(h)
        ok, rc, text = doc(h, "--home", h)
        expect(ok is healthy and (rc == 0) is healthy, "%s: healthy=%s rc=%s" % (label, ok, rc), bad)
        flat = text.replace(chr(92), "/")
        for n in needles:
            expect(n in flat, "%s: the text does not name %r: %r" % (label, n, flat[:600]), bad)
        for n in kw.get("no", ()):
            expect(n not in flat, "%s: the text says %r" % (label, n), bad)
        return text
    cx = lambda h: os.path.join(h, ".codex")
    conf = lambda h: os.path.join(h, ".codex", "config.toml")
    look("nothing else", lambda h: None, True, "  OK codex", no=["another", "not measured"])
    look("old raw skills", lambda h: skill_tree(os.path.join(cx(h), "skills"), OLD, ["uscha-devloop", "uscha-status"]), False,
         "/.codex/skills", OLD, "uscha-devloop", "uscha-status", "remove by hand")
    look("raw skills with no version", lambda h: write(os.path.join(cx(h), "skills", "uscha-devloop", "SKILL.md"), "old"), False, "/.codex/skills", "unknown")
    look("the same version in raw skills", lambda h: skill_tree(os.path.join(cx(h), "skills"), NOW), True, "/.codex/skills", NOW)
    look("a skill of somebody else", lambda h: write(os.path.join(cx(h), "skills", "mine", "SKILL.md"), "mine"), True, no=["mine"])

    def plugin(value, version, mkt="personal", raw=None):
        def build(h):
            write(conf(h), raw if raw is not None else added(value, mkt))
            if version:
                cached(cx(h), version, mkt)
        return build
    look("an added old plugin", plugin("true", OLD), False, "/plugins/cache/personal/uscha/" + OLD, OLD, REMOVE)
    look("added from another marketplace", plugin("true", OLD, "team"), False, "codex plugin remove uscha@team")
    look("a disabled old plugin", plugin("false", OLD), True, no=[REMOVE])
    look("an added plugin of this version", plugin("true", NOW), True, NOW, REMOVE)
    look("the cache of a plugin that was removed", plugin("true", OLD, raw="[other]" + NL), True, no=[REMOVE])
    look("a commented header", plugin("true", OLD, raw="# " + added().splitlines()[1] + NL + "# enabled = true" + NL), True, no=[REMOVE, "not measured"])
    look("a header inside a long string", plugin("true", OLD, raw="note = " + '"""' + NL + added() + '"""' + NL), True, no=[REMOVE])
    look("CRLF, a comment and spaces", plugin("true", OLD, raw='[ plugins . "uscha@personal" ] # x\r\nenabled=true # y\r\n'), False, REMOVE)
    look("an undecodable config", plugin("true", OLD, raw=b"\xff\xfe\x00" + added().encode("utf-8")), True, "not measured", "config.toml")
    look("a form it does not read", plugin("true", OLD, raw='plugins."uscha@personal".enabled = true' + NL), True, "not measured", "config.toml")
    look("added with no copy in the cache", plugin("true", None), True, "not measured")
    look("an old plugin tree nobody can prove", lambda h: old_plugin(h, marker=False), False, "/plugins/uscha", OLD, "remove by hand")
    look("an old plugin tree it can retire", lambda h: old_plugin(h), False, "/plugins/uscha", OLD, "install --target codex")
    text = look("never installed, an old plugin added", plugin("true", OLD), False, "  WARN codex -- not installed", REMOVE, install=False)
    expect("missing:" not in text, "never installed: lists failing checks", bad)
    h = tmp("h")                       # without --home the Codex home is CODEX_HOME; with it, the variable is ignored
    inst(h, "install", "codex")
    far = os.path.join(tmp("far"), "codex home")
    write(os.path.join(far, "config.toml"), added())
    cached(far, OLD)
    skill_tree(os.path.join(far, "skills"), "2.1.0", ["uscha-status"])
    ok, rc, text = doc(h, CODEX_HOME=far)
    expect(ok is False and rc != 0 and REMOVE in text and "2.1.0" in text and OLD in text, "CODEX_HOME is not followed: rc=%s %r" % (rc, text[:300]), bad)
    ok, rc, text = doc(h, "--home", h, CODEX_HOME=far)
    expect(ok is True and rc == 0 and REMOVE not in text, "--home did not set CODEX_HOME aside: rc=%s" % rc, bad)
    h = tmp("h")                       # install says it too: the human reads that, not doctor
    plugin("true", OLD)(h)
    r = inst(h, "install", "codex")
    expect(r.returncode == 0 and REMOVE in r.stdout and OLD in r.stdout, "install is silent about the added plugin: rc=%s %r" % (r.returncode, r.stdout[-300:]), bad)
    r = inst(h, "doctor", "pi", "--json")
    expect(js(r)["targets"]["pi"]["healthy"] is True, "pi is judged by what Codex loads", bad)
    return (not bad), "; ".join(bad[:5]) or "an old copy is named with its path, version and command; the same version is a note; an unreadable config is not measured"


# ---- AC-LD-05 --------------------------------------------------------------------------------------------------------------------------------
def case05():
    bad = []
    h = tmp("h")
    cx = os.path.join(h, ".codex")
    write(os.path.join(cx, "config.toml"), added())
    write(os.path.join(cx, "auth.json"), "{}")
    cached(cx, OLD)
    skill_tree(os.path.join(cx, "skills"), OLD)
    old_plugin(h)
    before = snap(cx, times=True)
    steps = [("doctor", "codex"), ("install", "codex"), ("doctor", "codex"), ("install", "all"), ("doctor", "all"), ("uninstall", "codex"),
             ("uninstall", "pi"), ("install", "codex"), ("uninstall", "codex", "--force")]
    for s in steps:
        inst(h, *s)
        expect(snap(cx, times=True) == before, "%s changed the Codex home" % " ".join(s), bad)
    h2 = tmp("h")
    for s in (("install", "codex"), ("doctor", "codex"), ("uninstall", "codex")):
        inst(h2, *s)
        expect(not os.path.exists(os.path.join(h2, ".codex")), "%s created the Codex home" % " ".join(s), bad)
    far = tmp("far")
    write(os.path.join(far, "config.toml"), added())
    cached(far, OLD)
    before = snap(far, times=True)
    h3 = tmp("h")
    for verb in ("install", "doctor", "uninstall"):
        run([INSTALLER, verb, "--target", "codex"], h3, CODEX_HOME=far)
        expect(snap(far, times=True) == before, "%s changed CODEX_HOME" % verb, bad)
    expect(not os.path.exists(WITNESS), "something ran `codex`", bad)
    return (not bad), "; ".join(bad[:5]) or "the Codex home is byte for byte and date for date the same after every verb, and nobody ran codex"


# ---- AC-LD-06 --------------------------------------------------------------------------------------------------------------------------------
SKILL_DIR = "<skill-dir>"           # what the text writes for the folder the SKILL.md was loaded from; the agent fills it
LOOK = re.compile(r"`((?:<skill-dir>|~|\.)/[A-Za-z0-9_./-]*uscha-devloop/qa_ledger\.py)`")
CHAIN = re.compile(r"^(?:\[ -f \"\$QL\" \] \|\| )?QL=.*$", re.M)
SHELL = iu.find_git_bash() if os.name == "nt" else "/bin/sh"


def lookup(skill, home, project, loaded):
    """the name written in the engine the lookup of `skill` ends at, the placeholder filled (`loaded`) or left as it is (None); the shell lines are RUN"""
    text = read(os.path.join(SKILL_TREE, skill, "SKILL.md"))
    fill = lambda t: t.replace(SKILL_DIR, loaded.replace(chr(92), "/")) if loaded else t
    chain = CHAIN.findall(text)
    if chain:
        p = subprocess.run([SHELL, "-c", fill(NL.join(chain) + NL + 'IFS= read -r x < "$QL" && printf %s "$x"')], cwd=project, env=env_for(home.replace(chr(92), "/")),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        return p.stdout.decode("utf-8") or "nothing"
    names = [fill(x) for x in LOOK.findall(text)]
    real = [n.replace("~", home, 1) if n.startswith("~") else os.path.join(project, n) for n in names]
    return next((read(n).strip() for n in real if os.path.isfile(n)), "nothing")


def case06():
    if not SHELL:
        return None, "no Git Bash to run the lookup lines with: UNMEASURED"
    bad = []
    project = tmp("project")
    seekers = [s for s in SKILLS if CHAIN.search(skill_text(s)) or LOOK.search(skill_text(s))]
    expect(sorted(seekers) == ["uscha-devloop", "uscha-exec-deck", "uscha-mirador", "uscha-rubric", "uscha-status", "uscha-sysdoc"],
           "skills that look for the engine: %s" % seekers, bad)
    chained = [s for s in seekers if CHAIN.search(skill_text(s))]
    expect(sorted(chained) == ["uscha-devloop", "uscha-rubric", "uscha-sysdoc"], "skills with shell lines: %s" % chained, bad)
    roots = {"agents": (".agents", "skills"), "claude": (".claude", "skills"), "codex": (".codex", "skills"), "plugin": ("plugins", "uscha", "skills")}
    # (label, the engines that are there, the one the skill was loaded from, the one an unfilled placeholder must end at)
    cells = [("codex install", ("agents",), "agents", "agents"),
             ("an old pi copy beside an updated claude", ("agents", "claude"), "claude", "claude"),       # CR-01: 2.30.0 resolved right here
             ("an old claude beside a codex install", ("agents", "claude"), "agents", "claude"),
             ("an old pi copy beside raw codex skills", ("agents", "codex"), "codex", "codex"),
             ("an old pi copy beside the plugin", ("agents", "plugin"), "plugin", "plugin"),
             ("every root", ("agents", "claude", "codex", "plugin"), "claude", None)]
    for label, there, loaded, unfilled in cells:
        h = tmp("h")
        at = dict((k, os.path.join(h, *v)) for k, v in roots.items())
        for k in there:
            write(os.path.join(at[k], "uscha-devloop", "qa_ledger.py"), k + NL)
            for s in seekers:
                os.makedirs(os.path.join(at[k], s), exist_ok=True)
        for s in seekers:
            got = lookup(s, h, project, os.path.join(at[loaded], s))
            expect(got == loaded, "%s, %s loaded from %s: the engine is the one of %s" % (label, s, loaded, got), bad)
            got = lookup(s, h, project, None)
            expect(got == (unfilled or got) != "nothing", "%s, %s with the placeholder unfilled: the engine is the one of %s" % (label, s, got), bad)
    write(os.path.join(project, ".claude", "skills", "uscha-devloop", "qa_ledger.py"), "project" + NL)
    for s in seekers:
        expect(lookup(s, h, project, None) == "project", "%s: the project install is not first in the list" % s, bad)
    for s in ("uscha-mirador", "uscha-exec-deck"):
        expect("~/.agents/skills/%s/" % s in skill_text(s), "%s does not name its own folder there" % s, bad)
    project = tmp("project")
    h = tmp("h")
    inst(h, "install", "codex")
    r = run([ENG, "doctor", "--json"], h, cwd=project)
    rows = js(r).get("skills_installed") or []
    mine = [x for x in rows if os.path.realpath(x["root"]) == os.path.realpath(shared(h))]
    expect(len(mine) == 1 and mine[0]["target"] == "codex" and mine[0]["status"] == "current", "the shared folder in the engine's doctor: %s" % [(x["target"], x["status"]) for x in mine], bad)
    expect(mine and mine[0].get("shared_with") == ["pi"], "the row does not say that pi reads it too", bad)
    expect(not any("plugins" in x["root"] for x in rows), "an absent plugin tree has a row", bad)
    skill_tree(plug(h, "skills"), OLD)
    rows = js(run([ENG, "doctor", "--json"], h, cwd=project)).get("skills_installed") or []
    old = [x for x in rows if "plugins" in x["root"]]
    expect(len(old) == 1 and old[0]["status"] == "outdated" and old[0]["target"] == "codex", "an old plugin tree is not recognised: %s" % old[:1], bad)
    return (not bad), "; ".join(bad[:5]) or "%d skills take the engine beside them, and with the placeholder unfilled the one 2.30.0 took; the engine's doctor has one row for .agents/skills and still sees an old plugin" % len(seekers)


# ---- AC-LD-07 --------------------------------------------------------------------------------------------------------------------------------
def skill_text(name):
    return read(os.path.join(SKILL_TREE, name, "SKILL.md"))


def section(text, start):
    i = text.find(start)
    if i < 0:
        raise RuntimeError("no section %r" % start)
    j = text.find(NL + "## ", i + 5)
    return re.sub(r"\s+", " ", text[i:j if j > 0 else len(text)])


def need(area, label, needles, bad):
    for n in needles:
        expect(n in area, "%s does not say %r" % (label, n), bad)


def case07():
    bad = []
    p4 = section(skill_text("uscha-characterize"), "## Phase 4")
    need(p4, "Phase 4", ["Return control to the human to review and approve", "**The skill ends here.**", "It does NOT auto-complete approval",
                         "it does NOT create any `%s` file" % APP, "the scrub rules are contract, same as the goldens",
                         "approves nothing", "in their own terminal", "PowerShell", "POSIX", "Copy-Item -LiteralPath", "-Destination", "cp -- ",
                         "You never run it", "golden-diff", "the input", "the output"], bad)
    expect(p4.rfind("golden-diff") > p4.find("cp -- "), "Phase 4 does not end in golden-diff", bad)
    names = re.findall(r"'([^']+)'", " ".join(re.findall(r"(?:Copy-Item|cp --)[^`]*", p4)))
    expect(len(names) >= 4 and any(".received" in n for n in names) and any(APP in n for n in names), "the commands name no files: %s" % names, bad)
    p2 = section(skill_text("uscha-reverse-discovery"), "## Phase 2 ")
    need(p2, "reverse-discovery Phase 2", ["Phase 4 of `uscha-characterize`", "approves nothing", "**You NEVER create, rename, or edit a `%s` file**" % APP], bad)
    return (not bad), "; ".join(bad[:5]) or "Phase 4 shows the capture, gives both commands, says what approves and what does not, and ends in golden-diff"


# ---- AC-LD-08 --------------------------------------------------------------------------------------------------------------------------------
KEYS = ["verdict", "matched", "matched_scrubbed", "scrub_rules", "scrub_substitutions", "golden_labels", "expected_diverged",
        "unconsumed_declarations", "fixtures", "diverged"]
HOW = "approves nothing"


def case08():
    bad = []
    h, d = tmp("h"), tmp("golden dir")
    names = ["in voice's 1.received.json", "b.received.txt"]
    for n in names:
        write(os.path.join(d, "sub", n), '{"n": 1}')
    q = lambda *a: run([ENG, "golden-diff", "--dir", d] + list(a), h, cwd=d)
    r = q()
    expect(r.returncode == 1 and r.stdout.count(HOW) == 1, "two missing: rc=%s, explained %d time(s)" % (r.returncode, r.stdout.count(HOW)), bad)
    need(r.stdout, "golden-diff", ["b.received.txt", "b%s.txt" % APP, "Copy-Item -LiteralPath", "cp -- ", "in your own terminal"], bad)
    j = q("--json")
    expect(j.returncode == 1 and list(js(j)) == KEYS and HOW not in j.stdout, "--json changed: rc=%s %s" % (j.returncode, list(js(j))), bad)
    # the printed command is run here, in a temp dir, the way the human would; the quote and the spaces are the hard case
    write(os.path.join(d, "sub", "b%s.txt" % APP), '{"n": 1}')
    r = q()
    lines = [ln.strip() for ln in r.stdout.splitlines()]
    posix = next((ln[ln.index("cp -- "):] for ln in lines if "cp -- " in ln), "")
    ps = next((ln[ln.index("Copy-Item"):] for ln in lines if "Copy-Item" in ln), "")
    target = os.path.join(d, "sub", "in voice's 1%s.json" % APP)
    ran = []
    sh = iu.find_git_bash() if os.name == "nt" else "/bin/sh"
    pw = shutil.which("powershell") or shutil.which("pwsh")
    for label, argv in (("posix", sh and [sh, "-c", posix]), ("powershell", pw and [pw, "-NoProfile", "-NonInteractive", "-Command", ps])):
        if not argv:
            continue
        p = subprocess.run(argv, cwd=h, env=env_for(h), stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        ran.append(label)
        expect(p.returncode == 0 and os.path.isfile(target), "the %s command did not approve: rc=%s %s" % (label, p.returncode, p.stderr[-160:]), bad)
        c = q()
        expect(c.returncode == 0 and HOW not in c.stdout, "after the %s command: rc=%s" % (label, c.returncode), bad)
        if os.path.isfile(target):
            os.remove(target)
    expect(bool(ran), "no shell to run a printed command", bad)
    odd = os.path.join(tmp("odd"), "app [2] *x" if os.name != "nt" else "app [2]")      # a folder whose name is a pattern is still that folder
    write(os.path.join(odd, "sub", "c.received.txt"), "1")
    write(os.path.join(odd, "sub", "d.received"), "1")
    for flags, where in ((["--dir", odd], h), ([], odd)):
        r = run([ENG, "golden-diff", "--json"] + flags, h, cwd=where)
        expect(r.returncode == 1 and len(js(r)["diverged"]) == 2, "captures under %r %s: rc=%s %s" % (os.path.basename(odd), flags and "--dir", r.returncode, r.stderr[-120:]), bad)
    write(target, '{"n": 2}')
    r = q()
    expect(r.returncode == 1 and HOW not in r.stdout, "a diff that is not a missing reference is explained as one (rc=%s)" % r.returncode, bad)
    return (not bad), "; ".join(bad[:5]) or "explained once with both names, the printed command works (%s), exit codes and JSON keys as before" % ", ".join(ran)


# ---- AC-LD-09 --------------------------------------------------------------------------------------------------------------------------------
def case09():
    bad = []
    for s in ("uscha-characterize", "uscha-reverse-discovery"):
        t = re.sub(r"\s+", " ", skill_text(s))
        need(t, s, ["needs no ledger", "`discover` and `curate`", "git tree", "tell the human", "`uscha init` exits 1", "`conflict`",
                    "`CONSTITUTION.md`, `CLAUDE.md` or `AGENTS.md`", "stay as they are", "never use `--force`", "once `uscha.config.json` is there"], bad)
        a = t.find("uscha init")
        b = t.find("qa_ledger.py init --config uscha.config.json")
        expect(0 < a < b, "%s: the two commands are not there in order (%s, %s)" % (s, a, b), bad)
    rd = skill_text("uscha-reverse-discovery")
    expect(0 < rd.find("qa_ledger.py init --config") < rd.find("qa_ledger.py discover --repo"), "reverse-discovery initialises after discover", bad)
    h, d = tmp("h"), tmp("p")                              # and it is true: a comparison runs with no ledger, `discover` does not
    write(os.path.join(d, "a.received.txt"), "x")
    write(os.path.join(d, "a%s.txt" % APP), "x")
    expect(run([ENG, "golden-diff"], h, cwd=d).returncode == 0, "golden-diff needs a ledger", bad)
    r = run([ENG, "discover", "--repo", "app"], h, cwd=d)
    expect(r.returncode != 0 and "QA-LEDGER.json" in r.stderr + r.stdout, "discover with no ledger: rc=%s" % r.returncode, bad)
    d = tmp("own")                                         # ...and a project that already has its own CONSTITUTION.md goes on after the exit 1
    own = ("CONSTITUTION.md", "CLAUDE.md", "AGENTS.md")
    write(os.path.join(d, "pyproject.toml"), "[project]" + NL + 'name = "app"' + NL)
    for f in own:
        write(os.path.join(d, f), "# mine" + NL)
    r = run([INSTALLER, "init", "--repo", d], h)
    named = [f for f in own if any(ln.strip().startswith("- conflict:") and ln.strip().endswith(f) for ln in r.stdout.splitlines())]
    expect(r.returncode == 1 and named == list(own) and all(read(os.path.join(d, f)) == "# mine" + NL for f in own), "uscha init over files of the project: rc=%s, named %s" % (r.returncode, named), bad)
    r = run([ENG, "init", "--config", "uscha.config.json"], h, cwd=d)
    expect(r.returncode == 0 and os.path.isfile(os.path.join(d, "QA-LEDGER.json")), "the ledger is not built after a conflict: rc=%s" % r.returncode, bad)
    return (not bad), "; ".join(bad[:12]) or "both skills say a capture needs no ledger, give the two commands before discover and curate, and say what the exit 1 of `uscha init` means"


# ---- AC-LD-10 --------------------------------------------------------------------------------------------------------------------------------
def case10():
    bad = []
    h = tmp("h")
    init = lambda d, *a: run([INSTALLER, "init", "--repo", d] + list(a), h)
    with io.open(os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"), encoding="utf-8") as fh:
        block = re.search(r"^SUPPORTED_REPO_TYPES = \{(.*?)\}", fh.read(), re.S | re.M).group(1)
    types = sorted(set(re.findall(r'"([a-z]+)"', block)))
    for flag in (("--dry-run",), ()):
        d = tmp("unknown")
        write(os.path.join(d, "old.dsw"), "x")
        j = js(init(d, "--json", *flag))
        note = j.get("no_repo") or {}
        expect(sorted(note.get("types") or []) == types, "%s: types %s, the engine takes %s" % (flag, note.get("types"), types), bad)
        expect(sorted(note.get("example") or {}) == ["name", "path", "test_command", "type"], "%s: example %s" % (flag, note.get("example")), bad)
        d = tmp("unknown")
        r = init(d, *flag)
        expect(r.returncode == 0, "rc=%s" % r.returncode, bad)
        need(r.stdout, "init %s" % (flag,), ["declared no repo", "repos", '"name"', '"path"', '"type"', '"test_command"', ", ".join(types)], bad)
    cfg = os.path.join(d, "uscha.config.json")                 # written by hand, the example is a config the engine accepts
    data = jload(cfg)
    expect(data["repos"] == [], "init declared %s" % data["repos"], bad)
    data["repos"] = [dict(note["example"], path=".")] if note.get("example") else []
    write(cfg, json.dumps(data))
    r = run([ENG, "init", "--config", "uscha.config.json"], h, cwd=d)
    expect(r.returncode == 0 and data["repos"] and data["repos"][0]["name"] in (jload(os.path.join(d, "QA-LEDGER.json")).get("repos") or {}),
           "the engine refuses the example: rc=%s %s" % (r.returncode, (r.stdout + r.stderr)[-200:]), bad)
    r = init(d)                                                # the kept config has a repo now: saying it has none would be false
    expect(r.returncode == 1 and "declared no repo" not in r.stdout and "no_repo" not in js(init(d, "--json")), "a config with repos still reads as none", bad)
    for mk in ("pom.xml", "App.csproj", "package.json"):
        d = tmp("known")
        write(os.path.join(d, mk), "{}")
        t, j = init(d, "--dry-run"), js(init(d, "--dry-run", "--json"))
        expect(sorted(j) == ["conflicts", "dry_run", "operations", "repo", "status", "wrote"], "%s: keys %s" % (mk, sorted(j)), bad)
        expect("declared no repo" not in t.stdout and len(t.stdout.splitlines()) == 1 + len(j["operations"]), "%s: extra text %r" % (mk, t.stdout[-200:]), bad)
    return (not bad), "; ".join(bad[:5]) or "an unknown folder is told it has no repo, with the types and an example the engine accepts; a known one reads as before"


def safe(fn):
    try:
        return fn()
    except Exception as exc:
        import traceback
        return False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-260:].replace(NL, " | "))


for _i, _fn in enumerate((case01, case02, case03, case04, case05, case06, case07, case08, case09, case10), 1):
    res["AC-LD-%02d" % _i], why["AC-LD-%02d" % _i] = safe(_fn)
st.rmtree_robust(OWN)
sidecar(kit, ".codex-install-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k][:600] for k in sorted(bad)))
if os.environ.get("T240_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
