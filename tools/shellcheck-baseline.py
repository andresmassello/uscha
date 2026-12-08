#!/usr/bin/env python3
"""ShellCheck over every tracked shell script, gated by a committed baseline.

The suite skeleton predates ShellCheck in CI and carries findings that are known and accepted
(mostly SC2015 `a && b || c` and SC2329 for functions invoked indirectly through `pj_unit`). Fixing
them all at once would rewrite the ruler the release is measured with, so the gate blocks only
what is NEW: the baseline records, per file and per ShellCheck code, how many findings existed when
it was written. `check` fails when any (file, code) count rises above it -- line numbers are not
part of the key, so an edit that moves an old finding does not trip it. A count that falls is
reported and does not fail; `--update` lowers the baseline (or records a new script) on purpose.

    python tools/shellcheck-baseline.py check            # CI: exit 1 on any new finding
    python tools/shellcheck-baseline.py check --update   # rewrite tools/shellcheck-baseline.json

Exit 2 when ShellCheck itself is missing or fails to run: an unmeasured gate is never a pass.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = os.path.join(ROOT, "tools", "shellcheck-baseline.json")


def _scripts():
    out = subprocess.run(["git", "ls-files", "*.sh"], cwd=ROOT, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, universal_newlines=True)
    if out.returncode != 0:
        print("shellcheck-baseline: git ls-files failed: %s" % out.stderr.strip(), file=sys.stderr)
        sys.exit(2)
    return sorted(p for p in out.stdout.splitlines() if p.strip())


def _counts(scripts):
    try:
        res = subprocess.run(["shellcheck", "-f", "json1"] + scripts, cwd=ROOT,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    except OSError as exc:
        print("shellcheck-baseline: shellcheck is not runnable (%s) -- UNMEASURED, not a pass" % exc,
              file=sys.stderr)
        sys.exit(2)
    # ShellCheck exits 1 when it found something; anything else, or no JSON, is a failure to run.
    if res.returncode not in (0, 1):
        print("shellcheck-baseline: shellcheck exited %d: %s" % (res.returncode, res.stderr.strip()),
              file=sys.stderr)
        sys.exit(2)
    try:
        comments = json.loads(res.stdout or "{}").get("comments", [])
    except ValueError:
        print("shellcheck-baseline: shellcheck printed no JSON -- UNMEASURED, not a pass", file=sys.stderr)
        sys.exit(2)
    counts = {}
    for c in comments:
        f = c.get("file", "?").replace("\\", "/")
        key = "SC%s" % c.get("code")
        counts.setdefault(f, {})
        counts[f][key] = counts[f].get(key, 0) + 1
    return counts


def main(argv):
    if not argv or argv[0] != "check" or [a for a in argv[1:] if a != "--update"]:
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        print("usage: shellcheck-baseline.py check [--update]", file=sys.stderr)
        return 2
    scripts = _scripts()
    now = _counts(scripts)
    if "--update" in argv:
        with open(BASELINE, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"schema": "uscha/shellcheck-baseline@1", "counts": now}, fh, indent=2, sort_keys=True)
            fh.write("\n")
        print("shellcheck-baseline: wrote %d finding(s) over %d script(s) to %s"
              % (sum(sum(v.values()) for v in now.values()), len(scripts), os.path.relpath(BASELINE, ROOT)))
        return 0
    try:
        with open(BASELINE, encoding="utf-8") as fh:
            base = json.load(fh).get("counts", {})
    except (OSError, ValueError) as exc:
        print("shellcheck-baseline: cannot read %s (%s) -- UNMEASURED, not a pass" % (BASELINE, exc),
              file=sys.stderr)
        return 2
    new, fewer = [], []
    for f in sorted(set(now) | set(base)):
        for code in sorted(set(now.get(f, {})) | set(base.get(f, {}))):
            n, b = now.get(f, {}).get(code, 0), base.get(f, {}).get(code, 0)
            if n > b:
                new.append("%s %s: %d now, %d in the baseline" % (f, code, n, b))
            elif n < b:
                fewer.append("%s %s: %d now, %d in the baseline" % (f, code, n, b))
    for line in fewer:
        print("fewer than the baseline (run with --update to lower it): " + line)
    if new:
        for line in new:
            print("NEW ShellCheck finding(s): " + line, file=sys.stderr)
        print("run `shellcheck %s` to see them; fix them, or (deliberately) --update the baseline"
              % " ".join(sorted({x.split(" ")[0] for x in new})), file=sys.stderr)
        return 1
    print("shellcheck-baseline: OK, no new finding over %d script(s)" % len(scripts))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
