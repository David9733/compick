"""Build typed, provenance checked score-v14 cash inputs; never replace v13 history.
No missing-to-zero substitution. Fiscal years other than 2024 are extraction-only.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
from decimal import Decimal, InvalidOperation
import sqlite3
from pathlib import Path
from collection_v15 import validate_payload, CollectionError
from cash_fields_v15 import extract_cash_fields, PERIODS

ROOT = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('compick_filter_inputs_v15', ROOT/'filter/account_filter.py')
_filter = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_filter)


def _load_fs(raw, co, report_year, scope):
    p = raw/'fs'/f'{co}_{report_year}_{scope}.json'
    if not p.exists(): return None, 'missing_annual_report'
    try:
        blob = p.read_bytes(); data = json.loads(blob)
        validate_payload(data, {'endpoint':'fnlttSinglAcntAll.json','params':{'corp_code':co,'bsns_year':str(report_year),'reprt_code':'11011','fs_div':scope}})
        if data.get('status') != '000': return None, 'no_api_data'
        sidecar=p.with_suffix('.request.json')
        if sidecar.exists():
            proof=json.loads(sidecar.read_text())
            req=proof['request']
            if (proof.get('sha256')!=hashlib.sha256(blob).hexdigest() or req.get('endpoint')!='fnlttSinglAcntAll.json'
                or req.get('params')!={'corp_code':co,'bsns_year':str(report_year),'reprt_code':'11011','fs_div':scope}):
                return None, 'request_sidecar_conflict'
        values, _ = _filter.filter_statement(data)
        assets={report_year-r['기간차']:r['값'] for r in values if r['key']=='assets' and r['상태'].startswith('확보')}
        return {'data':data,'assets':assets,'asset_cells':{report_year-r['기간차']:r for r in values if r['key']=='assets'},'sha256':hashlib.sha256(blob).hexdigest(),'receipt':data['list'][0]['rcept_no'],
                'path':str(p),'scope_binding':'request_sidecar' if sidecar.exists() else 'legacy_filename_scope_not_independently_verified'}, 'validated'
    except (ValueError,KeyError,TypeError,CollectionError) as exc:
        return None, 'invalid_annual_metadata'


def _number(raw):
    if raw is None or raw=='':return None
    try:v=Decimal(str(raw))
    except (TypeError,ValueError,InvalidOperation):return None
    return v if v.is_finite() else None


def build_inputs(raw, cash_cells_csv, out, year=2024, scope='OFS', *, write_database=False):
    if scope not in ('OFS','CFS'):raise ValueError('Explicit OFS or CFS scope required')
    if type(year) is not int:raise ValueError('Fiscal year must be integer')
    if type(write_database) is not bool:raise ValueError('write_database must be a boolean')
    if write_database:raise ValueError('DB_CREATION_BLOCKED: missing-data stage never writes a database')
    raw=Path(raw);out=Path(out)
    if out.exists():raise FileExistsError('Input output exists; choose a new directory')
    with Path(cash_cells_csv).open(encoding='utf-8-sig',newline='') as f:
        cells=list(csv.DictReader(f))
    out.mkdir(parents=True)
    firms=[];provenance=[];rejections=[]
    for p in sorted((raw/'fs').glob(f'*_{year}_{scope}.json')):
        co=p.stem.split('_')[0]
        try:
            company=json.loads((raw/'company'/f'{co}.json').read_text())
            validate_payload(company,{'endpoint':'company.json','params':{'corp_code':co}})
        except (OSError,ValueError,CollectionError):
            rejections.append({'corp_code':co,'reason':'company_identity_or_december_year_gate_failed'});continue
        latest,status=_load_fs(raw,co,year,scope)
        if latest is None:
            rejections.append({'corp_code':co,'reason':status});continue
        older,older_status=_load_fs(raw,co,year-1,scope)
        overlaps=[]
        if older:
            for y in sorted(set(latest['assets']) & set(older['assets'])):
                if latest['assets'][y]!=older['assets'][y]:overlaps.append(y)
        opening_status=('quarantined_comparative_conflict' if overlaps else
                        'validated_cross_report_opening' if older and year-3 in older['assets'] else
                        'missing_opening_assets' if older else older_status)
        assets=dict(latest['assets'])
        if opening_status=='validated_cross_report_opening':assets[year-3]=older['assets'][year-3]
        item={'corp_code':co,'fiscal_year':year,'fs_div':scope,'cash_input_version':15,
              'score_engine_year_validated':year==2024,'opening_assets_status':opening_status,
              'comparative_conflict_years':overlaps,'scope_binding':latest['scope_binding'],
              'latest_receipt':latest['receipt'],'latest_raw_sha256':latest['sha256']}
        all_verified=[]
        for lag,col in enumerate(PERIODS):
            y=year-lag;extracted=extract_cash_fields(latest['data']['list'],col);facts={};cell_status={}
            for metric in ('ocf','interest_paid_operating'):
                candidates=[r for r in cells if r.get('corp_code')==co and r.get('fs_div')==scope
                            and str(r.get('fiscal_year'))==str(y) and r.get('metric')==metric]
                fact=extracted[metric];value=None;reason='missing_canonical_cell'
                signatures={json.dumps(r,sort_keys=True) for r in candidates}
                if len(signatures)>1:reason='conflicting_canonical_cells'
                elif candidates:
                    c=candidates[0]
                    try:source_rows=json.loads(c.get('source_rows_json') or '[]')
                    except ValueError:source_rows=[]
                    expected_rows=fact['source_rows']
                    if (c.get('raw_sha256')!=latest['sha256'] or c.get('receipt')!=latest['receipt']
                        or source_rows!=expected_rows):reason='source_provenance_conflict'
                    elif c.get('status')!='matched' or fact['status']!='matched':reason=c.get('status') or 'unverified'
                    elif _number(c.get('value'))!=_number(fact['value']):reason='canonical_raw_value_conflict'
                    elif fact['value'] is not None:value=fact['value'];reason='verified_raw_match'
                facts[metric]=value;cell_status[metric]=reason
                provenance.append({'corp_code':co,'fiscal_year':y,'fs_div':scope,'metric':metric,
                    'status':reason,'value':value,'receipt':latest['receipt'],'raw_sha256':latest['sha256'],
                    'source_rows':fact['source_rows']})
            verified=all(v is not None for v in facts.values())
            all_verified.append(verified)
            adj=facts['ocf']+facts['interest_paid_operating'] if verified else None
            start=assets.get(y-1);end=assets.get(y)
            avg=(start+end)/2 if start is not None and end is not None and start>=0 and end>=0 else None
            ratio=adj/avg if adj is not None and avg is not None and avg>0 else None
            item.update({f'ocf_{y}_krw':facts['ocf'],f'interest_paid_operating_{y}_krw':facts['interest_paid_operating'],
                f'ocf_preinterest_{y}_krw':adj,f'preinterest_basis_verified_{y}':verified,
                f'ocf_asset_ratio_preinterest_{y}':ratio,f'average_assets_{y}_krw':avg,
                f'ocf_status_{y}':cell_status['ocf'],f'interest_paid_operating_status_{y}':cell_status['interest_paid_operating']})
            provenance.append({'corp_code':co,'fiscal_year':y,'fs_div':scope,'metric':'average_assets',
                'value':avg,'status':'validated_latest_comparatives' if avg is not None and lag<2 else
                opening_status if lag==2 else 'missing_assets',
                'ending_value':end,'opening_value':start,'ending_asset_cell':latest['asset_cells'].get(y),
                'opening_asset_cell':older['asset_cells'].get(y-1) if older and lag==2 and opening_status=='validated_cross_report_opening' else latest['asset_cells'].get(y-1),
                'latest_receipt':latest['receipt'],
                'opening_report_receipt':older['receipt'] if older and lag==2 else latest['receipt'],
                'latest_raw_sha256':latest['sha256'],'opening_raw_sha256':older['sha256'] if older and lag==2 else latest['sha256']})
        all3=all(all_verified)
        item['cash_basis_verified_all_3y']=all3
        item['positive_ocf_fraction_3y']=sum(item[f'ocf_preinterest_{year-i}_krw']>0 for i in range(3))/3 if all3 else None
        item['cash_score_admission_status']='score_v14_year_supported' if year==2024 else 'score_engine_year_not_validated_extraction_only'
        firms.append(item)
    fields=list(dict.fromkeys(k for r in firms for k in r))
    with (out/'new_indicator_inputs_v15.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(firms)
    (out/'new_indicator_inputs_v15.json').write_text(json.dumps(firms,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'input_provenance_v15.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'input_rejections_v15.json').write_text(json.dumps(rejections,ensure_ascii=False,indent=2),encoding='utf-8')
    if write_database:
        con=sqlite3.connect(out/'filter_inputs_v15.sqlite')
        try:
            con.execute('CREATE TABLE nf_filter_inputs_v15 (corp_code TEXT NOT NULL, fiscal_year INTEGER NOT NULL, fs_div TEXT NOT NULL, inputs_json TEXT NOT NULL, PRIMARY KEY(corp_code,fiscal_year,fs_div))')
            con.executemany('INSERT INTO nf_filter_inputs_v15 VALUES (?,?,?,?)',[(r['corp_code'],year,scope,json.dumps(r,ensure_ascii=False)) for r in firms]);con.commit()
        finally:con.close()
    summary={'companies':len(firms),'rejected_companies':len(rejections),'target_fiscal_year':year,'fs_div':scope,
        'all_three_year_cash_basis_verified':sum(r['cash_basis_verified_all_3y'] for r in firms),
        'latest_ratio_available':sum(r[f'ocf_asset_ratio_preinterest_{year}'] is not None for r in firms),
        'oldest_ratio_available':sum(r[f'ocf_asset_ratio_preinterest_{year-2}'] is not None for r in firms),
        'opening_assets_conflicts':sum(r['opening_assets_status']=='quarantined_comparative_conflict' for r in firms),
        'score_engine_year_validated':year==2024,'typed_inputs':'new_indicator_inputs_v15.json',
        'table':'nf_filter_inputs_v15' if write_database else None,'database_written':write_database,'missing_policy':'No imputation. API absence is never confirmed zero.',
        'score_warning':None if year==2024 else 'score engine year not validated; extraction only'}
    (out/'input_summary_v15.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    return summary


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--raw',type=Path,required=True);ap.add_argument('--cash-cells',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--year',type=int,default=2024);ap.add_argument('--scope',choices=['OFS','CFS'],default='OFS');ap.add_argument('--no-database',action='store_true');a=ap.parse_args()
    print(json.dumps(build_inputs(a.raw,a.cash_cells,a.out,a.year,a.scope,write_database=False),ensure_ascii=False,indent=2))
