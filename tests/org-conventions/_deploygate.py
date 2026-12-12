"""Shared analysis for the deploy gates: which workflow jobs deploy, and from what context.

Rule (docs/deploy-and-review.md): a deploy happens only from a workflow run that a merge to
the default branch started, through a GitHub environment. Two gates read this module:
test_deploy_only_from_reviewed_ci.py and test_deploy_paths_have_codeowners.py.

A JOB DEPLOYS when any of these holds (the whole heuristic; the rule page documents it):
  1. it declares an `environment`;
  2. a `run:` line matches DEPLOY_COMMANDS (comment lines and lines carrying `--dry-run`
     or `--help` are not read);
  3. a step `uses:` one of DEPLOY_ACTIONS (docker/build-push-action only with a literal
     `push: true`);
  4. it calls a reusable workflow of the same repository that has a deploying job.
A repository with a `deploy/` directory and NO deploying job at all is reported too
(`deploy-outside-ci`): whatever is in that directory reaches production some other way.

False negatives are accepted and listed on the rule page (a deploy over ssh/rsync, behind
a script not named for deploying, in a remote reusable workflow, in a composite action).
A false positive is suppressed in the workflow file, on a YAML comment line of its own
inside the job or directly above it:    # org-gate: not-a-deploy <reason>
(for `deploy-outside-ci`, the same line in a file `deploy/.org-gate`).
The reason is required, and every suppression is printed, so none is silent. A marker
answers only the finding it is written for: a job marked not-a-deploy still counts when
the CODEOWNERS gate decides whether it applies, and that gate has its own marker, a
comment line in the CODEOWNERS file:    # org-gate: codeowners-not-required <reason>

Scope: the whole repository's workflows, not the pull request's range — a deploy path that
already exists is the risk. That is why both gates are ADVISORY until a repository opts in
(`deploy-enforce: "true"` -> ORG_GATE_DEPLOY_ENFORCE), the same rollout as the placeholder
and help gates.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ENFORCE_ENV = "ORG_GATE_DEPLOY_ENFORCE"
DEFAULT_BRANCH_ENV = "ORG_GATE_DEFAULT_BRANCH"
WORKFLOW_DIR = ".github/workflows"
# A marker is a YAML comment line of its own. Text inside a scalar (a `run:` script that
# prints or comments the same words) is not a marker: _job_spans blanks those lines.
MARKER_RE = re.compile(r"^\s*#\s*org-gate:\s*([a-z][a-z-]*)(?![\w-])(.*)$")
NOT_A_DEPLOY = "not-a-deploy"                    # answers the deploy gate, for one job
CODEOWNERS_NOT_REQUIRED = "codeowners-not-required"   # answers the CODEOWNERS gate only
DEPLOY_DIR = "deploy"
REPO_MARKER_FILE = ".org-gate"
MARKER_HINT = "if this job does not deploy, say so in the workflow file: `# org-gate: not-a-deploy <reason>`"
ENFORCE_HINT = 'advisory until this repository sets `deploy-enforce: "true"`'

# (label, pattern) — matched against each line of a step's `run:` script.
_ARGS = r"[^\n|;&]*?"   # the rest of one simple command, lazily
DEPLOY_COMMANDS: tuple[tuple[str, re.Pattern], ...] = tuple((label, re.compile(rx)) for label, rx in (
    ("kubectl (mutating verb)",
     rf"\bkubectl\b{_ARGS}\b(?:apply|replace|patch|set\s+image|rollout\s+(?:restart|undo)|delete|scale)\b"),
    ("helm upgrade/install/rollback", r"\bhelm\s+(?:upgrade|install|rollback)\b"),
    ("gcloud ... deploy", rf"\bgcloud\b{_ARGS}\bdeploy\b"),
    ("wrangler deploy/publish", rf"\bwrangler\b{_ARGS}\b(?:deploy|publish)\b"),
    ("flyctl deploy", r"\b(?:flyctl|fly)\s+deploy\b"),
    ("vercel deploy", rf"\bvercel\b{_ARGS}(?:\bdeploy\b|--prod\b)"),
    ("netlify deploy", r"\bnetlify\s+deploy\b"),
    ("firebase deploy", r"\bfirebase\s+deploy\b"),
    ("terraform apply", rf"\bterraform\b{_ARGS}\bapply\b"),
    ("docker push", r"\bdocker\s+(?:image\s+)?push\b"),
    ("docker build --push", rf"\bdocker\s+(?:buildx\s+)?build\b{_ARGS}--push\b"),
    ("deploy script", r"(?:^|[\s/\"'=(])deploy[\w.-]*\.(?:sh|py|js|mjs|cjs|ts)\b"),
    ("deploy task (make/npm/pnpm/yarn/bun/just)",
     r"\b(?:make|just)\s+(?:-\S+\s+)*deploy[\w:-]*|\b(?:npm|pnpm|bun)\s+run\s+deploy[\w:-]*|\byarn\s+(?:run\s+)?deploy[\w:-]*"),
    ("bulk data script (backfill/bulk import/mass post)",
     r"(?:^|[\s/\"'=(])(?:backfill|bulk[-_]?import|mass[-_]?post)[\w.-]*\.(?:sh|py|js|mjs|cjs|ts)\b"),
))
NOT_A_RUN_RE = re.compile(r"--dry-run\b|--help\b")

DEPLOY_ACTIONS = frozenset({
    "google-github-actions/deploy-cloudrun", "google-github-actions/deploy-appengine",
    "google-github-actions/deploy-cloud-functions", "cloudflare/wrangler-action", "cloudflare/pages-action",
    "actions/deploy-pages", "peaceiris/actions-gh-pages", "azure/webapps-deploy",
    "aws-actions/amazon-ecs-deploy-task-definition", "appleboy/ssh-action",
})
PUSH_ACTION = "docker/build-push-action"

# Events whose run uses the default branch's workflow file and code.
DEFAULT_BRANCH_EVENTS = frozenset({"workflow_dispatch", "schedule", "repository_dispatch", "workflow_call"})
# Events that start before a review has concluded.
REVIEW_PENDING_EVENTS = frozenset({
    "pull_request", "pull_request_target", "pull_request_review", "pull_request_review_comment",
    "issue_comment", "issues", "discussion", "discussion_comment",
})
# Events for which `github.ref` is NOT the default branch, so a ref guard excludes them.
# (pull_request_target and issue_comment run with the default branch as github.ref.)
REF_GUARDABLE_EVENTS = frozenset({
    "push", "pull_request", "pull_request_review", "pull_request_review_comment", "release", "merge_group",
})


@dataclass(frozen=True)
class Finding:
    path: str
    line: int      # 0: the finding is about the repository, not a line of a file
    job: str
    code: str      # unreviewed-trigger | no-environment | marker-without-reason | deploy-outside-ci
    message: str


@dataclass(frozen=True)
class DeployJob:
    path: str
    line: int
    job: str
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class Suppression:
    path: str
    line: int
    job: str
    reason: str


@dataclass
class Report:
    workflow_files: list[str] = field(default_factory=list)
    detected_jobs: list[DeployJob] = field(default_factory=list)   # before any marker
    deploy_jobs: list[DeployJob] = field(default_factory=list)     # after not-a-deploy markers
    findings: list[Finding] = field(default_factory=list)
    suppressions: list[Suppression] = field(default_factory=list)
    unparsed: list[tuple[str, str]] = field(default_factory=list)

    def summary(self) -> str:
        return (f"{len(self.workflow_files)} workflow file(s), {len(self.deploy_jobs)} deploying job(s), "
                f"{len(self.findings)} finding(s), {len(self.suppressions)} suppressed")


def enforce() -> bool:
    return os.environ.get(ENFORCE_ENV, "").strip().lower() in ("1", "true")


def default_branches() -> frozenset[str]:
    """The default branch CI names, else the two conventional names."""
    named = os.environ.get(DEFAULT_BRANCH_ENV, "").strip()
    return frozenset({named}) if named else frozenset({"main", "master"})


# ---- guards ---------------------------------------------------------------------------
_EVENT_EQ = r"github\.event_name\s*==\s*'[\w-]+'"
_EVENT_NAME_RE = re.compile(r"github\.event_name\s*==\s*'([\w-]+)'")
_EVENT_SET_RE = re.compile(rf"{_EVENT_EQ}(?:\s*\|\|\s*{_EVENT_EQ})+")
_EVENT_GROUP_RE = re.compile(rf"\(\s*({_EVENT_EQ}(?:\s*\|\|\s*{_EVENT_EQ})+)\s*\)")


def guard_excludes(expr, event: str, defaults: frozenset[str]) -> bool:
    """Does this `if:` expression keep the job (or step) from running on `event`?

    A deliberately small reading, not an evaluator. A disjunction made only of
    `github.event_name == '…'` comparisons (bare, or in parentheses) is read as a set of
    events; any other `||` makes the answer no. Otherwise the answer is yes when a conjunct
    is `github.event_name != '<event>'`, or names only OTHER events with `==`, or — for
    events whose ref is not the default branch — compares `github.ref`/`github.ref_name`
    with the default branch. Anything else is "not excluded": the finding stays and the
    marker is the way out.
    """
    if expr is False:
        return True
    if not isinstance(expr, str):
        return False
    norm = re.sub(r"\s+", " ", expr.replace('"', "'")).strip()
    if norm.startswith("${{") and norm.endswith("}}"):
        norm = norm[3:-2].strip()
    if norm.lower() == "false":
        return True
    if not norm:
        return False
    if _EVENT_SET_RE.fullmatch(norm):
        norm = f"({norm})"
    norm = _EVENT_GROUP_RE.sub(lambda m: "event_in:" + ",".join(_EVENT_NAME_RE.findall(m.group(1))) + ";", norm)
    if "||" in norm:
        return False
    if re.search(rf"github\.event_name\s*!=\s*'{re.escape(event)}'", norm):
        return True
    for names in re.findall(r"event_in:([\w,-]+);", norm):
        if event not in names.split(","):
            return True
    if any(named != event for named in _EVENT_NAME_RE.findall(norm)):
        return True
    if event in REF_GUARDABLE_EVENTS:
        for branch in defaults:
            b = re.escape(branch)
            if re.search(rf"github\.ref\s*==\s*'refs/heads/{b}'|github\.ref_name\s*==\s*'{b}'", norm):
                return True
    return False


# ---- triggers -------------------------------------------------------------------------
def _as_list(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(v) for v in value if v is not None]
    return []


def _events(doc: dict) -> dict[str, object]:
    on = doc.get("on", doc.get(True))    # PyYAML reads a bare `on` key as True (YAML 1.1)
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return {e: None for e in on if isinstance(e, str)}
    if isinstance(on, dict):
        return {str(k): v for k, v in on.items()}
    return {}


def trigger_problems(event: str, config, defaults: frozenset[str]) -> list[str]:
    """Why a run started by `event` is not a merge to the default branch ([] when it is)."""
    cfg = config if isinstance(config, dict) else {}
    if event in DEFAULT_BRANCH_EVENTS:
        return []
    if event == "push":
        problems = []
        branches = _as_list(cfg.get("branches"))
        if branches:
            other = [b for b in branches if b not in defaults]
            if other:
                problems.append(f"a `push` to {', '.join(other)} (not the default branch)")
        elif "branches-ignore" in cfg or "tags" not in cfg:
            problems.append("a `push` to any branch")
        if "tags" in cfg:
            problems.append("a `push` of a tag")
        return problems
    if event == "workflow_run":
        branches = _as_list(cfg.get("branches"))
        if branches and all(b in defaults for b in branches):
            return []
        return ["`workflow_run` without a `branches:` filter that names only the default branch"]
    if event in REVIEW_PENDING_EVENTS:
        return [f"`{event}`, which starts before any review has concluded"]
    return [f"`{event}`, which is not a merge to the default branch"]


# ---- jobs -----------------------------------------------------------------------------
def _environment_name(job: dict) -> str | None:
    env = job.get("environment")
    if isinstance(env, str) and env.strip():
        return env.strip()
    if isinstance(env, dict) and env.get("name"):
        return str(env["name"])
    return None


def _step_evidence(step) -> list[str]:
    if not isinstance(step, dict):
        return []
    found: list[str] = []
    run = step.get("run")
    if isinstance(run, str):
        for line in run.splitlines():
            if line.lstrip().startswith("#") or NOT_A_RUN_RE.search(line):
                continue
            found += [label for label, rx in DEPLOY_COMMANDS if rx.search(line) and label not in found]
    uses = step.get("uses")
    if isinstance(uses, str):
        name = uses.split("@", 1)[0].strip().lower()
        if name in DEPLOY_ACTIONS:
            found.append(f"uses {name}")
        elif name == PUSH_ACTION:
            push = (step.get("with") or {}).get("push") if isinstance(step.get("with"), dict) else None
            if push is True or (isinstance(push, str) and push.strip().lower() == "true"):
                found.append(f"uses {name} with push: true")
    return found


def _local_callee(job: dict) -> str | None:
    uses = job.get("uses")
    if isinstance(uses, str) and uses.startswith("./"):
        return uses[2:].split("@", 1)[0]
    return None


def _lines_inside_scalars(node) -> set[int]:
    """0-based lines that are the continuation of a multi-line scalar (block, folded, quoted)."""
    inside: set[int] = set()
    stack = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, yaml.ScalarNode):
            start, end = n.start_mark, n.end_mark
            if end.line > start.line:
                inside.update(range(start.line + 1, end.line + (1 if end.column > 0 else 0)))
        elif isinstance(n, yaml.SequenceNode):
            stack.extend(n.value)
        elif isinstance(n, yaml.MappingNode):
            for k, v in n.value:
                stack.extend((k, v))
    return inside


def _job_spans(text: str) -> dict[str, tuple[int, list[str]]]:
    """job id -> (1-based line of its key, the lines a marker for that job may sit on).

    Those lines are the job's own block plus the comment lines directly above its key.
    Comment lines trailing a block at the key's indentation belong to the NEXT job.
    """
    try:
        root = yaml.compose(text)
    except yaml.YAMLError:
        return {}
    if not isinstance(root, yaml.MappingNode):
        return {}
    jobs = next((v for k, v in root.value if getattr(k, "value", None) == "jobs"), None)
    if not isinstance(jobs, yaml.MappingNode):
        return {}
    lines = text.splitlines()
    for inside in _lines_inside_scalars(root):
        if inside < len(lines):
            lines[inside] = ""        # script or string text: never a marker, never a comment

    def is_comment(i: int, max_indent: int) -> bool:
        stripped = lines[i].lstrip()
        return stripped.startswith("#") and len(lines[i]) - len(stripped) <= max_indent

    spans: dict[str, tuple[int, list[str]]] = {}
    for key, value in jobs.value:
        start, col = key.start_mark.line, key.start_mark.column
        stop = value.end_mark.line if value.end_mark.line > start else start + 1
        stop = min(stop, len(lines))
        while stop > start + 1 and (not lines[stop - 1].strip() or is_comment(stop - 1, col)):
            stop -= 1
        first = start
        while first > 0 and is_comment(first - 1, col):
            first -= 1
        spans[str(key.value)] = (start + 1, lines[first:stop])
    return spans


def _marker(block: list[str], kind: str = NOT_A_DEPLOY) -> tuple[bool, str, int]:
    """(a marker of `kind` is present, its reason — empty when it gives none, its index in block)."""
    present, reason, at = False, "", 0
    for i, line in enumerate(block):
        m = MARKER_RE.match(line)
        if m and m.group(1) == kind:
            text = m.group(2).strip(" \t:-—.")
            if re.search(r"\w", text) and not reason:
                reason, at = text, i
            present = True
    return present, reason, at


@dataclass
class _Job:
    path: str
    name: str
    line: int
    body: dict
    block: list[str]
    environment: str | None = None
    step_evidence: list[tuple[str, object]] = field(default_factory=list)   # (label, step `if`)
    callee: str | None = None
    calls_deploy: bool = False

    @property
    def deploys(self) -> bool:
        return bool(self.environment or self.step_evidence or self.calls_deploy)

    @property
    def suppressed(self) -> bool:
        present, reason, _at = _marker(self.block)
        return present and bool(reason)

    def evidence(self) -> tuple[str, ...]:
        out = [f"declares environment '{self.environment}'"] if self.environment else []
        out += [label for label, _if in self.step_evidence]
        if self.calls_deploy:
            out.append(f"calls the reusable deploy workflow {self.callee}")
        return tuple(dict.fromkeys(out))


def _load(root: Path, report: Report) -> tuple[dict[str, dict], list[_Job]]:
    docs: dict[str, dict] = {}
    jobs: list[_Job] = []
    wf_dir = root / WORKFLOW_DIR
    files = sorted(p for p in wf_dir.iterdir() if p.is_file() and p.suffix in (".yml", ".yaml")) if wf_dir.is_dir() else []
    for path in files:
        rel = f"{WORKFLOW_DIR}/{path.name}"
        report.workflow_files.append(rel)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
            doc = yaml.safe_load(text)
        except (OSError, yaml.YAMLError) as exc:
            report.unparsed.append((rel, f"{type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}"))
            continue
        if not isinstance(doc, dict):
            continue
        docs[rel] = doc
        spans = _job_spans(text)
        declared = doc.get("jobs")
        for name, body in (declared.items() if isinstance(declared, dict) else []):
            if not isinstance(body, dict):
                continue
            line, block = spans.get(str(name), (1, []))
            job = _Job(rel, str(name), line, body, block, environment=_environment_name(body), callee=_local_callee(body))
            steps = body.get("steps")
            for step in (steps if isinstance(steps, list) else []):
                job.step_evidence += [(label, step.get("if")) for label in _step_evidence(step)]
            jobs.append(job)
    return docs, jobs


def analyse_repo(root: Path, defaults: frozenset[str] | None = None) -> Report:
    """Read every workflow under `.github/workflows/` and report deploying jobs and findings."""
    defaults = defaults or default_branches()
    report = Report()
    docs, jobs = _load(Path(root), report)

    # A caller of a local reusable workflow deploys when that workflow has a deploying,
    # unsuppressed job; repeat so that a chain of callers settles.
    for _ in range(len(jobs) + 1):
        deploying_files = {j.path for j in jobs if j.deploys and not j.suppressed}
        changed = False
        for j in jobs:
            calls = j.callee in deploying_files
            if calls != j.calls_deploy:
                j.calls_deploy, changed = calls, True
        if not changed:
            break

    for j in jobs:
        if not j.deploys:
            continue
        detected = DeployJob(j.path, j.line, j.name, j.evidence())
        report.detected_jobs.append(detected)
        present, reason, _at = _marker(j.block)
        if present and reason:
            report.suppressions.append(Suppression(j.path, j.line, j.name, reason))
            continue
        report.deploy_jobs.append(detected)
        if present:
            report.findings.append(Finding(j.path, j.line, j.name, "marker-without-reason",
                f"job '{j.name}' carries `# org-gate: not-a-deploy` without a reason; a marker without a reason suppresses nothing"))

        job_if = j.body.get("if")
        problems: list[str] = []
        reachable: list[str] = []
        for event, config in _events(docs[j.path]).items():
            for problem in trigger_problems(event, config, defaults):
                if guard_excludes(job_if, event, defaults):
                    continue
                # Evidence that this event can actually reach: the environment and a call
                # are the job's own; a step may carry its own guard.
                here = [f"declares environment '{j.environment}'"] if j.environment else []
                here += [f"calls the reusable deploy workflow {j.callee}"] if j.calls_deploy else []
                here += [label for label, step_if in j.step_evidence if not guard_excludes(step_if, event, defaults)]
                if here:
                    problems.append(problem)
                    reachable = list(dict.fromkeys(reachable + here))
        if problems:
            report.findings.append(Finding(j.path, j.line, j.name, "unreviewed-trigger",
                f"job '{j.name}' deploys ({'; '.join(reachable)}) and can run on {'; on '.join(dict.fromkeys(problems))} "
                f"— deploy only from a merge to the default branch (guard the job with `if:`, or move it to a default-branch workflow)"))
        if not j.environment and not j.callee:
            report.findings.append(Finding(j.path, j.line, j.name, "no-environment",
                f"job '{j.name}' deploys ({'; '.join(j.evidence())}) but declares no `environment:` "
                f"— required reviewers, deployment history and environment-scoped credentials do not apply"))

    _deploy_outside_ci(Path(root), report)
    return report


def _deploy_outside_ci(root: Path, report: Report) -> None:
    """A `deploy/` directory that no workflow job deploys is deployed some other way."""
    if not (root / DEPLOY_DIR).is_dir() or report.deploy_jobs:
        return
    marker_file = root / DEPLOY_DIR / REPO_MARKER_FILE
    rel = f"{DEPLOY_DIR}/{REPO_MARKER_FILE}"
    if marker_file.is_file():
        present, reason, at = _marker(marker_file.read_text(encoding="utf-8", errors="replace").splitlines())
        if present and reason:
            report.suppressions.append(Suppression(rel, at + 1, "(repository)", reason))
            return
    report.findings.append(Finding(f"{DEPLOY_DIR}/", 0, "(repository)", "deploy-outside-ci",
        f"the repository has a `{DEPLOY_DIR}/` directory but no workflow job that deploys: what is in it reaches "
        f"production some other way than a reviewed workflow run — add a deploy workflow, or say why not in "
        f"`{rel}`: `# org-gate: not-a-deploy <reason>`"))


def _guarded(label: str, fn, *args):
    """Run one gate's whole reading step: while advisory, any error in it is a warning.

    Other repositories run these gates on every pull request. Nothing in this module — a
    defect, an unreadable file, an odd checkout — may turn their pull requests red before
    they opted in; once a repository enforces, the error is raised, because a gate that
    cannot look must not pass. Returns None when the step did not complete.
    """
    try:
        return fn(*args)
    except Exception as exc:   # noqa: BLE001 — see the docstring: advisory mode only
        if enforce():
            raise
        print(f"::warning::org-gate {label} did not complete ({type(exc).__name__}: {exc}); nothing was checked")
        return None


def analyse_for_gate(root: Path) -> Report | None:
    """analyse_repo for a gate test, behind the advisory guard."""
    return _guarded("deploy analysis", lambda: analyse_repo(root))


@dataclass(frozen=True)
class CodeownersCheck:
    applies: bool
    findings: tuple[str, ...] = ()
    suppression: Suppression | None = None


def _codeowners_check(root: Path, report: Report) -> CodeownersCheck:
    if not codeowners_applies(root, report):
        return CodeownersCheck(False)
    return CodeownersCheck(True, tuple(codeowners_findings(root, report)), codeowners_suppression(root))


def codeowners_for_gate(root: Path, report: Report) -> CodeownersCheck | None:
    """Everything the CODEOWNERS gate reads (the deploy/ scan, the CODEOWNERS file), behind
    the same advisory guard as the analysis."""
    return _guarded("codeowners check", _codeowners_check, root, report)


# ---- CODEOWNERS -----------------------------------------------------------------------
CODEOWNERS_LOCATIONS = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")   # the order GitHub reads
MAX_DEPLOY_FILES = 200


def codeowners_applies(root: Path, report: Report) -> bool:
    """Decided from what was DETECTED, before any not-a-deploy marker: that marker answers
    the deploy gate for one job and must not switch this gate off as well."""
    return bool(report.detected_jobs) or (Path(root) / DEPLOY_DIR).is_dir()


def _codeowners_located(root: Path) -> str | None:
    return next((loc for loc in CODEOWNERS_LOCATIONS if (Path(root) / loc).is_file()), None)


def codeowners_suppression(root: Path) -> Suppression | None:
    """This gate's own marker: a `# org-gate: codeowners-not-required <reason>` comment line
    in the CODEOWNERS file. A not-a-deploy marker is not one."""
    located = _codeowners_located(root)
    if located is None:
        return None
    lines = (Path(root) / located).read_text(encoding="utf-8", errors="replace").splitlines()
    present, reason, at = _marker(lines, CODEOWNERS_NOT_REQUIRED)
    return Suppression(located, at + 1, "(codeowners)", reason) if present and reason else None


def _codeowners_rules(text: str) -> list[tuple[re.Pattern, list[str]]]:
    rules = []
    for line in text.splitlines():
        tokens = line.split("#", 1)[0].split()
        if not tokens:
            continue
        owners = [t for t in tokens[1:] if "@" in t]
        rules.append((_codeowners_regex(tokens[0]), owners))
    return rules


def _codeowners_regex(pattern: str) -> re.Pattern:
    """A CODEOWNERS pattern as a regex over repository-relative POSIX paths.

    An approximation of GitHub's matcher, covering what an entry for a directory needs: a
    leading `/` or an inner `/` anchors at the root, a name alone matches at any depth, a
    directory matches everything below it, and `dir/*` matches direct children only.
    """
    anchored = pattern.startswith("/") or "/" in pattern.strip("/")
    body = pattern.lstrip("/")
    dir_only = body.endswith("/")
    body = body.rstrip("/")
    direct_children = body.endswith("/*")
    out, i = "", 0
    while i < len(body):
        if body.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif body.startswith("**", i):
            out, i = out + ".*", i + 2
        elif body[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif body[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(body[i]), i + 1
    tail = "" if direct_children else ("/.*" if dir_only else "(?:/.*)?")
    return re.compile("^" + ("" if anchored else "(?:.*/)?") + out + tail + "$")


def _owners_for(path: str, rules: list[tuple[re.Pattern, list[str]]]) -> list[str]:
    owners: list[str] = []
    for rx, who in rules:        # the last matching entry wins, as on GitHub
        if rx.match(path):
            owners = who
    return owners


def _paths_needing_owners(root: Path, report: Report) -> list[str]:
    paths = list(report.workflow_files)
    deploy = root / DEPLOY_DIR
    if deploy.is_dir():
        files = sorted(p.relative_to(root).as_posix() for p in deploy.rglob("*") if p.is_file())
        paths += files[:MAX_DEPLOY_FILES]
    return paths


def codeowners_findings(root: Path, report: Report) -> list[str]:
    """Findings for a repository the CODEOWNERS gate applies to ([] when covered)."""
    root = Path(root)
    if codeowners_suppression(root) is not None:
        return []
    needing = _paths_needing_owners(root, report)
    located = _codeowners_located(root)
    what = " and ".join(w for w, on in (("deploying workflows", bool(report.detected_jobs)),
                                        (f"a `{DEPLOY_DIR}/` directory", (root / DEPLOY_DIR).is_dir())) if on)
    if located is None:
        return [f"no CODEOWNERS file ({', '.join(CODEOWNERS_LOCATIONS)}) although the repository has {what}: "
                f"add entries with an owner for `/{WORKFLOW_DIR}/`" + (f" and `/{DEPLOY_DIR}/`" if (root / DEPLOY_DIR).is_dir() else "")]
    text = (root / located).read_text(encoding="utf-8", errors="replace")
    uncovered = [p for p in needing if not _owners_for(p, _codeowners_rules(text))]
    if not uncovered:
        return []
    shown = ", ".join(uncovered[:10]) + (f" (+{len(uncovered) - 10} more)" if len(uncovered) > 10 else "")
    bare = _marker(text.splitlines(), CODEOWNERS_NOT_REQUIRED)[0]
    return [f"{located} has no entry with an owner for: {shown}"
            + (f" (the `# org-gate: {CODEOWNERS_NOT_REQUIRED}` marker without a reason suppresses nothing)" if bare else "")]
