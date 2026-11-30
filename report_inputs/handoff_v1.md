# COMPICK 기업분석 리포트 · 프론트 전달 v1

작성 2026.10.27 · 원승연(조장) → 노규진(개발)

## 1. 이게 뭔가

회사 하나의 리포트 데이터(JSON)를 받아 **5K-B 디자인 리포트**를 만드는 모듈입니다.

- 화면 미리보기용 HTML: 추가 설치 없이 동작
- A4 PDF(6쪽 안팎): playwright 필요
- 디자인(색, 서체, 쪽 나눔, 그래프)은 모듈 안에 고정. 회사가 바뀌어도 모양이 같습니다.

앱 흐름에서는 **마지막 "리포트" 단계**에 들어갈 화면입니다. 10/27 멘토링 권고대로 탭 없이 한 화면 세로 스크롤입니다.

## 2. 폴더 구성

```
COMPICK_리포트_프론트전달_v1/
├── company_report/          ← 이 폴더를 앱 루트(app.py 옆)에 그대로 복사
│   ├── __init__.py          렌더러 본체 (lint, build_html, html_to_pdf)
│   ├── __main__.py          명령줄 실행용
│   └── assets/logo_5kb.png  표지 로고
├── report_demo_app.py       동작 확인용 Streamlit 데모 페이지
├── samples/
│   ├── 핑거_v2.json / .pdf  예시 1 (DB 기업, 최대주주 변경 있음, 공개 기출 0건)
│   └── 쿠콘_v2.json / .pdf  예시 2 (업종 점수 없음, 공개 기출 7건)
├── COMPICK_리포트_프롬프트_v3.md   JSON을 만드는 LLM 프롬프트 (참고용)
└── README_프론트_v1.md      이 문서
```

## 3. 설치

기존 `requirements-mvp.txt`에 아래 한 줄을 추가합니다.

```
playwright>=1.40
```

그다음 크롬 엔진을 한 번 설치합니다(PDF를 만들 때만 필요).

```bash
pip install playwright
playwright install chromium
```

글꼴은 아래 순서로 찾습니다. 맥은 Apple SD Gothic Neo, 윈도우는 맑은 고딕으로 자동 대체되니 따로 설치하지 않아도 됩니다. 다만 쪽수와 줄바꿈이 조금 달라질 수 있어요.

`Noto Sans CJK KR → Noto Sans KR → Apple SD Gothic Neo → Malgun Gothic`

## 4. 먼저 데모로 확인

```bash
cd COMPICK_리포트_프론트전달_v1
streamlit run report_demo_app.py
```

1. 위쪽 선택 상자에서 핑거 또는 쿠콘을 고릅니다.
2. 리포트 미리보기가 뜹니다.
3. "PDF 만들기"를 누르면 몇 초 뒤 "PDF 내려받기" 버튼이 생깁니다.

## 5. 본 앱(app.py)에 붙이는 법

1. `company_report/` 폴더를 app.py 옆에 복사합니다.
2. `report_demo_app.py`의 `show_report()` 함수를 app.py로 옮깁니다(약 25줄).
3. 리포트 단계에서 그 회사의 JSON을 읽어 호출합니다.

```python
import json
from company_report import lint, build_html, html_to_pdf

report = json.loads(open("reports/쿠콘.json", encoding="utf-8").read())
show_report(report)   # 검사 → 미리보기 → PDF 버튼까지 처리
```

직접 쓰고 싶으면 함수 세 개만 알면 됩니다.

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `lint(report)` | dict | `(오류 목록, 경고 목록)` | 오류가 있으면 표시하지 말 것 |
| `build_html(report)` | dict | HTML 문자열 | 리포트 안의 모든 글은 이스케이프 처리됨 |
| `html_to_pdf(html, 회사명)` | HTML 문자열 | PDF 바이트 | playwright 필요, 1~3초 걸림 |

화면에 붙일 때 주의할 점:
- Streamlit 1.5x 이상은 `st.iframe(html, height=900)`, 1.40대는 `components.html(html, height=900, scrolling=True)`로 넣습니다. 데모 코드에 둘 다 처리해 뒀습니다.
- PDF는 버튼을 눌렀을 때만 만드세요. 페이지를 그릴 때마다 만들면 느려집니다. 데모처럼 `st.session_state`에 저장해 두면 다시 만들지 않습니다.
- 버튼 key와 session_state 이름을 같게 쓰면 충돌합니다(데모 만들면서 실제로 겪은 버그).

## 6. 입력 JSON 구조

키 이름과 형식은 `samples/쿠콘_v2.json`을 그대로 따르면 됩니다. 칸별 설명은 `COMPICK_리포트_프롬프트_v3.md` 4장에 있습니다.

| 키 | 화면 위치 |
|---|---|
| meta, kpis, summary, intro | 표지(회사명, 수치 4칸, 요약, 기업 소개 표) |
| ownership, vision, culture, hiring | I. 기업 핵심 파악 |
| business, financials, strengths, weaknesses, ratings | II. 기업 심화 분석 (그래프는 숫자 칸에서 자동) |
| issues, timeline | III. 최신 이슈 |
| past_questions, questions, keywords | IV. 최종 정리 (공개 기출, AI 예상 질문) |
| sources | 각 섹션 아래 "자료:" 줄 |

없는 정보는 빈 배열 `[]`이나 `null`로 두면 됩니다. 화면에는 "공시·공개 자료에서 확인되지 않음" 또는 "미수집"으로 표시돼요. 예를 들어 최대주주 변경이 없으면 `"ownership": null`이고 그 칸은 생략됩니다.

**JSON을 누가 만드나:** 프론트 몫이 아닙니다. 지금은 samples 두 개만 있습니다. 실제 서비스에서는 DART 원문을 모으고 LLM이 프롬프트 v3로 JSON을 채웁니다. 이 단계를 1단계(이번 발표)에 넣을지는 팀 결정이 남아 있습니다. 결정 전까지는 samples JSON으로 화면을 붙여 두면 됩니다.

## 7. 오류와 경고

`lint()`가 잡는 것:
- **오류(표시 중단):** 근거 출처가 없는 문장, 출처 목록에 없는 id, 재무 배열 길이가 연도 수와 다름, KPI가 4개가 아님, 기출에 출처 없음
- **경고(표시는 함):** 글자 수 초과(쪽이 넘칠 수 있음), 금지 표현(다양한, 시너지, 줄표 등)

쿠콘 예시는 "questions[3] 글자 수" 경고가 1건 있는데, 표시에는 문제없습니다.

## 8. 바꿔도 되는 것과 안 되는 것

- 디자인을 바꾸고 싶으면 `company_report/__init__.py`의 색 상수(`YEL`, `INK` 등)와 CSS만 고칩니다. app.py 쪽에서 덮어쓰지 마세요. PDF와 화면이 달라집니다.
- JSON 키 이름은 바꾸지 마세요. 프롬프트와 렌더러가 같이 깨집니다. 바꿔야 하면 조장에게 먼저 알려 주세요.
- 기존 `core/report_pdf.py`(fpdf2, 두 회사 비교 PDF)는 그대로 둡니다. 이 리포트로 대체할지는 팀 결정입니다.

## 9. 시험한 환경과 한계

시험한 것 (2026.10.27):
- Python 3.13, Streamlit 1.66.1, playwright(chromium)
- 핑거·쿠콘: 명령줄과 함수 호출로 PDF 각 6쪽 생성
- Streamlit 테스트 도구(AppTest)로 데모 페이지 실행: 기업 선택 → 미리보기 → PDF 만들기 → 내려받기 버튼까지 예외 없음

시험하지 않은 것:
- Streamlit 1.40대 (components.html 경로)
- 윈도우·맥 글꼴에서의 쪽수 차이
- 배포 서버(Streamlit Cloud 등)에서 chromium 설치. 서버에 따라 따로 설정이 필요할 수 있습니다. 안 되면 PDF 버튼만 숨기고 HTML 미리보기만 써도 됩니다.

## 10. 명령줄로 쓰기 (선택)

```bash
python -m company_report samples/쿠콘_v2.json --check   # 검사만
python -m company_report samples/쿠콘_v2.json           # 같은 폴더에 .html, .pdf 생성
```
