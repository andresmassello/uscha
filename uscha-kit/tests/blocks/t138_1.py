import ast, io, json, os, subprocess, sys, tempfile, unicodedata
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, fixture_tmp
SKILL = os.path.join(kit, ".claude", "skills", "uscha-devloop")
TUI = os.path.join(SKILL, "uscha_top.py")
FIX = os.path.join(kit, "tests", "fixtures", "uscha-top")
GOLD = os.path.join(FIX, "golden")
res = {}

sys.path.insert(0, SKILL)
import uscha_top


def state(name):
    with io.open(os.path.join(FIX, "state", "state-%s.json" % name), encoding="utf-8") as fh:
        return json.load(fh)


def golden(name, cols, rows):
    p = os.path.join(GOLD, "%s-%dx%d.golden.txt" % (name, cols, rows))
    with io.open(p, encoding="utf-8") as fh:
        return fh.read().split("\n")[:-1]


# "wide" (1.90.0) is the fixture the display-width work needed and did not have: a CJK
# project name, a full-width gate cell and a CJK feed line, so every width computation is
# exercised in COLUMNS and not in codepoints. It travels with the others through the golden
# oracle (AC-T-19) and the frame-geometry criterion (AC-T-21).
NAMES = ("healthy", "stale-quarantine", "honesty-negative", "wide")
SIZES = ((100, 32), (80, 24))

# AC-T-19: pure and byte-identical against the committed frames, at both canonical sizes.
ok = True
for n in NAMES:
    s = state(n)
    frozen = json.dumps(s, sort_keys=True)
    for cols, rows in SIZES:
        got = uscha_top.render(s, (cols, rows), sel=0, plain=True)
        if got != golden(n, cols, rows):
            ok = False
        if got != uscha_top.render(s, (cols, rows), sel=0, plain=True):
            ok = False            # same input twice: not merely equal, IDENTICAL
    if json.dumps(s, sort_keys=True) != frozen:
        ok = False                # a pure function does not mutate what it was handed
# the VERDICTS frames (M3) are the same oracle over the same fixture: pure, and byte-identical
# against the committed snapshot at both canonical sizes.
sq19 = state("stale-quarantine")
for cols, rows in SIZES:
    got = uscha_top.render(sq19, (cols, rows), sel=0, plain=True, mode="verdicts")
    p = os.path.join(GOLD, "stale-quarantine-verdicts-%dx%d.golden.txt" % (cols, rows))
    with io.open(p, encoding="utf-8") as fh:
        if got != fh.read().split("\n")[:-1]:
            ok = False
    if got != uscha_top.render(sq19, (cols, rows), sel=0, plain=True, mode="verdicts"):
        ok = False
# purity is a property, not a promise: render from a directory with no ledger and no engine
cwd = os.getcwd()
tmp = tempfile.mkdtemp(prefix="uscha-top-pure-")
try:
    os.chdir(tmp)
    if uscha_top.render(state("healthy"), (100, 32), sel=0, plain=True) != golden("healthy", 100, 32):
        ok = False
finally:
    os.chdir(cwd)
res["AC-T-19"] = bool(ok)

# a genuinely empty project (zero tagged obligations) is its own honesty case, not merely
# "unmeasured": DONE 0/0 (0%) with no suffix, the "nothing to measure yet" line, and never a
# fabricated 100%.
ok = True
for cols, rows in SIZES:
    frame = uscha_top.render(state("empty"), (cols, rows), sel=0, plain=True)
    if frame != golden("empty", cols, rows):
        ok = False
    if not any("nothing to measure yet" in ln for ln in frame):
        ok = False
    head = [ln for ln in frame if ln.startswith("DONE ")]
    if len(head) != 1 or "DONE 0/0 (0%)" not in head[0] or "unmeasured" in head[0]:
        ok = False
    if any("100%" in ln for ln in frame):
        ok = False
res["reg-empty-project-honest"] = bool(ok)

# AC-T-23: the frame that fails a cheating renderer. Asserted over the LIVE render, not
# only over the committed snapshot -- a criterion that reads its own golden would be
# satisfied by regenerating the golden, which is the failure mode it exists to catch.
ok = True
for cols, rows in SIZES:
    frame = uscha_top.render(state("honesty-negative"), (cols, rows), sel=0, plain=True)
    head = [ln for ln in frame if ln.startswith("DONE ")]
    if len(head) != 1 or "96%" not in head[0] or "1 unmeasured" not in head[0]:
        ok = False
    if any("100%" in ln for ln in head):
        ok = False
    if frame != golden("honesty-negative", cols, rows):
        ok = False
res["AC-T-23"] = bool(ok)

# AC-T-21: the 80x24 floor -- exact height, nothing wider than the terminal, the BOARD
# survives and the feed is what gets shortened.
# "wider than the terminal" is measured in DISPLAY COLUMNS (1.90.0): len() counts codepoints,
# and a CJK line len() calls 80 draws 160 -- the exact hole this criterion used to have.
DW = uscha_top._dw
ok = True
for n in NAMES:
    for cols, rows in SIZES:
        f = uscha_top.render(state(n), (cols, rows), sel=0, plain=True)
        if len(f) != rows or any(DW(ln) > cols for ln in f):
            ok = False
    wide = uscha_top.render(state(n), (100, 32), sel=0, plain=True)
    tight = uscha_top.render(state(n), (80, 24), sel=0, plain=True)
    rows_wide = [ln for ln in wide if ln.startswith(("> AC-", "  AC-"))]
    rows_tight = [ln for ln in tight if ln.startswith(("> AC-", "  AC-"))]
    if not rows_tight or len(rows_tight) > len(rows_wide):
        ok = False
    if not any(ln.startswith("DONE ") for ln in tight):
        ok = False
# ...and the width promise holds at EVERY size, not only the two canonical ones: the wide
# fixture swept across the whole usable range is where a codepoint measurement shows up as a
# frame twice the terminal.
wide_state = state("wide")
for cols in range(20, 121):
    f = uscha_top.render(wide_state, (cols, 32), sel=0, plain=True)
    if len(f) != 32 or any(DW(ln) > cols for ln in f):
        ok = False
res["AC-T-21"] = bool(ok)

# The measurement itself, and the cut built on it. Three classes and no font metric: Wide and
# Fullwidth cost 2, a combining mark costs 0, everything else 1 -- and East Asian *Ambiguous*
# costs 1, which is why the frames captured before _dw existed are still byte-identical.
ok = (DW("A") == 1 and DW(chr(0x4E2D)) == 2 and DW(chr(0xFF21)) == 2
      and DW("e" + chr(0x301)) == 1 and DW("") == 0
      and all(DW(g) == 1 for g in (chr(0x2026), chr(0xB7), chr(0x2500), chr(0x2502),
                                   chr(0x2581), chr(0x2014))))
# _cut fits, and never spends a column it did not have to: a wide character at the boundary
# is dropped WHOLE (one column short is correct, half a glyph is not), so the cut lands on
# the width asked for or exactly one below it -- never lower, never over.
sample = chr(0x4E2D) * 6 + "abc" + chr(0xFF21) * 3      # 21 columns, 12 codepoints
for w in range(0, 30):
    piece = uscha_top._cut(sample, w)
    # at or below the string's own width the cut must spend everything it can: short by one
    # column when a wide character straddles the boundary, never short by two
    if DW(piece) > w or (0 < w <= DW(sample) and DW(piece) < w - 1):
        ok = False
    if w > DW(sample) and piece != sample:
        ok = False                    # room to spare cuts nothing at all
    if not sample.startswith(piece):
        ok = False                    # a prefix, never a re-encoding
# _pad completes to the width in columns, so the next field starts where the header says
if DW(uscha_top._pad(chr(0x4E2D) * 2, 9)) != 9 or DW(uscha_top._pad("ab", 9)) != 9:
    ok = False
# _wrap hard-splits a single over-wide token without halving a character, and drops nothing
long_word = chr(0x4E2D) * 20
wrapped = uscha_top._wrap(long_word, 9)
if "".join(wrapped) != long_word or any(DW(ln) > 9 for ln in wrapped):
    ok = False
res["reg-top-display-width-in-columns"] = bool(ok)

# C1 and the format characters: invisible input must not be able to move what IS visible.
# Both guards are asserted -- the engine's `_top_clean`, where the text is derived, and the
# renderer's `_safe`, which also sees a frozen state file a human wrote.
INVISIBLE = chr(0x200B) + chr(0x9B) + chr(0xAD) + chr(0x202E) + chr(0x80)


def _has_invisible(s):
    return any(0x80 <= ord(c) <= 0x9F or unicodedata.category(c) == "Cf" for c in s)


ok = (not _has_invisible(uscha_top._safe("a" + INVISIBLE + "b"))
      and uscha_top._safe("a" + INVISIBLE + "b") == "ab")
import qa_ledger as _ql
if _ql._top_clean("a" + INVISIBLE + "b") != "ab":
    ok = False
# and none of it survives into a frame: the wide fixture carries the whole set in one event
poisoned_w = json.loads(json.dumps(wide_state))
poisoned_w["project"] = "proj" + INVISIBLE
poisoned_w["events_tail"][0]["text"] = "head" + INVISIBLE + "tail"
for cols, rows in SIZES:
    pw = uscha_top.render(poisoned_w, (cols, rows), sel=0, plain=True)
    if any(_has_invisible(ln) for ln in pw):
        ok = False
    if not any("headtail" in ln for ln in pw):
        ok = False                    # stripped, not swallowed
    if not any("proj" in ln for ln in pw):
        ok = False
res["reg-top-c1-and-format-chars-stripped"] = bool(ok)

# AC-T-08 (2.21.0): the ladder is the four states the engine assigns, and the palette and the hints carry
# exactly those -- UNMEASURED wears the gray, never the PASS green, on every row that is not measured.
P = uscha_top.PALETTE
LADDER4 = ("UNMEASURED", "MEASURED_PASS", "MEASURED_FAIL", "QUARANTINE")
ok = (set(P) == set(LADDER4) and set(uscha_top.ACTIONS) == set(LADDER4)
      and P["UNMEASURED"] != P["MEASURED_PASS"])
colored = uscha_top.render(state("stale-quarantine"), (100, 32), sel=0, plain=False)
green = "\x1b[" + P["MEASURED_PASS"] + "m"
gray = "\x1b[" + P["UNMEASURED"] + "m"
gray_rows = 0
for ln in colored:
    if "UNMEASURED" in ln and "AC-" in ln:
        gray_rows += 1
        if green in ln or gray not in ln:
            ok = False
res["AC-T-08"] = bool(ok and gray_rows >= 1)

# AC-T-07: one row per obligation, stable by id, each state wearing ITS colour. Asserted on
# the coloured render, because the golden frames are plain by design -- without this the
# palette would be a claim no criterion measures.
WANT_SGR = {"MEASURED_PASS": "32", "MEASURED_FAIL": "31", "QUARANTINE": "33",
            "UNMEASURED": "90"}
ok = uscha_top.PALETTE == WANT_SGR
sq = state("stale-quarantine")
coloured = uscha_top.render(sq, (100, 32), sel=0, plain=False)
rows = [ln for ln in coloured if "AC-" in ln and "  ACTION" not in ln]
if len(rows) != len(sq["obligations"]):
    ok = False
for ln, o in zip(rows, sq["obligations"]):
    if o["id"] not in ln:
        ok = False                      # stable order: row i is obligation i, by id
    want = "\x1b[" + WANT_SGR[o["state"]] + "m" + o["state"]
    if want not in ln:
        ok = False
    for st, sgr in WANT_SGR.items():
        if st != o["state"] and ("\x1b[" + sgr + "m" + st) in ln:
            ok = False                  # no row wears the colour of another state
plain_rows = [ln for ln in uscha_top.render(sq, (100, 32), sel=0, plain=True)
              if ln.startswith(("> AC-", "  AC-"))]
if [ln[2:10].strip() for ln in plain_rows] != [o["id"] for o in sq["obligations"]]:
    ok = False
res["AC-T-07"] = bool(ok)

# AC-T-18: stdlib only, importable, and runnable through python -m -- the kit ships no
# dependency and this criterion is what keeps it that way.
STDLIB = {"argparse", "json", "os", "shutil", "subprocess", "sys", "time", "ctypes",
          "msvcrt", "select", "termios", "tty", "unicodedata"}
tree = ast.parse(io.open(TUI, encoding="utf-8").read())
imported = set()
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        for a in node.names:
            imported.add(a.name.split(".")[0])
    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        imported.add(node.module.split(".")[0])
ok = imported <= STDLIB
d = fixture_tmp(os.path.join(FIX, "fixture-honesty-negative"))   # outside git (2.10.0)
r = subprocess.run([sys.executable, "-m", "uscha_top", "--ledger", "QA-LEDGER.json",
                    "--once", "--cols", "100", "--rows", "32"],
                   cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   env=dict(os.environ, PYTHONPATH=SKILL))
if r.returncode != 0:
    ok = False
res["AC-T-18"] = bool(ok)

# AC-T-20: no TTY (a pipe, CI, a redirect) prints ONE plain frame and exits 0 -- no escape
# byte is ever fired at something that cannot interpret it.
r = subprocess.run([sys.executable, TUI, "--ledger", "QA-LEDGER.json",
                    "--cols", "100", "--rows", "32"],
                   cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
ok = r.returncode == 0 and chr(27).encode("ascii") not in r.stdout
piped = r.stdout.decode("utf-8").replace(chr(13), "").split(chr(10))[:-1]
if len(piped) != 32:
    ok = False                          # ONE frame, exactly the height it was asked for
if not any(ln.startswith("DONE 23/24 (96%)") for ln in piped):
    ok = False
res["AC-T-20"] = bool(ok)

# AC-T-22: the Windows VT gate reports honestly, and the keymap is testable without a
# terminal (the driver is not what is under test -- the dispatch is).
ok = isinstance(uscha_top.enable_vt(), bool)
if os.name != "nt" and uscha_top.enable_vt() is not True:
    ok = False
if uscha_top.dispatch("q", 0, 8) != (0, True, False):
    ok = False
if uscha_top.dispatch("j", 0, 8) != (1, False, False):
    ok = False
if uscha_top.dispatch("k", 0, 8) != (0, False, False):
    ok = False
if uscha_top.dispatch("j", 7, 8) != (7, False, False):
    ok = False
if uscha_top.dispatch("r", 3, 8) != (3, False, True):
    ok = False
res["AC-T-22"] = bool(ok)

# missing ledger: a friendly message on stderr, exit 1, no traceback -- the ledger-not-found
# path is the FIRST thing a fresh clone hits, so it must not read as a crash.
r = subprocess.run([sys.executable, TUI, "--once", "--ledger", "DOES-NOT-EXIST.json"],
                   cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
res["reg-ledger-not-found"] = bool(
    r.returncode == 1 and b"not found" in r.stderr and b"Traceback" not in r.stdout)

# AC-T-19b (a py3.8 byte-identity frame, gated on a uv-installed cpython-3.8 under one
# hard-coded Windows path) was DELETED in 1.94.1: the glob never matched on any CI cell nor on
# the release machine, so `ok38` stayed True by absence and the case was green without ever
# running. It was also excluded from the sidecar, so it closed no criterion and appeared in no
# ACCEPTANCE.md row. A check that cannot go red measures nothing; the real py3.8 evidence is
# the smoke matrix's own py3.8 cells, which DO run this file end to end.

# AC-T-12 (M2): the mtime poll. What is measured here is the POLLING PRIMITIVE and the
# rendered feed -- NOT a driven TTY session: the interactive loop needs a terminal this
# suite does not have, and a test that pretended otherwise would be the over-claim the
# golden frames exist to prevent. The primitive is where the honesty lives anyway: it must
# flip on a real disk change and must NOT flip otherwise, or the board either misses a
# write or re-reads the ledger forever.
ok = True
tmp_poll = tempfile.mkdtemp(prefix="uscha-top-poll-")
watched = os.path.join(tmp_poll, "QA-LEDGER.json")
io.open(watched, "w", encoding="utf-8").write("{}")
moved, seen = uscha_top._changed([watched], {})
if not moved:
    ok = False                    # the first look at a file that exists IS news
moved, seen = uscha_top._changed([watched], seen)
if moved:
    ok = False                    # nobody touched it: no re-read, no busy loop
stt = os.stat(watched)
os.utime(watched, (stt.st_atime + 5, stt.st_mtime + 5))
moved, seen = uscha_top._changed([watched], seen)
if not moved:
    ok = False                    # a disk change is seen on the NEXT cycle
moved, seen = uscha_top._changed([watched], seen)
if moved:
    ok = False
# SIZE is half the snapshot on purpose: a coarse filesystem clock can hand back the very
# same mtime for a rewrite that happened inside its resolution, and a poll that watched the
# clock alone would show a stale board with no way to notice.
stt = os.stat(watched)
io.open(watched, "w", encoding="utf-8").write("{" + chr(34) + "a" + chr(34) + ": 1}")
os.utime(watched, (stt.st_atime, stt.st_mtime))
moved, seen = uscha_top._changed([watched], seen)
if not moved:
    ok = False                    # same mtime, different length: still a change
os.remove(watched)
moved, seen = uscha_top._changed([watched], seen)
if not moved:
    ok = False                    # a ledger deleted under the app is a change, not a crash
if uscha_top._changed([watched], seen)[0]:
    ok = False                    # and a path that stays missing stays quiet


class _Args(object):
    ledger = "L.json"
    state = None


if uscha_top.watch_paths(_Args()) != ["L.json"]:
    ok = False
_Args.state = "S.json"
if uscha_top.watch_paths(_Args()) != ["S.json"]:
    ok = False
if uscha_top.build_parser().parse_args([]).refresh != 2.0:
    ok = False
if uscha_top.MIN_REFRESH != 0.5:
    ok = False

# the other half of the same criterion: one --once frame over a fixture WITH steps carries
# the feed the engine derived -- timestamp, level letter, text -- and not one escape byte.
d2 = fixture_tmp(os.path.join(FIX, "fixture-stale-quarantine"))   # outside git (2.10.0)
r = subprocess.run([sys.executable, TUI, "--ledger", "QA-LEDGER.json", "--once",
                    "--cols", "100", "--rows", "32"],
                   cwd=d2, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
frame = r.stdout.decode("utf-8").replace(chr(13), "").split(chr(10))[:-1]
if r.returncode != 0 or chr(27).encode("ascii") in r.stdout:
    ok = False
sq = state("stale-quarantine")
evs = sq.get("events_tail") or []
LETTER = {"pass": "P", "fail": "F", "human": "H", "unmeasured": "U", "info": "I"}
if len(evs) < 5 or len(set(e.get("level") for e in evs)) < 5:
    ok = False                    # a fixture that misses a level proves nothing about it
for e in evs:
    if "  %s  %s  %s" % (e.get("ts"), LETTER[e.get("level")], e.get("text")) not in frame:
        ok = False
if not any(ln.startswith("feed ") and "newest first" in ln for ln in frame):
    ok = False
# per-level colour belongs to the coloured path, and it colours the LETTER, so that frame
# and the plain one keep identical geometry and the golden oracle still compares text
col = uscha_top.render(sq, (100, 32), sel=0, plain=False)
if not any(chr(27) + "[31mF" in ln for ln in col):
    ok = False
if not any(chr(27) + "[33mH" in ln for ln in col):
    ok = False
if any(chr(27) in ln for ln in uscha_top.render(sq, (100, 32), sel=0, plain=True)):
    ok = False
# the SECOND sanitizer, the one in the renderer: render() also takes a frozen state file a
# human wrote, so a control byte arriving in an event text must die on the way out too
poisoned = json.loads(json.dumps(sq))
poisoned["events_tail"][0]["text"] = "boom" + chr(27) + "[31m" + chr(0) + "tail"
pf = uscha_top.render(poisoned, (100, 32), sel=0, plain=True)
if any(chr(27) in ln or chr(0) in ln for ln in pf):
    ok = False
if not any("boom" in ln for ln in pf):
    ok = False                    # sanitized, not swallowed
# the "no room" label: at the 80x24 floor a long board leaves the feed no line at all, and
# the pane says so instead of reading like a quiet ledger. Synthetic on purpose (the
# obligations of N1 with the events of F2) -- no shipped fixture has both at once.
crowded = json.loads(json.dumps(state("honesty-negative")))
crowded["events_tail"] = sq.get("events_tail") or []
cf = uscha_top.render(crowded, (80, 24), sel=0, plain=True)
if not any(ln.startswith("feed ") and "no room at this size" in ln for ln in cf):
    ok = False
if len(cf) != 24 or max(uscha_top._dw(ln) for ln in cf) > 80:
    ok = False
res["AC-T-12"] = bool(ok)

# render() promises no line wider than the terminal. Every string the STATE supplies is a
# way to falsify that promise -- and to smuggle an escape into a frame the golden oracle
# compares as text -- because the final width pass leaves coloured lines alone. A state
# built to break both must come back fitted and clean at every size.
hostile = json.loads(json.dumps(state("stale-quarantine")))
hostile["spec_pin"] = {"sha": chr(27) + "[7m" + ("Q" * 300), "clean_room_verified": False}
# the widening half of the same attack (1.90.0): full-width text is 300 codepoints and 600
# columns, so a renderer measuring len() emits a frame twice the terminal without one escape
hostile["project"] = chr(27) + "[5m" + (chr(0xFF30) * 200)
hostile["obligations"][0]["id"] = chr(27) + "[1m" + chr(0x4E2D) * 20
hostile["obligations"][0]["gate"] = chr(0) + chr(0x4E2D) * 20
hostile["events_tail"][0]["text"] = chr(0x4E2D) * 400 + chr(27) + "[1m"
hostile["events_tail"][0]["ts"] = chr(27) + "[2m00:00:00"
# the seal block (1.92.0) is state-supplied like everything else: a string where a dict belongs
# would raise on .get, a string `reasons` is iterable and would put its first CHARACTER on the
# header, and an escape inside a real reason must not reach the terminal
hostile["terminado"]["sealed"] = "not a dict at all"
ok = True
for cols, rows in SIZES:
    hf = uscha_top.render(hostile, (cols, rows), sel=0, plain=True)
    if len(hf) != rows or max(uscha_top._dw(ln) for ln in hf) > cols:
        ok = False
    if any(chr(27) in ln or chr(0) in ln for ln in hf):
        ok = False
    hc = uscha_top.render(hostile, (cols, rows), sel=0, plain=False)
    if len(hc) != rows:
        ok = False
# VERDICTS mode has its own geometry (the queue rows and the two-column pane), so it needs
# the same hostile state pushed through it: the pane is where the claim the human judges is
# wrapped, and a wrap measured in codepoints spills the right column past the frame.
for o in hostile.get("observations") or []:
    o["id"] = chr(0x4E2D) * 30
    o["title"] = chr(0xFF30) * 120
    o["candidate"] = [chr(0x4E2D) * 200]
    o["evidence"] = [chr(0xFF30) * 200, "ascii tail"]
for cols, rows in SIZES:
    vf = uscha_top.render(hostile, (cols, rows), sel=0, plain=True, mode="verdicts")
    if len(vf) != rows or max(uscha_top._dw(ln) for ln in vf) > cols:
        ok = False
    if any(chr(27) in ln or chr(0) in ln for ln in vf):
        ok = False
# the same guard, one rung at a time: a non-dict seal, a non-list `reasons`, and a hostile
# reason string -- none may raise, widen the frame or decorate a header it cannot justify
for bad_seal in ("nope", 7, [], {"ok": False, "reasons": "dirty"},
                 {"ok": False, "reasons": [chr(27) + "[7m" + chr(0xFF30) * 200]},
                 {"ok": None, "reasons": ["unmeasured"]}):
    probe = json.loads(json.dumps(state("healthy")))
    probe["terminado"]["sealed"] = bad_seal
    for cols, rows in SIZES:
        pf = uscha_top.render(probe, (cols, rows), sel=0, plain=True)
        if len(pf) != rows or max(uscha_top._dw(ln) for ln in pf) > cols:
            ok = False
        if any(chr(27) in ln or chr(0) in ln for ln in pf):
            ok = False
        head = [ln for ln in pf if ln.startswith("DONE ")]
        # only a dict saying ok is False may decorate the bar; nothing else may, and a
        # `reasons` that is a string must not put "d" on the header as its first reason
        wants = isinstance(bad_seal, dict) and bad_seal.get("ok") is False
        if len(head) != 1 or (("unsealed" in head[0]) is not wants):
            ok = False
        if wants and "unsealed (d)" in head[0]:
            ok = False
res["reg-top-render-state-text-cannot-widen-or-escape"] = bool(ok)

sidecar(kit, ".top-cases.json", res, merge=True)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
