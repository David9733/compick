import shutil
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import pytest
import r6_readiness_v30 as h
import pipeline_r6_v30 as pl
import pipeline_r6_v29 as p29
import r6_filter_v21 as f
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
UP={'source_integrity_gate':'PASS','integrity_violations':[],'general_company_count':47,'general_required_unresolved':111,'general_R6_input_unresolved':6,'all49_required_unresolved_preserved':126,'all49_R6_input_unresolved_preserved':10,
    'financial_cohort':{'status':'PENDING_SEPARATE_MODEL'},'nps_match_keys_gate':'PASS','legacy_source_regressions':[],'test_gate':'PASS'}

@pytest.fixture
def out(tmp_path):
 shutil.copytree(ROOT/'verification/current49_r6_v28/v27_replay',tmp_path/'v29_replay/v28_replay/v27_replay')
 p29.write_split(tmp_path/'v29_replay',*p29.fresh_split(RAW,tmp_path/'v29_replay'));pl.write_policy(tmp_path,*pl.fresh_policy(RAW,tmp_path));return tmp_path

def run(out,up=UP,patches=()):
 with ExitStack() as st:
  for t,n,v in [(h.previous,'evaluate',lambda *a:up),(h,'release_review_issues',lambda *a:[]),(h,'test_gate',lambda:'PASS'),*patches]:st.enter_context(patch.object(t,n,v))
  return h.evaluate(RAW,out)

def test_counts_and_db_block(out):
 r=run(out);assert r['source_integrity_gate']=='PASS',r['integrity_violations']
 assert (r['general_R6_input_unresolved_before_policy'],r['general_R6_input_resolved_by_policy'],r['general_R6_input_unresolved_after_policy'],r['general_seven_metric_ready_after_policy'])==(6,5,1,46)
 assert r['cash_policy_status']['00125725']=='확인 안 됨' and r['raw_operating_interest_cells_unchanged'] and r['database_gate']=='BLOCK'

def test_saved_allowed_overwritten(out):
 f.write(out/'r6_database_gate_v30.json',{'allowed':True});run(out);assert f.read(out/'r6_database_gate_v30.json')['allowed'] is False

@pytest.mark.parametrize('name',['r6_cash_policy_detail_v30.json','r6_general_after_policy_v30.json'])
def test_policy_export_tamper(out,name):
 d=f.read(out/name);d['version']='forged';f.write(out/name,d)
 assert {'code':'v30_policy_export_fresh_mismatch','file':name} in run(out)['integrity_violations']
 (out/name).unlink();assert {'code':'v30_policy_export_missing_or_invalid','file':name} in run(out)['integrity_violations']

def test_status_forgery_detected(out):
 d=f.read(out/'r6_general_after_policy_v30.json');d['policy']['00125725']['status']='보정 미확인(영향 미미)';d['R6_input_unresolved_after_policy']=0;f.write(out/'r6_general_after_policy_v30.json',d)
 assert {'code':'v30_policy_export_fresh_mismatch','file':'r6_general_after_policy_v30.json'} in run(out)['integrity_violations']

def test_upstream_failure(out):
 r=run(out,up=dict(UP,source_integrity_gate='BLOCK',integrity_violations=[{'code':'x'}]));assert r['integrity_violations'][0]['code']=='v30_upstream_source_integrity_failed'

def test_premature_db(out):
 assert {'code':'v30_premature_database_created','files':['a.db']} in run(out,patches=[(h.exports,'output_database_files',lambda o:['a.db'])])['integrity_violations']

def test_require_raises(out):
 with ExitStack() as st:
  for t,n,v in [(h.previous,'evaluate',lambda *a:UP),(h,'release_review_issues',lambda *a:[]),(h,'test_gate',lambda:'PASS')]:st.enter_context(patch.object(t,n,v))
  with pytest.raises(RuntimeError,match='R6_V30_DB_CREATION_BLOCKED'):h.require_database_readiness(RAW,out)

def test_absent_review(tmp_path):
 assert {'code':'v30_independent_review_missing_or_invalid'} in h.release_review_issues(tmp_path)

def test_fingerprints():
 fp=h.code_fingerprints();assert 'filter/cash_interest_policy_v30.py' in fp and 'r6_sources/team_decisions_20261026/cash_interest_policy.json' in fp
