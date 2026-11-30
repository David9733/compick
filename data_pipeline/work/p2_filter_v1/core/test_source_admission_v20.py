import copy,json,sys
from pathlib import Path
from unittest.mock import patch
import pytest
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'filter'))
import source_admission_v20 as s
RAW=ROOT/'data/sample49_raw'
MANIFEST=ROOT/'source_recovery_manifest_v20.json'
RECORDS=json.loads((ROOT/'verification/history_v19/filter_candidates_v19_baseline.json').read_text())

@pytest.fixture(scope='module')
def contract():return json.loads(MANIFEST.read_text())

@pytest.fixture(scope='module')
def proposals():return s.fresh_proposals(RAW,RECORDS,ROOT)

def test_actual_review_contract_and_all_four_source_candidates(contract,proposals):
    assert s.verify(RAW,ROOT,contract,RECORDS)==[]
    assert len(proposals[0])==4
    a=s.apply(RAW,RECORDS,MANIFEST)
    assert a['report']['admission_gate']=='PASS'
    assert len(a['report']['promotions'])==4
    assert not a['report']['database_creation_allowed']

def test_original_cells_and_original_cash_blank_preserved():
    before=s.digest(RECORDS);a=s.apply(RAW,RECORDS,MANIFEST)
    assert s.digest(RECORDS)==before
    r=next(x for x in a['records'] if x['corp_code']=='00763701')
    assert r['cash']['interest_paid_operating_2023']['value'] is None
    c=r['interest_adjustment']['operating_interest_adjustment_2023']
    assert c['value']==0 and c['provenance']['original_before_source_recovery_v20']['value'] is None

def test_company_deletion_has_specific_new_violation(contract):
    assert 'source_admission_scope_or_company_set_changed' in s.verify(RAW,ROOT,contract,RECORDS[1:])

@pytest.mark.parametrize('field,value',[('fiscal_year',2023),('fs_div','CFS')])
def test_mixed_target_scope_cannot_receive_an_OFS_promotion(contract,field,value):
    records=copy.deepcopy(RECORDS)
    target=next(r for r in records if r['corp_code']=='00125725');target[field]=value
    assert 'source_admission_record_scope_mismatch' in s.verify(RAW,ROOT,contract,records)
    a=s.apply(RAW,records,MANIFEST)
    assert a['report']['admission_gate']=='BLOCK' and not a['report']['promotions']
    assert 'source_admission_record_scope_mismatch' in a['report']['integrity_issues']

def test_raw_manifest_changed_has_specific_new_violation(contract):
    m=copy.deepcopy(contract);m['raw_manifest_sha256']='0'*64
    assert 'source_admission_original_raw_changed' in s.verify(RAW,ROOT,m,RECORDS)

def test_recovery_code_changed_has_specific_new_violation(contract):
    m=copy.deepcopy(contract);m['reviewed_code_sha256']['filter/cross_filing_cash_v20.py']='0'*64
    assert 'source_admission_reviewed_code_changed:filter/cross_filing_cash_v20.py' in s.verify(RAW,ROOT,m,RECORDS)

def test_source_hash_changed_has_specific_new_violation(contract):
    m=copy.deepcopy(contract);name=next(iter(m['supplemental_files_sha256']));m['supplemental_files_sha256'][name]='0'*64
    assert 'source_admission_supplemental_source_changed:'+name in s.verify(RAW,ROOT,m,RECORDS)

def test_source_path_cannot_escape_package(contract):
    m=copy.deepcopy(contract);m['supplemental_files_sha256']={'../outside':'0'*64}
    assert 'source_admission_supplemental_source_missing_or_unsafe:../outside' in s.verify(RAW,ROOT,m,RECORDS)

def test_missing_mandatory_code_review_has_specific_violation(contract):
    m=copy.deepcopy(contract);del m['reviewed_code_sha256']['filter/source_admission_v20.py']
    assert 'source_admission_mandatory_code_review_missing' in s.verify(RAW,ROOT,m,RECORDS)

def test_failed_independent_review_is_not_approved(contract):
    p=ROOT/contract['independent_review_artifact']['path'];review=json.loads(p.read_text());review['passed']=False
    with patch.object(s.json,'loads',return_value=review):
        assert 'source_admission_independent_review_not_passed' in s.verify(RAW,ROOT,contract,RECORDS)

def test_unexpected_candidate_number_is_atomic_and_blocked(proposals):
    a=copy.deepcopy(proposals);a[0][-1]['value']+=1
    with patch.object(s,'fresh_proposals',return_value=a):result=s.apply(RAW,RECORDS,MANIFEST)
    assert result['report']['admission_gate']=='BLOCK'
    assert any('fresh_candidate_value_or_kind_changed' in x for x in result['report']['integrity_issues'])
    assert result['records']==RECORDS and result['report']['promotions']==[]

def test_candidate_set_changed_is_specific_and_blocked(proposals):
    a=copy.deepcopy(proposals);a[0].pop()
    with patch.object(s,'fresh_proposals',return_value=a):result=s.apply(RAW,RECORDS,MANIFEST)
    assert any('fresh_candidate_set_changed' in x for x in result['report']['integrity_issues'])
    assert result['records']==RECORDS

def test_existing_ready_observation_cannot_be_overwritten(proposals):
    r=copy.deepcopy(RECORDS);cell=next(x for x in r if x['corp_code']=='00125725')['financial']['total_borrowings_2022'];cell.update(value=123,status='ready')
    with patch.object(s,'fresh_proposals',return_value=proposals):a=s.apply(RAW,r,MANIFEST)
    assert any('cannot_overwrite_observed_or_ready_value' in x for x in a['report']['integrity_issues'])
    assert a['records']==r

def test_other_year_panel_is_not_authorized_or_promoted():
    r=copy.deepcopy(RECORDS)
    for x in r:x['fiscal_year']=2025
    a=s.apply(RAW,r,MANIFEST)
    assert a['report']['admission_gate']=='SKIP_OTHER_PANEL' and not a['report']['promotions']
    assert a['records']==r and not a['report']['database_creation_allowed']

def test_preloaded_shadow_module_is_not_trusted():
    import types
    fake=types.ModuleType('prior_note_candidate_v20');fake.__file__='/tmp/not-the-reviewed-module.py'
    with patch.dict(sys.modules,{'prior_note_candidate_v20':fake}):
        with pytest.raises(ValueError,match='runtime_module_origin_mismatch:prior_note_candidate_v20'):
            s.fresh_proposals(RAW,RECORDS,ROOT)
