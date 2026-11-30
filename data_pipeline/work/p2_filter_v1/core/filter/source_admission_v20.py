"""Fail-closed admission of independently reviewed, raw-replayed source recoveries.
This is not statistical imputation. Original cells remain in provenance.
"""
import copy,hashlib,importlib,json,math
from pathlib import Path

def sha(blob):return hashlib.sha256(blob).hexdigest()
def digest(obj):return sha(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
def files_digest(raw):
    return digest({str(p.relative_to(raw)):sha(p.read_bytes()) for p in sorted(raw.rglob('*')) if p.is_file()})
def safe(root,name):
    p=Path(name)
    if p.is_absolute() or '..' in p.parts:raise ValueError('source_admission_relative_path_required')
    q=(root/p).resolve()
    if not q.is_relative_to(root.resolve()):raise ValueError('source_admission_path_escapes_package')
    return q
def contract_scope(manifest):
    return {k:v for k,v in manifest.items() if k!='independent_review_artifact'}

def verify(raw,root,manifest,records):
    errors=[]
    if any(r.get('fiscal_year')!=2024 or r.get('fs_div')!='OFS' for r in records):errors.append('source_admission_record_scope_mismatch')
    if len(records)!=49 or len({r['corp_code'] for r in records})!=49:errors.append('source_admission_record_company_population_mismatch')
    expected={'fiscal_year':2024,'fs_div':'OFS','company_codes':sorted(r['corp_code'] for r in records)}
    if manifest.get('scope')!=expected:errors.append('source_admission_scope_or_company_set_changed')
    if manifest.get('raw_manifest_sha256')!=files_digest(raw):errors.append('source_admission_original_raw_changed')
    for name,h in manifest.get('reviewed_code_sha256',{}).items():
        try:
            if sha(safe(root,name).read_bytes())!=h:errors.append('source_admission_reviewed_code_changed:'+name)
        except (OSError,ValueError):errors.append('source_admission_reviewed_code_missing_or_unsafe:'+name)
    mandatory={'filter/source_admission_v20.py','filter/prior_note_candidate_v20.py','filter/cross_filing_cash_v20.py','filter/primary_debt_notes_v18.py','filter/primary_debt_zero_v18.py','audit_asset_opening_v18.py','filter/primary_cash_proof_v18.py'}
    if not mandatory.issubset(manifest.get('reviewed_code_sha256',{})):errors.append('source_admission_mandatory_code_review_missing')
    sources=manifest.get('supplemental_files_sha256',{})
    if not sources:errors.append('source_admission_supplemental_sources_missing')
    for name,h in sources.items():
        try:
            if sha(safe(root,name).read_bytes())!=h:errors.append('source_admission_supplemental_source_changed:'+name)
        except (OSError,ValueError):errors.append('source_admission_supplemental_source_missing_or_unsafe:'+name)
    try:
        ref=manifest['independent_review_artifact'];p=safe(root,ref['path']);blob=p.read_bytes();review=json.loads(blob)
        if sha(blob)!=ref['sha256']:errors.append('source_admission_review_artifact_changed')
        if review.get('passed') is not True:errors.append('source_admission_independent_review_not_passed')
        if review.get('reviewed_code_sha256')!=manifest['reviewed_code_sha256']:errors.append('source_admission_review_code_scope_mismatch')
        if review.get('contract_scope_sha256')!=digest(contract_scope(manifest)):errors.append('source_admission_review_input_scope_mismatch')
    except (OSError,ValueError,KeyError,TypeError):errors.append('source_admission_independent_review_missing_or_invalid')
    return errors

def fresh_proposals(raw,records,root):
    module_paths={'prior_note_candidate_v20':'filter/prior_note_candidate_v20.py','cross_filing_cash_v20':'filter/cross_filing_cash_v20.py','primary_debt_notes_v18':'filter/primary_debt_notes_v18.py','primary_debt_zero_v18':'filter/primary_debt_zero_v18.py','audit_asset_opening_v18':'audit_asset_opening_v18.py','filter.primary_cash_proof_v18':'filter/primary_cash_proof_v18.py'}
    loaded={}
    for name,path in module_paths.items():
        module=importlib.import_module(name)
        if not getattr(module,'__file__',None) or Path(module.__file__).resolve()!=(root/path).resolve():
            raise ValueError('source_admission_runtime_module_origin_mismatch:'+name)
        loaded[name]=module
    debt=loaded['prior_note_candidate_v20'];cash=loaded['cross_filing_cash_v20']
    d=debt.propose(raw,records,root/'supplemental_v20/debt')
    c=cash.propose(raw,records,root/'supplemental_v20/cash')
    changes=[]
    for p in d['promotions']:
        changes.append({k:p[k] for k in ['corp_code','section','field','value','value_kind','reason','provenance']})
    for p in c['candidate_changes']:
        changes.append({'corp_code':p['corp_code'],'section':p['section'],'field':p['field'],'value':p['proposed_value'],'value_kind':p['value_kind'],'reason':'source_verified_later_comparative_literal_and_same_period_reconciliation','provenance':{'cross_filing_proof':p['proof']}})
    return changes,{'debt':d,'cash':c}

def apply(raw,records,manifest_path):
    raw=Path(raw).resolve();manifest_path=Path(manifest_path);root=manifest_path.resolve().parent
    result=copy.deepcopy(records)
    report={'version':20,'admission_gate':'BLOCK','promotions':[],'integrity_issues':[],'database_created':False,'database_creation_allowed':False}
    panels={(r.get('fiscal_year'),r.get('fs_div')) for r in records}
    if not records or (len(panels)==1 and panels!={(2024,'OFS')}):
        report.update(admission_gate='SKIP_OTHER_PANEL',scope='no source recoveries authorized for this panel')
        return {'records':result,'report':report}
    try:
        manifest=json.loads(manifest_path.read_text())
        errors=verify(raw,root,manifest,result)
        if errors:report['integrity_issues']=errors;return {'records':result,'report':report}
        actual,proofs=fresh_proposals(raw,result,root)
        keys=lambda p:(p['corp_code'],p['section'],p['field'])
        expected={keys(p):p for p in manifest['approved_promotions']}
        actual_by={keys(p):p for p in actual}
        if len(actual_by)!=len(actual):raise ValueError('source_admission_duplicate_candidate_cells')
        if set(actual_by)!=set(expected):raise ValueError('source_admission_fresh_candidate_set_changed')
        by={r['corp_code']:r for r in result}
        for key,p in actual_by.items():
            e=expected[key];v=p['value']
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v):raise ValueError('source_admission_invalid_candidate_number')
            if v!=e['value'] or p['value_kind']!=e['value_kind']:raise ValueError('source_admission_fresh_candidate_value_or_kind_changed')
            cc,section,field=key;original=by[cc][section][field]
            if original['status']=='ready' or original['value'] is not None:raise ValueError('source_admission_cannot_overwrite_observed_or_ready_value')
        # Validate all candidates before the first mutation: no partial admission.
        for key,p in actual_by.items():
            cc,section,field=key;original=by[cc][section][field]
            by[cc][section][field]={'value':p['value'],'status':'ready','reason':p['reason'],'value_kind':p['value_kind'],'provenance':{'original_before_source_recovery_v20':original,'source_recovery':p['provenance'],'independent_review_sha256':manifest['independent_review_artifact']['sha256'],'review_scope_sha256':digest(contract_scope(manifest))}}
            report['promotions'].append({'corp_code':cc,'section':section,'field':field,'value':p['value'],'value_kind':p['value_kind']})
        report.update(admission_gate='PASS',contract_scope_sha256=digest(contract_scope(manifest)),fresh_source_proof_reports=proofs)
        return {'records':result,'report':report}
    except (OSError,ValueError,KeyError,TypeError) as error:
        report['integrity_issues']=['source_admission_fresh_replay_failed:'+type(error).__name__+':'+str(error)]
        return {'records':copy.deepcopy(records),'report':report}
