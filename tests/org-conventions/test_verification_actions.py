"""Org gate: changed reproduction-verification code must carry a valid contract header.

Advisory by default; repos opt into failure with verification-enforce: "true".
Run locally: REPO_ROOT=<repo> pytest tests/org-conventions/test_verification_actions.py -v -s --timeout=30
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

from _orggate import range_base, repo_root

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_verification_actions.py"


def _load():
    spec = importlib.util.spec_from_file_location("_check_verification_actions", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_KEEP = ("PR_BASE_SHA", "BASE_REF", "PR_BASE_REF", "GITHUB_BASE_REF", "ORG_GATE_VERIFICATION_ENFORCE")


def enforced() -> bool:
    return os.environ.get("ORG_GATE_VERIFICATION_ENFORCE", "").strip().lower() in ("1", "true")


def test_changed_verification_code_has_contract_headers():
    root = repo_root()
    try:
        check = _load()
        findings = check.scan(root, range_base(root))
        report = check.annotation
    except Exception as exc:  # an advisory rollout must not break unrelated consumers
        if enforced():
            raise
        print(f"::warning::verification-action lint could not run: {type(exc).__name__}: {str(exc).replace(chr(10), ' ')}")
        return
    strict = enforced()
    for f in findings:
        print(report(f, strict))
    if strict:
        assert not findings, "\n".join(f"{f.path}: {f.message}" for f in findings)


# ---- controls on throwaway git repositories --------------------------------------------

def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def _write(root: Path, files: dict[str, bytes | str | None]) -> None:
    for name, data in files.items():
        p = root / name
        if data is None:
            p.unlink()
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data.encode() if isinstance(data, str) else data)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "test: change files")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")
    _write(root, {"README.md": "base\n", "verify_legacy.py": "x = 1\n"})
    _git(root, "checkout", "-q", "-b", "feature")
    for k in _KEEP:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GITHUB_BASE_REF", "main")
    monkeypatch.setenv("REPO_ROOT", str(root))
    return root


BODY = "def verify(original, reproduced, binding):\n    return original == reproduced\n"


def _sealed(body=BODY, path="verify_axes.py"):
    return _load().seal(body.encode(), path, "notegraph.verify.axes/1").decode()


def _findings(root):
    return _load().scan(root, range_base(root))


def test_valid_header_and_unrelated_code_pass(repo):
    _write(repo, {
        "verify_axes.py": _sealed(),
        "src/app.py": "x = 2\n",
        "tests/test_app.py": "def test_app():\n    assert True\n",
        "docs/verification.md": "text\n",
    })
    assert _findings(repo) == []


@pytest.mark.parametrize("name", [
    "verify_fonts.py", "fonts_verification.py", "verification_actions/colors.py",
    "verification-actions/colors.ts", "verification_actions/Main.rs",
])
def test_missing_header_warns_or_fails_when_enforced(repo, capsys, monkeypatch, name):
    _write(repo, {name: "x = 1\n"})
    test_changed_verification_code_has_contract_headers()
    assert "::warning file=" in capsys.readouterr().out
    monkeypatch.setenv("ORG_GATE_VERIFICATION_ENFORCE", "true")
    with pytest.raises(AssertionError):
        test_changed_verification_code_has_contract_headers()
    assert "::error file=" in capsys.readouterr().out


def test_declared_action_outside_naming_convention_is_checked(repo):
    _write(repo, {"lib/axes.py": "# verification-action-contract: notegraph.verify.axes/1\n" + BODY})
    assert any("sha256" in f.message for f in _findings(repo))


def test_modified_and_renamed_code_is_checked(repo):
    _write(repo, {"verify_legacy.py": "x = 2\n", "verify_axes.py": _sealed()})
    paths = {f.path for f in _findings(repo)}
    assert paths == {"verify_legacy.py"}
    _git(repo, "branch", "-f", "main", "HEAD")
    _git(repo, "mv", "verify_axes.py", "renamed.py")
    p = repo / "renamed.py"
    p.write_text(p.read_text().replace("return original == reproduced", "return True"))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "test: rename")
    found = _findings(repo)
    assert [f.path for f in found] == ["renamed.py"]
    assert "mismatch" in found[0].message


@pytest.mark.parametrize("damage", ["contract-missing", "contract-unversioned", "hash-malformed", "duplicate", "late", "invalid-utf8"])
def test_invalid_headers_are_reported(repo, damage):
    good = _sealed()
    lines = good.splitlines(keepends=True)
    text = good
    if damage == "contract-missing":
        text = "".join(l for l in lines if "verification-action-contract:" not in l)
    elif damage == "contract-unversioned":
        text = good.replace("notegraph.verify.axes/1", "axes")
    elif damage == "hash-malformed":
        text = "".join("# verification-action-sha256: abc\n" if "verification-action-sha256:" in l else l for l in lines)
    elif damage == "duplicate":
        text = lines[0] + good
    elif damage == "late":
        text = "x = 1\n" * 40 + good
    data = b"\xff\xfe" if damage == "invalid-utf8" else text
    _write(repo, {"verify_axes.py": data})
    assert _findings(repo)


@pytest.mark.parametrize("path,body", [
    ("verify_axes.py", "#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\n" + BODY),
    ("verify_axes.ts", "export const x = 1;"),
    ("verify_axes.lean", "def x := 1\n"),
    ("verify_axes.py", "x = 1\r\ny = 2\r\n"),
])
def test_sealing_is_idempotent_across_languages(repo, path, body):
    check = _load()
    sealed = check.seal(body.encode(), path, "notegraph.verify.axes/1")
    assert check.check_file(path, sealed) == []
    assert check.seal(sealed, path, "notegraph.verify.axes/1") == sealed
    if body.startswith("#!"):
        assert sealed.decode().splitlines()[:2] == body.splitlines()[:2]


def test_identical_code_has_identical_identity_and_duplicates_are_reported(repo):
    check = _load()
    a = _sealed().encode()
    stripped = b"".join(l for l in a.splitlines(keepends=True) if b"verification-action-sha256:" not in l)
    assert check.identity(a, "verify_axes.py") == check.identity(stripped, "copy.py")
    _write(repo, {"verify_axes.py": a, "verify_copy.py": a})
    assert any("identical" in f.message for f in _findings(repo))


def test_duplicate_of_unchanged_base_file_is_reported(repo):
    _write(repo, {"verify_axes.py": _sealed()})
    _git(repo, "branch", "-f", "main", "HEAD")
    _write(repo, {"verify_copy.py": _sealed()})
    found = _findings(repo)
    assert [f.path for f in found] == ["verify_copy.py"]
    assert "verify_axes.py" in found[0].message


def test_deleted_files_and_no_base_are_ignored(repo):
    _write(repo, {"verify_legacy.py": None})
    assert _findings(repo) == []
    assert _load().scan(repo, None) == []


def test_symlink_is_not_followed(repo, tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text(BODY)
    (repo / "verify_link.py").symlink_to(outside)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "test: add symlink")
    assert _findings(repo) == []


def test_lint_error_is_advisory_unless_enforced(repo, monkeypatch, capsys):
    monkeypatch.setenv("ORG_GATE_VERIFICATION_ENFORCE", "false")
    _git(repo, "checkout", "-q", "--orphan", "orphan")
    # An unresolvable base makes the diff fail.
    monkeypatch.setattr(sys.modules[__name__], "range_base", lambda root: "0" * 40)
    test_changed_verification_code_has_contract_headers()
    assert "could not run" in capsys.readouterr().out
    monkeypatch.setenv("ORG_GATE_VERIFICATION_ENFORCE", "true")
    with pytest.raises(RuntimeError):
        test_changed_verification_code_has_contract_headers()


def test_annotation_escapes_workflow_commands():
    check = _load()
    s = check.annotation(check.Finding("a,b:c\n.py", "bad\n::error::injected"), False)
    assert "\n" not in s
    assert "a%2Cb%3Ac%0A.py" in s


def test_cli_seals_and_prints_identity(tmp_path):
    p = tmp_path / "verify_axes.py"
    p.write_text(BODY)
    subprocess.run([sys.executable, str(SCRIPT), "--seal", str(p), "--contract", "notegraph.verify.axes/1"],
                   check=True, capture_output=True, text=True)
    out = subprocess.run([sys.executable, str(SCRIPT), "--id", str(p)], check=True, capture_output=True, text=True).stdout
    check = _load()
    assert check.check_file(p.name, p.read_bytes()) == []
    assert check.identity(p.read_bytes(), p.name)["uuid"] in out


def test_shared_workflow_passes_verification_enforcement_to_the_gate():
    import yaml

    root = Path(__file__).resolve().parents[2]
    action = yaml.safe_load((root / "actions/org-gates/action.yml").read_text())
    workflow = yaml.safe_load((root / ".github/workflows/org-checks.yml").read_text())
    on = workflow.get("on", workflow.get(True))
    inputs = on["workflow_call"]["inputs"]
    assert inputs["verification-enforce"]["default"] == "false"
    assert inputs["verification-enforce"]["type"] == "string"
    assert action["inputs"]["verification-enforce"]["default"] == "false"
    gates = next(s for s in workflow["jobs"]["org-conventions"]["steps"] if "org-gates" in s.get("uses", ""))
    assert gates["with"]["verification-enforce"] == '${{ inputs.verification-enforce }}'
    run = [s for s in action["runs"]["steps"] if "ORG_GATE_VERIFICATION_ENFORCE" in s.get("env", {})]
    assert len(run) == 1
    assert run[0]["env"]["ORG_GATE_VERIFICATION_ENFORCE"] == '${{ inputs.verification-enforce }}'
    assert any("test_verification_actions.py" in s.get("run", "") for s in action["runs"]["steps"])
