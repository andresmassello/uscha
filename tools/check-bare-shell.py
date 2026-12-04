#!/usr/bin/env python3
"""Refuse a launch of a bare `bash` or `sh` from the suite's Python or the repo's tools (2.26.0, IM16-04).

On Windows `bash` found through PATH can be System32's WSL launcher, not Git Bash: a probe that runs
`subprocess.run(["bash", ...])` measures a different shell on every machine (2.25.4 paid for it in T222). The
engine and the installer resolve a shell on purpose (`find_git_bash`); a test or a tool that needs one resolves it
the same way and launches the resolved path.

    python tools/check-bare-shell.py            # scan uscha-kit/tests/blocks/*.py and tools/*.py, exit 1 on a hit
    python tools/check-bare-shell.py FILE...    # scan these files instead

A hit is a CALL (`subprocess.run/call/check_call/check_output/Popen`, `os.system/popen/exec*/spawn*`) whose
program is the bare literal `bash` or `sh`: argv[0] of a list or tuple, or the first word of a literal command
string. A string that is never launched (the guard-input fixtures of t209 / t214, command strings handed to a
parser) is not a call and is not looked at. Escape hatch, for a launch that really means "whatever shell is on
PATH": a comment `# bare-shell: ok -- <why>` on a line the call spans or on the line just above it.
"""
import ast
import glob
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(HERE)
SHELLS = ("bash", "sh")
SUBPROCESS_CALLS = ("run", "call", "check_call", "check_output", "Popen", "getoutput", "getstatusoutput")
OS_CALLS = ("system", "popen", "execl", "execle", "execlp", "execlpe", "execv", "execve", "execvp", "execvpe",
            "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve", "spawnvp", "spawnvpe")
HATCH = re.compile(r"#\s*bare-shell:\s*ok\s*--\s*\S")


def _str(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _program(node):
    """The literal program a launch's first argument names, or None (a variable, a computed list: not a bare literal)."""
    if isinstance(node, (ast.List, ast.Tuple)):
        return _str(node.elts[0]) if node.elts else None
    text = _str(node)
    return text.split()[0] if text and text.split() else None


def _is_launch(func):
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        if func.value.id == "subprocess":
            return func.attr in SUBPROCESS_CALLS
        if func.value.id == "os":
            return func.attr in OS_CALLS
    return isinstance(func, ast.Name) and func.id == "Popen"


def scan_source(text, name="<src>"):
    """[(line, message)] for the bare shell launches in `text`; a SyntaxError is a finding of its own, never a pass."""
    try:
        tree = ast.parse(text, name)
    except SyntaxError as exc:
        return [(exc.lineno or 0, "does not parse (%s): not scanned" % exc.msg)]
    lines = text.splitlines()
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not _is_launch(node.func):
            continue
        first = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "args"), None)
        prog = _program(first) if first is not None else None
        if prog not in SHELLS:
            # `os.exec*("bash", ...)` and `os.spawn*(mode, "bash", ...)` carry the program as a plain string
            if isinstance(node.func, ast.Attribute) and node.func.value.id == "os" and node.func.attr.startswith(("exec", "spawn")):
                strs = [_str(a) for a in node.args[:2]]
                prog = next((s for s in strs if s in SHELLS), None)
            if prog not in SHELLS:
                continue
        lo, hi = node.lineno, getattr(node, "end_lineno", node.lineno) or node.lineno
        window = lines[max(lo - 2, 0):hi]
        if any(HATCH.search(w) for w in window):
            continue
        out.append((lo, 'bare "%s" launched through PATH (on Windows that can be WSL, not Git Bash): resolve the shell like '
                        "install-uscha.py find_git_bash, or mark the call `# bare-shell: ok -- <why>`" % prog))
    return sorted(out)


def default_files():
    return sorted(glob.glob(os.path.join(ROOT, "uscha-kit", "tests", "blocks", "*.py"))
                  + glob.glob(os.path.join(ROOT, "tools", "*.py")))


def main(argv):
    files = argv or default_files()
    hits = 0
    for path in files:
        with io.open(path, encoding="utf-8") as fh:
            text = fh.read()
        for line, msg in scan_source(text, path):
            hits += 1
            print("%s:%d: %s" % (os.path.relpath(path, ROOT).replace(os.sep, "/") if os.path.isabs(path) else path, line, msg))
    if hits:
        print("check-bare-shell: %d finding(s)" % hits)
        return 1
    print("check-bare-shell: %d file(s), 0 finding(s)" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
