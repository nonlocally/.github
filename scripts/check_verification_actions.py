#!/usr/bin/env python3
"""Lint and seal reusable verification-Action programs. Standard library only.

Header (within the first 30 lines):
    # verification-action-contract: notegraph.verify.axes/1
    # verification-action-sha256: <64 lowercase hex characters>

The sha256 covers the exact UTF-8 program bytes with only the sha256 header line
removed. The program therefore cannot contain a self-referential hash.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import uuid
from dataclasses import dataclass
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
HEADER = re.compile(r"[ \t]*(#|//|--|/\*?)?[ \t]*verification-action-(contract|sha256):[ \t]*([^\r\n]*?)[ \t]*(?:\r?\n|\r)?")
HASH_LINE = re.compile(r"[ \t]*(?:#|//|--)[ \t]*verification-action-sha256:[^\r\n]*(?:\r\n|\r|\n|$)")
MARKER = re.compile(r"^\s*(?:#|//|--)\s*verification-action-(?:contract|sha256)\b", re.M)
CONTRACT = re.compile(r"[a-z][a-z0-9_.-]*/[1-9][0-9]*(?:\.[0-9]+)*")
SHA = re.compile(r"[0-9a-f]{64}")
LIMIT = 30
NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "urn:verification-action:v1")


@dataclass(frozen=True)
class Finding:
    path: str
    message: str
    line: int = 1


def _lines(text: str) -> list[str]:
    """Split only on source line endings, preserving them."""
    return re.findall(r"[^\r\n]*(?:\r\n|\r|\n|$)", text)[:-1]


def comment(path: str) -> str:
    ext = PurePosixPath(path).suffix.lower()
    if ext in SLASH:
        return "//"
    if ext == ".lean":
        return "--"
    return "#"


def _fields(text: str, path: str, head_only: bool = True) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {"contract": [], "sha256": []}
    lines = _lines(text)
    for line in lines[:LIMIT] if head_only else lines:
        m = HEADER.fullmatch(line)
        if m and m.group(1) == comment(path):
            fields[m.group(2)].append(m.group(3))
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
    if p.name.startswith("test_") or p.name == "conftest.py" or ".test." in p.name or ".spec." in p.name:
        return False
    return bool(NAME.match(p.stem))


def relevant(path: str, data: bytes) -> bool:
    if PurePosixPath(path).suffix.lower() not in LANGUAGES:
        return False
    if conventional(path):
        return True
    return bool(MARKER.search(data.decode("utf-8", errors="replace")))


def canonical(data: bytes, path: str) -> bytes:
    text = data.decode("utf-8")
    kept = []
    for line in _lines(text):
        m = HASH_LINE.fullmatch(line)
        if m and line.lstrip().startswith(comment(path)):
            continue
        kept.append(line)
    return "".join(kept).encode("utf-8")


def identity(data: bytes, path: str) -> dict[str, str]:
    language = LANGUAGES.get(PurePosixPath(path).suffix.lower())
    if language is None:
        raise ValueError(f"unsupported source language: {path}")
    body = canonical(data, path)
    contracts = _fields(body.decode("utf-8"), path)["contract"]
    if len(contracts) != 1 or not CONTRACT.fullmatch(contracts[0]):
        raise ValueError(f"{path}: expected one versioned verification-action-contract in the first {LIMIT} lines")
    digest = hashlib.sha256(body).hexdigest()
    contract = contracts[0]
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
    for key in ("contract", "sha256"):
        if not f[key]:
            where = f" after the first {LIMIT} lines" if all_f[key] else ""
            out.append(Finding(path, f"missing verification-action-{key} header{where}"))
        elif len(all_f[key]) > 1:
            out.append(Finding(path, f"duplicate verification-action-{key} header"))
    if len(f["contract"]) == 1 and not CONTRACT.fullmatch(f["contract"][0]):
        out.append(Finding(path, "verification-action-contract must be versioned, for example notegraph.verify.axes/1"))
    if len(f["sha256"]) == 1:
        declared = f["sha256"][0]
        if not SHA.fullmatch(declared):
            out.append(Finding(path, "verification-action-sha256 must be 64 lowercase hex characters"))
        elif declared != hashlib.sha256(canonical(data, path)).hexdigest():
            out.append(Finding(path, "verification-action-sha256 mismatch: program changed; reseal and submit the new program via kg-submissions"))
    return out


def seal(data: bytes, path: str, contract: str) -> bytes:
    if not CONTRACT.fullmatch(contract):
        raise ValueError(f"invalid contract: {contract!r}; expected a versioned name such as notegraph.verify.axes/1")
    if PurePosixPath(path).suffix.lower() not in LANGUAGES:
        raise ValueError(f"unsupported source language: {path}")
    body = canonical(data, path).decode("utf-8")
    c = comment(path)
    newline = "\r\n" if "\r\n" in body else "\n"
    lines = _lines(body)
    existing = [i for i, line in enumerate(lines) if (
        (m := HEADER.fullmatch(line)) and m.group(1) == c and m.group(2) == "contract"
    )]
    if len(existing) > 1:
        raise ValueError(f"{path}: duplicate verification-action-contract header")
    if existing:
        i = existing[0]
        ending = lines[i][len(lines[i].rstrip("\r\n")):]
        if not ending:
            ending = newline
        lines[i] = f"{c} verification-action-contract: {contract}{ending}"
    else:
        i = 0
        if lines and lines[0].startswith("#!"):
            i = 1
        if i < len(lines) and i < 2 and re.match(r"#.*coding[:=]\s*[-\w.]+", lines[i]):
            i += 1
        if i > 0 and not lines[i - 1].endswith(("\n", "\r")):
            lines[i - 1] += newline
        lines.insert(i, f"{c} verification-action-contract: {contract}{newline}")
    unsigned = "".join(lines).encode("utf-8")
    digest = hashlib.sha256(unsigned).hexdigest()
    lines.insert(i + 1, f"{c} verification-action-sha256: {digest}{newline}")
    result = "".join(lines).encode("utf-8")
    problems = check_file(path, result)
    if problems:
        raise ValueError("; ".join(p.message for p in problems))
    return result


def _git(root: Path, *args: str) -> bytes:
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=root, capture_output=True, timeout=20)
    if r.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {r.stderr.decode('utf-8', errors='replace').strip()}")
    return r.stdout


def _tree(root: Path) -> dict[str, str]:
    out = {}
    for entry in _git(root, "ls-tree", "-r", "-z", "HEAD").split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        if kind == "blob" and mode in ("100644", "100755"):
            out[name.decode("utf-8", errors="surrogateescape")] = oid
    return out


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
                if other == name or other in changed_set or not conventional(other):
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
    p.add_argument("--contract", help="versioned contract, required with --seal")
    args = p.parse_args(argv)
    if args.seal and not args.contract:
        p.error("--seal requires --contract")
    if args.contract and not args.seal:
        p.error("--contract is only valid with --seal")
    try:
        if args.seal:
            path = Path(args.seal)
            if path.is_symlink():
                raise ValueError(f"refusing to seal a symlink: {path}")
            result = seal(path.read_bytes(), path.name, args.contract)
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
