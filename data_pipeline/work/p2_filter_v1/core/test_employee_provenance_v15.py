"""Employee salary/tenure must not inherit figures from an incompatible receipt."""
import json,hashlib,sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'filter'))
from build_nonfin import employee_rows

def employee(**extra):
 return dict(corp_code='00000001',rcept_no='20250301000001',stlm_dt='2024-12-31',fo_bbm='전체',sexdstn='계',sm='10',avrg_cnwk_sdytrn='5',jan_salary_am='50000000',**extra)
def build(tmp_path,rows,doc=None,proof=None):
 p=tmp_path/'emp/00000001_2024.json';p.parent.mkdir(parents=True);p.write_text(json.dumps({'status':'000','list':rows}),encoding='utf-8')
 if proof is not None:
  if proof=='valid':proof={'request':{'endpoint':'empSttus.json','params':{'corp_code':'00000001','bsns_year':'2024','reprt_code':'11011'}},'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
  p.with_suffix('.request.json').write_text(json.dumps(proof))
 return employee_rows(tmp_path,2024,{'00000001':doc} if doc else {})[0]
def doc(receipt='20250301000001'):
 return {'직원수':10,'평균근속':5,'1인평균급여':60000000,'근거':'synthetic','rcept_no':receipt,'corp_code':'00000001','사업연도':2024}

def test_same_count_different_document_receipt_quarantines_salary_and_tenure(tmp_path):
 x=build(tmp_path,[employee()],doc('20250302000001'))
 assert x['emp_total']==10
 assert x['salary_disclosed'] is None and x['tenure_disclosed'] is None
 assert x['salary_disclosed_original_v15']==50000000
 assert '접수번호 불일치' in x['employee_provenance_issues_v15']

def test_compatible_source_preserves_api_disclosure(tmp_path):
 x=build(tmp_path,[employee()],doc(),proof='valid')
 assert x['salary_disclosed']==50000000
 assert x['tenure_disclosed']==5
 assert x['employee_provenance_validation_v15']=='metadata_checked'

@pytest.mark.parametrize('field,bad',[('corp_code','00000002'),('stlm_dt','2023-12-31'),('reprt_code','11012'),('bsns_year','2023'),('rcept_no','BAD')])
def test_present_employee_metadata_must_match_requested_company_year(tmp_path,field,bad):
 r=employee();r[field]=bad;x=build(tmp_path,[r])
 assert x['salary_disclosed'] is None
 assert x['employee_provenance_validation_v15']=='quarantined_source_mismatch'

def test_mixed_employee_receipts_do_not_pass_equal_headcount(tmp_path):
 a=employee();a.update(fo_bbm='부문1',sexdstn='남',sm='5')
 b=employee();b.update(fo_bbm='부문2',sexdstn='여',sm='5',rcept_no='20250302000001')
 x=build(tmp_path,[a,b],doc())
 assert x['emp_total']==10
 assert x['salary_disclosed'] is None
 assert '접수번호' in x['employee_provenance_issues_v15']

def test_request_sidecar_hash_mismatch_quarantines_values(tmp_path):
 proof={'request':{'endpoint':'empSttus.json','params':{'corp_code':'00000001','bsns_year':'2024','reprt_code':'11011'}},'sha256':'BAD'}
 x=build(tmp_path,[employee()],proof=proof)
 assert x['salary_disclosed'] is None
 assert 'SHA256' in x['employee_provenance_issues_v15']

def test_legacy_fixture_without_metadata_remains_explicitly_unverified(tmp_path):
 r=employee()
 for key in ('corp_code','stlm_dt','rcept_no'):r.pop(key)
 x=build(tmp_path,[r])
 assert x['salary_disclosed'] is None
 assert x['salary_disclosed_original_basis_v17']==50000000
 assert x['salary_annual_admissible_v17'] is False
 assert x['employee_provenance_validation_v15']=='legacy_metadata_unverified'

def test_document_salary_cannot_fill_from_other_receipt(tmp_path):
 r=employee();r.update(fo_bbm='부문',sexdstn='남',sm='10')
 x=build(tmp_path,[r],doc('20250302000001'))
 assert x['salary_disclosed'] is None
 assert x['원문_1인평균급여']==60000000


def test_partial_real_api_metadata_is_not_treated_like_legacy_fixture(tmp_path):
 r=employee();r.pop('corp_code')
 x=build(tmp_path,[r])
 assert x['salary_disclosed'] is None
 assert '메타데이터 일부 누락' in x['employee_provenance_issues_v15']
