#!/usr/bin/env python3
"""Automated unit tests for lint-brief.py, lint-md-format.py, and retro-precheck.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = REPO_ROOT / "bin"
LINT_BRIEF = BIN_DIR / "lint-brief.py"
LINT_MD = BIN_DIR / "lint-md-format.py"
RETRO_PRECHECK = BIN_DIR / "retro-precheck.py"


def run_cli(
    script: Path,
    args: list[str],
    env_override: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if env_override:
        env.update(env_override)
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(cwd) if cwd else None,
        check=False,
    )


class TestLintBrief(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def _valid_brief(self) -> str:
        return "\n".join(
            [
                "# 작업 지시서: API 응답 스키마 정리",
                "",
                "## 사용자 원문",
                "> API 에러 응답 형식을 표준화하고 문서화해 주세요. (1~3단계 참고)",
                "",
                "## 진짜 목표 및 비목표",
                "- **진짜 목표**: `docs/api-errors.md` 명세를 작성하고 테스트를 통과시킨다.",
                "- **비목표**: 프로덕션 배포 및 외부 공개 발행은 수행하지 않는다.",
                "",
                "## 바꾸면 안 되는 결정",
                "- 기존 v1 엔드포인트 호환성을 유지한다.",
                "",
                "## 이렇게 통과하면 실패",
                "- 비목표 범위를 수정하거나 검증 로그 없이 완료 보고한 경우.",
                "",
                "## 완료 증거",
                "- `python3 -m unittest` 및 `python3 bin/lint-md-format.py docs/api-errors.md` PASS 출력.",
                "",
            ]
        )

    def test_valid_brief_passes_without_warnings(self) -> None:
        brief = self.root / "valid.md"
        brief.write_text(self._valid_brief(), encoding="utf-8")
        proc = run_cli(LINT_BRIEF, [str(brief), "--json"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["errors"], [])
        self.assertEqual(data["warnings"], [])

    def test_missing_section_fails(self) -> None:
        brief = self.root / "missing.md"
        brief.write_text(
            "## 사용자 원문\n> 요청 원문입니다.\n\n## 진짜 목표 및 비목표\n- 목표가 있습니다.\n",
            encoding="utf-8",
        )
        proc = run_cli(LINT_BRIEF, [str(brief), "--json"])
        self.assertEqual(proc.returncode, 1)
        data = json.loads(proc.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("필수 섹션 누락" in err for err in data["errors"]))

    def test_wrong_section_order_fails(self) -> None:
        brief = self.root / "order.md"
        brief.write_text(
            "\n".join(
                [
                    "## 진짜 목표 및 비목표",
                    "- 목표와 비목표를 작성합니다.",
                    "## 사용자 원문",
                    "> 원래 요청 문장입니다.",
                    "## 바꾸면 안 되는 결정",
                    "- 기존 규격을 유지합니다.",
                    "## 이렇게 통과하면 실패",
                    "- 누락 시 실패 처리합니다.",
                    "## 완료 증거",
                    "- 테스트 실행 로그를 제출합니다.",
                ]
            ),
            encoding="utf-8",
        )
        proc = run_cli(LINT_BRIEF, [str(brief), "--json"])
        self.assertEqual(proc.returncode, 1)
        data = json.loads(proc.stdout)
        self.assertTrue(any("순서가 규격과 다릅니다" in err for err in data["errors"]))

    def test_placeholder_only_section_fails(self) -> None:
        brief = self.root / "placeholder.md"
        text = self._valid_brief().replace("- 기존 v1 엔드포인트 호환성을 유지한다.", "- TODO")
        brief.write_text(text, encoding="utf-8")
        proc = run_cli(LINT_BRIEF, [str(brief), "--json"])
        self.assertEqual(proc.returncode, 1)
        data = json.loads(proc.stdout)
        self.assertTrue(any("자리표시자" in err for err in data["errors"]))

    def test_bare_tilde_outside_user_original_fails(self) -> None:
        brief = self.root / "tilde.md"
        text = self._valid_brief().replace("기존 v1 엔드포인트", "1~3단계 엔드포인트")
        brief.write_text(text, encoding="utf-8")
        proc = run_cli(LINT_BRIEF, [str(brief), "--json"])
        self.assertEqual(proc.returncode, 1)
        data = json.loads(proc.stdout)
        self.assertTrue(any("ASCII 물결표" in err for err in data["errors"]))

    def test_bus_dir_env_resolves_relative_brief(self) -> None:
        packet = self.root / "packets" / "brief.md"
        packet.parent.mkdir(parents=True)
        packet.write_text(self._valid_brief(), encoding="utf-8")
        proc = run_cli(
            LINT_BRIEF,
            ["packets/brief.md", "--json"],
            env_override={"ORCA_BUS_DIR": str(self.root)},
            cwd=Path("/tmp"),
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])

    def test_templates_output_successfully(self) -> None:
        for flag in ("--template", "--template-slim"):
            proc = run_cli(LINT_BRIEF, [flag])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("## 사용자 원문", proc.stdout)
            self.assertIn("## 완료 증거", proc.stdout)


class TestLintMdFormat(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_clean_markdown_passes(self) -> None:
        md = self.root / "clean.md"
        md.write_text(
            "\n".join(
                [
                    "---",
                    "title: clean ~ allowed in frontmatter",
                    "---",
                    "# 제목",
                    "",
                    "범위는 1-5단계이며 경로는 `~/.orca/bots`와 https://example.com/~user 를 허용한다.",
                    "인라인 코드 `a ~ b`와 **단일 공용 사실 파일**(SSOT), \"**강조 문장**\"이라고 쓴다.",
                    "",
                    "```bash",
                    "echo 1~5",
                    "```",
                ]
            ),
            encoding="utf-8",
        )
        proc = run_cli(LINT_MD, [str(md), "--json"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["results"][0]["warnings"], [])

    def test_detects_all_violations_and_warns_emdash(self) -> None:
        md = self.root / "bad.md"
        md.write_text(
            "\n".join(
                [
                    "# 위반 테스트",
                    "범위 1~3단계와 ~~취소선~~이 있다.",
                    "여기에 *이탤릭* 강조가 있다.",
                    "**볼드 내부(괄호)** 규칙 위반이다.",
                    "**\"따옴표\"**한글 경계 붕괴다.",
                    "엠대시 — 경고 줄이다.",
                ]
            ),
            encoding="utf-8",
        )
        proc = run_cli(LINT_MD, [str(md), "--json"])
        self.assertEqual(proc.returncode, 1)
        res = json.loads(proc.stdout)["results"][0]
        self.assertFalse(res["ok"])
        self.assertEqual(res["counts"]["tilde_lines"], 1)
        self.assertEqual(res["counts"]["double_tilde_lines"], 1)
        self.assertEqual(res["counts"]["italic_lines"], 1)
        self.assertEqual(res["counts"]["bold_paren_lines"], 1)
        self.assertEqual(res["counts"]["bold_quote_break_lines"], 1)
        self.assertEqual(res["counts"]["emdash_lines"], 1)

    def test_fix_flag_replaces_only_bare_single_tilde(self) -> None:
        md = self.root / "fixme.md"
        md.write_text(
            "\n".join(
                [
                    "범위 1 ~ 5와 A~D를 수정하되 `~/.orca/bots`, `x~y`, https://example.com/~u, ~/docs 는 보존한다.",
                    "```txt",
                    "1~9",
                    "```",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        proc = run_cli(LINT_MD, ["--fix", str(md), "--json"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["results"][0]["fixed_tildes"], 2)
        updated = md.read_text(encoding="utf-8")
        self.assertIn("1-5와 A-D를", updated)
        self.assertIn("`~/.orca/bots`", updated)
        self.assertIn("`x~y`", updated)
        self.assertIn("https://example.com/~u", updated)
        self.assertIn("~/docs", updated)
        self.assertIn("1~9", updated)


class TestRetroPrecheck(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.bots_dir = self.root / "bots"
        self.bus_dir = self.root / "bus"
        self.docs_dir = self.bus_dir / "docs"
        self.bots_dir.mkdir(parents=True)
        self.docs_dir.mkdir(parents=True)

        # Clean governance doc by default
        (self.docs_dir / "SHARED_FACTS.md").write_text(
            "# 공용 헌법\n\n범위는 1-3단계로 표기한다.\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def _create_bot(
        self,
        name: str,
        memory_text: str,
        lessons_text: str,
    ) -> Path:
        bot = self.bots_dir / name
        (bot / "memory").mkdir(parents=True)
        (bot / "SOUL.md").write_text(f"# {name}\n", encoding="utf-8")
        (bot / "MEMORY.md").write_text(memory_text, encoding="utf-8")
        (bot / "memory" / "lessons.md").write_text(lessons_text, encoding="utf-8")
        return bot

    def test_clean_state_skips_in_precheck_mode(self) -> None:
        old_date = (date.today() - timedelta(days=30)).isoformat()
        self._create_bot(
            "orchestrator",
            "- [2026-01-01] [교훈] 저장 직후 `lint-md-format.py` 통과를 확인한다.\n",
            f"## 교훈 로그\n\n### [{old_date}] 오래된 교훈\n- **승격 상태**: `promoted`\n",
        )
        proc = run_cli(
            RETRO_PRECHECK,
            ["--precheck", "--json"],
            env_override={
                "ORCA_BOTS_DIR": str(self.bots_dir),
                "ORCA_BUS_DIR": str(self.bus_dir),
            },
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertFalse(data["needs_retro"])
        self.assertEqual(data["bot_count"], 1)
        self.assertEqual(data["total_recent_lessons"], 0)
        self.assertEqual(data["missing_policy_sync"], [])
        self.assertEqual(data["shared_doc_lint_failures"], [])

    def test_recent_lesson_and_candidate_trigger_retro(self) -> None:
        today = date.today().isoformat()
        self._create_bot(
            "dev-lead",
            "- [2026-01-01] [교훈] `lint-md-format.py` 준수\n",
            "\n".join(
                [
                    "## 교훈 로그",
                    f"### [{today}] 린트 누락 수정",
                    "- **유형**: `revise_fix`",
                    "- **반복 횟수**: 3",
                    "- **승격 상태**: `candidate_soul`",
                ]
            ),
        )
        proc = run_cli(
            RETRO_PRECHECK,
            [
                "--bots-dir",
                str(self.bots_dir),
                "--docs-dir",
                str(self.docs_dir),
                "--precheck",
                "--json",
            ],
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["needs_retro"])
        self.assertEqual(data["total_recent_lessons"], 1)
        self.assertEqual(data["total_promotion_candidates"], 1)
        self.assertEqual(data["candidates_by_bot"]["dev-lead"][0]["status"], "candidate_soul")

    def test_missing_sync_legacy_conflict_and_doc_lint_failure(self) -> None:
        old_date = (date.today() - timedelta(days=20)).isoformat()
        self._create_bot(
            "content-lead",
            "# Memory\n- [2026-01-01] 일반 메모\n",
            f"## 교훈 로그\n### [{old_date}] 구 규칙\n- **교훈**: 단일 `~`로 정규화한다.\n",
        )
        (self.docs_dir / "BROKEN.md").write_text("# 깨진 문서\n범위는 1~5단계이다.\n", encoding="utf-8")

        proc = run_cli(
            RETRO_PRECHECK,
            [
                "--bots-dir",
                str(self.bots_dir),
                "--docs-dir",
                str(self.docs_dir),
                "--precheck",
                "--json",
            ],
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["needs_retro"])
        self.assertEqual(data["missing_policy_sync"], ["content-lead"])
        self.assertIn("content-lead", data["legacy_conflicts"])
        self.assertEqual(len(data["shared_doc_lint_failures"]), 1)

    def test_html_comment_template_is_not_counted_as_candidate(self) -> None:
        self._create_bot(
            "reviewer",
            "- [2026-01-01] [교훈] `lint-md-format.py` 준수\n",
            (REPO_ROOT / "templates" / "lessons.template.md").read_text(encoding="utf-8"),
        )
        proc = run_cli(
            RETRO_PRECHECK,
            [
                "--bots-dir",
                str(self.bots_dir),
                "--docs-dir",
                str(self.docs_dir),
                "--precheck",
                "--json",
            ],
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["total_promotion_candidates"], 0)
        self.assertFalse(data["needs_retro"])


if __name__ == "__main__":
    unittest.main()
