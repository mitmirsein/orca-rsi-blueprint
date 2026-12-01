#!/usr/bin/env python3
"""Deterministic Korean Markdown formatting linter and safe auto-fixer for Orca Multi-Bot teams.

Enforces the Korean Formatting Constitution (SHARED_FACTS.md §8):
  1. No bare ASCII tilde (~) outside code blocks, inline code spans, URLs, and ~/ paths
     (prevents GFM singleTilde strikethrough misrendering in ranges like 1-5 or A-D).
  2. No Markdown italics (*text*) outside code spans (bold **text** only).
  3. No parentheses inside bold tags (**text (paren)** -> **text**(paren)).
  4. No CommonMark bold+quote flanking breaks (e.g. **"quote"**한글 -> "**quote**"한글).
  5. Warns on em-dash (—) usage.

Usage:
  python3 bin/lint-md-format.py <file.md> [file2.md ...]
  python3 bin/lint-md-format.py --fix <file.md> [file2.md ...]
  python3 bin/lint-md-format.py --json <file.md>
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
URL_RE = re.compile(r"https?://\S+")
HOME_PATH_RE = re.compile(r"(?<![A-Za-z0-9가-힣])~/")
BOLD_SPAN_RE = re.compile(r"\*\*([^*\n]+)\*\*")
ITALIC_RE = re.compile(r"(?<!\*)\*(?!\s)[^*\n]+(?<!\s)\*(?!\*)")
WORD_CHAR_RE = re.compile(r"[가-힣A-Za-z0-9]")
QUOTE_CHARS = set("\"'“”‘’")


def strip_frontmatter_with_offset(text: str) -> tuple[list[str], int]:
    """Return body lines and 1-based line offset after optional YAML frontmatter."""
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                return lines[idx + 1 :], idx + 2
    return lines, 1


def mask_protected_spans(line: str) -> tuple[str, list[str]]:
    """Replace inline code spans, URLs, and ~/ paths with placeholders to preserve them."""
    tokens: list[str] = []

    def _stash(match: re.Match[str]) -> str:
        tokens.append(match.group(0))
        return f"\x00TOK{len(tokens) - 1}\x00"

    masked = INLINE_CODE_RE.sub(_stash, line)
    masked = URL_RE.sub(_stash, masked)
    masked = HOME_PATH_RE.sub(_stash, masked)
    return masked, tokens


def restore_protected_spans(masked: str, tokens: list[str]) -> str:
    def _unstash(match: re.Match[str]) -> str:
        return tokens[int(match.group(1))]

    return re.sub(r"\x00TOK(\d+)\x00", _unstash, masked)


def fix_tildes_in_text(text: str) -> tuple[str, int]:
    """Replace bare single ASCII tildes (~) outside code fences, code spans, URLs, and ~/ paths with '-'."""
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    in_fence = False
    in_frontmatter = False
    fixed_count = 0

    for idx, raw_line in enumerate(lines):
        stripped = raw_line.strip()
        if idx == 0 and stripped == "---":
            in_frontmatter = True
            out.append(raw_line)
            continue
        if in_frontmatter:
            out.append(raw_line)
            if stripped == "---":
                in_frontmatter = False
            continue
        if stripped.startswith("```"):
            in_fence = not in_fence
            out.append(raw_line)
            continue
        if in_fence:
            out.append(raw_line)
            continue

        line_ending = ""
        body = raw_line
        if body.endswith("\r\n"):
            line_ending = "\r\n"
            body = body[:-2]
        elif body.endswith("\n"):
            line_ending = "\n"
            body = body[:-1]

        masked, tokens = mask_protected_spans(body)
        # Replace space-padded single tilde " ~ " -> "-", then bare single tilde "~" -> "-"
        # Do NOT silently touch double-tilde "~~" (intentional strikethrough requires manual review).
        new_masked, n1 = re.subn(r"(?<!~)\s+~\s+(?!~)", "-", masked)
        new_masked, n2 = re.subn(r"(?<!~)~(?!~)", "-", new_masked)
        fixed_count += n1 + n2
        restored = restore_protected_spans(new_masked, tokens)
        out.append(restored + line_ending)

    return "".join(out), fixed_count


def lint_markdown_text(text: str) -> dict[str, Any]:
    """Audit Markdown text against the 5 Korean Formatting Constitution rules."""
    body_lines, start_line = strip_frontmatter_with_offset(text)
    in_fence = False

    tilde_lines: list[int] = []
    double_tilde_lines: list[int] = []
    italic_lines: list[int] = []
    bold_paren_lines: list[int] = []
    bold_quote_break_lines: list[int] = []
    emdash_lines: list[int] = []

    for offset, line in enumerate(body_lines):
        lineno = start_line + offset
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        masked, _tokens = mask_protected_spans(line)

        if "~~" in masked:
            double_tilde_lines.append(lineno)
        if re.search(r"(?<!~)~(?!~)", masked):
            tilde_lines.append(lineno)

        for m in BOLD_SPAN_RE.finditer(masked):
            inner = m.group(1)
            if "(" in inner or ")" in inner:
                bold_paren_lines.append(lineno)
            # CommonMark flanking break: **"..."**한글 or 한글**"..."**
            after_char = masked[m.end()] if m.end() < len(masked) else ""
            before_char = masked[m.start() - 1] if m.start() > 0 else ""
            if (inner and inner[-1] in QUOTE_CHARS and WORD_CHAR_RE.match(after_char)) or (
                inner and inner[0] in QUOTE_CHARS and WORD_CHAR_RE.match(before_char)
            ):
                bold_quote_break_lines.append(lineno)

        bold_paren_lines = sorted(set(bold_paren_lines))
        bold_quote_break_lines = sorted(set(bold_quote_break_lines))

        no_bold = BOLD_SPAN_RE.sub("", masked)
        if ITALIC_RE.search(no_bold):
            italic_lines.append(lineno)

        if "—" in masked:
            emdash_lines.append(lineno)

    errors: list[str] = []
    warnings: list[str] = []

    if tilde_lines:
        errors.append(
            f"ASCII 물결표(~) 사용 감지(GFM 취소선 오파싱 유발, 하이픈 '-' 사용 필수): 줄 {tilde_lines[:10]}"
            + (f" 외 {len(tilde_lines) - 10}건" if len(tilde_lines) > 10 else "")
        )
    if double_tilde_lines:
        errors.append(f"이중 물결표(~~) 취소선 감지(검토 필요): 줄 {double_tilde_lines[:10]}")
    if italic_lines:
        errors.append(f"마크다운 이탤릭(*...*) 사용 금지(볼드만 허용): 줄 {italic_lines[:10]}")
    if bold_paren_lines:
        errors.append(f"볼드 태그 내부 괄호 금지(괄호는 볼드 바깥 배치): 줄 {bold_paren_lines[:10]}")
    if bold_quote_break_lines:
        errors.append(f"CommonMark 볼드+따옴표 경계 붕괴 감지(따옴표를 볼드 밖으로 이동): 줄 {bold_quote_break_lines[:10]}")
    if emdash_lines:
        warnings.append(f"엠대시(—) 사용 감지(지양 권장): 줄 {emdash_lines[:10]}")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "counts": {
            "tilde_lines": len(tilde_lines),
            "double_tilde_lines": len(double_tilde_lines),
            "italic_lines": len(italic_lines),
            "bold_paren_lines": len(bold_paren_lines),
            "bold_quote_break_lines": len(bold_quote_break_lines),
            "emdash_lines": len(emdash_lines),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Orca Multi-Bot 한국어 마크다운 서식 헌법 검사기 및 ~ 자동 교정기")
    parser.add_argument("files", nargs="+", help="검사 또는 교정할 마크다운 파일 경로")
    parser.add_argument("--fix", action="store_true", help="본문 내 단일 ASCII 물결표(~)를 하이픈(-)으로 자동 치환")
    parser.add_argument("--json", action="store_true", help="JSON 형식으로 출력")
    args = parser.parse_args()

    results: list[dict[str, Any]] = []
    all_ok = True

    for raw_path in args.files:
        path = Path(raw_path).expanduser().resolve()
        if not path.exists():
            res = {"path": str(path), "ok": False, "fixed_tildes": 0, "errors": [f"파일 없음: {path}"], "warnings": []}
            results.append(res)
            all_ok = False
            continue

        text = path.read_text(encoding="utf-8")
        fixed_tildes = 0
        if args.fix:
            new_text, fixed_tildes = fix_tildes_in_text(text)
            if fixed_tildes > 0:
                path.write_text(new_text, encoding="utf-8")
                text = new_text

        audit = lint_markdown_text(text)
        audit["path"] = str(path)
        audit["fixed_tildes"] = fixed_tildes
        results.append(audit)
        if not audit["ok"]:
            all_ok = False

    if args.json:
        print(json.dumps({"ok": all_ok, "results": results}, ensure_ascii=False, indent=2))
    else:
        for res in results:
            status = "PASS" if res["ok"] else "FAIL"
            fix_note = f" (fixed_tildes={res['fixed_tildes']})" if res.get("fixed_tildes") else ""
            print(f"[{status}] {res['path']}{fix_note}")
            for err in res["errors"]:
                print(f"  ERROR: {err}")
            for warn in res["warnings"]:
                print(f"  WARN: {warn}")

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
