# Contributing to nonlocally

All formal science, engineering, knowledge-graph, and research-market contributions follow the **Two-Pillar Layer 1 TCB / Proof-Carrying Code** governing principle defined in [`AGENTS.md`](AGENTS.md).

## Core Requirements

- **Pillar 1 — Validated, Externally Tested Code (`externally_validated`):** Back scientific/engineering implementations with independent test suites, reference simulators, and falsification checks (never circular self-tests). Record empirical/harness checks in Lean contracts as explicitly named `@[extern]` `TRUSTED-FFI` trust boundaries outside the Lean kernel guarantee.
- **Pillar 2 — Lean 4 Locked Foundation Bundles (`kernel_verified`):** Commit pinned `lean-toolchain` and `lake-manifest.json`; verify per theorem zero `sorry` and `#print axioms ⊆ {propext, Classical.choice, Quot.sound}`. Bundle derived quantities with derivation proofs rooted in `Axiomatic-AI/AxQMLib` → `Englund-Garage/axiomatic-world-model` (and pinned `Physlib`/`Mathlib`) using the `specialUnitaryGroup` pattern (reusable Gate E2 CI enforcement tracked in [`#12`](https://github.com/nonlocally/.github/issues/12)).
- **Loopholes #1–#4 Defenses:** Include non-vacuity witnesses and division/regime guards (#1); attach validity-regime metadata and check cross-bundle intersections (#2); document domain-completeness checklists with explicit reasoned waivers and external parity tests (#3); keep `CODEOWNERS`-locked Layer 1 TCB cleanly separated from Layer 2–3 consumers/bounties (#4).
- **Canonical `neo4j-shared` Writes:** Reuse existing schema labels/edges (`:MathObject`, `:LeanDeclaration`, `:Parameter`; `:DERIVES_FROM`, `:BRIDGES_TO`, `:REALIZES`, `:VERIFIED_BY`, `:HAS_PARAMETER`, `:DEPENDS_ON` — zero ad-hoc custom labels), use staged write-audit-publish with 100% parameterized Cypher and exact-identity rollback (zero wildcard `DETACH DELETE`), and leave uncertified items explicitly `unverified`.

## PR Review Rubric

Reviewers must verify:
- All org convention gates ([`docs/org-gates.md`](docs/org-gates.md)) pass cleanly.
- No hardcoded secrets, personal paths, tailnet hostnames, or confidential blobs.
- Conventional commit subject lines (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
- For Lean, scientific-code, and bounty PRs: flag ad-hoc un-derived formula `def`s, ungrounded specs, dead/unconstrained value fields, vacuous proofs, missing division/regime guards, non-standard axioms, undisclosed FFI outside a named `TRUSTED-FFI` boundary, missing regime/waiver metadata, circular self-tests, or unreviewed Layer 1 TCB edits.
- For graph/schema PRs: flag ad-hoc `neo4j-shared` labels, unparameterized Cypher, wildcard `DETACH DELETE`, or uncertified `:VERIFIED_BY` / `kernel_verified` / `externally_validated` assertions.
