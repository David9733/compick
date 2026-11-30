"""R6 c policy for P2 (team decision 2026-10-26, cash_interest_policy.json, applied to the P2 cohort).

Rule 1: interest paid is presented outside operating activities (financing or investing) -> OCF holds no
        interest; c = reported OCF / average assets, status '보정 불필요(재무와 투자활동 분류)'. Not a zero approval.
Rule 2: no usable interest-paid line inside OCF -> c_upper adds total finance costs. If the midrank percentile of c
        and c_upper inside the P2 reference group is identical, use c with status '보정 미확인(영향 미미)';
        otherwise, or when no finance cost line exists, c stays unscored: '확인 안 됨'.
A positive amount on an operating 'interest paid' row is sign-ambiguous and is treated as Rule 2.
"""
import json,re
from pathlib import Path
import doc_recovery_v1 as dr
import doc_fs_v1 as d
S1='보정 불필요(재무와 투자활동 분류)';S2='보정 미확인(영향 미미)';SU='확인 안 됨'
# 2026-11-02 (적재규정 R7): 점수를 못 매긴 c에는 원문에서 무엇을 봤는지 이유 문장을 남긴다. status(SU)는 그대로
WHY_NO_COST=('현금흐름표에 이자 지급 줄이 없고, 손익계산서에서 금융원가(이자비용) 금액을 하나로 확인하지 못함. '
             '영업활동현금흐름에 이자 지급이 들어 있는지 알 수 없어 금융원가를 더한 상한(c_upper)을 만들 수 없음')
WHY_RANK=('현금흐름표에 이자 지급 줄이 없음. 손익계산서 금융원가를 영업활동현금흐름에 더한 상한(c_upper)으로 바꾸면 '
          '참조집단 안 순위가 달라져 어느 값이 맞는지 정할 수 없음')
OUTSIDE=('ifrs-full_InterestPaidClassifiedAsFinancingActivities','ifrs-full_InterestPaidClassifiedAsInvestingActivities')
OP_PAID='ifrs-full_InterestPaidClassifiedAsOperatingActivities';FIN_COST='ifrs-full_FinanceCosts'

def num(v):
    s=str(v if v is not None else '').replace(',','').strip()
    return int(s) if re.fullmatch(r'-?[0-9]+',s) else None

def evidence_api(raw,cc,year):
    rows=json.loads((Path(raw)/'fs'/f'{cc}_{year}_OFS.json').read_text())['list']
    cf=[r for r in rows if r.get('sj_div')=='CF'];out=[r for r in cf if r['account_id'] in OUTSIDE]
    op=[r for r in cf if r['account_id']==OP_PAID and num(r.get('thstrm_amount'))]
    cost={num(r.get('thstrm_amount')) for r in rows if r.get('sj_div') in ('IS','CIS') and r['account_id']==FIN_COST}
    cost=next(iter(cost)) if len(cost)==1 else None
    return {'outside_rows':[(r['account_id'],r['account_nm'],r.get('thstrm_amount')) for r in out],
            'operating_rows':[(r['account_nm'],r.get('thstrm_amount')) for r in op],'finance_cost':cost,'source':f'fs/{cc}_{year}_OFS.json'}

def evidence_doc(raw,rcpt):
    xml=Path(raw)/'document'/rcpt/f'{rcpt}.xml';st=dr.statements(xml);scale=d.SCALE[st['IS']['unit']]
    section=None;op=[];outside=[]
    for lab,cells,_ in st['CF']['rows']:
        if re.match(r'^[ⅠI]\.',lab):section='op'
        elif re.match(r'^[ⅡⅢ]+\.',lab):section='other'
        if '이자' in lab and ('지급' in lab or '비용' in lab):
            nums=[d.number(c) for c in cells if d.number(c) not in (None,'NaN')]
            (op if section=='op' else outside).append((lab,nums[0] if nums else None))
    costs=[]
    for lab,cells,_ in st['IS']['rows']:
        if re.search(r'(이자비용|금융비용|금융원가)$',lab.replace(' ','')):
            nums=[d.number(c) for c in cells[1:] if d.number(c) not in (None,'NaN')]
            if nums:costs.append(nums[0]*scale)
    return {'outside_rows':outside,'operating_rows':op,'finance_cost':costs[0] if len(costs)==1 else None,'source':str(xml)}

def midrank(v,vals):
    L=sum(1 for x in vals if x<v);T=sum(1 for x in vals if x==v);return 100*(L+0.5*T)/len(vals)

def apply(companies,records,raw,year,doc_receipts):
    rec={r['corp_code']:r for r in records};by={c['corp_code']:c for c in companies}
    targets=[c for c in companies if c['ratios'].get('c') is None and all(c['ratios'].get(m) is not None for m in 'gapreq')
             and c['ratio_holds'].get('c')==['unresolved_input:included_operating_interest_t']]
    peers={c['corp_code']:c['ratios']['c'] for c in companies if c['ratios'].get('c') is not None}
    log={}
    for c in targets:
        cc=c['corp_code'];ev=evidence_doc(raw,doc_receipts[cc]) if cc in doc_receipts else evidence_api(raw,cc,year)
        ocf=rec[cc]['cash'][f'ocf_{year}']['value'];A=rec[cc]['financial'][f'assets_{year}']['value'];B=rec[cc]['financial'][f'assets_{year-1}']['value'];avg=(A+B)/2
        base=ocf/avg;item={'ocf':ocf,'average_assets':avg,'c':base,'evidence':ev}
        if ev['outside_rows'] and not ev['operating_rows']:
            item.update(rule=1,status=S1,c_scored=True)
        elif ev['finance_cost'] is not None and ev['finance_cost']>=0:
            up=(ocf+ev['finance_cost'])/avg;pool=[v for k,v in peers.items() if k!=cc]
            same=midrank(base,pool+[base])==midrank(up,pool+[up])
            item.update(rule=2,c_upper=up,status=S2 if same else SU,c_scored=same)
            if not same:item['reason_text']=f"{WHY_RANK} (c {base:.4f}, c_upper {up:.4f}, 출처 {ev['source']})"
        else:
            item.update(rule=2,status=SU,c_scored=False,reason='finance_cost_line_missing',reason_text=f"{WHY_NO_COST} (출처 {ev['source']})")
        log[cc]=item
    for cc,item in log.items():
        c=by[cc]
        if item['c_scored']:
            c['ratios']['c']=item['c'];c['ratio_holds'].pop('c',None);c['all_seven_ready']=all(v is not None for v in c['ratios'].values())
        c['c_policy']={'rule':item['rule'],'status':item['status'],**({'reason':item['reason_text']} if item.get('reason_text') else {})}
    return log
