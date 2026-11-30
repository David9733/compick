"""P2 filter run: the existing extraction core on any raw folder, no fixed company count.

Reuses pipeline_v18.extract (account mapping, sign checks, revisions, employee checks, debt/cash proofs)
and the R6 ratio rules from r6_filter_v21 (same inputs, same formulas, unknown never zero).
Dropped on purpose: the 49-company population lock, contract-hash checks and per-version replays.
No database is written.
"""
import argparse,collections,json,math,sys
from pathlib import Path
CORE=Path(__file__).resolve().parent/'core'  # copy of r6_v30 core; only change: EUC-KR document decoding (textdec.py)
sys.path.insert(0,str(CORE));sys.path.insert(0,str(CORE/'filter'))
from pipeline_v18 import extract  # noqa: E402
from r6_filter_v21 import INPUTS,METRICS,DEPENDENCIES,number  # noqa: E402

FINANCE_KSIC='64'

def ratios_for(record,year=2024):
    values={};cells={}
    for name,section,field in INPUTS:
        field=field.replace('2024',str(year)).replace('2023',str(year-1))
        cell=record.get(section,{}).get(field,{});v=number(cell) if cell.get('status')=='ready' else None
        if name=='included_operating_interest_t' and v is not None and v<0:v=None
        values[name]=v;cells[name]={'field':field,'status':cell.get('status','missing_field'),'reason':cell.get('reason','missing_canonical_field'),'value':v}
    A,B=values['assets_t'],values['assets_prior'];avg=(A+B)/2 if A is not None and B is not None else None
    out={};holds={}
    def div(metric,num,den):
        miss=[n for n in DEPENDENCIES[metric] if values[n] is None]
        if miss:holds[metric]=['unresolved_input:'+n for n in miss];return None
        if den is None or den<=0 or not math.isfinite(den):holds[metric]=['invalid_nonpositive_denominator'];return None
        x=num/den
        if not math.isfinite(x):holds[metric]=['nonfinite_derived_ratio'];return None
        return x
    ocf,intr=values['ocf_t'],values['included_operating_interest_t']
    for m,num,den in [('g',values['revenue_t'],values['revenue_prior']),('a',A,B),('p',values['op_income_t'],values['revenue_t']),
                      ('r',values['net_income_t'],avg),('e',values['equity_t'],A),('q',values['current_assets_t'],values['current_liab_t']),
                      ('c',ocf+intr if ocf is not None and intr is not None else None,avg)]:
        v=div(m,num,den);out[m]=v-1 if v is not None and m in ('g','a') else v
    return out,holds,cells

def financial_format(raw,cc,year=2024):
    """KSIC 64 and no ifrs-full_CurrentAssets line in the OFS BS -> finance model (v29 rule)."""
    prof=json.loads((Path(raw)/'company'/f'{cc}.json').read_text())
    fs=Path(raw)/'fs'/f'{cc}_{year}_OFS.json'
    rows=json.loads(fs.read_text()).get('list',[]) if fs.exists() else []
    has_ca=any(r.get('account_id')=='ifrs-full_CurrentAssets' for r in rows)
    ksic=str(prof.get('induty_code',''))
    return ('finance' if ksic.startswith(FINANCE_KSIC) and rows and not has_ca else 'general'),ksic,prof.get('corp_name'),bool(rows)

def run(raw,out,year=2024,recover=None,recover_prior=None):
    records,summary=extract(raw,out,year,'OFS')
    recovery_log=[]
    if recover:
        import doc_recovery_v1
        recovery_log=doc_recovery_v1.apply(records,raw,{k:v for k,v in recover.items() if isinstance(v,str)},year)
        if recover_prior:recovery_log+=doc_recovery_v1.apply(records,raw,recover_prior,year)
        (Path(out)/'doc_recovery_log_v1.json').write_text(json.dumps(recovery_log,ensure_ascii=False,indent=1))
        (Path(out)/'filter_candidates_recovered_v1.json').write_text(json.dumps(records,ensure_ascii=False))
    companies=[];missing=collections.Counter();per_metric=collections.Counter()
    for r in records:
        cc=r['corp_code'];model,ksic,name,has_fs=financial_format(raw,cc,year)
        ratios,holds,cells=ratios_for(r,year)
        for n,c in cells.items():
            if c['value'] is None:missing[n]+=1
        for m,v in ratios.items():per_metric[m]+=v is not None
        emp={k:{'status':v.get('status'),'value':v.get('value')} for k,v in r.get('employee',{}).items() if isinstance(v,dict)}
        companies.append({'corp_code':cc,'name':name,'ksic':ksic,'model':model,'fs_2024_present':has_fs,'ratios':ratios,'ratio_holds':holds,
                          'all_seven_ready':all(v is not None for v in ratios.values()),'r6_inputs':cells,'employee':emp})
    gen=[c for c in companies if c['model']=='general']
    rep={'version':'p2-filter-v1','companies':len(companies),'general_model':len(gen),'finance_model':[c['name'] for c in companies if c['model']=='finance'],
         'no_fs_api':[c['name'] for c in companies if not c['fs_2024_present']],
         'general_all_seven_ready':sum(c['all_seven_ready'] for c in gen),
         'metric_ready_general':{m:sum(c['ratios'][m] is not None for c in gen) for m in METRICS},
         'r6_input_missing_cells_general':sum(1 for c in gen for v in c['r6_inputs'].values() if v['value'] is None),
         'r6_input_missing_by_input':dict(collections.Counter(n for c in gen for n,v in c['r6_inputs'].items() if v['value'] is None)),
         'employee_ready':dict(summary.get('employee_ready',{})),'document_recovered_cells':len([x for x in recovery_log if 'value' in x]),'recovery_conflicts':[x for x in recovery_log if 'conflict' in x],'unknown_is_zero':False}
    (Path(out)/'p2_companies_v1.json').write_text(json.dumps(companies,ensure_ascii=False,indent=1))
    (Path(out)/'p2_summary_v1.json').write_text(json.dumps(rep,ensure_ascii=False,indent=1))
    return rep,companies,records

def receipts_of(records,year):
    out={}
    for r in records:
        prov=(r.get('financial',{}).get(f'assets_{year}',{}) or {}).get('provenance',{}) or {}
        out[r['corp_code']]=prov.get('rcept_no')
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--year',type=int,default=2024);p.add_argument('--db',type=Path,help='stack this base_year into the year-stacked DuckDB (db_store_v1)');p.add_argument('--replace-year',action='store_true',help='swap a base_year that is already loaded')
    p.add_argument('--recover-prior',help='JSON {corp_code:[raw_dir, rcept_no, report_year]} older reports for t-2');p.add_argument('--nps',type=Path,help='nps_p2_v1.json from nps_collect_v1');p.add_argument('--recover',help='JSON {corp_code: annual report rcept_no} to recover from the document body')
    p.add_argument('--settlement',type=Path,help='settlement_cells_v1.json: confirmed customer settlement money (display-only ratio)')
    p.add_argument('--headcount',action='store_true',help='regular/contract from the saved DART HTML 합계 rows (../employee_headcount_v1)')
    a=p.parse_args();rep,companies,records=run(a.raw,a.out,a.year,json.loads(a.recover) if a.recover else None,json.loads(a.recover_prior) if a.recover_prior else None);print(json.dumps(rep,ensure_ascii=False,indent=1))
    import p2_scores_v1 as sc,p2_cash_policy_v1 as cp
    policy_log=cp.apply(companies,records,a.raw,a.year,{k:v for k,v in (json.loads(a.recover) if a.recover else {}).items() if isinstance(v,str)})
    (Path(a.out)/'cash_policy_log_v1.json').write_text(json.dumps(policy_log,ensure_ascii=False,indent=1,default=str))
    print('cash_policy',{k:v['status'] for k,v in policy_log.items()})
    persona2=json.loads((Path(__file__).resolve().parents[1]/'fin_v2'/'spec'/'persona2_fintech_list.json').read_text())
    settle=None
    if a.settlement:
        sj=json.loads(a.settlement.read_text());settle={c['corp_code']:{**c,'fiscal_year':sj['meta']['fiscal_year']} for c in sj['cells']}
    contract=sc.build_contract(companies,records,a.raw,persona2,a.year,receipts_of(records,a.year),json.loads(a.nps.read_text()) if a.nps else None,settle,
                             __import__('employee_headcount_v1').load() if a.headcount else None)
    (Path(a.out)/'p2_contract_v1.json').write_text(json.dumps(contract,ensure_ascii=False,indent=1))
    if a.db:print('duckdb',a.db,json.dumps(sc.build_duckdb(contract,a.db,replace=a.replace_year),ensure_ascii=False))
