# 설치와 테스트 재현

이 공개본에는 개인 DB·인증 정보·운영 설정이 없어 앱을 실제 자료로 띄울 수는 없습니다. 아래는 테스트를 재현하는 방법과 그 한계입니다.

## 준비

- Windows, Python 3.12 (원래 환경: 독립 설치 Python 3.12.10 x64, [dev-environment.json](../../dev-environment.json))
- 의존성: [requirements.lock.txt](../../requirements.lock.txt), 개발용 [requirements-dev.lock.txt](../../requirements-dev.lock.txt)

```powershell
py -3.12 -m venv .venv
# 개발용 잠금 파일이 실행용 잠금 파일을 포함하며, 모든 wheel에 SHA256이 고정돼 있음
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.lock.txt
```

원래 환경은 내려받아 둔 wheel만 쓰는 오프라인 설치(`--no-index`)이고, 그 절차는 [scripts/setup_dev_environment.py](../../scripts/setup_dev_environment.py)에 있습니다.

## 모듈 하나의 테스트 실행

모듈별 시험 목록은 [tests/suites/](../../tests/suites/)에 있습니다. 아래는 M05 예시입니다.

```powershell
# 가상환경에서, tests 폴더 기준
$env:PYTHONPATH = "<checkout>\src;<checkout>\scripts;<checkout>\tests"
python -X utf8 -m unittest (Get-Content suites\M05.txt | Where-Object { $_ -and $_ -notmatch '^#' })
```

## 결과와 재현 한계

- **개인 작업공간(격리 실행기):** 11-18 M00～M12 12개 시험 목록 모두 통과(M00 91·M01 26·M02 37·M03 64·M04 66·M05 73·M06 57·M07 129·M08 37·M09 14·M10 34·M12 76). 11-21 재실행에서도 통과했고 M10은 로컬 소켓 문제로 한 번 33/34가 나온 뒤 통과했습니다. M11은 스킬 문서라 시험 목록이 없고, M13은 정리 모듈로 아직 실행 목록이 없습니다.
- **이 공개본(2026-11-25 확인):** 격리 실행기([tests/run_isolated.py](../../tests/run_isolated.py))는 공개본에서 개인 실행 경로를 지운 탓에 `independent_python_mismatch`로 멈춥니다. 같은 시험을 위처럼 일반 `unittest`로 돌리면 M01·M03～M07·M09·M10의 452개가 통과합니다. M00·M02·M12의 53개는 격리 실행기 안에서만 돌도록 짠 시험이라 실패하고, M08은 실행기 밖에서 4개가 실패합니다.
- 격리 실행기로 원래대로 돌리려면 Windows의 독립 Python 3.12.10 x64와 잠금 파일의 고정 wheel이 필요하고, 공개 대상에서 뺀 루트 실행 파일(`dashboard.ps1` 등)을 fixture로 읽으므로 공개 체크아웃만으로는 M00 전체가 통과하지 않습니다.
- 설계 문서의 일부 상대 링크는 공개 범위 밖 문서를 가리킵니다.
