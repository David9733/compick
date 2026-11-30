"""Execute every pinned old and new test; bind current v30 code and source reviews."""
import argparse,json
from pathlib import Path
import run_filter_checks_v18 as base
from run_r6_checks_v21 import EXTRA_R6
from run_r6_checks_v23 import EXTRA_V23
from run_r6_checks_v24 import EXTRA_V24
from run_r6_checks_v25 import EXTRA_V25
from run_r6_checks_v26 import EXTRA_V26
from run_r6_checks_v27 import EXTRA_V27
from run_r6_checks_v28 import EXTRA_V28
from run_r6_checks_v29 import EXTRA_V29
from r6_readiness_v30 import code_fingerprints,sha
ROOT=Path(__file__).resolve().parent
EXTRA_V30=['test_cash_interest_policy_v30.py','test_r6_readiness_v30.py']

def main():
    parser=argparse.ArgumentParser(add_help=False);parser.add_argument('--out',type=Path,required=True)
    args,_=parser.parse_known_args();out=args.out.resolve();before=code_fingerprints()
    base.EXTRA=base.EXTRA+EXTRA_R6+EXTRA_V23+EXTRA_V24+EXTRA_V25+EXTRA_V26+EXTRA_V27+EXTRA_V28+EXTRA_V29+EXTRA_V30;base.main()
    c=json.loads((ROOT/'test_attestation_v18.json').read_text())
    if code_fingerprints()!=before:raise RuntimeError('v30 code/source/contract changed during full tests')
    r={k:c[k] for k in ['all_passed','test_cases_passed','subtests_passed','expected_test_count','selected_test_count','execution_issues','junit_totals']}
    r.update(version=30,runtime_execution_receipt=json.loads((out/'runtime_test_receipt_v19.json').read_text()),
         test_population_manifest_sha256=sha(ROOT/'expected_test_nodes_v19.json'),base_test_attestation_sha256=sha(ROOT/'test_attestation_v18.json'),
         tested_code_sha256=before,database_created=False,test_pass_is_not_data_complete=True)
    (ROOT/'r6_test_attestation_v30.json').write_text(json.dumps(r,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in r.items() if k not in {'tested_code_sha256','runtime_execution_receipt'}},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
