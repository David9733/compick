"""Preserve v29; apply the team R6 c operating-interest policy overlay to the general cohort."""
import argparse,json
from pathlib import Path
from pipeline_r6_v29 import extract as previous_extract
from r6_filter_v21 import ROOT,read,write
import filter.cash_interest_policy_v30 as policy


def fresh_policy(raw,out):
    base=Path(out)/'v29_replay';core=base/'v28_replay/v27_replay'
    general=read(base/'cohort_general_v29.json');records=read(core/'filter_candidates_v27.json');companies=read(core/'r6_company_metrics_v21.json')
    detail=policy.evaluate_policy(raw,ROOT,general['company_codes'],companies,records)
    return {'version':policy.VERSION,'detail':detail},policy.general_summary(general,detail,companies)


def write_policy(out,detail,summary):
    write(Path(out)/'r6_cash_policy_detail_v30.json',detail);write(Path(out)/'r6_general_after_policy_v30.json',summary)


def extract(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve()
    if out.exists() or raw==out or raw in out.parents or out in raw.parents:raise ValueError('Choose a new v30 output outside raw')
    out.mkdir(parents=True);result=previous_extract(raw,out/'v29_replay')
    write_policy(out,*fresh_policy(raw,out))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();extract(a.raw,a.out)
    from r6_readiness_v30 import evaluate
    r=evaluate(a.raw,a.out);print(json.dumps({k:v for k,v in r.items() if k!='tested_source_and_contract_fingerprints'},ensure_ascii=False,indent=2))
    if r['database_gate']!='PASS':raise SystemExit(2)

if __name__=='__main__':main()
