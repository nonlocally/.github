# .github

Organization-level configuration, governing principles, and shared CI conventions for **[nonlocally](https://github.com/nonlocally)**.

## Core Governing Principle: Trusted Computing Base (TCB) / Proof-Carrying Code

- **Minimal Pinned TCB:** Only Lean 4's kernel plus pinned, zero-`sorry`, standard-axiom (`[propext, Classical.choice, Quot.sound]`) foundational libraries (`Physlib`, `QITFoundation` / `axiomatic-world-model`, `AxQMLib`, or Mathlib as applicable) are trusted.
- **Proof-Carrying Bundled Subtypes (Locked Foundation Bundles — Gate E2):** Derived physical and engineering quantities MUST be bundled inside Lean `structure`s/`Subtype`s together with their derivation proofs from the TCB (the Mathlib `specialUnitaryGroup` pattern — zero ad-hoc un-derived formula `def`s, zero dead/unconstrained value fields, zero vacuous proof fields) and indexed in `neo4j-shared` where applicable.
- **Untrusted Search, Zero-Trust Kernel Checking:** External solvers, simulators, and LLM formalization agents sit outside the TCB; Lean's kernel independently verifies every deliverable/witness against the negotiated Work Contract (Gates B/D/E1/E2/F), including all bounty contracts on `research.nonlocally.org` / `market.nonlocally.org`.

## Org Defaults

- [`profile/README.md`](profile/README.md) — the public organization profile rendered at
  [github.com/nonlocally](https://github.com/nonlocally).
- [`AGENTS.md`](AGENTS.md) & [`CLAUDE.md`](CLAUDE.md) — org-wide agent instructions and Lean TCB / Proof-Carrying Code rules.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) & [`PULL_REQUEST_TEMPLATE.md`](PULL_REQUEST_TEMPLATE.md) — shared PR review criteria and checklists (flagging un-derived physics formula `def`s and ungrounded specs).
- [`docs/org-gates.md`](docs/org-gates.md) — shared PR convention gates (`actions/org-gates`).

To change what visitors see on the organization page, update `profile/README.md` via pull request.
