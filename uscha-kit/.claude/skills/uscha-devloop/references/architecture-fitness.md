<!-- Loaded on demand from SKILL.md (progressive disclosure, ADR-082).
     The section below is moved verbatim from SKILL.md; read it in full. -->

## Architecture fitness (ADR-078) -- only when the project declares `architecture_commands`

**Architecture fitness (ADR-078).** A project that wants its module boundaries to be a gate declares the
commands that check them (`repos[].architecture_commands`: ArchUnit through the test runner,
import-linter, dependency-cruiser -- `REFERENCE.md` has an example per stack). Run `arch-run` beside
`static-run`, after every code change:

```bash
python3 $QL arch-run --repo <REPO>
# every declared command runs, in order, whatever the earlier ones exit. Exit 0 HOLDS, 1 BROKEN
# (names the command; caps readiness at 65 and blocks converged and pr-ready until a later run
# HOLDS), 2 UNMEASURED (a command timed out or could not start) or nothing declared. The output is
# in .uscha/arch/AR-<n>.log, never in the ledger.
```

A declared check with no run, an UNMEASURED run or a run the code has moved past is stale and blocks
`pr-ready` too. A repo that declares nothing reads `architecture: not declared`: say so, do not run an
architecture tool by hand and call it evidence.
