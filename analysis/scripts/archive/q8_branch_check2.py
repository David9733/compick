"""[폐기한 과정] 질문 8 점포 변수 재검토."""
import sys
from pathlib import Path
import numpy as np,pandas as pd,duckdb
HERE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(HERE/'scripts'))
from analysis_common import default_root
import q8_bank_business_model as q
pd.set_option('display.width',200,'display.max_columns',30,'display.max_rows',100)
c=duckdb.connect(str(default_root()/'db/compick_finance_fsb_3y.duckdb'),read_only=True)
b=pd.read_csv(HERE/'outputs/archive/q8_banks.csv',dtype={'corp_code':str})
w=c.execute("select corp_code,fiscal_year,metric_key,value from metrics where metric_key in ('sb_branches','sb_customers')").fetchdf().pivot_table(index=['corp_code','fiscal_year'],columns='metric_key',values='value').reset_index().groupby('corp_code')[['sb_branches','sb_customers']].mean().reset_index()
b=b.merge(w,on='corp_code')
b['cust_per_branch']=np.log(b.sb_customers/b.sb_branches);b['staff_per_branch']=b.sb_staff_total/b.sb_branches
keys=list(q.FEATURES)+['cust_per_branch','staff_per_branch']
Z,_,_=q.robust(b[keys]);X=Z.to_numpy();rng=np.random.default_rng(q.SEED)
lab,C=q.kmeans(X,2,rng,q.RULE['starts']);b['g']=lab
big=int(b.groupby('g').sb_total_assets.median().idxmax());b['is_big_group']=b.g==big
print('묶음 크기',b.is_big_group.value_counts().to_dict())
print(b.groupby('is_big_group')[keys[:7]+['staff_per_branch','sb_total_assets','sb_branches','sb_customers']].median().round(2).T.to_string())
print('center z',dict(zip(keys,(C[big]-C[1-big]).round(2).tolist())))
# 규모로 설명되는가
n=int(b.is_big_group.sum());by_size=b.sb_total_assets.rank(ascending=False)<=n
print('같은 수로 자른 총자산 상위와 일치',int((by_size==b.is_big_group).sum()),'/79 ARI',round(q.ari(by_size.astype(int),b.is_big_group.astype(int)),3))
print('고수익률 13곳 중 큰 묶음',int(b[b.cluster==4].is_big_group.sum()))
print('큰 묶음 은행',b[b.is_big_group].sort_values('sb_total_assets',ascending=False).name.tolist())
print('규모와 어긋남: 총자산 상위인데 작은 묶음',b[by_size&~b.is_big_group].name.tolist(),'/ 하위인데 큰 묶음',b[~by_size&b.is_big_group].name.tolist())
# 점포당 변수만 추가, 각각 하나씩, 규모 제거
for name,ks in {'점포당거래자만':list(q.FEATURES)+['cust_per_branch'],'점포당임직원만':list(q.FEATURES)+['staff_per_branch']}.items():
    Zz=q.robust(b[ks])[0].to_numpy();l,_=q.kmeans(Zz,2,rng,50);s=q.silhouette(Zz,l)[0];nn=q.null_silhouette(Zz,2,rng);j=q.bootstrap_jaccard(Zz,l,2,rng)
    print(name,'k2 sil',round(s,3),'null',round(nn,3),'minJ',round(j.min(),3),'sizes',np.bincount(l).tolist())
# 규모 영향 제거 후(변수별 로그자산 순위회귀 잔차): 규모 말고 남는 구조가 있나
L=b.log_assets.to_numpy();A=np.column_stack([np.ones(79),L]);R=X-A@np.linalg.lstsq(A,X,rcond=None)[0]
for k in (2,3,4):
    l,_=q.kmeans(R,k,rng,50);s=q.silhouette(R,l)[0];nn=q.null_silhouette(R,k,rng);j=q.bootstrap_jaccard(R,l,k,rng);sz=np.bincount(l,minlength=k)
    print('규모제거 k',k,'sil',round(s,3),'null',round(nn,3),'minJ',round(j.min(),3),'sizes',sz.tolist(),'통과' if sz.min()>=5 and s>nn and j.min()>=.6 else '탈락',flush=True)
print('점포당 거래자 vs 로그자산 ρ',round(q.spearman(b.cust_per_branch,b.log_assets)[0],2),' 대출수익률 ρ',round(q.spearman(b.cust_per_branch,b.loan_yield)[0],2))
# 3년 2023→2025 점포 줄었는데 거래자 늘어난 은행 수
y=c.execute("select corp_code,fiscal_year,metric_key,value from metrics where metric_key in ('sb_branches','sb_customers') and fiscal_year in (2023,2025)").fetchdf().pivot_table(index='corp_code',columns=['metric_key','fiscal_year'],values='value')
print('점포 감소+거래자 증가 은행 수',int(((y['sb_branches'][2025]<y['sb_branches'][2023])&(y['sb_customers'][2025]>y['sb_customers'][2023])).sum()))
