import copy,csv,json
from pathlib import Path
from unittest.mock import patch
import pytest
import r6_filter_v21 as f
import r6_readiness_v21 as h
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
RECORDS=f.read(ROOT/'verification/current49_v20/filter_candidates_v18.json')
@pytest.fixture(scope='module')
def reference():return f.build(RECORDS,RAW)
@pytest.fixture
def exported(tmp_path,reference):f.save(tmp_path,reference);return tmp_path
def test_unmodified_actual_export_has_no_integrity_error(exported,reference):assert h.compare_outputs(exported,reference)==[]
@pytest.mark.parametrize('filename',['r6_inputs_v21.csv','r6_unresolved_v21.csv'])
def test_CSV_delete_has_specific_new_violation(exported,reference,filename):
    (exported/filename).unlink();v=h.compare_outputs(exported,reference)
    assert {'code':'R6_CSV_export_missing_or_invalid','file':filename} in v
def test_CSV_zero_injection_cannot_hide_behind_other_existing_gaps(exported,reference):
    p=exported/'r6_inputs_v21.csv'
    with p.open(encoding='utf-8-sig',newline='') as fp:r=csv.DictReader(fp);fields=r.fieldnames;rows=list(r)
    target=next(r for r in rows if r['numeric_ready']=='False');target.update(value='0',status='ready',numeric_ready='True')
    with p.open('w',encoding='utf-8-sig',newline='') as fp:w=csv.DictWriter(fp,fields);w.writeheader();w.writerows(rows)
    assert {'code':'R6_fresh_CSV_export_mismatch','file':'r6_inputs_v21.csv'} in h.compare_outputs(exported,reference)
@pytest.mark.parametrize('filename',['r6_inputs_v21.json','r6_company_metrics_v21.json','r6_filter_summary_v21.json'])
def test_JSON_changes_have_specific_new_violation(exported,reference,filename):
    x=f.read(exported/filename)
    if isinstance(x,list):x.pop()
    else:x['unresolved_inputs']=0
    f.write(exported/filename,x)
    assert {'code':'R6_fresh_export_mismatch','file':filename} in h.compare_outputs(exported,reference)
def test_root_DB_marker_path_is_detected_without_creating_a_database(tmp_path):
    assert h.forbidden_database_paths([tmp_path/'premature.duckdb',tmp_path/'okay.csv'],tmp_path)==['premature.duckdb']
def test_R6_test_fingerprint_binds_all1080_original_response_and_sidecar_files():
    fp=h.code_fingerprints();raw=[x for x in fp if x.startswith('data/sample49_raw/')]
    assert len(raw)==1080 and 'r6_contract_v21.json' in fp
    assert any(x.endswith('.request.json') for x in raw)
def test_claimed_PASS_without_execution_evidence_is_not_accepted():
    receipt={'all_passed':True,'test_population_manifest_sha256':'fake','base_test_attestation_sha256':'fake'}
    with patch.object(h,'read',side_effect=lambda p:receipt if Path(p).name=='r6_test_attestation_v21.json' else {'node_ids':['x']}),patch.object(h.legacy,'test_attestation_status',return_value='PASS'):
        assert h.test_gate()!='PASS'
