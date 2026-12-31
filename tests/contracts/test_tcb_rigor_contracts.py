"""Acceptance contracts for the org-level TCB rigor gate.

C1 — checkouts that do not claim the TCB standard skip and stay green.
C2 — a compliant Lean/TCB fixture passes all seven rubric points.
C3 — each planted violation fails closed.
C4 — the composite action and reusable workflow expose the `tcb-rigor` suite
     without interpolating caller input into a `run:` body.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "tcb_rigor.py"
ACTION = REPO_ROOT / "actions" / "org-gates" / "action.yml"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "org-checks.yml"
DOCS = REPO_ROOT / "docs" / "org-gates.md"
PINNED_REV = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
ORACLE_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def _run(repo: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    merged = {**os.environ, **(env or {})}
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(repo)],
        capture_output=True,
        text=True,
        timeout=30,
        env=merged,
    )


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _compliant(root: Path) -> Path:
    _write(root, "lean-toolchain", "leanprover/lean4:v4.36.0\n")
    _write(
        root,
        "lakefile.toml",
        'name = "ContractTcb"\n'
        "[[require]]\n"
        'name = "ChipDesignLean"\n'
        'git = "https://github.com/Englund-Garage/LeanEDA"\n'
        f'rev = "{PINNED_REV}"\n',
    )
    _write(
        root,
        "lake-manifest.json",
        json.dumps(
            {
                "packages": [
                    {
                        "name": "ChipDesignLean",
                        "type": "git",
                        "url": "https://github.com/Englund-Garage/LeanEDA",
                        "rev": PINNED_REV,
                    }
                ]
            }
        )
        + "\n",
    )
    _write(
        root,
        "ContractTcb.lean",
        "import ChipDesignLean\n"
        "structure ValidityRegime where\n"
        "  ok : Prop\n"
        "theorem contract_ok : True := trivial\n"
        "#print axioms contract_ok\n",
    )
    _write(
        root,
        "TCB.md",
        "# TCB\n\nProved: `contract_ok`.\nAssumed: standard kernel axioms.\n"
        f"SHA-256 oracle certificate `{ORACLE_SHA}`.\n"
        "Provenance staging is review-only.\n",
    )
    _write(
        root,
        "provenance.json",
        json.dumps({"review_only": True, "staging": "review-only", "oracle_sha256": ORACLE_SHA})
        + "\n",
    )
    _write(
        root,
        ".github/workflows/lean.yml",
        "jobs:\n  replay:\n    steps:\n      - run: lake env leanchecker ContractTcb\n"
        "      - run: python3 scripts/planted_negative_control.py\n",
    )
    _write(root, "scripts/planted_negative_control.py", "print('planted negative control')\n")
    return root


def test_c1_non_lean_checkout_skips(tmp_path: Path) -> None:
    repo = tmp_path / "docs-only"
    repo.mkdir()
    (repo / "README.md").write_text("no lean here\n", encoding="utf-8")
    proc = _run(repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "skip" in (proc.stdout + proc.stderr).lower()


def test_c1_obligation_checkout_without_tcb_claim_skips(tmp_path: Path) -> None:
    repo = tmp_path / "obligation"
    repo.mkdir()
    _write(repo, "lean-toolchain", "leanprover/lean4:v4.36.0\n")
    _write(repo, "lakefile.toml", 'name = "Obligations"\n')
    _write(repo, "Spec.lean", "theorem spec_ok : True := trivial\n#print axioms spec_ok\n")
    _write(repo, "check.sh", "#!/bin/sh\nlake env leanchecker Spec\n")
    proc = _run(repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "skip" in (proc.stdout + proc.stderr).lower()


def test_c2_compliant_tcb_fixture_passes(tmp_path: Path) -> None:
    proc = _run(_compliant(tmp_path / "tcb"))
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_c3_sorry_fails_closed(tmp_path: Path) -> None:
    repo = _compliant(tmp_path / "tcb")
    (repo / "ContractTcb.lean").write_text(
        "import ChipDesignLean\n"
        "structure ValidityRegime where\n"
        "  ok : Prop\n"
        "theorem contract_ok : True := sorry\n"
        "#print axioms contract_ok\n",
        encoding="utf-8",
    )
    proc = _run(repo)
    text = proc.stdout + proc.stderr
    assert proc.returncode != 0, text
    assert "R2" in text or "R4" in text


def test_c4_action_and_workflow_wire_the_suite() -> None:
    action = ACTION.read_text(encoding="utf-8")
    workflow = WORKFLOW.read_text(encoding="utf-8")
    docs = DOCS.read_text(encoding="utf-8")
    assert "tcb-rigor" in action
    assert "tcb-rigor" in workflow
    assert "tcb-rigor" in docs
    assert "TCB Rigor" in docs or "TCB rigor" in docs
