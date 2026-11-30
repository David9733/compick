"""Fresh legacy extraction plus separately admitted Kbank revenue source overlay."""
import argparse
import csv
import json
import importlib
from pathlib import Path
from pipeline_v18 import extract as legacy_extract
from r6_filter_v21 import ROOT,build,save,write


def apply_reviewed_source(raw,records,root=ROOT):
    module=importlib.import_module('filter.kbank_revenue_v23')
    if not getattr(module,'__file__',None) or Path(module.__file__).resolve()!=(Path(root)/'filter/kbank_revenue_v23.py').resolve():
        raise ValueError('v23_source_admission_runtime_module_origin_mismatch')
    return module.apply(raw,records,root)


def current_required_missing(records):
    from readiness_harness_v18 import required_fields
    from r6_filter_v21 import number
    fields=required_fields(2024)
    assert len(fields)==45
    return [{'corp_code':r['corp_code'],'section':section,'field':field,
             'status':r.get(section,{}).get(field,{}).get('status','missing_field'),
             'value':r.get(section,{}).get(field,{}).get('value'),
             'reason':r.get(section,{}).get(field,{}).get('reason','missing_field')}
            for r in records for section,field in fields
            if number(r.get(section,{}).get(field,{})) is None]


def write_current(out,records,admission):
    out=Path(out)
    write(out/'filter_candidates_v23.json',records)
    write(out/'source_admission_v23.json',admission)
    missing=current_required_missing(records)
    write(out/'current_required_missing_v23.json',missing)
    with (out/'current_required_missing_v23.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        writer=csv.DictWriter(fp,['corp_code','section','field','status','value','reason'])
        writer.writeheader();writer.writerows(missing)
    write(out/'current_required_summary_v23.json',{
        'version':23,'company_count':len(records),'required_fields_per_company':45,
        'current_required_unresolved':len(missing),
        'baseline_legacy_missing_records_retained_in':'legacy_replay/required_missing_v18.csv',
        'new_promotions':len(admission.get('promotions',[])),
        'database_created':False})
    return missing


def extract(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve()
    if out.exists() or raw==out or raw in out.parents or out in raw.parents:
        raise ValueError('Choose a new v23 output outside raw')
    out.mkdir(parents=True)
    records,_=legacy_extract(raw,out/'legacy_replay',2024,'OFS')
    admitted=apply_reviewed_source(raw,records,ROOT)
    write_current(out,admitted['records'],admitted['report'])
    result=build(admitted['records'],raw,ROOT);save(out,result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();extract(a.raw,a.out)
    from r6_readiness_v23 import evaluate
    report=evaluate(a.raw,a.out)
    print(json.dumps({k:v for k,v in report.items() if k!='tested_source_and_contract_fingerprints'},ensure_ascii=False,indent=2))
    if report['database_gate']!='PASS':raise SystemExit(2)

if __name__=='__main__':main()
