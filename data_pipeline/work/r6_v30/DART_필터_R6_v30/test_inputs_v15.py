"""Synthetic integration tests for cash/source/opening-asset admission."""
import csv
import hashlib
import json
import sqlite3
import pytest
from build_inputs_v15 import build_inputs
from collection_v15 import audit_cache

CO='00000001'


def setup_raw(tmp_path, year=2024, older=True, conflict=False, missing_paid=False, paid=0):
    raw=tmp_path/'raw';(raw/'fs').mkdir(parents=True);(raw/'company').mkdir()
    (raw/'company'/f'{CO}.json').write_text(json.dumps({'status':'000','corp_code':CO,'corp_cls':'K','acc_mt':'12'}))
    def report(y, assets):
        rows=[]
        for sj,name,aid,vals in [('BS','자산총계','ifrs-full_Assets',assets),
            ('CF','영업활동현금흐름','ifrs-full_CashFlowsFromUsedInOperatingActivities',[40,30,20]),
            ('CF','영업활동으로분류된이자지급','ifrs-full_InterestPaidClassifiedAsOperatingActivities',[paid,paid,paid])]:
            if missing_paid and sj=='CF' and 'InterestPaid' in aid:continue
            r={'corp_code':CO,'bsns_year':str(y),'reprt_code':'11011','currency':'KRW','rcept_no':f'{y+1}0301000001','sj_div':sj,'account_nm':name,'account_id':aid,'ord':str(len(rows)+1)}
            r.update(dict(zip(('thstrm_amount','frmtrm_amount','bfefrmtrm_amount'),map(str,vals))))
            rows.append(r)
        (raw/'fs'/f'{CO}_{y}_OFS.json').write_text(json.dumps({'status':'000','list':rows}))
    report(year,[400,300,200])
    if older:report(year-1,[301 if conflict else 300,200,100])
    audit=tmp_path/'audit';audit_cache(raw,audit,year=year)
    return raw,audit/'canonical_cash_cells_v15.csv'


def load_inputs(path):return json.loads((path/'new_indicator_inputs_v15.json').read_text())[0]


def test_complete_cash_and_opening_assets(tmp_path):
    raw,cash=setup_raw(tmp_path);out=tmp_path/'inputs';summary=build_inputs(raw,cash,out)
    r=load_inputs(out)
    assert r['cash_basis_verified_all_3y'] is True
    assert r['interest_paid_operating_2024_krw']==0
    assert r['positive_ocf_fraction_3y']==1
    assert r['ocf_asset_ratio_preinterest_2024']==pytest.approx(40/350)
    assert r['ocf_asset_ratio_preinterest_2022']==pytest.approx(20/150)
    assert summary['oldest_ratio_available']==1
    con=sqlite3.connect(out/'filter_inputs_v15.sqlite')
    assert con.execute('SELECT COUNT(*) FROM nf_filter_inputs_v15').fetchone()[0]==1
    assert json.loads(con.execute('SELECT inputs_json FROM nf_filter_inputs_v15').fetchone()[0])['cash_basis_verified_all_3y'] is True
    con.close()


def test_one_report_gap_does_not_destroy_frequency(tmp_path):
    raw,cash=setup_raw(tmp_path,older=False);out=tmp_path/'inputs';build_inputs(raw,cash,out)
    r=load_inputs(out)
    assert r['ocf_asset_ratio_preinterest_2022'] is None
    assert r['positive_ocf_fraction_3y']==1
    assert r['ocf_asset_ratio_preinterest_2024']==pytest.approx(40/350)
    assert r['opening_assets_status']=='missing_annual_report'


def test_conflicting_comparatives_quarantine_cross_report_opening(tmp_path):
    raw,cash=setup_raw(tmp_path,conflict=True);out=tmp_path/'inputs';build_inputs(raw,cash,out)
    r=load_inputs(out)
    assert r['comparative_conflict_years']==[2023]
    assert r['opening_assets_status']=='quarantined_comparative_conflict'
    assert r['ocf_asset_ratio_preinterest_2022'] is None
    assert r['ocf_asset_ratio_preinterest_2024']==pytest.approx(40/350)
    assert r['positive_ocf_fraction_3y']==1


def test_explicit_zero_is_verified_but_absent_line_is_not_zero(tmp_path):
    raw,cash=setup_raw(tmp_path,missing_paid=True);out=tmp_path/'inputs';build_inputs(raw,cash,out)
    r=load_inputs(out)
    assert r['interest_paid_operating_2024_krw'] is None
    assert r['cash_basis_verified_all_3y'] is False
    assert r['positive_ocf_fraction_3y'] is None
    assert r['ocf_asset_ratio_preinterest_2024'] is None


def test_tampered_canonical_value_cannot_override_raw(tmp_path):
    raw,cash=setup_raw(tmp_path)
    with cash.open(encoding='utf-8-sig') as f:reader=csv.DictReader(f);fields=reader.fieldnames;cells=list(reader)
    for c in cells:
        if c['metric']=='ocf' and c['fiscal_year']=='2024':c['value']='99999'
    with cash.open('w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fields);w.writeheader();w.writerows(cells)
    out=tmp_path/'inputs';build_inputs(raw,cash,out);r=load_inputs(out)
    assert r['ocf_2024_krw'] is None
    assert r['ocf_status_2024']=='canonical_raw_value_conflict'


def test_new_year_is_extraction_only_not_validated_score_year(tmp_path):
    raw,cash=setup_raw(tmp_path,year=2025);out=tmp_path/'inputs';summary=build_inputs(raw,cash,out,year=2025)
    r=load_inputs(out)
    assert r['score_engine_year_validated'] is False
    assert summary['score_warning']=='score engine year not validated; extraction only'
    assert r['ocf_asset_ratio_preinterest_2025'] is not None


def test_cross_scope_opening_report_rejected(tmp_path):
    raw,cash=setup_raw(tmp_path)
    p=raw/'fs'/f'{CO}_2023_OFS.json';j=json.loads(p.read_text())
    for row in j['list']:row['fs_div']='CFS'
    p.write_text(json.dumps(j))
    out=tmp_path/'inputs';build_inputs(raw,cash,out);r=load_inputs(out)
    assert r['ocf_asset_ratio_preinterest_2022'] is None
    assert r['opening_assets_status']=='invalid_annual_metadata'


def test_existing_output_refused(tmp_path):
    raw,cash=setup_raw(tmp_path);out=tmp_path/'inputs';out.mkdir()
    with pytest.raises(FileExistsError):build_inputs(raw,cash,out)


def test_zero_average_assets_never_divides_but_cash_frequency_stays_valid(tmp_path):
    raw,cash=setup_raw(tmp_path,older=False)
    p=raw/'fs'/f'{CO}_2024_OFS.json';j=json.loads(p.read_text())
    for row in j['list']:
        if row['account_id']=='ifrs-full_Assets':
            for col in ('thstrm_amount','frmtrm_amount','bfefrmtrm_amount'):row[col]='0'
    p.write_text(json.dumps(j))
    # Re-audit the changed raw, rather than letting stale provenance pass.
    audit=tmp_path/'new_audit';audit_cache(raw,audit)
    out=tmp_path/'inputs';build_inputs(raw,audit/'canonical_cash_cells_v15.csv',out);r=load_inputs(out)
    assert r['average_assets_2024_krw']==0
    assert r['ocf_asset_ratio_preinterest_2024'] is None
    assert r['positive_ocf_fraction_3y']==1
