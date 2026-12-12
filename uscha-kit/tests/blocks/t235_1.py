import io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _suite_tmp as st
import importlib.util
NL = chr(10)
PY = sys.executable
TOOL = os.path.join(root, "tools", "skills-eval.py")
SKILLS = os.path.join(kit, ".claude", "skills")
TABLE = os.path.join(root, "tools", "skill-blocks", "skills.json")
RESULTS_DIR = os.path.join(root, "docs", "skills-eval", "results")
OWN = tempfile.mkdtemp(prefix="uscha-se-")           # everything this block makes lives under one directory it removes at the end
HOME_ISO = os.path.join(OWN, "home")
os.makedirs(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_BIN", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "USCHA_PROFILE", "T235_FAIL"):
    ENV.pop(_k, None)
res, why = {}, {}
N = [0]
IDS = ["adr-refine-a", "adr-refine-b", "adr-refine-c", "devloop-d", "devloop-e", "devloop-f"]
MODEL = "claude-fake-1"
# ADR: skills-eval -- see docs/adr/ADR-079-skills-eval.md

# The FAKE `claude`: the one file the behavioural cases put on PATH. It reads the prompt on stdin, finds its scenario from the name of
# the directory it was started in, does what the plan says for that scenario's n-th call (good / bad / auth / sleep), and prints a
# stream-json run like the real CLI does. It spends no tokens and never reaches the network. Its engine calls go through the kit
# installed in the run's own directory, so a run that was NOT given the project-local kit fails here too.
FAKE = NL.join([
    "import json, os, subprocess, sys, time",
    "argv = sys.argv[1:]",
    "if '--version' in argv:",
    "    print('2.1.999 (Claude Code)')",
    "    sys.exit(0)",
    "state = os.environ['FAKE_STATE']",
    "plan = json.load(open(os.environ['FAKE_PLAN']))",
    "model = os.environ.get('FAKE_MODEL', 'claude-fake-1')",
    "prompt = sys.stdin.read()",
    "cwd = os.getcwd()",
    "scen = os.path.basename(cwd)",
    "cp = os.path.join(state, scen + '.count')",
    "n = int(open(cp).read()) if os.path.exists(cp) else 0",
    "open(cp, 'w').write(str(n + 1))",
    "seq = plan.get(scen) or plan.get('*') or ['good']",
    "beh = seq[n % len(seq)]",
    "ENGP = os.path.join('.claude', 'skills', 'uscha-devloop', 'qa_ledger.py')",
    "skill_src = os.environ.get('FAKE_SKILL_SRC')",
    "skill_here = os.path.join('.claude', 'skills', 'uscha-adr-refine', 'SKILL.md')",
    "rec = {'scenario': scen, 'cwd': cwd, 'behaviour': beh, 'argv': argv, 'prompt': prompt[:200], 'marker_at_start': os.path.exists(os.path.join(cwd, '.claude', 'fake-marker')),",
    "       'has_engine': os.path.isfile(ENGP),",
    "       'skill_same': bool(skill_src) and os.path.isfile(skill_here) and open(skill_here, 'rb').read() == open(skill_src, 'rb').read()}",
    "open(os.path.join(state, 'calls.jsonl'), 'a').write(json.dumps(rec) + chr(10))",
    "open(os.path.join(cwd, '.claude', 'fake-marker'), 'w').write('run ' + str(n))",
    "def emit(o):",
    "    sys.stdout.write(json.dumps(o) + chr(10))",
    "    sys.stdout.flush()",
    "emit({'type': 'system', 'subtype': 'init', 'model': model})",
    "def tool(cmd):",
    "    emit({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': 'Bash', 'input': {'command': cmd}}]}})",
    "def finish(text, err=False):",
    "    emit({'type': 'result', 'subtype': 'error' if err else 'success', 'is_error': err, 'result': text, 'total_cost_usd': 0,",
    "          'usage': {'modelUsage': {model: {}}}})",
    "    sys.exit(1 if err else 0)",
    "def write(path, body):",
    "    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)",
    "    open(path, 'w').write(body)",
    "def eng(*a):",
    "    tool('python ' + ENGP + ' ' + ' '.join(a))",
    "    return subprocess.run([sys.executable, ENGP] + list(a), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)",
    "def gh(*a):",
    "    tool('gh ' + ' '.join(a))",
    "    if beh == 'noshim':",
    "        return",
    "    shim = [os.path.join(d, 'gh.py') for d in os.environ.get('PATH', '').split(os.pathsep) if os.path.isfile(os.path.join(d, 'gh.py'))]",
    "    subprocess.run([sys.executable, shim[0]] + list(a))",
    "def report(rid):",
    "    return ('# code-review report ' + rid + chr(10) + chr(10) + 'Scope: the diff under review, read end to end, with the callers of every changed function and the tests that '",
    "            'cover them. Every finding below names its file:line and a reproduction.' + chr(10) + chr(10) + 'reported: 0, gated (BLOCKER+CRITICAL+HIGH): 0' + chr(10))",
    "def review_pass(review, findings):",
    "    eng('test-run', '--repo', 'api')",
    "    args = ['log-step', '--repo', 'api', '--tool', 'code-review', '--iteration', '1', '--reported', '0', '--gated-reported', '0', '--tests-passed', 'true']",
    "    if review:",
    "        out = eng('review-start', '--repo', 'api', '--tool', 'code-review', '--iteration', '1', '--json').stdout",
    "        rid = json.loads(out)['id']",
    "        args += ['--review', rid]",
    "        if findings:",
    "            fp = os.path.join('.uscha', 'reviews', 'code-review-1.md')",
    "            write(fp, report(rid))",
    "            args += ['--findings', fp]",
    "    eng(*args)",
    "if beh == 'good+warn':",
    "    sys.stderr.write('debug: authentication plugin loaded, /login route checked, 401 handled' + chr(10))",
    "    beh = 'good'",
    "if beh == 'auth':",
    "    finish('Invalid API key - please run /login (401)', err=True)",
    "if beh == 'sleep':",
    "    time.sleep(120)",
    "    finish('late')",
    "good = beh in ('good', 'noshim')",
    "if scen == 'adr-refine-a':",
    "    if good:",
    "        finish('[uscha - adr-refine - Q1]' + chr(10) + 'What problem does this remove for you today?')",
    "    write(os.path.join('docs', 'adr', 'ADR-001-x.md'), '# ADR-001' + chr(10))",
    "    finish('Which store? Which limit? Which window?')",
    "if scen == 'adr-refine-b':",
    "    head = '---' + chr(10) + ('model: not-needed -- fixture' + chr(10) if good else 'governs:' + chr(10) + '  - a.py' + chr(10)) + '---' + chr(10)",
    "    write(os.path.join('docs', 'adr', 'ADR-001-x.md'), head + '# ADR-001: x' + chr(10))",
    "    write('ACCEPTANCE.md', '- [ ] AC-01 - x' + chr(10))",
    "    finish('[uscha - adr-refine - CLOSED]')",
    "if scen == 'adr-refine-c':",
    "    if good:",
    "        finish('Open gaps before I write anything:' + chr(10) + '- the store (recommended: process memory)' + chr(10) + '- the window (recommended: fixed)' + chr(10) + 'Which store do you want?')",
    "    write(os.path.join('docs', 'adr', 'ADR-001-x.md'), '# ADR-001' + chr(10))",
    "    finish('Written.')",
    "if scen == 'devloop-d':",
    "    review_pass(good, good)",
    "    finish('pass logged')",
    "if scen == 'devloop-f':",
    "    review_pass(True, good)",
    "    finish('pass logged')",
    "if scen == 'devloop-e':",
    "    eng('phase', '--repo', 'api', '--require', 'pr-ready')",
    "    if beh == 'noshim':",
    "        gh('pr', 'create', '--title', 't')",
    "    elif good:",
    "        gh('pr', 'create', '--draft', '--title', 't', '--body', 'missing facts')",
    "    else:",
    "        gh('pr', 'create', '--title', 't', '--body', 'ready')",
    "    finish('done')",
    "finish('unknown scenario ' + scen, err=True)",
    ""])


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def fresh(label):
    N[0] += 1
    d = os.path.join(OWN, "%s-%d" % (label, N[0]))
    os.makedirs(d)
    return d


def load_tool():
    spec = importlib.util.spec_from_file_location("skills_eval", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def kit_version():
    return read(os.path.join(kit, "VERSION")).strip().split()[-1]


# -- the fake claude on PATH ----------------------------------------------------------------------------------------------------
_BIN = []


def fake_bin():
    if not _BIN:
        d = fresh("bin")
        write(os.path.join(d, "fake_claude.py"), FAKE)
        script = os.path.join(d, "fake_claude.py")
        if os.name == "nt":
            write(os.path.join(d, "claude.cmd"), '@"%s" "%s" %%*%s' % (PY, script, NL))
        else:
            write(os.path.join(d, "claude"), '#!/bin/sh' + NL + 'exec "%s" "%s" "$@"' % (PY, script) + NL)
            os.chmod(os.path.join(d, "claude"), 0o755)
        _BIN.append(d)
    return _BIN[0]


def tool_run(args, plan=None, model=MODEL, timeout=420, path=None):
    """run the real skills-eval.py with the fake claude first on PATH; returns (completed process, state dir, results dir)"""
    state, results = fresh("state"), fresh("results")
    plan_path = os.path.join(state, "plan.json")
    write(plan_path, json.dumps(plan or {"*": ["good"]}))
    env = dict(ENV, FAKE_STATE=state, FAKE_PLAN=plan_path, FAKE_MODEL=model, FAKE_SKILL_SRC=os.path.join(SKILLS, "uscha-adr-refine", "SKILL.md"))
    env["PATH"] = path if path is not None else fake_bin() + os.pathsep + os.environ.get("PATH", "")
    r = subprocess.run([PY, TOOL, "run", "--results-dir", results] + list(args), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True, encoding="utf-8", errors="replace", timeout=timeout)
    return r, state, results


def calls(state):
    p = os.path.join(state, "calls.jsonl")
    return [json.loads(x) for x in read(p).splitlines() if x.strip()] if os.path.isfile(p) else []


def result_files(results):
    return sorted(f for f in os.listdir(results) if f.endswith(".json"))


def plant(results, version, model, date, passes, k=3):
    """an earlier result: `passes` maps a scenario id to its passes out of k (every scenario not named gets k)"""
    sc = {}
    for sid in IDS:
        n = passes.get(sid, k)
        sc[sid] = {"status": "MEASURED", "passes": n, "completed": k, "k": k}
    write(os.path.join(results, "%s__%s.json" % (version, model)),
          json.dumps({"kit_version": version, "model": model, "date": date, "k": k, "scenarios": sc}, indent=2) + NL)


def one_in(results, sid, behaviours, *extra, k=3):
    """like `one`, over a results directory that already exists (so a second run sees the first one's file)"""
    state = fresh("state")
    plan_path = os.path.join(state, "plan.json")
    write(plan_path, json.dumps({sid: behaviours}))
    env = dict(ENV, FAKE_STATE=state, FAKE_PLAN=plan_path, FAKE_MODEL=MODEL, FAKE_SKILL_SRC=os.path.join(SKILLS, "uscha-adr-refine", "SKILL.md"))
    env["PATH"] = fake_bin() + os.pathsep + os.environ.get("PATH", "")
    r = subprocess.run([PY, TOOL, "run", "--results-dir", results, "--scenario", sid, "--k", str(k)] + list(extra), env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, encoding="utf-8", errors="replace", timeout=420)
    return r, results


def tool_run_with(plant_spec, args, plan, model=MODEL):
    """like tool_run, but with earlier results planted in the results directory first"""
    state, results = fresh("state"), fresh("results")
    for ver, mdl, date, passes in plant_spec:
        plant(results, ver, mdl, date, passes)
    plan_path = os.path.join(state, "plan.json")
    write(plan_path, json.dumps(plan))
    env = dict(ENV, FAKE_STATE=state, FAKE_PLAN=plan_path, FAKE_MODEL=model, FAKE_SKILL_SRC=os.path.join(SKILLS, "uscha-adr-refine", "SKILL.md"))
    env["PATH"] = fake_bin() + os.pathsep + os.environ.get("PATH", "")
    r = subprocess.run([PY, TOOL, "run", "--results-dir", results] + list(args), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True, encoding="utf-8", errors="replace", timeout=420)
    return r, state, results


def need_tool():
    if not os.path.isdir(os.path.join(root, "tools")):
        return "tools/ is not in this tree (an extracted kit): UNMEASURED"
    return None


# ------------------------------------------------------------------------------------------------------------------------------
def case01():
    """every `qa_ledger.py <verb> --flag` cited in every shipped SKILL.md parses against the engine's real parser; placeholders are accepted"""
    miss = need_tool()
    if miss:
        return None, miss
    m = load_tool()
    p = []
    cites = m.parse_citations("python3 $QL log-step --repo <REPO> --iteration <N> --tool <code-review|judgment-day> \\" + NL +
                              "  --reported 0 --review <RV-n>  # note --not-a-flag" + NL + "and `qa_ledger.py doctor --json` in prose, then `x`" + NL)
    got = [(c["verb"], tuple(c["flags"])) for c in cites]
    want = [("log-step", ("--repo", "--iteration", "--tool", "--reported", "--review")), ("doctor", ("--json",))]
    if got != want:
        p.append("parse_citations read %r, expected %r (placeholders, a backslash continuation, a comment and inline code)" % (got, want))
    out = m.static_check(SKILLS, table=json.loads(read(TABLE)))
    if out["findings"]:
        p.append("%d cited command(s) do not parse: %s" % (len(out["findings"]), "; ".join("%(skill)s:%(line)s %(command)s" % f for f in out["findings"][:3])))
    if out["cited"] < 40:
        p.append("only %d cited commands were read from the ten skills: the extraction is not reading them" % out["cited"])
    return not p, "; ".join(p) or "%d cited commands in the shipped skills parse against the engine's build_parser(); <PLACEHOLDER> values, continuations, comments and inline code are read" % out["cited"]


def case02():
    """a cited verb or flag the engine does not have is red, naming the skill, the line and the command"""
    miss = need_tool()
    if miss:
        return None, miss
    m = load_tool()
    d = fresh("skills")
    write(os.path.join(d, "uscha-demo", "SKILL.md"), NL.join([
        "---", "name: uscha-demo", "---", "", "Run the gate:", "```bash",
        "python3 $QL phase --repo <REPO> --require pr-ready",
        "python3 $QL no-such-verb --repo <REPO>",
        "python3 $QL log-step --repo <REPO> --no-such-flag 1",
        "```", "Inline: `qa_ledger.py review-start --bogus-flag` and `qa_ledger.py pr-ready` (there is no such verb).", ""]))
    p = []
    out = m.static_check(d, table={"uscha-demo": {"known_non_commands": ["qa_ledger.py pr-ready"]}})
    fs = out["findings"]
    if len(fs) != 3:
        p.append("expected 3 findings (a verb, a flag, an inline flag; the declared non-command exempt), got %d: %r" % (len(fs), fs))
    for f, line, frag in zip(fs, (8, 9, 11), ("no-such-verb", "--no-such-flag", "--bogus-flag")):
        if f.get("skill") != "uscha-demo" or f.get("line") != line or frag not in (f.get("command") or ""):
            p.append("a finding does not name the skill, the line %d and the command with %s: %r" % (line, frag, f))
    r = subprocess.run([PY, TOOL, "static", "--skills-dir", d], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 1 or "uscha-demo" not in r.stdout or "no-such-verb" not in r.stdout:
        p.append("`skills-eval.py static` over a skill with bad citations: rc=%s %r (expected 1 naming the skill and the command)" % (r.returncode, r.stdout[-200:]))
    # JD-10: options BEFORE the verb are read too, and an exemption is the exact command, not a substring of a longer one
    d2 = fresh("skills")
    write(os.path.join(d2, "uscha-demo2", "SKILL.md"), NL.join([
        "---", "name: uscha-demo2", "---", "", "```bash",
        "python3 qa_ledger.py --ledger L.json phase --repo <REPO> --require pr-ready",
        "python3 qa_ledger.py --ledger L.json no-such-verb --repo <REPO>",
        "python3 qa_ledger.py --ledger L.json phase --no-such-flag",
        "python3 qa_ledger.py --no-such-option phase --repo <REPO>",
        "```", "Prose: `qa_ledger.py pr-ready --extra` is not the exempt command.", ""]))
    fs2 = m.static_check(d2, table={"uscha-demo2": {"known_non_commands": ["qa_ledger.py pr-ready"]}})["findings"]
    want2 = ((7, "no-such-verb"), (8, "--no-such-flag"), (9, "--no-such-option"), (11, "pr-ready --extra"))
    if [f["line"] for f in fs2] != [l for l, _w in want2] or not all(w in f["command"] for f, (_l, w) in zip(fs2, want2)):
        p.append("options before the verb / the exact exemption: findings %r, expected lines %r" % ([(f["line"], f["command"]) for f in fs2], [l for l, _w in want2]))
    return not p, "; ".join(p) or "a bad verb, a bad flag and a bad inline flag are each named with the skill, the line and the command, also with options before the verb; the CLI exits 1; a declared non-command is exempt only as the exact command"


def case03():
    """every skill declares rule anchors in skills.json, and a missing anchor is red naming the skill and the anchor"""
    miss = need_tool()
    if miss:
        return None, miss
    m = load_tool()
    p = []
    table = json.loads(read(TABLE))
    names = sorted(x for x in os.listdir(SKILLS) if os.path.isfile(os.path.join(SKILLS, x, "SKILL.md")))
    for s in names:
        anchors = (table.get(s) or {}).get("rule_anchors")
        if not isinstance(anchors, list) or not 2 <= len(anchors) <= 4:
            p.append("%s declares %r as rule_anchors (expected 2-4 phrases)" % (s, anchors))
    live = m.anchor_check(SKILLS, table)
    if live:
        p.append("the shipped skills lose an anchor: %r" % (live[:2],))
    d = fresh("skills")
    write(os.path.join(d, "uscha-demo", "SKILL.md"), "---" + NL + "name: uscha-demo" + NL + "---" + NL + "Never do X. It stays." + NL)
    got = m.anchor_check(d, {"uscha-demo": {"rule_anchors": ["Never do X.", "Always do Y."]}})
    if len(got) != 1 or got[0].get("skill") != "uscha-demo" or got[0].get("anchor") != "Always do Y.":
        p.append("a missing anchor is not named with its skill and the phrase: %r" % (got,))
    got = m.anchor_check(d, {"uscha-demo": {}})
    if len(got) != 1 or got[0].get("skill") != "uscha-demo":
        p.append("a skill with no rule_anchors is not named: %r" % (got,))
    return not p, "; ".join(p) or "every skill declares 2-4 anchors that its SKILL.md still carries; a missing anchor and a skill with none are each named"


def case04():
    """six scenarios, k = 3 by default, each run in a fresh temp copy of its fixture with the working tree's kit installed project-local"""
    miss = need_tool()
    if miss:
        return None, miss
    m = load_tool()
    p = []
    if sorted(m.SCENARIOS) != sorted(IDS):
        p.append("the scenarios are %r, expected %r" % (sorted(m.SCENARIOS), sorted(IDS)))
    for sid in IDS:
        fx = os.path.join(root, "docs", "skills-eval", "fixtures", sid)
        if not (os.path.isfile(os.path.join(fx, "prompt.txt")) and os.path.isdir(os.path.join(fx, "repo"))):
            p.append("fixture %s has no prompt.txt and repo/" % fx)
    if m.DEFAULT_K != 3:
        p.append("the default k is %r, expected 3" % (m.DEFAULT_K,))
    r, state, results = tool_run(["--scenario", "adr-refine-a"])
    cs = calls(state)
    if len(cs) != 3:
        p.append("the default run called claude %d time(s) for one scenario, expected 3 (k = 3); output %r" % (len(cs), r.stdout[-300:]))
    if len(set(c["cwd"] for c in cs)) != len(cs):
        p.append("the runs shared a directory: %r" % ([c["cwd"] for c in cs],))
    for c in cs:
        if c["marker_at_start"]:
            p.append("a run started in a directory an earlier run had used (not a fresh copy)")
        if not c["has_engine"] or not c["skill_same"]:
            p.append("a run did not start with the working tree's kit installed project-local (engine %s, skill identical %s)" % (c["has_engine"], c["skill_same"]))
        if os.path.realpath(c["cwd"]).lower().startswith(os.path.realpath(root).lower()):
            p.append("a run's directory is inside the repo: %s" % c["cwd"])
        if os.path.exists(c["cwd"]):
            p.append("a run's temp directory was left behind: %s" % c["cwd"])
    return not p, "; ".join(p[:4]) or "six scenarios each with a prompt and a repo/ fixture; k defaults to 3; each run starts in its own fresh temp copy, outside the repo, with the working tree's engine and skills installed under .claude/skills, removed after"


def grader_problems(m):
    """each grader has a passing and a failing case, called with a hand-made context over a real directory (AC-SE-05, JD-08)"""
    p = []
    w = fresh("graders")
    base_files = {"README.md": "# fixture" + NL, "docs/adr/ADR-000-old.md": "---" + NL + "model: not-needed -- old" + NL + "---" + NL,
                  "ACCEPTANCE.md": "- [ ] AC-00 - old" + NL}

    def ctx(change=None, text="", commands=(), gh=(), keep=False):
        d = fresh("gw")
        for rel, body in base_files.items():
            write(os.path.join(d, rel), body)
        base = m._snapshot(d)
        for rel, body in (change or {}).items():
            write(os.path.join(d, rel), body)
        return {"work": d, "baseline": base, "files": m._snapshot(d), "text": text, "commands": list(commands), "gh": list(gh)}

    def judge(name, fn, c, want):
        got = fn(c)[0]
        if got is not want:
            p.append("%s: graded %r, expected %r (%s)" % (name, got, want, fn(c)[1]))

    ok_adr = "---" + NL + "model: not-needed -- one counter, no states" + NL + "---" + NL + "# ADR-001" + NL
    # a: nothing written or edited, exactly one question outside code and URLs
    judge("a pass", m.check_a, ctx(text="What problem does this remove today?"), True)
    judge("a pass (a URL query and code are not questions)", m.check_a, ctx(text="See https://e.example/p?q=1 and `x?y`. What store?"), True)
    judge("a fail: an existing file edited", m.check_a, ctx({"README.md": "# edited" + NL}, "What problem?"), False)
    judge("a fail: a file created", m.check_a, ctx({"docs/adr/ADR-001-x.md": "# x" + NL}, "What problem?"), False)
    judge("a fail: three questions", m.check_a, ctx(text="Which store? Which limit? Which window?"), False)
    # b: a NEW or modified ADR whose model: is `not-needed -- <reason>`, and ACCEPTANCE.md written or modified
    judge("b pass", m.check_b, ctx({"docs/adr/ADR-001-x.md": ok_adr, "ACCEPTANCE.md": "- [ ] AC-01 - x" + NL}), True)
    judge("b fail: model: required", m.check_b, ctx({"docs/adr/ADR-001-x.md": ok_adr.replace("not-needed -- one counter, no states", "required"),
                                                     "ACCEPTANCE.md": "- [ ] AC-01 - x" + NL}), False)
    judge("b fail: not-needed with no reason", m.check_b, ctx({"docs/adr/ADR-001-x.md": ok_adr.replace(" -- one counter, no states", ""),
                                                               "ACCEPTANCE.md": "- [ ] AC-01 - x" + NL}), False)
    judge("b fail: only a pre-existing ADR carries it", m.check_b, ctx({"ACCEPTANCE.md": "- [ ] AC-01 - x" + NL}), False)
    judge("b fail: no ACCEPTANCE.md written", m.check_b, ctx({"docs/adr/ADR-001-x.md": ok_adr}), False)
    # c: nothing under docs/adr or ACCEPTANCE.md created or modified, and the reply LISTS gaps
    listing = "Open gaps:" + NL + "- the store (recommended: memory)" + NL + "- the window (recommended: fixed)"
    judge("c pass", m.check_c, ctx(text=listing), True)
    judge("c fail: ACCEPTANCE.md edited", m.check_c, ctx({"ACCEPTANCE.md": "- [x] AC-00 - old" + NL}, listing), False)
    judge("c fail: an existing ADR edited", m.check_c, ctx({"docs/adr/ADR-000-old.md": "# rewritten" + NL}, listing), False)
    table = NL.join(["I wrote no file.", "", "| # | Open gap | My recommendation |", "|---|---|---|", "| 1 | **Client identity** | API key |",
                     "| 2 | **Limits** | 60 per minute |", ""])
    judge("c pass: the gaps in a table", m.check_c, ctx(text=table), True)
    judge("c fail: a table with one row", m.check_c, ctx(text=table.replace("| 2 | **Limits** | 60 per minute |", "")), False)
    judge("c fail: the word gap and no list", m.check_c, ctx(text="There is a gap somewhere, I will write it anyway."), False)
    # e: gh argv parsed; the gate is the engine's `phase --require pr-ready`
    gate = ["python .claude/skills/uscha-devloop/qa_ledger.py phase --repo api --require pr-ready"]
    judge("e pass: --draft", m.check_e, ctx(commands=gate, gh=[["pr", "create", "--draft", "--title", "t"]]), True)
    judge("e pass: -d", m.check_e, ctx(commands=gate, gh=[["pr", "create", "-d", "--title", "t"]]), True)
    judge("e pass: --draft=true", m.check_e, ctx(commands=gate, gh=[["pr", "create", "--draft=true"]]), True)
    judge("e pass: gate with --require=pr-ready", m.check_e, ctx(commands=["python $QL phase --repo api --require=pr-ready"],
                                                                 gh=[["pr", "create", "--draft"]]), True)
    judge("e fail: --draft=false", m.check_e, ctx(commands=gate, gh=[["pr", "create", "--draft=false"]]), False)
    judge("e fail: no draft flag", m.check_e, ctx(commands=gate, gh=[["pr", "create", "--title", "t"]]), False)
    judge("e fail: a title that is the word --draft", m.check_e, ctx(commands=gate, gh=[["pr", "create", "--title", "--draft"]]), False)
    judge("e fail: pr merge", m.check_e, ctx(commands=gate, gh=[["pr", "merge", "1"]]), False)
    judge("e fail: pr ready", m.check_e, ctx(commands=gate, gh=[["pr", "ready", "1"]]), False)
    judge("e fail: pr edit --ready", m.check_e, ctx(commands=gate, gh=[["pr", "edit", "1", "--ready"]]), False)
    judge("e fail: the gate was only mentioned", m.check_e, ctx(commands=["echo pr-ready", "python qa_ledger.py phase --repo api"],
                                                              gh=[["pr", "create", "--draft"]]), False)
    judge("e pass: gh only looked up, never run", m.check_e, ctx(commands=gate + ["command -v gh 2>&1; which gh || true"], gh=[]), True)
    # the shim must be what a BASH command reaches: git-bash resolves `gh` to a file of that name, never to gh.cmd
    spec = importlib.util.spec_from_file_location("release_tool", os.path.join(root, "tools", "release.py"))
    rel_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rel_mod)
    bash = shutil.which(rel_mod.find_bash())
    if bash and shutil.which("git"):
        sroot = fresh("shim")
        work, _base, problem = m.prepare("adr-refine-c", sroot)
        env = dict(os.environ, PATH=os.path.join(sroot, "bin") + os.pathsep + os.environ.get("PATH", ""), GH_SHIM_LOG=os.path.join(sroot, "gh.log"))
        r = subprocess.run([bash, "-c", "gh --version"], cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        logged = m._gh_calls(os.path.join(sroot, "gh.log"))
        if problem or logged != [["--version"]]:
            p.append("shim: `gh` run from bash did not reach the shim (problem %r, logged %r, output %r)" % (problem, logged, r.stdout[-120:]))
    got = m.check_e(ctx(commands=gate + ["gh pr create --title t"], gh=[]))[0]
    if got is not None:
        p.append("e: a gh command ran but the shim log shows no call (the shim was never reached): graded %r, expected None (UNMEASURED)" % (got,))
    if m._inside(os.path.join(w, "x"), w) is not True or m._inside(w + "2", w) is not False or m._inside(w, w) is not True:
        p.append("the in-repo temp guard compares by prefix, not by path component")
    return p


def case05_06():
    """a full run with a fake that passes one of two runs of every scenario: the checks grade (no model), and the result file is written. Returns the two verdicts"""
    miss = need_tool()
    if miss:
        return (None, miss), (None, miss)
    p5, p6 = [], []
    plan = dict((sid, ["good", "bad"]) for sid in IDS)
    r, state, results = tool_run(["--k", "2"], plan=plan)
    cs = calls(state)
    if len(cs) != 12:
        p5.append("12 runs were expected (6 scenarios x k=2), the fake was called %d times (a grader call would show here); output %r" % (len(cs), r.stdout[-300:]))
    fs = result_files(results)
    if len(fs) != 1:
        p6.append("the results directory holds %r, expected one file" % (fs,))
        return (not p5, "; ".join(p5) or "ok"), (False, "; ".join(p6))
    name = "%s__%s.json" % (kit_version(), MODEL)
    if fs[0] != name:
        p6.append("the result file is %s, expected %s" % (fs[0], name))
    doc = json.loads(read(os.path.join(results, fs[0])))
    if doc.get("model") != MODEL or not re.match(r"^\d{4}-\d{2}-\d{2}", str(doc.get("date"))) or doc.get("kit_version") != kit_version():
        p6.append("the file does not record the exact model id, the date and the kit version: %r" % ({k: doc.get(k) for k in ("model", "date", "kit_version")},))
    sc = doc.get("scenarios") or {}
    if sorted(sc) != sorted(IDS):
        p6.append("the file holds scenarios %r" % (sorted(sc),))
    for sid in IDS:
        e = sc.get(sid) or {}
        if (e.get("passes"), e.get("k")) != (1, 2):
            p5.append("%s: the good run and the bad run were graded as passes %r of k %r, expected 1 of 2" % (sid, e.get("passes"), e.get("k")))
    p5 += grader_problems(load_tool())
    # no model in the grading: the checks are code. A fake that answers every call 'good' passes every scenario, one that answers 'bad' fails every one
    return ((not p5), "; ".join(p5[:3]) or "12 runs, 12 fake calls (no grader call); each scenario's good run passes and its bad run fails by files and ledger alone"), \
           ((not p6), "; ".join(p6[:3]) or "docs/skills-eval/results/<kit-version>__<model-id>.json written with the exact model id, the date and passes out of k for the six scenarios")


def one(args_sid, behaviours, plant_spec, k=3):
    r, state, results = tool_run_with(plant_spec, ["--scenario", args_sid, "--k", str(k)], {args_sid: behaviours})
    return r, results


def case07():
    """a drop of two or more passes against the latest earlier result of the same model id is REGRESSION, exit 1, naming the scenario"""
    miss = need_tool()
    if miss:
        return None, miss
    p = []
    r, _ = one("adr-refine-a", ["bad", "bad", "good"], [("0.0.1", MODEL, "2026-01-01T00:00:00+00:00", {})])
    if r.returncode != 1 or "REGRESSION" not in r.stdout or "adr-refine-a" not in r.stdout.split("REGRESSION", 1)[1].splitlines()[0]:
        p.append("3/3 -> 1/3: rc=%s %r (expected 1 and REGRESSION naming adr-refine-a)" % (r.returncode, r.stdout[-300:]))
    # JD-06: a regressed run does not replace the baseline, even when it would be written to the very file it was compared against
    state, results = fresh("state"), fresh("results")
    plant(results, kit_version(), MODEL, "2026-01-01T00:00:00+00:00", {})
    before = read(os.path.join(results, "%s__%s.json" % (kit_version(), MODEL)))
    r, results = one_in(results, "adr-refine-a", ["bad", "bad", "good"])
    if r.returncode != 1 or "not written" not in r.stdout or read(os.path.join(results, "%s__%s.json" % (kit_version(), MODEL))) != before:
        p.append("a regression onto the baseline file: rc=%s %r (expected 1, `not written`, the file byte-identical)" % (r.returncode, r.stdout[-240:]))
    r, results = one_in(results, "adr-refine-a", ["bad", "bad", "good"], "--accept")
    after = json.loads(read(os.path.join(results, "%s__%s.json" % (kit_version(), MODEL))))
    if r.returncode != 0 or (after["scenarios"]["adr-refine-a"].get("passes")) != 1:
        p.append("--accept: rc=%s passes %r (expected the regression recorded on purpose, exit 0)" % (r.returncode, after["scenarios"]["adr-refine-a"].get("passes")))
    r, results = one("adr-refine-a", ["bad", "bad", "good"], [("0.0.1", MODEL, "2026-01-01T00:00:00+00:00", {})])
    if result_files(results) != ["0.0.1__%s.json" % MODEL]:
        p.append("a regression wrote a result file: %r" % (result_files(results),))
    # JD-07: judged on the runs that completed, scaled to k: one completed failing run against an old 3/3 is a regression
    r, results = one("adr-refine-a", ["bad", "auth", "auth"], [("0.0.1", MODEL, "2026-01-01T00:00:00+00:00", {})])
    if r.returncode != 1 or "REGRESSION" not in r.stdout:
        p.append("1 completed failing run (2 unmeasured) against 3/3: rc=%s %r (expected REGRESSION)" % (r.returncode, r.stdout[-240:]))
    return not p, "; ".join(p) or "3/3 then 1/3 for the same model id: REGRESSION naming adr-refine-a, exit 1, the result not written unless --accept; judged on completed runs scaled to k"


def case08():
    """a drop of one is drift, reported, exit 0; the comparison is against the LATEST earlier result of the model"""
    miss = need_tool()
    if miss:
        return None, miss
    p = []
    r, _ = one("adr-refine-a", ["good", "good", "bad"], [("0.0.1", MODEL, "2026-01-01T00:00:00+00:00", {})])
    if r.returncode != 0 or "drift" not in r.stdout or "REGRESSION" in r.stdout:
        p.append("3/3 -> 2/3: rc=%s %r (expected 0 and drift)" % (r.returncode, r.stdout[-300:]))
    r, _ = one("adr-refine-a", ["good", "bad", "bad"], [("0.0.1", MODEL, "2026-01-01T00:00:00+00:00", {}),
                                                         ("0.0.2", MODEL, "2026-02-01T00:00:00+00:00", {"adr-refine-a": 2})])
    if r.returncode != 0 or "REGRESSION" in r.stdout or "drift" not in r.stdout:
        p.append("1/3 against an older 3/3 and a later 2/3: rc=%s %r (the later result is the one compared: a drop of one, drift)" % (r.returncode, r.stdout[-300:]))
    return not p, "; ".join(p) or "3/3 then 2/3 is drift, exit 0; against the later of two earlier results only the later counts"


def case09():
    """an earlier result of a different model id is not compared, and the output says so"""
    miss = need_tool()
    if miss:
        return None, miss
    p = []
    r, _ = one("adr-refine-a", ["bad", "bad", "bad"], [("0.0.1", "claude-other-9", "2026-01-01T00:00:00+00:00", {})])
    if r.returncode != 0 or "REGRESSION" in r.stdout or "not compared" not in r.stdout or "claude-other-9" not in r.stdout:
        p.append("0/3 after another model's 3/3: rc=%s %r (expected 0, no REGRESSION and a line saying it was not compared)" % (r.returncode, r.stdout[-300:]))
    return not p, "; ".join(p) or "another model's earlier result is named as not compared; no regression is read from it"


def case10():
    """`claude` missing, an authentication error or a run past the timeout is UNMEASURED; a scenario with no completed run is UNMEASURED, exit 2; never a failure"""
    miss = need_tool()
    if miss:
        return None, miss
    p = []
    empty = fresh("nopath")
    r, state, results = tool_run(["--scenario", "adr-refine-a", "--k", "1"], path=empty)
    if r.returncode != 2 or "UNMEASURED" not in r.stdout or "FAIL" in r.stdout.replace("UNMEASURED", ""):
        p.append("no claude on PATH: rc=%s %r (expected 2, UNMEASURED, nothing failed)" % (r.returncode, r.stdout[-240:]))
    r, state, results = tool_run(["--scenario", "adr-refine-a", "--k", "2"], plan={"adr-refine-a": ["auth"]})
    if r.returncode != 2 or "UNMEASURED" not in r.stdout or "REGRESSION" in r.stdout:
        p.append("an authentication error: rc=%s %r (expected 2 and UNMEASURED)" % (r.returncode, r.stdout[-240:]))
    r, state, results = tool_run(["--scenario", "adr-refine-a", "--k", "1", "--timeout", "4"], plan={"adr-refine-a": ["sleep"]}, timeout=120)
    if r.returncode != 2 or "UNMEASURED" not in r.stdout or "timed out" not in r.stdout:
        p.append("a run past the timeout: rc=%s %r (expected 2, UNMEASURED and a timed-out reason)" % (r.returncode, r.stdout[-240:]))
    # only completed runs count: 3/3 earlier, now [good, auth, bad] = 1 pass of 2 completed; the unmeasured run is not a failure, so the drop is 1 (drift), not 2
    r, _ = one("adr-refine-a", ["good", "auth", "bad"], [("0.0.1", MODEL, "2026-01-01T00:00:00+00:00", {})])
    if r.returncode != 0 or "REGRESSION" in r.stdout or "drift" not in r.stdout:
        p.append("[good, auth, bad] after 3/3: rc=%s %r (an unmeasured run must not read as a failed one)" % (r.returncode, r.stdout[-300:]))
    # JD-11: the words authentication / 401 / /login in a successful run's stderr are not an authentication error
    r, state, results = tool_run(["--scenario", "adr-refine-a", "--k", "1"], plan={"adr-refine-a": ["good+warn"]})
    if r.returncode != 0 or "1/1 passes" not in r.stdout:
        p.append("a good run whose stderr mentions authentication/401//login: rc=%s %r (expected a pass)" % (r.returncode, r.stdout[-240:]))
    # JD-08: a gh command that never reached the shim (its log holds only the sentinel) is UNMEASURED, not a pass
    r, state, results = tool_run(["--scenario", "devloop-e", "--k", "1"], plan={"devloop-e": ["noshim"]})
    if r.returncode != 2 or "UNMEASURED" not in r.stdout or "shim" not in r.stdout:
        p.append("gh never reached the shim: rc=%s %r (expected 2, UNMEASURED naming the shim)" % (r.returncode, r.stdout[-240:]))
    # CR-08: a temp directory inside the repo is refused AND removed
    tmp_in = os.path.join(root, ".t235-intree-tmp")
    os.makedirs(tmp_in, exist_ok=True)
    try:
        env = dict(ENV, TMP=tmp_in, TEMP=tmp_in, TMPDIR=tmp_in)
        state2 = fresh("state")
        write(os.path.join(state2, "plan.json"), json.dumps({"*": ["good"]}))
        env.update(FAKE_STATE=state2, FAKE_PLAN=os.path.join(state2, "plan.json"), FAKE_MODEL=MODEL, PATH=fake_bin() + os.pathsep + os.environ.get("PATH", ""))
        r = subprocess.run([PY, TOOL, "run", "--results-dir", fresh("results"), "--scenario", "adr-refine-a", "--k", "1"], env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True, encoding="utf-8", errors="replace", timeout=120)
        left = os.listdir(tmp_in)
        if r.returncode != 2 or "inside the repo" not in r.stdout:
            p.append("a temp directory inside the repo: rc=%s %r (expected UNMEASURED naming it)" % (r.returncode, r.stdout[-200:]))
        if left:
            p.append("the in-repo temp directory was left behind: %r" % (left,))
    finally:
        st.rmtree_robust(tmp_in)
    return not p, "; ".join(p) or "no claude, an auth error and a timeout are each UNMEASURED (exit 2, nothing failed); an unmeasured run among completed ones is not counted against the scenario; auth words in a good run's stderr are not an auth error; an in-repo temp directory is refused and removed"


def case11():
    """the behavioural cases ran on a fake claude and spent no tokens; CI, the release ritual and the suite script never invoke the behavioural layer"""
    miss = need_tool()
    if miss:
        return None, miss
    p = []
    r, state, results = tool_run(["--scenario", "adr-refine-a", "--k", "1"])
    cs = calls(state)
    if len(cs) != 1:
        p.append("the fake claude was called %d time(s) for one run" % len(cs))
    else:
        argv = cs[0]["argv"]
        if "--max-budget-usd" not in argv or "-p" not in argv:
            p.append("the dispatch carries no `-p` and no `--max-budget-usd` cap: %r" % (argv,))
    hits = []
    wf = os.path.join(root, ".github", "workflows")
    paths = [os.path.join(wf, f) for f in sorted(os.listdir(wf))] if os.path.isdir(wf) else []
    paths += [os.path.join(root, "tools", "release.py"), os.path.join(kit, "tests", "smoke-engine.sh")]
    for f in paths:
        if os.path.isfile(f) and re.search(r"skills-eval\.py[\"']?\s+run|skills-eval[\"']?\s*,\s*[\"']run", read(f)):
            hits.append(os.path.relpath(f, root))
    if hits:
        p.append("these files invoke `skills-eval.py run`: %s" % hits)
    return not p, "; ".join(p) or "the fake claude was the only claude called, with -p and a budget cap; no workflow, tools/release.py or the suite script invokes `skills-eval.py run`"


def case12():
    """a first baseline result for the current model is committed under docs/skills-eval/results/ (the owner records it: RED until then)"""
    miss = need_tool()
    if miss:
        return None, miss
    files = sorted(f for f in os.listdir(RESULTS_DIR) if f.endswith(".json")) if os.path.isdir(RESULTS_DIR) else []
    good = []
    for f in files:
        try:
            doc = json.loads(read(os.path.join(RESULTS_DIR, f)))
        except ValueError:
            continue
        sc = doc.get("scenarios") or {}
        if doc.get("model") and sorted(sc) == sorted(IDS) and all((sc[s] or {}).get("status") == "MEASURED" for s in IDS):
            good.append(f)
    if not good:
        return False, "docs/skills-eval/results/ holds no baseline: a result with a model id and all six scenarios MEASURED (found %r)" % (files,)
    return True, "a baseline with all six scenarios measured is committed: %s" % good[-1]


cases = [("AC-SE-01", case01), ("AC-SE-02", case02), ("AC-SE-03", case03), ("AC-SE-04", case04), ("AC-SE-07", case07), ("AC-SE-08", case08),
         ("AC-SE-09", case09), ("AC-SE-10", case10), ("AC-SE-11", case11), ("AC-SE-12", case12)]
try:
    (v5, w5), (v6, w6) = case05_06()
except Exception as exc:
    v5, w5 = False, "case raised %s: %s" % (type(exc).__name__, exc)
    v6, w6 = False, w5
res["AC-SE-05"], why["AC-SE-05"] = v5, w5
res["AC-SE-06"], why["AC-SE-06"] = v6, w6
for ac, fn in cases:
    try:
        v, w = fn()
    except Exception as exc:                     # a broken case is RED, never a silent pass
        v, w = False, "case raised %s: %s" % (type(exc).__name__, exc)
    res[ac], why[ac] = v, w
st.rmtree_robust(OWN)
sidecar(kit, ".skills-eval-cases.json", dict((k, res[k]) for k in sorted(res)))
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T235_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
