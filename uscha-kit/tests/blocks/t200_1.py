import importlib.util, io, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _spanish_scan as SC
root = os.path.dirname(kit)
SUITE = __import__("_harness").inflated_suite(kit)
BASE_REFS = ("1ca9649", "v2.20.2")
res, why, TMPS = {}, {}, []
TREES = (os.path.join(kit, ".claude", "skills"),)
SHIPPED = (
    ("uscha-devloop", "_qa_ledger_impl.py"), ("uscha-devloop", "qa_ledger.py"), ("uscha-devloop", "uscha_top.py"),
    ("uscha-mirador", "mirador-render.py"), ("uscha-mirador", "telemetry-extract.py"),
    ("uscha-mirador", "mirador.template.html"), ("uscha-mirador", "mirador-watch.sh"),
    ("uscha-mirador", "mirador-watch.ps1"),
    # the renderer only: the template carries the Spanish copy table on purpose (ADR-074), so it is not scanned
    ("uscha-exec-deck", "exec-deck-render.py"),
)
KIT_FILES = ("install-uscha.py", "workbench-doctor.sh", os.path.join("hooks", "guard-pr-gate.py"),
             os.path.join("hooks", "block-approved-writes.py"), os.path.join("pi", "golden-guard.js"),
             os.path.join("templates", "scripts", "uscha_progress.py"),
             os.path.join("templates", "scripts", "uscha_statusline.py"),
             os.path.join("tests", "_harness.py"), os.path.join("tests", "_jobs.sh"))
ROOT_FILES = (os.path.join("tools", "release.py"), os.path.join("bin", "uscha.js"),
              os.path.join(".claude", "scripts", "uscha_progress.py"),
              os.path.join(".claude", "scripts", "uscha_statusline.py"))


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError:
        return None
    return p.stdout.decode("utf-8", "replace") if p.returncode == 0 else None


def shipped_paths():
    out = []
    for tree in TREES:
        for sk, fn in SHIPPED:
            out.append(os.path.join(tree, sk, fn))
    out += [os.path.join(kit, f) for f in KIT_FILES] + [os.path.join(root, f) for f in ROOT_FILES]
    return [p for p in out if os.path.isfile(p)]


def emitter_lines(text):
    """the suite's own summary and acceptance emitter lines (the printf, the base echo, the acceptance print)"""
    keep = []
    for ln in text.split("\n"):
        s = ln.strip()
        if s.startswith(("printf 'RESULT", "echo \"RESULT", "print(f\"ACCEPTANCE:", "+ (\"\" if not skipped",
                         "+ (\"\" if not failed")):
            keep.append(s)
    return keep


def case10():
    paths = shipped_paths()
    if not paths:
        return None, "no shipped script is readable here"
    found = []
    for p in paths:
        for ln, reason, snip in SC.scan(p):
            found.append("%s:%d %s %r" % (os.path.relpath(p, root), ln, reason, snip))
    if found:
        return False, "%d Spanish literal(s), first: %s" % (len(found), " | ".join(found[:3]))
    em = emitter_lines(read(SUITE))
    if len(em) < 4:
        return False, "the suite emitter lines were not found (%d)" % len(em)
    bad = [e for e in em if SC.flag(e)]
    if bad:
        return False, "the suite emitter prints Spanish: %r" % bad[0]
    # the exception that a golden pins must still be pinned, or it has to go
    gold = os.path.join(root, "tests", "golden", "devloop-entry.appro" + "ved.json")
    if os.path.isfile(gold) and SC.pinned_is_stale(read(gold)):
        return False, "ALLOW_PINNED holds a message the golden no longer pins: %r" % SC.pinned_is_stale(read(gold))
    # teeth: a Spanish message injected into a copy of the engine, and the 2.20.2 emitter lines, are flagged
    eng = os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py")
    d = tempfile.mkdtemp(prefix="uscha-es-")
    TMPS.append(d)
    cp = os.path.join(d, "impl.py")
    with io.open(cp, "w", encoding="utf-8", newline="") as fh:
        fh.write(read(eng) + "\nprint('[qa_ledger] el archivo esta corrupto (JSON invalido)')\n")
    if not SC.scan(cp):
        return False, "the scanner missed a Spanish message injected into the engine"
    for legacy in ("RESULTADO: 7 ok", "ACCEPTANCE: 5/5 criterios medidos en verde", "x SIN MEDIR: AC-1"):
        if not SC.flag(legacy):
            return False, "the scanner missed the legacy emitter line %r" % legacy
    return True, "%d shipped files, %d emitter lines, 0 Spanish literals; injected Spanish is flagged" % (len(paths), len(em))


def case11():
    rel = os.path.join(root, "tools", "release.py")
    if not os.path.isfile(rel):
        return None, "tools/release.py is absent (extracted kit): the ritual parser is unmeasurable"
    spec = importlib.util.spec_from_file_location("uscha_release_t200", rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    dot = "·"
    en = "RESULT: 812 ok " + dot + " 0 fail\nACCEPTANCE: 374/383 criteria measured green " + dot + " UNMEASURED: AC-T-07, AC-T-08\n"
    es = "RESULTADO: 812 ok " + dot + " 0 fail\nACCEPTANCE: 374/383 criterios medidos en verde " + dot + " SIN MEDIR: AC-T-07, AC-T-08\n"
    want = (812, 0, "374/383")
    if mod.suite_counts(en) != want or mod.suite_counts(es) != want:
        return False, "counts differ: english %r, legacy %r" % (mod.suite_counts(en), mod.suite_counts(es))
    for label, txt in (("english", en), ("legacy", es)):
        notes = mod.suite_notes("suite mode: serial" + chr(10) + txt)
        if not any("WARNING" in n and "AC-T-07" in n for n in notes):
            return False, "the %s unmeasured line was not warned about: %r" % (label, notes)
    full = "RESULT: 5 ok " + dot + " 0 fail\nACCEPTANCE: 7/7 criteria measured green\n"
    if any("WARNING" in n for n in mod.suite_notes("suite mode: serial" + chr(10) + full)):
        return False, "a complete run was warned about"
    if mod.suite_counts("RESULT: 5 ok " + dot + " 0 fail\n") is not None:
        return False, "counts were read without an ACCEPTANCE line"
    # the emitter prints what the parser reads
    text = read(SUITE)
    m = re.search(r"printf 'RESULT: %s ok (.) %s fail\\n' \"\$PASS\" \"\$FAIL\"", text)
    if not m:
        return False, "the suite no longer prints the RESULT summary line"
    printed = "RESULT: %s ok %s %s fail" % (4, m.group(1), 0)
    acc = re.search(r"print\(f.ACCEPTANCE: \{.*\} criteria measured green", text)
    if not acc or " · UNMEASURED: " not in text or " · RED: " not in text:
        return False, "the acceptance emitter is not the English line"
    if mod.suite_counts(printed + "\nACCEPTANCE: 4/4 criteria measured green\n") != (4, 0, "4/4"):
        return False, "the parser does not read the emitter's RESULT line: %r" % printed
    # test-run ingests what the run wrote, never a printed summary line
    impl = read(os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py"))
    if "RESULTADO" in impl or re.search(r"re\.(?:search|match|compile|findall)\([^)]*(?:RESULT|ACCEPTANCE:)", impl):
        return False, "the engine parses a printed summary line"
    return True, "English and legacy lines give the same counts and warning; the emitter shape parses; test-run parses no printed line"


def case12():
    rel = "uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py"
    src = None
    for ref in BASE_REFS:
        src = git_show(ref + ":" + rel)
        if src is not None:
            break
    if src is None:
        return None, "the 2.20.2 engine is not in git here: the RED half is UNMEASURED"
    d = tempfile.mkdtemp(prefix="uscha-es-base-")
    TMPS.append(d)
    cp = os.path.join(d, "base_impl.py")
    with io.open(cp, "w", encoding="utf-8", newline="") as fh:
        fh.write(src)
    hits = SC.scan(cp)
    words = " ".join(h[1] for h in hits)
    if len(hits) < 30 or "corrupto" not in words.lower():
        return False, "the scanner found only %d Spanish literal(s) in the 2.20.2 engine" % len(hits)
    suite = None
    for ref in BASE_REFS:
        suite = git_show(ref + ":uscha-kit/tests/smoke-engine.sh")
        if suite is not None:
            break
    if suite is not None:
        old_em = [ln.strip() for ln in suite.split("\n")
                  if ln.strip().startswith(("printf 'RESULTADO", "echo \"RESULTADO", "print(f\"ACCEPTANCE:"))]
        if not old_em or not all(SC.flag(e) for e in old_em):
            return False, "the scanner missed the 2.20.2 suite emitter: %r" % old_em
    return True, "the 2.20.2 engine is flagged (%d Spanish literals) and so is its suite emitter" % len(hits)


try:
    for key, fn in (("AC-UX-10", case10), ("AC-UX-11", case11), ("AC-UX-12", case12)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".english-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T200_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
