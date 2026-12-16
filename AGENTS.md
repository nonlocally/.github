# nonlocally — Org-Wide Agent Governance (`AGENTS.md`)

## Core Principle: Trusted Computing Base (TCB) / Proof-Carrying Code

All formal science, engineering, and Lean 4 research-market repositories across `nonlocally` apply the **Trusted Computing Base (TCB) / Proof-Carrying Code** governing principle:

1. **Minimal Pinned TCB:** Only Lean 4's kernel plus pinned, zero-`sorry`, standard-axiom (`[propext, Classical.choice, Quot.sound]`) foundational libraries (`Physlib`, `QITFoundation` / `axiomatic-world-model`, `AxQMLib`, or Mathlib as applicable) are trusted.
2. **Proof-Carrying Bundled Subtypes (Locked Foundation Bundles — Gate E2):** Derived physical and engineering quantities MUST be bundled inside Lean `structure`s/`Subtype`s together with their derivation proofs from the TCB (the Mathlib `specialUnitaryGroup` pattern — zero ad-hoc un-derived formula `def`s, zero dead/unconstrained value fields, zero vacuous proof fields) and indexed in `neo4j-shared` where applicable.
3. **Untrusted Search, Zero-Trust Kernel Checking:** External solvers, simulators, and LLM formalization agents sit outside the TCB; Lean's kernel independently verifies every deliverable/witness against the negotiated Work Contract (Gates B/D/E1/E2/F).

## Research Market & Bounty Contracts (`research.nonlocally.org` / `market.nonlocally.org`)

Every Lean 4 bounty contract authored or judged across `nonlocally` MUST require:
- Pinned TCB grounding (`lean-toolchain` + `lake-manifest.json`, zero `sorry`, standard axioms `[propext, Classical.choice, Quot.sound]` only).
- `specialUnitaryGroup`-style bundled-subtype derivations for physical/engineering quantities (no ad-hoc un-derived formula `def`s; explicit hypotheses for constitutive assumptions).
- Non-vacuity witnesses (satisfiability and falsification checks where applicable) verified by Lean's kernel before TFT escrow or payout.

## PR Review Criteria

Reviewers and automated first-line reviewers MUST flag:
- Ad-hoc un-derived physics/engineering formula `def`s or ungrounded specs.
- Dead/unconstrained bundle value fields or vacuous/reflexive proof fields.
- Any `sorry`, `native_decide` (`Lean.ofReduceBool`), custom axioms, or unpinned Lean dependencies.
