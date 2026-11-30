"""Preserve v25 and admit separately reviewed v26 explicit no-borrowing source recoveries."""
import argparse,csv,importlib,json
from pathlib import Path
from pipeline_r6_v25 import extract as previous_extract
from pipeline_r6_v24 import current_required_missing
from r6_filter_v21 import ROOT,read,write,build,save


def apply_reviewed_source(raw,records,root=ROOT):
    module=importlib.import_module('filter.targeted_recovery_v26')
    if not getattr(module,'__file__',None) or Path(module.__file__).resolve()!=(Path(root)/'filter/targeted_recovery_v26.py').resolve():
        raise ValueError('v26_source_runtime_module_origin_mismatch')
    return module.apply(raw,records,root)


def current_values(records,admission,prior_required_count):
    missing=current_required_missing(records)
    return missing,{'filter_candidates_v26.json':records,'source_admission_v26.json':admission,
            'current_required_missing_v26.json':missing,
            'current_required_summary_v26.json':{'version':26,'company_count':len(records),
                 'required_fields_per_company':45,'current_required_unresolved':len(missing),
                 'previous_v25_required_unresolved':prior_required_count,
                 'preserved_original_ledger':'r6_sources/required_missing_v18.csv',
                 'new_source_promotions':len(admission.get('promotions',[])),'database_created':False}}


def write_current(out,records,admission,prior_required_count):
    out=Path(out);missing,values=current_values(records,admission,prior_required_count)
    for name,value in values.items():write(out/name,value)
    with (out/'current_required_missing_v26.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,['corp_code','section','field','status','value','reason']);w.writeheader();w.writerows(missing)
    return missing


def extract(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve()
    if out.exists() or raw==out or raw in out.parents or out in raw.parents:raise ValueError('Choose a new v26 output outside raw')
    out.mkdir(parents=True);previous_extract(raw,out/'v25_replay')
    previous=read(out/'v25_replay/filter_candidates_v25.json')
    admitted=apply_reviewed_source(raw,previous,ROOT)
    write_current(out,admitted['records'],admitted['report'],len(current_required_missing(previous)))
    result=build(admitted['records'],raw,ROOT);save(out,result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();extract(a.raw,a.out)
    from r6_readiness_v26 import evaluate
    r=evaluate(a.raw,a.out);print(json.dumps({k:v for k,v in r.items() if k!='tested_source_and_contract_fingerprints'},ensure_ascii=False,indent=2))
    if r['database_gate']!='PASS':raise SystemExit(2)

if __name__=='__main__':main()
