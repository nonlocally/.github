# nonlocally — Org-Wide Claude Code Instructions (`CLAUDE.md`)

## Core Principle: Trusted Computing Base (TCB) / Proof-Carrying Code

Every agent working in a `nonlocally` repository MUST adhere to the **TCB / Proof-Carrying Code** governing principle codified in [`AGENTS.md`](AGENTS.md):

- **Minimal Pinned TCB:** Only Lean 4's kernel plus pinned, zero-`sorry`, standard-axiom (`[propext, Classical.choice, Quot.sound]`) foundational libraries (`Physlib`, `QITFoundation` / `axiomatic-world-model`, `AxQMLib`, or Mathlib as applicable) belong in the TCB.
- **Proof-Carrying Bundled Subtypes (Locked Foundation Bundles — Gate E2):** Never define derived physical or engineering quantities as bare un-derived formula `def`s. Bundle them inside Lean `structure`s/`Subtype`s together with their derivation proofs from the TCB (the Mathlib `specialUnitaryGroup` pattern — zero dead/unconstrained value fields, zero vacuous proof fields) and index them in `neo4j-shared` where applicable.
- **Untrusted Search, Zero-Trust Kernel Checking:** External solvers, simulators, and LLM formalization agents sit outside the TCB; Lean's kernel independently verifies every deliverable, witness, and bounty proof against the negotiated Work Contract (Gates B/D/E1/E2/F).

See [`CONTRIBUTING.md`](CONTRIBUTING.md), [`PULL_REQUEST_TEMPLATE.md`](PULL_REQUEST_TEMPLATE.md), and [`docs/org-gates.md`](docs/org-gates.md) for org-wide PR conventions and CI gates.
