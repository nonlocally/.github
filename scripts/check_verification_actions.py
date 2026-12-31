#!/usr/bin/env python3
"""Lint and seal reusable verification-Action programs. Standard library only.

Required header fields, within the first 30 lines:
    contract_version, applies_to, inputs, outputs, threshold, sha256
Each is a comment of the form: # verification-action-<field>: <value>

sha256 covers the exact UTF-8 file body: all bytes except the verification-action
header lines.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath

LANGUAGES = {
    ".py": "python", ".sh": "shell", ".jl": "julia", ".rb": "ruby",
    ".ts": "typescript", ".tsx": "typescript", ".js": "javascript",
    ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript",
    ".go": "go", ".rs": "rust", ".lean": "lean",
}
SLASH = {".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx", ".go", ".rs"}
DIRS = {"verification_actions", "verification-actions", "verification_tests", "verification-tests"}
SKIP_DIRS = {"tests", "test", "docs", "fixtures", "examples", "node_modules", "vendor", ".venv", "venv"}
NAME = re.compile(r"^(?:verify|verifier|verification)(?:[_.-].*)?$|.*[_.-](?:verify|verifier|verification)$", re.I)
FIELDS = ("contract_version", "applies_to", "inputs", "outputs", "threshold", "sha256")
HEADER = re.compile(r"[ \t]*(#|//|--)[ \t]*verification-action-([A-Za-z0-9_-]+)[ \t]*:[ \t]*([^\r\n]*?)[ \t]*(?:\r?\n|\r)?")
MARKER = re.compile(r"^\s*(?:#|//|--)\s*verification-action-[A-Za-z0-9_-]+", re.M)
CONTRACT = re.compile(r"[a-z][a-z0-9_.-]*/[1-9][0-9]*(?:\.[0-9]+)*")
SHA = re.compile(r"[0-9a-f]{64}")
ASSET_TYPES = {"figure", "panel", "inset", "axis", "table", "equation", "text", "page", "document", "cad", "physical_twin"}
OPERATORS = {"<", "<=", ">", ">=", "=="}
LIMIT = 30
NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "urn:verification-action:v1")

OPT_IN_FILE = ".verification-actions.yml"
OPT_IN_BLOCKING = date(2026, 12, 31)
VERIFICATION_BLOCKING = date(2027, 1, 8)
REPRODUCTION_BLOCKING = date(2027, 1, 15)
ALL_VERIFICATION_BLOCKING = date(2027, 2, 1)


@dataclass(frozen=True)
class Finding:
    path: str
    message: str
    line: int = 1


def _lines(text: str) -> list[str]:
    return re.findall(r"[^\r\n]*(?:\r\n|\r|\n|$)", text)[:-1]


def comment(path: str) -> str:
    ext = PurePosixPath(path).suffix.lower()
    if ext in SLASH:
        return "//"
    if ext == ".lean":
        return "--"
    return "#"


def _is_header(line: str, path: str):
    m = HEADER.fullmatch(line)
    return m if m and m.group(1) == comment(path) else None


def _fields(text: str, path: str, head_only: bool = True) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {k: [] for k in FIELDS}
    lines = _lines(text)
    for line in lines[:LIMIT] if head_only else lines:
        m = _is_header(line, path)
        if m:
            fields.setdefault(m.group(2), []).append(m.group(3))
    return fields


def conventional(path: str) -> bool:
    p = PurePosixPath(path)
    if p.suffix.lower() not in LANGUAGES:
        return False
    dirs = p.parts[:-1]
    if any(d in DIRS for d in dirs):
        return True
    if any(d in SKIP_DIRS for d in dirs):
        return False
    if p.name.startswith("test_") or p.name in ("conftest.py", "__init__.py") or ".test." in p.name or ".spec." in p.name:
        return False
    if "verification" in dirs:
        return True
    return bool(NAME.match(p.stem))


def relevant(path: str, data: bytes) -> bool:
    if PurePosixPath(path).suffix.lower() not in LANGUAGES:
        return False
    if conventional(path):
        return True
    return bool(MARKER.search(data.decode("utf-8", errors="replace")))


def canonical(data: bytes, path: str) -> bytes:
    """Return the file body, removing every verification-action header line."""
    text = data.decode("utf-8")
    return "".join(line for line in _lines(text) if not _is_header(line, path)).encode("utf-8")


def _pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate JSON key {k!r}")
        out[k] = v
    return out


def _constant(value):
    raise ValueError(f"non-finite JSON number {value}")


def parse_json(value: str):
    return json.loads(value, object_pairs_hook=_pairs, parse_constant=_constant)


def _strings(items) -> bool:
    return all(isinstance(x, str) and x.strip() for x in items)


def metadata_errors(values: dict[str, str]) -> list[str]:
    errors = []
    if "contract_version" in values and not CONTRACT.fullmatch(values["contract_version"]):
        errors.append("verification-action-contract_version must be versioned, for example notegraph.verify.axes/1")
    for key in ("applies_to", "inputs", "outputs", "threshold"):
        if key not in values:
            continue
        prefix = f"verification-action-{key}"
        try:
            v = parse_json(values[key])
        except (ValueError, TypeError) as exc:
            errors.append(f"{prefix} must be single-line JSON ({exc})")
            continue
        if key == "applies_to":
            if (not isinstance(v, list) or not v or not _strings(v)
                    or len(set(v)) != len(v) or any(x not in ASSET_TYPES for x in v)):
                errors.append(f"{prefix} must be a non-empty JSON list of unique generic asset types: {', '.join(sorted(ASSET_TYPES))}")
        elif key in ("inputs", "outputs"):
            if (not isinstance(v, dict) or not v
                    or not all(k.strip() and ((isinstance(t, str) and t.strip()) or (isinstance(t, dict) and t))
                               for k, t in v.items())):
                errors.append(f"{prefix} must be a non-empty JSON object mapping names to types or non-empty schema objects")
        else:
            valid = isinstance(v, dict) and set(v) == {"metric", "operator", "value"}
            if valid:
                n = v["value"]
                valid = (isinstance(v["metric"], str) and bool(v["metric"].strip())
                         and isinstance(v["operator"], str) and v["operator"] in OPERATORS
                         and isinstance(n, (int, float)) and not isinstance(n, bool)
                         and (not isinstance(n, float) or math.isfinite(n)))
            if not valid:
                errors.append(f'{prefix} must be a default JSON object with exactly metric, operator (<, <=, >, >=, ==), and a finite numeric value')
    return errors


def identity(data: bytes, path: str) -> dict[str, str]:
    language = LANGUAGES.get(PurePosixPath(path).suffix.lower())
    if language is None:
        raise ValueError(f"unsupported source language: {path}")
    body = canonical(data, path)
    contracts = _fields(data.decode("utf-8"), path)["contract_version"]
    if len(contracts) != 1 or not CONTRACT.fullmatch(contracts[0]):
        raise ValueError(f"{path}: expected one versioned verification-action-contract_version in the first {LIMIT} lines")
    digest = hashlib.sha256(body).hexdigest()
    contract = contracts[0]
    # Keep the original identity encoding; the header field is named contract_version.
    uid = uuid.uuid5(NAMESPACE, json.dumps([language, contract, digest], separators=(",", ":")))
    return {"uuid": str(uid), "language": language, "contract": contract, "sha256": digest}


def check_file(path: str, data: bytes) -> list[Finding]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return [Finding(path, "verification code is not UTF-8")]
    f = _fields(text, path)
    out: list[Finding] = []
    all_f = _fields(text, path, head_only=False)
    for n, line in enumerate(_lines(text), 1):
        stripped = line.lstrip()
        if stripped.startswith(comment(path)):
            rest = stripped[len(comment(path)):].lstrip()
            if rest.startswith("verification-action-") and not _is_header(line, path):
                out.append(Finding(path, "malformed verification-action header line", n))
    for key in FIELDS:
        if not f[key]:
            where = f" in the first {LIMIT} lines; found" + (" after them" if all_f[key] else " none")
            out.append(Finding(path, f"missing verification-action-{key} header{where}"))
        elif len(all_f[key]) > 1:
            out.append(Finding(path, f"duplicate verification-action-{key} header"))
    for key in sorted(set(all_f) - set(FIELDS)):
        out.append(Finding(path, f"unknown verification-action-{key} header; required fields are exactly {', '.join(FIELDS)}"))
    values = {k: v[0] for k, v in f.items() if len(v) == 1}
    out.extend(Finding(path, e) for e in metadata_errors(values))
    if len(f["sha256"]) == 1:
        declared = f["sha256"][0]
        if not SHA.fullmatch(declared):
            out.append(Finding(path, "verification-action-sha256 must be 64 lowercase hex characters"))
        elif declared != hashlib.sha256(canonical(data, path)).hexdigest():
            out.append(Finding(path, "verification-action-sha256 mismatch: file body differs; reseal and submit the new program via kg-submissions"))
    return out


def seal(data: bytes, path: str, contract: str | None = None, metadata: dict | None = None) -> bytes:
    if PurePosixPath(path).suffix.lower() not in LANGUAGES:
        raise ValueError(f"unsupported source language: {path}")
    text = data.decode("utf-8")
    existing = _fields(text, path, head_only=False)
    values: dict[str, str] = {}
    for key, vals in existing.items():
        if key not in FIELDS:
            raise ValueError(f"{path}: unknown verification-action-{key} header; remove or rename it")
        if len(vals) > 1:
            raise ValueError(f"{path}: duplicate verification-action-{key} header")
        if vals and key != "sha256":
            values[key] = vals[0]
    if contract is not None:
        values["contract_version"] = contract
    if metadata is not None:
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be a JSON object")
        unknown = set(metadata) - {"applies_to", "inputs", "outputs", "threshold"}
        if unknown:
            raise ValueError(f"unknown metadata fields: {', '.join(sorted(unknown))}")
        for key, value in metadata.items():
            values[key] = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    missing = [k for k in FIELDS if k != "sha256" and k not in values]
    if missing:
        raise ValueError(f"{path}: missing {', '.join(missing)}; provide --contract and --metadata")
    problems = metadata_errors(values)
    if problems:
        raise ValueError("; ".join(problems))

    c = comment(path)
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = _lines(canonical(data, path).decode("utf-8"))
    i = 0
    if lines and lines[0].startswith("#!"):
        i = 1
    if i < len(lines) and i < 2 and re.match(r"#.*coding[:=]\s*[-\w.]+", lines[i]):
        i += 1
    if i > 0 and not lines[i - 1].endswith(("\n", "\r")):
        raise ValueError(f"{path}: the shebang or encoding line must end with a newline")
    values["sha256"] = hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()
    header = [f"{c} verification-action-{k}: {values[k]}{newline}" for k in FIELDS]
    result = "".join(lines[:i] + header + lines[i:]).encode("utf-8")
    findings = check_file(path, result)
    if findings:
        raise ValueError("; ".join(p.message for p in findings))
    return result


def _git(root: Path, *args: str) -> bytes:
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=root, capture_output=True, timeout=20)
    if r.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {r.stderr.decode('utf-8', errors='replace').strip()}")
    return r.stdout


def _tree(root: Path, ref: str = "HEAD") -> dict[str, str]:
    out = {}
    for entry in _git(root, "ls-tree", "-r", "-z", ref).split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        if kind == "blob" and mode in ("100644", "100755"):
            out[name.decode("utf-8", errors="surrogateescape")] = oid
    return out


def _has_marker(root: Path, ref: str) -> bool:
    return bool(_git(root, "ls-tree", "-z", ref, "--", OPT_IN_FILE).strip(b"\0"))


def blocking_reason(root: Path, base: str | None, today: date | None = None) -> str | None:
    """Return why this PR's verification lint blocks, or None when advisory."""
    today = today or datetime.now(timezone.utc).date()
    if base is None:
        return None
    if today >= OPT_IN_BLOCKING and (_has_marker(root, "HEAD") or _has_marker(root, base)):
        return f"{OPT_IN_FILE} is present at the base or head (blocking from {OPT_IN_BLOCKING.isoformat()})"
    if today < min(VERIFICATION_BLOCKING, REPRODUCTION_BLOCKING):
        return None
    raw = _git(root, "diff", "--name-only", "-z", "--no-renames", f"{base}...HEAD", "--")
    changed = [n.decode("utf-8", errors="surrogateescape") for n in raw.split(b"\0") if n]
    folders: set[str] = set()
    if today >= VERIFICATION_BLOCKING:
        folders.add("verification")
    if today >= REPRODUCTION_BLOCKING:
        folders.update({"reproductions", "replicas"})
    for name in changed:
        touched = set(PurePosixPath(name).parts[:-1]) & folders
        if touched:
            folder = sorted(touched)[0]
            return f"pull request touches {folder}/ ({name})"
    if today >= ALL_VERIFICATION_BLOCKING:
        tree = _tree(root)
        raw = _git(root, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=ACMT", f"{base}...HEAD", "--")
        for entry in raw.split(b"\0"):
            if not entry:
                continue
            name = entry.decode("utf-8", errors="surrogateescape")
            if name in tree and PurePosixPath(name).suffix.lower() in LANGUAGES:
                data = _git(root, "cat-file", "blob", tree[name])
                if relevant(name, data):
                    return f"pull request changes verification program {name} (blocking from {ALL_VERIFICATION_BLOCKING.isoformat()})"
    return None


def scan(root: Path, base: str | None) -> list[Finding]:
    """Check added and modified regular files committed in the PR range."""
    if base is None:
        return []
    raw = _git(root, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=ACMT", f"{base}...HEAD", "--")
    changed = [n.decode("utf-8", errors="surrogateescape") for n in raw.split(b"\0") if n]
    tree = _tree(root)
    cache: dict[str, bytes] = {}

    def read(name: str) -> bytes:
        oid = tree[name]
        if oid not in cache:
            cache[oid] = _git(root, "cat-file", "blob", oid)
        return cache[oid]

    findings: list[Finding] = []
    by_oid: dict[str, list[str]] = {}
    for name, oid in tree.items():
        by_oid.setdefault(oid, []).append(name)
    declared: set[str] | None = None

    def header_declared() -> set[str]:
        nonlocal declared
        if declared is None:
            r = subprocess.run(
                ["git", "grep", "-l", "-z", "-E", "verification-action-[A-Za-z0-9_-]", "HEAD", "--"],
                cwd=root, capture_output=True, timeout=20,
            )
            if r.returncode not in (0, 1):
                raise RuntimeError("git grep failed: " + r.stderr.decode("utf-8", errors="replace").strip())
            declared = set()
            for item in r.stdout.split(b"\0"):
                if item.startswith(b"HEAD:"):
                    declared.add(item[5:].decode("utf-8", errors="surrogateescape"))
        return declared

    seen: dict[str, str] = {}
    changed_set = set(changed)
    # Unchanged conventional verification programs are read lazily, only if a
    # changed valid program needs comparison.
    for name in sorted(changed):
        if name not in tree or PurePosixPath(name).suffix.lower() not in LANGUAGES:
            continue
        data = read(name)
        if not relevant(name, data):
            continue
        own = check_file(name, data)
        findings.extend(own)
        if own:
            continue
        uid = identity(data, name)["uuid"]
        duplicates = [
            other for other in by_oid[tree[name]]
            if other != name and PurePosixPath(other).suffix.lower() in LANGUAGES
            and LANGUAGES[PurePosixPath(other).suffix.lower()] == LANGUAGES[PurePosixPath(name).suffix.lower()]
        ]
        if uid in seen:
            duplicates.append(seen[uid])
        if not duplicates:
            for other in sorted(tree):
                if other == name or other in changed_set or not (conventional(other) or other in header_declared()):
                    continue
                other_data = read(other)
                try:
                    if identity(other_data, other)["uuid"] == uid:
                        duplicates.append(other)
                        break
                except (ValueError, UnicodeDecodeError):
                    continue
        if duplicates:
            findings.append(Finding(name, f"identical verification Action already exists at {sorted(set(duplicates))[0]}; reuse that Action and add an APPLIES_TO binding"))
        seen.setdefault(uid, name)
    return findings


def annotation(f: Finding, strict: bool = False) -> str:
    def value(s: str) -> str:
        return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

    def prop(s: str) -> str:
        return value(s).replace(":", "%3A").replace(",", "%2C")

    level = "error" if strict else "warning"
    return (
        f"::{level} file={prop(f.path)},line={f.line}::{value(f.message)}. "
        "Reuse an existing verification Action first; see docs/org-gates.md in the org .github repo."
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--seal", metavar="FILE", help="write or update the contract header of FILE")
    mode.add_argument("--id", metavar="FILE", help="print the content-addressed identity of FILE")
    mode.add_argument("--check", metavar="FILE", nargs="+", help="check the headers of FILE(s)")
    p.add_argument("--contract", help="versioned contract; required when sealing a file without an existing contract")
    p.add_argument("--metadata", metavar="JSON_FILE", help="JSON object containing applies_to, inputs, outputs and threshold; required for a new header")
    args = p.parse_args(argv)
    if (args.contract or args.metadata) and not args.seal:
        p.error("--contract and --metadata are only valid with --seal")
    try:
        if args.seal:
            path = Path(args.seal)
            if path.is_symlink():
                raise ValueError(f"refusing to seal a symlink: {path}")
            metadata = parse_json(Path(args.metadata).read_text(encoding="utf-8")) if args.metadata else None
            result = seal(path.read_bytes(), path.name, args.contract, metadata)
            path.write_bytes(result)
            print(json.dumps(identity(result, path.name), indent=2))
            return 0
        if args.id:
            path = Path(args.id)
            print(json.dumps(identity(path.read_bytes(), path.name), indent=2))
            return 0
        problems: list[Finding] = []
        for name in args.check:
            path = Path(name)
            problems.extend(check_file(name, path.read_bytes()))
        for f in problems:
            print(f"{f.path}: {f.message}", file=sys.stderr)
        return 1 if problems else 0
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
