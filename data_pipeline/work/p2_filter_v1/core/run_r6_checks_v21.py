"""Run old693 plus new R6 tests, bind unchanged source/contract before attestation."""
import argparse,hashlib,json,sys
from pathlib import Path
import run_filter_checks_v18 as base
from r6_readiness_v21 import code_fingerprints
ROOT=Path(__file__).resolve().parent
EXTRA_R6=['test_r6_filter_v21.py','test_r6_scope_guard_v21.py','test_r6_readiness_v21.py']

def main():
    parser=argparse.ArgumentParser(add_help=False);parser.add_argument('--out',type=Path,required=True)
    args,_=parser.parse_known_args();out=args.out.resolve()
    before=code_fingerprints()
    base.EXTRA=base.EXTRA+EXTRA_R6
    base.main()
    current=json.loads((ROOT/'test_attestation_v18.json').read_text())
    if code_fingerprints()!=before:raise RuntimeError('R6 code/contract/input changed during complete tests')
    runtime=json.loads((out/'runtime_test_receipt_v19.json').read_text())
    result={'version':21,'all_passed':current['all_passed'],'test_cases_passed':current['test_cases_passed'],'subtests_passed':current['subtests_passed'],'expected_test_count':current['expected_test_count'],'selected_test_count':current['selected_test_count'],'execution_issues':current['execution_issues'],'runtime_execution_receipt':runtime,'junit_totals':current['junit_totals'],'test_population_manifest_sha256':hashlib.sha256((ROOT/'expected_test_nodes_v19.json').read_bytes()).hexdigest(),'base_test_attestation_sha256':hashlib.sha256((ROOT/'test_attestation_v18.json').read_bytes()).hexdigest(),'tested_code_sha256':before,'database_created':False,'does_not_approve_completeness_or_score_weights':True}
    (ROOT/'r6_test_attestation_v21.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='tested_code_sha256'},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
