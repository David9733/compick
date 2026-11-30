from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import pytest
import r6_readiness_v28 as h
import filter.nps_match_keys_v28 as nps
import r6_filter_v21 as f
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
UP={'source_integrity_gate':'PASS','source_admission_gate':'PASS','integrity_violations':[],'new_source_promotions':18,'current_all_required_unresolved':126,'R6_current_input_unresolved':10,'numeric_seven_metric_complete_companies':41,'preserved_original_missing_ledger':162,'legacy_source_regressions':[],'test_gate':'PASS'}

@pytest.fixture
def out(tmp_path):
 nps.write(tmp_path,nps.extract(RAW,ROOT));return tmp_path

def run(out,up=UP,patches=()):
 with ExitStack() as stack:
  for target,name,value in [(h.previous,'evaluate',lambda *a:up),(h,'release_review_issues',lambda *a:[]),(h,'test_gate',lambda:'PASS'),*patches]:stack.enter_context(patch.object(target,name,value))
  return h.evaluate(RAW,out)

def test_db_blocked_with_126_and_nps_pass(out):
 r=run(out);assert r['source_integrity_gate']=='PASS' and r['nps_match_keys_gate']=='PASS' and r['nps_match_keys']['missing_values']==0
 assert r['database_gate']=='BLOCK' and r['current_all_required_unresolved']==126 and r['R6_current_input_unresolved']==10

def test_saved_allowed_true_is_overwritten(out):
 f.write(out/'r6_database_gate_v28.json',{'allowed':True});run(out);assert f.read(out/'r6_database_gate_v28.json')['allowed'] is False

def test_nps_csv_tamper_blocks(out):
 p=out/'nps_match_keys_v28.csv';p.write_text(p.read_text(encoding='utf-8-sig').replace('(주)엘디티','엘디티'),encoding='utf-8-sig')
 r=run(out);assert r['nps_match_keys_gate']=='BLOCK' and {'code':'v28_nps_keys_csv_fresh_mismatch'} in r['integrity_violations']

def test_missing_nps_export_blocks(out):
 (out/'nps_match_keys_v28.json').unlink();r=run(out);assert {'code':'v28_nps_keys_json_missing_or_invalid'} in r['integrity_violations']

def test_upstream_failure_blocks(out):
 r=run(out,up=dict(UP,source_integrity_gate='BLOCK',integrity_violations=[{'code':'x'}]));assert r['source_integrity_gate']=='BLOCK' and r['integrity_violations'][0]['code']=='v28_upstream_source_integrity_failed'

def test_premature_db_blocks(out):
 r=run(out,patches=[(h.exports,'output_database_files',lambda o:['x.duckdb'])]);assert {'code':'v28_premature_database_created','files':['x.duckdb']} in r['integrity_violations']

def test_require_database_readiness_raises(out):
 with patch.object(h.previous,'evaluate',return_value=UP),patch.object(h,'release_review_issues',return_value=[]),patch.object(h,'test_gate',return_value='PASS'):
  with pytest.raises(RuntimeError,match='R6_V28_DB_CREATION_BLOCKED'):h.require_database_readiness(RAW,out)

def test_absent_release_review_blocked(tmp_path):
 assert {'code':'v28_independent_review_missing_or_invalid'} in h.release_review_issues(tmp_path)

def test_fingerprints_include_spec_and_new_code():
 fp=h.code_fingerprints();assert 'filter/nps_match_keys_v28.py' in fp and nps.SPEC in fp and len([x for x in fp if x.startswith('data/sample49_raw/')])==1080
