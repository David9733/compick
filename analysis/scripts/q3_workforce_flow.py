"""Q3 descriptive median-based classification; no hiring/turnover interpretation."""
import hashlib,json
from pathlib import Path
import duckdb,numpy as np,pandas as pd
from analysis_common import parse_root
ROOT=parse_root();OUT=Path(__file__).resolve().parents[1]/'outputs'
p=ROOT/'db/compick_general_p2_fy2025.duckdb';before=hashlib.sha256(p.read_bytes()).hexdigest()
with duckdb.connect(str(p),read_only=True) as c:
 df=c.execute('''select a.corp_code,a.name,a.nps_avg_members_12m avg_members,
 a.nps_show_new_rate_12m acquisition,a.nps_show_loss_rate_12m loss,
 a.nps_show_net_growth_12m net,a.nps_display_note note,
 list_contains(a.flags,'nps_small_sample') small_sample,
 list_contains(a.flags,'nps_workplace_mismatch') mismatch,n.oldest_ym,n.latest_ym
 from app_company_card a join nps n on a.corp_code=n.corp_code and a.fiscal_year=n.fiscal_year''').fetchdf()
assert len(df)==34 and not df.corp_code.duplicated().any()
valid=np.isfinite(df.acquisition)&np.isfinite(df.loss)&np.isfinite(df.net)&~df.small_sample&~df.mismatch
d=df[valid].copy();assert np.allclose(d.acquisition-d.loss,d.net)
med=d[['acquisition','loss']].median()
def classify(z,cut):
 return pd.Series(np.where(z.acquisition.ge(cut.acquisition),'취득 상대높음','취득 상대낮음'),index=z.index)+' · '+pd.Series(np.where(z.loss.ge(cut.loss),'상실 상대높음','상실 상대낮음'),index=z.index)
d['group']=classify(d,med)
groups=[]
for label,z in d.groupby('group'):
 groups.append({'label':label,'n':len(z),'companies':z.name.tolist(),'acquisition_median_pct':float(z.acquisition.median()*100),'loss_median_pct':float(z.loss.median()*100),'net_median_pct':float(z.net.median()*100),'net_positive':int(z.net.gt(0).sum()),'net_negative':int(z.net.lt(0).sum())})
# sensitivity to sample definition and to omitting one company
allvalid=df[np.isfinite(df.acquisition)&np.isfinite(df.loss)].copy();allcut=allvalid[['acquisition','loss']].median()
changed=d.loc[classify(d,allcut).ne(d.group),'name'].tolist()
changes=[]
for i in d.index:
 z=d.drop(i);cut=z[['acquisition','loss']].median();n=int(classify(z,cut).ne(z.group).sum());changes.append(n)
assert hashlib.sha256(p.read_bytes()).hexdigest()==before
result={'n_total':len(df),'n_primary':len(d),'period':d[['oldest_ym','latest_ym']].drop_duplicates().to_dict('records'),'excluded':df[~valid][['name','note','avg_members']].to_dict('records'),'thresholds_pct':(med*100).to_dict(),'threshold_rule':'greater than or equal to sample median = relatively high; not an external standard','groups':groups,'including_small_sample_thresholds_pct':(allcut*100).to_dict(),'changed_primary_companies_if_small_sample_included':changed,'leave_one_out_other_company_label_changes_range':[min(changes),max(changes)],'net_sign_counts':{'positive':int(d.net.gt(0).sum()),'negative':int(d.net.lt(0).sum()),'zero':int(d.net.eq(0).sum())},'db_sha256':before,'db_unchanged':True,'rows':d.to_dict('records')}
result=json.loads(pd.Series([result]).to_json(orient='values',double_precision=15))[0]
(OUT/'q3_workforce_flow.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');d.to_csv(OUT/'q3_companies.csv',index=False,encoding='utf-8-sig')
print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False,indent=2))
