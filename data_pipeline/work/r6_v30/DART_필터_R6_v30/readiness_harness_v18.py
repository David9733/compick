"""Fail-closed source regression, integrity, completeness and DB admission gates."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import tempfile
from pipeline_v18 import extract, SECTIONS
from validate_filter_v17 import hashes, write_csv, write_json, companies
from collection_v15 import validate_payload, CollectionError

ROOT=Path(__file__).resolve().parent
FINANCIAL_REQUIRED=('assets','liabilities','equity','current_assets','current_liab','revenue','op_income','net_income','total_borrowings')
EMPLOYEE_REQUESTED=('salary_disclosed','emp_total','emp_regular','emp_contract','tenure_disclosed')

def code_fingerprints():
    paths=list(ROOT.glob('*.py'))+list((ROOT/'filter').glob('*.py'))+list((ROOT/'filter').glob('*.csv'))
    paths.extend(ROOT/name for name in ('known_failures_v18.json','expected_universe_v18.json',
        'employee_review_manifest_v19.json','employee_admission_independent_review_v19.json','source_recovery_manifest_v20.json','baseline49.json','expected_test_nodes_v19.json','pytest.ini','pyproject.toml','setup.cfg','tox.ini'))
    review_dir=ROOT/'verification/independent_reviews/v19'
    if review_dir.is_dir():paths.extend(p for p in review_dir.rglob('*') if p.is_file() and p.suffix in ('.json','.py'))
    for dirname in ['verification/independent_reviews/v20','supplemental_v20']:
        folder=ROOT/dirname
        if folder.is_dir():paths.extend(p for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    paths=[p for p in paths if p.is_file()]
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}

def test_attestation_status():
    path=ROOT/'test_attestation_v18.json'
    if not path.is_file():return 'NOT_RUN'
    try:
        record=json.loads(path.read_text())
        if record.get('all_passed') is not True:return 'FAIL'
        return 'PASS' if record.get('tested_code_sha256')==code_fingerprints() else 'STALE_CODE_CHANGED'
    except (OSError,ValueError):return 'INVALID_RECEIPT'

def decide_database_gate(test_gate,integrity_violations,unresolved_cells):
    return 'PASS' if test_gate=='PASS' and integrity_violations==0 and unresolved_cells==0 else 'BLOCK'

def required_fields(year):
    # Scope is explicit and versioned. Optional presentation accounts are still
    # audited and reported; they are never silently removed from the dataset.
    return ([('financial',f'{k}_{year-i}') for i in range(3) for k in FINANCIAL_REQUIRED]
        +[('derived_cash',f'{k}_{year-i}'+suffix) for i in range(3)
          for k,suffix in [('ocf_preinterest','_krw'),('average_assets','_krw'),('ocf_asset_ratio_preinterest','')]]
        +[('derived_cash','positive_ocf_fraction_3y')]
        +[('interest_adjustment',f'operating_interest_adjustment_{year-i}') for i in range(3)]
        +[('employee',k) for k in EMPLOYEE_REQUESTED])

def financial_request_scope_issue(raw,corp_code,report_year,scope,purpose):
    """A response cannot establish OFS/CFS scope from its filename or replay."""
    source=Path(raw)/'fs'/f'{corp_code}_{report_year}_{scope}.json'
    if not source.is_file():
        return {'code':'missing_financial_scope_source','corp_code':corp_code,'report_year':report_year,'scope':scope,'purpose':purpose}
    common={'corp_code':corp_code,'report_year':report_year,'scope':scope,'purpose':purpose,
            'source_file':str(source.relative_to(raw))}
    sidecar=source.with_suffix('.request.json')
    if not sidecar.is_file():return {'code':'unverified_source_scope_provenance',**common,'reason':'request_sidecar_missing'}
    try:proof=json.loads(sidecar.read_text(encoding='utf-8'))
    except (OSError,ValueError,UnicodeError):return {'code':'invalid_source_scope_provenance_json',**common}
    if not isinstance(proof,dict) or not isinstance(proof.get('request'),dict):
        return {'code':'invalid_source_scope_provenance_structure',**common}
    expected={'endpoint':'fnlttSinglAcntAll.json','params':{'corp_code':corp_code,'bsns_year':str(report_year),'reprt_code':'11011','fs_div':scope}}
    request=proof['request'];different=[]
    if request.get('endpoint')!=expected['endpoint']:different.append('endpoint')
    params=request.get('params')
    if not isinstance(params,dict):different.append('params_type')
    else:
        if set(params)!=set(expected['params']):different.append('params_keys')
        for key,value in expected['params'].items():
            if params.get(key)!=value:different.append('params.'+key)
    # Never echo arbitrary stored request values, which could include a secret.
    if different:return {'code':'source_scope_request_mismatch',**common,'mismatched_fields':different}
    try:
        blob=source.read_bytes()
        if proof.get('sha256')!=hashlib.sha256(blob).hexdigest():
            return {'code':'source_scope_response_hash_mismatch',**common}
        payload=json.loads(blob)
        validate_payload(payload,expected)
    except (OSError,ValueError,KeyError,TypeError,CollectionError,UnicodeError) as error:
        return {'code':'source_scope_response_metadata_mismatch',**common,'error_type':type(error).__name__}
    return None



def employee_independent_review_issue(raw,expected_codes):
    """Bind promotion-logic review to the current module and immutable input panel."""
    try:
        approval=json.loads((ROOT/'employee_admission_independent_review_v19.json').read_text())
        if approval.get('passed') is not True:return 'employee_admission_independent_review_not_passed'
        for name in ('employee_admission_v19.py','employee_header_grid_v19.py'):
            actual=hashlib.sha256((ROOT/'filter'/name).read_bytes()).hexdigest()
            if approval.get('reviewed_code_sha256',{}).get(name)!=actual:
                return 'employee_admission_independent_review_code_changed'
        if approval.get('scope')!={'fiscal_year':2024,'fs_div':'OFS','company_codes':expected_codes}:
            return 'employee_admission_independent_review_scope_mismatch'
        actual_hashes=hashes(raw)
        source_manifest={'file_count':len(actual_hashes),'sha256':hashlib.sha256(json.dumps(actual_hashes,
            ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')).hexdigest()}
        if approval.get('source_manifest')!=source_manifest:
            return 'employee_admission_independent_review_source_changed'
        artifact=approval['upstream_review'];relative=Path(artifact['path'])
        if relative.is_absolute() or '..' in relative.parts:return 'employee_admission_review_artifact_path_invalid'
        path=(ROOT/relative).resolve()
        if not path.is_relative_to(ROOT.resolve()):return 'employee_admission_review_artifact_path_invalid'
        if hashlib.sha256(path.read_bytes()).hexdigest()!=artifact['sha256']:
            return 'employee_admission_review_artifact_hash_changed'
        upstream=json.loads(path.read_text())
        if (upstream.get('passed') is not True or upstream.get('reviewed_code_sha256')!=approval['reviewed_code_sha256']
                or upstream.get('scope')!=approval['scope'] or upstream.get('source_manifest')!=source_manifest):
            return 'employee_admission_review_artifact_binding_mismatch'
        tests=upstream.get('tests',{})
        if (type(tests.get('independent_passed')) is not int or tests['independent_passed']<26
                or type(tests.get('author_suite_replayed_passed')) is not int or tests['author_suite_replayed_passed']<51):
            return 'employee_admission_independent_review_execution_unproven'
        return None
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return 'employee_admission_independent_review_missing_or_invalid'


def evaluate(raw,out,year=2024,scope='OFS',*,replay=True):
    raw=Path(raw).resolve();out=Path(out).resolve()
    records=json.loads((out/'filter_candidates_v18.json').read_text())
    violations=[];gaps=[]
    def violation(code,**detail):violations.append({'code':code,**detail})
    universe=json.loads((ROOT/'expected_universe_v18.json').read_text())
    panels=[p for p in universe['panels'] if p['fiscal_year']==year and p['scope']==scope]
    expected=panels[0]['company_codes'] if len(panels)==1 else []
    if not expected:violation('expected_population_not_configured_before_collection')
    discovered=companies(raw,year,scope)
    if discovered!=expected:violation('source_company_population_changed',expected=expected,actual=discovered)
    codes=[r.get('corp_code') for r in records]
    if sorted(codes)!=expected or len(codes)!=len(set(codes)):
        violation('company_population_changed',expected=expected,actual=codes)
    actual_hashes=hashes(raw)
    if year==2024 and scope=='OFS' and expected:
        review_issue=employee_independent_review_issue(raw,expected)
        if review_issue:violation(review_issue)
    saved=json.loads((out/'source_hashes_v18.json').read_text())
    if saved!=actual_hashes:violation('source_hash_mismatch')
    for r in records:
        audit=r.get('filing_revision_audit',{})
        if audit.get('eligible_current_snapshot') is not True or audit.get('current_snapshot_binding_gate')!='PASS':
            violation('filing_revision_current_snapshot_not_verified',corp_code=r.get('corp_code'),reasons=audit.get('reasons',['missing_filing_audit']))
        co=r.get('corp_code')
        main_scope_issue=financial_request_scope_issue(raw,co,year,scope,'main_financial_report')
        if main_scope_issue:violation(**main_scope_issue)
        oldest_average=r.get('derived_cash',{}).get(f'average_assets_{year-2}_krw',{})
        opening_used=(oldest_average.get('status')=='ready' and oldest_average.get('value') is not None) or r.get('derived_cash_source_record',{}).get('opening_assets_status')=='validated_cross_report_opening'
        if opening_used:
            opening_scope_issue=financial_request_scope_issue(raw,co,year-1,scope,'cached_opening_assets_report')
            if opening_scope_issue:violation(**opening_scope_issue)
        source_issues=r.get('source_proof_issues',[])
        if not isinstance(source_issues,list):violation('invalid_source_proof_issue_log',corp_code=co)
        else:
            for issue in source_issues:violation('source_proof_integrity_failure',corp_code=co,source_issue=issue)
        if r.get('fiscal_year')!=year or r.get('fs_div')!=scope:
            violation('scope_period_mismatch',corp_code=co)
        for section in SECTIONS:
            if not isinstance(r.get(section),dict):
                violation('missing_canonical_section',corp_code=co,section=section);continue
            for field,c in r[section].items():
                v=c.get('value')
                if c.get('status')!='ready' and v is not None:
                    violation('nonready_value_present',corp_code=co,section=section,field=field)
                if c.get('status')=='ready' and (isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v)):
                    violation('invalid_ready_value',corp_code=co,section=section,field=field)
        for section,field in required_fields(year):
            c=r.get(section,{}).get(field,{})
            if c.get('status')!='ready' or c.get('value') is None:
                gaps.append({'corp_code':co,'section':section,'field':field,
                             'status':c.get('status','missing_field'),'reason':c.get('reason','schema_field_missing')})
    regressions=[]
    cases=json.loads((ROOT/'known_failures_v18.json').read_text())
    byco={r.get('corp_code'):r for r in records}
    for case in cases:
        if case['year']!=year or scope!='OFS':continue
        if case['corp_code'] not in byco:
            violation('known_source_case_company_missing',case=case['id']);continue
        source_base=ROOT if case.get('source_location')=='package' else raw
        relative_source=Path(case['source_file'])
        source=(source_base/relative_source).resolve()
        if relative_source.is_absolute() or '..' in relative_source.parts or not source.is_relative_to(source_base.resolve()):
            violation('regression_fixture_path_invalid',case=case['id']);continue
        if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest()!=case['source_sha256']:
            violation('regression_fixture_source_changed_requires_review',case=case['id']);continue
        r=byco[case['corp_code']];c=r.get(case['section'],{}).get(case['field'],{})
        # Retain the old literal-blank regression on its original observation.
        # A separately reviewed later filing may add an explicit observation;
        # it does not turn the old blank into observed zero.
        if case.get('evaluation_scope')=='original_before_source_recovery_v20':
            c=c.get('provenance',{}).get('original_before_source_recovery_v20',c)
        ok=c.get('value')==case['expected_value'] and ((c.get('status')=='ready')==case['expected_ready'])
        if 'expected_status' in case:ok=ok and c.get('status')==case['expected_status']
        if 'expected_reason_prefix' in case:ok=ok and c.get('reason','').startswith(case['expected_reason_prefix'])
        if 'expected_value_kind' in case:ok=ok and c.get('value_kind')==case['expected_value_kind']
        if 'source_validation_field' in case:
            ok=ok and r.get('employee_source_record',{}).get(case['source_validation_field'])==case['expected_source_validation']
        if not ok:violation('known_source_regression',case=case['id'])
        regressions.append({'id':case['id'],'passed':ok})
    replay_status='not_run'
    if not replay:
        violation('source_replay_not_performed')
    else:
        try:
            with tempfile.TemporaryDirectory(prefix='dart-harness-v18-') as temp:
                reference,_=extract(raw,Path(temp)/'reference',year,scope)
            reference_by={r['corp_code']:r for r in reference}
            for r in records:
                co=r.get('corp_code')
                if co not in reference_by:continue
                ref=reference_by[co]
                if r.get('source_proof_issues',[])!=ref.get('source_proof_issues',[]):
                    violation('source_proof_issue_log_mismatch',corp_code=co)
                if r.get('employee_admission_audit_v19')!=ref.get('employee_admission_audit_v19'):
                    violation('employee_admission_audit_replay_mismatch',corp_code=co)
                if r.get('source_recovery_audit_v20')!=ref.get('source_recovery_audit_v20'):
                    violation('source_recovery_audit_replay_mismatch',corp_code=co)
                if r.get('filing_revision_audit')!=ref.get('filing_revision_audit'):
                    violation('filing_revision_audit_replay_mismatch',corp_code=co)
                for section in SECTIONS:
                    left=r.get(section,{});right=ref[section]
                    if set(left)!=set(right):violation('canonical_schema_changed',corp_code=co,section=section)
                    for field in set(left)&set(right):
                        if left[field]!=right[field]:
                            violation('canonical_value_mismatch',corp_code=co,section=section,field=field)
            replay_status='completed'
        except Exception as error:
            violation('source_replay_failed',error_type=type(error).__name__);replay_status='failed'
    database_files=[str(p.relative_to(out)) for p in out.rglob('*') if p.suffix.lower() in ('.db','.sqlite','.sqlite3','.duckdb')]
    if database_files:violation('premature_database_created',files=database_files)
    counts=Counter(g['section'] for g in gaps)
    test_gate=test_attestation_status()
    result={'harness_version':20,'unit_test_pass_does_not_mean_data_complete':True,
            'filter_test_gate':test_gate,
            'company_count':len(records),'expected_company_count':len(expected),
            'precollection_universe_pinned':True,'universe_sha256':hashlib.sha256((ROOT/'expected_universe_v18.json').read_bytes()).hexdigest(),
            'raw_files':len(actual_hashes),'source_replay':replay_status,
            'integrity_violations':violations,'integrity_gate':'PASS' if not violations else 'BLOCK',
            'source_regressions':regressions,'required_fields_per_company':len(required_fields(year)),
            'required_field_policy':{'financial_3y':list(FINANCIAL_REQUIRED),'cash_3y':'OCF interest adjustment, preinterest OCF, mean assets and ratio; positive frequency3y',
                                     'employee_requested_context':list(EMPLOYEE_REQUESTED),'optional_fields':'Kept and audited; full per-cell quality file remains intact'},
            'required_unresolved_cells':len(gaps),'required_unresolved_by_section':dict(counts),
            'completeness_gate':'PASS' if not gaps else 'BLOCK',
            'database_gate':decide_database_gate(test_gate,len(violations),len(gaps)),
            'historical_lineage_unresolved_companies':sum(r.get('filing_revision_audit',{}).get('historical_lineage_gate')!='PASS' for r in records),
            'historical_API_reconstruction_claimed':False,
            'database_created':False,'admission_rule':'Current-code tests, source integrity and zero required missingness must all pass. Never infer completeness from test counts.'}
    write_json(out/'harness_report_v18.json',result)
    write_json(out/'database_gate_v18.json',{'allowed':result['database_gate']=='PASS','required_missing':len(gaps),
               'integrity_violations':len(violations),'source_manifest_sha256':hashlib.sha256((out/'source_hashes_v18.json').read_bytes()).hexdigest()})
    write_csv(out/'required_missing_v18.csv',gaps,['corp_code','section','field','status','reason'])
    return result

def require_database_readiness(raw,out,year=2024,scope='OFS'):
    """Never trust a stale PASS report: repeat source audit before DB dispatch."""
    report=evaluate(raw,out,year,scope,replay=True)
    if report['database_gate']!='PASS':
        raise RuntimeError('DB_CREATION_BLOCKED: unresolved required data or source integrity violations')
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--raw',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--year',type=int,default=2024)
    p.add_argument('--scope',choices=['OFS','CFS'],default='OFS');a=p.parse_args()
    report=evaluate(a.raw,a.out,a.year,a.scope)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if report['database_gate']!='PASS':raise SystemExit(2)

if __name__=='__main__':main()
