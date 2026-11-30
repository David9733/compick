import copy,csv
from pathlib import Path
from unittest.mock import patch
import pytest
import r6_filter_v21 as f
import r6_readiness_v25 as h
from pipeline_r6_v25 import apply_reviewed_source,write_current,current_required_missing
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
RECORDS=f.read(ROOT/'verification/current49_r6_v24/filter_candidates_v24.json')
EXPECTED={('01203312','financial','revenue_2022'):558167000000,('00540571','financial','total_borrowings_2024'):0,('00540571','financial','total_borrowings_2023'):0}

@pytest.fixture(scope='module')
def current():
    result=apply_reviewed_source(RAW,RECORDS,ROOT)
    assert result['report']['admission_gate']=='PASS',result['report']
    return result

@pytest.fixture
def exported(tmp_path,current):
    write_current(tmp_path,current['records'],current['report'],150)
    f.save(tmp_path,f.build(current['records'],RAW));return tmp_path


def test_actual_three_source_recoveries_preserve_original_missing(current):
    by={x['corp_code']:x for x in current['records']}
    assert len(current['report']['promotions'])==len(EXPECTED)
    for (cc,section,field),expected in EXPECTED.items():
        old=next(x for x in RECORDS if x['corp_code']==cc)[section][field]
        cell=by[cc][section][field]
        assert old['value'] is None and cell['value']==expected and cell['status']=='ready'
        assert cell['value_kind']!='unresolved' and cell['provenance']


def test_actual_prior150_and_original162_preserved():
    assert len(current_required_missing(RECORDS))==150
    assert len(list(csv.DictReader((ROOT/'r6_sources/required_missing_v18.csv').open(encoding='utf-8-sig'))))==162


def test_new_current147_and_fixed49_keep_every_other_cell(current):
    assert len(current_required_missing(current['records']))==147
    assert len(current['records'])==49
    by={x['corp_code']:x for x in current['records']}
    for r in RECORDS:
        now=by[r['corp_code']]
        for section in ['financial','cash','interest_adjustment','derived_cash','employee']:
            for field,cell in r.get(section,{}).items():
                if (r['corp_code'],section,field) in EXPECTED:continue
                assert now[section][field]==cell


def test_financial_R6_ten_gaps_unchanged_not_claimed_recovered(current):
    a=f.build(RECORDS,RAW);b=f.build(current['records'],RAW)
    assert a==b and b['summary']['unresolved_inputs']==10
    assert b['summary']['all_seven_raw_ratios_ready_companies']==41
    assert b['summary']['conditional_three_year_ready_companies']==40
    assert not b['summary']['aggregate_score_produced']


def test_fresh_current_JSON_and_CSV_roundtrip_match(current,exported):
    assert h.compare_current_outputs(exported,current['records'],current['report'],150)==[]
    assert h.exports.compare_outputs(exported,f.build(current['records'],RAW))==[]

@pytest.mark.parametrize('name',['filter_candidates_v25.json','source_admission_v25.json','current_required_missing_v25.json','current_required_summary_v25.json'])
def test_current_output_delete_has_specific_error(current,exported,name):
    (exported/name).unlink()
    assert {'code':'v25_current_export_missing_or_invalid','file':name} in h.compare_current_outputs(exported,current['records'],current['report'],150)


def test_observed_revenue_zero_fabrication_detected_even_with_other_gaps(current,exported):
    p=exported/'filter_candidates_v25.json';r=f.read(p)
    next(x for x in r if x['corp_code']=='01203312')['financial']['revenue_2022']['value']=0;f.write(p,r)
    assert {'code':'v25_current_export_fresh_mismatch','file':p.name} in h.compare_current_outputs(exported,current['records'],current['report'],150)


def test_missing_CSV_cannot_be_silently_dropped(current,exported):
    (exported/'current_required_missing_v25.csv').unlink()
    assert {'code':'v25_current_missing_CSV_missing_or_invalid'} in h.compare_current_outputs(exported,current['records'],current['report'],150)


def test_empty_CSV_cannot_fake_zero_missing(current,exported):
    (exported/'current_required_missing_v25.csv').write_text('corp_code,section,field,status,value,reason\n')
    assert {'code':'v25_current_missing_CSV_fresh_mismatch'} in h.compare_current_outputs(exported,current['records'],current['report'],150)


def test_source_shadow_module_blocked():
    from filter import targeted_recovery_v25 as source
    with patch.object(source,'__file__','/tmp/unreviewed_employee.py'):
        with pytest.raises(ValueError,match='runtime_module_origin_mismatch'):apply_reviewed_source(RAW,RECORDS,ROOT)


def test_targeted_source_inputs_are_test_fingerprinted():
    fp=h.code_fingerprints()
    assert len([x for x in fp if x.startswith('data/sample49_raw/')])==1080
    assert 'filter/targeted_recovery_v25.py' in fp
    assert 'targeted_recovery_manifest_v25.json' in fp


def test_absent_release_review_is_blocked(tmp_path):
    assert {'code':'v25_independent_review_missing_or_invalid'} in h.release_review_issues(tmp_path)

@pytest.mark.parametrize('malformed',[None,[None],['claimed PASS'],{'passed':True}])
def test_malformed_independent_checks_are_blocked(tmp_path,malformed):
    hashes={}
    for name in h.REVIEW_CODES:
        p=tmp_path/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('test fixture');hashes[name]=h.sha(p)
    for name in ['targeted_recovery_manifest_v25.json','kbank_revenue_manifest_v23.json','employee_partition_manifest_v24.json','r6_contract_v21.json']:f.write(tmp_path/name,{})
    d=tmp_path/'verification/independent_reviews/r6_v25';d.mkdir(parents=True)
    ev=d/'execution.json';f.write(ev,{'passed':True,'failed':0,'actual_checks':1})
    f.write(d/'release_review.json',{'passed':True,'reviewed_code_sha256':hashes,
       'targeted_manifest_sha256':h.sha(tmp_path/'targeted_recovery_manifest_v25.json'),
       'upstream_kbank_manifest_sha256':h.sha(tmp_path/'kbank_revenue_manifest_v23.json'),
       'upstream_employee_manifest_sha256':h.sha(tmp_path/'employee_partition_manifest_v24.json'),
       'r6_contract_sha256':h.sha(tmp_path/'r6_contract_v21.json'),
       'input_scope':{'company_count':49,'fiscal_year':2024,'fs_div':'OFS','recovery_scope':'reported revenue 2022 and explicit annual-end borrowing absence'},
       'checks':malformed,'execution_evidence':{'path':str(ev.relative_to(tmp_path)),'sha256':h.sha(ev)}})
    assert {'code':'v25_independent_review_checks_unproven'} in h.release_review_issues(tmp_path)


def test_saved_allowed_true_does_not_bypass_current147(current,exported):
    f.write(exported/'r6_database_gate_v25.json',{'allowed':True})
    up={'source_integrity_gate':'PASS','integrity_violations':[],'new_employee_promotions':10,'upstream_revenue_promotions':2,'preserved_original_missing_ledger':162,'current_all_required_unresolved':150,'legacy_source_regressions':[]}
    original=h.read
    def load(p):
        if Path(p)==exported/'v24_replay/filter_candidates_v24.json':return copy.deepcopy(RECORDS)
        return original(p)
    with patch.object(h.previous,'evaluate',return_value=up),patch.object(h,'read',side_effect=load),patch.object(h,'release_review_issues',return_value=[]),patch.object(h,'test_gate',return_value='PASS'):
        r=h.evaluate(RAW,exported)
    assert r['database_gate']=='BLOCK' and r['current_all_required_unresolved']==147 and r['R6_current_input_unresolved']==10
    assert f.read(exported/'r6_database_gate_v25.json')['allowed'] is False


def test_new_DB_violation_has_specific_reason_even_when_BLOCK(current,exported):
    up={'source_integrity_gate':'PASS','integrity_violations':[],'new_employee_promotions':10,'upstream_revenue_promotions':2,'preserved_original_missing_ledger':162,'current_all_required_unresolved':150,'legacy_source_regressions':[]}
    original=h.read
    def load(p):
        if Path(p)==exported/'v24_replay/filter_candidates_v24.json':return copy.deepcopy(RECORDS)
        return original(p)
    with patch.object(h.previous,'evaluate',return_value=up),patch.object(h,'read',side_effect=load),patch.object(h,'release_review_issues',return_value=[]),patch.object(h,'test_gate',return_value='PASS'),patch.object(h.exports,'output_database_files',return_value=['unapproved.duckdb']):
        r=h.evaluate(RAW,exported)
    assert {'code':'v25_premature_database_created','files':['unapproved.duckdb']} in r['integrity_violations']


@pytest.mark.parametrize('malformed',[None,[],"claimed PASS",5])
@pytest.mark.parametrize('target',['r6_test_attestation_v25.json','expected_test_nodes_v19.json'])
def test_malformed_test_receipt_or_manifest_returns_invalid_gate(malformed,target):
    original=h.read
    def load(p):
        if Path(p)==ROOT/target:return malformed
        if Path(p)==ROOT/'r6_test_attestation_v25.json':return {'all_passed':True}
        return original(p)
    with patch.object(h,'read',side_effect=load):
        assert h.test_gate()=='NOT_RUN_OR_INVALID'
