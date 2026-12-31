# Review instructions (nonlocally)

Org-default review policy for human and agent reviewers, including automated first-line review.
It complements the existing review and merge rules of this org and does not change any gate,
required check, or ruleset. Where an existing org policy is stricter, the stricter rule wins.

## Passes

Review every pull request in these passes, in this order:

1. **Correctness and bugs.** Does the change do what the description says? Look for logic errors,
   unhandled edge cases, broken error paths, and tests that do not actually exercise the change.
2. **Security and privacy.** No committed secrets or credentials, no unvetted dependencies or
   actions, no injection paths (including prompt injection through diffs, issues, or comments),
   and no personal or confidential data in code, logs, or fixtures.
3. **Spec and intent compliance.** Does the change match the linked intent, issue, spec, or work
   contract, including its acceptance criteria? Flag scope that was not asked for.
4. **Formal and TCB invariants.** For Lean and other formal work, check that verification claims are backed by an anchored trusted computing base and proof-carrying evidence, that no `sorry`, added `axiom`, or unreviewed toolchain or dependency change slips in, and that test or proof results shown in the PR were produced by the committed code.

For reproduction and verification changes, also apply [REUSABLE_VERIFICATION_ACTIONS_POLICY.md](REUSABLE_VERIFICATION_ACTIONS_POLICY.md): require every test for the reproduction type, model-computed data, hashed executable Actions submitted through kg-submissions, and reuse of existing Actions or a recorded justification for a new one.

## Risk tiers

State the tier in the PR description. When in doubt, pick the higher tier.

| Tier | Typical changes | Review depth |
| --- | --- | --- |
| **Exploration** | Drafts, experiments, prototypes, docs-only changes with no policy effect | Light: correctness pass and CI green |
| **Routine** | Ordinary features, fixes, refactors, tests | All four passes; one non-author approval |
| **Critical** | Auth, secrets, deploys, CI/CD and review gates, org policy, shared libraries, formal verification claims, anything touching production | All four passes with extra scrutiny; a non-author approval from someone who knows the area; no reduction of review |

The goal over time is to move more changes toward lighter review only when measured quality
(revert rate, incidents) supports it. Review depth is never reduced for critical changes.

## Findings and nits

- Mark each finding as **blocking** (a defect, a security or privacy problem, a spec mismatch, or a
  violated invariant) or **non-blocking**.
- Report at most **3 non-blocking nits** per review. Prefer one comment that lists a repeated
  style issue over many comments.
- Do not report: pre-existing issues outside the diff, personal style preferences, or
  hypothetical problems without a concrete failure case.
- Cite the file and line, and say what would make the finding go away.

## Approval

- Approval must come from someone other than the author of the change, and must apply to the
  current head commit. A new push needs a fresh look at the changed parts.
- An approval never comes from the session that authored or merged the change.

## Changing this policy or the reviewers

- A change to this file, to a reviewer prompt, or to a reviewer model is itself a **critical**
  change.
- Roll out reviewer changes in **shadow mode** first: run the new reviewer on past and live PRs
  without letting its output affect verdicts or merges, compare it with the current reviewer and
  with human decisions on a small eval set built from past reverts, missed bugs, and review
  comments that found real problems, and only then switch it on.
- Re-run that eval set whenever a rule, a skill, or the reviewer model changes.
