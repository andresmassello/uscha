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


# ADR-087: the rules of four sections of SKILL.md that apply to every project, and the reasons that keep an agent from skipping them. Same method as
# ALWAYS_ON: each phrase is copied from the text, occurs once in its region, and its loss is named. A region ends where the
# next one begins, so the same words kept elsewhere in SKILL.md do not count.
KC_REGIONS = {"intake": ("## Execution policy line", "## Phase 0a"), "phase 1": ("## Phase 1 ", "## Phase 2 "),
              "phase 2b/2c": ("## Phase 2b", "## Phase 3"), "phase 8": ("## Phase 8", "## Escalation contract")}
KC_RULES = {
    "intake": (
        ("the policy note never overrides a gate", "it never changes readiness and never overrides fact gates"),
        ("a production finding feeds discovery", "`production-finding` is for post-merge/prod feedback."),
        ("a spec doubt is not coded around", "Do **not** code around a doubtful SPEC silently; log it and ask the human."),
        ("an open SCR keeps the phase escalated", "an open SCR keeps the phase escalated"),
        ("resolve only after it was incorporated", "Resolve them only after the feedback was incorporated, explicitly reviewed, or the SPEC/ADR amendment decision was recorded"),
        ("an environment problem is recorded", "leaves work undone or unverified and you go around it, record it"),
        ("environment-problem: not for what the engine records", "Not for what the engine already records (`qa-tools-check`, a `test-run` that timed out)"),
        ("what must stop the work goes to escalate", "what must stop the work goes to `escalate` / `flag-blocker`"),
        ("no secret in an environment problem", "Never put a secret in it."),
        ("the other repos are mounted", "other repos must be mounted via `--add-dir` or `additionalDirectories`"),
        ("config paths are relative to init", "relative to where you run `init`"),
        ("migration wires the golden hook", "install `hooks/block-approved-writes.py` as a `PreToolUse` hook"),
        ("migration marks the golden binary", "add `*.approved.* binary` to `.gitattributes`"),
        ("the pre-flight runs BEFORE Phase 0a", "run BEFORE Phase 0a"),
        ("the QA tools are verified before any planning", "Before any planning, verify they are actually installed"),
        ("why the pre-flight is not skipped", "a loop must not converge trusting a QA tool that never ran"),
        ("a MISSING tool blocks", "persists `gate:qa-tools` (readiness cap ≤ 65, convergence blocked, `phase --require pr-ready` refuses naming it)"),
        ("a MISSING tool means STOP", "If a tool is MISSING, **STOP** and tell the human the named tool"),
        ("the way out of MISSING", "or declare it in `defaults.qa_tools_external` of the project's `uscha.config.json` if it is harness-provided, then re-run `qa-tools-check`"),
        ("no re-init after declaring a tool", "so no re-init is needed"),
        ("the qa-tools gate is never logged by hand", "The gate is written ONLY by `qa-tools-check` — `log-gate --kind qa-tools` does not exist."),
        ("a step logged while MISSING is logged again", "stays `unverified` after the tool is installed: re-log it"),
        ("no qa_tools_order is UNMEASURED", "With no `qa_tools_order` declared the check reports UNMEASURED and persists nothing"),
    ),
    "phase 1": (
        ("the safety net is decided before refactoring", "decide whether a safety net exists before any refactoring"),
        ("test-run is the only way to evidence", "is the only way a JUnit or coverage report becomes evidence"),
        ("a report of your own is not evidence", "A report you write, copy or produce with a command of your own choosing is NOT evidence"),
        ("there is no --run flag", "There is no `--run` flag"),
        ("no declared command: ask the human", "you ask the human to declare one (it is a config diff they review)"),
        ("reports are never hand-written", "Never edit or hand-write a file under `reports/`."),
        ("NO_REPORT: clean the reports or declare", "a command that touches nothing is `NO_REPORT` (exit 2) -- clean the report directory before the run, or declare a test command that does"),
        ("a lock wait: wait, keep the lock file", "Wait, do not delete the lock file."),
        ("held by pid: retry after the holder", "means retry after the holder ends (or raise `USCHA_LEDGER_LOCK_TIMEOUT`)"),
        ("a recovery file: run it again", "means the run finished but its record could not land: run the command again"),
        ("at or above the threshold the suite is the guardrail", "the existing suite is the guardrail. Skip to Phase 2."),
        ("characterize at the boundary", "tests at the boundary** (public API, endpoints, input→output behavior) — NOT internals"),
        ("characterization tests survive refactoring", "These must survive refactoring."),
        ("the criteria are the spec of those tests", "The ADR acceptance criteria are the spec for these."),
        ("the human reviews those tests", "**Have the human review these tests before trusting them as a gate**"),
        ("why the human reviews them", "a test that passes for the wrong reason poisons the whole loop"),
        ("characterization is for existing code", "Characterization tests are for EXISTING code nobody has tested yet, not for code that has not been run at all."),
        ("UNMEASURED coverage is not a failed test", "never produced coverage — not that the code failed a test"),
        ("UNMEASURED coverage: what to do", "Make sure the declared command writes the coverage report, run `test-run`, then re-run `check-coverage`."),
        ("characterize only on a real report below", "Only if a real report then shows coverage below threshold does the characterization path above apply."),
        ("the golden is captured BEFORE a migration", "capture the golden BEFORE touching anything"),
        ("the human signs the golden", "and STOPS for the human to approve them"),
        ("no golden, no migration", "No approved golden = no migration build."),
    ),
    "phase 2b/2c": (
        ("simplicity runs before the QA loop", "Before the QA loop, check the change isn't overbuilt."),
        ("simplicity is advisory by default", "**Advisory is the default and it exits 0** (ADR-043)"),
        ("why an undeclared budget never blocks", "an opinion that stops a loop is a gate nobody asked for"),
        ("OVERBUILT goes to the PR body", "**report it in the PR body** with the score and the flags"),
        ("an advisory OVERBUILT never blocks", "**never block on it** — do not loop, do not refuse to converge, do not \"fix\" the diff to chase the number"),
        ("it gates only when declared", "at least one declared budget in `config.defaults.simplicity` **AND** `defaults.simplicity.gate: true` (or `--gate`)"),
        ("a gated OVERBUILT is reduced first", "reduce first (guard clauses, drop speculative types/layers, split giant hunks) and re-run"),
        ("max_nesting is a proxy", "**`max_nesting` is an INDENTATION-DEPTH proxy, not AST nesting**"),
        ("max_nesting is discounted", "Discount it accordingly"),
        ("why max_nesting is discounted", "the single most common false OVERBUILT"),
        ("2-space code passes --indent-width", "For a 2-space codebase pass `--indent-width 2`."),
        ("tests are outside the budget", "**Tests are OUTSIDE the budget**"),
        ("deleting tests is no way to a better score", "deleting them is already blocked by gate-check"),
        ("the verdict is persisted as what it was", "persist it as what it WAS"),
        ("an advisory run is never a pass", "**Never log an advisory run as `pass`.**"),
        ("what pass means", "`pass` means a declared gate ran and came back clean; an advisory run means there was no gate."),
        ("the gate kinds read apart only if logged truly", "only if you tell it the truth here"),
        ("why simplicity is not enough", "it cannot see that the new block re-implements something the repo already has"),
        ("waste names the line to reuse", "name the existing `file:line` to reuse instead of cloning"),
        ("waste does not block unless declared", "it does NOT block unless the human declares it — `defaults.waste.gate: true` or `--gate`"),
        ("a gated WASTEFUL is reused first", "When gated and WASTEFUL, reuse/refactor before the QA loop and persist"),
        ("profile A skips waste-check", "In risk profile A (trivial change) skip it."),
    ),
    "phase 8": (
        ("why operability is measured", "prose is what lets \"we do that at the end\" survive every gate the kit has"),
        ("operability runs per repo BEFORE readiness", "Run it, per repo, BEFORE readiness so the record is in the ledger when the KPI renders"),
        ("operability is advisory on A/B", "on **A/B** the record is `advisory` (caps nothing, blocks nothing, never counted as `ok`)"),
        ("operability blocks on C/D/E", "a missing check is a BLOCKER that caps readiness ≤65, blocks convergence, and makes `phase --require pr-ready` refuse NAMING the missing one"),
        ("a missing check is not hand-waved", "Do NOT hand-wave a missing check: write the workflow, write the RUNBOOK section, declare the seed command."),
        ("not wanting the gate is a declaration", "that is a declaration (`defaults.operability.gate: false`), not a silence"),
        ("the operability line goes in the PR body", "that is the line you cite in the PR body"),
        ("readiness is shown after ANY task", "show this after finishing ANY task, not only full runs"),
        ("--record always", "Always pass `--record` here"),
        ("why --record is never left out", "Without it the trail starves: the mirador shows \"no history yet\" and the statusline falls back to counting checkboxes."),
        ("measured boxes are ticked before closing", "**Tick measured-but-unchecked boxes before closing"),
        ("every listed box is ticked", "For every ID it lists, flip that box to `[x]` in `ACCEPTANCE.md`"),
        ("the list is empty before the close block", "re-run `readiness` and confirm the list is empty before the close block"),
        ("one direction only", "This is ONE-DIRECTIONAL: never tick a box the ledger has not closed"),
        ("narrated boxes are reported by name", "`readiness` already reports narrated-but-unmeasured boxes separately as `narrated_only`"),
        ("a tick without a test is narrated", "a tick without a green test stays narrated-only, not measured"),
        ("spec-drift right after readiness", "Right after readiness, run the spec-maintenance advisory"),
        ("why spec-drift runs every pass", "the user this advisory exists for is precisely the one who never types it"),
        ("SPEC_STALE goes to Blocks", "If any doc reads `SPEC_STALE`, mention it in the close block's `Blocks:` line as advisory context"),
        ("the human sees the default view", "Show the human the default; reach for `--verbose` only when they ask what is inside the number."),
        ("a static gate that never ran is not clean", "whose static gate NEVER ran scores that dimension UNMEASURED (0.0) — silence is not success"),
        ("cap: red tests", "tests red → ≤35"),
        ("cap: an open BLOCKER", "BLOCKER/CRITICAL open → ≤65"),
        ("cap: an open escalation", "unresolved escalation → ≤75 (held until `resolve-escalation`"),
        ("a constitution breach is logged by hand", "breach does NOT reach the engine by itself: **you MUST log it**"),
        ("a logged breach blocks until resolved", "once logged it caps readiness ≤65 and blocks convergence until resolved"),
        ("the bands", "<50 NOT READY, 50–79 IN PROGRESS, 80–94 RELEASE CANDIDATE, 95–100 READY"),
        ("a criterion carries a stable ID", "criterion carries a stable ID: `- [ ] AC-01 — when X then Y`"),
        ("what closes a criterion", "CLOSED only when ≥1 GREEN testcase whose name carries the tag"),
        ("a red tagged test keeps it open", "AND no tagged testcase is red"),
        ("a family prefix is a tag", "a FAMILY prefix is read the same way"),
        ("a camelCase family is not a tag", "camelCase `testACBC07` is NOT a tag"),
        ("a ticked box without a test does not close", "a checked box without a green tagged test shows up as `narrated_only` and does NOT close"),
        ("stale reports close nothing", "a criterion backed only by stale reports stays UNMEASURED"),
        ("the AC-n goes in the test name", "when you write the tests for a criterion, put its AC-n in the test name"),
        ("zero or duplicate IDs block", "zero traceable criteria / duplicate IDs block as structural FACTS"),
        ("the two advisories never gate", "they recommend, never gate"),
        ("stall: stop and re-plan", "stop iterating, go back to the ADR / re-plan WITH the human"),
        ("stop-signal: raise the cut", "raise \"candidate to cut and go to PR\" to the human instead of polishing further"),
        ("count the WHOLE acceptance file", "Count the WHOLE file (the CLI default)"),
        ("--section only when verified", "only pass `--section` if you have verified the heading text matches your template exactly"),
        ("the headline is presented", "Present the single-verdict headline (the number, the capping blocker if any, and the collapsed `--- gates:` line)"),
        ("churn never raises readiness", "they never raise readiness"),
        ("sysdoc is on request", "Optionally (on request — reporting, not part of the verified build) invoke the `uscha-sysdoc` skill"),
        ("the retrospective comes FROM the ledger", "Finish with a retrospective drawn FROM the ledger summary: total steps, %fixed per tool, coverage, prod LOC vs test LOC, test count, tests/kLOC"),
    ),
}
# every engine command of the four sections, as written (whitespace aside), with what the agent must be able to read about its exit code in the same region
KC_COMMANDS = {
    "intake": (
        ("python3 $QL execution-policy --phase <idea|disc|spec|adr|build|qa|verify|prod>", ()),
        ("python3 $QL production-finding --repo <REPO> --severity HIGH \\ --source <sentry|support|user|prod-log> --title \"...\" --evidence \"...\"", ()),
        ("python3 $QL spec-doubt --repo <REPO> --kind spec-wrong \\ --note \"why the SPEC/AC seems wrong\" --evidence \"demo/log/file pointer\"", ()),
        ("python3 $QL spec-change-request --repo <REPO> --source SD-001 \\ --requested-change \"what must change in SPEC/ADR\" --evidence \"demo/log/file pointer\"", ()),
        ("`production-finding --id PF-001 --resolve --note \"fed into SPEC\"`", ()),
        ("`spec-doubt --id SD-001 --resolve --decision \"SPEC amended\"`", ()),
        ("`spec-change-request --id SCR-001 --resolve --decision accepted --amended ACCEPTANCE.md`", ()),
        ("`python3 $QL environment-problem --repo <REPO> --title \"...\" --evidence \"...\" --unverified \"<what did not run, or nothing>\"`", ()),
        ("`environment-problem --id EP-001 --resolve --note \"<how>\"`", ()),
        ("python3 $QL qa-tools-check --repo <REPO>", ("A MISSING tool exits 1",)),
    ),
    "phase 1": (
        ("python3 $QL test-run --repo <REPO> # runs the DECLARED test command, witnesses its reports",
         ("if no command is declared, `test-run` exits 2", "is `NO_REPORT` (exit 2)", "Exit 2 with `is held by pid N ... nothing written`", "Exit 2 naming a `recovery` file")),
        ("python3 $QL check-coverage --repo <REPO>",
         ("# exit 0 = OK, exit 1 = BELOW threshold (a real report), exit 2 = UNMEASURED (no report)", "**Coverage < threshold (a real report, exit 1):**",
          "**UNMEASURED (exit 2, no report found or none born of a recorded run):**")),
    ),
    "phase 2b/2c": (
        ("git diff --unified=0 <base> | python3 $QL simplicity-check --config uscha.config.json",
         ("it exits 0", "OVERBUILT is exit 1 and a BLOCKER again", "is a config error, exit 2", "Reads `SIMPLICITY: NN/100 — SIMPLE | ACCEPTABLE | OVERBUILT (advisory | declared gate)`")),
        ("python3 $QL simplicity-check --from-git --base <base>", ()),
        ("python3 $QL log-gate --repo <REPO> --iteration <N> --kind simplicity \\ --verdict advisory", ()),
        ("python3 $QL log-gate --repo <REPO> --iteration <N> --kind simplicity \\ --verdict <pass|fail>", ()),
        ("python3 $QL waste-check --from-git --base <base> --repo-root . --config uscha.config.json",
         ("**Advisory by default** (exit 0)", "Reads `WASTE: NN/100 — LEAN | ACCEPTABLE | WASTEFUL`")),
        ("python3 $QL log-gate --repo <REPO> --iteration <N> --kind waste \\ --verdict <pass|fail>", ()),
    ),
    "phase 8": (
        ("python3 $QL summary # human-readable", ()),
        ("python3 $QL summary --json # machine-readable, includes post_merge_calibration", ()),
        ("python3 $QL operability --repo <REPO> # exit 0 always; the gate is the profile's", ()),
        ("python3 $QL readiness --acceptance <ACCEPTANCE.md> --tools-per-cycle <count> --record", ()),
        ("python3 $QL spec-drift --repo <REPO>", ("exit 0 always — it never gates",)),
        ("`flag-blocker --repo <REPO> --kind constitution --note \"<invariant breached>\"`", ()),
        ("`flag-blocker --repo <REPO> --kind constitution --resolve --escape-analysis \"Added a regression test for the invariant.\"`", ()),
        ("`spec-check --acceptance ACCEPTANCE.md`", ()),
    ),
}
# the steps of each region in the order the agent runs them
KC_ORDER = {"intake": ("$QL production-finding", "$QL qa-tools-check"), "phase 1": ("$QL test-run", "$QL check-coverage"),
            "phase 2b/2c": ("$QL simplicity-check", "--kind simplicity", "$QL waste-check", "--kind waste"),
            "phase 8": ("$QL operability", "$QL readiness", "**Tick measured-but-unchecked", "$QL spec-drift", "Finish with a retrospective")}


def region(text, name):
    a, b = KC_REGIONS[name]
    i = text.index(chr(10) + a)
    return " ".join(text[i:text.index(chr(10) + b, i + 1)].split())


def lost_rules(name, flat):
    return ["%s: %s" % (name, rule) for rule, phrase in KC_RULES[name] if phrase not in flat]


def kc01():
    bad, n = [], 0
    for name in sorted(KC_RULES):
        flat = region(BODIES[0], name)
        bad += ["rule lost from " + x for x in lost_rules(name, flat)]
        for rule, phrase in KC_RULES[name]:
            n += 1
            if ("%s: %s" % (name, rule)) not in lost_rules(name, flat.replace(phrase, "")):
                bad.append("deleting the phrase of %r (%s) names no loss" % (rule, name))
            if flat.count(phrase) > 1:
                bad.append("the phrase of %r occurs %d times in %s: losing the rule could go unseen" % (rule, flat.count(phrase), name))
    return not bad, "; ".join(bad[:4]) or "%d rules of the four sections pinned, each named when its phrase is deleted" % n


def kc02():
    bad, n = [], 0
    for name in sorted(KC_COMMANDS):
        flat = region(BODIES[0], name)
        for cmd, exits in KC_COMMANDS[name]:
            n += 1
            if cmd not in flat:
                bad.append("%s lost the command %r" % (name, cmd[:90]))
            bad += ["%s lost %r, which says what %r answers" % (name, x[:60], cmd[:50]) for x in exits if x not in flat]
        at = [flat.find(x) for x in KC_ORDER[name]]
        if -1 in at or at != sorted(at):
            bad.append("%s: the steps %r are missing or out of order" % (name, KC_ORDER[name]))
    return not bad, "; ".join(bad[:4]) or "%d commands in their sections, each exit code explained in the section of its command, in order" % n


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
    for key, fn in (("AC-DOC-01", case01), ("AC-DOC-02", case02), ("AC-DOC-03", case03), ("AC-DOC-04", case04), ("AC-DOC-05", case05), ("AC-DOC-06", case06), ("AC-DOC-07", case07),
                    ("AC-KC-01", kc01), ("AC-KC-02", kc02)):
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
