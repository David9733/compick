"""Q5 company/year paired profit and operating cash; yearly descriptive statistics."""
from pathlib import Path
import hashlib,json
import duckdb,numpy as np,pandas as pd
from analysis_common import parse_root
root=parse_root();out=Path(__file__).resolve().parents[1]/'outputs';db=root/'db/compick_general_p2_fy2025.duckdb';before=hashlib.sha256(db.read_bytes()).hexdigest()
with duckdb.connect(str(db),read_only=True) as c:
 t=c.execute("select corp_code,name,fiscal_year,metric_key,value,status from app_trend where metric_key in ('revenue','op_income','net_income','operating_cf')").fetchdf()
 flags=c.execute("select corp_code,fiscal_year from flags where flag='settlement_caution'").fetchdf()
assert not t.duplicated(['corp_code','fiscal_year','metric_key']).any()
assert t.status.eq('observed').all() and np.isfinite(t.value).all()
d=t.pivot(index=['corp_code','name','fiscal_year'],columns='metric_key',values='value').reset_index();assert len(d)==102 and not d.isna().any().any()
d['cash_minus_net']=d.operating_cf-d.net_income
d['cash_minus_operating']=d.operating_cf-d.op_income
valid=d.revenue.gt(0);d['net_margin']=np.where(valid,d.net_income/d.revenue,np.nan);d['cf_margin']=np.where(valid,d.operating_cf/d.revenue,np.nan);d['gap_revenue_pp']=np.where(valid,100*d.cash_minus_net/d.revenue,np.nan)
# Latest-year business classification only, never backcast as historical ownership.
flagcodes=set(flags.loc[flags.fiscal_year.eq(2025),'corp_code']);d['settlement_caution_2025']=d.corp_code.isin(flagcodes)
result={'method':'yearly descriptive company comparisons; no pooled 102-row significance test','db_sha256':before,'years':{},'rows':json.loads(d.to_json(orient='records',double_precision=15))}
for year,z in d.groupby('fiscal_year'):
 signs={}
 for profit in ['net_income','op_income']:
  signs[profit]={}
  for pn in ['positive','negative','zero']:
   for cn in ['positive','negative','zero']:
    f=lambda s,k: s.gt(0) if k=='positive' else s.lt(0) if k=='negative' else s.eq(0)
    signs[profit][pn+'_profit_'+cn+'_cash']=int((f(z[profit],pn)&f(z.operating_cf,cn)).sum())
 result['years'][str(year)]={'n':len(z),'signs':signs,'cash_minus_net_median_eok':float(z.cash_minus_net.median()/1e8),'absolute_gap_median_eok':float(z.cash_minus_net.abs().median()/1e8),'gap_revenue_pp_quartiles':z.gap_revenue_pp.quantile([.25,.5,.75]).tolist(),'positive_revenue_n':int(z.revenue.gt(0).sum()),'spearman_amount_net_cash':float(z.net_income.rank().corr(z.operating_cf.rank())),'spearman_margin_net_cash':float(z.net_margin.rank().corr(z.cf_margin.rank()))}
latest=d[d.fiscal_year.eq(2025)]
result['latest_positive_net_negative_cash_companies']=latest.loc[latest.net_income.gt(0)&latest.operating_cf.lt(0),['name','net_income','operating_cf','cash_minus_net','settlement_caution_2025']].to_dict('records')
result['db_unchanged']=before==hashlib.sha256(db.read_bytes()).hexdigest();assert result['db_unchanged']
(out/'q5_profit_cash.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');d.to_csv(out/'q5_companies.csv',index=False,encoding='utf-8-sig')
print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False,indent=2))
