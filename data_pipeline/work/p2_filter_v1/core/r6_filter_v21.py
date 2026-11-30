"""R6 source-input filter. All49 records retained; unknown is never zero.
Ratios are data transformations, not operating scores or imputation.
"""
import csv,hashlib,json,math,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'filter'))
from r6_scope_guard_v21 import review as review_scope
from cross_filing_cash_v20 import bound_file

AUTHORITY_SHA='afe649f222590e7a40981f8a96dd3ae86a6f0dd7c69c9f75b86bb5af4e700c20'
CONTRACT_SHA='4c505ee0b26933f693a2bcdfd39e7c3f6cfbbcee88f46bdba244a5111a0cde08'
INPUTS=(('revenue_t','financial','revenue_2024'),('revenue_prior','financial','revenue_2023'),
 ('assets_t','financial','assets_2024'),('assets_prior','financial','assets_2023'),
 ('op_income_t','financial','op_income_2024'),('net_income_t','financial','net_income_2024'),
 ('equity_t','financial','equity_2024'),('current_assets_t','financial','current_assets_2024'),
 ('current_liab_t','financial','current_liab_2024'),('ocf_t','cash','ocf_2024'),
 ('included_operating_interest_t','interest_adjustment','operating_interest_adjustment_2024'))
METRICS=('g','a','p','r','e','q','c')
DEPENDENCIES={'g':['revenue_t','revenue_prior'],'a':['assets_t','assets_prior'],
 'p':['op_income_t','revenue_t'],'r':['net_income_t','assets_t','assets_prior'],
 'e':['equity_t','assets_t'],'q':['current_assets_t','current_liab_t'],
 'c':['ocf_t','included_operating_interest_t','assets_t','assets_prior']}

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def write(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False))
def number(cell):
    v=cell.get('value')
    return v if cell.get('status')=='ready' and isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) else None
def receipts(prov):
    out=set()
    if isinstance(prov,dict):
        for k,v in prov.items():
            if k in {'receipt','rcept_no','source_receipt','selected_receipt','explicit_value_receipt','supplement_receipt'} and isinstance(v,str) and len(v)==14 and v.isdigit():out.add(v)
            out.update(receipts(v))
    elif isinstance(prov,list):
        for v in prov:out.update(receipts(v))
    return out

def validate_contract(root=ROOT):
    c=read(root/'r6_contract_v21.json');viol=[]
    if sha(root/'r6_contract_v21.json')!=CONTRACT_SHA:viol.append('R6_declared_contract_bytes_changed_requires_new_review')
    if c.get('version')!='R6-input-filter-v21' or c.get('model')!='R6-성장확장(4:1)':viol.append('R6_model_version_changed')
    if c.get('authority',{}).get('source_sha256')!=AUTHORITY_SHA or sha(root/'r6_sources/authoritative_R6_20261026.md')!=AUTHORITY_SHA:viol.append('R6_authority_source_changed')
    a=c.get('authority',{})
    if a.get('file_id')!='1jUlN1e5m_P7MAojmHvuGqyIo6BF5Jtv3' or a.get('modified_utc')!='2026-10-26T00:56:24.699Z' or a.get('source_snapshot')!='r6_sources/authoritative_R6_20261026.md':viol.append('R6_authority_metadata_changed')
    p=c.get('panel',{})
    if p.get('year')!=2024 or p.get('scope')!='OFS' or p.get('company_count')!=49:viol.append('R6_panel_contract_changed')
    if p.get('universe_file')!='expected_universe_v18.json':viol.append('R6_universe_locator_changed')
    if sha(root/'expected_universe_v18.json')!=p.get('universe_sha256'):viol.append('R6_precollection_universe_changed')
    expected=set(INPUTS)
    specs=c.get('inputs',[])
    actual={(x.get('input'),x.get('canonical_section'),x.get('canonical_field')) for x in specs}
    if len(specs)!=11 or len(actual)!=11 or actual!=expected:viol.append('R6_required_input_set_changed')
    for spec in specs:
        name=spec.get('input');field=spec.get('canonical_field','')
        expected_year=2023 if name in {'revenue_prior','assets_prior'} else 2024
        if spec.get('period')!=expected_year or not field.endswith('_'+str(expected_year)):viol.append('R6_input_period_metadata_changed')
        if spec.get('unit')!='KRW' or spec.get('required_for_current_t_raw_formulas') is not True:viol.append('R6_input_unit_or_requiredness_changed')
        expected_metrics=[k for k in METRICS if name in DEPENDENCIES[k]]
        if sorted(spec.get('metrics',[]))!=sorted(expected_metrics):viol.append('R6_metric_input_dependency_changed')
    if c.get('metrics')!=list(METRICS):viol.append('R6_required_metric_set_changed')
    if c.get('growth_relative_score_weights')!=[.8,.2]:viol.append('R6_confirmed_growth_weights_changed')
    if c.get('relative_score_definition')!='100*(strictly_lower+0.5*equal)/n; same valid7 cohort':viol.append('R6_relative_score_contract_changed')
    if any(c.get(k) is not None for k in ['aggregate_weights','profitability_inner_weights','structure_inner_weights']):viol.append('R6_unconfirmed_weights_invented')
    if c.get('three_year_cash_classification_policy')!='unconfirmed; report conditional view, never silently waive or enforce as finalized':viol.append('R6_unconfirmed_three_year_policy_changed')
    if c.get('original_legacy45_required_preserved') is not True:viol.append('R6_legacy_retention_contract_changed')
    if viol:raise ValueError('|'.join(viol))
    return c

def supplemental_scope_audit(root=ROOT):
    base=root/'supplemental_v20/cash';manifest=read(base/'manifest.json');rows=[]
    for entry in manifest['reports']:
        try:
            main=bound_file(base,entry,'main');notes=bound_file(base,entry,'notes',main)
            findings=[review_scope(notes,entry['report_year'],y,'OFS') for y in [2024,2023]]
            rows.append({'corp_code':entry['corp_code'],'receipt':entry['receipt'],'notes_source':entry['notes']['file'],'source_sha256':entry['notes']['sha256'],'target_period_scope_reviews':findings,'promotions_made':0})
        except (ValueError,KeyError,OSError,TypeError) as e:
            rows.append({'corp_code':entry.get('corp_code'),'receipt':entry.get('receipt'),'integrity_error':type(e).__name__+':'+str(e),'promotions_made':0})
    return rows

def build(records,raw,root=ROOT):
    contract=validate_contract(root);universe=read(root/'expected_universe_v18.json')
    expected=next(p['company_codes'] for p in universe['panels'] if p['fiscal_year']==2024 and p['scope']=='OFS')
    codes=[r.get('corp_code') for r in records]
    if len(codes)!=49 or len(set(codes))!=49 or set(codes)!=set(expected):raise ValueError('R6_company_population_changed')
    if any(r.get('fiscal_year')!=2024 or r.get('fs_div')!='OFS' for r in records):raise ValueError('R6_company_year_or_scope_changed')
    inputs=[];companies=[];semantic_issues=[]
    specs={x['input']:x for x in contract['inputs']}
    for r in records:
        cc=r['corp_code'];profile=read(Path(raw)/'company'/f'{cc}.json');values={};company_inputs={}
        for name,section,field in INPUTS:
            cell=r.get(section,{}).get(field,{});v=number(cell)
            if cell.get('status')=='ready' and v is None:semantic_issues.append({'code':'R6_nonfinite_or_invalid_ready_input','corp_code':cc,'field':field})
            if cell.get('status')!='ready' and cell.get('value') is not None:semantic_issues.append({'code':'R6_nonready_number_present','corp_code':cc,'field':field})
            if name=='included_operating_interest_t' and v is not None and v<0:
                semantic_issues.append({'code':'R6_interest_magnitude_wrong_sign','corp_code':cc,'field':field});v=None
            item={'corp_code':cc,'company_name':profile['corp_name'],'input':name,'section':section,'field':field,'year':specs[name]['period'],'fs_div':'OFS','unit':'KRW','status':cell.get('status','missing_field'),'numeric_ready':v is not None,'value':v,'value_kind':cell.get('value_kind','unresolved'),'reason':cell.get('reason','missing_canonical_field'),'source_receipts':sorted(receipts(cell.get('provenance',{}))),'provenance':cell.get('provenance',{}),'used_by_metrics':specs[name]['metrics']}
            inputs.append(item);company_inputs[name]=item;values[name]=v
        A,B=values['assets_t'],values['assets_prior'];avg=(A+B)/2 if A is not None and B is not None else None
        ratios={};holds={}
        def div(metric,numerator,denominator):
            missing=[n for n in DEPENDENCIES[metric] if values[n] is None]
            if missing:holds[metric]=['unresolved_input:'+n for n in missing];return None
            if denominator is None or denominator<=0 or not math.isfinite(denominator):holds[metric]=['invalid_nonpositive_denominator'];return None
            answer=numerator/denominator
            if not math.isfinite(answer):holds[metric]=['nonfinite_derived_ratio'];return None
            return answer
        for metric,numer,denom in [('g',values['revenue_t'],values['revenue_prior']),('a',A,B),('p',values['op_income_t'],values['revenue_t']),('r',values['net_income_t'],avg),('e',values['equity_t'],A),('q',values['current_assets_t'],values['current_liab_t']),('c',(values['ocf_t']+values['included_operating_interest_t']) if values['ocf_t'] is not None and values['included_operating_interest_t'] is not None else None,avg)]:
            v=div(metric,numer,denom);ratios[metric]=v-1 if v is not None and metric in {'g','a'} else v
        existing=number(r.get('derived_cash',{}).get('average_assets_2024_krw',{}))
        avg_match=existing is not None and avg is not None and existing==avg
        if existing is not None and avg is not None and existing!=avg:
            semantic_issues.append({'code':'R6_average_assets_source_conflict','corp_code':cc})
            for metric in ['r','c']:ratios[metric]=None;holds[metric]=['average_assets_source_conflict']
        policy3=all(number(r['cash'][f'ocf_{y}']) is not None and number(r['interest_adjustment'][f'operating_interest_adjustment_{y}']) is not None for y in [2022,2023,2024])
        all7=all(v is not None for v in ratios.values());capital_hold=values['equity_t'] is not None and values['equity_t']<=0
        companies.append({'corp_code':cc,'company_name':profile['corp_name'],'fiscal_year':2024,'fs_div':'OFS','model':'R6-성장확장(4:1)','ratios':ratios,'ratio_holds':holds,'metric_input_dependencies':DEPENDENCIES,'average_assets':avg,'average_assets_source_agreement':avg_match,'all_seven_raw_ratios_ready':all7,'capital_nonpositive_score_hold':capital_hold,'conditional_three_year_classification_ready':policy3,'conditional_all_seven_and_three_year_policy':all7 and policy3 and not capital_hold,'industry_code':profile.get('induty_code'),'ksic_version':None,'ksic_effective_date':None,'historical_ksic_verified':False,'reference_id':None,'reference_n':None,'growth_relative_score_weights':[.8,.2],'growth_relative_score':None,'aggregate_weights':None,'aggregate_score':None,'operational_score_allowed':False,'operational_holds':['aggregate_and_other_inner_weights_unconfirmed','industry_historical_version_unverified','common_seven_metric_reference_not_approved','reference_minimum_and_three_year_policy_unconfirmed']})
    scope_rows=supplemental_scope_audit(root)
    for s in scope_rows:
        if s.get('integrity_error'):semantic_issues.append({'code':'R6_supplemental_transport_scope_audit_failed','corp_code':s['corp_code'],'reason':s['integrity_error']})
        if s['corp_code']=='00763701' and any(x['status']!='OFS_SCOPE_WITNESS' for x in s.get('target_period_scope_reviews',[])):
            semantic_issues.append({'code':'R6_already_used_cross_filing_OFS_not_verified','corp_code':'00763701'})
    missing=[x for x in inputs if not x['numeric_ready']]
    summary={'version':21,'scope':'R6_current_t_source_inputs_not_aggregate_score','model':contract['model'],'authority_source_sha256':AUTHORITY_SHA,'company_count':49,'required_inputs_per_company':11,'input_cells':len(inputs),'unresolved_inputs':len(missing),'unresolved_by_field':dict(__import__('collections').Counter(x['field'] for x in missing)),'metric_numeric_ready':{k:sum(c['ratios'][k] is not None for c in companies) for k in METRICS},'all_seven_raw_ratios_ready_companies':sum(c['all_seven_raw_ratios_ready'] for c in companies),'conditional_three_year_ready_companies':sum(c['conditional_all_seven_and_three_year_policy'] for c in companies),'semantic_integrity_issues':semantic_issues,'statistical_imputation_used':False,'source_cells_promoted_by_R6_export':0,'source_companies_dropped':0,'aggregate_score_produced':False,'database_created':False}
    return {'contract':contract,'inputs':inputs,'companies':companies,'unresolved':missing,'supplemental_scope_audit':scope_rows,'summary':summary}

def save(out,result):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    for name,key in [('r6_inputs_v21.json','inputs'),('r6_company_metrics_v21.json','companies'),('r6_unresolved_v21.json','unresolved'),('r6_supplemental_scope_audit_v21.json','supplemental_scope_audit'),('r6_filter_summary_v21.json','summary'),('r6_contract_snapshot_v21.json','contract')]:write(out/name,result[key])
    for name,key in [('r6_inputs_v21.csv','inputs'),('r6_unresolved_v21.csv','unresolved')]:
        rows=result[key];columns=list(result['inputs'][0])
        with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,columns);w.writeheader()
            for row in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()})
