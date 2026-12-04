#!/usr/bin/env python3
"""The suite's ONE per-run temp root (2.25.0, AC-TM-01..03). Test-only, like _harness.py.

Field report: a Windows logon got slower every day because %TEMP% held ~49,000 top-level directories, almost all
left behind by the smoke suite (`uscha-ff-*`, `uscha-mg-c-*`, `pf4-*`, bash `tmp.XXXXXXXXXX`...). Every block made its
own temp dirs with tempfile / mktemp and the suite never swept them. Now the suite makes ONE root,

    <system temp>/uscha-suite/<run-id>/            run-id = r<epoch seconds>-<pid>

exports it as USCHA_SUITE_TMP and as TMPDIR / TEMP / TMP, so every `tempfile` call and every `mktemp` in every block,
unit, helper and child process lands INSIDE it, and removes the whole root on EXIT, INT and TERM.

    _suite_tmp.py start       sweep stale run roots, create this run's root, print it (one line)
    _suite_tmp.py stop ROOT   remove the root, tolerant of read-only and briefly locked files; exit 0 always
    _suite_tmp.py snapshot    print, as JSON, the top-level entries of the system temp a leak would show up in

The sweep lists ONE directory (`<temp>/uscha-suite`), never walks the temp directory, and only ever touches children
whose name is exactly a run id of an age past STALE_HOURS: a foreign directory, a file or a fresh root is never removed.
"""
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time

STALE_HOURS = 24
BASE_NAME = "uscha-suite"
RUN_ID = re.compile(r"^r(\d{9,11})-(\d+)(?:-[A-Za-z0-9_]+)?$")     # r<epoch>-<pid>[-<random>]
# the prefixes the suite's creators used before the root existed: what a leak outside the root looks like
LEAK_PREFIXES = ("uscha-", "pf4-", "tmp.")


def base_dir():
    return os.path.join(os.path.realpath(tempfile.gettempdir()), BASE_NAME)


def _force(func, path, exc_info):
    """rmtree onerror: a read-only file (a git object, a report) is made writable and retried once. The usual POSIX cause
    of a failed unlink is the PARENT directory's mode, so that is made writable too; a symlink is never chmod-ed through."""
    try:
        parent = os.path.dirname(path)
        if parent and not os.path.islink(parent):
            os.chmod(parent, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        if not os.path.islink(path):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        func(path)
    except OSError:
        pass


def rmtree_robust(path, attempts=6):
    """Remove `path`; read-only files are chmod-ed, a locked one (Windows: a process still closing) is retried. Returns
    True when the directory is gone. Never raises."""
    for i in range(attempts):
        if not os.path.lexists(path):
            return True
        try:
            shutil.rmtree(path, onerror=_force)
        except OSError:
            pass
        if not os.path.lexists(path):
            return True
        time.sleep(0.2 * (i + 1))
    return not os.path.lexists(path)


def _remove_stale(base, stale):
    """The core of both sweeps (IM9-06): one listing of `base`; a PLAIN directory (never a link, never a file) for which `stale(entry)`
    is true is removed; returns the names removed. `stale` decides the name and the age: it is never called for a link or a file,
    and an entry that cannot be examined stays."""
    gone = []
    try:
        entries = list(os.scandir(base))
    except OSError:
        return gone
    for e in entries:
        try:
            if e.is_symlink() or not e.is_dir(follow_symlinks=False) or not stale(e):
                continue
        except OSError:
            continue
        if rmtree_robust(e.path):
            gone.append(e.name)
    return gone


def sweep(base, now=None, hours=STALE_HOURS):
    """Remove the run roots under `base` older than `hours` (the age is the epoch in the name); returns the names removed."""
    now = time.time() if now is None else now

    def stale(e):
        m = RUN_ID.match(e.name)
        return m is not None and now - int(m.group(1)) >= hours * 3600
    return _remove_stale(base, stale)


def ensure_base():
    """The base directory, private and ours: a plain directory (never a link) owned by this user, mode 0700 on POSIX. On a
    shared /tmp a predictable `uscha-suite` made by someone else would otherwise be a place to plant the run root."""
    base = base_dir()
    os.makedirs(base, mode=0o700, exist_ok=True)
    st = os.lstat(base)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise SystemExit("[suite-tmp] %s is not a plain directory" % base)
    if hasattr(os, "getuid") and st.st_uid != os.getuid():
        raise SystemExit("[suite-tmp] %s belongs to another user (uid %s): refusing to use it" % (base, st.st_uid))
    if os.name != "nt" and st.st_mode & 0o077:
        try:
            os.chmod(base, 0o700)
        except OSError:
            raise SystemExit("[suite-tmp] %s is accessible to other users and cannot be made private" % base)
    return base


def start():
    base = ensure_base()
    sweep(base)
    # mkdtemp: an unpredictable name, mode 0700, created exclusively (the name used to be r<epoch>-<pid> and guessable)
    return tempfile.mkdtemp(prefix="r%d-%d-" % (int(time.time()), os.getpid()), dir=base)


BLOCK_MARK = "USCHA_BLOCK_TMP"
BLOCK_PREFIX = "uscha-block-"


BLOCK_RX = re.compile(r"^" + re.escape(BLOCK_PREFIX) + r"[A-Za-z0-9_]{8}$")      # tempfile.mkdtemp's 8 random characters


def _is_block_process():
    """True for a process that was given its program on stdin (`python - <args> < block.py`; argv[0] is `-`, `-c` or empty): how the suite runs every
    block. A script that merely imports `_harness` (tools/model-check.py, the witness helper run as a child) is not one and
    makes no root (2.25.3, AC-TM-05)."""
    return bool(sys.argv) and sys.argv[0] in ("-", "-c", "")


def sweep_block_roots(tmp, now=None, hours=STALE_HOURS):
    """Remove the `uscha-block-*` roots directly under `tmp` whose last change is older than `hours` (a hard kill skips the atexit
    cleanup); returns the names removed. One listing of `tmp`. Only a plain directory named exactly like a block root is touched
    (a file, a link, a foreign or short name stays), and the age is the root's own mtime, so a root a live run touched recently stays
    (no pid is probed: on Windows `os.kill(pid, 0)` terminates the process)."""
    now = time.time() if now is None else now
    return _remove_stale(tmp, lambda e: BLOCK_RX.match(e.name) is not None
                         and now - e.stat(follow_symlinks=False).st_mtime >= hours * 3600)


def ensure_block_root():
    """A block run ALONE (outside smoke-engine.sh) gets its own temp root, removed when the interpreter exits (2.25.2,
    AC-TM-04). Inside the suite USCHA_SUITE_TMP is set and nothing happens. Called before a block's first mkdtemp: by
    `_harness` at import (so every block that imports it is covered) and by the few blocks that do not import it.

    The root is ONE `uscha-block-*` directory made straight in the system temp (not under `uscha-suite/`: that base would
    itself be a leftover). TMPDIR / TEMP / TMP and `tempfile.tempdir` point at it, so every tempfile call, every child
    process and every `mktemp` lands inside it. USCHA_BLOCK_TMP marks it so a child interpreter that imports this module
    does not make a second root. Idempotent; returns the root, or None when it did nothing."""
    if os.environ.get("USCHA_SUITE_TMP") or os.environ.get(BLOCK_MARK) or not _is_block_process():
        return None
    import atexit
    import signal
    sweep_block_roots(os.path.realpath(tempfile.gettempdir()))     # what a hard kill of an earlier run left behind
    root = os.path.realpath(tempfile.mkdtemp(prefix=BLOCK_PREFIX))
    for key in ("TMPDIR", "TEMP", "TMP"):
        os.environ[key] = root
    os.environ[BLOCK_MARK] = root
    tempfile.tempdir = root

    def _cleanup():
        try:
            os.chdir(os.path.dirname(root))     # a block that chdir-ed into its temp dir would pin it on Windows
        except OSError:
            pass
        rmtree_robust(root)
    atexit.register(_cleanup)
    try:
        # a plain SIGTERM would skip atexit; turn it into a normal exit (only over the default handler)
        if signal.getsignal(signal.SIGTERM) == signal.SIG_DFL:
            signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    except (ValueError, OSError):
        pass
    return root


def snapshot():
    """{name: ctime} of the top-level entries of the system temp that carry a creator prefix (one listing). The system temp
    is the one the suite started in (USCHA_SUITE_PARENT_TMP), not the run root the suite exported afterwards."""
    tmp = os.path.realpath(os.environ.get("USCHA_SUITE_PARENT_TMP") or tempfile.gettempdir())
    out = {}
    try:
        with os.scandir(tmp) as it:
            for e in it:
                if e.name.startswith(LEAK_PREFIXES) and e.name != BASE_NAME:
                    try:
                        out[e.name] = e.stat(follow_symlinks=False).st_ctime
                    except OSError:
                        out[e.name] = 0
    except OSError:
        pass
    return out


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "start":
        print(start())
        return 0
    if cmd == "stop" and len(argv) > 2:
        root = argv[2]
        # refuse anything that is not a run root of ours: a wrong argument must never delete a directory
        if RUN_ID.match(os.path.basename(os.path.normpath(root))) and os.path.basename(os.path.dirname(os.path.normpath(root))) == BASE_NAME:
            if not rmtree_robust(root):
                sys.stderr.write("[suite-tmp] could not remove %s\n" % root)
        return 0
    if cmd == "snapshot":
        print(json.dumps(snapshot()))
        return 0
    sys.stderr.write("usage: _suite_tmp.py start | stop ROOT | snapshot\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
