# 저축은행 FISIS 재수집 (2026-10-28)

요청: 설계 문서(「COMPICK 저축은행 전용 재무평가체계 상세설계보고서」 v0.1) 8장대로 FISIS에서 다시 받기.

## 무엇을 받았나

- 출처: 금융감독원 FISIS OpenAPI `statisticsInfoSearch`(상호저축은행 partDiv=E). 업무보고서 기반이며 국가승인통계가 아니다.
- 대상: 영업 중 저축은행 79개사. `companySearch` 263곳 중 이름에 [폐]가 없는 곳. 79곳이 아니면 수집을 멈춘다.
- 통계표 9개: SE003, SE004(재무상태표), SE006(손익, 연간 지표는 b칸 누계), SE008(여신건전성), SE010(수익성),
  SE011(유동성, 분기), SE017, SE018(자본적정성), SE019(자산건전성).
- 기간: 연간(Y) 202212~202512, SE011 분기(Q) 202303~202512 (12개 분기).
  2022년 말은 요청 범위 밖이지만 평균대출, 평균예수금((전년말 + 당년말) ÷ 2)을 2023년에 내려고 같이 받았다.
- 결과: 711번 호출, 실패 0번, 146,940행. 79곳 모두 표 9개와 모든 기준월이 있다(빠진 기간 0).

## 검증

| 검사 | 결과 |
|---|---|
| 설계서 8.3 검증 세트 (에스비아이 2025-12: ROA 0.80, 고정이하여신비율 6.13, 연체율 4.29, 충당금÷고정이하 82.2, BIS 19.39, 단순자기자본비율 15.40) | 6개 일치 → 그 6행 `status=verified` |
| ROA = 당기순이익 ÷ 총자산(평잔) | 79곳 × 2023~2025 = 237건 중 237건 일치 (±0.01%p) |
| 고정이하여신비율 = 고정이하분류여신 ÷ 총여신 | 237/237 |
| 연체율 = 연체금액 ÷ 총여신 | 237/237 |
| 단순자기자본비율 = 자기자본(BS) ÷ 총자산 | 237/237 |
| 숫자로 바뀌지 않는 칸 | 0 |
| 원응답, 로그, 결과 파일에 인증키 | 없음 (검사함) |

검증 세트 6행 말고는 `status=provisional`(원자료 그대로)이다. 10개 지표 계산과 점수는 아직 안 했다.

## 파일

- `compick_fsb_fisis_v1.duckdb`
  - 정규화 원본(3NF): `fisis_companies`(회사명), `fisis_lists`(표의 주기와 a/b 칸 뜻), `fisis_periods`(주기별 조회 구간),
    `fisis_accounts`(표×계정 → 계정명, 단위), `fisis_values`(회사×표×계정×기준월 → col_a, col_b 원문, status),
    `fisis_calls`(회사×표 호출 결과와 원응답 해시), `fisis_test_set`, `meta`(출처, 수집 시각, 주의사항).
    회사명, 계정명, 주기, 수집 시각은 한 곳에만 있다. 적재할 때 같은 키에 다른 값이 오면 거부한다.
  - 반정규화(화면, 분석용): `app_fisis_raw` = 설계서 8.2절 스키마로 펼친 실테이블 + `col_a_num`, `col_b_num`(숫자), `col_a_nm`, `col_b_nm`(칸 뜻).
    정의는 뷰 `v_app_fisis_raw`. 만들 때 8.2절 열이 수집 원자료와 한 행이라도 다르면 멈춘다(0행 차이 확인).
- `compick_fsb_fisis_v1.csv`: `app_fisis_raw`의 8.2절 열(+unit_b, unit_rule)을 그대로 CSV로 저장. UTF-8(BOM).

## 열 (8.2절)

finance_cd, finance_nm, list_no, account_cd, account_nm, term, base_month, col_a, col_b, unit, acquired_at, status
+ unit_b(col_b 단위), unit_rule(단위를 정한 근거).

- **단위 주의**: FISIS 응답에는 단위가 없다. 설계서 8.2(금액은 원, 비율은 %)대로 규칙으로 정했다. 계정명의 마지막 `_` 뒤를 보고 율·률·비율이면 %다(v2.3.0 수정: ROA·ROE는 %, `연체율_연체금액` 같은 비율 아래 금액 줄은 원). 수집본만 다시 매길 때는 `python3 collect_fisis_v1.py --relabel-units`(네트워크 없음).
  계정명에 율이나 비율이 있으면 %, 아니면 원이다. SE003, SE004의 col_b는 구성비(%), SE006의 col_b는 누계(원)다.
- **SE006 손익**: 연간(Y)으로 받아도 col_a는 4분기 당분기 값, col_b가 연간 누계다. 연간 지표는 col_b를 쓴다.
- 받지 못한 값은 행이 없다. 0이나 평균으로 채우지 않는다.

## 기존 저축은행 DB와의 관계

`compick_finance_fsb_3y.duckdb`(저축은행중앙회 결산공시 16항목)는 바꾸지 않았다. 회사 코드가 다르다(중앙회 fbNNN, FISIS 7자리).
10개 지표 계산, 두 DB 회사 매칭, 화면 반영은 팀이 정한 뒤 한다.

## 다시 받기

```bash
security add-generic-password -s FISIS_API_KEY -a compick -w   # 키는 키체인에만
python3 collect_fisis_v1.py                                      # raw/에 원응답 저장, 이어받기 됨
python3 build_fisis_db_v1.py fisis_collect_v1.json compick_fsb_fisis_v1.duckdb
python3 -m pytest test_fisis_v1.py                               # 가짜 응답 테스트 9개
```
