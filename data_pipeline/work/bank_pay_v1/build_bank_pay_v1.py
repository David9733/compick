"""Savings-bank pay score from NPS (국민연금) 고지금액 기반 추정 연봉, 79 banks.
est = 최신월 고지금액 / 가입자 / 0.09 * 12. 기준소득월액 상한 때문에 고연봉일수록 과소 추정 — 공시 평균급여가 아니다.
score = midrank percentile 100*(L+0.5T)/n within the 79 banks (same rule as fintech pay-midrank-v1).
Inputs: bank_employment_inputs.json (NPS est pay) + se001_staff.json (FISIS code) from work/bank-dart-1031 (2026-10-31)."""
import hashlib,json,sys
from pathlib import Path
SRC=Path('/Users/wonseung-yeon/Documents/Codex/2026-10-29/new-chat/work/bank-dart-1031')
OUT=Path(__file__).resolve().parents[2]/'frontend'/'report_inputs'/'employment'/'bank_pay_nps_20261101.json'
inputs=json.loads((SRC/'combined/bank_employment_inputs.json').read_text())
codes={r['bank']:r['fisis_cd'] for r in json.loads((SRC/'fisis-staff/se001_staff.json').read_text())}
rows=[]
for r in inputs:
    if r.get('est_pay_nps_manwon') is None: sys.exit(f"missing NPS pay: {r['bank']}")
    rows.append({'bank_code':codes[r['bank']],'bank':r['fisis_nm'],'est_annual_pay_manwon':r['est_pay_nps_manwon'],
                 'nps_ym':r['nps_latest_ym'],'nps_members':r['nps_members'],'nps_workplace':r['nps_wkpl']})
assert len(rows)==79 and len({r['bank_code'] for r in rows})==79
vals=[r['est_annual_pay_manwon'] for r in rows]
for r in rows:
    v=r['est_annual_pay_manwon'];L=sum(x<v for x in vals);T=sum(x==v for x in vals)
    r['pay_score']=100*(L+0.5*T)/len(vals)
    r['ref_n']=len(vals)
OUT.write_text(json.dumps({'model_id':'SB_PAY_NPS_ESTIMATE_V1_20261101','rule':'pay-midrank-v1 (은행 79곳 안 백분위)',
    'basis':'국민연금 고지금액 기반 추정 연봉 (기준소득월액 상한으로 고연봉 과소 추정, 공시 평균급여 아님)',
    'source_sha256':{n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in ['combined/bank_employment_inputs.json','fisis-staff/se001_staff.json']},
    'rows':rows},ensure_ascii=False,indent=1))
print(OUT,len(rows),min(vals),max(vals))
