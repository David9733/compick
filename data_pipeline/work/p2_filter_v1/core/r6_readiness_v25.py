"""Fresh v24 replay plus independently reviewed direct source recoveries."""
import csv,json,hashlib
from pathlib import Path
import r6_readiness_v24 as previous
import r6_readiness_v21 as exports
import readiness_harness_v18 as legacy
from r6_filter_v21 import ROOT,read,write,build
from runner_contract_v19 import execution_issues
from pipeline_r6_v25 import apply_reviewed_source,current_required_missing


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def code_fingerprints():
    result=previous.code_fingerprints();paths=[ROOT/'targeted_recovery_manifest_v25.json']
    paths.extend(p for p in (ROOT/'supplemental_v25').rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    for folder in ['verification/independent_reviews/v25','verification/independent_reviews/r6_v25']:
        paths.extend(p for p in (ROOT/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    for p in paths:
        if p.is_file():result[str(p.relative_to(ROOT))]=sha(p)
    return dict(sorted(result.items()))


def test_gate():
    try:
        r=read(ROOT/'r6_test_attestation_v25.json');manifest=read(ROOT/'expected_test_nodes_v19.json')
        if not isinstance(r,dict) or not isinstance(manifest,dict):return 'NOT_RUN_OR_INVALID'
        nodes=manifest.get('node_ids')
        if not isinstance(nodes,list) or not nodes or any(not isinstance(x,str) for x in nodes) or len(nodes)!=len(set(nodes)):return 'NOT_RUN_OR_INVALID'
        n=len(nodes)
        if r.get('all_passed') is not True:return 'FAIL'
        if legacy.test_attestation_status()!='PASS':return 'STALE_CORE_TESTS'
        if r.get('test_population_manifest_sha256')!=sha(ROOT/'expected_test_nodes_v19.json'):return 'STALE_V25_TEST_POPULATION'
        if r.get('base_test_attestation_sha256')!=sha(ROOT/'test_attestation_v18.json'):return 'STALE_V25_BASE_ATTESTATION'
        if any(r.get(k)!=n for k in ['test_cases_passed','expected_test_count','selected_test_count']):return 'INCOMPLETE_V25_TEST_POPULATION'
        if execution_issues(manifest['node_ids'],r.get('runtime_execution_receipt'),r.get('junit_totals'),0):return 'INCOMPLETE_V25_EXECUTION_PROOF'
        return 'PASS' if r.get('tested_code_sha256')==code_fingerprints() else 'STALE_V25_CODE_OR_INPUT'
    except (OSError,ValueError,KeyError,TypeError):return 'NOT_RUN_OR_INVALID'


REVIEW_CODES={'pipeline_r6_v25.py','r6_readiness_v25.py','run_r6_checks_v25.py','test_r6_readiness_v25.py',
              'filter/targeted_recovery_v25.py','test_targeted_recovery_v25.py','filter/primary_debt_absence_v18.py'}


def release_review_issues(root=ROOT):
    root=Path(root).resolve();issues=[]
    try:
        r=read(root/'verification/independent_reviews/r6_v25/release_review.json')
        if not isinstance(r,dict):raise ValueError('review not object')
        if r.get('passed') is not True:issues.append({'code':'v25_independent_review_not_passed'})
        codes=r.get('reviewed_code_sha256',{})
        if not isinstance(codes,dict) or not REVIEW_CODES.issubset(codes):issues.append({'code':'v25_independent_review_code_scope_incomplete'})
        if isinstance(codes,dict):
            for n,d in codes.items():
                p=(root/n).resolve()
                if not p.is_relative_to(root) or sha(p)!=d:issues.append({'code':'v25_independent_review_code_changed','file':n})
        for name,key in [('targeted_recovery_manifest_v25.json','targeted_manifest_sha256'),('kbank_revenue_manifest_v23.json','upstream_kbank_manifest_sha256'),('employee_partition_manifest_v24.json','upstream_employee_manifest_sha256'),('r6_contract_v21.json','r6_contract_sha256')]:
            if r.get(key)!=sha(root/name):issues.append({'code':'v25_independent_review_input_contract_changed','file':name})
        if r.get('input_scope')!={'company_count':49,'fiscal_year':2024,'fs_div':'OFS','recovery_scope':'reported revenue 2022 and explicit annual-end borrowing absence'}:issues.append({'code':'v25_independent_review_input_scope_changed'})
        checks=r.get('checks')
        if not isinstance(checks,list) or not checks or any(not isinstance(x,dict) or x.get('passed') is not True for x in checks):issues.append({'code':'v25_independent_review_checks_unproven'})
        ev=r.get('execution_evidence')
        if not isinstance(ev,dict):raise ValueError('invalid evidence')
        p=(root/ev['path']).resolve()
        if not p.is_relative_to(root) or sha(p)!=ev['sha256']:issues.append({'code':'v25_independent_execution_binding_changed'})
        else:
            run=read(p)
            if not isinstance(run,dict) or run.get('passed') is not True or run.get('failed')!=0 or type(run.get('actual_checks')) is not int or run['actual_checks']<1:issues.append({'code':'v25_independent_execution_not_passed'})
    except (OSError,ValueError,KeyError,TypeError):issues.append({'code':'v25_independent_review_missing_or_invalid'})
    return issues


def compare_current_outputs(out,records,admission,prior_count):
    out=Path(out);missing=current_required_missing(records);issues=[]
    values={'filter_candidates_v25.json':records,'source_admission_v25.json':admission,
            'current_required_missing_v25.json':missing,
            'current_required_summary_v25.json':{'version':25,'company_count':len(records),'required_fields_per_company':45,
                'current_required_unresolved':len(missing),'previous_v24_required_unresolved':prior_count,
                'preserved_original_ledger':'r6_sources/required_missing_v18.csv',
                'new_source_promotions':len(admission.get('promotions',[])),'database_created':False}}
    for name,value in values.items():
        try:
            if read(out/name)!=value:issues.append({'code':'v25_current_export_fresh_mismatch','file':name})
        except (OSError,ValueError,TypeError):issues.append({'code':'v25_current_export_missing_or_invalid','file':name})
    try:
        with (out/'current_required_missing_v25.csv').open(encoding='utf-8-sig',newline='') as fp:
            reader=csv.DictReader(fp);stored=list(reader)
            expected=[{k:'' if v is None else str(v) for k,v in x.items()} for x in missing]
            if reader.fieldnames!=['corp_code','section','field','status','value','reason'] or stored!=expected:issues.append({'code':'v25_current_missing_CSV_fresh_mismatch'})
    except (OSError,ValueError,UnicodeError,csv.Error):issues.append({'code':'v25_current_missing_CSV_missing_or_invalid'})
    return issues


def evaluate(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve();issues=[]
    upstream=previous.evaluate(raw,out/'v24_replay')
    if upstream['source_integrity_gate']!='PASS':issues.append({'code':'v25_upstream_source_integrity_failed','details':upstream['integrity_violations']})
    summary={};missing=None;admission={}
    try:
        baseline=read(out/'v24_replay/filter_candidates_v24.json');prior_count=len(current_required_missing(baseline))
        admitted=apply_reviewed_source(raw,baseline,ROOT);admission=admitted['report']
        if admission.get('admission_gate')!='PASS':issues.append({'code':'v25_source_admission_failed','details':admission.get('integrity_issues',[])})
        reference=build(admitted['records'],raw,ROOT);summary=reference['summary'];missing=current_required_missing(admitted['records'])
        issues.extend(compare_current_outputs(out,admitted['records'],admission,prior_count))
        issues.extend(exports.compare_outputs(out,reference));issues.extend(summary['semantic_integrity_issues'])
    except (OSError,ValueError,KeyError,TypeError,OverflowError) as e:issues.append({'code':'v25_fresh_source_replay_failed','error_type':type(e).__name__,'reason':str(e)})
    issues.extend(release_review_issues());db_files=exports.output_database_files(out)
    if db_files:issues.append({'code':'v25_premature_database_created','files':db_files})
    source='PASS' if not issues else 'BLOCK';test=test_gate()
    current='PASS' if missing is not None and len(missing)==0 else 'BLOCK'
    r6='PASS' if summary and summary['unresolved_inputs']==0 else 'BLOCK'
    seven='PASS' if summary and summary['all_seven_raw_ratios_ready_companies']==49 else 'BLOCK'
    database='PASS' if test=='PASS' and source=='PASS' and current=='PASS' and r6=='PASS' and seven=='PASS' else 'BLOCK'
    report={'harness_version':25,'test_gate':test,'source_integrity_gate':source,'source_admission_gate':admission.get('admission_gate'),
         'new_source_promotions':len(admission.get('promotions',[])),'upstream_revenue_promotions':upstream['upstream_revenue_promotions'],'upstream_employee_promotions':upstream['new_employee_promotions'],
         'preserved_original_missing_ledger':upstream['preserved_original_missing_ledger'],
         'previous_v24_all_required_unresolved':upstream['current_all_required_unresolved'],
         'current_all_required_unresolved':len(missing) if missing is not None else None,'current_all_required_completeness':current,
         'R6_current_input_unresolved':summary.get('unresolved_inputs'),'R6_current_input_completeness':r6,
         'fixed_company_count':summary.get('company_count'),'metric_numeric_ready':summary.get('metric_numeric_ready'),
         'R6_seven_metric_numeric_completeness':seven,'numeric_seven_metric_complete_companies':summary.get('all_seven_raw_ratios_ready_companies'),
         'conditional_three_year_numeric_complete_companies':summary.get('conditional_three_year_ready_companies'),
         'legacy_source_regressions':upstream['legacy_source_regressions'],'integrity_violations':issues,
         'source_replay':'fresh v24 original+IPO+employee replay, then fresh targeted source recovery',
         'upstream_derived_employee_zero_is_not_observed_zero':True,'raw_and_old_missing_records_preserved':True,
         'aggregate_score_produced':False,'score_release_gate':'BLOCK_UNCONFIRMED_WEIGHTS_AND_REFERENCE_POLICY',
         'database_gate':database,'database_created':False,'test_pass_is_not_data_complete':True,
         'tested_source_and_contract_fingerprints':code_fingerprints()}
    write(out/'r6_readiness_report_v25.json',report)
    write(out/'r6_database_gate_v25.json',{'allowed':database=='PASS','current_all_required_unresolved':report['current_all_required_unresolved'],'R6_unresolved':report['R6_current_input_unresolved'],'preserved_original_missing_ledger':report['preserved_original_missing_ledger'],'database_created':False})
    return report


def require_database_readiness(raw,out):
    r=evaluate(raw,out)
    if r['database_gate']!='PASS':raise RuntimeError('R6_V25_DB_CREATION_BLOCKED: current required source gaps or gate failures remain')
    return r
