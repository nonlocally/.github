# Contributing to nonlocally

## Core Principle: Trusted Computing Base (TCB) / Proof-Carrying Code

All formal science, engineering, and Lean 4 research-market contributions follow the **TCB / Proof-Carrying Code** principle:

- **Minimal Pinned TCB:** Commit pinned `lean-toolchain` and `lake-manifest.json`; allow only `[propext, Classical.choice, Quot.sound]` and zero `sorry`.
- **Bundled-Subtype Derivations (Gate E2):** Never introduce ad-hoc un-derived physics/engineering formula `def`s. Bundle derived quantities with their derivation proofs from pinned TCB libraries (`Physlib`, `QITFoundation` / `axiomatic-world-model`, `AxQMLib`, Mathlib) using the `specialUnitaryGroup` pattern.
- **Untrusted Search, Zero-Trust Kernel Checking:** External solvers and LLM agents sit outside the TCB; every witness, deliverable, and bounty contract must be independently verified by Lean's kernel (with non-vacuity checks) before merge or TFT payout.

## PR Review Rubric

Reviewers must verify:
- All org convention gates (`docs/org-gates.md`) pass cleanly.
- No hardcoded secrets, personal paths, or confidential blobs.
- Conventional commit subject lines (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`).
- For Lean PRs and bounty contracts: flag any un-derived ad-hoc physics formula `def`s, ungrounded specs, dead/unconstrained value fields, vacuous proofs, or non-standard axioms.
