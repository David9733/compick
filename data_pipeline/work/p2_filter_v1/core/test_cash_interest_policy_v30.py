"""Team R6 c operating-interest policy: statuses, logged c/c_upper, counterexamples."""
import copy,json,shutil
from pathlib import Path
import pytest
import filter.cash_interest_policy_v30 as p
import filter.cohort_split_v29 as cs
from r6_filter_v21 import read
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw';BASE=ROOT/'verification/current49_r6_v28/v27_replay'
RECORDS=read(BASE/'filter_candidates_v27.json');MISSING=read(BASE/'current_required_missing_v27.json')
R6={'unresolved':read(BASE/'r6_unresolved_v21.json'),'companies':read(BASE/'r6_company_metrics_v21.json')}
GEN,_=cs.split(RAW,ROOT,RECORDS,MISSING,R6)

def run(raw=RAW,companies=None,records=None):return p.evaluate_policy(raw,ROOT,GEN['company_codes'],companies or R6['companies'],records or RECORDS)

@pytest.fixture(scope='module')
def actual():return run()

def test_actual_statuses_and_logs(actual):
 assert {co:e['status'] for co,e in actual.items()}=={'00139083':p.S_RULE1,'00153861':p.S_RULE1,'00486370':p.S_RULE1,'00540571':p.S_SAME,'01344336':p.S_SAME,'00125725':p.S_UNKNOWN}
 for co in p.RULE2:assert 'c' in actual[co] and 'c_upper' in actual[co] and actual[co]['c_upper']>=actual[co]['c']
 assert actual['00125725']['reference_group'] is None and actual['00125725']['c_scored'] is False and actual['00125725']['reason']=='reference_group_too_small_for_score_comparison'
 assert actual['00540571']['reference_group']=='KSIC_middle_26' and actual['00540571']['score_c']==actual['00540571']['score_c_upper']
 assert all(actual[co]['not_zero_approval'] for co in p.RULE1)

def test_summary_counts(actual):
 s=p.general_summary(GEN,actual,R6['companies'])
 assert (s['R6_input_unresolved_before_policy'],s['R6_input_resolved_by_policy'],s['R6_input_unresolved_after_policy'],s['all_seven_ready_companies_after_policy'])==(6,5,1,46)
 assert s['R6_unresolved_after_policy'][0]['corp_code']=='00125725' and s['required_unresolved_unchanged']==111 and s['raw_operating_interest_cells_unchanged']

def test_raw_records_not_modified(actual):
 for co in p.RULE1+p.RULE2:
  c=next(r for r in RECORDS if r['corp_code']==co)['interest_adjustment']['operating_interest_adjustment_2024'];assert c['value'] is None

@pytest.fixture
def sandbox(tmp_path):
 raw=tmp_path/'raw';(raw/'company').mkdir(parents=True);(raw/'fs').mkdir()
 for co in GEN['company_codes']:shutil.copy2(RAW/f'company/{co}.json',raw/f'company/{co}.json');shutil.copy2(RAW/f'fs/{co}_2024_OFS.json',raw/f'fs/{co}_2024_OFS.json')
 return raw
def edit(path,fn):d=json.loads(path.read_text());fn(d);path.write_text(json.dumps(d,ensure_ascii=False))

def test_rule1_without_financing_line_blocks(sandbox):
 edit(sandbox/'fs/00139083_2024_OFS.json',lambda d:d.update(list=[a for a in d['list'] if a['account_id']!=p.FIN_PAID]))
 with pytest.raises(ValueError,match='rule1_condition_not_met'):run(sandbox)

def test_interest_in_both_activities_blocks(sandbox):
 def add(d):d['list'].append({**next(a for a in d['list'] if a['account_id']==p.FIN_PAID),'account_id':p.OP_PAID,'account_nm':'이자지급','thstrm_amount':'100'})
 edit(sandbox/'fs/00153861_2024_OFS.json',add)
 with pytest.raises(ValueError,match='interest_paid_in_both_operating_and_financing'):run(sandbox)

def test_rule2_target_with_financing_interest_requires_review(sandbox):
 def add(d):d['list'].append({**next(a for a in d['list'] if a['sj_div']=='CF'),'account_id':p.FIN_PAID,'account_nm':'이자의 지급','thstrm_amount':'5000'})
 edit(sandbox/'fs/00540571_2024_OFS.json',add)
 with pytest.raises(ValueError,match='rule2_target_has_financing_interest_requires_rule1_review'):run(sandbox)

def test_finance_cost_ambiguous_blocks(sandbox):
 def add(d):d['list'].append({**next(a for a in d['list'] if a['account_id']==p.FIN_COST),'thstrm_amount':'999'})
 edit(sandbox/'fs/01344336_2024_OFS.json',add)
 with pytest.raises(ValueError,match='finance_cost_missing_or_ambiguous'):run(sandbox)

def test_score_change_means_unknown():
 comps=copy.deepcopy(R6['companies']);target=next(c for c in comps if c['corp_code']=='00540571')
 lo=-55375279/target['average_assets'];hi=(-55375279+1535982)/target['average_assets']
 peer=next(c for c in comps if c['corp_code']!='00540571' and c['all_seven_raw_ratios_ready'] and json.loads((RAW/f"company/{c['corp_code']}.json").read_text())['induty_code'][:2]=='26')
 peer['ratios']['c']=(lo+hi)/2
 e=run(companies=comps)['00540571'];assert e['status']==p.S_UNKNOWN and e['reason']=='score_changes_between_c_and_c_upper' and e['score_c']!=e['score_c_upper']

def test_other_ratio_missing_blocks():
 comps=copy.deepcopy(R6['companies']);next(c for c in comps if c['corp_code']=='00486370')['ratios']['q']=None
 with pytest.raises(ValueError,match='other_ratio_missing'):run(companies=comps)

def test_ocf_not_ready_blocks():
 recs=copy.deepcopy(RECORDS);next(r for r in recs if r['corp_code']=='01344336')['cash']['ocf_2024']['status']='unmapped'
 with pytest.raises(ValueError,match='OCF_not_ready'):run(records=recs)

def test_decision_change_blocks(tmp_path):
 q=tmp_path/p.DECISION;q.parent.mkdir(parents=True);d=json.loads((ROOT/p.DECISION).read_text());d['rule_1']['not_zero_approval']=False;q.write_text(json.dumps(d,ensure_ascii=False))
 with pytest.raises(ValueError,match='decision_record_changed'):p.decision(tmp_path)

def test_midrank_formula():
 assert p.midrank(3,[1,2,3,4,5])==50 and p.midrank(5,[1,2,3,4,5])==90 and p.midrank(1,[1,1])==50
