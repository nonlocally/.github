## Summary
<!-- 1-3 bullet points describing what this PR does -->

## Verification
- [ ] Relevant tests / CI checks pass (independent tests / reference parity — no circular self-tests)
- [ ] No hardcoded secrets, personal paths, tailnet hostnames, or confidential blobs
- [ ] Conventional commit messages (`feat:`, `fix:`, `docs:`, etc.)

## Two-Pillar TCB & Loopholes #1–#4 Checklist (for Formal, Scientific-Code & Bounty PRs)
- [ ] **Layer 1 Pillar 1 (Validated Code / `TRUSTED-FFI`):** Executable code/simulators validated by independent external tests & falsification checks; any Lean harness/empirical check is explicitly named as `TRUSTED-FFI` outside the three-axiom kernel guarantee
- [ ] **Layer 1 Pillar 2 (Lean 4 Locked Foundation Bundles):** Pinned `lean-toolchain` + `lake-manifest.json`; per-theorem zero `sorry` and `#print axioms ⊆ {propext, Classical.choice, Quot.sound}`; derived quantities use `specialUnitaryGroup`-style bundled subtypes rooted in `AxQMLib → axiomatic-world-model` (plus pinned `Physlib`/`Mathlib`)
- [ ] **Loopholes #1–#4:** Non-vacuity witnesses, zero ad-hoc un-derived formula `def`s, and division/regime guards (#1); validity-regime metadata & cross-bundle intersection checks (#2); domain-completeness checklist / explicit reasoned waivers + external parity (#3); `CODEOWNERS`-locked Layer 1 TCB separated from Layer 2–3 consumers (#4)

## Canonical `neo4j-shared` Checklist (for Knowledge-Graph & Projector PRs)
- [ ] Reuses strict shared schema (`:MathObject`, `:LeanDeclaration`, `:Parameter`; `:DERIVES_FROM`, `:BRIDGES_TO`, `:REALIZES`, `:VERIFIED_BY`, `:HAS_PARAMETER`, `:DEPENDS_ON`) with zero ad-hoc custom labels
- [ ] Staged write-audit-publish only: 100% parameterized Cypher, exact-identity rollback, zero wildcard `DETACH DELETE`
- [ ] `:VERIFIED_BY` / `kernel_verified` / `externally_validated` status is strictly certificate/test-gated (uncertified items remain explicitly `unverified`)
