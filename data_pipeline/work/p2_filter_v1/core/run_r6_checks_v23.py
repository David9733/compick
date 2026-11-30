"""Execute pinned full suite and bind code, raw inputs and admitted source evidence."""
import argparse
import json
from pathlib import Path
import run_filter_checks_v18 as base
from run_r6_checks_v21 import EXTRA_R6
from r6_readiness_v23 import code_fingerprints,sha
ROOT=Path(__file__).resolve().parent
EXTRA_V23=['test_kbank_revenue_v23.py','test_r6_readiness_v23.py']


def main():
    parser=argparse.ArgumentParser(add_help=False);parser.add_argument('--out',type=Path,required=True)
    args,_=parser.parse_known_args();out=args.out.resolve();before=code_fingerprints()
    base.EXTRA=base.EXTRA+EXTRA_R6+EXTRA_V23;base.main()
    current=json.loads((ROOT/'test_attestation_v18.json').read_text())
    if code_fingerprints()!=before:raise RuntimeError('v23 code/contract/raw/review changed during complete tests')
    runtime=json.loads((out/'runtime_test_receipt_v19.json').read_text())
    result={k:current[k] for k in ['all_passed','test_cases_passed','subtests_passed','expected_test_count','selected_test_count','execution_issues','junit_totals']}
    result.update(version=23,runtime_execution_receipt=runtime,
                  test_population_manifest_sha256=sha(ROOT/'expected_test_nodes_v19.json'),
                  base_test_attestation_sha256=sha(ROOT/'test_attestation_v18.json'),
                  tested_code_sha256=before,database_created=False,
                  does_not_approve_data_completeness_or_score_weights=True)
    (ROOT/'r6_test_attestation_v23.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k not in {'tested_code_sha256','runtime_execution_receipt'}},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
