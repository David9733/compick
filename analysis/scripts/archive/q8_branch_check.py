"""[폐기한 과정] 질문 8 점포 변수 재검토."""
import sys
from pathlib import Path
import numpy as np,pandas as pd,duckdb
HERE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(HERE/'scripts'))
from analysis_common import default_root
import q8_bank_business_model as q
pd.set_option('display.width',200,'display.max_columns',30,'display.max_rows',100)
R=str(default_root()/'db')+'/'
c=duckdb.connect(R+'compick_finance_fsb_3y.duckdb',read_only=True)
print('지표 목록에 비대면 관련 항목:',[r for r in c.execute("select metric_key,label from metric_defs").fetchall() if any(w in r[1] for w in ('비대면','모바일','인터넷','온라인','앱','채널'))])
f=duckdb.connect(R+'compick_fsb_fisis_v1.duckdb',read_only=True)
print('FISIS 계정 중 비대면/전자금융 관련:',f.execute("select list_no,account_nm from fisis_accounts where regexp_matches(account_nm,'비대면|모바일|인터넷|온라인|전자금융|채널')").fetchall())
b=pd.read_csv(HERE/'outputs/archive/q8_banks.csv',dtype={'corp_code':str})
w=c.execute("select corp_code,fiscal_year,metric_key,value from metrics where metric_key in ('sb_branches','sb_customers','sb_staff_total','sb_total_assets')").fetchdf().pivot_table(index=['corp_code','fiscal_year'],columns='metric_key',values='value').reset_index().groupby('corp_code')[['sb_branches','sb_customers']].mean().reset_index()
b=b.merge(w,on='corp_code')
b['cust_per_branch']=b.sb_customers/b.sb_branches
b['assets_per_branch']=b.sb_total_assets/b.sb_branches
b['staff_per_branch']=b.sb_staff_total/b.sb_branches
print('점포수(3년평균) 분포',b.sb_branches.describe().round(1).to_dict())
print('2025 점포수 빈도',c.execute("select value,count(*) from metrics where metric_key='sb_branches' and fiscal_year=2025 group by 1 order by 1").fetchall())
print('로그자산과 ρ:',{m:round(q.spearman(np.log(b[m]),b.log_assets)[0],2) for m in ('sb_branches','sb_customers','cust_per_branch','assets_per_branch')})
print('점포당 거래자 상위');print(b.sort_values('cust_per_branch',ascending=False)[['name','sb_branches','sb_customers','cust_per_branch','sb_total_assets','loan_yield']].head(8).round(0).to_string(index=False))
one=b[b.sb_branches<=1.01];print('점포 1개 은행',len(one),'총자산 범위(억)',round(one.sb_total_assets.min()),round(one.sb_total_assets.max()),'거래자 범위',round(one.sb_customers.min()),round(one.sb_customers.max()))
print(one.sort_values('sb_customers')[['name','sb_customers','sb_total_assets']].iloc[[0,1,len(one)//2,-2,-1]].round(0).to_string(index=False))
# 넣어서 같은 기준으로 다시 돌리기
keys=list(q.FEATURES)+['cust_per_branch','staff_per_branch']
b2=b.copy();b2['cust_per_branch']=np.log(b2.cust_per_branch)
Z,_,_=q.robust(b2[keys]);X=Z.to_numpy();rng=np.random.default_rng(q.SEED)
for k in q.K_RANGE:
    lab,C=q.kmeans(X,k,rng,q.RULE['starts']);s=q.silhouette(X,lab)[0];n=q.null_silhouette(X,k,rng);j=q.bootstrap_jaccard(X,lab,k,rng);sz=np.bincount(lab,minlength=k)
    print(k,'sil',round(s,3),'null95',round(n,3),'sizes',sz.tolist(),'minJ',round(j.min(),3),'통과' if sz.min()>=5 and s>n and j.min()>=.6 else '탈락',flush=True)
