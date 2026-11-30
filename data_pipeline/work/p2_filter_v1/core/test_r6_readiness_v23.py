import copy
import csv
import json
from pathlib import Path
from unittest.mock import patch
import pytest
import r6_filter_v21 as f
import r6_readiness_v23 as h
from filter.kbank_revenue_v23 import apply
from pipeline_r6_v23 import current_required_missing,write_current
ROOT=Path(__file__).resolve().parent
RAW=ROOT/'data/sample49_raw'
RECORDS=f.read(ROOT/'verification/current49_v20/filter_candidates_v18.json')

@pytest.fixture(scope='module')
def current():
    result=apply(RAW,RECORDS,ROOT)
    assert result['report']['admission_gate']=='PASS',result['report']
    return result

@pytest.fixture
def exported(tmp_path,current):
    write_current(tmp_path,current['records'],current['report'])
    f.save(tmp_path,f.build(current['records'],RAW))
    return tmp_path


def test_actual_current160_and_preserved_baseline162_are_separate(current):
    assert len(current_required_missing(RECORDS))==162
    assert len(current_required_missing(current['records']))==160
    assert len(current['report']['promotions'])==2
    assert len(list(csv.DictReader((ROOT/'r6_sources/required_missing_v18.csv').open(encoding='utf-8-sig'))))==162


def test_actual_R6_539_inputs_ten_missing_and_two_more_ratios(current):
    r=f.build(current['records'],RAW)
    assert len(r['inputs'])==539 and len(r['unresolved'])==10
    assert r['summary']['metric_numeric_ready']=={'g':49,'a':49,'p':49,'r':49,'e':49,'q':47,'c':43}
    assert r['summary']['all_seven_raw_ratios_ready_companies']==41
    assert r['summary']['conditional_three_year_ready_companies']==40
    assert r['summary']['semantic_integrity_issues']==[]
    assert not r['summary']['aggregate_score_produced']


def test_source_admission_changes_only_authorized_two_cells_and_never_original(current):
    by={r['corp_code']:r for r in current['records']};changes=[]
    for original in RECORDS:
        now=by[original['corp_code']]
        for section in ['financial','cash','interest_adjustment','derived_cash','employee']:
            for field,cell in original.get(section,{}).items():
                if now[section][field]!=cell:changes.append((original['corp_code'],section,field))
    assert sorted(changes)==[('01203312','financial','revenue_2023'),('01203312','financial','revenue_2024')]
    kb=next(r for r in RECORDS if r['corp_code']=='01203312')
    assert kb['financial']['revenue_2024']['value'] is None and kb['financial']['revenue_2023']['value'] is None


def test_actual_new_growth_and_profitability_are_recomputed(current):
    r=next(x for x in f.build(current['records'],RAW)['companies'] if x['corp_code']=='01203312')
    assert r['ratios']['g']==pytest.approx(1225769/946548-1)
    assert r['ratios']['p']==pytest.approx(132967/1225769)
    assert r['ratios']['q'] is None and not r['all_seven_raw_ratios_ready']


def test_unmodified_new_exports_match_fresh_source(current,exported):
    assert h.compare_current_outputs(exported,current['records'],current['report'])==[]
    assert h.previous.compare_outputs(exported,f.build(current['records'],RAW))==[]

@pytest.mark.parametrize('filename',['filter_candidates_v23.json','source_admission_v23.json','current_required_missing_v23.json','current_required_summary_v23.json'])
def test_deleted_current_export_has_specific_new_failure(current,exported,filename):
    (exported/filename).unlink()
    assert {'code':'v23_current_export_missing_or_invalid','file':filename} in h.compare_current_outputs(exported,current['records'],current['report'])


def test_fabricated_zero_in_new_canonical_has_specific_failure(current,exported):
    p=exported/'filter_candidates_v23.json';r=f.read(p)
    next(x for x in r if x['corp_code']=='01203312')['financial']['revenue_2024']['value']=0
    f.write(p,r)
    assert {'code':'v23_current_export_fresh_mismatch','file':p.name} in h.compare_current_outputs(exported,current['records'],current['report'])


def test_missing_current_CSV_rows_cannot_fake_complete_data(current,exported):
    p=exported/'current_required_missing_v23.csv'
    p.write_text('corp_code,section,field,status,value,reason\n')
    assert {'code':'v23_current_missing_CSV_fresh_mismatch'} in h.compare_current_outputs(exported,current['records'],current['report'])


def test_current_CSV_deletion_is_detected(current,exported):
    (exported/'current_required_missing_v23.csv').unlink()
    assert {'code':'v23_current_missing_CSV_missing_or_invalid'} in h.compare_current_outputs(exported,current['records'],current['report'])


def test_saved_database_allowed_true_is_never_a_gate(current,exported):
    f.write(exported/'r6_database_gate_v23.json',{'allowed':True})
    baseline={'integrity_gate':'PASS','integrity_violations':[],'required_unresolved_cells':162,'source_regressions':[]}
    original_read=h.read
    def load(p):
        if Path(p)==exported/'legacy_replay/filter_candidates_v18.json':return copy.deepcopy(RECORDS)
        return original_read(p)
    with patch.object(h.legacy,'evaluate',return_value=baseline),patch.object(h,'read',side_effect=load),patch.object(h,'test_gate',return_value='PASS'),patch.object(h,'release_review_issues',return_value=[]):
        report=h.evaluate(RAW,exported)
    assert report['database_gate']=='BLOCK' and report['R6_current_input_unresolved']==10
    assert f.read(exported/'r6_database_gate_v23.json')['allowed'] is False


def test_already_BLOCK_still_records_new_DB_path_violation(current,exported):
    baseline={'integrity_gate':'PASS','integrity_violations':[],'required_unresolved_cells':162,'source_regressions':[]}
    original_read=h.read
    def load(p):
        if Path(p)==exported/'legacy_replay/filter_candidates_v18.json':return copy.deepcopy(RECORDS)
        return original_read(p)
    with patch.object(h.legacy,'evaluate',return_value=baseline),patch.object(h,'read',side_effect=load),patch.object(h,'test_gate',return_value='PASS'),patch.object(h,'release_review_issues',return_value=[]),patch.object(h.previous,'output_database_files',return_value=['new.duckdb']):
        report=h.evaluate(RAW,exported)
    assert report['database_gate']=='BLOCK'
    assert {'code':'v23_premature_database_created','files':['new.duckdb']} in report['integrity_violations']


def test_new_input_manifest_source_and_original1080_are_all_test_bound():
    fp=h.code_fingerprints()
    assert len([n for n in fp if n.startswith('data/sample49_raw/')])==1080
    assert any(n.startswith('supplemental_v23/kbank/') and n.endswith('.http.json') for n in fp)
    assert 'filter/kbank_revenue_v23.py' in fp


def test_unreviewed_release_is_not_approved(tmp_path):
    assert {'code':'v23_independent_release_review_missing_or_invalid'} in h.release_review_issues(tmp_path)

@pytest.mark.parametrize('malformed',[None,[None],['claimed PASS'],{'passed':True}])
def test_malformed_independent_check_list_blocks_instead_of_crashing(tmp_path,malformed):
    hashes={}
    for name in h.REVIEW_CODES:
        p=tmp_path/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('test fixture code');hashes[name]=h.sha(p)
    for name in ['kbank_revenue_manifest_v23.json','r6_contract_v21.json']:f.write(tmp_path/name,{})
    folder=tmp_path/'verification/independent_reviews/r6_v23';folder.mkdir(parents=True)
    evidence=folder/'execution.json';f.write(evidence,{'passed':True,'failed':0,'actual_checks':1})
    f.write(folder/'release_review.json',{'passed':True,'reviewed_code_sha256':hashes,
        'kbank_manifest_sha256':h.sha(tmp_path/'kbank_revenue_manifest_v23.json'),
        'r6_contract_sha256':h.sha(tmp_path/'r6_contract_v21.json'),
        'input_scope':{'company_count':49,'fiscal_year':2024,'fs_div':'OFS'},'checks':malformed,
        'execution_evidence':{'path':str(evidence.relative_to(tmp_path)),'sha256':h.sha(evidence)}})
    assert {'code':'v23_independent_release_checks_unproven'} in h.release_review_issues(tmp_path)


def test_shadow_preloaded_source_module_is_not_used():
    from pipeline_r6_v23 import apply_reviewed_source
    from filter import kbank_revenue_v23 as source
    with patch.object(source,'__file__','/tmp/unreviewed_shadow.py'):
        with pytest.raises(ValueError,match='runtime_module_origin_mismatch'):
            apply_reviewed_source(RAW,RECORDS,ROOT)
