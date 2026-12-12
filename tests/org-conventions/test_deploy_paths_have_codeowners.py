"""Org gate: a repository that deploys names code owners for its workflows and deploy paths.

Rule (docs/deploy-and-review.md): changes to deploy workflows and deploy configuration get
a second, independent approving read. CODEOWNERS is what routes that read: without an
entry, a change to `.github/workflows/` or `deploy/` requests no one in particular.

Applies when the repository has a deploying job (as _deploygate.py defines it, after
suppressions) or a `deploy/` directory at its root; skips otherwise. Passes when a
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
from _deploygate import ENFORCE_HINT, codeowners_applies, codeowners_findings, enforce
from _orggate import repo_root


def test_deploy_and_workflow_paths_have_codeowners():
    root = repo_root()
    report = _deploygate.analyse_for_gate(root)
    if report is None:
        return
    if not codeowners_applies(root, report):
        pytest.skip("no deploying workflow job and no deploy/ directory — nothing to own")
    findings = codeowners_findings(root, report)
    mode = "enforced" if enforce() else "advisory"
    print(f"org-gate codeowners ({mode}): {len(report.workflow_files)} workflow file(s), "
          f"{len(report.deploy_jobs)} deploying job(s), {len(findings)} finding(s)")
    for finding in findings:
        print(f"::warning::org-gate codeowners: {finding} ({ENFORCE_HINT})")
    if enforce():
        assert not findings, "CODEOWNERS does not cover the workflow and deploy paths:\n" + "\n".join(findings)
