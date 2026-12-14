#!/usr/bin/env python3
"""PreToolUse hook for ADR-058 -- a pull request stays a DRAFT while the uscha gate is red -- and, since 2.23.0
(ADR-069), the guard that keeps the agent from confirming its own exit from the method.

ADR-069: `method-exit --confirm ...` and `method-exit ... --requested-by <anyone but agent>` are HUMAN acts. A shell
command that runs either is blocked here, on its TEXT, before any ledger or engine is looked up (see "The method
exit guard" below). It lives in this hook, not in a third one, because it is the same event, the same tokenizer and
the same fail-closed posture, and a second PreToolUse process would run on every tool call of every session.

What it does
------------
Before the agent opens a ready-for-review pull request, it asks the engine. It blocks:

  - `gh pr create` / `gh pr new` without `--draft` / `-d` (`--draft=<false>` counts as no draft),
  - `gh pr ready` (turning a draft into ready-for-review; `gh pr ready --undo` passes),
  - a forge MCP `create_pull_request` whose `draft` is not true, an `update_pull_request` that
    sets `draft: false`, and an MCP "mark ready for review" call,

The shell command is tokenized as the shell would (quotes, operators, comments, `cd` before the
call, `VAR=x` / `env` / `command` prefixes), so a draft whose body holds `|`, `;` or newlines
passes, and a commit message that merely mentions `gh pr create` is not a PR. The ledger is found
up from the cwd, or in a control folder beside the repo that maps it (`"path": "../backend-api"`),
or at `USCHA_LEDGER`.

when the read-only `qa_ledger.py pr-gate --cwd <cwd>` says a repo mapped to the call's cwd is not
`pr-ready`. A draft always passes, and so does every other tool call: a DRAFT PR is not gated. "Ready for
review" is then the human's own act in the forge, which the forge authenticates.

Security notes (ADR-068): whether the call passes or blocks, the guard also prints the security configuration
that changed on the branch and the exceptions silencing a finding (from `pr-gate`'s `security` object), under
"Security configuration changed on this branch - review before merging:". Never a block by itself; on a pass it
is hook context (Claude Code) and stderr, for the agent to put in the PR description.

The method exit guard (ADR-069)
-------------------------------
A segment that names the engine (`qa_ledger.py`, `uscha`, or a variable standing in for it) and the `method-exit`
verb is blocked when it carries `--confirm` or a `--requested-by` whose value is not exactly `agent` (a variable, a
name, an empty value: all blocked). Flags are matched by prefix too (`--conf`, `--req`) and in the `--flag=value`
form, and a quoted string that holds the verb (`bash -c '...'`) is read again. The engine refuses the same acts in a
known agent shell (CLAUDECODE), a second layer; so a command that runs the engine's `method-exit` is ALSO blocked when
it removes that marker (`env -u`, `env -i`, `env --unset`, `unset`, or an assignment of CLAUDECODE or
CLAUDE_CODE_ENTRYPOINT anywhere in the command) or when a flag is assembled by the shell (a flag token holding `$` or a
backtick, such as `--${X}confirm`, `${X}irm`, `$ARGS`, `$(echo --confirm)`; the check is on any token after the
verb, so a reason that holds a dollar sign is refused too -- write it without one).
A verb the shell builds counts only at the VERB position (2.25.0): the first token after the engine word that is not an
option and not the value of a bare option (`--cwd DIR`) -- `$M`, `${M:-method}-exit`, `$(echo method-exit)`. A `$` or a
backtick in a later argument of another literal verb (`facts --check $(cat list)`, `test-run --repo $REPO`) passes. The
human-only verbs are the one constant `HUMAN_ONLY_VERBS`; a verb added there gets every rule above.

Both layers are text, not a sandbox. What remains, named: a COPIED engine (a file that is not named qa_ledger or uscha
and does not look like the engine to this reader), `python -c` / `node -e` that execs the engine, `xargs` or `find
-exec` building the command line, a script file that holds the call, an alias or function, and a human's own terminal
(which is the point). A copied engine, an exec or a script leaves the trace the exit always leaves in the ledger; a
HAND EDIT of the ledger does not (see REFERENCE: the integrity checksum is not a secret).

What it CANNOT do -- read this before trusting it
-------------------------------------------------
It reads the tool call as TEXT. A `gh api` call, a script that opens the PR, a command word held in
a variable (`$G pr create`), a forge whose MCP tools carry other names (GitLab merge requests), or
a PR opened in a browser get through. It exists only where a blocking pre-tool hook exists (Claude Code); every
other target reports `pr_guard: advisory`. The measured control is still `phase --require
pr-ready`; this hook only makes the field failure (an agent opening a ready PR while the ledger
read `qa`) take a deliberate act instead of an accident.

Posture
-------
GLOBAL and FAIL-CLOSED where it matters. No `QA-LEDGER.json` up the cwd -> allow (this is not a
uscha project). A ledger found but the engine missing or failing, or an unparseable payload ->
block, naming the cause: a guard that opens when it is confused is not a guard.
"""
import json
import os
import re
import shlex
import subprocess
import sys

TAG = "BLOCKED by ADR-058 (uscha PR gate)"
SHELL_TOOLS = {"bash", "powershell"}
# words that run the next word as the command
WRAPPERS = {"command", "env", "sudo", "exec", "time", "nohup", "builtin", "nice"}
# `gh pr create` flags that take a value: their value is never read as `--draft`
VALUE_FLAGS = {"-t", "--title", "-b", "--body", "-F", "--body-file", "-B", "--base", "-H",
               "--head", "-a", "--assignee", "-l", "--label", "-m", "--milestone", "-p",
               "--project", "-r", "--reviewer", "-T", "--template", "--recover", "-R", "--repo",
               "--hostname"}
TRUE_WORDS = {"1", "t", "true"}           # gh parses booleans like Go's strconv.ParseBool
CREATE = {"create", "new"}                # `gh pr new` is gh's built-in alias of create
MCP_CREATE = {"create_pull_request"}
MCP_UPDATE = {"update_pull_request"}
MCP_READY = {"mark_pull_request_ready_for_review", "mark_pr_ready_for_review",
             "ready_for_review", "mark_ready_for_review"}


def engine_path():
    env = os.environ.get("USCHA_QA_LEDGER")
    if env:
        return env
    here = os.path.dirname(os.path.realpath(__file__))
    root = os.path.dirname(here)
    # installed: ~/.claude/hooks/ beside ~/.claude/skills/; Codex plugin staged up to 2.30.0: <root>/hooks beside
    # <root>/skills; Claude plugin from the marketplace (source ./uscha-kit): <root>/hooks beside
    # <root>/.claude/skills -- the committed skills/ mirror was removed in 2.21.0
    candidates = [os.path.join(root, sub, "uscha-devloop", "qa_ledger.py")
                  for sub in ("skills", os.path.join(".claude", "skills"))]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return candidates[0]


def _norm(p):
    return os.path.normcase(os.path.realpath(p))


def _within(child, parent):
    c, pa = _norm(child), _norm(parent)
    return c == pa or c.startswith(pa.rstrip(os.sep) + os.sep)


def _maps(ledger_path, cwd):
    try:
        with open(ledger_path, encoding="utf-8") as fh:
            repos = (json.load(fh).get("config") or {}).get("repos") or []
    except (OSError, ValueError, AttributeError):
        return False
    base = os.path.dirname(ledger_path)
    return any(isinstance(r, dict) and _within(cwd, os.path.join(base, r.get("path") or "."))
               for r in repos)


def find_ledger(start):
    """A copy of the engine's `_find_ledger_up` (qa_ledger.py): USCHA_LEDGER; else an ancestor's
    QA-LEDGER.json; else one in an immediate child folder of an ancestor whose config maps the
    cwd (the kit's default layout: a control folder beside `../backend-api`)."""
    env = os.environ.get("USCHA_LEDGER")
    if env:
        return env if os.path.isfile(env) else None
    d = os.path.realpath(start)
    while True:
        if os.path.isfile(os.path.join(d, "QA-LEDGER.json")):
            return os.path.join(d, "QA-LEDGER.json")
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    d = os.path.realpath(start)
    while True:
        parent = os.path.dirname(d)
        if parent == d:
            return None
        try:
            kids = sorted(os.listdir(parent))
        except OSError:
            kids = []
        for k in kids:
            cand = os.path.join(parent, k, "QA-LEDGER.json")
            if os.path.isfile(cand) and _maps(cand, start):
                return cand
        d = parent


def _tokens(command):
    text = (command or "").replace("\\\n", " ").replace("\r", "")
    # an unquoted newline separates commands; inside quotes the swap is harmless (same token)
    text = text.replace("\n", " ; ")
    lex = shlex.shlex(text, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    return list(lex)


def _segments(tokens):
    seg = []
    for t in tokens:
        if t and all(ch in "();<>|&" for ch in t):
            if seg:
                yield seg
            seg = []
        else:
            seg.append(t)
    if seg:
        yield seg


def _command_word(seg):
    i = 0
    while i < len(seg):
        t = seg[i]
        if "=" in t and not t.startswith("-") and t.split("=", 1)[0].replace("_", "a").isalnum():
            i += 1                                # VAR=value prefix
        elif t in WRAPPERS:
            i += 1
            while i < len(seg) and seg[i].startswith("-"):
                i += 1                            # the wrapper's own flags
        else:
            return i
    return None


def _gh_request(args):
    """'create' / 'ready' when these gh args ask for a ready-for-review PR, else None."""
    pos, draft, undo, i = [], False, False, 0
    while i < len(args):
        t = args[i]
        if t in VALUE_FLAGS:
            i += 2
            continue
        if t in ("--draft", "-d"):
            draft = True
        elif t.startswith("--draft="):
            draft = t.split("=", 1)[1].lower() in TRUE_WORDS
        elif t == "--undo" or (t.startswith("--undo=") and t.split("=", 1)[1].lower() in TRUE_WORDS):
            undo = True
        elif not t.startswith("-"):
            pos.append(t)
        i += 1
    if len(pos) < 2 or pos[0] != "pr":
        return None
    if pos[1] in CREATE and not draft:
        return "gh pr %s without --draft" % pos[1]
    if pos[1] == "ready" and not undo:
        return "gh pr ready"
    return None


def bash_intent(command, cwd):
    """(the ready-for-review request a shell command makes, or None; the cwd it runs in)."""
    try:
        tokens = _tokens(command)
    except ValueError:
        # unbalanced quoting: fall back to the conservative text reading
        low = (command or "").lower()
        if re.search(r"\bgh\b.*\bpr\s+(create|new|ready)\b", low) and "--draft" not in low:
            return "an unparseable gh pr command", cwd
        return None, cwd
    for seg in _segments(tokens):
        i = _command_word(seg)
        if i is None:
            continue
        word = os.path.basename(seg[i]).lower()
        if word == "cd" and i + 1 < len(seg):
            target = os.path.expanduser(seg[i + 1])
            cwd = target if os.path.isabs(target) else os.path.join(cwd, target)
            continue
        if word in ("gh", "gh.exe"):
            req = _gh_request(seg[i + 1:])
            if req:
                return req, cwd
    return None, cwd


def _truthy(v):
    return v is True or v == 1 or (isinstance(v, str) and v.strip().lower() in TRUE_WORDS)


def _falsy(v):
    return v is False or (v == 0 and v is not False) or (
        isinstance(v, str) and v.strip().lower() in {"0", "f", "false"})


def mcp_intent(name, tool_input):
    low = (name or "").lower()
    if not low.startswith("mcp__"):
        return None
    op = low.rsplit("__", 1)[-1].replace("-", "_")
    if op in MCP_CREATE:
        return None if _truthy(tool_input.get("draft")) else name + " without draft: true"
    if op in MCP_UPDATE:
        return name + " with draft: false" if _falsy(tool_input.get("draft")) else None
    if op in MCP_READY:
        return name
    return None


def block(msg):
    print("%s: %s" % (TAG, msg), file=sys.stderr)
    return 2


METHOD_TAG = "BLOCKED by ADR-069 (uscha method guard)"
ENGINE_WORDS = {"uscha", "uscha.cmd", "uscha.exe", "uscha.js"}
CONFIRM_FLAG, REQUESTED_FLAG = "--confirm", "--requested-by"
# The engine verbs that are HUMAN acts: ONE list. Every verb named here gets the same rules (`--confirm`, a
# `--requested-by` other than `agent`, a flag the shell assembles, a removed agent marker). A new human-only verb
# is added HERE and nowhere else. `floor-exception` is ADR-070's per-tool quality-floor exception (2.25.0).
HUMAN_ONLY_VERBS = ("method-exit", "floor-exception")


def _engine_like(token):
    base = os.path.basename(token).lower()
    return "qa_ledger" in base or base in ENGINE_WORDS or token.startswith("$") or "$(" in token or "`" in token


def _flag_is(token, full, minimum):
    name = token.split("=", 1)[0]
    return name.startswith("--") and len(name) >= minimum and full.startswith(name)


AGENT_MARKERS = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")
_MARKER_ASSIGN = re.compile(r"^(%s)=" % "|".join(AGENT_MARKERS))


def _built(t):
    return "$" in t or "`" in t


def _engine_idx(seg):
    """Index of the engine word (qa_ledger..., uscha...) in a segment, or None. A `$VAR` standing in for the engine is
    not found here (the literal verb path handles it through `_engine_like`)."""
    for i, t in enumerate(seg):
        base = os.path.basename(t).lower()
        if ("qa_ledger" in base or base in ENGINE_WORDS) and not t.startswith("$"):
            return i
    return None


def _human_verb_idx(seg):
    """Index of the first human-only verb (HUMAN_ONLY_VERBS) in a segment, or None."""
    for i, t in enumerate(seg):
        if t in HUMAN_ONLY_VERBS:
            return i
    return None


# The engine's options that take a VALUE. After one of them the next token is its value, never the verb; after any other
# option (`--json`, `--check`) the next literal token is the verb (or a later argument), so a bare flag cannot hide it.
ENGINE_VALUE_OPTIONS = ("--ledger", "--cwd", "--repo", "--config")


def _built_verb(seg):
    """A segment that runs the engine with no literal human-only verb whose VERB POSITION the shell builds: the verb
    may be `$M`, `${M:-method}-exit`, `$(echo method-exit)`. Counted as method-exit intent. The verb position is the
    first token after the engine word that is not an option and not the value of a value-taking option (`--cwd DIR`):
    a built token there is the verb (or may be). A bare flag (`--json`) does not hide the verb that follows it, and a
    `$` in a LATER argument of a literal verb (`facts --check $(cat list)`, `test-run --repo $REPO`) is an ordinary
    argument and passes."""
    i = _engine_idx(seg)
    if i is None or _human_verb_idx(seg) is not None:
        return False
    takes_value = False
    for t in seg[i + 1:]:
        if takes_value:
            takes_value = False                 # the value of `--cwd`, built or not: not the verb
            continue
        if _built(t):
            return True
        if t.startswith("-"):
            takes_value = "=" not in t and t in ENGINE_VALUE_OPTIONS
            continue
        return False                            # a literal verb: the arguments after it are not read as the verb
    return False


def _method_exit_seg(seg):
    i = _human_verb_idx(seg)
    if i is not None and any(_engine_like(t) for t in seg[:i]):
        return True
    return _built_verb(seg)


def _env_tamper(tokens):
    """How a command removes the agent marker the engine reads, or None: `unset`, `env -u` / `-i` / `--unset` /
    `--ignore-environment`, or an assignment of the marker variables (an empty value included)."""
    for i, t in enumerate(tokens):
        if t == "unset":
            return "unset"
        if _MARKER_ASSIGN.match(t):
            return "an assignment of " + t.split("=", 1)[0]
        low = t.lower().replace("\\", "/")
        if re.match(r"^\$env:(claudecode|claude_code_entrypoint)\b", low) or re.match(
                r"^env:/?(claudecode|claude_code_entrypoint)$", low):
            return "PowerShell " + t
        if os.path.basename(t).lower() in ("env", "env.exe"):
            skip = False
            for f in tokens[i + 1:]:
                if skip:                          # the argument of -C / --chdir / -S
                    skip = False
                    continue
                if "=" in f and not f.startswith("-"):
                    continue
                if not f.startswith("-"):
                    break
                if f in ("-C", "--chdir", "-S", "--split-string"):
                    skip = True
                    continue
                if f.startswith("--unset") or f.startswith("--ignore-environment") or (
                        not f.startswith("--") and any(c in f[1:] for c in "ui")):
                    return "env " + f
    return None


def _assembled(args):
    """Anything the shell builds at run time after the verb: a token holding a dollar sign or a backtick (`--${X}confirm`,
    `${X}irm`, `$ARGS`, what shlex leaves of `$(echo --confirm)`). Unquoted, such a token can word-split into flags, and
    a quoted one cannot be told from it once the quotes are read, so all are refused: the agent writes its reason
    without them."""
    for t in args:
        if "`" in t or "$" in t:
            return t
    return None


def _method_exit_args(seg):
    """The human-act request inside one command segment, or None."""
    if not _method_exit_seg(seg):
        return None
    vi = _human_verb_idx(seg)
    if vi is not None and any(_engine_like(t) for t in seg[:vi]):
        verb = seg[vi]
        args = seg[vi + 1:]
        built = _assembled(args)
        if built:
            return "%s with a flag the shell assembles (%r)" % (verb, built)
    else:                                   # the verb itself is built: whatever follows, the verb is not read
        args = seg[_engine_idx(seg) + 1:]
        many = [t for t in args if _built(t)]
        return "an engine command whose verb the shell assembles (%r)" % (many[0] if many else "?")
    verb = seg[vi] if vi is not None else "method-exit"
    for i, t in enumerate(args):
        if _flag_is(t, CONFIRM_FLAG, 3):
            return "%s --confirm" % verb
        if _flag_is(t, REQUESTED_FLAG, 5):
            value = t.split("=", 1)[1] if "=" in t else (args[i + 1] if i + 1 < len(args) else "")
            if value.strip().lower() != "agent":
                return "%s with --requested-by %r" % (verb, value)
    return None


def _holds_verb(text):
    return any(v in text for v in HUMAN_ONLY_VERBS)


def method_exit_intent(command, depth=0):
    """What a shell command asks of ADR-069's human acts (`method-exit --confirm`, or a `--requested-by` that is not
    `agent`), or None. Strings that hold the verb are tokenized again (`bash -c '...'`), three levels deep."""
    try:
        tokens = _tokens(command)
    except ValueError:
        low = (command or "").lower()
        if any(v in low for v in HUMAN_ONLY_VERBS) and ("--conf" in low or re.search(r"--req\w*[ =]+(?!agent\b)", low)):
            return "an unparseable method-exit command"
        return None
    segs = list(_segments(tokens))
    nested = any(" " in t and _holds_verb(t) and ("qa_ledger" in t or "uscha" in t) for t in tokens)
    if nested or any(_method_exit_seg(sg) for sg in segs):
        how = _env_tamper(tokens)
        if how:
            return "a human-only verb with the agent marker removed (%s)" % how
    for seg in segs:
        hit = _method_exit_args(seg)
        if hit:
            return hit
        if depth < 3:
            for t in seg:
                if " " in t and _holds_verb(t):
                    hit = method_exit_intent(t, depth + 1)
                    if hit:
                        return hit
    return None


def method_notes(mg):
    """ADR-069's lines for a human reviewer (OFF-METHOD, a lowered mode, ignored blocks), from `pr-gate`'s
    `method_guard` object. Never a block by itself. ASCII only."""
    if not isinstance(mg, dict):
        return []
    return ["method guard (ADR-069): " + str(ln) for ln in mg.get("lines") or [] if isinstance(ln, str)]


SEC_LIST_MAX = 25


def security_notes(sec):
    """The two lists a human reviewer reads before a PR is merged (ADR-068): the security configuration that changed
    on the branch, and every exception silencing a finding now. Neither blocks. ASCII only: a hook's stderr is not
    always UTF-8."""
    if not isinstance(sec, dict):
        return []
    lines = []
    changed = [c for c in sec.get("changed_on_branch") or [] if isinstance(c, dict)]
    if changed or sec.get("base_unknown"):
        lines.append("Security configuration changed on this branch - review before merging:")
        for c in changed[:SEC_LIST_MAX]:
            where = "%s: " % c["repo"] if c.get("repo") else ""
            lines.append("  - %s%s (%s)" % (where, c.get("path"), c.get("change")))
        if len(changed) > SEC_LIST_MAX:
            lines.append("  - ... and %d more (pr-gate JSON: security.changed_on_branch)" % (len(changed) - SEC_LIST_MAX))
        if sec.get("base_unknown"):
            lines.append("  - base unknown: no base branch resolves, so only uncommitted changes are listed")
    held = [d for d in sec.get("excepted_detail") or [] if isinstance(d, dict)]
    if held:
        lines.append("Exceptions silencing a finding now (the file cannot prove who wrote an entry; read each):")
        for d in held[:SEC_LIST_MAX]:
            lines.append("  - %s silences %s at %s: %s (accepted by %s, expires %s, origin %s)" % (
                str(d.get("fingerprint"))[:12], d.get("rule"), d.get("path"), d.get("reason"),
                d.get("accepted_by"), d.get("expires"), d.get("origin")))
        if len(held) > SEC_LIST_MAX:
            lines.append("  - ... and %d more (pr-gate JSON: security.excepted_detail)" % (len(held) - SEC_LIST_MAX))
    return lines


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return block("the hook could not read its input, so it cannot prove this call is not a "
                     "ready-for-review PR (fail-closed).")
    if not isinstance(payload, dict):
        return block("unexpected hook payload shape (fail-closed).")
    name = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    cwd = payload.get("cwd") or os.getcwd()
    if name.lower() in SHELL_TOOLS:
        human_act = method_exit_intent(tool_input.get("command"))
        if human_act:
            print("%s: %s is a HUMAN act -- the agent may only request an exit or an exception (`method-exit --reason "
                  "\"...\" --requested-by agent`, `floor-exception --repo R --tool T --reason \"...\" --requested-by "
                  "agent`), which suspends nothing until a human confirms it in their own terminal (`<verb> --confirm "
                  "<ID> --by <NAME>`)." % (METHOD_TAG, human_act), file=sys.stderr)
            return 2
        intent, cwd = bash_intent(tool_input.get("command"), cwd)
    else:
        intent = mcp_intent(name, tool_input)
    if not intent:
        return 0
    if find_ledger(cwd) is None:
        return 0                               # not a uscha project: the hook is global
    eng = engine_path()
    if not os.path.isfile(eng):
        return block("%s, and the uscha engine was not found at %s -- the gate cannot be read, "
                     "so the PR is not opened ready-for-review (fail-closed)." % (intent, eng))
    try:
        r = subprocess.run([sys.executable, eng, "pr-gate", "--cwd", cwd], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return block("%s, and `pr-gate` could not run: %s (fail-closed)." % (intent, exc))
    try:
        verdict = json.loads(r.stdout)
    except ValueError:
        return block("%s, and `pr-gate` exited %s without a verdict: %s (fail-closed)."
                     % (intent, r.returncode, (r.stderr or r.stdout).strip()[-300:]))
    notes = security_notes(verdict.get("security")) + method_notes(verdict.get("method_guard"))
    if verdict.get("ok") is True and r.returncode == 0:
        if notes:
            # not a block: the lists reach the agent as context (and the terminal), and belong in the PR description
            text = ("uscha security gate (ADR-068): put the lines below in the PR description so the human reviewer "
                    "sees them.\n" + "\n".join(notes))
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}))
            print(text, file=sys.stderr)
        return 0
    red = [x for x in verdict.get("repos") or [] if not x.get("ready")]
    lines = []
    for x in red:
        lines.append("%s is not pr-ready (phase %s)" % (x.get("repo"), x.get("phase")))
        lines.extend("    - " + str(m) for m in (x.get("missing") or [])[:4])
    sec = verdict.get("security")
    if isinstance(sec, dict) and sec.get("pr_blocks"):      # ADR-068: a secret blocks in every mode
        lines.append("the security gate blocks the PR (%s)" % sec.get("state"))
        lines.extend("    - " + str(m) for m in (sec.get("reasons") or [])[:4])
    if not lines and verdict.get("reason"):
        lines.append(str(verdict["reason"]))           # a ledger with no repo: the gate says why it has no verdict
    if not lines:
        lines.append("the gate is not pr-ready (pr-gate exit %s)" % r.returncode)
    lines.extend(notes)
    return block("%s while the gate is red:\n  %s\nOpen it as a DRAFT (`gh pr create --draft`, or "
                 "draft: true) with the missing facts in its body, and record it with "
                 "`qa_ledger.py pr-opened-not-ready --repo <REPO> --requested-by <NAME> --note "
                 "\"...\"` -- or run the QA loop first. 'Ready for review' is the human's act in "
                 "the forge." % (intent, "\n  ".join(lines)))


if __name__ == "__main__":
    raise SystemExit(main())
