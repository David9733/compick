"""V23 source replay, reviewed revenue admission and independent completeness gates."""
import csv
import hashlib
import json
from pathlib import Path
import readiness_harness_v18 as legacy
import r6_readiness_v21 as previous
from r6_filter_v21 import ROOT,build,read,write,validate_contract
from runner_contract_v19 import execution_issues
from pipeline_r6_v23 import current_required_missing,apply_reviewed_source


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_fingerprints():
    result=previous.code_fingerprints()
    paths=[ROOT/'kbank_revenue_manifest_v23.json']
    for folder in ['supplemental_v23','verification/independent_reviews/r6_v23','verification/independent_reviews/v23']:
        paths.extend(p for p in (ROOT/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    for p in paths:
        if p.is_file():result[str(p.relative_to(ROOT))]=sha(p)
    return dict(sorted(result.items()))


def test_gate():
    try:
        receipt=read(ROOT/'r6_test_attestation_v23.json')
        if receipt.get('all_passed') is not True:return 'FAIL'
        if legacy.test_attestation_status()!='PASS':return 'STALE_LEGACY_OR_CORE_CODE'
        manifest=read(ROOT/'expected_test_nodes_v19.json');n=len(manifest['node_ids'])
        if receipt.get('test_population_manifest_sha256')!=sha(ROOT/'expected_test_nodes_v19.json'):return 'STALE_V23_TEST_POPULATION'
        if receipt.get('base_test_attestation_sha256')!=sha(ROOT/'test_attestation_v18.json'):return 'STALE_V23_BASE_ATTESTATION'
        if any(receipt.get(k)!=n for k in ['test_cases_passed','expected_test_count','selected_test_count']):return 'INCOMPLETE_V23_TEST_POPULATION'
        if execution_issues(manifest['node_ids'],receipt.get('runtime_execution_receipt'),receipt.get('junit_totals'),0):return 'INCOMPLETE_V23_EXECUTION_PROOF'
        return 'PASS' if receipt.get('tested_code_sha256')==code_fingerprints() else 'STALE_V23_CODE_CONTRACT_OR_SOURCE'
    except (OSError,ValueError,KeyError,TypeError):return 'NOT_RUN_OR_INVALID'


REVIEW_CODES={'pipeline_r6_v23.py','r6_readiness_v23.py','run_r6_checks_v23.py',
              'test_r6_readiness_v23.py','filter/kbank_revenue_v23.py',
              'test_kbank_revenue_v23.py','r6_filter_v21.py'}


def release_review_issues(root=ROOT):
    issues=[];root=Path(root).resolve()
    try:
        review=read(root/'verification/independent_reviews/r6_v23/release_review.json')
        if not isinstance(review,dict):return [{'code':'v23_independent_release_review_missing_or_invalid'}]
        if review.get('passed') is not True:issues.append({'code':'v23_independent_release_review_not_passed'})
        hashes=review.get('reviewed_code_sha256',{})
        if not isinstance(hashes,dict):return [{'code':'v23_independent_release_code_scope_incomplete'}]
        if not REVIEW_CODES.issubset(hashes):issues.append({'code':'v23_independent_release_code_scope_incomplete'})
        for name,digest in hashes.items():
            path=(root/name).resolve()
            if not path.is_relative_to(root) or sha(path)!=digest:issues.append({'code':'v23_independent_release_code_changed','file':name})
        if review.get('kbank_manifest_sha256')!=sha(root/'kbank_revenue_manifest_v23.json'):issues.append({'code':'v23_independent_release_manifest_changed'})
        if review.get('r6_contract_sha256')!=sha(root/'r6_contract_v21.json'):issues.append({'code':'v23_independent_release_R6_contract_changed'})
        if review.get('input_scope')!={'company_count':49,'fiscal_year':2024,'fs_div':'OFS'}:issues.append({'code':'v23_independent_release_input_scope_changed'})
        checks=review.get('checks',[])
        if not isinstance(checks,list) or not checks or any(not isinstance(x,dict) or x.get('passed') is not True for x in checks):issues.append({'code':'v23_independent_release_checks_unproven'})
        evidence=review['execution_evidence']
        if not isinstance(evidence,dict):raise ValueError('invalid execution evidence type')
        p=(root/evidence['path']).resolve()
        if not p.is_relative_to(root) or sha(p)!=evidence['sha256']:issues.append({'code':'v23_independent_release_execution_binding_changed'})
        else:
            run=read(p)
            if not isinstance(run,dict) or run.get('passed') is not True or run.get('failed')!=0 or type(run.get('actual_checks')) is not int or run['actual_checks']<1:
                issues.append({'code':'v23_independent_release_execution_not_passed'})
    except (OSError,ValueError,KeyError,TypeError):issues.append({'code':'v23_independent_release_review_missing_or_invalid'})
    return issues


def compare_current_outputs(out,records,admission):
    out=Path(out);issues=[];missing=current_required_missing(records)
    expected={'filter_candidates_v23.json':records,'source_admission_v23.json':admission,
              'current_required_missing_v23.json':missing,
              'current_required_summary_v23.json':{'version':23,'company_count':len(records),
                  'required_fields_per_company':45,'current_required_unresolved':len(missing),
                  'baseline_legacy_missing_records_retained_in':'legacy_replay/required_missing_v18.csv',
                  'new_promotions':len(admission.get('promotions',[])),'database_created':False}}
    for name,reference in expected.items():
        try:
            if read(out/name)!=reference:issues.append({'code':'v23_current_export_fresh_mismatch','file':name})
        except (OSError,ValueError,TypeError):issues.append({'code':'v23_current_export_missing_or_invalid','file':name})
    try:
        with (out/'current_required_missing_v23.csv').open(encoding='utf-8-sig',newline='') as fp:
            reader=csv.DictReader(fp);stored=list(reader)
            fields=['corp_code','section','field','status','value','reason']
            expected_rows=[{k:'' if v is None else str(v) for k,v in x.items()} for x in missing]
            if reader.fieldnames!=fields or stored!=expected_rows:issues.append({'code':'v23_current_missing_CSV_fresh_mismatch'})
    except (OSError,ValueError,UnicodeError,csv.Error):issues.append({'code':'v23_current_missing_CSV_missing_or_invalid'})
    return issues


def evaluate(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve();issues=[]
    baseline=legacy.evaluate(raw,out/'legacy_replay',2024,'OFS',replay=True)
    if baseline['integrity_gate']!='PASS':issues.append({'code':'v23_legacy_source_integrity_failed','details':baseline['integrity_violations']})
    summary={};current_missing=None;admission={}
    try:
        validate_contract(ROOT)
        records=read(out/'legacy_replay/filter_candidates_v18.json')
        current=apply_reviewed_source(raw,records,ROOT);admission=current['report']
        if admission.get('admission_gate')!='PASS':issues.append({'code':'v23_revenue_source_admission_failed','details':admission.get('integrity_issues',[])})
        reference=build(current['records'],raw,ROOT);summary=reference['summary']
        current_missing=current_required_missing(current['records'])
        issues.extend(compare_current_outputs(out,current['records'],admission))
        issues.extend(previous.compare_outputs(out,reference))
        issues.extend(summary['semantic_integrity_issues'])
    except (OSError,ValueError,KeyError,TypeError,OverflowError) as e:
        issues.append({'code':'v23_current_fresh_source_replay_failed','error_type':type(e).__name__,'reason':str(e)})
    issues.extend(release_review_issues())
    db_files=previous.output_database_files(out)
    if db_files:issues.append({'code':'v23_premature_database_created','files':db_files})
    test=test_gate();source='PASS' if not issues else 'BLOCK'
    current_R6='PASS' if summary and summary['unresolved_inputs']==0 else 'BLOCK'
    all_required='PASS' if current_missing is not None and len(current_missing)==0 else 'BLOCK'
    seven='PASS' if summary and summary['all_seven_raw_ratios_ready_companies']==49 else 'BLOCK'
    db='PASS' if test=='PASS' and source=='PASS' and current_R6=='PASS' and all_required=='PASS' and seven=='PASS' else 'BLOCK'
    report={'harness_version':23,'model':'R6-성장확장(4:1)','test_gate':test,
            'source_integrity_gate':source,'source_admission_gate':admission.get('admission_gate'),
            'new_source_promotions':len(admission.get('promotions',[])),
            'R6_current_input_completeness':current_R6,'R6_current_input_unresolved':summary.get('unresolved_inputs'),
            'R6_current_input_cells':summary.get('input_cells'),'fixed_company_count':summary.get('company_count'),
            'R6_seven_metric_numeric_completeness':seven,
            'numeric_seven_metric_complete_companies':summary.get('all_seven_raw_ratios_ready_companies'),
            'conditional_three_year_numeric_complete_companies':summary.get('conditional_three_year_ready_companies'),
            'metric_numeric_ready':summary.get('metric_numeric_ready'),
            'preserved_baseline_legacy_unresolved':baseline['required_unresolved_cells'],
            'current_all_required_unresolved':len(current_missing) if current_missing is not None else None,
            'current_all_required_completeness':all_required,
            'legacy_source_regressions':baseline['source_regressions'],'legacy_source_integrity_gate':baseline['integrity_gate'],
            'source_replay':'fresh legacy raw extraction + reviewed IPO raw reextraction + current canonical/CSV/R6 rederivation',
            'integrity_violations':issues,'historical_162_records_removed':False,
            'score_release_gate':'BLOCK_UNCONFIRMED_WEIGHTS_AND_REFERENCE_POLICY',
            'aggregate_score_produced':False,'database_gate':db,'database_created':False,
            'test_pass_is_not_data_complete':True,'tested_source_and_contract_fingerprints':code_fingerprints()}
    write(out/'r6_readiness_report_v23.json',report)
    write(out/'r6_database_gate_v23.json',{'allowed':db=='PASS','R6_unresolved':report['R6_current_input_unresolved'],
          'current_all_required_unresolved':report['current_all_required_unresolved'],
          'baseline_legacy_unresolved_preserved':baseline['required_unresolved_cells'],
          'test_gate':test,'source_gate':source,'database_created':False})
    return report


def require_database_readiness(raw,out):
    report=evaluate(raw,out)
    if report['database_gate']!='PASS':raise RuntimeError('R6_V23_DB_CREATION_BLOCKED: current required source gaps or gate failures remain')
    return report
