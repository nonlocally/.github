"""Org gate: repositories that claim the TCB standard must satisfy tcb-rigor.

Checkouts without a TCB claim skip. In-scope checkouts are graded by `scripts/tcb_rigor.py`.
Toggle: `ORG_GATE_TCB_RIGOR` = auto (default) | true | false.

Run by reusable workflow `.github/workflows/org-checks.yml` (suite: tcb-rigor).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from _orggate import org_root, repo_root

SCRIPT = org_root() / "scripts" / "tcb_rigor.py"


def test_tcb_rigor_rubric() -> None:
    root = repo_root()
    if not SCRIPT.is_file():
        pytest.fail(f"tcb-rigor checker missing from the org-gates checkout: {SCRIPT}")
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
        timeout=30,
        env=os.environ.copy(),
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode == 0:
        if "skip" in output.lower():
            pytest.skip(output.strip() or "not a Lean/TCB repository")
        return
    pytest.fail(output.strip() or f"tcb-rigor exited {proc.returncode}")
