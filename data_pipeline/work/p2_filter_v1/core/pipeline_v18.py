"""Raw-backed recovery before DB: observed, proven-derived and unknown stay distinct."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile
from validate_filter_v17 import validate as extract_base, hashes, write_json, write_csv

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'filter'))
from primary_cash_proof_v18 import scan as scan_cash
from primary_debt_notes_v18 import scan_notes
from primary_debt_absence_v18 import prove as prove_debt_absence
from filing_revision_v18 import audit_company as audit_filing_revision
from cash_fields_v15 import FIELDS
from account_filter import load_map
from employee_admission_v19 import apply as apply_employee_admission
from source_admission_v20 import apply as apply_source_recovery

SECTIONS=('financial','cash','employee','derived_cash','interest_adjustment')

def archive_binding(raw,receipt,sha,year):
    """Verify original transport archive, request, extracted XML and cover period."""
    try:
        p=raw/'document'/receipt/(receipt+'.xml');blob=p.read_bytes()
        proof=json.loads((raw/'document'/(receipt+'.request.json')).read_text())
        archive=(raw/'document'/(receipt+'.zip')).read_bytes()
        if hashlib.sha256(blob).hexdigest()!=sha:return False
        if proof['request']['endpoint']!='document.xml' or proof['request']['params']!={'rcept_no':receipt}:return False
        if proof['sha256']!=hashlib.sha256(archive).hexdigest():return False
        with zipfile.ZipFile(raw/'document'/(receipt+'.zip')) as z:
            matches=[n for n in z.namelist() if Path(n).name==p.name]
            if len(matches)!=1 or z.read(matches[0])!=blob:return False
        text=__import__('textdec').dec(blob)
        for name,suffix in [('PERIODFROM','0101'),('PERIODTO','1231')]:
            values=set(re.findall('AUNIT="'+name+'"[^>]*AUNITVALUE="([0-9]{8})"',text))
            if values!={str(year)+suffix}:return False
        return True
    except (OSError,ValueError,KeyError,UnicodeError,zipfile.BadZipFile):return False

def cell(value,status,reason,provenance=None,kind='unresolved'):
    return {'value':value if status=='ready' else None,'status':status,'reason':reason,
            'provenance':provenance or {},'value_kind':kind}

def extract(raw,out,year=2024,scope='OFS'):
    raw=Path(raw).resolve();out=Path(out).resolve()
    if out.exists() or raw==out or raw in out.parents or out in raw.parents:
        raise ValueError('Choose a new output path outside raw')
    before=hashes(raw)
    out.mkdir(parents=True)
    base=out/'base_extraction'
    base_summary=extract_base(raw,base,year,scope)
    records=json.loads((base/'filter_candidates_v17.json').read_text())
    note_proofs=[]
    if scope=='OFS':
        for record in records:
            co=record['corp_code']
            try:
                candidates=scan_notes(raw,co,year)
            except (OSError,ValueError,KeyError,UnicodeError):
                continue
            for y in range(year-2,year+1):
                matches=[p for p in candidates['verified_total_proofs'] if p.get('eligible_for_promotion') is True and p['fiscal_year']==y]
                if not matches:continue
                original=record['financial'][f'total_borrowings_{y}']
                values={p['amount_KRW'] for p in matches}
                if len(values)!=1:
                    record['financial'][f'total_borrowings_{y}']=cell(None,'conflict','conflicting_complete_debt_note_totals',{'proofs':matches,'original':original})
                elif original['value'] is None:
                    value=next(iter(values));note_proofs.extend(matches)
                    kinds={p['source_value_kind'] for p in matches}
                    record['financial'][f'total_borrowings_{y}']=cell(value,'ready','verified_primary_loan_and_bond_total',
                        {'proofs':matches,'original':original},next(iter(kinds)) if len(kinds)==1 else 'multiple_source_proofs_total')
                elif abs(original['value']-next(iter(values)))>max(p['precision_KRW'] for p in matches)/2:
                    record['financial'][f'total_borrowings_{y}']=cell(None,'conflict','API_and_complete_debt_note_total_conflict',
                        {'proofs':matches,'original':original})
    write_json(out/'debt_note_proofs_v18.json',note_proofs)
    absence_proofs=[]
    if scope=='OFS':
        for record in records:
            try:
                proof=prove_debt_absence(raw,record['corp_code'],year)
            except (OSError,ValueError,KeyError,UnicodeError):
                continue
            if proof.get('eligible_for_promotion') is not True:continue
            original=record['financial'][f'total_borrowings_{year}']
            absence_proofs.append(proof)
            if original['value'] is None:
                record['financial'][f'total_borrowings_{year}']=cell(0,'ready','explicit_company_wide_no_borrowing_with_complete_security_stocks',
                    {'proof':proof,'original':original},proof['source_value_kind'])
            elif original['value']!=0:
                record['financial'][f'total_borrowings_{year}']=cell(None,'conflict','API_and_explicit_debt_absence_claim_conflict',
                    {'proof':proof,'original':original})
    write_json(out/'debt_absence_proofs_v18.json',absence_proofs)
    proofs=scan_cash(raw,base/'cash/canonical_cash_company_v15.csv',out/'cash_primary_proofs_v18.json',fiscal_year=year,review_all=True) if scope=='OFS' else []
    proof_by={p['corp_code']:p for p in proofs}
    cash_concepts={concept:key for key,spec in FIELDS.items() for concept in spec['ids'] if key!='interest_expense_pnl'}
    financial_CF_concepts={}
    for mapping in load_map():
        if mapping.get('표')!='CF':continue
        for concept in str(mapping.get('account_id_후보','')).split(';'):
            if concept:financial_CF_concepts.setdefault(concept,set()).add(mapping['key'])
    for record in records:
        co=record['corp_code'];record['interest_adjustment']={};record['source_proof_issues']=[]
        for section in ('financial','cash','employee','derived_cash'):
            for value in record[section].values():
                prov=value.get('provenance',{})
                if '원문계산검증근거_v18' in prov:
                    value['value_kind']='identity_derived_not_explicit_source_zero'
                elif value['status']=='ready':value.setdefault('value_kind','source_verified')
                else:value['value_kind']='unresolved'
        proof=proof_by.get(co,{})
        bound=bool(proof.get('receipt') and archive_binding(raw,proof['receipt'],proof['primary_sha256'],year))
        prior=proof.get('prior_annual_policy_validation',{})
        prior_bound=bool(prior.get('receipt') and archive_binding(raw,prior['receipt'],prior['primary_sha256'],year-1))
        if proof.get('receipt') and proof.get('primary_sha256') and not bound:
            record['source_proof_issues'].append({'code':'primary_transport_binding_failed','source_receipt':proof['receipt'],
                'source_sha256':proof['primary_sha256'],'source_proof_status':proof.get('status'),'source_proof_reason':proof.get('reason')})
        if prior.get('status')=='verified_consistent_policy' and not prior_bound:
            record['source_proof_issues'].append({'code':'prior_policy_transport_binding_failed','source_receipt':prior.get('receipt'),
                'source_sha256':prior.get('primary_sha256'),'fiscal_year':year-1})
        def quarantine(section,key,reason,evidence):
            if key in record[section]:
                original=record[section][key]
                record[section][key]=cell(None,'conflict',reason,{'original':original,**evidence})
        def quarantine_concept(concept,period,evidence):
            # Same account ID in CF and IS is not the same source observation.
            metric=cash_concepts.get(concept)
            if metric:quarantine('cash',f'{metric}_{period}','bound_primary_api_component_conflict',evidence)
            for key in financial_CF_concepts.get(concept,set()):
                field=f'{key}_{period}';original=record['financial'].get(field,{})
                selected_ids=set(re.findall(r'(?:ifrs-full|dart|entity[0-9]+)_[A-Za-z0-9_]+',str(original.get('provenance',{}).get('원계정코드',''))))
                if concept in selected_ids:quarantine('financial',field,'bound_primary_api_component_conflict',evidence)
            alias={'ifrs-full_CashFlowsFromUsedInOperatingActivities':'ocf',
                   'ifrs-full_InterestPaidClassifiedAsOperatingActivities':'interest_paid_operating'}.get(concept)
            if alias:quarantine('derived_cash',f'{alias}_{period}_krw','bound_primary_api_component_conflict',evidence)

        record['derived_cash']['positive_ocf_fraction_3y']=cell(None,'unmapped','dependent_cash_period_unverified')
        for lag in range(3):
            y=year-lag;observed=record['cash'][f'interest_paid_operating_{y}']
            state=proof.get('periods',{}).get(str(y),{})
            # Never retain inherited derived values after invalidating a source.
            record['derived_cash'][f'ocf_preinterest_{y}_krw']=cell(None,'unmapped','dependent_operating_interest_basis_unverified')
            record['derived_cash'][f'ocf_asset_ratio_preinterest_{y}']=cell(None,'unmapped','dependent_cash_or_average_assets_unverified')
            total_conflict=(proof.get('reason')=='primary_api_operating_total_conflict'
                            and str(y) in {str(v) for v in proof.get('conflicting_periods',[])})
            component_conflicts=list(state.get('component_api_conflicts',[]))
            if state.get('status')=='primary_api_interest_conflict' and not component_conflicts:
                component_conflicts=['ifrs-full_InterestPaidClassifiedAsOperatingActivities']
            if total_conflict:component_conflicts.append('ifrs-full_CashFlowsFromUsedInOperatingActivities')
            component_conflicts=sorted(set(component_conflicts))
            source_conflict=state.get('status','').startswith('primary_api_') or total_conflict
            if source_conflict:
                evidence={'source_receipt':proof.get('receipt'),'source_sha256':proof.get('primary_sha256'),
                          'fiscal_year':y,'conflicting_concepts':component_conflicts,'source_period_proof':state,
                          'operating_total_conflicts':proof.get('operating_total_conflicts',[])}
                issue_code='bound_primary_api_conflict' if bound else 'untrusted_primary_conflict_evidence'
                record['source_proof_issues'].append({'code':issue_code,**evidence})
                if bound:
                    for concept in component_conflicts:quarantine_concept(concept,y,evidence)
            # Refresh only after routing verified conflicts to their real fields.
            observed=record['cash'][f'interest_paid_operating_{y}']
            if observed['status']=='conflict':
                adjustment={**observed,'value_kind':'unresolved'}
            elif observed['status']=='ready':
                adjustment={**observed,'value_kind':'observed_operating_interest'}
            elif (bound and (lag==0 or prior_bound) and state.get('verified') is True
                  and state.get('status')=='explicit_financing_classification_zero'
                  and state.get('operating_interest_addback')==0):
                adjustment=cell(0,'ready','whole_company_interest_financing_policy_verified',
                    {'source_receipt':proof['receipt'],'source_sha256':proof['primary_sha256'],
                     'prior_receipt':prior.get('receipt'),'prior_source_sha256':prior.get('primary_sha256'),
                     'explicit_policy':proof['explicit_OFS_financing_interest_policy'],
                     'proof_period':state,'original_operating_interest':observed},
                    'proven_no_interest_in_operating_classification_not_observed_cash_zero')
            else:
                adjustment=cell(None,observed['status'],state.get('status','missing_verified_operating_interest_basis'),
                    {'original_operating_interest':observed})
            record['interest_adjustment'][f'operating_interest_adjustment_{y}']=adjustment
            ocf=record['cash'][f'ocf_{y}']
            if adjustment['status']=='ready' and ocf['status']=='ready':
                amount=ocf['value']+adjustment['value']
                record['derived_cash'][f'ocf_preinterest_{y}_krw']=cell(amount,'ready','ocf_plus_source_verified_operating_interest_adjustment',
                    {'ocf':ocf,'interest_adjustment':adjustment},'derived_from_verified_inputs')
                average=record['derived_cash'][f'average_assets_{y}_krw']
                if average['status']=='ready' and average['value']>0:
                    record['derived_cash'][f'ocf_asset_ratio_preinterest_{y}']=cell(amount/average['value'],'ready',
                        'verified_preinterest_ocf_over_verified_average_assets',
                        {'average_assets':average,'ocf_preinterest':record['derived_cash'][f'ocf_preinterest_{y}_krw']},'derived_from_verified_inputs')
        amounts=[record['derived_cash'][f'ocf_preinterest_{year-lag}_krw'] for lag in range(3)]
        if all(x['status']=='ready' for x in amounts):
            record['derived_cash']['positive_ocf_fraction_3y']=cell(sum(x['value']>0 for x in amounts)/3,'ready',
                'three_verified_preinterest_ocf_periods',{'periods':amounts},'derived_from_verified_inputs')
    revision_audits=[]
    for record in records:
        audit=audit_filing_revision(raw,record['corp_code'],year)
        record['filing_revision_audit']=audit
        revision_audits.append(audit)
    write_json(out/'filing_revision_audit_v18.json',revision_audits)
    admitted=apply_employee_admission(raw,records,ROOT/'employee_review_manifest_v19.json')
    records=admitted['records'];employee_admission=admitted['report']
    write_json(out/'employee_admission_report_v19.json',employee_admission)
    per_company_quality={q['corp_code']:q for q in employee_admission.get('quality',[])}
    for record in records:
        co=record['corp_code']
        record['employee_admission_audit_v19']={
            'admission_gate':employee_admission['admission_gate'],
            'panel_effect':employee_admission.get('panel_effect','reviewed_FY2024_OFS_panel'),
            'source_manifest':employee_admission.get('source_manifest'),
            'promotions':[p for p in employee_admission.get('promotions',[]) if p['corp_code']==co],
            'quality':per_company_quality.get(co),
            'integrity_issues':employee_admission.get('integrity_issues',[])}
    if (records and employee_admission.get('integrity_issues')
            and employee_admission.get('panel_effect')!='SKIP_HOLD_NOT_AUTHORIZED'):
        records[0]['source_proof_issues'].append({'code':'employee_admission_integrity_failure',
            'issues':employee_admission['integrity_issues']})
    recovered=apply_source_recovery(raw,records,ROOT/'source_recovery_manifest_v20.json')
    records=recovered['records'];source_recovery=recovered['report']
    write_json(out/'source_recovery_report_v20.json',source_recovery)
    for record in records:
        record['source_recovery_audit_v20']={
            'admission_gate':source_recovery['admission_gate'],
            'contract_scope_sha256':source_recovery.get('contract_scope_sha256'),
            'promotions':[p for p in source_recovery['promotions'] if p['corp_code']==record['corp_code']],
            'integrity_issues':source_recovery['integrity_issues']}
    if records and source_recovery['integrity_issues']:
        records[0]['source_proof_issues'].append({'code':'source_recovery_v20_integrity_failure','issues':source_recovery['integrity_issues']})
    quality=[]
    for r in records:
        for section in SECTIONS:
            for key,v in r[section].items():
                quality.append({'corp_code':r['corp_code'],'fiscal_year':year,'fs_div':scope,
                                'section':section,'field':key,'value':v['value'],'status':v['status'],
                                'reason':v['reason'],'value_kind':v.get('value_kind','unresolved')})
    if hashes(raw)!=before:raise ValueError('Raw source changed during recovery')
    if any(p.suffix.lower() in ('.db','.sqlite','.sqlite3','.duckdb') for p in out.rglob('*')):
        raise ValueError('Recovery stage wrote a forbidden DB file')
    write_json(out/'filter_candidates_v18.json',records)
    write_json(out/'source_hashes_v18.json',before)
    write_csv(out/'field_quality_v18.csv',quality)
    summary={'version':20,'stage':'missing_recovery_no_database','input_companies':base_summary['input_companies'],
             'output_companies':len(records),'company_codes':[r['corp_code'] for r in records],
             'raw_unchanged':True,'raw_files':len(before),'database_created':False,
             'employee_direct_admissions_v19':employee_admission['promotion_count'],
             'source_recovery_admissions_v20':len(source_recovery['promotions']),
             'employee_quality_new_holds_v19':employee_admission.get('new_quality_holds',[]),
             'policy':'No company removal or invented imputation. Original unknown raw fields remain unknown.',
             'latest_total_borrowings_ready':sum(r['financial'][f'total_borrowings_{year}']['status']=='ready' for r in records),
             'employee_ready':{k:sum(r['employee'][k]['status']=='ready' for r in records) for k in records[0]['employee']},
             'cash_basis_all3_ready':sum(all(r['interest_adjustment'][f'operating_interest_adjustment_{year-i}']['status']=='ready' for i in range(3)) for r in records),
             'cash_ratio_ready':{str(year-i):sum(r['derived_cash'][f'ocf_asset_ratio_preinterest_{year-i}']['status']=='ready' for r in records) for i in range(3)}}
    write_json(out/'filter_summary_v18.json',summary)
    return records,summary

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--raw',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--year',type=int,default=2024)
    p.add_argument('--scope',choices=['OFS','CFS'],default='OFS');a=p.parse_args()
    records,summary=extract(a.raw,a.out,a.year,a.scope)
    from readiness_harness_v18 import evaluate
    report=evaluate(a.raw,a.out,year=a.year,scope=a.scope,replay=True)
    print(json.dumps({'filter':summary,'readiness':report['database_gate']},ensure_ascii=False,indent=2))
    if report['database_gate']!='PASS':raise SystemExit(2)

if __name__=='__main__':main()
