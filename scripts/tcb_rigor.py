#!/usr/bin/env python3
"""Fail-closed TCB rigor rubric for Lean / Trusted Computing Base repositories.

Grades seven points mirrored from Englund-Garage/axiomatic-world-model and
Englund-Garage/LeanEDA:

  R1  Pinned Layer 1 TCB import (axiomatic-world-model / LeanEDA)
  R2  Gate E2: no sorry, no ad-hoc formula defs, explicit ValidityRegime
  R3  SHA-256 oracle certificate binding; no axioms
  R4  #print axioms on every top-level theorem; no native_decide
  R5  Independent leanchecker replay wired in CI or scripts
  R6  Planted negative control wired in CI or scripts
  R7  TCB.md proof-carrying summary + review-only provenance staging

Non-Lean trees skip (exit 0). In-scope trees fail closed (exit 1) on any
finding. `--help` / `-h` exit before any filesystem walk of a consumer tree
beyond argparse.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".lake",
    ".venv",
    "venv",
    "node_modules",
    "lake-packages",
    "__pycache__",
    ".tox",
}
LAYER1_URL_MARKERS = (
    "axiomatic-world-model",
    "Englund-Garage/LeanEDA",
    "github.com/Englund-Garage/LeanEDA",
)
LAYER1_IMPORTS = (
    "QITFoundation",
    "AxQM",
    "ChipDesignLean",
    "Textbooks",
    "LeanEDA",
)
LAYER1_SELF_NAMES = {"QITFoundation", "ChipDesignLean"}
PHYSICS_PATH_RE = re.compile(
    r"(Physics|Optics|Maxwell|Electromag|Quantum|Thermo|Mechanics|Circuit|Photonic|Photon)",
    re.I,
)
SHA256_RE = re.compile(r"\b[0-9a-fA-F]{64}\b")
REV_RE = re.compile(r"\b[0-9a-fA-F]{40}\b")
_ATTR = r"(?:@\[[^\]]*\][ \t\n]*)*"
_MODS = r"(?:(?:private|protected|noncomputable|scoped|local|unsafe)[ \t]+)*"
THEOREM_RE = re.compile(
    rf"(?m)^[ \t]*{_ATTR}{_MODS}(?:theorem|lemma)[ \t]+([A-Za-z_][A-Za-z0-9_'.]*)"
)
PRINT_AXIOMS_RE = re.compile(r"(?m)^[ \t]*#print[ \t]+axioms[ \t]+(\S+)")
AXIOM_RE = re.compile(rf"(?<![A-Za-z0-9_'.]){_ATTR}{_MODS}axiom\b")
NAMESPACE_RE = re.compile(r"(?m)^[ \t]*namespace[ \t]+([A-Za-z_][A-Za-z0-9_'.]*)")
END_RE = re.compile(r"(?m)^[ \t]*end(?:[ \t]+([A-Za-z_][A-Za-z0-9_'.]*))?[ \t]*$")
SORRY_RE = re.compile(r"\b(sorry|admit|sorryAx)\b")
NATIVE_RE = re.compile(
    r"\bnative_decide\b|\bdecide\s*\+\s*native\b|\bLean\.ofReduceBool\b|\bofReduceBool\b"
)
PRINT_AXIOMS_REWRITE_RE = re.compile(
    r"\b(?:macro_rules|elab_rules)\b[\s\S]{0,400}printAxioms|printAxioms[\s\S]{0,400}\b(?:macro_rules|elab_rules)\b"
)
FORMULA_DEF_RE = re.compile(
    r"(?m)^[ \t]*(?:(?:private|protected|noncomputable)[ \t]+)*"
    r"def[ \t]+([A-Za-z_][A-Za-z0-9_']*).*:[ \t]*(?:Real|ℝ|Float)\b[ \t]*:=[ \t]*(.+)$"
)
DECIMAL_RE = re.compile(r"\d+\.\d+")
INEQ_RE = re.compile(r"<|>|≤|≥|<=|>=")
NEGATIVE_MARKERS = (
    "negative_control",
    "negative-control",
    "ci_negative_controls",
    "planted negative",
    "planted_negative",
)
TRUE_VALUES = {"1", "true", "yes", "on"}
FALSE_VALUES = {"0", "false", "no", "off"}


def mask_non_code(text: str) -> str:
    """Replace comments and string literals with spaces, keeping newlines."""
    chars = list(text)
    n = len(chars)
    i = 0

    def blank(start: int, end: int) -> None:
        for k in range(start, end):
            if chars[k] != "\n":
                chars[k] = " "

    while i < n:
        c = chars[i]
        nxt = chars[i + 1] if i + 1 < n else ""
        if c == "-" and nxt == "-":
            j = i
            while j < n and chars[j] != "\n":
                j += 1
            blank(i, j)
            i = j
            continue
        if c == "/" and nxt == "-":
            depth = 1
            j = i + 2
            while j < n and depth:
                if j + 1 < n and chars[j] == "/" and chars[j + 1] == "-":
                    depth += 1
                    j += 2
                elif j + 1 < n and chars[j] == "-" and chars[j + 1] == "/":
                    depth -= 1
                    j += 2
                else:
                    j += 1
            blank(i, j)
            i = j
            continue
        if c == "'":
            # Char literal, not an identifier prime (`foo'`). `'\"'` must not
            # open a string and hide the next declaration.
            j = i + 1
            if j < n and chars[j] == "\\":
                j += 2
                if j < n and chars[j - 1] in "xuU" and j < n:
                    while j < n and chars[j] in "0123456789abcdefABCDEF":
                        j += 1
            elif j < n and chars[j] != "'":
                j += 1
            if j < n and chars[j] == "'":
                blank(i, j + 1)
                i = j + 1
                continue
        if c == '"':
            j = i + 1
            while j < n:
                if chars[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if chars[j] == '"':
                    j += 1
                    break
                j += 1
            blank(i, j)
            i = j
            continue
        i += 1
    return "".join(chars)


def _skipped(path: Path, root: Path) -> bool:
    try:
        rel = path.relative_to(root)
    except ValueError:
        return True
    return any(part in SKIP_DIRS for part in rel.parts)


def iter_files(root: Path, suffixes: tuple[str, ...]) -> list[Path]:
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        base = Path(dirpath)
        for name in filenames:
            path = base / name
            if path.suffix in suffixes or name in suffixes:
                if not _skipped(path, root):
                    out.append(path)
    return sorted(out)


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def toggle_value() -> str:
    raw = os.environ.get("ORG_GATE_TCB_RIGOR", "auto").strip().lower()
    return raw or "auto"


def is_lean_or_tcb(root: Path) -> bool:
    markers = (
        root / "lean-toolchain",
        root / "lakefile.toml",
        root / "lakefile.lean",
        root / "TCB.md",
        root / "Textbooks" / "TCB.md",
    )
    if any(p.is_file() for p in markers):
        return True
    if any(root.glob("*/lean-toolchain")) or any(root.glob("*/lakefile.toml")):
        return True
    return bool(iter_files(root, (".lean",)))


def lakefile_name(root: Path) -> str | None:
    toml = root / "lakefile.toml"
    if toml.is_file():
        m = re.search(r'(?m)^name\s*=\s*"([^"]+)"', read_text(toml))
        if m:
            return m.group(1)
    lean = root / "lakefile.lean"
    if lean.is_file():
        m = re.search(r"package\s+([A-Za-z0-9_']+)", read_text(lean))
        if m:
            return m.group(1)
    return None


def is_layer1_self(root: Path) -> bool:
    name = lakefile_name(root)
    if name in {"QITFoundation", "ChipDesignLean"}:
        return True
    if (root / "QITFoundation").is_dir() and (root / "QITFoundation.lean").is_file():
        return True
    if (root / "ChipDesignLean").is_dir():
        return True
    return False


def _packages_from_manifest(root: Path) -> list[dict]:
    found: list[dict] = []
    for path in [root / "lake-manifest.json", *root.glob("*/lake-manifest.json")]:
        if not path.is_file() or _skipped(path, root):
            continue
        try:
            data = json.loads(read_text(path) or "{}")
        except json.JSONDecodeError:
            continue
        for pkg in data.get("packages") or []:
            if isinstance(pkg, dict):
                found.append(pkg)
    return found


def _lakefile_texts(root: Path) -> str:
    chunks = []
    for path in [
        root / "lakefile.toml",
        root / "lakefile.lean",
        *root.glob("*/lakefile.toml"),
        *root.glob("*/lakefile.lean"),
    ]:
        if path.is_file() and not _skipped(path, root):
            chunks.append(read_text(path))
    return "\n".join(chunks)


def pinned_layer1(root: Path) -> bool:
    if is_layer1_self(root):
        return True
    for pkg in _packages_from_manifest(root):
        url = str(pkg.get("url") or pkg.get("git") or "")
        rev = str(pkg.get("rev") or "")
        if any(marker in url for marker in LAYER1_URL_MARKERS) and REV_RE.fullmatch(rev):
            return True
    text = _lakefile_texts(root)
    if any(marker in text for marker in LAYER1_URL_MARKERS) and REV_RE.search(text):
        # Require the rev to sit near a Layer 1 URL, not merely somewhere in the file.
        for marker in LAYER1_URL_MARKERS:
            idx = text.find(marker)
            if idx >= 0 and REV_RE.search(text[idx : idx + 400]):
                return True
    return False


def lean_sources(root: Path) -> list[tuple[Path, str, str]]:
    files = []
    for path in iter_files(root, (".lean",)):
        raw = read_text(path)
        files.append((path, raw, mask_non_code(raw)))
    return files


def corpus_text(root: Path, folders: tuple[str, ...], suffixes: tuple[str, ...]) -> str:
    chunks: list[str] = []
    for folder in folders:
        base = root / folder
        if not base.exists():
            continue
        if base.is_file():
            chunks.append(read_text(base))
            continue
        for path in iter_files(base, suffixes):
            chunks.append(read_text(path))
    # Also scan top-level scripts named for the controls.
    for path in iter_files(root, suffixes):
        rel = str(path.relative_to(root))
        if rel.startswith("scripts/") or rel.startswith(".github/"):
            chunks.append(read_text(path))
    return "\n".join(chunks)


def find_tcb_md(root: Path) -> Path | None:
    for candidate in (root / "TCB.md", root / "Textbooks" / "TCB.md"):
        if candidate.is_file():
            return candidate
    matches = [p for p in iter_files(root, (".md",)) if p.name == "TCB.md"]
    return matches[0] if matches else None


def provenance_paths(root: Path) -> list[Path]:
    found: list[Path] = []
    for candidate in (
        root / "provenance.json",
        root / "Textbooks" / "provenance.json",
        root / "provenance",
        root / "staged-writes",
    ):
        if candidate.exists():
            found.append(candidate)
    return found


def check_r1(root: Path, sources: list[tuple[Path, str, str]]) -> list[str]:
    findings: list[str] = []
    if not pinned_layer1(root):
        findings.append(
            "R1: Layer 1 TCB import is missing or unpinned "
            "(require Englund-Garage/axiomatic-world-model or Englund-Garage/LeanEDA "
            "with a 40-character git rev)"
        )
    for path, _raw, code in sources:
        rel = str(path.relative_to(root))
        imports_mathlib = bool(re.search(r"(?m)^[ \t]*import[ \t]+Mathlib\b", code))
        imports_layer1 = any(
            re.search(rf"(?m)^[ \t]*import[ \t]+{name}\b", code) for name in LAYER1_IMPORTS
        )
        physics = bool(PHYSICS_PATH_RE.search(rel) or PHYSICS_PATH_RE.search(code))
        if imports_mathlib and physics and not imports_layer1 and not is_layer1_self(root):
            findings.append(
                f"R1: Mathlib-only physics island in {rel} "
                "(import a pinned Layer 1 TCB module)"
            )
    return findings


def check_r2(sources: list[tuple[Path, str, str]]) -> list[str]:
    findings: list[str] = []
    saw_regime = False
    for path, _raw, code in sources:
        if re.search(r"\b\w*ValidityRegime\b", code):
            saw_regime = True
        if SORRY_RE.search(code):
            findings.append(f"R2: sorry/admit/sorryAx in {path.name}")
        for match in FORMULA_DEF_RE.finditer(code):
            body = match.group(2)
            if re.search(r"[+\-*/]", body):
                findings.append(
                    f"R2: un-derived ad-hoc formula def `{match.group(1)}` in {path.name} "
                    "(bundle the quantity with its derivation proof)"
                )
    if sources and not saw_regime:
        findings.append("R2: explicit ValidityRegime is missing")
    return findings


def _all_text(root: Path, sources: list[tuple[Path, str, str]]) -> str:
    chunks = [raw for _p, raw, _c in sources]
    tcb = find_tcb_md(root)
    if tcb:
        chunks.append(read_text(tcb))
    for path in provenance_paths(root):
        if path.is_file():
            chunks.append(read_text(path))
        elif path.is_dir():
            for child in iter_files(path, (".json", ".md", ".txt")):
                chunks.append(read_text(child))
    return "\n".join(chunks)


def check_r3(root: Path, sources: list[tuple[Path, str, str]]) -> list[str]:
    findings: list[str] = []
    decimal_hits: list[str] = []
    for path, _raw, code in sources:
        if AXIOM_RE.search(code):
            findings.append(f"R3: axiom declaration in {path.name}")
        for lineno, line in enumerate(code.splitlines(), 1):
            if DECIMAL_RE.search(line) and INEQ_RE.search(line):
                decimal_hits.append(f"{path.name}:{lineno}")
    if decimal_hits:
        blob = _all_text(root, sources)
        digest = SHA256_RE.search(blob)
        mentions_cert = bool(re.search(r"SHA-256|sha256|oracle certificate", blob, re.I))
        if not digest or not mentions_cert:
            findings.append(
                "R3: hardcoded decimal inequality without a linked SHA-256 oracle "
                f"certificate ({', '.join(decimal_hits[:5])})"
            )
    return findings


def _qualified_theorems(code: str) -> list[str]:
    """Top-level theorem names, qualified by any enclosing `namespace`."""
    events: list[tuple[int, str, str]] = []
    for match in NAMESPACE_RE.finditer(code):
        events.append((match.start(), "ns", match.group(1)))
    for match in END_RE.finditer(code):
        events.append((match.start(), "end", match.group(1) or ""))
    for match in THEOREM_RE.finditer(code):
        events.append((match.start(), "thm", match.group(1)))
    events.sort()
    stack: list[str] = []
    names: list[str] = []
    for _pos, kind, value in events:
        if kind == "ns":
            stack.append(value)
        elif kind == "end":
            if stack and (not value or stack[-1] == value or stack[-1].endswith("." + value)):
                stack.pop()
            elif stack:
                stack.pop()
        else:
            names.append(".".join([*stack, value]) if stack else value)
    return names


def _print_covers(printed: set[str], qualified: str) -> bool:
    if qualified in printed:
        return True
    short = qualified.rsplit(".", 1)[-1]
    return short in printed and sum(1 for p in printed if p == short or p.endswith("." + short)) == 1


def check_r4(sources: list[tuple[Path, str, str]]) -> list[str]:
    findings: list[str] = []
    theorems: list[tuple[str, str]] = []
    printed: set[str] = set()
    for path, _raw, code in sources:
        if NATIVE_RE.search(code):
            findings.append(f"R4: native_decide/decide +native/ofReduceBool in {path.name}")
        if SORRY_RE.search(code):
            findings.append(f"R4: sorry/admit/sorryAx in {path.name}")
        if PRINT_AXIOMS_REWRITE_RE.search(code):
            findings.append(f"R4: macro_rules/elab_rules rewrite #print axioms in {path.name}")
        for name in _qualified_theorems(code):
            theorems.append((name, path.name))
        for match in PRINT_AXIOMS_RE.finditer(code):
            printed.add(match.group(1).rstrip("."))
    missing = [f"{name} ({fname})" for name, fname in theorems if not _print_covers(printed, name)]
    if missing:
        findings.append(
            "R4: #print axioms missing for top-level theorem(s): " + ", ".join(missing[:12])
        )
    return findings


def _without_comments(text: str) -> str:
    kept: list[str] = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#") or stripped.startswith("--"):
            continue
        kept.append(line)
    return "\n".join(kept)


def check_r5(root: Path) -> list[str]:
    blob = _without_comments(
        corpus_text(root, (".github", "scripts"), (".yml", ".yaml", ".py", ".sh", ".lean"))
    )
    if "leanchecker" not in blob:
        return ["R5: independent leanchecker replay is not wired in CI or scripts"]
    return []


def check_r6(root: Path) -> list[str]:
    blob = _without_comments(
        corpus_text(
            root, (".github", "scripts", "tests"), (".yml", ".yaml", ".py", ".sh", ".lean")
        )
    ).lower()
    if not any(marker in blob for marker in NEGATIVE_MARKERS):
        return ["R6: planted negative control is not wired in CI, scripts, or tests"]
    return []


def check_r7(root: Path) -> list[str]:
    findings: list[str] = []
    tcb = find_tcb_md(root)
    if tcb is None:
        findings.append("R7: TCB.md proof-carrying summary is missing")
        tcb_text = ""
    else:
        tcb_text = read_text(tcb)
        if not re.search(r"\b(proved|proven|assumed|assumption|kernel|axioms?)\b", tcb_text, re.I):
            findings.append("R7: TCB.md does not summarize what is proved and what is assumed")
    prov = provenance_paths(root)
    if not prov:
        findings.append("R7: review-only provenance staging is missing (provenance.json)")
        prov_text = ""
    else:
        chunks = []
        for path in prov:
            if path.is_file():
                chunks.append(read_text(path))
            else:
                for child in iter_files(path, (".json", ".md", ".txt")):
                    chunks.append(read_text(child))
        prov_text = "\n".join(chunks)
    blob = f"{tcb_text}\n{prov_text}"
    if prov and not re.search(r"review[-_ ]only|review_only", blob, re.I):
        findings.append("R7: provenance is not marked review-only / staged for review")
    return findings


def evaluate(root: Path) -> tuple[str, list[str]]:
    """Return (`skip`|`pass`|`fail`, findings)."""
    mode = toggle_value()
    if mode in FALSE_VALUES:
        return "skip", ["tcb-rigor skip: ORG_GATE_TCB_RIGOR is false"]
    in_scope = mode in TRUE_VALUES or is_lean_or_tcb(root)
    if not in_scope:
        return "skip", ["tcb-rigor skip: not a Lean/TCB repository"]
    sources = lean_sources(root)
    findings: list[str] = []
    findings.extend(check_r1(root, sources))
    findings.extend(check_r2(sources))
    findings.extend(check_r3(root, sources))
    findings.extend(check_r4(sources))
    findings.extend(check_r5(root))
    findings.extend(check_r6(root))
    findings.extend(check_r7(root))
    if mode in TRUE_VALUES and not sources and not is_lean_or_tcb(root):
        findings.append("R1: tcb-rigor was forced on but the tree has no Lean/TCB sources")
    return ("fail" if findings else "pass"), findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tcb_rigor.py",
        description="Fail-closed tcb-rigor rubric for Lean/TCB repositories.",
    )
    parser.add_argument(
        "--root",
        default=os.environ.get("REPO_ROOT", "."),
        help="Repository root to grade (default: REPO_ROOT or cwd)",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    status, findings = evaluate(root)
    if status == "skip":
        print(findings[0])
        return 0
    if status == "pass":
        print("tcb-rigor PASS: all 7 rubric points hold")
        return 0
    print("tcb-rigor FAIL (fail-closed):")
    for item in findings:
        print(f"  - {item}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
