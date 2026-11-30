"""Fail closed if test selection, skips, collection or execution differs from the pinned suite."""
import json,os
from pathlib import Path
import xml.etree.ElementTree as ET

def controlled_environment(guard,root,receipt):
    removed=sorted(k for k in os.environ if k.startswith('PYTEST_'))
    env={k:v for k,v in os.environ.items() if not k.startswith('PYTEST_')}
    env.update(PYTHONDONTWRITEBYTECODE='1',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',
        PYTHONPATH=os.pathsep.join([str(guard),str(root),str(root/'filter')]),
        DART_TEST_SUITE_RECEIPT=str(receipt))
    return env,removed

def junit_totals(path):
    root=ET.parse(path).getroot()
    return {k:sum(int(x.get(k,0)) for x in root.iter('testsuite')) for k in ('tests','failures','errors','skipped')}

def execution_issues(expected,runtime,junit,returncode):
    issues=[]
    if returncode!=0:issues.append('pytest_exit_nonzero')
    if not isinstance(expected,list) or not expected or any(not isinstance(n,str) for n in expected) or len(expected)!=len(set(expected)):
        return ['invalid_pinned_test_population']
    if not isinstance(runtime,dict):return ['missing_or_invalid_runtime_test_receipt']
    if runtime.get('collected_nodeids')!=expected:issues.append('collected_test_population_mismatch')
    if runtime.get('selected_nodeids')!=expected:issues.append('selected_test_population_mismatch')
    if runtime.get('deselected_nodeids')!=[]:issues.append('runtime_deselected_tests')
    if runtime.get('skipped_reports')!=[]:issues.append('runtime_skipped_tests')
    if runtime.get('failed_reports')!=[]:issues.append('runtime_failed_tests')
    if runtime.get('passed_nodeids')!=expected:issues.append('not_every_pinned_test_executed_and_passed')
    if not isinstance(junit,dict) or junit.get('tests',0)<len(expected):issues.append('JUnit_test_population_incomplete')
    if not isinstance(junit,dict):junit={}
    if any(junit.get(k,1)!=0 for k in ('failures','errors','skipped')):issues.append('JUnit_failures_errors_or_skips')
    return issues

SUITE_PLUGIN = r'''import json,os
from pathlib import Path
import pytest
collected=[]
deselected=[]
passed=set()
skipped=[]
failed=[]
@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(session,config,items):
    collected.extend(i.nodeid for i in items)
def pytest_deselected(items):
    deselected.extend(i.nodeid for i in items)
def pytest_runtest_logreport(report):
    if report.outcome=='skipped':skipped.append(report.nodeid)
    if report.outcome=='failed':failed.append(report.nodeid)
    if report.when=='call' and report.outcome=='passed':passed.add(report.nodeid)
def pytest_sessionfinish(session,exitstatus):
    payload={'collected_nodeids':sorted(collected),'selected_nodeids':sorted(i.nodeid for i in session.items),
      'deselected_nodeids':sorted(deselected),'passed_nodeids':sorted(passed),
      'skipped_reports':sorted(skipped),'failed_reports':sorted(failed),'exitstatus':int(exitstatus)}
    Path(os.environ['DART_TEST_SUITE_RECEIPT']).write_text(json.dumps(payload,ensure_ascii=False,indent=2))
'''
