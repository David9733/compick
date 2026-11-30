"""A one-test exit0, skipped tests or missing evidence cannot attest a full suite."""
import copy
import pytest
from runner_contract_v19 import controlled_environment,execution_issues

def healthy():
 nodes=['a.py::test_a','b.py::test_b']
 return nodes,{'collected_nodeids':nodes[:],'selected_nodeids':nodes[:],'deselected_nodeids':[],
 'passed_nodeids':nodes[:],'skipped_reports':[],'failed_reports':[]},{'tests':2,'failures':0,'errors':0,'skipped':0}
def test_inherited_selection_and_plugins_are_removed(monkeypatch,tmp_path):
 monkeypatch.setenv('PYTEST_ADDOPTS','-k only_one');monkeypatch.setenv('PYTEST_PLUGINS','untrusted_plugin')
 env,removed=controlled_environment(tmp_path,tmp_path,tmp_path/'receipt')
 assert 'PYTEST_ADDOPTS' not in env and 'PYTEST_PLUGINS' not in env
 assert {'PYTEST_ADDOPTS','PYTEST_PLUGINS'}<=set(removed)
 assert env['PYTEST_DISABLE_PLUGIN_AUTOLOAD']=='1'
def test_complete_population_can_pass():
 nodes,r,j=healthy();assert execution_issues(nodes,r,j,0)==[]
def test_exit0_with_one_test_and_deselection_is_not_whole_suite_PASS():
 nodes,r,j=healthy();r['selected_nodeids']=nodes[:1];r['passed_nodeids']=nodes[:1];r['deselected_nodeids']=nodes[1:];j['tests']=1
 assert {'selected_test_population_mismatch','runtime_deselected_tests','not_every_pinned_test_executed_and_passed','JUnit_test_population_incomplete'}<=set(execution_issues(nodes,r,j,0))
@pytest.mark.parametrize('key,reason',[('skipped_reports','runtime_skipped_tests'),('failed_reports','runtime_failed_tests')])
def test_successful_exit_does_not_hide_nonpass_reports(key,reason):
 nodes,r,j=healthy();r[key]=[nodes[0]];assert reason in execution_issues(nodes,r,j,0)
def test_missing_runtime_proof_blocks():
 nodes,r,j=healthy();assert 'missing_or_invalid_runtime_test_receipt' in execution_issues(nodes,None,j,0)
def test_junit_failure_cannot_be_hidden_by_runtime_PASS():
 nodes,r,j=healthy();j['errors']=1;assert 'JUnit_failures_errors_or_skips' in execution_issues(nodes,r,j,0)
