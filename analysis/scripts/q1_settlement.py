"""Q1: latest-year settlement caution groups; read-only, company-level permutation test."""
import argparse, hashlib, json
from pathlib import Path
import duckdb
import numpy as np
import pandas as pd

from analysis_common import default_root


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=default_root());args=ap.parse_args()
    db=args.root/'db/compick_general_p2_fy2025.duckdb'
    before=hashlib.sha256(db.read_bytes()).hexdigest()
    with duckdb.connect(str(db),read_only=True) as con:
        cards=con.execute('select corp_code,name,fiscal_year,industry_name from app_company_card').fetchdf()
        flags=con.execute("select corp_code,fiscal_year from flags where flag='settlement_caution'").fetchdf()
        metrics=con.execute("select corp_code,fiscal_year,metric_key,value,status,status_reason,source_url from app_metrics where metric_key in ('debt_ratio','equity_ratio','equity_ratio_ex_settlement','total_assets','total_liabilities','total_equity')").fetchdf()
    assert not cards.duplicated('corp_code').any()
    assert not metrics.duplicated(['corp_code','fiscal_year','metric_key']).any()
    flags['settlement_caution']=True
    df=cards.merge(flags,on=['corp_code','fiscal_year'],how='left')
    df['settlement_caution']=df.settlement_caution.eq(True)
    latest=metrics.merge(cards[['corp_code','fiscal_year']],on=['corp_code','fiscal_year'])
    df=df.merge(latest.pivot(index=['corp_code','fiscal_year'],columns='metric_key',values='value').reset_index(),on=['corp_code','fiscal_year'])
    # Observed, finite ratios with strictly positive equity only.
    obs=latest[latest.metric_key.eq('debt_ratio') & latest.status.eq('observed')][['corp_code']]
    valid=df.corp_code.isin(obs.corp_code)&np.isfinite(df.debt_ratio)&df.total_equity.gt(0)
    d=df[valid].copy();x=d.loc[d.settlement_caution,'debt_ratio'].to_numpy();y=d.loc[~d.settlement_caution,'debt_ratio'].to_numpy()
    ranks=pd.Series(np.r_[x,y]).rank().to_numpy();n=len(x);m=len(y)
    u=float(ranks[:n].sum()-n*(n+1)/2);center=n*m/2
    rng=np.random.default_rng(20261102);B=100000
    null=np.array([ranks[rng.permutation(n+m)[:n]].sum()-n*(n+1)/2 for _ in range(B)])
    p=(1+int((np.abs(null-center)>=abs(u-center)-1e-10).sum()))/(B+1)
    groups={}
    for flag,part in d.groupby('settlement_caution'):
        groups[str(bool(flag))]={'n':len(part),'debt_ratio_pct_quartiles':(part.debt_ratio.quantile([.25,.5,.75])*100).tolist(),'companies':part.name.tolist()}
    paired=df[np.isfinite(df.equity_ratio_ex_settlement)&np.isfinite(df.equity_ratio)].copy()
    paired['equity_ratio_change_pp']=100*(paired.equity_ratio_ex_settlement-paired.equity_ratio)
    excluded=df[~valid][['corp_code','name','total_equity','debt_ratio']].to_dict('records')
    reasons=latest[latest.metric_key.eq('debt_ratio') & ~latest.corp_code.isin(d.corp_code)][['corp_code','status','status_reason']].to_dict('records')
    for _,row in d.iterrows():assert np.isclose(row.debt_ratio,row.total_liabilities/row.total_equity)
    after=hashlib.sha256(db.read_bytes()).hexdigest();assert before==after
    result={'question':1,'year':sorted(df.fiscal_year.unique().tolist()),'total_companies':len(df),'flag_counts':{str(bool(k)):int(v) for k,v in df.settlement_caution.value_counts().items()},'groups':groups,'excluded':excluded,'excluded_status':reasons,'test':{'method':'two-sided company-label permutation of Mann-Whitney U; ties averaged','permutations':B,'seed':20261102,'U':u,'p':p,'probability_flagged_greater_including_half_ties':u/(n*m),'rank_biserial':2*u/(n*m)-1},'adjusted_equity_pairs':paired[['corp_code','name','settlement_caution','equity_ratio','equity_ratio_ex_settlement','equity_ratio_change_pp']].to_dict('records'),'db_sha256':before,'db_unchanged':before==after,'rows':df.to_dict('records')}
    out=Path(__file__).resolve().parents[1]/'outputs';out.mkdir(exist_ok=True)
    # JSON null, never nonstandard NaN.
    result=json.loads(pd.Series([result]).to_json(orient='values'))[0]
    (out/'q1_settlement.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    df.to_csv(out/'q1_companies.csv',index=False,encoding='utf-8-sig')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
