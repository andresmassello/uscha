#!/usr/bin/env python3
"""Move the quoted Python heredocs of the smoke suite into files under uscha-kit/tests/blocks/.

`uscha-kit/tests/smoke-engine.sh` drives the engine from ~120 Python programs that used to live
inside `<<'PY'` heredocs, which is where every bash 3.2 trap of CLAUDE.md came from. This script
is the whole transformation, and it is meant to be RE-RUNNABLE: run it on any branch of the suite
and every quoted Python heredoc found there becomes a file.

    <consumer> <<'PY'          ->   <consumer> < "$KIT/tests/blocks/t136_2.py"
    ...body...
    PY

The consumer keeps its argv, its environment, its cwd and the way its output is captured; only
the source of its stdin changes, from a heredoc to a file with the same bytes. So the interpreter
still reads the program from stdin (`python -`, `pyin`, a bare `python`): `sys.argv[0]` is still
`-` and `__file__` is still undefined, exactly as before. Nothing about the block changes but
where its text lives. (A block that wants to be a unittest module or to be run as a script is a
later, separate decision: it would change those two facts.)

What is extracted: a QUOTED heredoc (`<<'X'` or `<<"X"`, so the shell never expands the body)
whose body `ast.parse`s as Python and whose delimiter is in the Python family (PY, PYIN, PYACC)
or whose consumer is an interpreter (`"$PY"`, `pyin`, `python`...). What is skipped, and listed:
unquoted heredocs (they interpolate shell variables), bodies that are not Python (EOF, JSON...),
lines that are comments, and a line carrying more than one heredoc.

File name: `<T id>_<ordinal>.py`, the T id being the last `echo "== T<id>` / `pj_t<id>()` header
above the heredoc (`pre` before the first), the ordinal counting that id's heredocs; a delimiter
other than PY is kept in the stem (`t3_1__PYIN.py`) so the suite can be RE-INFLATED byte for byte
(`tests/_harness.py: inflated_suite`) -- the static scans some blocks run over the suite's own text
(AC-AU-01, AC-PJ-03..07, AC-PD-06/09, AC-UX-10..12) keep reading the text they always read.
To make that so, every body's `SUITE = os.path.join(kit, "tests", "smoke-engine.sh")` becomes
`SUITE = __import__("_harness").inflated_suite(kit)`, and the LITERAL table lists the one other edit.

    python tools/extract-heredocs.py            # rewrite the suite, write the blocks
    python tools/extract-heredocs.py --check    # exit 1 if an extractable heredoc remains

Idempotent: a second run finds nothing and changes nothing.
"""
import argparse
import ast
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
KIT = os.path.join(os.path.dirname(HERE), "uscha-kit")
SUITE = os.path.join(KIT, "tests", "smoke-engine.sh")
BLOCKS = os.path.join(KIT, "tests", "blocks")

PY_DELIMS = ("PY", "PYIN", "PYACC")
INTERP = re.compile(r'"\$PY"|"\$PYTHON"|\$PYTHON\b|\bpyin\b|\bpython3?\b')
START = re.compile(r"(?<!<)<<(-?)[ \t]*(?:'(\w+)'|\"(\w+)\"|([A-Z_]+))")
HDR = re.compile(r'^\s*echo\s+"== (T[0-9][0-9A-Za-z]*)\b|^pj_(t[0-9][0-9A-Za-z]*)\(\)')
MARK = re.compile(r'< "\$KIT/tests/blocks/([A-Za-z0-9_]+)\.py"')
SUITE_OLD = re.compile(r'^(\s*)SUITE = os\.path\.join\(kit, "tests", "smoke-engine\.sh"\)$', re.M)
SUITE_NEW = r'\1SUITE = __import__("_harness").inflated_suite(kit)'
# Literal edits a block needs because it now lives in a .py file: AC-SM-02 walks every .py/.md of
# the repo for a name the suite (a .sh) was always exempt for; its own block names it too.
LITERAL = (('not f.startswith(("CHANGELOG-", "ADR-015"))',
            'not f.startswith(("CHANGELOG-", "ADR-015", "t194_"))'),)


def patch(text):
    for old, new in LITERAL:
        text = text.replace(old, new)
    return SUITE_OLD.sub(SUITE_NEW, text)



def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def is_python(body):
    try:
        ast.parse(body)
    except (SyntaxError, ValueError):
        return False
    return True


def scan(lines):
    """Walk the suite once. Returns (rewritten lines, blocks {stem: body}, skipped [(line, why)])."""
    out, blocks, skipped = [], {}, []
    ordinal, cur = {}, "pre"
    for ref in re.findall(MARK, "\n".join(lines)):          # keep ordinals of a prior run free
        m = re.match(r"([a-z0-9]+)_(\d+)", ref)
        if m:
            ordinal[m.group(1)] = max(ordinal.get(m.group(1), 0), int(m.group(2)))
    i = 0
    while i < len(lines):
        ln = lines[i]
        h = HDR.match(ln)
        if h:
            cur = (h.group(1) or h.group(2)).lower()
        starts = [] if ln.lstrip().startswith("#") else list(START.finditer(ln))
        # an unquoted start only counts if its terminator exists below (`$((1<<3))` is not one)
        keep = []
        for m in starts:
            delim = m.group(2) or m.group(3) or m.group(4)
            if m.group(4) and not any(l.strip() == delim for l in lines[i + 1:]):
                continue
            keep.append((m, delim))
        if not keep:
            out.append(ln)
            i += 1
            continue
        # read every body of this line in order
        j, bodies = i + 1, []
        for m, delim in keep:
            k = j
            while k < len(lines) and (lines[k].lstrip("\t") if m.group(1) else lines[k]) != delim:
                k += 1
            bodies.append((j, k))      # body lines are lines[j:k]; the terminator is lines[k]
            j = k + 1
        if len(keep) == 1:
            m, delim = keep[0]
            body = "\n".join(lines[bodies[0][0]:bodies[0][1]]) + "\n"
            quoted = bool(m.group(2) or m.group(3))
            consumer = ln[:m.start()]
            why = None
            if not quoted:
                why = "unquoted heredoc (the shell interpolates the body)"
            elif not (delim in PY_DELIMS or (INTERP.search(consumer)
                                             and not re.match(r"\s*(cat|tee)\b", consumer))):
                why = "not fed to an interpreter and delimiter %s is not a Python one" % delim
            elif not is_python(body):
                why = "body is not Python (%s)" % delim
            if why is None:
                stem = "%s_%d" % (cur, ordinal.get(cur, 0) + 1)
                ordinal[cur] = ordinal.get(cur, 0) + 1
                if delim == "PYACC":      # the one acceptance emitter keeps its name when T blocks are added
                    stem = "acceptance__PYACC"
                elif delim != "PY":
                    stem += "__" + delim
                blocks[stem] = patch(body)
                out.append(ln[:m.start()] + '< "$KIT/tests/blocks/%s.py"' % stem + ln[m.end():])
                i = j
                continue
            skipped.append((i + 1, why))
        else:
            skipped.append((i + 1, "a line with %d heredocs" % len(keep)))
        out.extend(lines[i:j])
        i = j
    return out, blocks, skipped


def inflate(lines, block_dir):
    """The inverse of `scan`, over a list of lines (mirrors tests/_harness.inflated_suite)."""
    out = []
    for ln in lines:
        m = MARK.search(ln)
        if not m:
            out.append(ln)
            continue
        stem = m.group(1)
        delim = stem.split("__", 1)[1] if "__" in stem else "PY"
        body = read(os.path.join(block_dir, stem + ".py"))
        out.append(ln[:m.start()] + "<<'%s'" % delim + ln[m.end():])
        out.extend(body[:-1].split("\n"))
        out.append(delim)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if a quoted Python heredoc is still inline in the suite")
    ap.add_argument("--suite", default=SUITE)
    ap.add_argument("--blocks", default=BLOCKS)
    a = ap.parse_args(argv)
    text = read(a.suite)
    lines = text.split("\n")
    out, blocks, skipped = scan(lines)
    kinds = {}
    for _n, why in skipped:
        kinds[why] = kinds.get(why, 0) + 1
    if a.check:
        for stem in sorted(set(MARK.findall(text))):
            if not os.path.isfile(os.path.join(a.blocks, stem + ".py")):
                print("MISSING block file: %s.py" % stem)
                return 1
        if blocks:
            print("%d quoted Python heredoc(s) still inline in %s: block Python lives in "
                  "uscha-kit/tests/blocks/ (run python tools/extract-heredocs.py)"
                  % (len(blocks), os.path.basename(a.suite)))
            return 1
        print("OK no extractable Python heredoc remains (%d referenced blocks, %d other heredocs "
              "skipped)" % (len(set(MARK.findall(text))), len(skipped)))
        return 0
    if not blocks:
        print("nothing to extract (%d heredocs skipped)" % len(skipped))
        return 0
    os.makedirs(a.blocks, exist_ok=True)
    for stem, body in sorted(blocks.items()):
        write(os.path.join(a.blocks, stem + ".py"), body)
    new = "\n".join(out)
    # the round trip: re-inflating must give back the original text, SUITE line aside
    expect = patch(text)
    got = "\n".join(inflate(new.split("\n"), a.blocks))
    if got != expect:
        a_l, b_l = expect.split("\n"), got.split("\n")
        n = next((k for k, (x, y) in enumerate(zip(a_l, b_l)) if x != y), min(len(a_l), len(b_l)))
        print("ROUND TRIP FAILED at line %d: %r != %r" % (n + 1, a_l[n:n + 1], b_l[n:n + 1]))
        return 2
    write(a.suite, new)
    print("extracted %d heredocs into %s; suite %d -> %d lines" % (
        len(blocks), os.path.relpath(a.blocks), len(lines), len(out)))
    for why, n in sorted(kinds.items()):
        print("  skipped %3d: %s" % (n, why))
    return 0


if __name__ == "__main__":
    sys.exit(main())
