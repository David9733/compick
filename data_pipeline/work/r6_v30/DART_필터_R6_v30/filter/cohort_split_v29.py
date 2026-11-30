"""General-model cohort split (v29): financial-sector companies are held out, never dropped.

Rule (team decision recorded in r6_sources/team_decisions_20261026): KSIC 64 and an OFS
FY2024 balance sheet without ifrs-full_CurrentAssets (liquidity-order presentation). The two
companies keep every record and every missing cell; their gaps are reported separately as
PENDING_SEPARATE_MODEL and are not a completeness pass. No database operations.
"""
import hashlib,json
from pathlib import Path
VERSION='cohort-split-v29'
DECISION='r6_sources/team_decisions_20261026/financial_sector_exclusion.json'
FINANCIAL={'00432102':'64992','01203312':'64121'}
sha=lambda b:hashlib.sha256(b).hexdigest()

def require(ok,reason):
 if not ok:raise ValueError('cohort_v29_'+reason)

def decision(root):
 d=json.loads((Path(root)/DECISION).read_text())
 require({c['corp_code']:c['induty_code'] for c in d.get('companies',[])}==FINANCIAL and d.get('data_preserved') is True and d.get('financial_model_status')=='PENDING_SEPARATE_MODEL','decision_record_changed')
 return d

def financial_codes(raw,root,codes):
 """Re-derive the cohort from raw every run; it must equal the recorded decision exactly."""
 decision(root);found={}
 for co in codes:
  c=json.loads((Path(raw)/'company'/f'{co}.json').read_text());ind=str(c.get('induty_code') or '')
  if not ind.startswith('64'):continue
  api=json.loads((Path(raw)/'fs'/f'{co}_2024_OFS.json').read_text()).get('list',[])
  ids={a.get('account_id') for a in api if a.get('sj_div')=='BS'}
  require(bool(ids),'financial_candidate_without_BS:'+co)
  if 'ifrs-full_CurrentAssets' not in ids:found[co]=ind
 require(found==FINANCIAL,'financial_cohort_rule_result_changed:'+json.dumps(found,sort_keys=True))
 return set(found)

def split(raw,root,records,missing,r6):
 codes=[r['corp_code'] for r in records];require(len(codes)==49 and len(set(codes))==49,'fixed49_population')
 fin=financial_codes(raw,root,codes)
 gen_missing=[x for x in missing if x['corp_code'] not in fin];fin_missing=[x for x in missing if x['corp_code'] in fin]
 gen_r6=[x for x in r6['unresolved'] if x['corp_code'] not in fin];fin_r6=[x for x in r6['unresolved'] if x['corp_code'] in fin]
 gen_companies=[c for c in r6['companies'] if c['corp_code'] not in fin]
 general={'version':VERSION,'model':'R6-성장확장(4:1) general (non-financial)','company_count':len(codes)-len(fin),'company_codes':sorted(set(codes)-fin),
  'current_all_required_unresolved':len(gen_missing),'R6_current_input_unresolved':len(gen_r6),'R6_unresolved_by_field':{f:sum(1 for x in gen_r6 if x['field']==f) for f in sorted({x['field'] for x in gen_r6})},
  'all_seven_raw_ratios_ready_companies':sum(1 for c in gen_companies if c['all_seven_raw_ratios_ready']),'required_missing':gen_missing,'R6_unresolved':gen_r6}
 financial={'version':VERSION,'status':'PENDING_SEPARATE_MODEL','reason':'financial-sector statement structure differs (no current/noncurrent split); team decision','company_codes':sorted(fin),
  'records_preserved':[r for r in records if r['corp_code'] in fin],'required_missing_preserved':fin_missing,'R6_unresolved_preserved':fin_r6,'not_a_completeness_pass':True}
 require(len(gen_missing)+len(fin_missing)==len(missing) and len(gen_r6)+len(fin_r6)==len(r6['unresolved']),'split_not_exhaustive')
 return general,financial
