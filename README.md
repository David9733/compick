<img width="1344" alt="COMPICK" src="docs/images/banner.png" />

# COMPICK

금융권 취업준비생을 위한 재무와 고용 공시 데이터 분석 기반 기업 비교 서비스

---

## 📋 프로젝트 개요

| 항목 | 내용 |
|------|------|
| **진행 기간** | 2026.10 ~ 2026.11 (3주) |
| **팀원** | 5명 |
| **담당 역할** | 분석 질문 설계, 질문 6~11 분석, DB 설계와 품질 검증 |
| **핵심 기술** | Python, pandas, NumPy, SQL(DuckDB), PostgreSQL(Supabase), Streamlit, JavaScript |
| **데이터** | 핀테크와 금융IT 34사, 저축은행 79곳, 2023~2025 공시, FISIS 원자료 146,940행 |
| **배포 링크** | [바로가기](https://compick-service.vercel.app/) |

---

## 🕵️ 팀원 소개

<table align="center">
  <tbody>
    <tr>
      <td align="center"><img src="docs/images/team/won_seungyeon.png" width="100px;" alt="원승연"/><br /><sub><b>원승연</b></sub></td>
      <td align="center"><img src="docs/images/team/jo_yunho.png" width="100px;" alt="조윤호"/><br /><sub><b>조윤호</b></sub></td>
      <td align="center"><img src="docs/images/team/lee_siwook.png" width="100px;" alt="이시욱"/><br /><sub><b>이시욱</b></sub></td>
      <td align="center"><img src="docs/images/team/no_gyujin.png" width="100px;" alt="노규진"/><br /><sub><b>노규진</b></sub></td>
      <td align="center"><img src="docs/images/team/kim_seongyong.png" width="100px;" alt="김성용"/><br /><sub><b>김성용</b></sub></td>
    </tr>
  </tbody>
</table>

---

## 🎯 프로젝트 목적

"면접이 겹친 두 회사, 감이 아니라 공시 숫자로 고른다."

금융권 중소와 중견 회사는 재무, 연봉, 근속을 같은 기준으로 비교할 곳이 없어, 구직자가 감으로 회사를 고르는 문제에서 출발했습니다.<br>
흩어진 공시(DART, 저축은행중앙회, 금감원 FISIS, 국민연금)를 결측 사유와 출처까지 DB로 정리하고, **"취업준비생이 회사를 볼 때 궁금한 질문" 11개**를 데이터로 검증했습니다.<br>
검증된 결론만 서비스 화면의 「숫자 읽는 법」, 「비슷한 회사」, 「금융 데이터 분석」으로 옮겼습니다.

| 구분 | 내용 |
|------|------|
| **기존 방식** | 회사별 공시를 따로 찾아 읽고, 부채비율과 평균급여 같은 숫자 하나로 좋고 나쁨을 판단 |
| **본 서비스** | 113곳의 공시를 같은 기준으로 정리하고, 내가 정한 중요도로 점수와 순위를 계산해 두 회사를 비교 |
| **분석 결과 반영** | 숫자를 읽을 때 함께 봐야 할 지표와 함정(정산금, 이익-현금 차이, 규모 효과)을 화면에서 안내 |

---

## 🔄 분석 프로세스

프로젝트 전체는 **CRISP-DM**, 데이터를 직접 다루는 부분은 **KDD** 순서로 진행했습니다.<br>
표본이 작아(핀테크 34곳, 연 3개 시점) 예측 모델링 대신 **설명과 비교 중심**의 분석을 택했습니다.

| 단계 | 한 일 |
|------|------|
| **1. 비즈니스 이해** | 취업준비생이 회사를 볼 때 궁금한 질문 11개 정의 |
| **2. 데이터 이해 (Selection)** | 질문별로 필요한 테이블, 컬럼, 기간을 고르고, 기간이 맞지 않는 질문은 분석 불가로 판정 |
| **3. 데이터 준비 (Preprocessing, Transformation)** | 결측, 면제, 자본잠식 확인, NULL은 채우지 않고 제외 회사 수 기록, 비율, 증감률, 로그 변환 |
| **4. 분석 (Data Mining)** | 비모수 검정, 순열검정, Spearman 상관, 단순 회귀, PCA + k-means, TF-IDF 텍스트 유사도 |
| **5. 평가 (Interpretation)** | 민감도 분석(한 곳씩 제외), 무작위 기준 비교, 상관을 인과로 쓰지 않았는지 검토 |
| **6. 배포** | 결론을 *사실 → 인사이트 → 취업준비생 행동* 문장으로 바꿔 서비스 화면에 반영 |

**분석 원칙**: 지표 하나로 좋다/나쁘다 판단하지 않기, 상관을 인과로 말하지 않기, 결측은 채우지 않기, **결과를 보기 전에 검정 규칙(시드, 보정, 군집 인정 기준)을 먼저 고정**

**분석법 선택 이유**: 표본(핀테크 34곳, 저축은행 79곳, 연 3개 시점)과 데이터 성격에 맞는 방법만 골랐습니다.

| 분석 방법 | 사용 | 이유 | 적용 질문 |
|---|:---:|---|---|
| 비교, 검정 | ✅ | 그룹이 작아 정규분포 가정 대신 비모수 검정(Mann-Whitney U, Kruskal-Wallis)과 순열검정 | 1, 10 |
| 상관 | ✅ | 표본이 작고 이상값이 있어 Pearson 대신 Spearman 순위상관 | 2, 5, 6, 10 |
| 회귀 | △ | 설명변수 1~2개의 단순 회귀만, 회사 간 차이로 해석하고 인과로 읽지 않음 | 6, 10 |
| 군집, 차원축소 | ✅ | PCA로 요약 후 k-means, 값을 섞은 무작위 자료와 비교해 통과할 때만 인정 | 7, 8 |
| 시계열 | △ | 연간 3개 시점이라 ARIMA 같은 모형은 불가, 방향과 변화량 기술만 | 4, 9 |
| 텍스트 | △ | 사업보고서 본문 TF-IDF 유사도, 참고용 분류로만 사용 | 11 |
| 생존 분석 | ❌ | 폐업, 퇴사 같은 사건 시점 자료가 없음 | - |

---

## 📊 데이터

| 데이터 | 출처 | 규모 | 내용 |
|------|------|------|------|
| 핀테크와 금융IT의 재무, 고용 | [Open DART](https://opendart.fss.or.kr/) | 34사 × 3개년 | 재무제표(별도), 직원 수, 평균급여, 근속 |
| 저축은행 결산공시 | [저축은행중앙회](https://www.fsb.or.kr/) | 79곳 × 3개년 (237행) | 총자산, 여수신, BIS비율, 고정이하여신비율 등 |
| 저축은행 계정별 원자료 | [금감원 FISIS](https://fisis.fss.or.kr/) | 146,940행 | 통계표 9종(자산, 부채, 손익 등) |
| 국민연금 가입 사업장 | [공공데이터포털](https://www.data.go.kr/) | 34사 × 12개월 | 취득, 상실, 순증가율 |

DuckDB 3개에 **3정규형 원본 + 화면용 비정규화 테이블(`app_*`)** 로 적재했고, 배포판은 같은 테이블을 Supabase(PostgreSQL)로 이관했습니다.

---

## 🔍 핵심 분석 내용

> **직접 분석한 질문 (6~11)**

### 1. 평균급여는 근속이나 규모로 짐작하기 어렵다 (질문 6)

평균급여가 평균근속, 직원 수, 정규직 비율과 함께 움직이는지 봤습니다.

📚 근거: [Brown & Medoff (1989)](https://doi.org/10.1086/261642) 규모와 임금, [Topel (1991)](https://doi.org/10.1086/261744) 근속과 임금

| 평균급여와의 관계 (34곳) | Spearman ρ | Holm 보정 p | 95% 구간 |
|---|---:|---:|---|
| 평균근속 | +0.36 | 0.103 | +0.01 ~ +0.65 |
| 직원 수 | +0.11 | 1.000 | −0.27 ~ +0.47 |
| 정규직 비율 | +0.11 | 1.000 | −0.26 ~ +0.46 |

- 평균근속을 넣은 회귀의 R²는 0.27, 급여 차이의 대부분은 근속으로 설명되지 않음
- 평균근속이 4.7년으로 같은 두 회사의 평균급여는 **3,600만 원 vs 8,100만 원**
- → 화면: *"평균급여는 전 직원 평균이에요. 직무별 처우는 채용 공고와 면접에서 확인하세요"*

### 2. 유형으로 묶이지 않는다는 것도 결과다 (질문 7, 8)

재무지표 6개(핀테크)와 영업 지표(저축은행)로 PCA + k-means 군집을 시도했습니다.

📚 근거: [Gupta & Huefner (1972)](https://doi.org/10.2307/2490219) 재무비율 군집, [Roengpitya, Tarashev & Tsatsaronis (2014), BIS](https://www.bis.org/publ/qtrpdf/r_qt1412g.htm) 은행 사업모델 군집

- 인정 기준을 먼저 고정: 모든 묶음 5곳 이상 + 실루엣 > 값을 섞은 자료의 95% + 부트스트랩 Jaccard ≥ 0.6 + 시드 3개 통과
- 핀테크 **k=2~7 모두 무작위 기준 미달**, 차이의 58.9%가 수익성과 재무안정성 한 축에 모임
- 저축은행도 영업 방식 유형은 없고, 차이는 **규모를 따라 연속적**
- → 경계가 실제보다 뚜렷해 보이지 않도록 **유형 이름을 화면에 쓰지 않기로 결정**

### 3. 저축은행 건전성은 비슷한 규모끼리 봐야 한다 (질문 10)

은행 규모(총자산 4분위)에 따라 건전성 지표 분포가 다른지 봤습니다.

📚 근거: [Louzis, Vouldis & Metaxas (2012)](https://doi.org/10.1016/j.jbankfin.2011.10.012) 부실채권의 은행별 요인

| 지표 (은행별 3년 평균) | 소형 | 중소형 | 중대형 | 대형 | Spearman ρ |
|---|---:|---:|---:|---:|---:|
| 고정이하여신비율 | 12.58% | 9.98% | 8.94% | 8.76% | −0.36 |
| 연체율 | 8.86% | 8.29% | 7.32% | 6.86% | −0.33 |

- Kruskal-Wallis p ≤ 0.01, ε² 0.14~0.17, 3개 연도 모두 같은 방향
- → 화면: *"업권 전체 평균보다 비슷한 규모 은행끼리 비교해 보세요"* (규모별 중앙값 함께 표시)

### 4. 사업보고서 텍스트로 비슷한 회사 찾기 (질문 11)

34곳 사업보고서 「사업의 내용」 본문을 TF-IDF → LSA → k-means로 묶었습니다.

📚 근거: [Hoberg & Phillips (2016)](https://doi.org/10.1086/688176) 텍스트 유사도 기반 기업 네트워크

- 표준산업분류가 달라도 같은 사업이면 함께 묶이도록 텍스트 기반으로 분류
- 결제와 송금, 신용정보와 평가, 보안과 인증, VAN과 결제 인프라, 금융 솔루션, 금융 데이터 중계 **6개 참고용 유형**
- → 화면: 기업 상세의 「사업 설명이 비슷한 회사」

> **팀원이 분석한 질문 (1~5)**: 질문 설계와 결론 검토에 참여

### 5. 부채비율이 높다고 같은 회사가 아니다 (질문 1)

고객 정산금을 맡아 두는 결제, PG 회사와 아닌 회사의 2025년 부채비율 분포를 비교했습니다.

📚 근거: [Frank & Goyal (2009)](https://doi.org/10.1111/j.1755-053X.2009.01026.x) 업종과 부채비율, [Mann & Whitney (1947)](https://doi.org/10.1214/aoms/1177730491) 비모수 검정

- 정산금 주의 표시 14곳 vs 표시 없음 19곳, 회사당 1행 (자본잠식 1곳 제외)
- 중앙값 **126.8% vs 28.3%**, Mann-Whitney U=218, 양측 순열검정 10만 회 **p≈0.0014**, 순위 효과크기 0.64
- 표시는 업종 규칙으로 붙인 것이라 "정산금 때문에 높다"는 **인과 결론은 내리지 않음**
- → 화면: *"부채비율을 비교하기 전에 고객 정산금 등 부채의 구성을 먼저 확인하세요"*

### 6. 매출이 늘어도 이익은 따로 움직인다 (질문 4, 5)

3개년 매출과 영업이익의 방향 조합과 순이익-영업활동현금흐름의 부호 조합을 봤습니다.

📚 근거: [Dechow (1994)](https://doi.org/10.1016/0165-4101(94)90016-7) 이익과 현금흐름, [Sloan (1996)](https://www.jstor.org/stable/248290) 발생액의 지속성

- 매출 2년 연속 증가 19곳 중 영업이익도 연속 증가한 곳은 **14곳**
- 2025년 순이익 흑자 29곳 중 **3곳은 영업현금흐름이 음수** (이니텍, 갤럭시아머니트리, 라피치)
- 순이익-영업CF Spearman ρ 0.49~0.76: 같이 움직이지만 회사별로는 일치하지 않음
- → 화면: *"매출과 영업이익은 3년 흐름을, 순이익과 영업현금흐름은 함께 보세요"*

### 📈 분석 결과가 반영된 화면 (한국기업평가 예시)

| 기업 분석 보고서: 3개년 매출액과 영업이익 | 이익과 현금이 함께 움직이나요? (34곳 산점도) |
|:---:|:---:|
| <img src="docs/images/charts/chart_report_finance.png" width="440" alt="매출액과 영업이익"/> | <img src="docs/images/charts/chart_profit_cash.png" width="440" alt="이익과 현금 산점도"/> |
| **3개년 흐름: 순이익률과 영업현금흐름률** | **영업이익 변화 분해: 매출 규모 효과와 이익률 효과** |
| <img src="docs/images/charts/chart_three_year.png" width="440" alt="3개년 흐름"/> | <img src="docs/images/charts/chart_op_change.png" width="440" alt="영업이익 변화 분해"/> |

- 매출, 영업이익의 **3년 흐름**을 같이 보여 주고(질문 4), 순이익과 영업현금흐름의 **차이**를 산점도와 추이로 보여 줍니다(질문 5).
- 영업이익 변화(+10.4억 원)를 **매출 규모 효과 +2.4억 원**과 **이익률 효과 +8.0억 원**으로 나눠, 이익이 왜 늘었는지 읽게 합니다.

<details>
<summary>분석 질문 11개 전체 보기</summary>

| # | 질문 | 분석 | 결론 | 담당 | 근거 논문 |
|---|---|---|---|---|---|
| 1 | 정산금을 맡는 회사의 부채비율이 다른가? | Mann-Whitney U, 순열검정 | 분포 차이 뚜렷, 인과 단정 불가 | 팀원 | [Frank & Goyal (2009)](https://doi.org/10.1111/j.1755-053X.2009.01026.x), [Mann & Whitney (1947)](https://doi.org/10.1214/aoms/1177730491) |
| 2 | 성장하는 회사가 실제로 사람을 뽑나? | Spearman | 매출과 국민연금 기간 불일치로 **분석 불가** | 팀원 | [Haltiwanger, Jarmin & Miranda (2013)](https://doi.org/10.1162/REST_a_00288) |
| 3 | 국민연금 취득률과 상실률로 인력 흐름을 구분할 수 있나? | 규칙 기반 분류 + 민감도 | 실제 입사와 퇴사를 알 수 없어 서비스 미사용 | 팀원 | [Burgess, Lane & Stevens (2000)](https://doi.org/10.1086/209967) |
| 4 | 매출과 영업이익은 같은 방향이었나? | 추세 방향 교차표 | 연속 증가 19곳 중 14곳 | 팀원 | [Dechow (1994)](https://doi.org/10.1016/0165-4101(94)90016-7) |
| 5 | 이익과 영업현금흐름은 얼마나 다른가? | 부호 조합, Spearman | 흑자 29곳 중 3곳 CF 음수 | 팀원 | [Sloan (1996)](https://www.jstor.org/stable/248290), [Dechow (1994)](https://doi.org/10.1016/0165-4101(94)90016-7) |
| 6 | 평균급여는 근속, 규모와 함께 움직이나? | Spearman, 회귀, Holm 보정 | 근속과 약한 경향, 규모와 관계 없음 | 본인 | [Brown & Medoff (1989)](https://doi.org/10.1086/261642), [Topel (1991)](https://doi.org/10.1086/261744) |
| 7 | 재무 구조로 핀테크 유형이 나뉘나? | PCA + k-means | 유형 없음 | 본인 | [Gupta & Huefner (1972)](https://doi.org/10.2307/2490219) |
| 8 | 저축은행 영업 방식 유형이 있나? | PCA + k-means, Jaccard | 유형 없음, 규모 따라 연속 | 본인 | [Roengpitya, Tarashev & Tsatsaronis (2014), BIS](https://www.bis.org/publ/qtrpdf/r_qt1412g.htm) |
| 9 | 저축은행 인력과 점포는 어떻게 변했나? | 추세, 부호 뒤집기 순열검정 | 집계 기준 불명확으로 미사용 | 본인 | - |
| 10 | 은행 규모별 건전성이 다른가? | Kruskal-Wallis, 회귀 | 작은 은행일수록 고정이하여신 높음 | 본인 | [Louzis, Vouldis & Metaxas (2012)](https://doi.org/10.1016/j.jbankfin.2011.10.012) |
| 11 | 사업 설명이 비슷한 회사는? | TF-IDF, LSA, k-means | 참고용 유형 6개 | 본인 | [Hoberg & Phillips (2016)](https://doi.org/10.1086/688176) |

질문별 KDD 기록과 재현 스크립트: [`analysis/`](analysis/), [analysis.md](analysis/analysis.md), [scripts](analysis/scripts), [outputs](analysis/outputs)

</details>

### 🎬 시연 영상

**내 기준 정하기 → 기업 TOP 3**

<img width="880" alt="내 기준 정하기" src="docs/demo/demo_criteria.gif" />

**두 회사 비교 → 숫자 읽는 법 (분석 결과 반영)**

<img width="880" alt="두 회사 비교와 숫자 읽는 법" src="docs/demo/demo_compare_flow.gif" />

**기업 분석 보고서 → 금융 데이터 분석**

<img width="880" alt="보고서와 금융 데이터 분석" src="docs/demo/demo_report_flow.gif" />

---

## 🗄️ 데이터 수집과 DB 설계

```mermaid
flowchart LR
    A[DART, 중앙회<br/>FISIS, 국민연금] --> B[정제<br/>계정 매핑, 상태 판정, 원문 대조]
    B --> C[(DuckDB 3개<br/>3정규형 원본 + app_*)]
    C --> D[분석 질문 1~11]
    C --> E[점수, 리포트, 화면]
    C -.이관.-> F[(Supabase<br/>배포판)]
```

- **결측은 채우지 않고 이유를 저장**: 값마다 상태 코드(`observed`, `not_confirmed`, `exempt`, `presumed_exempt`, `capital_impaired`)를 두고 화면에 "공시 면제", "계산 불가(자본잠식)"처럼 이유를 그대로 표시
- **원본은 정규화, 화면은 비정규화**: 3정규형 원본(PK, FK) + 조인 없이 읽는 `app_*` 테이블, 정의 뷰 `v_app_*`와 행 단위로 다르면 적재 거부
- **숫자 정확성 검증**: 표본 12개사 화면과 리포트 숫자 **636/636 원문 일치**, 결측 처리 3층(DB, 계산, 화면) 검증 PASS
- **테스트**: 테스트케이스 43건 작성(FAIL 18건, BLOCK 6건 발견), 화면 개선 요청 65건 반영, 사용자 흐름 테스트 80건 PASS, 자동 회귀 테스트 487개 PASS
- **배포 이관 검증**: DuckDB → Supabase 이관 후 표마다 행 수 대조, 화면용 자료 JSON이 **바이트 단위로 동일**한지 확인

<details>
<summary>SQL 예시: 점수 순위를 정렬하면 점수가 없는(NULL) 회사가 1등이 된다?</summary>

비전공 팀원에게 "왜 정렬 SQL에 `NULLS LAST`를 꼭 붙여야 하는지" 설명할 때 쓴 예시입니다. 핀테크 34곳 중 2곳(이니텍, 머니무브)은 자료가 부족해 회사 점수가 보류(NULL)됩니다.

```sql
-- ① 점수 높은 순으로 정렬 (PostgreSQL은 내림차순에서 NULL을 맨 위에 둠)
SELECT name, company_score
FROM app_company_card
ORDER BY company_score DESC;
-- 결과: 머니무브(NULL), 이니텍(NULL), 이크레더블 82.3, 서울평가정보 78.8 ...  → 점수 없는 회사가 1, 2등

-- ② NULL을 맨 뒤로 보내고, 동점이면 이름순
SELECT name, company_score
FROM app_company_card
ORDER BY company_score DESC NULLS LAST, name;
-- 결과: 이크레더블 82.3, 서울평가정보 78.8, 한국기업평가 78.5, 인지소프트 76.0 ...
```

DuckDB는 기본으로 NULL을 뒤로 보내지만 PostgreSQL은 내림차순에서 NULL을 맨 위에 둡니다. 실제로 같은 데이터에서 ①은 DuckDB와 PostgreSQL의 결과가 달랐습니다. 그래서 DB 종류와 상관없이 같은 순위가 나오도록 정렬마다 `NULLS LAST`를 명시했습니다.

</details>

---

## ⚠️ 데이터 한계와 해석 주의

- **국민연금 상실률은 퇴사율이 아닙니다**: 사업장 단위 가입자 기준이라 실제 입사, 퇴사와 다르고 1개월 시차가 있으며 상실에는 납부예외도 포함됩니다.
- **공시 평균급여는 신입 연봉이 아닙니다**: 임원 보수와 직무 구성이 섞인 전 직원 1인 평균입니다. 저축은행 급여는 국민연금 기준 추정치입니다.
- **저축은행 결산공시는 미검증 값입니다**: 각 은행이 직접 입력한 값으로 금감원, 중앙회의 검증값이 아닙니다. 저축은행 점수는 금감원 FISIS 원자료로 계산했습니다.
- **일반화하지 않습니다**: 핀테크 34곳은 팀이 고른 상장사 목록이라 업계 전체를 대표하지 않으며, 모든 결과는 탐색적 비교이고 상관을 인과로 해석하지 않습니다.
- **점수는 판정이 아닙니다**: 같은 업권 안 상대 위치이며 좋은 회사 판정이나 실적, 부도 예측이 아닙니다.

---

## 🛠️ 기술 스택 및 선택 이유

| 기술 | 버전 | 선택 이유 |
|------|------|-----------|
| **Python** | 3.12 | 수집, 정제, 점수 계산, 분석, 서버를 한 언어로 구성 |
| **pandas, NumPy** | - | 순열검정, 부트스트랩 구간, PCA, k-means, TF-IDF를 직접 구현해 각 단계를 검증 가능하게 유지 |
| **DuckDB** | 2.0.0 | 서버 없이 파일 하나로 분석 DB를 배포, 표준 SQL이라 PostgreSQL로 그대로 이관 가능<br>분석 시 `read_only`로 열고 실행 전후 SHA-256 비교로 원본 변경 차단 |
| **PostgreSQL (Supabase)** | - | 배포판 DB. 분석 DB 3개를 스키마 3개로 이관, 회원 테이블은 RLS로 공개 API 차단 |
| **Streamlit** | 1.64.0 | HTML/JS 화면을 컴포넌트로 품어 로컬에서 한 번에 실행 |
| **JavaScript** | - | 개인 중요도 점수와 업권별 순위를 브라우저에서 즉시 재계산 |

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-FFF000?style=for-the-badge&logo=duckdb&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black)

---

## 🔧 트러블슈팅 / 개선 경험

### 데이터 수집과 정제

- **AI와 협업하기 위한 컬럼 설계** : 손으로 코딩하면 컬럼 이름을 마음대로 지어도 되지만, 바이브 코딩(AI가 코드 작성)에서는 이름이 다르면 AI가 엉뚱한 값을 연결할 위험이 있었습니다. DB 컬럼명을 **OpenAPI 가이드의 응답 키와 똑같이** 맞추고, 작업을 맡길 때 OpenAPI 가이드와 참고자료를 함께 넘겼습니다. 그 결과 비어 있던 값이 상당수 채워졌고, 그래도 들어오지 않은 직원 수는 사업보고서 원문에서 직접 찾았습니다. 남은 결측이 합당한지는 금융 도메인 지식이 있는 팀원과 하나씩 논의해 판단했습니다. AI와 일할 때는 **이름 규칙과 근거 자료를 먼저 맞춰 주는 것**이 결과 품질을 좌우한다는 것을 배웠습니다.

- **원문끼리 숫자가 다름** : 같은 항목인데 공시마다 값이 달랐습니다(로지시스 평균근속 DART API 6.39년 vs 원문 합계행 4.7년, 대아저축은행 2024 ROE −224.28% vs 다음 해 공시 −22.42%). 그해 공시 → 감사받은 재무제표 본문 → 원문 합계행 순으로 채택 규칙을 정하고 채택 근거를 함께 저장했습니다. 데이터 출처가 여러 개일 때는 값보다 **어떤 값을 믿을지의 규칙**을 먼저 정해야 한다는 것을 배웠습니다.

- **DB 테스트로 찾은 결측 (정규직 수 4곳)** : DB 테스트케이스(정규직, 계약직 인원과 평균근속 null 확인)를 작성해 점검하던 중, API 응답에서 정규직 수가 비어 있지만 사업보고서 원문에는 값이 있는 회사를 발견하고 DART 원문 보완을 요청했습니다. 결측이 "원래 없는 값"인지 "수집 누락"인지 원문으로 판단해 4곳을 원문 합계행으로 보완(→ 0곳)하고, 원문도 '-'인 계약직 3곳은 결측을 유지했습니다. 결측은 채울지 말지보다 **왜 비었는지**를 먼저 확인해야 한다는 것을 확인했습니다.

- **국민연금 사업장과 회사 불일치** : 국민연금 사업장 단위가 회사 전체와 맞지 않아 상실률이 비정상적으로 나오는 회사가 있었습니다. 가입자 50명 미만이거나 가입자÷직원 비율이 0.8~1.2 밖이면 상실률을 표시하지 않도록 규칙을 두었습니다.

### 품질 검증과 피드백

- **테스트 관리 표로 문제를 찾고 수정 요청** : 테스트케이스 43건을 직접 작성해 DB(정규화, 비정규화 구조와 결측), 화면 작동 오류, 사용자 불편(브라우저와 페이지 안 뒤로가기, 버튼 클릭 후 스크롤 위치 등)을 점검했고 FAIL 18건, BLOCK 6건을 찾아 수정을 요청했습니다. 화면 개선 요청 65건은 모두 반영(PASS)됐습니다. 분석 결과뿐 아니라 **사용자가 그 숫자를 보는 화면까지 검증**해야 분석이 제대로 전달된다는 것을 배웠습니다.

### 분석 설계

- **같은 은행이 세 번 들어간 검정** : 저축은행 237행(79곳 × 3년)을 독립 표본으로 검정했더니 p값이 실제보다 작게 나왔습니다. 은행별 3년 평균(79곳)을 주 결과로 바꾸고, 연도별 상관으로 방향만 확인했습니다. 패널 데이터에서는 **분석 단위가 무엇인지**부터 정해야 한다는 것을 배웠습니다.

- **계열사끼리 텍스트 유사도가 비정상적으로 높음** : 사업보고서 군집에서 한 묶음에 18곳이 몰리고 이크레더블–한국기업평가 유사도가 0.78이었습니다. 모회사 보고서가 자회사 사업 설명을 통째로 포함(공유 문장 99%)한 것이 원인이라, 긴 문서에서만 공유 문장을 제거해 가장 큰 묶음 7곳, 유사도 0.43으로 바로잡았습니다.

- **폐기하고 다시 한 군집 분석** : 저축은행 유형 분석(질문 8)의 1, 2차 결과는 변수를 임의로 제외한 설계 문제가 지적돼 폐기하고, 인정 기준(묶음 크기와 무작위 기준과 부트스트랩 안정성)을 먼저 고정한 뒤 처음부터 다시 했습니다. 그 결과 "유형 없음"이 나왔고, 이름을 붙이지 않는 쪽을 택했습니다. 결론이 안 나오는 것도 결과로 기록해야 과장 없는 분석이 된다는 것을 배웠습니다.

### 배포

- **Streamlit은 Vercel에서 실행 불가** : 상시 서버가 필요한 Streamlit 대신 화면은 정적 파일, 서버 일은 Python 서버리스 함수(`api/index.py`)로 나누고, 분석 DB는 Supabase로 이관해 같은 코드가 환경변수 하나로 DuckDB/PostgreSQL을 고르게 했습니다.

- **이관 후 숫자가 미세하게 달라짐** : Supabase 풀러가 실수를 유효숫자 15자리로 보내 DuckDB 결과와 마지막 자릿수가 달랐습니다. `extra_float_digits=3`으로 전체 자릿수를 받게 해 화면 자료가 바이트 단위로 같아졌습니다. 이관 검증은 행 수뿐 아니라 **최종 산출물 비교**까지 해야 한다는 것을 확인했습니다.

- **첫 요청에서 간헐적 `UndefinedTable`** : 트랜잭션 풀러가 질의마다 다른 DB 연결을 써서 스키마 설정이 사라졌습니다. 분석 DB 읽기는 세션 풀러로 접속하도록 바꿔 해결했습니다.

---

## 🚀 실행 방법

### 배포 사이트

👉 https://compick-service.vercel.app/ (설치 없이 바로 사용)

### 로컬 실행

```bash
git clone https://github.com/David9733/compick.git
cd compick

# 처음 실행 시 가상환경과 패키지를 자동 설치하고 브라우저를 엽니다 (Windows: START_WINDOWS.bat)
python launcher.py

# 분석 재현 (예: 질문 1)
python analysis/scripts/q1_settlement.py --root .
```

환경변수 설정 (`.env.example` → `.env`, 없어도 챗봇과 실시간 길찾기 외 모든 기능 동작)
```
GEMINI_API_KEY=your_gemini_api_key          # 챗봇
KAKAO_REST_API_KEY=your_kakao_rest_api_key  # 출퇴근 길찾기
DATABASE_URL=your_supabase_postgres_url     # 배포판만
SESSION_SECRET=your_random_32_chars         # 배포판만
COMPICK_DATA_SOURCE=supabase                # 배포판만
```

---

## 🌱 향후 개선 계획

- [ ] 원문 대조를 표본 12개사에서 113곳 전체로 확대
- [ ] 매년 새 공시를 수집하고 적재하는 DB 자동 갱신
- [ ] 국민연금 자료가 쌓이면 매출 성장 × 인력 순증가 같은 기간 재분석 (질문 2)
- [ ] 취업준비생 대상 사용성 테스트로 "고른 이유의 공시 근거 수" 측정

---

## 📎 참고자료

<details>
<summary>ERD 보기 (DuckDB 3개, SQLite 2개)</summary>

#### 1. 핀테크 DB (DuckDB)

**회사, 재무지표, 출처**
<img alt="핀테크 회사 재무지표 출처" src="docs/images/erd_01.png" />

**점수와 경고**
<img alt="핀테크 점수 경고" src="docs/images/erd_02.png" />

**직원과 국민연금**
<img alt="핀테크 직원 국민연금" src="docs/images/erd_03.png" />

#### 2. 저축은행 중앙회 DB (DuckDB)

**공시, 지표, 본점 주소**
<img alt="저축은행 공시 지표 본점 주소" src="docs/images/erd_04.png" />

**저축은행 점수 v0.2**
<img alt="저축은행 점수" src="docs/images/erd_05.png" />

**고용과 급여 점수**
<img alt="저축은행 고용 급여 점수" src="docs/images/erd_06.png" />

#### 3. 저축은행 FISIS DB (DuckDB)

<img alt="FISIS 전체" src="docs/images/erd_07.png" />

#### 4. 회원, 커뮤니티 DB (SQLite)

**회원, 로그인, 복구, 퀴즈**
<img alt="회원 로그인 복구 퀴즈" src="docs/images/erd_08.png" />

**회원별 비교, 관심, 중요도**
<img alt="회원별 비교 관심 중요도" src="docs/images/erd_09.png" />

**커뮤니티 글, 댓글, 알림**
<img alt="커뮤니티 글 댓글 알림" src="docs/images/erd_10.png" />

#### 5. 출퇴근 캐시 DB (SQLite)

<img width="420" alt="출퇴근 캐시" src="docs/images/erd_11.png" />

</details>

<details>
<summary>점수 설계 보기</summary>

| 기준 | 핀테크와 금융IT 34사 | 저축은행 79곳 |
|---|---|---|
| 회사와 사업 | 7개 재무지표 E70 점수 가중합 (성장 15, 수익 31, 재무구조 31, 현금 23) | 9지표 중간순위 백분위 (수익 15, 건전성 40, 자본 30, 유동성 15) |
| 고용 | 정규직 비율 20, 근속 40, 국민연금 상실률 40 | H4 고용 참고점수 |
| 급여 | 공시 평균급여 백분위 | 국민연금 기준 추정 연봉 백분위 |
| 출퇴근 | 편도 30분 100점 → 90분 0점 | 같음 |

```text
개인 총점 = Σ(기준 점수 × 중요도) ÷ Σ(점수가 있는 기준의 중요도)
```

</details>

<details>
<summary>폴더 구조 보기</summary>

```text
compick/
├─ analysis/        데이터 분석 11개 질문: 기록, 재현 스크립트, 결과
├─ data_pipeline/   DART, 중앙회, FISIS, 국민연금 수집, 필터, 적재 코드
├─ db/              분석 DB (DuckDB 3개)
├─ backend/         점수, 리포트, 챗봇, 출퇴근, 커뮤니티, DB 어댑터
├─ frontend/        화면 (HTML/CSS/JS)
├─ api/             Vercel 서버 함수
├─ tools/           Supabase 이관, API 키 설정
├─ tests/           자동 테스트
└─ docs/            시연 GIF, 상세 문서, 팀 작업 기록
```

</details>

- [분석 기록 전체 (analysis.md)](analysis/analysis.md), [상세 문서](docs/PROJECT_DETAILS.md), [로컬 실행 가이드](docs/RUN_GUIDE.md)
