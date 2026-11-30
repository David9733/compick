# 저축은행 점수 v0.2 (savings-yunho-v0.2) 구현 결과

작성 2026-10-29. 기존 파일·DB는 수정하지 않았다(DuckDB `read_only=True`로만 열었다).

## 파일

| 파일 | 내용 |
|---|---|
| `bank_score_v0_2.py` | 순수 함수(`midrank_percentiles`, `compute_indicators`, `score_year`, `format_value`, `to_tables`)와 `compute(fisis_db, fsb3y_db, year)`. `python3 bank_score_v0_2.py`를 실행하면 `out/`에 3NF CSV 4개와 `summary.json`을 만든다 |
| `bank_mapping_v1.py`, `bank_mapping_v1.json` | FISIS `finance_cd`와 중앙회 `corp_code`를 연결한 표(79↔79)와 검증 근거 |
| `test_bank_score_v0_2.py` | pytest 23개(순수 함수 9, 실제 DB 11, 매핑 3) |
| `fixtures/spec_2025_verification.json` | 엑셀 `저축_실제점수_검산` 시트의 계산값(79개사). 테스트 기대값으로만 쓴다 |
| `out/*.csv` | 아래 스키마로 만든 2023~2025 결과(실행할 때마다 다시 만든다) |

참조 코드 `03_savings_bank_score_v0_2.py`는 import하거나 실행하지 않았다. 논리만 순수 Python으로 다시 작성했다(pandas·numpy를 쓰지 않음).

## 재현 결과 (`python3 -m pytest` → 23 passed)

| 항목 | 설계서 | 이 구현 |
|---|---|---|
| 2025 점수 대상 / 비교 보류 | 77 / 2(대아·대원) | 77 / 2(대아·대원), 부분 정보 0 |
| 2025 평균 · 표준편차 · 범위 | 50.0 · 15.7 · 15.7~94.1 | 50.00 · 15.69(표본 표준편차) · 15.75~94.13 |
| 1위 / 77위 | 남양 94.1 / 라온 15.7 | 남양 94.13 / 라온 15.75 |
| SBI | 59.6점, 20위 | 59.59점, 20위 |
| SBI 검산 세트 | ROA 0.80 · 고정이하 6.13 · 연체율 4.29 · 커버리지 82.2 · BIS 19.39 · 단순자본 15.40 | 같음 |
| SBI 계산값 | 금리차 6.83 · 대손비용률 6.43 · 자율 현금성 10.61 · 유동성 평균 142.5 | 같음 |
| SBI 백분위 (3-7.3) | 59.1·64.3·90.3·89.0·3.2·70.8·72.1·13.6·47.4 | 같음 |
| SBI 영역 · 패널 (3-8.2) | 61.7·60.8·71.4·30.5 / BIS 11.39·유동성 5.43·예대율 14.61 | 같음(예대율 85.39) |
| SBI 표시 지표 | 손실위험도가중 14.36 · 위험조정 금리차 0.39 | 같음 |
| 엑셀 79개사 전체 | 점수·순위·지표 9개·백분위 9개·영역 4개·대출금÷총자산·BIS 기준 | 모두 차이 1e-9 이하 |
| 적자 수(점수 대상) | 2023 39 · 2024 37 · 2025 15 | 같음 |
| 2025 음수 대손비용률 | 11곳 | 11곳 |
| 비교 보류 2023~2025 | 대아·대원(매년) | 같음 |
| 규제 여유 패널 | BIS 음수 0건 · 분기 최저 유동성 100% 미만 청주 2024(96.25)·참 2025(97.57) · 2024 예대율 스타 104.68·한국투자 101.56·대신 100.62 | 같음 |
| 민국 2025 | 54.0점, 34위, ROA △0.54% | 같음 |

2023: 77곳, 평균 50.00, 표준편차 17.06, 범위 13.97~93.40. 2024: 77곳, 평균 50.00, 표준편차 17.62, 범위 18.90~95.40. 설계서에는 2023·2024 요약 수치가 없어 대조하지 못했다(적자 수·보류·패널만 대조함).

**불일치: 없음.** 차이가 나는 곳은 아래 세 군데이고, 모두 결과에는 영향이 없다.

1. **RULE_VERSION:** 요청대로 `fsb-yunho-v0.2`를 썼다. 설계서와 참조 코드는 `savings-yunho-v0.2`를 쓰므로 통합할 때 두 이름 중 하나로 맞춰야 한다.
2. **결측 처리가 설계서보다 엄격하다:** 설계서 `저축_DB_항목매핑`은 대손충당금환입(A24D0)과 지급준비예치금(A135)이 없으면 0으로 차감하라고 적었다. 이 구현은 0을 넣지 않고 해당 지표를 NULL로 두며, 이유를 기록하고 상태를 `held`로 바꾼다. 실제 DB에는 두 계정이 79개사·4개 시점 모두 있어서 결과는 같다.
3. **판정 단어를 피하려고 화면 이름을 바꿨다:** 금지어 '위험'이 감독 공시명에 들어 있어 두 표시 지표의 이름을 바꿨다. 손실위험도가중여신비율은 `손실가중 여신비율(참고, SE019·A)`, 위험조정 금리차는 `대손비용 차감 금리차(계산값)`로 적는다. 계산은 그대로다. 공식 명칭을 그대로 보여 줄지는 팀이 정해야 한다.

## 매핑 결과 (`bank_mapping_v1.json`)

- 79↔79, 1:1, 79곳 모두 verified, 사람 검토가 필요한 항목은 0건이다.
- 이름 규칙: 정규화 이름이 같은 경우 66곳, 로마자를 한글 자모 이름으로 읽은 경우 11곳(SBI→에스비아이, KB, NH, IBK, BNK, OK, OSB, DB, DH, JT, JT친애), 검토한 별칭표 2곳(키움YES→키움예스, 라인→더블).
- 2차 신호는 같은 연도 총자산 차이 2% 이내이며, 3개년 중 2개년 이상이면 통과로 봤다. 78곳은 3개년 모두 이 범위 안에 있다. **인성 2024만 17.2% 차이**가 나서 중앙회 입력값을 확인해야 한다. 2023·2025는 차이가 0.002% 이하라 매핑은 확정했다.
- 이름 규칙으로 찾지 못하면 짐작으로 붙이지 않고 `review`에 남긴다. verified 매핑이 없는 회사는 예대율 패널을 NULL로 두고 이유를 기록한다.

## 출력 스키마 (3NF 적재 제안, `to_tables()`가 그대로 만든다)

**bank_score_rules** (PK `rule_version, component`): `rule_version, component, kind(scored|display_only|reg_margin), area, area_label, area_weight, weight, label, higher_is_better, unit, formula` — 17행(점수 지표 9, 표시 지표 5, 패널 3. 영역은 area·area_weight 열).

**bank_scores** (PK `bank_code, fiscal_year`; FK `bank_code` → fisis_companies.finance_cd): `rule_version, fsb_corp_code, status(scored|withheld|held), status_reason, score, rank, n_scored, deficit, area_profitability, area_asset_quality, area_capital, area_liquidity, total_assets_won, loan_won, loan_ratio, bis_floor` — 237행.

**bank_score_components** (PK `bank_code, fiscal_year, component`; FK `component` → bank_score_rules): `kind, value, percentile, display_text, missing_reason` — 237 × 14행. percentile은 점수 지표에만 있고, 비교 보류 회사는 percentile이 NULL이다.

**bank_reg_margin** (PK `bank_code, fiscal_year, item`): `item(bis_margin|liq_margin|ldr_margin), value, basis_item(bis|liq_q_min|ldr), basis_value, floor, display_text, missing_reason` — 237 × 3행.

- `display_text`는 음수에 △를 붙인다(예: `△0.54%`). '위반'·'위험'은 출력 문자열 어디에도 없다(테스트로 확인).
- `fsb_corp_code`는 bank_scores에 두었다. 정규화를 엄격하게 하려면 `bank_mapping(bank_code → fsb_corp_code)` 테이블로 분리할 수 있다.
- `compute()`의 행에는 위 내용 외에 `percentiles`, `areas`, `display`, `reg_margin`(bis·bis_floor·liq_q_min·ldr·ldr_reason 포함), `liq_quarters`, `display_text`가 dict로 들어 있다.

## 남은 확인 사항

- RULE_VERSION 이름 통일(`fsb-` 또는 `savings-`).
- 표시 지표 두 개의 공식 명칭을 그대로 쓸지(금지어 규칙과 충돌함).
- 인성 2024 중앙회 총자산 17% 차이.
- 예대율 규제는 대출 1,000억원 이상 회사에 적용된다. 패널에는 적용 대상 여부를 계산하지 않았다(대출 정의가 확인되지 않아 문구로만 적음).
- 설계서에 남은 결정(1조원 집단 분리, 30% 기준 승인, BIS 최저기준 조문)은 코드 `RULES`에서 바꿀 수 있다. 집단 분리는 구현하지 않았다(`group_split_1t=False`).
