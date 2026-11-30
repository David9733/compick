"""Fresh v29 replay plus the team R6 c operating-interest policy overlay (general cohort)."""
import hashlib
from pathlib import Path
import r6_readiness_v29 as previous
import readiness_harness_v18 as legacy
import r6_readiness_v21 as exports
from r6_filter_v21 import ROOT,read,write
from runner_contract_v19 import execution_issues
import filter.cash_interest_policy_v30 as policy
from pipeline_r6_v30 import fresh_policy


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def code_fingerprints():
    result=previous.code_fingerprints()
    paths=[ROOT/policy.DECISION]
    paths.extend(p for p in (ROOT/'verification/independent_reviews/r6_v30').rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    for p in paths:result[str(p.relative_to(ROOT))]=sha(p)
    return dict(sorted(result.items()))


def test_gate():
    try:
        r=read(ROOT/'r6_test_attestation_v30.json');manifest=read(ROOT/'expected_test_nodes_v19.json')
        if not isinstance(r,dict) or not isinstance(manifest,dict):return 'NOT_RUN_OR_INVALID'
        nodes=manifest.get('node_ids')
        if not isinstance(nodes,list) or not nodes or any(not isinstance(x,str) for x in nodes) or len(nodes)!=len(set(nodes)):return 'NOT_RUN_OR_INVALID'
        n=len(nodes)
        if r.get('all_passed') is not True:return 'FAIL'
        if legacy.test_attestation_status()!='PASS':return 'STALE_CORE_TESTS'
        if r.get('test_population_manifest_sha256')!=sha(ROOT/'expected_test_nodes_v19.json'):return 'STALE_V30_TEST_POPULATION'
        if r.get('base_test_attestation_sha256')!=sha(ROOT/'test_attestation_v18.json'):return 'STALE_V30_BASE_ATTESTATION'
        if any(r.get(k)!=n for k in ['test_cases_passed','expected_test_count','selected_test_count']):return 'INCOMPLETE_V30_TEST_POPULATION'
        if execution_issues(manifest['node_ids'],r.get('runtime_execution_receipt'),r.get('junit_totals'),0):return 'INCOMPLETE_V30_EXECUTION_PROOF'
        return 'PASS' if r.get('tested_code_sha256')==code_fingerprints() else 'STALE_V30_CODE_OR_INPUT'
    except (OSError,ValueError,KeyError,TypeError):return 'NOT_RUN_OR_INVALID'


REVIEW_CODES={'pipeline_r6_v30.py','r6_readiness_v30.py','run_r6_checks_v30.py','test_r6_readiness_v30.py','filter/cash_interest_policy_v30.py','test_cash_interest_policy_v30.py'}


def release_review_issues(root=ROOT):
    root=Path(root).resolve();issues=[]
    try:
        r=read(root/'verification/independent_reviews/r6_v30/release_review.json')
        if not isinstance(r,dict):raise ValueError('review not object')
        if r.get('passed') is not True:issues.append({'code':'v30_independent_review_not_passed'})
        codes=r.get('reviewed_code_sha256',{})
        if not isinstance(codes,dict) or not REVIEW_CODES.issubset(codes):issues.append({'code':'v30_independent_review_code_scope_incomplete'})
        if isinstance(codes,dict):
            for n,d in codes.items():
                p=(root/n).resolve()
                if not p.is_relative_to(root) or sha(p)!=d:issues.append({'code':'v30_independent_review_code_changed','file':n})
        if r.get('decision_sha256')!=sha(root/policy.DECISION):issues.append({'code':'v30_independent_review_decision_changed'})
        if r.get('upstream_v27_manifest_sha256')!=sha(root/'targeted_recovery_manifest_v27.json'):issues.append({'code':'v30_independent_review_upstream_changed'})
        checks=r.get('checks')
        if not isinstance(checks,list) or not checks or any(not isinstance(x,dict) or x.get('passed') is not True for x in checks):issues.append({'code':'v30_independent_review_checks_unproven'})
        ev=r.get('execution_evidence')
        if not isinstance(ev,dict):raise ValueError('invalid evidence')
        p=(root/ev['path']).resolve()
        if not p.is_relative_to(root) or sha(p)!=ev['sha256']:issues.append({'code':'v30_independent_execution_binding_changed'})
        else:
            run=read(p)
            if not isinstance(run,dict) or run.get('passed') is not True or run.get('failed')!=0 or type(run.get('actual_checks')) is not int or run['actual_checks']<1:issues.append({'code':'v30_independent_execution_not_passed'})
    except (OSError,ValueError,KeyError,TypeError):issues.append({'code':'v30_independent_review_missing_or_invalid'})
    return issues


def compare_policy(out,detail,summary):
    out=Path(out);issues=[]
    for name,value in [('r6_cash_policy_detail_v30.json',detail),('r6_general_after_policy_v30.json',summary)]:
        try:
            if read(out/name)!=value:issues.append({'code':'v30_policy_export_fresh_mismatch','file':name})
        except (OSError,ValueError,TypeError):issues.append({'code':'v30_policy_export_missing_or_invalid','file':name})
    return issues


def evaluate(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve();issues=[]
    up=previous.evaluate(raw,out/'v29_replay')
    if up['source_integrity_gate']!='PASS':issues.append({'code':'v30_upstream_source_integrity_failed','details':up['integrity_violations']})
    detail=summary=None
    try:detail,summary=fresh_policy(raw,out);issues.extend(compare_policy(out,detail,summary))
    except (OSError,ValueError,KeyError,TypeError,ZeroDivisionError) as e:issues.append({'code':'v30_policy_overlay_failed','reason':str(e)})
    issues.extend(release_review_issues());db_files=exports.output_database_files(out)
    if db_files:issues.append({'code':'v30_premature_database_created','files':db_files})
    source='PASS' if not issues else 'BLOCK';test=test_gate()
    n=up.get('general_company_count')
    current='PASS' if up.get('general_required_unresolved')==0 else 'BLOCK'
    r6='PASS' if summary and summary['R6_input_unresolved_after_policy']==0 else 'BLOCK'
    seven='PASS' if summary and summary['all_seven_ready_companies_after_policy']==n else 'BLOCK'
    database='PASS' if test=='PASS' and source=='PASS' and current=='PASS' and r6=='PASS' and seven=='PASS' else 'BLOCK'
    report={'harness_version':30,'test_gate':test,'source_integrity_gate':source,'upstream_v29_test_gate':up.get('test_gate'),
         'upstream_v29_test_gate_note':'v29 attestation is superseded by the v30 full-suite attestation; informational',
         'all49_required_unresolved_preserved':up.get('all49_required_unresolved_preserved'),'all49_R6_input_unresolved_preserved':up.get('all49_R6_input_unresolved_preserved'),
         'general_company_count':n,'general_required_unresolved':up.get('general_required_unresolved'),'general_completeness':current,
         'general_R6_input_unresolved_before_policy':up.get('general_R6_input_unresolved'),
         'general_R6_input_resolved_by_policy':summary['R6_input_resolved_by_policy'] if summary else None,
         'general_R6_input_unresolved_after_policy':summary['R6_input_unresolved_after_policy'] if summary else None,'general_R6_input_completeness':r6,
         'general_seven_metric_ready_after_policy':summary['all_seven_ready_companies_after_policy'] if summary else None,'general_seven_metric_completeness':seven,
         'cash_policy_status':{co:e['status'] for co,e in summary['policy'].items()} if summary else None,
         'raw_operating_interest_cells_unchanged':True,'financial_cohort':up.get('financial_cohort'),'nps_match_keys_gate':up.get('nps_match_keys_gate'),
         'legacy_source_regressions':up.get('legacy_source_regressions'),'integrity_violations':issues,'aggregate_score_produced':False,
         'database_gate':database,'database_created':False,'test_pass_is_not_data_complete':True,'tested_source_and_contract_fingerprints':code_fingerprints()}
    write(out/'r6_readiness_report_v30.json',report)
    write(out/'r6_database_gate_v30.json',{'allowed':database=='PASS','general_required_unresolved':report['general_required_unresolved'],'general_R6_unresolved_after_policy':report['general_R6_input_unresolved_after_policy'],'financial_cohort_status':'PENDING_SEPARATE_MODEL','database_created':False})
    return report


def require_database_readiness(raw,out):
    r=evaluate(raw,out)
    if r['database_gate']!='PASS':raise RuntimeError('R6_V30_DB_CREATION_BLOCKED: current required source gaps or gate failures remain')
    return r
