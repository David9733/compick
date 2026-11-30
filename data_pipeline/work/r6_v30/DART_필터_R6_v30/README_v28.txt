COMPICK R6 필터 v28 — 국민연금 매칭용 보조 2열 / 2026-10-26

내용: 팀원 조윤호 슬랙(#프로젝트-2조 2026-10-26 15:14, 파일 F0CBWR9EBUK nonfin_map_추가2행.csv) 요청 2행 반영.
 corp_name_full = company.json corp_name 그대로(예: (주)엘디티) / bizr_no = company.json bizr_no 10자리 문자열(+앞6자리).
 사용자 결정: 보조 항목(국민연금 사업장 매칭용). 기존 45필수 완전성 항목·점수 입력 아님. 49개사 결측 0으로 추출.
 원본 스펙은 r6_sources/slack_20261026/에 보존(BOM 제거·CRLF→LF만, 텍스트 동일).
산출: pipeline_r6_v28.py 실행 시 out/nps_match_keys_v28.csv·json (49행, 결측0). 게이트가 매번 원자료에서 새로 재추출해 대조.
 각 값은 v27 계약이 고정한 원본 raw 해시에 결속. 빈값·공백·10자리 ASCII 숫자가 아니면(전각숫자 포함) BLOCK.
완전성: 전체 필수 미확보 126칸, R6 재무입력 10칸 그대로(v27 결과 계승). DB BLOCK·미생성.
기존 build_nonfin.py와 nonfin_map_v2.csv는 수정하지 않음(추가 계층).
검증: 작성자 테스트25+readiness, 독립검토 1차 FAIL(전각숫자 통과 결함)→수정→2차 검토, 전체 회귀, 49개사 재추출.
사용: python3 run_r6_checks_v28.py --out /새경로 ; python3 pipeline_r6_v28.py --raw data/sample49_raw --out /새경로 (종료코드2=정상 DB차단).
