"""Audit documentation claims about Dutch postcode validation.

The auditor is purely static: audited Python source is parsed with
``ast`` and never executed, and documentation is read as text with
fenced Markdown blocks ignored.
"""

import argparse
import ast
import json
import re
import sys
from pathlib import Path

from . import __version__

POSITIVE_ID = "documented-nl-postcode-validation-claim-false"
NEGATIVE_ID = "documented-no-nl-postcode-validation-claim-false"

_SUBJECT = r"(?:\b(?:dutch|netherlands)\s+(?:postcodes?|postal\s+codes?)\b|(?:stdnum\.)?nl\.postcode\b)"
_VALIDATE_WORD = r"(?:validat\w*|is_valid|check\w*)"

_NEGATIVE_RE = re.compile(
    r"(?:does\s+not|doesn't|do\s+not|don't|cannot|can't|never|without|no|not|lacks?|missing)"
    r"[^.\n]{0,40}?" + _VALIDATE_WORD + r"[^.\n]{0,40}?" + _SUBJECT
    + r"|" + _SUBJECT + r"[^.\n]{0,40}?(?:is\s+not|not|never|no)\s+"
    + _VALIDATE_WORD
    + r"|no\s+" + _SUBJECT + r"\s+validation"
    + r"|without\s+" + _SUBJECT + r"\s+validation",
    re.IGNORECASE,
)
_POSITIVE_RE = re.compile(
    _VALIDATE_WORD + r"[^.\n]{0,40}?" + _SUBJECT
    + r"|" + _SUBJECT + r"\s+validation"
    + r"|" + _SUBJECT + r"[^.\n]{0,30}?" + _VALIDATE_WORD,
    re.IGNORECASE,
)

_EVIDENCE_FUNCS = {"validate", "is_valid"}
_SKIP_DIRS = {".git", "__pycache__", "dist", "build"}
_CLAIM_SUFFIXES = {".md", ".rst", ".txt"}


def _iter_files(root):
    if root.is_file():
        yield root
        return
    for path in sorted(root.rglob("*")):
        if any(part in _SKIP_DIRS or part.endswith(".egg-info")
               for part in path.relative_to(root).parts):
            continue
        if path.is_file():
            yield path


def _claims_in(path):
    """Yield (line_number, kind, text) for claim lines in a doc file."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return
    in_fence = False
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if _NEGATIVE_RE.search(line):
            yield number, "negative", line.strip()
        elif _POSITIVE_RE.search(line):
            yield number, "positive", line.strip()


def _evidence_in(path):
    """Return True if a Python file shows validation evidence."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError):
        return False
    func_aliases = set()
    module_aliases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            module = node.module or ""
            for alias in node.names:
                bound = alias.asname or alias.name
                if module == "stdnum.nl.postcode" and alias.name in _EVIDENCE_FUNCS:
                    func_aliases.add(bound)
                elif module == "stdnum.nl" and alias.name == "postcode":
                    module_aliases.add(bound)
                elif module == "stdnum" and alias.name == "nl":
                    module_aliases.add(bound + ".postcode")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "stdnum.nl.postcode":
                    module_aliases.add(alias.asname or "stdnum.nl.postcode")
                elif alias.name == "stdnum.nl":
                    module_aliases.add((alias.asname or "stdnum.nl") + ".postcode")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id in func_aliases:
            return True
        if isinstance(func, ast.Attribute) and func.attr in _EVIDENCE_FUNCS:
            parts = []
            current = func.value
            while isinstance(current, ast.Attribute):
                parts.append(current.attr)
                current = current.value
            if isinstance(current, ast.Name):
                parts.append(current.id)
                if ".".join(reversed(parts)) in module_aliases:
                    return True
    return False


def _is_test_path(path, root):
    try:
        parts = path.relative_to(root).parts if root.is_dir() else (path.name,)
    except ValueError:
        parts = path.parts
    return "tests" in parts or path.name.startswith("test_")


def audit_path(root):
    """Audit a file or directory; return (findings, scanned_counts)."""
    root = Path(root)
    claims = []          # (path, line, kind, text)
    production_evidence = False
    test_evidence = False
    scanned = {"documents": 0, "python": 0}
    for path in _iter_files(root):
        suffix = path.suffix.lower()
        if suffix in _CLAIM_SUFFIXES:
            scanned["documents"] += 1
            for number, kind, text in _claims_in(path):
                claims.append((path, number, kind, text))
        elif suffix == ".py":
            scanned["python"] += 1
            if _evidence_in(path):
                if _is_test_path(path, root):
                    test_evidence = True
                else:
                    production_evidence = True
    findings = []
    for path, number, kind, text in claims:
        if kind == "positive" and not (production_evidence or test_evidence):
            findings.append({
                "id": POSITIVE_ID,
                "severity": "high",
                "path": str(path),
                "line": number,
                "message": "Documentation claims Dutch postcode validation "
                           "but no validation evidence was found: " + text,
            })
        elif kind == "negative" and (production_evidence or test_evidence):
            findings.append({
                "id": NEGATIVE_ID,
                "severity": "high" if production_evidence else "medium",
                "path": str(path),
                "line": number,
                "message": "Documentation denies Dutch postcode validation "
                           "but validation evidence was found: " + text,
            })
    return findings, scanned


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="nl-postcode-validation-claim-audit",
        description="Audit Dutch postcode documentation claims against "
                    "Python source evidence.",
    )
    parser.add_argument("--version", action="version",
                        version="%(prog)s " + __version__)
    sub = parser.add_subparsers(dest="command")
    audit = sub.add_parser("audit", help="audit a file or directory")
    audit.add_argument("path")
    audit.add_argument("--json", action="store_true", dest="as_json")
    audit.add_argument("--verbose", action="store_true")
    audit.add_argument("--ignore", action="append", default=[],
                       metavar="ID", help="suppress a finding id")
    args = parser.parse_args(argv)
    if args.command != "audit":
        parser.print_usage(sys.stderr)
        return 2
    root = Path(args.path)
    if not root.exists():
        print("error: path does not exist: %s" % root, file=sys.stderr)
        return 2
    try:
        findings, scanned = audit_path(root)
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    ignored = set(args.ignore)
    findings = [f for f in findings if f["id"] not in ignored]
    if args.as_json:
        payload = {"findings": findings}
        if args.verbose:
            payload["scanned"] = scanned
        print(json.dumps(payload, indent=2))
    else:
        for finding in findings:
            print("%s:%s: %s [%s] %s" % (
                finding["path"], finding["line"], finding["id"],
                finding["severity"], finding["message"]))
        if not findings:
            print("No findings.")
        if args.verbose:
            print("Scanned %d document(s), %d Python file(s)." % (
                scanned["documents"], scanned["python"]))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
