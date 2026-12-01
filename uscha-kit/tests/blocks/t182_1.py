import importlib.util, json, os, shlex, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
INST = os.path.join(kit, "install-uscha.py")
spec = importlib.util.spec_from_file_location("uscha_installer_t182", INST)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
BS = chr(92)
TMPS = []
res, why = {}, {}
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS"):
    ENV.pop(_k, None)

def sh_run(command, stdin=""):
    argv = mod.hook_shell_argv(command)
    if argv is None:
        return None
    return subprocess.run(argv, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace", timeout=60)

def inst(home, *args):
    return subprocess.run([sys.executable, INST] + list(args) + ["--home", home, "--json"],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          encoding="utf-8", env=ENV, timeout=300)

def new_home():
    d = tempfile.mkdtemp(prefix="uscha-hk-home-")
    TMPS.append(d)
    return d

def read_settings(home):
    with open(os.path.join(home, ".claude", "settings.json"), encoding="utf-8") as fh:
        return json.load(fh)

def commands_for(settings, name):
    return [h.get("command", "") for g in settings.get("hooks", {}).get("PreToolUse", [])
            for h in g.get("hooks", []) if name in h.get("command", "")]

def write_settings(home, data):
    with open(os.path.join(home, ".claude", "settings.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(data, indent=2) + chr(10))

def winpath(*parts):
    return "C:" + BS + BS.join(parts)

def measure():
    # --- AC-HK-01: the Windows-style formatter output has no backslash, keeps a path with spaces as
    # ONE word under POSIX parsing, and the POSIX form is the unchanged shlex quoting. Platform-independent.
    win_parts = [winpath("Python", "Python313", "python.exe"),
                 winpath("Users", "x", ".claude", "hooks", "guard-pr-gate.py")]
    sp_parts = [winpath("Program Files", "Python313", "python.exe"),
                winpath("Users", "Ana Maria", ".claude", "hooks", "guard-pr-gate.py")]
    cmd_win = mod.format_hook_command(win_parts, True)
    cmd_sp = mod.format_hook_command(sp_parts, True)
    posix_parts = ["/usr/bin/python3", "/home/a b/.claude/hooks/guard-pr-gate.py"]
    cmd_posix = mod.format_hook_command(posix_parts, False)
    res["AC-HK-01"] = bool(
        BS not in cmd_win and BS not in cmd_sp
        and shlex.split(cmd_win) == [p.replace(BS, "/") for p in win_parts]
        and shlex.split(cmd_sp) == [p.replace(BS, "/") for p in sp_parts]
        and cmd_posix == " ".join(shlex.quote(p) for p in posix_parts)
        and mod.hook_command("/x/y.py") == mod.format_hook_command([sys.executable, "/x/y.py"], os.name == "nt"))
    why["AC-HK-01"] = "win=%r sp=%r posix=%r" % (cmd_win, cmd_sp, cmd_posix)

    # --- AC-HK-02: the formatted command is EXECUTED by the host shell (bash -c, Git Bash on Windows)
    # for a script in a directory with a space and rc is 0; the old list2cmdline form fails there
    # (the red probe, Windows only: on POSIX the old form was already bash-safe).
    d = tempfile.mkdtemp(prefix="uscha hk space ")
    TMPS.append(d)
    script = os.path.join(d, "probe hook.py")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write("import sys" + chr(10) + "sys.stdin.read()" + chr(10) + "print(" + chr(34) + "HK-RAN" + chr(34) + ")" + chr(10))
    cmd = mod.format_hook_command([sys.executable, script], os.name == "nt")
    r = sh_run(cmd)
    if r is None:
        res["AC-HK-02"] = None
        why["AC-HK-02"] = "no host shell found"
    else:
        ok = r.returncode == 0 and "HK-RAN" in r.stdout
        if os.name == "nt":
            ro = sh_run(subprocess.list2cmdline([sys.executable, script]))
            ok = ok and ro is not None and ro.returncode != 0
        res["AC-HK-02"] = bool(ok)
        why["AC-HK-02"] = "rc=%s out=%r err=%r" % (r.returncode, r.stdout[:40], r.stderr[:120])

    # --- AC-HK-03: doctor EXECUTES the registered command. A healthy install runs (checks true, exit 0);
    # a registration whose command exits 127 (the old backslash form) is registered but NOT healthy.
    hs = sh_run("true")
    home = new_home()
    r_inst = inst(home, "install", "--target", "claude")
    r_ok = inst(home, "doctor", "--target", "claude")
    if hs is None:
        res["AC-HK-03"] = None
        why["AC-HK-03"] = "no host shell found"
    else:
        j_ok = json.loads(r_ok.stdout)["targets"]["claude"] if r_ok.stdout.strip() else {}
        settings = read_settings(home)
        old_py = winpath("no", "such", "python.exe")
        for g in settings["hooks"]["PreToolUse"]:
            for h in g["hooks"]:
                for nm in ("block-approved-writes.py", "guard-pr-gate.py"):
                    if nm in h.get("command", ""):
                        h["command"] = old_py + " " + winpath("x", ".claude", "hooks", nm)
        write_settings(home, settings)
        r_bad = inst(home, "doctor", "--target", "claude")
        j_bad = json.loads(r_bad.stdout)["targets"]["claude"] if r_bad.stdout.strip() else {}
        r_txt = subprocess.run([sys.executable, INST, "doctor", "--target", "claude", "--home", home],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               encoding="utf-8", env=ENV, timeout=300)
        c_ok, c_bad = j_ok.get("checks", {}), j_bad.get("checks", {})
        res["AC-HK-03"] = bool(
            r_inst.returncode == 0 and r_ok.returncode == 0 and c_ok.get("hook_runs") is True
            and c_ok.get("pr_hook_runs") is True and j_ok.get("golden_guard") == "enforced"
            and r_bad.returncode != 0 and c_bad.get("hook_registered") is True
            and c_bad.get("pr_hook_registered") is True and c_bad.get("hook_runs") is False
            and c_bad.get("pr_hook_runs") is False and j_bad.get("golden_guard") == "advisory"
            and j_bad.get("pr_guard") == "advisory"
            and r_txt.returncode != 0 and "block-approved-writes.py exited 127" in r_txt.stdout)
        why["AC-HK-03"] = "inst=%s ok=%s %r bad=%s %r txt=%r" % (
            r_inst.returncode, r_ok.returncode, c_ok, r_bad.returncode, c_bad, r_txt.stdout[:200])

    # --- AC-HK-04: install over the old backslash entries REPLACES them (one entry per hook, bash-safe
    # form, foreign hook kept) and the hooks then run.
    home = new_home()
    inst(home, "install", "--target", "claude")
    settings = read_settings(home)
    hooks_dir = os.path.join(home, ".claude", "hooks").replace("/", BS)
    old_py = winpath("no", "such", "python.exe")
    foreign = {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo foreign-hook"}]}
    settings["hooks"]["PreToolUse"] = [
        foreign,
        {"matcher": "*", "hooks": [{"type": "command", "command": old_py + " " + hooks_dir + BS + "block-approved-writes.py"}]},
        {"matcher": "*", "hooks": [{"type": "command", "command": old_py + " " + hooks_dir + BS + "guard-pr-gate.py"}]}]
    write_settings(home, settings)
    r2 = inst(home, "install", "--target", "claude")
    after = read_settings(home)
    gold = commands_for(after, "block-approved-writes.py")
    prg = commands_for(after, "guard-pr-gate.py")
    foreign_kept = commands_for(after, "foreign-hook") == ["echo foreign-hook"]
    healthy = True
    if hs is not None:
        healthy = inst(home, "doctor", "--target", "claude").returncode == 0
    res["AC-HK-04"] = bool(
        r2.returncode == 0 and len(gold) == 1 and len(prg) == 1
        and "such" not in gold[0] and "such" not in prg[0]
        and foreign_kept and healthy
        and (os.name != "nt" or (BS not in gold[0] and BS not in prg[0])))
    why["AC-HK-04"] = "rc=%s gold=%r prg=%r foreign=%s healthy=%s" % (r2.returncode, gold, prg, foreign_kept, healthy)

    # --- AC-HK-05: with NO host shell found the hook run is unmeasured -- the target is not healthy
    # and both guards read advisory; never OK without a real run. (hook_shell_argv is stubbed.)
    home = new_home()
    inst(home, "install", "--target", "claude")
    real = mod.hook_shell_argv
    mod.hook_shell_argv = lambda command: None
    try:
        st = mod.target_status(mod.Path(home), "claude")
    finally:
        mod.hook_shell_argv = real
    c5 = st.get("checks", {})
    res["AC-HK-05"] = bool(
        c5.get("hook_runs") == "unmeasured" and c5.get("pr_hook_runs") == "unmeasured"
        and st.get("healthy") is False and st.get("golden_guard") == "advisory"
        and st.get("pr_guard") == "advisory" and "no Git Bash" in " ".join(c5.get("hook_run_detail", {}).values()))
    why["AC-HK-05"] = "checks=%r guards=%s/%s healthy=%s" % (c5, st.get("golden_guard"), st.get("pr_guard"), st.get("healthy"))

    # --- AC-HK-06 (2.18.0): a RELATIVE --home that does not exist yet still registers ABSOLUTE hook paths
    # (Windows + Python 3.8: Path.resolve() of a missing path stays relative, so the registered command
    # pointed at a file only reachable from the install cwd) and doctor, run from that cwd, executes them.
    # Red today only on that cell; the absolute-path check is meaningful on every platform.
    base = tempfile.mkdtemp(prefix="uscha-hk-rel-")
    TMPS.append(base)
    def rel_inst(*args):
        return subprocess.run([sys.executable, INST] + list(args) + ["--home", "rel-home", "--json"],
                              cwd=base, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              encoding="utf-8", env=ENV, timeout=300)
    r_rel = rel_inst("install", "--target", "claude")
    cmds = []
    try:
        st_rel = read_settings(os.path.join(base, "rel-home"))
        for nm in ("block-approved-writes.py", "guard-pr-gate.py"):
            cmds += commands_for(st_rel, nm)
    except (OSError, ValueError):
        st_rel = None
    abs_ok = bool(st_rel) and len(cmds) == 2 and all(os.path.isabs(shlex.split(c)[-1]) for c in cmds)
    runs_ok = True
    if hs is not None:
        r_doc = rel_inst("doctor", "--target", "claude")
        try:
            c_rel = json.loads(r_doc.stdout)["targets"]["claude"].get("checks", {})
        except (ValueError, KeyError):
            c_rel = {}
        runs_ok = r_doc.returncode == 0 and c_rel.get("hook_runs") is True and c_rel.get("pr_hook_runs") is True
    res["AC-HK-06"] = bool(r_rel.returncode == 0 and abs_ok and runs_ok)
    why["AC-HK-06"] = "rc=%s cmds=%r abs=%s runs=%s" % (r_rel.returncode, cmds, abs_ok, runs_ok)

try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".hk-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
