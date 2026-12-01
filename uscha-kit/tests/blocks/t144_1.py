import importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
SKILL = os.path.join(kit, ".claude", "skills", "uscha-devloop")
FIX = os.path.join(kit, "tests", "fixtures", "uscha-top")
sys.path.insert(0, SKILL)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import fixture_tmp
import uscha_top
bad = []


def load_copy(dest, name):
    """uscha_top.py imported from ANOTHER directory: engine_path resolves from the module's
    own __file__, so the layouts can only be exercised by moving the file."""
    shutil.copyfile(os.path.join(SKILL, "uscha_top.py"), dest)
    spec = importlib.util.spec_from_file_location(name, dest)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- engine_path: the sibling first, then BOTH shipped skill-tree layouts, then an honest None
if os.path.realpath(uscha_top.engine_path() or "") != os.path.realpath(
        os.path.join(SKILL, "qa_ledger.py")):
    bad.append("engine_path did not prefer the sibling engine")
w = tempfile.mkdtemp(prefix="uscha-top-read-")
for layout in (("skills", "uscha-devloop"), (".claude", "skills", "uscha-devloop")):
    kroot = os.path.join(w, "kit-" + layout[0].strip("."))
    here = os.path.join(kroot, "a", "b", "c")
    os.makedirs(here)
    os.makedirs(os.path.join(kroot, *layout))
    io.open(os.path.join(kroot, *(layout + ("qa_ledger.py",))), "w").write("# stub\n")
    mod = load_copy(os.path.join(here, "uscha_top.py"), "utop_" + layout[0].strip("."))
    got = mod.engine_path()
    if not got or os.path.realpath(got) != os.path.realpath(
            os.path.join(kroot, *(layout + ("qa_ledger.py",)))):
        bad.append("engine_path missed the %s layout (%s)" % ("/".join(layout), got))
orphan = os.path.join(w, "orphan", "a", "b", "c")
os.makedirs(orphan)
mod_none = load_copy(os.path.join(orphan, "uscha_top.py"), "utop_orphan")
if mod_none.engine_path() is not None:
    bad.append("engine_path invented an engine where there is none")

# --- load_state: a frozen file is read as-is; a missing ledger and a failing engine each raise
# with the sentence the user sees, never an empty board
frozen_p = os.path.join(FIX, "state", "state-healthy.json")
frozen = uscha_top.load_state(frozen_p)
if frozen != json.load(io.open(frozen_p, encoding="utf-8")):
    bad.append("--state did not render the frozen object it was handed")
try:
    uscha_top.load_state(None, os.path.join(w, "NOPE.json"))
    bad.append("a missing ledger produced a board instead of an error")
except RuntimeError as exc:
    msg = str(exc)
    if "NOPE.json" not in msg or "--ledger" not in msg:
        bad.append("the missing-ledger message names neither the file nor the flag: %r" % msg)
live = os.path.join(w, "L.json")
io.open(live, "w", encoding="utf-8").write("{}")
angry = os.path.join(w, "angry-engine.py")
io.open(angry, "w", encoding="utf-8").write(
    "import sys\nsys.stderr.write('the engine refused, and this is why\\n')\nsys.exit(3)\n")
try:
    uscha_top.load_state(None, live, engine=angry)
    bad.append("an engine that failed still produced a board")
except RuntimeError as exc:
    if "the engine refused, and this is why" not in str(exc):
        bad.append("the engine's own message was swallowed: %r" % str(exc))
quiet = os.path.join(w, "quiet-engine.py")
io.open(quiet, "w", encoding="utf-8").write("import sys\nsys.exit(4)\n")
try:
    uscha_top.load_state(None, live, engine=quiet)
    bad.append("a silent failing engine still produced a board")
except RuntimeError as exc:
    if "top failed" not in str(exc):
        bad.append("a silent engine failure had no fallback message: %r" % str(exc))
real = uscha_top.load_state(
    None, os.path.join(fixture_tmp(os.path.join(FIX, "fixture-healthy")), "QA-LEDGER.json"),
    engine=os.path.join(SKILL, "qa_ledger.py"))
if (real.get("schema") or "").split("/")[0] != "uscha-top":
    bad.append("the live read did not return a top projection: %s" % real.get("schema"))


class _A(object):
    def __init__(self, ledger, state=None, human="operator"):
        self.ledger = ledger
        self.state = state
        self.human = human


# --- _reload: a ledger caught MID-WRITE keeps the last good board on screen. A traceback over
# a working terminal is the one outcome a poll must never produce.
truncated = os.path.join(w, "half.json")
io.open(truncated, "w", encoding="utf-8").write('{"schema": "uscha-top/v0.1", "obli')
kept = uscha_top._reload(frozen, _A(truncated))
if kept is not frozen:
    bad.append("a truncated ledger replaced the last good board instead of holding it")
if uscha_top._reload(frozen, _A(os.path.join(w, "gone.json"))) is not frozen:
    bad.append("a deleted ledger replaced the last good board")
# ...and a readable one DOES move: holding forever would be the mirror failure
moved = uscha_top._reload(frozen, _A(live, state=frozen_p))
if moved == frozen and moved is frozen:
    bad.append("_reload never re-reads: the board would be frozen for good")

# --- terminal_size and _print_frame: explicit size wins, the fallback is still a real size
if uscha_top.terminal_size(77, 21) != (77, 21):
    bad.append("an explicit --cols/--rows was not honoured")
c, r = uscha_top.terminal_size()
if not (isinstance(c, int) and isinstance(r, int) and c > 0 and r > 0):
    bad.append("the terminal-size fallback returned %r" % ((c, r),))
buf = io.StringIO()
saved_out = sys.stdout
sys.stdout = buf
try:
    uscha_top._print_frame(["one", "two"])
finally:
    sys.stdout = saved_out
if buf.getvalue() != "one\ntwo\n":
    bad.append("_print_frame emitted %r" % buf.getvalue())

# --- apply_verdict: four refusals, each naming its reason, and NONE of them touching a ledger
ob = {"id": "OBS-1", "repo": "backend-api"}
for label, args_, obj, want in (
        ("frozen --state", _A(live, state=frozen_p), ob, "frozen snapshot"),
        ("no selection", _A(live), None, "nothing to record"),
        ("no id", _A(live), {"repo": "backend-api"}, "nothing to record"),
        ("no repo", _A(live), {"id": "OBS-1"}, "curate needs one")):
    recorded, said = uscha_top.apply_verdict(obj, "preserve", args_,
                                             engine=os.path.join(SKILL, "qa_ledger.py"))
    if recorded:
        bad.append("%s was RECORDED" % label)
    if want not in said:
        bad.append("%s did not say why: %r" % (label, said))
recorded, said = uscha_top.apply_verdict(ob, "preserve", _A(live), engine=None)
# engine=None falls back to engine_path(), which finds the real sibling here, so this call
# reaches the engine and must come back as the ENGINE's refusal (an unknown OBS), not a crash
if recorded:
    bad.append("a verdict on an unknown observation was recorded")
if not said:
    bad.append("the engine's refusal came back empty")
if io.open(live, encoding="utf-8").read() != "{}":
    bad.append("a refused verdict still wrote to the ledger")

# --- drain_keys without a terminal drops nothing and does not raise (a pipe has no held key)
if uscha_top.drain_keys() != 0:
    bad.append("drain_keys claimed to drop input from a pipe")
if uscha_top.watch_paths(_A("L.json", state=None)) != ["L.json"]:
    bad.append("watch_paths did not watch the ledger")

print("OK 8 cases" if not bad else "BAD " + " | ".join(bad))
