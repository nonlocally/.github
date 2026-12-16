# nonlocally — Org-Wide Agent Governance (`AGENTS.md`)

This document is the canonical org-wide governance reference for **Trusted Computing Base (TCB) / Proof-Carrying Code**, **Loopholes #1–#4 defenses**, and **canonical `neo4j-shared` indexing** across `nonlocally` repositories.

## 1. Two-Pillar Layer 1 Trusted Computing Base (TCB)

Formal science, engineering, knowledge-graph, and research-market repositories across `nonlocally` separate a minimal, high-assurance **Layer 1 TCB** from untrusted search, experimentation, and consumer code (**Layers 2–3**). Layer 1 rests on two explicit, complementary pillars:

1. **Pillar 1 — Validated, Externally Tested Executable Code (`externally_validated`):**
   - Scientific/engineering code, reference simulators, and physical/empirical verification harnesses validated against **independent** test suites, reference solvers, known-answer benchmarks, and falsification checks — never circular self-tests.
   - Where physical, numerical, or harness checks (e.g., geometry, FDTD/circuit spectra, numeric reproductions) interface with Lean 4 contracts or market judgments, they enter as explicitly named `@[extern]` wrappers marked **`TRUSTED-FFI`**, recorded per result as a named trust boundary outside the three-axiom Lean kernel guarantee (never hidden or conflated with kernel proofs).
2. **Pillar 2 — Machine-Checked Lean 4 Locked Foundation Bundles (`kernel_verified`):**
   - Derived physical and engineering quantities MUST be bundled inside Lean `structure`s/`Subtype`s together with their derivation proofs from pinned TCB foundations rooted in `Axiomatic-AI/AxQMLib` → `Englund-Garage/axiomatic-world-model` (plus pinned `Physlib` / `Mathlib` as applicable) — the Mathlib `specialUnitaryGroup` pattern.
   - Every kernel-checked theorem or bundle deliverable MUST pass per-theorem verification with pinned `lean-toolchain` + `lake-manifest.json`, zero `sorry`, and `#print axioms` restricted to `[propext, Classical.choice, Quot.sound]` only (mechanical reusable Gate E2 CI enforcement is tracked in [`nonlocally/.github#12`](https://github.com/nonlocally/.github/issues/12)).

External solvers, simulators, and LLM formalization agents sit outside the Lean kernel TCB: they propose candidates and witnesses, while Lean's kernel (`kernel_verified`) and/or independent external harnesses (`externally_validated` / `TRUSTED-FFI`) verify deliverables against the Work Contract (Gates B/D/E1/E2/F).

## 2. Defense Stack: Closing Loopholes #1–#4

All formal models, Lean bundles, scientific software, and graph projections must close four recurring failure modes:

- **Loophole #1 — Spec & Formula Soundness:** Provide non-vacuity witnesses (satisfiability and falsification checks); prohibit ad-hoc un-derived physics/engineering formula `def`s (Gate E2); require explicit division, domain, and constitutive-assumption guards; reject dead/unconstrained bundle value fields and vacuous/reflexive proof fields.
- **Loophole #2 — Cross-Bundle Validity-Regime Compatibility:** Record explicit validity-regime metadata (e.g., frequency/energy/temperature/linearity/discretization bounds and modeling assumptions) on every bundle or model, and perform explicit regime-intersection checks whenever composing multiple bundles.
- **Loophole #3 — Domain Completeness & External Parity:** Maintain domain-completeness checklists with explicit, reasoned waivers for omitted physical or numerical effects, paired with independent external simulator/test parity checks (never circular self-consistency tests).
- **Loophole #4 — Strict Layer 1 vs. Layer 2–3 Separation:** Lock Layer 1 TCB definitions (validated reference code and Locked Foundation Bundles) behind `CODEOWNERS` and strict review/CI gates, cleanly separated from fast-moving Layer 2–3 consumers, experiments, play-money simulations, and untrusted agent/bounty search lanes.

## 3. Canonical Knowledge-Graph Indexing (`neo4j-shared`)

Any repository exporting to, reading from, or projecting across the canonical `neo4j-shared` knowledge graph MUST enforce:

- **Strict Shared-Schema Reuse:** Reuse existing canonical labels and relationship types — `:MathObject`, `:LeanDeclaration`, `:Parameter`; `:DERIVES_FROM`, `:BRIDGES_TO`, `:REALIZES`, `:VERIFIED_BY`, `:HAS_PARAMETER`, `:DEPENDS_ON`. Do **not** introduce ad-hoc custom node labels (e.g., no custom `:LockedFoundationBundle` label).
- **Staged Write-Audit-Publish Only:** Never write directly to `neo4j-shared` from unreviewed or test runs. All mutations go through staged write-audit-publish pipelines using **100% parameterized Cypher**, exact-identity rollback (by canonical `id`/`key`), and **zero wildcard `DETACH DELETE`** statements.
- **Certificate- & Test-Gated Verification Status:** `:VERIFIED_BY` edges and `kernel_verified` / `externally_validated` status fields are emitted **only** from signed kernel certificates (passing zero-`sorry`, standard-axiom checks) or recorded independent external validation / `TRUSTED-FFI` artifacts. Unverified, partial, or uncertified items MUST remain explicitly labeled `unverified`.

## 4. Research Market & Bounty Contracts (`research.nonlocally.org` / `market.nonlocally.org`)

Contract acceptance, escrow, and TFT payout policy are governed by `nonlocally/market`'s own owner-approved documentation. At the engineering level, `nonlocally` repositories authoring, verifying, or projecting market contracts follow the Two-Pillar TCB above:
- **Lean kernel (`core` / `kernel_verified`) contracts:** pinned `lean-toolchain` + `lake-manifest.json`, per-theorem `#print axioms ⊆ {propext, Classical.choice, Quot.sound}`, zero `sorry`, `specialUnitaryGroup`-style bundled subtypes, and non-vacuity witnesses.
- **Harness / physical (`trusted_ffi` / `externally_validated`) contracts:** explicitly named `@[extern]` `TRUSTED-FFI` trust boundary recorded per result alongside independent test/simulator verification — never misrepresented as three-axiom Lean kernel proofs.

## 5. PR Review Criteria

Reviewers and automated first-line reviewers MUST flag:
- Ad-hoc un-derived physics/engineering formula `def`s, ungrounded specs, or missing division/regime guards (Loophole #1).
- Dead/unconstrained bundle value fields, vacuous/reflexive proof fields, or missing non-vacuity witnesses (Loophole #1).
- Any `sorry`, `native_decide` (`Lean.ofReduceBool`), custom axioms, unpinned Lean dependencies, or undocumented/hidden FFI calls outside a named `TRUSTED-FFI` boundary.
- Missing validity-regime metadata/intersection checks (Loophole #2), missing domain-completeness waivers or circular self-tests (Loophole #3), or Layer 2–3 code mutating Layer 1 TCB modules without `CODEOWNERS` review (Loophole #4).
- Ad-hoc `neo4j-shared` custom labels, unparameterized Cypher, wildcard `DETACH DELETE`, or uncertified promotion of `unverified` items to `kernel_verified` / `externally_validated`.
