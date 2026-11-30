"""Independent full-panel source coverage and strict current-bond proof regressions."""
import copy
import importlib.util
import json
from pathlib import Path
import pytest
ROOT=Path(__file__).parent
spec=importlib.util.spec_from_file_location('source_v17_accounts',ROOT/'filter/account_filter.py');af=importlib.util.module_from_spec(spec);spec.loader.exec_module(af)


def source():
    return json.loads((ROOT/'data/sample49_raw/fs/00114765_2024_OFS.json').read_text())


def current(doc,lag=0):
    rows,_=af.filter_statement(doc)
    return {r['key']:r for r in rows if r['기간차']==lag}


def by_code(doc,code):
    return next(r for r in doc['list'] if r.get('sj_div')=='BS' and r.get('account_id')==code)


def test_actual_specific_bonds_recover_from_complete_source_identity():
    doc=source();cur=current(doc)
    assert cur['current_ltd']['값']==17309990656
    assert cur['total_borrowings']['값']==95293724372
    proof=cur['total_borrowings']['합계구성검증근거'][0]
    assert proof['current_liabilities']==proof['sum_all_components']==249279832777
    assert proof['receipt']=='20250319000773'
    assert set(proof['candidate_account_ids'])=={'dart_CurrentPortionOfBonds','dart_CurrentPortionOfConvertibleBonds'}


@pytest.mark.parametrize('mutation',[
    'identity_mismatch','missing_other_component','duplicate_ord','duplicate_account_id',
    'wrong_currency','mixed_currency','mixed_receipt','missing_receipt','mixed_company','mixed_year','mixed_scope',
    'specific_standard_tag_missing',
])
def test_unproven_or_ambiguous_current_bonds_stay_quarantined(mutation):
    doc=source();head=by_code(doc,'ifrs-full_CurrentLiabilities');component=by_code(doc,'ifrs-full_OtherCurrentLiabilities')
    if mutation=='identity_mismatch':component['thstrm_amount']=str(int(component['thstrm_amount'])+2)
    elif mutation=='missing_other_component':component['thstrm_amount']=''
    elif mutation=='duplicate_ord':component['ord']=by_code(doc,'dart_CurrentPortionOfBonds')['ord']
    elif mutation=='duplicate_account_id':component['account_id']=by_code(doc,'ifrs-full_OtherCurrentFinancialLiabilities')['account_id']
    elif mutation=='wrong_currency':
        for r in doc['list']:r['currency']='USD'
    elif mutation=='mixed_currency':component['currency']='USD'
    elif mutation=='mixed_receipt':component['rcept_no']='20250321000658'
    elif mutation=='missing_receipt':component.pop('rcept_no')
    elif mutation=='mixed_company':component['corp_code']='00114764'
    elif mutation=='mixed_year':component['bsns_year']='2023'
    elif mutation=='mixed_scope':head['fs_div']='OFS';component['fs_div']='CFS'
    elif mutation=='specific_standard_tag_missing':by_code(doc,'dart_CurrentPortionOfConvertibleBonds')['account_id']='-표준계정코드 미사용-'
    cur=current(doc)
    assert cur['total_borrowings']['값'] is None
    assert '합계구성검증근거' not in cur['total_borrowings']


def test_identity_proof_is_local_to_each_comparative_period():
    doc=source()
    for row in doc['list']:row['bfefrmtrm_amount']=row.get('thstrm_amount')
    r=by_code(doc,'ifrs-full_OtherCurrentLiabilities');r['bfefrmtrm_amount']=str(int(r['bfefrmtrm_amount'])+2)
    cur=current(doc,0);old=current(doc,2)
    assert cur['total_borrowings']['값']==95293724372
    assert old['total_borrowings']['값'] is None
    assert '합계구성검증근거' not in old['total_borrowings']


def test_source_inputs_are_never_mutated_by_proof_or_matching():
    doc=source();before=copy.deepcopy(doc);af.filter_statement(doc)
    assert before==doc


def test_all_companies_and_account_keys_and_periods_are_preserved():
    keys={r['key'] for r in af.load_map()};files=sorted((ROOT/'data/sample49_raw/fs').glob('*_2024_OFS.json'))
    assert len(files)==49
    for p in files:
        raw=json.loads(p.read_text());rows,_=af.filter_statement(raw)
        assert len(rows)==len(keys)*3
        for lag in range(3):assert {r['key'] for r in rows if r['기간차']==lag}==keys


def bs(name,value,code='-표준계정코드 미사용-',ord='1'):
    return dict(sj_div='BS',account_nm=name,account_id=code,thstrm_amount=str(value) if value is not None else '',ord=ord)


@pytest.mark.parametrize('pure,combined,pure_name,combined_name,pure_code,combined_code',[
    ('receivables','trade_and_other_receivables','매출채권','매출채권 및 기타유동채권','dart_ShortTermTradeReceivable','ifrs-full_TradeAndOtherCurrentReceivables'),
    ('payables','trade_and_other_payables','매입채무','매입채무 및 기타유동채무','dart_ShortTermTradePayables','ifrs-full_TradeAndOtherCurrentPayables'),
])
def test_pure_trade_and_trade_plus_other_are_distinct_scopes(pure,combined,pure_name,combined_name,pure_code,combined_code):
    doc={'list':[bs(combined_name,100,combined_code,'1'),bs(pure_name,70,pure_code,'2')]}
    result=current(doc)
    assert result[pure]['값']==70 and result[combined]['값']==100
    assert result[pure]['계정범위']=='trade_only_current'
    assert result[combined]['계정범위']=='trade_and_other_current'
    assert result[pure]['추출부분합']!=170
    assert result[pure]['원계정명']==pure_name
    assert result[combined]['원계정명']==combined_name


@pytest.mark.parametrize('pure,combined,combined_name,combined_code',[
    ('receivables','trade_and_other_receivables','매출채권및기타채권','ifrs-full_TradeAndOtherCurrentReceivables'),
    ('payables','trade_and_other_payables','매입채무및기타채무','ifrs-full_TradeAndOtherCurrentPayables'),
])
def test_only_broader_aggregate_never_fills_pure_trade(pure,combined,combined_name,combined_code):
    result=current({'list':[bs(combined_name,100,combined_code)]})
    assert result[pure]['값'] is None and '범위불일치' in result[pure]['상태']
    assert result[combined]['값']==100
    assert result[pure]['복합계정참조']==combined


@pytest.mark.parametrize('pure,combined,pure_name,combined_name,pure_code,combined_code',[
    ('receivables','trade_and_other_receivables','매출채권','매출채권및기타채권','dart_ShortTermTradeReceivable','ifrs-full_TradeAndOtherCurrentReceivables'),
    ('payables','trade_and_other_payables','매입채무','매입채무및기타채무','dart_ShortTermTradePayables','ifrs-full_TradeAndOtherCurrentPayables'),
])
def test_duplicate_aggregate_and_child_do_not_double_count(pure,combined,pure_name,combined_name,pure_code,combined_code):
    result=current({'list':[bs(combined_name,100,combined_code,'1'),bs(combined_name,100,combined_code,'2'),bs(pure_name,70,pure_code,'3')]})
    assert result[pure]['값']==70 and result[combined]['값']==100


def test_conflicting_combined_rows_do_not_quarantine_available_pure_trade():
    result=current({'list':[bs('매출채권및기타채권',100,'ifrs-full_TradeAndOtherCurrentReceivables','1'),bs('매출채권및기타채권',200,'ifrs-full_TradeAndOtherCurrentReceivables','2'),bs('매출채권',70,'dart_ShortTermTradeReceivable','3')]})
    assert result['receivables']['값']==70
    assert result['trade_and_other_receivables']['값'] is None
    assert '충돌' in result['trade_and_other_receivables']['상태']


def test_other_payables_only_cannot_silently_become_trade_payables():
    result=current({'list':[bs('기타채무',100,'ifrs-full_TradeAndOtherCurrentPayables')]})
    assert result['payables']['값'] is None and result['trade_and_other_payables']['값'] is None


@pytest.mark.parametrize('co,expected_pure,expected_combined',[
    ('00642897',3041810655,4933983107),('00765569',13701483184,15393742184),
])
def test_actual_disclosed_pure_trade_is_recovered_beside_broader_parent(co,expected_pure,expected_combined):
    doc=json.loads((ROOT/'data/sample49_raw/fs'/f'{co}_2024_OFS.json').read_text())
    result=current(doc)
    assert result['receivables']['값']==expected_pure
    assert result['trade_and_other_receivables']['값']==expected_combined


def curatis_source():
    return json.loads((ROOT/'data/sample49_raw/fs/01357765_2024_OFS.json').read_text())


def curatis_xml():
    primary=ROOT/'data/sample49_raw/document/20250417000106/20250417000106.xml'
    return primary if primary.is_file() else ROOT/'evidence/v16/primary/20250417000106.xml'


def proof_result(doc,path=None,scope='OFS'):
    rows,_=af.filter_statement(doc,primary_document=path or curatis_xml(),fs_div=scope)
    return {r['key']:r for r in rows if r['기간차']==1}


def test_real_noncurrent_loan_and_convertible_are_disjoint_verified_XML_siblings():
    result=proof_result(curatis_source())
    assert result['lt_borrowings']['값']==10824780000
    assert result['bonds']['값']==2659958331
    assert result['total_borrowings']['값']==21241973290
    proof=result['total_borrowings']['합계구성검증근거'][0]
    assert proof['method']=='verified_XML_whole_BS_binding_and_noncurrent_sibling_identity'
    assert proof['all_BS_rows_matched']==41 and proof['noncurrent_liabilities']==14950785194
    assert proof['source_receipt']=='20250417000106' and proof['fs_div']=='OFS'
    rows,_=af.filter_statement(curatis_source(),primary_document=curatis_xml(),fs_div='OFS')
    old={r['key']:r for r in rows if r['기간차']==2}
    assert old['lt_borrowings']['값']==8841590000 and old['bonds']['값']==1160260604
    assert old['total_borrowings']['값']==24523465080


def test_noncurrent_API_only_equality_does_not_bypass_source_hierarchy_proof():
    result=current(curatis_source(),1)
    assert result['lt_borrowings']['값'] is None and result['bonds']['값'] is None


@pytest.mark.parametrize('mutation',[
    'wrong_scope','wrong_company','wrong_unit','wrong_year_context','missing_body_row',
    'API_value_mismatch','API_missing_value','duplicate_API_row','missing_API_metadata',
    'wrong_receipt_filename','different_sibling_depth','unbounded_section',
])
def test_noncurrent_source_proof_never_survives_incomplete_or_mismatched_evidence(tmp_path,mutation):
    doc=curatis_source();text=curatis_xml().read_text();scope='OFS';filename='20250417000106.xml'
    if mutation=='wrong_scope':scope='CFS'
    elif mutation=='wrong_company':text=text.replace('AREGCIK="01357765"','AREGCIK="01357764"',1)
    elif mutation=='wrong_unit':text=text.replace('(단위 : 원)','(단위 : 천원)')
    elif mutation=='wrong_year_context':text=text.replace('PFY2023eFY','PFY2020eFY')
    elif mutation=='missing_body_row':doc['list'].remove(by_code(doc,'ifrs-full_NoncurrentLeaseLiabilities'))
    elif mutation=='API_value_mismatch':by_code(doc,'ifrs-full_CurrentAssets')['thstrm_amount']='1'
    elif mutation=='API_missing_value':by_code(doc,'ifrs-full_CurrentAssets')['thstrm_amount']=''
    elif mutation=='duplicate_API_row':doc['list'].append(copy.deepcopy(by_code(doc,'dart_LongTermBorrowingsGross')))
    elif mutation=='missing_API_metadata':by_code(doc,'ifrs-full_CurrentAssets').pop('corp_code')
    elif mutation=='wrong_receipt_filename':filename='20250417000107.xml'
    elif mutation=='different_sibling_depth':text=text.replace('　　장기차입금(사채 포함), 총액','　　　장기차입금(사채 포함), 총액')
    elif mutation=='unbounded_section':text=text.replace('　부채총계','　　부채총계')
    path=tmp_path/filename;path.write_text(text)
    result=proof_result(doc,path,scope)
    assert result['lt_borrowings']['값'] is None
    assert result['bonds']['값'] is None
    assert result['lt_borrowings']['원문합계검증상태']['status']=='unverified'


def test_borrow_zero_legacy_option_is_rejected_before_any_output(tmp_path):
    import subprocess,sys
    out=tmp_path/'output_must_not_exist'
    proc=subprocess.run([sys.executable,str(ROOT/'filter/build_db.py'),'--borrow-zero','--out',str(out)],capture_output=True,text=True)
    assert proc.returncode!=0 and '--borrow-zero is disabled' in proc.stderr
    assert not out.exists()


@pytest.mark.parametrize('field',['corp_code','bsns_year','reprt_code','currency','rcept_no'])
def test_strict_source_metadata_requires_every_source_identity_field(monkeypatch,field):
    monkeypatch.syspath_prepend(str(ROOT/'filter'))
    spec=importlib.util.spec_from_file_location('strict_builder',ROOT/'filter/build_db.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    rows=copy.deepcopy(source()['list']);rows[0].pop(field)
    with pytest.raises(ValueError,match='메타데이터 불일치'):
        module.validate_report_metadata(rows,'00114765',2024,'OFS','00114765_2024_OFS.json',strict=True)
