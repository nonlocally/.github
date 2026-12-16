<a href="https://nonlocally.org"><img src="https://raw.githubusercontent.com/nonlocally/.github/main/profile/logo-research.svg" alt="nonlocally research" width="240"></a>

## Core Principle: Trusted Computing Base (TCB) / Proof-Carrying Code

Formal science, engineering, and Lean 4 research-market repositories across **nonlocally** (`research.nonlocally.org` / `market.nonlocally.org`) follow the **Trusted Computing Base (TCB) / Proof-Carrying Code** governing principle:

- **Minimal Pinned TCB:** Only Lean 4's kernel plus pinned, zero-`sorry`, standard-axiom (`[propext, Classical.choice, Quot.sound]`) foundational libraries (`Physlib`, `QITFoundation` / `axiomatic-world-model`, `AxQMLib`, and Mathlib) are trusted.
- **Proof-Carrying Bundled Subtypes (Locked Foundation Bundles):** Derived physical and engineering quantities must be bundled inside Lean `structure`s/`Subtype`s together with their derivation proofs from the TCB (the Mathlib `specialUnitaryGroup` pattern — zero ad-hoc un-derived formula `def`s, zero dead/unconstrained value fields, zero vacuous proof fields) and indexed in `neo4j-shared` where applicable.
- **Untrusted Search, Zero-Trust Kernel Checking:** External solvers, simulators, and LLM formalization agents sit outside the TCB; Lean's kernel independently verifies every deliverable, witness, and bounty proof against the negotiated Work Contract (Gates B/D/E1/E2/F).
