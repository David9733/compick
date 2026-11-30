"""Keep v23 replay intact, then admit source-proven employee partition counts."""
import argparse,csv,importlib,json
from pathlib import Path
from pipeline_r6_v23 import extract as previous_extract,current_required_missing
from r6_filter_v21 import ROOT,read,write,build,save


def apply_reviewed_partition(raw,records,root=ROOT):
    module=importlib.import_module('filter.employee_partition_v24')
    if not getattr(module,'__file__',None) or Path(module.__file__).resolve()!=(Path(root)/'filter/employee_partition_v24.py').resolve():
        raise ValueError('v24_employee_runtime_module_origin_mismatch')
    return module.apply(raw,records,root)


def write_current(out,records,admission,prior_required_count):
    out=Path(out);missing=current_required_missing(records)
    values={'filter_candidates_v24.json':records,'employee_admission_v24.json':admission,
            'current_required_missing_v24.json':missing,
            'current_required_summary_v24.json':{'version':24,'company_count':len(records),
                 'required_fields_per_company':45,'current_required_unresolved':len(missing),
                 'previous_v23_required_unresolved':prior_required_count,
                 'preserved_original_ledger':'r6_sources/required_missing_v18.csv',
                 'new_employee_promotions':len(admission.get('promotions',[])),'database_created':False}}
    for name,value in values.items():write(out/name,value)
    with (out/'current_required_missing_v24.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.DictWriter(fp,['corp_code','section','field','status','value','reason']);w.writeheader();w.writerows(missing)
    return missing


def extract(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve()
    if out.exists() or raw==out or raw in out.parents or out in raw.parents:raise ValueError('Choose a new v24 output outside raw')
    out.mkdir(parents=True);previous_extract(raw,out/'v23_replay')
    previous=read(out/'v23_replay/filter_candidates_v23.json')
    admitted=apply_reviewed_partition(raw,previous,ROOT)
    write_current(out,admitted['records'],admitted['report'],len(current_required_missing(previous)))
    result=build(admitted['records'],raw,ROOT);save(out,result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();extract(a.raw,a.out)
    from r6_readiness_v24 import evaluate
    r=evaluate(a.raw,a.out);print(json.dumps({k:v for k,v in r.items() if k!='tested_source_and_contract_fingerprints'},ensure_ascii=False,indent=2))
    if r['database_gate']!='PASS':raise SystemExit(2)

if __name__=='__main__':main()
