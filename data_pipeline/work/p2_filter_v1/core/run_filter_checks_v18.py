"""Run real-source regression/mutation checks; attest exact tested source hashes."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from run_filter_checks_v17 import TARGETS, DB_ONLY, GUARD
from readiness_harness_v18 import code_fingerprints
from runner_contract_v19 import controlled_environment,execution_issues,junit_totals,SUITE_PLUGIN
import hashlib

ROOT=Path(__file__).parent.resolve()
EXTRA=['test_source_admission_v20.py','test_prior_note_candidate_v20.py','test_cross_filing_cash_v20.py','test_employee_recovery_v18.py','test_primary_debt_zero_v18.py',
       'test_primary_debt_notes_v18.py','test_primary_debt_absence_v18.py','test_primary_cash_proof_v18.py','test_filing_revision_v18.py','test_revision_collection_v18.py','test_audit_asset_opening_v18.py','test_readiness_harness_v18.py','test_employee_header_grid_v19.py','test_employee_admission_v19.py','test_readiness_integration_v19.py','test_runner_contract_v19.py']

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    before=code_fingerprints()
    expected=json.loads((ROOT/'expected_test_nodes_v19.json').read_text())
    expected_sources={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in TARGETS+EXTRA}
    if expected.get('test_source_sha256')!=expected_sources:raise SystemExit('Pinned test source manifest is stale; no attestation written')
    with tempfile.TemporaryDirectory(prefix='dart-no-database-') as tmp:
        guard=Path(tmp);(guard/'sitecustomize.py').write_text(GUARD)
        (guard/'suite_contract_v19.py').write_text(SUITE_PLUGIN)
        env,removed_env=controlled_environment(guard,ROOT,out/'runtime_test_receipt_v19.json')
        command=[sys.executable,'-m','pytest','-q','-p','no:cacheprovider','-p','suite_contract_v19','-o','addopts=','--junitxml='+str(out/'junit.xml'),*TARGETS,*EXTRA]
        for name in DB_ONLY:command.extend(['--deselect',name])
        run=subprocess.run(command,cwd=ROOT,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (out/'pytest.log').write_text(run.stdout,encoding='utf-8')
    passed=re.findall(r'(\d+) passed',run.stdout);subtests=re.findall(r'(\d+) subtests passed',run.stdout)
    unchanged=before==code_fingerprints()
    try:
        runtime=json.loads((out/'runtime_test_receipt_v19.json').read_text())
        junit=junit_totals(out/'junit.xml')
        execution_errors=execution_issues(expected.get('node_ids'),runtime,junit,run.returncode)
    except (OSError,ValueError,TypeError,KeyError):
        execution_errors=['missing_or_invalid_test_execution_evidence'];runtime={};junit={}
    if not unchanged:execution_errors.append('code_changed_during_tests')
    receipt={'harness_version':20,'all_passed':not execution_errors,
             'test_cases_passed':int(passed[-1]) if passed else 0,
             'subtests_passed':int(subtests[-1]) if subtests else 0,
             'code_unchanged_during_tests':unchanged,'tested_code_sha256':before,
             'sqlite_connections_prohibited':True,'database_created':False,
             'unit_test_pass_is_not_data_complete':True,'database_admission':'Require a separate fresh source+completeness gate',
             'excluded_historical_database_classes':DB_ONLY,
             'expected_test_count':len(expected['node_ids']),
             'selected_test_count':len(runtime.get('selected_nodeids',[])),
             'removed_test_environment_variable_names':removed_env,
             'execution_issues':execution_errors,'junit_totals':junit,
             'test_population_manifest_sha256':hashlib.sha256((ROOT/'expected_test_nodes_v19.json').read_bytes()).hexdigest()}
    (out/'summary.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2))
    (ROOT/'test_attestation_v18.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2))
    print(run.stdout)
    print(json.dumps({k:v for k,v in receipt.items() if k!='tested_code_sha256'},ensure_ascii=False,indent=2))
    if not receipt['all_passed']:raise SystemExit(run.returncode or 2)

if __name__=='__main__':main()
