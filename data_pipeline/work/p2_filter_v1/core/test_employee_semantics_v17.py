"""Employee-table semantics before CSV/DB: no company-specific exceptions."""
from pathlib import Path
from copy import deepcopy
import json
import sys
import pytest
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'filter'))
import build_nonfin as b

FORMULA='주1) 직원수는 작성기준일 현재 재직중인 직원수입니다. 주4) 1인평균급여액은 연간 급여총액을 작성기준일 현재 재직중인 직원수로 나눈 값입니다.'
MONTHLY='주) 1인평균급여액은 매월 평균급여액(해당월의 급여총액/해당월의 근무인원)을 기재한 것입니다.'

def document(notes=FORMULA,reported=116_000_000,unit=1_000_000):
 return {'직원수':72.,'연간급여총액':4_184_000_000.,'1인평균급여':reported,'단위배수':unit,'급여_인접주석':notes,'rcept_no':'20250417000106','원문_sha256':'a'*64,'급여단위_원문':'(단위: 백만원)'}

@pytest.mark.parametrize('cc',['01357765','12345678','00000001'])
def test_explicit_formula_conflict_is_general_and_preserves_source_average(cc):
 rec={'corp_code':cc,'salary_disclosed':116_000_000.,'salary_상태':'확보','api_rcept_no_v15':'20250417000106'}
 result=b.apply_employee_salary_semantics(rec,document())
 assert result['salary_disclosed'] is None
 assert result['salary_disclosed_original_basis_v17']==116_000_000
 assert result['salary_doc_annual_payroll_krw_v17']==4_184_000_000
 assert result['salary_formula_expected_v17']==pytest.approx(58_111_111.11111111)
 assert result['salary_formula_validation_v17']=='conflict'
 assert result['salary_annual_admissible_v17'] is False
 assert rec['salary_disclosed']==116_000_000

@pytest.mark.parametrize('reported',[58_000_000,59_000_000])
def test_rounding_tolerance_tied_to_display_unit(reported):
 result=b.employee_salary_semantics(document(reported=reported))
 assert result['salary_formula_validation_v17']=='within_display_unit_rounding'
 assert result['salary_semantics_action_v17']=='keep_disclosed_no_replacement'


def test_no_explicit_formula_does_not_infer_payroll_over_yearend_count():
 result=b.employee_salary_semantics(document(notes='연간급여총액에는 퇴직자 급여가 포함됩니다.'))
 assert result['salary_formula_validation_v17']=='not_explicit_current_headcount_formula'
 assert not result['salary_semantics_action_v17'].startswith('quarantine')


def test_average_headcount_formula_does_not_use_yearend_staff():
 result=b.employee_salary_semantics(document(notes='1인평균급여액은 연간급여총액을 월평균 인원수로 나눈 값입니다.'))
 assert result['salary_semantics_basis_v17']=='annual_payroll_divided_average_headcount'
 assert not result['salary_semantics_action_v17'].startswith('quarantine')


def test_monthly_is_not_multiplied_by12():
 rec={'salary_disclosed':5_632_000.,'api_rcept_no_v15':'20250417000106'}
 result=b.apply_employee_salary_semantics(rec,document(notes=MONTHLY,reported=5_632_000))
 assert result['salary_disclosed'] is None
 assert result['salary_disclosed_original_basis_v17']==5_632_000
 assert result['salary_semantics_basis_v17']=='monthly_average_disclosed'
 assert result['salary_annual_admissible_v17'] is False


def test_sum_of_monthly_averages_is_annual_period_not_monthly():
 notes=MONTHLY.replace('을 기재한 것입니다.','의 합을 기재한 것입니다.')
 result=b.employee_salary_semantics(document(notes=notes))
 assert result['salary_semantics_basis_v17']=='annual_sum_of_monthly_average_pay'
 assert not result['salary_semantics_action_v17'].startswith('quarantine')


def test_unrelated_monthly_wording_is_not_salary_evidence():
 result=b.employee_salary_semantics(document(notes='매월 직원 교육을 실시합니다.'))
 assert not result['salary_semantics_action_v17'].startswith('quarantine')


def test_unknown_unit_prevents_arithmetic_quarantine():
 result=b.employee_salary_semantics(document(unit=None))
 assert result['salary_formula_validation_v17']=='unavailable_formula_inputs_or_unit'
 assert not result['salary_semantics_action_v17'].startswith('quarantine')


def test_doc_receipt_mismatch_cannot_admit_annual_salary():
 result=b.apply_employee_salary_semantics({'salary_disclosed':116_000_000,'api_rcept_no_v15':'20250101000000'},document())
 assert result['salary_annual_admissible_v17'] is False


def test_employee_total_retains_adjacent_footnotes_only():
 rows=[['사업부문','성별','직원수','평균근속','연간급여총액','1인평균급여'],['합 계','72','0','72','2.6','4,184','116']]
 secs=[('1. 임원 및 직원 등의 현황',[('P','(단위: 백만원)'),('TABLE',rows),('P',FORMULA),('TABLE',[['다른표','금액'],['임원','1']]),('P',MONTHLY)])]
 doc=b.doc_employee_total(secs)
 assert doc['급여_인접주석']==FORMULA
 assert doc['연간급여총액']==4_184_000_000
 assert doc['1인평균급여']==116_000_000
 assert b.employee_salary_semantics(doc)['salary_formula_validation_v17']=='conflict'


def test_employee_rows_applies_guard_before_any_csv_write(tmp_path):
 (tmp_path/'emp').mkdir()
 common=dict(corp_code='12345678',stlm_dt='2024-12-31',rcept_no='20250417000106')
 rows=[dict(common,fo_bbm='전체',sexdstn='남',sm='50',rgllbr_co='50',cnttk_co='0',avrg_cnwk_sdytrn='2.6',jan_salary_am='68000000'),dict(common,fo_bbm='전체',sexdstn='여',sm='22',rgllbr_co='22',cnttk_co='0',avrg_cnwk_sdytrn='2.6',jan_salary_am='47000000')]
 (tmp_path/'emp/12345678_2024.json').write_text(json.dumps(dict(status='000',list=rows)))
 doc=document();doc.update(평균근속=2.6,근거='직원표 합계행',corp_code='12345678',사업연도=2024)
 result=b.employee_rows(tmp_path,2024,{'12345678':doc})[0]
 assert result['salary_disclosed'] is None
 assert result['salary_disclosed_original_basis_v17']==116_000_000
 assert result['salary_annual_admissible_v17'] is False
 assert result['api_rcept_no_v15']==result['salary_doc_receipt_v17']


def test_observed_document_total_can_supply_pay_when_api_detail_blank(tmp_path):
 (tmp_path/'emp').mkdir()
 common=dict(corp_code='12345678',stlm_dt='2024-12-31',rcept_no='20250417000106',fo_bbm='전체')
 rows=[dict(common,sexdstn='남',sm='14',rgllbr_co='14',cnttk_co='0',avrg_cnwk_sdytrn='6.25',jan_salary_am='75000000'),dict(common,sexdstn='여',sm='-',rgllbr_co='-',cnttk_co='-',avrg_cnwk_sdytrn='-',jan_salary_am='-')]
 (tmp_path/'emp/12345678_2024.json').write_text(json.dumps(dict(status='000',list=rows)))
 doc=document(notes='',reported=75_000_000);doc.update(직원수=14.,평균근속=6.25,근거='직원표 합계행',corp_code='12345678',사업연도=2024)
 result=b.employee_rows(tmp_path,2024,{'12345678':doc})[0]
 assert result['emp_total'] is None  # Unknown API cell stays unknown.
 assert result['salary_disclosed']==75_000_000
 assert result['원문_집계대조_v17']=='direct_document_total_API_detail_incomplete'
 assert result['salary_annual_admissible_v17'] is True


def test_conflicting_complete_api_headcount_does_not_admit_document_pay(tmp_path):
 (tmp_path/'emp').mkdir()
 common=dict(corp_code='12345678',stlm_dt='2024-12-31',rcept_no='20250417000106',fo_bbm='전체')
 rows=[dict(common,sexdstn='남',sm='14',rgllbr_co='14',cnttk_co='0',avrg_cnwk_sdytrn='6.25',jan_salary_am='75000000'),dict(common,sexdstn='여',sm='1',rgllbr_co='1',cnttk_co='0',avrg_cnwk_sdytrn='6.25',jan_salary_am='75000000')]
 (tmp_path/'emp/12345678_2024.json').write_text(json.dumps(dict(status='000',list=rows)))
 doc=document(notes='',reported=75_000_000);doc.update(직원수=14.,평균근속=6.25,근거='직원표 合計행',corp_code='12345678',사업연도=2024)
 result=b.employee_rows(tmp_path,2024,{'12345678':doc})[0]
 assert result['emp_total']==15
 assert result['salary_disclosed'] is None
 assert result['salary_doc_average_krw_v17']==75_000_000
 assert result['원문_집계대조_v17']=='complete_API_document_total_conflict'
 assert result['salary_annual_admissible_v17'] is False

@pytest.mark.parametrize('field,value,issue',[('직원표_기준일_v17','2023-12-31','기준일'),('원문_법인코드_v17','99999999','본문 법인코드')])
def test_employee_document_embedded_identity_or_date_conflict(field,value,issue,tmp_path):
 common=dict(corp_code='12345678',stlm_dt='2024-12-31',rcept_no='20250417000106',fo_bbm='전체',sexdstn='남')
 doc=document();doc.update(corp_code='12345678',사업연도=2024);doc[field]=value
 payload={'status':'000'}
 problems,receipt=b.employee_provenance(tmp_path/'12345678_2024.json',payload,[common],'12345678',2024,doc)
 assert any(issue in p for p in problems)
 assert receipt=='20250417000106'


def test_literal_source_blank_is_preserved_separately_from_parse_failure():
 rows=[['사업부문','성별','직원수','평균근속','연간급여총액','1인평균급여'],['합 계','72','0','72','-','4,184','잘못된숫자']]
 doc=b.doc_employee_total([('1. 임원 및 직원 등의 현황',[('P','(단위: 백만원)'),('TABLE',rows)])])
 assert doc['평균근속_원문값']=='-'
 assert doc['평균급여_원문값']=='잘못된숫자'
 assert doc['평균근속'] is None and doc['1인평균급여'] is None
 checked=b.apply_employee_salary_semantics({'salary_disclosed':None},doc)
 assert checked['tenure_doc_raw_value_v17']=='-'
 assert checked['salary_doc_raw_value_v17']=='잘못된숫자'


def test_missing_primary_preserves_api_mean_but_does_not_admit_annual_comparison():
 row=b.apply_employee_salary_semantics({'salary_disclosed':50_000_000,'salary_상태':'확보'},None)
 assert row['salary_disclosed'] is None
 assert row['salary_disclosed_original_basis_v17']==50_000_000
 assert row['salary_annual_admissible_v17'] is False
 assert row['salary_semantics_basis_v17']=='period_unverified_without_matching_primary'
 assert '기간근거 미확인' in row['salary_상태']


def test_department_subtotal_is_not_company_total():
 rows=[['사업부문','성별','직원수','평균근속','연간급여총액','1인평균급여'],['소계','10','0','10','2.6','100','10'],['합 계','72','0','72','2.6','4,184','116']]
 doc=b.doc_employee_total([('직원 현황',[('P','(단위: 백만원)'),('TABLE',rows)])])
 assert doc['직원수']==72 and doc['1인평균급여']==116_000_000
 assert doc['직원표_회사합계후보수_v17']==1

@pytest.mark.parametrize('other_count,expected',[(72,'identical_multiple_totals'),(73,'conflicting_multiple_totals')])
def test_multiple_document_company_totals_require_equal_values(other_count,expected):
 rows=[['사업부문','성별','직원수','평균근속','연간급여총액','1인평균급여'],['합 계','72','0','72','2.6','4,184','116'],['총 계',str(other_count),'0',str(other_count),'2.6','4,184','116']]
 doc=b.doc_employee_total([('직원 현황',[('P','(단위: 백만원)'),('TABLE',rows)])])
 assert doc['직원표_회사합계검증_v17']==expected
 assert doc['직원표_회사합계후보수_v17']==2
 if other_count!=72:assert doc['직원수'] is None and doc['1인평균급여'] is None
 else:assert doc['직원수']==72

@pytest.mark.parametrize('other_salary,expected', [('116,000,000','identical_multiple_totals'),('120000000','conflicting_multiple_totals')])
def test_multiple_api_company_totals_require_same_semantic_values(tmp_path,other_salary,expected):
 (tmp_path/'emp').mkdir()
 common=dict(corp_code='12345678',stlm_dt='2024-12-31',rcept_no='20250417000106',sexdstn='',sm='72',rgllbr_co='72',cnttk_co='0',avrg_cnwk_sdytrn='2.6')
 rows=[dict(common,fo_bbm='소계',sm='10',jan_salary_am='10000000'),dict(common,fo_bbm='합계',jan_salary_am='116000000'),dict(common,fo_bbm='전체',jan_salary_am=other_salary)]
 (tmp_path/'emp/12345678_2024.json').write_text(json.dumps(dict(status='000',list=rows)))
 doc=document(notes='');doc.update(평균근속=2.6,근거='직원표 합계행',corp_code='12345678',사업연도=2024)
 result=b.employee_rows(tmp_path,2024,{'12345678':doc})[0]
 assert result['api_company_total_candidate_count_v17']==2
 assert result['api_company_total_validation_v17']==expected
 if expected=='conflicting_multiple_totals':
  assert result['emp_total'] is None and result['salary_disclosed'] is None
 else:assert result['emp_total']==72 and result['salary_disclosed']==116_000_000
