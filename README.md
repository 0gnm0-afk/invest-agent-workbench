# 투자에이전트 워크벤치

> 리포트·공시와 제 메모·가설을 로컬 DB에 쌓고, Claude Code 세션이 MCP로 그 맥락을 불러와 투자 공부를 이어 가는 개인 RAG 작업공간입니다. 매매 판단은 사람이 하고, 증권사 연결은 조회 전용입니다.

## 한눈에 보기

- **문제:** AI 세션이 바뀔 때마다 지난 자료와 생각을 다시 설명해야 했고, 기능을 붙일수록 같은 데이터가 여러 곳에 복제됨
- **해결:** 지식·분석·작도를 로컬 DB에 두고 세션 MCP(도구 30개)로 읽고 씀. 사람이 쓴 기록과 AI 정리를 작성자·종류로 구분
- **결과:**
  - 가격 중복 저장 제거로 디스크 **18.85GiB** 확보 ([글](docs/devlog/2026-11-02-18.85gib-확보.md))
  - 모듈 13개(M00～M12) 구현·병합, 격리 테스트 **704개** 통과 (개인 작업공간 기준)
  - 실제 종목 검수에서 **13건** 발견 → 데이터 모델부터 다시 설계하기로 함 ([글](docs/devlog/2026-11-22-db부터-다시-쌓기.md))
- **역할·기간:** 1인 개발, 2026-07～11. 본인은 저장 대상·권한 경계·모듈 계약을 정하고 단계마다 승인, Claude Code는 설계·작업 지시·검수·통합, Codex는 모듈 구현
- **기술:** Python 3.12 · SQLite · MCP · Claude Code · Codex · SEC/DART 공시 API
- **상태:** 2026-11-18 스냅숏. 다음 단계는 데이터 모델 재설계와 EPS 추정치 수집

## 구조

```mermaid
flowchart LR
    U["사용자"] --> CC["Claude Code 세션"]
    U --> UI["대시보드<br>차트·작도"]
    CC --> MCP1["세션 MCP<br>지식·분석·작도"]
    CC --> MCP2["증권사 MCP<br>조회 전용"]
    MCP1 --> SVC["공용 서비스 함수"]
    UI --> SVC
    SVC --> K[("지식·분석 DB<br>자료·발언·가설·계획")]
    SVC --> O[("일봉 DB<br>OHLCV")]
```

- 세션 MCP와 대시보드는 같은 서비스 함수를 거쳐 같은 DB를 읽고 씀
- 앱에 주문 기능이 없음. AI는 자료를 찾고 과거 생각을 불러오고 기록을 남기는 일만 함
- 검색은 지금 키워드·종목 연결 방식이고, 벡터 검색은 재설계 때 붙임([사전 실험](https://github.com/0gnm0-afk/temporal-vault-rag))
- 자세한 데이터 흐름·기능 현황·통제 설계: [docs/architecture.md](docs/architecture.md)

## 실행

공개본에는 개인 DB와 인증 정보가 없어서, 테스트 재현만 할 수 있습니다.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.lock.txt
```

모듈별 테스트 실행과 재현 한계는 [docs/guides/setup.md](docs/guides/setup.md)에 있습니다.

## 문서

| 문서 | 내용 |
| --- | --- |
| [구조와 기능 현황](docs/architecture.md) | 데이터 흐름, 기능 현황, 개발 이력, 통제 설계 |
| [설계](docs/design/) | 개편 설계와 모듈 M00～M13 설명서 |
| [개발 기록](docs/devlog/) | 시행착오와 판단 과정 (구 Notion 삽질실록) |
| [설치와 테스트](docs/guides/setup.md) | 설치, 모듈별 테스트, 공개본의 한계 |
| [전체 목차](docs/README.md) | docs 폴더 전체 안내 |

## English summary

- A personal RAG workspace for investment study: sources, my notes and hypotheses live in local SQLite, and a Claude Code session reads them back through a local MCP server.
- I make all trading decisions; the app has no order function and broker access is read-only.
- Results: 18.85 GiB freed by removing duplicated price storage; 13 modules built with Claude Code (design, review) and Codex (implementation), 704 isolated tests passing; a real-stock walk-through found 13 issues, leading to a data-model-first redesign.

## 라이선스

MIT ([src/invest_agent/LICENSE](src/invest_agent/LICENSE))
