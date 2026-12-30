"""Unit tests for the deploy gates' shared analysis (_deploygate.py) and for the two gates.

_deploygate decides which workflow jobs deploy, whether such a job can run from a context
that no review has cleared, and whether CODEOWNERS covers the workflow and deploy paths.
Covered here with small fixture workflows (fixtures/deploy_gate/) copied into a real
throwaway repository tree (no mocks), in the style of test_orggate.py.

Run locally: pytest tests/org-conventions/test_deploygate.py -v --timeout=30
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

import _deploygate
from _deploygate import (analyse_repo, codeowners_applies, codeowners_findings, codeowners_suppression,
                         enforce, guard_excludes)
import test_deploy_only_from_reviewed_ci as trigger_gate
import test_deploy_paths_have_codeowners as owners_gate

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "deploy_gate"


def _repo(tmp_path: Path, *fixtures: str, files: dict[str, str] | None = None) -> Path:
    """A repository tree whose .github/workflows/ holds the named fixtures, plus `files`."""
    root = tmp_path / "repo"
    wf = root / ".github" / "workflows"
    wf.mkdir(parents=True)
    for name in fixtures:
        shutil.copy(FIXTURES / name, wf / name)
    for rel, text in (files or {}).items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return root


def _codes(report) -> list[tuple[str, str]]:
    return sorted((f.job, f.code) for f in report.findings)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ("ORG_GATE_DEPLOY_ENFORCE", "ORG_GATE_DEFAULT_BRANCH", "REPO_ROOT"):
        monkeypatch.delenv(name, raising=False)


# ---- which job deploys, and from where ------------------------------------------------
class TestCompliantWorkflow:
    def test_a_default_branch_deploy_through_an_environment_has_no_finding(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, "compliant.yml"))
        assert report.findings == []
        # Positive control: the job WAS recognised as deploying. Without this the test
        # above would also pass on an analyser that recognises nothing.
        assert [(j.path, j.job) for j in report.deploy_jobs] == [(".github/workflows/compliant.yml", "deploy")]

    def test_the_evidence_names_both_the_environment_and_the_script(self, tmp_path):
        (job,) = analyse_repo(_repo(tmp_path, "compliant.yml")).deploy_jobs
        assert any("environment" in e for e in job.evidence)
        assert any("deploy script" in e for e in job.evidence)

    def test_a_job_guarded_to_the_default_branch_push_passes_in_a_mixed_workflow(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, "guarded_mixed.yml"))
        assert report.findings == []
        assert [j.job for j in report.deploy_jobs] == ["deploy"]   # `test` is not a deploy

    def test_a_guard_on_the_deploying_step_counts_for_command_evidence_only(self, tmp_path):
        # The push step is guarded, but the job declares an environment, and an environment
        # is reachable from the pull request whatever the steps do: one finding, on the job.
        report = analyse_repo(_repo(tmp_path, "step_guarded.yml"))
        assert _codes(report) == [("build", "unreviewed-trigger")]
        assert "environment" in report.findings[0].message
        assert "docker push" not in report.findings[0].message


class TestPullRequestTriggeredDeploy:
    def test_a_deploy_a_pull_request_can_start_is_a_finding(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, "pr_triggered_deploy.yml"))
        assert _codes(report) == [("ship", "unreviewed-trigger")]
        f = report.findings[0]
        assert f.path == ".github/workflows/pr_triggered_deploy.yml"
        assert f.line == 6                     # the `ship:` key, for the annotation
        assert "pull_request" in f.message

    def test_a_push_to_any_branch_is_a_finding(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, "any_branch_push.yml"))
        assert _codes(report) == [("ship", "unreviewed-trigger")]
        assert "any branch" in report.findings[0].message

    def test_a_caller_of_a_local_reusable_deploy_workflow_inherits_deploying(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, "reusable_deploy.yml", "caller_from_pr.yml"))
        assert _codes(report) == [("call", "unreviewed-trigger")]
        assert report.findings[0].path == ".github/workflows/caller_from_pr.yml"
        # The reusable workflow itself has an environment and no trigger of its own to judge.
        assert {(j.path.rsplit("/", 1)[1], j.job) for j in report.deploy_jobs} == {
            ("reusable_deploy.yml", "deploy"), ("caller_from_pr.yml", "call")}

    @pytest.mark.parametrize("event", ["pull_request_target", "issue_comment", "release", "merge_group"])
    def test_other_contexts_that_are_not_a_default_branch_merge_are_findings(self, tmp_path, event):
        text = f"on: [{event}]\njobs:\n  d:\n    runs-on: x\n    environment: prod\n    steps:\n      - run: echo hi\n"
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text}))
        assert _codes(report) == [("d", "unreviewed-trigger")]
        assert event in report.findings[0].message

    @pytest.mark.parametrize("event", ["workflow_dispatch", "schedule", "repository_dispatch"])
    def test_default_branch_only_events_are_not_findings(self, tmp_path, event):
        on = "on:\n  schedule:\n    - cron: '0 3 * * *'\n" if event == "schedule" else f"on: {event}\n"
        text = on + "jobs:\n  d:\n    runs-on: x\n    environment: prod\n    steps:\n      - run: echo hi\n"
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text}))
        assert report.findings == [] and len(report.deploy_jobs) == 1


class TestDeployWithoutEnvironment:
    def test_a_deploying_job_without_an_environment_is_a_finding(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, "no_environment.yml"))
        assert _codes(report) == [("release", "no-environment")]
        assert "gcloud" in report.findings[0].message

    @pytest.mark.parametrize("run", [
        "kubectl apply -f k8s/", "kubectl --context prod rollout restart deploy/web", "helm upgrade web ./chart",
        "gcloud functions deploy fn", "npx wrangler pages deploy dist", "flyctl deploy", "terraform apply -auto-approve",
        "docker push ghcr.io/org/app:latest", "docker buildx build --push -t app .", "bash scripts/deploy_prod.sh",
        "python deploy.py", "make deploy", "npm run deploy", "python scripts/backfill_contracts.py --all",
        "python tools/bulk_import.py feed.json",
    ])
    def test_each_documented_command_marks_the_job_as_deploying(self, tmp_path, run):
        text = f"on:\n  push:\n    branches: [main]\njobs:\n  j:\n    runs-on: x\n    steps:\n      - run: {run}\n"
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text}))
        assert _codes(report) == [("j", "no-environment")], run

    @pytest.mark.parametrize("run", [
        "pytest -q tests/", "kubectl rollout status deploy/web", "kubectl get pods", "kubectl apply --dry-run=server -f k8s/",
        "terraform plan", "docker build -t app .", "docker compose up -d db", "# kubectl apply -f k8s/",
        "pytest tests/test_deploy_gate.py", "./scripts/deploy.sh --dry-run", "helm repo add x https://example.org",
    ])
    def test_read_only_and_build_commands_do_not_mark_the_job(self, tmp_path, run):
        text = f"on: pull_request\njobs:\n  j:\n    runs-on: x\n    steps:\n      - run: '{run}'\n"
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text}))
        assert report.findings == [] and report.deploy_jobs == [], run

    @pytest.mark.parametrize("uses,with_,deploys", [
        ("cloudflare/wrangler-action@v3", "", True),
        ("google-github-actions/deploy-cloudrun@v2", "", True),
        ("actions/deploy-pages@v4", "", True),
        ("docker/build-push-action@v6", "        with:\n          push: true\n", True),
        ("docker/build-push-action@v6", "        with:\n          push: false\n", False),
        ("docker/build-push-action@v6", "        with:\n          push: ${{ github.event_name != 'pull_request' }}\n", False),
        ("actions/checkout@v5", "", False),
    ])
    def test_documented_deploy_actions(self, tmp_path, uses, with_, deploys):
        text = f"on:\n  push:\n    branches: [main]\njobs:\n  j:\n    runs-on: x\n    steps:\n      - uses: {uses}\n{with_}"
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text}))
        assert (_codes(report) == [("j", "no-environment")]) is deploys
        assert bool(report.deploy_jobs) is deploys


class TestSuppressionMarker:
    def test_a_marker_with_a_reason_suppresses_and_is_reported_not_silent(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, "suppressed.yml"))
        assert report.findings == [] and report.deploy_jobs == []
        (s,) = report.suppressions
        assert (s.job, s.reason) == ("image-test", "pushes to the job-local registry service only")

    def test_the_marker_is_load_bearing(self, tmp_path):
        # The same workflow without the marker line is two findings: the marker, not a
        # coincidence in the fixture, is what suppressed them.
        text = "\n".join(l for l in (FIXTURES / "suppressed.yml").read_text().splitlines() if "org-gate:" not in l)
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text}))
        assert _codes(report) == [("image-test", "no-environment"), ("image-test", "unreviewed-trigger")]

    def test_a_marker_without_a_reason_suppresses_nothing_and_is_itself_a_finding(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, "marker_without_reason.yml"))
        assert _codes(report) == [("image-test", "marker-without-reason"), ("image-test", "no-environment"),
                                  ("image-test", "unreviewed-trigger")]
        assert report.suppressions == []

    def test_a_marker_covers_only_its_own_job(self, tmp_path):
        text = ("on: pull_request\njobs:\n  a:\n    # org-gate: not-a-deploy local registry only\n    runs-on: x\n"
                "    steps:\n      - run: docker push localhost:5000/a\n  b:\n    runs-on: x\n    steps:\n"
                "      - run: docker push registry.example.org/b\n")
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text}))
        assert {f.job for f in report.findings} == {"b"}
        assert [s.job for s in report.suppressions] == ["a"]

    def test_a_marker_on_the_comment_line_above_the_job_key_counts(self, tmp_path):
        text = ("on: pull_request\njobs:\n  # org-gate: not-a-deploy local registry only\n  a:\n    runs-on: x\n"
                "    steps:\n      - run: docker push localhost:5000/a\n")
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text}))
        assert report.findings == [] and [s.job for s in report.suppressions] == ["a"]


class TestMarkerIsAYamlComment:
    """The marker counts only as a YAML comment line of its own — never as script text."""

    WF = ("on: pull_request\njobs:\n  a:\n    runs-on: x\n    steps:\n{step}")

    @pytest.mark.parametrize("step", [
        # a shell comment inside a block scalar is script text, not a YAML comment
        "      - run: |\n          # org-gate: not-a-deploy the script says so itself\n          docker push registry.example.org/a\n",
        "      - run: |\n          echo '# org-gate: not-a-deploy printed by the script'\n          docker push registry.example.org/a\n",
        "      - run: >-\n          docker push registry.example.org/a\n          # org-gate: not-a-deploy folded scalar text\n",
        "      - run: \"docker push registry.example.org/a\n          # org-gate: not-a-deploy inside a quoted scalar\"\n",
        "      - run: \"docker push registry.example.org/a && echo '# org-gate: not-a-deploy echoed'\"\n",
        "      - name: 'x # org-gate: not-a-deploy in a step name'\n        run: docker push registry.example.org/a\n",
    ])
    def test_marker_text_inside_a_scalar_suppresses_nothing(self, tmp_path, step):
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": self.WF.format(step=step)}))
        assert report.suppressions == [], step
        assert {f.code for f in report.findings} == {"no-environment", "unreviewed-trigger"}, step

    def test_a_comment_line_after_a_block_scalar_is_still_a_comment(self, tmp_path):
        # Positive control for the exclusion above: it must not swallow real comments
        # that merely follow a block scalar inside the same job.
        step = ("      - run: |\n          docker push localhost:5000/a\n"
                "      # org-gate: not-a-deploy local registry only\n      - run: echo done\n")
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": self.WF.format(step=step)}))
        assert report.findings == [] and [s.reason for s in report.suppressions] == ["local registry only"]


class TestGuards:
    @pytest.mark.parametrize("expr,event,excluded", [
        ("github.event_name == 'push' && github.ref == 'refs/heads/main'", "pull_request", True),
        ("${{ github.event_name != 'pull_request' }}", "pull_request", True),
        ('github.event_name == "workflow_dispatch"', "pull_request", True),
        ("github.ref == 'refs/heads/main'", "pull_request", True),
        ("github.ref_name == 'main'", "push", True),
        # pull_request_target and issue_comment run with the DEFAULT branch as github.ref,
        # so a ref guard says nothing about them.
        ("github.ref == 'refs/heads/main'", "pull_request_target", False),
        ("github.ref == 'refs/heads/main'", "issue_comment", False),
        # The common idiom: a disjunction made only of event-name comparisons is read as a set.
        ("(github.event_name == 'push' || github.event_name == 'workflow_dispatch') && github.ref == 'refs/heads/main' && vars.DEPLOY_ENABLED == 'true'", "pull_request", True),
        ("github.event_name == 'push' || github.event_name == 'workflow_dispatch'", "release", True),
        ("github.event_name == 'push' || github.event_name == 'pull_request'", "pull_request", False),
        ("(github.event_name == 'push' || github.event_name == 'pull_request') && success()", "pull_request", False),
        # Any other `||` makes the expression something this heuristic does not evaluate.
        ("github.event_name == 'push' || github.actor == 'someone'", "pull_request", False),
        ("github.event_name != 'pull_request' || inputs.force", "pull_request", False),
        ("github.ref == 'refs/heads/develop'", "pull_request", False),
        ("success()", "pull_request", False),
        ("", "pull_request", False),
        (False, "pull_request", True),          # `if: false` — the job never runs
    ])
    def test_guard_excludes(self, expr, event, excluded):
        assert guard_excludes(expr, event, frozenset({"main"})) is excluded

    def test_the_default_branch_comes_from_the_environment_when_given(self, tmp_path, monkeypatch):
        text = "on:\n  push:\n    branches: [trunk]\njobs:\n  d:\n    runs-on: x\n    environment: prod\n    steps:\n      - run: echo\n"
        root = _repo(tmp_path, files={".github/workflows/w.yml": text})
        assert _codes(analyse_repo(root)) == [("d", "unreviewed-trigger")]      # trunk is not main/master
        monkeypatch.setenv("ORG_GATE_DEFAULT_BRANCH", "trunk")
        assert analyse_repo(root).findings == []


class TestOddShapes:
    """Other repositories' workflows are not ours to tidy: nothing here may raise."""

    @pytest.mark.parametrize("text", [
        "", "name: x\n", "on: push\n", "on: push\njobs:\n", "on: push\njobs: []\n", "on: push\njobs:\n  a:\n",
        "on: push\njobs:\n  a: 3\n", "on: push\njobs:\n  a:\n    steps:\n", "on: push\njobs:\n  a:\n    steps: [3, null]\n",
        "on:\njobs:\n  a:\n    runs-on: x\n    steps:\n      - run:\n", "- just\n- a list\n", "on: {push: {branches: main}}\njobs: {}\n",
        "on: push\njobs:\n  a:\n    environment:\n    steps:\n      - run: [1]\n      - uses: 7\n",
    ])
    def test_degenerate_documents_are_analysed_without_error(self, tmp_path, text):
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text}))
        assert report.unparsed == []

    def test_a_workflow_that_is_not_yaml_is_reported_not_raised(self, tmp_path):
        root = _repo(tmp_path, "compliant.yml", files={".github/workflows/broken.yml": "on: [push\njobs: {{\n"})
        report = analyse_repo(root)
        assert [p for p, _why in report.unparsed] == [".github/workflows/broken.yml"]
        assert [j.job for j in report.deploy_jobs] == ["deploy"]     # the readable file still counts

    def test_a_repository_without_workflows_is_an_empty_report(self, tmp_path):
        report = analyse_repo(tmp_path)
        assert (report.findings, report.deploy_jobs, report.suppressions, report.unparsed) == ([], [], [], [])

    def test_a_string_branch_filter_is_read_as_one_branch(self, tmp_path):
        text = "on: {push: {branches: main}}\njobs:\n  d:\n    runs-on: x\n    environment: prod\n    steps:\n      - run: echo\n"
        assert analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text})).findings == []


class TestDeployOutsideCi:
    """A `deploy/` directory that no workflow job deploys is deployed some other way."""

    CI_ONLY = {".github/workflows/ci.yml": "on: pull_request\njobs:\n  t:\n    runs-on: x\n    steps:\n      - run: pytest\n"}

    def test_a_deploy_directory_without_any_deploying_job_is_a_finding(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, files={**self.CI_ONLY, "deploy/web.yaml": "kind: Deployment\n"}))
        (f,) = report.findings
        assert (f.code, f.path, f.line) == ("deploy-outside-ci", "deploy/", 0)
        assert "deploy/.org-gate" in f.message

    def test_a_deploying_job_answers_it(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, "compliant.yml", files={"deploy/web.yaml": "kind: Deployment\n"}))
        assert report.findings == []

    def test_no_deploy_directory_no_finding(self, tmp_path):
        assert analyse_repo(_repo(tmp_path, files=self.CI_ONLY)).findings == []

    def test_a_reasoned_marker_file_suppresses_it_and_is_reported(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, files={
            **self.CI_ONLY, "deploy/web.yaml": "kind: Deployment\n",
            "deploy/.org-gate": "# org-gate: not-a-deploy applied by the cluster's controller from the default branch\n"}))
        assert report.findings == []
        (s,) = report.suppressions
        assert (s.path, s.line) == ("deploy/.org-gate", 1) and "controller" in s.reason

    def test_a_marker_file_without_a_reason_suppresses_nothing(self, tmp_path):
        report = analyse_repo(_repo(tmp_path, files={
            **self.CI_ONLY, "deploy/web.yaml": "kind: Deployment\n", "deploy/.org-gate": "# org-gate: not-a-deploy\n"}))
        assert [f.code for f in report.findings] == ["deploy-outside-ci"] and report.suppressions == []


# ---- CODEOWNERS -----------------------------------------------------------------------
class TestCodeowners:
    def test_does_not_apply_without_deploy_workflows_or_a_deploy_directory(self, tmp_path):
        root = _repo(tmp_path, files={".github/workflows/ci.yml": "on: pull_request\njobs:\n  t:\n    runs-on: x\n    steps:\n      - run: pytest\n"})
        assert codeowners_applies(root, analyse_repo(root)) is False

    def test_applies_with_a_deploy_workflow_and_fails_without_a_codeowners_file(self, tmp_path):
        root = _repo(tmp_path, "compliant.yml")
        report = analyse_repo(root)
        assert codeowners_applies(root, report) is True
        (finding,) = codeowners_findings(root, report)
        assert "no CODEOWNERS file" in finding

    def test_applies_with_only_a_deploy_directory(self, tmp_path):
        root = _repo(tmp_path, files={"deploy/web.yaml": "kind: Deployment\n"})
        report = analyse_repo(root)
        assert codeowners_applies(root, report) is True
        assert "no CODEOWNERS file" in codeowners_findings(root, report)[0]

    @pytest.mark.parametrize("where", [".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"])
    def test_entries_for_workflows_and_deploy_paths_pass_in_each_location_github_reads(self, tmp_path, where):
        root = _repo(tmp_path, "compliant.yml", files={
            "deploy/k8s/web.yaml": "kind: Deployment\n",
            where: "# owners\n/.github/workflows/ @org/release-owners\n/deploy/ @org/release-owners  # infra\n",
        })
        assert codeowners_findings(root, analyse_repo(root)) == []

    def test_a_catch_all_entry_covers_everything(self, tmp_path):
        root = _repo(tmp_path, "compliant.yml", files={"deploy/a.yaml": "x: 1\n", "CODEOWNERS": "* @org/maintainers\n"})
        assert codeowners_findings(root, analyse_repo(root)) == []

    def test_an_uncovered_deploy_directory_is_named(self, tmp_path):
        root = _repo(tmp_path, "compliant.yml", files={
            "deploy/k8s/web.yaml": "kind: Deployment\n", "CODEOWNERS": ".github/workflows/ @org/release-owners\n"})
        (finding,) = codeowners_findings(root, analyse_repo(root))
        assert "deploy/k8s/web.yaml" in finding and ".github/workflows/compliant.yml" not in finding

    def test_uncovered_workflows_are_named(self, tmp_path):
        root = _repo(tmp_path, "compliant.yml", files={"CODEOWNERS": "/docs/ @org/writers\n"})
        (finding,) = codeowners_findings(root, analyse_repo(root))
        assert ".github/workflows/compliant.yml" in finding

    def test_the_last_matching_entry_wins_and_an_entry_without_owners_unassigns(self, tmp_path):
        root = _repo(tmp_path, "compliant.yml", files={
            "CODEOWNERS": "* @org/maintainers\n/.github/workflows/\n"})
        (finding,) = codeowners_findings(root, analyse_repo(root))
        assert ".github/workflows/compliant.yml" in finding

    def test_a_direct_children_pattern_does_not_cover_nested_files(self, tmp_path):
        root = _repo(tmp_path, "compliant.yml", files={
            "deploy/k8s/web.yaml": "kind: Deployment\n", "deploy/run.sh": "#!/bin/sh\n",
            "CODEOWNERS": ".github/ @o/a\ndeploy/* @o/a\n"})
        (finding,) = codeowners_findings(root, analyse_repo(root))
        assert "deploy/k8s/web.yaml" in finding and "deploy/run.sh" not in finding


class TestSuppressionsAreSeparate:
    """A marker answers the one finding it is written for, never another gate's."""

    def test_a_job_marked_not_a_deploy_still_requires_codeowners(self, tmp_path):
        root = _repo(tmp_path, "suppressed.yml")
        report = analyse_repo(root)
        assert report.deploy_jobs == [] and len(report.suppressions) == 1      # gate 1: suppressed
        assert codeowners_applies(root, report) is True                         # gate 2: still asked
        assert "no CODEOWNERS file" in codeowners_findings(root, report)[0]

    def test_the_deploy_directory_marker_does_not_remove_the_codeowners_requirement(self, tmp_path):
        root = _repo(tmp_path, files={"deploy/web.yaml": "kind: Deployment\n",
                                      "deploy/.org-gate": "# org-gate: not-a-deploy applied by the cluster controller\n"})
        report = analyse_repo(root)
        assert report.findings == []
        assert codeowners_applies(root, report) is True and codeowners_findings(root, report)

    def test_the_codeowners_gate_has_its_own_marker_with_a_reason(self, tmp_path):
        root = _repo(tmp_path, "compliant.yml", files={
            "CODEOWNERS": "# org-gate: codeowners-not-required single-maintainer archive, no second reader exists\n"})
        report = analyse_repo(root)
        assert codeowners_findings(root, report) == []
        s = codeowners_suppression(root)
        assert (s.path, s.line) == ("CODEOWNERS", 1) and s.reason.startswith("single-maintainer archive")
        # ...and it answers only the CODEOWNERS gate: the deploy gate is unchanged by it.
        assert [j.job for j in report.deploy_jobs] == ["deploy"]

    def test_the_codeowners_marker_without_a_reason_suppresses_nothing(self, tmp_path):
        root = _repo(tmp_path, "compliant.yml", files={"CODEOWNERS": "# org-gate: codeowners-not-required\n"})
        (finding,) = codeowners_findings(root, analyse_repo(root))
        assert ".github/workflows/compliant.yml" in finding and "without a reason" in finding
        assert codeowners_suppression(root) is None

    def test_a_not_a_deploy_marker_in_codeowners_does_not_suppress_the_codeowners_gate(self, tmp_path):
        root = _repo(tmp_path, "compliant.yml", files={"CODEOWNERS": "# org-gate: not-a-deploy wrong marker for this gate\n"})
        assert codeowners_findings(root, analyse_repo(root)) and codeowners_suppression(root) is None

    def test_each_suppression_gets_its_own_notice_from_its_own_gate(self, tmp_path, monkeypatch, capsys):
        two_jobs = ("on: pull_request\njobs:\n  a:\n    # org-gate: not-a-deploy local registry a\n    runs-on: x\n"
                    "    steps:\n      - run: docker push localhost:5000/a\n  b:\n    # org-gate: not-a-deploy local registry b\n"
                    "    runs-on: x\n    steps:\n      - run: docker push localhost:5000/b\n")
        monkeypatch.setenv("REPO_ROOT", str(_repo(tmp_path, files={
            ".github/workflows/w.yml": two_jobs,
            "CODEOWNERS": "# org-gate: codeowners-not-required one maintainer only\n"})))
        monkeypatch.setenv("ORG_GATE_DEPLOY_ENFORCE", "true")
        trigger_gate.test_deploying_jobs_run_only_from_reviewed_ci_through_an_environment()
        first = [l for l in capsys.readouterr().out.splitlines() if l.startswith("::notice")]
        assert len(first) == 2 and "job 'a'" in first[0] and "registry a" in first[0] and "job 'b'" in first[1]
        owners_gate.test_deploy_and_workflow_paths_have_codeowners()
        second = [l for l in capsys.readouterr().out.splitlines() if l.startswith("::notice")]
        assert len(second) == 1 and "file=CODEOWNERS,line=1" in second[0] and "one maintainer only" in second[0]


# ---- the gates: advisory by default, failing only when a repository opts in -----------
class TestRollout:
    def test_enforce_reads_the_same_values_as_the_other_gates(self, monkeypatch):
        assert enforce() is False
        for value, expected in (("true", True), ("1", True), ("TRUE", True), ("false", False), ("", False), ("yes", False)):
            monkeypatch.setenv("ORG_GATE_DEPLOY_ENFORCE", value)
            assert enforce() is expected, value

    def test_trigger_gate_warns_and_passes_by_default(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("REPO_ROOT", str(_repo(tmp_path, "pr_triggered_deploy.yml", "no_environment.yml", "suppressed.yml")))
        trigger_gate.test_deploying_jobs_run_only_from_reviewed_ci_through_an_environment()
        out = capsys.readouterr().out
        assert "::warning file=.github/workflows/pr_triggered_deploy.yml,line=6::" in out
        assert "::warning file=.github/workflows/no_environment.yml,line=8::" in out
        assert "::notice file=.github/workflows/suppressed.yml,line=6::" in out and "job-local registry" in out
        assert "deploy-enforce" in out                       # the warning says how to enforce

    def test_trigger_gate_fails_the_same_repository_when_enforced(self, tmp_path, monkeypatch):
        monkeypatch.setenv("REPO_ROOT", str(_repo(tmp_path, "pr_triggered_deploy.yml")))
        monkeypatch.setenv("ORG_GATE_DEPLOY_ENFORCE", "true")
        with pytest.raises(AssertionError, match="org-gate: not-a-deploy"):
            trigger_gate.test_deploying_jobs_run_only_from_reviewed_ci_through_an_environment()

    def test_trigger_gate_passes_a_compliant_repository_when_enforced(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("REPO_ROOT", str(_repo(tmp_path, "compliant.yml", "guarded_mixed.yml", "suppressed.yml")))
        monkeypatch.setenv("ORG_GATE_DEPLOY_ENFORCE", "true")
        trigger_gate.test_deploying_jobs_run_only_from_reviewed_ci_through_an_environment()
        assert "::warning" not in capsys.readouterr().out

    def test_trigger_gate_annotates_a_repository_level_finding_without_a_line(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("REPO_ROOT", str(_repo(tmp_path, files={"deploy/web.yaml": "kind: Deployment\n"})))
        trigger_gate.test_deploying_jobs_run_only_from_reviewed_ci_through_an_environment()
        assert "::warning::org-gate deploy [deploy-outside-ci]" in capsys.readouterr().out

    def test_evidence_is_listed_once(self, tmp_path):
        text = ("on:\n  push:\n    branches: [main]\njobs:\n  j:\n    runs-on: x\n    steps:\n"
                "      - run: docker push a\n      - run: docker push b\n")
        report = analyse_repo(_repo(tmp_path, files={".github/workflows/w.yml": text}))
        assert report.deploy_jobs[0].evidence == ("docker push",)
        assert report.findings[0].message.count("docker push") == 1

    def test_trigger_gate_reports_the_work_it_did(self, tmp_path, monkeypatch, capsys):
        # A gate that prints nothing when it finds nothing cannot be told from one that
        # looked at nothing: the summary line carries the counts.
        monkeypatch.setenv("REPO_ROOT", str(_repo(tmp_path, "compliant.yml", "guarded_mixed.yml")))
        trigger_gate.test_deploying_jobs_run_only_from_reviewed_ci_through_an_environment()
        assert "2 workflow file(s), 2 deploying job(s), 0 finding(s), 0 suppressed" in capsys.readouterr().out

    def test_codeowners_gate_warns_and_passes_by_default(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("REPO_ROOT", str(_repo(tmp_path, "compliant.yml")))
        owners_gate.test_deploy_and_workflow_paths_have_codeowners()
        out = capsys.readouterr().out
        assert "::warning::" in out and "no CODEOWNERS file" in out and "deploy-enforce" in out

    def test_codeowners_gate_fails_when_enforced_and_passes_once_covered(self, tmp_path, monkeypatch):
        root = _repo(tmp_path, "compliant.yml")
        monkeypatch.setenv("REPO_ROOT", str(root))
        monkeypatch.setenv("ORG_GATE_DEPLOY_ENFORCE", "1")
        with pytest.raises(AssertionError, match="CODEOWNERS"):
            owners_gate.test_deploy_and_workflow_paths_have_codeowners()
        (root / "CODEOWNERS").write_text("/.github/workflows/ @org/release-owners\n")
        owners_gate.test_deploy_and_workflow_paths_have_codeowners()

    def test_codeowners_gate_skips_a_repository_that_deploys_nothing(self, tmp_path, monkeypatch):
        monkeypatch.setenv("REPO_ROOT", str(tmp_path))
        monkeypatch.setenv("ORG_GATE_DEPLOY_ENFORCE", "1")
        with pytest.raises(pytest.skip.Exception):
            owners_gate.test_deploy_and_workflow_paths_have_codeowners()

    @pytest.mark.parametrize("gate", [
        lambda: trigger_gate.test_deploying_jobs_run_only_from_reviewed_ci_through_an_environment(),
        lambda: owners_gate.test_deploy_and_workflow_paths_have_codeowners(),
    ])
    def test_an_analysis_error_is_a_warning_in_advisory_mode_and_a_failure_when_enforced(
            self, tmp_path, monkeypatch, capsys, gate):
        # Fault injection: the analysis itself breaks. While the gate is advisory that must
        # not turn another repository's pull request red; once enforced it must not pass.
        def broken(_root):
            raise RuntimeError("analysis broke")
        monkeypatch.setenv("REPO_ROOT", str(_repo(tmp_path, "compliant.yml")))
        monkeypatch.setattr(_deploygate, "analyse_repo", broken)
        gate()
        assert "::warning::org-gate deploy analysis did not complete (RuntimeError: analysis broke)" in capsys.readouterr().out
        monkeypatch.setenv("ORG_GATE_DEPLOY_ENFORCE", "true")
        with pytest.raises(RuntimeError, match="analysis broke"):
            gate()


class TestCodeownersGateIsAdvisoryToo:
    """Review finding: everything the CODEOWNERS gate does sits behind the advisory guard."""

    @pytest.fixture
    def unreadable_codeowners(self, tmp_path, monkeypatch):
        if os.geteuid() == 0:
            pytest.skip("root reads a mode-000 file; the injected-error test below covers this path")
        root = _repo(tmp_path, "compliant.yml", files={"CODEOWNERS": "* @org/maintainers\n", "deploy/web.yaml": "x: 1\n"})
        (root / "CODEOWNERS").chmod(0)
        monkeypatch.setenv("REPO_ROOT", str(root))
        yield root
        (root / "CODEOWNERS").chmod(0o644)

    def test_an_unreadable_codeowners_file_is_a_warning_while_advisory(self, unreadable_codeowners, capsys):
        owners_gate.test_deploy_and_workflow_paths_have_codeowners()
        out = capsys.readouterr().out
        assert "::warning::org-gate codeowners check did not complete (PermissionError" in out

    def test_an_unreadable_codeowners_file_raises_once_enforced(self, unreadable_codeowners, monkeypatch):
        monkeypatch.setenv("ORG_GATE_DEPLOY_ENFORCE", "true")
        with pytest.raises(PermissionError):
            owners_gate.test_deploy_and_workflow_paths_have_codeowners()

    @pytest.mark.parametrize("broken_name", ["_paths_needing_owners", "codeowners_applies", "codeowners_suppression"])
    def test_an_error_anywhere_in_the_codeowners_path_is_advisory_then_raised(self, tmp_path, monkeypatch, capsys, broken_name):
        # Fault injection for the deploy/ scan and the applicability check, which a mode
        # bit cannot make fail portably.
        def broken(*_args, **_kwargs):
            raise OSError("scan broke")
        monkeypatch.setenv("REPO_ROOT", str(_repo(tmp_path, "compliant.yml", files={"deploy/web.yaml": "x: 1\n"})))
        monkeypatch.setattr(_deploygate, broken_name, broken)
        owners_gate.test_deploy_and_workflow_paths_have_codeowners()
        assert "::warning::org-gate codeowners check did not complete (OSError: scan broke)" in capsys.readouterr().out
        monkeypatch.setenv("ORG_GATE_DEPLOY_ENFORCE", "true")
        with pytest.raises(OSError, match="scan broke"):
            owners_gate.test_deploy_and_workflow_paths_have_codeowners()

    def test_an_unreadable_marker_file_is_advisory_in_the_deploy_gate(self, tmp_path, monkeypatch, capsys):
        if os.geteuid() == 0:
            pytest.skip("root reads a mode-000 file")
        root = _repo(tmp_path, files={"deploy/web.yaml": "x: 1\n", "deploy/.org-gate": "# org-gate: not-a-deploy r\n"})
        (root / "deploy" / ".org-gate").chmod(0)
        monkeypatch.setenv("REPO_ROOT", str(root))
        try:
            trigger_gate.test_deploying_jobs_run_only_from_reviewed_ci_through_an_environment()
            assert "::warning::org-gate deploy analysis did not complete (PermissionError" in capsys.readouterr().out
            monkeypatch.setenv("ORG_GATE_DEPLOY_ENFORCE", "true")
            with pytest.raises(PermissionError):
                trigger_gate.test_deploying_jobs_run_only_from_reviewed_ci_through_an_environment()
        finally:
            (root / "deploy" / ".org-gate").chmod(0o644)
