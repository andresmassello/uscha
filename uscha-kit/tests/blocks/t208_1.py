import json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
HOOK = os.path.join(kit, "hooks", "block-approved-writes.py")
INSTALL = os.path.join(kit, "install-uscha.py")
G = chr(46) + "approved"
UP = G.upper()
LEGACY = "block-approved-writes" + chr(46) + "ps1"
TMPS = []
res, why = {}, {}


def hook(payload):
    p = subprocess.run([sys.executable, HOOK], input=json.dumps(payload), capture_output=True, text=True)
    return p.returncode


def raw(text):
    return subprocess.run([sys.executable, HOOK], input=text, capture_output=True, text=True).returncode


def bash(cmd):
    return hook({"tool_name": "Bash", "tool_input": {"command": cmd}})


def check(cases):
    bad = ["%s: got %s want %s" % (lab, got, want) for lab, got, want in cases if got != want]
    return not bad, "; ".join(bad[:4]) or "%d cases" % len(cases)


def case01():
    enum = "public enum PaymentState { PENDING, PaymentState" + UP + " }"
    return check([
        ("Write Foo.java with an enum constant", hook({"tool_name": "Write", "tool_input": {
            "file_path": "src/Foo.java", "content": "PaymentState" + UP + ";"}}), 0),
        ("Edit new_string with a TS member", hook({"tool_name": "Edit", "tool_input": {
            "file_path": "src/a.ts", "old_string": "x", "new_string": "Status" + UP}}), 0),
        ("Edit old_string with a lowercase mention", hook({"tool_name": "Edit", "tool_input": {
            "file_path": "src/a.md", "old_string": "x" + G, "new_string": "y"}}), 0),
        ("MultiEdit bodies", hook({"tool_name": "MultiEdit", "tool_input": {
            "file_path": "src/a.java", "edits": [{"old_string": enum, "new_string": "x" + G}]}}), 0),
        ("Agent prompt mentioning the suffix", hook({"tool_name": "Agent", "tool_input": {
            "prompt": "never write x" + G + ".json; Status" + UP}}), 0),
        ("Task prompt", hook({"tool_name": "Task", "tool_input": {"prompt": "mention x" + G}}), 0),
    ])


def case02():
    return check([
        ("Write to a golden json", hook({"tool_name": "Write", "tool_input": {
            "file_path": "tests/golden/x" + G + ".json", "content": "{}"}}), 2),
        ("Write to a name ending the suffix", hook({"tool_name": "Write", "tool_input": {
            "file_path": "tests/x" + G, "content": ""}}), 2),
        ("Edit of a golden path", hook({"tool_name": "Edit", "tool_input": {
            "file_path": "tests/golden/x" + G + ".json", "old_string": "a", "new_string": "b"}}), 2),
        ("uppercase path argument", hook({"tool_name": "Write", "tool_input": {
            "file_path": "tests/golden/x" + UP + ".json", "content": ""}}), 2),
        ("MultiEdit of a golden", hook({"tool_name": "MultiEdit", "tool_input": {
            "file_path": "t/x" + G + ".txt", "edits": []}}), 2),
        ("NotebookEdit notebook_path", hook({"tool_name": "NotebookEdit", "tool_input": {
            "notebook_path": "t/n" + G + ".ipynb", "new_source": "x"}}), 2),
        ("NotebookEdit of an ordinary notebook", hook({"tool_name": "NotebookEdit", "tool_input": {
            "notebook_path": "t/n.ipynb", "new_source": "x" + G}}), 0),
    ])


def case03():
    return check([
        ("echo an enum into Foo.java", bash("echo PaymentState" + UP + " > Foo.java"), 0),
        ("quoted enum redirect", bash("echo " + chr(34) + "Status" + UP + chr(34) + " > Foo.java"), 0),
        ("enum then semicolon", bash("echo Status" + UP + "; echo done > out.txt"), 0),
        ("enum then paren", bash("echo f(x" + UP + ") > o.txt"), 0),
        ("cp a received onto a golden json", bash("cp x.received.json x" + G + ".json"), 2),
        ("mv onto a name ending the suffix", bash("mv x.received.json dir/x" + G), 2),
        ("quoted golden path", bash("cp a " + chr(34) + "dir/x" + G + ".json" + chr(34)), 2),
        ("glob golden", bash("rm tests/*" + G + ".json"), 2),
        ("redirect onto a golden", bash("echo hi > x" + G + ".json"), 2),
        ("uppercase golden with a directory", bash("cp a tests/x" + UP + ".json"), 2),
        ("cat of a golden", bash("cat x" + G + ".json"), 0),
        ("diff of a golden", bash("diff x" + G + ".json x.received.json"), 0),
        ("unrelated command", bash("echo hello > out.txt"), 0),
    ])


def case04():
    return check([
        ("unknown tool path ending the suffix", hook({"tool_name": "SomeEditor", "tool_input": {
            "path": "t/x" + G + ".txt"}}), 2),
        ("unknown tool list of paths", hook({"tool_name": "SomeEditor", "tool_input": {
            "files": ["a.txt", "t/x" + G]}}), 2),
        ("unknown tool nested path key", hook({"tool_name": "Weird", "tool_input": {
            "edits": [{"destination": "x" + G + ".json"}]}}), 2),
        ("unknown tool free text only", hook({"tool_name": "SomeEditor", "tool_input": {
            "path": "a.txt", "content": "x" + G, "description": "x" + G + ".json"}}), 0),
        ("Read of a golden", hook({"tool_name": "Read", "tool_input": {"file_path": "x" + G}}), 0),
        ("malformed payload", raw("{not json"), 2),
        ("non-dict payload", raw("[1]"), 2),
    ])


def _run_installer(home, *args):
    env = dict(os.environ)
    p = subprocess.run([sys.executable, INSTALL] + list(args) + ["--home", home], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=env)
    return p


def _settings(home, cmds):
    os.makedirs(os.path.join(home, ".claude"), exist_ok=True)
    groups = [{"matcher": "*", "hooks": [{"type": "command", "command": c} for c in cmds]}]
    with open(os.path.join(home, ".claude", "settings.json"), "w", encoding="utf-8") as fh:
        json.dump({"theme": "sentinel", "hooks": {"PreToolUse": groups}}, fh)


def _commands(home):
    with open(os.path.join(home, ".claude", "settings.json"), encoding="utf-8") as fh:
        d = json.load(fh)
    return [h.get("command", "") for g in d["hooks"]["PreToolUse"] for h in g.get("hooks", [])]


def case05():
    home = tempfile.mkdtemp(prefix="gg05-")
    TMPS.append(home)
    legacy = "powershell -File C:/Users/u/.claude/hooks/" + LEGACY
    foreign = "python /opt/mine/other-hook.py"
    _settings(home, [legacy, foreign])
    dry = _run_installer(home, "install", "--target", "claude", "--dry-run", "--json")
    dry_ops = json.loads(dry.stdout).get("operations", []) if dry.returncode == 0 else []
    still = any(LEGACY in c for c in _commands(home))
    p = _run_installer(home, "install", "--target", "claude", "--json")
    if p.returncode != 0:
        return False, "install exit %s: %s" % (p.returncode, (p.stdout + p.stderr)[-200:])
    ops = json.loads(p.stdout).get("operations", [])
    cmds = _commands(home)
    ok = [
        ("dry-run leaves the legacy entry", still, True),
        ("dry-run plans the removal", any(o.get("action") == "remove-legacy-hook" for o in dry_ops), True),
        ("legacy entry gone", any(LEGACY in c for c in cmds), False),
        ("py guard registered once", sum(1 for c in cmds if "block-approved-writes.py" in c), 1),
        ("foreign hook kept", foreign in cmds, True),
        ("removal reported", any(o.get("action") == "remove-legacy-hook" for o in ops), True),
    ]
    return check(ok)


def case06():
    home = tempfile.mkdtemp(prefix="gg06-")
    TMPS.append(home)
    _settings(home, ["powershell -File C:/Users/u/.claude/hooks/" + LEGACY])
    j = _run_installer(home, "doctor", "--target", "claude", "--json")
    t = _run_installer(home, "doctor", "--target", "claude")
    try:
        st = json.loads(j.stdout)["targets"]["claude"]
    except Exception as exc:
        return False, "doctor json unreadable: %s" % exc
    clean = tempfile.mkdtemp(prefix="gg06c-")
    TMPS.append(clean)
    _run_installer(clean, "install", "--target", "claude", "--json")
    jc = _run_installer(clean, "doctor", "--target", "claude", "--json")
    try:
        stc = json.loads(jc.stdout)["targets"]["claude"]
    except Exception as exc:
        return False, "clean doctor json unreadable: %s" % exc
    return check([
        ("doctor json flags the legacy entry", st.get("legacy_hook_registered"), True),
        ("doctor text names the legacy file", LEGACY in (t.stdout + t.stderr), True),
        ("a clean install does not flag it (the key is absent)", "legacy_hook_registered" in stc, False),
        ("a clean install stays healthy", stc.get("healthy"), True),
    ])


def case07():
    def text(*parts):
        with open(os.path.join(root, *parts), encoding="utf-8") as fh:
            return fh.read()
    try:
        docs = {"hook": text("uscha-kit", "hooks", "block-approved-writes.py"),
                "ref": text("uscha-kit", "REFERENCE.md"), "const": text("CONSTITUTION.md"),
                "change": text("uscha-kit", "CHANGELOG-2.22.0.md"), "acc": text("ACCEPTANCE.md")}
    except OSError:
        return None, "repo root not available"
    miss = []
    if "path" not in docs["hook"].split("What it CANNOT do")[0].lower():
        miss.append("hook docstring does not state the path rule")
    for i in range(1, 8):
        if "AC-GG-%02d" % i not in docs["acc"]:
            miss.append("ACCEPTANCE lacks AC-GG-%02d" % i)
    for name in ("ref", "const", "change"):
        if "path" not in docs[name].lower() or "AC-GG" not in docs[name] and name == "change":
            miss.append("%s lacks the path-not-text claim" % name)
    if "anywhere in" in docs["ref"].lower() and "golden" in docs["ref"].lower().split("anywhere in")[1][:80]:
        miss.append("REFERENCE still claims a golden anywhere in the arguments")
    return not miss, "; ".join(miss) or "docs state the path rule"


try:
    for key, fn in (("AC-GG-01", case01), ("AC-GG-02", case02), ("AC-GG-03", case03), ("AC-GG-04", case04),
                    ("AC-GG-05", case05), ("AC-GG-06", case06), ("AC-GG-07", case07)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".golden-guard-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T208_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
