# Reusable Verification Actions Policy

> **Status**: Required
> **Effective**: 2026-12-31
> **Scope**: Every repository in **nonlocally** that creates or changes a reproduction, or code that verifies one
> **Companion to**: [REVIEW.md](./REVIEW.md), [docs/contract-testing.md](./docs/contract-testing.md), [docs/org-gates.md](./docs/org-gates.md), [docs/ai-native-sdlc.md](./docs/ai-native-sdlc.md)
> **Checker**: `scripts/check_verification_actions.py`, run by `tests/org-conventions/test_verification_actions.py` through the shared `org-checks.yml` workflow

## Principle

The required set of tests is defined by this policy; existing stricter requirements, including symbolic-first modeling and TCB anchoring, continue to apply. If an existing org policy is stricter, the stricter rule wins, consistent with [REVIEW.md](./REVIEW.md).

**Write each verification test once, as an executable Action, and reuse it for every applicable asset.** A reproduction is accepted only when every test required for its type passes. A visual or pixel similarity score on its own never passes.

The word "Action" in this policy means a node in neo4j-shared, not a GitHub Action.

### Contributor quick start

1. Classify the reproduction by its type and collect every test required for that type (Section 1).
2. Look up the required tests in neo4j-shared and bind existing Actions to the asset (Section 3). Write a new Action only if the lookup finds nothing suitable.
3. Run the bound Actions on Propagator and submit the bindings and results through `Englund-Garage/kg-submissions` (Section 2).
4. Claim the reproduction as verified only after the acceptance check finds a current passing result for every required test.

This policy applies when a change creates or modifies a reproduction, a renderer or model that produces a reproduction, verification code, or a claim that a reproduction is verified. Ordinary unit tests that are not submitted as verification Actions are outside its scope.

### Related policies

| Policy | Relationship to this policy |
|---|---|
| `Englund-Garage/.github`: `TCB_RIGOR_POLICY.md` (Englund-Garage/.github PR #199, proposed; visible to members with access) | Defines the anchored trusted computing base and Lean certificate requirements. Physical data checked by FIG-DATA and the CAD or physical-twin tests MUST satisfy this TCB gate. Its `scripts/check_tcb_rigor.py`, `actions/tcb-rigor` and `.github/workflows/tcb-rigor.yml` remain separate from the header lint here. |
| `Englund-Garage/.github`: `PHOTONICS_WORK_CONTRACT_POLICY.md` (Englund-Garage/.github PR #212, proposed; visible to members with access) | The CI ratchet for Photonics work contracts, implemented by `scripts/check_photonics_wc.py`. Its score-provenance, physics, convergence, job-provenance, critic and TCB gates remain required for repositories in its scope. Passing this policy does not waive a failed ratchet gate, and passing the ratchet does not waive any reproduction test here. |
| [docs/ai-native-sdlc.md](./docs/ai-native-sdlc.md) | Provides the AI-native SDLC review practices, together with [REVIEW.md](./REVIEW.md). New verification Actions and changes to this shared gate are reviewed under those rules. |
| [docs/contract-testing.md](./docs/contract-testing.md) | Continue to govern repository contract tests. |
| [REVIEW.md](./REVIEW.md) | Defines the four review passes and independent approval. |

`TCB_RIGOR_POLICY.md` and `PHOTONICS_WORK_CONTRACT_POLICY.md` are not yet on `Englund-Garage/.github` main. Until those pull requests merge, use `Englund-Garage/axiomatic-world-model` and LeanEDA as described in Section 1, and follow [docs/contract-testing.md](./docs/contract-testing.md).

## 1. Tests by reproduction type (RVA-1)

Every paper figure, table, equation, text passage, page layout, CAD model and physical twin MUST be linked to the full set of reusable tests for its type. The required set is linked once to the asset-type node in neo4j-shared; individual assets inherit it and may add tests. Removing a required test from the type requires a reviewed kg-submissions change.

| Reproduction type | Required checks |
|---|---|
| Figure (and every panel and inset) | The ten atomic figure tests below |
| Table | Rows, columns and headers; every cell value, unit and uncertainty; captions and footnotes; agreement with the source data or model |
| Equation | Parsed symbolic equivalence, with numerical sampling where symbolic proof is unavailable; symbols, subscripts, units and domains; typesetting and numbering |
| Text | Completeness, order and exact content against the source; headings, references and footnotes; no added or dropped passages |
| Page layout | Page count and size, margins, columns, reading order, placement of figures, tables and captions, fonts, overflow and overlap |
| CAD or physical twin | Geometry and dimensions with units and tolerances; topology and connectivity; interference and clearances; materials and interfaces; physical behavior against the anchored model or measurements within its validity regime; visual residual for rendered comparisons |

### Figure tests

| ID | Atomic test | Must compare |
|---|---|---|
| FIG-AXES | Axes | Limits, linear/log or other scale, major and minor ticks, tick labels, axis titles, rotation and skew |
| FIG-FONTS | Fonts | Family, size, weight, style and color of every text element |
| FIG-STYLE | Colors and line styles | Each series' color, dash pattern and line width, plus background and grid |
| FIG-MARKERS | Markers | Shape, size, fill, edge and placement per series |
| FIG-LEGEND | Legend | Presence, entries, order, position, frame and styling |
| FIG-INSETS | Insets | Number, position, size and frame; run every applicable figure test again inside each inset and panel |
| FIG-ANNOTATIONS | Annotations | Title and annotation text, placement, arrows and computed values |
| FIG-DATA | Data series | Agreement of every plotted series with the recorded model output, within the bound tolerance |
| FIG-NULLING | Neurosymbolic Nulling residual | Signed difference and residual in every region (axes, legend, each panel, each inset and annotations), at Gaussian scales σ = 8, 4, 2, 1 and 0 |
| FIG-VLM | Visual review | A vision-language model reviews the original, the reproduction and the signed diff. Any observed material discrepancy vetoes the pass |

- Physical figure data, waveforms, eye diagrams and quantitative annotations MUST be computed from physics anchored in the shared TCB indexed in neo4j-shared (`Englund-Garage/axiomatic-world-model`, including LeanEDA for EDA calculations). Record equations, parameter provenance, data, simulation jobs and Lean certificates, following `TCB_RIGOR_POLICY.md` when that TCB gate is adopted. Fitted model parameters MUST be labeled as fitted. Copied or hand-entered values and appearance-only fits fail.
- Neurosymbolic Nulling MUST recover the full presentation: fonts, skew, colors, ticks, line widths, markers, legend and inset placement. Presentation parameters are separate from data parameters. Nulling MUST NOT change the model-computed data.
- A test may be **not applicable** only when that feature is absent from both the original and the reproduction (for example, no legend or no inset). Record that determination as a `not_applicable` result with evidence. FIG-DATA, FIG-NULLING and FIG-VLM are always required for figures.
- **Fail closed.** A missing, skipped, errored or timed-out required test, a hash mismatch, or a single failed region fails the asset. A VLM review can veto a pass but cannot turn a failed test into a pass. Loosening a threshold after seeing a failure requires a separate reviewed change with a recorded reason.

## 2. Verification nodes are executable Actions (RVA-2)

Each verification node MUST be an `:Action` node in neo4j-shared with `kind = "verification"`. Neo4j properties cannot hold maps, so structured fields are stored as canonical JSON strings.

| Property | Requirement |
|---|---|
| `uuid` | Content-addressed identifier defined in Section 2, Program header and identity |
| `asset_types` | Header `applies_to`: list of asset types the test supports, such as `figure`, `panel`, `inset`, `table`, `equation`, `text`, `page` or `cad` |
| `content` | The executable program itself, including its contract header |
| `content_sha256` | SHA-256 of the exact stored `content` bytes |
| `program_sha256` | Header `sha256`: SHA-256 of the file body, defined below |
| `language` | Program language |
| `contract` | Header `contract_version`: versioned contract, for example `notegraph.verify.axes/1` |
| `inputs_json`, `outputs_json` | Header `inputs` and `outputs`: declared input and output schemas, with units where the value is a physical quantity |
| `default_threshold_json` | Header `threshold`: generic default threshold: metric, comparison operator and value |
| `runner` | `propagator:<image>`, with the container image pinned by digest in `runner_image` |

Link each Action to the relevant asset-type node or asset instance:

```text
(:Action)-[:APPLIES_TO {threshold_json, roi_json, params_json}]->(asset type or asset)
```

All nodes, bindings and results MUST be submitted only through a pull request to `Englund-Garage/kg-submissions` (or its sanctioned submission interface that creates such a pull request). Never write directly to any graph. Batch results into one submission per job or document where practical. Submissions remain untrusted until verified under the kg-submissions rules; publishing an Action does not certify it.

Published Actions are immutable. Changing the program or its contract creates a new Action with `DERIVED_FROM` pointing to the previous one. Existing results stay attached to the program that produced them.

### Program header and identity

Every verification program MUST have exactly these six header fields, each once, within its first 30 lines. Other `verification-action-` fields are rejected.

| Header field | Required value |
|---|---|
| `contract_version` | Versioned contract, for example `notegraph.verify.axes/1` |
| `applies_to` | Non-empty JSON list of unique generic asset types drawn from: `axis`, `cad`, `document`, `equation`, `figure`, `inset`, `page`, `panel`, `physical_twin`, `table`, `text` |
| `inputs` | Non-empty JSON object mapping each input name to a type string or a non-empty schema object |
| `outputs` | Non-empty JSON object mapping each output name to a type string or a non-empty schema object |
| `threshold` | Default threshold JSON object with exactly `metric` (non-empty string), `operator` (`<`, `<=`, `>`, `>=` or `==`) and `value` (finite number). Asset-specific overrides belong on `APPLIES_TO` |
| `sha256` | 64 lowercase hexadecimal characters: SHA-256 of the file body |

Check out `nonlocally/.github` and set `ORG_GITHUB` to that checkout. Create a `metadata.json` file containing `applies_to`, `inputs`, `outputs` and `threshold`, then run:

```bash
python3 "$ORG_GITHUB/scripts/check_verification_actions.py" \
  --seal verification_actions/axes.py --contract notegraph.verify.axes/1 \
  --metadata metadata.json
python3 "$ORG_GITHUB/scripts/check_verification_actions.py" \
  --id verification_actions/axes.py
```

```python
# verification-action-contract_version: notegraph.verify.axes/1
# verification-action-applies_to: ["figure","panel","inset"]
# verification-action-inputs: {"original":"image","reproduced":"image","binding":"object"}
# verification-action-outputs: {"status":"string","value":"number","evidence":"object"}
# verification-action-threshold: {"metric":"mismatch_count","operator":"<=","value":0}
# verification-action-sha256: 6f2ea774c48a673d8868e213d6fef60d07b90fb19ac2fdb32d57584401d0c5e2
def verify(original, reproduced, binding):
    return compare_axes(original, reproduced, binding)
```

`metadata.json` for this example:

```json
{
  "applies_to": [
    "figure",
    "panel",
    "inset"
  ],
  "inputs": {
    "original": "image",
    "reproduced": "image",
    "binding": "object"
  },
  "outputs": {
    "status": "string",
    "value": "number",
    "evidence": "object"
  },
  "threshold": {
    "metric": "mismatch_count",
    "operator": "<=",
    "value": 0
  }
}
```

`--seal` writes the header and prints `uuid`, `language`, `contract` and `sha256`. Running `--seal FILE` again preserves the existing metadata and recomputes the hash. `--id` only reads the file and prints its identity.

Use `//` comments for JavaScript, TypeScript, Go and Rust, `--` for Lean, and `#` for Python, shell, Julia and Ruby.

The **file body** is the exact UTF-8 file with all six verification-action header lines removed, including their line endings. Any shebang or encoding line remains part of the body. `program_sha256` is the SHA-256 of that body. The full stored file, including every header field, is separately protected by `content_sha256`; the runner checks both, and checks that the header metadata agrees with the Action's graph properties.

The UUID is UUIDv5 in namespace `uuid5(NAMESPACE_URL, "urn:verification-action:v1")`. The name is the compact JSON array `[language, contract, program_sha256]`, with no spaces. File paths, repository names and asset names are not part of the identity. The same program body in the same language and contract therefore yields the same node in every organization. If the same body is proposed with different interface metadata, reuse the existing Action or submit a reviewed derived version; do not overwrite the published one.

Shared helper code MUST be another Action linked by `REUSES`, and the caller MUST pin each dependency by UUID and program hash. Dependencies embedded in the program are part of its hashed bytes.

### Running and recording results

Before execution, the runner MUST recompute both hashes, verify every pinned dependency, validate inputs and resolve the binding. It MUST refuse to run on a mismatch. The Propagator job receives the program, the original and reproduced artifacts, and the resolved binding, and returns the measured value, status and evidence. Each Action's `inputs_json` and `outputs_json` define this interface, and its `runner` and `runner_image` select the execution environment.

Each run emits a `:VerificationResult`:

```text
(:VerificationResult)-[:USES]->(:Action)
(:VerificationResult)-[:VERIFIES]->(asset)
(:VerificationResult)-[:HAS_EVIDENCE]->(:Evidence)
```

The result records the Action UUID, asset UUID, `program_sha256`, contract version, effective binding and its SHA-256, the SHA-256 of the original and reproduced inputs, the **Propagator job ID**, `status` (`pass`, `fail`, `error` or `not_applicable`), measured value and threshold, and evidence with SHA-256 hashes (signed diffs, diff crops, comparison tables or VLM review). For every required test and every panel or inset, the runner emits an `error` result if execution fails, inputs are invalid or the job times out; it emits `pass` only when the declared comparison succeeds. The acceptance Action builds the required list from the asset-type bindings and the asset's own bindings, including recursive insets. It accepts the asset only if, for every item, the latest result matching the current inputs, Action and binding is `pass`, or `not_applicable` under the rule in Section 1. If the runner cannot record a result, the missing result fails acceptance.

Keep previous results; a new run adds a new result. Changing the source, the reproduction, the Action or the binding makes earlier results stale, and the affected tests MUST be rerun before the asset is claimed as passing.

## 3. Reuse before creating (RVA-3)

Follow these steps in order:

1. **Read neo4j-shared** for existing verification Actions by asset type and contract (query below).
2. If an existing Action implements the required behavior, **reuse it**. Add an `APPLIES_TO` binding and a `REUSES` link; do not copy its code.
3. If existing Actions implement it except for a constant such as a threshold, region or label, **parameterize** the existing Action through its binding. If the existing code cannot accept that parameter, propose one generalized replacement and retire the old version through a reviewed submission.
4. If a larger check can be assembled from existing tests, create or reuse a composite Action with `REUSES` links to those tests.
5. Only if none of these works, compute the content-addressed UUID, check for that UUID again, and submit a new Action. The PR MUST list the candidate Actions considered and explain why each is insufficient.
6. If neo4j-shared cannot be read, stop and retry later. An unavailable graph is not an empty search result.

### Lookup query

Parameters: `$contract`, `$asset_type`. The query includes legacy actions stored as `CodeObject` nodes.

```cypher
CALL {
  MATCH (a:Action) WHERE a.kind = 'verification' RETURN a
  UNION
  MATCH (a:CodeObject) WHERE a.kind = 'action' RETURN a
}
WITH a
WHERE coalesce(a.contract, a.action_protocol) = $contract
  AND coalesce(a.deprecated, false) = false
OPTIONAL MATCH (a)-[:APPLIES_TO]->(target)
WITH a, collect(target) AS targets
WHERE $asset_type IN coalesce(a.asset_types, [])
   OR any(t IN targets WHERE t.asset_type = $asset_type)
   OR NOT a:Action
RETURN a.uuid AS uuid,
       a.program_sha256 AS program_sha256,
       a.content_sha256 AS content_sha256,
       COUNT { MATCH (consumer)-[:REUSES]->(a) } AS reuse_links,
       COUNT { MATCH (a)-[:APPLIES_TO]->() } AS bindings,
       COUNT { MATCH (:VerificationResult)-[:USES]->(a) } AS runs
ORDER BY reuse_links DESC, bindings DESC, runs DESC, uuid
```

Before submitting a new Action, also check its computed identity with a second read query:

```cypher
MATCH (a:MathObject {uuid: $uuid})
RETURN a.uuid, a.kind, a.contract, a.program_sha256, a.content_sha256
```

Set the `uuid` parameter to the UUID printed by `--id`. If the returned node has the same `program_sha256` and contract, reuse it without creating another node. If it differs, stop and report an integrity error. Also compare candidates returned by the first lookup by program content; for legacy nodes without `program_sha256`, compare their full-content `content_sha256`.

If no exact contract matches, repeat the lookup for compatible contracts covering the same asset type before writing new code. Also search legacy `:VerificationTest` nodes for the same asset type. A legacy node may be reused only if its executable code, contract and hash can be verified; otherwise submit a migrated `:Action` linked to it with `DERIVED_FROM`.

### Content addressing

Identical programs MUST resolve to the same node. Count usage from the graph rather than storing a counter on the immutable Action:

- **Reuse count**: distinct papers, documents, twins and composite Actions that link to the Action with `REUSES`.
- **Binding count**: distinct assets and asset types connected through `APPLIES_TO`.
- **Run count**: distinct `:VerificationResult` nodes produced by the Action.

The kg-submissions pull request and the Notegraph inspector for an Action MUST show these counts when those tools are updated to support verification Actions. Every lookup result lists the most-reused compatible Actions first. The lookup query above counts relationship instances; when computed counts differ, use the distinct counts defined here.

### Why reuse is the shorter path

- **Reuse needs only bindings.** A contributor reusing an Action submits only `APPLIES_TO` and `REUSES` relationships. Creating a new Action additionally requires its executable program, positive and negative control tests, declared interfaces and a justification in the PR.
- **Prefer improving the shared library.** When several assets need the same new capability, a contributor may propose one generalized version of the shared Action. The generalized version receives the existing tests as regression controls, and consumers migrate through reviewed binding changes.
- **Visible contribution.** Pull requests and lookup results name the original Action and its usage counts. Reviewers recognize both the author of a widely reused Action and the contributor who generalized it, rather than rewarding copies.

### Duplicate audit

The kg-submissions audit flags new verification Actions that duplicate or nearly duplicate an existing Action in the same submission or in neo4j-shared. An exact duplicate MUST reuse the existing node. A near duplicate is held and returned with the existing UUID and a request to add a parameter instead of forking. The initial near-duplicate threshold is token-shingle Jaccard similarity of 0.80, or any program that differs only in instance-specific constants. Changing this threshold requires a reviewed kg-submissions change approved by the owner. A different Action is allowed only with a recorded justification and, where applicable, lineage. See the kg-submissions duplicate-audit proposal (issue #83, visible to members with access) for the audit implementation; until it lands, reviewers MUST perform this comparison manually. The author records in the PR the asset types and contracts searched, the candidate UUIDs, and the reason for each new Action. The reviewer repeats the lookup, compares program hashes and normalized programs, checks for instance-specific constants, and blocks the PR if a reusable Action was missed or the record is absent.

### Manual duplicate-check reviewer checklist (until #83 lands)

Until the automated duplicate audit in kg-submissions issue #83 is deployed, a reviewer who is not the author MUST complete this checklist for every new or changed verification Action. Paste the following read-only query into Neo4j Browser or the read-only neo4j-shared query tool. Replace only the six values in the initial `WITH` map:

- `program_sha256`: the header `sha256`.
- `content_sha256`: SHA-256 of the complete stored file.
- `uuid`: the UUID printed by `--id`.
- `contract_version` and `asset_type`: values from the header.
- `keyword`: a short description of the tested feature, such as `axes`, `fonts` or `legend`. Do not leave it empty. Repeat for each applicable asset type when the Action supports several.

```cypher
WITH {
  program_sha256: '0000000000000000000000000000000000000000000000000000000000000000',
  content_sha256: '1111111111111111111111111111111111111111111111111111111111111111',
  uuid:           'replace-with-proposed-uuid',
  contract_version: 'notegraph.verify.axes/1',
  asset_type:     'figure',
  keyword:        'axes'
} AS lookup
CALL {
  MATCH (a:Action) WHERE a.kind = 'verification' RETURN a
  UNION
  MATCH (a:CodeObject) WHERE a.kind = 'action' RETURN a
  UNION
  MATCH (a:VerificationTest) RETURN a
}
WITH lookup, a
WITH lookup, collect(DISTINCT a) AS actions
UNWIND actions AS a
OPTIONAL MATCH (a)-[:APPLIES_TO]->(target)
WITH lookup, a, collect(target.asset_type) AS target_types
WITH a, target_types,
     (coalesce(a.program_sha256, '') = lookup.program_sha256
      OR coalesce(a.content_sha256, '') IN [lookup.program_sha256, lookup.content_sha256]
      OR coalesce(a.uuid, '') = lookup.uuid) AS exact_match
WHERE exact_match
   OR coalesce(a.contract, a.action_protocol, '') = lookup.contract_version
   OR lookup.asset_type IN coalesce(a.asset_types, [])
   OR lookup.asset_type IN target_types
   OR toLower(coalesce(a.label, a.name, a.role, '')) CONTAINS toLower(lookup.keyword)
RETURN a.uuid AS uuid,
       coalesce(a.label, a.name, a.role) AS name,
       labels(a) AS labels,
       exact_match,
       coalesce(a.contract, a.action_protocol) AS contract_version,
       a.program_sha256 AS program_sha256,
       a.content_sha256 AS content_sha256,
       a.inputs_json AS inputs,
       a.outputs_json AS outputs,
       a.default_threshold_json AS default_threshold,
       a.deprecated AS deprecated,
       COUNT { MATCH (c)-[:REUSES]->(a) } AS reuse_links,
       a.content AS program
ORDER BY exact_match DESC, reuse_links DESC, uuid
LIMIT 100
```

Run this query in read mode without changing it into a write query. If the query returns 100 rows, repeat it with a more specific keyword and also run the contract-and-asset-type lookup above.

- [ ] **Query recorded.** Record the current PR head commit, the six lookup values and the returned candidate UUIDs in the PR. If neo4j-shared is unavailable, block approval and retry; an error is not an empty result.
- [ ] **Other candidates checked.** Compare the proposed Action with the other new Actions in the same PR and with relevant open kg-submissions pull requests for the same asset type.
- [ ] **Header and body valid.** Run `scripts/check_verification_actions.py --check FILE`. Confirm that all six header fields match the proposed graph properties, with the header `sha256` stored as `program_sha256`. Run `sha256sum FILE` and confirm that its output equals the proposed `content_sha256` graph property.
- [ ] **No exact duplicate.** If `exact_match` is true, or another candidate has the same body, require reuse of that UUID. Comparing `content_sha256` also finds legacy copies.
- [ ] **No near duplicate.** For each compatible candidate, compare the programs after ignoring comments, formatting and local variable names. If the token-shingle Jaccard similarity is at least 0.80, or if the programs implement the same test with different thresholds, regions or asset identifiers, request a parameterized reuse instead.
- [ ] **No instance-specific values in code.** Check that asset-specific thresholds, regions of interest and asset identifiers are on `APPLIES_TO` or the run binding.
- [ ] **New Action justified.** If no candidate can be reused, confirm the author's explanation, positive and negative control tests, and `DERIVED_FROM` or `REUSES` lineage where applicable.
- [ ] **Submitted correctly.** Confirm that the nodes, bindings and results are submitted through `Englund-Garage/kg-submissions` and that no graph was written directly.

Approve only when every item passes for the current head. If the verification code or its metadata changes, rerun the checklist. This checklist supplements the review passes in [REVIEW.md](./REVIEW.md).

### Instance-specific values

Thresholds, regions of interest, asset identifiers, file paths and other instance-specific values MUST NOT be hardcoded in shared verification code. Put them on the `APPLIES_TO` edge or in the run binding.

Resolve each parameter in this order, later entries overriding earlier ones: Action default, asset-type `APPLIES_TO`, asset-instance `APPLIES_TO`, run binding. A run binding may narrow a region only for a declared subtest and may only tighten a threshold, never loosen it. Store the resolved binding with the result. Generic algorithmic constants that define the test itself may remain in the code.

### Lineage

- `(consumer)-[:REUSES]->(:Action)`: a paper, document, twin or composite Action uses an existing verification Action.
- `(new:Action)-[:DERIVED_FROM]->(previous:Action)`: a new version or justified derivative originated from an earlier Action.

To deprecate an Action, submit through kg-submissions an update setting `deprecated = true` and `replaced_by` to the replacement UUID. Use the incoming `REUSES`, outgoing `APPLIES_TO` and results links to find every consumer, and open issues in the affected repositories. New bindings MUST use the replacement. Existing consumers migrate when next changed; results from a deprecated Action are not valid for a new claim of verification. Do not delete Actions that have results.

## 4. Enforcement and rollout

| Requirement | Enforced by |
|---|---|
| RVA-1 complete tests and model-computed data | The documentation/reproduction unfold or acceptance Action, which checks that every required result exists and passes; PR review |
| RVA-2 executable, hashed Actions and results | Submission audit, runner hash check, repository header lint, PR review |
| RVA-3 lookup, parameterization and lineage | kg-submissions duplicate audit, PR template checklist, PR review |

### Enforcement ladder

All dates start at 00:00 UTC. CI applies this schedule automatically.

| Stage | Dates | CI behavior |
|---|---|---|
| 1. Advisory | 2026-12-31 through 2027-01-07 | Findings are GitHub warnings. A repository can opt in immediately by committing a file named `.verification-actions.yml` at its root, or by setting the reusable-workflow input `verification-enforce: "true"`. Opted-in repositories are blocking immediately. |
| 2. Verification paths | From 2027-01-08 | Also blocking when the pull request adds, modifies, renames or deletes any file under a `verification/` directory. |
| 3. Reproduction paths | From 2027-01-15 | Also blocking when the pull request touches any file under a `reproductions/` or `replicas/` directory. |
| 4. All verification code | From 2027-02-01 | Also blocking for every added, modified or renamed verification program detected by the lint, wherever it is stored. Deleting a verification program outside the earlier enforced directories does not by itself make the pull request blocking, because deletion adds no header to check. A pull request that changes no verification code and opts into neither mechanism is unaffected. |

The marker file's presence is sufficient; its contents are not parsed. If the marker exists on either the base or the head of a pull request, the repository is blocking, so removing the marker does not disable enforcement for that same pull request. Directory names match at the repository root or at any nested depth, for example `paper/replicas/`. Once a pull request is blocking, every verification-lint finding in that pull request blocks it, and a lint error also blocks it. A later stage never disables an earlier one.

In CI, `.github/workflows/org-checks.yml` calls `actions/org-gates`, which runs `tests/org-conventions/test_verification_actions.py`.

### What the header lint checks

The shared CI lint checks added and modified files in the pull request. It detects files conventionally named `verify_*`, `verifier_*`, `verification_*`, `*_verification` or `*_verifier`; files in `verification/`; files in `verification_actions/`, `verification-actions/`, `verification_tests/` or `verification-tests/`; and any supported source file containing a verification-action header. Ordinary unit tests, documentation directories and `__init__.py` files are exempt from detection by path or name, but a file containing a verification-action header is still checked. Renderers and models under `reproductions/` or `replicas/` need a verification header only if they are themselves verification programs; touching those directories still makes the whole pull request blocking from 2027-01-15. Files in the dedicated `verification_actions/`, `verification-actions/`, `verification_tests/` and `verification-tests/` directories are always checked, even when nested under tests or documentation.

The lint requires exactly the six header fields defined in Section 2, validates their values, recomputes the SHA-256 of the file body, and reports identical copies among conventional verification files and files containing a verification-action header in the same repository.

To opt in through the caller workflow instead of the marker file:

```yaml
jobs:
  org-checks:
    uses: nonlocally/.github/.github/workflows/org-checks.yml@main
    with:
      verification-enforce: "true"
```

The local repository lint compares programs within that repository, including other files changed in the same pull request. Cross-repository comparison against neo4j-shared is the responsibility of the kg-submissions audit and, until that audit exists, the reviewer.

Advisory CI does not relax acceptance: a reproduction still cannot be claimed as verified unless RVA-1 through RVA-3 hold. Those reviewer and acceptance checks apply now.

Repositories keep their own PR templates when they define one; add the same checklist item to those templates. GitHub's default org templates and workflows are not automatically applied to every repository, so each repository remains responsible for calling `org-checks.yml`.

Existing reproductions: apply this policy when a reproduction is next changed and whenever it is presented as verified. Earlier results that lack the required tests remain unverified.

### Schema transition

As of 2026-12-31, the kg-submissions schema snapshot does not include `:Action`, `:VerificationResult`, `APPLIES_TO` or `REUSES`. Declare them in the submission manifest and wait for the normal owner review, or wait until the schema is extended (see kg-submissions issue #83, visible to members with access). Use the existing `MathObject` merge key for compatibility: in `submissions/<date>-<submitter>-<slug>/manifest.json`, list undeclared labels and relationships in `new_labels` and `new_rel_types`; in `nodes.jsonl`, use key `{"label": "MathObject", "property": "uuid", "value": "<content-addressed UUID>"}` and add the `Action` label. The value is still the UUIDv5 computed in Section 2, not a separate legacy identifier. The schema owner is the kg-submissions owner designated by its CODEOWNERS. A held submission is published by the neo4j-ops promoter only after the owner approves the hold, following the existing kg-submissions process. Until the first schema-extending submission is approved, prefer waiting for that shared schema change so that every later submission uses the same patterns. Results that cannot yet be submitted leave the asset unverified. Do not substitute a direct graph write, and do not create per-paper labels.

Reviewers block a pull request that omits required tests, claims a pass from pixel similarity alone, writes to a graph directly, or introduces duplicate verification code without a justification.

The same contract and identity rules apply in Englund-Garage, so Actions are reusable across both organizations.
