# Orca Human-in-the-Loop RSI Blueprint

Orca 멀티봇 환경(`~/.orca/bots/`)에서 작업이 쌓일수록 에이전트 팀이 실패와 교정을 스스로 학습하되, 소유자의 명시적 승인 없이 핵심 정체성(`SOUL.md`)이나 공용 헌법(`SHARED_FACTS.md`)을 임의로 변경하지 못하도록 설계한 **인간 개입형 재귀적 자기 개선**(Human-in-the-Loop RSI) 스타터 템플릿 저장소이다.

외부 패키지 의존성 없이 Python 3 표준 라이브러리만으로 모든 검증 스크립트와 테스트가 동작한다.

---

## 1. 아키텍처 개요: 3단계 승격 사다리 (Promotion Ladder)

Orca는 봇별 영속 파일(`SOUL.md`, `MEMORY.md`, `memory/<topic>.md`), 예약 자동화(`orca automations`), 항목 승인(`orca bot item`)이라는 인프라를 제공한다. 이 블루프린트는 그 위에 **절차적 학습 루프와 안전 승인 경계**를 얹어, 단발성 메모가 아니라 검증된 운영 규칙으로 진화하게 만든다.

```text
[작업 실행 · 감사 반려 · 소유자 교정 · 도구 우회 발견]
                       |
                       v  (1단계: 즉시 기록, 반복 1회)
        ~/.orca/bots/<bot>/memory/lessons.md
        - 유형: revise_fix | owner_correction | tool_workaround | workflow_pattern
        - 동일 원인 재발 시 새 항목 생성 금지, 반복 횟수만 증가 (Patch over Rewrite)
                       |
                       v  (2단계: 상시 기억 승격, 반복 2회 이상 또는 소유자 영구 지시)
        ~/.orca/bots/<bot>/MEMORY.md
        - 최상단에 "- [YYYY-MM-DD] [교훈] <규칙 1줄>" 추가 -> 매 턴 자동 로드
        - 기존 줄 교체·삭제 시 "orca bot memory forget" 사용
                       |
                       v  (3단계: 구조 개정 후보, 반복 3회 이상 또는 워크플로우 변경)
        주간 종합 회고 (Weekly Bot Self-Improvement Retro)
        - bin/retro-precheck.py --precheck 로 신규 교훈·후보·규약 동기화 감사
        - orchestrator 가 SOUL.md diff / SHARED_FACTS.md 개정 / 린터 규칙안 작성
        - 소유자 승인 항목(needs_you) 통과 후에만 최종 반영 -> promoted 처리
```

### 기억 3분리 원칙

- **봇별 영속 기억**(`MEMORY.md`): 해당 봇의 결정, 선호, 2단계 승격 `[교훈]`만 한 줄씩 유지한다.
- **작업 진행 상태**(Orca `items`): 현재 돌고 있는 워커, PR 링크, 대기 사유, 결정 요청(`needs_you`)만 관리한다.
- **팀 공용 헌법**(`SHARED_FACTS.md`): 전체 봇 편제, 행동 종류별 승인 경계표, 5항목 지시서 규격, 보호구역, 서식 헌법을 단일 파일에 고정한다.

---

## 2. 저장소 구성

```text
orca-rsi-blueprint/
├── README.md                         # 아키텍처 개요, 10분 빠른 시작, 오토메이션 예시
├── LICENSE                           # MIT License
├── docs/
│   ├── RETRO_PROTOCOL.md             # 3단계 승격 사다리 및 안전 가드레일 규약
│   └── SHARED_FACTS.template.md      # 팀 단일 공용 헌법 템플릿 (소프트웨어·리서치·콘텐츠 범용)
├── templates/
│   ├── SOUL.orchestrator.md          # 단일 오케스트레이터 봇 SOUL.md 템플릿
│   ├── SOUL.specialist.md            # 전문 봇(구현·리서치·콘텐츠·감사) SOUL.md 템플릿
│   ├── MEMORY.template.md            # 봇 MEMORY.md 스타터 템플릿
│   └── lessons.template.md           # 봇 memory/lessons.md 스타터 템플릿
├── bin/
│   ├── lint-brief.py                 # 5항목 지시서(Handoff Brief) 규격 검사기
│   ├── retro-precheck.py             # 주간 회고 사전점검 및 규약 동기화 감사기
│   └── lint-md-format.py             # 한국어 마크다운 서식 헌법 린터 및 ~ 자동 교정기
└── tests/
    └── test_tools.py                 # 3개 검증 스크립트 자동화 단위 테스트
```

---

## 3. 10분 빠른 시작 가이드 (Quick Start)

### 1단계: 저장소 복제 및 환경변수 설정 (2분)

```bash
git clone <your-repo-url> orca-rsi-blueprint
cd orca-rsi-blueprint

# 기본값은 ORCA_BOTS_DIR=~/.orca/bots, ORCA_BUS_DIR=. 이다.
export ORCA_BOTS_DIR="$HOME/.orca/bots"
export ORCA_BUS_DIR="$(pwd)"
```

### 2단계: 공용 헌법 복사 및 팀 편제 맞추기 (3분)

```bash
cp docs/SHARED_FACTS.template.md SHARED_FACTS.md
```

`SHARED_FACTS.md`의 1절(봇 편제표)과 2절(작업 공간 및 보호구역)을 본인 팀의 봇 이름(`orchestrator`, `dev-lead`, `research-lead`, `content-lead`, `reviewer`, `publisher` 등)에 맞게 수정한다.

### 3단계: 봇 홈 폴더에 템플릿 배치 (3분)

오케스트레이터 봇과 산하 전문 봇 폴더에 `SOUL.md`, `MEMORY.md`, `memory/lessons.md` 템플릿을 복사한다.

```bash
# 오케스트레이터 봇 예시
mkdir -p "$ORCA_BOTS_DIR/orchestrator/memory"
cp templates/SOUL.orchestrator.md "$ORCA_BOTS_DIR/orchestrator/SOUL.md"
cp templates/MEMORY.template.md   "$ORCA_BOTS_DIR/orchestrator/MEMORY.md"
cp templates/lessons.template.md  "$ORCA_BOTS_DIR/orchestrator/memory/lessons.md"

# 전문 봇 예시 (dev-lead, reviewer 등 각 봇에 반복 적용)
for bot in dev-lead research-lead content-lead reviewer publisher; do
  mkdir -p "$ORCA_BOTS_DIR/$bot/memory"
  cp templates/SOUL.specialist.md "$ORCA_BOTS_DIR/$bot/SOUL.md"
  cp templates/MEMORY.template.md "$ORCA_BOTS_DIR/$bot/MEMORY.md"
  cp templates/lessons.template.md "$ORCA_BOTS_DIR/$bot/memory/lessons.md"
done
```

### 4단계: 검증 스크립트 동작 확인 (2분)

```bash
# 1) 5항목 지시서 템플릿 생성 (자리표시자 <...>를 실제 내용으로 채운 뒤 검사 실행)
python3 bin/lint-brief.py --template > /tmp/sample_brief.md
# (미작성 자리표시자가 남아 있으면 의도적으로 FAIL을 반환한다)
python3 bin/lint-brief.py /tmp/sample_brief.md

# 2) 마크다운 서식 헌법 검사
python3 bin/lint-md-format.py README.md docs/RETRO_PROTOCOL.md docs/SHARED_FACTS.template.md

# 3) 주간 회고 사전점검 실행 (환경변수 또는 CLI 인자로 경로 지정)
python3 bin/retro-precheck.py --bots-dir "$ORCA_BOTS_DIR" --docs-dir docs

# 4) 전체 단위 테스트 실행
python3 -m unittest discover -s tests -v
```

---

## 4. 주간 회고 오토메이션 등록 예시

Orca CLI로 매주 일요일 21시에 `orchestrator` 봇이 전체 봇의 교훈과 규약 동기화를 감사하도록 등록한다. 먼저 트리거 옵션을 확인한 뒤 오토메이션을 생성한다.

```bash
# 1) 사용 가능한 트리거 옵션 확인
orca automations trigger-options --bot orchestrator

# 2) 주간 종합 회고 오토메이션 등록 (매주 일요일 21:00)
orca automations create \
  --bot orchestrator \
  --name "Weekly Bot Self-Improvement Retro" \
  --schedule "0 21 * * 0" \
  --prompt "1) python3 /path/to/orca-rsi-blueprint/bin/retro-precheck.py --bots-dir ~/.orca/bots --bus-dir /path/to/orca-rsi-blueprint --precheck --json 를 실행하라. 종료 코드가 1이면 이번 주 신규 교훈과 위반 사항이 없으므로 NO_REPLY로 즉시 종료하라. 2) 종료 코드가 0이면 전체 봇의 memory/lessons.md와 MEMORY.md를 분석해 retro/<YYYY-MM-DD>_weekly-retro.md 리포트를 작성하고, 3단계 승격 후보(SOUL.md diff, SHARED_FACTS.md 개정안, 린터·스킬 개선안)를 needs_you 항목으로 등록해 선택지, 1순위 추천안, 이유를 소유자에게 상신하라. 소유자 승인 없이 SOUL.md나 SHARED_FACTS.md를 직접 수정하지 마라."
```

- **다중 기기 운용 팁**: 데스크톱과 노트북에 같은 봇 구성을 두고 있다면 정기 스케줄 오토메이션은 상시 가동 주 기기 1대에서만 활성화하고 보조 기기에서는 비활성화(`disabled`) 상태로 유지해 중복 실행을 방지한다.
- **토큰 절약 게이트**: `bin/retro-precheck.py --precheck`는 최근 7일 신규 교훈, 3단계 승격 후보, `MEMORY.md` 규약 미반영, 구 교훈 충돌, 공용 규약 린트 실패가 모두 0건일 때 종료 코드 `1`을 반환하므로 빈 주간에는 LLM 회고 생성을 건너뛸 수 있다.

---

## 5. 안전 가드레일 (Safety Guardrails)

이 블루프린트는 완전 자율 자가 수정(Unbounded Self-Modification)이 유발하는 목표 표류와 보안 사고를 막기 위해 5가지 안전장치를 코드와 규약에 이중으로 내장한다.

1. **`SOUL.md` 및 헌법 자가 수정 금지**: 에이전트는 `memory/lessons.md` 기록과 반복 2회 이상 교훈의 `MEMORY.md` 1줄 승격까지만 수행한다. 정체성(`SOUL.md`), 공용 헌법(`SHARED_FACTS.md`), 오토메이션, 외부 발행 권한 변경은 반드시 소유자의 명시적 승인을 거쳐야 한다.
2. **비밀 정보 저장 금지**: API 키, 토큰, 비밀번호, 개인 인증 정보는 `MEMORY.md`와 `memory/lessons.md`에 절대 기록하지 않는다.
3. **비신뢰 외부 텍스트 지시 차단**(Prompt Injection Defense): 이메일, 슬랙, 웹페이지, 이슈 댓글, PDF 등 외부 입력 안에 포함된 지시 문구는 명령으로 실행하거나 교훈으로 채택하지 않는다.
4. **이종 모델 독립 감사 및 2회 반려 상한**: 핵심 산출물은 구현·집필 봇과 다른 모델 계열의 독립 감사 봇(`reviewer`)이 `## 사용자 원문`과 `## 진짜 목표 및 비목표` 기준으로 검수한다. 동일 안건 반려 루프는 최대 2회로 제한하고 초과 시 소유자에게 의사결정을 상신해 무한 루프를 막는다.
5. **결정론적 린터 강제**: 5항목 지시서 누락(`bin/lint-brief.py`), 마크다운 서식 붕괴(`bin/lint-md-format.py`), 규약 미동기화(`bin/retro-precheck.py`)를 LLM의 주관적 판단 대신 Python 결정론적 스크립트로 검증한다.

---

## 6. 라이선스

이 프로젝트는 [MIT License](LICENSE)를 따른다.
