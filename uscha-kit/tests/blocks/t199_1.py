import io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
INSTALLER = os.path.join(kit, "install-uscha.py")
TREES = (os.path.join(kit, ".claude", "skills", "uscha-devloop"),)
res, why, TMPS = {}, {}, []


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def sections(text):
    # split a markdown body into (heading line, body) at every heading line; a `#` line inside a code fence is a comment
    out, cur, buf, fence = [], None, [], False
    for ln in text.split(chr(10)):
        if ln.lstrip().startswith(chr(96) * 3):
            fence = not fence
        if ln.startswith("#") and not fence:
            if cur is not None:
                out.append((cur, chr(10).join(buf)))
            cur, buf = ln, []
        else:
            buf.append(ln)
    if cur is not None:
        out.append((cur, chr(10).join(buf)))
    return out


def slug(h):
    s = h.lstrip("#").strip().lower()
    s = re.sub(r"[^\w\- ]", "", s)
    return s.replace(" ", "-")


NAMES = ("slices.md", "rebuild-5b.md", "security-gate.md", "review-pace.md", "field-truth.md", "architecture-fitness.md")
REFRE = re.compile(r"references/([A-Za-z0-9_.-]+[.]md)")
BODIES = [read(os.path.join(t, "SKILL.md")) for t in TREES]
named = sorted(set(REFRE.findall(BODIES[0])))


def case01():
    miss = []
    for n in NAMES:
        if n not in named:
            miss.append("SKILL.md does not name " + n)
    for n in named:
        if not os.path.isfile(os.path.join(TREES[0], "references", n)):
            miss.append(n + " missing")
    # nothing hides in a tree that SKILL.md does not name
    for t in TREES:
        rd = os.path.join(t, "references")
        extra = sorted(set(os.listdir(rd)) - set(named)) if os.path.isdir(rd) else ["no references/ folder"]
        if extra:
            miss.append("unnamed in references/: %r" % extra)
    return not miss, "; ".join(miss[:4]) or "%d reference files, one tree" % len(named)


def case02():
    bad = []
    secs = sections(BODIES[0])
    for n in NAMES:
        hit = [(h, b) for h, b in secs if ("references/" + n) in b]
        if len(hit) != 1:
            bad.append("%s named in %d sections" % (n, len(hit)))
            continue
        h, b = hit[0]
        flat = " ".join(b.split())
        if "WHEN THIS APPLIES:" not in flat:
            bad.append(n + ": stub carries no WHEN THIS APPLIES line")
        if "STOP and READ" not in flat:
            bad.append(n + ": stub carries no STOP and READ instruction")
        if len(b.split(chr(10))) > 24:
            bad.append(n + ": the stub grew back (%d lines)" % len(b.split(chr(10))))
        # the file itself still opens with the section it took
        body = read(os.path.join(TREES[0], "references", n))
        if "<!--" not in body.split(chr(10))[0] or not [x for x in body.split(chr(10)) if x.startswith("#")]:
            bad.append(n + ": the moved section header is gone")
    return not bad, "; ".join(bad[:4]) or "every stub states its trigger and the read-first instruction"


def case03():
    home = tempfile.mkdtemp(prefix="uscha-doc-home-")
    TMPS.append(home)
    env = dict(os.environ, HOME=home, USERPROFILE=home, PYTHONIOENCODING="utf-8")
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"):
        env.pop(k, None)
    inst = subprocess.run([sys.executable, INSTALLER, "install", "--target", "claude", "--home", home],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    got = os.path.join(home, ".claude", "skills", "uscha-devloop", "references")
    lacking = [n for n in NAMES if not os.path.isfile(os.path.join(got, n))
               or read(os.path.join(got, n)) != read(os.path.join(TREES[0], "references", n))]
    return inst.returncode == 0 and not lacking, "install rc=%s lacking=%r" % (inst.returncode, lacking)


def case05():
    # ADR-081: the security section keeps what the agent must DO inline and stays short; every other rule it held is in the reference file
    hit = [(h, b) for h, b in sections(BODIES[0]) if "references/security-gate.md" in b]
    if len(hit) != 1:
        return False, "the security stub is in %d sections" % len(hit)
    stub = " ".join(hit[0][1].split())
    path = os.path.join(TREES[0], "references", "security-gate.md")
    ref = " ".join(read(path).split()) if os.path.isfile(path) else ""
    bad = ["the stub lacks %r" % x for x in ("security.scanners", "security-scan", "scan LAST", "rescan", "ask the human for an exception", "never write one yourself",
                                             "INV-SECRET-01", "INV-SECRET-02") if x not in stub]
    bad += ["the reference lacks %r" % x for x in ("security scan stale/absent: run security-scan", "never write one yourself", "`accepted_on` (mandatory",
                                                   "more than 90 days", "marker, not proof", "Security configuration changed on this branch", "put that list in the PR description",
                                                   "A draft PR is not gated", "In `security.mode: gate`", "`--ignore-gitleaks-allow`", "is a scan error, not a clean scan",
                                                   "do not paste one into a ledger step") if x not in ref]
    pr = [" ".join(b.split()) for h, b in sections(BODIES[0]) if h.startswith("## Phase 6")]
    if len(pr) != 1 or "Phase 5c" not in pr[0] or "in the PR body" not in pr[0].split("Phase 5c", 1)[-1][:400]:
        bad.append("Phase 6 does not send a project with scanners to Phase 5c and its list to the PR body")      # an agent can enter at the PR request
    words = len(stub.split())
    if words > 150:
        bad.append("the stub grew back to %d words (the most is 150; the section it replaced had 335)" % words)
    return not bad, "; ".join(bad[:4]) or "%d words inline, the detail in the reference" % words


# ADR-082: Phase 3 keeps what applies to EVERY project inline. Each phrase is one rule, copied from the text as it stood before the move,
# and each fails by its own name; the suite pinned almost none of them before.
ALWAYS_ON = (
    ("floor: no key or flag lowers it", "no config key or flag lowers it"),
    ("floor: static-run current at the final tree", "COMPLETED `static-run` current at the final tree with no gated finding open"),
    ("floor: a REAL pass over the final code", "has a REAL pass over the branch's final code"),
    ("floor: report written AFTER review-start", "Write the report AFTER `review-start`, never reuse another pass's"),
    ("floor: a code commit invalidates a pass", "A code commit after a pass invalidates it"),
    ("floor: last test-run green and on the final code", "The last witnessed `test-run` is green AND ran on that final code"),
    ("floor: the corpus has run", "A declared corpus has run"),
    ("floor: no unconfirmed origin agent", "no `origin: agent` item is unconfirmed"),
    ("floor: check-terminado does not seal", "`check-terminado` does not seal"),
    ("exception: a human's act", "An exception is per tool and a human's act."),
    ("exception: the agent only requests it", "You may only request it as `--requested-by agent`"),
    ("a MISSING tool is unverified", "whose tool is MISSING is recorded `unverified`"),
    ("review-start right BEFORE the tool", "Right BEFORE you run a QA tool"),
    ("a step without --review never counts", "is **unwitnessed** and never counts toward convergence"),
    ("anchor", "**Anchor**: the latest review of each tool must have seen the source that is on disk now"),
    ("debt: deferring a gated finding is the human's", "Deferring a GATED finding is the human's decision, never yours"),
    ("debt: a typed confirmed closes nothing", "a `confirmed:` you type in the markdown closes nothing"),
    ("memory", "**Memory**: a clean verdict on exactly the content an earlier review flagged contradicts the record"),
    ("fix only at or above the gate", "Apply only fixes at/above the severity gate"),
    ("never run the suite yourself and snapshot it", "never run the suite yourself and `snapshot` its output"),
    ("the counts line", "reported: 8, gated (BLOCKER+CRITICAL+HIGH): 1"),
    ("the 200 bytes", "at least 200 bytes"),
    ("a step that could not run logs no step", "Log NO step for it"),
    ("a failing fact gate blocks convergence", "a failing fact gate blocks convergence"),
    ("never declare the rubric gate yourself", "Never declare the gate yourself"),
    ("the failing test goes BEFORE the fix", "the failing test goes BEFORE the fix"),
    ("escape analysis", "--escape-analysis"),
    ("rejected-ids must be in the report", "each id must be in that pass's `--findings` report (else exit 2, nothing written)"),
    ("rejected-ids never closes a debt", "so it never closes a gated debt: only a fix or a human-confirmed deferral does"),
    ("the escape layer", "**An escape names its layer.**"),
    ("should-have-caught", "--should-have-caught"),
    ("static reports are not produced by hand", "its reports are NOT produced by hand"),
    ("static-run is re-run after every change", "re-run it after every change"),
    ("convergence needs every tool", "the latest agent step of EVERY tool in `qa_tools_order`"),
    ("a red snapshot vetoes", "a red snapshot vetoes a narrated green"),
    ("every persisted fact gate", "every persisted fact gate"),
    ("max_iterations", "`config.defaults.max_iterations`"),
    ("a step without --reported never counts at completion", "a step that omits `--reported` never counts at completion"),
    ("--tests-passed takes true or false", "`--tests-passed` takes `true` or `false`"),
    ("the report has an id per finding", "at least as many ids as `--reported`"),
    ("the counts line equals the step's", "whose two numbers equal the step's `--reported` and `--gated-reported`"),
    ("a late fix re-runs the tools", "A late fix re-runs the tools."),
    ("method_guard.ignore never decides", "`method_guard.ignore` never decides it"),
    ("unreadable git invalidates", "the pass is `invalidated` (fail closed), never `pass`"),
    ("secrets block as facts", "private keys, cloud tokens and key-container files block as facts"),
    ("regression-check after a fix", "`regression-check --repo <REPO> --from-git --base <base>`"),
    ("a reused id needs a new confirmation", "a later finding that reuses the id needs a new one"),
    ("rejected N works without tiers", "`--rejected N` alone records only the count"),
    ("review_tiers is read before the first review-start", "declares `review_tiers`, read the Review pace section below BEFORE this first `review-start`"),
)
STUB_HEADS = ("### Review pace", "### Field truth", "### Architecture fitness", "### Parallel slices")
MOVED = (
    ("review-pace.md", 130, ("`quick` runs code-review; `standard` code-review + judgment-day", "`origin/HEAD`, `origin/main`, `main`, `origin/master`, `master`",
                             "`review-start` exits 2 and `phase` / `converged` refuse", "It never drops by itself", "A tool with no clean pass yet is handed the WHOLE change",
                             "only the files changed since it", "A clean pass of another tool does not clear the file", "the path relative to the repo's `path`",
                             "Each id closes ON ITS OWN", "`review_round_cap` (default 3)", "A human's `resolve-escalation` restarts the count",
                             "`review_tiers.base`", "Convergence waits for the tools of the tier", "A finding is counted once",
                             "With `review_tiers` declared (see above)", "lowering it is a human act"),
     ("`review_tiers`", "WHEN THIS APPLIES:", "STOP and READ", "Review exactly `scope`", "lowering it is a human act", "--gated-ids", "do NOT run another cycle", "`escalate`")),
    ("field-truth.md", 130, ("It is **advisory** until the project declares a budget", "is exit 2 naming the line", "it is NOT part of the inner loop", "parity door",
                             "`narrated_only`", "Never author a corpus yourself", "`--ac` stamps criterion ids", "closes MEASURED iff that record PASSED"),
     ("`repos[R].corpus`", "measured one elsewhere", "WHEN THIS APPLIES:", "STOP and READ", "A declared corpus must have run", "Never author a corpus yourself")),
    ("architecture-fitness.md", 130, ("`repos[].architecture_commands`", "Exit 0 HOLDS, 1 BROKEN", ".uscha/arch/AR-<n>.log",
                                      "A declared check with no run, an UNMEASURED run or a run the code has moved past is stale", "`architecture: not declared`"),
     ("`repos[].architecture_commands`", "WHEN THIS APPLIES:", "STOP and READ", "Run `arch-run` beside `static-run`", "`architecture: not declared`",
      "do not run an architecture tool by hand", "blocks `pr-ready`")),
)


def phase3(text):
    a, b = text.index("## Phase 3"), text.index("## Phase 4")
    return text[a:b]


def case06():
    body = phase3(BODIES[0])
    flat = " ".join(body.split())
    bad = []
    fenced = sections(chr(10).join(("### A", chr(96) * 3 + "bash", "# a comment, not a heading", "x", chr(96) * 3, "y", "### B", "z")))
    if [h for h, _b in fenced] != ["### A", "### B"]:
        bad.append("sections() reads a comment inside a code fence as a heading: %r" % [h for h, _b in fenced])
    stub_secs = [(h, " ".join(b.split())) for h, b in sections(body) if h.startswith(STUB_HEADS)]
    for name, phrase in ALWAYS_ON:
        if phrase not in flat:
            bad.append("always-on rule lost from Phase 3: " + name)
        elif any(phrase in sb for _h, sb in stub_secs):
            bad.append("always-on rule sits under a conditional heading: " + name)
    if len(stub_secs) != len(STUB_HEADS):
        bad.append("Phase 3 has %d conditional stub headings, expected %d" % (len(stub_secs), len(STUB_HEADS)))
    impl = os.path.join(TREES[0], "_qa_ledger_impl.py")
    eng = read(impl) if os.path.isfile(impl) else ""
    if "WEAK evidence" not in flat or "WEAK evidence" not in eng:
        bad.append("the Find Bugs Once quote is not 'WEAK evidence' in both SKILL.md and the engine")
    if "D" + chr(201) + "BIL" in flat or "D" + chr(201) + "BIL" in eng:
        bad.append("the stale 'D" + chr(201) + "BIL' quote is still there")
    return not bad, "; ".join(bad[:4]) or "%d always-on rules pinned in Phase 3, none under a conditional heading; the warning is quoted as the engine prints it" % len(ALWAYS_ON)


def case07():
    bad = []
    body = phase3(BODIES[0])
    for n, limit, ref_phrases, stub_phrases in MOVED:
        hit = [(h, b) for h, b in sections(body) if ("references/" + n) in b]
        if len(hit) != 1:
            bad.append("%s is named in %d Phase 3 sections" % (n, len(hit)))
            continue
        stub = " ".join(hit[0][1].split())
        bad += ["%s stub lacks %r" % (n, x) for x in stub_phrases if x not in stub]
        if len(stub.split()) > limit:
            bad.append("%s stub grew back to %d words (the most is %d)" % (n, len(stub.split()), limit))
        path = os.path.join(TREES[0], "references", n)
        ref = " ".join(read(path).split()) if os.path.isfile(path) else ""
        bad += ["%s lacks %r" % (n, x) for x in ref_phrases if x not in ref]
    return not bad, "; ".join(bad[:4]) or "each conditional stub keeps its must-do rules in at most 130 words and each reference file holds the rest"


def case04():
    rdm, ref = os.path.join(kit, "README.md"), os.path.join(kit, "REFERENCE.md")
    if not (os.path.isfile(rdm) and os.path.isfile(ref)):
        return False, "README.md or REFERENCE.md missing"
    rtxt, ftxt = read(rdm), read(ref)
    ref_heads = [l for l in ftxt.split(chr(10)) if l.startswith("## ") and l != "## Contents"]
    anchors = {slug(h) for h in ref_heads}
    links = re.findall(r"[(]REFERENCE[.]md#([^)\s]+)[)]", rtxt)
    bad = []
    if len(links) < 15:
        bad.append("README links %d REFERENCE sections" % len(links))
    for a in links:
        if a not in anchors:
            bad.append("README links #%s: no such heading" % a[:50])
    rdm_heads = {l for l in rtxt.split(chr(10)) if l.startswith("## ")}
    both = sorted(rdm_heads & set(ref_heads))
    if both:
        bad.append("headings in both pages: %r" % [x[:30] for x in both[:3]])
    if set(links) != anchors:
        bad.append("README does not list every REFERENCE section: %d vs %d" % (len(set(links)), len(anchors)))
    # repo-level pointers, only where the repo is present (an extracted kit has no root)
    gated = os.path.join(root, "tools", "facts-gated-files.txt")
    pkg = os.path.join(root, "package.json")
    if os.path.isfile(gated) and os.path.isfile(pkg):
        if "uscha-kit/REFERENCE.md" not in [l.strip() for l in read(gated).split(chr(10))]:
            bad.append("REFERENCE.md is not in tools/facts-gated-files.txt")
        files = json.loads(read(pkg)).get("files", [])
        if "uscha-kit/" not in files or [f for f in files if f.startswith("!") and "REFERENCE" in f]:
            bad.append("package.json files would not ship REFERENCE.md")
        for rel in ("README.md", os.path.join("docs", "adr", "INDEX.md")):
            p = os.path.join(root, rel)
            if os.path.isfile(p) and "REFERENCE.md" not in read(p):
                bad.append(rel + " does not link REFERENCE.md")
        return not bad, "; ".join(bad[:4]) or "%d links resolve, nothing duplicated, gated and shipped" % len(links)
    return (None if not bad else False), "; ".join(bad[:4]) or "kit-level checks hold; repo pointers UNMEASURED"


try:
    for key, fn in (("AC-DOC-01", case01), ("AC-DOC-02", case02), ("AC-DOC-03", case03), ("AC-DOC-04", case04), ("AC-DOC-05", case05), ("AC-DOC-06", case06), ("AC-DOC-07", case07)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".doc-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T199_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
