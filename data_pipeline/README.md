# 2조_수집필터_ver.1.0

COMPICK 2조의 데이터 수집·필터·DB 적재 코드 묶음이다. 기준 DB는 패키지 2.12.2이다. 이 묶음의 파일은 457개다.

코드는 원래 폴더 구조 그대로 복사했고 고치지 않았다. 코드가 상대 경로로 서로를 찾기 때문에 `work/`, `frontend/` 폴더 위치를 바꾸면 안 된다. 아래 명령은 따로 적지 않으면 `work/`에서 실행한다.

이 묶음만으로는 DB를 다시 만들 수 없다. 수집 원문이 빠져 있어서 API 키로 다시 수집해야 한다. 이 묶음을 만들 때 수집과 적재는 실행하지 않았다. 아래 명령은 코드와 실행기에서 옮겨 적은 것이다.

## 폴더별 역할

| 폴더 | 역할 |
|---|---|
| `work/collect_20261027` | DART 수집. 대상 회사 고정본(`targets_v1.json`)과 수집기 `collect_split_v1.py`, `collection_v16.py` |
| `work/p2_filter_v1` | 핀테크 34곳 실행기. 필터 `run_p2_filter.py`, 원문 복구 `doc_recovery_v1.py`, 현금 정책 `p2_cash_policy_v1.py`, 점수 `p2_scores_v1.py`·`e70_v1.py`, 직원 수 `employee_headcount_v1.py`, 적재 `db_store_v1.py`, 화면 테이블 `app_views_v1.py`, 연간 갱신 `auto_update_p2.py` |
| `work/p2_filter_v1/core` | 최종 DB에 실제로 쓴 필터 코어. r6_v30 복사본에 EUC-KR 문서 해독(`textdec.py`)만 더했다 |
| `work/r6_v30/DART_필터_R6_v30` | R6 필터 원본 구현. 실행 `pipeline_r6_v30.py`, 게이트 `r6_readiness_v30.py`, 검사 `run_r6_checks_v30.py` |
| `work/employee_headcount_v1` | 직원 표 추출본(`evidence/staff_tables.json`)과 `manifest.json`. 원본 HTML 34개는 빠져 있다 |
| `work/nps_v1` | 국민연금 사업장 12개월 수집 `nps_collect_v1.py`. `probe*.py`는 수집 전 시험 스크립트다 |
| `work/settlement_v1` | 결제사 정산금 주석 확인. 정산금 제외 자기자본비율은 표시 전용이고 점수에 안 쓴다 |
| `work/commute_v1` | 핀테크 근무지 주소 수집·적재(`collect_address_v1.py`, `load_workplaces_v1.py`), 출퇴근 계산 `commute_v2.py` |
| `work/score_v6` | `commute_v2.py` 명령줄 실행이 쓰는 `score_v6.py` 한 파일. 실행할 때 `PYTHONPATH`에 `work/score_v6/점수키트_v6`를 더한다 |
| `work/fsb_fisis_v1` | 금융감독원 FISIS 저축은행 79곳 수집과 FISIS DB 생성 |
| `work/fin_v2` | 저축은행중앙회 공시 처리 `filter/fsb_adapter_v2.py`, 저축은행 DB 생성 `build_finance_db_v2.py`, 점수 적재 `bank_scores_db_v1.py` |
| `work/fsb_score_v0_2` | 저축은행 점수 v0.2 계산과 FISIS↔중앙회 79곳 대응표 |
| `work/fsb_branches_v1` | 중앙회 「저축은행 찾기」 본점 주소 수집·적재 |
| `work/bank_employment_v1` | 저축은행 고용 H4·급여 점수 입력값 적재 |
| `work/bank_pay_v1` | 저축은행 급여 입력 JSON 생성기 |
| `frontend/report_inputs/employment` | `load_bank_employment_v1.py`가 읽는 적재 원본 JSON 3개 |
| `work/tools` | `compick_db_cycle.py`(정규화 점검, app_ 재생성), `audit_normal_forms.py`, `set_db_version.py`, `build_column_sheet.py` |
| `work/db` | `DB_적재규정_20261028.md`, `DB_관계도_20261028.md`. DuckDB 파일은 없다 |

`r6_v30`과 `core`에 v15~v29 이름의 파일이 있는 이유는 v30이 이전 버전을 차례로 불러 쓰기 때문이다. 이전 버전 폴더 전체(r6_v18~v29)는 넣지 않았다.

## 준비

- Python 3.12에서 확인했다. 필요한 패키지는 `duckdb`, `pytest`, `openpyxl`이다. `score_v6.py`는 `numpy`, `pandas`도 쓴다.
- 설치: `pip install duckdb pytest openpyxl numpy pandas`

## 필요한 키

값은 이 묶음에 없다. 파일, 명령 인자, 로그에 쓰지 않는다.

| 키 이름 | 쓰는 곳 | 읽는 방법 |
|---|---|---|
| `DART_API_KEY` | DART 수집, 근무지 주소 수집 | 수집기: 숨김 입력 또는 `--keychain DART_API_KEY`. 주소 수집: macOS 키체인 |
| `NPS_API_KEY` | 국민연금 수집 | macOS 키체인 |
| `FISIS_API_KEY` | FISIS 수집 | macOS 키체인 |
| `KAKAO_REST_API_KEY` | 출퇴근 길찾기 | 환경 변수 또는 `.env` |

저축은행중앙회 수집은 키가 없다. 키체인을 쓰는 수집기는 macOS의 `security` 명령이 필요하다.

## 수집 순서와 실행 명령

### 1. DART

```bash
cd collect_20261027
python3 collect_split_v1.py                # 모의 실행, 요청 수만 확인
python3 collect_split_v1.py --execute --only p2_process --year 2025 --out raw_fy2025 --keychain DART_API_KEY
```

중단되면 같은 명령에 `--resume`을 붙인다. 결과는 `raw_fy2025/p2_process/raw`에 쌓인다.

### 2. 필터

```bash
cd p2_filter_v1
python3 run_p2_filter.py --raw ../collect_20261027/raw_fy2025/p2_process/raw --out out_fy2025 --year 2025 --headcount
```

- `--db`를 빼면 DB에 쓰지 않는다.
- DART 재무 API에 줄이 없는 회사(머니무브·라피치 등)는 `--recover '{"회사코드":"접수번호"}'`로 사업보고서 본문에서 복구한다.
- `--headcount`는 빠진 원본 HTML 34개가 있어야 돌아간다. 아래 「빠진 원문 자료」를 본다.

R6 원본 구현만 돌릴 때는 49개사 원문(`data/sample49_raw`)이 필요하다.

```bash
cd r6_v30/DART_필터_R6_v30
python3 pipeline_r6_v30.py --raw data/sample49_raw --out <새 경로>   # 종료 코드 2는 DB 차단 정상 동작
```

### 3. 국민연금

```bash
cd nps_v1
python3 nps_collect_v1.py ../collect_20261027/raw_fy2025/p2_process/raw/company out_p2
```

회사 이름과 사업자번호 앞 6자리가 맞아야 연결한다. 상실 인원은 퇴사자 수가 아니다.

### 4. 저축은행

```bash
python3 fsb_fisis_v1/collect_fisis_v1.py
python3 fsb_fisis_v1/build_fisis_db_v1.py fsb_fisis_v1/fisis_collect_v1.json db/compick_fsb_fisis_v1.duckdb
python3 fin_v2/fsb_history_v1.py           # 중앙회 이전 기수(FY2024, FY2023)
python3 fsb_branches_v1/collect_branches_v1.py
```

중앙회 최신 기수 원본(`fin_v2/data/fsb/fsb_settlement_latest_all_banks.json`)을 받는 스크립트는 없다. `fsb_history_v1.py`와 같은 방식으로 중앙회 결산공시 화면 요청을 보내 받았다.

### 5. DB 적재

핀테크 DB. 같은 연도를 다시 넣을 때만 `--replace-year`를 쓴다.

```bash
cd p2_filter_v1
python3 run_p2_filter.py --raw ../collect_20261027/raw_fy2025/p2_process/raw --out out_fy2025 --year 2025 \
  --nps ../nps_v1/out_p2/nps_p2_v1.json --settlement ../settlement_v1/settlement_cells_v1.json --headcount \
  --db ../db/compick_general_p2_fy2025.duckdb --replace-year
cd ..
python3 commute_v1/collect_address_v1.py db/compick_general_p2_fy2025.duckdb
python3 commute_v1/load_workplaces_v1.py db/compick_general_p2_fy2025.duckdb commute_v1/company_address_v1.json
```

저축은행 DB. FISIS DB를 먼저 만들어야 한다. 점수는 `build_finance_db_v2.py` 안에서 적재한다.

```bash
python3 fin_v2/build_finance_db_v2.py
python3 fsb_branches_v1/load_bank_workplaces_v1.py db/compick_finance_fsb_3y.duckdb fsb_branches_v1/raw/fsb_branches_<날짜>.json
python3 bank_employment_v1/load_bank_employment_v1.py db/compick_finance_fsb_3y.duckdb
```

적재 규칙은 `work/db/DB_적재규정_20261028.md`, 테이블 관계는 `work/db/DB_관계도_20261028.md`를 본다. 빈 값은 0이나 평균으로 채우지 않고 NULL과 상태, 이유로 저장한다.

### 6. app_ 테이블

```bash
python3 tools/compick_db_cycle.py            # 점검만, 파일 안 바뀜
python3 tools/compick_db_cycle.py --apply    # 점검 통과 시 app_* 다시 채움
python3 tools/set_db_version.py 2.12.2 db/compick_general_p2_fy2025.duckdb db/compick_finance_fsb_3y.duckdb db/compick_fsb_fisis_v1.duckdb
```

## 연간 갱신

```bash
python3 p2_filter_v1/auto_update_p2.py             # 기본은 확인만
python3 p2_filter_v1/auto_update_p2.py --execute   # 수집과 적재 실행
```

## 빠진 원문 자료와 이유

제출 크기를 줄이고 수집 원문을 코드 묶음과 분리하려고 뺐다. 수집 원문은 공개 API와 공개 공시에서 다시 받는다. 공시 정정이나 시점 차이로 값이 달라질 수 있다.

| 뺀 항목 | 파일 수 | 크기 |
|---|---:|---:|
| 수집 원문 | 5483 | 1649.1 MB |
| 검증 산출물·원문 변조 표본 | 1839 | 655.1 MB |
| 대용량 수집본 | 2 | 93.9 MB |
| 실행 결과 | 1873 | 63.1 MB |
| 수집 원문(보충 공시) | 568 | 56.1 MB |
| 원문·실행 부산물(.duckdb) | 1 | 28.5 MB |
| 원문·실행 부산물(.html) | 34 | 1.1 MB |
| 캐시·가상환경 | 31 | 0.2 MB |
| bak·이전본 | 5 | 0.1 MB |
| 작업 지침·계정 정보 | 2 | 0.0 MB |

- DART: `collect_20261027/raw*`, `r6_v30/.../data/sample49_raw`, `supplemental_v*`
- 국민연금: `nps_v1/out_p2`. 적재 입력 `nps_p2_v1.json`도 여기 있어 3단계를 다시 돌려야 한다
- FISIS: `fsb_fisis_v1/raw`, `fisis_collect_v1.json`(64MB), `compick_fsb_fisis_v1.csv`(34MB)
- 저축은행중앙회: `fin_v2/data/fsb`, `fsb_branches_v1/raw`
- 직원 표 원본 HTML 34개: `employee_headcount_v1/evidence/*.html`. DB 패키지의 `evidence_employee_headcount` 폴더 내용을 이 자리에 복사하면 `--headcount`와 해당 테스트가 돌아간다
- 근무지 주소 원응답: `commute_v1/raw`
- 필터 실행 결과: `p2_filter_v1/out_*`, `fsb_score_v0_2/out`
- R6 검증 산출물: `r6_v30/.../verification`, `adversarial_corpus`
- DuckDB·SQLite 파일, 캐시, bak 파일, 작업 지침 파일(`AGENTS.md`)

## 테스트

각 폴더에서 `python3 -m pytest -q test_*.py`로 돌린다. 네트워크와 키는 필요 없다.

이 묶음만으로 전부 통과하는 폴더는 `collect_20261027`, `fsb_fisis_v1`, `fsb_branches_v1`이다. `fsb_score_v0_2`는 DB가 없으면 일부를 건너뛴다.

`p2_filter_v1`, `fin_v2`, `bank_employment_v1`, `tools`, `r6_v30`, `core`의 테스트는 빠진 원문이나 DB 파일을 읽는다. 그 파일이 없으면 `FileNotFoundError`로 실패한다.

## 기준 DB

기준은 패키지 2.12.2이고, DB는 3개다. DB 파일은 이 묶음이 아니라 `COMPICK_DB_v2.12.2_20261102.zip`에 있다.

| DB 파일 | 내용 |
|---|---|
| `compick_general_p2_fy2025.duckdb` | 핀테크·금융IT 34곳, FY2025 기준 |
| `compick_finance_fsb_3y.duckdb` | 저축은행 79곳, FY2023~FY2025 |
| `compick_fsb_fisis_v1.duckdb` | FISIS 원자료 79곳 |

`r6_v30`의 `DB_CREATION_BLOCKED*.json`과 `pipeline_r6_v30.py`의 DB 차단은 49개사 R6 경로의 기록이다. 팀은 금융권 전환 뒤 49사 고정 검사를 `run_p2_filter.py`에서 뺐고, 결측을 NULL과 상태로 저장하기로 정해 최종 DB를 만들었다.

## 앱과의 관계

- 앱은 수집이나 필터를 돌리지 않는다. 이 묶음이 만든 DB를 `frontend/db`에 복사해 읽기만 한다.
- 화면은 DB의 `app_*` 테이블을 쓴다. 화면 문구와 단위도 여기서 온다.
- 출퇴근 점수만 앱에서 카카오 길찾기로 계산한다. 결과와 출발지는 DB에 저장하지 않는다.
- 저축은행 고용 점수는 앱이 DB를 읽는다. JSON을 고치면 `load_bank_employment_v1.py`로 다시 적재해야 한다.

## 코드에 남은 개인 절대경로

고치지 않고 그대로 뒀다. 다른 컴퓨터에서 쓰려면 아래 위치를 바꿔야 한다.

- `work/bank_pay_v1/build_bank_pay_v1.py`: 7
- `work/p2_filter_v1/core/baseline49.json`: 4458, 4468, 4476, 4484, 9555, 9565 외 204줄
- `work/r6_v30/DART_필터_R6_v30/baseline49.json`: 4458, 4468, 4476, 4484, 9555, 9565 외 204줄

`build_bank_pay_v1.py`는 프로젝트 밖 폴더의 입력을 읽어 이 묶음만으로는 돌지 않는다. 결과물 `bank_pay_nps_20261101.json`은 `frontend/report_inputs/employment`에 들어 있다. `baseline49.json`의 경로는 49개사 검증 때 남은 출처 기록이다.
