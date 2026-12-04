#!/usr/bin/env python3
"""Refuse a LITERAL bare `bash` / `sh` launch in the suite's Python blocks and the repo's tools (2.26.0, IM16-04). A best-effort AST check.

On Windows `bash` found through PATH can be System32's WSL launcher, not Git Bash: a probe that runs
`subprocess.run(["bash", ...])` measures a different shell on every machine (2.25.4 paid for it in T222). The
engine and the installer resolve a shell on purpose (`find_git_bash`); a test or a tool that needs one resolves it
the same way and launches the resolved path.

    python tools/check-bare-shell.py            # scan uscha-kit/tests/blocks/*.py and tools/*.py, exit 1 on a hit
    python tools/check-bare-shell.py FILE...    # scan these files instead

A hit is a CALL (`subprocess.run/call/check_call/check_output/Popen`, `os.system/popen/exec*/spawn*`) whose
program is the bare literal `bash` or `sh`: argv[0] of a list or tuple, or the first word of a literal command
string. A string that is never launched (the guard-input fixtures of t209 / t214, command strings handed to a
parser) is not a call and is not looked at. Import aliases (`import subprocess as sp`, `from subprocess import run`, `from subprocess import *`) are followed, and
`bash.exe` / `sh.exe` count in any letter case. Blind spots, named: a program held in a variable or built at run time, `env bash`, a shell reached
through another helper, `asyncio.create_subprocess_exec`, `pty.spawn`, `os.system(command=...)`, a module held in a variable or an attribute chain
(`a.b.run`), and every file outside `uscha-kit/tests/blocks/*.py` and `tools/*.py` (the `tests/*.py` helpers, `install-uscha.py`, the engine): the
check does not claim they are clean. Escape hatch, for a launch that really means "whatever shell is on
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
SHELLS = ("bash", "sh", "bash.exe", "sh.exe")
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


def _imports(tree):
    """(names that mean the subprocess module, names that mean os, bare names that are a subprocess function, bare names that are an os one)."""
    sub_mods, os_mods, sub_fn, os_fn = {"subprocess"}, {"os"}, set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == "subprocess":
                    sub_mods.add(a.asname or a.name)
                elif a.name == "os":
                    os_mods.add(a.asname or a.name)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            for a in node.names:
                if node.module == "subprocess" and (a.name in SUBPROCESS_CALLS or a.name == "*"):
                    sub_fn.update(SUBPROCESS_CALLS if a.name == "*" else [a.asname or a.name])
                elif node.module == "os" and (a.name in OS_CALLS or a.name == "*"):
                    os_fn.update(OS_CALLS if a.name == "*" else [a.asname or a.name])
    return sub_mods, os_mods, sub_fn, os_fn


def _kind(func, imp):
    """'sub', 'os' or None: which launch family a call's function belongs to."""
    sub_mods, os_mods, sub_fn, os_fn = imp
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        if func.value.id in sub_mods and func.attr in SUBPROCESS_CALLS:
            return "sub"
        if func.value.id in os_mods and func.attr in OS_CALLS:
            return "os"
    if isinstance(func, ast.Name):
        if func.id in sub_fn or func.id == "Popen":
            return "sub"
        if func.id in os_fn:
            return "os"
    return None


def scan_source(text, name="<src>"):
    """[(line, message)] for the bare shell launches in `text`; a SyntaxError is a finding of its own, never a pass."""
    try:
        tree = ast.parse(text, name)
    except SyntaxError as exc:
        return [(exc.lineno or 0, "does not parse (%s): not scanned" % exc.msg)]
    lines = text.splitlines()
    imp = _imports(tree)
    out = []
    for node in ast.walk(tree):
        kind = _kind(node.func, imp) if isinstance(node, ast.Call) else None
        if kind is None:
            continue
        first = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "args"), None)
        prog = _program(first) if first is not None else None
        prog = prog.lower() if prog else prog
        if prog not in SHELLS and kind == "os":
            # `os.exec*("bash", ...)` and `os.spawn*(mode, "bash", ...)` carry the program as a plain string
            fname = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
            if fname.startswith(("exec", "spawn")):
                prog = next((s.lower() for s in [_str(a) for a in node.args[:2]] if s and s.lower() in SHELLS), None)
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


def display(path):
    """The path as printed: relative to the repo when that works, else absolute with forward slashes.
    relpath raises ValueError across Windows drives (a temp dir on C: against a repo on D:)."""
    if not os.path.isabs(path):
        return path
    try:
        return os.path.relpath(path, ROOT).replace(os.sep, "/")
    except ValueError:
        return path.replace(os.sep, "/")


def main(argv):
    files = argv or default_files()
    hits = 0
    for path in files:
        with io.open(path, encoding="utf-8") as fh:
            text = fh.read()
        for line, msg in scan_source(text, path):
            hits += 1
            print("%s:%d: %s" % (display(path), line, msg))
    if hits:
        print("check-bare-shell: %d finding(s)" % hits)
        return 1
    print("check-bare-shell: %d file(s), 0 finding(s)" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
