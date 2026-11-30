"""Run only filter tests, with SQLite connections prohibited in all children."""
import argparse
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
from runner_contract_v19 import controlled_environment

ROOT = Path(__file__).resolve().parent
TARGETS = [
    'filter/test_account_filter.py',
    'filter/test_filter_regressions.py',
    'filter/test_audit_regressions.py',
    'filter/test_debt_external_review.py',
    'filter/test_nonfin.py',
    'filter/test_nonfin_external_review.py',
    'filter/test_semantics_v15.py',
    'filter/test_external_metadata.py',
    'filter/test_database_block_contract_v19.py',
    'test_collection_v15.py',
    'test_employee_provenance_v15.py',
    'test_employee_semantics_v17.py',
    'test_filter_source_v17.py',
    'test_filter_stage_v17.py',
]
# These historical classes explicitly exercise DB persistence. This run verifies
# extraction and source semantics; their omission is declared, not counted as PASS.
DB_ONLY = []  # v19: historical extraction assertions now use CSV; all collected tests run.

GUARD = '''import sys
def forbid_database(event, args):
    if event == "sqlite3.connect":
        raise RuntimeError("Database connections are forbidden in filter-only verification")
sys.addaudithook(forbid_database)
'''

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='filter-v17-guard-') as tmp:
        guard = Path(tmp)
        (guard/'sitecustomize.py').write_text(GUARD)
        env,_=controlled_environment(guard,ROOT,out/'legacy_runtime_unused.json')
        command = [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '-o', 'addopts=',
                   '--junitxml='+str(out/'junit.xml'), *TARGETS]
        for item in DB_ONLY:
            command.extend(['--deselect', item])
        run = subprocess.run(command, cwd=ROOT, env=env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (out/'pytest.log').write_text(run.stdout, encoding='utf-8')
    import xml.etree.ElementTree as ET
    suites = ET.parse(out/'junit.xml').getroot()
    totals = {key: sum(int(s.get(key, 0)) for s in suites.iter('testsuite'))
              for key in ('tests', 'failures', 'errors', 'skipped')}
    main_counts = re.findall(r'(\d+) passed', run.stdout)
    sub_counts = re.findall(r'(\d+) subtests passed', run.stdout)
    summary = {'stage': 'filter_only_no_database', 'returncode': run.returncode,
               'junit_cases_including_subtests': totals,
               'test_cases_passed': int(main_counts[-1]) if main_counts else 0,
               'subtests_passed': int(sub_counts[-1]) if sub_counts else 0,
               'all_passed': run.returncode == 0, 'sqlite_connections_prohibited': True,
               'live_api_calls': 0, 'excluded_historical_database_classes': DB_ONLY,
               'targets': TARGETS, 'python_version': sys.version.split()[0]}
    (out/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(run.stdout)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    raise SystemExit(run.returncode)

if __name__ == '__main__':
    main()
