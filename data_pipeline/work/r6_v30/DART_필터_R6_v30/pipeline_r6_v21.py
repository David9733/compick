"""Extract originals, retain legacy162, export the user-authorized R6 source view."""
import argparse,json
from pathlib import Path
from pipeline_v18 import extract as legacy_extract
from r6_filter_v21 import ROOT,build,save

def extract(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve()
    if out.exists() or raw==out or raw in out.parents or out in raw.parents:raise ValueError('Choose a new R6 output outside raw')
    out.mkdir(parents=True)
    records,summary=legacy_extract(raw,out/'legacy_replay',2024,'OFS')
    result=build(records,raw,ROOT);save(out,result)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    extract(a.raw,a.out)
    from r6_readiness_v21 import evaluate
    r=evaluate(a.raw,a.out)
    print(json.dumps(r,ensure_ascii=False,indent=2))
    if r['database_gate']!='PASS':raise SystemExit(2)

if __name__=='__main__':main()
