import io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, copytree_fresh
res, why, TMPS = {}, {}, []
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
REL = os.path.join(root, "tools", "release.py")
GEN = os.path.join(root, "tools", "gen-skill-blocks.py")
DOT, BS, NL = chr(183), chr(92), chr(10)
# the SKILL.md file the fixture's generator renders -- since 2.2.0 the version lives in
# 9 runtime files as well as the six surfaces, and step 2 must carry them into X
FX_SKILL = "uscha-status"
FX_SKILLS_MD = ("uscha-kit/.claude/skills/" + FX_SKILL + "/SKILL.md",)
PLACEHOLDER = "Suite: __SUITE__ checks " + DOT + " 0 fail; acceptance __ACC__."
FILLED = "Suite: 7 checks " + DOT + " 0 fail; acceptance 5/5."
SURFACES = ("uscha-kit/VERSION", "uscha-kit/uscha.config.json",
            "uscha-kit/.claude-plugin/plugin.json", "uscha-kit/.codex-plugin/plugin.json",
            ".claude-plugin/marketplace.json", "package.json")


def tmp(prefix):
    d = tempfile.mkdtemp(prefix=prefix)
    TMPS.append(d)
    return d


def sh(d, *a):
    return subprocess.run(list(a), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace")


def write(d, rel, body):
    p = os.path.join(d, rel.replace("/", os.sep))
    dd = os.path.dirname(p)
    if dd and not os.path.isdir(dd):
        os.makedirs(dd)
    with io.open(p, "w", encoding="utf-8", newline=NL) as fh:
        fh.write(body)


def read(d, rel):
    with io.open(os.path.join(d, rel.replace("/", os.sep)), encoding="utf-8") as fh:
        return fh.read()


def rel_run(d, *a):
    # ADR-076: step 1 runs the portability preflight (a py3.8 suite, the model-check ci tier). This fixture measures the ORDER
    # of the steps with a stand-in suite and has no models: both checks are skipped on purpose, and T232 measures them
    a = list(a) + ["--skip-py38", "T151 measures the step order", "--skip-models", "T151 has no models"]
    return subprocess.run([sys.executable, os.path.join(d, "tools", "release.py")] + list(a),
                          cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"))


def touched(d, rev):
    return sorted(p for p in sh(d, "git", "show", "--name-only", "--format=", rev)
                  .stdout.split() if p)


def fixture():
    d = tmp("uscha-rl-")
    # the three write-protocol patterns (ADR-065) are in this repo real .gitignore; the fixture mirrors it,
    # or the lock a ritual command creates would enter the evidence commit (I6)
    write(d, ".gitignore", ".uscha-release-state.json" + NL + "__pycache__/" + NL + ".uscha/" + NL + "QA-LEDGER*.json.lock" + NL
          + "QA-LEDGER*.json.*.tmp" + NL + "QA-LEDGER*.json.recovery-*" + NL)
    write(d, "uscha-kit/VERSION", "uscha-kit 1.0.0" + NL)
    for rel, obj in (("uscha-kit/uscha.config.json", {"version": "1.0.0"}),
                     ("uscha-kit/.claude-plugin/plugin.json", {"version": "1.0.0"}),
                     ("uscha-kit/.codex-plugin/plugin.json", {"version": "1.0.0"}),
                     ("package.json", {"version": "1.0.0", "files": ["uscha-kit/"]}),
                     (".claude-plugin/marketplace.json",
                      {"plugins": [{"name": "u", "version": "1.0.0"}]})):
        write(d, rel, json.dumps(obj, indent=2) + NL)
    os.makedirs(os.path.join(d, "uscha-kit", ".claude", "skills", "uscha-devloop"))
    os.makedirs(os.path.join(d, "tools"))
    for _nm in ("qa_ledger.py", "_qa_ledger_impl.py"):
        shutil.copyfile(os.path.join(os.path.dirname(ENG), _nm),
                        os.path.join(d, "uscha-kit", ".claude", "skills", "uscha-devloop", _nm))
    shutil.copyfile(REL, os.path.join(d, "tools", "release.py"))
    # 2.2.0: step 2 also re-renders the SKILL.md orientation blocks, because each one carries
    # the kit version now. The fixture therefore ships the REAL generator plus a two-line
    # template -- the point measured here is that the bump reaches those runtime files and that
    # they land in X, not the wording of the block (T152 owns that).
    shutil.copyfile(GEN, os.path.join(d, "tools", "gen-skill-blocks.py"))
    write(d, "tools/skill-blocks/orientation-block.md",
          "<!-- uscha kit: {{version}} -->" + NL + "full block for {{skill}}" + NL
          + "{{here}}" + NL)
    write(d, "tools/skill-blocks/orientation-block-short.md",
          "<!-- uscha kit: {{version}} -->" + NL + "short block for {{skill}}" + NL)
    write(d, "tools/skill-blocks/skills.json",
          json.dumps({FX_SKILL: {"name": "status", "variant": "short"}}, indent=2) + NL)
    for rel in FX_SKILLS_MD:
        write(d, rel, "# s" + NL * 2 + "<!-- uscha:orientation-block:begin -->" + NL
              + "<!-- uscha:orientation-block:end -->" + NL)
    sh(d, sys.executable, os.path.join(d, "tools", "gen-skill-blocks.py"))
    write(d, "uscha-kit/CHANGELOG-1.0.1.md",
          "# uscha-kit 1.0.1" + NL * 2 + "prose." + NL * 2 + PLACEHOLDER + NL)
    # 2.10.0 (ADR-055): step 4 is the engine test-run, so the fixture DECLARES its suite --
    # a stand-in that prints the two count lines and writes a JUnit report whose bytes change
    # every run (a timestamp), the way the real acceptance emitter does
    write(d, "uscha.config.json", json.dumps({
        "project": "rl", "defaults": {"acceptance_file": "ACCEPTANCE.md",
                                      "qa_tools_external": ["judgment-day", "improve"]},
        "repos": [{"name": "uscha", "path": ".", "type": "python",
                   "test_command": [sys.executable.replace(chr(92), "/"), "fake-suite.py"],
                   # ADR-073 amendment D: a finished project has a witnessed static run; the stand-in suite below runs it
                   "static_commands": [[sys.executable.replace(chr(92), "/"), "-c",
                                        "import os; os.makedirs('reports', exist_ok=True); open('reports/ruff.json', 'w').write('[]')"]]}],
        "integration": {"enabled": False}}, indent=2) + NL)
    write(d, "ACCEPTANCE.md", "# A" + NL * 2 + "- [x] AC-01 - a" + NL + "- [ ] AC-02 - b" + NL)
    write(d, "README.md", "A repo." + NL)
    write(d, "src/app.py", "x = 1" + NL)
    write(d, "msg.txt", "feat: 1.0.1" + NL)
    # the gated claim list release.py reads (1.97.0): one file, two sections. README.md carries
    # no recognisable claim, so `facts --write` rewrites nothing and the --check after it is
    # green -- what this fixture measures is the ORDER of the steps, not the claim rewriting
    # (T153 measures that over its own fixtures).
    write(d, "tools/facts-gated-files.txt",
          "# canonical" + NL + "README.md" + NL + NL + "# deployed" + NL)
    write(d, "fake-suite.py",
          "import os, time" + NL
          + "os.makedirs(os.path.join('reports', 'junit'), exist_ok=True)" + NL
          + "open(os.path.join('reports', 'junit', 'TEST-fake.xml'), 'w').write("
          + "'<testsuite tests=" + chr(34) + "1" + chr(34) + " timestamp=" + chr(34)
          + "%r" + chr(34) + "><testcase name=" + chr(34) + "t" + chr(34)
          + "/></testsuite>' % time.time())" + NL
          # 2.25.0 (ADR-070): READY, the seal and pr-ready ask for the completion floor over the FINAL code, and the
          # ritual commits the bump (code) as X before the suite runs: the stand-in suite, which runs on X, is where
          # a project that reviews at that point records the three passes (a report each, born after review-start)
          + "import json, subprocess, sys" + NL
          + "Q = [sys.executable, 'uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py']" + NL
          + "for tool in ('code-review', 'judgment-day', 'improve'):" + NL
          + "    rv = json.loads(subprocess.run(Q + ['review-start', '--repo', 'uscha', '--tool', tool, '--iteration', '1', '--json'], capture_output=True, text=True).stdout)['id']" + NL
          + "    os.makedirs(os.path.join('.uscha', 'reviews'), exist_ok=True)" + NL
          + "    rep = os.path.join('.uscha', 'reviews', tool + '-' + rv + '.md')" + NL
          + "    open(rep, 'w').write('# report ' + tool + ' ' + rv + chr(10) * 2 + 'Scope: the fixture diff, read end to end, with the callers of every changed function and the tests that cover them. Every finding below names its file:line and a reproduction.' + chr(10) * 2 + 'reported: 0, gated (BLOCKER+CRITICAL+HIGH): 0' + chr(10))" + NL
          + "    subprocess.run(Q + ['log-step', '--repo', 'uscha', '--tool', tool, '--iteration', '1', '--reported', '0', '--gated-reported', '0', '--review', rv, '--findings', rep], capture_output=True, text=True)" + NL
          + "subprocess.run(Q + ['static-run', '--repo', 'uscha'], capture_output=True, text=True)" + NL
          + "print('RESULT: 7 ok " + DOT + " 0 fail')" + NL
          + "print('ACCEPTANCE: 5/5 criteria measured green')" + NL)
    sh(d, sys.executable, os.path.join(d, "uscha-kit", ".claude", "skills", "uscha-devloop",
                                       "qa_ledger.py"),
       "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    for a in (["git", "init", "-q", "-b", "main"], ["git", "config", "user.email", "t@t"],
              ["git", "config", "user.name", "t"], ["git", "add", "-A"],
              ["git", "commit", "-qm", "base"]):
        sh(d, *a)
    bare = tmp("uscha-rl-origin-")
    sh(bare, "git", "init", "-q", "--bare", "-b", "main")
    sh(d, "git", "remote", "add", "origin", bare)
    sh(d, "git", "push", "-q", "-u", "origin", "main")
    sh(d, "git", "checkout", "-q", "-b", "wip/1.0.1")
    return d


def fork(prefix, src):
    """A throwaway copy of a fixture repo. A case that leaves git mid-operation must not be able
    to contaminate the cases that come after it."""
    d = tmp(prefix)
    shutil.rmtree(d)
    copytree_fresh(src, d)                   # dated now: the copy sits in the suite's temp root (IM14-01)
    return d


def preflight(d, version):
    return rel_run(d, version, "--dry-run", "--to-step", "1").stdout


def committed_check(d, version, mutate):
    mutate()
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", "mut")
    out = preflight(d, version)
    sh(d, "git", "reset", "-q", "--hard", "HEAD~1")
    return out




def measure():
    base = fixture()
    CL_BODY = read(base, "uscha-kit/CHANGELOG-1.0.1.md")

    # I1 is NOT about a dirty tree -- a dirty tree is the normal state, it is what X commits.
    # I1 says X can be a fast-forward and git is not mid-operation. Both arms, plus the negative:
    # the same branch, ahead of origin/main only, must pass preflight and NAME nothing.
    main_sha = sh(base, "git", "rev-parse", "main").stdout.strip()
    sh(base, "git", "checkout", "-q", "-b", "sibling", "main")
    write(base, "elsewhere.txt", "other work" + NL)
    sh(base, "git", "add", "-A")
    sh(base, "git", "commit", "-qm", "a commit only origin has")
    sib = sh(base, "git", "rev-parse", "HEAD").stdout.strip()
    sh(base, "git", "checkout", "-q", "wip/1.0.1")
    sh(base, "git", "update-ref", "refs/remotes/origin/main", sib)
    diverged = preflight(base, "1.0.1")
    sh(base, "git", "update-ref", "refs/remotes/origin/main", main_sha)
    sh(base, "git", "branch", "-qD", "sibling")

    # a merge left half-done: MERGE_HEAD present and an unmerged path. On its OWN fork -- a
    # case that leaves git mid-operation must not decide what the later cases measure.
    mg = fork("uscha-rl-merge-", base)
    sh(mg, "git", "checkout", "-q", "-b", "c1", "main")
    write(mg, "conflict.txt", "a" + NL)
    sh(mg, "git", "add", "-A"); sh(mg, "git", "commit", "-qm", "c1")
    sh(mg, "git", "checkout", "-q", "-b", "c2", "main")
    write(mg, "conflict.txt", "b" + NL)
    sh(mg, "git", "add", "-A"); sh(mg, "git", "commit", "-qm", "c2")
    sh(mg, "git", "merge", "c1")
    mid_merge = preflight(mg, "1.0.1")

    # the NEGATIVE, and it must hold with the tree DIRTY -- that is the whole point of the
    # redesign: the working tree is X's payload, not a reason to refuse. It also pins that git's
    # advice on stderr ("LF will be replaced by CRLF...") is not parsed as a path.
    write(base, "src/app.py", "x = 1" + NL + "# a feature, uncommitted" + NL)
    ahead = preflight(base, "1.0.1")
    sh(base, "git", "checkout", "--", "src/app.py")
    res["AC-RL-01"] = bool("WOULD REFUSE -- I1" in diverged
                           and "WOULD REFUSE -- I1" in mid_merge
                           and "WOULD REFUSE" not in ahead)
    why["AC-RL-01"] = "diverged=%r mid-merge=%r ahead-and-dirty=%r" % (
        diverged[-110:], mid_merge[-110:], ahead[-110:])

    # I9 (2.28.0): the CI lint holds at X. A stand-in tools/shellcheck-baseline.py answers 1 (a new finding), 2 (ShellCheck missing) or 0
    def stub(code):
        write(base, "tools/shellcheck-baseline.py", "import sys" + NL + "sys.exit(%d)" % code + NL)
    lint_new = committed_check(base, "1.0.1", lambda: stub(1))
    lint_missing = committed_check(base, "1.0.1", lambda: stub(2))
    lint_ok = committed_check(base, "1.0.1", lambda: stub(0))
    res["AC-RL-08"] = bool("WOULD REFUSE -- I9" in lint_new and "WOULD REFUSE -- I9" in lint_missing
                           and "shellcheck-py==0.11.0.1" in lint_missing and "WOULD REFUSE" not in lint_ok)
    why["AC-RL-08"] = "new=%r missing=%r ok=%r" % (lint_new[-110:], lint_missing[-140:], lint_ok[-80:])

    no_place = committed_check(
        base, "1.0.1",
        lambda: write(base, "uscha-kit/CHANGELOG-1.0.1.md", CL_BODY.replace(PLACEHOLDER, "none")))
    no_cl = committed_check(
        base, "1.0.1",
        lambda: os.remove(os.path.join(base, "uscha-kit", "CHANGELOG-1.0.1.md")))
    sh(base, "git", "tag", "v1.0.2")
    tagged = preflight(base, "1.0.2")
    sh(base, "git", "tag", "-d", "v1.0.2")
    res["AC-RL-02"] = bool("WOULD REFUSE -- I2" in no_place and "WOULD REFUSE -- I2" in no_cl
                           and "WOULD REFUSE -- I2" in tagged)
    why["AC-RL-02"] = "no-placeholder=%r no-changelog=%r tagged=%r" % (
        no_place[-80:], no_cl[-80:], tagged[-80:])

    # the uncommitted "feature" X must carry alongside the bump
    write(base, "src/app.py", "x = 1" + NL + "# the feature this release ships" + NL)
    pristine = fork("uscha-rl-wt-", base)   # AC-RL-06 needs a repo no release has run on yet
    r14 = rel_run(base, "1.0.1", "--message-file", "msg.txt", "--to-step", "4")


    ok = fork("uscha-rl-ok-", base)
    r5 = rel_run(ok, "1.0.1", "--from-step", "5", "--to-step", "5")
    x_paths, x1_paths = touched(ok, "HEAD~1"), touched(ok, "HEAD")
    cl_after = read(ok, "uscha-kit/CHANGELOG-1.0.1.md")
    # X = the six surfaces + the re-rendered orientation blocks + the regenerated facts +
    # WHATEVER WAS DIRTY (here src/app.py, the "feature" AC-RL-01 left uncommitted). A bump-only
    # X would fail this: the point of the redesign is that the code commit carries the code.
    # The SKILL.md is the 2.2.0 half -- the version lives in 10 runtime files as well as
    # the six surfaces, and a marker the release forgot to re-render is a marker that lies about
    # which kit an install is running.
    stamped = [read(ok, rel) for rel in FX_SKILLS_MD]
    res["AC-RL-03"] = bool(
        r14.returncode == 0 and r5.returncode == 0
        and x_paths == sorted(list(SURFACES) + ["SYSTEM-FACTS.json", "src/app.py"]
                              + list(FX_SKILLS_MD))
        and all("uscha kit: 1.0.1" in body for body in stamped)
        and x1_paths == ["QA-LEDGER.json", "reports/junit/TEST-fake.xml", "reports/ruff.json",   # ADR-073 amendment D: the static report is evidence too
                         "uscha-kit/CHANGELOG-1.0.1.md"]
        and PLACEHOLDER not in cl_after and FILLED in cl_after)
    why["AC-RL-03"] = "rc=(%s,%s) X=%s X+1=%s stamped=%s" % (
        r14.returncode, r5.returncode, x_paths, x1_paths,
        [("uscha kit: 1.0.1" in b) for b in stamped])

    # The amend must be a REAL amend whatever the clock says. A bare `--amend --no-edit` reuses
    # the tree, the message, the author and the author date, and takes the committer date from
    # NOW: run inside the same second that created X it produces a BYTE-IDENTICAL commit object,
    # X's sha does not move, there is nothing for I5 to detect, and the case goes green by
    # no-op. That is how it stayed green on ubuntu and windows -- which happened to cross a
    # second boundary -- and went red on the faster macos/py3.8 cell (1.98.0). Pinning the
    # author date to a fixed instant makes the amended object differ every time, and the sha
    # move is ASSERTED: a fixture that failed to amend now reports ITSELF, never a pass.
    am = fork("uscha-rl-amend-", base)
    x_before = sh(am, "git", "rev-parse", "HEAD").stdout.strip()
    sh(am, "git", "commit", "--amend", "--no-edit", "-q", "--date=2001-02-03T04:05:06+00:00")
    x_after = sh(am, "git", "rev-parse", "HEAD").stdout.strip()
    r_am = rel_run(am, "1.0.1", "--from-step", "5", "--to-step", "5")
    res["AC-RL-04"] = bool(x_before and x_after and x_before != x_after
                           and r_am.returncode == 2 and "REFUSED -- I5" in r_am.stdout)
    why["AC-RL-04"] = "amend %s->%s rc=%s out=%r" % (
        x_before[:8], x_after[:8], r_am.returncode, r_am.stdout[-90:])

    sc = fork("uscha-rl-src-", base)
    write(sc, "src/app.py", "x = 2" + NL)
    r_sc = rel_run(sc, "1.0.1", "--from-step", "5", "--to-step", "5")
    res["AC-RL-05"] = bool(
        r_sc.returncode == 2 and "REFUSED -- I6" in r_sc.stdout and "src/app.py" in r_sc.stdout
        and PLACEHOLDER in read(sc, "uscha-kit/CHANGELOG-1.0.1.md"))
    why["AC-RL-05"] = "rc=%s out=%r" % (r_sc.returncode, r_sc.stdout[-90:])

    # --- AC-RL-06: the ritual runs in a WORKTREE (repo rule 9), where main is checked out in
    # the primary tree. `git checkout main` there fails with "already checked out at ..." -- so
    # the script must never check anything out: it pushes HEAD:main and lets the SERVER enforce
    # the fast-forward, then leaves the local ref alone when a worktree holds it. This is the
    # only case that drives all six steps, so it is also where I7 (SEALED at X+1) is measured.
    sh(pristine, "git", "checkout", "-q", "-f", "main")
    bare = sh(pristine, "git", "remote", "get-url", "origin").stdout.strip()
    wt = tmp("uscha-rl-linked-")
    shutil.rmtree(wt)
    sh(pristine, "git", "worktree", "add", "-q", wt, "wip/1.0.1")
    write(wt, "src/app.py", "x = 1" + NL + "# the feature, released from a worktree" + NL)
    r6 = rel_run(wt, "1.0.1", "--message-file", "msg.txt")
    x1 = sh(wt, "git", "rev-parse", "HEAD").stdout.strip()
    pushed = sh(bare, "git", "rev-parse", "main").stdout.strip()
    local_main = sh(pristine, "git", "rev-parse", "main").stdout.strip()
    res["AC-RL-06"] = bool(
        r6.returncode == 0 and "REFUSED" not in r6.stdout
        and "SEALED" in r6.stdout
        and x1 and x1 == pushed              # the push landed on origin/main
        and local_main != x1                 # the busy local ref was left alone...
        and "merge --ff-only" in r6.stdout)  # ...and handed to the human instead
    why["AC-RL-06"] = "rc=%s X+1=%s origin/main=%s local-main=%s out=%r" % (
        r6.returncode, x1[:8], pushed[:8], local_main[:8], r6.stdout[-160:])

    # --- AC-RL-07 (2.12.1): a local tag that is a DIFFERENT OBJECT than origin's but names the
    # SAME commit -- the human re-created and pushed the tag from another machine -- made
    # `git fetch --tags` fail "would clobber existing tag", and preflight refused I1 on every
    # release after (2.11.0 and 2.12.0 both hit it). Same commit: re-point the local tag to
    # origin's object and say so. A different commit is a real conflict: refuse, naming both.
    tg = fixture()          # its own origin: AC-RL-06 already advanced the shared one
    bare_tg = sh(tg, "git", "remote", "get-url", "origin").stdout.strip()
    # a second commit, on a side branch: wip/1.0.1 still IS main in a fresh fixture
    side = sh(tg, "git", "commit-tree", "-m", "side", "-p", "main", "main^{tree}").stdout.strip()
    other = side
    for name, target in (("v0.9.0", "main"), ("v0.9.1", "main")):
        sh(tg, "git", "tag", "-a", name, target, "-m", "pushed from the other machine")
    sh(tg, "git", "push", "-q", "origin", "v0.9.0", "v0.9.1")
    remote_obj = sh(bare_tg, "git", "rev-parse", "refs/tags/v0.9.0").stdout.strip()
    sh(tg, "git", "tag", "-d", "v0.9.0", "v0.9.1")
    sh(tg, "git", "tag", "-a", "v0.9.0", "main", "-m", "created here, never pushed")
    same = rel_run(tg, "1.0.1", "--to-step", "1")
    local_obj = sh(tg, "git", "rev-parse", "refs/tags/v0.9.0").stdout.strip()
    # the first run's `fetch --tags` brought origin's v0.9.1 in: force a local one elsewhere
    sh(tg, "git", "tag", "-f", "-a", "v0.9.1", other, "-m", "a different commit")
    clash = rel_run(tg, "1.0.1", "--to-step", "1")
    left = sh(tg, "git", "for-each-ref", "refs/uscha-release/").stdout.strip()
    res["AC-RL-07"] = bool(
        same.returncode == 0 and "REFUSED" not in same.stdout and "v0.9.0" in same.stdout
        and local_obj == remote_obj
        and clash.returncode == 2 and "REFUSED -- I1" in clash.stdout and "v0.9.1" in clash.stdout
        and other[:7] in clash.stdout and not left)
    why["AC-RL-07"] = "same rc=%s %r aligned=%s | clash rc=%s %r | temp refs left=%r" % (
        same.returncode, same.stdout[-160:], local_obj == remote_obj, clash.returncode,
        clash.stdout[-200:], left)


try:
    measure()
finally:
    # every uscha-rl-* temp tree goes even if a case raised
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".rl-cases.json", res, merge=True)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
