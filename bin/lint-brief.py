#!/usr/bin/env python3
"""Validate Orca handoff briefs against the 5-section operational contract."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

DEFAULT_MAX_CHARS = 5500

REQUIRED_SECTIONS = [
    ("사용자 원문", [r"^##\s+사용자\s*원문\b"]),
    ("진짜 목표 및 비목표", [r"^##\s+진짜\s*목표(?:\s*및\s*비목표)?\b"]),
    ("바꾸면 안 되는 결정", [r"^##\s+바꾸면\s*안\s*되는\s*결정\b"]),
    ("이렇게 통과하면 실패", [r"^##\s+이렇게\s*통과하면\s*실패\b"]),
    ("완료 증거", [r"^##\s+완료\s*증거\b"]),
]

PLACEHOLDER_PATTERNS = [
    re.compile(r"^(?:todo|tbd|n/a|none|없음|미정|작성\s*필요|\.{3,}|-+)$", re.IGNORECASE),
    re.compile(r"^\[.*\]$"),
]

TEMPLATE = """# 작업 지시서: <작업 제목>

## 사용자 원문
> <소유자 요청 원문을 가공·축약 없이 그대로 붙여 넣는다.>

## 진짜 목표 및 비목표
- **진짜 목표**: <이번 작업으로 달성해야 할 핵심 결과>
- **비목표**: <이번 작업에서 건드리지 않을 범위>

## 바꾸면 안 되는 결정
- <확정 명세, 원본 보존 구역, 기존 합의 사항 등>

## 이렇게 통과하면 실패
- <치명적 결함 조건 1: 예) 요구사항 누락, 비목표 초과 구현, 검증 없는 보고>

## 완료 증거
- <직접 확인할 테스트·린트 로그, 스크린샷 경로, 커밋 SHA 또는 라이브 URL>
"""

TEMPLATE_SLIM = """# 작업 지시서: <단계 ID 및 작업명>

## 사용자 원문
> <소유자 요청 원문을 가공·축약 없이 그대로 기재한다.>

## 진짜 목표 및 비목표
- **진짜 목표**: `<packet_dir>` 패킷의 이번 단계 산출물(`<출력 파일명>`)을 완결한다.
- **비목표**: 보호구역 원본 덮어쓰기, 외부 배포, 지정 출력 외 파일 수정은 실행하지 않는다.

## 바꾸면 안 되는 결정
- **공통 규약 상속**: `SHARED_FACTS.md` 승인 경계와 서식 헌법(§8)을 준수한다.
- **입력 참조 파일**: `<필수 열람 파일 경로 목록>`
- **이번 단계 고유 결정**: `<이번 단계에만 적용되는 핵심 조건 1-3줄>`

## 이렇게 통과하면 실패
- 근거 없는 단정, 비목표 초과 변경, 테스트 또는 마크다운 서식 검증(`lint-md-format.py`) 실패가 1건이라도 남은 경우

## 완료 증거
- `<출력 파일 경로>` 생성 및 검증 스크립트(`lint-md-format.py` 또는 테스트 스위트) PASS 출력
"""


def strip_frontmatter(text: str) -> str:
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5 :]
    return text


def strip_html_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)


def extract_sections(text: str) -> list[tuple[str, int, str]]:
    lines = strip_frontmatter(text).splitlines()
    headings: list[tuple[str, int]] = []
    in_fence = False
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and re.match(r"^##\s+\S", line):
            headings.append((line.strip(), idx))

    sections: list[tuple[str, int, str]] = []
    for pos, (heading, start_idx) in enumerate(headings):
        end_idx = headings[pos + 1][1] if pos + 1 < len(headings) else len(lines)
        body = "\n".join(lines[start_idx + 1 : end_idx]).strip()
        sections.append((heading, start_idx + 1, body))
    return sections


def has_substantive_content(body: str) -> bool:
    cleaned = strip_html_comments(body).strip()
    if not cleaned:
        return False
    meaningful_lines = []
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = re.sub(r"^(?:[-*+]\s+|\d+\.\s+|>\s*)", "", line).strip()
        if not line:
            continue
        if any(p.match(line) for p in PLACEHOLDER_PATTERNS):
            continue
        if re.fullmatch(r"<[^>]+>", line):
            continue
        meaningful_lines.append(line)
    return len("".join(meaningful_lines)) >= 6


def resolve_brief_path(raw_path: str, bus_dir: Path | None = None) -> Path:
    candidate = Path(raw_path).expanduser()
    if candidate.is_absolute() or candidate.exists():
        return candidate
    if bus_dir is not None:
        bus_candidate = bus_dir.expanduser() / raw_path
        if bus_candidate.exists():
            return bus_candidate
    return candidate


def validate_brief(path: Path, max_chars: int = DEFAULT_MAX_CHARS) -> dict:
    errors: list[str] = []
    warnings: list[str] = []

    if not path.exists():
        return {
            "ok": False,
            "path": str(path),
            "char_count": 0,
            "errors": [f"파일이 존재하지 않습니다: {path}"],
            "warnings": [],
        }

    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return {
            "ok": False,
            "path": str(path),
            "char_count": 0,
            "errors": ["파일이 비어 있습니다."],
            "warnings": [],
        }

    if len(text) > max_chars:
        warnings.append(
            f"지시서가 과도하게 깁니다({len(text)}자 > 권장 {max_chars}자). "
            "고정 헌법·서식 규칙은 SHARED_FACTS.md 참조로 축약하세요(--template-slim 참고)."
        )

    sections = extract_sections(text)
    matched_positions: list[tuple[str, int]] = []

    for label, patterns in REQUIRED_SECTIONS:
        match_idx = None
        match_body = ""
        for idx, (heading, _line_no, body) in enumerate(sections):
            if any(re.match(pat, heading) for pat in patterns):
                match_idx = idx
                match_body = body
                break

        if match_idx is None:
            errors.append(f"필수 섹션 누락: '## {label}'")
            continue

        matched_positions.append((label, match_idx))
        if not has_substantive_content(match_body):
            errors.append(f"섹션 내용이 비어 있거나 자리표시자만 있습니다: '## {label}'")

    indices = [idx for _label, idx in matched_positions]
    if indices != sorted(indices):
        found_order = " -> ".join(label for label, _idx in sorted(matched_positions, key=lambda x: x[1]))
        errors.append(
            f"필수 섹션 순서가 규격과 다릅니다(현재: {found_order}). '사용자 원문'부터 순서대로 배치하세요."
        )

    if matched_positions and matched_positions[0][0] == "사용자 원문" and matched_positions[0][1] != 0:
        warnings.append("'## 사용자 원문'을 첫 번째 H2 섹션으로 배치하는 것을 권장합니다.")

    for heading, _line_no, body in sections:
        if re.match(r"^##\s+진짜\s*목표(?:\s*및\s*비목표)?\b", heading):
            if "비목표" not in heading and "비목표" not in body:
                warnings.append(
                    "'## 진짜 목표 및 비목표' 섹션에 비목표(하지 않을 범위)를 함께 명시하면 범위 초과를 막을 수 있습니다."
                )
            break

    tilde_sections: list[str] = []
    for heading, _line_no, body in sections:
        if re.match(r"^##\s+사용자\s*원문\b", heading):
            continue
        in_fence = False
        for line in body.splitlines():
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            scrubbed = re.sub(r"`[^`]+`", "", line)
            scrubbed = re.sub(r"https?://\S+", "", scrubbed)
            scrubbed = re.sub(r"(?<![A-Za-z0-9가-힣])~/", "", scrubbed)
            if "~" in scrubbed:
                tilde_sections.append(heading)
                break
    if tilde_sections:
        errors.append(
            f"지시서 본문에 ASCII 물결표(~)가 감지되었습니다(SHARED_FACTS.md §8 위반, 범위 표기는 하이픈 '-' 사용): {tilde_sections}"
        )

    goal_body = ""
    evidence_body = ""
    for heading, _line_no, body in sections:
        if re.match(r"^##\s+진짜\s*목표(?:\s*및\s*비목표)?\b", heading):
            goal_body = body
        elif re.match(r"^##\s+완료\s*증거\b", heading):
            evidence_body = body
    if re.search(r"\.md\b", goal_body) and "lint-md-format" not in evidence_body:
        warnings.append(
            "'## 진짜 목표 및 비목표'에 마크다운(.md) 산출물이 포함되어 있으나 '## 완료 증거'에 lint-md-format.py 검증이 명시되지 않았습니다."
        )

    return {
        "ok": len(errors) == 0,
        "path": str(path),
        "char_count": len(text),
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    default_bus = os.environ.get("ORCA_BUS_DIR", ".")

    parser = argparse.ArgumentParser(description="Orca handoff 지시서 5항목 규격 검사기")
    parser.add_argument("brief", nargs="?", help="검사할 지시서 마크다운 파일 경로")
    parser.add_argument(
        "--bus-dir",
        default=default_bus,
        help="상대 경로 지시서를 탐색할 작업 버스 디렉터리 (환경변수 ORCA_BUS_DIR, 기본 '.')",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=DEFAULT_MAX_CHARS,
        help=f"권장 최대 글자 수 경고 기준 (기본 {DEFAULT_MAX_CHARS})",
    )
    parser.add_argument("--template", action="store_true", help="표준 5항목 지시서 템플릿 출력")
    parser.add_argument("--template-slim", action="store_true", help="공통 규약 상속형 슬림 델타 지시서 템플릿 출력")
    parser.add_argument("--json", action="store_true", help="JSON 형식으로 결과 출력")
    args = parser.parse_args()

    if args.template:
        print(TEMPLATE.rstrip())
        return 0

    if args.template_slim:
        print(TEMPLATE_SLIM.rstrip())
        return 0

    if not args.brief:
        parser.error("검사할 파일 경로 또는 --template / --template-slim 옵션을 지정하세요.")

    target_path = resolve_brief_path(args.brief, Path(args.bus_dir))
    result = validate_brief(target_path, max_chars=args.max_chars)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        status = "PASS" if result["ok"] else "FAIL"
        print(f"[{status}] {result['path']} ({result['char_count']} chars)")
        for err in result["errors"]:
            print(f"  ERROR: {err}")
        for warn in result["warnings"]:
            print(f"  WARN: {warn}")

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
