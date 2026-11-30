"""Filter-only admission: preserve companies and never construct database files."""
import csv
import json
from pathlib import Path
import pytest
from build_inputs_v15 import build_inputs
from test_inputs_v15 import setup_raw
from validate_filter_v17 import validate, hashes, classify, typed_employee, primary_blank_proof, derived_reason, ROOT


def test_optional_builder_database_disabled_without_opening_sqlite(tmp_path,monkeypatch):
    raw,cash=setup_raw(tmp_path)
    def forbidden(*args,**kwargs):raise AssertionError('SQLite connections forbidden in pure stage')
    monkeypatch.setattr('build_inputs_v15.sqlite3.connect',forbidden)
    result=build_inputs(raw,cash,tmp_path/'inputs',write_database=False)
    assert result['database_written'] is False and result['table'] is None
    assert not list((tmp_path/'inputs').glob('*.sqlite'))
    assert json.loads((tmp_path/'inputs/new_indicator_inputs_v15.json').read_text())[0]['cash_basis_verified_all_3y'] is True


def test_filter_has_no_database_and_preserves_null_and_zero(tmp_path,monkeypatch):
    raw,_=setup_raw(tmp_path,paid=0);before=hashes(raw)
    monkeypatch.setattr('build_inputs_v15.sqlite3.connect',lambda *args,**kwargs:pytest.fail('No SQLite connection permitted'))
    result=validate(raw,tmp_path/'filter')
    assert result['stage']=='filter_only_no_database' and result['database_written'] is False
    assert result['input_companies']==result['output_companies']==1
    assert before==hashes(raw)
    assert not [p for p in (tmp_path/'filter').rglob('*') if p.suffix in ('.db','.sqlite','.duckdb')]
    records=json.loads((tmp_path/'filter/filter_candidates_v17.json').read_text())
    assert records[0]['corp_code']=='00000001'
    assert records[0]['cash']['interest_paid_operating_2024']['value']==0
    assert records[0]['cash']['interest_paid_operating_2024']['status']=='ready'
    assert records[0]['employee']['salary_disclosed']['value'] is None
    assert records[0]['employee']['salary_disclosed']['status']=='source_unavailable'


def test_missing_company_response_does_not_remove_company(tmp_path):
    raw,_=setup_raw(tmp_path,missing_paid=True)
    (raw/'company/00000001.json').unlink()
    result=validate(raw,tmp_path/'filter')
    assert result['input_companies']==result['output_companies']==1
    records=json.loads((tmp_path/'filter/filter_candidates_v17.json').read_text())
    assert records[0]['cash']['interest_paid_operating_2024']['value'] is None
    assert records[0]['derived_cash']['positive_ocf_fraction_3y']['value'] is None
    assert records[0]['financial']['assets_2024']['value']==400
    assert records[0]['financial']['assets_2024']['status']=='ready'
    assert result['derived_cash']['rejected_companies']==1


def test_financial_metadata_conflict_retains_company_as_conflict(tmp_path):
    raw,_=setup_raw(tmp_path)
    p=raw/'fs/00000001_2024_OFS.json';payload=json.loads(p.read_text())
    for row in payload['list']:row['corp_code']='99999999'
    p.write_text(json.dumps(payload))
    result=validate(raw,tmp_path/'filter')
    assert result['input_companies']==result['output_companies']==1
    record=json.loads((tmp_path/'filter/filter_candidates_v17.json').read_text())[0]
    assert record['financial']['assets_2024']['value'] is None
    assert record['financial']['assets_2024']['status']=='conflict'


@pytest.mark.parametrize('missing',['corp_code','bsns_year','reprt_code','currency','rcept_no'])
def test_financial_missing_required_metadata_cannot_be_promoted_ready(tmp_path,missing):
    raw,_=setup_raw(tmp_path)
    path=raw/'fs/00000001_2024_OFS.json';payload=json.loads(path.read_text())
    for row in payload['list']:row.pop(missing,None)
    path.write_text(json.dumps(payload))
    validate(raw,tmp_path/'filter')
    record=json.loads((tmp_path/'filter/filter_candidates_v17.json').read_text())[0]
    assert record['financial']['assets_2024']['value'] is None
    assert record['financial']['assets_2024']['status']=='conflict'
    assert 'financial_metadata_conflict' in record['financial']['assets_2024']['reason']


def test_api_no_data_company_is_retained_without_claiming_company_non_disclosure(tmp_path):
    raw,_=setup_raw(tmp_path)
    for path in (raw/'fs').glob('*.json'):path.write_text(json.dumps({'status':'013','message':'No data'}))
    result=validate(raw,tmp_path/'filter')
    record=json.loads((tmp_path/'filter/filter_candidates_v17.json').read_text())[0]
    assert record['financial']['assets_2024']['value'] is None
    assert record['financial']['assets_2024']['status']=='source_unavailable'
    assert result['input_companies']==result['output_companies']==1


@pytest.mark.parametrize('value,reason,expected',[(0,'확보','ready'),(None,'unmapped','unmapped'),(None,'api_no_data','source_unavailable'),(500,'quarantined_value','conflict'),(None,'classification_conflict','conflict'),(None,'explicit_blank_in_verified_source','not_disclosed_in_source'),(None,'해당없음(매출 공시 없음)','unmapped')])
def test_quality_states_separate_absence_from_conflict(value,reason,expected):
    assert classify(value,reason)==expected


def test_employee_json_boolean_and_identifier_are_typed_without_truthiness():
    row=typed_employee({'corp_code':'00000001','api_status':'000','salary_annual_admissible_v16':'False','salary_disclosed':'','salary_disclosed_original_basis_v17':'116000000','salary_basis_evidence_v16':'{"receipt":"20250417000106"}'})
    assert row['corp_code']=='00000001' and row['api_status']=='000'
    assert row['salary_annual_admissible_v16'] is False and row['salary_disclosed'] is None
    assert row['salary_disclosed_original_basis_v17']==116000000
    assert row['salary_basis_evidence_v16']['receipt']=='20250417000106'


def test_blank_requires_literal_and_matching_primary_document_hash():
    receipt='20250301000001';sha='a'*64
    row={'tenure_doc_raw_value_v17':'-','salary_doc_receipt_v17':receipt,'salary_doc_sha256_v17':sha,
        'api_rcept_no_v15':receipt,'salary_doc_corp_code_v17':'00000001','salary_doc_base_date_v17':'2024-12-31',
        'employee_provenance_validation_v15':'metadata_checked'}
    proofs={f'document/{receipt}/original.xml':sha}
    assert primary_blank_proof(row,'00000001','tenure_disclosed',2024,proofs)['literal_source_cell']=='-'
    assert primary_blank_proof(row,'00000001','tenure_disclosed',2024,{}) is None
    assert primary_blank_proof({**row,'tenure_doc_raw_value_v17':'미기재'},'00000001','tenure_disclosed',2024,proofs) is None
    assert primary_blank_proof({**row,'api_rcept_no_v15':'20250301000002'},'00000001','tenure_disclosed',2024,proofs) is None


@pytest.mark.parametrize('flag,value',[('원문_집계대조_v17','complete_API_document_total_conflict'),('employee_doc_company_total_validation_v17','conflicting_multiple_totals'),('api_company_total_validation_v17','conflicting_multiple_totals'),('employee_provenance_validation_v15','quarantined_source_mismatch')])
def test_employee_aggregate_conflict_never_becomes_unmapped_or_ready(tmp_path,monkeypatch,flag,value):
    import validate_filter_v17 as stage
    raw,_=setup_raw(tmp_path)
    actual_reader=stage.read_csv
    source={'corp_code':'00000001','사업연도':'2024','api_status':'000','emp_total':'202','emp_regular':'200','emp_contract':'1',
        'salary_disclosed':'','tenure_disclosed':'','salary_상태':'확인 안 됨','tenure_상태':'확인 안 됨',
        flag:value,'원문_1인평균급여':'59000000'}
    def parsed(path):return [source] if Path(path).name=='nf_employee.csv' else actual_reader(path)
    monkeypatch.setattr(stage,'read_csv',parsed)
    validate(raw,tmp_path/'filter')
    record=json.loads((tmp_path/'filter/filter_candidates_v17.json').read_text())[0]
    assert all(cell['status']=='conflict' and cell['value'] is None for cell in record['employee'].values())
    assert record['employee_source_record']['emp_total']==202
    assert record['employee_source_record']['원문_1인평균급여']==59000000


def test_salary_without_primary_is_source_unavailable_not_a_conflict(tmp_path):
    raw,_=setup_raw(tmp_path);(raw/'emp').mkdir()
    employee={'corp_code':'00000001','rcept_no':'20250301000001','stlm_dt':'2024-12-31','sexdstn':'합계','fo_bbm':'전체',
        'sm':'10','rgllbr_co':'10','cnttk_co':'0','jan_salary_am':'70000000','avrg_cnwk_sdytrn':'2'}
    (raw/'emp/00000001_2024.json').write_text(json.dumps({'status':'000','list':[employee]}))
    validate(raw,tmp_path/'filter')
    record=json.loads((tmp_path/'filter/filter_candidates_v17.json').read_text())[0]
    salary=record['employee']['salary_disclosed']
    assert salary['value'] is None and salary['status']=='source_unavailable'
    assert salary['reason']=='source_unavailable_missing_primary_salary_period_evidence'
    assert record['employee_source_record']['salary_disclosed_original_basis_v17']==70000000
    assert record['employee_source_record']['salary_annual_admissible_v17'] is False


def test_existing_output_refused_without_changes(tmp_path):
    raw,_=setup_raw(tmp_path);out=tmp_path/'existing';out.mkdir();(out/'keep.txt').write_text('keep')
    with pytest.raises(ValueError,match='new output'):validate(raw,out)
    assert (out/'keep.txt').read_text()=='keep'


def test_opening_asset_conflict_does_not_remove_valid_latest_average(tmp_path):
    raw,_=setup_raw(tmp_path,conflict=True)
    validate(raw,tmp_path/'filter')
    row=json.loads((tmp_path/'filter/filter_candidates_v17.json').read_text())[0]
    assert row['derived_cash']['average_assets_2024_krw']['value']==350
    assert row['derived_cash']['average_assets_2024_krw']['status']=='ready'
    assert row['derived_cash']['average_assets_2022_krw']['value'] is None
    assert row['derived_cash']['average_assets_2022_krw']['status']=='conflict'


def test_missing_opening_report_is_source_unavailable_not_alias_failure(tmp_path):
    raw,_=setup_raw(tmp_path,older=False)
    validate(raw,tmp_path/'filter')
    record=json.loads((tmp_path/'filter/filter_candidates_v17.json').read_text())[0]
    for key in ('average_assets_2022_krw','ocf_asset_ratio_preinterest_2022'):
        assert record['derived_cash'][key]['value'] is None
        assert record['derived_cash'][key]['status']=='source_unavailable'
        assert 'missing_annual_report' in record['derived_cash'][key]['reason']
    assert record['derived_cash']['positive_ocf_fraction_3y']['value']==1


def test_derived_missing_canonical_status_is_preserved():
    record={'ocf_2024_krw':5,'interest_paid_operating_2024_krw':None,'interest_paid_operating_status_2024':'source_provenance_conflict'}
    reason=derived_reason(record,'ocf_preinterest_2024_krw',2024,'missing_required_verified_input')
    assert reason=='interest_paid_operating_2024: source_provenance_conflict'
    assert classify(None,reason)=='conflict'


def test_bundled49_all_companies_preserved_without_database_or_legacy_copy(tmp_path):
    result=validate(ROOT/'data/sample49_raw',tmp_path/'all49')
    assert result['input_companies']==result['output_companies']==49
    assert result['historical_nonfinancial'] is None
    records=json.loads((tmp_path/'all49/filter_candidates_v17.json').read_text())
    assert len({r['corp_code'] for r in records})==49
    assert all(len(r['derived_cash'])==16 for r in records)
    assert result['active_account_map']=='account_synonyms_v10.csv'
    assert result['financial_account_keys']==48
    assert all(len(r['financial'])==48*3 for r in records)
    assert all('trade_and_other_receivables_2024' in r['financial'] and 'trade_and_other_payables_2024' in r['financial'] for r in records)
    assert not list((tmp_path/'all49').rglob('*.sqlite'))
    assert not list((tmp_path/'all49').rglob('*.duckdb'))
    assert sum(result['quality_counts'].values())==result['quality_cells']
