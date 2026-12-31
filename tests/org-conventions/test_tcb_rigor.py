"""Unit tests for the fail-closed TCB rigor rubric (`scripts/tcb_rigor.py`).

The org gate auto-detects checkouts that claim the TCB standard and grades
seven points. Trees without that claim skip. Each negative case plants one
violation and requires a non-zero exit.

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
    assert "R1" in proc.stdout + proc.stderr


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


def _fail_with(lean_repo: Path, rel: str, text: str, code: str) -> None:
    _write(lean_repo, rel, text)
    proc = _run(lean_repo)
    out = proc.stdout + proc.stderr
    assert proc.returncode != 0, out
    assert code in out, out


def test_r3_attributed_axiom_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "@[simp] axiom cheatA : (1 : Nat) = 2\n",
        "R3",
    )


def test_r4_attributed_theorem_without_print_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "import QITFoundation\n"
        "@[simp] theorem neverPrinted : True := trivial\n",
        "R4",
    )


def test_r4_sorry_ax_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t : False := sorryAx False false\n#print axioms t\n",
        "R4",
    )


def test_r4_decide_plus_native_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t : 2 + 2 = 4 := by decide +native\n#print axioms t\n",
        "R4",
    )


def test_r3_char_literal_quote_does_not_hide_axiom(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "def q : Char := '\"'\naxiom cheatB : False\ndef s : String := \"x\"\n",
        "R3",
    )


def test_r3_char_literal_adjacent_axiom_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "def c : Char := 'a'axiom cheatC : False\n",
        "R3",
    )


def test_r4_namespaced_print_axioms_passes(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "namespace Foo\ntheorem bar : True := trivial\nend Foo\n#print axioms Foo.bar\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r7_tcb_md_without_proved_or_assumed_fails(lean_repo: Path):
    _write(lean_repo, "TCB.md", "# TCB\n\nProvenance is staged review-only.\n")
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R7" in proc.stdout + proc.stderr


def test_r7_provenance_without_review_only_marker_fails(lean_repo: Path):
    _write(lean_repo, "provenance.json", '{"theorems": ["demo_ok"]}\n')
    _write(
        lean_repo,
        "TCB.md",
        "# TCB\n\nProved: `demo_ok`.\nAssumed: kernel axioms.\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R7" in proc.stdout + proc.stderr


def test_lean_source_alone_skips_under_auto(tmp_path: Path):
    """#9 obligation repos carry .lean files without claiming the TCB standard."""
    repo = tmp_path / "lean-only"
    repo.mkdir()
    (repo / "Scratch.lean").write_text("theorem t : True := trivial\n", encoding="utf-8")
    proc = _run(repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "skip" in (proc.stdout + proc.stderr).lower()


def test_obligation_repo_without_tcb_claim_skips(tmp_path: Path):
    repo = tmp_path / "obligation"
    repo.mkdir()
    _write(repo, "lean-toolchain", "leanprover/lean4:v4.36.0\n")
    _write(repo, "lakefile.toml", 'name = "Obligations"\n')
    _write(repo, "Spec.lean", "theorem spec_ok : True := trivial\n#print axioms spec_ok\n")
    _write(
        repo,
        "Certificate.lean",
        "theorem cert_ok : True := trivial\n#print axioms cert_ok\n",
    )
    _write(repo, "check.sh", "#!/bin/sh\nlake build\nlake env leanchecker Spec\n")
    _write(repo, "negative_control.sh", "#!/bin/sh\necho planted sorry\n")
    proc = _run(repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "skip" in (proc.stdout + proc.stderr).lower()


def test_tcb_md_puts_repo_in_scope(tmp_path: Path):
    repo = tmp_path / "claimed"
    repo.mkdir()
    _write(repo, "TCB.md", "# TCB\n\nProved: nothing yet.\nAssumed: kernel axioms.\n")
    _write(repo, "Scratch.lean", "theorem t : True := trivial\n")
    proc = _run(repo)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "skip" not in (proc.stdout + proc.stderr).lower()


def test_layer1_dependency_puts_repo_in_scope(lean_repo: Path):
    (lean_repo / "TCB.md").unlink()
    proc = _run(lean_repo)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "R7" in proc.stdout + proc.stderr


def test_r5_comment_only_leanchecker_mention_fails(lean_repo: Path):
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
    _write(lean_repo, "scripts/notes.sh", "# TODO: someday run leanchecker here\n")
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R5" in proc.stdout + proc.stderr


def _run_gate_like_the_action(root: Path) -> subprocess.CompletedProcess:
    gate = ROOT / "tests" / "org-conventions" / "test_tcb_rigor_gate.py"
    env = {
        **os.environ,
        "REPO_ROOT": str(root),
        "ORG_REPO_ROOT": str(ROOT),
    }
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(gate),
            "-q",
            "--timeout=30",
            "--rootdir",
            str(ROOT / "tests" / "org-conventions"),
            "-p",
            "no:cacheprovider",
            "--tb=short",
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_gate_file_passes_a_compliant_fixture(lean_repo: Path):
    proc = _run_gate_like_the_action(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r3_raw_hash_string_does_not_hide_axiom(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        'def rs : String := r#"a"b"#\naxiom cheatR : False\ndef s : String := "x"\n',
        "R3",
    )


def test_r2_raw_hash_string_does_not_hide_sorry(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        'def rs : String := r#"a"b"#\ntheorem s : False := sorry\ndef t : String := "x"\n',
        "R2",
    )


def test_r3_raw_string_does_not_hide_axiom(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        'def rs : String := r"ab"\naxiom cheatRaw : False\ndef s : String := "x"\n',
        "R3",
    )


def test_r2_stop_tactic_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem usesStop : False := by stop\n#print axioms usesStop\n",
        "R2",
    )


def test_r2_apply_question_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t (p : Prop) : p := by apply?\n#print axioms t\n",
        "R2",
    )


def test_r4_decide_native_config_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem usesNativeCfg : 2 + 2 = 4 := by decide (native := true)\n"
        "#print axioms usesNativeCfg\n",
        "R4",
    )


def test_r4_decide_native_struct_config_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem usesNativeCfg2 : 2 + 2 = 4 := by decide (config := { native := true })\n"
        "#print axioms usesNativeCfg2\n",
        "R4",
    )


def test_r4_nonrec_theorem_without_print_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "nonrec theorem nonrecThm : True := trivial\n",
        "R4",
    )


def test_r4_public_theorem_without_print_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "public theorem pubThm : True := trivial\n",
        "R4",
    )


def test_r4_unicode_theorem_without_print_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem ε_pos : True := trivial\ntheorem ℏ_pos : True := trivial\n",
        "R4",
    )


def test_r3_escaped_char_quote_does_not_hide_axiom(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "def q : Char := '\\\"'\naxiom cheatE : False\n",
        "R3",
    )


def test_r4_of_reduce_bool_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t : True := Lean.ofReduceBool True true\n#print axioms t\n",
        "R4",
    )


def test_r4_print_axioms_rewrite_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "macro_rules | `(command| #print axioms $x) => `(command| #eval printAxioms $x)\n",
        "R4",
    )


def test_r2_line_comment_does_not_hide_or_invent_sorry(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8") + "-- theorem hidden : False := sorry\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r4_section_inside_namespace_keeps_qualification(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "namespace Foo\n"
        + "section\n"
        + "theorem bar : True := trivial\n"
        + "end\n"
        + "theorem baz : True := trivial\n"
        + "end Foo\n"
        + "#print axioms Foo.bar\n"
        + "#print axioms Foo.baz\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r4_mutual_inside_namespace_keeps_qualification(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "namespace Foo\n"
        + "mutual\n"
        + "theorem bar : True := trivial\n"
        + "end\n"
        + "theorem baz : True := trivial\n"
        + "end Foo\n"
        + "#print axioms Foo.bar\n"
        + "#print axioms Foo.baz\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r5_root_check_sh_counts(lean_repo: Path):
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
    _write(lean_repo, "check.sh", "#!/bin/sh\nlake env leanchecker DemoTcb.Basic\n")
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r5_long_option_before_leanchecker_passes(lean_repo: Path):
    _write(
        lean_repo,
        ".github/workflows/tcb.yml",
        "name: tcb\n"
        "on: [pull_request]\n"
        "jobs:\n"
        "  check:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - run: lake --dir proofs env leanchecker Proofs\n"
        "      - run: python3 scripts/ci_negative_controls.py\n",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r5_docker_long_option_before_leanchecker_passes(lean_repo: Path):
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
    _write(
        lean_repo,
        "scripts/replay.sh",
        'docker run --rm -v "$PWD:/w" img lake env leanchecker DemoTcb\n',
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r5_shell_hash_length_before_leanchecker_passes(lean_repo: Path):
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
    _write(lean_repo, "scripts/replay.sh", "n=${#files[@]}; lake env leanchecker DemoTcb\n")
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r2_stop_field_name_passes(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8") + "structure Aperture where\n  stop : Nat\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r2_stop_bullet_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t : True ∧ True := by\n"
        "  constructor\n"
        "  · stop\n"
        "    trivial\n"
        "  · trivial\n"
        "#print axioms t\n",
        "R2",
    )


def test_r2_stop_case_arrow_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t : True ∨ True := by\n"
        "  left\n"
        "  case inl => stop\n"
        "             trivial\n"
        "#print axioms t\n",
        "R2",
    )


def test_r2_try_stop_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t : True := by\n  try stop\n  trivial\n#print axioms t\n",
        "R2",
    )


def test_r2_all_goals_stop_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t : True := by\n  all_goals stop\n  trivial\n#print axioms t\n",
        "R2",
    )


def test_r2_first_stop_alternative_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t : True := by\n"
        "  first | stop\n"
        "        trivial | simp\n"
        "#print axioms t\n",
        "R2",
    )


def test_r2_first_stop_same_line_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t : True := by\n"
        "  first | stop trivial | simp\n"
        "#print axioms t\n",
        "R2",
    )


def test_r2_first_later_stop_alternative_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t : True := by\n"
        "  first | simp | stop\n"
        "               trivial\n"
        "#print axioms t\n",
        "R2",
    )


def test_r2_first_stop_body_at_same_indent_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t (p : Prop) : p := by\n"
        "  first | stop\n"
        "  trivial\n"
        "#print axioms t\n",
        "R2",
    )


def test_r2_first_stop_alternatives_at_one_indent_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t (p : Prop) : p := by\n"
        "  first\n"
        "  | simp\n"
        "  | stop\n"
        "  trivial\n"
        "#print axioms t\n",
        "R2",
    )


def test_r2_first_stop_parenthesized_tactic_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem t (p : Prop) : p := by\n"
        "  first | stop (trivial) | simp\n"
        "#print axioms t\n",
        "R2",
    )


def test_r2_first_aligned_bar_stop_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem r1 (p : Prop) : p := by\n"
        "  first | simp\n"
        "        | stop\n"
        "          trivial\n"
        "#print axioms r1\n",
        "R2",
    )


def test_r2_first_multiline_alternative_then_stop_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem r2 (p : Prop) : p := by\n"
        "  first\n"
        "    | skip\n"
        "      simp\n"
        "    | stop\n"
        "      trivial\n"
        "#print axioms r2\n",
        "R2",
    )


def test_r2_first_continuation_under_simp_then_stop_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem r9 (p : Prop) : p := by\n"
        "  first | simp\n"
        "          rfl\n"
        "                    | stop\n"
        "                      trivial\n"
        "#print axioms r9\n",
        "R2",
    )


def test_r2_first_aligned_stop_paren_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem r4 (p : Prop) : p := by\n"
        "  first | simp\n"
        "        | stop (trivial)\n"
        "#print axioms r4\n",
        "R2",
    )


def test_r2_first_aligned_stop_body_at_bar_column_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem r6 (p : Prop) : p := by\n"
        "  first | simp\n"
        "        | stop\n"
        "        trivial\n"
        "#print axioms r6\n",
        "R2",
    )


def test_r2_first_comment_gap_then_stop_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem v5 (p : Prop) : p := by\n"
        "  first\n"
        "  -- try the cheap route\n"
        "  | simp\n"
        "  | stop\n"
        "  trivial\n"
        "#print axioms v5\n",
        "R2",
    )


def test_r2_nested_first_after_cases_arrow_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem n1 (p : Prop) (h : p ∨ p) : p := by\n"
        "  cases h with\n"
        "  | inl h => first\n"
        "    | simp\n"
        "    | stop\n"
        "    trivial\n"
        "  | inr h => exact h\n"
        "#print axioms n1\n",
        "R2",
    )


def test_r2_tactic_quotation_stop_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        'macro "cheat" : tactic => `(tactic| stop (have h : True := trivial))\n',
        "R2",
    )


def test_r2_tactic_quotation_space_before_bar_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        'macro "cheat" : tactic => `(tactic | stop (have h : True := trivial))\n',
        "R2",
    )


def test_r2_tactic_quotation_bar_on_next_line_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        'macro "cheat" : tactic => `(tactic\n  | stop (have h : True := trivial))\n',
        "R2",
    )


def test_r2_tactic_quotation_space_same_line_body_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        'macro "cheat" : tactic => `(tactic | stop trivial)\n',
        "R2",
    )


def test_r2_tactic_quotation_stop_next_line_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        'macro "cheat" : tactic => `(tactic| stop\n  trivial)\n',
        "R2",
    )


def test_r2_first_cases_stop_pattern_passes(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "inductive Cmd | stop | go\n"
        + "theorem p4 (c : Cmd) : True := by\n"
        + "  first\n"
        + "  | cases c with\n"
        + "    | stop => trivial\n"
        + "    | go => trivial\n"
        + "#print axioms p4\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r2_constructor_named_first_passes(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "inductive Phase | first | stop\n"
        + "inductive Step | first\n"
        + "  | stop\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r2_constructor_doc_comment_between_arms_passes(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "inductive Cmd\n"
        + "  | stop\n"
        + "  /-- resume the beam -/\n"
        + "  | go\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r2_constructor_args_on_next_line_passes(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "inductive Cmd2\n"
        + "  | stop\n"
        + "      (reason : Nat)\n"
        + "  | go\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r2_stop_projection_and_pattern_pass(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "inductive Cmd | start | stop\n"
        + "def cmdStop := Cmd.stop\n"
        + "def cmdCode (c : Cmd) := match c with | .stop => 0 | .start => 1\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r2_stop_constructor_name_passes(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8") + "inductive Cmd | start | stop\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r4_noncomputable_section_inside_namespace_keeps_qualification(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "namespace Optics\n"
        + "noncomputable section\n"
        + "theorem a1 : True := trivial\n"
        + "end\n"
        + "theorem b1 : True := trivial\n"
        + "end Optics\n"
        + "#print axioms Optics.a1\n"
        + "#print axioms Optics.b1\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r4_expose_public_section_inside_namespace_keeps_qualification(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "namespace Optics\n"
        + "@[expose] public section\n"
        + "theorem a1 : True := trivial\n"
        + "end\n"
        + "theorem b1 : True := trivial\n"
        + "end Optics\n"
        + "#print axioms Optics.a1\n"
        + "#print axioms Optics.b1\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r4_theorem_name_on_next_line_without_print_fails(lean_repo: Path):
    _fail_with(
        lean_repo,
        "DemoTcb/Cheat.lean",
        "theorem\n  nextLine : True := trivial\n",
        "R4",
    )


def test_r4_universe_params_print_axioms_passes(lean_repo: Path):
    path = lean_repo / "DemoTcb" / "Basic.lean"
    path.write_text(
        path.read_text(encoding="utf-8")
        + "theorem univThm.{v} : True := trivial\n"
        + "#print axioms univThm\n",
        encoding="utf-8",
    )
    proc = _run(lean_repo)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_r5_trailing_comment_leanchecker_mention_fails(lean_repo: Path):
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
    _write(lean_repo, "scripts/notes.sh", "lake build  # TODO: leanchecker someday\n")
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R5" in proc.stdout + proc.stderr


def test_r6_comment_only_negative_control_fails(lean_repo: Path):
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
    _write(lean_repo, "scripts/notes.sh", "# planted negative control someday\n")
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R6" in proc.stdout + proc.stderr


def test_r6_markdown_only_negative_control_fails(lean_repo: Path):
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
    _write(lean_repo, "scripts/notes.md", "planted negative control lives in prose only\n")
    proc = _run(lean_repo)
    assert proc.returncode != 0
    assert "R6" in proc.stdout + proc.stderr


def test_gate_file_fails_a_violating_fixture(lean_repo: Path):
    _write(
        lean_repo,
        "DemoTcb/Basic.lean",
        "import QITFoundation\n"
        "structure ValidityRegime where\n"
        "  lo : Real\n"
        "theorem demo_ok : True := sorry\n"
        "#print axioms demo_ok\n",
    )
    proc = _run_gate_like_the_action(lean_repo)
    out = proc.stdout + proc.stderr
    assert proc.returncode != 0, out
    assert "R2" in out or "R4" in out
