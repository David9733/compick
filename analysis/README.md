# COMPICK 분석 정리본

정리일: 2026-11-03. 질문 1~2 검토 완료 / 질문 2 현재 분석 불가·데이터 누적 후 재분석 / 질문 3~8 검토 완료 / 질문 9~11 기존 분석 완료.

- analysis.md: 질문 1~11 전체 기록(번호순). 현재 상태는 맨 위 표 참고.
- CLAUDE.md: 다음 작업을 위한 최신 인수인계.
- scripts/: 질문 1~11 재현 스크립트. `analysis_common.py`는 공통 함수, `q8_data.py`는 저축은행 자료 읽기, `data_period_audit.py`는 자료 기간 점검.
- outputs/: 회사별 CSV 및 검정 결과 JSON.
- scripts/archive/, outputs/archive/: 질문 8의 폐기한 과정 기록. 질문 8 최종 결과는 `q8_final`이다.
- 질문 9~11: `q9_*`, `q10_*`, `similarity_*`, `fetch_business_text.py`.
- outputs/business_text/: 질문 11의 사업보고서 본문. Git에 올리지 않으며, `fetch_business_text.py --all`로 다시 받을 수 있다(DART 키 필요).
- reference/: 원본 문서 사본(수정하지 않음).

원본 프로젝트의 문서·코드·DB는 변경하지 않았다. DB 파일은 이 정리본에 포함하지 않는다.

- 질문3_분석상세.md: 취득률·상실률 규칙 분류와 한계.