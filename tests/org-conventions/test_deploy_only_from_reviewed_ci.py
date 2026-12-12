"""Org gate: a job that deploys runs only from reviewed CI, through an environment.

Rule (docs/deploy-and-review.md): a deploy happens only from a workflow run started by a
merge to the default branch (or a manual dispatch of that workflow), never from a pull
request or another context no review has cleared, and the deploying job declares a GitHub
`environment` so that required reviewers, deployment history and environment-scoped
credentials apply. Generic lesson behind it: a deploy done by hand leaves production on a
release nobody reviewed while the deploy workflow fails unnoticed.

What "a job that deploys" means, the known gaps, and the suppression marker
(`# org-gate: not-a-deploy <reason>`) are defined in _deploygate.py and on the rule page.
A repository with a `deploy/` directory that no workflow job deploys is reported as well:
its deploy is done somewhere this gate cannot see.

Scope: every workflow in the repository, NOT the pull request's range.
ADVISORY by default: findings are `::warning` annotations and the test passes, until the
repository opts in with `deploy-enforce: "true"` on its caller of org-checks.yml
(-> ORG_GATE_DEPLOY_ENFORCE). Suppressions are printed as `::notice`, never silent.

Run by reusable workflow .github/workflows/org-checks.yml (suite: conventions) on every PR.
To run locally:  REPO_ROOT=<repo> pytest tests/org-conventions/test_deploy_only_from_reviewed_ci.py -v -s --timeout=30
"""
from __future__ import annotations

import _deploygate
from _deploygate import ENFORCE_HINT, MARKER_HINT, enforce
from _orggate import repo_root


def test_deploying_jobs_run_only_from_reviewed_ci_through_an_environment():
    report = _deploygate.analyse_for_gate(repo_root())
    if report is None:
        return
    mode = "enforced" if enforce() else "advisory"
    print(f"org-gate deploy ({mode}): {report.summary()}")
    for path, why in report.unparsed:
        print(f"::warning file={path}::org-gate deploy: workflow could not be read as YAML and was not checked ({why})")
    for s in report.suppressions:
        print(f"::notice file={s.path},line={s.line}::org-gate deploy: job '{s.job}' is marked not-a-deploy: {s.reason}")
    for f in report.findings:
        where = f" file={f.path},line={f.line}" if f.line else ""
        print(f"::warning{where}::org-gate deploy [{f.code}]: {f.message} ({MARKER_HINT}; {ENFORCE_HINT})")
    if enforce():
        assert not report.findings, (
            "deploying jobs that can run outside reviewed CI, or without an environment "
            f"({MARKER_HINT}):\n" + "\n".join(f"{f.path}:{f.line}: [{f.code}] {f.message}" for f in report.findings)
        )
