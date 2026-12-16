# nonlocally — Org-Wide Claude Code Instructions (`CLAUDE.md`)

Read [`AGENTS.md`](AGENTS.md) first; it is the canonical org-wide governance document for `nonlocally`.

## Quick Reference

Every agent working in a `nonlocally` repository MUST uphold the **Two-Pillar Layer 1 TCB / Proof-Carrying Code** architecture codified in [`AGENTS.md`](AGENTS.md):

1. **Two-Pillar Layer 1 TCB:**
   - **Validated, externally tested executable code** (`externally_validated` / explicitly named `TRUSTED-FFI` boundary — independent test suites, reference simulators, falsification checks; never circular self-tests).
   - **Machine-checked Lean 4 Locked Foundation Bundles** (`kernel_verified` — `specialUnitaryGroup`-style bundled subtypes rooted in `Axiomatic-AI/AxQMLib` → `Englund-Garage/axiomatic-world-model`, plus pinned `Physlib`/`Mathlib`; per-theorem `#print axioms ⊆ {propext, Classical.choice, Quot.sound}`, zero `sorry`; reusable CI Gate E2 tracked in `#12`).
2. **Close Loopholes #1–#4:** Non-vacuity + division/regime guards & zero ad-hoc formula `def`s (#1); cross-bundle validity-regime metadata & intersection checks (#2); domain-completeness checklists with explicit reasoned waivers + external simulator/test parity (#3); `CODEOWNERS`-locked Layer 1 TCB strictly separated from Layer 2–3 consumers/bounties (#4).
3. **Canonical `neo4j-shared` Indexing:** Reuse only existing shared schema labels/edges (`:MathObject`, `:LeanDeclaration`, `:Parameter`; `:DERIVES_FROM`, `:BRIDGES_TO`, `:REALIZES`, `:VERIFIED_BY`, `:HAS_PARAMETER`, `:DEPENDS_ON`), write only via staged write-audit-publish (100% parameterized Cypher, exact-identity rollback, zero wildcard `DETACH DELETE`), and gate `:VERIFIED_BY` / `kernel_verified` / `externally_validated` strictly on certificates/external validation (otherwise `unverified`).

See [`CONTRIBUTING.md`](CONTRIBUTING.md), [`PULL_REQUEST_TEMPLATE.md`](PULL_REQUEST_TEMPLATE.md), and [`docs/org-gates.md`](docs/org-gates.md) for PR review criteria and shared CI convention gates.
