"""R6 c (2024) operating-interest policy overlay for six companies (team decision 2026-10-26).

Rule 1: interest paid is presented separately in financing activities (K-IFRS 1007 para 31
consistent classification) -> no adjustment; c = reported OCF / average assets; status
'보정 불필요(재무활동 분류)' (distinct from a zero approval).
Rule 2: no financing interest line -> c_upper adds total finance costs. If the midrank
percentile score inside the industry reference group is identical for c and c_upper, use
the reported c with status '보정 미확인(영향 미미)'; otherwise (or when no reference group
can be formed) c gets no score: '확인 안 됨'. c and c_upper are always logged.
The raw operating-interest cells stay unresolved; this is an R6 metric policy overlay only.
No database operations.
"""
import json
from pathlib import Path
VERSION='cash-interest-policy-v30'
DECISION='r6_sources/team_decisions_20261026/cash_interest_policy.json'
RULE1=['00139083','00153861','00486370'];RULE2=['00125725','00540571','01344336']
S_RULE1='보정 불필요(재무활동 분류)';S_SAME='보정 미확인(영향 미미)';S_UNKNOWN='확인 안 됨'
FIN_PAID='ifrs-full_InterestPaidClassifiedAsFinancingActivities';OP_PAID='ifrs-full_InterestPaidClassifiedAsOperatingActivities';FIN_COST='ifrs-full_FinanceCosts'
SECTIONS=[('A',1,3),('B',5,8),('C',10,34),('D',35,35),('E',36,39),('F',41,42),('G',45,47),('H',49,52),('I',55,56),('J',58,63),('K',64,66),('L',68,68),('M',70,73),('N',74,76),('O',84,84),('P',85,85),('Q',86,87),('R',90,91),('S',94,96),('T',97,98),('U',99,99)]
MIN_MIDDLE=5;MIN_SECTION=10

def require(ok,reason):
 if not ok:raise ValueError('cash_policy_v30_'+reason)

def decision(root):
 d=json.loads((Path(root)/DECISION).read_text())
 require(d['rule_1']['companies']==RULE1 and d['rule_2']['companies']==RULE2 and d['rule_1']['status']==S_RULE1 and d['rule_1']['not_zero_approval'] is True,'decision_record_changed')
 return d

def number(v):
 s=str(v if v is not None else '').replace(',','').strip()
 if s.lstrip('-').isdigit():return int(s)
 return None

def section(ksic):
 d=int(str(ksic)[:2]);hit=[s for s,a,b in SECTIONS if a<=d<=b];require(len(hit)==1,'unknown_KSIC_section:'+str(ksic));return hit[0]

def api_rows(raw,co):
 d=json.loads((Path(raw)/'fs'/f'{co}_2024_OFS.json').read_text());require(d.get('status')=='000','API_status:'+co);return d['list']

def classify(raw,co):
 rows=api_rows(raw,co);fin=[r for r in rows if r.get('sj_div')=='CF' and r.get('account_id')==FIN_PAID];op=[r for r in rows if r.get('sj_div')=='CF' and r.get('account_id')==OP_PAID]
 fin_amounts=[number(r.get('thstrm_amount')) for r in fin];op_amounts=[number(r.get('thstrm_amount')) for r in op]
 if fin and all(isinstance(v,int) and v>0 for v in fin_amounts):
  require(not any(isinstance(v,int) and v!=0 for v in op_amounts),'interest_paid_in_both_operating_and_financing:'+co)
  return 'financing',{'financing_interest_paid_rows':[{'account_nm':r['account_nm'],'thstrm_amount':r['thstrm_amount']} for r in fin],'operating_interest_paid_rows':[{'account_nm':r['account_nm'],'thstrm_amount':r.get('thstrm_amount','')} for r in op]}
 require(not fin,'financing_interest_row_without_positive_amount:'+co)
 costs={number(r.get('thstrm_amount')) for r in rows if r.get('sj_div') in ('IS','CIS') and r.get('account_id')==FIN_COST}
 require(len(costs)==1 and isinstance(next(iter(costs)),int) and next(iter(costs))>=0,'finance_cost_missing_or_ambiguous:'+co)
 return 'none',{'finance_cost_total':next(iter(costs)),'operating_interest_paid_rows':[{'account_nm':r['account_nm'],'thstrm_amount':r.get('thstrm_amount','')} for r in op]}

def midrank(value,values):
 L=sum(1 for x in values if x<value);T=sum(1 for x in values if x==value);return 100*(L+0.5*T)/len(values)

def reference(co,ksic,peers):
 """peers: {corp_code:(ksic,c)} of companies with all seven ratios valid (target excluded)."""
 mid=[c for p,(k,c) in peers.items() if p!=co and str(k)[:2]==str(ksic)[:2]]
 if len(mid)+1>=MIN_MIDDLE:return 'KSIC_middle_'+str(ksic)[:2],mid
 sec=[c for p,(k,c) in peers.items() if p!=co and section(k)==section(ksic)]
 if len(sec)+1>=MIN_SECTION:return 'KSIC_section_'+section(ksic),sec
 return None,mid+[]

def evaluate_policy(raw,root,general_codes,r6_companies,records):
 decision(root);by={c['corp_code']:c for c in r6_companies};rec={r['corp_code']:r for r in records}
 require(set(RULE1+RULE2)<=set(general_codes),'policy_targets_outside_general_cohort')
 ksic={co:json.loads((Path(raw)/'company'/f'{co}.json').read_text()).get('induty_code') for co in general_codes}
 def ocf_avg(co):
  ocf=number(rec[co]['cash']['ocf_2024'].get('value'));avg=by[co]['average_assets'];require(rec[co]['cash']['ocf_2024'].get('status')=='ready' and isinstance(ocf,int),'OCF_not_ready:'+co)
  require(isinstance(avg,(int,float)) and avg>0,'average_assets_invalid:'+co)
  others=[m for m,v in by[co]['ratios'].items() if m!='c' and v is None];require(not others,'other_ratio_missing:'+co+':'+','.join(others))
  holds=by[co]['ratio_holds'].get('c');require(holds==['unresolved_input:included_operating_interest_t'],'c_hold_reason_changed:'+co)
  return ocf,avg
 out={}
 for co in RULE1:
  kind,ev=classify(raw,co);require(kind=='financing','rule1_condition_not_met:'+co);ocf,avg=ocf_avg(co)
  out[co]={'rule':1,'status':S_RULE1,'c':ocf/avg,'c_scored':True,'ocf':ocf,'average_assets':avg,'evidence':ev,'not_zero_approval':True}
 peers={co:(ksic[co],by[co]['ratios']['c']) for co in general_codes if by[co]['all_seven_raw_ratios_ready']}
 for co in RULE1:peers[co]=(ksic[co],out[co]['c'])
 for co in RULE2:
  kind,ev=classify(raw,co)
  if kind=='financing':raise ValueError('cash_policy_v30_rule2_target_has_financing_interest_requires_rule1_review:'+co)
  ocf,avg=ocf_avg(co);c=ocf/avg;cu=(ocf+ev['finance_cost_total'])/avg;group,vals=reference(co,ksic[co],peers)
  entry={'rule':2,'c':c,'c_upper':cu,'ocf':ocf,'average_assets':avg,'evidence':ev,'reference_group':group,'reference_size':len(vals)+1}
  if group is None:entry.update(status=S_UNKNOWN,c_scored=False,reason='reference_group_too_small_for_score_comparison',score_c=None,score_c_upper=None)
  else:
   s1,s2=midrank(c,vals+[c]),midrank(cu,vals+[cu]);entry.update(score_c=s1,score_c_upper=s2)
   if s1==s2:entry.update(status=S_SAME,c_scored=True)
   else:entry.update(status=S_UNKNOWN,c_scored=False,reason='score_changes_between_c_and_c_upper')
  out[co]=entry
 return out

def general_summary(general,policy,r6_companies):
 by={c['corp_code']:c for c in r6_companies};resolved=[co for co,e in policy.items() if e['c_scored']]
 remaining=[x for x in general['R6_unresolved'] if not (x['field']=='operating_interest_adjustment_2024' and x['corp_code'] in resolved)]
 seven=sum(1 for co in general['company_codes'] if by[co]['all_seven_raw_ratios_ready'] or co in resolved)
 return {'version':VERSION,'company_count':general['company_count'],'R6_input_unresolved_before_policy':general['R6_current_input_unresolved'],
  'R6_input_resolved_by_policy':len(resolved),'R6_input_unresolved_after_policy':len(remaining),'R6_unresolved_after_policy':remaining,
  'all_seven_ready_companies_after_policy':seven,'raw_operating_interest_cells_unchanged':True,'required_unresolved_unchanged':general['current_all_required_unresolved'],
  'policy':{co:{k:v for k,v in e.items() if k!='evidence'} for co,e in sorted(policy.items())}}
