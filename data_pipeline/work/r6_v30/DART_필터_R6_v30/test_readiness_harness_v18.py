"""Actual-corpus regressions and deliberate error injection, never a DB fixture."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import pytest
from pipeline_v18 import extract
from readiness_harness_v18 import evaluate, decide_database_gate, require_database_readiness

ROOT=Path(__file__).parent
RAW=ROOT/'data/sample49_raw'

@pytest.fixture(scope='module')
def baseline(tmp_path_factory):
    out=tmp_path_factory.mktemp('real-corpus')/'result'
    records,summary=extract(RAW,out)
    return records,out

def copy_candidate(baseline,destination,mutate):
    records,out=baseline;destination.mkdir()
    changed=deepcopy(records);mutate(changed)
    (destination/'filter_candidates_v18.json').write_text(json.dumps(changed,ensure_ascii=False))
    (destination/'source_hashes_v18.json').write_bytes((out/'source_hashes_v18.json').read_bytes())
    return destination

def target(rows,co):return next(r for r in rows if r['corp_code']==co)

def salary_zero(rows):target(rows,'01090471')['employee']['salary_disclosed'].update(value=0,status='ready')
def salary_mean(rows):target(rows,'01090471')['employee']['salary_disclosed'].update(value=60_000_000,status='ready')
def monthly_times12(rows):target(rows,'01207901')['employee']['salary_disclosed'].update(value=5_632_000*12,status='ready')
def arithmetic_cash_zero(rows):
    # FY2023 now has a reviewed explicit later-filing zero. Inject into FY2022,
    # which remains genuinely unverified; assert the mutation is not a no-op.
    c=target(rows,'00763701')['interest_adjustment']['operating_interest_adjustment_2022']
    assert c['value'] is None and c['status']!='ready'
    c.update(value=0,status='ready')
def misreport_source_blank(rows):target(rows,'00139083')['employee']['tenure_disclosed'].update(status='unmapped',reason='parse_failure')

@pytest.mark.parametrize('mutation,expected',[
    (lambda r:r.pop(),'company_population_changed'),
    (lambda r:r.append(deepcopy(r[0])),'company_population_changed'),
    (lambda r:r[0].update(fs_div='CFS'),'scope_period_mismatch'),
    (lambda r:r[0].update(fiscal_year=2023),'scope_period_mismatch'),
    (salary_zero,'canonical_value_mismatch'),(salary_mean,'canonical_value_mismatch'),
    (monthly_times12,'known_source_regression'),(arithmetic_cash_zero,'canonical_value_mismatch'),
    (misreport_source_blank,'known_source_regression'),
])
def test_actual_source_mutations_have_specific_new_violation(baseline,tmp_path,mutation,expected):
    out=copy_candidate(baseline,tmp_path/'mutated',mutation)
    report=evaluate(RAW,out,replay=True)
    assert report['database_gate']=='BLOCK'
    assert expected in {v['code'] for v in report['integrity_violations']}

def test_source_hash_ledger_change_is_not_ignored(baseline,tmp_path):
    out=copy_candidate(baseline,tmp_path/'changed',lambda r:None)
    hashes=json.loads((out/'source_hashes_v18.json').read_text());hashes[next(iter(hashes))]='0'*64
    (out/'source_hashes_v18.json').write_text(json.dumps(hashes))
    report=evaluate(RAW,out,replay=True)
    assert 'source_hash_mismatch' in {v['code'] for v in report['integrity_violations']}

def test_unchanged_source_can_pass_integrity_while_completeness_blocks(baseline):
    records,out=baseline;report=evaluate(RAW,out,replay=True)
    assert report['integrity_gate']=='PASS',report['integrity_violations']
    assert report['required_unresolved_cells']>0 and report['completeness_gate']=='BLOCK'
    assert report['database_gate']=='BLOCK'
    assert all(v['passed'] for v in report['source_regressions'])

def test_saved_allowed_true_is_not_database_authorization(baseline,tmp_path):
    out=copy_candidate(baseline,tmp_path/'fake_gate',lambda r:None)
    (out/'database_gate_v18.json').write_text('{"allowed":true}')
    with pytest.raises(RuntimeError,match='DB_CREATION_BLOCKED'):
        require_database_readiness(RAW,out)
    assert json.loads((out/'database_gate_v18.json').read_text())['allowed'] is False

@pytest.mark.parametrize('tests,integrity,missing,expected',[
    ('PASS',0,0,'PASS'),('PASS',0,1,'BLOCK'),('PASS',1,0,'BLOCK'),
    ('NOT_RUN',0,0,'BLOCK'),('STALE_CODE_CHANGED',0,0,'BLOCK'),('FAIL',0,0,'BLOCK')])
def test_gate_truth_table_does_not_confuse_test_pass_with_data_complete(tests,integrity,missing,expected):
    assert decide_database_gate(tests,integrity,missing)==expected

def test_legacy_storage_writer_is_blocked_before_delete(tmp_path):
    from storage_v16 import write_csv_tables
    protected=tmp_path/'protected.bin';protected.write_bytes(b'preserve me')
    with pytest.raises(RuntimeError,match='DB_CREATION_BLOCKED'):
        write_csv_tables(protected,{},replace_database=True)
    assert protected.read_bytes()==b'preserve me'
    missing=tmp_path/'never_created.duckdb'
    with pytest.raises(RuntimeError,match='DB_CREATION_BLOCKED'):write_csv_tables(missing,{})
    assert not missing.exists()

@pytest.mark.parametrize('script',['filter/build_db.py','filter/build_nonfin.py'])
def test_legacy_cli_database_argument_cannot_bypass_gate(tmp_path,script):
    missing=tmp_path/'never_created.duckdb'
    run=subprocess.run([sys.executable,str(ROOT/script),'--db',str(missing)],capture_output=True,text=True)
    assert run.returncode!=0 and 'DB_CREATION_BLOCKED' in run.stderr
    assert not missing.exists()

@pytest.mark.parametrize('account_id',[
    'ifrs-full_InterestPaidClassifiedAsOperatingActivities',
    'ifrs-full_CashFlowsFromUsedInOperatingActivities',
])
def test_API_primary_cash_conflict_clears_observation_and_all_dependents(tmp_path,account_id):
    co='00763701';raw=tmp_path/'raw'
    for folder,filename in [('fs',f'{co}_2024_OFS.json'),('company',f'{co}.json'),('emp',f'{co}_2024.json')]:
        (raw/folder).mkdir(parents=True,exist_ok=True)
        shutil.copy2(RAW/folder/filename,raw/folder/filename)
    fs=raw/'fs'/f'{co}_2024_OFS.json';data=json.loads(fs.read_text())
    receipt=data['list'][0]['rcept_no']
    for row in data['list']:
        if row.get('sj_div')=='CF' and row.get('account_id')==account_id:row['thstrm_amount']='42'
    fs.write_text(json.dumps(data,ensure_ascii=False))
    source_proof=RAW/'fs'/f'{co}_2024_OFS.request.json'
    proof=json.loads(source_proof.read_text());proof['sha256']=hashlib.sha256(fs.read_bytes()).hexdigest()
    fs.with_suffix('.request.json').write_text(json.dumps(proof))
    (raw/'document').mkdir()
    shutil.copytree(RAW/'document'/receipt,raw/'document'/receipt)
    for suffix in ('.zip','.request.json'):shutil.copy2(RAW/'document'/(receipt+suffix),raw/'document'/(receipt+suffix))
    records,_=extract(raw,tmp_path/'output')
    r=records[0]
    if 'InterestPaid' in account_id:
        assert r['interest_adjustment']['operating_interest_adjustment_2024']['status']=='conflict'
    else:
        assert r['cash']['interest_paid_operating_2024']['value']==187499998
        assert r['interest_adjustment']['operating_interest_adjustment_2024']['value']==187499998
    for key in ('ocf_preinterest_2024_krw','ocf_asset_ratio_preinterest_2024','positive_ocf_fraction_3y'):
        assert r['derived_cash'][key]['value'] is None
    if account_id.endswith('OperatingActivities') and 'CashFlows' in account_id:
        assert r['cash']['ocf_2024']['value'] is None
        assert r['financial']['ocf_2024']['value'] is None
    else:assert r['cash']['interest_paid_operating_2024']['value'] is None


def copied_cash_source(tmp_path,co,account_id=None,unbound=None):
    """A new source fixture; original package corpus bytes are never edited."""
    raw=tmp_path/'raw'
    for folder,filename in [('fs',f'{co}_2024_OFS.json'),('company',f'{co}.json'),('emp',f'{co}_2024.json')]:
        (raw/folder).mkdir(parents=True,exist_ok=True)
        shutil.copy2(RAW/folder/filename,raw/folder/filename)
    fs=raw/'fs'/f'{co}_2024_OFS.json';data=json.loads(fs.read_text());receipt=data['list'][0]['rcept_no']
    for row in data['list']:
        if account_id and row.get('sj_div')=='CF' and row.get('account_id')==account_id:row['thstrm_amount']='42'
    fs.write_text(json.dumps(data,ensure_ascii=False))
    original_request=RAW/'fs'/f'{co}_2024_OFS.request.json'
    request=json.loads(original_request.read_text()) if original_request.exists() else {'request':{'endpoint':'fnlttSinglAcntAll.json','params':{'corp_code':co,'bsns_year':'2024','reprt_code':'11011','fs_div':'OFS'}}}
    request['sha256']=hashlib.sha256(fs.read_bytes()).hexdigest();fs.with_suffix('.request.json').write_text(json.dumps(request))
    (raw/'document').mkdir();shutil.copytree(RAW/'document'/receipt,raw/'document'/receipt)
    for suffix in ('.zip','.request.json'):shutil.copy2(RAW/'document'/(receipt+suffix),raw/'document'/(receipt+suffix))
    if unbound:
        # Untrusted XML asserts a different interest amount. It must not erase
        # the normal API observation even if the helper sees a disagreement.
        source=raw/'document'/receipt/(receipt+'.xml')
        source.write_text(source.read_text().replace('187,499,998','187,499,999'))
        if unbound=='request':
            proof_path=raw/'document'/(receipt+'.request.json');proof=json.loads(proof_path.read_text());proof['sha256']='0'*64;proof_path.write_text(json.dumps(proof))
        elif unbound=='archive':
            archive=raw/'document'/(receipt+'.zip');archive.write_bytes(archive.read_bytes()+b'changed archive')
    return raw


@pytest.mark.parametrize('account_id,expected_cash_field',[
    ('ifrs-full_InterestReceivedClassifiedAsOperatingActivities','interest_received_operating_2024'),
    ('ifrs-full_IncomeTaxesPaidRefundClassifiedAsOperatingActivities',None),
])
def test_nonpaid_component_conflict_does_not_erase_paid_interest_or_IS_income(tmp_path,account_id,expected_cash_field):
    raw=copied_cash_source(tmp_path,'00763701',account_id)
    records,_=extract(raw,tmp_path/'output');r=records[0]
    assert r['cash']['interest_paid_operating_2024']['value']==187499998
    assert r['interest_adjustment']['operating_interest_adjustment_2024']['value']==187499998
    assert r['financial']['net_income_2024']['value']==12500929649
    assert r['financial']['interest_paid_2024']['value']==187499998
    assert r['derived_cash']['ocf_preinterest_2024_krw']['value']==63477449719+187499998
    assert any(account_id in issue.get('conflicting_concepts',[]) for issue in r['source_proof_issues'])
    if expected_cash_field:
        conflicted=r['cash'][expected_cash_field]
        assert conflicted['status']=='conflict' and conflicted['value'] is None
        assert conflicted['provenance']['original']['value']==42
    report=evaluate(raw,tmp_path/'output',replay=True)
    assert any(v['code']=='source_proof_integrity_failure' for v in report['integrity_violations'])
    assert report['integrity_gate']=='BLOCK'


def test_CF_ProfitLoss_conflict_does_not_erase_same_named_IS_income(tmp_path):
    raw=copied_cash_source(tmp_path,'00128032','ifrs-full_ProfitLoss')
    records,_=extract(raw,tmp_path/'output');r=records[0]
    assert r['financial']['net_income_2024']['value']==2088463288
    assert r['cash']['interest_paid_financing_2024']['value']==6036135922
    assert any('ifrs-full_ProfitLoss' in issue.get('conflicting_concepts',[]) for issue in r['source_proof_issues'])
    assert evaluate(raw,tmp_path/'output',replay=True)['integrity_gate']=='BLOCK'


@pytest.mark.parametrize('failure',['request','archive'])
def test_unbound_primary_conflict_blocks_integrity_without_erasing_valid_API(tmp_path,failure):
    raw=copied_cash_source(tmp_path,'00763701',unbound=failure)
    records,_=extract(raw,tmp_path/'output');r=records[0]
    assert r['cash']['interest_paid_operating_2024']['value']==187499998
    assert r['cash']['interest_paid_operating_2024']['status']=='ready'
    assert r['interest_adjustment']['operating_interest_adjustment_2024']['value']==187499998
    assert r['derived_cash']['ocf_preinterest_2024_krw']['value']==63477449719+187499998
    codes={issue['code'] for issue in r['source_proof_issues']}
    assert 'primary_transport_binding_failed' in codes and 'untrusted_primary_conflict_evidence' in codes
    report=evaluate(raw,tmp_path/'output',replay=True)
    assert report['integrity_gate']=='BLOCK'
    assert any(v['code']=='source_proof_integrity_failure' for v in report['integrity_violations'])


def test_source_integrity_issue_log_cannot_be_removed(tmp_path):
    raw=copied_cash_source(tmp_path,'00763701','ifrs-full_InterestReceivedClassifiedAsOperatingActivities')
    output=tmp_path/'output';records,_=extract(raw,output)
    records[0]['source_proof_issues']=[]
    (output/'filter_candidates_v18.json').write_text(json.dumps(records,ensure_ascii=False))
    report=evaluate(raw,output,replay=True)
    assert 'source_proof_issue_log_mismatch' in {v['code'] for v in report['integrity_violations']}


@pytest.mark.parametrize('failure,expected_code',[
    ('missing','unverified_source_scope_provenance'),
    ('endpoint','source_scope_request_mismatch'),
    ('corp_code','source_scope_request_mismatch'),
    ('bsns_year','source_scope_request_mismatch'),
    ('reprt_code','source_scope_request_mismatch'),
    ('fs_div','source_scope_request_mismatch'),
    ('sha256','source_scope_response_hash_mismatch'),
    ('json','invalid_source_scope_provenance_json'),
])
def test_request_scope_provenance_cannot_be_replaced_by_correct_filename_or_replay(tmp_path,failure,expected_code):
    from readiness_harness_v18 import financial_request_scope_issue
    from validate_filter_v17 import hashes
    co='00763701';raw=copied_cash_source(tmp_path,co)
    source=raw/'fs'/f'{co}_2024_OFS.json';original_bytes=source.read_bytes();sidecar=source.with_suffix('.request.json')
    if failure=='missing':sidecar.unlink()
    elif failure=='json':sidecar.write_text('{invalid JSON')
    else:
        proof=json.loads(sidecar.read_text())
        if failure=='sha256':proof['sha256']='0'*64
        elif failure=='endpoint':proof['request']['endpoint']='company.json'
        else:proof['request']['params'][failure]={'corp_code':'00000000','bsns_year':'2023','reprt_code':'11012','fs_div':'CFS'}[failure]
        sidecar.write_text(json.dumps(proof))
    issue=financial_request_scope_issue(raw,co,2024,'OFS','main_financial_report')
    assert issue['code']==expected_code
    assert source.read_bytes()==original_bytes
    if failure=='missing':
        # Legacy extraction still has correct numbers and a self-consistent
        # newly calculated manifest. Only independent request-scope proof fails.
        records,_=extract(raw,tmp_path/'output')
        assert records[0]['cash']['interest_paid_operating_2024']['value']==187499998
        output=tmp_path/'output'
        (output/'source_hashes_v18.json').write_text(json.dumps(hashes(raw)))
        report=evaluate(raw,output,replay=True)
        assert any(v['code']==expected_code and v['purpose']=='main_financial_report' for v in report['integrity_violations'])
        assert report['integrity_gate']=='BLOCK'
        assert not any(v['code']=='source_hash_mismatch' for v in report['integrity_violations'])


def test_used_cached_opening_report_also_requires_request_scope_binding(tmp_path):
    from validate_filter_v17 import hashes
    co='00763701';raw=copied_cash_source(tmp_path,co)
    prior_name=f'{co}_2023_OFS.json';source=raw/'fs'/prior_name
    shutil.copy2(RAW/'fs'/prior_name,source)
    # The original API bytes remain correct; the missing request cannot prove
    # that this was an OFS request merely because a prior-year filename says so.
    records,_=extract(raw,tmp_path/'output')
    assert records[0]['derived_cash']['average_assets_2022_krw']['status']=='ready'
    (tmp_path/'output/source_hashes_v18.json').write_text(json.dumps(hashes(raw)))
    report=evaluate(raw,tmp_path/'output',replay=True)
    matches=[v for v in report['integrity_violations'] if v['code']=='unverified_source_scope_provenance' and v.get('purpose')=='cached_opening_assets_report']
    assert matches and matches[0]['report_year']==2023
    assert report['integrity_gate']=='BLOCK'


def test_filing_audit_cannot_be_deleted_to_skip_correction_binding(baseline,tmp_path):
 def mutate(rows):rows[0].pop('filing_revision_audit')
 out=copy_candidate(baseline,tmp_path/'missing_filing_audit',mutate)
 report=evaluate(RAW,out,replay=True)
 codes={v['code'] for v in report['integrity_violations']}
 assert 'filing_revision_current_snapshot_not_verified' in codes
 assert 'filing_revision_audit_replay_mismatch' in codes


def test_current_snapshot_pass_cannot_be_relabelled_as_verified_historical_lineage(baseline,tmp_path):
 def mutate(rows):
  audit=target(rows,'00128032')['filing_revision_audit']
  assert audit['current_snapshot_binding_gate']=='PASS' and audit['historical_lineage_gate']=='BLOCK'
  audit.update(historical_lineage_gate='PASS',eligible_historical_lineage=True,original_body_lineage_verified=True)
 out=copy_candidate(baseline,tmp_path/'forged_history',mutate)
 report=evaluate(RAW,out,replay=True)
 assert 'filing_revision_audit_replay_mismatch' in {v['code'] for v in report['integrity_violations']}
