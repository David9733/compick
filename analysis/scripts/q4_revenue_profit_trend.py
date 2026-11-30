"""Three annual observations; describe consecutive directions, no forecasting."""
from pathlib import Path
import json,hashlib
import duckdb,numpy as np,pandas as pd
from analysis_common import parse_root
root=parse_root();out=Path(__file__).resolve().parents[1]/'outputs';db=root/'db/compick_general_p2_fy2025.duckdb'
before=hashlib.sha256(db.read_bytes()).hexdigest()
with duckdb.connect(str(db),read_only=True) as c:
 d=c.execute("select corp_code,name,fiscal_year,metric_key,value,status from app_trend where metric_key in ('revenue','op_income') order by corp_code,fiscal_year").fetchdf()
assert not d.duplicated(['corp_code','fiscal_year','metric_key']).any()
rows=[];excluded=[]
def direction(a):
 delta=np.diff(a)
 if np.all(delta>0):return '2회 연속 증가'
 if np.all(delta<0):return '2회 연속 감소'
 if np.all(delta==0):return '2회 모두 동일'
 return '방향 혼합·동일 포함'
for code,z in d.groupby('corp_code'):
 if len(z)!=6 or not z.status.eq('observed').all() or not np.isfinite(z.value).all() or set(z.fiscal_year)!={2023,2024,2025}:
  excluded.append(code);continue
 w=z.pivot(index='fiscal_year',columns='metric_key',values='value').sort_index();r=w.revenue.to_numpy();o=w.op_income.to_numpy()
 row={'corp_code':code,'name':z.name.iloc[0],'revenue_direction':direction(r),'profit_direction':direction(o),'profit_signs':'→'.join('흑자' if v>0 else '적자' if v<0 else '0' for v in o)}
 for i,y in enumerate([2023,2024,2025]):row[f'revenue_{y}']=float(r[i]);row[f'op_income_{y}']=float(o[i])
 rows.append(row)
f=pd.DataFrame(rows);cross=f.groupby(['revenue_direction','profit_direction']).size().reset_index(name='n')
assert len(f)+len(excluded)==34
assert hashlib.sha256(db.read_bytes()).hexdigest()==before
j={'n':len(f),'excluded':excluded,'years':[2023,2024,2025],'method':'strict signs of 2024-2023 and 2025-2024; equality is not increase','cross_counts':cross.to_dict('records'),'profit_sign_counts':f.profit_signs.value_counts().to_dict(),'db_unchanged':True,'db_sha256':before,'rows':rows}
(out/'q4_revenue_profit_trend.json').write_text(json.dumps(j,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');f.to_csv(out/'q4_companies.csv',index=False,encoding='utf-8-sig')
print(json.dumps({k:v for k,v in j.items() if k!='rows'},ensure_ascii=False,indent=2))
