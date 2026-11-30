"""Fresh v27 replay plus fresh auxiliary NPS matching-key export check (no new required cells)."""
import hashlib
from pathlib import Path
import r6_readiness_v27 as previous
import readiness_harness_v18 as legacy
import r6_readiness_v21 as exports
from r6_filter_v21 import ROOT,read,write
from runner_contract_v19 import execution_issues
import filter.nps_match_keys_v28 as nps


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def code_fingerprints():
    result=previous.code_fingerprints()
    paths=[p for p in (ROOT/'r6_sources/slack_20261026').rglob('*') if p.is_file()]
    paths.extend(p for p in (ROOT/'verification/independent_reviews/r6_v28').rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    for p in paths:result[str(p.relative_to(ROOT))]=sha(p)
    return dict(sorted(result.items()))


def test_gate():
    try:
        r=read(ROOT/'r6_test_attestation_v28.json');manifest=read(ROOT/'expected_test_nodes_v19.json')
        if not isinstance(r,dict) or not isinstance(manifest,dict):return 'NOT_RUN_OR_INVALID'
        nodes=manifest.get('node_ids')
        if not isinstance(nodes,list) or not nodes or any(not isinstance(x,str) for x in nodes) or len(nodes)!=len(set(nodes)):return 'NOT_RUN_OR_INVALID'
        n=len(nodes)
        if r.get('all_passed') is not True:return 'FAIL'
        if legacy.test_attestation_status()!='PASS':return 'STALE_CORE_TESTS'
        if r.get('test_population_manifest_sha256')!=sha(ROOT/'expected_test_nodes_v19.json'):return 'STALE_V28_TEST_POPULATION'
        if r.get('base_test_attestation_sha256')!=sha(ROOT/'test_attestation_v18.json'):return 'STALE_V28_BASE_ATTESTATION'
        if any(r.get(k)!=n for k in ['test_cases_passed','expected_test_count','selected_test_count']):return 'INCOMPLETE_V28_TEST_POPULATION'
        if execution_issues(manifest['node_ids'],r.get('runtime_execution_receipt'),r.get('junit_totals'),0):return 'INCOMPLETE_V28_EXECUTION_PROOF'
        return 'PASS' if r.get('tested_code_sha256')==code_fingerprints() else 'STALE_V28_CODE_OR_INPUT'
    except (OSError,ValueError,KeyError,TypeError):return 'NOT_RUN_OR_INVALID'


REVIEW_CODES={'pipeline_r6_v28.py','r6_readiness_v28.py','run_r6_checks_v28.py','test_r6_readiness_v28.py','filter/nps_match_keys_v28.py','test_nps_match_keys_v28.py'}


def release_review_issues(root=ROOT):
    root=Path(root).resolve();issues=[]
    try:
        r=read(root/'verification/independent_reviews/r6_v28/release_review.json')
        if not isinstance(r,dict):raise ValueError('review not object')
        if r.get('passed') is not True:issues.append({'code':'v28_independent_review_not_passed'})
        codes=r.get('reviewed_code_sha256',{})
        if not isinstance(codes,dict) or not REVIEW_CODES.issubset(codes):issues.append({'code':'v28_independent_review_code_scope_incomplete'})
        if isinstance(codes,dict):
            for n,d in codes.items():
                p=(root/n).resolve()
                if not p.is_relative_to(root) or sha(p)!=d:issues.append({'code':'v28_independent_review_code_changed','file':n})
        if r.get('spec_sha256')!=sha(root/nps.SPEC):issues.append({'code':'v28_independent_review_spec_changed'})
        if r.get('upstream_v27_manifest_sha256')!=sha(root/'targeted_recovery_manifest_v27.json'):issues.append({'code':'v28_independent_review_upstream_changed'})
        checks=r.get('checks')
        if not isinstance(checks,list) or not checks or any(not isinstance(x,dict) or x.get('passed') is not True for x in checks):issues.append({'code':'v28_independent_review_checks_unproven'})
        ev=r.get('execution_evidence')
        if not isinstance(ev,dict):raise ValueError('invalid evidence')
        p=(root/ev['path']).resolve()
        if not p.is_relative_to(root) or sha(p)!=ev['sha256']:issues.append({'code':'v28_independent_execution_binding_changed'})
        else:
            run=read(p)
            if not isinstance(run,dict) or run.get('passed') is not True or run.get('failed')!=0 or type(run.get('actual_checks')) is not int or run['actual_checks']<1:issues.append({'code':'v28_independent_execution_not_passed'})
    except (OSError,ValueError,KeyError,TypeError):issues.append({'code':'v28_independent_review_missing_or_invalid'})
    return issues


def evaluate(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve();issues=[]
    up=previous.evaluate(raw,out/'v27_replay')
    if up['source_integrity_gate']!='PASS':issues.append({'code':'v28_upstream_source_integrity_failed','details':up['integrity_violations']})
    if up.get('source_admission_gate')!='PASS':issues.append({'code':'v28_upstream_v27_admission_failed'})
    rows=None
    try:rows=nps.extract(raw,ROOT);issues.extend(nps.compare(out,rows))
    except (OSError,ValueError,KeyError,TypeError) as e:issues.append({'code':'v28_nps_keys_fresh_extract_failed','reason':str(e)})
    issues.extend(release_review_issues());db_files=exports.output_database_files(out)
    if db_files:issues.append({'code':'v28_premature_database_created','files':db_files})
    source='PASS' if not issues else 'BLOCK';test=test_gate()
    current='PASS' if up.get('current_all_required_unresolved')==0 else 'BLOCK'
    r6='PASS' if up.get('R6_current_input_unresolved')==0 else 'BLOCK'
    seven='PASS' if up.get('numeric_seven_metric_complete_companies')==49 else 'BLOCK'
    nps_gate='PASS' if rows is not None and nps.summary(rows)['missing_values']==0 and len(rows)==49 and not [i for i in issues if i['code'].startswith('v28_nps')] else 'BLOCK'
    database='PASS' if test=='PASS' and source=='PASS' and current=='PASS' and r6=='PASS' and seven=='PASS' else 'BLOCK'
    report={'harness_version':28,'test_gate':test,'source_integrity_gate':source,'upstream_v27_test_gate':up.get('test_gate'),
         'upstream_v27_test_gate_note':'v27 attestation is superseded by the v28 full-suite attestation; informational',
         'upstream_v27_source_admission_gate':up.get('source_admission_gate'),'upstream_v27_source_promotions':up.get('new_source_promotions'),
         'current_all_required_unresolved':up.get('current_all_required_unresolved'),'current_all_required_completeness':current,
         'R6_current_input_unresolved':up.get('R6_current_input_unresolved'),'R6_current_input_completeness':r6,
         'numeric_seven_metric_complete_companies':up.get('numeric_seven_metric_complete_companies'),'R6_seven_metric_numeric_completeness':seven,
         'preserved_original_missing_ledger':up.get('preserved_original_missing_ledger'),'legacy_source_regressions':up.get('legacy_source_regressions'),
         'nps_match_keys':nps.summary(rows) if rows is not None else None,'nps_match_keys_gate':nps_gate,
         'nps_keys_are_auxiliary_not_required_fields':True,'integrity_violations':issues,
         'aggregate_score_produced':False,'database_gate':database,'database_created':False,'test_pass_is_not_data_complete':True,
         'tested_source_and_contract_fingerprints':code_fingerprints()}
    write(out/'r6_readiness_report_v28.json',report)
    write(out/'r6_database_gate_v28.json',{'allowed':database=='PASS','current_all_required_unresolved':report['current_all_required_unresolved'],'R6_unresolved':report['R6_current_input_unresolved'],'database_created':False})
    return report


def require_database_readiness(raw,out):
    r=evaluate(raw,out)
    if r['database_gate']!='PASS':raise RuntimeError('R6_V28_DB_CREATION_BLOCKED: current required source gaps or gate failures remain')
    return r
