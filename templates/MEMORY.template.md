# Memory

One line per fact, newest first. Longer notes go in `memory/<topic>.md`.
To remove or replace an existing line in Orca, run `orca bot memory forget --fact "<exact words>"` instead of manually deleting the line.

- [2026-01-01] [교훈] 마크다운 본문(코드 블록·인라인 코드·URL·`~/` 제외)에서 ASCII 물결표(`~`)와 이탤릭을 쓰지 않으며 범위 표기는 하이픈(`-`)으로 통일하고, 저장 직후 `bin/lint-md-format.py` 통과를 확인한다(`SHARED_FACTS.md` §8).
- [2026-01-01] 팀 공통 편제, 행동 종류별 승인 경계, 5항목 지시서 규격, 보호구역은 단일 공용 사실 파일(`SHARED_FACTS.md`)을 따른다.
- [2026-01-01] 실시간 회고와 3단계 승격 사다리(`memory/lessons.md` -> `MEMORY.md` -> 주간 회고 소유자 승인)는 `docs/RETRO_PROTOCOL.md`를 따른다.
- [2026-01-01] 현재 파일 시스템과 CLI 실행 출력이 항상 이 메모리 파일보다 우선한다.
