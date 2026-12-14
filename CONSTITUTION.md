# CONSTITUTION.md — project invariants (uscha)

The layer **above the ADRs**. It records what **no ADR or SPEC may violate**, whatever
trade-off wins. An ADR *chooses* between alternatives; the CONSTITUTION *forbids*.

> Truth hierarchy: **SPEC** = what must happen · **ADR** = why this shape ·
> **CONSTITUTION** = what is never acceptable.

A violation is a **BLOCKER** finding (non-negotiable): record it with
`qa_ledger.py flag-blocker --kind constitution`; once recorded it blocks convergence and caps
readiness until a human `--resolve`s it.

## Invariants

- **INV-CANON-01 — The canonical source of the kit is `uscha-kit/`.** Zips and doc snapshots in
  Downloads are builds; in any conflict, this repo wins.
  (not testable: it says which copy wins in a conflict, and a person applies it) (origin: agent, confirmed: 2026-12-13)

- **INV-TRUTH-01 — No document may claim what the engine does not do.** Every claim in `docs/`
  must be backed by what `qa_ledger.py` actually does. Under-claim, then wire, then re-claim.

- **INV-TWIN-01 — The twins travel together.** The skill tree is one
  (`uscha-kit/.claude/skills/`, read by both the Claude and the Codex manifest; the Codex mirror
  `uscha-kit/skills/` was removed in 2.21.0); every ES document under `docs/` has its `-EN` twin. An edit to one demands the
  equivalent edit to the other.

- **INV-ANON-01 — Zero references to clients or private projects.** What ships is generic
  (`backend-api`/`mobile-app`). No real client or project name in the kit or the docs.

- **INV-SMOKE-01 — Every engine change carries a green smoke.** `bash uscha-kit/tests/smoke-engine.sh`
  must exit 0 before any change to `qa_ledger.py` is committed; new behavior adds its check in the
  same change.

- **INV-VERSION-01 — The six version surfaces agree.** `uscha-kit/VERSION`,
  `uscha-kit/uscha.config.json`, both
  `plugin.json`, `marketplace.json` and `package.json` carry the same version, with a matching
  `CHANGELOG-<version>.md`, in the same commit.

- **INV-GOLDEN-01 — Never author or rename a `.approved`.** The approved golden is the one
  artifact the agent is mechanically forbidden from creating; the `PreToolUse` hook enforces it on the
  FILE PATH a call names (best-effort: it reads paths, not the text of code that mentions the suffix).

- **INV-MODEL-01 — The engine stays model-agnostic.** `qa_ledger.py` never reads tokens, model
  names or vendor telemetry. A model's judgment enters only through a JSON contract, in an
  adapter, never in the engine.

- **INV-RISK-01 — A declared risk level is never inert.** If `risk_profile` is set in config, the
  engine MUST read it and apply its expansion (required tools, caps, required golden), or fail
  loud on an unknown value. A declared risk level that changes nothing is a broken methodology —
  a convention masquerading as a method. *(This invariant is the lesson of the field
  retrospective that motivated ADR-001 and ADR-002.)*

- **INV-RIGOR-02 — Rigor is a one-way ratchet.** The human may always force MORE rigor (full
  path over fast-path); no human, agent or flag may ever force LESS (an `ALLOW` over a measured
  `DENY`, a skipped gate, a lowered cap at run time). Anything that weakens a control is a
  config change reviewed like code — never a runtime override. *(Introduced with ADR-003:
  without this asymmetry, a fast path is a backdoor with paperwork.)*

- **INV-CURATION-01 — No candidate behavior reaches the forward flow without a human verdict.**
  A spec candidate extracted from a legacy system — whatever its evidence or confidence — is
  quarantined until a human records `preserve`, `fix` or `undefined` in the behavior ledger,
  each verdict backed by its ADR. The gate is measured by the engine, fail-closed: no verdict,
  no promotion; a malformed ledger blocks, it never degrades to "no verdicts". *(Introduced
  with ADR-009: extraction without judgment fossilizes bugs as features — the agent may author
  candidates, only the human may promote them.)*

- **INV-ADVISORY-01 — An advisory-class judgment can never gate.** Any dimension, signal or
  finding whose source is an LLM judgment (semantic similarity, suggested verdicts, inferred
  intent) carries `class: advisory` and the gate/readiness machinery REFUSES to register it
  as blocking — attempting it is an error, not a configuration. Facts block; guesses advise;
  and the boundary is enforced by the engine, not by convention. *(Introduced with ADR-014;
  the INV-GOLDEN-01 lesson applied to judgment itself.)*

- **INV-SECRET-01 — The engine never keeps a secret it finds.** A scanner report may carry the
  plaintext secret (gitleaks puts it in `region.snippet.text`); the engine redacts it on read and never
  writes it to the ledger, stdout, stderr or any file it produces. Fingerprints use a salted, slow hash of
  the secret (scrypt), never the secret. *(Introduced with ADR-068; the hash made salted and slow in 2.22.0.)*

- **INV-SECRET-02 — A secret found on the branch blocks the PR, and silencing it leaves a visible trace.**
  Whatever `security.mode` says, `pr-gate` refuses while a secret finding on the branch is neither fixed nor
  covered by an unexpired exception, and while the scan is stale or absent; a secret survives a renamed or broken
  scanner until a measured secret scan clears it. What this does NOT claim: local
  enforcement cannot prove who wrote an exception entry (`origin: human` and `confirmed` are markers an entry
  carries, not proof), so an agent can write one. What it claims is the trace: every exception silencing a
  finding, and every change on the branch to the security configuration (the `security` block, the exceptions
  file, `.gitleaksignore`, `.gitleaks.toml`, `.osv-scanner.toml` / `osv-scanner.toml`), is named in the `pr-gate` output and in the PR
  message the guard asks for. The human reviewer of the PR is the check that is out of the agent's reach.
  *(Introduced with ADR-068; rewritten to claim exactly this in 2.22.0.)*

- **INV-METHOD-01 — The agent does not leave the method without an exit a human confirmed; every drift from
  the method is measured and visible.** *(Introduced with ADR-069, decided 2026-11-30; enforced since 2.23.0.
  What enforces it: `drift` measures the signals, the Claude Code `Stop` hook stops the first attempt to end a turn over
  blocking drift and the engine records `drift_ignored` on the second, `method-exit` needs a human's confirmation to
  suspend that block, and a PreToolUse hook plus the engine keep the agent from confirming its own exit. Best-effort and
  text-based, like the other guards: it makes the silent exit a recorded, visible act; it is not a sandbox, and it
  advises only, outside Claude Code.)*

- **INV-QUALITY-01 — Nothing is declared complete unless the three quality tools reviewed the final code; the
  project cannot lower that floor, only a human-confirmed exception can.** *(Introduced with ADR-070, decided
  2026-12-01; enforced since 2.25.0. What enforces it: at completion -- `readiness` READY, a `check-terminado` seal, `pr-gate`
  pr-ready -- the engine asks for a real pass (witnessed, with a `--findings` report born in the review window) of
  `code-review`, `judgment-day` and `improve` over the final code, a last witnessed `test-run` that is green and ran on that
  code, and no active cap; a code commit after a pass invalidates it, by the floor's own definition, which no config widens;
  an exception is per tool, needs a human's confirmation from their own terminal (the engine refuses it in an agent's shell
  and the PreToolUse guard is the second layer) and a code commit invalidates it like a pass. It raises the cost of a fake
  report, not its possibility: the hashed report a human can open is the check out of the agent's reach.)*
