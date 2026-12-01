#!/usr/bin/env python3
"""Weekly Multi-Bot Retro Precheck & Governance Auditor.

Checks:
1. Recent N-day lessons in <ORCA_BOTS_DIR>/*/memory/lessons.md
2. Pending Stage 3 promotion candidates (candidate_soul / candidate_procedure / candidate_skill)
3. Formatting constitution sync in each bot's MEMORY.md
4. Conflicting legacy lessons (e.g., recommending ASCII tilde normalization)
5. lint-md-format.py compliance on shared governance markdown docs

Environment variables (overridable via CLI flags):
  ORCA_BOTS_DIR  Bot home root directory (default: ~/.orca/bots)
  ORCA_BUS_DIR   Shared governance / packet bus root directory (default: .)

In --precheck mode:
  exit 0 if there is anything requiring a weekly retro run (new lessons, candidates, or sync/lint issues)
  exit 1 if everything is clean and 0 new lessons in the window (safe to skip)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

DEFAULT_SYNC_KEYWORDS = ("lint-md-format", "물결표", "서식 헌법", "§8")
DEFAULT_GOVERNANCE_RELPATHS = (
    "SHARED_FACTS.md",
    "RETRO_PROTOCOL.md",
    "PROTOCOL.md",
    "docs/SHARED_FACTS.md",
    "docs/SHARED_FACTS.template.md",
    "docs/RETRO_PROTOCOL.md",
    "retro/PROTOCOL.md",
)

LESSON_HEADING_RE = re.compile(r"^###\s+\[(\d{4}-\d{2}-\d{2})\]\s+(.+)$")
CANDIDATE_STATUS_RE = re.compile(
    r"승격\s*상태[^:\n]*:\s*`?(candidate_soul|candidate_procedure|candidate_skill)`?",
    re.IGNORECASE,
)
CONFLICT_PATTERNS = [
    re.compile(r"단일\s*`?~`?로\s*정규화"),
    re.compile(r"ASCII\s*물결표.*권장"),
]


def discover_bots(bots_dir: Path) -> list[Path]:
    if not bots_dir.exists():
        return []
    return sorted(p for p in bots_dir.iterdir() if p.is_dir() and (p / "SOUL.md").exists())


def discover_governance_docs(bus_dir: Path, docs_dir: Path | None) -> list[Path]:
    if docs_dir is not None:
        if not docs_dir.exists():
            return []
        return sorted(
            p
            for p in docs_dir.rglob("*.md")
            if p.is_file() and not any(part.startswith(".") for part in p.relative_to(docs_dir).parts)
        )

    found: list[Path] = []
    seen: set[Path] = set()
    for rel in DEFAULT_GOVERNANCE_RELPATHS:
        candidate = (bus_dir / rel).resolve()
        if candidate.is_file() and candidate not in seen:
            seen.add(candidate)
            found.append(candidate)
    return found


def scan_lessons(bot_dir: Path, cutoff: date) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    lessons_file = bot_dir / "memory" / "lessons.md"
    recent: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    if not lessons_file.exists():
        return recent, candidates, conflicts

    text = lessons_file.read_text(encoding="utf-8", errors="replace")
    current_heading = ""
    in_comment = False

    for line_no, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if "<!--" in line:
            if "-->" not in line:
                in_comment = True
            continue
        if in_comment:
            if "-->" in line:
                in_comment = False
            continue

        m = LESSON_HEADING_RE.match(line)
        if m:
            current_heading = m.group(2).strip()
            try:
                d = date.fromisoformat(m.group(1))
                if d >= cutoff:
                    recent.append({"date": m.group(1), "title": current_heading, "line": line_no})
            except ValueError:
                pass

        cm = CANDIDATE_STATUS_RE.search(line)
        if cm:
            candidates.append(
                {
                    "title": current_heading or "(제목 미상)",
                    "status": cm.group(1).lower(),
                    "line": line_no,
                }
            )

        for pat in CONFLICT_PATTERNS:
            if pat.search(line):
                conflicts.append({"line": line_no, "snippet": line[:120]})

    return recent, candidates, conflicts


def check_memory_sync(bot_dir: Path, keywords: tuple[str, ...]) -> bool:
    mem_file = bot_dir / "MEMORY.md"
    if not mem_file.exists():
        return False
    text = mem_file.read_text(encoding="utf-8", errors="replace")
    return any(kw in text for kw in keywords)


def lint_shared_docs(docs: list[Path], linter_path: Path) -> list[dict[str, Any]]:
    failures: list[dict[str, Any]] = []
    if not docs:
        return failures
    if not linter_path.exists():
        return [{"path": str(linter_path), "error": "lint-md-format.py missing"}]

    for doc in docs:
        if not doc.exists():
            continue
        proc = subprocess.run(
            [sys.executable, str(linter_path), str(doc)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            failures.append(
                {
                    "path": str(doc),
                    "output": (proc.stdout + proc.stderr).strip()[:400],
                }
            )
    return failures


def run_audit(
    bots_dir: Path,
    bus_dir: Path,
    docs_dir: Path | None = None,
    days: int = 7,
    sync_keywords: tuple[str, ...] = DEFAULT_SYNC_KEYWORDS,
    linter_path: Path | None = None,
) -> dict[str, Any]:
    cutoff = date.today() - timedelta(days=days)
    resolved_bots_dir = bots_dir.expanduser().resolve()
    resolved_bus_dir = bus_dir.expanduser().resolve()
    resolved_docs_dir = docs_dir.expanduser().resolve() if docs_dir is not None else None
    resolved_linter = (
        linter_path.expanduser().resolve()
        if linter_path is not None
        else Path(__file__).resolve().parent / "lint-md-format.py"
    )

    bots = discover_bots(resolved_bots_dir)
    recent_by_bot: dict[str, list[dict[str, Any]]] = {}
    candidates_by_bot: dict[str, list[dict[str, Any]]] = {}
    missing_sync: list[str] = []
    legacy_conflicts: dict[str, list[dict[str, Any]]] = {}

    for bot in bots:
        name = bot.name
        recent, candidates, conflicts = scan_lessons(bot, cutoff)
        if recent:
            recent_by_bot[name] = recent
        if candidates:
            candidates_by_bot[name] = candidates
        if conflicts:
            legacy_conflicts[name] = conflicts
        if sync_keywords and not check_memory_sync(bot, sync_keywords):
            missing_sync.append(name)

    shared_docs = discover_governance_docs(resolved_bus_dir, resolved_docs_dir)
    doc_lint_failures = lint_shared_docs(shared_docs, resolved_linter)
    total_recent = sum(len(v) for v in recent_by_bot.values())
    total_candidates = sum(len(v) for v in candidates_by_bot.values())
    needs_retro = bool(
        total_recent > 0
        or total_candidates > 0
        or missing_sync
        or legacy_conflicts
        or doc_lint_failures
    )

    return {
        "date": date.today().isoformat(),
        "window_days": days,
        "cutoff": cutoff.isoformat(),
        "bots_dir": str(resolved_bots_dir),
        "bus_dir": str(resolved_bus_dir),
        "docs_checked": [str(d) for d in shared_docs],
        "bot_count": len(bots),
        "total_recent_lessons": total_recent,
        "recent_by_bot": recent_by_bot,
        "total_promotion_candidates": total_candidates,
        "candidates_by_bot": candidates_by_bot,
        "missing_policy_sync": missing_sync,
        "legacy_conflicts": legacy_conflicts,
        "shared_doc_lint_failures": doc_lint_failures,
        "needs_retro": needs_retro,
    }


def main() -> int:
    default_bots_dir = os.environ.get("ORCA_BOTS_DIR", "~/.orca/bots")
    default_bus_dir = os.environ.get("ORCA_BUS_DIR", ".")

    parser = argparse.ArgumentParser(description="Orca Multi-Bot 주간 회고 사전점검 및 규약 동기화 감사기")
    parser.add_argument(
        "--bots-dir",
        default=default_bots_dir,
        help="봇 홈 디렉터리 루트 (환경변수 ORCA_BOTS_DIR, 기본 ~/.orca/bots)",
    )
    parser.add_argument(
        "--bus-dir",
        default=default_bus_dir,
        help="공용 규약·패킷 버스 루트 디렉터리 (환경변수 ORCA_BUS_DIR, 기본 '.')",
    )
    parser.add_argument(
        "--docs-dir",
        default=None,
        help="마크다운 서식 검사를 수행할 공용 규약 문서 폴더 (미지정 시 bus-dir 표준 경로 자동 탐색)",
    )
    parser.add_argument("--days", type=int, default=7, help="최근 교훈 집계 일수 (기본 7일)")
    parser.add_argument(
        "--sync-keyword",
        action="append",
        dest="sync_keywords",
        help="MEMORY.md 동기화 확인 키워드 (여러 번 지정 가능, 미지정 시 기본 서식 헌법 키워드 사용)",
    )
    parser.add_argument(
        "--precheck",
        action="store_true",
        help="오토메이션 precheck 모드 (실행 필요 시 exit 0, 스킵 가능 시 exit 1)",
    )
    parser.add_argument("--json", action="store_true", help="JSON 형식으로 출력")
    args = parser.parse_args()

    keywords = tuple(args.sync_keywords) if args.sync_keywords else DEFAULT_SYNC_KEYWORDS
    docs_dir = Path(args.docs_dir) if args.docs_dir else None

    report = run_audit(
        bots_dir=Path(args.bots_dir),
        bus_dir=Path(args.bus_dir),
        docs_dir=docs_dir,
        days=args.days,
        sync_keywords=keywords,
    )

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"[RETRO-PRECHECK] {report['date']} "
            f"(window: {report['cutoff']}..{report['date']}, bots: {report['bot_count']})"
        )
        print(f"  - 봇 루트: {report['bots_dir']}")
        print(f"  - 최근 {report['window_days']}일 신규 교훈: {report['total_recent_lessons']}건 ({len(report['recent_by_bot'])}개 봇)")
        for bot_name, items in report["recent_by_bot"].items():
            print(f"      * {bot_name}: {len(items)}건")
        print(f"  - 3단계 승격 후보: {report['total_promotion_candidates']}건 ({len(report['candidates_by_bot'])}개 봇)")
        for bot_name, items in report["candidates_by_bot"].items():
            statuses = ", ".join(item["status"] for item in items)
            print(f"      * {bot_name}: {len(items)}건 ({statuses})")
        print(f"  - MEMORY.md 규약 미반영 봇: {len(report['missing_policy_sync'])}개 {report['missing_policy_sync']}")
        print(f"  - 구 교훈 충돌 감지: {len(report['legacy_conflicts'])}개 봇 {list(report['legacy_conflicts'].keys())}")
        print(f"  - 공용 규약 린트 실패: {len(report['shared_doc_lint_failures'])}건 (검사 문서 {len(report['docs_checked'])}개)")
        for fail in report["shared_doc_lint_failures"]:
            print(f"      * {fail['path']}")
        print(f"  - 주간 회고 실행 필요: {'YES' if report['needs_retro'] else 'NO (SKIP)'}")

    if args.precheck:
        return 0 if report["needs_retro"] else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
