import copy,csv
from pathlib import Path
from unittest.mock import patch
import pytest
import r6_filter_v21 as f
import r6_readiness_v24 as h
from pipeline_r6_v24 import apply_reviewed_partition,write_current,current_required_missing
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
RECORDS=f.read(ROOT/'verification/current49_r6_v23/filter_candidates_v23.json')
EXPECTED={'00125725':0,'00158963':0,'00264671':0,'00365758':0,'00407285':0,'00447487':0,'00492894':27,'00540571':0,'00543107':0,'01505186':0}

@pytest.fixture(scope='module')
def current():
    result=apply_reviewed_partition(RAW,RECORDS,ROOT)
    assert result['report']['admission_gate']=='PASS',result['report']
    return result

@pytest.fixture
def exported(tmp_path,current):
    write_current(tmp_path,current['records'],current['report'],160)
    f.save(tmp_path,f.build(current['records'],RAW));return tmp_path


def test_actual_ten_counts_derive_from_unique_partition_and_originals_stay_blank(current):
    by={x['corp_code']:x for x in current['records']}
    assert len(current['report']['promotions'])==10
    for cc,expected in EXPECTED.items():
        old=next(x for x in RECORDS if x['corp_code']==cc)['employee']['emp_contract']
        cell=by[cc]['employee']['emp_contract']
        assert old['value'] is None and cell['value']==expected and cell['status']=='ready'
        assert cell['value_kind']=='derived_partition_sum'
        assert cell['provenance']


def test_actual_current150_keeps_prior160_and_original162():
    assert len(current_required_missing(RECORDS))==160
    assert len(list(csv.DictReader((ROOT/'r6_sources/required_missing_v18.csv').open(encoding='utf-8-sig'))))==162


def test_new_current150_and_fixed49_keep_every_other_cell(current):
    assert len(current_required_missing(current['records']))==150
    assert len(current['records'])==49
    by={x['corp_code']:x for x in current['records']}
    for r in RECORDS:
        now=by[r['corp_code']]
        for section in ['financial','cash','interest_adjustment','derived_cash','employee']:
            for field,cell in r.get(section,{}).items():
                if r['corp_code'] in EXPECTED and section=='employee' and field=='emp_contract':continue
                assert now[section][field]==cell


def test_financial_R6_ten_gaps_unchanged_not_claimed_recovered(current):
    a=f.build(RECORDS,RAW);b=f.build(current['records'],RAW)
    assert a==b and b['summary']['unresolved_inputs']==10
    assert b['summary']['all_seven_raw_ratios_ready_companies']==41
    assert b['summary']['conditional_three_year_ready_companies']==40
    assert not b['summary']['aggregate_score_produced']


def test_fresh_current_JSON_and_CSV_roundtrip_match(current,exported):
    assert h.compare_current_outputs(exported,current['records'],current['report'],160)==[]
    assert h.previous.previous.compare_outputs(exported,f.build(current['records'],RAW))==[]

@pytest.mark.parametrize('name',['filter_candidates_v24.json','employee_admission_v24.json','current_required_missing_v24.json','current_required_summary_v24.json'])
def test_current_output_delete_has_specific_error(current,exported,name):
    (exported/name).unlink()
    assert {'code':'v24_current_export_missing_or_invalid','file':name} in h.compare_current_outputs(exported,current['records'],current['report'],160)


def test_27_to_zero_fabrication_detected_even_with_other_gaps(current,exported):
    p=exported/'filter_candidates_v24.json';r=f.read(p);next(x for x in r if x['corp_code']=='00492894')['employee']['emp_contract']['value']=0;f.write(p,r)
    assert {'code':'v24_current_export_fresh_mismatch','file':p.name} in h.compare_current_outputs(exported,current['records'],current['report'],160)


def test_missing_CSV_cannot_be_silently_dropped(current,exported):
    (exported/'current_required_missing_v24.csv').unlink()
    assert {'code':'v24_current_missing_CSV_missing_or_invalid'} in h.compare_current_outputs(exported,current['records'],current['report'],160)


def test_empty_CSV_cannot_fake_zero_missing(current,exported):
    (exported/'current_required_missing_v24.csv').write_text('corp_code,section,field,status,value,reason\n')
    assert {'code':'v24_current_missing_CSV_fresh_mismatch'} in h.compare_current_outputs(exported,current['records'],current['report'],160)


def test_employee_shadow_module_blocked():
    from filter import employee_partition_v24 as source
    with patch.object(source,'__file__','/tmp/unreviewed_employee.py'):
        with pytest.raises(ValueError,match='runtime_module_origin_mismatch'):apply_reviewed_partition(RAW,RECORDS,ROOT)


def test_employee_source_inputs_are_test_fingerprinted():
    fp=h.code_fingerprints()
    assert len([x for x in fp if x.startswith('data/sample49_raw/')])==1080
    assert 'filter/employee_partition_v24.py' in fp
    assert 'employee_partition_manifest_v24.json' in fp


def test_absent_release_review_is_blocked(tmp_path):
    assert {'code':'v24_independent_review_missing_or_invalid'} in h.release_review_issues(tmp_path)

@pytest.mark.parametrize('malformed',[None,[None],['claimed PASS'],{'passed':True}])
def test_malformed_independent_checks_are_blocked(tmp_path,malformed):
    hashes={}
    for name in h.REVIEW_CODES:
        p=tmp_path/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('test fixture');hashes[name]=h.sha(p)
    for name in ['employee_partition_manifest_v24.json','kbank_revenue_manifest_v23.json','r6_contract_v21.json']:f.write(tmp_path/name,{})
    d=tmp_path/'verification/independent_reviews/r6_v24';d.mkdir(parents=True)
    ev=d/'execution.json';f.write(ev,{'passed':True,'failed':0,'actual_checks':1})
    f.write(d/'release_review.json',{'passed':True,'reviewed_code_sha256':hashes,
       'employee_manifest_sha256':h.sha(tmp_path/'employee_partition_manifest_v24.json'),
       'upstream_kbank_manifest_sha256':h.sha(tmp_path/'kbank_revenue_manifest_v23.json'),
       'r6_contract_sha256':h.sha(tmp_path/'r6_contract_v21.json'),
       'input_scope':{'company_count':49,'fiscal_year':2024,'fs_div':'OFS','employee_population':'same legal issuer at 2024-12-31'},
       'checks':malformed,'execution_evidence':{'path':str(ev.relative_to(tmp_path)),'sha256':h.sha(ev)}})
    assert {'code':'v24_independent_review_checks_unproven'} in h.release_review_issues(tmp_path)


def test_saved_allowed_true_does_not_bypass_current150(current,exported):
    f.write(exported/'r6_database_gate_v24.json',{'allowed':True})
    up={'source_integrity_gate':'PASS','integrity_violations':[],'new_source_promotions':2,'preserved_baseline_legacy_unresolved':162,'current_all_required_unresolved':160,'legacy_source_regressions':[]}
    original=h.read
    def load(p):
        if Path(p)==exported/'v23_replay/filter_candidates_v23.json':return copy.deepcopy(RECORDS)
        return original(p)
    with patch.object(h.previous,'evaluate',return_value=up),patch.object(h,'read',side_effect=load),patch.object(h,'release_review_issues',return_value=[]),patch.object(h,'test_gate',return_value='PASS'):
        r=h.evaluate(RAW,exported)
    assert r['database_gate']=='BLOCK' and r['current_all_required_unresolved']==150 and r['R6_current_input_unresolved']==10
    assert f.read(exported/'r6_database_gate_v24.json')['allowed'] is False


def test_new_DB_violation_has_specific_reason_even_when_BLOCK(current,exported):
    up={'source_integrity_gate':'PASS','integrity_violations':[],'new_source_promotions':2,'preserved_baseline_legacy_unresolved':162,'current_all_required_unresolved':160,'legacy_source_regressions':[]}
    original=h.read
    def load(p):
        if Path(p)==exported/'v23_replay/filter_candidates_v23.json':return copy.deepcopy(RECORDS)
        return original(p)
    with patch.object(h.previous,'evaluate',return_value=up),patch.object(h,'read',side_effect=load),patch.object(h,'release_review_issues',return_value=[]),patch.object(h,'test_gate',return_value='PASS'),patch.object(h.previous.previous,'output_database_files',return_value=['unapproved.duckdb']):
        r=h.evaluate(RAW,exported)
    assert {'code':'v24_premature_database_created','files':['unapproved.duckdb']} in r['integrity_violations']
