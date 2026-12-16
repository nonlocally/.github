# .github

Organization-level configuration, governing principles, and shared CI conventions for **[nonlocally](https://github.com/nonlocally)**.

## Core Architecture: Two-Pillar Layer 1 TCB & Proof-Carrying Code

All formal science, engineering, knowledge-graph, and research-market repositories across `nonlocally` follow the architecture specified in [`AGENTS.md`](AGENTS.md):

- **Two-Pillar Layer 1 TCB:** Validated, externally tested executable code (`externally_validated` / named `TRUSTED-FFI` boundaries) paired with machine-checked Lean 4 Locked Foundation Bundles (`kernel_verified`, rooted in `Axiomatic-AI/AxQMLib` → `Englund-Garage/axiomatic-world-model`, zero `sorry`, per-theorem `#print axioms ⊆ {propext, Classical.choice, Quot.sound}`).
- **Loopholes #1–#4 Defense Stack:** Non-vacuity & division/regime guards with zero ad-hoc formula `def`s (#1); cross-bundle validity-regime metadata & intersection checks (#2); domain-completeness checklists with reasoned waivers & external parity (#3); strict `CODEOWNERS`-locked Layer 1 vs. Layer 2–3 separation (#4).
- **Canonical `neo4j-shared` Indexing:** Strict shared-schema reuse (`:MathObject`, `:LeanDeclaration`, `:Parameter`; `:DERIVES_FROM`, `:BRIDGES_TO`, `:REALIZES`, `:VERIFIED_BY`, `:HAS_PARAMETER`, `:DEPENDS_ON`), staged write-audit-publish with 100% parameterized Cypher and exact-identity rollback, and certificate/test-gated verification status (`kernel_verified` / `externally_validated` / `unverified`).

## Org Defaults

- [`profile/README.md`](profile/README.md) — public organization profile rendered at [github.com/nonlocally](https://github.com/nonlocally).
- [`AGENTS.md`](AGENTS.md) & [`CLAUDE.md`](CLAUDE.md) — canonical org-wide agent governance and quick reference.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) & [`PULL_REQUEST_TEMPLATE.md`](PULL_REQUEST_TEMPLATE.md) — shared PR review rubric and checklists.
- [`docs/org-gates.md`](docs/org-gates.md) — shared PR convention gates (`actions/org-gates`).

To change what visitors see on the organization page, update `profile/README.md` via pull request.
