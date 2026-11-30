"""Preserve v27 and export auxiliary NPS matching keys (corp_name_full, bizr_no)."""
import argparse,json
from pathlib import Path
from pipeline_r6_v27 import extract as previous_extract
from r6_filter_v21 import ROOT
import filter.nps_match_keys_v28 as nps


def extract(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve()
    if out.exists() or raw==out or raw in out.parents or out in raw.parents:raise ValueError('Choose a new v28 output outside raw')
    out.mkdir(parents=True);result=previous_extract(raw,out/'v27_replay')
    nps.write(out,nps.extract(raw,ROOT))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();extract(a.raw,a.out)
    from r6_readiness_v28 import evaluate
    r=evaluate(a.raw,a.out);print(json.dumps({k:v for k,v in r.items() if k!='tested_source_and_contract_fingerprints'},ensure_ascii=False,indent=2))
    if r['database_gate']!='PASS':raise SystemExit(2)

if __name__=='__main__':main()
