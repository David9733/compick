"""Preserve v28; split the general (non-financial) R6 cohort and hold financial companies apart."""
import argparse,csv,json
from pathlib import Path
from pipeline_r6_v28 import extract as previous_extract
from r6_filter_v21 import ROOT,read,write
import filter.cohort_split_v29 as cohort
COLUMNS=['corp_code','section','field','status','value','reason']


def fresh_split(raw,out):
    base=Path(out)/'v28_replay/v27_replay'
    records=read(base/'filter_candidates_v27.json');missing=read(base/'current_required_missing_v27.json')
    r6={'unresolved':read(base/'r6_unresolved_v21.json'),'companies':read(base/'r6_company_metrics_v21.json')}
    return cohort.split(raw,ROOT,records,missing,r6)


def write_split(out,general,financial):
    out=Path(out);write(out/'cohort_general_v29.json',general);write(out/'cohort_financial_pending_v29.json',financial)
    with (out/'general_required_missing_v29.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,COLUMNS);w.writeheader();w.writerows(general['required_missing'])


def extract(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve()
    if out.exists() or raw==out or raw in out.parents or out in raw.parents:raise ValueError('Choose a new v29 output outside raw')
    out.mkdir(parents=True);result=previous_extract(raw,out/'v28_replay')
    write_split(out,*fresh_split(raw,out))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();extract(a.raw,a.out)
    from r6_readiness_v29 import evaluate
    r=evaluate(a.raw,a.out);print(json.dumps({k:v for k,v in r.items() if k!='tested_source_and_contract_fingerprints'},ensure_ascii=False,indent=2))
    if r['database_gate']!='PASS':raise SystemExit(2)

if __name__=='__main__':main()
