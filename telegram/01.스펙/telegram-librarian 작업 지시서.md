# telegram-librarian 작업 지시서 (구현자용, 2026-12-12, v0.4 추가 2026-12-13)

이 문서와 스펙만 읽고 구현할 수 있게 쓴 지시서다. 구현자는 아래 범위·금지·완료 기준을 벗어나지 않는다.

## 1. 먼저 읽을 것
- 스펙(정본): `D:\03.투자에이전트\06.개편\01.스펙\telegram-librarian 스펙 지시서.md` v0.3. R-01～R-12 요구사항과 수락 기준이 구현 기준이다. 부록 A는 선별 지시문의 초안이다.
- 원본층 수집기(참고만, 고치지 않음): `D:\03.투자에이전트\06.개편\02.telegram-raw\collector.py`, `config.json`, `test_collector.py`. 원본 줄 형식, 덮어쓰기 금지 쓰기(`write_new`), 인증 읽기(`load_auth`, `make_client`), FloodWait 처리, 시험 방식(FakeClient)을 따라 한다.
- 원본 자료: `D:\03.투자에이전트\06.개편\data\telegram\<채널ID>\<YYYY-MM-DD>_<HHMM>.jsonl`. 읽기만 한다.

## 2. 만들 것 (전부 새 폴더 `D:\03.투자에이전트\06.개편\03.telegram-librarian\` 안)
- `librarian.py`: 한 회차 실행 입구(R-01). 옵션: `--dry-run`(LLM 0번·파일 0개), `--since/--until`(기간 재처리), `--no-send`, `--config`.
- `config.json`: 경로, 묶음 크기(100), 본문 자르기(1,200자), 사진 조건(80자 미만·회차당 30장), 다이제스트 상한(중요도 2는 15개), 공시 채널 규칙(채널 ID 1066938528, 시총 5,000억 이상, 보고서명 목록), 채널별 반복 면책 문구 목록(헤드라인 채널 2595233360의 "Disclaimer: 면책고지…" 문구), `send_enabled: false`, 받는 채널 ID 1000000001, 봇 토큰 금고 이름 `TELEGRAM_LIBRARIAN_BOT_TOKEN`, 수집기 설정 경로.
- `guideline.md`: R-04 지시문 앞부분. 스펙 부록 A.1·A.2를 옮기고 맨 위에 "AI 초안, 사용자가 고칠 것"을 적는다.
- `test_librarian.py`: 합성 시험. 실제 네트워크·`claude`·텔레그램을 부르지 않는다(가짜 객체로 바꿔 끼운다).
- `IMPLEMENTATION_REPORT.md`: R-01～R-12 수락 기준별 결과표(통과/미통과/미확인과 근거), 스펙과 다르게 한 점, 남은 질문.

## 3. 구현 메모
- 언어는 파이썬 3.12 표준 라이브러리만. Telethon은 수집기처럼 워크벤치 `runtime/telegram-news-deps`를 경로에 넣어 쓴다. 인증·클라이언트 생성은 수집기 모듈의 `load_config`·`load_auth`·`make_client`를 import해서 재사용한다(수집기 파일은 고치지 않는다).
- LLM 호출(R-04·R-05)은 함수 하나에 모은다. 파이썬 `subprocess.run`에 **인자 목록**으로 넘긴다(PowerShell을 거치지 않는다). 실측된 형태:
  `["%USERPROFILE%\\.local\\bin\\claude.exe", "-p", "<지시>", "--model", "haiku", "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--settings", "{\"disableAllHooks\":true}", "--system-prompt", "<짧은 지시>", "--output-format", "json"]`
  작업 폴더는 빈 임시 폴더, 글 묶음 JSON은 표준입력으로 넘긴다. 결과 JSON의 `result`(모델 답 문자열)를 파싱하고, `usage`·`modelUsage`·`duration_ms`는 R-10 실행 기록에 남긴다. `--bare`는 쓰지 않는다(구독 로그인이 안 됨).
- 비밀값: 봇 토큰은 `D:\03.투자에이전트\00.운영\03.비밀값\local_secret.py`의 `read_secret("TELEGRAM_LIBRARIAN_BOT_TOKEN")`으로 읽는다. 토큰을 로그·파일·예외 메시지에 남기지 않는다(URL을 찍지 않는다).
- 발송(R-08): 봇은 `sendMessage`(urllib)로 이유 줄, 사용자 계정 Telethon 클라이언트는 `forward_messages(받는 채널, 메시지 번호들, from_peer=원 채널)`로 원문 전달. 전달이 막힌 채널(`noforwards`)이면 이유 줄에 원문 링크를 붙인다. 머리말만 알림, 나머지는 `disable_notification`.
- 수집기와 세션을 동시에 쓰지 않는다: 기존 뉴스 MCP 포트(설정의 `mcp_server_port`)가 열려 있으면 발송 단계를 거부한다(수집기와 같은 방식).
- 읽음 처리(R-09): 발송 성공 뒤, 수집기 설정 `mark_read_enabled`가 true일 때만 `collector.py --mark-read`를 하위 프로세스로 부른다.
- 정제층·순서표·실행 기록 경로는 스펙대로 `D:\03.투자에이전트\06.개편\data\librarian\` 아래(`refined/`, `digest/`, `_runs/`, `_state/cursor.json`). 덮어쓰기 금지(임시 이름 → 이름 바꾸기).

## 4. 금지
- `06.개편\02.telegram-raw\`(수집기 코드·설정)와 `06.개편\data\telegram\`(원본층)을 고치거나 지우지 않는다.
- 구현·시험 중에 실제 `claude` 호출, 실제 텔레그램 접속·발송, 실제 원본 자료로 회차 실행을 하지 않는다. 실제 호출은 검토자가 따로 한다.
- 새 외부 패키지를 설치하지 않는다. 설정 파일·환경변수에 비밀값을 넣지 않는다.
- Git 커밋·push 하지 않는다. 새 폴더 밖의 파일을 고치지 않는다.
- 다이제스트·지시문에 매수·매도 의견을 넣지 않는다.

## 5. 완료 기준
- `python -B test_librarian.py`가 통과한다. 시험은 최소한 스펙 수락 기준을 하나씩 확인한다: 시험 실행 무호출(R-01), 두 번 실행 시 0건·중단 후 재실행 빠짐 없음(R-02), 중복·전달·빈 글·링크만 있는 글·면책 문구·공시 규칙(R-03, LLM 호출 0번), 정상·형식 오류·id 누락·주입 문구 응답과 1회 재시도·미처리(R-04), 사진 조건·상한(R-05), 읽은 글 수 = 정제층 줄 수(R-06), 순서표에 본문 없음·전달 대상 또는 링크·사진 묶음(R-07), 꺼짐이면 네트워크 0·이유와 전달 순서·받는 채널 하나뿐(R-08), 발송 실패 시 읽음 처리 없음(R-09), 묶음별 글 수 합 = LLM에 넘긴 글 수(R-10), 금지 호출 소스 검사(R-12).
- `IMPLEMENTATION_REPORT.md`에 위 결과표가 있다. R-11(eval)은 사용자 정답표가 필요하므로 표본 뽑기·결과표 만들기 도구까지만 만들고 "미확인"으로 둔다.

## 6. v0.4 추가 작업 (2026-12-13, 스펙 v0.4)

기존 `03.telegram-librarian/` 코드(v0.3 구현, 커밋 `5287e13`·`0eb6f46`)를 고친다. 1～5절의 금지·방식은 그대로다. 단, 이번에는 고칠 곳이 기존 코드 안이라 검토자(Claude)가 직접 구현한다(사용자 12/13).

### 6.1 고칠 것
- **예시 지시문(R-04·R-13)**: `guideline.md`는 판단 질문과 관심 분야만 둔다. 실행 때 `build_prompt(cfg)`가 그 뒤에 예시 목록을 붙인다. 예시 출처는 `data/librarian/eval/labels_*_answered.json`(want true/false)과 `data/librarian/feedback.jsonl`(같은 글은 마지막 줄). 원본 파일·줄로 본문을 찾아 `O|X · 채널 · 본문 앞 160자` 한 줄로 쓴다. 최근 것부터 최대 80건, O와 X를 반씩 가깝게(한쪽이 모자라면 다른 쪽으로 채움). 읽을 수 없는 원본은 건너뛴다.
- **같은 소식 묶기(R-07a)**: 선별 뒤 `keep`이고 중요도 3인 글(사진 묶음은 하나)만 `id·channel·posted_at·summary·entities`로 Haiku에 넘겨 `[{id, group}]`(group은 정수)을 받는다. 200건씩 나눈다. 응답이 틀리면 그 묶음은 묶지 않는다. 같은 group에서 가장 이른 글이 대표이고, 나머지 글의 정제층 결과에 `story_group`·`story_lead`(대표 id)를 적는다.
- **다이제스트(R-07)**: 중요도 3만 항목이 된다(`importance_2_limit: 0`). 묶인 소식은 대표 하나만 항목이 되고, 이유 줄 끝에 ` · 같은 소식 N곳: 채널1, 채널2…`(채널 이름 최대 3개)를 붙인다. 항목에 원문 키(`id`, `source`, `line`)를 넣는다. 순서는 분류별, 같은 분류 안에서는 시각순.
- **보낸 메시지 기록(R-08)**: `send_line`이 봇 응답의 `message_id`를 돌려준다. 항목 하나를 다 보내면 `digest/<회차>.sent.jsonl`에 `{item, id, source, line, reason_message, forwarded:[...]}`를 덧붙인다(중단 뒤 재개 때 이미 쓴 항목은 다시 쓰지 않는다).
- **반응 읽기(R-13)**: 발송이 켜진 회차는 선별 전에 사용자 세션으로 받는 채널 하나만 연다. 지난 14일 `*.sent.jsonl`의 메시지 ID를 100개씩 `get_messages`로 읽고, `reactions.results` 중 `chosen_order`가 있는(사용자 본인이 고른) 👍·👎만 본다. 항목 단위로 모아 👍만 → O, 👎만 → X, 섞임·없음 → 건너뜀. 마지막 기록과 다를 때만 `feedback.jsonl`에 `{id, source, line, want, seen_at, run}`을 덧붙인다. 읽기 실패는 회차를 막지 않는다(기록만 남김).

### 6.2 시험(합성)
- 예시 구성: eval 정답·feedback 섞기, 같은 글 마지막 반응 우선, 최대 80건·O/X 균형, 원본 없는 예시 건너뜀.
- 묶기: 정상 응답(대표·채널 수·정제층 표시), 오류 응답(묶지 않음), 본문이 입력에 없음.
- 다이제스트: 중요도 2·1이 항목에 없음, 같은 소식 대표 하나, 원문 키 있음.
- 보낸 기록: 이유 줄·전달 ID가 기록됨, 재개 때 중복 없음.
- 반응: 👍·👎·없음·섞임·바뀜·사용자 본인 외 반응(chosen_order 없음)만 있는 경우, 받는 채널 외 채팅을 읽지 않음(소스 검사).

### 6.3 완료 기준
- `python -B test_librarian.py` 통과, `IMPLEMENTATION_REPORT.md`에 v0.4 결과표 추가.
- 실제 발송 첫 회차는 사용자와 함께 확인한다(그 전에는 `send_enabled: false` 유지).
