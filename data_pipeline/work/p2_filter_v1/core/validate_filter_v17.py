"""Offline filter stage: raw -> audited CSV/JSON and quality report, without a DB.

All input companies remain in the candidate output, including unavailable and
conflicting records. Unknown facts are never changed to zero or a population mean.
"""
import argparse
from collections import Counter
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from build_inputs_v15 import build_inputs, _filter
from collection_v15 import audit_cache, validate_payload, CollectionError
from cash_fields_v15 import FIELDS

ROOT=Path(__file__).resolve().parent
STATES=('ready','source_unavailable','not_disclosed_in_source','unmapped','conflict')
EMP_FIELDS=('emp_total','emp_regular','emp_contract','tenure_disclosed','salary_disclosed')
EMP_NUMERIC=set(EMP_FIELDS)|{'사업연도','emp_total_부분합','emp_male','emp_female','tenure_calc','salary_calc','원문_직원수','원문_평균근속','원문_1인평균급여','emp_regular_original_v12',
    'tenure_disclosed_original_v12','tenure_derived_v12','tenure_detail_min_v12','tenure_detail_max_v12','tenure_detail_lower_bound_v12','tenure_detail_upper_bound_v12',
    'salary_disclosed_original_basis_v16','salary_disclosed_original_basis_v17','salary_doc_annual_payroll_krw_v17','salary_doc_headcount_v17','salary_doc_average_krw_v17','salary_doc_unit_multiplier_v17','salary_formula_expected_v17','salary_formula_tolerance_v17','salary_formula_expected_v18','salary_formula_tolerance_v18','emp_total_original_v18','salary_disclosed_original_formula_v18'}


def hashes(folder):
    return {str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob('*')) if p.is_file()}


def read_csv(path):
    if not Path(path).exists():return []
    with Path(path).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def write_csv(path,rows,columns=None):
    columns=columns or list(dict.fromkeys(key for row in rows for key in row))
    with Path(path).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader();writer.writerows(rows)


def write_json(path,value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')


def number(value):
    if value is None or value=='':return None
    try:parsed=Decimal(str(value).replace(',',''))
    except InvalidOperation:return None
    if not parsed.is_finite():return None
    return int(parsed) if parsed==parsed.to_integral_value() else float(parsed)


def typed_employee(row):
    result=dict(row)
    for key,value in row.items():
        if key in EMP_NUMERIC:result[key]=number(value)
        elif key.startswith('salary_annual_admissible_'):
            if value in (True,False,None):result[key]=value
            elif str(value).lower() in ('true','false'):result[key]=str(value).lower()=='true'
            elif value=='':result[key]=None
            else:raise ValueError('Invalid employee salary admission boolean')
        elif key.startswith('salary_basis_evidence_') and isinstance(value,str) and value:
            try:result[key]=json.loads(value)
            except ValueError:pass
    return result


def primary_blank_proof(employee,corp_code,key,year,raw_hashes):
    raw_key={'tenure_disclosed':'tenure_doc_raw_value_v17','salary_disclosed':'salary_doc_raw_value_v17'}.get(key)
    if not raw_key or raw_key not in employee:return None
    literal=employee[raw_key]
    if literal is None or str(literal).strip() not in ('','-','－','—'):return None
    receipt=employee.get('salary_doc_receipt_v17')
    sha=employee.get('salary_doc_sha256_v17')
    if (not re.fullmatch(r'\d{14}',str(receipt)) or not re.fullmatch(r'[a-f0-9]{64}',str(sha))
        or employee.get('api_rcept_no_v15')!=receipt or employee.get('salary_doc_corp_code_v17')!=corp_code
        or employee.get('salary_doc_base_date_v17')!=f'{year}-12-31'
        or employee.get('employee_provenance_validation_v15')!='metadata_checked'):return None
    matching=[path for path,digest in raw_hashes.items() if path.startswith(f'document/{receipt}/') and digest==sha]
    if not matching:return None
    return {'literal_source_cell':literal,'source_field':raw_key,'document_receipt':receipt,'document_sha256':sha,'raw_document_files':matching}


def companies(raw,year,scope):
    found=set()
    for folder,pattern in [('fs',f'*_{year}_{scope}.json'),('emp',f'*_{year}.json'),('company','*.json')]:
        for path in (raw/folder).glob(pattern):
            co=path.stem.split('_')[0]
            if re.fullmatch(r'\d{8}',co):found.add(co)
    return sorted(found)


def source_state(raw,co,year,scope):
    path=raw/'fs'/f'{co}_{year}_{scope}.json'
    if not path.exists():return 'source_unavailable','missing_financial_response'
    try:payload=json.loads(path.read_text())
    except (ValueError,OSError):return 'conflict','invalid_financial_json'
    try:
        validate_payload(payload,{'endpoint':'fnlttSinglAcntAll.json','params':{'corp_code':co,'bsns_year':str(year),'reprt_code':'11011','fs_div':scope}})
    except (CollectionError,ValueError,TypeError,KeyError) as error:return 'conflict','financial_metadata_conflict: '+str(error)
    if payload.get('status')=='013':return 'source_unavailable','api_no_data'
    return 'unmapped','no_verified_mapping'


def classify(value,reason,default='unmapped'):
    reason=str(reason or '')
    if any(token in reason.lower() for token in ('conflict','quarantin','invalid','ambiguous','rejected','격리','불일치','검토','미확인','부분확보','검증 실패','검증실패','충돌')):return 'conflict'
    if value is not None:return 'ready'
    if 'explicit_blank_in_verified_source' in reason:return 'not_disclosed_in_source'
    if any(token in reason.lower() for token in ('source_unavailable','no_api_data','api_no_data','미수집','missing_annual_report','missing_financial_response','missing_employee_response')):return 'source_unavailable'
    return default


def derived_reason(record,key,year,fallback):
    if record.get(key) is not None:return 'verified_derived_input'
    reasons=[]
    for lag in range(3):
        y=year-lag
        if key not in ('positive_ocf_fraction_3y',f'ocf_{y}_krw',f'interest_paid_operating_{y}_krw',f'ocf_preinterest_{y}_krw',f'average_assets_{y}_krw',f'ocf_asset_ratio_preinterest_{y}'):
            continue
        if key==f'ocf_{y}_krw':return record.get(f'ocf_status_{y}') or fallback
        if key==f'interest_paid_operating_{y}_krw':return record.get(f'interest_paid_operating_status_{y}') or fallback
        needs_cash=key in ('positive_ocf_fraction_3y',f'ocf_preinterest_{y}_krw',f'ocf_asset_ratio_preinterest_{y}')
        if needs_cash:
            for metric in ('ocf','interest_paid_operating'):
                if record.get(f'{metric}_{y}_krw') is None:
                    reasons.append(f"{metric}_{y}: "+str(record.get(f'{metric}_status_{y}',fallback)))
        if key in (f'average_assets_{y}_krw',f'ocf_asset_ratio_preinterest_{y}') and record.get(f'average_assets_{y}_krw') is None:
            reasons.append(str(record.get('opening_assets_status') or 'missing_assets') if lag==2 else 'missing_assets')
        if key==f'ocf_asset_ratio_preinterest_{y}' and record.get(f'average_assets_{y}_krw') is not None and record[f'average_assets_{y}_krw']<=0:
            reasons.append('invalid_nonpositive_ratio_denominator')
    return '; '.join(dict.fromkeys(reasons)) or fallback


def validate(raw,out,year=2024,scope='OFS'):
    raw=Path(raw).resolve();out=Path(out).resolve()
    if type(year) is not int:raise ValueError('Fiscal year must be an integer')
    if scope not in ('OFS','CFS'):raise ValueError('Explicit OFS or CFS scope required')
    if not (raw/'fs').is_dir():raise ValueError('raw/fs directory is required')
    if out.exists() or out==raw or raw in out.parents or out in raw.parents:raise ValueError('Choose a new output directory outside raw')
    before=hashes(raw);codes=companies(raw,year,scope)
    if not codes:raise ValueError('No input companies found')
    out.mkdir(parents=True)
    def command(*args):subprocess.run([sys.executable,*map(str,args)],check=True)
    command(ROOT/'filter/build_db.py','--raw',raw/'fs','--out',out/'accounts','--prefer',scope,'--strict-prefer','--quarantine-invalid-reports','--strict-source-metadata')
    command(ROOT/'filter/build_nonfin.py','--raw',raw,'--year',year,'--out',out/'employees')
    # Fresh parser applies source-backed employee salary guards before CSV output.
    employee_rows=[typed_employee(row) for row in read_csv(out/'employees/nf_employee.csv')]
    employee={str(r['corp_code']):r for r in employee_rows}
    if len(employee)!=len(employee_rows):raise ValueError('Duplicate employee company rows')
    write_json(out/'employees/nf_employee_v17.json',employee_rows)
    cash_summary=audit_cache(raw,out/'cash',year,scope)
    cash_path=out/'cash/canonical_cash_cells_v15.csv'
    if not cash_path.exists():write_csv(cash_path,[],['corp_code','fiscal_year','fs_div','metric','value','status'])
    derived_summary=build_inputs(raw,cash_path,out/'inputs',year,scope,write_database=False)
    inputs={r['corp_code']:r for r in json.loads((out/'inputs/new_indicator_inputs_v15.json').read_text())}
    rejections={r['corp_code']:r['reason'] for r in json.loads((out/'inputs/input_rejections_v15.json').read_text())}
    financial={}
    for row in read_csv(out/'accounts/fs_long.csv'):
        if row.get('보고서연도')==str(year) and row.get('fs_div')==scope:
            key=(row['corp_code'],f"{row['key']}_{row['값연도']}")
            if key in financial and financial[key]!=row:raise ValueError('Duplicate financial canonical cell')
            financial[key]=row
    cash={(r['corp_code'],f"{r['metric']}_{r['fiscal_year']}"):r for r in read_csv(cash_path)}
    account_keys=list(dict.fromkeys(r['key'] for r in _filter.load_map()))
    records=[];quality=[]
    def cell(co,section,key,value,reason,default='unmapped',provenance=None):
        state=classify(value,reason,default)
        if state!='ready':value=None
        result={'value':value,'status':state,'reason':str(reason),'provenance':provenance or {}}
        quality.append({'corp_code':co,'fiscal_year':year,'fs_div':scope,'section':section,'field':key,'value':value,'status':state,'reason':str(reason)})
        return result
    for co in codes:
        financial_default,financial_reason=source_state(raw,co,year,scope)
        default,source_reason=financial_default,financial_reason
        if co in rejections:default='conflict';source_reason=rejections[co]
        record={'corp_code':co,'fiscal_year':year,'fs_div':scope,'financial':{},'cash':{},'employee':{},'derived_cash':{}}
        for lag in range(3):
            for key in account_keys:
                field=f'{key}_{year-lag}';row=financial.get((co,field),{})
                value=number(row.get('값'));reason=row.get('상태') or financial_reason
                if financial_default in ('conflict','source_unavailable'):value=None;reason=financial_reason
                provenance={k:v for k,v in row.items() if k not in ('corp_code','보고서연도','값연도','fs_div','key','값','상태') and v not in ('',None)}
                source_file=f'fs/{co}_{year}_{scope}.json'
                if source_file in before:provenance.update(source_file=source_file,raw_sha256=before[source_file])
                provenance['scope_binding']='immutable_request_sidecar' if (raw/source_file).with_suffix('.request.json').exists() else 'legacy_filename_scope_not_independently_reconstructed'
                record['financial'][field]=cell(co,'financial',field,value,reason,financial_default,provenance)
            for key in FIELDS:
                field=f'{key}_{year-lag}';row=cash.get((co,field),{})
                record['cash'][field]=cell(co,'cash',field,number(row.get('value')),row.get('status') or source_reason,default,{k:row.get(k) for k in ('receipt','raw_sha256','source_rows_json','classification','transform') if row.get(k) not in ('',None)})
        emp=employee.get(co,{})
        for key in EMP_FIELDS:
            value=number(emp.get(key));reason=emp.get(key+'_상태') or ('확보' if value is not None else 'employee_field_unavailable')
            if key=='salary_disclosed':reason=emp.get('salary_상태') or reason
            if key=='tenure_disclosed':reason=emp.get('tenure_상태') or reason
            if key=='emp_regular' and str(emp.get('regular_validation_v12','')).startswith('quarantined'):reason=emp['regular_validation_v12']
            if key=='salary_disclosed' and str(emp.get('salary_annual_admissible_v16')).lower()=='false':
                if value is not None or str(emp.get('salary_semantics_action_v17','')).startswith('quarantine_') or str(emp.get('employee_provenance_validation_v15','')).startswith('quarantined_'):
                    reason='quarantined_salary_basis: '+str(reason)
            if key=='salary_disclosed' and emp.get('salary_semantics_basis_v17')=='period_unverified_without_matching_primary' and not str(emp.get('employee_provenance_validation_v15','')).startswith('quarantined_'):
                reason='source_unavailable_missing_primary_salary_period_evidence'
            if emp.get('원문_집계대조_v17')=='complete_API_document_total_conflict':
                reason='conflict_employee_API_document_aggregate: '+str(reason)
            total_flags={k:emp.get(k) for k in ('employee_doc_company_total_validation_v17','api_company_total_validation_v17') if emp.get(k)=='conflicting_multiple_totals'}
            if total_flags or str(emp.get('employee_provenance_validation_v15','')).startswith('quarantined_'):
                reason='conflict_employee_source_validation: '+json.dumps(total_flags,ensure_ascii=False)+'; '+str(emp.get('employee_provenance_issues_v15') or reason)
            if not emp:reason='missing_employee_response'
            elif str(emp.get('api_status'))=='013':reason='api_no_data'
            provenance={k:emp[k] for k in ('api_rcept_no_v15','employee_raw_sha256_v15','원문_rcept_no_v15','원문_sha256_v15') if emp.get(k)}
            blank=primary_blank_proof(emp,co,key,year,before) if value is None else None
            if blank and classify(value,reason)!='conflict':
                provenance.update(blank);reason='explicit_blank_in_verified_source: '+str(reason)
            record['employee'][key]=cell(co,'employee',key,value,reason,'source_unavailable' if str(emp.get('api_status'))=='013' else 'unmapped',provenance)
        record['employee_source_record']=emp
        expected_derived=['positive_ocf_fraction_3y']+[field.format(y=year-lag) for lag in range(3) for field in ('ocf_{y}_krw','interest_paid_operating_{y}_krw','ocf_preinterest_{y}_krw','average_assets_{y}_krw','ocf_asset_ratio_preinterest_{y}')]
        for key in expected_derived:
            value=inputs.get(co,{}).get(key)
            reason=derived_reason(inputs.get(co,{}),key,year,rejections.get(co,'missing_required_verified_input'))
            record['derived_cash'][key]=cell(co,'derived_cash',key,value,reason,default)
        record['derived_cash_source_record']=inputs.get(co,{'status':default,'reason':source_reason})
        records.append(record)
    if [r['corp_code'] for r in records]!=codes:raise ValueError('Company preservation check failed')
    if hashes(raw)!=before:raise ValueError('Raw files changed during filter validation')
    databases=[str(p.relative_to(out)) for p in out.rglob('*') if p.suffix.lower() in ('.duckdb','.sqlite','.sqlite3','.db')]
    if databases:raise ValueError('Pure filter stage must never write database files: '+str(databases))
    write_json(out/'filter_candidates_v17.json',records)
    write_json(out/'source_hashes_v17.json',before)
    write_csv(out/'field_quality_v17.csv',quality)
    counts=Counter(r['status'] for r in quality)
    summary={'filter_version':17,'stage':'filter_only_no_database','database_written':False,'input_companies':len(codes),'output_companies':len(records),'company_codes':codes,'companies_preserved':True,'raw_file_count':len(before),'raw_unchanged':True,'source_hash_manifest':'source_hashes_v17.json','active_account_map':_filter.MAP_PATH.name,'financial_account_keys':len(account_keys),'quality_counts':{state:counts[state] for state in STATES},'quality_state_definitions':{'ready':'Verified mapped value, including explicitly reported zero','source_unavailable':'API no-data response or required source not collected; no claim about corporate disclosure','not_disclosed_in_source':'A literal blank or dash in an identity/receipt/hash-verified primary source cell','unmapped':'Available source has not yielded a verified canonical value; source review required','conflict':'Invalid, conflicting or quarantined fact; original evidence retained'},'quality_cells':len(quality),'cash':cash_summary,'derived_cash':derived_summary,'historical_nonfinancial':None,'live_api_calls':0,'policy':'All companies retained. Non-ready facts stay null with a reason; no automatic imputation, score calculation, selection or database promotion.'}
    write_json(out/'filter_quality_report_v17.json',summary)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw',type=Path,required=True);parser.add_argument('--year',type=int,default=2024)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--scope',choices=('OFS','CFS'),default='OFS')
    args=parser.parse_args()
    try:print(json.dumps(validate(args.raw,args.out,args.year,args.scope),ensure_ascii=False,indent=2))
    except (ValueError,FileExistsError) as error:parser.exit(2,str(error)+'\n')


if __name__=='__main__':main()
