## Summary
<!-- 1-3 bullet points describing what this PR does -->

## Verification
- [ ] Relevant tests / CI checks pass
- [ ] No hardcoded secrets, personal paths, or confidential blobs
- [ ] Conventional commit messages (`feat:`, `fix:`, `docs:`, etc.)

## Lean TCB / Proof-Carrying Code Checklist (for Lean & Bounty PRs)
- [ ] Pinned TCB only (`lean-toolchain` + `lake-manifest.json`), zero `sorry`, standard axioms `[propext, Classical.choice, Quot.sound]` only
- [ ] No ad-hoc un-derived physics/engineering formula `def`s — derived quantities use `specialUnitaryGroup`-style bundled subtypes (Locked Foundation Bundles, Gate E2) with zero dead fields and zero vacuous proof fields
- [ ] Specs/contracts reference locked bundle projections and include non-vacuity witnesses (external solvers/agents verified outside the TCB by Lean's kernel)
