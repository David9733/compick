"""The current independent admission review must bind code, raw and upstream evidence."""
import copy,json,shutil
from pathlib import Path
import pytest
import readiness_harness_v18 as h
ROOT=Path(__file__).resolve().parent
RAW=ROOT/'data/sample49_raw'
def codes():
 return next(p['company_codes'] for p in json.loads((ROOT/'expected_universe_v18.json').read_text())['panels'] if p['fiscal_year']==2024 and p['scope']=='OFS')
@pytest.fixture
def shadow(tmp_path,monkeypatch):
 approval=json.loads((ROOT/'employee_admission_independent_review_v19.json').read_text())
 for rel in ['filter/employee_admission_v19.py','filter/employee_header_grid_v19.py','employee_admission_independent_review_v19.json',approval['upstream_review']['path']]:
  target=tmp_path/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,target)
 monkeypatch.setattr(h,'ROOT',tmp_path)
 return tmp_path,approval
def test_current_review_binding_has_no_issue():
 assert h.employee_independent_review_issue(RAW,codes()) is None
@pytest.mark.parametrize('mutate,expected',[
 (lambda a:a.update(passed=False),'employee_admission_independent_review_not_passed'),
 (lambda a:a['reviewed_code_sha256'].update({'employee_admission_v19.py':'0'*64}),'employee_admission_independent_review_code_changed'),
 (lambda a:a['scope'].update(fiscal_year=2025),'employee_admission_independent_review_scope_mismatch'),
 (lambda a:a['source_manifest'].update(sha256='0'*64),'employee_admission_independent_review_source_changed'),
 (lambda a:a['upstream_review'].update(sha256='0'*64),'employee_admission_review_artifact_hash_changed'),
 (lambda a:a['upstream_review'].update(path='../outside.json'),'employee_admission_review_artifact_path_invalid'),
])
def test_review_mutations_have_specific_reason(shadow,mutate,expected):
 root,approval=shadow;mutate(approval);(root/'employee_admission_independent_review_v19.json').write_text(json.dumps(approval))
 assert h.employee_independent_review_issue(RAW,codes())==expected
@pytest.mark.parametrize('mutation,expected',[
 (lambda r:r.update(passed=True,reviewed_code_sha256={}), 'employee_admission_review_artifact_binding_mismatch'),
 (lambda r:r['tests'].update(independent_passed=True), 'employee_admission_independent_review_execution_unproven'),
])
def test_rehashed_but_invalid_upstream_content_is_not_approval(shadow,mutation,expected):
 root,approval=shadow;artifact=root/approval['upstream_review']['path'];value=json.loads(artifact.read_text());mutation(value);artifact.write_text(json.dumps(value));import hashlib
 approval['upstream_review']['sha256']=hashlib.sha256(artifact.read_bytes()).hexdigest();(root/'employee_admission_independent_review_v19.json').write_text(json.dumps(approval))
 assert h.employee_independent_review_issue(RAW,codes())==expected
