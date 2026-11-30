import io
import json
import sys
import urllib.error
import zipfile
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).parent))
import collection_v15 as c
from cash_fields_v15 import extract_cash_fields,number


def row(name,aid='-표준계정코드 미사용-',value='500',sj='CF',ord='2',**kw):
    return {'account_nm':name,'account_id':aid,'sj_div':sj,'thstrm_amount':value,'ord':ord,'corp_code':'00000001','bsns_year':'2024','reprt_code':'11011','currency':'KRW','rcept_no':'20250301000001',**kw}

def req(endpoint='fnlttSinglAcntAll.json'):
    return {'endpoint':endpoint,'params':{'corp_code':'00000001','bsns_year':'2024','reprt_code':'11011','fs_div':'OFS'},'raw_path':'fs/00000001_2024_OFS.json','purpose':'test'}

@pytest.mark.parametrize('raw,want',[('0',0),('9,007,199,254,740,993',9007199254740993),('(500)',-500),('−500',-500),('△500',-500),('△-500',None),('(-500)',None),('NaN',None),('∞',None),('-',None)])
def test_number_preserves_meaning(raw,want):assert number(raw)==want

@pytest.mark.parametrize('name,aid,key',[('이자 비용의 지급','ifrs-full_InterestPaidClassifiedAsOperatingActivities','interest_paid_operating'),('이자수익 수취','ifrs-full_InterestReceivedClassifiedAsInvestingActivities','interest_received_investing'),('배당수익의 수취','ifrs-full_DividendsReceivedClassifiedAsInvestingActivities','dividends_received_investing')])
def test_meaningful_cash_aliases(name,aid,key):assert extract_cash_fields([row(name,aid)])[key]['value']==500

def test_no_generated_cash_subtotal_as_ocf():assert extract_cash_fields([row('영업활동에서 창출된 현금흐름')])['ocf']['value'] is None

def test_missing_interest_not_zero():assert extract_cash_fields([row('영업활동현금흐름','ifrs-full_CashFlowsFromUsedInOperatingActivities')])['interest_paid_operating']['value'] is None

def test_financing_payment_not_operating():
    f=extract_cash_fields([row('이자지급','ifrs-full_InterestPaidClassifiedAsFinancingActivities',value='-500')]);assert f['interest_paid_financing']['value']==500;assert f['interest_paid_operating']['value'] is None

def test_receipts_retained_signed():assert extract_cash_fields([row('이자수취','ifrs-full_InterestReceivedClassifiedAsOperatingActivities',value='-500')])['interest_received_operating']['value']==-500

def test_bad_classification_not_remapped():
    f=extract_cash_fields([row('재무활동 이자지급','ifrs-full_InterestPaidClassifiedAsOperatingActivities')]);assert f['interest_paid_operating']['status']=='classification_conflict';assert f['interest_paid_financing']['value'] is None

def test_unequal_duplicates_quarantine():
    a='ifrs-full_InterestPaidClassifiedAsOperatingActivities';assert extract_cash_fields([row('이자지급',a,'1',ord='2'),row('이자지급',a,'2',ord='3')])['interest_paid_operating']['status']=='conflicting_rows'

def test_equal_duplicates_collapse():
    a='ifrs-full_InterestPaidClassifiedAsOperatingActivities';assert extract_cash_fields([row('이자지급',a,'1',ord='2'),row('이자지급',a,'1',ord='3')])['interest_paid_operating']['value']==1

def test_finance_costs_not_interest_expense():assert extract_cash_fields([row('금융원가','ifrs-full_FinanceCosts',sj='IS')])['interest_expense_pnl']['value'] is None

def test_generic_section_needs_corroboration():
    rows=[row('영업활동현금흐름','ifrs-full_CashFlowsFromUsedInOperatingActivities',ord='1'),row('이자지급',ord='2')]
    assert extract_cash_fields(rows)['interest_paid_operating']['value'] is None

def test_explicit_name_activity_recovers_custom():assert extract_cash_fields([row('영업활동 이자의 지급')])['interest_paid_operating']['value']==500

def test_plan_default_four_years_no_network():
    p=c.make_plan(['00000001'],2024,as_of='20251025');fs=[r for r in p['requests'] if r['endpoint']=='fnlttSinglAcntAll.json'];assert {r['params']['bsns_year'] for r in fs}=={'2021','2022','2023','2024'};assert all('crtfc_key' not in r['params'] for r in p['requests']);assert p['fetch_documents']

@pytest.mark.parametrize('patch',[{'corp_code':'00000002'},{'currency':'USD'},{'reprt_code':'11012'},{'bsns_year':'2023'},{'fs_div':'CFS'}])
def test_crossmetadata_rejected(patch):
    with pytest.raises(c.CollectionError):c.validate_payload({'status':'000','list':[row('자산총계',**patch)]},req())

def test_invalid_row_shapes_rejected():
    with pytest.raises(c.CollectionError):c.validate_payload({'status':'000','list':['wrong']},req())

def test_http_exception_secret_redacted():
    def bad(url):raise urllib.error.URLError(url)
    client=c.Client('super-secret',transport=bad,interval=0,retries=0)
    with pytest.raises(c.CollectionError) as info:client.fetch(req())
    assert 'super-secret' not in str(info.value) and 'crtfc_key' not in str(info.value)

def test_hard_budget_includes_retry():
    client=c.Client('secret',max_requests=1,interval=0,retries=2,transport=lambda _:(_ for _ in ()).throw(TimeoutError()),sleeper=lambda _:None)
    with pytest.raises(c.CollectionError,match='budget'):client.fetch(req())
    assert client.calls==1

def test_document_zip_extracted_with_receipt_hash(tmp_path):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('report.xml','<DOCUMENT/>')
    request={'endpoint':'document.xml','params':{'rcept_no':'20250301000001'},'raw_path':'document/20250301000001.zip','purpose':'test'}
    cl=c.Client('secret',interval=0,transport=lambda _:b.getvalue())
    out=tmp_path/'run';c.collect({'requests':[request]},out,cl)
    assert (out/'raw/document/20250301000001/report.xml').read_text()=='<DOCUMENT/>'
    proof=json.loads((out/'raw/document/20250301000001.request.json').read_text());assert 'secret' not in json.dumps(proof)

def test_unsafe_archive_refused(tmp_path):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('../escape','bad')
    request={'endpoint':'document.xml','params':{'rcept_no':'20250301000001'},'raw_path':'document/20250301000001.zip','purpose':'test'}
    with pytest.raises(c.CollectionError,match='Unsafe'):c.collect({'requests':[request]},tmp_path/'run',c.Client('secret',interval=0,transport=lambda _:b.getvalue()))
    assert not (tmp_path/'escape').exists()

def test_registry_personal_and_context_not_scored():
    reg=json.loads(c.REGISTRY.read_text());fs={x['key']:x for x in reg['fields']};assert fs['mean_tenure']['role']=='dart_context_only';assert fs['regular_employee_composition']['role']=='dart_context_only';assert fs['contract']['role']=='user_or_job_posting_only';assert reg['score_weights_changed'] is False

def test_ocf_wrong_activity_name_quarantined():
    x=extract_cash_fields([row('투자활동현금흐름','ifrs-full_CashFlowsFromUsedInOperatingActivities')])['ocf'];assert x['value'] is None and x['status']=='classification_conflict'

def test_resume_repairs_partial_document_extraction(tmp_path):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('report.xml','<DOCUMENT/>');z.writestr('detail.xml','<DETAIL/>')
    request={'endpoint':'document.xml','params':{'rcept_no':'20250301000001'},'raw_path':'document/20250301000001.zip','purpose':'test'}
    plan={'requests':[request]};out=tmp_path/'run'
    c.collect(plan,out,c.Client('secret',interval=0,transport=lambda _:b.getvalue()))
    (out/'raw/document/20250301000001/detail.xml').unlink()
    client=c.Client('secret',interval=0,transport=lambda _:(_ for _ in ()).throw(AssertionError('must use cache')))
    c.collect(plan,out,client,resume=True)
    assert (out/'raw/document/20250301000001/detail.xml').read_text()=='<DETAIL/>'
    assert list((out/'raw/document').glob('*.partial_*'))
