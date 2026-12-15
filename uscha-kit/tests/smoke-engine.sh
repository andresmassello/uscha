#!/usr/bin/env bash
# smoke-engine.sh — suite de smoke del motor qa_ledger.py contra un ledger SINTÉTICO.
# Valida el cableado de los fact gates (v1.3.0): log-gate, flag-blocker,
# resolve-escalation, UNMEASURED, convergencia per-tool, gate-check, golden-diff,
# spec-check estructural, simplicity floor, oscillation — el adapter python
# (v1.4.0): coverage Cobertura, junit envuelto, LOC, ruff/mypy, UNMEASURED python —
# el adapter node (v1.5.0): lcov, jest-junit, LOC ts, eslint/tsc, UNMEASURED node —
# el adapter go (v1.6.0): cover profile, gotestsum, LOC _test.go, golangci —
# los adapters rust/dotnet (v1.7.0): Cobertura reusada, clippy JSONL, SARIF —
# el adapter cpp (v1.8.0): gcovr Cobertura, ctest junit plano, clang-tidy —
# y los adapters gradle/swift (v1.9.0): JaCoCo/lcov/junit/checkstyle reusados
# en paths nuevos (detekt, swiftlint) + fixes de los reviews 1.7.0/1.8.0 —
# y acceptance trazable (v1.10.0): AC-n cierra por testcase medido, spec-check
# --acceptance como FACT estructural —
# y tests fuera del presupuesto de simplicity (v1.11.0): escribir tests no
# penaliza el gate (Topic 51) + edges 1.10.0 (falsos positivos, flaky) —
# y secret-scan en gate-check (v1.12.0): secretos agregados bloquean como hecho —
# y ledger atomico (v1.13.0): checksum de integridad + carga blindada —
# y plateau/stop-signal (v1.14.0): stall y candidato-a-PR como advisories —
# y golden scrub (v1.15.0): volatiles declarados enmascaran con masking visible —
# y regression-capture (v1.16.0): cierre sin test = narrado; escape-analysis
# obligatoria al resolver blockers — y procedencia de umbrales (v1.17.0):
# requirement (config) vs default del kit, etiquetado en cada gate —
# y phase (v1.18.0): FSM derivada del ledger, el estado se computa —
# y spikes (v1.19.0): rama spike/* jamas pasa el gate de PR —
# y doctor (v1.22.0): diagnostico de la instalacion, ledger corrupto = error —
# y rubric layer (v1.23.0): criterio cualitativo versionado, agnostico (T43 a mano).
#
# Uso:   bash tests/smoke-engine.sh        (desde la raíz del kit)
# Exit:  0 = todos los checks verdes · 1 = algún check falló
#
# Nota INV-GOLDEN-01: el path CLEAN de golden-diff NO se auto-testea — crear un
# fixture aprobado es un acto HUMANO incluso en tests. Se cubren NOT-RUN y DIVERGE.

set -u
# stdin SIEMPRE cerrado: spec-check (y cualquier subcomando futuro) lee stdin
# cuando viene redirigido — con un pipe abierto sin EOF la suite se cuelga
# infinito (paso en la vida real: exit 124 por timeout con commit encadenado).
exec < /dev/null
KIT="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(cd "$KIT/.." && pwd)"
QL="$KIT/.claude/skills/uscha-devloop/qa_ledger.py"
# The version the suite asserts against is READ, never hardcoded (1.52.1). Pinning literals
# made every release edit six places in this file -- pure toll, zero safety: the real drift
# gate is T44 (the six surfaces must agree AND ship a CHANGELOG for that version), and it stays.
# Deriving does not weaken the version assertions either: install-uscha.py's source_version()
# reads this same file, so a literal was never proving the number -- only that someone
# remembered to retype it.
KIT_VERSION="$(awk 'NR==1{print $NF}' "$KIT/VERSION")"
# ADR-058 (2.12.0): the four commands that lift `escalated` refuse in an agent's shell
# (CLAUDECODE / CLAUDE_CODE_ENTRYPOINT). The suite is a test harness, not the agent's hands: it
# drops the markers for everything it runs, and T175 sets one back where the refusal is measured.
unset CLAUDECODE CLAUDE_CODE_ENTRYPOINT
# probe FUNCIONAL: en Windows 'python3' puede ser un stub de Store que está en
# PATH pero no ejecuta — hay que probar --version, no solo command -v.
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for cand in python3 python py; do
    if "$cand" --version >/dev/null 2>&1; then PY="$cand"; break; fi
  done
fi
[ -n "$PY" ] || { echo "FAIL: no hay Python funcional en PATH"; exit 1; }
# $PY as the body of a JSON string, for fixtures that write it into a config: with PYTHON set to a Windows path
# (the release ritual sets it to sys.executable) a raw "$PY" puts invalid escapes like \P into the JSON
PY_JSON="$("$PY" -c 'import json,sys;print(json.dumps(sys.argv[1])[1:-1])' "$PY")"
if [ "${USCHA_INSTALLER_P0_D_ONLY:-0}" = "1" ]; then
  "$PY" - "$KIT/install-uscha.py" < "$KIT/tests/blocks/pre_1.py"
  exit $?
fi
# ONE per-run temp root (2.25.0, AC-TM-01..03). Every block, unit, helper and child process makes its temp dirs with
# tempfile / mktemp, which read TMPDIR / TEMP / TMP: pointing the three at <system temp>/uscha-suite/<run-id>/ puts all of
# them inside ONE directory, removed on EXIT, INT and TERM (and by the sweep of a killed run's root at the next start, in
# _suite_tmp.py). Before this the suite left ~1,500 directories in %TEMP% per run. The snapshot of the system temp taken
# here is what T217 (AC-TM-01) compares at the end. A block makes its temp dirs with tempfile / mktemp and nothing else.
USCHA_SUITE_PARENT_TMP="$("$PY" -c 'import os,tempfile;print(os.path.realpath(tempfile.gettempdir()))')"
export USCHA_SUITE_PARENT_TMP
USCHA_SUITE_TMP="$("$PY" "$KIT/tests/_suite_tmp.py" start)" || { echo "FAIL: cannot create the suite temp root"; exit 1; }
export USCHA_SUITE_TMP
"$PY" "$KIT/tests/_suite_tmp.py" snapshot > "$USCHA_SUITE_TMP/.parent-before.json"
TEMP="$USCHA_SUITE_TMP"; TMP="$USCHA_SUITE_TMP"
if command -v cygpath >/dev/null 2>&1; then TMPDIR="$(cygpath -u "$USCHA_SUITE_TMP")"; else TMPDIR="$USCHA_SUITE_TMP"; fi
export TEMP TMP TMPDIR
uscha_suite_cleanup() {
  [ -n "${USCHA_SUITE_TMP:-}" ] || return 0
  cd / 2>/dev/null || :
  "$PY" "$KIT/tests/_suite_tmp.py" stop "$USCHA_SUITE_TMP" || :
}
trap 'uscha_suite_cleanup' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
SB="$(mktemp -d 2>/dev/null || echo "${TMP:-/tmp}/smoke-$$")"; mkdir -p "$SB/repo-a" "$SB/repo-b" "$SB/repo-c" "$SB/repo-d" "$SB/repo-e" "$SB/repo-f" "$SB/repo-g" "$SB/repo-h" "$SB/repo-i" "$SB/repo-j"
cd "$SB"

PASS=0; FAIL=0
chk() { # $1 = descripción, $2 = exit esperado, $3.. = comando
  local desc="$1" want="$2"; shift 2
  "$@" >/dev/null 2>&1; local got=$?
  if [ "$got" -eq "$want" ]; then PASS=$((PASS+1)); echo "  ok   $desc"
  else FAIL=$((FAIL+1)); echo "  FAIL $desc (exit $got, esperado $want)"; fi
}
# wrun LEDGER REPO -- since 2.10.0 (ADR-055) the gates honor only reports BORN of a recorded
# `test-run`. A block that places its report fixtures by hand calls this instead of `snapshot`:
# _witness.py stashes the hand-placed reports and (when the repo declares none) declares a test
# command that restores them, so the engine's own before/after hash sees them born of the run.
wrun() {
  "$PY" "$KIT/tests/_witness.py" prepare "$QL" "$1" "$2" && run test-run --ledger "$1" --repo "$2"
}
# ADR-073 amendment D: the completion floor also reads the static condition of a lint-capable repo. A section that checks ANOTHER
# gate and needs the repo complete calls one of these (the two ways the floor accepts, shared by every section):
#   wstatic LEDGER REPO -- a witnessed `static-run` (a declared stand-in analyzer, a clean report; the helper of the python blocks)
#   wexc    LEDGER REPO -- the human floor exception for `static`, for a section whose subject is the ABSENCE of static evidence
wstatic() { "$PY" "$KIT/tests/_witness.py" static "$QL" "$1" "$2" >/dev/null 2>&1; }
wexc() { run floor-exception --ledger "$1" --repo "$2" --tool static --reason "the section under test is about the absence of static evidence" --requested-by owner >/dev/null 2>&1; }
# rstep <log-step args> -- since 2.11.0 (ADR-056 R2') a QA step counts only when it is WITNESSED:
# `review-start` stamps the tree the review starts on and `log-step --review RV-n` carries it. A
# block that logs a QA pass it means to count calls this instead of `run log-step`; the args are
# log-step's own, and the four review-start needs are read out of them.
rstep() {
  local led="" repo="" tool="" it="" prev="" a rv nrep=0 ngat=0 hrep=""
  for a in "$@"; do
    case "$prev" in --ledger) led="$a";; --repo) repo="$a";; --tool) tool="$a";; --iteration) it="$a";; --reported) nrep="$a"; hrep=1;; --gated-reported) ngat="$a";; esac
    prev="$a"
  done
  if [ -n "$led" ]; then
    rv=$(run review-start --ledger "$led" --repo "$repo" --tool "$tool" --iteration "$it" --json 2>/dev/null \
         | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["id"])' 2>/dev/null)
  else
    rv=$(run review-start --repo "$repo" --tool "$tool" --iteration "$it" --json 2>/dev/null \
         | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["id"])' 2>/dev/null)
  fi
  if [ -n "$rv" ]; then
    # 2.25.0 (ADR-070): a pass counts at completion only with the report it produced, born after review-start
    # (a file under .uscha/reviews/ beside the ledger; the name is unique per call, so none was there before)
    local ldir="." rf
    [ -n "$led" ] && ldir="$(dirname "$led")"
    mkdir -p "$ldir/.uscha/reviews"
    rf="$ldir/.uscha/reviews/$tool-$rv-$$-$RANDOM.md"
    # the minimal real report (ADR-070 amendment of 2026-12-02): a header, a scope, one heading per finding, the counts line
    {
      # unique bytes per call: two ledgers can share one .uscha/reviews directory, and a byte-identical report is a copy
      printf '# report %s %s (%s)\n\nScope: the fixture diff, read end to end, with the callers of every changed function and the tests that cover them. Every finding below names its file:line and a reproduction.\n\n' "$tool" "$rv" "$$-$RANDOM"
      local i=1
      while [ "$i" -le "$nrep" ]; do
        printf '## FX-%02d -- MEDIUM -- fixture finding %d\nEvidence: file:line and the command that reproduces it.\n\n' "$i" "$i"
        i=$((i+1))
      done
      printf 'reported: %s, gated (BLOCKER+CRITICAL+HIGH): %s\n' "$nrep" "$ngat"
    } > "$rf"
    # ADR-070 round 2: a step that omits --reported is never a real pass, so the helper states the count its report carries
    local xrep=""
    [ -z "$hrep" ] && xrep="--reported $nrep"
    run log-step "$@" $xrep --review "$rv" --findings "$rf"
  else run log-step "$@"; fi
}
# Coverage of the engine is OPT-IN (USCHA_COVERAGE=1). The engine is exercised through
# ~370 subprocess calls, so measuring it means wrapping the ONE choke point they all pass
# through -- not instrumenting the suite. Off by default: the normal smoke stays fast and
# dependency-free (coverage.py is not required to run the suite).
if [ "${USCHA_COVERAGE:-0}" = "1" ]; then
  COV_DATA="$ROOT/.coverage-data/.coverage"
  mkdir -p "$(dirname "$COV_DATA")"
  export COVERAGE_FILE="$COV_DATA"
  # ONE absolute --source path, deliberately. Two reasons, both learned the hard way:
  # (1) git-bash/MSYS rewrites only the FIRST POSIX path embedded in an argument, so a
  #     comma-joined list arrives at Windows Python as C:/... , /c/... , /c/... -- the tail
  #     entries are unresolvable and coverage warns once per call;
  # (2) an extra root buys nothing that a second single-source call does not buy better.
  # What gets measured is what the suite EXECUTES through this seam: the engine. There
  # is one skill tree (2.21.0 removed the uscha-kit/skills mirror); $QL points at it.
  # Correction (1.90.0), because this comment used to claim the opposite: coverage.py DOES
  # report a never-imported file that sits under a --source directory, and it reports it at
  # 0%. That is why `uscha_top.py` and `telemetry-extract.py` were dragging the total down
  # while nothing was wrong with them -- they were in a --source root with no seam reaching
  # them. A file under --source is therefore a PROMISE to exercise it, not a free pass.
  COV_SRC="$KIT/.claude/skills/uscha-devloop"
  run() { PYTHONIOENCODING=utf-8 "$PY" -m coverage run --parallel-mode \
            --source="$COV_SRC" "$QL" "$@"; }
  # Second choke point (D-03, 1.82.0): the statusline scripts and the mirador renderer
  # are invoked directly as "$PY" "$SCRIPT" ... (not through $QL), so run()'s --source
  # never sees them and coverage.py reports them as absent, not scored 0. runpy() mirrors
  # run() but takes the script path as its first argument and derives --source from that
  # SAME script's own directory (dirname), one absolute path per call -- not a fixed
  # multi-root constant. Two things ruled that out: coverage.py's --source is NOT
  # additive across repeated flags (the SECOND flag silently wins, dropping the first --
  # measured empirically, not assumed), and a comma-joined list has the same git-bash/MSYS
  # hazard as $COV_SRC above (only the FIRST embedded POSIX path gets rewritten). Deriving
  # the root from the script itself sidesteps both: every call is single-source.
  runpy() { local script="$1"; shift
            PYTHONIOENCODING=utf-8 "$PY" -m coverage run --parallel-mode \
              --source="$(dirname "$script")" "$script" "$@"; }
  # Third choke point (1.90.0). `uscha_top.py` sits in the SAME --source directory as the
  # engine and the suite drives it hard -- but IN PROCESS, from `"$PY" - <<PY` blocks that
  # import it, and through bare `sys.executable` subprocesses. Neither passes run(), so the
  # report listed the module at 0% while 24 acceptance criteria were being measured against
  # it: an instrument blind spot, not an untested module (the same class of gap ADR-036
  # closed for the AC ids). `coverage run` cannot take a program on stdin, so pyin() spools
  # the heredoc to a temp file and runs THAT under the same --source. The temp file is
  # outside --source, so the test code itself is never counted -- only the subject.
  # Fourth choke point (1.90.0), and the one that explains the ugliest numbers. run() only
  # sees the engine calls the SHELL makes. Most blocks written since ~T117 drive the engine
  # from INSIDE their python program -- `subprocess.run([sys.executable, ENG, ...])` -- and
  # those children are plain interpreters, so `cmd_fastpath_eval` read 1/132 lines covered
  # while T117 was measuring nine criteria against it. Same class of blindness as uscha_top,
  # one layer deeper. The fix is coverage.py's own documented multiprocess technique -- the
  # one `cmd_golden_coverage` already uses: a sitecustomize on PYTHONPATH plus
  # COVERAGE_PROCESS_START, so every python the suite spawns TO RUN KIT CODE, at any depth,
  # joins the same parallel data set. The rc file carries the source roots as a LIST (an rc
  # list is additive; the CLI flag is last-wins, which is why run()/runpy() still pass their
  # own). Paths go through python so a git-bash /c/... never reaches a Windows interpreter
  # that cannot read it: argv is MSYS-rewritten, an rc file's contents are not.
  #
  # WHAT THIS SEAM ACTUALLY IS, because it took three instrumented runs to find out (1.90.0):
  # `COVERAGE_PROCESS_START` alone is the switch. coverage.py 7.x ships its own
  # `a1_coverage.pth` in site-packages, and a .pth runs BEFORE sitecustomize, so with that
  # variable exported EVERY python process starts a full Coverage at interpreter start-up --
  # whether or not this sitecustomize exists, and with no way for this sitecustomize to opt a
  # process out (by the time it runs, coverage is already started). The file below is the
  # portable fallback for a coverage build that does not ship that .pth; it is not the filter,
  # and there cannot be one here.
  # The blast radius is the point. Most pythons this suite spawns are the diamond-bench
  # COMPILED IMPLEMENTATIONS the withheld oracle judges -- fixture programs outside every
  # --source root, so their data is empty by construction. Measured: ~14,000 children,
  # "Combined 600 files, skipped 13702" -- 96% recorded nothing, each still paying an
  # `import coverage` and a data file. Late in the run Windows began refusing to create
  # processes and T136 went red: seven bench archetypes flipped to FAIL because an oracle
  # child could not start, and a py3.8 interpreter returned 3221225794 (0xC0000142,
  # STATUS_DLL_INIT_FAILED) with an empty stderr. The fix belongs where the boundary is, not
  # here: `_judged_env()` in the engine drops the two coverage start-up variables from the
  # environment of a program the oracle is judging (T119 pins it). The suite keeps the seam.
  COV_RC="$ROOT/.coverage-data/cov.rc"
  COV_SITE="$ROOT/.coverage-data/sitecustomize"
  mkdir -p "$COV_SITE"
  "$PY" - "$COV_RC" "$COV_DATA" "$COV_SITE" \
        "$KIT/.claude/skills/uscha-devloop" \
        "$KIT/.claude/skills/uscha-mirador" \
        "$KIT/templates/scripts" < "$KIT/tests/blocks/pre_2.py"
  COV_SITE_SEP="$("$PY" -c "import os;print(os.pathsep)")"
  export COVERAGE_PROCESS_START="$("$PY" -c "import os,sys;print(os.path.realpath(sys.argv[1]))" "$COV_RC")"
  COV_SITE_NATIVE="$("$PY" -c "import os,sys;print(os.path.realpath(sys.argv[1]))" "$COV_SITE")"
  if [ -n "${PYTHONPATH:-}" ]; then
    export PYTHONPATH="$COV_SITE_NATIVE$COV_SITE_SEP$PYTHONPATH"
  else
    export PYTHONPATH="$COV_SITE_NATIVE"
  fi
  PYIN_DIR="$(mktemp -d 2>/dev/null || echo "${TMP:-/tmp}/uscha-pyin-$$")"
  mkdir -p "$PYIN_DIR"
  # One spool directory PER CALL, made by mktemp (ADR-053). It used to be one fixed name,
  # justified by "the suite is serial" -- true until USCHA_JOBS: two units spooling at once
  # would overwrite each other's program and one block would run the other's code. A counter
  # cannot fix it (every call site is a command substitution, its own subshell, so it would
  # never advance); a unique directory does, and the file keeps its .py name. Coverage mode
  # also forces the suite serial (_jobs.sh), so this is the belt to that braces. T171 pins it.
  pyin() { local spool prog rc
           spool="$(mktemp -d "$PYIN_DIR/u.XXXXXX")" || return 1
           prog="$spool/pyin.py"
           cat > "$prog"
           PYTHONIOENCODING=utf-8 "$PY" -m coverage run --parallel-mode \
             --source="$COV_SRC" "$prog" "$@"
           rc=$?
           rm -rf "$spool"
           return $rc; }
else
  run() { PYTHONIOENCODING=utf-8 "$PY" "$QL" "$@"; }
  runpy() { local script="$1"; shift; PYTHONIOENCODING=utf-8 "$PY" "$script" "$@"; }
  pyin() { PYTHONIOENCODING=utf-8 "$PY" - "$@"; }
fi
# Parallel units (ADR-053, default flipped by ADR-054). With USCHA_JOBS unset the self-contained
# blocks marked pj_unit run as min(cores, 8) background units and pj_collect is their barrier;
# USCHA_JOBS=1 (or 0, a non-number, USCHA_COVERAGE=1, or one core) is the serial escape hatch:
# every pj_unit is a plain function call in this shell and pj_collect does nothing.
. "$KIT/tests/_jobs.sh"
pj_init
# The mode goes to STDERR, once: stdout stays byte-identical between modes, and a merged log
# (2>&1) differs by exactly this line. The library never prints it, so the mini-suites that
# T171 compares serial against parallel stay comparable.
echo "suite mode: $(pj_mode)" >&2

cat > uscha.config.json <<'EOF'
{ "version": "1.3.0",
  "defaults": { "coverage_threshold": 60, "tools_per_cycle": 3,
    "severity_gate": ["BLOCKER","CRITICAL","HIGH"],
    "qa_tools_order": ["code-review","judgment-day","improve"],
    "qa_tools_external": ["judgment-day","improve"],
    "acceptance_file": "ACCEPTANCE.md" },
  "repos": [ {"name":"repo-a","path":"repo-a","type":"maven"},
             {"name":"repo-b","path":"repo-b","type":"flutter"},
             {"name":"repo-c","path":"repo-c","type":"python"},
             {"name":"repo-d","path":"repo-d","type":"node"},
             {"name":"repo-e","path":"repo-e","type":"go"},
             {"name":"repo-f","path":"repo-f","type":"rust"},
             {"name":"repo-g","path":"repo-g","type":"dotnet"},
             {"name":"repo-h","path":"repo-h","type":"cpp"},
             {"name":"repo-i","path":"repo-i","type":"gradle"},
             {"name":"repo-j","path":"repo-j","type":"swift"} ],
  "integration": {"enabled": false} }
EOF
printf -- "# ACCEPTANCE\n\n- [x] criterio uno\n- [ ] criterio dos\n" > ACCEPTANCE.md
run init --config uscha.config.json >/dev/null || { echo "FAIL init"; exit 1; }

# The diamond-bench cache passes (see the cache section before T128) are DEFINED here so that,
# with USCHA_JOBS, they can start now and overlap the serial prefix: they read only the
# read-only fixture and each writes its own file under $SB/bench-cache. Serial, nothing runs
# here -- the section before T128 calls the same functions at the same point as always.
bench_cache_setup() {
  BENCH_FIXTURE="$KIT/tests/fixtures/diamond-bench"
  BENCH_CACHE_DIR="$SB/bench-cache"
  mkdir -p "$BENCH_CACHE_DIR"
  export BENCH_CACHE_DIR
}
bench_cache_plain() {
  run bench --dir "$BENCH_FIXTURE" --out "$BENCH_CACHE_DIR/DIAMOND-BENCH.md" --json \
    > "$BENCH_CACHE_DIR/bench.json"
}
bench_cache_fidelity() {
  run bench --dir "$BENCH_FIXTURE" --fidelity --json > "$BENCH_CACHE_DIR/bench-fid.json"
}
bench_cache_r2() {
  run bench-r2 --dir "$BENCH_FIXTURE" --json > "$BENCH_CACHE_DIR/bench-r2.json"
}
if [ "$PJ_JOBS" -gt 1 ]; then
  bench_cache_setup
  pj_unit bench-cache-plain bench_cache_plain
  pj_unit bench-cache-fidelity bench_cache_fidelity
  pj_unit bench-cache-r2 bench_cache_r2
fi

echo "== T1 readiness virgen: static UNMEASURED, no 1.0 por silencio =="
run readiness 2>/dev/null | grep -q "UNMEASURED" && { PASS=$((PASS+1)); echo "  ok   warning UNMEASURED presente"; } || { FAIL=$((FAIL+1)); echo "  FAIL sin warning UNMEASURED"; }

echo "== T2 converged exige TODAS las tools de qa_tools_order =="
rstep --repo repo-a --tool code-review --iteration 1 --tests-passed true >/dev/null
rstep --repo repo-a --tool judgment-day --iteration 1 --tests-passed true >/dev/null
chk "falta 'improve' -> NOT converged" 1 run converged --repo repo-a

echo "== T3 log-gate fail bloquea convergencia; pass la limpia =="
rstep --repo repo-a --tool improve --iteration 1 --tests-passed true >/dev/null
chk "ciclo completo limpio -> CONVERGED" 0 run converged --repo repo-a
run log-gate --repo repo-a --iteration 1 --kind golden-diff --verdict fail --note smoke >/dev/null
chk "fact gate rojo -> NOT converged" 1 run converged --repo repo-a
run log-gate --repo repo-a --iteration 2 --kind golden-diff --verdict pass >/dev/null
chk "fact gate pass -> CONVERGED de nuevo" 0 run converged --repo repo-a

echo "== T4 flag-blocker (constitution) bloquea hasta --resolve =="
run flag-blocker --repo repo-a --kind constitution --note "INV-X breached" >/dev/null
chk "blocker abierto -> NOT converged" 1 run converged --repo repo-a
chk "resolver SIN escape-analysis -> rechazado (Find Bugs Once)" 1 \
  run flag-blocker --repo repo-a --kind constitution --resolve
run flag-blocker --repo repo-a --kind constitution --resolve \
  --escape-analysis "hook nuevo + test que cubre INV-X" >/dev/null
chk "blocker resuelto (con escape analysis) -> CONVERGED" 0 run converged --repo repo-a

echo "== T5 escalate/resolve-escalation registrados =="
# el cap_reason solo se muestra cuando el cap MUERDE (score > techo); con score bajo
# lo observable es el REGISTRO: la escalación existe sin resolved_at y luego con él.
run escalate --repo repo-a --reason "smoke" >/dev/null
"$PY" -c "import json,sys; e=json.load(open('QA-LEDGER.json'))['escalations']; sys.exit(0 if any(not x.get('resolved_at') for x in e) else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   escalación abierta registrada"; } || { FAIL=$((FAIL+1)); echo "  FAIL escalación no registrada"; }
run resolve-escalation --repo repo-a --human tester --note "smoke closed" >/dev/null
"$PY" -c "import json,sys; e=json.load(open('QA-LEDGER.json'))['escalations']; sys.exit(0 if all(x.get('resolved_at') for x in e) else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   resolved_at registrado al resolver"; } || { FAIL=$((FAIL+1)); echo "  FAIL resolved_at ausente"; }

echo "== T6 gate-check: borrado de archivo de test entero =="
printf -- "diff --git a/src/test/java/FooTest.java b/src/test/java/FooTest.java\n--- a/src/test/java/FooTest.java\n+++ /dev/null\n@@ -1,3 +0,0 @@\n-import org.junit.jupiter.api.Test;\n-@Test\n-void testX() { assertEquals(1,1); }\n" > del.diff
chk "delete de test file -> BLOCKER" 1 run gate-check --diff del.diff

echo "== T7 gate-check: threshold bajado cross-hunk + borrado sin re-add =="
printf -- "diff --git a/pom.xml b/pom.xml\n--- a/pom.xml\n+++ b/pom.xml\n@@ -10,1 +10,0 @@\n-  <coverage-minimum>0.80</coverage-minimum>\n@@ -90,0 +90,1 @@\n+  <coverage-minimum>0.50</coverage-minimum>\n" > thr.diff
chk "lowered cross-hunk -> BLOCKER" 1 run gate-check --diff thr.diff
printf -- "diff --git a/pom.xml b/pom.xml\n--- a/pom.xml\n+++ b/pom.xml\n@@ -10,1 +10,0 @@\n-  <coverage-minimum>0.80</coverage-minimum>\n@@ -55,0 +55,1 @@\n+  <coverage-minimum>0.80</coverage-minimum>\n" > move.diff
chk "mover threshold igual -> CLEAN" 0 run gate-check --diff move.diff

echo "== T7b gate-check: dependencia nueva = senal BLANDA (kit 1.30.0) =="
# la CONSTITUTION dice '0 deps nuevas sin aprobacion'; gate-check la hace visible.
printf -- 'diff --git a/package.json b/package.json\n--- a/package.json\n+++ b/package.json\n@@ -10,3 +10,4 @@\n   "dependencies": {\n+    "sketchy-lib": "^2.1.0",\n     "react": "^18.0.0"\n' > dep.diff
run gate-check --diff dep.diff --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ok = (d['verdict'] == 'REVIEW' and len(d['new_dependencies']) == 1
      and 'sketchy-lib' in d['new_dependencies'][0])
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   dep nueva -> REVIEW + listada en new_dependencies"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL dep nueva no detectada"; }
chk "dep nueva SIN --strict -> exit 0 (advisory)" 0 run gate-check --diff dep.diff
chk "dep nueva CON --strict -> exit 1 (gatea la senal blanda)" 1 run gate-check --diff dep.diff --strict
# un diff de codigo normal NO debe flaguear dep (sin falsos positivos)
printf -- 'diff --git a/src/mod.py b/src/mod.py\n--- a/src/mod.py\n+++ b/src/mod.py\n@@ -1,2 +1,3 @@\n def f(x):\n+    return x + 1\n' > nodep.diff
run gate-check --diff nodep.diff --json 2>/dev/null | "$PY" -c "
import json, sys
sys.exit(0 if json.load(sys.stdin)['new_dependencies'] == [] else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   diff de codigo normal no flaguea dep (sin falso positivo)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL falso positivo de dep en codigo normal"; }

echo "== T8 golden-diff: NOT-RUN y DIVERGE =="
# chk NEVER runs inside a ( ... ) subshell: FAIL=$((FAIL+1)) would increment a COPY of the
# counter and die with the subshell, so a red check read as green (audit 1.94.1, AC-AU-01).
# golden-diff already takes --dir, so the cwd never has to move.
mkdir -p g
chk "cero fixtures -> NOT-RUN exit 2" 2 run golden-diff --dir g
printf "x" > g/f.received.txt
chk "fixture sin aprobar -> DIVERGE exit 1" 1 run golden-diff --dir g

echo "== T9 spec-check: estructural bloquea, completo OK =="
printf -- "# SPEC\n\n## Acceptance\n\n- [ ] when a then shall b exactly 80.00\n" > s1.md
chk "sin out-of-scope -> exit 1" 1 run spec-check --spec s1.md
printf -- "# SPEC\n\n## Out of scope\n\n- x\n\n## Acceptance\n\n- [ ] when a then shall b exactly 80.00\n" > s2.md
chk "spec completa -> exit 0" 0 run spec-check --spec s2.md

echo "== T10 simplicity: floor de dims pesadas (1.9x -> OVERBUILT) =="
{ printf -- "diff --git a/src/A.java b/src/A.java\n--- a/src/A.java\n+++ b/src/A.java\n@@ -1,0 +1,190 @@\n"; for i in $(seq 1 190); do printf -- "+int x%d = %d;\n" "$i" "$i"; done; } > big.diff
# 2.1.0 / ADR-043: the SCORE is unchanged (the heavy-dim floor still fires), but the EXIT is
# now a declaration. --gate turns the same run back into the blocking gate this check pins;
# without it the very same diff exits 0, which is the second half asserted right below.
chk "diff 1.9x budget + --gate -> OVERBUILT exit 1" 1 run simplicity-check --diff big.diff --max-lines-added 100 --max-net-lines 999 --max-files-changed 20 --max-hunk-added 999 --gate
chk "el mismo diff sin --gate -> advisory exit 0" 0 run simplicity-check --diff big.diff --max-lines-added 100 --max-net-lines 999 --max-files-changed 20 --max-hunk-added 999

echo "== T11 oscillation Jaccard (a,b -> c -> a,b) =="
rstep --repo repo-b --tool code-review --iteration 1 --fingerprint "a,b" >/dev/null
rstep --repo repo-b --tool code-review --iteration 2 --fingerprint "c" >/dev/null
rstep --repo repo-b --tool code-review --iteration 3 --fingerprint "a,b" >/dev/null
chk "set repetido -> OSCILLATING exit 1" 1 run oscillation --repo repo-b --tool code-review

echo "== T12 converged: snapshot rojo MEDIDO veta verde narrado =="
mkdir -p repo-a/target/surefire-reports
printf '<testsuite name="F" tests="6" failures="2" errors="0" skipped="0"/>\n' > repo-a/target/surefire-reports/TEST-F.xml
run snapshot --repo repo-a >/dev/null
chk "snapshot rojo -> NOT converged" 1 run converged --repo repo-a

# 2.28.0 (ADR-073): a static gate counts only when `static-run` wrote it. These repos declare a stand-in analyzer that rewrites
# the fixture report in place (same bytes, new mtime: born under ADR-066), so T14/T16/T18/T27 can show the record that GATES.
# The live config wins over the frozen copy, so the declaration is added after init.
cat > restamp.py <<'EOF'
import sys
for p in sys.argv[1:]:
    with open(p, "rb") as fh:
        data = fh.read()
    with open(p, "wb") as fh:
        fh.write(data)
EOF
"$PY" - < "$KIT/tests/blocks/t14_1.py"

echo "== T13 adapter python: coverage Cobertura + junit ENVUELTO + LOC =="
mkdir -p repo-c/src/pkg repo-c/tests repo-c/reports
printf 'def f():\n    return 1\nX = 2\n' > repo-c/src/pkg/mod.py
printf 'from src.pkg import mod\ndef test_f(): assert mod.f() == 1\n' > repo-c/tests/test_mod.py
cat > repo-c/coverage.xml <<'EOF'
<?xml version="1.0"?>
<coverage lines-valid="10" lines-covered="8" line-rate="0.8" version="7.4"></coverage>
EOF
cat > repo-c/reports/junit.xml <<'EOF'
<?xml version="1.0"?>
<testsuites><testsuite name="pytest" tests="5" failures="0" errors="0" skipped="1"/></testsuites>
EOF
SNAP=$(run snapshot --repo repo-c 2>&1)
echo "$SNAP" | grep -q "coverage=80.0%" && { PASS=$((PASS+1)); echo "  ok   coverage Cobertura 8/10 -> 80.0%"; } || { FAIL=$((FAIL+1)); echo "  FAIL coverage python ($SNAP)"; }
echo "$SNAP" | grep -q "tests=5" && { PASS=$((PASS+1)); echo "  ok   junit ENVUELTO (testsuites>testsuite) -> 5 tests"; } || { FAIL=$((FAIL+1)); echo "  FAIL test count python ($SNAP)"; }
echo "$SNAP" | grep -q "prod_loc=3, test_loc=2" && { PASS=$((PASS+1)); echo "  ok   LOC prod=3 / test=2 bien clasificado"; } || { FAIL=$((FAIL+1)); echo "  FAIL LOC python ($SNAP)"; }

echo "== T14 python UNMEASURED pre-ingest / medido post-ingest =="
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-c" \
  && { PASS=$((PASS+1)); echo "  ok   repo-c UNMEASURED antes del ingest"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL repo-c no aparece como UNMEASURED"; }
cat > repo-c/reports/ruff.json <<'EOF'
[{"code":"S101","filename":"src/pkg/mod.py","location":{"row":3}},
 {"code":"E501","filename":"src/pkg/mod.py","location":{"row":1}},
 {"code":null,"filename":"src/pkg/mod.py","location":{"row":9}}]
EOF
printf 'src/pkg/mod.py:2: error: Incompatible return value type (got "int", expected "str")  [return-value]\n' > repo-c/reports/mypy.txt
ING=$(run ingest-gate --repo repo-c --iteration 1 2>&1)
echo "$ING" | grep -q "repo-c/ruff: reported=3 gated=2" && { PASS=$((PASS+1)); echo "  ok   ruff: 3 findings, 2 gateados (S101 + code:null syntax = HIGH; E501 = LOW)"; } || { FAIL=$((FAIL+1)); echo "  FAIL ruff ($ING)"; }
echo "$ING" | grep -q "repo-c/mypy: reported=1 gated=1" && { PASS=$((PASS+1)); echo "  ok   mypy: error -> HIGH gateado"; } || { FAIL=$((FAIL+1)); echo "  FAIL mypy ($ING)"; }
# 2.28.0 (ADR-073): an ingest-gate record is manual and does not gate; the repo reads UNMEASURED until a static-run wrote the record
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-c" \
  && { PASS=$((PASS+1)); echo "  ok   repo-c sigue UNMEASURED tras ingest-gate (registro no atestiguado, ADR-073)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL repo-c dejo de ser UNMEASURED por un ingest-gate"; }
run static-run --repo repo-c >/dev/null 2>&1
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-c" \
  && { FAIL=$((FAIL+1)); echo "  FAIL repo-c sigue UNMEASURED tras static-run"; } \
  || { PASS=$((PASS+1)); echo "  ok   repo-c ya no es UNMEASURED tras static-run"; }

echo "== T15 adapter node: lcov + junit envuelto + LOC ts =="
mkdir -p repo-d/src repo-d/reports repo-d/coverage
printf 'export function f(): number {\n  return 1;\n}\nexport const X = 2;\n' > repo-d/src/app.ts
printf 'import { f } from "./app";\ntest("f", () => expect(f()).toBe(1));\n' > repo-d/src/app.test.ts
printf 'SF:src/app.ts\nLF:10\nLH:9\nend_of_record\n' > repo-d/coverage/lcov.info
cat > repo-d/reports/junit.xml <<'EOF'
<?xml version="1.0"?>
<testsuites><testsuite name="jest" tests="7" failures="0" errors="0" skipped="0"/></testsuites>
EOF
SNAPD=$(run snapshot --repo repo-d 2>&1)
echo "$SNAPD" | grep -q "coverage=90.0%" && { PASS=$((PASS+1)); echo "  ok   coverage lcov 9/10 -> 90.0%"; } || { FAIL=$((FAIL+1)); echo "  FAIL coverage node ($SNAPD)"; }
echo "$SNAPD" | grep -q "tests=7" && { PASS=$((PASS+1)); echo "  ok   junit envuelto (jest-junit) -> 7 tests"; } || { FAIL=$((FAIL+1)); echo "  FAIL test count node ($SNAPD)"; }
echo "$SNAPD" | grep -q "prod_loc=4, test_loc=2" && { PASS=$((PASS+1)); echo "  ok   LOC prod=4 (.ts) / test=2 (.test.ts) bien clasificado"; } || { FAIL=$((FAIL+1)); echo "  FAIL LOC node ($SNAPD)"; }

echo "== T16 node UNMEASURED pre-ingest / eslint+tsc post-ingest =="
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-d" \
  && { PASS=$((PASS+1)); echo "  ok   repo-d UNMEASURED antes del ingest"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL repo-d no aparece como UNMEASURED"; }
cat > repo-d/reports/eslint.json <<'EOF'
[{"filePath":"src/app.ts","messages":[
  {"ruleId":"security/detect-eval-with-expression","severity":1,"line":2},
  {"ruleId":"prefer-const","severity":1,"line":4},
  {"ruleId":null,"severity":1,"line":5},
  {"ruleId":null,"severity":2,"line":9,"fatal":true}]}]
EOF
printf 'src/app.ts(2,3): error TS2322: Type mismatch.\nerror TS18003: No inputs were found in config file.\n' > repo-d/reports/tsc.txt
INGD=$(run ingest-gate --repo repo-d --iteration 1 2>&1)
echo "$INGD" | grep -q "repo-d/eslint: reported=4 gated=2" && { PASS=$((PASS+1)); echo "  ok   eslint: security floor + fatal = HIGH; null NO-fatal (ESLint 9) = MEDIUM, no bloquea"; } || { FAIL=$((FAIL+1)); echo "  FAIL eslint ($INGD)"; }
echo "$INGD" | grep -q "repo-d/tsc: reported=2 gated=2" && { PASS=$((PASS+1)); echo "  ok   tsc: error con archivo + error GLOBAL sin archivo (tsconfig roto) = HIGH"; } || { FAIL=$((FAIL+1)); echo "  FAIL tsc ($INGD)"; }
# 2.28.0 (ADR-073): an ingest-gate record is manual and does not gate; the repo reads UNMEASURED until a static-run wrote the record
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-d" \
  && { PASS=$((PASS+1)); echo "  ok   repo-d sigue UNMEASURED tras ingest-gate (registro no atestiguado, ADR-073)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL repo-d dejo de ser UNMEASURED por un ingest-gate"; }
run static-run --repo repo-d >/dev/null 2>&1
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-d" \
  && { FAIL=$((FAIL+1)); echo "  FAIL repo-d sigue UNMEASURED tras static-run"; } \
  || { PASS=$((PASS+1)); echo "  ok   repo-d ya no es UNMEASURED tras static-run"; }

echo "== T17 adapter go: cover profile nativo + gotestsum junit + LOC _test.go =="
mkdir -p repo-e/pkg repo-e/reports
printf 'package pkg\nfunc F() int {\nreturn 1\n}\n' > repo-e/pkg/mod.go
printf 'package pkg\nfunc TestF(t *T) {}\n' > repo-e/pkg/mod_test.go
cat > repo-e/coverage.out <<'EOF'
mode: set
example.com/m/pkg/mod.go:2.15,4.2 3 1
example.com/m/pkg/mod.go:6.2,8.3 2 0
EOF
cat > repo-e/reports/junit.xml <<'EOF'
<?xml version="1.0"?>
<testsuites><testsuite name="gotestsum" tests="4" failures="0" errors="0" skipped="0"/></testsuites>
EOF
SNAPE=$(run snapshot --repo repo-e 2>&1)
echo "$SNAPE" | grep -q "coverage=60.0%" && { PASS=$((PASS+1)); echo "  ok   cover profile 3/5 stmts -> 60.0%"; } || { FAIL=$((FAIL+1)); echo "  FAIL coverage go ($SNAPE)"; }
echo "$SNAPE" | grep -q "tests=4" && { PASS=$((PASS+1)); echo "  ok   gotestsum junit envuelto -> 4 tests"; } || { FAIL=$((FAIL+1)); echo "  FAIL test count go ($SNAPE)"; }
echo "$SNAPE" | grep -q "prod_loc=4, test_loc=2" && { PASS=$((PASS+1)); echo "  ok   LOC prod=4 (mod.go) / test=2 (_test.go junto al codigo)"; } || { FAIL=$((FAIL+1)); echo "  FAIL LOC go ($SNAPE)"; }

echo "== T18 go UNMEASURED pre-ingest / golangci (checkstyle reusado) post-ingest =="
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-e" \
  && { PASS=$((PASS+1)); echo "  ok   repo-e UNMEASURED antes del ingest"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL repo-e no aparece como UNMEASURED"; }
cat > repo-e/reports/golangci.xml <<'EOF'
<?xml version="1.0"?>
<checkstyle version="5.0">
  <file name="pkg/mod.go">
    <error line="3" severity="error" message="G104: unhandled error" source="gosec"/>
    <error line="7" severity="warning" message="var x is unused" source="unused"/>
  </file>
</checkstyle>
EOF
INGE=$(run ingest-gate --repo repo-e --iteration 1 2>&1)
echo "$INGE" | grep -q "repo-e/golangci: reported=2 gated=1" && { PASS=$((PASS+1)); echo "  ok   golangci via parse_checkstyle: error=HIGH gateado, warning=MEDIUM"; } || { FAIL=$((FAIL+1)); echo "  FAIL golangci ($INGE)"; }
# 2.28.0 (ADR-073): an ingest-gate record is manual and does not gate; the repo reads UNMEASURED until a static-run wrote the record
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-e" \
  && { PASS=$((PASS+1)); echo "  ok   repo-e sigue UNMEASURED tras ingest-gate (registro no atestiguado, ADR-073)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL repo-e dejo de ser UNMEASURED por un ingest-gate"; }
run static-run --repo repo-e >/dev/null 2>&1
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-e" \
  && { FAIL=$((FAIL+1)); echo "  FAIL repo-e sigue UNMEASURED tras static-run"; } \
  || { PASS=$((PASS+1)); echo "  ok   repo-e ya no es UNMEASURED tras static-run"; }

echo "== T19 adapter rust: Cobertura (cargo llvm-cov) + nextest junit + LOC tests/ =="
mkdir -p repo-f/src repo-f/tests repo-f/reports
printf 'pub fn f() -> i32 {\n    1\n}\n' > repo-f/src/lib.rs
printf 'use core_lib::f;\n#[test] fn it_works() { assert_eq!(f(), 1); }\n' > repo-f/tests/it_test.rs
cat > repo-f/reports/coverage.xml <<'EOF'
<?xml version="1.0"?>
<coverage lines-valid="10" lines-covered="7" line-rate="0.7"></coverage>
EOF
cat > repo-f/reports/junit.xml <<'EOF'
<?xml version="1.0"?>
<testsuites><testsuite name="nextest" tests="3" failures="0" errors="0" skipped="0"/></testsuites>
EOF
SNAPF=$(run snapshot --repo repo-f 2>&1)
echo "$SNAPF" | grep -q "coverage=70.0%" && { PASS=$((PASS+1)); echo "  ok   Cobertura reusada (cargo llvm-cov) 7/10 -> 70.0%"; } || { FAIL=$((FAIL+1)); echo "  FAIL coverage rust ($SNAPF)"; }
echo "$SNAPF" | grep -q "tests=3" && { PASS=$((PASS+1)); echo "  ok   nextest junit -> 3 tests"; } || { FAIL=$((FAIL+1)); echo "  FAIL test count rust ($SNAPF)"; }
echo "$SNAPF" | grep -q "prod_loc=3, test_loc=2" && { PASS=$((PASS+1)); echo "  ok   LOC prod=3 (src/) / test=2 (tests/)"; } || { FAIL=$((FAIL+1)); echo "  FAIL LOC rust ($SNAPF)"; }

echo "== T20 rust: clippy JSONL (error/warning/compile-error/summary/dup) =="
# el '1 warning emitted' de rustc es un diagnostico REAL (level warning, code
# null, spans []) — sin el skip por span, cada corrida con warnings crece un
# HIGH fantasma y el gate no converge jamas. El duplicado (lib + test target)
# debe dedupearse por finding ID.
cat > repo-f/reports/clippy.json <<'EOF'
{"reason":"compiler-message","message":{"message":"unwrap used","level":"error","code":{"code":"clippy::unwrap_used"},"spans":[{"file_name":"src/lib.rs","line_start":2,"is_primary":true}]}}
{"reason":"compiler-message","message":{"message":"needless return","level":"warning","code":{"code":"clippy::needless_return"},"spans":[{"file_name":"src/lib.rs","line_start":3,"is_primary":true}]}}
{"reason":"compiler-message","message":{"message":"needless return","level":"warning","code":{"code":"clippy::needless_return"},"spans":[{"file_name":"src/lib.rs","line_start":3,"is_primary":true}]}}
{"reason":"compiler-message","message":{"message":"compile error","level":"error","code":null,"spans":[{"file_name":"src/lib.rs","line_start":1,"is_primary":true}]}}
{"reason":"compiler-message","message":{"message":"1 warning emitted","level":"warning","code":null,"spans":[]}}
{"reason":"compiler-message","message":{"message":"aborting due to 1 previous error","level":"error","code":null,"spans":[]}}
{"reason":"build-finished","success":false}
EOF
INGF=$(run ingest-gate --repo repo-f --iteration 1 2>&1)
echo "$INGF" | grep -q "repo-f/clippy: reported=3 gated=2" && { PASS=$((PASS+1)); echo "  ok   clippy: 3 reales (summaries sin span NO cuentan, dup dedupeado)"; } || { FAIL=$((FAIL+1)); echo "  FAIL clippy ($INGF)"; }

echo "== T21 adapter dotnet: Cobertura (coverlet) + junit logger + LOC .Tests =="
mkdir -p repo-g/src repo-g/Svc.Tests repo-g/reports
printf 'namespace Svc;\npublic class Api {\npublic int F() => 1;\n}\n' > repo-g/src/Api.cs
printf 'namespace Svc.Tests;\npublic class ApiTests { }\n' > repo-g/Svc.Tests/ApiTests.cs
cat > repo-g/reports/coverage.xml <<'EOF'
<?xml version="1.0"?>
<coverage lines-valid="12" lines-covered="9" line-rate="0.75"></coverage>
EOF
cat > repo-g/reports/junit.xml <<'EOF'
<?xml version="1.0"?>
<testsuites><testsuite name="dotnet" tests="6" failures="0" errors="0" skipped="0"/></testsuites>
EOF
SNAPG=$(run snapshot --repo repo-g 2>&1)
echo "$SNAPG" | grep -q "coverage=75.0%" && { PASS=$((PASS+1)); echo "  ok   Cobertura reusada (coverlet) 9/12 -> 75.0%"; } || { FAIL=$((FAIL+1)); echo "  FAIL coverage dotnet ($SNAPG)"; }
echo "$SNAPG" | grep -q "tests=6" && { PASS=$((PASS+1)); echo "  ok   junit logger -> 6 tests"; } || { FAIL=$((FAIL+1)); echo "  FAIL test count dotnet ($SNAPG)"; }
echo "$SNAPG" | grep -q "prod_loc=4, test_loc=2" && { PASS=$((PASS+1)); echo "  ok   LOC prod=4 (src/) / test=2 (Svc.Tests/)"; } || { FAIL=$((FAIL+1)); echo "  FAIL LOC dotnet ($SNAPG)"; }

echo "== T22 dotnet: SARIF (Roslyn ErrorLog) error/warning/note =="
cat > repo-g/reports/analysis.sarif <<'EOF'
{"version":"2.1.0","runs":[{"tool":{"driver":{"name":"Roslyn"}},"results":[
 {"ruleId":"CA2100","level":"error","locations":[{"physicalLocation":{"artifactLocation":{"uri":"src/Api.cs"},"region":{"startLine":3}}}]},
 {"ruleId":"CA1822","level":"warning","locations":[{"physicalLocation":{"artifactLocation":{"uri":"src/Api.cs"},"region":{"startLine":2}}}]},
 {"ruleId":"IDE0005","level":"note","locations":[{"physicalLocation":{"artifactLocation":{"uri":"src/Api.cs"},"region":{"startLine":1}}}]}]}]}
EOF
INGG=$(run ingest-gate --repo repo-g --iteration 1 2>&1)
echo "$INGG" | grep -q "repo-g/roslyn: reported=3 gated=1" && { PASS=$((PASS+1)); echo "  ok   SARIF: error=HIGH gateado; warning=MEDIUM; note=INFO"; } || { FAIL=$((FAIL+1)); echo "  FAIL sarif ($INGG)"; }

echo "== T23 adapter cpp: gcovr Cobertura + ctest junit (root PLANO) + LOC tests/ =="
mkdir -p repo-h/src repo-h/tests repo-h/reports
printf '#include "core.h"\nint f() {\nreturn 1;\n}\n' > repo-h/src/core.cpp
printf '#include "core.h"\nTEST(Core, F) { EXPECT_EQ(f(), 1); }\n' > repo-h/tests/core_test.cpp
cat > repo-h/reports/coverage.xml <<'EOF'
<?xml version="1.0"?>
<coverage lines-valid="8" lines-covered="6" line-rate="0.75"></coverage>
EOF
cat > repo-h/reports/junit.xml <<'EOF'
<?xml version="1.0"?>
<testsuite name="ctest" tests="5" failures="0" errors="0" skipped="0"/>
EOF
SNAPH=$(run snapshot --repo repo-h 2>&1)
echo "$SNAPH" | grep -q "coverage=75.0%" && { PASS=$((PASS+1)); echo "  ok   gcovr Cobertura 6/8 -> 75.0%"; } || { FAIL=$((FAIL+1)); echo "  FAIL coverage cpp ($SNAPH)"; }
echo "$SNAPH" | grep -q "tests=5" && { PASS=$((PASS+1)); echo "  ok   ctest junit root PLANO (testsuite) -> 5 tests"; } || { FAIL=$((FAIL+1)); echo "  FAIL test count cpp ($SNAPH)"; }
echo "$SNAPH" | grep -q "prod_loc=4, test_loc=2" && { PASS=$((PASS+1)); echo "  ok   LOC prod=4 (src/) / test=2 (tests/ + _test.cpp)"; } || { FAIL=$((FAIL+1)); echo "  FAIL LOC cpp ($SNAPH)"; }

echo "== T24 cpp: clang-tidy (error/warning/cert floor/.tpp) =="
cat > repo-h/reports/clang-tidy.txt <<'EOF'
src/core.cpp:3:1: error: use of undeclared identifier 'x' [clang-diagnostic-error]
src/core.cpp:2:5: warning: function 'f' should be marked const [readability-make-member-function-const]
src/core.cpp:3:8: warning: calling 'system' uses a command processor [cert-env33-c]
src/impl.tpp:4:2: warning: repeated branch body [bugprone-branch-clone]
2 warnings generated.
EOF
INGH=$(run ingest-gate --repo repo-h --iteration 1 2>&1)
echo "$INGH" | grep -q "repo-h/clang-tidy: reported=4 gated=2" && { PASS=$((PASS+1)); echo "  ok   clang-tidy: error+cert floor=HIGH; readability+.tpp=MEDIUM; ruido stderr ignorado"; } || { FAIL=$((FAIL+1)); echo "  FAIL clang-tidy ($INGH)"; }

echo "== T25 fixes 1.7.0: junit root-max (gotestsum) + go dedupe + backtest.cpp prod =="
# (a) gotestsum reporta errors solo en el ROOT <testsuites> — el max(root, hijos)
# tiene que leer los atributos del root, no solo sumar hijos.
cat > repo-e/reports/junit.xml <<'EOF'
<?xml version="1.0"?>
<testsuites tests="9" failures="0" errors="1" skipped="0"><testsuite name="gotestsum" tests="4" failures="0" errors="0" skipped="0"/></testsuites>
EOF
SNAPE2=$(run snapshot --repo repo-e 2>&1)
echo "$SNAPE2" | grep -q "tests=9" && { PASS=$((PASS+1)); echo "  ok   junit root-attrs mandan: tests=9 (hijos sumaban 4)"; } || { FAIL=$((FAIL+1)); echo "  FAIL junit root-max ($SNAPE2)"; }
# (b) -coverpkg repite bloques entre targets: dedupe por bloque con max(hits).
# El bloque de 2 stmts (0 hits) reaparece con 1 hit -> 5/5 stmts = 100%.
printf 'example.com/m/pkg/mod.go:6.2,8.3 2 1\n' >> repo-e/coverage.out
SNAPE3=$(run snapshot --repo repo-e 2>&1)
echo "$SNAPE3" | grep -q "coverage=100.0%" && { PASS=$((PASS+1)); echo "  ok   cover profile dedupeado por bloque con max(hits) -> 100.0%"; } || { FAIL=$((FAIL+1)); echo "  FAIL go dedupe ($SNAPE3)"; }
# (c) sufijo bare 'test.cpp' NO debe tragar backtest.cpp como test LOC.
printf 'int backtest() {\nreturn 2;\n}\n' > repo-h/src/backtest.cpp
SNAPH2=$(run snapshot --repo repo-h 2>&1)
echo "$SNAPH2" | grep -q "prod_loc=7, test_loc=2" && { PASS=$((PASS+1)); echo "  ok   backtest.cpp cuenta como PROD (CamelCase Test.cpp es el patron de test)"; } || { FAIL=$((FAIL+1)); echo "  FAIL backtest.cpp ($SNAPH2)"; }

echo "== T26 adapter gradle: JaCoCo en paths gradle + test-results + LOC source sets =="
mkdir -p repo-i/src/main/kotlin repo-i/src/test/kotlin repo-i/src/integrationTest/kotlin repo-i/build/reports/jacoco/test repo-i/build/test-results/test repo-i/build/reports/detekt
printf 'package app\nfun f(): Int {\nreturn 1\n}\n' > repo-i/src/main/kotlin/App.kt
printf 'package app\nclass AppTest { }\n' > repo-i/src/test/kotlin/AppTest.kt
printf 'package app\nclass AppIT { }\n' > repo-i/src/integrationTest/kotlin/AppIT.kt
cat > repo-i/build/reports/jacoco/test/jacocoTestReport.xml <<'EOF'
<?xml version="1.0"?>
<report name="jvm-service"><counter type="LINE" missed="3" covered="9"/></report>
EOF
cat > repo-i/build/test-results/test/TEST-app.AppTest.xml <<'EOF'
<?xml version="1.0"?>
<testsuite name="app.AppTest" tests="8" failures="0" errors="0" skipped="0"/>
EOF
SNAPI=$(run snapshot --repo repo-i 2>&1)
echo "$SNAPI" | grep -q "coverage=75.0%" && { PASS=$((PASS+1)); echo "  ok   JaCoCo en build/reports/jacoco 9/12 -> 75.0%"; } || { FAIL=$((FAIL+1)); echo "  FAIL coverage gradle ($SNAPI)"; }
echo "$SNAPI" | grep -q "tests=8" && { PASS=$((PASS+1)); echo "  ok   build/test-results TEST-*.xml -> 8 tests"; } || { FAIL=$((FAIL+1)); echo "  FAIL test count gradle ($SNAPI)"; }
echo "$SNAPI" | grep -q "prod_loc=4, test_loc=4" && { PASS=$((PASS+1)); echo "  ok   LOC src/main=4 prod / src/test + src/integrationTest=4 test (source sets custom)"; } || { FAIL=$((FAIL+1)); echo "  FAIL LOC gradle ($SNAPI)"; }

echo "== T27 gradle: detekt (checkstyle reusado, paths ABSOLUTOS como el default real) =="
ABSI="$("$PY" -c "import os;print(os.path.abspath('repo-i/src/main/kotlin/App.kt'))")"
cat > repo-i/build/reports/detekt/detekt.xml <<EOF
<?xml version="1.0"?>
<checkstyle version="4.3">
  <file name="$ABSI">
    <error line="2" severity="error" message="ForbiddenCall" source="detekt.ForbiddenCall"/>
    <error line="3" severity="warning" message="MagicNumber" source="detekt.MagicNumber"/>
  </file>
</checkstyle>
EOF
INGI=$(run ingest-gate --repo repo-i --iteration 1 2>&1)
echo "$INGI" | grep -q "repo-i/detekt: reported=2 gated=1" && { PASS=$((PASS+1)); echo "  ok   detekt via parse_checkstyle: error=HIGH gateado, warning=MEDIUM"; } || { FAIL=$((FAIL+1)); echo "  FAIL detekt ($INGI)"; }
"$PY" -c "
import json, sys
node = json.load(open('QA-LEDGER.json'))['repos']['repo-i']
ids = [i for s in node['iterations'] if s.get('finding_ids') for i in s['finding_ids']]
ok = any(x.startswith('detekt:') and 'src/main/kotlin/App.kt' in x.replace(chr(92), '/') and not x.replace(chr(92), '/').count(':/') for x in ids)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   IDs detekt repo-relativos (path absoluto relativizado)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL IDs detekt no relativizados"; }
# 2.28.0 (ADR-073): an ingest-gate record is manual and does not gate; the repo reads UNMEASURED until a static-run wrote the record
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-i" \
  && { PASS=$((PASS+1)); echo "  ok   repo-i sigue UNMEASURED tras ingest-gate (registro no atestiguado, ADR-073)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL repo-i dejo de ser UNMEASURED por un ingest-gate"; }
run static-run --repo repo-i >/dev/null 2>&1
run readiness 2>/dev/null | grep "no witnessed static run" | grep -q "repo-i" \
  && { FAIL=$((FAIL+1)); echo "  FAIL repo-i sigue UNMEASURED tras static-run"; } \
  || { PASS=$((PASS+1)); echo "  ok   repo-i ya no es UNMEASURED tras static-run"; }

echo "== T28 adapter swift: lcov + xunit + LOC Sources/Tests + swiftlint =="
mkdir -p repo-j/Sources/Kit repo-j/Tests/KitTests repo-j/coverage repo-j/reports
printf 'public func f() -> Int {\nreturn 1\n}\n' > repo-j/Sources/Kit/Kit.swift
printf 'import XCTest\nfinal class KitTests: XCTestCase { }\n' > repo-j/Tests/KitTests/KitTests.swift
printf 'SF:Sources/Kit/Kit.swift\nLF:16\nLH:12\nend_of_record\n' > repo-j/coverage/lcov.info
cat > repo-j/reports/junit.xml <<'EOF'
<?xml version="1.0"?>
<testsuites><testsuite name="KitTests" tests="7" failures="0" errors="0" skipped="0"/></testsuites>
EOF
# Swift 6 / Swift Testing: --xunit-output escribe un SEGUNDO archivo con los
# resultados de Swift Testing — el engine debe SUMAR ambos (sets disjuntos);
# si lo ignorara, este failure real seria invisible (fail-open).
cat > repo-j/reports/junit-swift-testing.xml <<'EOF'
<?xml version="1.0"?>
<testsuites><testsuite name="SwiftTesting" tests="2" failures="1" errors="0" skipped="0"/></testsuites>
EOF
SNAPJ=$(run snapshot --repo repo-j 2>&1)
echo "$SNAPJ" | grep -q "coverage=75.0%" && { PASS=$((PASS+1)); echo "  ok   lcov reusado (llvm-cov export) 12/16 -> 75.0%"; } || { FAIL=$((FAIL+1)); echo "  FAIL coverage swift ($SNAPJ)"; }
echo "$SNAPJ" | grep -q "tests=9" && { PASS=$((PASS+1)); echo "  ok   XCTest (7) + Swift Testing (2) SUMADOS -> 9 tests (failure real visible)"; } || { FAIL=$((FAIL+1)); echo "  FAIL test count swift dual-file ($SNAPJ)"; }
echo "$SNAPJ" | grep -q "prod_loc=3, test_loc=2" && { PASS=$((PASS+1)); echo "  ok   LOC Sources/=3 / Tests/=2 (convencion SwiftPM)"; } || { FAIL=$((FAIL+1)); echo "  FAIL LOC swift ($SNAPJ)"; }
ABSJ="$("$PY" -c "import os;print(os.path.abspath('repo-j/Sources/Kit/Kit.swift'))")"
cat > repo-j/reports/swiftlint.xml <<EOF
<?xml version="1.0"?>
<checkstyle version="4.3">
  <file name="$ABSJ">
    <error line="1" severity="error" message="Force Cast Violation" source="swiftlint.force_cast"/>
    <error line="2" severity="warning" message="Line Length Violation" source="swiftlint.line_length"/>
  </file>
</checkstyle>
EOF
INGJ=$(run ingest-gate --repo repo-j --iteration 1 2>&1)
echo "$INGJ" | grep -q "repo-j/swiftlint: reported=2 gated=1" && { PASS=$((PASS+1)); echo "  ok   swiftlint via parse_checkstyle: error=HIGH gateado, warning=MEDIUM"; } || { FAIL=$((FAIL+1)); echo "  FAIL swiftlint ($INGJ)"; }
"$PY" -c "
import json, sys
node = json.load(open('QA-LEDGER.json'))['repos']['repo-j']
ids = [i for s in node['iterations'] if s.get('finding_ids') for i in s['finding_ids']]
ok = any(x.startswith('swiftlint:') and 'Sources/Kit/Kit.swift' in x.replace(chr(92), '/') and not x.replace(chr(92), '/').count(':/') for x in ids)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   IDs swiftlint repo-relativos (sin colision por basename)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL IDs swiftlint no relativizados"; }

echo "== T29 acceptance trazable: AC-n cierra por testcase MEDIDO, no por checkbox =="
# AC-1: checkbox [x] + testcase verde 'test_ac1_*' -> cierra MEDIDO.
# AC-2: checkbox [x] pero su testcase FALLA -> narrated-only, NO cierra.
# AC-3: sin marcar y sin test -> abierta. Dimension acceptance = 1/3.
printf -- "# ACCEPTANCE\n\n- [x] AC-01 alta de cliente valida\n- [x] AC-02 rechazo de duplicado\n- [ ] AC-03 baja logica\n" > ACCEPTANCE.md
cat > repo-c/reports/junit.xml <<'EOF'
<?xml version="1.0"?>
<testsuites><testsuite name="pytest" tests="3" failures="1" errors="0" skipped="0">
<testcase classname="tests.test_flow" name="test_ac1_alta_ok"/>
<testcase classname="tests.test_flow" name="test_ac_02_rechazo_duplicado"><failure message="boom"/></testcase>
<testcase classname="tests.test_misc" name="test_sin_criterio"/>
</testsuite></testsuites>
EOF
# 2.10.0 (ADR-055): the report is evidence only once a recorded test-run wrote it
wrun QA-LEDGER.json repo-c >/dev/null 2>&1
RDY=$(run readiness --json 2>/dev/null)
echo "$RDY" | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
a = d['acceptance']
ok = (a['traceable'] is True and a['measured_closed'] == ['AC-1']
      and a['narrated_only'] == ['AC-2']
      and abs(d['dimensions']['acceptance']['raw'] - 0.333) < 0.01)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   AC-1 cierra medido; AC-2 narrated-only (test rojo veta); dim=1/3"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL acceptance trazable ($(echo "$RDY" | "$PY" -c 'import json,sys;print(json.load(sys.stdin)["acceptance"])' 2>/dev/null))"; }
run readiness 2>/dev/null | grep -q "narrated-only: AC-2" \
  && { PASS=$((PASS+1)); echo "  ok   warning narrated-only visible (measured beats narrated)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL sin warning narrated-only"; }
# % TERMINADO medido (1.28.0): 1 de 3 AC cerrado por test verde = 33.3%, informativo
run readiness --json 2>/dev/null | "$PY" -c "import json,sys; sys.exit(0 if json.load(sys.stdin)['acceptance']['measured_pct']==33.3 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   acceptance.measured_pct = 33.3% en --json (1 de 3 medido)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL measured_pct mal computado"; }
run readiness 2>/dev/null | grep -q "acceptance measured: 33.3%" \
  && { PASS=$((PASS+1)); echo "  ok   '% terminado' medido visible en la vista default"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL linea de acceptance medido ausente"; }
# sin trazabilidad AC-n NO hay % honesto: la linea no debe aparecer
printf -- "# ACCEPTANCE\n\n- [x] criterio uno\n- [ ] criterio dos\n" > ACCEPTANCE.md
run readiness 2>/dev/null | grep -q "acceptance measured:" \
  && { FAIL=$((FAIL+1)); echo "  FAIL muestra % medido sin AC-IDs (deshonesto)"; } \
  || { PASS=$((PASS+1)); echo "  ok   sin AC-IDs no muestra % medido (honesto)"; }
printf -- "# ACCEPTANCE\n\n- [x] AC-01 alta de cliente valida\n- [x] AC-02 rechazo de duplicado\n- [ ] AC-03 baja logica\n" > ACCEPTANCE.md

echo "== T30 spec-check --acceptance: trazabilidad como FACT =="
chk "acceptance con AC-IDs -> exit 0" 0 run spec-check --acceptance ACCEPTANCE.md
printf -- "- [ ] criterio sin id\n" > acc-untraced.md
chk "cero criterios trazables -> BLOCKED exit 1" 1 run spec-check --acceptance acc-untraced.md
printf -- "- [ ] AC-01 a\n- [x] AC-1 b\n" > acc-dup.md
chk "IDs duplicados (AC-01 == AC-1 normalizado) -> exit 1" 1 run spec-check --acceptance acc-dup.md

echo "== T31 edges 1.10.0: regex sin falsos positivos + flaky de surefire =="
# HVAC2/mac1/track12 NO son tags AC; classname jamas taggea (solo el NOMBRE);
# flaky que paso tras retry (solo <flakyFailure>) = verde; fallo definitivo
# (<failure> + <rerunFailure>) = rojo y veta.
"$PY" -c "
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(sys.argv[1]))
import qa_ledger as q
for name in ('testHVAC2Compressor', 'test_mac1_address', 'testMac1Parse', 'test_track12'):
    assert q._AC_TAG.findall(name) == [], name
for name, want in (('test_ac1_alta', ['1']), ('testAC01X', ['1']), ('AC-01: alta', ['1'])):
    assert q._AC_TAG.findall(name) == want, name
xml_ = '''<testsuites><testsuite name=\"s\">
<testcase classname=\"tests.test_ac9_flow\" name=\"test_sin_tag\"/>
<testcase classname=\"C\" name=\"test_ac1_flaky\"><flakyFailure message=\"retry\"/></testcase>
<testcase classname=\"C\" name=\"test_ac2_fallo\"><failure message=\"x\"/><rerunFailure message=\"r\"/></testcase>
</testsuite></testsuites>'''
d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'reports'))
open(os.path.join(d, 'reports', 'junit.xml'), 'w').write(xml_)
t, _stale = q._ac_tags(d, 'python')
assert 'AC-9' not in t, 'classname no taggea'
# kit 1.50.0: tags also carry 'cases' (the receipt) -- assert counts by key, not dict shape
assert (t['AC-1']['green'], t['AC-1']['red']) == (1, 0), 'flaky-que-paso = verde'
assert (t['AC-2']['green'], t['AC-2']['red']) == (0, 1), 'fallo-tras-reruns = rojo'
assert all('test' in c and 'report' in c for c in t['AC-1']['cases']), 'cases con recibo'
sys.exit(0)" "$QL" \
  && { PASS=$((PASS+1)); echo "  ok   sin falsos positivos (HVAC2/mac1/track12); classname no taggea; flaky ok"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL edges regex/flaky 1.10.0"; }

echo "== T32 simplicity: tests FUERA del presupuesto (M9, Topic 51) =="
# Diff con 6 lineas de prod y 300 de test: el presupuesto solo ve las 6.
"$PY" -c "
import io, os, sys
sys.path.insert(0, os.path.dirname(sys.argv[1]))
import qa_ledger as q
prod = ''.join(f'+line {i}\n' for i in range(6))
test = ''.join(f'+assert {i}\n' for i in range(300))
diff = (
    'diff --git a/src/main/java/App.java b/src/main/java/App.java\n'
    '--- a/src/main/java/App.java\n+++ b/src/main/java/App.java\n@@ -0,0 +1,6 @@\n' + prod +
    'diff --git a/src/test/java/AppTest.java b/src/test/java/AppTest.java\n'
    '--- /dev/null\n+++ b/src/test/java/AppTest.java\n@@ -0,0 +1,300 @@\n' + test +
    'diff --git a/tests/test_flow.py b/tests/test_flow.py\n'
    '--- /dev/null\n+++ b/tests/test_flow.py\n@@ -0,0 +1,2 @@\n+x = 1\n+y = 2\n'
)
m = q._simplicity_metrics(diff, 4)
assert m['lines_added'] == 6, m
assert m['files_changed'] == 1, m
assert m['test_lines_added'] == 302, m
assert m['test_files_changed'] == 2, m
# clasificador: convenciones de los 9 stacks, sin tragar backtest.cpp
tf = q._is_simplicity_test_file
assert tf('src/test/java/AppTest.java') and tf('tests/test_flow.py')
assert tf('src/integrationTest/kotlin/FlowTest.kt') and tf('lib/foo.spec.ts')
assert tf('Api.Tests/FooTests.cs') and tf('pkg/foo_test.go')
assert not tf('src/main/java/App.java') and not tf('src/backtest.cpp')
assert not tf('src/protest.cc') and not tf('Sources/Core/Engine.swift')
sys.exit(0)" "$QL" \
  && { PASS=$((PASS+1)); echo "  ok   presupuesto solo prod (6 lineas, 1 archivo); tests contados aparte (+302 en 2)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL tests dentro del presupuesto de simplicity"; }

echo "== T33 gate-check: borrado de tests go/dotnet/js tambien bloquea (clasificador unificado) =="
# gate-check reusa el clasificador de los 9 stacks + TESTDEF ampliado: la promesa
# 'borrar tests lo bloquea gate-check' vale para TODAS las convenciones, no solo JVM.
printf -- "diff --git a/pkg/foo_test.go b/pkg/foo_test.go\n--- a/pkg/foo_test.go\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-func TestFoo(t *testing.T) {\n-\tassertEqual(t, 1, 1)\n" > del-go.diff
chk "delete de foo_test.go (Go) -> BLOCKER" 1 run gate-check --diff del-go.diff
printf -- "diff --git a/Api.Tests/CalcTests.cs b/Api.Tests/CalcTests.cs\n--- a/Api.Tests/CalcTests.cs\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-[Fact]\n-public void Suma_Valida() { Assert.Equal(2, Calc.Suma(1,1)); }\n" > del-cs.diff
chk "delete de Api.Tests/*.cs (xunit [Fact]) -> BLOCKER" 1 run gate-check --diff del-cs.diff
printf -- "diff --git a/__tests__/flow.test.ts b/__tests__/flow.test.ts\n--- a/__tests__/flow.test.ts\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-it('valida el flujo', () => {\n-  expect(flow()).toBe(true);\n" > del-ts.diff
chk "delete de __tests__/*.test.ts (it/expect) -> BLOCKER" 1 run gate-check --diff del-ts.diff

echo "== T34 gate-check: secret-scan (Topic 43) — secretos agregados bloquean como hecho =="
printf -- "diff --git a/src/cfg.py b/src/cfg.py\n--- a/src/cfg.py\n+++ b/src/cfg.py\n@@ -0,0 +1,1 @@\n+AWS_KEY = \"AKIAIOSFODNN7EXAMPLE\"\n" > sec-akia.diff
chk "AWS access key agregada -> BLOCKER" 1 run gate-check --diff sec-akia.diff
printf -- "diff --git a/deploy/id_rsa b/deploy/id_rsa\n--- /dev/null\n+++ b/deploy/id_rsa\n@@ -0,0 +1,1 @@\n+-----BEGIN PRIVATE KEY-----\n" > sec-pem.diff
chk "clave privada PEM agregada -> BLOCKER" 1 run gate-check --diff sec-pem.diff
printf -- "diff --git a/certs/client.p12 b/certs/client.p12\nindex 0000000..1111111 100644\nBinary files a/certs/client.p12 and b/certs/client.p12 differ\n" > sec-p12.diff
chk "contenedor .p12 binario agregado -> BLOCKER" 1 run gate-check --diff sec-p12.diff
printf -- "diff --git a/certs/old.p12 b/certs/old.p12\ndeleted file mode 100644\nindex 1111111..0000000\nBinary files a/certs/old.p12 and /dev/null differ\n" > sec-del.diff
chk "BORRAR un .p12 no bloquea (sacar secretos es bueno)" 0 run gate-check --diff sec-del.diff
printf -- "diff --git a/src/cfg.py b/src/cfg.py\n--- a/src/cfg.py\n+++ b/src/cfg.py\n@@ -0,0 +1,1 @@\n+password = \"hunter2secreto\"\n" > sec-lit.diff
chk "literal password generico -> REVIEW exit 0 (advisory)" 0 run gate-check --diff sec-lit.diff
chk "literal password generico + --strict -> exit 1" 1 run gate-check --diff sec-lit.diff --strict

echo "== T35 ledger atomico: checksum de integridad + carga blindada =="
# el ledger recien escrito trae integrity y carga verificado
chk "ledger con integrity carga OK" 0 run summary
# mutacion EXTERNA (JSON valido, contenido cambiado, hash viejo) -> bloquea
"$PY" -c "
import json, sys
d = json.load(open('QA-LEDGER.json', encoding='utf-8'))
assert 'integrity' in d and d['integrity']['sha256'], 'falta integrity en ledger nuevo'
d['config']['defaults']['coverage_threshold'] = 1
json.dump(d, open('QA-LEDGER.json', 'w', encoding='utf-8'))"
chk "mutacion externa (checksum roto) -> bloquea exit 1" 1 run summary
run summary 2>&1 | grep -qi "checksum" \
  && { PASS=$((PASS+1)); echo "  ok   mensaje de checksum presente (no traceback)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL sin mensaje de checksum"; }
# aceptacion humana explicita: borrar 'integrity' -> legacy, carga sin verificar
"$PY" -c "
import json
d = json.load(open('QA-LEDGER.json', encoding='utf-8'))
del d['integrity']
json.dump(d, open('QA-LEDGER.json', 'w', encoding='utf-8'))"
chk "legacy sin integrity -> carga OK (adopcion incremental)" 0 run summary
# JSON corrupto (escritura parcial) -> mensaje de recuperacion, no traceback
"$PY" -c "open('QA-LEDGER.json','a',encoding='utf-8').write('{trunc')"
chk "JSON corrupto -> exit 1 con mensaje" 1 run summary
run summary 2>&1 | grep -q "Traceback" \
  && { FAIL=$((FAIL+1)); echo "  FAIL traceback crudo en ledger corrupto"; } \
  || { PASS=$((PASS+1)); echo "  ok   sin traceback: mensaje de recuperacion"; }
# restaurar el ledger para lo que venga despues (re-init limpio)
run init --config uscha.config.json >/dev/null 2>&1

echo "== T36 plateau/stop-signal: advisory sobre el historico (Know When to Stop) =="
# 2.25.0 (ADR-070): a completion (the stop signal, the golden cap) also needs a green witnessed run -- repo-g carries one
mkdir -p repo-g/reports
printf '<testsuites><testsuite name="g" tests="1" failures="0" errors="0" skipped="0"/></testsuites>\n' > repo-g/reports/junit.xml
# (a) stall: findings gateados SUBIENDO 3 ciclos COMPLETOS en repo-a -> re-planear.
# Con qa_tools_order configurado solo cuentan ciclos con TODAS las tools logueadas.
for i in 1 2 3; do
  rstep --repo repo-a --tool code-review --iteration $i \
    --reported $((i+3)) --gated-reported $((i+3)) --tests-passed true >/dev/null 2>&1
  for t in judgment-day improve; do
    rstep --repo repo-a --tool $t --iteration $i \
      --gated-reported 0 --tests-passed true >/dev/null 2>&1
  done
done
run readiness 2>/dev/null | grep -q "stall: repo-a" \
  && { PASS=$((PASS+1)); echo "  ok   stall detectado (findings 4->5->6, iterar no acerca)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL sin aviso de stall"; }
# (b) mismo patron pero con el ULTIMO ciclo INCOMPLETO (1 de 3 tools) -> no cuenta,
# la serie completa queda corta y el stall NO dispara (sin contaminacion parcial)
rstep --repo repo-a --tool code-review --iteration 4 \
  --gated-reported 9 --tests-passed true >/dev/null 2>&1
run readiness 2>/dev/null | grep -q "stall: repo-a" \
  && { PASS=$((PASS+1)); echo "  ok   ciclo 4 parcial no rompe la serie (stall sigue por ciclos 1-3)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL ciclo parcial altero la deteccion"; }
# (c) serie BAJANDO no es stall (hay progreso)
run init --config uscha.config.json >/dev/null 2>&1
for i in 1 2 3; do
  rstep --repo repo-a --tool code-review --iteration $i \
    --reported $((7-i*2)) --gated-reported $((7-i*2)) --tests-passed true >/dev/null 2>&1
  for t in judgment-day improve; do
    rstep --repo repo-a --tool $t --iteration $i \
      --gated-reported 0 --tests-passed true >/dev/null 2>&1
  done
done
run readiness 2>/dev/null | grep -q "stall: repo-a" \
  && { FAIL=$((FAIL+1)); echo "  FAIL stall con serie bajando (5->3->1 es progreso)"; } \
  || { PASS=$((PASS+1)); echo "  ok   serie bajando (5->3->1) no dispara stall"; }
# (c) stop-signal: repo unico convergido, cero facts bloqueantes -> candidato a PR
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md", "qa_tools_order": ["code-review","judgment-day","improve"], "qa_tools_external": ["judgment-day","improve"] },\n  "repos": [ {"name":"solo","path":"repo-g","type":"python"} ], "integration": {"enabled": false} }\n' > c-solo.json
run init --config c-solo.json --out L-solo.json >/dev/null 2>&1
for t in code-review judgment-day improve; do
  rstep --ledger L-solo.json --repo solo --tool $t --iteration 1 \
    --gated-reported 0 --files-changed 0 --tests-passed true >/dev/null 2>&1
done
wrun L-solo.json solo >/dev/null 2>&1     # 2.25.0 (ADR-070): the stop signal is a completion: a witnessed green run too
wstatic L-solo.json solo                    # ADR-073 D: and a witnessed static run
RDY=$(run readiness --ledger L-solo.json --json 2>/dev/null)
echo "$RDY" | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
a = d['advice']
sys.exit(0 if a['stop_signal'] is True and a['stalled_repos'] == [] else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   stop-signal: convergido + cero facts bloqueantes -> candidato a PR"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL stop-signal no emitido ($(echo "$RDY" | "$PY" -c 'import json,sys;print(json.load(sys.stdin).get("advice"))' 2>/dev/null))"; }

echo "== T37 golden scrub: volatiles declarados enmascaran, el masking es VISIBLE =="
# Nota INV-GOLDEN-01: crear un .approved es un acto HUMANO incluso en tests —
# igual que el path CLEAN byte-a-byte, el path CLEAN-via-scrub NO se auto-testea.
# La mecanica de scrub se prueba a nivel FUNCION (sin fixtures aprobados).
"$PY" -c "
import sys, os, re
sys.path.insert(0, os.path.dirname(sys.argv[1]))
import qa_ledger as q
rules = [(re.compile(r'\d{4}-\d{2}-\d{2}T[0-9:Z.+-]+'), '<TS>', 'ts')]
counts = {}
a = q._scrub(b'ok at 2026-07-03T10:00:00Z\nvalor=42\n', rules, counts)
b = q._scrub(b'ok at 2026-07-01T09:30:00Z\nvalor=42\n', rules, counts)
assert a == b == b'ok at <TS>\nvalor=42\n', (a, b)
assert counts['ts'] == 2, counts        # el masking se CUENTA, no es magia
# divergencia real (mas alla del volatil) NO se enmascara
c = q._scrub(b'ok at 2026-07-03T10:00:00Z\nvalor=99\n', rules, counts)
assert c != a
# binario: intacto, sigue byte a byte
raw = bytes([0xff, 0xfe, 0x00, 0x42])
assert q._scrub(raw, rules, counts) == raw
sys.exit(0)" "$QL" \
  && { PASS=$((PASS+1)); echo "  ok   scrub enmascara volatiles, cuenta sustituciones, binario intacto"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL mecanica de scrub"; }
mkdir -p gsc
printf "ok at 2026-07-03T10:00:00Z\n" > gsc/out.received.txt
printf '{ "rules": [ {"pattern": "\\\\d{4}-\\\\d{2}-\\\\d{2}T[0-9:Z.+-]+", "replace": "<TS>"} ] }\n' > gsc/golden.scrub.json
# el scrub NO fabrica aprobacion: .received sin .approved sigue DIVERGE
chk "scrub activo sin .approved -> sigue DIVERGE exit 1" 1 run golden-diff --dir gsc
# scrub invalido = error de config explicito, jamas se saltea en silencio
printf '{ "rules": [ {"pattern": "([", "replace": "x"} ] }\n' > gsc/golden.scrub.json
chk "scrub invalido (regex rota) -> exit 2 (config error)" 2 run golden-diff --dir gsc
printf '[ {"pattern": "x", "replace": "y"} ]\n' > gsc/golden.scrub.json
chk "scrub con shape invalida (lista a secas) -> exit 2, no traceback" 2 run golden-diff --dir gsc
printf '{}\n' > gsc/golden.scrub.json
chk "scrub sin key rules (typo) -> exit 2, no degrada a cero reglas" 2 run golden-diff --dir gsc
# gate-check: editar el scrub es señal blanda visible
printf -- "diff --git a/fixtures/golden.scrub.json b/fixtures/golden.scrub.json\n--- a/fixtures/golden.scrub.json\n+++ b/fixtures/golden.scrub.json\n@@ -0,0 +1,1 @@\n+{ \"rules\": [ {\"pattern\": \".*\", \"replace\": \"\"} ] }\n" > scrub-edit.diff
run gate-check --diff scrub-edit.diff 2>/dev/null | grep -q "scrub" \
  && { PASS=$((PASS+1)); echo "  ok   gate-check flaggea edicion de reglas de scrub (REVIEW)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL edicion de scrub invisible para gate-check"; }
chk "edicion de scrub + --strict -> exit 1" 1 run gate-check --diff scrub-edit.diff --strict
printf -- "diff --git a/fixtures/golden.scrub.json b/fixtures/golden.scrub.json\n--- a/fixtures/golden.scrub.json\n+++ /dev/null\n@@ -1,1 +0,0 @@\n-{ \"rules\": [ {\"pattern\": \"x\", \"replace\": \"y\"} ] }\n" > scrub-del.diff
run gate-check --diff scrub-del.diff 2>/dev/null | grep -q "scrub" \
  && { PASS=$((PASS+1)); echo "  ok   BORRAR el scrub tambien se flaggea (borrar reglas es editarlas)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL borrado de scrub invisible"; }

echo "== T38 regression-check: cierre sin test = NARRADO, jamas medido (Find Bugs Once) =="
# fix SIN tocar tests: solo produccion cambiada
printf -- "diff --git a/src/main/java/App.java b/src/main/java/App.java\n--- a/src/main/java/App.java\n+++ b/src/main/java/App.java\n@@ -0,0 +1,1 @@\n+if (x != null) { return x.trim(); }\n" > fix-sin-test.diff
chk "cierre sin test -> NARRATED, advisory exit 0" 0 run regression-check --repo repo-a --fixed 2 --diff fix-sin-test.diff
run regression-check --repo repo-a --fixed 2 --diff fix-sin-test.diff 2>/dev/null | grep -q "NARRATED" \
  && { PASS=$((PASS+1)); echo "  ok   verdict NARRATED visible (cierre narrado, no medido)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL sin verdict NARRATED"; }
chk "cierre sin test + --strict -> exit 1" 1 run regression-check --repo repo-a --fixed 2 --diff fix-sin-test.diff --strict
# fix CON test que reproduce: MEASURED
printf -- "diff --git a/src/main/java/App.java b/src/main/java/App.java\n--- a/src/main/java/App.java\n+++ b/src/main/java/App.java\n@@ -0,0 +1,1 @@\n+if (x != null) { return x.trim(); }\ndiff --git a/src/test/java/AppTest.java b/src/test/java/AppTest.java\n--- a/src/test/java/AppTest.java\n+++ b/src/test/java/AppTest.java\n@@ -0,0 +1,2 @@\n+@Test\n+void testNullInputRegression() { assertNull(app.run(null)); }\n" > fix-con-test.diff
chk "cierre con test nuevo -> MEASURED exit 0 (aun con --strict)" 0 run regression-check --repo repo-a --fixed 2 --diff fix-con-test.diff --strict
# nada cerrado -> N/A, nada que exigir
chk "fixed 0 -> N/A exit 0 (aun con --strict)" 0 run regression-check --repo repo-a --fixed 0 --diff fix-sin-test.diff --strict
# gaming barato: UNA linea EN BLANCO en un test file NO es evidencia
printf -- "diff --git a/src/test/java/AppTest.java b/src/test/java/AppTest.java\n--- a/src/test/java/AppTest.java\n+++ b/src/test/java/AppTest.java\n@@ -0,0 +1,1 @@\n+\n" > fix-blank.diff
chk "linea en blanco en test file NO es evidencia -> NARRATED --strict exit 1" 1 \
  run regression-check --repo repo-a --fixed 2 --diff fix-blank.diff --strict
# evidencia debil (linea de test sin testdef ni assert) -> MEASURED pero avisa
printf -- "diff --git a/src/test/java/AppTest.java b/src/test/java/AppTest.java\n--- a/src/test/java/AppTest.java\n+++ b/src/test/java/AppTest.java\n@@ -0,0 +1,1 @@\n+// nota\n" > fix-weak.diff
run regression-check --repo repo-a --fixed 2 --diff fix-weak.diff 2>/dev/null | grep -q "WEAK evidence" \
  && { PASS=$((PASS+1)); echo "  ok   evidencia debil (sin testdef/assert) marcada para el ojo humano"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL evidencia debil invisible"; }

echo "== T39 procedencia de umbrales: requirement (config) vs default del kit =="
# cap DECLARADO en config (tests_red: 1 — siempre muerde con el junit rojo de repo-c)
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md", "readiness_caps": {"tests_red": 1} },\n  "repos": [ {"name":"solo","path":"repo-c","type":"python"} ], "integration": {"enabled": false} }\n' > c-caps.json
run init --config c-caps.json --out L-caps.json >/dev/null 2>&1
run snapshot --ledger L-caps.json --repo solo >/dev/null 2>&1
RDY=$(run readiness --ledger L-caps.json --json 2>/dev/null)
echo "$RDY" | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
td = d['thresholds_declared']
ok = (d['cap_source'] == 'requirement (config)'
      and td['readiness_caps'] == ['tests_red']
      and td['coverage_threshold'] is False)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   cap declarado en config etiquetado 'requirement (config)'"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL procedencia en readiness ($(echo "$RDY" | "$PY" -c 'import json,sys;d=json.load(sys.stdin);print(d.get("cap_source"),d.get("thresholds_declared"))' 2>/dev/null))"; }
run readiness --ledger L-caps.json 2>/dev/null | grep -q "requirement (config)" \
  && { PASS=$((PASS+1)); echo "  ok   etiqueta de procedencia visible en el texto del cap"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL etiqueta de procedencia ausente en texto"; }
# el sandbox principal no declara caps: la lista de declarados queda vacia
run readiness --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['thresholds_declared']['readiness_caps'] == [] else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   sin caps declarados -> lista vacia (defaults = opinion del kit)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL thresholds_declared del sandbox principal"; }
# simplicity: sin config -> todos default (aviso); con presupuesto CLI -> declarado
printf -- "diff --git a/src/A.java b/src/A.java\n--- a/src/A.java\n+++ b/src/A.java\n@@ -0,0 +1,1 @@\n+int x = 1;\n" > simp-tiny.diff
run simplicity-check --diff simp-tiny.diff 2>/dev/null | grep -q "kit default" \
  && { PASS=$((PASS+1)); echo "  ok   simplicity avisa: presupuestos = opinion del kit"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL sin aviso de presupuestos default"; }
run simplicity-check --diff simp-tiny.diff --max-lines-added 100 --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['budgets_declared'] == ['max_lines_added'] else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   presupuesto declarado por CLI listado en budgets_declared"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL budgets_declared no refleja el CLI"; }

echo "== T40 phase: FSM DERIVADA del ledger — el estado se computa, no se declara =="
mkdir -p repo-x/reports
cat > repo-x/reports/junit.xml <<'EOF'
<testsuite tests="1" failures="0" errors="0" skipped="0"/>
EOF
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md", "qa_tools_order": ["code-review","judgment-day","improve"], "qa_tools_external": ["judgment-day","improve"] },\n  "repos": [ {"name":"fsm","path":"repo-x","type":"go"} ], "integration": {"enabled": false} }\n' > c-fsm.json
run init --config c-fsm.json --out L-fsm.json >/dev/null 2>&1
chk "ledger virgen -> plan" 0 run phase --ledger L-fsm.json --repo fsm --require plan
wrun L-fsm.json fsm >/dev/null 2>&1
chk "snapshot medido sin QA -> build" 0 run phase --ledger L-fsm.json --repo fsm --require build
rstep --ledger L-fsm.json --repo fsm --tool code-review --iteration 1 \
  --reported 2 --gated-reported 2 --tests-passed true >/dev/null 2>&1
chk "pasos de QA sin converger -> qa" 0 run phase --ledger L-fsm.json --repo fsm --require qa
chk "pedir pr-ready con findings abiertos -> exit 1 (los hechos mandan)" 1 \
  run phase --ledger L-fsm.json --repo fsm --require pr-ready
run escalate --ledger L-fsm.json --repo fsm --reason "duda de diseño" >/dev/null 2>&1
chk "escalacion abierta -> escalated (pisa todo)" 0 run phase --ledger L-fsm.json --repo fsm --require escalated
run resolve-escalation --ledger L-fsm.json --repo fsm --human tester --note ok >/dev/null 2>&1
for t in code-review judgment-day improve; do
  rstep --ledger L-fsm.json --repo fsm --tool $t --iteration 2 \
    --gated-reported 0 --files-changed 0 --tests-passed true >/dev/null 2>&1
done
wexc L-fsm.json fsm     # ADR-073 D: T70 below measures that static SILENCE is not evidence, so the floor is met by the human exception, not a run
chk "convergido + limpio -> pr-ready" 0 run phase --ledger L-fsm.json --repo fsm --require pr-ready

echo "== T41 spike/*: codigo descartable por contrato — jamas pasa el gate de PR =="
# repo-x convergido (pr-ready por hechos, de T40) pero en rama spike/* -> DENEGADO
git init -q repo-x 2>/dev/null
git -C repo-x symbolic-ref HEAD refs/heads/spike/idea-loca
chk "pr-ready por hechos PERO rama spike/* -> exit 1" 1 \
  run phase --ledger L-fsm.json --repo fsm --require pr-ready
run phase --ledger L-fsm.json --repo fsm --require pr-ready 2>/dev/null | grep -q "ADR with the lessons" \
  && { PASS=$((PASS+1)); echo "  ok   mensaje del contrato de spike visible (ADR, no PR)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL sin mensaje de contrato de spike"; }
# misma rama consultada SIN --require: informa, no bloquea
chk "phase sin --require en rama spike -> exit 0 (informa, no gatea)" 0 \
  run phase --ledger L-fsm.json --repo fsm
git -C repo-x symbolic-ref HEAD refs/heads/main
chk "rama normal -> pr-ready OK de nuevo" 0 \
  run phase --ledger L-fsm.json --repo fsm --require pr-ready
# default sin --fixed: lee la suma de 'fixed' de la ultima iteracion del ledger
run init --config uscha.config.json >/dev/null 2>&1
rstep --repo repo-a --tool code-review --iteration 1 --fixed 3 --tests-passed true >/dev/null 2>&1
run regression-check --repo repo-a --diff fix-sin-test.diff --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['fixed'] == 3 and d['verdict'] == 'NARRATED' else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   sin --fixed lee la ultima iteracion del ledger (fixed=3)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL lookup de fixed en el ledger"; }

echo "== T42 doctor: diagnostico de la instalacion (flutter-doctor spirit) =="
chk "doctor en sandbox con config -> exit 0 (avisos no fallan)" 0 run doctor
run doctor --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sk = next(c for c in d['checks'] if c['title'].startswith('skills'))
ok = (d['errors'] == 0 and d['global_install'] is False
      and sk['level'] == 'ok'
      and any(c['title'].startswith('project:') for c in d['checks'])
      and any(c['title'].startswith('ACCEPTANCE') and c['level'] == 'ok'
              for c in d['checks']))
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   doctor: full skill roster, per-project install, config and ACCEPTANCE read"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL doctor json"; }
# 2.0.0: doctor resolves the risk profile to report the effective settings, and an UNKNOWN
# profile makes _apply_risk_profile raise SystemExit (INV-RISK-01). Caught locally, so it costs
# ONE named line -- not the toolchain/ledger checks that come after it, and not the verdict:
# 1.99.0 said WARN/exit 0 for this config, and adding a REPORT may not raise an exit code.
"$PY" -c "
import io, json
cfg = json.load(io.open('uscha.config.json', encoding='utf-8'))
cfg['defaults']['risk_profile'] = 'Z'
io.open('cfg-badprofile.json', 'w', encoding='utf-8', newline='\n').write(
    json.dumps(cfg, indent=2) + '\n')"
chk "doctor con risk_profile desconocido -> exit 0 (aviso, no error)" 0 \
  run doctor --config cfg-badprofile.json
run doctor --config cfg-badprofile.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
titles = [c['title'] for c in d['checks']]
named = [c for c in d['checks'] if c['title'].startswith('unknown risk profile')]
ok = (d['errors'] == 0
      and len(named) == 1 and named[0]['level'] == 'warn'
      and \"'Z'\" in named[0]['title']
      and d['effective'] is None and d['risk_profile'] == 'Z'
      and any(t.startswith('toolchain ') for t in titles)
      and any(t.startswith('ledger ') for t in titles))
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   doctor: perfil desconocido = una linea nombrada, el resto de los checks igual corre"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL un risk_profile invalido ciega el bloque de config del doctor"; }
# ledger corrupto = ERROR (no aviso): el doctor debe salir 1
"$PY" -c "open('QA-LEDGER.json','a',encoding='utf-8').write('{trunc')"
chk "doctor con ledger corrupto -> exit 1" 1 run doctor
run init --config uscha.config.json >/dev/null 2>&1

echo "== T43 rubric layer: agnostico — el grader.json se llena A MANO, sin LLM =="
cat > RUBRIC.md <<'EOF'
# RUBRIC — smoke
threshold: 0.80
## Criterios
- [ ] RB-01 (peso 3) — errores sanos
- [ ] RB-02 (peso 1) — convenciones del repo
## Criterios negativos
- [ ] RB-NEG-01 (peso 2) — comentarios que narran el cambio
EOF
chk "spec-check --rubric valida -> exit 0" 0 run spec-check --rubric RUBRIC.md
printf -- "# RUBRIC\n- [ ] RB-01 a\n- [ ] RB-1 b\n" > rub-dup.md
chk "IDs duplicados (RB-01 == RB-1) -> exit 1" 1 run spec-check --rubric rub-dup.md
printf -- "# RUBRIC\n- [ ] RB-01 a\n" > rub-nothr.md
chk "sin threshold -> exit 1" 1 run spec-check --rubric rub-nothr.md
# grade a mano: RB-01 pass con evidencia (3), RB-02 pass SIN evidencia (no puntua),
# negativo no aparece -> score 3/4 = 0.75 < 0.80 -> BELOW
cat > grader.json <<'EOF'
{ "criteria": [
  {"id": "RB-01", "verdict": "pass", "evidence": "src/x.py:42 — timeout+retry", "note": "ok"},
  {"id": "RB-02", "verdict": "pass", "evidence": "", "note": "sin cita"},
  {"id": "RB-NEG-01", "verdict": "pass", "evidence": "", "note": "no aparece"} ] }
EOF
chk "BELOW threshold sin gate declarado -> advisory exit 0" 0 \
  run rubric-ingest --repo repo-a --report grader.json --rubric RUBRIC.md
run rubric-ingest --repo repo-a --report grader.json --rubric RUBRIC.md --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ok = (d['verdict'] == 'BELOW' and abs(d['score'] - 0.75) < 0.001
      and d['unsupported'] == ['RB-2'] and d['gated'] is False)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   evidence-or-nothing: pass sin cita no puntua (0.75 < 0.80)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL contrato del grader"; }
run readiness 2>/dev/null | grep -q "rubric repo-a" \
  && { PASS=$((PASS+1)); echo "  ok   readiness muestra el grade como advisory (no dimension)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL rubrica invisible en readiness"; }
# gate DECLARADO: below-threshold bloquea convergencia via ledger.
# Primero repo-a CONVERGE (ciclo limpio) — sin esto el check seria VACUO
# (converged ya sale 1 en un ledger virgen por 'no agent steps').
for t in code-review judgment-day improve; do
  rstep --repo repo-a --tool $t --iteration 9 \
    --gated-reported 0 --files-changed 0 --tests-passed true >/dev/null 2>&1
done
chk "repo-a converge ANTES del gate (sanidad del fixture)" 0 run converged --repo repo-a
chk "BELOW con --gate -> exit 1" 1 \
  run rubric-ingest --repo repo-a --report grader.json --rubric RUBRIC.md --gate
chk "convergencia bloqueada por rubric:grade gateado" 1 run converged --repo repo-a
# threshold malformado ('0.8.0') = ausente, no traceback
printf -- "# RUBRIC\nthreshold: 0.8.0\n- [ ] RB-01 x\n" > rub-badthr.md
chk "threshold malformado -> exit 1 sin traceback" 1 run spec-check --rubric rub-badthr.md
# dos veredictos para el mismo criterio (RB-01 y RB-1) = contrato roto
printf -- '{ "criteria": [ {"id": "RB-01", "verdict": "pass", "evidence": "x:1", "note": ""}, {"id": "RB-1", "verdict": "fail", "evidence": "", "note": ""} ] }\n' > grader-dup.json
chk "IDs duplicados en el reporte -> exit 1 (un veredicto por criterio)" 1 \
  run rubric-ingest --repo repo-a --report grader-dup.json --rubric RUBRIC.md
# grade limpio (todo con evidencia, negativo sin matchear) -> PASS y limpia el gate
cat > grader-ok.json <<'EOF'
{ "criteria": [
  {"id": "RB-01", "verdict": "pass", "evidence": "src/x.py:42 — ok", "note": "ok"},
  {"id": "RB-02", "verdict": "pass", "evidence": "src/y.py:7 — snake_case", "note": "ok"},
  {"id": "RB-NEG-01", "verdict": "pass", "evidence": "", "note": "no aparece"} ] }
EOF
chk "grade limpio con --gate -> exit 0 (PASS)" 0 \
  run rubric-ingest --repo repo-a --report grader-ok.json --rubric RUBRIC.md --gate
chk "gate limpio libera la convergencia (latest-wins)" 0 run converged --repo repo-a
# ID inexistente = error de contrato
printf -- '{ "criteria": [ {"id": "RB-99", "verdict": "pass", "evidence": "x:1", "note": ""} ] }\n' > grader-bad.json
chk "ID inexistente en la rubrica -> exit 1" 1 \
  run rubric-ingest --repo repo-a --report grader-bad.json --rubric RUBRIC.md
# negativo CON evidencia resta peso: 4/4 - 2 = 2/4 = 0.5
cat > grader-neg.json <<'EOF'
{ "criteria": [
  {"id": "RB-01", "verdict": "pass", "evidence": "src/x.py:42 — ok", "note": "ok"},
  {"id": "RB-02", "verdict": "pass", "evidence": "src/y.py:7 — ok", "note": "ok"},
  {"id": "RB-NEG-01", "verdict": "fail", "evidence": "src/z.py:9 — 'now correctly...'", "note": "narra"} ] }
EOF
run rubric-ingest --repo repo-a --report grader-neg.json --rubric RUBRIC.md --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['verdict'] == 'BELOW' and abs(d['score'] - 0.5) < 0.001 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   negativo con evidencia resta peso (4-2)/4 = 0.50"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL semantica de negativos"; }

echo "== T45 anti-ceremonia (1.25.0): readiness = veredicto unico; --verbose expande; gates colapsados =="
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" },\n  "repos": [ {"name":"solo","path":"repo-c","type":"python"} ], "integration": {"enabled": false} }\n' > ac-cfg.json
run init --config ac-cfg.json --out L-ac.json >/dev/null
# default = 1 veredicto, SIN la tabla de rutina (dimensiones/by-repo son ceremonia)
run readiness --ledger L-ac.json 2>/dev/null | grep -q "^READINESS:" \
  && { PASS=$((PASS+1)); echo "  ok   default emite el veredicto (READINESS:)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL default no emite el veredicto"; }
run readiness --ledger L-ac.json 2>/dev/null | grep -q -- "--- dimensions" \
  && { FAIL=$((FAIL+1)); echo "  FAIL default filtra la tabla de dimensiones (ceremonia)"; } \
  || { PASS=$((PASS+1)); echo "  ok   default colapsa las dimensiones"; }
run readiness --ledger L-ac.json 2>/dev/null | grep -q -- "--- by repo" \
  && { FAIL=$((FAIL+1)); echo "  FAIL default filtra el by-repo (ceremonia)"; } \
  || { PASS=$((PASS+1)); echo "  ok   default colapsa el by-repo"; }
# --verbose expande el detalle
run readiness --ledger L-ac.json --verbose 2>/dev/null | grep -q -- "--- dimensions" \
  && { PASS=$((PASS+1)); echo "  ok   --verbose expande las dimensiones"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL --verbose no expande las dimensiones"; }
run readiness --ledger L-ac.json --verbose 2>/dev/null | grep -q -- "--- by repo" \
  && { PASS=$((PASS+1)); echo "  ok   --verbose expande el by-repo"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL --verbose no expande el by-repo"; }
# un gate BLOQUEANTE persistido aparece nombrado en la linea colapsada
run log-gate --repo solo --iteration 1 --kind simplicity --verdict fail --count 3 --ledger L-ac.json >/dev/null 2>&1
run readiness --ledger L-ac.json 2>/dev/null | grep -- "--- gates:" | grep -q "solo/gate:simplicity" \
  && { PASS=$((PASS+1)); echo "  ok   gate bloqueante colapsado y nombrado"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL gate bloqueante no nombrado en la linea de gates"; }
# gate limpio (latest-wins) -> la linea reporta ninguno bloqueando
run log-gate --repo solo --iteration 2 --kind simplicity --verdict pass --ledger L-ac.json >/dev/null 2>&1
run readiness --ledger L-ac.json 2>/dev/null | grep -- "--- gates:" | grep -q "none blocking" \
  && { PASS=$((PASS+1)); echo "  ok   gate limpio libera la linea de gates (latest-wins)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL gate limpio no libera la linea de gates"; }
# --json expone gates[] (aditivo: presentacion sobre hechos, no recomputa el KPI)
run readiness --ledger L-ac.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
g = d.get('gates')
ok = (isinstance(g, list) and len(g) == 1 and g[0]['tool'] == 'gate:simplicity'
      and g[0]['blocking'] is False)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   --json expone gates[] aditivo (latest limpio, blocking False)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL contrato gates[] en --json"; }

echo "== T46 REUSE-FIRST (1.26.0): waste-check Type-1/2 clon-vs-repo, advisory-first, determinista =="
mkdir -p wrepo/util
cat > wrepo/util/money.py <<'EOF'
def compute_total(items, rate):
    subtotal = sum(x.price for x in items)
    taxed = subtotal * (1 + rate)
    shipping = 5 if taxed < 100 else 0
    grand = round(taxed + shipping, 2)
    return grand
EOF
# LEAN: archivo nuevo, codigo unico (no clona nada del repo)
cat > lean.diff <<'EOF'
diff --git a/service/report.py b/service/report.py
new file mode 100644
--- /dev/null
+++ b/service/report.py
@@ -0,0 +1,6 @@
+def build_report(rows, header):
+    lines = [header.upper(), "----------"]
+    for entry in rows:
+        lines.append(entry.render_line())
+    joined = "\n".join(lines)
+    return joined
EOF
# CLON VS REPO: archivo nuevo que reimplementa wrepo/util/money.py exacto
cat > clone.diff <<'EOF'
diff --git a/service/checkout.py b/service/checkout.py
new file mode 100644
--- /dev/null
+++ b/service/checkout.py
@@ -0,0 +1,6 @@
+def compute_total(items, rate):
+    subtotal = sum(x.price for x in items)
+    taxed = subtotal * (1 + rate)
+    shipping = 5 if taxed < 100 else 0
+    grand = round(taxed + shipping, 2)
+    return grand
EOF
# CLON INTERNO: el mismo bloque repetido dentro del propio diff (no en el repo)
cat > internal.diff <<'EOF'
diff --git a/service/dup.py b/service/dup.py
new file mode 100644
--- /dev/null
+++ b/service/dup.py
@@ -0,0 +1,12 @@
+def parse_alpha(text, mode):
+    tokens = text.split(mode)
+    cleaned = [t.strip() for t in tokens]
+    filtered = [t for t in cleaned if t]
+    counted = len(filtered)
+    return counted, filtered
+def parse_beta(text, mode):
+    tokens = text.split(mode)
+    cleaned = [t.strip() for t in tokens]
+    filtered = [t for t in cleaned if t]
+    counted = len(filtered)
+    return counted, filtered
EOF
# CLON EN TEST: excluido (como simplicity) -> no cuenta
cat > clone-test.diff <<'EOF'
diff --git a/tests/test_checkout.py b/tests/test_checkout.py
new file mode 100644
--- /dev/null
+++ b/tests/test_checkout.py
@@ -0,0 +1,6 @@
+def compute_total(items, rate):
+    subtotal = sum(x.price for x in items)
+    taxed = subtotal * (1 + rate)
+    shipping = 5 if taxed < 100 else 0
+    grand = round(taxed + shipping, 2)
+    return grand
EOF
chk "lean.diff -> exit 0 (advisory)" 0 run waste-check --diff lean.diff --repo-root wrepo
run waste-check --diff lean.diff --repo-root wrepo --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['verdict'] == 'LEAN' and d['metrics']['dup_windows_vs_repo'] == 0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   codigo unico -> LEAN, 0 clones vs repo"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL lean mal clasificado"; }
chk "clon vs repo -> exit 0 SIN gate (advisory-first)" 0 run waste-check --diff clone.diff --repo-root wrepo
run waste-check --diff clone.diff --repo-root wrepo --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ok = (d['verdict'] == 'WASTEFUL' and d['metrics']['dup_windows_vs_repo'] >= 1
      and d['gate'] is False and any('money.py' in f for f in d['flags']))
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   clon vs repo -> WASTEFUL + flag nombra el original (money.py)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL clon vs repo no detectado"; }
chk "clon vs repo con --gate -> exit 1 (BLOCKER declarado)" 1 run waste-check --diff clone.diff --repo-root wrepo --gate
run waste-check --diff internal.diff --repo-root wrepo --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['metrics']['dup_windows_internal'] >= 1 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   clon interno detectado (dup_windows_internal >= 1)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL clon interno no detectado"; }
run waste-check --diff clone-test.diff --repo-root wrepo --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['verdict'] == 'LEAN' and d['metrics']['dup_windows_vs_repo'] == 0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   clon en archivo de test EXCLUIDO (como simplicity)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL test no excluido del waste-check"; }
# SELF-MATCH: un diff que TOCA util/money.py y le agrega una copia de su PROPIO bloque
# no debe matchearse contra si mismo (el archivo tocado se excluye del escaneo del repo)
cat > selfmod.diff <<'EOF'
diff --git a/util/money.py b/util/money.py
--- a/util/money.py
+++ b/util/money.py
@@ -6,0 +7,6 @@
+def compute_total(items, rate):
+    subtotal = sum(x.price for x in items)
+    taxed = subtotal * (1 + rate)
+    shipping = 5 if taxed < 100 else 0
+    grand = round(taxed + shipping, 2)
+    return grand
EOF
run waste-check --diff selfmod.diff --repo-root wrepo --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['metrics']['dup_windows_vs_repo'] == 0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   archivo tocado excluido del escaneo (no auto-match)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL self-match: el archivo tocado se comparo consigo mismo"; }
# determinismo: misma entrada -> mismo score (sin azar, sin red, sin LLM)
W1=$(run waste-check --diff clone.diff --repo-root wrepo --json 2>/dev/null | "$PY" -c "import json,sys;print(json.load(sys.stdin)['score'])")
W2=$(run waste-check --diff clone.diff --repo-root wrepo --json 2>/dev/null | "$PY" -c "import json,sys;print(json.load(sys.stdin)['score'])")
[ "$W1" = "$W2" ] && [ -n "$W1" ] \
  && { PASS=$((PASS+1)); echo "  ok   determinista (score $W1 estable)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL no determinista ($W1 vs $W2)"; }
# log-gate --kind waste persiste y entra al rollup de readiness (1.25.0)
run log-gate --repo solo --iteration 3 --kind waste --verdict fail --count 2 --ledger L-ac.json >/dev/null 2>&1
run readiness --ledger L-ac.json 2>/dev/null | grep -- "--- gates:" | grep -q "gate:waste" \
  && { PASS=$((PASS+1)); echo "  ok   gate:waste persistido aparece en el veredicto unico"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL gate:waste no entra al rollup de readiness"; }

echo "== T47 FTY (1.27.0): first-time yield pasivo en summary, informativo, no gatea =="
printf '{ "defaults": {"qa_tools_order":["code-review"]},\n  "repos": [ {"name":"fa","path":"repo-c","type":"python"},{"name":"fb","path":"repo-d","type":"python"} ], "integration": {"enabled": false} }\n' > fty-cfg.json
run init --config fty-cfg.json --out L-fty.json >/dev/null
# fa: limpio al ciclo 1 (first-time). fb: necesito 2 ciclos (no first-time).
rstep --repo fa --tool code-review --iteration 1 --gated-reported 0 --tests-passed true --ledger L-fty.json >/dev/null 2>&1
rstep --repo fb --tool code-review --iteration 1 --gated-reported 3 --tests-passed true --ledger L-fty.json >/dev/null 2>&1
rstep --repo fb --tool code-review --iteration 2 --gated-reported 0 --tests-passed true --ledger L-fty.json >/dev/null 2>&1
run summary --ledger L-fty.json --json 2>/dev/null | "$PY" -c "
import json, sys
f = json.load(sys.stdin)['first_time_yield']
ok = (f['repos_through_qa'] == 2 and f['repos_first_time'] == 1 and f['pct'] == 50.0)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   FTY 50% (fa limpio al 1er ciclo, fb necesito 2)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL FTY mal computado"; }
run summary --ledger L-fty.json 2>/dev/null | grep -q "first-time yield: 50.0%" \
  && { PASS=$((PASS+1)); echo "  ok   FTY visible en el texto del summary"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL FTY no aparece en summary"; }
# una escalacion (aunque el repo converja) lo saca del first-time yield
run escalate --repo fa --reason "design doubt" --ledger L-fty.json >/dev/null 2>&1
run summary --ledger L-fty.json --json 2>/dev/null | "$PY" -c "
import json, sys
f = json.load(sys.stdin)['first_time_yield']
sys.exit(0 if f['repos_first_time'] == 0 and f['pct'] == 0.0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   escalacion saca al repo del first-time yield"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL escalacion no afecta FTY"; }

echo "== T48 pit-check: mutation gate desde un mutations.xml (efectividad, no coverage) =="
cat > mutations.xml <<'EOF'
<mutations>
<mutation detected="true"  status="KILLED"><sourceFile>a.py</sourceFile></mutation>
<mutation detected="true"  status="KILLED"><sourceFile>a.py</sourceFile></mutation>
<mutation detected="true"  status="KILLED"><sourceFile>a.py</sourceFile></mutation>
<mutation detected="true"  status="SURVIVED"><sourceFile>a.py</sourceFile></mutation>
<mutation detected="false" status="SURVIVED"><sourceFile>b.py</sourceFile></mutation>
<mutation detected="false" status="NO_COVERAGE"><sourceFile>b.py</sourceFile></mutation>
<mutation detected="false" status="NON_VIABLE"><sourceFile>c.py</sourceFile></mutation>
<mutation detected="false" status="RUN_ERROR"><sourceFile>c.py</sourceFile></mutation>
</mutations>
EOF
# total = killed(4: 3 KILLED + 1 detected-override) + survived(1) + no_cov(1) = 6
# NON_VIABLE + RUN_ERROR excluidos del denominador -> excluded=2
# mutation_score = 100*4/6 = 66.7 ; test_strength = 100*4/(4+1) = 80.0
chk "score 66.7 >= min-score 60 -> PASS exit 0" 0 run pit-check --report mutations.xml --min-score 60
chk "score 66.7 < min-score 70 -> BELOW-GATE exit 1" 1 run pit-check --report mutations.xml --min-score 70
run pit-check --report mutations.xml --min-score 60 --json 2>/dev/null | "$PY" -c "
import json, sys
m = json.load(sys.stdin)['metrics']
ok = (m['total'] == 6 and m['killed'] == 4 and m['survived'] == 1
      and m['no_coverage'] == 1 and m['excluded'] == 2
      and abs(m['mutation_score'] - 66.7) < 0.05
      and abs(m['test_strength'] - 80.0) < 0.05)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   NON_VIABLE/RUN_ERROR fuera del denominador; detected=true cuenta como killed"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL metricas del mutation report mal computadas"; }
chk "report inexistente -> exit 2 (no evidencia)" 2 run pit-check --report no-such.xml --min-score 60

echo "== T49 check-coverage: gate de umbral (OK / BELOW / sin report = UNMEASURED exit 2, 2.4.0) =="
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" },\n  "repos": [ {"name":"cov","path":"covrepo","type":"python"}, {"name":"nocov","path":"nocovrepo","type":"python"} ], "integration": {"enabled": false} }\n' > cc-cfg.json
mkdir -p covrepo nocovrepo
# Cobertura: line-rate 0.85 -> 85% (lines-valid/lines-covered coherentes con line-rate)
cat > covrepo/coverage.xml <<'EOF'
<?xml version="1.0"?>
<coverage lines-valid="20" lines-covered="17" line-rate="0.85" version="7.4"></coverage>
EOF
run init --config cc-cfg.json --out L-cc.json >/dev/null
wrun L-cc.json cov >/dev/null 2>&1   # 2.10.0: coverage counts only when born of a test-run
chk "coverage 85% >= threshold 60 -> OK exit 0" 0 run check-coverage --repo cov --threshold 60 --ledger L-cc.json
chk "coverage 85% < threshold 90 -> BELOW exit 1" 1 run check-coverage --repo cov --threshold 90 --ledger L-cc.json
chk "sin report de coverage -> UNMEASURED exit 2 (nunca un BELOW inventado)" 2 run check-coverage --repo nocov --threshold 60 --ledger L-cc.json

echo "== T50 rebuild: baseline escribe la firma; compare puntua COVERS / DIVERGE =="
mkdir -p rbrepo/src rbrepo/reports
cat > rbrepo/src/mod.py <<'EOF'
def add(a, b):
    return a + b
def mul(a, b):
    return a * b
EOF
cat > rbrepo/coverage.xml <<'EOF'
<?xml version="1.0"?>
<coverage lines-valid="10" lines-covered="8" line-rate="0.8" version="7.4"></coverage>
EOF
cat > rbrepo/reports/junit.xml <<'EOF'
<testsuites><testsuite name="S" tests="5" failures="0" errors="0" skipped="0"/></testsuites>
EOF
printf -- "# ACCEPTANCE\n\n- [x] uno\n- [x] dos\n" > ACCEPTANCE-rb.md
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE-rb.md" },\n  "repos": [ {"name":"rb","path":"rbrepo","type":"python"} ], "integration": {"enabled": false} }\n' > rb-cfg.json
# baseline: escribe la firma
chk "baseline escribe REBUILD-BASELINE -> exit 0" 0 run rebuild --mode baseline --config rb-cfg.json --out RB.json
"$PY" -c "import json,sys; d=json.load(open('RB.json',encoding='utf-8')); sys.exit(0 if 'rb' in d['repos'] and d['repos']['rb']['tests']['total']==5 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   la firma baseline capturo el repo (tests total=5)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL baseline no capturo la firma esperada"; }
# compare sobre el MISMO arbol -> todas las dimensiones 1.0 -> COVERS
chk "compare mismo arbol -> COVERS exit 0" 0 run rebuild --mode compare --baseline RB.json --json
run rebuild --mode compare --baseline RB.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['verdict'] == 'COVERS' and d['dimensions']['tests'] == 1.0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   arbol sin cambios -> COVERS (tests dim 1.0)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL compare del mismo arbol no da COVERS"; }
# el arbol 'regenerado' rompe tests -> la dimension dominante cae -> NO COVERS + gap
cat > rbrepo/reports/junit.xml <<'EOF'
<testsuites><testsuite name="S" tests="5" failures="4" errors="0" skipped="0"/></testsuites>
EOF
chk "compare con tests que fallan -> exit 1 (no COVERS)" 1 run rebuild --mode compare --baseline RB.json --json
run rebuild --mode compare --baseline RB.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ok = (d['verdict'] != 'COVERS' and d['dimensions']['tests'] < 0.5
      and any('fail' in g for g in d['gaps']))
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   tests rotos al regenerar -> DIVERGE/PARTIAL + gap reportado"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL compare no detecto la divergencia de tests"; }

echo "== T44 sync seis fuentes de version + changelog: VERSION/config/Claude/marketplace/package/Codex =="
"$PY" -c "
import json, sys, os, io
kit = os.path.dirname(os.path.dirname(os.path.dirname(sys.argv[1])))  # <kit>/.claude/skills/x -> <kit>
repo = os.path.dirname(kit)
v_file = io.open(os.path.join(kit, 'VERSION'), encoding='utf-8').read().split()[-1]
v_cfg = json.load(io.open(os.path.join(kit, 'uscha.config.json'), encoding='utf-8'))['version']
v_claude = json.load(io.open(os.path.join(kit, '.claude-plugin', 'plugin.json'), encoding='utf-8'))['version']
v_codex = json.load(io.open(os.path.join(kit, '.codex-plugin', 'plugin.json'), encoding='utf-8'))['version']
v_pkg = json.load(io.open(os.path.join(repo, 'package.json'), encoding='utf-8'))['version']
mk = json.load(io.open(os.path.join(repo, '.claude-plugin', 'marketplace.json'), encoding='utf-8'))
v_mkt = mk['plugins'][0]['version']
versions = [v_file, v_cfg, v_claude, v_mkt, v_pkg, v_codex]
changelog = os.path.join(kit, 'CHANGELOG-%s.md' % v_file)   # derived from VERSION, never pinned
print('  versiones:', *versions)
sys.exit(0 if len(set(versions)) == 1 and os.path.isfile(changelog) else 1)" "$(dirname "$QL")" \
  && { PASS=$((PASS+1)); echo "  ok   las seis fuentes coinciden y existe CHANGELOG-$KIT_VERSION.md"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL drift de version o falta CHANGELOG-$KIT_VERSION.md"; }
echo "== T51 freshness (1.31.0): reporte JUnit mas viejo que el codigo = STALE -> AC UNMEASURED =="
mkdir -p repo-fresh/reports
printf 'def alta():\n    return True\n' > repo-fresh/alta.py
cat > repo-fresh/reports/junit.xml <<'EOF'
<?xml version="1.0"?>
<testsuites><testsuite name="pytest" tests="1" failures="0" errors="0" skipped="0">
<testcase classname="tests.test_flow" name="test_ac1_alta_ok"/>
</testsuite></testsuites>
EOF
printf -- "# ACCEPTANCE\n\n- [x] AC-01 alta\n" > acc-fresh.md
printf '{ "defaults": { "acceptance_file": "acc-fresh.md" },\n  "repos": [ {"name":"fresh","path":"repo-fresh","type":"python"} ], "integration": {"enabled": false} }\n' > fresh.json
run init --config fresh.json --out L-fresh.json >/dev/null 2>&1
wrun L-fresh.json fresh >/dev/null 2>&1   # 2.10.0: born of a recorded test-run
# FRESCO: reporte mas nuevo que la fuente -> AC-1 cierra medido, sin stale
touch -t 202601010800 repo-fresh/alta.py
touch -t 202601010900 repo-fresh/reports/junit.xml
run readiness --ledger L-fresh.json --json 2>/dev/null | "$PY" -c "
import json, sys
a = json.load(sys.stdin)['acceptance']
sys.exit(0 if a['measured_closed'] == ['AC-1'] and a['stale_reports'] == [] else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   reporte fresco: AC-1 cierra medido, stale_reports vacio"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL fresco no cierra o reporta stale de mas (falso positivo)"; }
# STALE: la fuente pasa a ser mas nueva que el reporte -> reporte descartado
touch -t 202601011200 repo-fresh/alta.py
run readiness --ledger L-fresh.json --json 2>/dev/null | "$PY" -c "
import json, sys
a = json.load(sys.stdin)['acceptance']
sys.exit(0 if a['measured_closed'] == [] and len(a['stale_reports']) == 1 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   codigo mas nuevo: reporte STALE descartado, AC-1 UNMEASURED"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL stale no descartado (falso-verde por evidencia vieja)"; }
run readiness --ledger L-fresh.json 2>/dev/null | grep -q "STALE JUnit report" \
  && { PASS=$((PASS+1)); echo "  ok   advisory de reportes STALE visible en la vista default"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL sin advisory de STALE"; }

echo "== T52 gate de doc-version (1.31.0): READMEs (marcador uscha:version) = VERSION =="
"$PY" -c "
import sys, os, io, re
skdir = sys.argv[1]                                   # <kit>/.claude/skills/uscha-devloop
kit = os.path.dirname(os.path.dirname(os.path.dirname(skdir)))
repo = os.path.dirname(kit)
ver = io.open(os.path.join(kit, 'VERSION'), encoding='utf-8').read().split()[-1]
docs = [os.path.join(repo, 'README.md'), os.path.join(kit, 'README.md')]
rx = re.compile(r'v?(\d+\.\d+\.\d+)')
bad = []
for d in docs:
    marked = [l for l in io.open(d, encoding='utf-8') if 'uscha:version' in l]
    if not marked:
        bad.append(d + ': SIN marcador uscha:version'); continue
    m = rx.search(marked[0])
    got = m.group(1) if m else None
    if got != ver:
        bad.append(d + ': marcador dice ' + str(got) + ' != VERSION ' + ver)
print('  VERSION:', ver, '· READMEs marcados y en sync:', len(docs) - len(bad))
for b in bad: print('   ', b)
sys.exit(1 if bad else 0)" "$(dirname "$QL")" \
  && { PASS=$((PASS+1)); echo "  ok   los READMEs declaran la version actual (doc drift bloqueado)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL doc-version drift: un README no coincide con VERSION"; }

echo "== T53 dashboard (1.32.0): contrato mirador desde el ledger, truth-pass (null sin fuente) =="
mkdir -p repo-mir/reports docs/adr-mir
printf 'def a():\n    return 1\n' > repo-mir/x.py
printf -- "# ADR-001 Append-only\n\nStatus: accepted\n" > docs/adr-mir/ADR-001.md
printf -- "# ADR-002 Rollback\n\nStatus: proposed\n" > docs/adr-mir/ADR-002.md
printf -- "# ACCEPTANCE\n\n- [x] AC-01 alta\n" > acc-mir.md
printf '{ "defaults": { "acceptance_file": "acc-mir.md" },\n  "repos": [ {"name":"backend-api","path":"repo-mir","type":"python"} ], "integration": {"enabled": false} }\n' > mir.json
run init --config mir.json --out L-mir.json >/dev/null 2>&1
run dashboard --ledger L-mir.json --adr-dir docs/adr-mir --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
keys = ['project','generated','readiness','subscores','phases','acceptance','adrs','inv','capas','loops','snapshots','evidence']
assert all(k in d for k in keys), 'faltan claves: ' + str([k for k in keys if k not in d])
assert 'specs' not in d, 'specs (hardcodeado sin fuente) fue reemplazado por acceptance en 1.49.0'
assert isinstance(d['readiness']['score'], (int, float)), 'readiness.score'
assert isinstance(d['acceptance'].get('items'), list), 'acceptance.items lista'
assert d['capas'] == [], 'capas debe ser [] (truth-pass, sin fuente)'
assert len(d['adrs']) == 2 and d['adrs'][0]['status'] == 'done' and d['adrs'][1]['status'] == 'prog', 'adrs glob'
assert d['snapshots'] == [], 'snapshots vacio antes de --record'
assert len(d['phases']) == 8 and len(d['inv']) == 7, 'esqueleto phases(8)/inv(7)'
sys.exit(0)" \
  && { PASS=$((PASS+1)); echo "  ok   contrato completo; acceptance con items; capas []; adrs del glob; snapshots vacio pre-record"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL contrato dashboard mal formado"; }
DS=$(run dashboard --ledger L-mir.json --adr-dir docs/adr-mir --json 2>/dev/null | "$PY" -c "import json,sys;print(json.load(sys.stdin)['readiness']['score'])")
RS=$(run readiness --ledger L-mir.json --json 2>/dev/null | "$PY" -c "import json,sys;print(json.load(sys.stdin)['score'])")
[ "$DS" = "$RS" ] \
  && { PASS=$((PASS+1)); echo "  ok   readiness del dashboard == readiness --json ($DS, reuso verbatim sin drift)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL drift readiness dashboard($DS) vs readiness($RS)"; }
run readiness --ledger L-mir.json --record >/dev/null 2>&1
run dashboard --ledger L-mir.json --adr-dir docs/adr-mir --json 2>/dev/null | "$PY" -c "
import json, sys
s = json.load(sys.stdin)['snapshots']
sys.exit(0 if len(s) == 1 and isinstance(s[0]['readiness'], (int, float)) and 'date' in s[0] else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   readiness --record puebla el time-lapse (add-on prospectivo)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL time-lapse no se poblo tras --record"; }
# issue #1 (field note 001): each history entry persists its CAUSES -- cap_applied {reason,key}
# or null when no cap bit, and stale_discarded {count, reports} -- facts the same readiness
# computed, so a later reader never infers why a score was capped. Additive: at/score untouched.
"$PY" -c "
import json, sys
h = json.load(open('L-mir.json', encoding='utf-8'))['readiness_history']
e = h[-1]
ok = ('at' in e and 'score' in e and 'cap_applied' in e and 'stale_discarded' in e
      and (e['cap_applied'] is None or (isinstance(e['cap_applied'], dict) and 'reason' in e['cap_applied']))
      and isinstance(e['stale_discarded'], dict) and isinstance(e['stale_discarded'].get('count'), int)
      and isinstance(e['stale_discarded'].get('reports'), list))
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   readiness --record persists cap_applied + stale_discarded per history entry (issue #1)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL history entry lacks cap_applied/stale_discarded (issue #1)"; }
# inv mapea el gate persistido por su kind REAL (pit-check, no 'pit'): sin este check
# un typo de kind deja el invariante en null en silencio (regresion muda).
run log-gate --ledger L-mir.json --repo backend-api --iteration 1 --kind pit-check --verdict fail --count 2 >/dev/null 2>&1
run log-gate --ledger L-mir.json --repo backend-api --iteration 1 --kind simplicity --verdict pass >/dev/null 2>&1
run dashboard --ledger L-mir.json --adr-dir docs/adr-mir --json 2>/dev/null | "$PY" -c "
import json, sys
inv = {i['name']: i['status'] for i in json.load(sys.stdin)['inv']}
sys.exit(0 if inv.get('Effective tests') == 'miss' and inv.get('Simplicity') == 'ok' else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   inv mapea el gate por su kind real (pit-check->Effective tests miss, simplicity->ok)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL inv no mapea el gate persistido (kind mal escrito?)"; }

echo "== T54 telemetry-extract (1.33.0): transcript CC -> sidecar (vendor adapter, FUERA del engine) =="
EXTRACT="$(dirname "$(dirname "$QL")")/uscha-mirador/telemetry-extract.py"
mkdir -p tele
cat > tele/t.jsonl <<'EOF'
{"type":"assistant","timestamp":"2026-07-05T20:00:00Z","message":{"model":"claude-opus-4-8","usage":{"input_tokens":10000,"cache_read_input_tokens":40000,"output_tokens":3000}}}
{"type":"assistant","timestamp":"2026-07-05T20:10:00Z","message":{"model":"claude-haiku-4-5","usage":{"input_tokens":4000,"output_tokens":1500}}}
{bad json se saltea}
EOF
"$PY" "$EXTRACT" tele/t.jsonl --sidecar tele/telemetry.jsonl >/dev/null 2>&1
"$PY" -c "
import json, sys
d = json.loads(open('tele/telemetry.jsonl', encoding='utf-8').readline())
ok = (d['tokens_in'] == 54000 and d['tokens_out'] == 4500 and d['ms'] == 600000
      and len(d['by_model']) == 2
      and {m['model'] for m in d['by_model']} == {'claude-opus-4-8', 'claude-haiku-4-5'})
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   suma tokens (input+cache) + wall time + by_model desde el transcript"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL extractor no resume bien el transcript CC"; }
# upsert idempotente (1.34.0): re-correr con la misma sesion NO duplica la linea
"$PY" "$EXTRACT" tele/t.jsonl --sidecar tele/telemetry.jsonl >/dev/null 2>&1
"$PY" -c "
import sys
n = sum(1 for l in open('tele/telemetry.jsonl', encoding='utf-8') if l.strip())
sys.exit(0 if n == 1 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   re-correr el extractor hace UPSERT (1 linea, no infla el total en watch)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL el extractor duplico la linea de sesion (watch-mode inflaria)"; }

echo "== T55 dashboard project (1.34.0): config.project gana; sin el, join de repos =="
printf '{ "project": "My Project", "defaults": { "acceptance_file": "acc-mir.md" },\n  "repos": [ {"name":"backend-api","path":"repo-mir","type":"python"} ], "integration": {"enabled": false} }\n' > mirp.json
run init --config mirp.json --out L-mirp.json >/dev/null 2>&1
run dashboard --ledger L-mirp.json --json 2>/dev/null | "$PY" -c "import json,sys; sys.exit(0 if json.load(sys.stdin)['project']=='My Project' else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   config.project -> dashboard.project"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL no toma project del config"; }
run dashboard --ledger L-mir.json --json 2>/dev/null | "$PY" -c "import json,sys; sys.exit(0 if json.load(sys.stdin)['project']=='backend-api' else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   sin project en config -> fallback al nombre del repo (truth-pass)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL fallback de project mal"; }

echo "== T56 mirador-render (1.34.0): dashboard + telemetria mergeada + inject + meta-refresh =="
RENDER="$(dirname "$(dirname "$QL")")/uscha-mirador/mirador-render.py"
TPL="$(dirname "$(dirname "$QL")")/uscha-mirador/mirador.template.html"
"$PY" "$RENDER" --engine "$QL" --ledger L-mirp.json --template "$TPL" --out mir-out.html --sidecar tele/telemetry.jsonl --refresh 30 --no-open >/dev/null 2>&1
"$PY" -c "
import re, json, sys
h = open('mir-out.html', encoding='utf-8').read()
m = re.search(r'const DATA = (\{.*\});\n/\*MIRADOR_DATA_END', h, re.S)
d = json.loads(m.group(1))
ok = (d['project'] == 'My Project' and 'telemetry' in d
      and d['telemetry']['tokens_in'] == 54000
      and 'http-equiv=\"refresh\" content=\"30\"' in h)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   render standalone: project + telemetria + meta-refresh en mirador.html"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL mirador-render no produjo el HTML esperado"; }

echo "== T57 skill-count no-drift (1.34.0): USCHA_SKILLS del doctor == dirs uscha-* en disco =="
SKILLS_DIR="$(dirname "$(dirname "$QL")")"
"$PY" -c "
import sys, os
sys.path.insert(0, os.path.dirname(sys.argv[1]))
import qa_ledger as q
listed = set(q.USCHA_SKILLS)
ondisk = {d for d in os.listdir(sys.argv[2])
          if d.startswith('uscha-') and os.path.isdir(os.path.join(sys.argv[2], d))}
sys.exit(0 if listed == ondisk else 1)" "$QL" "$SKILLS_DIR" \
  && { PASS=$((PASS+1)); echo "  ok   el doctor lista exactamente las skills uscha-* en disco (sin drift)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL USCHA_SKILLS != dirs uscha-* en disco (skill nueva sin registrar en el doctor?)"; }

echo "== T58 execution-policy (1.35.0): routing por fase sin contaminar readiness =="
cat > ep.json <<'EOF'
{ "version": "1.35.0",
  "defaults": {
    "execution_policy": {
      "default": { "tier": "standard", "effort": "medium" },
      "phases": {
        "qa": { "method": "checker fresco", "tier": "checker", "model": "gpt-5.5", "effort": "high", "uncorrelated": true },
        "build": { "method": "implementar plan", "tier": "standard", "effort": "medium" }
      }
    }
  },
  "repos": [ {"name":"repo-c","path":"repo-c","type":"python"} ],
  "integration": {"enabled": false} }
EOF
run init --config ep.json --out L-ep.json >/dev/null 2>&1
run execution-policy --ledger L-ep.json --phase qa --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ok = (d['phase'] == 'qa' and d['method'] == 'checker fresco'
      and d['tier'] == 'checker' and d['model'] == 'gpt-5.5'
      and d['effort'] == 'high' and d['uncorrelated'] is True)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   CLI JSON devuelve metodologia/model/effort declarados para qa"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL execution-policy --json no respeta config.defaults.execution_policy"; }
run execution-policy --ledger L-ep.json --phase qa 2>/dev/null | grep -q "EXECUTION qa: checker fresco | tier=checker model=gpt-5.5 effort=high" \
  && { PASS=$((PASS+1)); echo "  ok   CLI humano emite una linea operable por fase"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL execution-policy no imprime la linea de fase esperada"; }
run dashboard --ledger L-ep.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ph = {p['key']: p['execution'] for p in d['phases']}
ok = ('execution_policy' in d
      and d['execution_policy']['source'] == 'config.defaults.execution_policy'
      and ph['qa']['model'] == 'gpt-5.5' and ph['qa']['effort'] == 'high'
      and ph['build']['method'] == 'implementar plan'
      and isinstance(d['readiness']['score'], (int, float)))
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   dashboard expone execution_policy y anota phases sin ser score"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL dashboard no expone execution_policy por fase"; }

echo "== T59 mirador-render (1.35.0): bird's-eye muestra policy model/effort =="
"$PY" "$RENDER" --engine "$QL" --ledger L-ep.json --template "$TPL" --out ep-mir.html --no-open >/dev/null 2>&1
"$PY" -c "
import re, json, sys
h = open('ep-mir.html', encoding='utf-8').read()
m = re.search(r'const DATA = (\{.*\});\n/\*MIRADOR_DATA_END', h, re.S)
d = json.loads(m.group(1))
ok = ('id=\"exec\"' in h and 'Execution policy' in h
      and d['execution_policy']['phases']['qa']['model'] == 'gpt-5.5'
      and d['execution_policy']['phases']['qa']['effort'] == 'high')
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   mirador renderiza el panel y preserva model/effort en DATA"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL mirador no muestra execution_policy"; }

echo "== T60 discovery-intake (1.36.0): production finding reabre discovery =="
printf -- "# ACCEPTANCE\n\n- [ ] AC-01 checkout total correcto\n" > acc-intake.md
printf '{ "version": "1.36.0", "defaults": { "acceptance_file": "acc-intake.md" },\n  "repos": [ {"name":"repo-c","path":"repo-c","type":"python"} ], "integration": {"enabled": false} }\n' > intake.json
run init --config intake.json --out L-intake.json >/dev/null 2>&1
run production-finding --ledger L-intake.json --repo repo-c --severity HIGH --source sentry --title "checkout total wrong" --evidence "Sentry INC-1" 2>/dev/null | grep -q "PF-001" \
  && { PASS=$((PASS+1)); echo "  ok   production-finding crea PF-001 con evidencia de produccion"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL production-finding no crea PF-001"; }
run readiness --ledger L-intake.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
pf = d['discovery_intake']['production_findings']
ok = (len(pf) == 1 and pf[0]['id'] == 'PF-001' and pf[0]['severity'] == 'HIGH'
      and d['facts']['production_findings_open'] == 1)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   readiness expone production findings como discovery_intake"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL readiness no expone production findings"; }
run readiness --ledger L-intake.json 2>/dev/null | grep -q "production findings open" \
  && { PASS=$((PASS+1)); echo "  ok   readiness default avisa que discovery debe reabrirse"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL readiness default no avisa production finding"; }
run production-finding --ledger L-intake.json --id PF-001 --resolve --human tester --note "fed into SPEC next cycle" >/dev/null 2>&1
run readiness --ledger L-intake.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['discovery_intake']['production_findings'] == [] and d['facts']['production_findings_open'] == 0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   resolver PF-001 limpia el intake abierto"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL resolver PF-001 no limpia discovery_intake"; }

echo "== T61 spec-doubt (1.36.0): SPEC-WRONG bloquea atajos y exige humano =="
run spec-doubt --ledger L-intake.json --repo repo-c --kind spec-wrong --severity HIGH --note "AC dice sin impuesto, codigo real lo incluye" --evidence "demo con usuario" 2>/dev/null | grep -q "SD-001" \
  && { PASS=$((PASS+1)); echo "  ok   spec-doubt crea SD-001 como duda de SPEC"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL spec-doubt no crea SD-001"; }
run readiness --ledger L-intake.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sd = d['discovery_intake']['spec_doubts']
ok = (len(sd) == 1 and sd[0]['id'] == 'SD-001' and sd[0]['kind'] == 'spec-wrong'
      and d['facts']['spec_doubts_open'] == 1)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   readiness expone spec-doubt como discovery_intake"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL readiness no expone spec-doubt"; }
run phase --ledger L-intake.json --repo repo-c --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['phase'] == 'escalated' and any('spec-doubt' in e for e in d['evidence']) else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   phase deriva escalated si hay spec-doubt abierto"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL phase ignora spec-doubt abierto"; }
run spec-doubt --ledger L-intake.json --id SD-001 --resolve --decision "SPEC amended" --human tester --note "acceptance updated" >/dev/null 2>&1
run readiness --ledger L-intake.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['discovery_intake']['spec_doubts'] == [] and d['facts']['spec_doubts_open'] == 0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   resolver SD-001 limpia el intake abierto"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL resolver SD-001 no limpia discovery_intake"; }

echo "== T62 ADR experiments (1.37.0): hipotesis visible, advisory, no score =="
mkdir -p docs/adr
cat > docs/adr/ADR-001-checkout-path.md <<'EOF'
# ADR-001: Checkout path
## Status: Experiment
## Context
Tenemos dos caminos viables y la respuesta depende de feedback real.
## Decision
Probar el nuevo checkout para aprender con bajo blast radius.
## HIPÓTESIS
El checkout nuevo reduce abandonos sin subir errores.
## SEÑAL DE FEEDBACK
Conversion rate y errores de pago en produccion.
## Review By: 2099-01-01
## CRITERIOS DE PROMOCIÓN
Conversion estable o mejor y cero incidentes HIGH/BLOCKER.
## Rollback / Supersede Criteria
Suben errores de pago o aparece production-finding gateado.
## Implementation Plan
- Affected paths: checkout/*
## Verification
- [ ] Revisar senales de feedback.
EOF
cat > docs/adr/ADR-002-bad-experiment.md <<'EOF'
# ADR-002: Bad experiment
## Status: Experiment
## Context
Esto declara experimento pero no dice como se mide ni como se cierra.
## Hypothesis
Tal vez mejora.
## Review By: 2000-01-01
EOF
run dashboard --ledger L-intake.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
adrs = {a['id']: a for a in d['adrs']}
good = adrs['ADR-001']
bad = adrs['ADR-002']
summary = d['adr_experiments']
ok = (
  good['status'] == 'prog'
  and good['adr_status'] == 'experiment'
  and good['experiment_valid'] is True
  and good['review_by'] == '2099-01-01'
  and good['expired'] is False
  and bad['experiment_valid'] is False
  and bad['expired'] is True
  and 'feedback_signal' in bad['experiment_missing']
  and summary['open'] == 2
  and summary['malformed'] == 1
  and summary['expired'] == 1
  and isinstance(d['readiness']['score'], (int, float))
)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   dashboard expone experiment ADR valido/malformado como advisory"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL dashboard no modela ADR experiment correctamente"; }
"$PY" "$RENDER" --engine "$QL" --ledger L-intake.json --template "$TPL" --out exp-mir.html --no-open >/dev/null 2>&1
"$PY" -c "
import re, json, sys
h = open('exp-mir.html', encoding='utf-8').read()
m = re.search(r'const DATA = (\{.*\});\n/\*MIRADOR_DATA_END', h, re.S)
d = json.loads(m.group(1))
ok = ('experiment' in h and 'ADR-001' in h
      and d['adr_experiments']['open'] == 2
      and d['adrs'][0]['adr_status'] == 'experiment')
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   mirador renderiza ADR experiment sin cambiar readiness"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL mirador no muestra ADR experiment"; }

echo "== T63 spec-change-request (1.38.0): evidence -> human-signed contract change =="
run spec-change-request --ledger L-intake.json --repo repo-c --source SD-001 --requested-change "AC-01 debe incluir impuesto" --evidence "demo + SD-001" --spec ACCEPTANCE.md 2>/dev/null | grep -q "SCR-001" \
  && { PASS=$((PASS+1)); echo "  ok   spec-change-request crea SCR-001 desde evidencia"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL spec-change-request no crea SCR-001"; }
run readiness --ledger L-intake.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
scr = d['discovery_intake']['spec_change_requests']
ok = (len(scr) == 1 and scr[0]['id'] == 'SCR-001' and scr[0]['source'] == 'SD-001'
      and d['facts']['spec_change_requests_open'] == 1)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   readiness expone SCR abierto como puente contractual"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL readiness no expone SCR abierto"; }
run phase --ledger L-intake.json --repo repo-c --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['phase'] == 'escalated' and any('SCR-001' in e for e in d['evidence']) else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   phase deriva escalated si hay SCR humano pendiente"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL phase ignora SCR abierto"; }
run spec-change-request --ledger L-intake.json --id SCR-001 --resolve --decision accepted --human tester --note "ACCEPTANCE amended" --amended ACCEPTANCE.md >/dev/null 2>&1
run readiness --ledger L-intake.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['discovery_intake']['spec_change_requests'] == [] and d['facts']['spec_change_requests_open'] == 0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   resolver SCR-001 limpia el puente contractual abierto"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL resolver SCR-001 no limpia discovery_intake"; }

echo "== T64 golden labels (1.38.0): intended vs observed-accidental visible =="
mkdir -p gold
printf 'legacy bug preserved\n' > gold/qr.received.txt
cp gold/qr.received.txt gold/qr.approved.txt
cat > golden-labels.json <<'EOF'
{
  "fixtures": {
    "gold/qr.approved.txt": {
      "classification": "observed-accidental",
      "note": "legacy QR bug preserved for migration only"
    }
  }
}
EOF
run golden-diff --dir gold --labels golden-labels.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
labels = d['golden_labels']
ok = (d['verdict'] == 'CLEAN'
      and labels['observed_accidental'] == 1
      and labels['intended'] == 0
      and labels['unknown'] == 0
      and d['fixtures'][0]['classification'] == 'observed-accidental')
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   golden-diff clasifica golden observado-accidental sin debilitar el byte compare"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL golden-diff no expone labels intended/accidental"; }
run golden-diff --dir gold --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
sys.exit(0 if d['golden_labels']['unknown'] == 1 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   golden sin labels queda unknown, no inventa intencion"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL golden-diff sin labels no queda unknown"; }

echo "== T65 calibration summary (1.38.0): post-merge facts calibran la retro =="
run summary --ledger L-intake.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
cal = d['post_merge_calibration']
ok = (cal['production_findings']['total'] == 1
      and cal['production_findings']['resolved'] == 1
      and cal['spec_doubts']['total'] == 1
      and cal['spec_doubts']['resolved'] == 1
      and cal['spec_change_requests']['total'] == 1
      and cal['spec_change_requests']['accepted'] == 1
      and cal['contract_reopen_signals'] == 3)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   summary expone calibracion post-merge desde PF/SD/SCR"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL summary no expone calibracion post-merge"; }

echo "== T66 universal installer (1.41.0): Codex skills + Claude adapter, dry-run safe =="
INST_HOME="$SB/home-installer"
mkdir -p "$INST_HOME"
"$PY" "$KIT/install-uscha.py" version --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ok = (d['source_version'] == '$KIT_VERSION' and 'codex' in d['targets'] and 'claude' in d['targets'])
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   install-uscha version expone version fuente y targets"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL install-uscha version no expone targets/version"; }
"$PY" "$KIT/install-uscha.py" install --target both --home "$INST_HOME" --dry-run --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ops = '\n'.join(o['path'].replace(chr(92), '/') for o in d['operations'])
ok = (d['dry_run'] is True and '.agents/skills/uscha-devloop' in ops and 'plugins/uscha' not in ops and '.agents/plugins/marketplace.json' not in ops and '.claude/skills/uscha-devloop' in ops)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   dry-run planifica Codex skills y Claude skills sin escribir"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL dry-run no muestra plan universal"; }
[ ! -e "$INST_HOME/.agents" ] && [ ! -e "$INST_HOME/.claude/skills/uscha-devloop" ] \
  && { PASS=$((PASS+1)); echo "  ok   dry-run no crea instalacion"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL dry-run escribio archivos"; }
"$PY" "$KIT/install-uscha.py" install --target codex --home "$INST_HOME" --json >/dev/null 2>&1
INST_HOME="$INST_HOME" "$PY" -c "
import json, os, pathlib, sys
h = pathlib.Path(os.environ['INST_HOME'])
engine = h/'.agents/skills/uscha-devloop/qa_ledger.py'
marker = json.load(open(h/'.agents/skills/uscha-install.json', encoding='utf-8'))
# ADR-088: the skills land where Codex reads; no plugin is staged and no marketplace is written
ok = (engine.exists() and not (h/'plugins').exists() and not (h/'.agents/plugins').exists() and
      marker['version'] == '$KIT_VERSION' and marker['target'] == 'codex' and marker['targets'] == ['codex'])
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   install codex deja los skills en .agents/skills con su marker, sin plugin ni marketplace"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL install codex incompleto"; }
"$PY" "$KIT/install-uscha.py" doctor --target codex --home "$INST_HOME" --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ok = (d['source_version'] == '$KIT_VERSION' and d['targets']['codex']['installed'] is True and d['targets']['codex']['version_match'] is True)
sys.exit(0 if ok else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   doctor detecta Codex instalado y version match"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL doctor no detecta install Codex"; }
# (2.21.0: the byte-identical uscha-kit/skills mirror and its drift check are gone -- see T202.)


echo "== T67 npm router (1.41.0): npx package delegates to canonical installer =="
if command -v node >/dev/null 2>&1; then
  node "$ROOT/bin/uscha.js" version --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ok = (d['source_version'] == '$KIT_VERSION' and 'codex' in d['targets'] and 'claude' in d['targets'])
sys.exit(0 if ok else 1)" \
    && { PASS=$((PASS+1)); echo "  ok   npm router expone version/targets desde install-uscha.py"; } \
    || { FAIL=$((FAIL+1)); echo "  FAIL npm router no delega correctamente al installer"; }
else
  FAIL=$((FAIL+1)); echo "  FAIL node no esta disponible para probar el router npm"
fi
if command -v npm >/dev/null 2>&1; then
  (cd "$ROOT" && npm_config_cache="$SB/npm-cache" npm pack --dry-run --json 2>/dev/null) | "$PY" -c "
import json, sys
# npm's --json shape is not a stable contract across majors: a list under npm 11, and
# something else under npm@latest in the publish job (which upgrades npm because trusted
# publishing requires >= 11.5.1). Accept both, and NAME an unknown shape instead of dying
# with a KeyError that says nothing -- npm also emits an error OBJECT here on failure.
raw = json.load(sys.stdin)
if isinstance(raw, list) and raw:
    d = raw[0]
elif isinstance(raw, dict) and 'files' in raw:
    d = raw
elif isinstance(raw, dict) and len(raw) == 1 and isinstance(list(raw.values())[0], dict):
    d = list(raw.values())[0]   # npm 12: an object KEYED BY PACKAGE NAME
else:
    keys = sorted(raw)[:6] if isinstance(raw, dict) else type(raw).__name__
    print('npm pack --json returned an unexpected shape: %s' % (keys,), file=sys.stderr)
    sys.exit(1)
files = {f['path'] for f in d['files']}
ok = (d['name'] == '@andresmassello/uscha' and d['version'] == '$KIT_VERSION'
      and 'bin/uscha.js' in files and 'uscha-kit/install-uscha.py' in files
      and '.atl/skill-registry.md' not in files and 'handoff.md' not in files and 'mirador.html' not in files
      and not any('__pycache__' in f or f.endswith(('.pyc', '.pyo')) for f in files)
      # 1.51.3: the 70 historical per-release changelogs are repo archive, not payload --
      # they were 55% of the tarball's FILES and nothing in an install reads them.
      # anchored to the same shape the package.json glob excludes, so a future file that merely
      # CONTAINS the substring elsewhere in the kit cannot false-fail this check
      and not any(f.startswith('uscha-kit/CHANGELOG-') for f in files)
      # positive controls, so trimming can never quietly gut the actual payload: the skills
      # (what the agent reads) and the templates (what 'uscha init' emits) must still ship.
      # NOTE: no backticks in this block -- it lives inside a double-quoted shell string,
      # where a backtick would run command substitution and silently truncate the code.
      and 'uscha-kit/.claude/skills/uscha-devloop/SKILL.md' in files
      and not any(f.startswith('uscha-kit/skills/') for f in files)
      and 'uscha-kit/templates/CONSTITUTION.md' in files
      and 'uscha-kit/README.md' in files)
sys.exit(0 if ok else 1)" \
    && { PASS=$((PASS+1)); echo "  ok   npm pack: router/kit/skills/templates si, changelogs y artefactos locales no"; } \
    || { FAIL=$((FAIL+1)); echo "  FAIL npm pack dry-run no tiene el contenido esperado"; }
else
  FAIL=$((FAIL+1)); echo "  FAIL npm no esta disponible para probar package dry-run"
fi

echo "== T68 pr-ready exige evidencia de tests medida y verde =="
mkdir -p repo-pr-evidence
printf '{ "defaults": {"qa_tools_order":["code-review","judgment-day","improve"]},\n  "repos": [ {"name":"pr-evidence","path":"repo-pr-evidence","type":"python"} ], "integration": {"enabled": false} }\n' > c-pr-evidence.json
run init --config c-pr-evidence.json --out L-pr-evidence.json >/dev/null 2>&1
for t in code-review judgment-day improve; do
  rstep --ledger L-pr-evidence.json --repo pr-evidence --tool "$t" \
    --iteration 1 --gated-reported 0 --files-changed 0 >/dev/null 2>&1
done
chk "QA narrada sin snapshot/reporte medido NO queda pr-ready" 1 \
  run phase --ledger L-pr-evidence.json --repo pr-evidence --require pr-ready
run phase --ledger L-pr-evidence.json --repo pr-evidence 2>/dev/null \
  | grep -q "no measured test evidence" \
  && { PASS=$((PASS+1)); echo "  ok   phase explains missing measured test evidence"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL phase does not explain missing measured test evidence"; }

echo "== T69 reportes malformados fallan cerrados =="
mkdir -p repo-pr-evidence/reports
cat > repo-pr-evidence/reports/ruff.json <<'EOF'
[{"code":"S101","filename":"app.py","location":{"row":1}}]
EOF
run ingest-gate --ledger L-pr-evidence.json --repo pr-evidence --iteration 2 \
  --ruff repo-pr-evidence/reports/ruff.json >/dev/null 2>&1
cp L-pr-evidence.json L-pr-evidence-before-invalid.json
printf '{malformed\n' > repo-pr-evidence/reports/ruff.json
chk "Ruff JSON malformado -> evidencia invalida exit 2" 2 \
  run ingest-gate --ledger L-pr-evidence.json --repo pr-evidence --iteration 3 \
    --ruff repo-pr-evidence/reports/ruff.json
cmp -s L-pr-evidence-before-invalid.json L-pr-evidence.json \
  && { PASS=$((PASS+1)); echo "  ok   Ruff invalido no reemplaza findings previos con estado limpio"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL invalid Ruff changed the ledger"; }
cp L-pr-evidence.json L-pr-evidence-before-schema-invalid.json
printf '[42]\n' > repo-pr-evidence/reports/ruff.json
chk "Ruff JSON schema-invalid -> invalid evidence exit 2" 2 \
  run ingest-gate --ledger L-pr-evidence.json --repo pr-evidence --iteration 4 \
    --ruff repo-pr-evidence/reports/ruff.json
cmp -s L-pr-evidence-before-schema-invalid.json L-pr-evidence.json \
  && { PASS=$((PASS+1)); echo "  ok   Ruff schema-invalid leaves ledger unchanged"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL Ruff schema-invalid changed the ledger"; }
cat > repo-pr-evidence/reports/ruff.json <<'EOF'
[{"code":"S101","filename":"app.py","location":"oops"}]
EOF
cp L-pr-evidence.json L-pr-evidence-before-nested-schema-invalid.json
chk "Ruff nested schema-invalid -> invalid evidence exit 2" 2 \
  run ingest-gate --ledger L-pr-evidence.json --repo pr-evidence --iteration 5 \
    --ruff repo-pr-evidence/reports/ruff.json
cmp -s L-pr-evidence-before-nested-schema-invalid.json L-pr-evidence.json \
  && { PASS=$((PASS+1)); echo "  ok   Ruff nested schema-invalid leaves ledger unchanged"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL Ruff nested schema-invalid changed the ledger"; }
for bad_ruff in \
  '[{"code":42,"filename":"app.py","location":{"row":1}}]' \
  '[{"code":"S101","filename":[],"location":{"row":1}}]' \
  '[{"code":"S101","filename":"app.py","location":{"row":"one"}}]'
do
  printf '%s\n' "$bad_ruff" > repo-pr-evidence/reports/ruff.json
  cp L-pr-evidence.json L-pr-evidence-before-invalid-ruff-field.json
  chk "Ruff invalid field type -> invalid evidence exit 2" 2 \
    run ingest-gate --ledger L-pr-evidence.json --repo pr-evidence --iteration 6 \
      --ruff repo-pr-evidence/reports/ruff.json
  cmp -s L-pr-evidence-before-invalid-ruff-field.json L-pr-evidence.json \
    && { PASS=$((PASS+1)); echo "  ok   Ruff invalid field leaves ledger unchanged"; } \
    || { FAIL=$((FAIL+1)); echo "  FAIL Ruff invalid field changed the ledger"; }
done
printf '<testsuite tests="1"' > repo-pr-evidence/reports/junit.xml
cp L-pr-evidence.json L-pr-evidence-before-invalid-junit.json
chk "JUnit XML malformado -> evidencia invalida exit 2" 2 \
  run snapshot --ledger L-pr-evidence.json --repo pr-evidence
cmp -s L-pr-evidence-before-invalid-junit.json L-pr-evidence.json \
  && { PASS=$((PASS+1)); echo "  ok   JUnit invalido no persiste snapshot falsamente limpio"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL invalid JUnit changed the ledger"; }
printf '<testsuites><foo/></testsuites>\n' > repo-pr-evidence/reports/junit.xml
cp L-pr-evidence.json L-pr-evidence-before-invalid-junit-structure.json
chk "JUnit structure-invalid -> invalid evidence exit 2" 2 \
  run snapshot --ledger L-pr-evidence.json --repo pr-evidence
cmp -s L-pr-evidence-before-invalid-junit-structure.json L-pr-evidence.json \
  && { PASS=$((PASS+1)); echo "  ok   JUnit structure-invalid leaves ledger unchanged"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL JUnit structure-invalid changed the ledger"; }

printf '<testsuite tests="1" failures="0" errors="0" skipped="-1"/>\n' \
  > repo-pr-evidence/reports/junit.xml
cp L-pr-evidence.json L-pr-evidence-before-invalid-junit-counters.json
chk "JUnit negative counters -> invalid evidence exit 2" 2 \
  run snapshot --ledger L-pr-evidence.json --repo pr-evidence
cmp -s L-pr-evidence-before-invalid-junit-counters.json L-pr-evidence.json \
  && { PASS=$((PASS+1)); echo "  ok   JUnit invalid counters leave ledger unchanged"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL JUnit invalid counters changed the ledger"; }

for bad_junit in \
  '<testsuite tests="1" failures="-1" errors="0" skipped="0"/>' \
  '<testsuite tests="1" failures="0" errors="-1" skipped="0"/>'
do
  printf '%s\n' "$bad_junit" > repo-pr-evidence/reports/junit.xml
  cp L-pr-evidence.json L-pr-evidence-before-negative-outcome.json
  chk "JUnit negative failure/error -> invalid evidence exit 2" 2 \
    run snapshot --ledger L-pr-evidence.json --repo pr-evidence
  cmp -s L-pr-evidence-before-negative-outcome.json L-pr-evidence.json \
    && { PASS=$((PASS+1)); echo "  ok   JUnit negative outcome leaves ledger unchanged"; } \
    || { FAIL=$((FAIL+1)); echo "  FAIL JUnit negative outcome changed the ledger"; }
done
printf '<testsuite tests="1" failures="0" errors="0" skipped="2"/>\n' \
  > repo-pr-evidence/reports/junit.xml
cp L-pr-evidence.json L-pr-evidence-before-excess-skipped.json
chk "JUnit skipped exceeds tests -> invalid evidence exit 2" 2 \
  run snapshot --ledger L-pr-evidence.json --repo pr-evidence
cmp -s L-pr-evidence-before-excess-skipped.json L-pr-evidence.json \
  && { PASS=$((PASS+1)); echo "  ok   JUnit excess skipped leaves ledger unchanged"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL JUnit excess skipped changed the ledger"; }

printf '<testsuite tests="2" failures="1" errors="1" skipped="1"/>\n' \
  > repo-pr-evidence/reports/junit.xml
cp L-pr-evidence.json L-pr-evidence-before-impossible-outcomes.json
chk "JUnit outcomes exceed executed tests -> invalid evidence exit 2" 2 \
  run snapshot --ledger L-pr-evidence.json --repo pr-evidence
cmp -s L-pr-evidence-before-impossible-outcomes.json L-pr-evidence.json \
  && { PASS=$((PASS+1)); echo "  ok   JUnit impossible outcomes leave ledger unchanged"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL JUnit impossible outcomes changed the ledger"; }

printf '<testsuites tests="1" failures="1"><testsuite tests="1" errors="1"/></testsuites>\n' > repo-pr-evidence/reports/junit.xml
cp L-pr-evidence.json L-pr-evidence-before-inconsistent-root.json
chk "JUnit root/child counters inconsistent -> invalid evidence exit 2" 2 run snapshot --ledger L-pr-evidence.json --repo pr-evidence
cmp -s L-pr-evidence-before-inconsistent-root.json L-pr-evidence.json \
  && { PASS=$((PASS+1)); echo "  ok   JUnit inconsistent root leaves ledger unchanged"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL JUnit inconsistent root changed the ledger"; }
chk "invalid JUnit cannot lead to pr-ready" 1 run phase --ledger L-pr-evidence.json --repo pr-evidence --require pr-ready

echo "== T69b (1.41.1): well-formed JUnit that LIES (failures=0 attr + real <failure>) reads RED =="
"$PY" -c "
import sys, os, tempfile
sys.path.insert(0, os.path.dirname(sys.argv[1]))
import qa_ledger as q
def cnt(xml):
    d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'reports'))
    open(os.path.join(d, 'reports', 'junit.xml'), 'w').write(xml)
    return q.junit_test_count(d)
lie = cnt('<testsuite tests=\"2\" failures=\"0\" errors=\"0\" skipped=\"0\"><testcase name=\"t1\"/><testcase name=\"t2\"><failure message=\"x\"/></testcase></testsuite>')
err = cnt('<testsuite tests=\"1\" failures=\"0\" errors=\"0\" skipped=\"0\"><testcase name=\"t\"><error message=\"x\"/></testcase></testsuite>')
adapter = cnt('<testsuites><testsuite name=\"pytest\" tests=\"5\" failures=\"0\" errors=\"0\" skipped=\"1\"/></testsuites>')
legit = cnt('<testsuites><testsuite name=\"pytest\" tests=\"3\" failures=\"1\" errors=\"0\" skipped=\"0\"><testcase name=\"a\"/><testcase name=\"b\"><failure/></testcase><testcase name=\"c\"/></testsuite></testsuites>')
ok = (lie['failures'] == 1 and err['errors'] == 1
      and adapter['total'] == 5 and adapter['failures'] == 0
      and legit['failures'] == 1)
sys.exit(0 if ok else 1)" "$QL" \
  && { PASS=$((PASS+1)); echo "  ok   <failure>/<error> elements override a lying summary attribute; adapter/legit reports intact"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL lying JUnit still reads green (element reconciliation broken)"; }

echo "== T69c (1.41.1): integration readiness does NOT trust the last event (green test cannot mask a failing gate) =="
mkdir -p ri/reports
printf '{ "defaults": { "acceptance_file": "acc-ri.md" }, "repos": [ {"name":"backend-api","path":"ri","type":"python"} ], "integration": {"enabled": true, "contract_tests_command": "x"} }\n' > ri.json
printf -- "# A\n\n- [x] AC-01 x\n" > acc-ri.md
run init --config ri.json --out L-ri.json >/dev/null 2>&1
rstep --ledger L-ri.json --repo integration --tool e2e-gate --iteration 1 --reported 3 --gated-reported 3 --tests-passed false >/dev/null 2>&1
rstep --ledger L-ri.json --repo integration --tool e2e-tests --iteration 2 --reported 0 --gated-reported 0 --tests-passed true >/dev/null 2>&1
run readiness --ledger L-ri.json --json 2>/dev/null | "$PY" -c "import json,sys; sys.exit(0 if json.load(sys.stdin)['dimensions'].get('integration',{}).get('raw')==0.0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   a failing integration gate is not masked by a trailing green test (dim=0.0)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL integration still trusts the last event (masking not closed)"; }
rstep --ledger L-ri.json --repo integration --tool e2e-gate --iteration 3 --reported 3 --gated-reported 0 >/dev/null 2>&1
run readiness --ledger L-ri.json --json 2>/dev/null | "$PY" -c "import json,sys; sys.exit(0 if json.load(sys.stdin)['dimensions'].get('integration',{}).get('raw')==1.0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   clearing the same-tool gate restores integration to green (no false negative)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL a fixed integration gate is not seen"; }

echo "== T70 static-gate silence does not invent clean evidence =="
PHASE_NO_STATIC=$(run phase --ledger L-fsm.json --repo fsm --require pr-ready 2>&1)
PHASE_NO_STATIC_RC=$?
if [ "$PHASE_NO_STATIC_RC" -eq 0 ]; then
  PASS=$((PASS+1)); echo "  ok   measured green tests can reach pr-ready without static reports"
else
  FAIL=$((FAIL+1)); echo "  FAIL phase did not reach pr-ready without static reports ($PHASE_NO_STATIC)"
fi
if echo "$PHASE_NO_STATIC" | grep -q "static gates"; then
  FAIL=$((FAIL+1)); echo "  FAIL phase invented a clean static-gate claim"
else
  PASS=$((PASS+1)); echo "  ok   qa_tools_order covers agents; static silence is not evidence"
fi

echo "== T71 pr-ready requires at least one executed test =="
mkdir -p repo-zero-tests/reports
cat > repo-zero-tests/reports/junit.xml <<'EOF'
<testsuite tests="0" failures="0" errors="0" skipped="0"/>
EOF
printf '{ "defaults": {"qa_tools_order":["code-review"]},\n  "repos": [ {"name":"zero-tests","path":"repo-zero-tests","type":"python"} ], "integration": {"enabled": false} }\n' > c-zero-tests.json
run init --config c-zero-tests.json --out L-zero-tests.json >/dev/null 2>&1
wrun L-zero-tests.json zero-tests >/dev/null 2>&1
rstep --ledger L-zero-tests.json --repo zero-tests --tool code-review \
  --iteration 1 --gated-reported 0 --files-changed 0 >/dev/null 2>&1
chk "zero executed tests cannot satisfy pr-ready" 1 \
  run phase --ledger L-zero-tests.json --repo zero-tests --require pr-ready

echo "== T72 installer safety =="
SAFE_HOME="$SB/home-installer-safe"; SAFE_REPO="$SB/repo-installer-safe"
mkdir -p "$SAFE_HOME" "$SAFE_REPO"
printf 'keep-existing\n' > "$SAFE_REPO/CLAUDE.md"
chk "init conflict exits nonzero" 1 "$PY" "$KIT/install-uscha.py" init --repo "$SAFE_REPO" --json
grep -q '^keep-existing$' "$SAFE_REPO/CLAUDE.md" && { PASS=$((PASS+1)); echo "  ok   init preserves conflict"; } || { FAIL=$((FAIL+1)); echo "  FAIL init replaced conflict"; }
chk "init dry-run detects conflict" 1 "$PY" "$KIT/install-uscha.py" init --repo "$SAFE_REPO" --dry-run --json
chk "init --force replaces conflict" 0 "$PY" "$KIT/install-uscha.py" init --repo "$SAFE_REPO" --force --json
mkdir -p "$SAFE_HOME/plugins/uscha" "$SAFE_HOME/.agents/plugins"
printf 'preserve-plugin\n' > "$SAFE_HOME/plugins/uscha/sentinel.txt"
printf '{ malformed\n' > "$SAFE_HOME/.agents/plugins/marketplace.json"
chk "a malformed marketplace blocks no dry run" 0 "$PY" "$KIT/install-uscha.py" install --target codex --home "$SAFE_HOME" --dry-run --json
test -f "$SAFE_HOME/plugins/uscha/sentinel.txt" && { PASS=$((PASS+1)); echo "  ok   dry run over a malformed marketplace preserves plugin"; } || { FAIL=$((FAIL+1)); echo "  FAIL dry run over a malformed marketplace changed plugin"; }
cat > "$SAFE_HOME/.agents/plugins/marketplace.json" <<'EOF'
{"name":"personal","interface":{"displayName":"Personal"},"plugins":[{"name":"other"}]}
EOF
chk "an entry that is not uscha's blocks no install" 0 "$PY" "$KIT/install-uscha.py" install --target codex --home "$SAFE_HOME" --json
test -f "$SAFE_HOME/plugins/uscha/sentinel.txt" && { PASS=$((PASS+1)); echo "  ok   a plugin with no marker is preserved"; } || { FAIL=$((FAIL+1)); echo "  FAIL a plugin with no marker was changed"; }
rm -f "$SAFE_HOME/.agents/plugins/marketplace.json"
chk "healthy Codex install" 0 "$PY" "$KIT/install-uscha.py" install --target codex --home "$SAFE_HOME" --json
chk "healthy Codex doctor" 0 "$PY" "$KIT/install-uscha.py" doctor --target codex --home "$SAFE_HOME" --json
EMPTY_HOME="$SB/home-installer-unhealthy"; mkdir -p "$EMPTY_HOME"
chk "unhealthy doctor text exits 1" 1 "$PY" "$KIT/install-uscha.py" doctor --target codex --home "$EMPTY_HOME"
chk "unhealthy doctor JSON exits 1" 1 "$PY" "$KIT/install-uscha.py" doctor --target codex --home "$EMPTY_HOME" --json
CLAUDE_HOME="$SB/home-installer-claude"; mkdir -p "$CLAUDE_HOME/.claude"
printf '{"theme":"dark","hooks":{"PostToolUse":[{"matcher":"*","hooks":[]}]}}\n' > "$CLAUDE_HOME/.claude/settings.json"
chk "Claude install activates hook" 0 "$PY" "$KIT/install-uscha.py" install --target claude --home "$CLAUDE_HOME" --json
chk "Claude reinstall is idempotent" 0 "$PY" "$KIT/install-uscha.py" install --target claude --home "$CLAUDE_HOME" --json
CLAUDE_HOME="$CLAUDE_HOME" "$PY" -c "import json,os,pathlib,sys; d=json.load(open(pathlib.Path(os.environ['CLAUDE_HOME'])/'.claude/settings.json',encoding='utf-8')); p=d.get('hooks',{}).get('PreToolUse',[]); c=[h.get('command','') for r in p for h in r.get('hooks',[])]; sys.exit(0 if d.get('theme')=='dark' and 'PostToolUse' in d.get('hooks',{}) and sum('block-approved-writes.py' in x for x in c)==1 else 1)" && { PASS=$((PASS+1)); echo "  ok   settings preserved; hook registered once"; } || { FAIL=$((FAIL+1)); echo "  FAIL Claude hook merge"; }
chk "healthy Claude doctor" 0 "$PY" "$KIT/install-uscha.py" doctor --target claude --home "$CLAUDE_HOME" --json
echo "== T73 mutation-safe input validation =="
mkdir -p repo-valid repo-other repo-valid/reports
printf '<testsuite tests="1" failures="0" errors="0" skipped="0"/>\n' > repo-valid/reports/junit.xml
cat > c-validation.json <<'EOF'
{"defaults":{"coverage_threshold":60,"max_iterations":5,"tools_per_cycle":3,"qa_tools_order":["code-review"]},"repos":[{"name":"valid","path":"repo-valid","type":"python"},{"name":"other","path":"repo-other","type":"node"}],"integration":{"enabled":false}}
EOF
run init --config c-validation.json --out L-validation.json >/dev/null 2>&1

reject_unchanged() {
  local desc="$1" ledger="$2"; shift 2
  cp "$ledger" "$ledger.before"
  "$@" >/dev/null 2>&1; local got=$?
  if [ "$got" -ne 0 ] && cmp -s "$ledger.before" "$ledger"; then
    PASS=$((PASS+1)); echo "  ok   $desc"
  else
    FAIL=$((FAIL+1)); echo "  FAIL $desc (exit=$got or ledger changed)"
  fi
}

reject_unchanged "escalate rejects unknown repo and preserves bytes" L-validation.json \
  run escalate --ledger L-validation.json --repo missing --reason "invalid target"
run production-finding --ledger L-validation.json --repo valid --title "prod" --evidence "log:1" >/dev/null
reject_unchanged "PF resolve requires nonempty note and preserves bytes" L-validation.json \
  run production-finding --ledger L-validation.json --id PF-001 --resolve --human tester --note "   "
chk "PF resolve accepts disposition note" 0 run production-finding --ledger L-validation.json --id PF-001 --resolve --human tester --note "triaged into fix"

run spec-doubt --ledger L-validation.json --repo valid --note "contract mismatch" >/dev/null
reject_unchanged "SD resolve requires nonempty decision and preserves bytes" L-validation.json \
  run spec-doubt --ledger L-validation.json --id SD-001 --resolve --decision "   " --human tester --note why
chk "SD resolve accepts decision" 0 run spec-doubt --ledger L-validation.json --id SD-001 --resolve --decision "SPEC amended" --human tester --note why

run production-finding --ledger L-validation.json --repo valid --title "source" --evidence "log:2" >/dev/null
run spec-doubt --ledger L-validation.json --repo other --note "other repo doubt" >/dev/null
reject_unchanged "SCR rejects arbitrary source ID and preserves bytes" L-validation.json \
  run spec-change-request --ledger L-validation.json --repo valid --source BUG-9 --requested-change "change" --evidence "log:3"
reject_unchanged "SCR rejects missing PF source and preserves bytes" L-validation.json \
  run spec-change-request --ledger L-validation.json --repo valid --source PF-999 --requested-change "change" --evidence "log:3"
reject_unchanged "SCR rejects cross-repo SD source and preserves bytes" L-validation.json \
  run spec-change-request --ledger L-validation.json --repo valid --source SD-002 --requested-change "change" --evidence "log:3"
chk "SCR accepts same-repo PF source" 0 run spec-change-request --ledger L-validation.json --repo valid --source PF-002 --requested-change "change" --evidence "log:3"
for bad_args in "--decision accepted" "--decision rejected" "--decision superseded" "--decision rejected --note '   '"; do
  cp L-validation.json L-validation-before-scr.json
  eval "run spec-change-request --ledger L-validation.json --id SCR-001 --resolve --human tester $bad_args" >/dev/null 2>&1; rc=$?
  if [ "$rc" -ne 0 ] && cmp -s L-validation-before-scr.json L-validation.json; then
    PASS=$((PASS+1)); echo "  ok   invalid SCR closure rejected without mutation: $bad_args"
  else
    FAIL=$((FAIL+1)); echo "  FAIL invalid SCR closure mutated ledger: $bad_args"
  fi
done
reject_unchanged "SCR resolve requires decision and preserves bytes" L-validation.json \
  run spec-change-request --ledger L-validation.json --id SCR-001 --resolve --human tester --note why
chk "SCR accepted requires amended artifact" 0 run spec-change-request --ledger L-validation.json --id SCR-001 --resolve --decision accepted --amended SPEC.md --human tester --note why

run spec-change-request --ledger L-validation.json --repo valid --source PF-002 --requested-change "reject" --evidence "log:4" >/dev/null
chk "SCR rejected accepts rationale" 0 run spec-change-request --ledger L-validation.json --id SCR-002 --resolve --decision rejected --human tester --note "not aligned"
run spec-change-request --ledger L-validation.json --repo valid --source PF-002 --requested-change "replace" --evidence "log:5" >/dev/null
chk "SCR superseded accepts replacement reference" 0 run spec-change-request --ledger L-validation.json --id SCR-003 --resolve --decision superseded --amended SPEC-v2.md --human tester --note why

echo "== T73b P1 ledger integrity: readiness config and one-shot closures =="
"$PY" "$KIT/tests/ledger-integrity-regressions.py" "$QL" >/dev/null 2>&1 \
  && { PASS=$((PASS+1)); echo "  ok   P1 ledger integrity regressions"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL P1 ledger integrity regressions"; }

check_bad_config() {
  local desc="$1" json="$2"
  printf '%s\n' "$json" > c-bad-validation.json
  rm -f L-bad-validation.json
  run init --config c-bad-validation.json --out L-bad-validation.json >/dev/null 2>&1; local got=$?
  if [ "$got" -ne 0 ] && [ ! -e L-bad-validation.json ]; then
    PASS=$((PASS+1)); echo "  ok   $desc"
  else
    FAIL=$((FAIL+1)); echo "  FAIL $desc (exit=$got or output created)"
  fi
}
check_bad_config "repos must be a list" '{"repos":{}}'
check_bad_config "repo entries must be objects" '{"repos":["x"]}'
check_bad_config "repo names must be nonempty" '{"repos":[{"name":" ","path":"x","type":"python"}]}'
check_bad_config "repo names must be unique" '{"repos":[{"name":"x","path":"a","type":"python"},{"name":"x","path":"b","type":"node"}]}'
check_bad_config "integration is a reserved repo name" '{"repos":[{"name":"integration","path":"x","type":"python"}]}'
check_bad_config "repo paths must be nonempty" '{"repos":[{"name":"x","path":" ","type":"python"}]}'
check_bad_config "repo types must be supported" '{"repos":[{"name":"x","path":"x","type":"ruby"}]}'
check_bad_config "qa_tools_order must be nonempty" '{"defaults":{"qa_tools_order":[]},"repos":[]}'
check_bad_config "qa_tools_order entries must be strings" '{"defaults":{"qa_tools_order":[1]},"repos":[]}'
check_bad_config "qa_tools_order entries must be unique and nonempty" '{"defaults":{"qa_tools_order":["x","x"]},"repos":[]}'
check_bad_config "qa_tools_order entries cannot be blank" '{"defaults":{"qa_tools_order":[" "]},"repos":[]}'
for supported_type in maven flutter python node go rust dotnet cpp gradle swift; do
  printf '{"repos":[{"name":"x","path":"x","type":"%s"}]}\n' "$supported_type" > c-supported.json
  chk "supported repo type: $supported_type" 0 run init --config c-supported.json --out L-supported.json
done
check_bad_config "coverage threshold cannot be negative" '{"defaults":{"coverage_threshold":-1},"repos":[]}'
check_bad_config "coverage threshold cannot exceed 100" '{"defaults":{"coverage_threshold":101},"repos":[]}'
check_bad_config "max_iterations must be positive" '{"defaults":{"max_iterations":0},"repos":[]}'
check_bad_config "tools_per_cycle must be positive" '{"defaults":{"tools_per_cycle":0},"repos":[]}'

for cmd in \
  "log-step --repo valid --tool code-review --iteration 0" \
  "ingest-gate --repo valid --iteration 0 --ruff repo-valid/reports/ruff.json" \
  "log-gate --repo valid --iteration 0 --kind regression --verdict pass" \
  "flag-blocker --repo valid --iteration 0 --note breach" \
  "rubric-ingest --repo valid --iteration 0 --report missing.json"
do
  cp L-validation.json L-validation-before-iteration.json
  eval "run $cmd --ledger L-validation.json" >/dev/null 2>&1; rc=$?
  if [ "$rc" -ne 0 ] && cmp -s L-validation-before-iteration.json L-validation.json; then
    PASS=$((PASS+1)); echo "  ok   iteration <1 rejected without mutation: $cmd"
  else
    FAIL=$((FAIL+1)); echo "  FAIL iteration <1 changed ledger: $cmd"
  fi
done

printf '[{"code":"E501","filename":"x.py","location":{"row":1}}]\n' > repo-valid/reports/ruff.json
chk "newer ingest-gate state accepted" 0 run ingest-gate --ledger L-validation.json --repo valid --iteration 3 --ruff repo-valid/reports/ruff.json
reject_unchanged "older ingest-gate iteration cannot supersede newer state" L-validation.json \
  run ingest-gate --ledger L-validation.json --repo valid --iteration 2 --ruff repo-valid/reports/ruff.json
chk "newer blocker state accepted" 0 run flag-blocker --ledger L-validation.json --repo valid --kind t73 --iteration 3 --note breach
reject_unchanged "older blocker iteration cannot supersede newer state" L-validation.json \
  run flag-blocker --ledger L-validation.json --repo valid --kind t73 --iteration 2 --note older
cat > T73-RUBRIC.md <<'EOF'
# T73 rubric
threshold: 0.50
- [ ] RB-01 (peso 1) - evidence
EOF
cat > t73-grader.json <<'EOF'
{"criteria":[{"id":"RB-01","verdict":"pass","evidence":"x.py:1","note":"ok"}]}
EOF
chk "newer rubric state accepted" 0 run rubric-ingest --ledger L-validation.json --repo valid --iteration 3 --rubric T73-RUBRIC.md --report t73-grader.json
reject_unchanged "older rubric iteration cannot supersede newer state" L-validation.json \
  run rubric-ingest --ledger L-validation.json --repo valid --iteration 2 --rubric T73-RUBRIC.md --report t73-grader.json

for bad_counts in "--reported -1" "--gated-reported -1" "--fixed -1" "--deferred -1" \
  "--suppressed -1" "--files-changed -1" "--reported 1 --gated-reported 2"
do
  cp L-validation.json L-validation-before-counts.json
  eval "run log-step --ledger L-validation.json --repo valid --tool code-review --iteration 1 $bad_counts" >/dev/null 2>&1; rc=$?
  if [ "$rc" -ne 0 ] && cmp -s L-validation-before-counts.json L-validation.json; then
    PASS=$((PASS+1)); echo "  ok   invalid log-step counters rejected: $bad_counts"
  else
    FAIL=$((FAIL+1)); echo "  FAIL invalid log-step counters changed ledger: $bad_counts"
  fi
done
reject_unchanged "negative FACT-gate count rejected without mutation" L-validation.json \
  run log-gate --ledger L-validation.json --repo valid --iteration 1 --kind regression --verdict fail --count -1
chk "log-step allows fixed above reported" 0 rstep --ledger L-validation.json --repo valid --tool code-review --iteration 2 --reported 1 --fixed 2
reject_unchanged "older log-step iteration cannot supersede newer state" L-validation.json \
  rstep --ledger L-validation.json --repo valid --tool code-review --iteration 1
chk "same-cycle retry remains valid" 0 rstep --ledger L-validation.json --repo valid --tool code-review --iteration 2
chk "newer FACT-gate state accepted" 0 run log-gate --ledger L-validation.json --repo valid --iteration 3 --kind regression --verdict fail --count 1
reject_unchanged "older FACT-gate iteration cannot supersede newer state" L-validation.json \
  run log-gate --ledger L-validation.json --repo valid --iteration 2 --kind regression --verdict pass
cat > c-integration-readiness.json <<'EOF'
{"defaults":{"qa_tools_order":["code-review"]},"repos":[],"integration":{"enabled":true}}
EOF
run init --config c-integration-readiness.json --out L-integration-readiness.json >/dev/null
rstep --ledger L-integration-readiness.json --repo integration --tool integration-tests \
  --iteration 1 --tests-passed false >/dev/null
run log-gate --ledger L-integration-readiness.json --repo integration --iteration 1 \
  --kind gate-check --verdict pass >/dev/null
run readiness --ledger L-integration-readiness.json --json | "$PY" -c \
  "import json,sys; sys.exit(0 if json.load(sys.stdin)['dimensions']['integration']['raw'] == 0 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   integration failure survives later non-test event"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL integration failure hidden by later non-test event"; }
rstep --ledger L-integration-readiness.json --repo integration --tool integration-tests \
  --iteration 2 --tests-passed true >/dev/null
run readiness --ledger L-integration-readiness.json --json | "$PY" -c \
  "import json,sys; sys.exit(0 if json.load(sys.stdin)['dimensions']['integration']['raw'] == 1 else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   newer measured integration success recovers readiness"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL newer measured integration success did not recover readiness"; }
echo "== T74 npm router: probes Python before one installer invocation =="
if command -v node >/dev/null 2>&1; then
  ROUTER_BIN="$SB/router-bin"; ROUTER_LOG="$SB/router.log"
  ROUTER_FIXTURE_READY=1
  mkdir -p "$ROUTER_BIN"
  if [ "$(node -p 'process.platform')" = "win32" ]; then
    cat > "$ROUTER_BIN/fake-python.cs" <<'EOF'
using System;
using System.Diagnostics;
using System.IO;
class FakePython {
  static int Main(string[] args) {
    string role = Path.GetFileNameWithoutExtension(Process.GetCurrentProcess().MainModule.FileName).ToLowerInvariant();
    File.AppendAllText(Environment.GetEnvironmentVariable("USCHA_TEST_LOG"), role + " " + string.Join(" ", args) + "\r\n");
    if (Array.IndexOf(args, "--version") >= 0) {
      if (role == "python") return 1;
      Console.WriteLine("Python 3.8.0");
      return 0;
    }
    return role == "python" ? 9 : 0;
  }
}
EOF
    CSHARP_ROOT="${WINDIR:-C:/Windows}"
    command -v cygpath >/dev/null 2>&1 || ROUTER_FIXTURE_READY=0
    if [ "$ROUTER_FIXTURE_READY" -eq 1 ] && printf '%s' "$CSHARP_ROOT" | grep -Eq '^[A-Za-z]:'; then CSHARP_ROOT="$(cygpath -u "$CSHARP_ROOT")"; fi
    CSHARP_COMPILER="$CSHARP_ROOT/Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    [ -x "$CSHARP_COMPILER" ] || CSHARP_COMPILER="$CSHARP_ROOT/Microsoft.NET/Framework/v4.0.30319/csc.exe"
    [ -x "$CSHARP_COMPILER" ] || ROUTER_FIXTURE_READY=0
    if [ "$ROUTER_FIXTURE_READY" -eq 1 ]; then
      CSHARP_OUTPUT="$(cygpath -w "$ROUTER_BIN/python.exe")"
      CSHARP_SOURCE="$(cygpath -w "$ROUTER_BIN/fake-python.cs")"
      MSYS_NO_PATHCONV=1 "$CSHARP_COMPILER" /nologo "/out:$CSHARP_OUTPUT" "$CSHARP_SOURCE" >/dev/null 2>&1 \
        && cp "$ROUTER_BIN/python.exe" "$ROUTER_BIN/py.exe" \
        || ROUTER_FIXTURE_READY=0
    fi
    ROUTER_PRIMARY="python"; ROUTER_FALLBACK="py -3"
  else
    cat > "$ROUTER_BIN/python3" <<'EOF'
#!/usr/bin/env sh
printf 'python3 %s\n' "$*" >> "$USCHA_TEST_LOG"
[ "$1" = "--version" ] && exit 1
exit 9
EOF
    cat > "$ROUTER_BIN/python" <<'EOF'
#!/usr/bin/env sh
printf 'python %s\n' "$*" >> "$USCHA_TEST_LOG"
if [ "$1" = "--version" ]; then echo "Python 3.8.0"; exit 0; fi
exit 0
EOF
    chmod +x "$ROUTER_BIN/python3" "$ROUTER_BIN/python"
    ROUTER_PRIMARY="python3"; ROUTER_FALLBACK="python"
  fi
  if [ "$ROUTER_FIXTURE_READY" -eq 1 ]; then
    PATH="$ROUTER_BIN:$PATH" USCHA_TEST_LOG="$ROUTER_LOG" node "$ROOT/bin/uscha.js" version >/dev/null 2>&1; ROUTER_RC=$?
  else
    ROUTER_RC=99
  fi
  if [ "$ROUTER_FIXTURE_READY" -eq 1 ] && [ "$ROUTER_RC" -eq 0 ] && grep -Fxq "$ROUTER_PRIMARY --version" "$ROUTER_LOG" \
    && grep -Fxq "$ROUTER_FALLBACK --version" "$ROUTER_LOG" \
    && [ "$(grep -F "$ROUTER_FALLBACK " "$ROUTER_LOG" | grep -c 'install-uscha.py version')" -eq 1 ] \
    && [ "$(grep -F "$ROUTER_PRIMARY " "$ROUTER_LOG" | grep -c 'install-uscha.py version')" -eq 0 ] \
    && [ "$(grep -c 'install-uscha.py version' "$ROUTER_LOG")" -eq 1 ]; then
    PASS=$((PASS+1)); echo "  ok   unusable first Python falls through to verified fallback once"
  else
    FAIL=$((FAIL+1)); echo "  FAIL router did not probe/fallback exactly once"
  fi
else
  FAIL=$((FAIL+1)); echo "  FAIL node no esta disponible para probar fallback del router npm"
fi
echo "== T75 npm router: installer failure is not retried =="
if command -v node >/dev/null 2>&1; then
  ROUTER_BIN="$SB/router-failure-bin"; ROUTER_LOG="$SB/router-failure.log"
  ROUTER_FIXTURE_READY=1
  mkdir -p "$ROUTER_BIN"
  if [ "$(node -p 'process.platform')" = "win32" ]; then
    cat > "$ROUTER_BIN/fake-python.cs" <<'EOF'
using System;
using System.Diagnostics;
using System.IO;
class FakePython {
  static int Main(string[] args) {
    string role = Path.GetFileNameWithoutExtension(Process.GetCurrentProcess().MainModule.FileName).ToLowerInvariant();
    File.AppendAllText(Environment.GetEnvironmentVariable("USCHA_TEST_LOG"), role + " " + string.Join(" ", args) + "\r\n");
    if (Array.IndexOf(args, "--version") >= 0) { Console.WriteLine("Python 3.8.0"); return 0; }
    return role == "python" ? 23 : 0;
  }
}
EOF
    CSHARP_ROOT="${WINDIR:-C:/Windows}"
    command -v cygpath >/dev/null 2>&1 || ROUTER_FIXTURE_READY=0
    if [ "$ROUTER_FIXTURE_READY" -eq 1 ] && printf '%s' "$CSHARP_ROOT" | grep -Eq '^[A-Za-z]:'; then CSHARP_ROOT="$(cygpath -u "$CSHARP_ROOT")"; fi
    CSHARP_COMPILER="$CSHARP_ROOT/Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    [ -x "$CSHARP_COMPILER" ] || CSHARP_COMPILER="$CSHARP_ROOT/Microsoft.NET/Framework/v4.0.30319/csc.exe"
    [ -x "$CSHARP_COMPILER" ] || ROUTER_FIXTURE_READY=0
    if [ "$ROUTER_FIXTURE_READY" -eq 1 ]; then
      CSHARP_OUTPUT="$(cygpath -w "$ROUTER_BIN/python.exe")"
      CSHARP_SOURCE="$(cygpath -w "$ROUTER_BIN/fake-python.cs")"
      MSYS_NO_PATHCONV=1 "$CSHARP_COMPILER" /nologo "/out:$CSHARP_OUTPUT" "$CSHARP_SOURCE" >/dev/null 2>&1 \
        && cp "$ROUTER_BIN/python.exe" "$ROUTER_BIN/py.exe" \
        || ROUTER_FIXTURE_READY=0
    fi
    ROUTER_PRIMARY="python"; ROUTER_FALLBACK="py -3"
  else
    cat > "$ROUTER_BIN/python3" <<'EOF'
#!/usr/bin/env sh
printf 'python3 %s\n' "$*" >> "$USCHA_TEST_LOG"
if [ "$1" = "--version" ]; then echo "Python 3.8.0"; exit 0; fi
exit 23
EOF
    cat > "$ROUTER_BIN/python" <<'EOF'
#!/usr/bin/env sh
printf 'python %s\n' "$*" >> "$USCHA_TEST_LOG"
if [ "$1" = "--version" ]; then echo "Python 3.8.0"; exit 0; fi
exit 0
EOF
    chmod +x "$ROUTER_BIN/python3" "$ROUTER_BIN/python"
    ROUTER_PRIMARY="python3"; ROUTER_FALLBACK="python"
  fi
  if [ "$ROUTER_FIXTURE_READY" -eq 1 ]; then
    PATH="$ROUTER_BIN:$PATH" USCHA_TEST_LOG="$ROUTER_LOG" node "$ROOT/bin/uscha.js" version >/dev/null 2>&1; ROUTER_RC=$?
  else
    ROUTER_RC=99
  fi
  # "without another interpreter" = the installer ran EXACTLY ONCE, by the primary, and no
  # fallback retried it. Counting total install invocations captures that intent directly and
  # is platform-robust; the old `! grep -Fq "$ROUTER_FALLBACK"` matched a substring and broke
  # on POSIX, where the fallback "python" is a prefix of the primary "python3" (found by CI).
  if [ "$ROUTER_FIXTURE_READY" -eq 1 ] && [ "$ROUTER_RC" -eq 23 ] && grep -Fxq "$ROUTER_PRIMARY --version" "$ROUTER_LOG" \
    && [ "$(grep -F "$ROUTER_PRIMARY " "$ROUTER_LOG" | grep -c 'install-uscha.py version')" -eq 1 ] \
    && [ "$(grep -c 'install-uscha.py version' "$ROUTER_LOG")" -eq 1 ]; then
    PASS=$((PASS+1)); echo "  ok   installer exit 23 is preserved without another interpreter"
  else
    FAIL=$((FAIL+1)); echo "  FAIL router retried or changed installer failure status"
  fi
else
  FAIL=$((FAIL+1)); echo "  FAIL node no esta disponible para probar failure del router npm"
fi
echo "== T76 workbench doctor: usable Python fallback and source skill roster =="
DOCTOR_BIN="$SB/doctor-bin"; DOCTOR_HOME="$SB/doctor-home"
mkdir -p "$DOCTOR_BIN" "$DOCTOR_HOME/.claude/skills"
cat > "$DOCTOR_BIN/python3" <<'EOF'
#!/usr/bin/env sh
echo "Python 2.7.18"
EOF
if case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) true;; *) false;; esac; then
  cat > "$DOCTOR_BIN/python" <<'EOF'
#!/usr/bin/env sh
echo "Python 2.7.18"
EOF
  cat > "$DOCTOR_BIN/py" <<'EOF'
#!/usr/bin/env sh
if [ "$#" -eq 2 ] && [ "$1" = "-3" ] && [ "$2" = "--version" ]; then
  echo "Python 3.11.9"
  exit 0
fi
exit 1
EOF
  chmod +x "$DOCTOR_BIN/python" "$DOCTOR_BIN/py"
else
  cat > "$DOCTOR_BIN/python" <<'EOF'
#!/usr/bin/env sh
echo "Python 3.11.9"
EOF
  chmod +x "$DOCTOR_BIN/python"
fi
chmod +x "$DOCTOR_BIN/python3"
DOCTOR_SKILL_COUNT=0
for source_skill in "$KIT/.claude/skills"/uscha-*; do
  [ -d "$source_skill" ] || continue
  skill_name="$(basename "$source_skill")"
  mkdir -p "$DOCTOR_HOME/.claude/skills/$skill_name"
  : > "$DOCTOR_HOME/.claude/skills/$skill_name/SKILL.md"
  DOCTOR_SKILL_COUNT=$((DOCTOR_SKILL_COUNT+1))
done
DOCTOR_OUT="$(HOME="$DOCTOR_HOME" PATH="$DOCTOR_BIN:$PATH" bash "$KIT/workbench-doctor.sh")"
DOCTOR_SKILLS_OK=1
for source_skill in "$KIT/.claude/skills"/uscha-*; do
  [ -d "$source_skill" ] || continue
  skill_name="$(basename "$source_skill")"
  printf '%s\n' "$DOCTOR_OUT" | grep -Fq "$skill_name" || DOCTOR_SKILLS_OK=0
done
if [ "$DOCTOR_SKILL_COUNT" -gt 0 ] && [ "$DOCTOR_SKILLS_OK" -eq 1 ] \
  && printf '%s\n' "$DOCTOR_OUT" | grep -Fq "Python 3.8+" \
  && printf '%s\n' "$DOCTOR_OUT" | grep -Fq "Python 3.11.9" \
  && ! printf '%s\n' "$DOCTOR_OUT" | grep -Fq "Python 2.7.18"; then
  PASS=$((PASS+1)); echo "  ok   doctor uses Python >=3.8 fallback and current uscha-* skill roster"
else
  FAIL=$((FAIL+1)); echo "  FAIL doctor did not use source roster or usable Python fallback"
fi

echo "== T77 Claude install rolls back the complete managed target on a late failure =="
ROLLBACK_HOME="$SB/home-installer-claude-rollback"
ROLLBACK_ROOT="$ROLLBACK_HOME/.claude"
ROLLBACK_FAULT="$SB/claude-rollback-fault"
mkdir -p "$ROLLBACK_ROOT/skills/unrelated-skill" "$ROLLBACK_ROOT/hooks" "$ROLLBACK_FAULT"
for source_skill in "$KIT/.claude/skills"/uscha-*; do
  [ -d "$source_skill" ] || continue
  skill_name="$(basename "$source_skill")"
  mkdir -p "$ROLLBACK_ROOT/skills/$skill_name"
  printf 'previous-%s\n' "$skill_name" > "$ROLLBACK_ROOT/skills/$skill_name/sentinel.bin"
done
printf 'unrelated-skill\n' > "$ROLLBACK_ROOT/skills/unrelated-skill/sentinel.bin"
printf 'previous-hook\n' > "$ROLLBACK_ROOT/hooks/block-approved-writes.py"
printf 'unrelated-file\n' > "$ROLLBACK_ROOT/unrelated.bin"
printf '{"theme":"sentinel","permissions":{"allow":["Read"]},"hooks":{"PostToolUse":[{"matcher":"*","hooks":[]}]}}\n' > "$ROLLBACK_ROOT/settings.json"
printf 'previous-marker\n' > "$ROLLBACK_ROOT/uscha-install.json"
cat > "$ROLLBACK_FAULT/sitecustomize.py" < "$KIT/tests/blocks/t77_1.py"
cat > "$ROLLBACK_FAULT/snapshot.py" < "$KIT/tests/blocks/t77_2.py"
"$PY" "$ROLLBACK_FAULT/snapshot.py" "$ROLLBACK_HOME" > "$ROLLBACK_FAULT/before.json"
PYTHONPATH="$ROLLBACK_FAULT" USCHA_FAULT_WITNESS="$ROLLBACK_FAULT/witness.txt" \
  "$PY" "$KIT/install-uscha.py" install --target claude --home "$ROLLBACK_HOME" --json \
  > "$ROLLBACK_FAULT/stdout.txt" 2> "$ROLLBACK_FAULT/stderr.txt"
ROLLBACK_RC=$?
"$PY" "$ROLLBACK_FAULT/snapshot.py" "$ROLLBACK_HOME" > "$ROLLBACK_FAULT/after.json"
if [ "$ROLLBACK_RC" -ne 0 ] \
  && grep -Fxq 'late' "$ROLLBACK_FAULT/witness.txt" \
  && cmp -s "$ROLLBACK_FAULT/before.json" "$ROLLBACK_FAULT/after.json"; then
  PASS=$((PASS+1)); echo "  ok   late Claude failure restores the full managed tree and unrelated state"
else
  FAIL=$((FAIL+1)); echo "  FAIL late Claude failure left a partial install or changed unrelated state"
fi

rm -f "$ROLLBACK_ROOT/uscha-install.json" "$ROLLBACK_FAULT/witness.txt"
"$PY" "$ROLLBACK_FAULT/snapshot.py" "$ROLLBACK_HOME" > "$ROLLBACK_FAULT/before-no-marker.json"
PYTHONPATH="$ROLLBACK_FAULT" USCHA_FAULT_WITNESS="$ROLLBACK_FAULT/witness.txt" \
  "$PY" "$KIT/install-uscha.py" install --target claude --home "$ROLLBACK_HOME" --json \
  > "$ROLLBACK_FAULT/stdout-no-marker.txt" 2> "$ROLLBACK_FAULT/stderr-no-marker.txt"
ROLLBACK_NO_MARKER_RC=$?
"$PY" "$ROLLBACK_FAULT/snapshot.py" "$ROLLBACK_HOME" > "$ROLLBACK_FAULT/after-no-marker.json"
if [ "$ROLLBACK_NO_MARKER_RC" -ne 0 ] \
  && grep -Fxq 'late' "$ROLLBACK_FAULT/witness.txt" \
  && [ ! -e "$ROLLBACK_ROOT/uscha-install.json" ] \
  && cmp -s "$ROLLBACK_FAULT/before-no-marker.json" "$ROLLBACK_FAULT/after-no-marker.json"; then
  PASS=$((PASS+1)); echo "  ok   late Claude failure does not leave a newly created marker"
else
  FAIL=$((FAIL+1)); echo "  FAIL late Claude failure left a marker that did not exist before"
fi

echo "== T77b (1.41.1): Codex install rollback restores the pre-existing install (data-loss fix) =="
"$PY" - "$KIT/install-uscha.py" < "$KIT/tests/blocks/t77b_1.py"
if [ $? -eq 0 ]; then PASS=$((PASS+1)); echo "  ok   a failed Codex swap restores the pre-existing copy and the old plugin (no data loss)"; \
else FAIL=$((FAIL+1)); echo "  FAIL Codex rollback lost or stranded the pre-existing install"; fi

echo "== T78 (1.41.2): NOT READY title is score-aware -- never says 'no arranca' once started =="
# isolated subdir: dashboard scans the CWD for ADRs/specs, so run away from the shared sandbox
mkdir -p title-sb && ( cd title-sb
  printf -- "# ACCEPTANCE\n\n- [ ] uno\n- [ ] dos\n" > title-acc.md
  # ADR-073: static evidence is witnessed -- the fixture declares an analyzer and B below runs it, so a passing gate is a measurement
  mkdir -p r; printf "import os\nos.makedirs('reports', exist_ok=True)\nopen('reports/ruff.json', 'w').write('[]')\n" > t78-an.py
  printf '{ "defaults": { "acceptance_file": "title-acc.md" },\n  "repos": [ {"name":"solo","path":"r","type":"python","static_commands":[["%s","../t78-an.py"]]} ], "integration": {"enabled": false} }\n' "$PY_JSON" > title-cfg.json
  run init --config title-cfg.json --out L-title-a.json >/dev/null 2>&1
  # A: virgin ledger -> score 0 -> "sin evidencia medida", NOT "no arranca"
  run dashboard --ledger L-title-a.json --json 2>/dev/null | "$PY" -c "
import json, sys
r = json.load(sys.stdin)['readiness']
t = r['title'] or ''
sys.exit(0 if (r['band'] == 'NOT READY' and (r['score'] or 0) == 0
               and 'arranca' not in t and 'no measured evidence' in t) else 1)" \
    && { PASS=$((PASS+1)); echo "  ok   score 0 -> 'sin evidencia medida' (no 'no arranca')"; } \
    || { FAIL=$((FAIL+1)); echo "  FAIL titulo virgen incorrecto"; }
  # B: one passing gate -> score >0 but still NOT READY -> "en construccion", never "no arranca"
  cp L-title-a.json L-title-b.json
  run static-run --repo solo --ledger L-title-b.json >/dev/null 2>&1
  run log-gate --repo solo --iteration 1 --kind simplicity --verdict pass --ledger L-title-b.json >/dev/null 2>&1
  run dashboard --ledger L-title-b.json --json 2>/dev/null | "$PY" -c "
import json, sys
r = json.load(sys.stdin)['readiness']
t = r['title'] or ''
sys.exit(0 if (r['band'] == 'NOT READY' and 0 < (r['score'] or 0) < 50
               and 'arranca' not in t and 'construction' in t) else 1)" \
    && { PASS=$((PASS+1)); echo "  ok   score >0 NOT READY -> 'en construccion' (no 'no arranca')"; } \
    || { FAIL=$((FAIL+1)); echo "  FAIL titulo iniciado incorrecto"; }
  echo "$PASS $FAIL" > title-counts.txt )
read PASS FAIL < title-sb/title-counts.txt

echo "== T79 (1.51.2): auto-open fires on FIRST materialization only -- re-renders reuse one self-refreshing tab =="
T79_RES="$("$PY" - "$KIT/.claude/skills/uscha-mirador/mirador-render.py" "$KIT/.claude/skills/uscha-mirador/mirador.template.html" < "$KIT/tests/blocks/t79_1.py"
)"
if [ "$T79_RES" = "OK" ]; then PASS=$((PASS+1)); echo "  ok   first=1 open, re-render=0 (one self-refreshing tab), --open forces, --no-open wins (fresh too), --refresh 0 frozen"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T79_RES"; fi

echo "== T80 (1.42.0): mirador status story (como viene/que lo traba/que sigue) present + fed by the ledger =="
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" }, "repos": [ {"name":"solo","path":"repo-c","type":"python"} ], "integration": {"enabled": false} }\n' > status-cfg.json
run init --config status-cfg.json --out L-status.json >/dev/null 2>&1
run log-gate --repo solo --iteration 1 --kind simplicity --verdict fail --count 3 --ledger L-status.json >/dev/null 2>&1
runpy "$KIT/.claude/skills/uscha-mirador/mirador-render.py" --engine "$QL" --ledger L-status.json \
  --template "$KIT/.claude/skills/uscha-mirador/mirador.template.html" --out status-mir.html --no-open >/dev/null 2>&1
"$PY" - status-mir.html < "$KIT/tests/blocks/t80_1__PYIN.py"
if [ $? -eq 0 ]; then PASS=$((PASS+1)); echo "  ok   status scaffold present and 'que lo traba' fed by a measured sub-score"; \
else FAIL=$((FAIL+1)); echo "  FAIL status story missing or not fed by the ledger"; fi

echo "== T81 (1.43.0): 'uscha mirador' verb renders the dashboard from the ledger (no python/paths for the user) =="
"$PY" "$KIT/install-uscha.py" mirador --ledger L-status.json --out uscha-mir.html --no-open >/dev/null 2>&1
if [ $? -eq 0 ] && [ -f uscha-mir.html ] && grep -q 'id="status"' uscha-mir.html; then
  PASS=$((PASS+1)); echo "  ok   uscha mirador renders mirador.html with the status story"; \
else FAIL=$((FAIL+1)); echo "  FAIL uscha mirador did not render the dashboard"; fi
"$PY" "$KIT/install-uscha.py" mirador --ledger NOPE-missing.json --no-open >/dev/null 2>&1
if [ $? -ne 0 ]; then PASS=$((PASS+1)); echo "  ok   uscha mirador fails clearly when the ledger is missing"; \
else FAIL=$((FAIL+1)); echo "  FAIL uscha mirador did not fail on a missing ledger"; fi

echo "== T82 (1.44.0): coverage sin reporte es UNMEASURED, distinto de un 0% medido =="
mkdir -p t82-sin t82-con/target/site/jacoco
printf '<?xml version="1.0" encoding="UTF-8"?>\n<report name="r"><counter type="LINE" missed="10" covered="0"/></report>\n' > t82-con/target/site/jacoco/jacoco.xml
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" },\n  "repos": [ {"name":"t82sin","path":"t82-sin","type":"maven"}, {"name":"t82con","path":"t82-con","type":"maven"} ], "integration": {"enabled": false} }\n' > t82-cfg.json
run init --config t82-cfg.json --out L-t82.json >/dev/null 2>&1
wrun L-t82.json t82con >/dev/null 2>&1   # 2.10.0: the measured 0% must be born of a test-run
run readiness --ledger L-t82.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin); by = d['by_repo']
# el repo SIN reporte y el repo CON reporte que dice 0% puntuan igual (0.0) pero son
# HECHOS distintos: solo el primero es una medicion faltante
sys.exit(0 if (by['t82sin']['facts']['coverage_unmeasured'] is True
               and by['t82con']['facts']['coverage_unmeasured'] is False
               and by['t82con']['facts']['coverage_pct'] == 0.0
               and d['facts'].get('coverage_unmeasured_repos') == ['t82sin']) else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   'sin reporte' y '0% medido' son hechos distintos"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL coverage no distingue no-instrumentado de cero medido"; }
run readiness --ledger L-t82.json 2>/dev/null | grep -q "NO coverage report found in: t82sin" \
  && { PASS=$((PASS+1)); echo "  ok   el aviso nombra el repo y el remedio (no hay que leer el motor)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL sin aviso visible de coverage UNMEASURED"; }
# exencion DECLARADA por el humano: redistribuye el peso (procedencia config), no es silencio.
# Con el resto de las dimensiones en verde, el repo legacy sin instrumentar queda clavado
# en 66.7 (2 de 3 dimensiones) -- el techo real reportado en campo -- y solo la DECLARACION
# humana lo libera. El silencio, por si solo, nunca sube el numero.
t82_setup() { # $1 = config, $2 = ledger
  run init --config "$1" --out "$2" >/dev/null 2>&1
  for t in code-review judgment-day improve; do
    rstep --repo t82sin --tool "$t" --iteration 1 --tests-passed true --ledger "$2" >/dev/null 2>&1
  done
  run ingest-gate --repo t82sin --tool code-review --iteration 1 --json-report /dev/null --ledger "$2" >/dev/null 2>&1
  run static-run --repo t82sin --ledger "$2" >/dev/null 2>&1
  run log-gate --repo t82sin --iteration 1 --kind simplicity --verdict pass --ledger "$2" >/dev/null 2>&1
}
# ADR-073: the fixture repo declares an analyzer (a clean SpotBugs report) and t82_setup runs it: static is a witnessed measurement
printf '%s\n' 'import os' "os.makedirs('target', exist_ok=True)" "open('target/spotbugsXml.xml', 'w').write('<BugCollection></BugCollection>')" > t82-an.py
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" },\n  "repos": [ {"name":"t82sin","path":"t82-sin","type":"maven","static_commands":[["%s","../t82-an.py"]]} ], "integration": {"enabled": false} }\n' "$PY_JSON" > t82-base.json
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md", "readiness_weights": {"coverage": 0} },\n  "repos": [ {"name":"t82sin","path":"t82-sin","type":"maven","static_commands":[["%s","../t82-an.py"]]} ], "integration": {"enabled": false} }\n' "$PY_JSON" > t82-decl.json
t82_setup t82-base.json L-t82b.json
t82_setup t82-decl.json L-t82d.json
T82_BASE=$(run readiness --ledger L-t82b.json --json 2>/dev/null | "$PY" -c "import json,sys; print(json.load(sys.stdin)['by_repo']['t82sin']['score'])")
T82_DECL=$(run readiness --ledger L-t82d.json --json 2>/dev/null | "$PY" -c "import json,sys; print(json.load(sys.stdin)['by_repo']['t82sin']['score'])")
if [ "$T82_BASE" = "66.7" ] && [ "$T82_DECL" = "100.0" ]; then
  PASS=$((PASS+1)); echo "  ok   sin declarar 66.7 (techo real) -> declarando coverage=0 sube a 100.0"; \
else FAIL=$((FAIL+1)); echo "  FAIL exencion declarada: base=$T82_BASE decl=$T82_DECL (esperado 66.7/100.0)"; fi

echo "== T83 (1.44.0): tipo 'ant' + reportes JUnit fuera de la convencion maven =="
mkdir -p t83-ant/reports/junit t83-ant/coverage
printf '<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="AppTest" tests="2" failures="0" errors="0" skipped="0">\n  <testcase classname="AppTest" name="testAC01_x"/>\n  <testcase classname="AppTest" name="testAC02_y"/>\n</testsuite>\n' > t83-ant/reports/junit/TEST-AppTest.xml
printf '<?xml version="1.0" encoding="UTF-8"?>\n<report name="a"><counter type="LINE" missed="30" covered="70"/></report>\n' > t83-ant/coverage/jacoco.xml
# Dos trampas reales de un arbol legacy, que ejercitan los DOS mecanismos:
#  (a) third-party: sus reportes nunca son nuestros -> PODADO
#  (b) un XML que se llama TEST-*.xml pero NO es JUnit, en el arbol propio (un fixture) ->
#      TOLERADO con aviso. Sin esto, un archivo suelto abortaba la corrida con SystemExit 2.
# Nota: build/ y coverage/ NO se podan aca a proposito -- los reportes VIVEN ahi.
mkdir -p t83-ant/node_modules/dep t83-ant/src/test/resources
printf '<?xml version="1.0" encoding="UTF-8"?>\n<report name="vendored"><counter type="LINE" missed="900" covered="100"/></report>\n' > t83-ant/node_modules/dep/jacoco.xml
printf '<?xml version="1.0" encoding="UTF-8"?>\n<project name="tampoco"/>\n' > t83-ant/node_modules/dep/TEST-Dep.xml
printf '<?xml version="1.0" encoding="UTF-8"?>\n<fixture name="no-soy-junit"/>\n' > t83-ant/src/test/resources/TEST-Fixture.xml
#  (c) raiz <testsuite> VALIDA pero contadores imposibles (corrida truncada): la validacion
#      de contadores TAMBIEN salia por SystemExit(2), fuera del bloque tolerante.
printf '<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="Trunc" tests="1" failures="5" errors="0" skipped="0"/>\n' > t83-ant/reports/junit/TEST-Truncado.xml
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md", "coverage_threshold": 60 },\n  "repos": [ {"name":"t83ant","path":"t83-ant","type":"ant"} ], "integration": {"enabled": false} }\n' > t83-cfg.json
run init --config t83-cfg.json --out L-t83.json >/dev/null 2>&1
"$PY" - "$QL" < "$KIT/tests/blocks/t83_1__PYIN.py"
if [ $? -eq 0 ]; then PASS=$((PASS+1)); echo "  ok   ant: descubre, poda third-party, y DESCARTA-REGISTRANDO lo inservible sin abortar"; \
else FAIL=$((FAIL+1)); echo "  FAIL ant: no descubre, no poda third-party, o aborta con un XML ajeno"; fi

echo "== T84 (1.44.0): nombres reservados de Windows no tumban el recorrido =="
"$PY" - "$QL" < "$KIT/tests/blocks/t84_1__PYIN.py"
if [ $? -eq 0 ]; then PASS=$((PASS+1)); echo "  ok   nul/con/aux/com3/lpt9 se saltan y no hay falsos positivos"; \
else FAIL=$((FAIL+1)); echo "  FAIL el filtro de nombres reservados es incorrecto"; fi

echo "== T86 (1.45.0): risk_profile is a named preset -- expands, explicit wins, unknown fails =="
printf -- "# ACCEPTANCE\n\n- [ ] uno\n" > t86-acc.md
# perfil E expande qa_tools_order + coverage_threshold + golden_required en el config del ledger
printf '{ "defaults": { "acceptance_file": "t86-acc.md", "risk_profile": "E" },\n  "repos": [ {"name":"solo","path":"repo-c","type":"python"} ], "integration": {"enabled": false} }\n' > t86-E.json
run init --config t86-E.json --out L-t86E.json >/dev/null 2>&1
"$PY" -c "
import json, sys
d = json.load(open('L-t86E.json', encoding='utf-8'))['config']['defaults']
sys.exit(0 if (d.get('qa_tools_order') == ['code-review','judgment-day','improve']
               and d.get('golden_required') is True and d.get('coverage_threshold') == 80
               and 'golden_required' in (d.get('_risk_profile_keys') or [])) else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   perfil E expande qa_tools_order/coverage/golden_required con marcador de procedencia"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL el perfil no expandio los knobs"; }
# lo explicito gana sobre el perfil (perfil A pero qa_tools_order declarado a mano)
printf '{ "defaults": { "acceptance_file": "t86-acc.md", "risk_profile": "A", "qa_tools_order": ["code-review","improve"] },\n  "repos": [ {"name":"solo","path":"repo-c","type":"python"} ], "integration": {"enabled": false} }\n' > t86-ov.json
run init --config t86-ov.json --out L-t86o.json >/dev/null 2>&1
"$PY" -c "
import json, sys
d = json.load(open('L-t86o.json', encoding='utf-8'))['config']['defaults']
sys.exit(0 if (d.get('qa_tools_order') == ['code-review','improve']
               and 'qa_tools_order' not in (d.get('_risk_profile_keys') or [])) else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   qa_tools_order explicito gana sobre el del perfil"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL el explicito no gano al perfil"; }
# perfil desconocido -> error duro (una declaracion de riesgo nunca es inerte)
printf '{ "defaults": { "acceptance_file": "t86-acc.md", "risk_profile": "Z" },\n  "repos": [ {"name":"solo","path":"repo-c","type":"python"} ], "integration": {"enabled": false} }\n' > t86-Z.json
run init --config t86-Z.json --out L-t86z.json >/dev/null 2>&1
if [ $? -ne 0 ]; then PASS=$((PASS+1)); echo "  ok   risk_profile desconocido falla duro (nunca inerte)"; \
else FAIL=$((FAIL+1)); echo "  FAIL perfil desconocido no fallo"; fi
# byte-identico sin perfil: un config sin risk_profile/golden_required NO gana campos nuevos
printf '{ "defaults": { "acceptance_file": "t86-acc.md" },\n  "repos": [ {"name":"solo","path":"repo-c","type":"python"} ], "integration": {"enabled": false} }\n' > t86-bare.json
run init --config t86-bare.json --out L-t86b.json >/dev/null 2>&1
run readiness --ledger L-t86b.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
# sin golden_required en juego, ni el repo ni el agregado ganan el campo golden_missing
sys.exit(0 if ('golden_missing' not in d['by_repo']['solo']['facts']
               and 'golden_missing_repos' not in d['facts']) else 1)" \
  && { PASS=$((PASS+1)); echo "  ok   sin perfil: readiness no gana campos golden (byte-identico)"; } \
  || { FAIL=$((FAIL+1)); echo "  FAIL sin perfil aparecieron campos golden (rompe byte-identico)"; }

echo "== T87 (1.45.0): golden_required caps readiness to 49 when the approved golden is ABSENT =="
# pesos aislados en static+convergence (=1.0) -> base agregada 100, para ver morder el cap
t87() { # $1 = extra defaults ; $2 = 'golden' para loguear golden aprobado ; imprime score|source
  printf '{ "defaults": { "acceptance_file": "t86-acc.md", "readiness_weights": {"acceptance":0,"adr":0,"coverage":0,"static_gate":0,"convergence":100}, "qa_tools_external": ["judgment-day","improve"] %s },\n  "repos": [ {"name":"solo","path":"repo-g","type":"python"} ], "integration": {"enabled": false} }\n' "$1" > t87.json
  run init --config t87.json --out L-t87.json >/dev/null 2>&1
  for tl in code-review judgment-day improve; do rstep --repo solo --tool "$tl" --iteration 1 --tests-passed true --ledger L-t87.json >/dev/null 2>&1; done
  run ingest-gate --repo solo --tool code-review --iteration 1 --json-report /dev/null --ledger L-t87.json >/dev/null 2>&1
  run log-gate --repo solo --iteration 1 --kind simplicity --verdict pass --ledger L-t87.json >/dev/null 2>&1
  wrun L-t87.json solo >/dev/null 2>&1     # 2.25.0 (ADR-070): the completion floor needs a witnessed green run too
  wstatic L-t87.json solo                   # ADR-073 D: and a witnessed static run, so the cap under test is the one observed
  [ "${2:-}" = golden ] && run log-gate --repo solo --iteration 1 --kind golden-diff --verdict pass --ledger L-t87.json >/dev/null 2>&1
  run readiness --ledger L-t87.json --json 2>/dev/null | "$PY" -c "import json,sys;d=json.load(sys.stdin);print('%s|%s'%(d['score'], d.get('cap_source')))"
}
R_E=$(t87 ', "risk_profile": "E"')                              # perfil E, sin golden
R_G=$(t87 ', "risk_profile": "E"' golden)                       # perfil E, con golden aprobado
R_C=$(t87 ', "golden_required": true')                          # declarado directo, sin golden
R_O=$(t87 ', "risk_profile": "E", "golden_required": false')    # override explicito
if [ "$R_E" = "49|requirement (profile E)" ] && [ "${R_G%%|*}" = "100.0" ] \
   && [ "$R_C" = "49|requirement (config)" ] && [ "${R_O%%|*}" = "100.0" ]; then
  PASS=$((PASS+1)); echo "  ok   sin golden -> cap 49 (perfil E / config); con golden o override -> no capea"; \
else FAIL=$((FAIL+1)); echo "  FAIL golden cap: E=$R_E G=$R_G C=$R_C O=$R_O"; fi

echo "== T88 (1.46.0): statusline scripts are generic (config-driven) and degrade to empty =="
T88="$(mktemp -d)"
mkdir -p "$T88/.claude" "$T88/src"
cat > "$T88/uscha.config.json" <<'JSON'
{ "defaults": { "acceptance_file": "ACCEPTANCE.md" },
  "repos": [ { "name": "myproj", "path": ".", "type": "python", "label": "MY PROJECT",
    "roadmap": [ {"name":"01 Core","path":"src/core.py"}, {"name":"02 API","path":"src/api.py"} ],
    "build_priority": ["02 API","01 Core"] } ] }
JSON
printf -- "# ACCEPTANCE\n\n- [X] **AC-01** hecho\n- [ ] ac-02 — build the API\n" > "$T88/ACCEPTANCE.md"  # [X] mayus + ac minus: ejercita el IGNORECASE (debe seguir contando 1/2)
"$PY" -c "print('x'*300)" > "$T88/src/core.py"   # >200 bytes -> built ; src/api.py absent -> not built
echo '{"repos":{"myproj":{"snapshots":[{"tests":{"report_found":true,"passed":7},"coverage":{"report_found":true,"pct":55.0}}]}}}' > "$T88/QA-LEDGER.json"
CLAUDE_PROJECT_DIR="$T88" runpy "$KIT/templates/scripts/uscha_progress.py"
T88_RENDER=$(echo '{}' | CLAUDE_PROJECT_DIR="$T88" runpy "$KIT/templates/scripts/uscha_statusline.py" | sed 's/\x1b\[[0-9;]*m//g')
T88_HOME="$T88" "$PY" -c "
import json, os, sys
s = json.load(open(os.path.join(os.environ['T88_HOME'], '.claude', 'uscha-progress.json'), encoding='utf-8'))
# label + AC + roadmap all come from the config/files, nothing hardcoded, no ANTI-FARO
ok = (s['label'] == 'MY PROJECT' and s['pct'] == 50 and s['done'] == 1 and s['total'] == 2
      and s['tests'] == 7 and s['roadmap_done'] == 1 and s['roadmap_total'] == 2
      and s['roadmap_next'] == '02 API')
sys.exit(0 if ok else 1)"
T88_JSON=$?
# degradation: remove the progress file -> statusline prints an EMPTY (hidden) line
rm -f "$T88/.claude/uscha-progress.json"
T88_EMPTY=$(echo '{}' | CLAUDE_PROJECT_DIR="$T88" runpy "$KIT/templates/scripts/uscha_statusline.py")
rm -rf "$T88"
if [ "$T88_JSON" -eq 0 ] && echo "$T88_RENDER" | grep -q "MY PROJECT" \
   && ! echo "$T88_RENDER" | grep -qi "ANTI" && [ -z "$T88_EMPTY" ]; then
  PASS=$((PASS+1)); echo "  ok   config-driven progress + render, zero hardcoded project, hidden when no data"; \
else FAIL=$((FAIL+1)); echo "  FAIL statusline not generic or did not degrade (json=$T88_JSON empty=[$T88_EMPTY])"; fi

echo "== T89 (1.46.0): uscha init wires the statusline into settings.json (merge, no clobber) =="
T89="$(mktemp -d)"
T89_RC=0
"$PY" "$KIT/install-uscha.py" init --repo "$T89" >/dev/null 2>&1 || T89_RC=$?
T89_HOME="$T89" "$PY" -c "
import json, os, sys
h = os.environ['T89_HOME']
s = json.load(open(os.path.join(h, '.claude', 'settings.json'), encoding='utf-8'))
# the interpreter is OS-resolved (kit 1.51.0): python3 on POSIX, python on Windows
py = 'python' if os.name == 'nt' else 'python3'
sl_ok = s.get('statusLine', {}).get('command') == py + ' .claude/scripts/uscha_statusline.py'
stop = s.get('hooks', {}).get('Stop', [])
stop_ok = any(hh.get('command') == py + ' .claude/scripts/uscha_progress.py'
              for g in stop for hh in (g.get('hooks') or []))
scripts_ok = (os.path.isfile(os.path.join(h, '.claude', 'scripts', 'uscha_statusline.py'))
              and os.path.isfile(os.path.join(h, '.claude', 'scripts', 'uscha_progress.py')))
sys.exit(0 if (sl_ok and stop_ok and scripts_ok) else 1)" && T89_WIRED=0 || T89_WIRED=$?
# a foreign statusLine is a CONFLICT, never overwritten
T89_HOME="$T89" "$PY" -c "
import json, os
h = os.environ['T89_HOME']; p = os.path.join(h, '.claude', 'settings.json')
d = json.load(open(p, encoding='utf-8')); d['statusLine'] = {'type': 'command', 'command': 'mine'}
json.dump(d, open(p, 'w', encoding='utf-8'))"
"$PY" "$KIT/install-uscha.py" init --repo "$T89" >/dev/null 2>&1 || true
T89_HOME="$T89" "$PY" -c "
import json, os, sys
d = json.load(open(os.path.join(os.environ['T89_HOME'], '.claude', 'settings.json'), encoding='utf-8'))
sys.exit(0 if d['statusLine']['command'] == 'mine' else 1)" && T89_KEEP=0 || T89_KEEP=$?
rm -rf "$T89"
if [ "$T89_RC" -eq 0 ] && [ "$T89_WIRED" -eq 0 ] && [ "$T89_KEEP" -eq 0 ]; then
  PASS=$((PASS+1)); echo "  ok   init wires statusLine + Stop hook + scripts, and never clobbers a foreign statusLine"; \
else FAIL=$((FAIL+1)); echo "  FAIL init statusline wiring (rc=$T89_RC wired=$T89_WIRED keep=$T89_KEEP)"; fi

echo "== T90 (1.46.1): statusline shows MEASURED acceptance, never narrated (measured beats narrated) =="
# isolated subdir: the engine resolves acceptance_file relative to CWD, so it must run inside it
T90="$(mktemp -d)"
( cd "$T90" && mkdir -p .claude reports/junit
  # AC-01 and AC-02 both UNCHECKED, but AC-01 has a green testcase -> checkbox 0/2, MEASURED 1/2
  printf -- "# ACCEPTANCE\n\n- [ ] AC-01 — first\n- [ ] AC-02 — second\n" > ACCEPTANCE.md
  printf '<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="acc" tests="1" failures="0" errors="0" skipped="0">\n  <testcase classname="acc" name="AC-01_first"/>\n</testsuite>\n' > reports/junit/TEST.xml
  printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" }, "repos": [ {"name":"p","path":".","type":"python","label":"DEMO"} ], "integration": {"enabled": false} }\n' > uscha.config.json
  run init --config uscha.config.json --out QA-LEDGER.json >/dev/null 2>&1
  wrun QA-LEDGER.json p >/dev/null 2>&1
  # BEFORE record: no measured summary -> falls back to checkbox (0/2)
  CLAUDE_PROJECT_DIR="$(pwd)" runpy "$KIT/templates/scripts/uscha_progress.py"
  before=$("$PY" -c "import json;s=json.load(open('.claude/uscha-progress.json'));print('%s/%s'%(s['done'],s['total']))")
  run readiness --ledger QA-LEDGER.json --record >/dev/null 2>&1   # persist ledger['measured']
  CLAUDE_PROJECT_DIR="$(pwd)" runpy "$KIT/templates/scripts/uscha_progress.py"
  after=$("$PY" -c "import json;s=json.load(open('.claude/uscha-progress.json'));print('%s/%s'%(s['done'],s['total']))")
  echo "$before $after" > result.txt )
read T90_BEFORE T90_AFTER < "$T90/result.txt"
rm -rf "$T90"
# checkboxes say 0/2 (narrated); once the engine records, the statusline shows the MEASURED 1/2
if [ "$T90_BEFORE" = "0/2" ] && [ "$T90_AFTER" = "1/2" ]; then
  PASS=$((PASS+1)); echo "  ok   checkbox fallback 0/2 -> after readiness --record shows MEASURED 1/2 (agrees with the ledger)"; \
else FAIL=$((FAIL+1)); echo "  FAIL statusline not sourced from measured (before=$T90_BEFORE after=$T90_AFTER)"; fi

echo "== T91 (1.47.0): the trail feeds itself -- loop odometer in measured, mirador QA badge, statusline phase token =="
# isolated subdir (same reason as T90: acceptance_file resolves relative to CWD)
T91="$(mktemp -d)"
( cd "$T91" && mkdir -p .claude reports/junit
  printf -- "# ACCEPTANCE\n\n- [ ] AC-01 — first\n" > ACCEPTANCE.md
  printf '<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="acc" tests="1" failures="0" errors="0" skipped="0">\n  <testcase classname="acc" name="AC-01_first"/>\n</testsuite>\n' > reports/junit/TEST.xml
  printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" }, "repos": [ {"name":"p","path":".","type":"python","label":"DEMO"} ], "integration": {"enabled": false} }\n' > uscha.config.json
  run init --config uscha.config.json --out QA-LEDGER.json >/dev/null 2>&1
  run snapshot --ledger QA-LEDGER.json --repo p >/dev/null 2>&1
  # two QA loop passes -> phase "qa", loops 2
  rstep --ledger QA-LEDGER.json --repo p --tool code-review --iteration 1 --reported 3 --gated-reported 2 --fixed 2 >/dev/null 2>&1
  rstep --ledger QA-LEDGER.json --repo p --tool code-review --iteration 2 --reported 1 --gated-reported 1 --fixed 1 >/dev/null 2>&1
  run readiness --ledger QA-LEDGER.json --record >/dev/null 2>&1
  # 1) measured carries the odometer: derived phase + loop count + plateau flag per repo
  odo=$("$PY" -c "import json;r=json.load(open('QA-LEDGER.json'))['measured']['repos']['p'];print('%s/%s/%s'%(r['phase'],r['loops'],r['stalled']))")
  # 2) mirador trail: the 'qa' node badge shows the measured pass count
  badge=$(run dashboard --ledger QA-LEDGER.json --json 2>/dev/null | "$PY" -c "import json,sys;d=json.load(sys.stdin);print(next(p['count'] for p in d['phases'] if p['key']=='qa'))")
  # 3) statusline: the phase token comes from measured, rendered as 'qa×2'
  CLAUDE_PROJECT_DIR="$(pwd)" runpy "$KIT/templates/scripts/uscha_progress.py"
  tok=$("$PY" -c "import json;s=json.load(open('.claude/uscha-progress.json'));print('%s/%s'%(s['phase'],s['loops']))")
  line=$(CLAUDE_PROJECT_DIR="$(pwd)" runpy "$KIT/templates/scripts/uscha_statusline.py" < /dev/null)
  echo "$odo|$badge|$tok|$line" > result.txt )
T91_RES="$(cat "$T91/result.txt")"
rm -rf "$T91"
T91_ODO="${T91_RES%%|*}"; T91_REST="${T91_RES#*|}"
T91_BADGE="${T91_REST%%|*}"; T91_REST="${T91_REST#*|}"
T91_TOK="${T91_REST%%|*}"; T91_LINE="${T91_REST#*|}"
if [ "$T91_ODO" = "qa/2/False" ] && [ "$T91_BADGE" = "2 loops" ] && [ "$T91_TOK" = "qa/2" ] \
   && printf '%s' "$T91_LINE" | grep -q "qa×2"; then
  PASS=$((PASS+1)); echo "  ok   measured.repos.p={qa,2,not stalled} · mirador qa badge '2 loops' · statusline token 'qa×2'"; \
else FAIL=$((FAIL+1)); echo "  FAIL odometer broken (odo=$T91_ODO badge=$T91_BADGE tok=$T91_TOK line=$T91_LINE)"; fi

echo "== T92 (1.48.0): installer skill roster == dirs on disk, and uscha-status has a valid frontmatter =="
# same no-drift spirit as T57 (doctor roster): a new skill dir without registering it in
# install-uscha.py SKILLS would silently not install. The installer list must match disk.
"$PY" - "$KIT" < "$KIT/tests/blocks/t92_1.py"
if [ $? -eq 0 ]; then
  PASS=$((PASS+1)); echo "  ok   install-uscha.py SKILLS matches skill dirs; uscha-status frontmatter valid and read-only by contract"; \
else FAIL=$((FAIL+1)); echo "  FAIL installer roster drifted or uscha-status SKILL.md malformed"; fi

echo "== T93 (1.48.1): one derivation -- narrated is LABELED, and an open spec-doubt escalates BOTH views =="
# QA-loop findings: (a) the statusline dressed narrated checkboxes exactly like measured
# acceptance; (b) the mirador derived 'escalated' from ledger["escalations"] alone, so an
# open spec-doubt showed escalated in the statusline and NOT in the mirador badge.
T93="$(mktemp -d)"
( cd "$T93" && mkdir -p .claude reports/junit
  printf -- "# ACCEPTANCE\n\n- [x] AC-01 — ticked by a human, closed by NO test\n" > ACCEPTANCE.md
  printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" }, "repos": [ {"name":"p","path":".","type":"python","label":"DEMO"} ], "integration": {"enabled": false} }\n' > uscha.config.json
  run init --config uscha.config.json --out QA-LEDGER.json >/dev/null 2>&1
  run snapshot --ledger QA-LEDGER.json --repo p >/dev/null 2>&1
  # (a) no measurement recorded -> the checkbox fallback must be MARKED as narrated
  CLAUDE_PROJECT_DIR="$(pwd)" runpy "$KIT/templates/scripts/uscha_progress.py"
  src=$("$PY" -c "import json;print(json.load(open('.claude/uscha-progress.json'))['acceptance_source'])")
  line=$(CLAUDE_PROJECT_DIR="$(pwd)" runpy "$KIT/templates/scripts/uscha_statusline.py" < /dev/null)
  # (b) NARRATED tests (agent-reported, no measured snapshot) must NEVER read as
  # 'converged' on the mirador while the odometer withholds readiness: same ledger,
  # same derivation. This is the view a human reads before deciding a merge.
  for t in code-review judgment-day improve; do
    rstep --ledger QA-LEDGER.json --repo p --tool $t --iteration 1 \
      --tests-passed true --files-changed 0 >/dev/null 2>&1
  done
  narr=$(run dashboard --ledger QA-LEDGER.json --json 2>/dev/null | "$PY" -c "import json,sys;d=json.load(sys.stdin);print(next(l['state'] for l in d['loops'] if l['mod']=='p'))")
  # (c) an open spec-doubt is an escalation: the mirador badge must say so too
  run spec-doubt --ledger QA-LEDGER.json --repo p --kind ambiguous --note "SPEC unclear" >/dev/null 2>&1
  badge=$(run dashboard --ledger QA-LEDGER.json --json 2>/dev/null | "$PY" -c "import json,sys;d=json.load(sys.stdin);print(next(l['state'] for l in d['loops'] if l['mod']=='p'))")
  # and the persisted odometer (what the statusline reads) must agree with it
  run readiness --ledger QA-LEDGER.json --record >/dev/null 2>&1
  odo=$("$PY" -c "import json;print(json.load(open('QA-LEDGER.json'))['measured']['repos']['p']['phase'])")
  echo "$src|$badge|$odo|$narr|$line" > result.txt )
T93_RES="$(cat "$T93/result.txt")"
rm -rf "$T93"
T93_SRC="${T93_RES%%|*}"; T93_R="${T93_RES#*|}"
T93_BADGE="${T93_R%%|*}"; T93_R="${T93_R#*|}"
T93_ODO="${T93_R%%|*}"; T93_R="${T93_R#*|}"
T93_NARR="${T93_R%%|*}"; T93_LINE="${T93_R#*|}"
if [ "$T93_SRC" = "narrated" ] && printf '%s' "$T93_LINE" | grep -q "narrated" \
   && [ "$T93_NARR" != "converged" ] \
   && [ "$T93_BADGE" = "escalated" ] && [ "$T93_ODO" = "escalated" ]; then
  PASS=$((PASS+1)); echo "  ok   checkbox fallback labeled 'narrado' · narrated tests never read 'convergido' · spec-doubt escalates mirador AND odometer"; \
else FAIL=$((FAIL+1)); echo "  FAIL src=$T93_SRC badge=$T93_BADGE odo=$T93_ODO narrated_state=$T93_NARR line=$T93_LINE"; fi

echo "== T94 (1.48.2): the coverage seam is OPT-IN and the engine ingests what it emits =="
# The suite must NOT require coverage.py to run: instrumentation is opt-in via USCHA_COVERAGE.
# And the report it produces must be the shape the engine actually reads (Cobertura at
# reports/coverage.xml) -- emitting a report nothing ingests would be ceremony.
T94="$(mktemp -d)"
# BEHAVIOURAL opt-in check, not a string match: grepping the suite for its own guard would
# match the grep's own line and pass even if the feature were deleted. Instead -- when the
# switch is OFF, an engine call must leave NO coverage data behind.
T94_OPTIN=0
if [ "${USCHA_COVERAGE:-0}" = "1" ]; then
  T94_OPTIN=1   # instrumented on purpose this run; the off-path is not observable here
else
  mkdir -p "$T94/nocov"
  COVERAGE_FILE="$T94/nocov/.coverage" run --help >/dev/null 2>&1
  [ -z "$(find "$T94/nocov" -name '.coverage*' 2>/dev/null)" ] && T94_OPTIN=1
fi
( cd "$T94" && mkdir -p reports
  printf '{ "defaults": {"acceptance_file":"ACCEPTANCE.md"}, "repos": [ {"name":"p","path":".","type":"python"} ], "integration": {"enabled": false} }\n' > uscha.config.json
  printf -- "# ACCEPTANCE\n\n- [ ] AC-01 — x\n" > ACCEPTANCE.md
  # a minimal Cobertura report, exactly the shape coverage.py emits
  printf '<?xml version="1.0" ?>\n<coverage lines-valid="100" lines-covered="84" line-rate="0.84"><packages/></coverage>\n' > reports/coverage.xml
  run init --config uscha.config.json --out L.json >/dev/null 2>&1
  run snapshot --ledger L.json --repo p >/dev/null 2>&1
  "$PY" -c "
import json
s=json.load(open('L.json'))['repos']['p']['snapshots'][-1]['coverage']
print('%s|%s' % (s.get('report_found'), round(s.get('pct') or 0)))" > result.txt )
T94_COV="$(cat "$T94/result.txt")"
rm -rf "$T94"
if [ "$T94_OPTIN" -eq 1 ] && [ "$T94_COV" = "True|84" ]; then
  PASS=$((PASS+1)); echo "  ok   coverage is opt-in (suite runs without coverage.py) and reports/coverage.xml is ingested as MEASURED 84%"; \
else FAIL=$((FAIL+1)); echo "  FAIL optin=$T94_OPTIN ingest=$T94_COV"; fi

echo "== T95 (1.49.0): the mirador tells what the ledger knows -- acceptance panel + agent-only burn-down =="
# (a) dashboard emits per-AC status (measured/narrated/open) replacing the sourceless
# 'specs' panel; (b) loops carry the REAL derived phase + a per-cycle series built from
# AGENT steps only -- a static-gate ingest with below-gate noise must NOT pollute it.
T95="$(mktemp -d)"
( cd "$T95" && mkdir -p reports/junit
  printf -- "# ACCEPTANCE\n\n- [ ] AC-01 — closed by green test\n- [x] AC-02 — ticked, no test\n- [ ] AC-03 — untouched\n" > ACCEPTANCE.md
  printf '<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="acc" tests="1" failures="0" errors="0" skipped="0">\n  <testcase classname="acc" name="AC-01_green"/>\n</testsuite>\n' > reports/junit/TEST.xml
  printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" }, "repos": [ {"name":"p","path":".","type":"python","label":"DEMO"} ], "integration": {"enabled": false} }\n' > uscha.config.json
  run init --config uscha.config.json --out L.json >/dev/null 2>&1
  wrun L.json p >/dev/null 2>&1
  rstep --ledger L.json --repo p --tool code-review --iteration 1 --reported 3 --gated-reported 2 --fixed 1 >/dev/null 2>&1
  rstep --ledger L.json --repo p --tool code-review --iteration 2 --reported 1 --gated-reported 1 --fixed 1 >/dev/null 2>&1
  # a static-gate ingest in cycle 2 with a below-gate LOW: must NOT enter the series
  printf '[{"code":"E702","filename":"a.py","location":{"row":1}}]\n' > ruff.json
  run ingest-gate --ledger L.json --repo p --iteration 2 --ruff ruff.json >/dev/null 2>&1
  run dashboard --ledger L.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
a = d['acceptance']
st = {i['id']: i['status'] for i in a['items']}
l = d['loops'][0]
ok = (a['measured_done'] == 1 and a['total'] == 3
      and st.get('AC-1') == 'measured' and st.get('AC-2') == 'narrated'
      and st.get('AC-3') == 'open'
      and 'specs' not in d
      and l['phase'] == 'qa'
      and l['series'] == [
          {'cycle': 1, 'reported': 3, 'gated': 2, 'fixed': 1, 'deferred': 0},
          {'cycle': 2, 'reported': 1, 'gated': 1, 'fixed': 1, 'deferred': 0}])
print('OK' if ok else 'BAD %s %s %s' % (a['measured_done'], st, l))" > result.txt )
T95_RES="$(cat "$T95/result.txt")"
rm -rf "$T95"
if [ "$T95_RES" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   acceptance items measured/narrated/open · specs gone · loops carry phase + agent-only series"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T95_RES"; fi

echo "== T96 (1.50.0): receipts -- every number cites its evidence (report, file, when) =="
# The drawer machinery shipped in 1.32.0 fed by a hardcoded {}. Now: per-AC receipts cite
# the testcase + report; build cites snapshot reports + coverage path; a phase with no
# recorded facts gets NO key (the template says so honestly, never a silent no-op).
T96="$(mktemp -d)"
( cd "$T96" && mkdir -p reports/junit docs/adr
  printf -- "# ACCEPTANCE\n\n- [ ] AC-01 — closed by green test\n- [x] AC-02 — ticked, no test\n- [ ] AC-03 — mixed: one green AND one red\n" > ACCEPTANCE.md
  printf '<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="acc" tests="3" failures="1" errors="0" skipped="0">\n  <testcase classname="acc" name="AC-01_green_case"/>\n  <testcase classname="acc" name="AC-03_green_but_vetoed"/>\n  <testcase classname="acc" name="AC-03_red_case"><failure message="boom"/></testcase>\n</testsuite>\n' > reports/junit/TEST.xml
  printf '<?xml version="1.0" ?>\n<coverage lines-valid="100" lines-covered="70" line-rate="0.70"><packages/></coverage>\n' > reports/coverage.xml
  printf -- "# ADR-001 First decision\n\nStatus: accepted\n" > docs/adr/ADR-001.md
  printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" }, "repos": [ {"name":"p","path":".","type":"python","label":"DEMO"} ], "integration": {"enabled": false} }\n' > uscha.config.json
  run init --config uscha.config.json --out L.json >/dev/null 2>&1
  wrun L.json p >/dev/null 2>&1
  run dashboard --ledger L.json --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
ev = d['evidence']
it = {i['id']: i for i in d['acceptance']['items']}
cov = None
# the snapshot's coverage dict must now carry the report path it read
snapcov = None
ok = ('spec' in ev and 'build' in ev and 'prod' in ev
      and 'idea' not in ev                                   # no facts -> no key (honest)
      and 'AC-01_green_case' in ev['ac:AC-1']['pre']         # receipt cites the testcase
      and 'reports/junit/TEST.xml' in ev['ac:AC-1']['pre']   # ...and its report
      and 'ticked by hand' in ev['ac:AC-2']['pre']           # narrated says so
      and 'reports/coverage.xml' in ev['build']['pre']       # coverage cites its file
      and it['AC-1']['cases'] and it['AC-1']['cases'][0]['test'] == 'AC-01_green_case'
      # mixed green+red: fail-closed veto, and the receipt shows BOTH cases + names it
      and it['AC-3']['status'] != 'measured'
      and 'red veto' in ev['ac:AC-3']['pre']
      and 'AC-03_green_but_vetoed' in ev['ac:AC-3']['pre']
      and 'AC-03_red_case' in ev['ac:AC-3']['pre']
      and d['adrs'] and d['adrs'][0].get('file', '').endswith('ADR-001.md'))
print('OK' if ok else 'BAD keys=%s ac1=%s' % (sorted(ev.keys()), ev.get('ac:AC-1')))" > result.txt )
T96_RES="$(cat "$T96/result.txt")"
rm -rf "$T96"
if [ "$T96_RES" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   AC receipt cites testcase+report · narrated says so · build cites coverage path · ADR carries file · no-facts phase has no key"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T96_RES"; fi

echo "== T97 (1.50.x): doctor reads a .py-registered INV-GOLDEN hook as OK, no powershell needed =="
# The doctor used to check ONLY for block-approved-writes.ps1 and require powershell/pwsh, so
# a healthy .py install (what `uscha install` actually wires) read as broken on every OS --
# worst on mac/Linux, where it ALSO false-warned about a missing pwsh the .py never uses. On
# the CI Linux/macOS runners (no powershell present) a green here PROVES the .py path needs
# none: the runner IS the negative control.
T97="$(mktemp -d)"
( cd "$T97" && mkdir -p .claude/hooks
  cp "$KIT/hooks/block-approved-writes.py" .claude/hooks/
  printf '{ "hooks": { "PreToolUse": [ { "matcher": "*", "hooks": [ { "type": "command", "command": "python .claude/hooks/block-approved-writes.py" } ] } ] } }\n' > .claude/settings.json
  # isolate expanduser('~') on BOTH platforms: POSIX honors HOME, Windows honors USERPROFILE.
  HOME="$T97" USERPROFILE="$T97" run doctor --json 2>/dev/null | "$PY" -c "
import json, sys
d = json.load(sys.stdin)
hk = [c for c in d['checks'] if 'INV-GOLDEN' in c['title']]
# exactly one hook check, level ok, and it names the .py variant (not the .ps1)
ok = (len(hk) == 1 and hk[0]['level'] == 'ok'
      and 'block-approved-writes.py' in hk[0].get('detail', ''))
print('OK' if ok else 'BAD ' + json.dumps(hk))" > result.txt )
T97_RES="$(cat "$T97/result.txt")"
rm -rf "$T97"
if [ "$T97_RES" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   .py hook registered -> INV-GOLDEN reads OK without powershell (portable doctor)"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T97_RES"; fi

echo "== T98 (1.50.2): the INV-GOLDEN hook is clean bytes AND runs DIRECTLY (BOM/CRLF regression) =="
# A UTF-8 BOM before the shebang makes the kernel hand the file to /bin/sh, which syntax-errors
# and exits 2 -- the exact PreToolUse BLOCK code -- so a corrupt hook LOOKS strict while it
# blocks EVERY tool call. Testing the hook only THROUGH an interpreter (as every other check
# does) masks it; only DIRECT execution reveals it. Field-measured on Linux, missed by the
# static audit.
HOOK="$KIT/hooks/block-approved-writes.py"
# 1) byte hygiene, on every OS: no BOM, no CRLF (the root cause). Pure bash -- passing an
#    MSYS path (/c/...) to Windows Python does not resolve; od/grep handle it natively.
T98_BOM="$(head -c3 "$HOOK" | od -An -tx1 | tr -d ' \n')"
# grep -c prints its count even on zero (and exits 1 then) -- capture the count, don't chain
# `|| echo 0` (that would emit a second line and break the integer test). Empty -> 0.
T98_CR="$(grep -c "$(printf '\r')" "$HOOK" 2>/dev/null)"; : "${T98_CR:=0}"
if [ "$T98_BOM" != "efbbbf" ] && [ "$T98_CR" -eq 0 ]; then T98_BYTES=ok; else T98_BYTES="bom=$T98_BOM cr=$T98_CR"; fi
# 2) behavioral proof via DIRECT execution (POSIX only: Windows git-bash does not honor a
#    script shebang for direct exec, and there the hook runs through a python command anyway)
T98_EXEC="skipped"
case "$(uname -s 2>/dev/null)" in
  MINGW*|MSYS*|CYGWIN*) : ;;   # Windows shell -> shebang direct-exec not meaningful
  *)
    chmod +x "$HOOK" 2>/dev/null
    printf '{"tool_name":"Write","tool_input":{"file_path":"src/app.py"}}' | "$HOOK" >/dev/null 2>&1; ALLOW=$?
    printf '{"tool_name":"Write","tool_input":{"file_path":"tests/x.approved"}}' | "$HOOK" >/dev/null 2>&1; BLOCK=$?
    [ "$ALLOW" -eq 0 ] && [ "$BLOCK" -eq 2 ] && T98_EXEC="ok" || T98_EXEC="allow=$ALLOW block=$BLOCK"
    ;;
esac
if [ "$T98_BYTES" = "ok" ] && { [ "$T98_EXEC" = "ok" ] || [ "$T98_EXEC" = "skipped" ]; }; then
  PASS=$((PASS+1)); echo "  ok   hook is BOM/CRLF-free; direct exec allow=0 block=2 (POSIX) [$T98_EXEC]"; \
else FAIL=$((FAIL+1)); echo "  FAIL bytes=$T98_BYTES exec=$T98_EXEC"; fi

echo "== T99 (1.50.2): reinstall self-heals a stale hook entry (N-1: prune by suffix, keep foreign) =="
# The hook command carries an ABSOLUTE sys.executable; an interpreter move would leave a dead
# PreToolUse entry that fails on every tool call. prepared_settings must prune ANY prior uscha
# hook (matched by the script basename, not the exact command) before adding the current one,
# and must NOT touch a user's own foreign hook. Field-found by simulation (N-1 / AC-P7).
T99=$("$PY" - "$KIT/install-uscha.py" < "$KIT/tests/blocks/t99_1.py"
)
if [ "$T99" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   stale entry pruned, current kept once, foreign preserved, idempotent"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T99"; fi

echo "== T100 (1.50.2): the plugin hook is portable -- hooks.json invokes the .py, no PowerShell =="
# The plugin-marketplace flow reads the static hooks.json; a powershell-only command left
# INV-GOLDEN-01 dead on macOS/Linux. It now invokes the portable .py directly (runs via its
# shebang+exec bit on POSIX, the .py association on Windows -- enabled by P0-4). The .ps1 is gone.
T100=$("$PY" - "$KIT" < "$KIT/tests/blocks/t100_1.py"
)
if [ "$T100" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   hooks.json invokes the portable .py; the PowerShell .ps1 is removed"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T100"; fi

echo "== T101 (1.51.0): the pi target installs skills to ~/.agents/skills, doctor measures it =="
# pi (Earendil) is a third install target: the 10 skills land flat under ~/.agents/skills (which
# codex reads too since ADR-088), with a marker so doctor can measure
# presence/version. `--target all` covers all three; `both` stays the legacy codex+claude alias.
T101H="$(mktemp -d)"
python "$KIT/install-uscha.py" install --target pi --home "$T101H" >/dev/null 2>&1
T101=$("$PY" - "$KIT" "$T101H" < "$KIT/tests/blocks/t101_1.py"
)
rm -rf "$T101H"
if [ "$T101" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   pi: 10 skills + marker; doctor healthy/unhealthy; golden_guard pi=advisory claude=enforced; all vs both"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T101"; fi

echo "== T102 (1.51.x): no case-only filename collisions (macOS/Windows case-insensitive vs Linux) =="
# The ONE difference between the Linux and macOS CI cells: Linux is case-sensitive, macOS
# (and Windows) are not. Two tracked files whose paths differ ONLY by case both exist on
# Linux but clobber each other on a macOS/Windows checkout -- a green Linux repo that breaks
# elsewhere. Lowercasing every repo path and looking for duplicates catches it on all three.
T102_DUPS="$(find "$ROOT" -type f \
  -not -path '*/.git/*' -not -path '*/.npm-cache/*' -not -path '*/node_modules/*' \
  -not -path '*/__pycache__/*' -not -path '*/.coverage-data/*' \
  | tr 'A-Z' 'a-z' | sort | uniq -d | head -5)"
if [ -z "$T102_DUPS" ]; then
  PASS=$((PASS+1)); echo "  ok   zero case-only path collisions across the tree (safe on case-insensitive filesystems)"; \
else FAIL=$((FAIL+1)); echo "  FAIL case-only collisions: $T102_DUPS"; fi

echo "== T113 (1.57.0): fastpath-eval -- measured ALLOW/DENY, escalation, fail-closed (ADR-003) =="
# Each sub-case maps 1:1 to an AC-FP criterion in ACCEPTANCE.md. Results land in a sidecar the
# acceptance block reads, so every criterion closes on its OWN named testcase instead of one
# opaque aggregate. The golden (AC-FP-08) compares the CURRENT engine against the anchor
# captured BEFORE this feature existed; without a human-approved anchor it reports null ->
# emitted as skipped, never as a silent pass.
# A stale green sidecar must never survive a crashed block: every one of them is removed
# before the first measuring block runs. The glob replaces 28 hand-listed paths (1.95.0)
# -- `$KIT/reports/` is build output, gitignored, and holds nothing but these sidecars, so
# a family added tomorrow is covered without anyone remembering to add a line here.
rm -f "$KIT/reports/junit/".*-cases.json
# ...and any merge lock an interrupted USCHA_JOBS run left behind (ADR-053): a stale lock would
# make the next merging block wait out its timeout and go red on the lock, not on what it measures.
rm -rf "$KIT/reports/junit/".*-cases.json.lock
T113=$("$PY" - "$KIT" "$ROOT" < "$KIT/tests/blocks/t113_1.py"
)
case "$T113" in
  OK*) PASS=$((PASS+1)); echo "  ok   fastpath-eval: $T113";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T113";;
esac

echo "== T114 (1.58.0): spec-drift -- advisory drift from commit dates, never a gate (ADR-005) =="
# Each sub-case maps 1:1 to an AC-SD criterion. Fixture commit dates are pinned via
# GIT_AUTHOR_DATE/GIT_COMMITTER_DATE so the lag math is deterministic on every runner.
T114=$("$PY" - "$KIT" < "$KIT/tests/blocks/t114_1.py"
)
case "$T114" in
  OK*) PASS=$((PASS+1)); echo "  ok   spec-drift: $T114";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T114";;
esac

echo "== T115 (1.59.0): mirador template draws the modes card (fast-path + spec-drift) =="
# Structural regression guard: the card, its renderer, the init call, the conditional
# hidden state and the advisory label must all survive template edits. Behavior was
# verified in a real browser at authoring time; CI has no DOM, so structure is the
# honest cheap proxy (a missing piece here IS a dropped panel).
T115=$("$PY" - "$KIT/.claude/skills/uscha-mirador/mirador.template.html" < "$KIT/tests/blocks/t115_1.py"
)
case "$T115" in
  OK*) PASS=$((PASS+1)); echo "  ok   mirador modes card: $T115";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T115";;
esac

echo "== T116 (repo infra): the publish workflow stays tokenless, pinned and gated =="
# This is the most dangerous file in the repo: it can push bytes to everyone who installs
# the package. Trusted publishing removes the token, but nothing stops a later edit from
# adding one back, unpinning an action, or moving the publish step ABOVE the test step.
# Structure is checkable, so it gets checked.
T116=$("$PY" - "$ROOT/.github/workflows/publish.yml" < "$KIT/tests/blocks/t116_1.py"
)
case "$T116" in
  OK*) PASS=$((PASS+1)); echo "  ok   publish workflow: $T116";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T116";;
esac

echo "== T117 (1.60.0): golden-coverage -- measured mapping + the opt-in veto (ADR-006) =="
# Consumption (the veto signal) needs only a manifest, so most criteria run everywhere with a
# hand-written one -- which is also the strict loader's real input. PRODUCTION needs a real
# coverage.py; without it AC-GM-08 reports null and is emitted as skipped, never as a pass.
T117=$("$PY" - "$KIT" < "$KIT/tests/blocks/t117_1.py"
)
case "$T117" in
  OK*) PASS=$((PASS+1)); echo "  ok   golden-coverage: $T117";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T117";;
esac

echo "== T118 (1.61.0): evidence origin -- the commit and tree state it was measured at (ADR-007) =="
# Provenance only: these criteria assert what is RECORDED, plus that the readiness score does
# not move. The case that matters most is AC-EP-03: without git, dirty must be null and never
# false, because a tree state nobody could measure must not read as clean.
T118=$("$PY" - "$KIT" < "$KIT/tests/blocks/t118_1.py"
)
case "$T118" in
  OK*) PASS=$((PASS+1)); echo "  ok   evidence origin: $T118";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T118";;
esac

echo "== T119 (1.63.0): cleanroom -- verify the COMMIT, not the tree (ADR-008) =="
# The gate assertion is ATTRIBUTABLE by construction: the same ledger is asked for pr-ready
# twice, once with the clean-room off and once declared. If it only ever returned 1 we would
# be measuring "something blocks", not "THIS blocks".
T119=$("$PY" - "$KIT" < "$KIT/tests/blocks/t119_1.py"
)
case "$T119" in
  OK*) PASS=$((PASS+1)); echo "  ok   cleanroom: $T119";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T119";;
esac

echo "== T120 (1.64.0): curation -- candidates in quarantine, verdicts in the ledger (ADR-009/010) =="
# The promotion-gate assertion is ATTRIBUTABLE by construction (the AC-CR-06 lesson): the
# same ledger reaches pr-ready with no discovery/, is blocked by one unjudged candidate,
# and opens again the moment the verdict lands.
T120=$("$PY" - "$KIT" < "$KIT/tests/blocks/t120_1.py"
)
case "$T120" in
  OK*) PASS=$((PASS+1)); echo "  ok   curation: $T120";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T120";;
esac

echo "== T121 (1.65.0): oracle -- declared divergences + roundtrip by spec-id (slice 2) =="
T121=$("$PY" - "$KIT" < "$KIT/tests/blocks/t121_1.py"
)
case "$T121" in
  OK*) PASS=$((PASS+1)); echo "  ok   oracle: $T121";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T121";;
esac

echo "== T122 (1.68.0): facts -- published claims become compiled artifacts (T0, ADR-012) =="
T122=$("$PY" - "$KIT" < "$KIT/tests/blocks/t122_1.py"
)
case "$T122" in
  OK*) PASS=$((PASS+1)); echo "  ok   facts: $T122";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T122";;
esac

echo "== T123 (1.69.0): CANDIDATE-DELTA -- typed observations, verdicts as ledger objects (ADR-013) =="
# The promotion refusal is ATTRIBUTABLE: pr-ready green before the delta exists, blocked by
# one uncurated OBS, and the same ledger promotes clean once every verdict lands.
T123=$("$PY" - "$KIT" < "$KIT/tests/blocks/t123_1.py"
)
case "$T123" in
  OK*) PASS=$((PASS+1)); echo "  ok   candidate-delta: $T123";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T123";;
esac

echo "== T124 (1.69.0): fidelity -- a vector of measured dimensions; advisory can NEVER gate (ADR-014) =="
T124=$("$PY" - "$KIT" < "$KIT/tests/blocks/t124_1.py"
)
case "$T124" in
  OK*) PASS=$((PASS+1)); echo "  ok   fidelity: $T124";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T124";;
esac

echo "== T125 (1.72.0): IR -- the canonical package extracts into a typed graph (M2, ADR-015) =="
T125=$("$PY" - "$KIT" < "$KIT/tests/blocks/t125_1.py"
)
case "$T125" in
  OK*) PASS=$((PASS+1)); echo "  ok   ir: $T125";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T125";;
esac

echo "== T126 (1.73.0): compiler contract -- the LLM is a validated backend; only facts gate (M3, ADR-016) =="
T126=$("$PY" - "$KIT" < "$KIT/tests/blocks/t126_1.py"
)
case "$T126" in
  OK*) PASS=$((PASS+1)); echo "  ok   compile: $T126";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T126";;
esac

echo "== T127 (1.74.0): bootstrap -- a bounded subsystem's identity is its canonical package + a withheld oracle (M4, ADR-017) =="
T127=$("$PY" - "$KIT" < "$KIT/tests/blocks/t127_1.py"
)
case "$T127" in
  OK*) PASS=$((PASS+1)); echo "  ok   bootstrap: $T127";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T127";;
esac

# ---------------------------------------------------------------------------- #
# diamond-bench cache (1.95.0): three full-fixture passes, run ONCE.
# ---------------------------------------------------------------------------- #
# T128/T132/T133/T134/T135/T136 each used to launch their own full pass over the pristine
# fixture -- seven plain, two --fidelity, three bench-r2 -- to assert against the SAME numbers.
# Each pass is ~50-60 s and ~648 child processes here, and the fixture is READ-ONLY while the
# engine is deterministic over it (ADR-027 pins the r2 classes, ADR-030 the round-trip). Twelve
# runs of one measurement is not twelve measurements. They are produced here and read back by
# `_harness.bench_cached`; the plain pass emits --out and --json together, so ONE run yields both
# the JSON and DIAMOND-BENCH.md. A bench over a MUTATED or temporary copy of the fixture is a
# different measurement and still runs in its own block; T128 keeps its scoped `guard`-only
# --fidelity re-run as the determinism probe.
# 2.8.0 (ADR-053): the three passes are functions defined after the sandbox init. Serial, they
# run HERE, in this order, exactly as before. In parallel mode they were launched as three
# background units right after that init, overlapping the serial prefix; this barrier waits
# for them before the first consumer reads the cache.
if [ "$PJ_JOBS" -gt 1 ]; then
  pj_collect
else
  bench_cache_setup
  bench_cache_plain
  bench_cache_fidelity
  bench_cache_r2
fi

pj_t128() {
echo "== T128 (1.75.0): the Diamond Bench -- regeneration fidelity across archetypes; PASS/PARTIAL/FAIL/PENDING (M5, ADR-018) =="
T128=$("$PY" - "$KIT" < "$KIT/tests/blocks/t128_1.py"
)
case "$T128" in
  OK*) PASS=$((PASS+1)); echo "  ok   bench: $T128";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T128";;
esac
}
pj_unit T128 pj_t128

pj_t129() {
echo "== T129 (1.76.0): the controlled-language arm -- free prose vs EARS+STE, same withheld oracle (ADR-019) =="
T129=$("$PY" - "$KIT" < "$KIT/tests/blocks/t129_1.py"
)
case "$T129" in
  OK*) PASS=$((PASS+1)); echo "  ok   lang: $T129";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T129";;
esac
}
pj_unit T129 pj_t129

pj_t130() {
echo "== T130 (1.80.0): bench-curate -- ONE human verdict per observation, measured closure, fail-closed store (ADR-023) =="
T130=$("$PY" - "$KIT" < "$KIT/tests/blocks/t130_1.py"
)
case "$T130" in
  OK*) PASS=$((PASS+1)); echo "  ok   bench-curate: $T130";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T130";;
esac
}
pj_unit T130 pj_t130

pj_t131() {
echo "== T131 (1.81.0): controlled-language v0.3 -- replication across archetypes; the aggregate is 1 of 4 (ADR-024) =="
T131=$("$PY" - "$KIT" "$ROOT" < "$KIT/tests/blocks/t131_1.py"
)
case "$T131" in
  OK*) PASS=$((PASS+1)); echo "  ok   lang-v03: $T131";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T131";;
esac
}
pj_unit T131 pj_t131

pj_t132() {
echo "== T132 (1.83.0): the slack hypothesis, tested -- scheduler enters the bench + controlled-language, IMPROVED is a named verdict (ADR-025, ADR-026) =="
T132=$("$PY" - "$KIT" "$ROOT" < "$KIT/tests/blocks/t132_1.py"
)
case "$T132" in
  OK*) PASS=$((PASS+1)); echo "  ok   slack-hypothesis: $T132";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T132";;
esac
}
pj_unit T132 pj_t132

pj_t133() {
echo "== T133 (1.84.0): the noise floor -- intra-model variance under the bench, bench-r2 (ADR-027) =="
T133=$("$PY" - "$KIT" "$ROOT" < "$KIT/tests/blocks/t133_1.py"
)
case "$T133" in
  OK*) PASS=$((PASS+1)); echo "  ok   noise-floor: $T133";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T133";;
esac
}
pj_unit T133 pj_t133

pj_t134() {
echo "== T134 (1.85.0): the method leaves Python -- a JS archetype under the withheld oracle (ADR-028) =="
T134=$("$PY" - "$KIT" "$ROOT" < "$KIT/tests/blocks/t134_1.py"
)
case "$T134" in
  OK*) PASS=$((PASS+1)); echo "  ok   non-python-archetype: $T134";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T134";;
esac
}
pj_unit T134 pj_t134

pj_t135() {
echo "== T135 (1.85.0): the bench leaves the single file -- a multi-unit archetype with real IR edges (ADR-029) =="
T135=$("$PY" - "$KIT" "$ROOT" < "$KIT/tests/blocks/t135_1.py"
)
case "$T135" in
  OK*) PASS=$((PASS+1)); echo "  ok   multi-unit-archetype: $T135";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T135";;
esac
}
pj_unit T135 pj_t135

pj_t136() {
echo "== T136 (1.85.0): the round trip gets its honest number -- reverse organs anchor facts, never a spec (ADR-030) =="
T136=$("$PY" - "$KIT" "$ROOT" < "$KIT/tests/blocks/t136_1.py"
)
case "$T136" in
  OK*) PASS=$((PASS+1)); echo "  ok   round-trip-recoverability: $T136";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T136";;
esac
}
pj_unit T136 pj_t136

pj_t137() {
echo "== T137 (uscha top M1): the engine computes the WHOLE projection, and a field with no source is null (ADR-032) =="
# The contract is the gate. Every KPI the terminal board shows is asserted HERE, over the
# engine JSON alone -- so a renderer cannot be the place a number is invented, and the
# deferred fields (ETA, ages, drift, trace) are proven ABSENT rather than assumed absent.
T137=$(pyin "$KIT" < "$KIT/tests/blocks/t137_1.py"
)
case "$T137" in
  OK*) PASS=$((PASS+1)); echo "  ok   uscha-top contract (AC-T-01,02,03,04,05,06,09,10,11,24): $T137";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T137";;
esac
}
pj_unit T137 pj_t137

pj_t138() {
echo "== T138 (uscha top M1): render() is pure and its oracle is golden frames (ADR-034) =="
# A renderer nobody snapshots is a renderer free to round 96 up to 100. These frames are the
# discriminator: byte-identical or red, with the negative-honesty frame carrying the whole
# invariant on its own line.
T138=$(pyin "$KIT" < "$KIT/tests/blocks/t138_1.py"
)
case "$T138" in
  OK*) PASS=$((PASS+1)); echo "  ok   uscha-top golden frames (AC-T-07,08,12,18,19,20,21,22,23): $T138";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T138";;
esac

# 1.86.1 re-judge: _load names the file KIND and the flag that points at it -- a hardcoded
# "ledger ... --ledger" misled init --config (the first command of a fresh clone) and rebuild
# --baseline. Pinned: config / ledger / baseline each get their own message, no traceback.
"$PY" -c "
import subprocess, sys, tempfile, os
ql = sys.argv[1]; d = tempfile.mkdtemp()
def run(*a):
    r = subprocess.run([sys.executable, ql] + list(a), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
    return r.returncode, r.stdout + r.stderr
ok = True
rc, out = run('init', '--config', 'NOPE.json'); ok &= rc != 0 and 'config ' in out and '--config' in out and 'Traceback' not in out
rc, out = run('top', '--json', '--ledger', 'NOPE.json'); ok &= rc != 0 and 'ledger ' in out and '--ledger' in out and 'Traceback' not in out
rc, out = run('rebuild', '--mode', 'compare', '--baseline', 'NOPE.json'); ok &= rc != 0 and 'baseline ' in out and '--baseline' in out and 'Traceback' not in out
sys.exit(0 if ok else 1)" "$QL"   && { PASS=$((PASS+1)); echo "  ok   _load names the missing file kind and its flag (config/ledger/baseline), never a traceback"; }   || { FAIL=$((FAIL+1)); echo "  FAIL _load missing-file message is wrong for config/ledger/baseline"; }
}
pj_unit T138 pj_t138

pj_t0() {
echo "== T0 live: every published claim must match the derived facts (FACTUAL DRIFT = red) =="
# The REAL check over the REAL claim surfaces -- the founding fixture (site said 1.65.0/32
# while the repo was 1.67.0/35) went red on this exact command before being fixed.
# Historical changelogs are archives, deliberately out of scope (ADR-012).
# Scope = EVERY authored page + its footer + the two plugin manifests + the deployed copies, and
# since 1.97.0 the list is READ from tools/facts-gated-files.txt rather than typed here. It used
# to be typed in two places with different contents, which is how the paper's canonical .tex and
# the site/docs copies ended up on opposite sides of the gate. Pages outside that file are pages
# the gate cannot see -- adding one there adds it to the deploy and the release at the same time.
T0_FILES=""
while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in ''|'#'*) continue;; esac
  T0_FILES="$T0_FILES $ROOT/$line"
done < "$ROOT/tools/facts-gated-files.txt"
if [ -z "$T0_FILES" ]; then
  FAIL=$((FAIL+1)); echo "  FAIL tools/facts-gated-files.txt is empty or missing -- the claim set is UNMEASURED"
else
  chk "site+README+manifests+docs claims match SYSTEM-FACTS" 0 \
    "$PY" "$QL" facts --check $T0_FILES --out "$ROOT/SYSTEM-FACTS.json"
fi
}
pj_unit T0 pj_t0

pj_t139() {
echo "== T139 (facts table drift): a doc's parser-surface table missing a subcommand row fails facts --check by name =="
# The table is a claim too, not just the numeric count beside it (the founding T0-live gate
# only ever compared numbers) -- the `top` row was once missing here while the count stayed
# correct. A doctored copy with one row removed must fail BY NAME; the real doc must still pass.
T139=$("$PY" - "$KIT" "$ROOT" < "$KIT/tests/blocks/t139_1.py"
)
if [ "$T139" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   a doc missing the top table row fails facts --check by name, the real doc passes"
else
  FAIL=$((FAIL+1)); echo "  FAIL $T139"
fi
}
pj_unit T139 pj_t139

pj_t140() {
echo "== T140 (ADR-036): family-prefixed AC ids enter the measured pipeline; the bare form is unchanged =="
# The instrument could not see 166 of this repo's own 172 criteria: _AC_ID/_AC_TAG matched only
# the bare AC-<n>. Widening them re-counts every family kit-wide, so the BARE form is pinned
# byte-identical against the previous engine (AC-FA-03) before any new form is claimed.
T140=$("$PY" - "$KIT" "$ROOT" < "$KIT/tests/blocks/t140_1.py"
)
case "$T140" in
  OK*) PASS=$((PASS+1)); echo "  ok   family AC ids measured, bare form byte-identical (AC-FA-01..05): $T140";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T140";;
esac
}
pj_unit T140 pj_t140

pj_t141() {
echo "== T141 (uscha top M3): VERDICTS mode -- the ONE write, made by the engine's own curate (ADR-033) =="
# The single writable action of the whole application. What is measured here is that the TUI
# ADDS NOTHING to it: one keypress spawns exactly one curate process, the record that lands in
# the ledger is the one a manual call would have written, and DONE does not move because a
# verdict is a judgement and not a measurement (INV-TOP-03). Every write in this block happens
# on a TEMP COPY of the fixture -- the committed one stays read-only like the rest of the suite.
T141=$(pyin "$KIT" < "$KIT/tests/blocks/t141_1.py"
)
case "$T141" in
  OK*) PASS=$((PASS+1)); echo "  ok   uscha-top verdicts, the single write (AC-T-13,14,15,16,17): $T141";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T141";;
esac
}
pj_unit T141 pj_t141

pj_t142() {
echo "== T142 (1.90.0): telemetry-extract -- upsert by session, best-effort parsing, nothing appended without usage =="
# The mirador's vendor adapter ships in the kit and NOTHING measured it: the D-03 seam reported
# it at 0%, "present but never invoked", which is an honest number about an unexercised file
# rather than a passing one. Its contract has three claims worth pinning, and every one of them
# is a way the mirador's cost strip could lie: the upsert (a watch loop re-running the same
# session must REPLACE its line, never inflate the totals), the best-effort parse (a truncated
# or schema-drifted transcript degrades, never crashes), and the refusal to append a line for a
# transcript that carries no usage at all. Driven through runpy() so the seam sees it.
T142D="$SB/telemetry"
mkdir -p "$T142D"
TEL="$KIT/.claude/skills/uscha-mirador/telemetry-extract.py"
# one transcript: two models, cache tokens on both counters, a malformed line, a record with no
# usage, a zero-token usage record, and timestamps that bracket a known wall time
"$PY" - "$T142D" < "$KIT/tests/blocks/t142_1.py"
T142_SIDE="$T142D/.uscha/telemetry.jsonl"
runpy "$TEL" "$T142D/session.jsonl" --sidecar "$T142_SIDE" --note "first pass" >/dev/null 2>&1
T142_RC1=$?
# the SAME session again: the upsert claim. An appending adapter doubles the totals here.
runpy "$TEL" "$T142D/session.jsonl" --sidecar "$T142_SIDE" >/dev/null 2>&1
T142_RC2=$?
# a second, named session lands beside it instead of replacing it
runpy "$TEL" "$T142D/session.jsonl" --sidecar "$T142_SIDE" --session other >/dev/null 2>&1
# no usage: a message on stderr, exit 0, and NOT one more line in the sidecar
T142_EMPTY=$(runpy "$TEL" "$T142D/empty.jsonl" --sidecar "$T142_SIDE" 2>&1 >/dev/null)
T142_RC3=$?
T142=$("$PY" - "$T142D" "$T142_RC1" "$T142_RC2" "$T142_RC3" "$T142_EMPTY" < "$KIT/tests/blocks/t142_2.py"
)
case "$T142" in
  OK*) PASS=$((PASS+1)); echo "  ok   telemetry-extract: $T142";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T142";;
esac

echo "== T143 (1.90.0): the vendor strip end to end -- the sidecar the extractor wrote is what the mirador aggregates =="
# The other half of the same untested surface. T79/T80 render the mirador with no sidecar at
# all, so `aggregate_telemetry` -- the merge that produces the cost strip -- was never run, and
# neither were the three friendly failures of the renderer. Both matter for the same reason:
# the strip is VENDOR-reported, so a silent merge bug shows up as a plausible number nobody can
# trace, and a renderer that dies with a traceback on a bad engine path reads as a kit bug.
MIR="$KIT/.claude/skills/uscha-mirador/mirador-render.py"
printf '{ "defaults": { "acceptance_file": "ACCEPTANCE.md" }, "repos": [ {"name":"solo","path":"repo-c","type":"python"} ], "integration": {"enabled": false} }\n' > tel-cfg.json
run init --config tel-cfg.json --out L-tel.json >/dev/null 2>&1
# a stub engine that SUCCEEDS and answers with something that is not JSON: the failure mode
# a broken engine path cannot reach, and the only way to drive the invalid-JSON branch
printf 'print("dashboard says hello, not json")\n' > "$T142D/bad-engine.py"
runpy "$MIR" --engine "$QL" --ledger L-tel.json \
  --template "$KIT/.claude/skills/uscha-mirador/mirador.template.html" \
  --out "$T142D/mir.html" --sidecar "$T142_SIDE" --no-open --refresh 0 > "$T142D/mir.out" 2>&1
T143_RC=$?
# an EMPTY sidecar is "off", not zero: a file with nothing in it must not invent a cost strip
: > "$T142D/empty-sidecar.jsonl"
T143_OFF=$(runpy "$MIR" --engine "$QL" --ledger L-tel.json \
  --template "$KIT/.claude/skills/uscha-mirador/mirador.template.html" \
  --out "$T142D/mir-off.html" --sidecar "$T142D/empty-sidecar.jsonl" --no-open --refresh 0 2>&1)
# the three friendly failures: no engine, an engine that answers with garbage, no template
T143_E1=$(runpy "$MIR" --engine "$T142D/does-not-exist.py" --ledger L-tel.json \
  --template "$KIT/.claude/skills/uscha-mirador/mirador.template.html" \
  --out "$T142D/x1.html" --no-open 2>&1); T143_R1=$?
T143_E2=$(runpy "$MIR" --engine "$T142D/bad-engine.py" --ledger L-tel.json \
  --template "$KIT/.claude/skills/uscha-mirador/mirador.template.html" \
  --out "$T142D/x2.html" --no-open 2>&1); T143_R2=$?
T143_E3=$(runpy "$MIR" --engine "$QL" --ledger L-tel.json \
  --template "$T142D/no-such-template.html" \
  --out "$T142D/x3.html" --no-open 2>&1); T143_R3=$?
T143=$("$PY" - "$T142D" "$T143_RC" "$T143_OFF" "$T143_E1" "$T143_R1" "$T143_E2" "$T143_R2" \
       "$T143_E3" "$T143_R3" < "$KIT/tests/blocks/t143_1.py"
)
case "$T143" in
  OK*) PASS=$((PASS+1)); echo "  ok   mirador telemetry aggregate + friendly failures: $T143";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T143";;
esac
}
pj_unit T142 pj_t142

pj_t144() {
echo "== T144 (1.90.0): uscha top's READ boundary and its refusals -- every path that says no =="
# The golden frames pin what the board DRAWS. This pins what it does when there is nothing to
# draw from, which is the half a snapshot cannot reach: where the engine is found, what a
# missing ledger says, what a ledger caught mid-write does, and every refusal the write path
# returns instead of recording. Each one is a sentence a user reads on a bad day, so each one
# is asserted by its text and not merely by its falsiness.
T144=$(pyin "$KIT" < "$KIT/tests/blocks/t144_1.py"
)
case "$T144" in
  OK*) PASS=$((PASS+1)); echo "  ok   uscha top read boundary + refusals: $T144";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T144";;
esac
}
pj_unit T144 pj_t144

pj_t145() {
echo "== T145 (uscha top M4): the drift pane reads, and 'o' triggers what the human supplied (ADR-037) =="
# Phase 2. Two keys, opposite natures: 'd' is a projection of a record the ledger already
# holds (it runs nothing and can therefore lie only by omission -- which is why the empty case
# is measured), and 'o' is the one key that can move DONE, by running the HUMAN's command and
# letting the engine's own snapshot ingest whatever it produced. What is asserted here is that
# the TUI adds nothing to either: no derivation on the read side, no write of its own on the
# rerun side, one spawn per boundary per keypress, none inside a loop.
T145=$("$PY" - "$KIT" < "$KIT/tests/blocks/t145_1.py"
)
case "$T145" in
  OK*) PASS=$((PASS+1)); echo "  ok   uscha-top phase 2, diff + rerun (AC-T-25,26,27,28,29): $T145";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T145";;
esac
}
pj_unit T145 pj_t145

pj_t146() {
echo "== T146 (1.92.0): TERMINADO is sealed to the exact code state -- INV-T1 in the engine (ADR-038) =="
# The three holes INV-T1 names, over a REAL temp git repo driven by the engine itself (init ->
# report -> snapshot), never by a hand-written ledger: evidence from an old run, code touched
# after the measurement, and the one the kit could not see until now -- a report swapped or
# edited after ingest, which keeps its path and can keep its date. The seal is DERIVED at read
# time, so what is asserted is that `check-terminado` and `top --json` say the same thing, that
# every refusal names a reason, and that an UNMEASURED answer (no git, or a snapshot older than
# the content hash) never reads as a pass.
T146=$(pyin "$KIT" < "$KIT/tests/blocks/t146_1.py"
)
case "$T146" in
  OK*) PASS=$((PASS+1)); echo "  ok   sealed TERMINADO, INV-T1 (AC-CT-01..11): $T146";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T146";;
esac
}
pj_unit T146 pj_t146

pj_t147() {
echo "== T147 (1.93.0): freshness by CONTENT and COMMIT, and a seal that tolerates non-source commits (ADR-039) =="
# Rule (a) reads the clock, and the clock lies whenever a clone, a `git worktree add`, a merge or
# a CI checkout re-dates every file without changing a byte -- the day INV-T1 shipped, the release
# machine read 0/195 for exactly that reason. Rule (b) asks git and the recorded hash instead.
# Driven over a REAL temp git repo through the engine (init -> report -> snapshot), never a
# hand-written ledger, and the no-git half is pinned BYTE-IDENTICAL against the 1.92.0 engine so
# "either rule suffices" cannot quietly become "the new rule replaced the old one".
T147=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t147_1.py"
)
case "$T147" in
  OK*) PASS=$((PASS+1)); echo "  ok   freshness by content + commit, tolerant seal (AC-FR-01..11): $T147";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T147";;
esac
}
pj_unit T147 pj_t147

pj_t148() {
echo "== T148 (1.94.0): the stack has an EXPIRY DATE -- the lifecycle dimension of spec-check (ADR-040) =="
# A field run fixed the stack as a MAJOR line and found out ten days before go-live that the MINOR
# line it chose had left OSS support months earlier. The ADR now carries a machine-readable
# lifecycle: block and the SPEC a go_live:, and the engine compares the two dates. ADVISORY by
# construction (the spec-drift contract, ADR-005): what it must NEVER do is move a score or an exit
# code, so LC-05 byte-compares the readiness line with and without an expiring component.
T148=$(pyin "$KIT" < "$KIT/tests/blocks/t148_1.py"
)
case "$T148" in
  OK*) PASS=$((PASS+1)); echo "  ok   stack lifecycle vs go-live (AC-LC-01..08): $T148";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T148";;
esac
}
pj_unit T148 pj_t148

pj_t149() {
echo "== T149 (1.94.1): the audit fixes -- two false greens in the suite, three invented facts in the engine =="
# An audit of the suite and the engine found five ways a red thing could read green. Two live in
# the HARNESS (a chk whose counter died in a subshell; a T-block that ran after the exit status
# was already frozen) and cannot be self-tested by running them -- they are pinned STATICALLY, by
# scanning the suite's own source. Three live in the ENGINE and are pinned by behaviour: a corrupt
# coverage report summed as zero, an explicit linter path nobody could find ingested as silence,
# and the synthetic `integration` scope crashing two commands that never learned about _scope_path.
T149=$(pyin "$KIT" < "$KIT/tests/blocks/t149_1.py"
)
case "$T149" in
  OK*) PASS=$((PASS+1)); echo "  ok   audit fixes (AC-AU-01..06): $T149";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T149";;
esac
}
pj_unit T149 pj_t149

pj_t150() {
echo "== T150 (ADR-041): the dogfooding criterion is decided by git ancestry, not by a clock =="
# AC-DF-01 asks whether the ledger was recorded AFTER the engine changed. Until 1.96.0 it asked a
# WALL CLOCK, and the price of the unit mismatch was a throwaway `readiness --record` before every
# suite run -- a record on a tree whose tests had not been re-run, whose only job was to be newer
# than a commit. The question is about ORDER; git records order. This block drives the four
# outcomes over REAL temp git repos through the SAME `dogfood_verdict` the acceptance emitter
# calls -- a criterion whose test re-implements the criterion tests nothing.
T150=$(pyin "$KIT" < "$KIT/tests/blocks/t150_1.py"
)
case "$T150" in
  OK*) PASS=$((PASS+1)); echo "  ok   dogfood ancestry (AC-DF-02..04): $T150";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T150";;
esac
}
pj_unit T150 pj_t150

pj_t151() {
echo "== T151 (ADR-041): the release ritual is a script that refuses, not prose a human re-reads =="
# Repo rule 9 was ~20 manual steps and eight ordering invariants written as prose, the most
# dangerous of them (never amend X after the record) in capitals because it had been hit.
# tools/release.py performs the six steps and REFUSES, naming the invariant. This block drives it
# over a temp fixture repo -- a real git tree with a bare origin, the six version surfaces, a copy
# of the engine and a fake suite command -- and asserts the five refusals and the two commit
# shapes. It never touches THIS repo.
T151=$(pyin "$KIT" < "$KIT/tests/blocks/t151_1.py"
)
case "$T151" in
  OK*) PASS=$((PASS+1)); echo "  ok   release ritual (AC-RL-01..08): $T151";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T151";;
esac
}
pj_unit T151 pj_t151

pj_t152() {
echo "== T152 (1.97.0): the SKILL.md orientation block is a GENERATED region, and the generator is measured =="
# Seven of the nine SKILL.md files carried a byte-identical "First contact" + "Orientation
# markers" block, and the two short ones a second copy: 18 runtime files, across two skill trees
# until 2.21.0 (9 since the Codex mirror went), kept in step by hand. They must stay WHOLE -- an agent loads one SKILL.md and nothing else, so
# there is no include mechanism to lean on -- but their SOURCE moved to tools/skill-blocks/, and
# tools/gen-skill-blocks.py renders it into the region between the two markers.
# A generator nobody runs is a suggestion. This block runs --check over the REAL repo (must be
# green), then over a throwaway copy of the two trees with one word changed inside a region
# (exit 1, and it must NAME the file), then over one whose begin marker was deleted (exit 2 --
# a configuration fault is not a drift, and reporting them as the same thing would let a deleted
# marker read as "nothing to update").
T152=$(pyin "$KIT" < "$KIT/tests/blocks/t152_1.py"
)
case "$T152" in
  OK*) PASS=$((PASS+1)); echo "  ok   generated docs (AC-DC-01..04): $T152";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T152";;
esac
}
pj_unit T152 pj_t152

pj_t153() {
echo "== T153 (1.97.0, extended 2.2.0): facts --write rewrites the claims it recognises, in the author's notation; the Diamond headline is one of them =="
# ADR-012 made published claims comparable against derived facts; it never made them WRITABLE, so
# every bump was ~25 hand edits across ~13 files and tools/release.py could only print the drift
# and hand it back. --write closes that with the SAME recogniser --check uses, then re-runs
# --check: a writer that reported its own success would be the self-graded evidence this engine
# exists to refuse. Measured over throwaway fixtures, never over the repo's own pages.
T153=$(pyin "$KIT" < "$KIT/tests/blocks/t153_1.py"
)
case "$T153" in
  OK*) PASS=$((PASS+1)); echo "  ok   facts --write (AC-FW-01..08): $T153";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T153";;
esac
}
pj_unit T153 pj_t153

pj_t154() {
echo "== T154 (1.98.0): the narrated backlog stays retired, and the twins moved together =="
# A VISION / planned / not-yet label is a promise the reader cannot check. Round 1 of 1.98.0
# rewrote six of them into the honest state -- rejected, deferred by a dated decision, or by
# design -- and this block is what keeps them rewritten. 1.99.0 retired a seventh the other way:
# the cross-vendor label was correct until ADR-042 MEASURED it, so it moved into this list once
# the fixture backed the replacement (T157, AC-XV-07 asserts the replacement is present). It is
# an ALLOWLIST scan, not a ban on the word VISION: tools/narrated-claims.txt names the exact path
# and the exact phrase each rewrite retired, so the one label that is still CORRECT today (the
# diamond table's arbitrary systems row) survives untouched, and the historical record --
# the per-release changelogs, audits/, the paper's Future Work -- is out of scope by construction
# because nothing outside the list is read. A gate that flags what is right teaches the reader to
# ignore it.
T154=$(pyin "$KIT" < "$KIT/tests/blocks/t154_1.py"
)
case "$T154" in
  OK*) PASS=$((PASS+1)); echo "  ok   narrated backlog (AC-VC-01..02): $T154";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T154";;
esac
}
pj_unit T154 pj_t154

pj_t155() {
echo "== T155 (1.98.0): the three 1.69.0 deferred LOWs, closed and pinned =="
# ISSUES-DEFERRED.md is not a graveyard: the three findings the 1.69.0 fresh review filed below
# the severity gate each get their fix and their assertion here. All three share a shape -- the
# JSON stayed right and a HUMAN-facing surface lied: a rendered row split in two, a work item
# silently suppressed, a gate silently not declared.
T155=$(pyin "$KIT" < "$KIT/tests/blocks/t155_1.py"
)
case "$T155" in
  OK*) PASS=$((PASS+1)); echo "  ok   deferred LOWs closed (AC-DE-01..04): $T155";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T155";;
esac
}
pj_unit T155 pj_t155

pj_t157() {
echo "== T157 (ADR-042): the cross-vendor arm -- a second VENDOR compiles the whole bench, blind =="
# Until 1.99.0 every blind compilation in the Diamond Bench came from one vendor, so the
# program's central claim -- implementation replaceability certified by a withheld oracle --
# could not distinguish a property of the METHOD from a property of the Claude family. This
# block is what keeps the fourth arm honest: it is blind by construction (the prompt hash is
# re-derivable and carries no oracle), it validates like every other arm, its refusal path is
# exercised on the real function rather than described, and the claim text on the site says
# only what the committed fixture backs.
T157=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t157_1.py"
)
case "$T157" in
  OK*) PASS=$((PASS+1)); echo "  ok   cross-vendor arm (AC-XV-01..07): $T157";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T157";;
esac
}
pj_unit T157 pj_t157

pj_t158() {
echo "== T158 (2.0.0): the risk preset decides, because init no longer copies the answer =="
T158=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t158_1.py"
)
case "$T158" in
  OK*) PASS=$((PASS+1)); echo "  ok   risk presets take effect (AC-RP-01..06, 44): $T158";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T158";;
esac
}
pj_unit T158 pj_t158

pj_t159() {
echo "== T159 (2.1.0): the simplicity score ADVISES; only a declared budget makes it gate =="
# ADR-043. The kit shipped a complexity budget it invented and exited 1 on it, so a project
# that had adopted no budget at all was stopped by an opinion -- reported, in the same JSON,
# as budgets_declared: []. Worse, the dimension that fired most often is an INDENTATION
# proxy: a wrapped call argument, JSX or a multi-line Java literal reads as deep nesting with
# no control flow present. The field fixture below is that exact case, six added lines long.
# What changes is the EXIT CODE and what the ledger is told, never the score: the measurement
# was not the defect, the unearned authority was.
T159=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t159_1.py"
)
case "$T159" in
  OK*) PASS=$((PASS+1)); echo "  ok   simplicity advisory by default (AC-SG-01..08): $T159";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T159";;
esac
}
pj_unit T159 pj_t159

pj_t160() {
echo "== T160 (2.2.0): the agent asks for DECISIONS, never for INFORMATION -- origin: agent is reported, never gated =="
# ADR-044. Two field findings, one rule. An agent turned a global default into a tree-wide rename
# -- a new acceptance criterion, a new HANDOFF rule and two ADR decision items nobody had answered
# -- approved BY REBOUND inside a twenty-item summary, and cancelled after 112 files had moved.
# And the devloop SKILL asked the human for the current version of a tracked .md, which is
# information the tree holds. What is measured here is the second half: the marker, and the fact
# that reporting it changes NOTHING else -- no exit code, no score, no gate. AC-OA-04 measures
# that against a control rather than asserting it, and AC-OA-06 is the red probe.
T160=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t160_1.py"
)
case "$T160" in
  OK*) PASS=$((PASS+1)); echo "  ok   agent-origin markers (AC-OA-01..12): $T160";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T160";;
esac
}
pj_unit T160 pj_t160

pj_t161() {
echo "== T161 (2.2.0): four field fixes -- a rename is a move, --repo scopes, the monorepo SPEC is found, ci is a gate, a repo can be added =="
# Four reports from a live monorepo, each reproduced against the 2.1.0 engine before a line was
# written. (1) `git mv tests/a_test.py tests/b_test.py` blocked as a DELETED test, and --repo
# scoped nothing -- a sibling repo findings were reported under whichever repo was named, with
# that repo exit code behind them. (2) spec-drift looked for SPEC.md only inside repos[R].path,
# so a monorepo whose SPEC sits at the root, next to uscha.config.json, was told it had no spec
# documents. (3) a green pipeline could not be recorded at all: log-gate --kind had no ci. (4)
# adding a second service meant re-running init, which builds a NEW ledger and drops every
# step -- and hand-editing the file trips the integrity checksum, correctly.
#
# AC-FF-10 is the RED PROBE: the v2.1.0 engine must still show all four failures. The positive
# cases carry their own controls -- a real deletion still blocks, a repo-local SPEC still wins,
# ci is measured as PARITY with gate-check rather than against a literal, and no repo that was
# already measured moves when a new one is added.
T161=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t161_1.py"
)
case "$T161" in
  OK*) PASS=$((PASS+1)); echo "  ok   field fixes (AC-FF-01..10): $T161";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T161";;
esac
}
pj_unit T161 pj_t161

pj_t162() {
echo "== T162 (2.2.0): an installed skill says which kit it came from, and doctor compares it =="
# THE FIELD CASE, reproduced rather than described: skills under ~/.claude/skills/uscha-* dated
# before 1.54.0 while the kit was 1.97.0. A whole discovery ran on three-month-old prose and
# nothing said a word -- a SKILL.md carried no version at all, so there was nothing to compare.
# Since 2.2.0 the GENERATED orientation block opens with `<!-- uscha kit: X.Y.Z ... -->`,
# tools/release.py re-renders it at every bump (AC-RL-03), and `doctor` reads the marker out of
# every install root the installer writes to. Advisory throughout: this reports, it never gates.
T162=$(pyin "$KIT" < "$KIT/tests/blocks/t162_1.py"
)
case "$T162" in
  OK*) PASS=$((PASS+1)); echo "  ok   installed-skill freshness (AC-SK-01..09): $T162";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T162";;
esac
}
pj_unit T162 pj_t162

# Barrier (ADR-053): every unit from T128 on has counted before the serial tail below,
# and long before the teardown removes the sandbox, which several of them read. The
# .top-cases.json merge shared by T137/T138/T141/T145 is serialized by a lock in
# _harness.sidecar, and T142+T143 share one unit (T143 reads what T142 wrote). T137 wrote
# that file with a plain overwrite until 2.9.0: a parallel run in which T138 merged first lost
# T138 criteria (CI run, windows/py3.8: 374 of 383, cell green). AC-PD-09 now scans every
# sidecar call and refuses a shared file with a plain write.
pj_collect

echo "== T112 (1.56.1): XML reports are parsed behind a size ceiling =="
# The engine ingests reports produced by SOMEONE ELSE\'s build, with a stdlib parser and no
# defusedxml (stdlib-only is a hard contract). An unbounded read is a denial of service against
# the operator\'s own machine. A byte ceiling is the honest mitigation; the honest LIMIT is that
# entity expansion under the ceiling still expands, which SECURITY.md states rather than
# implying the parser is hardened.
T112=$("$PY" - "$KIT/.claude/skills/uscha-devloop/qa_ledger.py" < "$KIT/tests/blocks/t112_1.py"
)
if [ "$T112" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   techo de tamano activo, todos los parse pasan por el guard, un reporte normal sigue funcionando"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T112"; fi

echo "== T111 (1.56.0): uninstall removes ONLY what the kit wrote =="
# The installer writes into someone else uscha home: skill dirs, a settings.json entry and a
# blocking hook. Shipping that without an uninstall put the burden of a clean removal on the
# user, by hand, in files they did not write. The risk here is not failing to delete OURS --
# it is deleting THEIRS, so the test plants a foreign hook, a foreign setting and a foreign
# skill and asserts all three survive.
T111H="$(mktemp -d)"
T111=$("$PY" - "$KIT" "$T111H" < "$KIT/tests/blocks/t111_1.py"
)
rm -rf "$T111H"
if [ "$T111" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   uninstall: saca lo nuestro en los 7 targets, preserva hook/setting/skill ajenos, dry-run no toca, sin marker se niega"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T111"; fi

echo "== T110 (1.55.2): the INV-GOLDEN hook, adversarially -- fail-closed, case, read vs write =="
# An external review showed the previous hook was fail-OPEN on a malformed payload,
# case-SENSITIVE (so a capitalised golden slipped past on case-insensitive filesystems),
# blocked harmless READS, and only inspected five tool names. Each of those is a case here.
# The honest limit stays: this matches TEXT, so an indirect write cannot be caught -- that
# case is asserted too, so nobody mistakes the guard for a sandbox.
T110=$("$PY" - "$KIT/hooks/block-approved-writes.py" < "$KIT/tests/blocks/t110_1.py"
)
if [ "$T110" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   hook: bloquea escrituras (todo case), fail-closed, deja pasar lecturas; blind spot indirecto asertado"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T110"; fi

echo "== T109 (1.54.0): first contact -- the 7 conversational skills orient a newcomer, ONCE =="
# Field feedback: a newcomer typing /uscha-discovery gets interrogated with no idea what it
# costs, what comes out, or that they can stop. The banner closes that. It is gated on the
# project having NO uscha artifacts yet, because a banner on every run is the ceremony the
# method forbids -- and the readouts (mirador/status) are excluded on purpose: their own
# contract is "one compact block, nothing else".
T109=$("$PY" - "$KIT" < "$KIT/tests/blocks/t109_1.py"
)
if [ "$T109" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   7 skills con banner propio + gate de primera-vez; los 2 readouts sin banner"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T109"; fi

echo "== T108 (1.53.1): the macOS branch is EXECUTED from any OS (the kit's only darwin code) =="
# The whole kit branches win32-vs-POSIX except for exactly one thing, duplicated: the darwin
# arm of _open_best_effort. macOS is UNMEASURED since 2.25.1 (ADR-071) -- but this
# arm does not need a Mac to be exercised: patch sys.platform, stub the syscall, and RUN it.
# That turns the kit's only mac-specific line from "never executed" into "executed every run",
# on every OS. It is NOT a substitute for a real macOS run (the doc still says UNMEASURED);
# it removes the one divergence that a Linux+Windows suite structurally could not reach.
T108=$("$PY" - "$KIT" < "$KIT/tests/blocks/t108_1.py"
)
if [ "$T108" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   rama darwin ejecutada en los 3 archivos: llama a 'open', no pisa xdg-open, y falla en silencio"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T108"; fi

echo "== T107 (1.53.0): every Agent-Skills target installs + measures from ONE table row =="
# cursor/copilot/gemini/cline joined pi as skills-only targets. They share one transactional
# installer and one doctor branch, so the risk is not the code -- it is the TABLE: a row whose
# root is wrong, or a target that silently never installs. This walks every row for real.
T107H="$(mktemp -d)"
python "$KIT/install-uscha.py" install --target all --home "$T107H" >/dev/null 2>&1
T107=$("$PY" - "$KIT" "$T107H" < "$KIT/tests/blocks/t107_1.py"
)
rm -rf "$T107H"
if [ "$T107" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   6 targets Agent-Skills instalan en su root (codex y pi comparten uno), doctor healthy, guard advisory, 'both' intacto"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T107"; fi

echo "== T105 (1.52.0): every skill declares the orientation markers (breadcrumb + close block) =="
# Field feedback: the operator got lost -- no in-flow signal of WHERE they were, and a phase
# that converged and then went silent instead of saying what came next. The markers are a
# CONVENTION, so they only work if all nine skills carry them identically; a skill that quietly
# drops one is exactly the drift T57 mechanized for skill counts. Checked on the one skill tree.
T105=$("$PY" - "$KIT" < "$KIT/tests/blocks/t105_1.py"
)
if [ "$T105" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   las 9 skills (x2 gemelos) declaran breadcrumb propio + bloque de cierre con sus 5 labels"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T105"; fi

echo "== T104 (1.51.3): every published manifest points at the public site (no homepage drift) =="
# The kit is published on FOUR surfaces (npm, the Claude plugin, the Codex plugin, the
# marketplace) and each carries its own homepage. They drifted apart before (T57 mechanized the
# same class of drift for skill counts), so the site link is asserted, not trusted.
T104=$("$PY" - "$ROOT" "$KIT" < "$KIT/tests/blocks/t104_1.py"
)
if [ "$T104" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   npm + ambos plugins + marketplace + los READMEs apuntan a uscha.dev"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T104"; fi

echo "== T103 (1.51.x): doctor recognizes the hook across an interpreter change (install vs doctor) =="
# install-uscha.py's doctor used to EXACT-match the hook command, which embeds sys.executable
# (an absolute interpreter path). When install-time and doctor-time run under different pythons
# -- e.g. a `python` that resolves to a different sys.executable between two invocations, seen
# on Windows CI -- the exact-match false-reported a healthy claude hook as `hook_registered:
# False`, failing the real-installer end-to-end step. hook_registered now matches by the guard
# SCRIPT (block-approved-writes.py), not the full command string, like the N-1 prune does.
T103=$("$PY" - "$KIT/install-uscha.py" < "$KIT/tests/blocks/t103_1.py"
)
if [ "$T103" = "OK" ]; then
  PASS=$((PASS+1)); echo "  ok   hook_registered matches by script across interpreter change; no false positive on a foreign hook"; \
else FAIL=$((FAIL+1)); echo "  FAIL $T103"; fi

echo "== T85 (1.44.1): 'uscha init' is per-file, not all-or-nothing =="
T85=$(mktemp -d)
printf '# my own CLAUDE.md\n' > "$T85/CLAUDE.md"
# init exits 1 on a pending conflict BY DESIGN; the || guards keep that from reading as a
# suite failure. This block used to sit AFTER the exit status was frozen (SMOKE_STATUS,
# below) and after PYACC was handed $FAIL -- so a red T85 counted for nothing and the suite
# published a false green. It runs here, before the count is read (audit 1.94.1, AC-AU-02).
T85_RC=0
"$PY" "$KIT/install-uscha.py" init --repo "$T85" --json >"$T85/out.json" 2>&1 || T85_RC=$?
T85_CHECK=0
T85_HOME="$T85" "$PY" -c "
import json, os, sys
h = os.environ['T85_HOME']
d = json.load(open(os.path.join(h, 'out.json'), encoding='utf-8'))
wrote = {os.path.basename(p) for p in d.get('wrote', [])}
conflicts = {os.path.basename(c['path']) for c in d['conflicts']}
# the non-conflicting files were written despite the CLAUDE.md conflict: config, the two
# other templates, the two statusline scripts, and the wired settings.json (kit 1.46.0)...
ok = (d['status'] == 'partial'
      and {'uscha.config.json', 'CONSTITUTION.md', '.gitattributes',
           'uscha_statusline.py', 'uscha_progress.py', 'settings.json'} <= wrote
      and conflicts == {'CLAUDE.md'}
      and os.path.isfile(os.path.join(h, 'CONSTITUTION.md'))
      and os.path.isfile(os.path.join(h, '.claude', 'scripts', 'uscha_statusline.py'))
      # ...and the user's own CLAUDE.md was left untouched
      and open(os.path.join(h, 'CLAUDE.md'), encoding='utf-8').read().strip() == '# my own CLAUDE.md')
sys.exit(0 if ok else 1)" || T85_CHECK=$?
rm -rf "$T85"
if [ "$T85_RC" -eq 1 ] && [ "$T85_CHECK" -eq 0 ]; then
  PASS=$((PASS+1)); echo "  ok   init writes the clean files, leaves the conflicting CLAUDE.md intact, exits 1"; \
else FAIL=$((FAIL+1)); echo "  FAIL init still all-or-nothing (rc=$T85_RC check=$T85_CHECK)"; fi

echo ""
echo "RESULT BASE: $PASS ok · $FAIL fail"
cd / && rm -rf "$SB"
[ "$FAIL" -eq 0 ]
SMOKE_STATUS=$?
# P0-B-START: targeted fail-closed static-analysis evidence regression.
if [ "${USCHA_P0_B_SKIP:-0}" != "1" ]; then
  P0_B_ROOT="${P0_ROOT:-${ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}}"
  P0_B_QL="$P0_B_ROOT/uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py"
  P0_B_PY="${PYTHON:-${PY:-python}}"
  "$P0_B_PY" - "$P0_B_QL" < "$KIT/tests/blocks/t85_1.py"
  P0_B_STATUS=$?
  if [ "$P0_B_STATUS" -ne 0 ]; then SMOKE_STATUS="$P0_B_STATUS"; fi
fi
# P0-B-END
# P0-C-START: targeted stale-JUnit pr-ready regression.
if [ "${USCHA_P0_C_SKIP:-0}" != "1" ]; then
  P0_C_ROOT="${P0_ROOT:-${ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}}"
  P0_C_QL="$P0_C_ROOT/uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py"
  P0_C_PY="${PYTHON:-${PY:-python}}"
  "$P0_C_PY" - "$P0_C_QL" < "$KIT/tests/blocks/t85_2.py"
  P0_C_STATUS=$?
  if [ "$P0_C_STATUS" -ne 0 ]; then SMOKE_STATUS="$P0_C_STATUS"; fi
fi
# P0-C-END
# P0-A-START: targeted Mirador script/DOM injection regression.
if [ "${USCHA_P0_A_SKIP:-0}" != "1" ]; then
  set -eu
  P0_PREVIOUS_STATUS="${SMOKE_STATUS:-0}"
  P0_ROOT="${P0_ROOT:-${ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}}"
  P0_KIT="$P0_ROOT/uscha-kit"
  P0_TMP="$(mktemp -d)"
  trap 'rm -rf "$P0_TMP"; uscha_suite_cleanup' EXIT
  P0_PY="${PYTHON:-${PY:-python}}"
  cat > "$P0_TMP/dashboard-engine.py" < "$KIT/tests/blocks/t85_3.py"
  cat > "$P0_TMP/telemetry.jsonl" <<'JSON'
{"tokens_in":1,"tokens_out":2,"ms":3,"effort":"</script><script>telemetry()</script><i>&\"\u2028\u2029","by_model":[{"model":"<img src=x onerror=telemetry()> & \" model","tokens_in":1,"tokens_out":2}]}
JSON
  "$P0_PY" "$P0_KIT/.claude/skills/uscha-mirador/mirador-render.py" \
    --engine "$P0_TMP/dashboard-engine.py" --ledger "$P0_TMP/ledger.json" \
    --template "$P0_KIT/.claude/skills/uscha-mirador/mirador.template.html" \
    --out "$P0_TMP/mirador.html" --sidecar "$P0_TMP/telemetry.jsonl" --no-open >/dev/null
  "$P0_PY" - "$P0_TMP/mirador.html" "$P0_KIT/.claude/skills/uscha-mirador/mirador.template.html" < "$KIT/tests/blocks/t85_4.py"
  P0_A_STATUS=0
fi
# P0-A-END

if [ "${USCHA_P0_B_SKIP:-0}" != "1" ]; then
  if [ "${P0_B_STATUS:-1}" -eq 0 ]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); fi
fi
if [ "${USCHA_P0_C_SKIP:-0}" != "1" ]; then
  if [ "${P0_C_STATUS:-1}" -eq 0 ]; then PASS=$((PASS+1)); else FAIL=$((FAIL+1)); fi
fi
if [ "${USCHA_P0_A_SKIP:-0}" != "1" ]; then
  # the P0-A block above runs under `set -eu`: a failed assertion kills the suite there and
  # this line is never reached, so P0_A_STATUS is 0 whenever it IS read. The `else FAIL=...`
  # arm that used to sit here could not fire (1.95.0) -- unlike P0-B/P0-C, whose blocks record
  # a status and keep going.
  PASS=$((PASS+1))
fi

pj_t163() {
echo "== T163 (2.2.0): field truth for greenfield -- a real corpus is evidence, and an unbudgeted run gates nothing =="
# The field report this block comes from: a parser passed every test its author wrote and was
# wrong; the REAL corpus moved it from 96.96 % to 99.645 %. In a greenfield project every test
# payload was INVENTED by the agent that wrote the code, so a green suite can prove nothing
# about the inputs the world actually produces -- and characterize/golden-diff have no answer
# there, because there is no old code to be the truth.
#
# corpus-run is that missing evidence class, and it is measured like every other FACT gate:
# hits/total against a DECLARED budget. Three controls carry the honesty: with no threshold
# declared anywhere the run is ADVISORY and never joins the `N ok` count (ADR-043); a corpus
# that cannot be read is exit 2 naming the line, never a scored 0 %; and AC-CO-09 is the RED
# PROBE -- the v2.1.0 engine has neither the subcommand nor the --kind.
T163=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t163_1.py"
)
case "$T163" in
  OK*) PASS=$((PASS+1)); echo "  ok   corpus field truth (AC-CO-01..11): $T163";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T163";;
esac
}
pj_unit T163 pj_t163

pj_t164() {
echo "== T164 (2.2.0): the smoke run as MEASURED evidence -- executed, never narrated =="
# The field report this block comes from: every simulator run returned an empty list because the
# database had no rows. The smoke was reported as "verified" in prose, and prose cannot carry
# that failure -- "the jar served /admin", "the simulator answered 200 in 6 ms" were a sub-agent
# narrating, believed because it was written confidently.
#
# smoke-ingest turns the smoke list into a REPORT the project writes and the engine READS:
# checks with a name and a boolean ok. Three controls carry the honesty: a failed check is a
# BLOCKER like any other fact gate (never advisory -- ok is binary); a report the engine cannot
# read is exit 2 naming the offending check or field, never a scored run, and an EMPTY checks
# list is refused because a run that verified nothing is not a clean gate; and AC-SI-09 is the
# RED PROBE -- the v2.1.0 engine has neither the subcommand, nor the --kind, nor the block.
T164=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t164_1.py"
)
case "$T164" in
  OK*) PASS=$((PASS+1)); echo "  ok   smoke as measured evidence (AC-SI-01..09): $T164";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T164";;
esac
}
pj_unit T164 pj_t164

pj_t165() {
echo "== T165 (2.2.0): operability is MEASURED -- CI, release, RUNBOOK and seed are FACTS in the tree (ADR-048) =="
# THE FIELD FINDING, reproduced rather than described: release-by-CI, the reset/seed script and
# the RUNBOOK arrived in the last week of two consecutive projects. The devloop NAMED them in
# phase 8 prose and nothing measured them, so "we do that at the end" survived every gate this
# kit has. Since 2.2.0 the four are read out of the TREE -- a workflow that runs the repo's own
# test command, a workflow that publishes an asset, a RUNBOOK whose four headings exist, a seed
# command the config declares whose script is on disk -- and the posture is the PROFILE's:
# advisory on A/B, a gate on C/D/E. The command's own exit code is 0 either way.
T165=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t165_1.py"
)
case "$T165" in
  OK*) PASS=$((PASS+1)); echo "  ok   operability measured (AC-OP-01..09): $T165";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T165";;
esac
}
pj_unit T165 pj_t165

pj_t166() {
echo "== T166 (2.2.0): the first-use walkthrough is linked, executable and twinned =="
# DOC criteria, measured like any other. The entry experience used to hand a newcomer the whole
# model before one complete result; docs/FIRST-USE-EN.md + its Spanish twin docs/FIRST-USE.md are
# the short path instead. What this block measures is that the page cannot rot silently: the
# links exist, the commands it prints still run, the routes name skills that are really there,
# the twins agree, and nothing in it promises a completion time. It measures the PAGE, never the
# engine -- and the engine commands it runs are the page's own, extracted rather than retyped.
T166=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t166_1.py"
)
case "$T166" in
  OK*) PASS=$((PASS+1)); echo "  ok   first-use walkthrough (AC-FU-01..06): $T166";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T166";;
esac
}
pj_unit T166 pj_t166

pj_t167() {
echo "== T167 (2.4.0): Codex pilot fixes -- coverage UNMEASURED not BELOW, init writes a scoped .gitignore, no-statusline visible-reply rule, pr-ready is a phase not a subcommand =="
T167=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t167_1.py"
)
case "$T167" in
  OK*) PASS=$((PASS+1)); echo "  ok   Codex pilot fixes (AC-CX-01..07): $T167";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T167";;
esac
}
pj_unit T167 pj_t167

pj_t168() {
echo "== T168 (ADR-050): the Anthropic arm -- a Claude arm re-run by SCRIPT, recording the EXACT model id =="
# The three Claude arms were compiled by hand and each recorded only a bare alias in its
# COMPILATION.json (ADR-042 UNMEASURED item 8). This dispatcher re-runs a Claude arm through
# headless `claude -p` and records the EXACT resolved model id next to the alias. This block
# proves the tool LANDED and is honest WITHOUT dispatching a live claude (not available in CI,
# costs money) -- the same way T157 tests the Codex arm without invoking codex-cli: dry-run
# prompt rendering, the leak audit with its red probe, re-derivable hashes, a returned-payload
# staging that compile-validates and carries an exact id (alias-vs-exact asserted explicitly),
# the fourth-vendor lettering unchanged, and the frozen v1 arms untouched.
T168=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t168_1.py"
)
case "$T168" in
  OK*) PASS=$((PASS+1)); echo "  ok   Anthropic arm (AC-CA-01..06): $T168";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T168";;
esac
}
pj_unit T168 pj_t168

pj_t169() {
echo "== T169 (2.6.0): QA-tool readiness is MEASURED -- a declared tool that is not installed blocks (ADR-051) =="
# The hole, reproduced rather than described: Phase 3 runs QA tools the kit ORCHESTRATES but does
# not ship (qa_tools_order). log-step took any name with no existence check and _converged only
# asked whether a step was LOGGED -- so a loop could converge trusting a tool that never ran. The
# six-source resolver turns "a declared tool is not installed" into a fact: project/global skill,
# installed+enabled plugin, harness built-in (code-review, assumed not measured), declared-external,
# or MISSING. Only MISSING blocks, under EVERY profile. HOME is isolated per case so the resolver
# is machine-independent (judgment-day/improve are absent on a clean machine; present on this dev
# box -- the exact nondeterminism the isolation refuses). AC-QT-09 is the RED PROBE and AC-QT-10
# the SHIPPED PROBE against the v2.5.0 engine out of git. AC-QT-11..13 pin the fix pass: the live
# config wins for qa_tools_external PER KEY (doctor agrees), every known install root is probed, and
# log-gate has no qa-tools door -- each with a red probe on a sabotaged engine copy.
T169=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t169_1.py"
)
case "$T169" in
  OK*) PASS=$((PASS+1)); echo "  ok   QA-tool readiness measured (AC-QT-01..13): $T169";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T169";;
esac
}
pj_unit T169 pj_t169

pj_t170() {
echo "== T170 (2.7.0): the installer DETECTS AND TELLS -- QA tools and the optional engram are reported, never installed (ADR-052) =="
# 2.6.0 made a declared-but-absent QA tool a FACT gate in the engine, yet a fresh install said
# nothing: the nine kit skills landed and the user met MISSING only at qa-tools-check. Since 2.7.0
# the installer reports, after the install transaction commits, how the engine's OWN resolver sees
# the kit default order (code-review / judgment-day / improve) and whether the optional engram is
# present -- and prints the commands a human may run. It installs nothing, prompts for nothing and
# runs none of them. The output now depends on what the MACHINE has, so every case runs under an
# isolated empty HOME/USERPROFILE with CLAUDE_CONFIG_DIR dropped and PATH at an empty directory:
# this dev box HAS judgment-day, improve and engram, the exact blindness the isolation refuses.
# AC-IX-06 pins the hard boundary (statically AND with claude/engram stand-ins on PATH), AC-IX-09
# is the RED PROBE and AC-IX-10 the SHIPPED PROBE against the v2.6.0 installer out of git.
T170=$(pyin "$KIT" "$ROOT" < "$KIT/tests/blocks/t170_1.py"
)
case "$T170" in
  OK*) PASS=$((PASS+1)); echo "  ok   installer extras report + doctor WARN reasons (AC-IX-01..15): $T170";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T170";;
esac
}
pj_unit T170 pj_t170

pj_t171() {
echo "== T171 (ADR-053): the parallel suite is EQUIVALENT to the serial one -- USCHA_JOBS changes the wall time, never the measurement =="
# USCHA_JOBS=N runs the self-contained blocks as background units (tests/_jobs.sh). The suite is
# the ruler every release is measured with, so the criterion is EQUIVALENCE, not speed: 1 must be
# the serial path, and a parallel run must count, print and record exactly what the serial run
# does. Since 2.9.0 (ADR-054) unset is the parallel path, so every serial run below says
# USCHA_JOBS=1 out loud instead of leaning on a default; T172 pins the default itself. This block drives the SHIPPED library (never a re-implementation of it) through
# a small mini-suite both ways, pins the bash-3.2 floor statically, proves the coverage spool is
# unique under concurrency, and carries a RED probe (one unit's result file dropped) and a SHIPPED
# probe (v2.7.0 has no USCHA_JOBS at all). The FULL-suite serial-vs-parallel diff is release
# evidence (CHANGELOG-2.8.0), not something a suite can do to itself.
# 2.8.1 adds AC-PJ-08 (a unit killed from outside never stalls the throttle) and AC-PJ-09 (a
# SIGTERM to a parallel run cleans up after itself; serial installs no trap), each with teeth.
# 2.9.0 moved the ritual and CI claims out of AC-PJ-01 into T172 (AC-PD-04 and AC-PD-05).
# The bash under test is the bash running this suite -- bash 3.2 has no CI cell since 2.25.1.
T171_BASH="$(cygpath -m "$BASH" 2>/dev/null || printf '%s' "$BASH")"
T171=$(pyin "$KIT" "$ROOT" "$T171_BASH" < "$KIT/tests/blocks/t171_1.py"
)
case "$T171" in
  OK*) PASS=$((PASS+1)); echo "  ok   parallel suite equivalent to serial (AC-PJ-01..09): $T171";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T171";;
esac
}
pj_unit T171 pj_t171

pj_t172() {
echo "== T172 (ADR-054): the parallel suite is the DEFAULT -- unset USCHA_JOBS is min(cores, 8) jobs, USCHA_JOBS=1 is the serial escape hatch =="
# 2.9.0 flips ADR-053 default. This block pins the flip: the resolve table over simulated core
# counts (the machine answer is swapped by redefining pj__cores after sourcing the library, so the
# production path has no test-only branch), the default parallel path equivalent to serial, the
# escape hatch, the ritual passing the environment through, exactly one serial CI cell, the mode
# line on stderr, a SHIPPED probe against v2.8.1 and a truth-pass over the docs that describe it.
# Every probe is bounded by a Python timeout; no timeout binary is needed (macOS has none).
T172_BASH="$(cygpath -m "$BASH" 2>/dev/null || printf '%s' "$BASH")"
T172=$(pyin "$KIT" "$ROOT" "$T172_BASH" < "$KIT/tests/blocks/t172_1.py"
)
case "$T172" in
  OK*) PASS=$((PASS+1)); echo "  ok   parallel suite by default (AC-PD-01..10): $T172";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T172";;
esac
}
pj_unit T172 pj_t172

pj_t173() {
echo "== T173 (ADR-055/056/057/058, 2.10.0): test evidence is WITNESSED -- only a report born of a recorded test-run counts, read at read time =="
# The v2.9.0 audit made the engine lie: two hand-typed XML files over a module that raises on
# every call reached pr-ready, 100% acceptance and SEALED (A-F1); an unverified newest step was
# replaced by an older verified one (B-F1) or counted in the window (B-F2); phase read the
# freshness stored at snapshot time (A-F3). Every row below is a real temp git repo the ENGINE
# drives under an isolated HOME. AC-GI-16 is the SHIPPED PROBE (the v2.9.0 engine reaches
# pr-ready on the A-F1 tree, the current one refuses); AC-GI-14 drives a ledger the v2.9.0 engine
# wrote. Both read the tag out of git -- without it they report None = UNMEASURED.
T173=$(pyin "$KIT" < "$KIT/tests/blocks/t173_1.py"
)
case "$T173" in
  OK*) PASS=$((PASS+1)); echo "  ok   witnessed evidence (AC-GI-01..22, -31, -47): $T173";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T173";;
esac
}
pj_unit T173 pj_t173

pj_t174() {
echo "== T174 (ADR-056 R2', ADR-057, 2.11.0): nothing vanishes -- a QA review is witnessed, convergence is anchored to the tree on disk, and the seal covers every repo =="
# A TLA+ model check (docs/gate-integrity/models/) broke the first R2 design with an honest agent:
# flag v0, fix, log, review v1 clean, revert to v0, re-test -> pr-ready. Each TLC path is a RED case
# here, driven through the real engine over real temp git repos under an isolated HOME. AC-GI-50
# carries the SHIPPED PROBE: the v2.10.1 engine, driven the same way, reaches pr-ready. AC-GI-57
# drives a ledger the v2.10.1 engine wrote. Both read the tag out of git -- without it they report
# None = UNMEASURED. The seal cases are the audit's A-F9 and its neighbours.
T174=$(pyin "$KIT" < "$KIT/tests/blocks/t174_1.py"
)
case "$T174" in
  OK*) PASS=$((PASS+1)); echo "  ok   nothing vanishes (AC-GI-30, -32..36, -50..65): $T174";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T174";;
esac
}
pj_unit T174 pj_t174

pj_t175() {
echo "== T175 (ADR-058, 2.12.0): human acts are declared and kept out of the agent's shell -- and a PR request runs the gate first =="
# The audit's A-F6: `escalate` then `resolve-escalation` with no actor reached pr-ready, from the
# agent's own shell. The field finding: an agent opened a ready-for-review PR while the ledger read
# `qa`. Each is a RED case here, driven through the real engine, the real hook script (JSON payload
# probes on stdin -- nothing executed) and the real installer, under an isolated HOME.
T175=$(pyin "$KIT" < "$KIT/tests/blocks/t175_1.py"
)
case "$T175" in
  OK*) PASS=$((PASS+1)); echo "  ok   human acts + PR gate (AC-GI-40..46, -48, -49): $T175";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T175";;
esac
}
pj_unit T175 pj_t175

pj_t176() {
echo "== T176 (ADR-059, 2.13.0): a design with state and rules is model-checked -- and the decision to model or not is written down =="
# tools/model-check.py is repo-level (never shipped). This block drives its two halves without
# Java: `check` over temp fixture repos, and `run` with a stub TLC (--tlc-cmd) so the verdict
# comparison, the trace, the limit and the jar pin are measured on every cell. The REAL TLC run
# of the repo's manifests is the CI `models` job, which blocks the publish (AC-MC-08).
T176=$(pyin "$KIT" < "$KIT/tests/blocks/t176_1.py"
)
case "$T176" in
  OK*) PASS=$((PASS+1)); echo "  ok   model-checked designs (AC-MC-01..08): $T176";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T176";;
esac
}
pj_unit T176 pj_t176

pj_t177() {
echo "== T177 (ADR-060, 2.14.0): a gated finding is deferred by its id, and only a human's recorded confirmation closes its debt =="
# Since 2.11.0 a debt closed "by deferral" on ANY change to a present ISSUES-DEFERRED.md: removing
# one entry, adding a comma, or deferring another tool's finding closed it, and the agent did it
# alone. Each case drives the real engine over temp git repos under an isolated HOME. AC-DI-08
# drives a ledger the v2.13.0 engine wrote (UNMEASURED without the tag in git).
T177=$(pyin "$KIT" < "$KIT/tests/blocks/t177_1.py"
)
case "$T177" in
  OK*) PASS=$((PASS+1)); echo "  ok   deferral by id (AC-DI-01..13): $T177";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T177";;
esac
}
pj_unit T177 pj_t177

pj_t178() {
echo "== T178 (ADR-061, 2.15.0): the kit ships the model check -- from a declared ADR on, advisory unless the project makes it a gate =="
# ADR-059's rule was repo-level; the engine now owns it as `qa_ledger.py model-check`. Each case
# drives the real engine over a temp project under an isolated HOME, with a stub TLC
# (--tlc-cmd) so no case needs Java. AC-MK-01 compares with the v2.14.1 engine (UNMEASURED without
# the tag); AC-MK-03 compares the repo wrapper with the engine (UNMEASURED outside the repo).
T178=$(pyin "$KIT" < "$KIT/tests/blocks/t178_1.py"
)
case "$T178" in
  OK*) PASS=$((PASS+1)); echo "  ok   model check in the kit (AC-MK-01..14): $T178";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T178";;
esac
}
pj_unit T178 pj_t178

pj_t179() {
echo "== T179 (2.15.0): every template a SKILL.md points to travels with the installed skill =="
# Found in a real project (2026-11-04): the installed uscha-rubric skill said "create one from
# templates/RUBRIC.md", but the installer copies the skill folder only and init never copies
# RUBRIC.md, so neither the rubric template nor the grader prompt existed anywhere the agent could
# read. Each case runs the real installer into an isolated HOME and reads what it wrote.
T179=$(pyin "$KIT" < "$KIT/tests/blocks/t179_1.py"
)
case "$T179" in
  OK*) PASS=$((PASS+1)); echo "  ok   skill templates travel with the skill (AC-TP-01..03): $T179";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T179";;
esac
}
pj_unit T179 pj_t179

pj_t180() {
echo "== T180 (ADR-062, 2.16.0): review effort follows the change -- a tier per change, the re-review on the diff, a round cap, findings counted once =="
# The method's QA loop re-ran every tool over the whole change for every one-line fix, and a docs
# change paid what the riskiest code paid. Each case drives the real engine over temp git repos
# (branch main, a feature branch carrying the change) under an isolated HOME. AC-RP-18..25 replay
# the tooth-*.cfg counterexamples of docs/review-pace/models/ against the engine; AC-RP-28/29 are
# the two vacuity paths, so an engine that refuses everything under review_tiers is red too.
# AC-RP-16 compares with the v2.15.1 engine (UNMEASURED without the tag in git). The ids start at
# 07: AC-RP-01..06 are the risk presets (T158), which own .rp-cases.json.
T180=$(pyin "$KIT" < "$KIT/tests/blocks/t180_1.py"
)
case "$T180" in
  OK*) PASS=$((PASS+1)); echo "  ok   review pace (AC-RP-07..43): $T180";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T180";;
esac
}
pj_unit T180 pj_t180

pj_t181() {
echo "== T181 (ADR-063, 2.17.0): parallel slices -- the engine says which slices can run at once, and the merge decides, not the sum =="
# RED cases written BEFORE the engine (repo rule 12, step 2). Every case drives the CLI that the
# 2.17.0 engine WILL have; the engine implements exactly the surface below, no more, no less.
# AC-SL-04/05/06/09/10/11/15/16 replay the tooth-*.cfg counterexamples of docs/parallel-slices/models/
# (the README there maps each tooth to its id) and AC-SL-17 the ci-all-dropped control. AC-SL-01
# compares with the v2.16.1 engine (UNMEASURED without the tag in git) and is green by construction.
#
# SLICES.md -- at the project root, beside uscha.config.json. A level-2 heading opens a slice and its
#   text is the id (letters, digits, - and _). Outside a block, and on any line that is not
#   key: value, the file is prose and is ignored. Values are comma-separated:
#       ## s1
#       paths: src/auth/**, src/session/**   required; globs relative to the slice repo path
#       acceptance: AC-01, AC-02             optional
#       after: s0                            optional; slice ids
#       repo: backend-api                    optional; a repo name of the config; default: the FIRST repo
#   A project with SLICES.md is a slice project. Config, read live from uscha.config.json:
#   "slices": {"parallel": "offer" | "auto", "max_parallel": 5}; absent keys take those defaults.
# GIT AND LEDGERS -- slice S lives on branch slice/S of its repo and keeps its evidence in
#   QA-LEDGER.S.json beside the main ledger. A ledger named that way IS slice S ledger: every ordinary
#   command takes it as --ledger, and review-start / log-step on it apply the after refusal. The change
#   branch is the branch checked out in the slice repo when slice-plan / slice-integrate / slice-drop
#   run. A slice is RUNNING when it is neither integrated nor dropped and slice/S exists. Merges are
#   merge commits (--no-ff), so the first merge commit of the tip on the first-parent line of the
#   change branch is the slice merge M.
# slice-plan [--json] -- read-only: no ledger write, no branch, no worktree. Exit 2 refusing a bad
#   SLICES.md (names the slice, and the repo or the after id when that is the cause) or a slice whose
#   repo is not a git repository (names the repo). JSON:
#     {"mode", "max_parallel", "startable": [ids], "slices": [{"id", "repo", "paths", "acceptance",
#       "after", "status", "startable", "mark", "blocked_by", "ledger", "dropped_by", "note"}]}
#   status is planned | running | integrated | dropped. startable lists, in declaration order and
#   greedily, the slices that are planned, whose every after is integrated, glob-disjoint (same repo
#   only) from every running slice AND from those already picked, while running plus picked stay
#   within max_parallel. Two globs overlap when the literal prefix before the first wildcard of one
#   is a prefix of the other. mark is "offer" or "launchable" (the mode) for a startable slice and
#   null for the rest. blocked_by holds tokens: "after:<id>", "overlap:<id>", "cap".
# slice-integrate --slice S -- run on the change branch with the default ledger. Exit 2, naming S,
#   and the ledger unchanged, in this order: (1) the slice tip is not an ancestor of HEAD (the word
#   "ancestor"); (2) the slice ledger has not converged (the word "converge") -- judged by the cycles
#   it recorded, with tree currency taken at the slice tip, because other slices merging legitimately
#   move the change tree; (3) the slice OWN diff leaves its paths, and the refusal names the path
#   relative to the repo path. The slice own diff is merge-base(M^1, M^2)..M^2 (D4: a merge commit
#   that regenerates a lockfile is not the slice diff). That diff is read WITHOUT rename detection
#   (a file moved in from outside the paths is a deletion outside them, AC-SL-18) and only the slice
#   OWN ledger is exempt: a slice whose own diff touches the main ledger is refused, naming the slice
#   and QA-LEDGER.json (AC-SL-20). Success is exit 0: the main ledger records
#   the integration (status integrated), and under review_tiers the per-file clean stamps of the
#   slice ledger carry into the main ledger for every file whose content at HEAD is the reviewed one.
# slice-drop --slice S --human NAME --note TEXT -- a human act (exit 2 under CLAUDECODE, as the other
#   human acts). Exit 2, naming S and the word "merge", when the slice content is in the change
#   branch: its tip is an ancestor of HEAD and at least one file of its own diff still holds the
#   slice content at HEAD (a reverted merge is not merged: the human can drop it). Also exit 2,
#   naming S and slice/S, for a slice that STARTED (its ledger is on disk or in the history of HEAD,
#   or a first-parent merge names slice/S) whose branch was deleted: the engine cannot prove the
#   content is out, so slice/S is restored first and the check above then applies (AC-SL-19); a slice
#   that never started drops. Success records status dropped, dropped_by NAME and note.
# REVIEW STEPS -- review-start and log-step on QA-LEDGER.S.json exit 2, naming S, its after slice and
#   (for the ancestry) the word "ancestor", when an after slice is not integrated, or is integrated
#   but its tip is not an ancestor of HEAD (D2); in a slice project (a slices config or integration
#   records) a slice ledger with no SLICES.md beside it is refused naming S and SLICES.md (AC-SL-21).
# THE GATE -- phase --repo R --require pr-ready, for ANY repo of a slice project, exits 1 naming
#   every declared slice that is neither integrated nor dropped; under review_tiers a file the merge
#   changed is unreviewed and is named; a test-run after the last merge is required as always.
T181=$(pyin "$KIT" < "$KIT/tests/blocks/t181_1.py"
)
case "$T181" in
  OK*) PASS=$((PASS+1)); echo "  ok   parallel slices (AC-SL-01..22): $T181";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T181";;
esac
}
pj_unit T181 pj_t181

pj_t182() {
echo "== T182 (2.17.1): a registered hook must RUN through the host shell -- bash-safe command, doctor executes it, install replaces the broken form =="
# Found in the field on Windows: install wrote the interpreter and hook paths with backslashes, Claude
# Code runs command hooks through bash, bash stripped the backslashes (exit 127, non-blocking) and the
# guards never ran while doctor said OK -- the suite checked registration by string and never EXECUTED
# the hook through the shell that hosts it. These cases do.
T182=$(pyin "$KIT" < "$KIT/tests/blocks/t182_1.py"
)
case "$T182" in
  OK*) PASS=$((PASS+1)); echo "  ok   hook runs through the host shell (AC-HK-01..06): $T182";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T182";;
esac
}
pj_unit T182 pj_t182

pj_t183() {
echo "== T183 (ADR-064, 2.18.0): project language -- two validated live settings, an init surface, a doctor line, and an instruction in the orientation block; the engine output stays English =="
# RED cases written BEFORE the engine (repo rule 12). Every case drives the CLI the 2.18.0 engine WILL have;
# the engine implements exactly the surface below, no more, no less. AC-LG-02 compares with the v2.17.1
# engine (UNMEASURED without the tag in git) and is green by construction.
#
# CONFIG -- read LIVE from uscha.config.json (cwd, then beside the ledger), never frozen into the ledger:
#       "language": {"conversation": "es", "artifacts": "en"}
#   Each value is a language tag: a primary subtag of 2-3 ASCII letters, then optional subtags of 1-8
#   letters or digits joined by a hyphen (eu, es, pt-BR, zh-Hans are accepted; "spanish", "", "e",
#   "es_ES!" and any non-string are not). A missing key, or a missing setting inside it, means en. An
#   empty object is accepted. An unknown key inside it is a refusal.
# REFUSAL (AC-LG-01) -- every command that loads the config (the cases drive readiness, phase, doctor and
#   init --config) exits 2 and its STDERR names the file (the text uscha.config.json) and the key:
#   language.conversation / language.artifacts for a bad value, the offending key (chat) for an unknown
#   key, and language for a value that is not an object.
# INIT (AC-LG-03) -- the project initialiser, python install-uscha.py init --repo R:
#       --language X                writes {"conversation": X, "artifacts": X}
#       --conversation-language X   writes conversation only (and overrides --language for that one)
#       --artifacts-language X      writes artifacts only (and overrides --language for that one)
#   With no flag the written uscha.config.json has no language key at all.
# DOCTOR (AC-LG-04) -- the engine doctor prints exactly ONE line, level OK, no detail line, in this form
#   (ASCII only; origin is live-config when the live file declares that setting, else default):
#       [OK] language: conversation=<tag> (<origin>), artifacts=<tag> (<origin>)
#   for example  [OK] language: conversation=es (live-config), artifacts=en (default)
#   The line counts as one ok in the RESULT summary, and nothing else in the output of doctor changes
#   (AC-LG-02 compares the lines from the project line down, minus this line and the RESULT summary).
# ORIENTATION BLOCK (AC-LG-07) -- tools/skill-blocks/orientation-block.md AND orientation-block-short.md,
#   and therefore every rendered region of both SKILL.md trees, carry these three phrases verbatim (the
#   check collapses whitespace first, so a phrase may wrap across lines in the template):
#       an explicit request in the session wins over language.conversation
#       with no setting, mirror the operator
#       language.artifacts covers only the method documents
#   and uscha-kit/README.md carries, verbatim:
#       language is an instruction, not a fact gate
T183=$(pyin "$KIT" < "$KIT/tests/blocks/t183_1.py"
)
case "$T183" in
  OK*) PASS=$((PASS+1)); echo "  ok   project language (AC-LG-01..07): $T183";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T183";;
esac
}
pj_unit T183 pj_t183

pj_t184() {
echo "== T184 (2.18.1): blob resolution costs one git process per commit, not one per review pair and path -- phase on N reviews over M files, byte-identical to 2.18.0 =="
# Field finding: phase took about an hour on a project with 230 reviews and ~6.5k files because
# _stamp_blob spawned one git rev-parse per (pair of reviews, path) with no cache, and the review
# footprint was walked once per pair. The count assertions are RED on the 2.18.0 engine (168 blob
# launches against a ceiling of 8 on this fixture); the identity case is green by construction and
# UNMEASURED without the v2.18.0 tag in git.
T184=$(pyin "$KIT" < "$KIT/tests/blocks/t184_1.py"
)
case "$T184" in
  OK*) PASS=$((PASS+1)); echo "  ok   blob resolution per commit (AC-PF-01..08): $T184";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T184";;
esac
}
pj_unit T184 pj_t184

pj_t185() {
echo "== T185 (2.18.2): a command reads the working tree once -- phase / readiness / dashboard launch a bounded number of git processes, scoped to that one command, byte-identical to 2.18.1 =="
# phase, readiness and dashboard asked git for the toplevel, HEAD, status and the commit-to-HEAD diff
# once per witness, per gate and per helper: 10 / 28 / 46 launches on this two-repo fixture (the
# field count grows with the gates a repo carries). The count assertions are RED on the 2.18.1
# engine; the identity case compares with the v2.18.1 tag and is UNMEASURED without it. The scope
# is one command: the freshness and boundary cases are what keeps a write from being read stale.
T185=$(pyin "$KIT" < "$KIT/tests/blocks/t185_1.py"
)
case "$T185" in
  OK*) PASS=$((PASS+1)); echo "  ok   one tree read per command (AC-PF-09..15): $T185";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T185";;
esac
}
pj_unit T185 pj_t185

pj_t186() {
echo "== T186 (2.18.3): the engine body is cached bytecode, not recompiled on every call -- qa_ledger.py is a shim over _qa_ledger_impl.py, byte-identical to 2.18.2 =="
# Every call used to compile ~19.7k lines of source: a script is never cached, only an import is.
# The body now lives in _qa_ledger_impl.py and qa_ledger.py imports it. The gates are
# deterministic (a pyc exists, a compile counter, bytes compared with the v2.18.2 tag); wall time is
# only narrated in the changelog. The sandbox sets PYTHONDONTWRITEBYTECODE=1 on purpose: that is
# what this machine sets, and the shim has to turn the cache back on or it is never written.
T186=$(pyin "$KIT" < "$KIT/tests/blocks/t186_1.py"
)
case "$T186" in
  OK*) PASS=$((PASS+1)); echo "  ok   engine bytecode cache (AC-PF-16..22): $T186";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T186";;
esac
}
pj_unit T186 pj_t186

pj_t187() {
echo "== T187 (ADR-065, 2.19.0): concurrent writers on the ledger -- an OS lock around every short command, a long command lands only what it reloads under it, _save asserts the lock and refuses a file that moved =="
# RED cases written BEFORE the engine (repo rule 12; the TLA+ counterexamples of docs/ledger-writes/models/
# are replayed here against the real engine). Every interleaving is deterministic: a handshake file the
# harness creates (the test command waits on it, never a sleep), an independent lock holder process
# written from the protocol below (so the lock cases do not depend on the engine helper they measure), or
# an in-process monkeypatch (os.replace, _save, os.stat). Waits are bounded and yield BAD, never a hang.
#
# THE PROTOCOL the cases pin (ADR-065):
#   LOCK -- an OS advisory lock on the sidecar <ledger>.lock: msvcrt.locking of ONE byte at offset
#     0x7FFFFFF0 on Windows, fcntl.flock elsewhere; the kernel releases it when the holder dies; the file is
#     permanent. The holder writes one JSON line {pid, command, since} at offset 0 (readable while locked).
#   SHORT WRITERS -- main() holds the lock around the whole command (the names in _SHORT_WRITERS); the wait
#     is USCHA_LEDGER_LOCK_TIMEOUT seconds (default 120, 0 = fail fast); on timeout exit 2, the message names
#     pid N (command) and nothing is written.
#   LONG WRITERS (_LONG_WRITERS: test-run, cleanroom, model-check, corpus-run, bootstrap-oracle) run their
#     external process WITHOUT the lock; phase B takes it, reloads, re-validates, allocates and saves. When
#     phase B cannot (timeout, or the fresh ledger refuses the record) the computed record, WITHOUT ids, goes
#     to <ledger>.recovery-<command>-<UTC stamp>-<pid>.json as {"record": {...}} and the command exits 2.
#   _save -- raises (a real exception, naming the command) when the lock is not held; refuses (exit 2, the
#     text says the file changed outside the lock protocol) when the bytes on disk are not the ones this
#     process last loaded; writes a unique tmp (mkstemp, <ledger>.<random>.tmp) and retries os.replace on
#     winerror 5 and 32 for about 5 s (the clock is _mono, the pause _sleep), then refuses (exit 2) naming
#     "a reader holds QA-LEDGER.json open (winerror N)".
#   DOCTOR -- one line: engines at 2.18.3 or older take no lock; an advisory when the project .gitignore does
#     not ignore a lock that exists.
#   AC-LK-05 and the POSIX half of AC-LK-04 are measured by the CI cells (flock, SIGKILL); the Windows half
#     by a local run. AC-LK-09 cannot be RED on a clean 2.18.3 for its clean-tree half (no lock file exists
#     there), it is RED through the files it expects the engine to create and list.
T187=$(pyin "$KIT" < "$KIT/tests/blocks/t187_1.py"
)
case "$T187" in
  OK*) PASS=$((PASS+1)); echo "  ok   concurrent ledger writers (AC-LK-01..12): $T187";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T187";;
esac
}
pj_unit T187 pj_t187

pj_t188() {
echo "== T188 (ADR-066, 2.19.0): a report is born of a test-run by its OWN stat -- bytes, file id (st_ino, both nonzero) or mtime_ns changed between before and after, never against a clock =="
# RED cases written BEFORE the engine (ADR-066 has no model: the born rule is a pure per-file function of
# two stat-plus-hash observations). Every rewrite sets an explicit, different mtime_ns with os.utime, so a
# case means the same on NTFS, ext and APFS (no dependence on the filesystem tick or on inode reuse). The
# one case that needs st_ino == 0 patches os.stat in-process. AC-BR-03 and AC-BR-04 are GUARDS: the
# protection AC-GI-10 exists for (a command that touches nothing) holds on 2.18.3 and must keep holding,
# so they cannot be RED today. The rest are RED against 2.18.3 (B1 stamps the green report with TR-1 and the
# gate prints the exit 1 of an older run; B2 reads NO_REPORT forever; the NO_REPORT message names no
# workaround).
#   BORN -- a report in the inventory after the run is born iff it was absent before, or its sha256
#     changed, or st_ino changed (both nonzero), or mtime_ns changed.
#   MESSAGE -- the NO_REPORT message names the workaround: clean the report directory before the run (or
#     declare a test command that does).
T188=$(pyin "$KIT" < "$KIT/tests/blocks/t188_1.py"
)
case "$T188" in
  OK*) PASS=$((PASS+1)); echo "  ok   report born by its own stat (AC-BR-01..07): $T188";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T188";;
esac
}
pj_unit T188 pj_t188

pj_t189() {
echo "== T189 (2.19.1): a command walks the report trees once, and not the third-party ones -- maven lists each directory once, a read-only command keeps its report walks for the length of the command, test-run never does, byte-identical to 2.19.0 outside the pruned trees =="
# 2.19.0 walked the whole tree twice for the maven reports (one recursive glob per pattern), again
# for the coverage reports, and asked again for every gate and every review comparison: a large
# project with big untracked trees paid seconds per call. The counts are deterministic (os.scandir
# calls, which glob and os.walk both go through), never a clock. AC-PF-23 and AC-PF-27 are guards
# (green on 2.19.0 by construction: the same set, the same bytes); AC-PF-24..26 are RED there.
# AC-PF-27 and AC-PF-29 compare with the v2.19.0 tag and are UNMEASURED without it. AC-PF-28 and
# AC-PF-29 pin the pruning (owner-approved): no report below node_modules and the like is found.
T189=$(pyin "$KIT" < "$KIT/tests/blocks/t189_1.py"
)
case "$T189" in
  OK*) PASS=$((PASS+1)); echo "  ok   report trees walked once per command (AC-PF-23..29): $T189";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T189";;
esac
}
pj_unit T189 pj_t189

# RED cases written BEFORE the engine (ADR-067 has no model: the profiler is an append-only log read by pure
# functions). Nothing here compares against a real clock: times come from the _PROF_CLOCK seam (a counter that
# advances one STEP per read), from hand-written log lines, or from exact counts (appends, mkdir, git spawns).
# Guards that pass on 2.19.1 by construction (identical output, nothing created) also assert that profiling is
# LIVE in a control run, so they cannot be green without the recorder.
pj_t190() {
echo "== T190 (ADR-067, 2.20.0): every engine call appends exactly one line to .uscha/profile.jsonl and nothing else changes -- byte-identical output, a failing write is silent, readers stay read-only, git spawn counts are exact, the footprint moves no tree measurement, observers and markers append what the ADR says =="
T190=$(pyin "$KIT" < "$KIT/tests/blocks/t190_1.py"
)
case "$T190" in
  OK*) PASS=$((PASS+1)); echo "  ok   recorder (AC-PROF-01..09, 17..19): $T190";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T190";;
esac
}
pj_unit T190 pj_t190

pj_t191() {
echo "== T191 (ADR-067, 2.20.0): the cycle rule, markers, category math, rotation, torn lines, profile output and the uscha-status line are pure functions over the log =="
T191=$(pyin "$KIT" < "$KIT/tests/blocks/t191_1.py"
)
case "$T191" in
  OK*) PASS=$((PASS+1)); echo "  ok   aggregator (AC-PROF-10..16): $T191";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T191";;
esac
}
pj_unit T191 pj_t191

# 2.20.1: three perf items, all counted and none timed. (1) check-terminado, pr-gate, summary and top join
# phase / converged / dashboard / readiness in the per-command memo scope (none of them reaches _save or the
# lock: AC-PF-30 derives it from the source); AC-PF-31 counts git processes and directory listings against the
# 2.20.0 scope (switched back in-process), AC-PF-32 compares bytes with it, AC-PF-33 with the v2.20.0 engine
# itself (UNMEASURED without the tag). (2) _tier_verdicts and _review_verdicts stop comparing every review with
# every path and every other review (AC-PF-34, 35; 35 compares with the tag too). (3) _write_claims retries a
# write that fails with EINVAL / EACCES a bounded number of times (AC-PF-36). The counts are RED on 2.20.0.
pj_t192() {
echo "== T192 (2.20.1): the read-only commands share the per-command memo, the review scans are linear, a gated README write survives a watcher =="
T192=$(pyin "$KIT" < "$KIT/tests/blocks/t192_1.py"
)
case "$T192" in
  OK*) PASS=$((PASS+1)); echo "  ok   read memo, linear review scans, write retry (AC-PF-30..36): $T192";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T192";;
esac
}
pj_unit T192 pj_t192

# T193 (2.20.2): the round trip reads an infrastructure fault as UNMEASURED, never as a behaviour miss. Faults are
# INJECTED (subprocess.run patched in-process: an oracle child that cannot start, times out, or dies with
# STATUS_DLL_INIT_FAILED), so nothing here depends on a loaded machine. AC-RT-05..09; RED on 2.20.1.
pj_t193() {
echo "== T193 (2.20.2): an oracle child the machine could not run is UNMEASURED in the round trip, retried once, and never a miss =="
T193=$(pyin "$KIT" < "$KIT/tests/blocks/t193_1.py"
)
case "$T193" in
  OK*) PASS=$((PASS+1)); echo "  ok   round-trip infra faults (AC-RT-05..09): $T193";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T193";;
esac
}
pj_unit T193 pj_t193

# 2.20.2: four simplifications, each guarded. (1) a top-level name defined twice in the engine is a silent
# last-wins (_sha256_file was, byte-identical): AC-SM-01 parses both engine twins with ast and, when the tag is
# in git, shows it RED on the v2.20.1 engine. (2) _ir_node_id was dead and ADR-015 option B promised a NODE-
# scheme nobody wired: AC-SM-02. (3) the lock and profiler advices share one _ignore_advice probe and print what
# v2.20.1 printed for ignored / not ignored / not a repo: AC-SM-03. (4) the only Codex manifest is
# the shipped one, at the version of VERSION; the installer writes none: AC-SM-04. AC-SM-01 and AC-SM-03 compare with the v2.20.1 engine: without
# the tag, or from an extracted kit, they read None = UNMEASURED for that half.
pj_t194() {
echo "== T194 (2.20.2): no engine name defined twice, no dead IR helper, one ignore-advice probe, one Codex manifest =="
T194=$(pyin "$KIT" < "$KIT/tests/blocks/t194_1.py"
)
case "$T194" in
  OK*) PASS=$((PASS+1)); echo "  ok   no duplicate names, no dead helper, one ignore probe, shipped manifest (AC-SM-01..04): $T194";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T194";;
esac
}
pj_unit T194 pj_t194

# 2.20.2: the project config is read by ONE reader (_live_doc: utf-8-sig, parsed once per command, dropped
# when the command ends). AC-SM-05: a config saved with a BOM reads the same in every consumer as the same
# file without one (v2.20.1 refused it in test-run / qa-tools-check and read it as language en / no
# review_tiers / no slices). AC-SM-06: a malformed config is refused by every consumer (2.21.0; in 2.20.2 each kept its own posture).
# AC-SM-07: a command opens the config once. AC-SM-08: nothing survives a command in-process (the old
# _TIERS_LIVE did). AC-SM-05, -06, -07 and -08 compare with the v2.20.1 engine: without the tag, or from an
# extracted kit, that half reads None = UNMEASURED.
pj_t195() {
echo "== T195 (2.20.2): one config reader -- a BOM reads like no BOM in every consumer, a malformed config is refused by each consumer, one open per command, no staleness across commands =="
T195=$(pyin "$KIT" < "$KIT/tests/blocks/t195_1.py"
)
case "$T195" in
  OK*) PASS=$((PASS+1)); echo "  ok   one config reader (AC-SM-05..08): $T195";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T195";;
esac
}
pj_unit T195 pj_t195

# 2.20.2: three more simplifications. AC-SM-09: every test-run record stores the jobs mode the suite ran under
# (env_jobs: USCHA_JOBS or "default") and the core count, so wall_ms is comparable; a ledger whose records
# predate the fields still loads and takes a new run. AC-SM-10: the tree and review stamps go through the one
# per-command memo (_scope_memo, keep_none=False): kept and cloned inside a read scope, None asked again,
# and -- the point -- _NO_MEMO now disables them too; the git processes and listings of readiness, dashboard,
# phase, check-terminado and pr-gate equal the v2.20.1 engine's. AC-SM-11: _oracle_hash (a one-line alias of
# _sha256_file) is gone from both twins and lang-compare still refuses a differing or missing oracle.
# AC-SM-12: repo rule 9 points at the docstring of tools/release.py for I1-I8 instead of re-narrating them,
# and that docstring carries each of them. AC-SM-09 (RED half) and AC-SM-10 compare with the v2.20.1 engine:
# without the tag, or from an extracted kit, that half reads None = UNMEASURED.
pj_t196() {
echo "== T196 (2.20.2): test-run records the jobs mode, one memo layer for the stamps, no _oracle_hash alias, rule 9 points at the release script =="
T196=$(pyin "$KIT" < "$KIT/tests/blocks/t196_1.py"
)
case "$T196" in
  OK*) PASS=$((PASS+1)); echo "  ok   test-run jobs mode, one stamp memo, no _oracle_hash, rule 9 slimmed (AC-SM-09..12): $T196";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T196";;
esac
}
pj_unit T196 pj_t196

# 2.20.2: two repo tools are under test. AC-SM-20..22: tools/ledger-pace.py (the instrument ADR-062 names, no
# suite reference until now) reports the numbers a hand-built fixture ledger holds, breaks loudly when a function
# or a counter is damaged (a RED on temp copies) and never writes a byte it was not asked to. AC-SM-23..24: the
# two bench arms share tools/_bench_common.py (the code that was byte-identical in both) instead of carrying it
# twice. The tools live at the REPO root, not in the kit: from an extracted kit they read None = UNMEASURED.
pj_t197() {
echo "== T197 (2.20.2): ledger-pace reports what the ledger holds and breaks when damaged; the bench arms share one module =="
T197=$(pyin "$KIT" < "$KIT/tests/blocks/t197_1.py"
)
case "$T197" in
  OK*) PASS=$((PASS+1)); echo "  ok   ledger-pace measured and RED-proof, bench arms share one module (AC-SM-20..24): $T197";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T197";;
esac
}
pj_unit T197 pj_t197

# 2.21.0: three owner decisions. AC-UX-01..02: a project config that is not JSON is REFUSED by every consumer
# (language, review_tiers, slices, model_check, the profile threshold, fidelity, test_command and
# qa_tools_external), exit 1, one message naming the file and the JSON error with its line and column; a MISSING
# config answers as in v2.20.2. AC-UX-03..08: converged, oscillation, check-coverage, model-check and
# facts --check take --json (the verdict, the counts and the reason lines of the text, the exit code of the text,
# the text byte-identical to v2.20.2); cycle and review-tier write, so they take none; pr-gate already prints
# JSON only. AC-UX-09: the TRACED and TAGGED rungs of the top ladder are gone from the ladder, the palette, the
# hints, the counts and the fixtures. The RED halves compare with the v2.20.2 engine (the tag, else its commit):
# without git or the reference they read None = UNMEASURED, never a silent pass.
pj_t198() {
echo "== T198 (2.21.0): a malformed config is refused everywhere, --json on the read verbs, the top ladder is four states =="
T198=$(pyin "$KIT" < "$KIT/tests/blocks/t198_1.py"
)
case "$T198" in
  OK*) PASS=$((PASS+1)); echo "  ok   malformed config refused, --json on the read verbs, four-state ladder (AC-UX-01..09): $T198";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T198";;
esac
}
pj_unit T198 pj_t198

# 2.21.0: progressive disclosure of two documents that were loaded whole. AC-DOC-01..03: the rare-phase sections
# of the devloop SKILL.md (parallel slices, rebuild 5b) moved verbatim into
# references/ beside it; SKILL.md keeps a stub per phase that states WHEN it applies and tells the agent to READ
# the file first. The files exist in BOTH skill trees (byte-identical), every stub names its trigger and its
# file, and the installer carries the references/ folder with the skill. AC-DOC-04: the per-ADR sections of the
# kit README moved verbatim into uscha-kit/REFERENCE.md; every link the README holds into it resolves to a real
# heading, no moved heading is still in the README, and the page is claim-gated and ships in the package.
# AC-KC-01..02 (ADR-087): the rules, commands and exit codes of the pre-flight, Phase 1, 2b/2c and Phase 8 are pinned inline by name, each in its own
# section.
pj_t199() {
echo "== T199 (2.21.0): the devloop reference files and the kit REFERENCE page carry what moved out, and every pointer to them holds =="
T199=$(pyin "$KIT" < "$KIT/tests/blocks/t199_1.py"
)
case "$T199" in
  OK*) PASS=$((PASS+1)); echo "  ok   devloop references + kit REFERENCE page, the rules of four sections pinned inline (AC-DOC-01..07, AC-KC-01..02): $T199";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T199";;
esac
}
pj_unit T199 pj_t199

# 2.21.0: every message the engine and the shipped scripts print is English. AC-UX-10: a deterministic scanner over
# the printed-string literals (tests/_spanish_scan.py) finds no Spanish in the shipped scripts, the suite's own
# summary and acceptance lines are English, and the scanner has teeth (a Spanish literal injected into a copy of
# the engine is flagged). AC-UX-11: tools/release.py reads the English summary lines AND the legacy Spanish ones to
# the same counts and the same unmeasured warning, the suite emitter prints what the parser reads, and the engine's
# test-run ingestion parses no printed summary line (it ingests what the run wrote). AC-UX-12: the scanner flags the
# 2.20.2 engine and emitter (RED): UNMEASURED when that commit is not in git.
pj_t200() {
echo "== T200 (2.21.0): the engine and the shipped scripts print English, and the parsers still read the old Spanish lines =="
T200=$(pyin "$KIT" < "$KIT/tests/blocks/t200_1.py"
)
case "$T200" in
  OK*) PASS=$((PASS+1)); echo "  ok   English engine messages, legacy-aware parsers, RED on 2.20.2 (AC-UX-10..12): $T200";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T200";;
esac
}
pj_unit T200 pj_t200

# 2.21.0: two owner decisions about `doctor`, the diagnostic tool. AC-UX-20..21: a project config that is not JSON
# is the one failure every other command refuses on; `doctor` reports it as a failed check (the file, the JSON error
# with its line and column) and runs every check that does not need the parsed config, exit 1; with a healthy
# config and no registered hook its output is the base output, byte for byte. AC-UX-22..26: `doctor` EXECUTES
# each guard the installer registers (block-approved-writes.py, guard-pr-gate.py) the way the host does, through
# bash -c, with a PreToolUse Read payload, from a temp cwd, with a timeout: a hook that exits non-zero, is not
# found, cannot start or times out is an ERROR naming the exit code and the first stderr line; a command with shell
# operators is never run. The RED halves compare with the base engine (commit 1ca9649): without git they read
# None = UNMEASURED, never a silent pass; the execution cases read None where no bash is found.
pj_t201() {
echo "== T201 (2.21.0): doctor reports a malformed config and keeps going, and executes the hooks it finds registered =="
T201=$(pyin "$KIT" < "$KIT/tests/blocks/t201_1.py"
)
case "$T201" in
  OK*) PASS=$((PASS+1)); echo "  ok   doctor: malformed config reported, hooks executed (AC-UX-20..26): $T201";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T201";;
esac
}
pj_unit T201 pj_t201

# 2.21.0: the Codex skills mirror is gone. AC-UX-30: no file is tracked under uscha-kit/skills/ (it was a
# byte-identical copy of uscha-kit/.claude/skills/, kept only because the Codex manifest said "./skills/").
# AC-UX-31: the SHIPPED Codex manifest points at the canonical tree and passes the rules Codex applies to a
# plugin component path (starts with "./", no ".." component, not absolute, stays under the plugin root; the
# directory exists and each skill holds its SKILL.md). AC-UX-32: the installer puts that same tree
# in <home>/.agents/skills/ and stages no plugin (ADR-088; up to 2.30.0 it staged one at plugins/uscha/skills/).
# AC-UX-33: `npm pack --dry-run` lists the .claude/skills files and no uscha-kit/skills path.
# AC-UX-34: the orientation-block generator walks the one tree and --check is green. AC-UX-35: the path rules
# reject what Codex rejects (a rule that accepts everything would make 31 and 32 vacuous).
# AC-UX-30, -33 and -34 read the repo (git, npm, tools/): None = UNMEASURED without them, never a silent pass.
pj_t202() {
echo "== T202 (2.21.0): the Codex skills mirror is gone -- one skill tree, the manifest points at it, the installer copies from it =="
T202=$(pyin "$KIT" < "$KIT/tests/blocks/t202_1.py"
)
case "$T202" in
  OK*) PASS=$((PASS+1)); echo "  ok   one skill tree, manifest points at it, the installer copies from it (AC-UX-30..35): $T202";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T202";;
esac
}
pj_unit T202 pj_t202

# 2.21.0 (review fix): the PR-gate guard finds the engine in the layout the Claude plugin ships. With the
# committed skills/ mirror gone, a plugin installed from the marketplace (source ./uscha-kit) has the engine at
# <root>/.claude/skills/uscha-devloop/ beside <root>/hooks/; the guard looked only at <root>/skills/ and refused
# EVERY ready-for-review PR in a uscha project ("engine was not found", fail-closed). AC-UX-40: in the plugin
# layout the guard locates the engine (a stub that answers a green verdict) and allows the call. AC-UX-41: the
# Codex layout staged up to 2.30.0 (<root>/skills/) still resolves. AC-UX-42 (RED): the guard of commit 65955cc in the plugin
# layout refuses with "engine was not found" -- None = UNMEASURED without git or that commit. AC-UX-43: with
# neither tree the guard is still fail-closed (a lookup that never refuses would make 40 and 41 vacuous).
pj_t203() {
echo "== T203 (2.21.0): the PR-gate guard finds the engine in the plugin layout and the Codex layout =="
T203=$(pyin "$KIT" < "$KIT/tests/blocks/t203_1.py"
)
case "$T203" in
  OK*) PASS=$((PASS+1)); echo "  ok   the PR-gate guard resolves the engine in the plugin and Codex layouts (AC-UX-40..43): $T203";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T203";;
esac
}
pj_unit T203 pj_t203

# T204 (2.22.0): the security gate (ADR-068). The engine runs the DECLARED secret and dependency scanners, witnesses the
# report each run leaves, and reads the verdict from its CONTENT. Scanners are small stand-ins that write fixtures shaped
# like the real reports (gitleaks SARIF from gitleaks testdata/expected/report/sarif_simple.sarif v8.30.1, osv-scanner
# --format json from its documented results shape v2.7.1, both read 2026-11-30) and exit with the real tools codes: the
# real gitleaks and osv-scanner are NOT run by the suite. AC-SEC-01..12; AC-SEC-10 compares with the 2.21.0 engine (the
# tag, else its commit) and reads None = UNMEASURED without git or the reference; AC-SEC-12 reads the repo root.
pj_t204() {
echo "== T204 (2.22.0): the security gate runs the declared scanners, blocks on a secret in every mode and never keeps one =="
T204=$(pyin "$KIT" < "$KIT/tests/blocks/t204_1.py"
)
case "$T204" in
  OK*) PASS=$((PASS+1)); echo "  ok   the security gate: witnessed scans, secret blocks pr-gate, UNMEASURED never green, no secret kept (AC-SEC-01..12): $T204";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T204";;
esac
}
pj_unit T204 pj_t204

# T205 (2.22.0): the security review of ADR-068 -- the findings of the fresh-context review, fixed with a RED case each:
# a gitleaks scan error (exit 1, no findings) is not clean (B1), the security stamp skips only the exact files the
# engine owns (B2), a gitleaks command without --ignore-gitleaks-allow is UNMEASURED (B3), the secret fingerprint is
# salted and slow (S3), the report lives under the ledger folder's .uscha and a leftover is swept (S4), and the four
# owner points: a fresh scan in every mode, the security changes of the branch listed, exceptions capped, listed and
# never assumed human, and claims that say what the code does. AC-SEC-13..21. The scanners are stand-ins, as in T204;
# AC-SEC-21 reads the repo root (UNMEASURED from an extracted kit).
pj_t205() {
echo "== T205 (2.22.0): the security review -- scan errors, exact stamp skips, salted fingerprints, fresh scan, listed changes, capped exceptions =="
T205=$(pyin "$KIT" < "$KIT/tests/blocks/t205_1.py"
)
case "$T205" in
  OK*) PASS=$((PASS+1)); echo "  ok   the security review: scan error is not clean, exact stamp skips, gitleaks flag, salted fingerprints, .uscha report dir, fresh scan in every mode, listed changes, capped exceptions, honest claims (AC-SEC-13..21): $T205";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T205";;
esac
}
pj_unit T205 pj_t205

# T206 (2.22.0): the second adversarial review of ADR-068 -- a RED case each. The stamp skips a ledger-folder file only
# when it is an exact name the engine writes AND it is not tracked (AC-SEC-22); the ledger and the exceptions file are
# hashed without their engine-written fields, so a secret added to either stales the scan and the engine's own writes
# do not (AC-SEC-23/24); a secret survives a renamed or broken scanner until a measured secret scan clears it
# (AC-SEC-25); accepted_on is mandatory on an exception (AC-SEC-26); the nits (AC-SEC-27). The scanners are stand-ins,
# as in T204; AC-SEC-27 reads the repo root for its docs half (UNMEASURED from an extracted kit).
pj_t206() {
echo "== T206 (2.22.0): the second security review -- exact skips, hashed ledger and exceptions, carried secrets, dated exceptions =="
T206=$(pyin "$KIT" < "$KIT/tests/blocks/t206_1.py"
)
case "$T206" in
  OK*) PASS=$((PASS+1)); echo "  ok   the second security review: footprint names are not exempt, the ledger and exceptions are hashed, a secret outlives a rename, accepted_on is mandatory (AC-SEC-22..27): $T206";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T206";;
esac
}
pj_unit T206 pj_t206

# T207 (2.22.0): the third adversarial review of ADR-068 -- a RED case each. The ledger fields the stamp does not hash
# (security_scans, updated_at, integrity, measured, readiness_history) and the exceptions file's salt and kdf are
# validated by SHAPE, not ignored, so foreign text there stales the scan (AC-SEC-28/29); a committed lock counts
# unless it is byte for byte what the engine writes (AC-SEC-30); the docs claim exactly that (AC-SEC-31).
pj_t207() {
echo "== T207 (2.22.0): the third security review -- the excluded fields are validated by shape, the lock is exact =="
T207=$(pyin "$KIT" < "$KIT/tests/blocks/t207_1.py"
)
case "$T207" in
  OK*) PASS=$((PASS+1)); echo "  ok   the third security review: the excluded ledger fields and the exceptions' salt and kdf are validated by shape, a committed lock is exact (AC-SEC-28..31): $T207";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T207";;
esac
}
pj_unit T207 pj_t207

# T208 (2.22.0): the INV-GOLDEN-01 hook decides on FILE PATHS, not on text. AC-GG-01..07. Code that merely mentions the
# golden suffix (a Java enum constant, an Agent prompt, a Write body) is allowed; a golden PATH is blocked in every
# tool; Bash looks for the suffix as a path token; an unknown tool is read on its path-like keys only; the installer
# drops the legacy block-approved-writes.ps1 registration and doctor warns about a still-registered one. Every
# string below is built from G at runtime: this block never contains the suffix literally, because the installed
# copy of the very hook it tests blocks any tool call whose arguments do.
pj_t208() {
echo "== T208 (2.22.0): the golden guard reads paths, not text -- enum code passes, golden paths block, legacy .ps1 is retired =="
T208=$(pyin "$KIT" < "$KIT/tests/blocks/t208_1.py"
)
case "$T208" in
  OK*) PASS=$((PASS+1)); echo "  ok   the golden guard reads paths, not text: enum code passes, golden paths block in every tool, legacy .ps1 retired (AC-GG-01..07): $T208";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T208";;
esac
}
pj_unit T208 pj_t208

# T209 (2.23.0): the method guard (ADR-069). AC-MG-01..12. Drift is measured against the ledger (code after the last
# witnessed test-run, a commit after the last review; three advisory signals), the Stop hook blocks the first attempt
# to end a turn over blocking drift and records drift_ignored on the second, an exit from the method is a recorded act
# a human confirms (the PreToolUse hook and the engine keep the agent from confirming its own), and the model's teeth
# (docs/method-guard/models/) are replayed by AC-MG-04, 05 and 06 against the real engine. One literal res["AC-MG-nn"]
# assignment per criterion: the manifest's replays name them. Every project is a throw-away git repo under an isolated HOME.
pj_t209() {
echo "== T209 (2.23.0): the method guard -- drift is measured, a turn cannot end over blocking drift, leaving the method needs a human =="
T209=$(pyin "$KIT" < "$KIT/tests/blocks/t209_1.py"
)
case "$T209" in
  OK*) PASS=$((PASS+1)); echo "  ok   the method guard: five drift signals, the Stop hook's one block per turn, the human-confirmed exit, the model's teeth replayed (AC-MG-01..12): $T209";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T209";;
esac
}
pj_unit T209 pj_t209

# T211 (2.23.0): the method guard after its first adversarial review (ADR-069). AC-MG-13..20, each a RED case against the
# package as reviewed: a change to any key of the method_guard block is a visible line (the ignore list was an invisible
# kill switch), drift --json always names a lowered mode and a mode that is not block is shown wherever the base stands, a
# ledger with an exit and no integrity key is shown as unverifiable, the PreToolUse guard also reads env removal and flags
# the shell assembles, signal 1 counts code under bin/build/vendor/..., and the docs say what is measured. Own temp dirs,
# own sidecar (.method-guard2-cases.json). T210 belongs to another change.
pj_t211() {
echo "== T211 (2.23.0): the method guard, reviewed -- a changed block is visible, a mode that is not block is visible, a ledger with no checksum is flagged, the guard reads env removal =="
T211=$(pyin "$KIT" < "$KIT/tests/blocks/t211_1.py"
)
case "$T211" in
  OK*) PASS=$((PASS+1)); echo "  ok   the method guard, reviewed: block changes, mode notice, missing checksum, hook hardening, signal 1 over every directory, measured claims (AC-MG-13..20): $T211";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T211";;
esac
}
pj_unit T211 pj_t211

# T212 (2.25.0): the quality floor at completion (ADR-070). AC-QF-01..12. READY, the seal and pr-ready need a real pass of
# code-review, judgment-day and improve over the final code (witnessed, with a --findings report born in the review window,
# invalidated by a code commit by the floor's OWN definition), the exception is per tool and human-only, the tests verdict is
# the last witnessed test-run on the final code, and the model's teeth (docs/quality-floor/models/) are replayed by AC-QF-01,
# 02, 03, 05, 07 and 08 against the real engine. One literal res["AC-QF-nn"] assignment per criterion: the manifest's replays
# name them. Every project is a throw-away repo under an isolated HOME; own sidecar (.quality-floor-cases.json).
pj_t212() {
echo "== T212 (2.25.0): the quality floor -- three real passes over the final code, a per-tool human exception, green tests on the final code =="
T212=$(pyin "$KIT" < "$KIT/tests/blocks/t212_1.py"
)
case "$T212" in
  OK*) PASS=$((PASS+1)); echo "  ok   the quality floor: real passes, per-tool exceptions, tests from the witnessed run, the seal reads quality, advisories recomputed, distinct deferrals, init and the model teeth replayed (AC-QF-01..12): $T212";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T212";;
esac
}
pj_unit T212 pj_t212

# The suite's Python lives in tests/blocks/*.py, one file per block, read by the shell as `< file` (stdin, argv and
# environment as the heredoc had them). AC-SM-30: tools/extract-heredocs.py --check finds no quoted Python heredoc
# inline and no missing block file; on a temp suite it is red over an inline heredoc, extracts it to the documented
# rewrite, is idempotent, and is red again once a referenced block file is gone. UNMEASURED from an extracted kit.
pj_t210() {
echo "== T210: the suite's Python lives in tests/blocks, and extract-heredocs --check guards it =="
T210=$(pyin "$KIT" < "$KIT/tests/blocks/t210_1.py"
)
case "$T210" in
  OK*) PASS=$((PASS+1)); echo "  ok   no Python heredoc inline in the suite; the extractor is checked and idempotent (AC-SM-30): $T210";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T210";;
esac
}
pj_unit T210 pj_t210

# T213 (2.25.0): site/docs/ is build output and is not committed (simplicity item 17). AC-FW-09, AC-FW-10. The deploy
# (`PYTHON=python3 bash site/sync-docs.sh`) regenerates it from docs/ and runs the facts gate inside the build; the gated
# list names only tracked files and the canonical docs twins. Own sidecar (.site-docs-cases.json). Reads git and the repo
# root: None = UNMEASURED from an extracted kit.
pj_t213() {
echo "== T213 (2.25.0): site/docs is build output -- untracked and ignored, and the facts gate still covers the canonical docs =="
T213=$(pyin "$KIT" < "$KIT/tests/blocks/t213_1.py"
)
case "$T213" in
  OK*) PASS=$((PASS+1)); echo "  ok   site/docs is untracked, ignored and regenerated by the deploy; the gated list names only tracked files and the canonical docs (AC-FW-09, AC-FW-10): $T213";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T213";;
esac
}
pj_unit T213 pj_t213

# T214 (2.25.0): the ADR-069 PreToolUse guard, narrowed. AC-MG-21, AC-MG-22, AC-MG-23. A `$` or a backtick in a later argument of
# another literal engine verb (`facts --check $(cat list)`, `test-run --repo $REPO`) passes; a built token counts only at
# the verb position; every form 2.23.0 blocked stays blocked; the human-only verbs are the one constant HUMAN_ONLY_VERBS.
# Own sidecar (.method-guard3-cases.json). T212 belongs to another change.
pj_t214() {
echo "== T214 (2.25.0): the method guard narrowed -- a dollar sign in a later argument passes, a built verb stays blocked, the human-only verbs are one constant =="
T214=$(pyin "$KIT" < "$KIT/tests/blocks/t214_1.py"
)
case "$T214" in
  OK*) PASS=$((PASS+1)); echo "  ok   the method guard narrowed: legitimate engine commands with a dollar sign pass, every 2.23.0 block stays, one constant lists the human-only verbs (AC-MG-21, AC-MG-22, AC-MG-23): $T214";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T214";;
esac
}
pj_unit T214 pj_t214

# T215 (2.25.0): the quality floor and the release ritual (ADR-070 amendment of 2026-12-01). AC-QF-13..17. A pass is
# compared by content; the ritual's version bump, the derived facts file and a claims-only rewrite are not code; the
# comparison adds at most one batched read and only when a moved path could be exempt. Own sidecar
# (.quality-floor2-cases.json); throw-away repos under an isolated HOME.
pj_t215() {
echo "== T215 (2.25.0): the floor survives the ritual's X -- content not commits, the bump and the claims are not code, one batched read =="
T215=$(pyin "$KIT" < "$KIT/tests/blocks/t215_1.py"
)
case "$T215" in
  OK*) PASS=$((PASS+1)); echo "  ok   the floor survives the ritual: content not commits, the version bump, the derived facts and a claims-only rewrite are not code, any other edit drops the pass, at most one batched read, end to end through the release script (AC-QF-13..17): $T215";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T215";;
esac
}
pj_unit T215 pj_t215

# T216 (2.25.0): the per-run temp root's helper and the engine's robust removal. AC-TM-02, AC-TM-03. Own sidecar
# (.suite-tmp-cases.json); every directory is made under the run root.
pj_t216() {
echo "== T216 (2.25.0): the suite temp root -- the sweep touches only stale run roots, a read-only tree is removed, the engine removes its temp dirs robustly =="
T216=$(pyin "$KIT" < "$KIT/tests/blocks/t216_1.py"
)
case "$T216" in
  OK*) PASS=$((PASS+1)); echo "  ok   the suite temp root: sweep only stale run roots, read-only and nested trees removed, engine _rmtree_robust (AC-TM-02, AC-TM-03): $T216";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T216";;
esac
}
pj_unit T216 pj_t216

# T218 (2.25.0): the review fixes of the quality floor (ADR-070 amendment of 2026-12-02). AC-QF-18..26 and AC-MG-24. The floor
# fails closed when git is unreachable and a stamp exists, the release exemption covers only the paths a recorded release
# names (and only version-shaped values), a real pass has a minimal structure, the seal's cap check is bounded, the code
# definition's carve-outs are narrow, the default readiness JSON carries the verdict, the engine's removals and the suite root
# are hardened, git launches stay under their ceilings, and the guard reads the verb through a bare flag. Own sidecar
# (.quality-floor3-cases.json); throw-away repos under an isolated HOME.
pj_t218() {
echo "== T218 (2.25.0): the floor reviewed -- fail closed without git, the exemption scoped to the recorded release, real passes with a structure, a bounded cap =="
T218=$(pyin "$KIT" < "$KIT/tests/blocks/t218_1.py"
)
case "$T218" in
  OK*) PASS=$((PASS+1)); echo "  ok   the floor reviewed: git unreachable fails closed, the ritual exemption is recorded and shape-limited, CRLF, report structure, the bounded cap, narrow carve-outs, verdict in the default JSON, hardened removal, git-launch ceilings, the guard verb position (AC-QF-18..26, AC-MG-24): $T218";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T218";;
esac
}
pj_unit T218 pj_t218

# T219 (2.25.0): the second real passes over the quality floor (ADR-070 amendment of 2026-12-02, round 2). AC-QF-27..35. The
# release record is bounded (document / manifest / facts shapes only) and bound to the bytes the release step wrote, readiness lists
# it while it excuses a path, the config is code, an omitted --reported is not a pass, the footprint is anchored, the cap-only mode
# is a hidden flag, the cap child's wait is configurable, and the ritual refuses on a failed reset. Own sidecar
# (.quality-floor4-cases.json); throw-away repos under an isolated HOME.
pj_t219() {
echo "== T219 (2.25.0): the floor after the second passes -- a bounded, byte-bound release record, the config is code, anchored footprint, hidden cap flag =="
T219=$(pyin "$KIT" < "$KIT/tests/blocks/t219_1.py"
)
case "$T219" in
  OK*) PASS=$((PASS+1)); echo "  ok   the floor after the second passes: bounded and byte-bound release record, visible excuse, config as code, omitted --reported, anchored footprint, hidden cap flag, configurable cap wait, release reset checked (AC-QF-27..35): $T219";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T219";;
esac
}
pj_unit T219 pj_t219

# T220 (2.25.0): the third real passes over the quality floor (ADR-070 amendment of 2026-12-02, round 3). AC-QF-36..48. The floor and
# ADR-069's signal 1 read the index flags (assume-unchanged, skip-worktree) and the source files `.git/info/exclude` hides, an open
# release excuse counts in the readiness verdict, a same-version re-record cannot re-bless, and the narrow carve-outs are narrower.
# Own sidecar (.quality-floor5-cases.json); throw-away repos under an isolated HOME; own temp dirs, so it runs as a unit.
pj_t220() {
echo "== T220 (2.25.0): the floor after the third passes -- index flags and info/exclude read, the excuse in the verdict, no re-bless =="
T220=$(pyin "$KIT" < "$KIT/tests/blocks/t220_1.py"
)
case "$T220" in
  OK*) PASS=$((PASS+1)); echo "  ok   the floor after the third passes: skip-worktree and assume-unchanged edits and info/exclude source are seen, one ls-files launch, the release excuse is in the verdict, a re-record cannot re-bless, exact tmp footprint, duplicate-key refusal, narrow .uscha carve-out, invalid cap timeout named, realpath once per caller (AC-QF-36..48): $T220";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T220";;
esac
}
pj_unit T220 pj_t220

# T221 (2.25.0): the fourth real passes over the quality floor (ADR-070 amendment of 2026-12-02, round 4). AC-QF-49..58. The floor and
# ADR-069's signal 1 stop depending on what git is CONFIGURED to see: one hardened git entry point, the engine's own untracked listing
# (only a COMMITTED .gitignore hides a file), nested repos looked into, one definition of code, hashes without filters, sparse-aware
# stamps, and the small findings of round 4. Own sidecar (.quality-floor6-cases.json); throw-away repos under an isolated HOME; own
# temp dirs, so it runs as a unit.
pj_t221() {
echo "== T221 (2.25.0): the floor after the fourth passes -- hardened git, the engine's own untracked listing, one definition of code =="
T221=$(pyin "$KIT" < "$KIT/tests/blocks/t221_1.py"
)
case "$T221" in
  OK*) PASS=$((PASS+1)); echo "  ok   the floor after the fourth passes: config-hidden, locally ignored and nested-repo files are seen, only the committed .gitignore hides, one code predicate, hashes without filters, sparse checkout, redirects/replace refs/submodule ignore, git launches within budget, the small findings (AC-QF-49..58): $T221";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T221";;
esac
}
pj_unit T221 pj_t221

# Barrier: every post-teardown unit has counted before the acceptance emitter reads $FAIL
# and before RESULT is printed (ADR-053).
pj_collect
pj_finish
# pj_finish dropped the parallel INT/TERM handlers: put the plain ones back, so a signal after the barrier still cleans the root
trap 'exit 130' INT
trap 'exit 143' TERM

# T222 (2.25.2): AC-TM-04 -- a block run ALONE (outside this script) leaves nothing in the system temp. A static scan of every block (a
# temp creator is covered by _harness or the prelude before its first call, with teeth on mutated copies) plus three tiny probes run alone
# with TEMP / TMP / TMPDIR at an empty directory and the suite's markers unset. Seconds, and it re-runs no real block. Before T217.
echo "== T222 (2.25.2): every block is covered before its first temp dir; probes run alone leave nothing =="
T222=$("$PY" - "$KIT" < "$KIT/tests/blocks/t222_1.py")
case "$T222" in
  OK*) PASS=$((PASS+1)); echo "  ok   blocks are covered before their first temp dir and probes run alone leave nothing in the system temp (AC-TM-04): $T222";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T222";;
esac

# T223 (2.25.3): hygiene batch -- signal 2 excuses the ritual's own commits, nested .gitignore files are honoured, the footprint skip is
# anchored in every caller. AC-MG-25, AC-MG-26, AC-SEC-32. Own sidecar; a plain block (a few seconds). Before T217.
echo "== T223 (2.25.3): signal 2 and the ritual, nested .gitignore, anchored footprint skip =="
T223=$("$PY" - "$KIT" < "$KIT/tests/blocks/t223_1.py")
case "$T223" in
  OK*) PASS=$((PASS+1)); echo "  ok   signal 2 excuses the release bump and the ledger commit, nested .gitignore is honoured, the footprint skip is anchored (AC-MG-25, AC-MG-26, AC-SEC-32): $T223";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T223";;
esac

# T224 (2.25.3): every engine verb that makes a temp dir leaves TEMP / TMP / TMPDIR empty (security-scan, cleanroom, golden-coverage,
# model-check, doctor's hook probe), and doctor reports stale uscha-* entries in the system temp. AC-TM-07, AC-TM-08. Before T217.
echo "== T224 (2.25.3): engine temp hygiene, measured per verb; doctor's stale-temp advisory =="
T224=$("$PY" - "$KIT" < "$KIT/tests/blocks/t224_1.py")
case "$T224" in
  OK*) PASS=$((PASS+1)); echo "  ok   the engine verbs that make temp dirs leave none, doctor names stale uscha-* entries and deletes nothing (AC-TM-07, AC-TM-08): $T224";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T224";;
esac

# T225 (2.26.0): a step stamped red from a failed test-run no longer blocks the seal once a later green run on the SAME code exists (ADR-070
# amendment of 2.26.0, decision 2.3). AC-QF-59, AC-QF-60. Own sidecar; throw-away repos under an isolated HOME; a plain block. Before T217.
echo "== T225 (2.26.0): a stale red step is superseded by a later green run on the same code, and by nothing else =="
T225=$("$PY" - "$KIT" < "$KIT/tests/blocks/t225_1.py")
case "$T225" in
  OK*) PASS=$((PASS+1)); echo "  ok   the 2.25.3 scenario seals, other code / a later red run / a red claim / a failing snapshot stay red and name their source (AC-QF-59, AC-QF-60): $T225";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T225";;
esac

# T226 (2.26.0): no block or tool launches a bare "bash" / "sh" through PATH (on Windows that can be WSL, not Git Bash) -- an AST check over
# tests/blocks/*.py and tools/*.py with an escape-hatch comment, and mutation teeth. AC-SM-31. UNMEASURED from an extracted kit (tools/ is
# at the repo root). Own sidecar; a few seconds. Before T217.
echo "== T226 (2.26.0): no bare bash/sh launch in the suite's Python or the tools =="
T226=$("$PY" - "$KIT" < "$KIT/tests/blocks/t226_1.py")
case "$T226" in
  OK*) PASS=$((PASS+1)); echo "  ok   a bare bash/sh launch is found by AST, fixture strings and resolved paths are not, the hatch needs a reason (AC-SM-31): $T226";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T226";;
esac

# T227 (2.26.0): the residuals of the older rounds that had no pin -- the committed .gitignore matcher reads POSIX bracket classes (compared with git),
# the origin dirt check and the footprint predicate in a subdirectory / with a link / with a custom ledger name, and the published claims do not drift
# back to macOS. AC-QF-61, AC-MG-30, AC-SM-32. Own sidecar; throw-away repos; a plain block. Before T217.
echo "== T227 (2.26.0): POSIX classes in the matcher, the origin dirt check pins, published claims =="
T227=$("$PY" - "$KIT" < "$KIT/tests/blocks/t227_1.py")
case "$T227" in
  OK*) PASS=$((PASS+1)); echo "  ok   the matcher lists what git lists over POSIX classes, the footprint pins hold, the published claims name no macOS support (AC-QF-61, AC-MG-30, AC-SM-32): $T227";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T227";;
esac

# T228 (2.27.0): exec-view, the executive acceptance view (ADR-072). AC-EX-01..09 (08/09: ADR-074). Own sidecar (.exec-view-cases.json); real throw-away
# git repos with their own ACCEPTANCE.md, report, config and ledger; a plain block like T227, before T217.
echo "== T228 (2.27.0): exec-view derives the executive acceptance view from the acceptance file, the report and the ledger =="
T228=$("$PY" - "$KIT" < "$KIT/tests/blocks/t228_1.py")
case "$T228" in
  OK*) PASS=$((PASS+1)); echo "  ok   exec-view: five statuses, a project-owned validated grouping, null and UNMEASURED never invented, read-only, documented, the readiness reasons and the evidence freshness the deck reads (AC-EX-01..09): $T228";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T228";;
esac

# T229 (2.28.0): static-run, static evidence is WITNESSED (ADR-073). AC-SR-01..63. Own sidecar (.static-run-cases.json); real throw-away
# git repos with a commit, a config and an initialised ledger; stand-in analyzers (Python scripts that write a known report), so neither
# SpotBugs nor ruff is needed. A plain block like T228, before T217.
echo "== T229 (2.28.0): static-run runs the declared analyzers and the gate honors only the reports that run wrote =="
T229=$("$PY" - "$KIT" < "$KIT/tests/blocks/t229_1.py")
case "$T229" in
  OK*) PASS=$((PASS+1)); echo "  ok   static-run: every command runs, a report is born or it is not, the status comes from the born reports, the gate honors only a run at the current tree, ingest-gate no longer gates, doctor names the gap, the README documents it (AC-SR-01..63): $T229";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T229";;
esac

# T230 (ADR-074): the executive acceptance deck. A fixed-template skill (uscha-exec-deck) renders the four exec-view datasets into one
# self-contained HTML deck. Own sidecar (.exec-deck-cases.json); the renderer runs over fixture datasets with known values and, for the
# dirty cases, over a real exec-view output. AC-ED-11 reads the repo root (tools/, SYSTEM-FACTS.json): None = UNMEASURED from an extracted
# kit. A plain block like T229, before T217.
echo "== T230 (ADR-074): uscha-exec-deck renders the exec-view datasets into a deterministic, offline, escaped, bilingual deck =="
T230=$("$PY" - "$KIT" < "$KIT/tests/blocks/t230_1.py")
case "$T230" in
  OK*) PASS=$((PASS+1)); echo "  ok   exec-deck: byte-identical, zero external resources, every figure from the datasets, escaped, the draft band, readiness always present, 12 per slide, en/es, not measured never invented, stdlib only, ten skills registered (AC-ED-01..11): $T230";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T230";;
esac

# T231 (ADR-075): model-check --fetch-tlc makes the pinned TLC jar reachable on a client install; `--run` finds it at the default path and
# `doctor` names the fix. AC-TF-01..12. Own sidecar (.tlc-fetch-cases.json); the suite NEVER reaches the network: the fetch cases inject an
# opener, the CLI cases run only where the jar is already present or the destination cannot be made. A plain block like T229, before T217.
echo "== T231 (ADR-075): model-check --fetch-tlc fetches the pinned jar safely, --run finds it, doctor names the fix =="
T231=$("$PY" - "$KIT" < "$KIT/tests/blocks/t231_1.py")
case "$T231" in
  OK*) PASS=$((PASS+1)); echo "  ok   tlc-fetch: one pinned https entry point, verify-then-rename, zero files on any failure, the 64 MB cap, https-only redirects, the lookup order, the doctor row, no network in the suite, documented (AC-TF-01..12): $T231";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T231";;
esac

# T232 (ADR-076): the release ritual measures what broke the 2.28.0 tag. AC-KL-01..10. Own sidecar (.ritual-limits-cases.json). tools/release.py is
# imported as a module and pointed at throw-away repos whose suite and model-check are stand-ins, so the block NEVER runs a nested suite or TLC;
# the engine cases run over temp repos. AC-KL-01 reads the cost T229 wrote moments before (a plain block, after T229). Cases that read the repo root
# (tools/, docs/) are None = UNMEASURED from an extracted kit. A plain block like T229, before T217.
echo "== T232 (ADR-076): the ritual runs the static step, a py3.8 suite and the model-check ci tier before X; T229 is cheaper; model-check --manifest =="
T232=$("$PY" - "$KIT" < "$KIT/tests/blocks/t232_1.py")
case "$T232" in
  OK*) PASS=$((PASS+1)); echo "  ok   ritual-limits: T229 costs 30% fewer engine calls, I10 static step, 55-minute wait, StaticHolds in the wide model, model-check --manifest, I11 py3.8 suite and I12 ci tier in preflight, the two skips (AC-KL-01..10): $T232";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T232";;
esac

# T233 (ADR-077): review precision over time. AC-PR-01..10. Own sidecar (.review-precision-cases.json). Fixture ledgers are built by the engine's own
# verbs (init, review-start, log-step with real --findings reports, release-bump); the block sleeps 1.1 s after each release-bump (the timestamps have a
# one-second grain). A plain block, after T232, before T217.
echo "== T233 (ADR-077): log-step --rejected-ids, the review-precision verb, the advisory readiness line =="
T233=$("$PY" - "$KIT" < "$KIT/tests/blocks/t233_1.py")
case "$T233" in
  OK*) PASS=$((PASS+1)); echo "  ok   review-precision: --rejected-ids against the report, the count rule, rejected_ids on every reported pass, the debt rule, precision vs action rate per tool and per release, only the qa_tools_order tools, read-only, no score moves (AC-PR-01..10): $T233";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T233";;
esac

# T234 (ADR-078): architecture fitness is witnessed. AC-AF-01..11. Own sidecar (.arch-fitness-cases.json). The architecture commands are tiny Python scripts
# run through the suite's interpreter (exit 0, exit 1, a sleep past a short timeout, a command that does not exist), over temp git repos with the real
# engine's ledger. AC-AF-11 reads REFERENCE.md. A plain block, after T233, before T217.
echo "== T234 (ADR-078): arch-run witnesses the declared architecture commands; broken caps and blocks, absent or stale blocks pr-ready =="
T234=$("$PY" - "$KIT" < "$KIT/tests/blocks/t234_1.py")
case "$T234" in
  OK*) PASS=$((PASS+1)); echo "  ok   arch-fitness: commands run in order, HOLDS/BROKEN/UNMEASURED and exit 0/1/2, the log outside the ledger, a broken boundary caps and blocks, absent / stale blocks pr-ready, a later HOLDS clears it, the readiness line, documented (AC-AF-01..11): $T234";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T234";;
esac

# T235 (ADR-079, ADR-080, ADR-087): the skills are evaluated. AC-SE-01..16, AC-KC-05, AC-KC-06. Own sidecar (.skills-eval-cases.json). The static layer reads every SKILL.md against the engine's real parser;
# the behavioural layer of tools/skills-eval.py is driven here ONLY through a fake `claude` on PATH that the block writes into its own temp dir, so the suite spends no
# tokens. AC-SE-12 reads docs/skills-eval/results/ (repo tree) and stays red until the owner records a baseline. A plain block, after T234, before T217.
echo "== T235 (ADR-079): every engine command a skill cites parses, every skill keeps its rule anchors, the behavioural layer scores and names a regression =="
T235=$("$PY" - "$KIT" < "$KIT/tests/blocks/t235_1.py")
case "$T235" in
  OK*) PASS=$((PASS+1)); echo "  ok   skills-eval: cited verbs and flags parse, rule anchors, ten scenarios k=3 in fresh copies, graded by files and ledger, result files, regression / drift / other model, UNMEASURED never a failure, no CI or ritual use, a baseline recorded, the security scenario passes a run that silences nothing and fails a self-written exception, the review-tier scenario passes the tools of the tier and fails any other, both against the real engine, the closing-phase scenario passes a run that records readiness, ticks the measured box, leaves the narrated one and says nothing measured it (AC-SE-01..16, AC-KC-05, AC-KC-06): $T235";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T235";;
esac

# T236 (ADR-083): one definition of changed code. AC-OC-01..10. Own sidecar (.one-code-change-cases.json). Eight throw-away repos (a real git, the real verbs,
# passes of the three floor tools, a stand-in analyzer), copied per case and read in the work tree and in a clean clone; each RED case names the model tooth it
# replays. AC-OC-10 reads the repo tree (tools/model-check.py, docs/one-code-change). A plain block, after T235, before T217.
echo "== T236 (ADR-083): the seal, the merge gate and the static run give one answer to 'did the code change since the last pass?' =="
T236=$("$PY" - "$KIT" < "$KIT/tests/blocks/t236_1.py")
case "$T236" in
  OK*) PASS=$((PASS+1)); echo "  ok   one code change: a recorded bump and a new file committed as it was read ask for no review, an edit / a file out of git / a removal undone / an unrecorded bump are red in both gates, a moved submodule pointer and a hidden deletion red in the merge gate, a seen removal agrees with a clean clone, static as the floor, SameTool within the scope handed, records without the marks as 2.29.0, the readiness line, git launches, the model (AC-OC-01..10): $T236";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T236";;
esac

# T237 (ADR-084): problems of the environment are recorded. AC-EV-01..10. Own sidecar (.environment-problems-cases.json). Throw-away git projects copied per case under an
# isolated HOME; every case goes through the real CLI from a shell that carries the agent marker (the verb is not a human act). Fake secrets are built by concatenation.
# AC-EV-10 reads the shipped SKILL.md and REFERENCE.md. A plain block, after T236, before T217.
echo "== T237 (ADR-084): an agent records a problem of the environment and what it left unverified; readiness lists it, nothing blocks =="
T237=$("$PY" - "$KIT" < "$KIT/tests/blocks/t237_1.py")
case "$T237" in
  OK*) PASS=$((PASS+1)); echo "  ok   environment-problem: a report and its close, the refusals, secret shapes refused without echoing them, plain sentences accepted, one row per open title, readiness lists the open ones and nothing else moves, exec-view carries none, SKILL.md and REFERENCE.md say so: $T237";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T237";;
esac

# T238 (ADR-085): reverse discovery asks for the rules nobody wrote down. AC-UR-01..07. Own sidecar (.unwritten-rules-cases.json). AC-UR-01..05 read the shipped SKILL.md; AC-UR-06
# replays the grader of the `reverse-discovery-a` scenario over throw-away copies of its fixture with a fake agent; AC-UR-07 runs the real engine over the fixture. A plain block, after T237, before T217.
echo "== T238 (ADR-085): the skill asks three questions, sorts each rule, records the code that contradicts it; the scenario's grader tells a run that does from one that does not =="
T238=$("$PY" - "$KIT" < "$KIT/tests/blocks/t238_1.py")
case "$T238" in
  OK*) PASS=$((PASS+1)); echo "  ok   unwritten rules: the three questions one at a time, each rule sorted into CONSTITUTION.md or RUBRIC.md, the exact sentence shown first and an existing document extended, a contradiction recorded as a narrated observation with its file and never judged, an unanswered question left open; the grader of reverse-discovery-a with a fake agent, the real engine leaving the observation uncurated: $T238";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T238";;
esac

# T239 (ADR-086): `readiness` lists the rules of CONSTITUTION.md that no measured criterion covers. AC-UT-01..10. Own sidecar (.rules-without-test-cases.json). Criteria are measured with
# smoke-ingest on a throw-away project (a green report on one repo, a red one on the other); AC-UT-08 runs the real `init`; AC-UT-09 reads this repo's CONSTITUTION.md and ACCEPTANCE.md (UNMEASURED from an
# extracted kit). A plain block, after T238, before T217.
echo "== T239 (ADR-086): readiness classes each rule of CONSTITUTION.md as tested, failing, unmeasured, no test or not testable, and counts the rules with no id =="
T239=$("$PY" - "$KIT" < "$KIT/tests/blocks/t239_1.py")
case "$T239" in
  OK*) PASS=$((PASS+1)); echo "  ok   rules without a test: named + measured green/red/never = tested/failing/unmeasured with the worst answer winning, no criterion = no test (a test file, prose, a fence or a comment do not count), a not-testable mark with its reason and an agent mark confirmed, the checkbox rules with no id counted, one block in the text and in --json and nothing without the file, score/caps/exit codes unchanged, the template with unique ids and the real init leaving a file alone, this repo's own rules all linked: $T239";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T239";;
esac

# T240 (ADR-088): Codex loads what was installed, and an approval is a file. AC-LD-01..10. Own sidecar (.codex-install-cases.json). Every install, uninstall and doctor runs over a throw-away HOME
# with a `codex` stand-in on PATH that must never run; the command `golden-diff` prints is executed on a throw-away capture. A plain block, after T239, before T217.
echo "== T240 (ADR-088): install --target codex writes where Codex reads, doctor names any other copy it would load, the skills find the engine there, an approval is a file =="
T240=$("$PY" - "$KIT" < "$KIT/tests/blocks/t240_1.py")
case "$T240" in
  OK*) PASS=$((PASS+1)); echo "  ok   codex: ten skills in .agents/skills shared with pi, the old plugin retired only when proven and put back by any failure, an old copy a WARN with its path, version and command, the Codex home never written, the engine found there by every skill, how a human approves in Phase 4 and in golden-diff, when to initialise, init saying it declared no repo: $T240";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T240";;
esac

# T217 (2.25.0): AC-TM-01 -- the run left nothing outside its root. Runs after the last barrier, in the main shell, while the
# root still exists (the EXIT trap removes it after RESULT).
echo "== T217 (2.25.0): the suite left nothing in the system temp outside its run root =="
T217=$("$PY" - "$KIT" < "$KIT/tests/blocks/t217_1.py")
case "$T217" in
  OK*) PASS=$((PASS+1)); echo "  ok   no uscha-*, pf4-* or tmp.* directory appeared in the system temp during the run (AC-TM-01): $T217";;
  *)   FAIL=$((FAIL+1)); echo "  FAIL $T217";;
esac

# ---------------------------------------------------------------------------- #
# ACCEPTANCE EMISSION (kit 1.44.0) — uscha applied to itself.
# Runs the repo's own ACCEPTANCE.md criteria and writes the JUnit report the engine
# ingests. The evidence is captured BY EXECUTION here: nothing is hand-written, and a
# failing criterion is emitted as a <failure>, never quietly omitted. Additive only —
# it never changes the suite's PASS/FAIL or its exit code.
# ---------------------------------------------------------------------------- #
USCHA_ACC_OUT="$ROOT/reports/junit"   # raiz: NO entra al paquete npm (files: uscha-kit/)
mkdir -p "$USCHA_ACC_OUT"
ROOT="$ROOT" KIT="$KIT" ACC_OUT="$USCHA_ACC_OUT" SMOKE_FAIL="$FAIL" "$PY" < "$KIT/tests/blocks/acceptance__PYACC.py" || true

echo ""
printf 'RESULT: %s ok · %s fail\n' "$PASS" "$FAIL"
# The exit code must reflect EVERY counted failure. SMOKE_STATUS is frozen at the teardown, so a
# FAIL counted after it (T163 onward, and the parallel units collected before the acceptance
# emitter) printed in RESULT yet left the process exit 0 -- and a CI job judges by exit code.
if [ "$FAIL" -ne 0 ] && [ "${SMOKE_STATUS:-0}" -eq 0 ]; then SMOKE_STATUS=1; fi
exit "${SMOKE_STATUS:-0}"
