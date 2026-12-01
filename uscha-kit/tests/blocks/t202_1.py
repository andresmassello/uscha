import importlib.util, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
SKILLS = os.path.join(kit, ".claude", "skills")
TMPS, res, why = [], {}, {}


def tmp(prefix):
    d = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    TMPS.append(d)
    return d


def skill_names():
    return sorted(d for d in os.listdir(SKILLS) if os.path.isfile(os.path.join(SKILLS, d, "SKILL.md")))


def path_problem(plugin_root, value):
    """None when value passes the rules Codex applies to a plugin component path, else the reason."""
    if not isinstance(value, str) or not value.startswith("./"):
        return "does not start with ./"
    if value.startswith("/") or (len(value) > 1 and value[1] == ":") or os.path.isabs(value):
        return "is absolute"
    if ".." in value.replace("\\", "/").split("/"):
        return "has a .. component"
    full = os.path.realpath(os.path.join(plugin_root, value))
    base = os.path.realpath(plugin_root)
    if os.path.commonpath([full, base]) != base:
        return "escapes the plugin root"
    if not os.path.isdir(full):
        return "directory does not exist"
    return None


def holds_every_skill(directory):
    miss = [n for n in skill_names() if not os.path.isfile(os.path.join(directory, n, "SKILL.md"))]
    return ("missing SKILL.md: " + ", ".join(miss)) if miss else None


def git(*args):
    try:
        p = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    except Exception:
        return None
    return p.stdout if p.returncode == 0 else None


def case30():
    out = git("ls-files", "uscha-kit/skills")
    if out is None:
        return None, "no git"
    left = [f for f in out.splitlines() if f.strip()]
    if left:
        return False, "still tracked: %s" % ", ".join(left[:3])
    if os.path.exists(os.path.join(kit, "skills")):
        return False, "uscha-kit/skills exists on disk"
    return True, "no tracked file under uscha-kit/skills/"


def case31():
    m = json.load(open(os.path.join(kit, ".codex-plugin", "plugin.json"), encoding="utf-8"))
    value = m.get("skills")
    bad = path_problem(kit, value)
    if bad:
        return False, "skills=%r %s" % (value, bad)
    if value != "./.claude/skills/":
        return False, "skills=%r, the canonical tree is ./.claude/skills/" % value
    bad = holds_every_skill(os.path.join(kit, value))
    return (False, bad) if bad else (True, "skills=%r passes the Codex rules, %d skills" % (value, len(skill_names())))


def case32():
    home = tmp("uscha-ux32-")
    p = subprocess.run([sys.executable, os.path.join(kit, "install-uscha.py"), "install", "--target", "codex",
                        "--home", home, "--json"], capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if p.returncode != 0:
        return False, "install exit %d: %s" % (p.returncode, (p.stderr or p.stdout)[:120])
    plug = os.path.join(home, "plugins", "uscha")
    m = json.load(open(os.path.join(plug, ".codex-plugin", "plugin.json"), encoding="utf-8"))
    if m.get("skills") != "./skills/":
        return False, "staged manifest skills=%r, expected ./skills/" % m.get("skills")
    bad = path_problem(plug, m["skills"]) or holds_every_skill(os.path.join(plug, "skills"))
    if bad:
        return False, "staged tree: " + bad
    shipped = json.load(open(os.path.join(kit, ".codex-plugin", "plugin.json"), encoding="utf-8"))
    ver = open(os.path.join(kit, "VERSION"), encoding="utf-8").read().split()[-1]
    keep = {k: v for k, v in m.items() if k not in ("skills", "version")}
    if m.get("version") != ver or keep != {k: v for k, v in shipped.items() if k not in ("skills", "version")}:
        return False, "the staged manifest differs from the shipped one beyond skills and version"
    return True, "staged at plugins/uscha/skills/, manifest says ./skills/, %d skills" % len(skill_names())


def case33():
    if not shutil.which("npm"):
        return None, "no npm"
    cache = tmp("uscha-ux33-")
    p = subprocess.run(["npm", "pack", "--dry-run", "--json"], cwd=root, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=dict(os.environ, npm_config_cache=cache),
                       shell=(os.name == "nt"))
    try:
        raw = json.loads(p.stdout)
        d = raw[0] if isinstance(raw, list) else list(raw.values())[0]
        files = {f["path"] for f in d["files"]}
    except Exception as exc:
        return None, "npm pack unreadable: %s" % exc
    miss = [n for n in skill_names() if "uscha-kit/.claude/skills/%s/SKILL.md" % n not in files]
    if miss:
        return False, "pack lacks the SKILL.md of: " + ", ".join(miss)
    stray = sorted(f for f in files if f.startswith("uscha-kit/skills/"))
    return (False, "pack lists %s" % ", ".join(stray[:3])) if stray else (True, "%d files, one skill tree" % len(files))


def case34():
    path = os.path.join(root, "tools", "gen-skill-blocks.py")
    if not os.path.isfile(path):
        return None, "no tools/"
    spec = importlib.util.spec_from_file_location("genblocks202", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    trees = [t.replace(os.sep, "/") for t in mod.TREES]
    if trees != ["uscha-kit/.claude/skills"]:
        return False, "TREES=%r" % (trees,)
    p = subprocess.run([sys.executable, path, "--check"], capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    return (p.returncode == 0, "--check exit %d over %d regions" % (p.returncode, len(skill_names())))


def case35():
    d = tmp("uscha-ux35-")
    os.makedirs(os.path.join(d, "skills"))
    rejects = ("skills/", "./../x/", "./a/../skills/", "/abs/skills/", "./nope/", "./skills/../../x/", None, "")
    wrong = [k for k in rejects if path_problem(d, k) is None]
    if wrong:
        return False, "accepted: %r" % (wrong,)
    if path_problem(d, "./skills/") is not None:
        return False, "rejected a valid path"
    return True, "%d bad shapes rejected, the good one accepted" % len(rejects)


try:
    for key, fn in (("AC-UX-30", case30), ("AC-UX-31", case31), ("AC-UX-32", case32), ("AC-UX-33", case33),
                    ("AC-UX-34", case34), ("AC-UX-35", case35)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".mirror-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T202_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
