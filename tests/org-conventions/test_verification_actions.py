"""Org gate: changed reproduction-verification code must carry a valid contract header.

Advisory initially; staged dates, .verification-actions.yml, and verification-enforce enable failures. Input:: "true".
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


def current_date():
    return None


def test_changed_verification_code_has_contract_headers():
    root = repo_root()
    strict = enforced()
    try:
        check = _load()
        base = range_base(root)
        reason = check.blocking_reason(root, base, current_date())
        strict = strict or reason is not None
        findings = check.scan(root, base)
        report = check.annotation
    except Exception as exc:  # advisory rollout must not break unrelated consumers
        if not strict:
            # Git history may be unavailable; a checkout's marker still indicates opt-in.
            try:
                check = _load()
                today = current_date() or check.datetime.now(check.timezone.utc).date()
                strict = today >= check.OPT_IN_BLOCKING and (root / check.OPT_IN_FILE).exists()
            except Exception:
                pass
        if strict:
            raise
        print(f"::warning::verification-action lint could not run: {type(exc).__name__}: {str(exc).replace(chr(10), ' ')}")
        return
    if reason:
        print(f"verification-action lint is blocking: {reason}")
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
    from datetime import date
    monkeypatch.setattr(sys.modules[__name__], "current_date", lambda: date(2027, 1, 1))
    return root


BODY = "def verify(original, reproduced, binding):\n    return original == reproduced\n"


META = {
    "applies_to": ["figure", "panel", "inset"],
    "inputs": {"original": "image", "reproduced": "image", "binding": "object"},
    "outputs": {"status": "string", "value": "number", "evidence": "object"},
    "threshold": {"metric": "mismatch_count", "operator": "<=", "value": 0},
}


def _sealed(body=BODY, path="verify_axes.py"):
    return _load().seal(body.encode(), path, "notegraph.verify.axes/1", META).decode()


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
    _write(repo, {"lib/axes.py": "# verification-action-contract_version: notegraph.verify.axes/1\n" + BODY})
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
        text = "".join(l for l in lines if "verification-action-contract_version:" not in l)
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
    sealed = check.seal(body.encode(), path, "notegraph.verify.axes/1", META)
    assert check.check_file(path, sealed) == []
    assert check.seal(sealed, path, "notegraph.verify.axes/1") == sealed
    if body.startswith("#!"):
        assert sealed.decode().splitlines()[:2] == body.splitlines()[:2]


def test_identical_code_has_identical_identity_and_duplicates_are_reported(repo):
    check = _load()
    a = _sealed().encode()
    assert check.identity(a, "verify_axes.py") == check.identity(a, "copy.py")
    _write(repo, {"verify_axes.py": a, "verify_copy.py": a})
    assert any("identical" in f.message for f in _findings(repo))


def test_hash_is_sha256_of_file_body_only():
    import hashlib
    check = _load()
    a = _sealed().encode()
    expected = hashlib.sha256(BODY.encode()).hexdigest()
    assert f"# verification-action-sha256: {expected}\n".encode() in a
    assert check.check_file("verify_axes.py", a) == []
    changed_header = a.replace(f"# verification-action-sha256: {expected}".encode(), b"# verification-action-sha256: " + b"0" * 64)
    assert any("mismatch" in f.message for f in check.check_file("verify_axes.py", changed_header))
    full = hashlib.sha256(a).hexdigest()
    assert full != expected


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
    import json
    p = tmp_path / "verify_axes.py"
    p.write_text(BODY)
    meta = tmp_path / "meta.json"
    missing = subprocess.run([sys.executable, str(SCRIPT), "--seal", str(p), "--contract", "notegraph.verify.axes/1"],
                             capture_output=True, text=True)
    assert missing.returncode == 2
    assert p.read_text() == BODY
    meta.write_text(json.dumps(META))
    subprocess.run([sys.executable, str(SCRIPT), "--seal", str(p), "--contract", "notegraph.verify.axes/1",
                    "--metadata", str(meta)], check=True, capture_output=True, text=True)
    before = p.read_bytes()
    subprocess.run([sys.executable, str(SCRIPT), "--seal", str(p)], check=True, capture_output=True, text=True)
    assert p.read_bytes() == before
    out = subprocess.run([sys.executable, str(SCRIPT), "--id", str(p)], check=True, capture_output=True, text=True).stdout
    check = _load()
    assert check.check_file(p.name, p.read_bytes()) == []
    assert check.identity(p.read_bytes(), p.name)["uuid"] in out


@pytest.mark.parametrize("field", ["contract_version", "applies_to", "inputs", "outputs", "threshold", "sha256"])
def test_each_required_header_field_is_mandatory(field):
    text = "".join(l for l in _sealed().splitlines(keepends=True) if not l.startswith(f"# verification-action-{field}:"))
    assert any(f"missing verification-action-{field} header" in f.message
               for f in _load().check_file("verify_axes.py", text.encode()))


@pytest.mark.parametrize("field,value", [
    ("applies_to", '["figure-3"]'),
    ("applies_to", "[]"),
    ("applies_to", '["figure", "figure"]'),
    ("inputs", "{}"),
    ("inputs", '["image"]'),
    ("outputs", '{"status": ""}'),
    ("outputs", '{"status": "string", "status": "number"}'),
    ("threshold", '{"metric": "error", "operator": "~", "value": 1}'),
    ("threshold", '{"metric": "error", "operator": "<=", "value": true}'),
    ("threshold", '{"metric": "error", "operator": "<=", "value": NaN}'),
    ("threshold", "not-json"),
])
def test_invalid_header_values_are_reported(field, value):
    lines = []
    for l in _sealed().splitlines(keepends=True):
        if l.startswith(f"# verification-action-{field}:"):
            l = f"# verification-action-{field}: {value}\n"
        lines.append(l)
    assert any(f"verification-action-{field}" in f.message
               for f in _load().check_file("verify_axes.py", "".join(lines).encode()))


def test_unknown_header_field_is_reported():
    text = "# verification-action-region: inset1\n" + _sealed()
    assert any("unknown verification-action-region" in f.message
               for f in _load().check_file("verify_axes.py", text.encode()))


@pytest.mark.parametrize("day,files,blocking", [
    ("2026-12-31", {".verification-actions.yml": ""}, True),
    ("2027-01-07", {".verification-actions.yml": ""}, True),
    ("2027-01-08", {".verification-actions.yml": ""}, True),
    ("2027-01-07", {"verification/axes.py": "x = 1\n"}, False),
    ("2027-01-08", {"verification/axes.py": "x = 1\n"}, True),
    ("2027-01-08", {"reproductions/paper.md": "paper"}, False),
    ("2027-01-14", {"replicas/paper.md": "paper"}, False),
    ("2027-01-15", {"reproductions/paper.md": "paper"}, True),
    ("2027-01-15", {"replicas/paper.md": "paper"}, True),
    ("2027-01-15", {"nested/verification/axes.py": "x = 1\n"}, True),
    ("2027-01-31", {"src/app.py": "x = 1\n", "reproductions.md": "text"}, False),
    ("2027-02-01", {"src/app.py": "x = 1\n"}, True),
])
def test_staged_enforcement(repo, monkeypatch, capsys, day, files, blocking):
    from datetime import date
    monkeypatch.setattr(sys.modules[__name__], "current_date", lambda: date.fromisoformat(day))
    _write(repo, {"verify_missing.py": "x = 1\n", **files})
    if blocking:
        with pytest.raises(AssertionError):
            test_changed_verification_code_has_contract_headers()
        assert "::error file=" in capsys.readouterr().out
    else:
        test_changed_verification_code_has_contract_headers()
        out = capsys.readouterr().out
        assert "::warning file=" in out
        assert "::error file=" not in out


def test_removing_marker_does_not_disable_enforcement(repo):
    from datetime import date
    _write(repo, {".verification-actions.yml": ""})
    _git(repo, "branch", "-f", "main", "HEAD")
    _write(repo, {".verification-actions.yml": None, "verify_missing.py": "x = 1\n"})
    assert _load().blocking_reason(repo, range_base(repo), date(2027, 1, 8))


def test_deleting_reproduction_file_counts_as_touching(repo):
    from datetime import date
    _write(repo, {"replicas/old.md": "old"})
    _git(repo, "branch", "-f", "main", "HEAD")
    _write(repo, {"replicas/old.md": None})
    assert _load().blocking_reason(repo, range_base(repo), date(2027, 1, 15))


def test_policy_example_has_valid_header():
    import re
    policy = Path(__file__).resolve().parents[2] / "REUSABLE_VERIFICATION_ACTIONS_POLICY.md"
    blocks = re.findall(r"~~~python\n(.*?)~~~".replace("~~~", chr(96) * 3), policy.read_text(), re.S)
    examples = [x for x in blocks if x.startswith("# verification-action-")]
    assert examples
    for example in examples:
        assert _load().check_file("verify_axes.py", example.encode()) == []


def test_duplicate_of_unchanged_header_declared_file_is_reported(repo):
    _write(repo, {"lib/axes.py": _sealed(path="lib/axes.py")})
    _git(repo, "branch", "-f", "main", "HEAD")
    _write(repo, {"verify_copy.py": _sealed()})
    found = _findings(repo)
    assert [f.path for f in found] == ["verify_copy.py"]
    assert "lib/axes.py" in found[0].message
