#!/usr/bin/env python3
"""PreToolUse hook for INV-GOLDEN-01 -- a BEST-EFFORT guard, not a sandbox.

(In this docstring "SFX" is the golden suffix: a dot immediately followed by the word
approved. The module builds it at runtime from its pieces.)

What it does
------------
Stops the obvious ways an agent writes, renames or deletes an approved golden
fixture, so the human stays the only author of field truth. Reads are allowed on
purpose: golden-diff has to read the file it compares against.

It decides on the FILE PATH a call names, never on the text a call carries. Code that
merely MENTIONS the suffix -- a Java enum constant, a TypeScript `Status` member, an
Agent prompt, a commit message -- is not a golden and is not touched.

Rules, per tool
---------------
* Write, Edit, MultiEdit, NotebookEdit: only the path argument (`file_path`, or
  `notebook_path` for NotebookEdit, with `path` as a fallback) is inspected. It is a
  golden when its BASENAME is `<name>SFX` or `<name>SFX.<ext>[.<ext>...]` (the kit's
  shape: `case-01SFX.json`). Case-insensitive, because Windows and macOS filesystems are.
  `content`, `old_string` and `new_string` are never read.
* Bash / shell: a command is blocked when (a) it contains a golden PATH TOKEN and (b)
  it plausibly writes (`_bash_writes`, default-deny, unchanged). The command is split
  into tokens on whitespace, quotes, backticks, `<`, `>`, `|`, `;`, `&`, `=`, `,` and
  parentheses; a token is a golden path when its last component (after `/` or a
  backslash) ends in SFX optionally followed by dot-extensions: `xSFX`, `xSFX.json`,
  `dir/xSFX`, `*SFX`, quoted paths and globs all match. A token such as
  `PaymentState.APPROVED;` or `Status.APPROVED)` is not a path: the trailing
  punctuation splits off, and a bare `Status.APPROVED` reads as an identifier.
  CASE in Bash: lowercase and mixed-case spellings match (a path may be spelled any
  way on a case-insensitive filesystem), but the exact ALL-UPPERCASE spelling is
  treated as an enum constant UNLESS the token carries a path separator. Why: enum
  constants are uppercase by convention and `echo PaymentState.APPROVED > Foo.java`
  must pass; a real golden is lowercase. Cost, stated: `cp a.received.json a.APPROVED.json`
  (no directory) is NOT caught in Bash -- the path-argument tools stay fully
  case-insensitive, and this guard is best-effort.
* Read-only tools (Read, Grep, Glob, ...) and the Agent/Task tools: allowed. Agent and
  Task carry a free-text prompt and write nothing themselves; the subagent's own tool
  calls pass through this hook.
* Any other tool (an MCP server, an unknown name): fail-safe on PATH-LIKE arguments
  only -- keys named `path`, `file_path`, `notebook_path`, `filename`, `file`,
  `destination`, `source`, `target`, `dest`, `dst`, or ending in `path` / `_file`,
  including lists and nested objects under such a key. Free-text keys are not read.

What it CANNOT do -- read this before trusting it
-------------------------------------------------
It inspects the tool call, not the filesystem. It cannot know a command's real effects,
so any indirect write gets through: a Python or Node one-liner that assembles the
filename from pieces, a script whose contents it never sees, a symlink pointing at the
golden, a process spawned by another process, an uppercase `x.APPROVED` without a
directory in Bash, or a path held only in an environment variable. Treat this as a
guardrail against accident and casual shortcut -- NOT as a security boundary against an
adversarial agent. The measured control is `golden-diff`, which compares bytes; this hook
only lowers the odds of ever needing it.

It also only exists where a blocking pre-tool hook exists. `install-uscha.py`
registers it for the Claude target only; every Agent-Skills target
(codex/pi/cursor/copilot/gemini/cline) reports `golden_guard: advisory`, which is
the doctor telling the truth rather than implying a guard it cannot see.

Posture
-------
FAIL-CLOSED. An unparseable payload blocks instead of allowing: a guard that
opens when it is confused is not a guard.
"""
import json
import re
import sys

SUFFIX = chr(46) + "approved"

# `<name>SFX` or `<name>SFX.ext[.ext...]` at the end of ONE path component.
_COMPONENT = re.compile(re.escape(SUFFIX) + r"(?:[.][\w*?\-]+)*$", re.IGNORECASE)
_EXACT_UPPER = SUFFIX.upper()

BLOCK_MSG = (
    "BLOCKED by INV-GOLDEN-01: the agent may not create, edit, rename or delete an "
    "approved golden. The approved file is field truth -- a HUMAN signs it. Emit a "
    ".received instead and stop for human approval."
)

# Tools that cannot write. Reading a golden is legitimate (golden-diff does it).
READ_ONLY_TOOLS = {"read", "grep", "glob", "notebookread", "websearch", "webfetch",
                   "ls", "listdirectory"}
# Tools that carry free text and write nothing themselves (a subagent's own calls are hooked).
NON_WRITING_TOOLS = {"agent", "task"}
# Tools whose only file argument is a path.
PATH_TOOLS = {"write", "edit", "multiedit", "notebookedit"}
PATH_TOOL_KEYS = ("file_path", "notebook_path", "path")

# Shell words that read without modifying. Anything NOT here is treated as a write.
READ_ONLY_SHELL = {
    "cat", "less", "more", "head", "tail", "grep", "egrep", "fgrep", "rg", "ag",
    "diff", "cmp", "wc", "md5sum", "sha1sum", "sha256sum", "shasum", "file", "stat",
    "od", "xxd", "hexdump", "strings", "awk", "cut", "sort", "uniq", "tr", "column",
    "echo", "printf", "test", "true", "false", "ls", "find", "basename", "dirname",
    "git", "python", "python3", "py", "node", "bash", "sh", "env", "which", "type",
}
# ... except these, which are how a "reader" still writes.
WRITE_FLAGS = {"-i", "--in-place", "-o", "--output", "-w", "--write"}

_PATH_KEY_NAMES = {"path", "file_path", "notebook_path", "filename", "file", "destination",
                   "source", "target", "dest", "dst", "paths", "files", "filepath"}
_TOKEN_SPLIT = re.compile(r"""[\s"'`<>|;&=,()]+""")


def _is_path_key(key):
    k = str(key).lower()
    return k in _PATH_KEY_NAMES or k.endswith("path") or k.endswith("_file")


def _is_golden_path(value):
    """A path ARGUMENT: the basename ends in the suffix (+ extensions), any case."""
    base = re.split(r"[\\/]", str(value).strip())[-1]
    return bool(_COMPONENT.search(base))


def _touches_golden(command):
    """A Bash command names a golden as a PATH TOKEN (see the module docstring)."""
    for token in _TOKEN_SPLIT.split(str(command)):
        if not token:
            continue
        parts = re.split(r"[\\/]", token)
        m = _COMPONENT.search(parts[-1])
        if not m:
            continue
        if m.group(0)[:len(SUFFIX)] == _EXACT_UPPER and len(parts) == 1:
            continue          # a bare uppercase constant, not a path
        return True
    return False


def _bash_writes(command):
    """True when a shell command plausibly WRITES a golden. Default-deny: anything
    this cannot prove is read-only counts as a write."""
    low = command.lower()
    # any redirection at all in a command naming a golden -- a reader piped into a
    # redirect still writes one.
    if ">" in low:
        return True
    if any(w in WRITE_FLAGS for w in low.split()):
        return True
    # EVERY segment of the pipeline must start with a known reader. Splitting on the
    # separators FIRST matters: an earlier version blanked them before looking, so it only
    # ever saw the first verb and `echo x | tee y` read as a plain `echo`.
    segments = re.split(r"\|\||&&|[|;&]", low)
    verbs = []
    for seg in segments:
        words = seg.split()
        if words:
            verbs.append(words[0].split("/")[-1].split("\\")[-1])
    if not verbs:
        return True
    return not all(v in READ_ONLY_SHELL for v in verbs)


def _walk_path_like(value, pathlike):
    if isinstance(value, str):
        return pathlike and _is_golden_path(value)
    if isinstance(value, dict):
        return any(_walk_path_like(v, _is_path_key(k)) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return any(_walk_path_like(v, pathlike) for v in value)
    return False


def decide(payload):
    """Return True to BLOCK."""
    tool = str(payload.get("tool_name", "")).strip().lower()
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    if tool == "bash" or tool == "shell":
        command = str(tool_input.get("command", ""))
        return _touches_golden(command) and _bash_writes(command)
    if tool in READ_ONLY_TOOLS or tool in NON_WRITING_TOOLS:
        return False
    if tool in PATH_TOOLS:
        return any(_walk_path_like(tool_input.get(k), True) for k in PATH_TOOL_KEYS)
    # Any other tool: fail-safe on PATH-LIKE arguments only, so an unknown write-capable
    # tool cannot slip through just because it is unknown, and free text is never read.
    return _walk_path_like(tool_input, False)


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        # FAIL-CLOSED: previously this returned 0 (allow), so a malformed payload
        # silently disabled the guard.
        print("BLOCKED by INV-GOLDEN-01: the hook could not read its input, so it "
              "cannot prove this call is safe (fail-closed).", file=sys.stderr)
        return 2
    if not isinstance(payload, dict):
        print("BLOCKED by INV-GOLDEN-01: unexpected hook payload shape (fail-closed).",
              file=sys.stderr)
        return 2
    if decide(payload):
        print(BLOCK_MSG, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
