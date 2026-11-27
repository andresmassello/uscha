#!/usr/bin/env python3
# qa_ledger.py: entry shim (2.18.3). The engine is _qa_ledger_impl.py -- a script is recompiled on every
# call, an import is cached as bytecode. Same name and usage text; import qa_ledger returns the impl.
import time; _T0 = (time.time_ns(), time.perf_counter_ns())   # ADR-067: startup is measured from here
import os
import sys
_d = os.path.dirname(os.path.realpath(__file__))
if _d not in sys.path:
    sys.path.insert(0, _d)
if __name__ == "__main__":             # a script run only: a plain import leaves the importer's state alone
    sys.dont_write_bytecode = False    # overrides -B / PYTHONDONTWRITEBYTECODE for the engine (not distinguishable)
    _c = os.path.join(_d, "__pycache__")
    if not os.path.isfile(os.path.join(_c, "_qa_ledger_impl.cpython-%d%d.pyc" % sys.version_info[:2])):
        def _w(p):                     # writable for real: make the dir and create a file (os.access lies on Windows)
            os.makedirs(p, exist_ok=True)
            f = os.path.join(p, ".w%d" % os.getpid())
            os.close(os.open(f, os.O_CREAT | os.O_WRONLY))
            os.unlink(f)
        try:
            _w(_c)
        except OSError:
            if not getattr(sys, "pycache_prefix", None):   # read-only install: one stable per-user cache
                try:
                    _w(os.path.join(os.path.expanduser("~"), ".cache", "uscha", "pycache"))
                    sys.pycache_prefix = os.path.join(os.path.expanduser("~"), ".cache", "uscha", "pycache")
                except OSError:
                    pass               # nowhere to write: it still runs, and compiles on every call
import _qa_ledger_impl as _impl  # noqa: E402
if __name__ == "__main__":
    _impl._ENTRY = os.path.abspath(__file__)
    _impl._START = _T0
    _impl.main()
else:
    sys.modules[__name__] = _impl
