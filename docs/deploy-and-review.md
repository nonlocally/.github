# Deploys go through CI, and every change is reviewed

An organisation rule for every repository of [nonlocally](https://github.com/nonlocally).
It has three parts: what the rule is, what a gate in this repository checks, and what
only an organisation owner can switch on in GitHub's settings.

The lessons behind it, in general terms: a deploy done by hand left production on a
release nobody had reviewed while the deploy workflow was failing unnoticed; a bulk import
changed what a public site showed without a review; a repository left out of review
merged a change that acts outside the organisation.

## 1. The rule

### Deploys

1. **A deploy happens only from a workflow run in CI.** The run is started by a merge to
   the default branch, or by a manual dispatch of that same workflow on the default
   branch. Never from a developer machine, and never from an agent session.
2. **The deploying job declares a GitHub `environment`.** That is what makes required
   reviewers, the deployment history and environment-scoped credentials apply.
3. **The job verifies health after the deploy**, and on failure rolls back or fails
   loudly. A deploy workflow that is red is an incident, not background noise: production
   must not stay on an older release while the workflow fails.
4. **The deploy leaves a record**: the environment's deployment entry, with the commit.
5. **Credentials come from OIDC or from the environment.** No stored long-lived key where
   the target supports OIDC.
6. **A bulk data operation that changes what a public site shows is a deploy.** Imports,
   backfills and mass postings go through a reviewed pull request and a workflow, like
   code. Above **100 records** created, changed or removed in one operation, the
   organisation owner's explicit approval is recorded on the pull request before it runs.
   A repository may set a lower number in its own documentation, not a higher one.

### Reviews

1. **Every pull request gets a review at its current head before it merges.**
2. **An approval is void when the head moves.** A new commit needs a new review.
3. **No self-approval**: the account or agent session that wrote the change does not
   approve it.
4. **A second, independent approving read** for changes to: deploy workflows and deploy
   configuration; gates, judges and verifiers; review automation; access and secrets
   handling; bulk imports.
5. **No repository is exempt.** A repository whose *content* its owner reviews in person
   still gets automated review of its *code and workflows*.
6. **CODEOWNERS covers `.github/workflows/` and the deploy paths**, so that the second
   read is requested from someone in particular.

## 2. What a gate checks

Two gates in the `conventions` suite of [`actions/org-gates`](org-gates.md) read the
repository's workflows on every pull request. Both look at the **whole repository**, not
the pull request's range: a deploy path that already exists is the risk.

### Rollout: advisory until a repository opts in

Both gates **warn and pass** by default. Findings appear as `::warning` annotations on the
pull request; no check turns red. A repository opts in to failing with one line on its
caller of `org-checks.yml`:

```yaml
jobs:
  org-checks:
    uses: nonlocally/.github/.github/workflows/org-checks.yml@main
    with:
      deploy-enforce: "true"
```

This is the same per-repository switch as `placeholder-enforce` and `help-enforce`: it
does not flip every repository at once. While a gate is advisory, nothing it does can
fail a pull request: an error anywhere in its reading (its own analysis, an unreadable
workflow, CODEOWNERS file or `deploy/` directory) is a warning too. Once enforced, the
same error fails, because a gate that cannot look must not pass.

### deploy-via-ci

**File**: `tests/org-conventions/test_deploy_only_from_reviewed_ci.py`
(analysis in `tests/org-conventions/_deploygate.py`).

**A job deploys** when any of these holds:

| Evidence | Detail |
|---|---|
| it declares an `environment` | a name, or a mapping with `name` |
| a `run:` line matches a deploy command | `kubectl` with `apply`, `replace`, `patch`, `set image`, `rollout restart`, `rollout undo`, `delete` or `scale`; `helm upgrade`/`install`/`rollback`; `gcloud … deploy`; `wrangler deploy`/`publish`; `flyctl deploy`; `vercel deploy`/`--prod`; `netlify deploy`; `firebase deploy`; `terraform apply`; `docker push`; `docker build --push` |
| a `run:` line runs a deploy script or task | a script whose file name starts with `deploy` (`.sh`, `.py`, `.js`, `.mjs`, `.cjs`, `.ts`); `make deploy`, `just deploy`, `npm`/`pnpm`/`bun run deploy`, `yarn deploy` |
| a `run:` line runs a bulk data script | a script whose file name starts with `backfill`, `bulk_import`/`bulk-import` or `mass_post`/`mass-post` |
| a step `uses:` a deploy action | `google-github-actions/deploy-cloudrun`, `deploy-appengine`, `deploy-cloud-functions`; `cloudflare/wrangler-action`, `cloudflare/pages-action`; `actions/deploy-pages`; `peaceiris/actions-gh-pages`; `azure/webapps-deploy`; `aws-actions/amazon-ecs-deploy-task-definition`; `appleboy/ssh-action`; `docker/build-push-action` with a literal `push: true` |
| it calls a reusable workflow of the same repository that has a deploying job | `uses: ./.github/workflows/<file>` |

Comment lines, and lines that carry `--dry-run` or `--help`, are not read.

**Findings**

- `unreviewed-trigger` — a deploying job can run on something other than a merge to the
  default branch: a `pull_request` (or `pull_request_target`, `issue_comment`, and the
  other events that start before a review has concluded), a `push` to another branch, to
  any branch or of a tag, a `release`, a `workflow_run` without a default-branch filter.
  `workflow_dispatch`, `schedule` and `repository_dispatch` are accepted: they run the
  default branch's workflow.
- `no-environment` — a deploying job declares no `environment`.
- `deploy-outside-ci` — the repository has a `deploy/` directory but no deploying job at
  all: whatever is in that directory reaches production some other way.
- `marker-without-reason` — see the escape hatch.

**Guards the gate understands.** A job (or, for command and action evidence, a step) is
taken not to run on an event when its `if:` is a conjunction containing
`github.event_name != '<event>'`, or names only other events with
`github.event_name == '…'` (a disjunction made only of such comparisons is read as a set),
or — for `push`, `pull_request` and `release` — compares `github.ref` or
`github.ref_name` with the default branch. Any other `||` is not evaluated: the finding
stays.

**Escape hatch — explicit, reviewed, never silent.** A job that matches but does not
deploy says so in the workflow file, on a YAML comment line of its own, inside the job or
directly above it:

```yaml
jobs:
  image-test:
    # org-gate: not-a-deploy pushes to the job-local registry service only
```

The reason is required; a marker without one suppresses nothing and is itself a finding.
Only a YAML comment counts: the same words inside a `run:` script, a string or a step
name are script text and suppress nothing. Every suppression is printed as its own
`::notice` on each run, and the marker is a line in the diff for the reviewer. For
`deploy-outside-ci` the same line goes in a file `deploy/.org-gate`.

A marker answers only the finding it is written for. It does not switch off the
CODEOWNERS gate below, which has its own.

**Known gaps (false negatives).** The gate reads workflow files; it cannot see:

- a deploy from a laptop or an agent session — only the `deploy-outside-ci` hint, and
  only when the repository has a `deploy/` directory. Closing this needs the settings in
  section 3 (credentials that exist only in an environment);
- a deploy over `ssh`, `rsync` or `scp`, a `docker compose up` on a self-hosted runner,
  or a script not named for deploying;
- a deploy inside a composite action, or in a reusable workflow of another repository;
- a manual dispatch on a branch other than the default (restrict the environment's
  deployment branches, section 3);
- a guard inherited through `needs:` (the gate may then report a job that cannot run:
  use the marker);
- whether the job really verifies health, rolls back, or uses OIDC;
- the size of a bulk data operation, and whether the owner approved it;
- a default branch that is not `main` or `master` when the event carries no repository
  payload.

### deploy-codeowners

**File**: `tests/org-conventions/test_deploy_paths_have_codeowners.py`.

**Applies** when the repository has a deploying job as detected above — **before** any
`not-a-deploy` marker, so marking a job does not remove this requirement — or a `deploy/`
directory at its root; skips otherwise.

**Fails (when enforced)** unless a CODEOWNERS file (`.github/CODEOWNERS`, `CODEOWNERS` or
`docs/CODEOWNERS`) has an entry with at least one owner covering every workflow file and
every file under `deploy/`. The last matching entry wins, as on GitHub; an entry without
an owner un-assigns. For example:

```
/.github/workflows/  @nonlocally/release-owners
/deploy/             @nonlocally/release-owners
```

**Escape hatch.** This gate's own marker, a comment line in the CODEOWNERS file, with a
required reason, printed as a `::notice` on each run:

```
# org-gate: codeowners-not-required <reason>
```

**Known gaps.** The pattern matching approximates GitHub's. The gate does not check that
the named owners exist, nor that code-owner review is *required* — that is a setting.

## 3. Settings only an organisation owner can apply

No gate can enforce these; nothing in this repository changes them. Checklist, per
repository (or once, as an organisation ruleset):

- [ ] **Branch ruleset on the default branch: require a pull request** — no direct
      pushes, no force pushes, no deletion, no bypass list.
- [ ] **Required approving reviews: at least 1**; require review from **code owners**.
- [ ] **Dismiss stale approvals when new commits are pushed**, and **require approval of
      the most recent push** by someone other than its author.
- [ ] **Required status checks** at the current head: the repository's own tests and
      `Org conventions`.
- [ ] **A team for the second read** (for example `release-owners`), named in each
      repository's CODEOWNERS for `.github/workflows/`, the deploy paths and the gate,
      judge and verifier paths.
- [ ] **Environments** (`production`, and `staging` where there is one) with **required
      reviewers**, **prevent self-review**, and **deployment branches limited to the
      default branch**.
- [ ] **Deploy credentials stored only as environment secrets, or issued by OIDC** with
      a trust condition on the repository, the default branch and the environment. Remove
      long-lived deploy keys from repository and organisation secrets, and from machines.
- [ ] **Automated review enabled on every repository**, with no exclusion list.
- [ ] **Opt each deploying repository in** to `deploy-enforce: "true"` once its advisory
      warnings are resolved or marked.
