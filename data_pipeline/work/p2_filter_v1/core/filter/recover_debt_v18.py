"""Recover only source-proven debt cells; preserve every original raw literal."""
from copy import deepcopy
from pathlib import Path
from account_filter import filter_statement, BORROW_KEYS
from primary_debt_zero_v18 import verify

def recover(d, initial, checks, document, scope, amap=None):
    if not document or not Path(document).is_file():
        return initial, checks
    result=verify(d.get('list') or [],document,scope,require_archive=True)
    if result.get('status')!='verified' or result.get('eligible_for_promotion') is not True:
        return initial, checks
    patched=deepcopy(d)
    applied=[]
    for proof in result['proofs']:
        targets=[r for r in patched['list'] if r.get('sj_div')=='BS'
                 and r.get('account_id')==proof['account_id']
                 and r.get('account_nm')==proof['account_name']]
        if len(targets)!=1:
            raise ValueError('Source-proven debt cell is not unique')
        row=targets[0];col=proof['period_column']
        if row.get(col)!=proof['raw_api_value'] or proof['derived_value']!=0:
            raise ValueError('Source-proven debt cell changed before application')
        row[col]='0';applied.append(proof)
    candidate,candidate_checks=filter_statement(patched,amap,primary_document=document,fs_div=scope)
    before={(r['key'],r['기간차']):r for r in initial}
    allowed=set(BORROW_KEYS)|{'total_borrowings'}
    output=[]
    for cell in candidate:
        original=before[(cell['key'],cell['기간차'])]
        if cell['key'] not in allowed or cell['값']==original['값']:
            output.append(original);continue
        evidence=[p for p in applied if p['fiscal_year']==p['reporting_year']-cell['기간차']]
        if original['값'] is not None or cell['값'] is None or not evidence:
            raise ValueError('Debt recovery would replace an observation or lack proof')
        output.append({**cell,'원값':original.get('원값',''),
                       '원문상태_v18':original['상태'],
                       '원문계산검증근거_v18':evidence,
                       '값종류_v18':'identity_derived_not_explicitly_reported',
                       '부호처리':original.get('부호처리',''),
                       '숫자해석':original.get('숫자해석','')})
    return output,candidate_checks
