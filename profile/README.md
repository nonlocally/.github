<a href="https://nonlocally.org"><img src="https://raw.githubusercontent.com/nonlocally/.github/main/profile/logo-research.svg" alt="nonlocally research" width="240"></a>

## Core Architecture: Trusted Computing Base (TCB) & Proof-Carrying Code

Formal science, engineering, knowledge-graph, and research-market repositories across **nonlocally** (`research.nonlocally.org` / `market.nonlocally.org`) follow a **Two-Pillar Layer 1 Trusted Computing Base (TCB)** and **Proof-Carrying Code** architecture:

- **Two-Pillar Layer 1 TCB:**
  1. **Validated, Externally Tested Executable Code (`externally_validated`):** Scientific and engineering software, reference simulators, and physical/empirical test harnesses verified against independent test suites, reference solvers, and falsification checks — never circular self-tests. Where empirical or simulator checks interface with Lean contracts, they enter as explicitly named `@[extern]` `TRUSTED-FFI` boundaries recorded per result outside the three-axiom Lean kernel guarantee.
  2. **Machine-Checked Lean 4 Locked Foundation Bundles (`kernel_verified`):** Derived physical and engineering quantities bundled as `specialUnitaryGroup`-style Lean `structure`s/`Subtype`s with derivation proofs rooted in `Axiomatic-AI/AxQMLib` → `Englund-Garage/axiomatic-world-model` (plus pinned `Physlib` / `Mathlib` as applicable), checked per theorem for zero `sorry` and standard axioms `[propext, Classical.choice, Quot.sound]` only.
- **Loopholes #1–#4 Defense Stack:** Non-vacuity witnesses and division/regime guards (no ad-hoc un-derived formula `def`s); explicit cross-bundle validity-regime metadata and intersection checks; domain-completeness checklists with reasoned waivers and external simulator/test parity; and strict separation between `CODEOWNERS`-locked Layer 1 TCB modules and fast-moving Layer 2–3 consumers, experiments, and untrusted search/LLM agents.
- **Canonical Knowledge-Graph Indexing (`neo4j-shared`):** Verified declarations, objects, and parameters are indexed via staged write-audit-publish pipelines reusing the shared schema (`:MathObject`, `:LeanDeclaration`, `:Parameter`; `:DERIVES_FROM`, `:BRIDGES_TO`, `:REALIZES`, `:VERIFIED_BY`, `:HAS_PARAMETER`, `:DEPENDS_ON`) with certificate/test-gated status (`kernel_verified`, `externally_validated`, else explicitly `unverified`).

See [`AGENTS.md`](https://github.com/nonlocally/.github/blob/main/AGENTS.md) for full org-wide governance and [`CONTRIBUTING.md`](https://github.com/nonlocally/.github/blob/main/CONTRIBUTING.md) for review criteria.
