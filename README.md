# 투자에이전트 워크벤치 — 내 투자 공부를 위한 RAG 시스템

내 투자 공부를 위한 RAG(검색 증강 생성) 시스템을 만들어 가는 기록입니다. 리포트·공시와 제 메모·가설을 로컬 DB에 쌓아 두고, Claude Code 세션이 질문을 받으면 관련 자료와 지난 생각부터 찾아 읽은 뒤 논의를 이어 갑니다. 지금 검색은 키워드·종목 연결 수준이고, 의미 기반(벡터) 검색은 작은 시험을 마치고 다음 개편 때 붙입니다. 종목 선택과 매매 판단은 제가 하고, 앱에는 주문 기능이 없으며 증권사 연결은 조회 전용입니다.

- **해 주는 일:** 자료 원문과 제 발언·가설·결정, AI 정리를 작성자와 종류를 구분해 저장하고, 새 세션이 그 맥락과 제가 차트에 그은 작도를 읽게 합니다. 계획에는 가설 검증일·반증 조건·검증 전 비중을 적습니다.
- **제가 정한 것:** 무엇을 저장하고 누가 쓴 기록으로 남길지, AI와 사람의 권한 경계(조회 전용, 매매 판단은 사람), 모듈 경계와 계약, 각 단계의 승인과 검수입니다.
- **만든 방식:** Claude Code가 설계·작업 지시·검수·통합을, Codex가 승인된 모듈 구현을 맡았습니다. 커밋 이력에서 구현 커밋과 병합·통합 커밋이 나뉘어 있습니다.
- **지금 상태:** 2026-11-21 실제 종목 하나로 전체 흐름을 검수했고, 발견 13건의 원인이 대부분 DB 구조에 있어 **데이터 모델부터 다시 설계하기로** 했습니다. 이 공개본은 그 직전(11-18) 스냅숏입니다.
- **12월 추가 — ACE(Agentic Context Engineering) 방식의 자기 개선 루프 (~~재귀적 하네스 개선~~):** 개편의 첫 모듈로 텔레그램 수집기와 LLM 사서를 만들었습니다([`telegram/`](telegram/)). 작은 모델(Haiku)이 하루 3번 글을 고르고, 제 반응(❤)이 보상 신호로 쌓이면, 큰 모델(Opus)이 매주 그 신호를 읽고 **작은 모델이 따르는 판단 기준(정책 프롬프트)을 다시 씁니다.** 사람이 규칙을 손으로 고치지 않아도 피드백으로 컨텍스트(판단 기준)가 스스로 개선되는 구조로, 처음엔 ~~재귀적 하네스 개선~~이라 불렀는데 2025년 발표된 **ACE**([Zhang et al., arXiv:2510.04618](https://arxiv.org/abs/2510.04618), ICLR 2026)와 같은 생각이라 그 이름을 씁니다. [아래 설명](#ace-방식의-자기-개선-루프-재귀적-하네스-개선)
- **근거:** [설계와 계약](docs/design/) · [격리 시험 실행기](tests/run_isolated.py) · [모듈별 시험 목록](tests/suites/) · [개편 기록(노션)](https://jelly-snapper-928.notion.site/42050951fc8481b7a29aeb0fb03908b3) · [개발 방식 학습 기록(노션)](https://jelly-snapper-928.notion.site/41b50951fc8481d684d0e623c67941d5)

## 지금 작동하는 것과 계획

| 기능 | 하는 일 | 상태 |
|---|---|---|
| 지식·논의 기록 (세션 MCP) | 자료 원문, 내 발언·가설·보류·결정, AI 정리를 구분해 저장하고 다음 세션이 다시 읽음 | 개편 전부터 같은 DB로 사용. 개편 뒤 실제 환경에서 MCP 연결 확인(11-18, 도구 30개) |
| 차트·작도와 세션 연결 | 종목 검색 → 차트 → 작도. 세션이 채택·최신 작도와 현재가와의 거리를 읽음. L1 추세 구간 참고선(매매 신호 아님) | 구현. 11-21 검수에서 같은 종목의 가격 계열 중복 때문에 일부 계산이 멈춤 |
| 분석·논의·계획 기록 | 논의와 계획 초안을 버전으로 남김. 가설 검증일·반증 조건·검증 전 비중 칸 | 구현. 11-21 검수에서 시험 기록이 실제 기록과 섞이는 문제 발견 |
| 재무 | SEC/DART 공식 자료를 교체 가능한 출처 어댑터로 읽음 | 구현 |
| 계좌 관측 | 저장된 조회 결과만 읽음. 앱의 자동 계좌 조회는 없앰 | 구현 |
| 텔레그램 수집·사서 (`telegram/`) | 구독 채널 약 90개의 글·사진을 원본 그대로 모으고(LLM 없음), 코드가 중복·빈 글만 거른 뒤 Haiku가 받아 볼 글을 골라 같은 소식을 묶고 원문을 비공개 채널로 전달. ❤ 반응은 다음 회차 예시가 되고, 매주 Opus가 판단 기준을 다시 씀. 보낼 글의 30%는 기준 밖 글을 섞는 탐색 몫 | 12-13부터 하루 3번 예약 운영. 12-16 첫 Opus 갱신(피드백 143건 → 판단 기준 v4). 구독 요금제 한도 때문에 지금은 회차 직전 2시간 글만 읽음 |

| 계획 | 내용 |
|---|---|
| 데이터 모델 재설계 | 지식과 수집 보관본 분리, 종목 식별 기준(정본) 정리, 시험·실제 기록 구분 칸. 기존 코드는 새 구조에 하나씩 옮겨 붙임 |
| EPS 추정치 수집 | 추정치를 기준일별로 쌓는 수집을 가장 먼저 만듦 |
| 의미 기반 검색 | 지금 검색은 SQLite 키워드(`LIKE`) 검색과 종목·주제 연결뿐이며 벡터 검색은 없음. 개인 기록 100개로 먼저 시험한 결과([temporal-vault-rag](https://github.com/0gnm0-afk/temporal-vault-rag))를 바탕으로 재설계 때 붙임 |
| 운영 전환 | 아침 일봉 수집·기술 신호·Telegram 알림 예약. 코드는 있으나 멈춰 둔 상태 |

## ACE 방식의 자기 개선 루프 (~~재귀적 하네스 개선~~)

사서는 정해진 규칙으로 도는 프로그램이 아니라, 사람의 피드백으로 **자기 판단 기준을 계속 고쳐 쓰는 루프**입니다.

ACE의 세 역할에 대응하면 생성(Generator)은 Haiku 사서, 반성·정리(Reflector·Curator)는 주간 Opus 리뷰, 진화하는 플레이북은 판단 기준 문서입니다. 다른 점도 있습니다. ACE는 플레이북을 항목 단위로 조금씩 덧붙여(delta update) 정보가 사라지는 "컨텍스트 붕괴"를 막는데, 지금 이 사서는 매주 문서를 통째로 다시 씁니다. 판마다 보관해 되돌릴 수는 있지만, 항목 단위 갱신으로 바꾸는 것이 다음 개선 후보입니다.

```
수집기(LLM 없음) → Haiku 사서: 판단 기준 + 최근 O·X 예시로 글 고르기 (하루 3번)
      ↑                                   ↓
Opus 주간 리뷰: 2주치 반응을 읽고       비공개 채널로 원문 전달
판단 기준 문서를 다시 씀(판마다 보관)  ←  제 반응: ❤ = 받길 잘함, 무반응 = 필요 없음
```

| 층 | 모델 | 주기 | 하는 일 |
|---|---|---|---|
| 실행(policy) | Haiku | 하루 3번 | 판단 기준 문서와 최근 O·X 예시 80건을 받아 글마다 받을지 판단, 같은 소식 묶기, 이유 한 줄 |
| 보상 신호 | 사람 | 읽을 때마다 | 글마다 따로 온 메시지에 ❤. 반응한 회차의 무반응 글은 X로 기록 |
| 개선(meta) | Opus | 주 1회 | 쌓인 O·X에서 "왜 받고 왜 안 받는지"를 찾아 Haiku의 판단 기준 문서를 다시 씀. 바꾼 점은 채널에 한 줄로 알림 |
| 탐색 | 코드 | 매 회차 | 보낼 글의 약 30%는 기준에 안 맞아 빠졌을 글에서 무작위로 섞어, 이미 좋아한 것만 굳지 않게 함(explore/exploit) |

- **첫 개선(12-16):** 피드백 143건(받음 65건)을 Opus가 읽고 판단 기준을 v4로 다시 썼습니다. 관심 축 7개(AI 산업 구조·에이전트 확산·반도체 수급 등)와 받지 않는 유형 8개(시세 나열·정치 헤드라인·자동 코멘트 속보·재탕 등)가 사람 손 없이 문서에 들어갔습니다.
- **왜 이렇게 바꿨나:** 처음엔 규칙 목록을 직접 썼는데, 첫 표본에 맞춘 규칙이 새 표본에서는 7건 중 1건만 맞혔습니다. 규칙을 사람이 계속 고치는 대신, 사람은 반응만 남기고 규칙은 모델이 고치게 했습니다.
- **안전장치:** Opus가 고치는 것은 자연어 판단 기준 하나뿐이고 코드·설정·권한은 건드리지 못합니다. 모든 모델 호출은 도구·MCP·프로젝트 설정을 끈 빈 임시 폴더에서 돌고, 글은 데이터로만 넘깁니다. 새 기준은 형식 검사를 통과해야 반영되고 판마다 보관돼 한 번에 되돌릴 수 있습니다. 지금은 사람 승인 없이 반영하고 이력을 나중에 검토합니다.

## 어떻게 만들었나

2026년 7월 설계 문서와 템플릿으로 시작해([invest-agent-engine](https://github.com/0gnm0-afk/invest-agent-engine), 보관) 9~10월에 기능을 덧붙여 왔고, 11월에 한 번 크게 다시 짰습니다.

| 날짜 | 한 일 | 이력에서 확인되는 것 |
|---|---|---|
| 9-25 ~ 10월 | 시세 수집, 차트·작도, 재무, 시나리오 감시, 매매 사이클, Telegram 알림 | 기능이 생길 때마다 저장할 곳도 늘어남. 10월 커밋 145개 |
| 11-01 ~ 11-08 | 가격 중복 저장 정리(18.85GiB 확보), 흩어진 코드·자료 통합 | `2026-11-01`~`11-08` 커밋 |
| 11-16 ~ 11-17 | 요구사항 재정리 → 기능 선별 → 설계(모듈 M00~M13, 계약 C1~C9) | 모듈 설명서는 11-17 오후에 쓰고 사용자 승인 뒤 구현 |
| 11-17 저녁 | M00~M12 구현·병합 | 18:26 `ea1db2f`(M00)부터 22:51 `77d9a63`까지. M01에서 종료한 스크리닝·사이클 코드 약 1.4만 줄 삭제 |
| 11-21 | 실제 종목으로 전체 흐름 검수 | 발견 13건(차단 1·주요 8·경미 4). 원인 대부분이 데이터 저장 구조 |
| 12-02 ~ 12-13 | 텔레그램 수집기·사서를 스펙 주도(SDD)로 구현: 스펙 → 작업 지시서 → Codex 구현 → Claude 검토·수정 → 실제 실행 → 스펙 개정 | 사서 선별 평가: 규칙 목록 방식은 첫 표본에 맞춘 뒤 새 표본에서 고른 7건 중 1건만 맞힘 → 제 O·X 예시로 판단하고 받아 보며 반응으로 고치는 방식으로 전환(스펙 v0.4) |
| 12-14 ~ 12-16 | 하루 3번 예약 운영, 봇 전달로 안 읽음·알림 문제 해결, 주간 Opus 판단 기준 갱신(R-14)과 탐색 몫 30%(R-07b) 추가 | 스펙 v0.5. 첫 Opus 갱신으로 판단 기준 v4 |

모듈마다 **설명서 → 작업 지시서 → 구현 → 검수** 순서로 진행했습니다. 작업 지시서에는 수정 범위·금지 대상·입출력 계약·완료 기준을 적고, 서로 다른 파일을 맡는 모듈은 별도 브랜치에서 병렬로 구현한 뒤 통합했습니다. 이번 개편에서 배운 것은 격리 시험이 모두 통과해도, 깨끗한 합성 자료로 만든 시험은 몇 달 쌓인 실제 자료의 중복과 예외를 잡지 못한다는 점입니다.

## 구조

| 경로 | 역할 |
|---|---|
| `src/invest_agent/` | Python 패키지와 CLI 진입점 |
| `scripts/knowledge/`, `scripts/analysis/` | 지식 저장·검색·세션 맥락, 분석·snapshot·논의·계획 |
| `scripts/market/`, `scripts/financials/` | 가격 저장·품질 검사와 재무 출처 어댑터 |
| `scripts/drawings/`, `scripts/scenarios/`, `scripts/alerts/` | 작도·감시 조건·알림 상태 처리 |
| `scripts/accounts/`, `scripts/launch/`, `scripts/web/` | 계좌 관측 경계, 실행 수명, 로컬 HTTP 연결 |
| `dashboard/` | 차트·작도·재무·분석 화면 코드 |
| `tests/` | 합성 fixture, 모듈별 시험 목록, 격리 실행기·가드 |
| `docs/design/` | 전체 설계와 M00~M13 설명서 |
| `telegram/` | 텔레그램 원본 수집기(`02.telegram-raw`)·사서(`03.telegram-librarian`)와 스펙·작업 지시서(`01.스펙`). 개인 작업공간의 폴더 이름 그대로이며 수집 자료는 넣지 않음 |

세션 MCP와 대시보드는 같은 서비스 함수를 거쳐 같은 DB를 읽고 씁니다. 이 공개본은 개인 작업공간에서 허용 목록으로 추린 스냅숏이며 개인 DB·인증 정보·운영 설정·매매 기록은 넣지 않았습니다.

## 통제 설계

| 위험 | 통제 |
|---|---|
| 에이전트가 주문·환전을 실행 | 앱에 주문 기능이 없음. 계좌 코드는 저장된 조회 결과만 읽고 `read_only_no_orders`로 표시. 증권사 공식 MCP는 조회 전용 설정(`MERITZ_READ_ONLY=1`, `NHPLUG_ENABLE_TRADING=false`)으로 사용하며 그 설정은 이 공개본에 없음 |
| AI 정리가 내 판단처럼 저장됨 | 기록마다 작성자(사용자·자료·AI)와 종류(발언·가설·보류·결정)를 구분 |
| 시험이 운영 자료나 외부망을 건드림 | 격리 실행기가 소스 복사본과 합성 설정·DB만 쓰고, 운영 자료·인증·외부 네트워크 접근을 막음. 차단·건너뜀·미실행을 통과로 세지 않음 |
| 채널 글 속 문구가 LLM을 조종 | 사서의 Haiku 호출은 도구·MCP·프로젝트 설정을 모두 끈 빈 임시 폴더에서 실행하고, 글은 데이터로만 넘겨 정해진 JSON만 받음. 사서가 텔레그램에 쓰는 것은 비공개 채널로의 원문 전달과 이유 줄뿐(소스 검사 시험) |
| 공개본에 개인정보가 섞임 | 허용 목록 추출, 실명·경로 치환, gitleaks·trufflehog 검사 |

## 시험 결과와 재현 한계

- **개인 작업공간(격리 실행기):** 11-18 M00~M12 12개 시험 목록 모두 통과(M00 91·M01 26·M02 37·M03 64·M04 66·M05 73·M06 57·M07 129·M08 37·M09 14·M10 34·M12 76). 11-21 재실행에서도 통과했고 M10은 로컬 소켓 문제로 한 번 33/34가 나온 뒤 통과했습니다. M11은 스킬 문서라 시험 목록이 없고, M13은 정리 모듈로 아직 실행 목록이 없습니다.
- **이 공개본(2026-11-25 확인):** 격리 실행기는 공개본에서 개인 실행 경로를 지운 탓에 `independent_python_mismatch`로 멈춥니다. 같은 시험을 일반 `unittest`로 돌리면 M01·M03~M07·M09·M10의 452개가 통과합니다. M00·M02·M12의 53개는 격리 실행기 안에서만 돌도록 짠 시험이라 실패하고, M08은 실행기 밖에서 4개가 실패합니다.

```powershell
# 잠금 파일로 의존성을 설치한 가상환경에서, tests 폴더 기준
$env:PYTHONPATH = "<checkout>\src;<checkout>\scripts;<checkout>\tests"
python -X utf8 -m unittest (Get-Content suites\M05.txt | Where-Object { $_ -and $_ -notmatch '^#' })
```

격리 실행기로 원래대로 돌리려면 Windows의 독립 Python 3.12.10 x64와 잠금 파일의 고정 wheel이 필요하고, 공개 대상에서 뺀 루트 실행 파일(`dashboard.ps1` 등)을 fixture로 읽으므로 공개 체크아웃만으로는 M00 전체가 통과하지 않습니다. 설계 문서의 일부 상대 링크는 공개 범위 밖 문서를 가리킵니다.

## 출처

커밋 날짜는 원래 작업일이며, 개인 자료와 인증 정보는 이력에서 제외했습니다. README와 설계 문서는 공개할 때 별도 커밋으로 붙였습니다.

## English summary

A personal RAG (retrieval-augmented generation) system for my investment study, built step by step. Sources, my notes and hypotheses are stored in a local SQLite database, and a Claude Code session reads them back through a local MCP server so the discussion continues across sessions. I make all stock and trading decisions; the app has no order function and broker access is read-only.

Retrieval today is keyword (`LIKE`) search plus stock/topic links; there is no vector search yet. In December, as the first module of the rework, I added a Telegram pipeline (`telegram/`) built as an **ACE-style (Agentic Context Engineering, Zhang et al. 2025, arXiv:2510.04618) self-improving context loop** (~~recursive harness improvement~~, my earlier name for it): Haiku selects posts three times a day under a natural-language policy, my reactions are logged as reward signals, and once a week Opus reads that feedback and rewrites the policy Haiku follows (versioned, format-checked, rollback-able; about 30% of each digest is exploration outside the policy). In detail: a read-only collector stores subscribed channel posts as raw data, and an LLM librarian (Haiku via the Claude Code CLI with all tools disabled) picks the posts worth reading three times a day, groups repeated stories and forwards the originals to a private channel; my reactions become the examples for the next run. Semantic retrieval is planned for the next rework, after a small pilot on 100 personal notes ([temporal-vault-rag](https://github.com/0gnm0-afk/temporal-vault-rag)).

How it was built: Claude Code handled design, work orders, review and integration; Codex implemented approved modules (M00–M12 were implemented and merged on the evening of 2026-11-17 after module specs were approved that afternoon). On 2026-11-21 a full walk-through with one real stock found 13 issues, mostly rooted in how data was stored, so the next step is a data-model-first redesign. In my private workspace all 12 module suites passed in the isolated runner; in this public snapshot the runner stops on a redacted interpreter path, and running the same tests with plain `unittest` passes 452 tests in eight suites, with the remaining failures coming from runner-only tests and four M08 tests.
