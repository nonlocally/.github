# AI-native SDLC practices for nonlocally

> See also [REUSABLE_VERIFICATION_ACTIONS_POLICY.md](../REUSABLE_VERIFICATION_ACTIONS_POLICY.md) for reusable verification tests of reproductions and their staged enforcement.

This document records org-wide recommendations drawn from Anthropic's guidance on the
AI-native software development lifecycle. It is advisory: it does not change any gate,
required check, ruleset, or merge rule.

- [The path to an AI-native SDLC: where and how to start](https://claude.com/resources/articles/the-path-to-an-ai-native-sdlc-where-and-how-to-start)
- [The AI-native SDLC playbook](https://claude.com/resources/articles/the-ai-native-sdlc-playbook)
- [Claude resources](https://claude.com/resources/)

## Targets: one speed metric and one quality metric

Track a pair, so that speed never comes at the cost of quality:

- **Speed:** median time from *PR ready for review* to *merge*.
- **Quality:** revert rate = reverted PRs / merged PRs, which should stay flat or fall while
  speed improves.

Review these monthly, together with the stage waits below.

## Find the bottleneck: stage waits

Measure the wait at each stage over the last one to three months, and improve the stage where
work waits longest first:

| Stage | Measure the time from | Source |
| --- | --- | --- |
| Plan | Request created to requirements agreed | Issue tracker |
| Design | Requirements agreed to spec or intent accepted | Issue tracker, intent issues |
| Build and test | Ready to build to PR ready for review | Issue tracker and PR history |
| CI | CI triggered to final result, including queue time and reruns | CI history |
| Review | PR ready for review to required approvals complete | PR history |
| Release | PR merged to live | PR history and deployment logs |
| Maintain | Problem detected to fix live | Incident records and deployment logs |

## Practices

- **Intent before build.** Capture the problem, desired outcome, constraints, and acceptance
  criteria (see the intent issue form) and link it from the PR.
- **Self-check before review.** Run the build, tests, and lint, fix failures, and report the
  commands and results in the PR before asking for review.
- **Risk-tiered review.** Use the tiers and passes in [`REVIEW.md`](../REVIEW.md): focus review
  effort on critical changes.
- **Independent approval.** Approval comes from someone other than the author, on the current head.
- **Small eval sets.** Build reviewer and agent evals from past reverts, missed bugs, and review
  comments that found real problems.
- **Shadow mode for reviewer changes.** New reviewers, prompts, or models run in shadow mode and
  are graded on the eval set before they affect verdicts.
- **Policy as guidance, hooks for hard rules.** Write a policy down before enforcing it; enforce
  rules that have no exceptions with automated checks.
- **Formal verification.** Lean verification counts when the trusted computing base is anchored
  and the result ships with proof-carrying evidence. Lean can also emit small verified programs
  that run as workflow steps to prevent silent errors.

## How these practices reach sessions and reviewers

Defaults in an org `.github` repository reach repositories as GitHub community files (pull
request and issue templates, contributing guide). Instruction files such as `CLAUDE.md` and
`AGENTS.md` are not loaded automatically from `.github`, so agent sessions and reviewers also need
a pointer to these files from the instructions they load and from the review tooling. Keep one
source of truth here and link to it rather than copying the rules.
