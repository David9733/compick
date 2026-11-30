from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import pytest
import r6_readiness_v29 as h
import pipeline_r6_v29 as pl
import r6_filter_v21 as f
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
UP={'source_integrity_gate':'PASS','integrity_violations':[],'nps_match_keys_gate':'PASS','current_all_required_unresolved':126,'R6_current_input_unresolved':10,'preserved_original_missing_ledger':162,'legacy_source_regressions':[],'test_gate':'PASS'}

@pytest.fixture
def out(tmp_path):
 import shutil;shutil.copytree(ROOT/'verification/current49_r6_v28/v27_replay',tmp_path/'v28_replay/v27_replay')
 pl.write_split(tmp_path,*pl.fresh_split(RAW,tmp_path));return tmp_path

def run(out,up=UP,patches=()):
 with ExitStack() as st:
  for t,n,v in [(h.previous,'evaluate',lambda *a:up),(h,'release_review_issues',lambda *a:[]),(h,'test_gate',lambda:'PASS'),*patches]:st.enter_context(patch.object(t,n,v))
  return h.evaluate(RAW,out)

def test_general47_counts_and_db_block(out):
 r=run(out);assert r['source_integrity_gate']=='PASS',r['integrity_violations']
 assert (r['general_company_count'],r['general_required_unresolved'],r['general_R6_input_unresolved'],r['general_seven_metric_ready_companies'])==(47,111,6,41)
 assert r['financial_cohort']=={'company_codes':['00432102','01203312'],'status':'PENDING_SEPARATE_MODEL','required_missing_preserved':15,'R6_unresolved_preserved':4}
 assert r['all49_required_unresolved_preserved']==126 and r['database_gate']=='BLOCK'

def test_saved_allowed_overwritten(out):
 f.write(out/'r6_database_gate_v29.json',{'allowed':True});run(out);assert f.read(out/'r6_database_gate_v29.json')['allowed'] is False

@pytest.mark.parametrize('name',['cohort_general_v29.json','cohort_financial_pending_v29.json'])
def test_export_tamper_and_delete(out,name):
 d=f.read(out/name);d['company_codes']=d['company_codes'][:-1];f.write(out/name,d)
 assert {'code':'v29_cohort_export_fresh_mismatch','file':name} in run(out)['integrity_violations']
 (out/name).unlink();assert {'code':'v29_cohort_export_missing_or_invalid','file':name} in run(out)['integrity_violations']

def test_general_csv_tamper(out):
 p=out/'general_required_missing_v29.csv';lines=p.read_text(encoding='utf-8-sig').splitlines();p.write_text('\n'.join(lines[:-1])+'\n',encoding='utf-8-sig')
 assert {'code':'v29_general_missing_CSV_fresh_mismatch'} in run(out)['integrity_violations']

def test_upstream_failures_block(out):
 r=run(out,up=dict(UP,source_integrity_gate='BLOCK',integrity_violations=[{'code':'x'}],nps_match_keys_gate='BLOCK'))
 codes=[i['code'] for i in r['integrity_violations']];assert 'v29_upstream_source_integrity_failed' in codes and 'v29_upstream_nps_keys_failed' in codes

def test_premature_db(out):
 assert {'code':'v29_premature_database_created','files':['x.db']} in run(out,patches=[(h.exports,'output_database_files',lambda o:['x.db'])])['integrity_violations']

def test_require_raises(out):
 with ExitStack() as st:
  for t,n,v in [(h.previous,'evaluate',lambda *a:UP),(h,'release_review_issues',lambda *a:[]),(h,'test_gate',lambda:'PASS')]:st.enter_context(patch.object(t,n,v))
  with pytest.raises(RuntimeError,match='R6_V29_DB_CREATION_BLOCKED'):h.require_database_readiness(RAW,out)

def test_absent_review(tmp_path):
 assert {'code':'v29_independent_review_missing_or_invalid'} in h.release_review_issues(tmp_path)

def test_fingerprints():
 fp=h.code_fingerprints();assert 'filter/cohort_split_v29.py' in fp and 'r6_sources/team_decisions_20261026/financial_sector_exclusion.json' in fp
