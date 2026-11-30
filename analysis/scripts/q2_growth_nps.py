"""Company-level association, not a test of actual hiring or aligned annual periods."""
import hashlib,json
from pathlib import Path
import duckdb,numpy as np,pandas as pd
from analysis_common import parse_root
ROOT=parse_root()
OUT=Path(__file__).resolve().parents[1]/'outputs'
db=ROOT/'db/compick_general_p2_fy2025.duckdb';before=hashlib.sha256(db.read_bytes()).hexdigest()
with duckdb.connect(str(db),read_only=True) as c:
 df=c.execute("""select a.corp_code,a.name,a.fiscal_year,m.value revenue_growth,m.status revenue_status,
 a.nps_show_net_growth_12m net_growth,a.nps_display_note,n.oldest_ym,n.latest_ym,
 a.nps_show_new_rate_12m acquisition_rate,a.nps_show_loss_rate_12m loss_rate
 from app_company_card a join app_metrics m on a.corp_code=m.corp_code and a.fiscal_year=m.fiscal_year
 join nps n on a.corp_code=n.corp_code and a.fiscal_year=n.fiscal_year
 where m.metric_key='revenue_growth'""").fetchdf()
assert len(df)==34 and not df.corp_code.duplicated().any()
valid=df.revenue_status.eq('observed')&np.isfinite(df.revenue_growth)&np.isfinite(df.net_growth)
d=df[valid].copy();n=len(d)
x=d.revenue_growth.rank().to_numpy();y=d.net_growth.rank().to_numpy()
x=(x-x.mean())/np.linalg.norm(x-x.mean());y=(y-y.mean())/np.linalg.norm(y-y.mean());rho=float(x@y)
rng=np.random.default_rng(20261102);B=100000
null=np.array([x@rng.permutation(y) for _ in range(B)])
p=(1+int((abs(null)>=abs(rho)-1e-12).sum()))/(B+1)
# Leave one company out: influence check; not an independent test.
loo=[]
for i in range(n):
 z=d.drop(d.index[i]);r=float(z.revenue_growth.rank().corr(z.net_growth.rank()));loo.append({'omitted':d.iloc[i]['name'],'rho':r})
# Paired company bootstrap; exploratory interval conditional on observed sample.
rng=np.random.default_rng(20261103);boot=[]
for _ in range(10000):
 z=d.iloc[rng.integers(0,n,n)];r=z.revenue_growth.rank().corr(z.net_growth.rank())
 if np.isfinite(r):boot.append(r)
counts={}
for a,b in [(True,True),(True,False),(False,True),(False,False)]:
 counts[f'revenue_{"positive" if a else "nonpositive"}_nps_{"positive" if b else "nonpositive"}']=int(((d.revenue_growth.gt(0) if a else d.revenue_growth.le(0))&(d.net_growth.gt(0) if b else d.net_growth.le(0))).sum())
assert hashlib.sha256(db.read_bytes()).hexdigest()==before
result={'n_total':len(df),'n_valid':n,'excluded':df[~valid][['name','nps_display_note']].to_dict('records'),'revenue_year':2025,'nps_period':df[['oldest_ym','latest_ym']].drop_duplicates().to_dict('records'),'spearman_rho':rho,'two_sided_permutation_p':p,'permutations':B,'seed':20261102,'paired_bootstrap_percentile_95':np.quantile(boot,[.025,.975]).tolist(),'bootstrap_draws':10000,'bootstrap_seed':20261103,'leave_one_out_range':[min(v['rho'] for v in loo),max(v['rho'] for v in loo)],'leave_one_out':loo,'sign_counts':counts,'zero_counts':{'revenue':int(d.revenue_growth.eq(0).sum()),'nps':int(d.net_growth.eq(0).sum())},'db_unchanged':True,'db_sha256':before,'rows':df.to_dict('records')}
result=json.loads(pd.Series([result]).to_json(orient='values',double_precision=15))[0]
(OUT/'q2_growth_nps.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
df.to_csv(OUT/'q2_companies.csv',index=False,encoding='utf-8-sig')
print(json.dumps({k:v for k,v in result.items() if k not in ['rows','leave_one_out']},ensure_ascii=False,indent=2))
