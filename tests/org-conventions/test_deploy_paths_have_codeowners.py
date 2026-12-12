"""Org gate: a repository that deploys names code owners for its workflows and deploy paths.

Rule (docs/deploy-and-review.md): changes to deploy workflows and deploy configuration get
a second, independent approving read. CODEOWNERS is what routes that read: without an
entry, a change to `.github/workflows/` or `deploy/` requests no one in particular.

Applies when the repository has a deploying job (as _deploygate.py defines it, BEFORE
any `not-a-deploy` marker: that marker answers the deploy gate only) or a `deploy/`
directory at its root; skips otherwise. This gate's own escape hatch is a comment line in
the CODEOWNERS file: `# org-gate: codeowners-not-required <reason>`, printed as a
`::notice` on every run. Passes when a
CODEOWNERS file (`.github/CODEOWNERS`, `CODEOWNERS` or `docs/CODEOWNERS`) has an entry with
at least one owner that covers every workflow file and every file under `deploy/`.
The gate cannot see whether the branch ruleset REQUIRES code-owner review: that is an
organisation-owner setting, listed on the rule page.

Scope: the whole repository, NOT the pull request's range.
ADVISORY by default, on the same switch as the deploy gate (`deploy-enforce: "true"`).

Run by reusable workflow .github/workflows/org-checks.yml (suite: conventions) on every PR.
To run locally:  REPO_ROOT=<repo> pytest tests/org-conventions/test_deploy_paths_have_codeowners.py -v -s --timeout=30
"""
from __future__ import annotations

import pytest

import _deploygate
from _deploygate import ENFORCE_HINT, enforce
from _orggate import repo_root


def test_deploy_and_workflow_paths_have_codeowners():
    root = repo_root()
    report = _deploygate.analyse_for_gate(root)
    if report is None:
        return
    # Every read this gate does (the deploy/ scan, the CODEOWNERS file) is behind the
    # advisory guard: while not enforced, an error is a warning and the test passes.
    check = _deploygate.codeowners_for_gate(root, report)
    if check is None:
        return
    if not check.applies:
        pytest.skip("no deploying workflow job (marked or not) and no deploy/ directory — nothing to own")
    mode = "enforced" if enforce() else "advisory"
    print(f"org-gate codeowners ({mode}): {len(report.workflow_files)} workflow file(s), "
          f"{len(report.detected_jobs)} detected deploying job(s), {len(check.findings)} finding(s), "
          f"{1 if check.suppression else 0} suppressed")
    if check.suppression:
        s = check.suppression
        print(f"::notice file={s.path},line={s.line}::org-gate codeowners: marked codeowners-not-required: {s.reason}")
    for finding in check.findings:
        print(f"::warning::org-gate codeowners: {finding} ({ENFORCE_HINT})")
    if enforce():
        assert not check.findings, "CODEOWNERS does not cover the workflow and deploy paths:\n" + "\n".join(check.findings)
