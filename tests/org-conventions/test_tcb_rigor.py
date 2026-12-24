"""Unit tests for the fail-closed TCB rigor rubric (`scripts/tcb_rigor.py`).

The org gate auto-detects Lean/TCB checkouts and grades seven points. Non-Lean
trees skip. Each negative case plants one violation and requires a non-zero exit.

Run locally: pytest tests/org-conventions/test_tcb_rigor.py -v --timeout=30
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "tcb_rigor.py"
PINNED_REV = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
ORACLE_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def _run(repo: Path, *extra: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    merged = {**os.environ, **(env or {})}
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(repo), *extra],
        capture_output=True,
        text=True,
        timeout=30,
        env=merged,
    )


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def compliant_repo(root: Path) -> Path:
    """A minimal Lean/TCB tree that satisfies all seven rubric points."""
    _write(root, "lean-toolchain", "leanprover/lean4:v4.36.0\n")
    _write(
        root,
        "lakefile.toml",
        'name = "DemoTcb"\n'
        '[[require]]\n'
        'name = "QITFoundation"\n'
        'git = "https://github.com/Englund-Garage/axiomatic-world-model"\n'
        f'rev = "{PINNED_REV}"\n',
    )
    _write(
        root,
        "lake-manifest.json",
        json.dumps(
            {
                "packages": [
                    {
                        "name": "QITFoundation",
                        "type": "git",
                        "url": "https://github.com/Englund-Garage/axiomatic-world-model",
                        "rev": PINNED_REV,
                    }
                ]
            }
        )
        + "\n",
    )
    _write(
        root,
        "DemoTcb/Basic.lean",
        "import QITFoundation\n"
        "structure ValidityRegime where\n"
        "  lo : Real\n"
        "  hi : Real\n"
        "theorem demo_ok : True := trivial\n"
        "#print axioms demo_ok\n",
    )
    _write(
        root,
        "TCB.md",
        "# TCB\n\n"
        "Proved: `demo_ok`.\n"
        "Assumed: Lean kernel axioms `propext`, `Classical.choice`, `Quot.sound`.\n"
        f"Oracle certificate SHA-256 `{ORACLE_SHA}` binds the decimal bound `0.5`.\n"
        "Provenance is staged review-only under `provenance.json`.\n",
    )
    _write(
        root,
        "provenance.json",
        json.dumps(
            {
                "review_only": True,
                "staging": "review-only",
                "oracle_sha256": ORACLE_SHA,
                "theorems": ["demo_ok"],
            }
        )
        + "\n",
    )
    _write(
        root,
        ".github/workflows/tcb.yml",
        "name: tcb\n"
        "on: [pull_request]\n"
        "jobs:\n"
        "  check:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - run: lake env leanchecker DemoTcb.Basic\n"
        "      - run: python3 scripts/ci_negative_controls.py\n",
    )
    _write(root, "scripts/ci_negative_controls.py", "print('planted negative control')\n")
    return root


@pytest.fixture
def lean_repo(tmp_path: Path) -> Path:
    return compliant_repo(tmp_path / "repo")


def test_script_help_is_inert():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert proc.returncode == 0, proc.stderr
    assert "tcb-rigor" in proc.stdout.lower() or "TCB" in proc.stdout


def test_non_lean_repo_skips_and_stays_green(tmp_path: Path):
    repo = tmp_path / "plain"
    repo.mkdir()
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    proc = _run(repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "skip" in (proc.stdout + proc.stderr).lower()


def test_compliant_lean_repo_passes(lean_repo: Path):
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PASS" in proc.stdout


def test_force_off_skips_even_a_lean_repo(lean_repo: Path):
    proc = _run(lean_repo, env={"ORG_GATE_TCB_RIGOR": "false"})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "skip" in (proc.stdout + proc.stderr).lower()


def test_force_on_grades_a_non_lean_repo(tmp_path: Path):
    repo = tmp_path / "plain"
    repo.mkdir()
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    proc = _run(repo, env={"ORG_GATE_TCB_RIGOR": "true"})
    assert proc.returncode != 0, proc.stdout + proc.stderr


def test_r1_mathlib_only_physics_island_fails(lean_repo: Path):
    _write(
        lean_repo,
        "DemoTcb/Physics/Maxwell.lean",
        "import Mathlib\n"
        "def maxwellEnergy (e : Real) : Real := e * e\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R1" in proc.stdout + proc.stderr


def test_r1_unpinned_tcb_import_fails(lean_repo: Path):
    _write(
        lean_repo,
        "lakefile.toml",
        'name = "DemoTcb"\n'
        '[[require]]\n'
        'name = "QITFoundation"\n'
        'git = "https://github.com/Englund-Garage/axiomatic-world-model"\n',
    )
    _write(
        lean_repo,
        "lake-manifest.json",
        json.dumps(
            {
                "packages": [
                    {
                        "name": "QITFoundation",
                        "type": "git",
                        "url": "https://github.com/Englund-Garage/axiomatic-world-model",
                    }
                ]
            }
        )
        + "\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R1" in proc.stdout + proc.stderr


def test_r2_sorry_fails(lean_repo: Path):
    _write(
        lean_repo,
        "DemoTcb/Basic.lean",
        "import QITFoundation\n"
        "structure ValidityRegime where\n"
        "  lo : Real\n"
        "theorem demo_ok : True := sorry\n"
        "#print axioms demo_ok\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    text = proc.stdout + proc.stderr
    assert "R2" in text or "sorry" in text.lower()


def test_r2_missing_validity_regime_fails(lean_repo: Path):
    _write(
        lean_repo,
        "DemoTcb/Basic.lean",
        "import QITFoundation\n"
        "theorem demo_ok : True := trivial\n"
        "#print axioms demo_ok\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R2" in proc.stdout + proc.stderr
    assert "ValidityRegime" in proc.stdout + proc.stderr


def test_r2_adhoc_formula_def_fails(lean_repo: Path):
    _write(
        lean_repo,
        "DemoTcb/Basic.lean",
        "import QITFoundation\n"
        "structure ValidityRegime where\n"
        "  lo : Real\n"
        "def closedLoopGain (r : Real) : Real := r / (1 + r)\n"
        "theorem demo_ok : True := trivial\n"
        "#print axioms demo_ok\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R2" in proc.stdout + proc.stderr


def test_r3_axiom_fails(lean_repo: Path):
    _write(
        lean_repo,
        "DemoTcb/Basic.lean",
        "import QITFoundation\n"
        "structure ValidityRegime where\n"
        "  lo : Real\n"
        "axiom oracleBound : True\n"
        "theorem demo_ok : True := trivial\n"
        "#print axioms demo_ok\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R3" in proc.stdout + proc.stderr


def test_r3_unlinked_decimal_inequality_fails(lean_repo: Path):
    _write(
        lean_repo,
        "DemoTcb/Basic.lean",
        "import QITFoundation\n"
        "structure ValidityRegime where\n"
        "  lo : Real\n"
        "theorem demo_ok : (0.5 : Real) < 1 := by decide\n"
        "#print axioms demo_ok\n",
    )
    _write(
        lean_repo,
        "TCB.md",
        "# TCB\n\nProved: `demo_ok`.\nAssumed: kernel axioms.\nProvenance is staged review-only.\n",
    )
    _write(
        lean_repo,
        "provenance.json",
        json.dumps({"review_only": True, "staging": "review-only", "theorems": ["demo_ok"]}) + "\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R3" in proc.stdout + proc.stderr


def test_r4_missing_print_axioms_fails(lean_repo: Path):
    _write(
        lean_repo,
        "DemoTcb/Basic.lean",
        "import QITFoundation\n"
        "structure ValidityRegime where\n"
        "  lo : Real\n"
        "theorem demo_ok : True := trivial\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R4" in proc.stdout + proc.stderr


def test_r4_native_decide_fails(lean_repo: Path):
    _write(
        lean_repo,
        "DemoTcb/Basic.lean",
        "import QITFoundation\n"
        "structure ValidityRegime where\n"
        "  lo : Real\n"
        "theorem demo_ok : True := by native_decide\n"
        "#print axioms demo_ok\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    text = proc.stdout + proc.stderr
    assert "R4" in text or "native_decide" in text


def test_r5_missing_leanchecker_fails(lean_repo: Path):
    _write(
        lean_repo,
        ".github/workflows/tcb.yml",
        "name: tcb\n"
        "on: [pull_request]\n"
        "jobs:\n"
        "  check:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - run: python3 scripts/ci_negative_controls.py\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R5" in proc.stdout + proc.stderr


def test_r6_missing_negative_control_fails(lean_repo: Path):
    (lean_repo / "scripts" / "ci_negative_controls.py").unlink()
    _write(
        lean_repo,
        ".github/workflows/tcb.yml",
        "name: tcb\n"
        "on: [pull_request]\n"
        "jobs:\n"
        "  check:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - run: lake env leanchecker DemoTcb.Basic\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R6" in proc.stdout + proc.stderr


def test_r7_missing_tcb_md_fails(lean_repo: Path):
    (lean_repo / "TCB.md").unlink()
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R7" in proc.stdout + proc.stderr


def test_r7_missing_review_only_provenance_fails(lean_repo: Path):
    (lean_repo / "provenance.json").unlink()
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R7" in proc.stdout + proc.stderr
