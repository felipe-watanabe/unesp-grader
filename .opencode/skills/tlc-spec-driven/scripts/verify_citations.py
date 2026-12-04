#!/usr/bin/env python3
"""
verify_citations.py - deterministic check that validation.md's `file:line`
citations actually exist in the files they claim to quote.

The skill's evidence-or-zero rule is prose the model must remember and apply
honestly. A prior run showed the failure mode this closes: a validation.md
claimed "14/14 ACs matched, evidence-or-zero" while most of its `file:line` +
assertion citations were wrong line numbers or quoted code that did not exist
anywhere in the file (a workspace-ID literal invented outright, method calls
like `verifyNoInteractions(x)` cited where the real code used a different
call). validate_state.py only checks that citation-*shaped* text is present -
it cannot tell a real citation from a fabricated one. This script can, for the
literal/token level: it re-opens every cited file and confirms the quoted
string literals and method-call names in the same table cell actually appear
in it.

What it checks (per citation found in validation.md):
  - The cited file exists under --root.
  - The cited line number(s) are within the file's line count.
  - Every double-quoted string literal (len >= 3) and every method-call-like
    token (`name(`) found in the SAME markdown table cell as the citation
    appears somewhere in the cited file - ERROR if it appears nowhere in the
    file (fabrication), WARN if it appears only outside a small window around
    the cited line (stale line number, real content).

What it does NOT check (heuristic, not a parser - see the skill's own
Evidence Integrity Mandate / references/validate.md for the parts that stay a
model judgment call):
  - Whether the "Spec-defined outcome" column actually matches spec.md's
    literal AC wording for that requirement ID.
  - Whether a multi-clause AC (e.g. "count, total, items, and a prompt") has
    a citation for every clause, or just one clause dressed up as the whole.
  - Discrimination-sensor "Description" cells (the mutation description lives
    in a different table cell than the citation and is prose, not a formal
    citation).
  - Semantic correctness of the assertion (only presence of the quoted
    literals/tokens in the file, not that they're wired together the way the
    citation claims).

Operates only on the .specs/ markdown artifact plus whatever source files it
cites (stack- and language-agnostic: it treats cited files as plain text). No
dependencies beyond the standard library.

Usage:
  python3 <skill-dir>/scripts/verify_citations.py <feature-or-path-to-validation.md> [--root PATH] [--window N]

Exit codes: 0 clean (no fabricated/missing evidence), 1 errors found, 2 usage error.
"""

import argparse
import os
import re
import sys

CITATION_RE = re.compile(r"`([\w./-]+\.[A-Za-z0-9]+):([\d,\-]+)`")
BACKTICK_RE = re.compile(r"`([^`]+)`")
STRING_LITERAL_RE = re.compile(r'"([^"]{3,})"')
METHOD_CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]{2,})\s*\(")
BARE_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

DEFAULT_WINDOW = 8


def _expand_line_spec(spec):
    """'62-68' -> [62..68]; '74,87' -> [74, 87]; '49,62-64' -> [49, 62, 63, 64]."""
    lines = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            if a.isdigit() and b.isdigit():
                lines.extend(range(int(a), int(b) + 1))
        elif part.isdigit():
            lines.append(int(part))
    return lines


def _table_cell_containing(line, pos):
    """Substring of `line` between the pipe delimiters that surround index pos."""
    left = line.rfind("|", 0, pos)
    right = line.find("|", pos)
    start = left + 1 if left != -1 else 0
    end = right if right != -1 else len(line)
    return line[start:end]


def _extract_snippets(cell_text, citation_full_match):
    """All backtick-quoted spans in `cell_text` other than the citation itself."""
    remainder = cell_text.replace(citation_full_match, "", 1)
    return BACKTICK_RE.findall(remainder)


def _checkable_needles(snippet):
    """String literals, method-call names, and bare identifiers worth verifying."""
    needles = [(lit, "string literal") for lit in STRING_LITERAL_RE.findall(snippet)]
    needles += [(call, "call") for call in METHOD_CALL_RE.findall(snippet)]
    stripped = snippet.strip()
    if BARE_IDENT_RE.match(stripped):
        needles.append((stripped, "identifier"))
    return needles


def _find_line_numbers(file_lines, needle):
    return [i + 1 for i, ln in enumerate(file_lines) if needle in ln]


def _check_one_citation(root, report_name, path, line_spec, cell_text, citation_text, window, errors, warnings):
    target = path if os.path.isabs(path) else os.path.join(root, path)
    if not os.path.exists(target):
        errors.append(f"{report_name}: cites `{path}` which does not exist under {root}")
        return

    file_lines = open(target, encoding="utf-8", errors="replace").read().splitlines()
    cited_lines = _expand_line_spec(line_spec)
    if not cited_lines:
        errors.append(f"{report_name}: citation `{citation_text}` has an unparseable line spec")
        return

    max_line = max(cited_lines)
    if max_line > len(file_lines):
        errors.append(
            f"{report_name}: citation `{citation_text}` points past end of file "
            f"({path} has {len(file_lines)} lines)"
        )

    lo, hi = min(cited_lines) - window, max_line + window

    for snippet in _extract_snippets(cell_text, citation_text):
        for needle, kind in _checkable_needles(snippet):
            hits = _find_line_numbers(file_lines, needle)
            if not hits:
                errors.append(
                    f"{report_name}: {kind} {needle!r} from citation `{citation_text}` "
                    f"does not appear anywhere in {path} - likely fabricated"
                )
            elif not any(lo <= h <= hi for h in hits):
                warnings.append(
                    f"{report_name}: {kind} {needle!r} from citation `{citation_text}` "
                    f"found in {path} at line(s) {hits}, not within {window} lines of "
                    f"cited {line_spec} - citation line number may be stale"
                )


def verify(report_path, root, window):
    text = open(report_path, encoding="utf-8", errors="replace").read()
    report_name = os.path.relpath(report_path, root)
    errors, warnings = [], []
    checked = 0
    for raw_line in text.splitlines():
        for m in CITATION_RE.finditer(raw_line):
            checked += 1
            path, line_spec = m.group(1), m.group(2)
            cell = _table_cell_containing(raw_line, m.start())
            _check_one_citation(root, report_name, path, line_spec, cell, m.group(0), window, errors, warnings)
    return checked, errors, warnings


def _resolve_report(root, arg):
    if not arg:
        return None
    direct = arg if os.path.isabs(arg) else os.path.join(root, arg)
    if os.path.isfile(direct):
        return direct
    candidate = os.path.join(root, ".specs", "features", arg, "validation.md")
    if os.path.isfile(candidate):
        return candidate
    return None


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="verify_citations.py",
        description="Re-derive validation.md's file:line citations against the live files - flags fabricated or stale evidence.",
    )
    p.add_argument("target", help="Feature name, or path to a validation.md file")
    p.add_argument("--root", default=".", help="Project root containing .specs/ and the cited source files (default: current dir)")
    p.add_argument(
        "--window",
        type=int,
        default=DEFAULT_WINDOW,
        help=f"Lines of drift tolerated around a cited line before flagging it stale (default: {DEFAULT_WINDOW})",
    )
    args = p.parse_args(argv)
    root = os.path.abspath(args.root)

    report_path = _resolve_report(root, args.target)
    if not report_path:
        print(f"verify_citations: no validation.md found for {args.target!r} under {root}", file=sys.stderr)
        return 2

    checked, errors, warnings = verify(report_path, root, args.window)

    for w in warnings:
        print(f"  WARN  {w}")
    for e in errors:
        print(f"  ERROR {e}")

    report_name = os.path.relpath(report_path, root)
    print(f"\nverify_citations: {checked} citation(s) checked, {len(errors)} error(s), {len(warnings)} warning(s) in {report_name}")
    if errors:
        print("Fabricated or missing evidence found - fix the citations before treating this report as trustworthy.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
