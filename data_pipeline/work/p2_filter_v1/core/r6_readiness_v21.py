"""Distinct test, source, R6 current-input, legacy-completeness and score gates."""
import csv,hashlib,json
from pathlib import Path
import readiness_harness_v18 as legacy
from r6_filter_v21 import ROOT,build,read,write,validate_contract
from runner_contract_v19 import execution_issues

def code_fingerprints():
    result=legacy.code_fingerprints()
    files=[ROOT/'r6_contract_v21.json']+[p for p in (ROOT/'r6_sources').rglob('*') if p.is_file()]
    # Tests consume these exact original responses, archives and HTTP sidecars.
    files.extend(p for p in (ROOT/'data/sample49_raw').rglob('*') if p.is_file())
    for p in files:result[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
    review=ROOT/'verification/independent_reviews/r6_v21'
    if review.is_dir():
        for p in review.rglob('*'):
            if p.is_file() and p.suffix in {'.json','.py'}:result[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
    return dict(sorted(result.items()))

def test_gate():
    try:
        receipt=read(ROOT/'r6_test_attestation_v21.json')
        if receipt.get('all_passed') is not True:return 'FAIL'
        if legacy.test_attestation_status()!='PASS':return 'STALE_LEGACY_OR_CORE_CODE'
        manifest=read(ROOT/'expected_test_nodes_v19.json')
        if receipt.get('test_population_manifest_sha256')!=hashlib.sha256((ROOT/'expected_test_nodes_v19.json').read_bytes()).hexdigest():return 'STALE_R6_TEST_POPULATION'
        if receipt.get('base_test_attestation_sha256')!=hashlib.sha256((ROOT/'test_attestation_v18.json').read_bytes()).hexdigest():return 'STALE_R6_BASE_ATTESTATION'
        n=len(manifest['node_ids'])
        if any(receipt.get(k)!=n for k in ['test_cases_passed','expected_test_count','selected_test_count']):return 'R6_INCOMPLETE_TEST_POPULATION'
        if execution_issues(manifest['node_ids'],receipt.get('runtime_execution_receipt'),receipt.get('junit_totals'),0):return 'R6_INCOMPLETE_TEST_EXECUTION_PROOF'
        return 'PASS' if receipt['tested_code_sha256']==code_fingerprints() else 'STALE_R6_CONTRACT_CODE_OR_RAW_INPUTS'
    except (OSError,ValueError,KeyError,TypeError):return 'NOT_RUN_OR_INVALID'

FILES={'r6_inputs_v21.json':'inputs','r6_company_metrics_v21.json':'companies','r6_unresolved_v21.json':'unresolved','r6_supplemental_scope_audit_v21.json':'supplemental_scope_audit','r6_filter_summary_v21.json':'summary','r6_contract_snapshot_v21.json':'contract'}

def compare_outputs(out,reference):
    violations=[]
    for filename,key in FILES.items():
        try:stored=read(Path(out)/filename)
        except (OSError,ValueError,TypeError):violations.append({'code':'R6_export_missing_or_invalid','file':filename});continue
        if stored!=reference[key]:violations.append({'code':'R6_fresh_export_mismatch','file':filename})
    columns=list(reference['inputs'][0])
    for filename,key in [('r6_inputs_v21.csv','inputs'),('r6_unresolved_v21.csv','unresolved')]:
        expected=[]
        for row in reference[key]:
            expected.append({k:(json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else '' if v is None else str(v)) for k,v in row.items()})
        try:
            with (Path(out)/filename).open(encoding='utf-8-sig',newline='') as f:
                reader=csv.DictReader(f);stored=list(reader)
                if reader.fieldnames!=columns or stored!=expected:violations.append({'code':'R6_fresh_CSV_export_mismatch','file':filename})
        except (OSError,ValueError,UnicodeError,csv.Error):violations.append({'code':'R6_CSV_export_missing_or_invalid','file':filename})
    return violations

def forbidden_database_paths(paths,root):
    return [str(Path(p).relative_to(root)) for p in paths if Path(p).suffix.lower() in {'.db','.sqlite','.sqlite3','.duckdb'}]

def output_database_files(out):
    return forbidden_database_paths((p for p in Path(out).rglob('*') if p.is_file()),Path(out))

def evaluate(raw,out):
    raw=Path(raw).resolve();out=Path(out).resolve();violations=[]
    # Always re-extract all original sources through the legacy source harness.
    # Its PASS cache is not reused. Old45 fields and old162 are retained.
    old=legacy.evaluate(raw,out/'legacy_replay',2024,'OFS',replay=True)
    if old['integrity_gate']!='PASS':violations.append({'code':'R6_legacy_source_integrity_failed','details':old['integrity_violations']})
    try:
        validate_contract(ROOT)
        records=read(out/'legacy_replay/filter_candidates_v18.json')
        reference=build(records,raw,ROOT)
        violations.extend(compare_outputs(out,reference))
        violations.extend(reference['summary']['semantic_integrity_issues'])
        missing=reference['unresolved'];summary=reference['summary']
    except (OSError,ValueError,KeyError,TypeError,OverflowError) as e:
        violations.append({'code':'R6_fresh_source_contract_replay_failed','error_type':type(e).__name__,'reason':str(e)});missing=[];summary={}
    test=test_gate();source='PASS' if not violations else 'BLOCK'
    current='PASS' if summary and len(missing)==0 else 'BLOCK'
    db_files=output_database_files(out)
    if db_files:violations.append({'code':'R6_premature_database_created','files':db_files});source='BLOCK'
    numeric='PASS' if summary and summary.get('all_seven_raw_ratios_ready_companies')==49 else 'BLOCK'
    db='PASS' if test=='PASS' and source=='PASS' and current=='PASS' and numeric=='PASS' and old['database_gate']=='PASS' else 'BLOCK'
    report={'harness_version':21,'model':'R6-성장확장(4:1)','test_gate':test,'source_integrity_gate':source,'current_R6_input_completeness':current,'R6_current_input_unresolved':len(missing) if summary else None,'R6_current_input_cells':summary.get('input_cells'),'fixed_company_count':summary.get('company_count'),'R6_seven_metric_numeric_completeness':numeric,'numeric_seven_metric_complete_companies':summary.get('all_seven_raw_ratios_ready_companies'),'conditional_three_year_numeric_complete_companies':summary.get('conditional_three_year_ready_companies'),'legacy_required_unresolved':old['required_unresolved_cells'],'legacy_source_regressions':old['source_regressions'],'legacy_source_gate':old['integrity_gate'],'legacy_completeness_gate':old['completeness_gate'],'source_replay':'fresh_legacy_source_reextraction_and_R6_rederivation','integrity_violations':violations,'score_release_gate':'BLOCK_UNCONFIRMED_WEIGHTS_AND_REFERENCE_POLICY','aggregate_score_produced':False,'database_gate':db,'database_created':False,'old_missing_rows_removed':False,'unit_test_pass_is_not_data_completeness':True,'tested_source_and_contract_fingerprints':code_fingerprints()}
    write(out/'r6_readiness_report_v21.json',report)
    write(out/'r6_database_gate_v21.json',{'allowed':db=='PASS','R6_unresolved':report['R6_current_input_unresolved'],'legacy_unresolved':old['required_unresolved_cells'],'source_gate':source,'test_gate':test,'database_created':False})
    return report

def require_database_readiness(raw,out):
    report=evaluate(raw,out)
    if report['database_gate']!='PASS':raise RuntimeError('R6_DB_CREATION_BLOCKED: required source/input/legacy gates have not all passed')
    return report
