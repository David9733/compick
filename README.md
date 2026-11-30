# 🏢 COMPICK

**금융권 취업준비생을 위한 재무·고용 공시 데이터 분석 기반 기업 비교 서비스**

면접이 겹친 두 회사를 "감"이 아니라 **공시 숫자와 내 기준**으로 고르게 돕습니다.
DART·저축은행중앙회·금감원 FISIS·국민연금 공시를 DB로 정리하고, 회사·고용·급여·출퇴근 점수를 내가 정한 중요도로 합쳐 비교합니다.

**🔗 배포: [compick-service.vercel.app](https://compick-service.vercel.app)** &nbsp;·&nbsp; 팀 프로젝트(5인, 3주) &nbsp;·&nbsp; 담당: DB 설계, 결측 검증·보완, 데이터 분석

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-FFF000?style=flat-square&logo=duckdb&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/Supabase_Postgres-3FCF8E?style=flat-square&logo=supabase&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?style=flat-square&logo=pandas&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=flat-square&logo=javascript&logoColor=black)
![Vercel](https://img.shields.io/badge/Vercel-000000?style=flat-square&logo=vercel&logoColor=white)

---

## 🎬 시연

**① 내 기준 정하기 → 기업 TOP 3**: 홈에서 「내 기준으로 기업 찾기」를 누르고 4가지 기준의 중요도(0~5)를 차례로 고르면, 업권 안 순위와 내 점수가 계산된 TOP 3가 나옵니다.

<img width="880" alt="내 기준 정하기 시연" src="docs/demo/demo_criteria.gif" />

**② 두 회사 비교**: 같은 업권 두 회사의 내 점수, 기준별 기여 점수, 공시 원값을 나란히 놓고 더 나은 쪽을 표시합니다.

<img width="880" alt="두 회사 비교 시연" src="docs/demo/demo_compare.gif" />

**③ 분석 결과를 화면에: 「숫자 읽는 법」·「사업 설명이 비슷한 회사」**: 기업 상세 > 상세정보에 분석 질문 1·4·5(부채비율·매출-이익 흐름·이익-현금 차이)와 10(저축은행 규모별 건전성)의 결론, 질문 11(사업보고서 텍스트 군집)의 결과가 들어갑니다.

<img width="880" alt="숫자 읽는 법과 비슷한 회사" src="docs/demo/demo_insights.gif" />

**④ 금융 데이터 분석 창**: 이익·현금 산점도에서 기업을 바꿔 위치를 보고, 3개년 영업이익 변화와 저축은행 금리차·대손비용률을 확인합니다.

<img width="880" alt="금융 데이터 분석 시연" src="docs/demo/demo_analysis_modal.gif" />

---

## 🔍 데이터 분석: 취업준비생이 궁금한 11개 질문

**데이터**: 핀테크·금융IT 34사(DART 2023~2025), 저축은행 79곳(중앙회 결산공시 3개년, FISIS 원자료 146,940행), 국민연금 12개월
**방법**: CRISP-DM 안에서 KDD 순서. 표본이 작아 예측 모델 대신 **비모수 검정·순열검정·Spearman·단순회귀·PCA+k-means·TF-IDF**를 질문마다 골라 사용. 결과는 *사실 → 인사이트 → 취업준비생 행동* 으로 정리

| # | 질문 | 분석 | 결과 |
|---|---|---|---|
| 1 | 정산금을 맡는 회사의 부채비율이 다른가? | Mann-Whitney U, 순열검정 | 중앙값 **126.8% vs 28.3%** (p≈0.0014). 인과는 단정하지 않음 |
| 4 | 매출과 영업이익은 3년간 같은 방향이었나? | 추세 방향 교차표 | 매출 연속 증가 19곳 중 이익도 연속 증가 **14곳** |
| 5 | 장부상 이익과 현금은 얼마나 다른가? | 부호 조합, Spearman | 2025 흑자 29곳 중 **3곳은 영업CF 음수** |
| 6 | 평균급여는 근속·규모와 함께 움직이나? | Spearman, 회귀, Holm 보정 | 근속과 약한 경향(ρ +0.36, 보정 p=0.103), R² 0.27. **근속 4.7년이 같아도 3,600만 vs 8,100만** |
| 7 | 재무 구조로 핀테크 유형이 나뉘나? | PCA + k-means, 무작위 기준 비교 | **k=2~7 모두 무작위 기준 미달 → 유형 없음** (억지로 이름 붙이지 않음) |
| 8 | 저축은행은 영업 방식 유형이 있나? | PCA + k-means, 부트스트랩 Jaccard | 유형 없음. 차이는 **규모를 따라 연속** |
| 10 | 은행 규모별 건전성이 다른가? | Kruskal-Wallis, 회귀 | 작은 은행일수록 고정이하여신·연체율 높음 (ρ −0.36, 3개 연도 모두 같은 방향) |
| 11 | 사업 설명이 비슷한 회사는? | TF-IDF → LSA → k-means | 계열사 중복 문장 제거 후 **참고용 사업 유형 6개** |
| 2·3·9 | 성장↔채용, 인력 흐름, 업권 인력 변화 | 상관, 규칙 분류, 추세 | 기간 불일치·집계 기준 문제로 **"분석 불가/미사용"으로 결론** |

> 분석 원칙: 지표 하나로 좋다/나쁘다 판단하지 않기 · 상관을 인과로 말하지 않기 · 결측은 채우지 않고 제외 수 기록 · 결과를 보기 전에 검정 규칙(시드·보정·군집 인정 기준) 고정
> 질문별 KDD 기록·재현 스크립트·결과: [`analysis/`](analysis/) ([analysis.md](analysis/analysis.md), [scripts](analysis/scripts), [outputs](analysis/outputs))

**데이터 품질**: 빈 값을 0·평균으로 채우지 않고 상태 코드(`observed`·`not_confirmed`·`exempt`·`capital_impaired` 등)와 이유를 저장 · 표본 12개사 화면 숫자 **636/636 원문 일치** · 자동 테스트 487개 통과

---

## 🏗️ 구조

```mermaid
flowchart LR
    A[DART · 저축은행중앙회<br/>FISIS · 국민연금] -->|수집·필터<br/>data_pipeline/| B[(DuckDB 3개<br/>3정규형 원본 + 화면용 app_*)]
    B -->|분석 질문 1~11<br/>analysis/| C[인사이트]
    B -->|로컬 실행| D[Streamlit 앱]
    B -->|tools/migrate_duckdb_to_supabase.py| E[(Supabase Postgres<br/>기업 데이터 + 회원·커뮤니티)]
    E --> F[Vercel 서버리스<br/>api/index.py]
    F --> G[배포 사이트]
```

| | 로컬 실행 | 배포 (Vercel) |
|---|---|---|
| 기업 재무·고용 데이터 | `db/*.duckdb` (읽기 전용) | Supabase 스키마 3개 (DuckDB와 표·행 수·결과 JSON 완전 일치 검증) |
| 회원·커뮤니티 | SQLite | Supabase `public` 스키마 (RLS로 공개 API 차단) |

같은 코드가 환경변수 `COMPICK_DATA_SOURCE` 하나로 DuckDB/Supabase를 고릅니다 ([backend/analytics_db.py](backend/analytics_db.py)).

---

## 🚀 실행 방법

### 1) 바로 써 보기
👉 **https://compick-service.vercel.app** (설치 없음)

### 2) 내 컴퓨터에서 실행 (Python 3.10+)

```bash
git clone https://github.com/David9733/compick.git
cd compick
python launcher.py        # Windows: START_WINDOWS.bat 더블클릭 / macOS: START_COMPICK.command
```

처음 실행 때 가상환경과 패키지(`requirements-local.txt`)를 자동 설치하고 브라우저를 엽니다(3~10분).
키 없이도 기업 탐색·점수표·비교·리포트·재무 교실·뉴스·커뮤니티가 모두 동작합니다.

### 3) 챗봇·실시간 길찾기 켜기 (선택)

`.env.example`을 `.env`로 복사하고 키를 넣습니다. 배포판은 Vercel → Settings → Environment Variables에 같은 이름으로 넣습니다.

| 환경변수 | 기능 | 발급 (무료) |
|---|---|---|
| `GEMINI_API_KEY` | 챗봇 | [Google AI Studio](https://aistudio.google.com/apikey) → Create API key |
| `KAKAO_REST_API_KEY` | 출퇴근 길찾기 | [Kakao Developers](https://developers.kakao.com) → 앱 만들기 → 앱 키의 **REST API 키**, 카카오맵 사용 설정 ON |

### 4) 내 Supabase·Vercel로 배포

```bash
# 1. Supabase 프로젝트 생성 후 .env 에 DATABASE_URL(Session pooler 주소) 입력
python tools/migrate_duckdb_to_supabase.py    # DuckDB → Supabase 이관 + 표마다 행 수 대조
# 2. Vercel에서 이 저장소 Import → 환경변수 DATABASE_URL(Transaction pooler), SESSION_SECRET, COMPICK_DATA_SOURCE=supabase
```

---

## 📁 폴더 구조

```text
compick/
├─ analysis/        데이터 분석 11개 질문: 기록·재현 스크립트·결과 CSV/JSON
├─ data_pipeline/   DART·중앙회·FISIS·국민연금 수집·필터·DB 적재 코드
├─ db/              분석 DB (DuckDB 3개)
├─ backend/         점수·리포트·챗봇·출퇴근·커뮤니티, DB 어댑터
├─ frontend/        화면 (HTML/CSS/JS)
├─ api/index.py     Vercel 서버 함수
├─ company_report/  기업 분석 리포트(HTML·PDF) 생성기
├─ report_inputs/   리포트용 고용·급여 입력값
├─ tools/           Supabase 이관, API 키 설정, 로컬 배포 시험 서버
├─ tests/           자동 테스트
└─ docs/            시연 GIF, 상세 문서, 실행 가이드, 팀 작업 기록(team-notes)
```

## ⚠️ 한계

- 점수는 같은 업권 안 상대 위치이며 좋은 회사 판정·실적 예측이 아닙니다. 공시 평균급여는 신입 연봉이 아닙니다.
- 분석은 COMPICK에 담은 회사 안의 탐색적 비교로, 업계 전체로 일반화하지 않습니다.

<details>
<summary><b>더 보기</b>: DB 설계 · 점수 산식 · 분석 방법론 · 트러블슈팅</summary>

[docs/PROJECT_DETAILS.md](docs/PROJECT_DETAILS.md)에 분석 사례별 수치표, 3정규형/비정규화 설계, 결측 상태 코드, 점수 설계, 데이터 품질 관리, 트러블슈팅을 정리했습니다.

</details>
