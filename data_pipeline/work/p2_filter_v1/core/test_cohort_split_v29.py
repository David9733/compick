"""General/financial cohort split: re-derived from raw, exhaustive, nothing dropped."""
import json,shutil
from pathlib import Path
import pytest
import filter.cohort_split_v29 as c
from r6_filter_v21 import read
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw';BASE=ROOT/'verification/current49_r6_v28/v27_replay'
RECORDS=read(BASE/'filter_candidates_v27.json');MISSING=read(BASE/'current_required_missing_v27.json')
R6={'unresolved':read(BASE/'r6_unresolved_v21.json'),'companies':read(BASE/'r6_company_metrics_v21.json')}

@pytest.fixture(scope='module')
def actual():return c.split(RAW,ROOT,RECORDS,MISSING,R6)

def test_actual_counts(actual):
 g,f=actual;assert g['company_count']==47 and f['company_codes']==['00432102','01203312'] and f['status']=='PENDING_SEPARATE_MODEL'
 assert (g['current_all_required_unresolved'],len(f['required_missing_preserved']))==(111,15) and (g['R6_current_input_unresolved'],len(f['R6_unresolved_preserved']))==(6,4)
 assert g['R6_unresolved_by_field']=={'operating_interest_adjustment_2024':6} and g['all_seven_raw_ratios_ready_companies']==41

def test_nothing_dropped(actual):
 g,f=actual;assert len(f['records_preserved'])==2 and all(r in RECORDS for r in f['records_preserved'])
 assert sorted(map(json.dumps,g['required_missing']+f['required_missing_preserved']))==sorted(map(json.dumps,MISSING))
 assert '00763701' in g['company_codes'] and f['not_a_completeness_pass'] is True

@pytest.fixture
def sandbox(tmp_path):
 raw=tmp_path/'raw';(raw/'company').mkdir(parents=True);(raw/'fs').mkdir()
 for r in RECORDS:
  co=r['corp_code'];shutil.copy2(RAW/f'company/{co}.json',raw/f'company/{co}.json');shutil.copy2(RAW/f'fs/{co}_2024_OFS.json',raw/f'fs/{co}_2024_OFS.json')
 return raw

def edit(path,fn):d=json.loads(path.read_text());fn(d);path.write_text(json.dumps(d,ensure_ascii=False))

def test_industry_change_blocks(sandbox):
 edit(sandbox/'company/01203312.json',lambda d:d.update(induty_code='65110'))
 with pytest.raises(ValueError,match='financial_cohort_rule_result_changed'):c.split(sandbox,ROOT,RECORDS,MISSING,R6)

def test_current_assets_presented_blocks(sandbox):
 edit(sandbox/'fs/00432102_2024_OFS.json',lambda d:d['list'].append({**next(a for a in d['list'] if a['sj_div']=='BS'),'account_id':'ifrs-full_CurrentAssets','account_nm':'유동자산'}))
 with pytest.raises(ValueError,match='financial_cohort_rule_result_changed'):c.split(sandbox,ROOT,RECORDS,MISSING,R6)

def test_new_financial_company_blocks(sandbox):
 def make(d):d['list']=[a for a in d['list'] if a.get('account_id')!='ifrs-full_CurrentAssets']
 edit(sandbox/'company/00763701.json',lambda d:d.update(induty_code='64999'));edit(sandbox/'fs/00763701_2024_OFS.json',make)
 with pytest.raises(ValueError,match='financial_cohort_rule_result_changed'):c.split(sandbox,ROOT,RECORDS,MISSING,R6)

def test_decision_record_change_blocks(tmp_path):
 q=tmp_path/c.DECISION;q.parent.mkdir(parents=True);d=json.loads((ROOT/c.DECISION).read_text());d['data_preserved']=False;q.write_text(json.dumps(d,ensure_ascii=False))
 with pytest.raises(ValueError,match='decision_record_changed'):c.decision(tmp_path)

def test_population_change_blocks():
 with pytest.raises(ValueError,match='fixed49_population'):c.split(RAW,ROOT,RECORDS[:-1],MISSING,R6)

def test_missing_rows_for_unknown_company_are_not_lost():
 extra=MISSING+[{'corp_code':'00125725','section':'financial','field':'synthetic','status':'unmapped','value':None,'reason':'x'}]
 g,f=c.split(RAW,ROOT,RECORDS,extra,R6);assert g['current_all_required_unresolved']==112 and len(f['required_missing_preserved'])==15
