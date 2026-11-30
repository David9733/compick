"""Build the column reference workbook (DB_컬럼정리.xlsx) from the live DuckDB schemas."""
import sys
from pathlib import Path

import duckdb
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

DB_DIR = Path(sys.argv[1])
OUT = Path(sys.argv[2])

P2_TABLES = {
    'db_version': ('원본', 'package_version', 'DB 패키지 버전 (CHANGELOG.md와 같은 번호)'),
    # table: (구분, 키, 설명)
    'app_company_card': ('화면', 'corp_code', '회사 카드. 회사당 1행. 점수, 순위 문구, 직원, 국민연금, 경고를 한 행에 펼침'),
    'app_metrics': ('화면', 'corp_code, base_year, fiscal_year, metric_key, axis', '지표 목록과 표시 문구, 배점, 출처 링크'),
    'app_trend': ('화면', 'corp_code, fiscal_year, metric_key', '추이 그래프용 3개년 값'),
    'companies': ('원본', 'corp_code', '회사 기본정보'),
    'company_years': ('원본', 'corp_code, base_year', '기준연도별 재무제표 구분'),
    'metrics': ('원본', 'corp_code, base_year, fiscal_year, metric_key, axis', '재무 지표 값과 상태, 출처'),
    'filings': ('원본', 'rcept_no', '접수번호별 DART 원문 링크'),
    'employees': ('원본', 'corp_code, fiscal_year', '직원 수, 근속, 평균급여'),
    'nps': ('원본', 'corp_code, fiscal_year', '국민연금 사업장 12개월 지표'),
    'scores': ('원본', 'corp_code, fiscal_year, criterion', '기준별 점수(0~100)와 상태'),
    'score_components': ('원본', 'corp_code, fiscal_year, criterion, kind, component', '점수 구성: 회사(E70) 영역·지표 점수와 t·G·R, 고용·급여 지표 백분위'),
    'score_calibration': ('원본', 'fiscal_year, rule_version, metric_key', 'E70 연도별 고정 보정값(중앙값, s, h). 참조 회사 수는 score_ref_n'),
    'score_runs': ('원본', 'fiscal_year, criterion', '연도와 기준별 적용 규칙 버전'),
    'score_rules': ('원본', 'rule_version', '규칙 버전별 배점 설명'),
    'flags': ('원본', 'corp_code, fiscal_year, flag', '회사에 붙은 경고'),
    'flag_texts': ('원본', 'fiscal_year, flag', '연도별 경고 화면 문구'),
    'loads': ('원본', 'base_year', '적재 이력'),
    'meta': ('원본', 'base_year, key', '연도별 비교집단과 안내문구'),
    'metric_defs': ('코드표', 'metric_key', '지표 단위'),
    'metric_labels': ('코드표', 'metric_key', '지표 이름과 표시 형식'),
    'metric_roles': ('코드표', 'metric_key, axis', '지표의 역할(축), 배점, 계산식 설명'),
    'criteria': ('코드표', 'criterion', '평가 기준 7개 이름과 종류'),
    'status_labels': ('코드표', 'status', '상태 코드의 화면 문구와 툴팁'),
    'flag_rules': ('코드표', 'flag', '경고 심각도와 판정 규칙'),
    'tenure_methods': ('코드표', 'method', '근속 계산 방법의 화면 주석'),
    'headcount_methods': ('코드표', 'method', '직원 합계행 집계 방법과 사유 (employee_headcount_sources.aggregation_method)'),
    'employee_headcount_sources': ('원본', 'corp_code, fiscal_year', 'employees 정규직·기간제 수의 근거인 DART 공개 HTML 직원현황 합계행 (1:0..1)'),
    'workplaces': ('원본', 'corp_code', '길찾기 근무지 기본값 (DART 공시 본사 주소). 화면에서 사용자가 고칠 수 있음'),
    'commute_rules': ('코드표', 'rule_version', '출퇴근 점수식 (30분 100점, 90분 0점, 직선). 점수는 화면에서 계산'),
    'labels': ('뷰', 'metric_key, axis', 'metric_labels + metric_roles 조인 (예전 labels 호환)'),
    'score_ref_n': ('뷰', 'fiscal_year, criterion', '기준별 점수가 계산된 회사 수'),
    'score_component_n': ('뷰', 'fiscal_year, criterion, kind, component', '축과 지표별 백분위 분모'),
    'latest_metrics': ('뷰', '-', 'metrics에서 회사별 최신 기준연도만'),
    'latest_scores': ('뷰', '-', 'scores에서 최신 연도만'),
    'latest_employees': ('뷰', '-', 'employees에서 최신 연도만'),
    'latest_nps': ('뷰', '-', 'nps에서 최신 연도만'),
    'latest_flags': ('뷰', '-', 'flags에서 최신 연도만'),
    'v_app_company_card': ('뷰', '-', 'app_company_card 계산식. 열은 app_company_card와 같음'),
    'v_app_metrics': ('뷰', '-', 'app_metrics 계산식. 열은 app_metrics와 같음'),
    'v_app_trend': ('뷰', '-', 'app_trend 계산식. 열은 app_trend와 같음'),
}

FSB_TABLES = {
    'bank_hr_sources': ('원본', 'source_file', '저축은행 고용·급여 점수 원자료 JSON 3개의 해시와 출처 (frontend/report_inputs/employment)'),
    'bank_employment_rules': ('코드표', 'rule_version', '고용 참고점수 H4 규칙: α, h, 산식, 공개 규칙 (2026-11-01 팀 결정)'),
    'bank_employment_inputs': ('원본', 'corp_code', 'H4 입력값: 두 기준일 직원·정규직 수, 이탈율과 원문, 입·퇴사 수'),
    'bank_employment_scores': ('원본', 'corp_code, rule_version', 'H4 공개 점수와 상태 (scored 75 / held 4), 보류 이유'),
    'bank_employment_holds': ('원본', 'corp_code, rule_version, hold_source', 'H4 보류 이유 하나씩 (h4_input / history_hold)'),
    'bank_pay_rules': ('코드표', 'rule_version', '급여 점수 규칙 (pay-midrank-v1, 국민연금 기준 추정 연봉)'),
    'bank_pay_estimates': ('원본', 'corp_code', '국민연금 고지금액으로 추정한 연봉(만원)과 가입자 수. 공시 평균급여 아님'),
    'bank_pay_scores': ('원본', 'corp_code, rule_version', '급여 점수 (79곳 안 중간순위 백분위)와 상태'),
    'app_bank_employment': ('화면', 'corp_code', '저축은행 고용 H4·급여 점수 화면 행. 은행당 1행, A·B·T·P·R과 산식 점수는 뷰에서 계산'),
    'v_app_bank_employment': ('뷰', '-', 'app_bank_employment 계산식. 열은 app_bank_employment와 같음'),
    'bank_workplaces': ('원본', 'corp_code', '저축은행 본점 주소 (저축은행중앙회 「저축은행 찾기」 본점 점포). 길찾기 근무지 기본값, 화면에서 사용자가 고칠 수 있음'),
    'v_app_bank_score': ('뷰', 'corp_code, fiscal_year', 'app_bank_score의 계산식'),
    'v_app_bank_score_items': ('뷰', 'corp_code, fiscal_year, component', 'app_bank_score_items의 계산식'),
    'bank_score_versions': ('코드표', 'rule_version', '저축은행 점수 규칙 버전과 설명 (savings-yunho-v0.2)'),
    'bank_score_items': ('코드표', 'component', '저축은행 점수 지표·표시 지표·규제 여유 항목의 이름, 단위, 방향, 산식'),
    'bank_score_areas': ('코드표', 'rule_version, area', '저축은행 점수 영역 이름과 비중(15·40·30·15)'),
    'bank_score_weights': ('코드표', 'rule_version, component', '점수 지표가 속한 영역. 배점 = 영역 비중 ÷ 영역 안 지표 수(뷰)'),
    'bank_fisis_map': ('원본', 'corp_code', '중앙회 코드 ↔ FISIS 코드 (79↔79, 총자산 대조)'),
    'bank_scores': ('원본', 'corp_code, fiscal_year', '저축은행 점수 v0.2, 상태, 영역 점수 4개, 총자산·대출금'),
    'bank_score_components': ('원본', 'corp_code, fiscal_year, component', '저축은행 점수 지표 값·백분위, 표시 지표, 규제 여유 값'),
    'app_bank_score': ('화면', 'corp_code, fiscal_year', '저축은행 점수 화면 행: 순위, 순위 문구, 적자, 대출 비율, BIS 최저기준'),
    'app_bank_score_items': ('화면', 'corp_code, fiscal_year, component', '저축은행 점수 지표 화면 행: 배점, 표시 문구(△)'),
    'db_version': ('원본', 'package_version', 'DB 패키지 버전 (CHANGELOG.md와 같은 번호)'),
    'app_bank_card': ('화면', 'corp_code', '은행 카드. 은행당 1행, 최신 연도(2025). 지표마다 값과 표시 문구 2열'),
    'app_bank_metrics': ('화면', 'corp_code, fiscal_year, metric_key', '3개년 지표, 표시 문구, 공시 제목, 원자료 파일'),
    'companies': ('원본', 'corp_code', '저축은행 기본정보'),
    'filings': ('원본', 'corp_code, fiscal_year', '은행과 연도별 결산공시 제목'),
    'sources': ('원본', 'fiscal_year', '연도별 원자료 파일과 해시'),
    'metrics': ('원본', 'corp_code, fiscal_year, metric_key', '지표 값과 원래 판정'),
    'flags': ('원본', 'corp_code, flag', '경고 (현재 0행)'),
    'meta': ('원본', 'key', '출처, 결측정책, 기간'),
    'metric_defs': ('코드표', 'metric_key', '지표 이름과 단위'),
    'status_map': ('코드표', 'status_ko', '원래 판정(한글) → 표준 상태'),
    'status_labels': ('코드표', 'status', '상태 코드의 화면 문구와 툴팁'),
    'labels': ('뷰', 'metric_key', 'metric_defs + 표시 형식 (예전 labels 호환)'),
    'v_app_bank_card': ('뷰', '-', 'app_bank_card 계산식. 열은 app_bank_card와 같음'),
    'v_app_bank_metrics': ('뷰', '-', 'app_bank_metrics 계산식. 열은 app_bank_metrics와 같음'),
}

FISIS_TABLES = {
    'db_version': ('원본', 'package_version', 'DB 패키지 버전 (CHANGELOG.md와 같은 번호)'),
    'app_fisis_raw': ('화면', 'finance_cd, list_no, account_cd, base_month', '설계서 8.2절 스키마로 펼친 FISIS 원자료 + 숫자 열'),
    'fisis_companies': ('원본', 'finance_cd', 'FISIS 영업 중 저축은행 79곳'),
    'fisis_values': ('원본', 'finance_cd, list_no, account_cd, base_month', '원문 값(col_a, col_b)과 상태'),
    'fisis_calls': ('원본', 'finance_cd, list_no', '회사×표 호출 결과와 원응답 해시'),
    'fisis_test_set': ('원본', 'list_no, account_cd', '설계서 8.3 검증 세트 (에스비아이 2025)'),
    'meta': ('원본', 'key', '출처, 수집 시각, 주의사항'),
    'fisis_lists': ('코드표', 'list_no', '통계표의 주기와 a, b 칸 뜻'),
    'fisis_periods': ('코드표', 'term', '주기별 조회 구간'),
    'fisis_accounts': ('코드표', 'list_no, account_cd', '계정명과 단위'),
    'v_app_fisis_raw': ('뷰', '-', 'app_fisis_raw 계산식. 열은 app_fisis_raw와 같음'),
}

COMMON = {
    'corp_code': 'DART 회사 고유번호 (8자리)',
    'stock_code': '종목코드 (6자리)',
    'name': '회사명',
    'persona': '페르소나 (p1 저축은행, p2 핀테크)',
    'model': '점수 모델 (general 일반, finance 금융)',
    'industry_code': '업종 코드',
    'industry_name': '업종명',
    'market': '시장 (코스피, 코스닥, 코넥스)',
    'products': '주요 제품과 서비스',
    'base_year': '값을 가져온 사업보고서의 기준연도',
    'fiscal_year': '값의 연도',
    'fs_div': '재무제표 구분 (OFS 별도)',
    'metric_key': '지표 키 (지표키 시트 참고)',
    'axis': '축: growth, profit, balance, cash(점수용), size(규모), display(표시용)',
    'axis_ko': '축 한글 이름',
    'label': '지표 한글 이름',
    'display': '표시 형식',
    'higher_is_better': '높을수록 좋은 지표면 true',
    'points': '배점 (점수 지표만, 나머지 NULL)',
    'help': '계산식 설명 (툴팁용)',
    'value': '값. ratio는 소수(0.12 = 12%), 금액은 원. 없으면 NULL',
    'unit': '단위',
    'display_text': '화면에 그대로 보여 줄 문구 (값이 없으면 "확인 안 됨" 등)',
    'status': '상태 코드 (status_labels 참고)',
    'status_text': '상태의 화면 문구',
    'status_reason': '상태의 이유 (툴팁용)',
    'rcept_no': 'DART 접수번호',
    'source_name': '문서 부분 (사업보고서 본문, 감사보고서 주석 등)',
    'source_url': 'DART 원문 링크',
    'url': 'DART 원문 링크',
    'criterion': '평가 기준 (company 재무 종합, employment 고용, pay 급여)',
    'score': '점수 (0~100)',
    'kind': 'axis(축 점수) 또는 metric(지표 백분위)',
    'component': '축 이름 또는 지표 키',
    'rule_version': '점수 규칙 버전',
    'weights_note': '배점 설명',
    'ref_n': '분모가 된 회사 수',
    'flag': '경고 코드 (flag_rules 참고)',
    'message': '경고 화면 문구',
    'level': '심각도 (risk, caution, info)',
    'rule': '판정 규칙',
    'provisional': 'true면 기준이 잠정 (팀 확정 전)',
    'key': '설정 이름',
    'sort_order': '화면 정렬 순서',
    'kind@criteria': 'quant(정량), quant_user_input(사용자 입력), qual(정성)',
    'screen_text': '화면 문구',
    'tooltip': '툴팁 문구',
    'method': '계산·집계 방법 코드 (tenure_methods: 근속, headcount_methods: 직원 합계행)',
    'reason': '집계 방법을 쓴 이유',
    'note': '화면 주석 (공시값이면 NULL)',
    'loaded_at': '적재 시각',
    'schema_version': '스키마 버전',
    'n_companies': '적재 당시 회사 수',
    'n_metrics': '적재 당시 지표 행 수',
    'n_missing_metrics': '적재 당시 결측 지표 수',
    'contract_sha256': '입력 JSON 계약 파일 해시',
    'staff_total': '전체 직원 수',
    'median': 'E70 참조집단 중앙값(설명용)',
    's': 'E70 척도 s = IQR ÷ 1.349',
    'h': 'E70 평활 폭 h = s × N^(−1/5)',
    'formula': '산식·출처 계정',
    'area': '점수 영역 코드',
    'area_label': '점수 영역 이름',
    'area_weight': '영역 비중(합 100)',
    'weight': '지표 배점 = 영역 비중 ÷ 영역 안 지표 수',
    'match_method': '매칭 방법(exact_name, latin_transliteration, reviewed_alias)',
    'area_profitability': '수익성 영역 점수(0~100)',
    'area_asset_quality': '자산건전성 영역 점수(0~100)',
    'area_capital': '자본적정성 영역 점수(0~100)',
    'area_liquidity': '유동성 영역 점수(0~100)',
    'total_assets_won': 'FISIS 총자산(원)',
    'loan_won': 'FISIS 대출금(원)',
    'percentile': '같은 해 점수 대상 안 중간순위 백분위(방향 반영)',
    'missing_reason': '값이 없는 이유',
    'score_rank': '같은 해 점수 대상 안 순위(동점은 같은 순위)',
    'rank_n': '순위 분모(점수 대상 수)',
    'rank_text': '순위 화면 문구',
    'deficit': '적자 여부(ROA < 0)',
    'loan_ratio': '대출금 ÷ 총자산(30% 미만이면 비교 보류)',
    'bis_floor': 'BIS 최저기준(총자산 1조원 이상 8, 미만 7)',
    'bank_score': '저축은행 점수 v0.2 (0~100)',
    'bank_score_status': '저축은행 점수 상태(scored, withheld, held)',
    'bank_score_status_text': '저축은행 점수 상태 문구',
    'bank_score_reason': '점수가 없는 이유',
    'bank_score_rank': '저축은행 점수 순위',
    'bank_score_rank_n': '저축은행 점수 순위 분모',
    'bank_score_rank_text': '저축은행 점수 순위 문구',
    'bank_area_profitability': '수익성 영역 점수',
    'bank_area_asset_quality': '자산건전성 영역 점수',
    'bank_area_capital': '자본적정성 영역 점수',
    'bank_area_liquidity': '유동성 영역 점수',
    'bank_deficit': '적자 여부(ROA < 0)',
    'bank_rule_version': '저축은행 점수 규칙 버전',
    'rgllbr_co': '합계행 정규직 전체 (원문 칸, -는 NULL)',
    'rgllbr_abacpt_labrr_co': '합계행 정규직 중 단시간 (원문 칸, -는 NULL)',
    'cnttk_co': '합계행 기간제 전체 (원문 칸, -는 NULL)',
    'cnttk_abacpt_labrr_co': '합계행 기간제 중 단시간 (원문 칸, -는 NULL)',
    'sm': '합계행 전체 인원',
    'raw_total_row': '원문 합계행 칸 그대로 (JSON)',
    'aggregation_method': '합계행 집계 방법 코드 (headcount_methods)',
    'source_url': '원문 DART 화면 주소',
    'source_sha256': '저장한 원문 HTML의 SHA-256',
    'regular': '정규직 수 (DART 공개 HTML 회사 합계행 기준, 근거는 employee_headcount_sources)',
    'contract': '계약직 수 (화면 테이블은 공시가 비면 전체 − 정규직으로 계산)',
    'contract_derived': '1이면 계약직 수를 계산함, 0이면 공시값',
    'avg_tenure_years': '평균 근속연수 (년)',
    'avg_tenure_method': 'disclosed 공시값 / derived_headcount_weighted 남녀 인원 가중평균 / disclosed_conflicting_rows 원문 충돌 공시값',
    'avg_tenure_note': '근속 화면 주석 (공시값이면 NULL)',
    'avg_salary': '직원 1인 평균급여 (원). 신입 연봉 아님',
    'salary_note': '평균급여 안내문구',
    'nps_match_status': '국민연금 사업장 매칭 결과',
    'wkpl_nm': '국민연금 사업장명',
    'latest_ym': '수집 구간 마지막 달 (YYYYMM)',
    'oldest_ym': '수집 구간 첫 달 (YYYYMM)',
    'avg_members_12m': '12개월 평균 가입자 수',
    'loss_rate_12m': '12개월 상실률 (상실자 ÷ 평균 가입자). 퇴사율 아님',
    'new_rate_12m': '12개월 신규 취득률',
    'net_growth_12m': '12개월 순증가율',
    'ref_group': '비교집단 이름',
    'company_score': '회사 점수 (재무 종합, 0~100)',
    'company_status': '회사 점수 상태 (scored, withheld)',
    'employment_score': '고용 점수 = 0.2 정규직 비율 + 0.4 근속 + 0.4 (100 − 상실률), 각 백분위. 부분 점수는 남은 가중치로 다시 나눔',
    'employment_status': '고용 점수 상태',
    'pay_score': '급여 점수 = 평균급여 백분위',
    'pay_status': '급여 점수 상태',
    'company_ref_n': '회사 점수가 계산된 회사 수',
    'axis_growth': '성장성 축 점수 (0~100)',
    'axis_profit': '수익성 축 점수',
    'axis_balance': '재무구조 축 점수',
    'axis_cash': '현금창출력 축 점수',
    'nps_avg_members_12m': '국민연금 12개월 평균 가입자 수',
    'nps_loss_rate_12m': '국민연금 12개월 상실률. 퇴사율 아님',
    'nps_new_rate_12m': '국민연금 12개월 신규 취득률',
    'nps_net_growth_12m': '국민연금 12개월 순증가율',
    'nps_latest_ym': '국민연금 수집 마지막 달',
    'nps_status': '국민연금 값 상태',
    'nps_note': '국민연금 안내문구',
    'employment_regular_ratio': '정규직 비율 원값 (1 − 기간제 ÷ 전체 직원, 기간제를 모르면 정규직 ÷ 전체)',
    'employment_n_parts': '고용 점수에 쓴 요소 수 (0~3)',
    'employment_parts_note': '요소 1개로 계산한 점수 안내 (없으면 NULL)',
    'nps_display_note': '국민연금 화면 안내 (매칭 가드: 표시 안 함, 표본 작음: 기준 인원)',
    'nps_show_loss_rate_12m': '화면용 12개월 상실률 (매칭 가드면 NULL)',
    'nps_show_new_rate_12m': '화면용 12개월 신규취득률 (매칭 가드면 NULL)',
    'nps_show_net_growth_12m': '화면용 12개월 순증가율 (매칭 가드면 NULL)',
    'nps_show_hire_growth_12m': '신규취득 중 성장분 = max(순증가율, 0)',
    'nps_show_hire_replace_12m': '신규취득 중 교체분 = min(신규취득률, 상실률)',
    'company_rank': '회사 점수 순위',
    'company_rank_n': '회사 점수 순위 분모',
    'company_rank_text': '순위 화면 문구 (예: 핀테크 33곳 중 3위 (상위 10%))',
    'employment_rank': '고용 점수 순위 (부분 점수는 NULL)',
    'employment_rank_n': '고용 점수 순위 분모',
    'employment_rank_text': '고용 순위 화면 문구',
    'pay_rank': '급여 점수 순위',
    'pay_rank_n': '급여 점수 순위 분모',
    'pay_rank_text': '급여 순위 화면 문구',
    'flags': '경고 코드 목록 (배열)',
    'flag_messages': '경고 화면 문구 목록 (flags와 같은 순서)',
    'flag_levels': '경고 심각도 목록 (flags와 같은 순서)',
    'n_warnings': '경고 개수',
    'address_raw': 'DART 공시 본사 주소 원문 (층, 호, 건물명 포함)',
    'address_clean': '길찾기용 주소 (도로명 또는 지번 + 번지까지)',
    'address_status': 'auto(자동 검색) / needs_manual(사용자 직접 입력 필요)',
    'address_problem': 'needs_manual일 때 이유 (auto면 NULL)',
    'raw_sha256': 'DART 원응답 파일 해시',
    'full_min': '만점(100점) 기준 편도 분',
    'zero_min': '0점 기준 편도 분',
    'note@commute_rules': '점수식 설명과 근거 (경계와 직선은 팀 가정)',
    'workplace_address': '길찾기 근무지 기본값 (DART 본사 주소). 다르면 사용자가 수정',
    'workplace_address_status': '근무지 주소 상태 (auto / needs_manual)',
    'branch_name@bank_workplaces': '중앙회 점포명 (본점)',
    'address_raw@bank_workplaces': '중앙회에 올라온 본점 도로명 주소 원문 (층 포함)',
    'address_jibun@bank_workplaces': '중앙회에 올라온 본점 지번 주소',
    'zip_code@bank_workplaces': '중앙회에 올라온 우편번호 (옛 6자리일 수 있음)',
    'address_status@bank_workplaces': 'found(본점 하나 확인) / missing(본점을 하나로 정하지 못함, 주소 NULL)',
    'address_problem@bank_workplaces': 'missing일 때 이유 (found면 NULL)',
    'source_url@bank_workplaces': '수집한 중앙회 화면 주소',
    'fetched_at@bank_workplaces': '수집 시각 (한국시간 TIMESTAMP)',
    'raw_sha256@bank_workplaces': '중앙회 원응답 파일 해시',
    'workplace_address@app_bank_card': '길찾기 근무지 기본값 (중앙회 본점 주소). 다르면 사용자가 수정',
    'workplace_address_status@app_bank_card': '근무지 주소 상태 (found / missing)',
    'workplace_address@v_app_bank_card': '길찾기 근무지 기본값 (중앙회 본점 주소). 다르면 사용자가 수정',
    'workplace_address_status@v_app_bank_card': '근무지 주소 상태 (found / missing)',
    'workplace_branch': '근무지 기본값으로 쓴 저축은행 점포 (본점)',
    'finance_cd': 'FISIS 금융회사코드 (7자리)',
    'finance_nm': '저축은행명',
    'list_no': 'FISIS 통계표 코드 (SE003 등)',
    'account_cd': 'FISIS 계정 코드',
    'account_nm': 'FISIS 계정명',
    'term': 'Y(연간) / Q(분기)',
    'base_month': '기준년월 YYYYMM',
    'col_a': 'a 칸 원문 값 (문자열). 뜻은 col_a_nm',
    'col_b': 'b 칸 원문 값 (문자열). 칸이 없는 표는 NULL',
    'col_a_num': 'col_a를 숫자로 바꾼 값. 금액은 원, 비율은 % 숫자',
    'col_b_num': 'col_b를 숫자로 바꾼 값',
    'col_a_nm': 'a 칸 뜻 (금액, 당분기, 값)',
    'col_b_nm': 'b 칸 뜻 (구성비, 누계). 없으면 NULL',
    'unit_b': 'col_b 단위 (칸이 없으면 NULL)',
    'unit_rule': '단위를 정한 근거 (FISIS 응답에 단위가 없음)',
    'acquired_at': '수집 시각',
    'start_month': '조회 시작 기준월',
    'end_month': '조회 끝 기준월',
    'err_cd': 'FISIS 응답 코드 (000 정상)',
    'err_msg': 'FISIS 응답 메시지',
    'n_rows': '받은 행 수',
    'expected': '설계서 2.1절 값',
    'got': '받은 값',
    'ok': '일치 여부',
    'status@fisis_values': 'verified(검증 세트 일치) / provisional(원자료 그대로)',
    'status@app_fisis_raw': 'verified(검증 세트 일치) / provisional(원자료 그대로)',
    'package_version': 'DB 패키지 버전 (예: 2.1.0)',
    'released_at': '패키지 만든 시각',
    'changelog': 'CHANGELOG.md에서 볼 절',
    'sector': '업권',
    'period_title': '결산공시 제목 (출처 추적용)',
    'source_file': '원자료 파일명',
    'source_sha256': '원자료 파일 해시',
    'sha256@bank_hr_sources': '원자료 파일 SHA-256',
    'role': '원자료 역할 (h4_inputs / display_manifest / pay_inputs)',
    'snapshot_frozen_at': '원자료를 고정한 날짜',
    'original_source_revalidated': '원공시로 다시 검증했는지 (false = 아직)',
    'upstream_sha256': '급여 JSON을 만든 상위 파일들의 SHA-256 (JSON 문자열)',
    'note@bank_hr_sources': '원자료 설명·검증 메모',
    'model_id': '원자료 JSON의 모델 ID',
    'alpha': 'H4 α: 비정규직 비중 감점 계수 (0.30)',
    'half_rate': 'H4 h: 이탈율 반감 기준 (0.50)',
    'publish_rule': '점수를 보여 주는 조건',
    'decided_at': '규칙을 정한 날짜',
    'basis': '급여 추정 기준과 한계',
    'formula@bank_employment_rules': 'H4 산식',
    'formula@bank_pay_rules': '추정 연봉과 급여 점수 산식',
    'label@bank_pay_rules': '화면 라벨',
    'period_previous': '전년 기준일 (E0, C0)',
    'period_current': '올해 기준일 (E1, C1)',
    'previous_staff': 'E0 전년 기준일 직원 수',
    'current_staff': 'E1 올해 기준일 직원 수',
    'previous_regular': 'C0 전년 기준일 정규직 수',
    'current_regular': 'C1 올해 기준일 정규직 수',
    'exit_rate': 'L 이탈율 (0~1, 원문 표시에서 읽은 값)',
    'raw_exit_text': '이탈율 원문 표시 (예: 18.75%(3명))',
    'hire_count': '입사자 수',
    'exit_count': '퇴사자 수',
    'exit_period': '이탈율 관측 기간 (확인 안 되면 NULL)',
    'exit_denominator': '이탈율 분모 (확인 안 되면 NULL)',
    'exit_label': '이탈율 출처 표시 (관측기간 미확인)',
    'h3_score_reference': '예전 H3 점수 (비교용, 화면 미사용)',
    'hold_source': '보류 근거 (h4_input: H4 입력 보류 / history_hold: 직원 이력 보류)',
    'reason@bank_employment_holds': '보류 이유',
    'rule_version@bank_employment_scores': 'H4 규칙 버전',
    'status@bank_employment_scores': 'scored(점수 공개) / held(보류, score NULL)',
    'status_reason@bank_employment_scores': '보류 이유 (앱과 같은 문구: 이력 보류 먼저, 아니면 H4 이유)',
    'score@bank_employment_scores': 'H4 점수 S (0~100). held면 NULL',
    'rule_version@bank_pay_scores': '급여 점수 규칙 버전',
    'status@bank_pay_scores': 'scored / held (held면 score NULL)',
    'status_reason@bank_pay_scores': '보류 이유 (scored면 NULL)',
    'score@bank_pay_scores': '급여 점수 100×(L+0.5T)/n',
    'est_annual_pay_manwon': '국민연금 기준 추정 연봉 (만원) = 고지금액 ÷ 가입자 ÷ 0.09 × 12. 공시 평균급여 아님',
    'nps_ym': '국민연금 기준월 YYYYMM',
    'nps_members': '국민연금 가입자 수',
    'nps_workplace': '국민연금 사업장명',
    'regular_ratio': 'R = C1/E1 정규직 비율',
    'a_contract': 'A = 1 − α(1 − C1/E1)',
    'b_exit': 'B = 2^(−L/h)',
    't_staff': 'T = min(E1/E0, 1)',
    'p_regular_loss': 'P = 1 − max(C0 − C1, 0)/E0',
    'stock_support': 'min(A×T, P)',
    'binding_stock_rule': 'min에서 작은 쪽 (contract_and_total_staff = A×T, regular_count_ceiling = P)',
    'formula_score': '산식 점수 100×B×min(A×T,P) (보류 은행도 계산, 화면 비공개)',
    'rule_version@app_bank_employment': 'H4 규칙 버전',
    'employment_status@app_bank_employment': 'scored / held',
    'employment_status_text': '고용 점수 상태 화면 문구',
    'employment_status_reason': '보류 이유',
    'employment_score@app_bank_employment': '공개 H4 점수 (held면 NULL)',
    'pay_rule_version': '급여 점수 규칙 버전',
    'pay_label': '급여 값 화면 라벨 (국민연금 기준 추정 연봉)',
    'pay_status@app_bank_employment': '급여 점수 상태',
    'pay_status_reason': '급여 점수 보류 이유',
    'pay_score@app_bank_employment': '급여 점수 (저장값)',
    'pay_score_check': '뷰에서 다시 계산한 급여 점수 (저장값과 같아야 함)',
    'pay_ref_n': '급여 백분위 분모 (추정 연봉 있는 은행 수)',
    'status_ko': '원래 판정 (관측, 명시적0, 공시면제, 면제추정, 공란, 파싱실패)',
}

HEAD = ['구분', '테이블', '컬럼', '타입', '설명', '예시값', 'NULL 수', '행 수']
FILL = {'화면': 'DDEBF7', '원본': 'FFFFFF', '코드표': 'FFF2CC', '뷰': 'EDEDED'}


def describe(table: str, col: str, sb_labels: dict) -> str:
    if f'{col}@{table}' in COMMON:
        return COMMON[f'{col}@{table}']
    if col in COMMON:
        return COMMON[col]
    base = col[:-5] if col.endswith('_text') else col
    if base in sb_labels:
        label, unit = sb_labels[base]
        return f'{label} 표시 문구' if col.endswith('_text') else f'{label} ({unit})'
    raise KeyError(f'설명 없음: {table}.{col}')


def sample(con, table: str, col: str):
    v = con.execute(f'select "{col}" from "{table}" where "{col}" is not null limit 1').fetchone()
    if v is None:
        return ''
    s = str(v[0])
    return s if len(s) <= 60 else s[:57] + '...'


def column_rows(con, tables: dict, sb_labels: dict) -> list:
    actual = {t for (t,) in con.execute('select table_name from information_schema.tables').fetchall()}
    missing = actual ^ set(tables)
    if missing:
        raise ValueError(f'테이블 목록 불일치: {sorted(missing)}')
    rows = []
    for t, (kind, _, _) in tables.items():
        n = con.execute(f'select count(*) from "{t}"').fetchone()[0]
        cols = con.execute('select column_name, data_type from information_schema.columns '
                           'where table_name=? order by ordinal_position', [t]).fetchall()
        for c, d in cols:
            nulls = con.execute(f'select count(*) from "{t}" where "{c}" is null').fetchone()[0]
            rows.append([kind, t, c, d, describe(t, c, sb_labels), sample(con, t, c), nulls, n])
    return rows


def write_sheet(ws, head: list, rows: list, widths: list, kind_col: int | None = 0):
    ws.append(head)
    for cell in ws[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='305496')
    for r in rows:
        ws.append(r)
        if kind_col is not None:
            color = FILL.get(r[kind_col], 'FFFFFF')
            for cell in ws[ws.max_row]:
                cell.fill = PatternFill('solid', fgColor=color)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical='top')
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions


def table_rows(con, tables: dict) -> list:
    out = []
    for t, (kind, key, desc) in tables.items():
        n = con.execute(f'select count(*) from "{t}"').fetchone()[0]
        nc = con.execute('select count(*) from information_schema.columns where table_name=?', [t]).fetchone()[0]
        out.append([kind, t, key, desc, n, nc])
    return out


def relation_rows(con) -> list:
    """Declared foreign keys as parent -> child rows. FK columns equal to the child's whole primary key mean 1:0..1;
    a child whose primary key holds foreign keys to two or more parents is the junction table of an n:n."""
    pk = {t: set(c) for t, c in con.execute("SELECT table_name, constraint_column_names FROM duckdb_constraints() "
                                            "WHERE constraint_type='PRIMARY KEY'").fetchall()}
    fks = con.execute("SELECT table_name, constraint_column_names, referenced_table, referenced_column_names FROM duckdb_constraints() "
                      "WHERE constraint_type='FOREIGN KEY' ORDER BY referenced_table, table_name").fetchall()
    parents = {}
    for t, cols, rt, _ in fks:
        if set(cols) <= pk[t]:
            parents.setdefault(t, set()).add(rt)
    rows = []
    for t, cols, rt, rc in fks:
        card = '1 : 0..1' if set(cols) == pk[t] else '1 : n'
        joint = f'n:n 중간 테이블 ({" × ".join(sorted(parents[t]))})' if len(parents.get(t, ())) >= 2 else ''
        rows.append([rt, ', '.join(rc), card, t, ', '.join(cols), joint])
    return rows


def main():
    wb = Workbook()
    ws = wb.active
    ws.title = '읽는법'
    guide = [
        ['COMPICK DB 컬럼 정리 (실제 DB 스키마에서 자동 생성)'],
        [''],
        ['파일', 'compick_general_p2_fy2025.duckdb (핀테크 34곳, 회사 E70·고용·급여 점수) / compick_finance_fsb_3y.duckdb (저축은행 79곳 중앙회 공시, 저축은행 점수 v0.2) / compick_fsb_fisis_v1.duckdb (저축은행 79곳 FISIS 원자료)'],
        ['화면 (파란색)', '프론트가 읽는 테이블. 조인 없이 한 테이블만 읽으면 됨'],
        ['원본 (흰색)', '정규화된 원본. 분석과 검증용'],
        ['코드표 (노란색)', '코드의 이름과 문구'],
        ['뷰 (회색)', '저장하지 않고 계산하는 뷰. v_app_*는 화면 테이블의 계산식, latest_*는 최신 연도만'],
        ['NULL 수', '원문에 값이 없거나 원문끼리 맞지 않아 비워 둔 칸. 0이나 평균으로 채우지 않음. 이유는 status_reason'],
        ['예시값', 'NULL이 아닌 첫 행의 값'],
    ]
    for g in guide:
        ws.append(g)
    ws['A1'].font = Font(bold=True, size=13)
    ws.column_dimensions['A'].width = 18
    ws.column_dimensions['B'].width = 100

    for title, fname, tables in (('핀테크', 'compick_general_p2_fy2025.duckdb', P2_TABLES),
                                 ('저축은행', 'compick_finance_fsb_3y.duckdb', FSB_TABLES),
                                 ('FISIS', 'compick_fsb_fisis_v1.duckdb', FISIS_TABLES)):
        con = duckdb.connect(str(DB_DIR / fname), read_only=True)
        sb_labels = {}
        if title == '저축은행':
            sb_labels = {k: (l, u) for k, l, u in con.execute('select metric_key, label, unit from metric_defs').fetchall()}
        write_sheet(wb.create_sheet(f'{title}_테이블'), ['구분', '테이블', '키', '설명', '행 수', '열 수'],
                    table_rows(con, tables), [8, 22, 40, 60, 8, 8])
        write_sheet(wb.create_sheet(f'{title}_컬럼'), HEAD, column_rows(con, tables, sb_labels),
                    [8, 20, 26, 10, 60, 36, 8, 8])
        write_sheet(wb.create_sheet(f'{title}_관계'), ['부모 테이블', '부모 키', '관계', '자식 테이블', '자식 외래키', 'n:n'],
                    relation_rows(con), [20, 30, 10, 20, 30, 40], kind_col=None)
        if title == '핀테크':
            keys = con.execute('select r.metric_key, l.label, r.axis, r.axis_ko, r.points, d.unit, r.help '
                               'from metric_roles r join metric_labels l using(metric_key) '
                               'join metric_defs d using(metric_key) order by r.points desc nulls last, r.axis').fetchall()
            write_sheet(wb.create_sheet('핀테크_지표키'), ['metric_key', '이름', 'axis', '축', '배점', '단위', '계산식'],
                        [list(k) for k in keys], [26, 20, 10, 16, 6, 8, 60], kind_col=None)
        elif title == 'FISIS':
            keys = con.execute('select l.list_no, l.term, l.col_a_nm, l.col_b_nm, count(*) from fisis_lists l '
                               'join fisis_accounts a using(list_no) group by all order by 1').fetchall()
            write_sheet(wb.create_sheet('FISIS_통계표'), ['list_no', '주기', 'a 칸', 'b 칸', '계정 수'],
                        [list(k) for k in keys], [10, 6, 10, 10, 8], kind_col=None)
        else:
            keys = con.execute('select metric_key, label, unit from metric_defs order by metric_key').fetchall()
            write_sheet(wb.create_sheet('저축은행_지표키'), ['metric_key', '이름', '단위'],
                        [list(k) for k in keys], [28, 40, 8], kind_col=None)
        con.close()
    wb.save(OUT)
    print('saved', OUT)


if __name__ == '__main__':
    main()
