import copy,csv
from pathlib import Path
from unittest.mock import patch
import pytest
import r6_filter_v21 as f
import r6_readiness_v26 as h
from pipeline_r6_v26 import apply_reviewed_source,write_current,current_required_missing
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
RECORDS=f.read(ROOT/'verification/current49_r6_v25/filter_candidates_v25.json')
EXPECTED={('00540571','financial','total_borrowings_2022'):0,('01414422','financial','total_borrowings_2022'):0,('01414422','financial','total_borrowings_2023'):0}
UP={'source_integrity_gate':'PASS','source_admission_gate':'PASS','integrity_violations':[],'new_source_promotions':3,'upstream_employee_promotions':10,'upstream_revenue_promotions':2,'preserved_original_missing_ledger':162,'current_all_required_unresolved':147,'legacy_source_regressions':[],'test_gate':'PASS'}

@pytest.fixture(scope='module')
def current():
    result=apply_reviewed_source(RAW,RECORDS,ROOT)
    assert result['report']['admission_gate']=='PASS',result['report']
    return result

@pytest.fixture
def exported(tmp_path,current):
    write_current(tmp_path,current['records'],current['report'],147)
    f.save(tmp_path,f.build(current['records'],RAW));return tmp_path

def load_with_baseline(exported):
    original=h.read
    def load(p):
        if Path(p)==exported/'v25_replay/filter_candidates_v25.json':return copy.deepcopy(RECORDS)
        return original(p)
    return load


def test_actual_three_source_recoveries_preserve_original_missing(current):
    by={x['corp_code']:x for x in current['records']}
    assert len(current['report']['promotions'])==len(EXPECTED)
    for (cc,section,field),expected in EXPECTED.items():
        old=next(x for x in RECORDS if x['corp_code']==cc)[section][field]
        cell=by[cc][section][field]
        assert old['value'] is None and cell['value']==expected and cell['status']=='ready'
        assert cell['provenance']['original_before_targeted_recovery_v26']==old and cell['value_kind']!='unresolved'


def test_actual_prior147_and_original162_preserved():
    assert len(current_required_missing(RECORDS))==147
    assert len(list(csv.DictReader((ROOT/'r6_sources/required_missing_v18.csv').open(encoding='utf-8-sig'))))==162


def test_new_current144_and_fixed49_keep_every_other_cell(current):
    assert len(current_required_missing(current['records']))==144 and len(current['records'])==49
    old={r['corp_code']:r for r in RECORDS}
    for r in current['records']:
        o=old[r['corp_code']]
        for section,values in r.items():
            if not isinstance(values,dict):assert values==o[section];continue
            for k,v in values.items():
                if (r['corp_code'],section,k) not in EXPECTED:assert v==o[section][k]


def test_R6_inputs_unchanged_by_non_R6_borrowing_cells(current):
    before=f.build(RECORDS,RAW)['summary'];after=f.build(current['records'],RAW)['summary']
    assert before['unresolved_inputs']==after['unresolved_inputs']==10
    assert after['all_seven_raw_ratios_ready_companies']==41


def test_current_exports_roundtrip(current,exported):
    assert h.compare_current_outputs(exported,current['records'],current['report'],147)==[]


@pytest.mark.parametrize('name',['filter_candidates_v26.json','source_admission_v26.json','current_required_missing_v26.json','current_required_summary_v26.json'])
def test_current_output_delete_has_specific_error(current,exported,name):
    (exported/name).unlink()
    assert {'code':'v26_current_export_missing_or_invalid','file':name} in h.compare_current_outputs(exported,current['records'],current['report'],147)


def test_current_output_value_tamper_detected(current,exported):
    rows=f.read(exported/'filter_candidates_v26.json');next(r for r in rows if r['corp_code']=='00540571')['financial']['total_borrowings_2022']['value']=1
    f.write(exported/'filter_candidates_v26.json',rows)
    assert {'code':'v26_current_export_fresh_mismatch','file':'filter_candidates_v26.json'} in h.compare_current_outputs(exported,current['records'],current['report'],147)


def test_missing_CSV_zero_fill_detected(current,exported):
    p=exported/'current_required_missing_v26.csv';rows=list(csv.DictReader(p.open(encoding='utf-8-sig')));rows[0]['value']='0'
    with p.open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,['corp_code','section','field','status','value','reason']);w.writeheader();w.writerows(rows)
    assert {'code':'v26_current_missing_CSV_fresh_mismatch'} in h.compare_current_outputs(exported,current['records'],current['report'],147)


def test_source_shadow_module_blocked():
    from filter import targeted_recovery_v26 as source
    with patch.object(source,'__file__','/tmp/unreviewed_source.py'):
        with pytest.raises(ValueError,match='v26_source_runtime_module_origin_mismatch'):apply_reviewed_source(RAW,RECORDS,ROOT)


def test_targeted_source_inputs_are_test_fingerprinted():
    fp=h.code_fingerprints()
    assert len([x for x in fp if x.startswith('data/sample49_raw/')])==1080
    for n in ['filter/targeted_recovery_v26.py','targeted_recovery_manifest_v26.json','filter/targeted_recovery_v25.py','targeted_recovery_manifest_v25.json']:assert n in fp
    assert len([x for x in fp if x.startswith('supplemental_v26/public/')])==30


def test_absent_release_review_is_blocked(tmp_path):
    assert {'code':'v26_independent_review_missing_or_invalid'} in h.release_review_issues(tmp_path)


@pytest.mark.parametrize('malformed',[None,[None],['claimed PASS'],{'passed':True}])
def test_malformed_independent_checks_are_blocked(tmp_path,malformed):
    hashes={}
    for name in h.REVIEW_CODES:
        p=tmp_path/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('test fixture');hashes[name]=h.sha(p)
    for name in ['targeted_recovery_manifest_v26.json','targeted_recovery_manifest_v25.json','r6_contract_v21.json']:f.write(tmp_path/name,{})
    d=tmp_path/'verification/independent_reviews/r6_v26';d.mkdir(parents=True)
    ev=d/'execution.json';f.write(ev,{'passed':True,'failed':0,'actual_checks':1})
    f.write(d/'release_review.json',{'passed':True,'reviewed_code_sha256':hashes,
       'targeted_manifest_sha256':h.sha(tmp_path/'targeted_recovery_manifest_v26.json'),
       'upstream_v25_manifest_sha256':h.sha(tmp_path/'targeted_recovery_manifest_v25.json'),
       'r6_contract_sha256':h.sha(tmp_path/'r6_contract_v21.json'),'input_scope':h.INPUT_SCOPE,
       'checks':malformed,'execution_evidence':{'path':str(ev.relative_to(tmp_path)),'sha256':h.sha(ev)}})
    assert {'code':'v26_independent_review_checks_unproven'} in h.release_review_issues(tmp_path)


def test_saved_allowed_true_does_not_bypass_current144(current,exported):
    f.write(exported/'r6_database_gate_v26.json',{'allowed':True})
    with patch.object(h.previous,'evaluate',return_value=UP),patch.object(h,'read',side_effect=load_with_baseline(exported)),patch.object(h,'release_review_issues',return_value=[]),patch.object(h,'test_gate',return_value='PASS'):
        r=h.evaluate(RAW,exported)
    assert r['source_integrity_gate']=='PASS',r['integrity_violations']
    assert r['database_gate']=='BLOCK' and r['current_all_required_unresolved']==144 and r['R6_current_input_unresolved']==10
    assert f.read(exported/'r6_database_gate_v26.json')['allowed'] is False


def test_upstream_v25_integrity_failure_blocks_with_reason(current,exported):
    up=dict(UP,source_integrity_gate='BLOCK',integrity_violations=[{'code':'x'}])
    with patch.object(h.previous,'evaluate',return_value=up),patch.object(h,'read',side_effect=load_with_baseline(exported)),patch.object(h,'release_review_issues',return_value=[]),patch.object(h,'test_gate',return_value='PASS'):
        r=h.evaluate(RAW,exported)
    assert r['source_integrity_gate']=='BLOCK' and {'code':'v26_upstream_source_integrity_failed','details':[{'code':'x'}]} in r['integrity_violations']


def test_new_DB_violation_has_specific_reason_even_when_BLOCK(current,exported):
    with patch.object(h.previous,'evaluate',return_value=UP),patch.object(h,'read',side_effect=load_with_baseline(exported)),patch.object(h,'release_review_issues',return_value=[]),patch.object(h,'test_gate',return_value='PASS'),patch.object(h.exports,'output_database_files',return_value=['unapproved.duckdb']):
        r=h.evaluate(RAW,exported)
    assert {'code':'v26_premature_database_created','files':['unapproved.duckdb']} in r['integrity_violations']


def test_require_database_readiness_raises_while_gaps_remain(current,exported):
    with patch.object(h.previous,'evaluate',return_value=UP),patch.object(h,'read',side_effect=load_with_baseline(exported)),patch.object(h,'release_review_issues',return_value=[]),patch.object(h,'test_gate',return_value='PASS'):
        with pytest.raises(RuntimeError,match='R6_V26_DB_CREATION_BLOCKED'):h.require_database_readiness(RAW,exported)


@pytest.mark.parametrize('malformed',[None,[],"claimed PASS",5])
@pytest.mark.parametrize('target',['r6_test_attestation_v26.json','expected_test_nodes_v19.json'])
def test_malformed_test_receipt_or_manifest_returns_invalid_gate(malformed,target):
    original=h.read
    def load(p):
        if Path(p)==ROOT/target:return malformed
        if Path(p)==ROOT/'r6_test_attestation_v26.json':return {'all_passed':True}
        return original(p)
    with patch.object(h,'read',side_effect=load):
        assert h.test_gate()=='NOT_RUN_OR_INVALID'
