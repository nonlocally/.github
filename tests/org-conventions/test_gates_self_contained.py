"""This repo is public and its gates run in other repos' CI, so they must work from this tree alone.

The gate action resolves its test files relative to its own checkout. Anything the action or
the reusable workflow names must therefore exist here, and every reference to the action must
point at this repo, never at a private one a public caller cannot read.

Run locally: pytest tests/org-conventions/test_gates_self_contained.py -v --timeout=30
"""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
ACTION = ROOT / "actions" / "org-gates" / "action.yml"
WORKFLOW = ROOT / ".github" / "workflows" / "org-checks.yml"
GATES = ROOT / "tests" / "org-conventions"


def _suite_files() -> dict[str, list[str]]:
    """The `case` arms in action.yml: suite name -> the gate files it runs."""
    arms = re.findall(r"^\s*([a-z-]+)\)\s+files=\"([^\"]+)\";;", ACTION.read_text(), re.M)
    assert arms, "no suite arms found in action.yml"
    return {suite: names.split() for suite, names in arms}


def test_every_gate_file_the_action_runs_exists_here():
    missing = [f"{s}: {n}" for s, names in _suite_files().items() for n in names if not (GATES / n).is_file()]
    assert not missing, f"action.yml runs gate files this repo does not ship: {missing}"


def test_the_action_reads_nothing_outside_this_tree():
    # The upstream original required an org instructions file beside the action; this repo has none.
    assert "CLAUDE.md" not in ACTION.read_text()


def test_reusable_workflow_calls_this_repos_action():
    steps = [s for job in yaml.safe_load(WORKFLOW.read_text())["jobs"].values() for s in job["steps"]]
    gate_uses = [s["uses"] for s in steps if "org-gates" in s.get("uses", "")]
    assert gate_uses, "org-checks.yml no longer calls the org-gates action"
    wrong = [u for u in gate_uses if not u.startswith("nonlocally/.github/actions/org-gates@")]
    assert not wrong, f"org-checks.yml calls an org-gates action outside this repo: {wrong}"


def test_repo_tests_job_keeps_the_inputs_callers_rely_on():
    # Callers pass a test dir plus a list of --ignore flags; without them a large unit suite
    # runs twice and hits the job's timeout, which then concludes `cancelled`.
    doc = yaml.safe_load(WORKFLOW.read_text())
    inputs = doc.get("on", doc.get(True))["workflow_call"]["inputs"]   # PyYAML reads bare `on` as True
    for name in ("test-dirs", "pytest-extra-args"):
        assert name in inputs, f"workflow_call input {name!r} is gone"
        assert (inputs[name]["type"], inputs[name]["default"]) == ("string", ""), name
    job = doc["jobs"]["repo-tests"]
    assert job["timeout-minutes"] >= 10
    step = next(s for s in job["steps"] if "PYTEST_EXTRA_ARGS" in s.get("env", {}))
    bound = {k: "".join(v.split()) for k, v in step["env"].items()}
    assert bound["TEST_DIRS"] == "${{inputs.test-dirs}}"
    assert bound["PYTEST_EXTRA_ARGS"] == "${{inputs.pytest-extra-args}}"
    # Unquoted on purpose ($X or ${X}): the shell must split the string into separate pytest arguments.
    assert re.search(r'(?<!")\$(?:\{PYTEST_EXTRA_ARGS\}|PYTEST_EXTRA_ARGS\b)(?!")', step["run"]), step["run"]


def test_repo_tests_job_skips_when_a_caller_passes_no_test_dirs():
    # A caller whose own required job already runs its unit tests passes no test-dirs, and
    # the duplicate run must then not start at all.
    job = yaml.safe_load(WORKFLOW.read_text())["jobs"]["repo-tests"]
    assert "".join(str(job.get("if", "")).split()) == "inputs.test-dirs!=''"


def test_the_deploy_gates_are_registered_in_the_conventions_suite():
    # Registered where every consumer already runs them: a new suite would need a new job
    # in each caller before anything ran at all.
    conventions = _suite_files()["conventions"]
    for name in ("test_deploy_only_from_reviewed_ci.py", "test_deploy_paths_have_codeowners.py"):
        assert name in conventions, f"{name} is not run by the conventions suite"


def test_deploy_enforce_is_threaded_from_the_caller_to_the_gate_process():
    # consumer -> org-checks.yml (workflow_call input) -> actions/org-gates (input) -> env.
    # A break anywhere leaves the gates advisory for ever, however a caller sets the flag.
    doc = yaml.safe_load(WORKFLOW.read_text())
    assert "deploy-enforce" in doc.get("on", doc.get(True))["workflow_call"]["inputs"]
    step = next(s for s in doc["jobs"]["org-conventions"]["steps"] if "org-gates" in s.get("uses", ""))
    assert "".join(step["with"]["deploy-enforce"].split()) == "${{inputs.deploy-enforce}}"
    action = yaml.safe_load(ACTION.read_text())
    assert action["inputs"]["deploy-enforce"]["default"] == "false"
    env = next(s for s in action["runs"]["steps"] if "GATE_FILES" in s.get("env", {}))["env"]
    assert "".join(env["ORG_GATE_DEPLOY_ENFORCE"].split()) == "${{inputs.deploy-enforce}}"
    assert "".join(env["ORG_GATE_DEFAULT_BRANCH"].split()) == "${{github.event.repository.default_branch}}"


def test_the_action_installs_what_the_deploy_gates_import():
    # The gates read workflow files with PyYAML; the action installs its own dependencies
    # and a consumer installs nothing, so the package must be on the action's pip line.
    assert re.search(r"pip install[^\n]*pyyaml", ACTION.read_text(), re.I)


def test_the_deploy_rule_is_linked_from_the_readme_and_the_gates_page():
    for page in (ROOT / "README.md", ROOT / "docs" / "org-gates.md"):
        assert "deploy-and-review.md" in page.read_text(), f"{page.name} does not link the deploy and review rule"
    rule = (ROOT / "docs" / "deploy-and-review.md").read_text()
    for needle in ("org-gate: not-a-deploy", "deploy-enforce", "CODEOWNERS", "Settings only an organisation owner can apply"):
        assert needle in rule, f"the rule page does not mention {needle!r}"
