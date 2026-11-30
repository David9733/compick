"""Scores and data-contract export for the P2 general cohort, plus the DuckDB build.

Rules (team decision 2026-10-26, db_missing_as_unconfirmed.json):
- company score: E70 (e70_v1, 최종안 2026-10-29) replaced the per-metric midrank percentile; all seven metrics are required.
- employment and pay: midrank percentile 100*(L+0.5T)/n over companies with a value; missing companies are left out of n.
- weights (성용 최종배점 2026-10-27, 01_COMPICK_최종배점_선정근거보고서.pdf): axes growth 15 : profit 31 : balance 31 : cash 23,
  metrics g9 a6 p15 r16 e19 q12 c23. Axis scores stay 0-100 (within-axis weights = metric points / axis points).
- missing values stay NULL with a status; never 0, never an average.
Employment (team decision 2026-10-28, 승연 approved 20:40:40 on 윤호 v3): 0.2 regular-ratio + 0.4 tenure + 0.4 (100 - NPS 12-month
loss rate), each a midrank percentile. The NPS rate is left out when the workplace has fewer than 50 members or members / staff is
outside 0.8~1.2 (team assumption). A missing part re-weights the others (status scored_partial, not ranked); none -> withheld.
"""
import json,math
from pathlib import Path

POINTS={'g':9,'a':6,'p':15,'r':16,'e':19,'q':12,'c':23}
AXIS_METRICS={'growth':'ga','profit':'pr','balance':'eq','cash':'c'}
AXIS_POINTS={k:sum(POINTS[m] for m in ms) for k,ms in AXIS_METRICS.items()}
AXES={k:tuple((m,POINTS[m]/AXIS_POINTS[k]) for m in ms) for k,ms in AXIS_METRICS.items()}
assert sum(POINTS.values())==100 and AXIS_POINTS=={'growth':15,'profit':31,'balance':31,'cash':23}
METRIC_KEYS={'g':'revenue_growth','a':'asset_growth','p':'op_margin','r':'roa','e':'equity_ratio','q':'current_ratio','c':'cash_generation'}
SIZE={'revenue':'revenue','op_income':'op_income','net_income':'net_income','assets':'total_assets','equity':'total_equity','liabilities':'total_liabilities','ocf':'operating_cf'}
SETTLEMENT_CLASS='결제·PG·VAN·송금'  # lookup key of fin_v2/spec/persona2_fintech_list.json, not a screen text
REF_GROUP='P2_fintech_all(provisional)'
COMPANY_RULE='company-e70-v1'  # 점수산식 통합 최종본 PART 4 (승연 최종안 2026-10-29)
COMPANY_NOTE=('E70: 지표 점수 E = 50 + 50t(0.70 + 0.20V_G + 0.10V_R), t는 기준점 거리(0%/자기자본 50%/유동 100%), G는 같은 해 핀테크 참조집단 안 평활 위치, '
              'R은 업종 위치를 n/(n+15)로 G 쪽에 당긴 값. 배점 성장15(매출9 자산6) 수익31(영업이익률15 ROA16) 재무구조31(자기자본비율19 유동비율12) 현금23. '
              '적자·현금유출 지표는 50점 미만이지만 총점은 50점을 넘을 수 있어요. 7개 중 하나라도 없으면 보류(재가중 없음).')

MARKET_NAMES={'유가':'코스피'}  # KRX 유가증권시장 = 코스피


def nps_span(r):
    """Months actually collected (newest, oldest), even when fewer than 12; 12-month rates stay NULL then."""
    months=r.get('months') or []
    return (r.get('latest_ym') or (months[0]['nps_ym'] if months else None), r.get('oldest_ym') or (months[-1]['nps_ym'] if months else None))


def derived_tenure(raw,cc,year,emp_total):
    """Headcount-weighted mean of the DART employee rows when the report gives no company total (team decision 2026-10-27,
    윤호 proposal approved by 승연). Used only when every row is a 남/여 row with a parsable tenure, the rows add up to the
    company staff total and the report date is the year end. A disclosed total that conflicts with its rows is not replaced."""
    import sys as _s
    _s.path.insert(0,str(Path(__file__).resolve().parent/'core'/'filter'))
    from employee_validation_v12 import tenure_years
    f=Path(raw)/'emp'/f'{cc}_{year}.json'
    if not f.exists() or emp_total is None:return None
    rows=json.loads(f.read_text()).get('list',[])
    num=lambda v:float(str(v).replace(',','')) if str(v or '').replace(',','').strip().replace('.','',1).isdigit() else None
    if not rows or any((r.get('sexdstn') or '').strip() not in ('남','여') for r in rows):return None
    if any(r.get('stlm_dt')!=f'{year}-12-31' for r in rows):return None
    n=[num(r.get('sm')) for r in rows];t=[tenure_years(r.get('avrg_cnwk_sdytrn')) for r in rows]
    if any(x is None for x in n) or any(t[i] is None for i in range(len(rows)) if n[i]>0) or abs(sum(n)-emp_total)>.5:return None
    return sum(t[i]*n[i] for i in range(len(rows)) if n[i]>0)/sum(n)

def midrank(values):
    """values: {id: number or None} -> {id: score or None}. Missing ids are excluded from n."""
    valid={k:v for k,v in values.items() if v is not None and math.isfinite(v)}
    n=len(valid);out={k:None for k in values}
    for k,v in valid.items():
        lower=sum(1 for x in valid.values() if x<v);tie=sum(1 for x in valid.values() if x==v)
        out[k]=100*(lower+0.5*tie)/n
    return out

EMPLOYMENT_RULE='employment-yunho-v2'  # 윤호 확정 패키지 v2 이름 (20:40:40)
EMPLOYMENT_WEIGHTS={'regular_ratio':0.2,'tenure':0.4,'loss_rate_inverse':0.4}
NPS_MIN_MEMBERS=50
NPS_STAFF_BAND=(0.8,1.2)
NPS_GUARD_TEXTS={
    'nps_small_sample':'국민연금 가입자가 50명 미만이라 상실률을 고용 점수에서 뺐어요',
    'nps_workplace_mismatch':'국민연금 사업장 가입자 수가 직원 수와 20% 넘게 달라 상실률을 고용 점수에서 뺐어요(사업장이 회사 전체가 아닐 수 있음)'}

def regular_ratio(staff,regular,contract):
    """1 - contract/staff; regular/staff when contract is unknown. None without a positive staff total."""
    if not staff or staff<=0:return None
    if contract is not None:return 1-contract/staff
    return None if regular is None else regular/staff

def nps_guard(members,staff):
    """Flag key when the NPS loss rate should not be scored, else None."""
    if members is None:return None
    if staff and not NPS_STAFF_BAND[0]<=members/staff<=NPS_STAFF_BAND[1]:return 'nps_workplace_mismatch'
    if members<NPS_MIN_MEMBERS:return 'nps_small_sample'
    return None

def employment_score(parts):
    """parts: {component: percentile or None} -> (score, status). Missing parts re-weight the others."""
    have={k:v for k,v in parts.items() if v is not None}
    if not have:return None,'withheld'
    w=sum(EMPLOYMENT_WEIGHTS[k] for k in have)
    score=sum(EMPLOYMENT_WEIGHTS[k]*v for k,v in have.items())/w
    return score,'scored' if len(have)==len(EMPLOYMENT_WEIGHTS) else 'scored_partial'

def company_scores(ratios,industry):
    """ratios: {cc: {g..c: value or None}}, industry: {cc: KSIC} -> ({cc: {'metric','axis','score','status','reason','detail'}}, calibration).

    E70 (최종안 2026-10-29, e70_v1): 지표 점수 E = 50 + 50t(0.70 + 0.20V_G + 0.10V_R), 같은 배점. 참조집단은 같은 해 보류 안 된 회사."""
    import e70_v1
    res=e70_v1.score_all(ratios,industry)
    out={}
    for cc,r in res.items():
        md=r['metric']
        out[cc]={'metric':{m:(md[m]['E'] if m in md else None) for m in METRIC_KEYS},'axis':r['axis'],'score':r['score'],'status':r['status'],'reason':r['reason'],
                 'detail':{k:{m:md[m][k] for m in md} for k in ('t','G','R')} if md else {}}
    return out,res.calibration

def status_of(cell_status,value):
    if value is None:return 'not_confirmed'
    if value==0:return 'explicit_zero'
    return 'observed'

def build_contract(companies,records,raw,persona2,year,receipts,nps=None,settlement=None,headcount=None):
    # headcount: employee_headcount_v1.load() — regular/contract from the DART HTML 합계 row (승연 approved 2026-10-29)
    hc_rows=[]
    if headcount:
        import employee_headcount_v1
        companies,hc_rows=employee_headcount_v1.apply(companies,headcount,year)
    recs={r['corp_code']:r for r in records}
    gen=[c for c in companies if c['model']=='general']
    cs,e70_cal=company_scores({c['corp_code']:c['ratios'] for c in gen},{c['corp_code']:c.get('ksic') for c in gen})
    sal=midrank({c['corp_code']:c['employee'].get('salary_disclosed',{}).get('value') for c in gen})
    def tenure_of(c):
        e=c['employee'];v=e.get('tenure_disclosed',{}).get('value')
        if v is not None:return v,'disclosed'
        if e.get('tenure_disclosed',{}).get('status')=='conflict':
            # team decision 2026-10-27 (승연): keep the company's disclosed total and mark the conflict instead of replacing it
            src=recs.get(c['corp_code'],{}).get('employee_source_record',{})
            v=src.get('tenure_disclosed_original_v12')
            return (v,'disclosed_conflicting_rows') if v is not None else (None,None)
        d=derived_tenure(raw,c['corp_code'],year,e.get('emp_total',{}).get('value'))
        return (d,'derived_headcount_weighted') if d is not None else (None,None)
    tenure={c['corp_code']:tenure_of(c) for c in companies}
    ten=midrank({c['corp_code']:tenure[c['corp_code']][0] for c in gen})
    nps={r['corp_code']:r for r in (nps or [])}
    ev=lambda c,k:c['employee'].get(k,{}).get('value')
    def contract_of(c):
        v=ev(c,'emp_contract')
        if v is None and ev(c,'emp_total') is not None and ev(c,'emp_regular') is not None and ev(c,'emp_total')>=ev(c,'emp_regular'):
            v=ev(c,'emp_total')-ev(c,'emp_regular')  # strict identity total = regular + contract
        return v
    guard={c['corp_code']:nps_guard((nps.get(c['corp_code']) or {}).get('avg_members_12m'),ev(c,'emp_total')) for c in gen}
    reg=midrank({c['corp_code']:regular_ratio(ev(c,'emp_total'),ev(c,'emp_regular'),contract_of(c)) for c in gen})
    loss=midrank({c['corp_code']:None if guard[c['corp_code']] else (nps.get(c['corp_code']) or {}).get('loss_rate_12m') for c in gen})
    def emp_parts(cc):
        return {'regular_ratio':reg[cc],'tenure':ten[cc],'loss_rate_inverse':None if loss[cc] is None else 100-loss[cc]}
    emp={c['corp_code']:employment_score(emp_parts(c['corp_code'])) for c in gen}
    n_loss=sum(1 for v in loss.values() if v is not None);n_reg=sum(1 for v in reg.values() if v is not None)
    cls={x['종목코드']:x for x in persona2['companies']}
    n_metric={METRIC_KEYS[m]:sum(1 for c in gen if c['ratios'].get(m) is not None) for m in METRIC_KEYS}
    n_company=sum(1 for v in cs.values() if v['score'] is not None)
    n_pay=sum(1 for v in sal.values() if v is not None);n_emp=sum(1 for v in ten.values() if v is not None)
    out={'meta':{'contract_version':'data-contract-v1','fiscal_year':year,'is_fake_sample':False,'persona':'p2','ref_group':REF_GROUP,
                 'note':'핀테크와 금융IT 34사 DART 별도재무제표. 결측은 NULL+status. 배점 성장15, 수익31, 재무구조31, 현금23(성용 최종배점 2026-10-27). 고용 점수는 0.2 정규직 비율 + 0.4 근속 + 0.4 (100-국민연금 12개월 상실률)'},
         'companies':[],'metrics':[],'scores':[],'employees':[],'flags':[]}
    for c in companies:
        cc=c['corp_code'];prof=json.loads((Path(raw)/'company'/f'{cc}.json').read_text());stock=prof.get('stock_code')
        info=cls.get(stock,{})
        out['companies'].append({'corp_code':cc,'stock_code':stock,'name':info.get('회사명') or prof.get('corp_name'),'persona':'p2','model':c['model'],
            'industry_code':c['ksic'],'industry_name':info.get('업종'),'ref_group':REF_GROUP,'market':MARKET_NAMES.get(info.get('시장'),info.get('시장')),'fiscal_year':year,'fs_div':'OFS','products':info.get('주요제품')})
        src={'name':'DART 사업보고서(OFS)','rcept_no':receipts.get(cc),'url':f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={receipts[cc]}" if receipts.get(cc) else None,'as_of':None}
        for m,key in METRIC_KEYS.items():
            v=c['ratios'].get(m);holds=c['ratio_holds'].get(m,[]);pol=c.get('c_policy') if m=='c' else None
            st=status_of(None,v);reason=';'.join(holds)
            if pol:reason=pol['status'] if v is not None else pol.get('reason',pol['status']);st='policy_applied' if v is not None else 'not_confirmed'
            out['metrics'].append({'corp_code':cc,'fiscal_year':year,'metric_key':key,'axis':next(a for a,p in AXES.items() if m in dict(p)),
                'value':v,'unit':'ratio','status':st,'status_reason':reason,'source':src})
        fin=recs.get(cc,{}).get('financial',{});cash=recs.get(cc,{}).get('cash',{})
        for y in (year,year-1,year-2):
            for base,key in SIZE.items():
                cell=(cash if base=='ocf' else fin).get(f'{base}_{y}',{});v=cell.get('value') if cell.get('status')=='ready' else None
                out['metrics'].append({'corp_code':cc,'fiscal_year':y,'metric_key':key,'axis':'size','value':v,'unit':'원',
                    'status':status_of(cell.get('status'),v),'status_reason':'' if v is not None else cell.get('reason','missing'),'source':src})
        for y in (year-1,year-2):
            gv=lambda b:(lambda c:c.get('value') if c.get('status')=='ready' else None)(fin.get(f'{b}_{y}',{}))
            rv,ov,lv2,ev2=gv('revenue'),gv('op_income'),gv('liabilities'),gv('equity')
            om=ov/rv if rv not in (None,0) and ov is not None else None
            out['metrics'].append({'corp_code':cc,'fiscal_year':y,'metric_key':'op_margin','axis':'display','value':om,'unit':'ratio','status':status_of(None,om),'status_reason':'' if om is not None else 'revenue_or_op_income_unconfirmed','source':src})
            imp=ev2 is not None and ev2<=0;dr2=lv2/ev2 if lv2 is not None and ev2 is not None and ev2>0 else None
            out['metrics'].append({'corp_code':cc,'fiscal_year':y,'metric_key':'debt_ratio','axis':'display','value':dr2,'unit':'ratio','status':'capital_impaired' if imp else status_of(None,dr2),'status_reason':'자본총계 0 이하(완전자본잠식): 부채비율 계산 불가' if imp else ('' if dr2 is not None else 'liabilities_or_equity_unconfirmed'),'source':src})
        L=fin.get(f'liabilities_{year}',{});E=fin.get(f'equity_{year}',{})
        lv=L.get('value') if L.get('status')=='ready' else None;ev=E.get('value') if E.get('status')=='ready' else None
        dr=lv/ev if lv is not None and ev is not None and ev>0 else None
        impaired=ev is not None and ev<=0
        out['metrics'].append({'corp_code':cc,'fiscal_year':year,'metric_key':'debt_ratio','axis':'balance','value':dr,'unit':'ratio',
            'status':'capital_impaired' if impaired else status_of(None,dr),'status_reason':'자본총계 0 이하(완전자본잠식): 부채비율 계산 불가' if impaired else ('' if dr is not None else 'liabilities_or_equity_unconfirmed'),'source':src})
        sc_=(settlement or {}).get(cc)
        if sc_ and sc_['status']=='confirmed' and sc_['fiscal_year']==year:
            # display only: equity / (assets - customer settlement money), settlement_v1 confirmed cells; never scored
            A_=fin.get(f'assets_{year}',{});av=A_.get('value') if A_.get('status')=='ready' else None
            sv=sc_['amount']*1000
            ok=av is not None and ev is not None and av>sv
            out['metrics'].append({'corp_code':cc,'fiscal_year':year,'metric_key':'equity_ratio_ex_settlement','axis':'display','value':ev/(av-sv) if ok else None,'unit':'ratio',
                'status':'observed' if ok else 'not_confirmed','status_reason':f"고객 정산금 {round(sv/1e8):,}억원({sc_['account']})을 자산에서 뺀 참고값. 점수 미반영" if ok else 'assets_or_equity_unconfirmed',
                'source':{'name':'DART 감사보고서 주석(별도)','rcept_no':sc_['rcept_no'],'url':f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={sc_['rcept_no']}",'as_of':None}})
        if impaired:
            out['flags'].append({'corp_code':cc,'flag':'capital_impairment','message':'자본총계가 마이너스(완전자본잠식)입니다. 재무 위험 신호예요'})
        # absolute warnings, independent of the percentile rank; decided only when every input value exists
        cell=lambda base,y:(lambda c_:c_.get('value') if c_.get('status')=='ready' else None)(fin.get(f'{base}_{y}',{}))
        op=cell('op_income',year)
        if op is not None and op<0:
            out['flags'].append({'corp_code':cc,'flag':'operating_loss','message':f'영업손실: {year}년 영업이익이 마이너스예요'})
        # E70 표시 규칙(점수 변경 없음): 순손실·현금유출 배지
        rr,cc_=c['ratios'].get('r'),c['ratios'].get('c')
        if rr is not None and rr<0:
            out['flags'].append({'corp_code':cc,'flag':'net_loss','message':f'순손실: {year}년 당기순이익이 마이너스예요'})
        if cc_ is not None and cc_<0:
            out['flags'].append({'corp_code':cc,'flag':'cash_outflow','message':f'현금유출: {year}년 영업활동 현금흐름(영업 지급이자 보정)이 마이너스예요'})
        q=c['ratios'].get('q')
        if q is not None and q<1:
            out['flags'].append({'corp_code':cc,'flag':'current_ratio_below_100','message':'유동비율 100% 미만: 1년 안에 갚을 빚이 1년 안에 현금으로 바꿀 수 있는 자산보다 많아요'})
        rv=[cell('revenue',y) for y in (year-2,year-1,year)]
        if None not in rv and rv[0]>rv[1]>rv[2]:
            out['flags'].append({'corp_code':cc,'flag':'revenue_decline_2y','message':f'매출 2년 연속 감소({year-2}→{year})'})
        if c['model']=='general':
            s=cs[cc]
            out['scores'].append({'corp_code':cc,'criterion':'company','score':s['score'],'status':s['status'],'axis_scores':s['axis'],
                'metric_scores':{METRIC_KEYS[m]:v for m,v in s['metric'].items()},
                **{'e70_'+k.lower():{METRIC_KEYS[m]:v for m,v in s['detail'].get(k,{}).items()} for k in ('t','G','R')},
                'ref_group':REF_GROUP,'ref_n':n_company,'metric_ref_n':n_metric,'rule_version':COMPANY_RULE,'weights_note':COMPANY_NOTE})
            out['scores'].append({'corp_code':cc,'criterion':'pay','score':sal[cc],'status':'scored' if sal[cc] is not None else 'withheld','ref_group':REF_GROUP,'ref_n':n_pay,'rule_version':'pay-midrank-v1','weights_note':''})
            es,est=emp[cc]
            out['scores'].append({'corp_code':cc,'criterion':'employment','score':es,'status':est,'axis_scores':emp_parts(cc),
                'ref_group':REF_GROUP,'ref_n':sum(1 for v in emp.values() if v[0] is not None),'metric_ref_n':{'regular_ratio':n_reg,'tenure':n_emp,'loss_rate_12m':n_loss},
                'rule_version':EMPLOYMENT_RULE,'weights_note':'0.2 정규직 비율 백분위 + 0.4 근속 백분위 + 0.4 (100-12개월 상실률 백분위). 국민연금 가입자 50명 미만이나 가입자/직원 0.8~1.2 밖이면 상실률 제외. 빠진 요소는 남은 가중치로 다시 나눈 부분 점수(순위 제외)'})
            if guard[cc]:out['flags'].append({'corp_code':cc,'flag':guard[cc],'message':NPS_GUARD_TEXTS[guard[cc]]})
            r=nps.get(cc)
            if r:out.setdefault('nps',[]).append({'corp_code':cc,'nps_match_status':r['nps_match_status'],'wkpl_nm':r.get('wkpl_nm'),'latest_ym':nps_span(r)[0],'oldest_ym':nps_span(r)[1],
                'avg_members_12m':r.get('avg_members_12m'),'loss_rate_12m':r.get('loss_rate_12m'),'new_rate_12m':r.get('new_rate_12m'),'net_growth_12m':r.get('net_growth_12m'),
                'status':'observed' if r.get('loss_rate_12m') is not None else 'not_confirmed','status_reason':(r.get('alias_reason') or '') if r.get('loss_rate_12m') is not None else (r['nps_match_status'] if r['nps_match_status']!='matched' else 'less_than_12_months'),
                'note':'국민연금 상실자는 퇴사자가 아님(납부예외 포함, 1개월 시차). 퇴사율 표현 금지'})
        e=c['employee'];g=lambda k:e.get(k,{}).get('value')
        contract=g('emp_contract');derived=False
        if contract is None and g('emp_total') is not None and g('emp_regular') is not None and g('emp_total')>=g('emp_regular'):
            contract=g('emp_total')-g('emp_regular');derived=True  # strict identity total = regular + contract; original blank kept in contract_derived
        out['employees'].append({'corp_code':cc,'fiscal_year':year,'staff_total':g('emp_total'),'regular':g('emp_regular'),'contract':contract,'contract_derived':int(derived),
            'avg_tenure_years':tenure[cc][0],'avg_tenure_method':tenure[cc][1],'avg_salary':g('salary_disclosed'),'unit':'원','salary_note':'직원 1인 평균급여이며 신입 연봉이 아닙니다',
            'status':'observed' if g('emp_total') is not None else 'not_confirmed','source':src})
        if SETTLEMENT_CLASS in (info.get('분류') or []):
            out['flags'].append({'corp_code':cc,'flag':'settlement_caution','message':'정산금 포함 주의: 고객 정산금이 부채에 함께 잡혀 부채와 자기자본 비율이 실제보다 나빠 보일 수 있어요'})
        if c['model']=='finance':
            out['flags'].append({'corp_code':cc,'flag':'finance_model','message':'금융업 회사라 일반 회사와 같은 점수로 비교하지 않아요'})
    out['employee_headcount_sources']=hc_rows
    out['score_calibration']=[{'fiscal_year':year,'rule_version':COMPANY_RULE,'metric_key':METRIC_KEYS[m],'n':e70_cal['n'],'median':e70_cal['median'][m],
                               's':e70_cal['s'][m],'h':e70_cal['h'][m]} for m in METRIC_KEYS]
    if hc_rows:out['meta']['headcount_source']=employee_headcount_v1.SOURCE_KIND
    for t_ in ('scores','nps','flags'):
        out[t_]=[{'corp_code':r['corp_code'],'fiscal_year':year,**{k:v for k,v in r.items() if k!='corp_code'}} for r in out.get(t_,[])]
    return out

def build_duckdb(contract,path,replace=False):
    """Stack this contract's base_year into the year-stacked store (db_store_v1). Kept for the old call sites."""
    import db_store_v1
    return db_store_v1.load_year(contract,path,replace=replace)
