import io,json,shutil,zipfile
from pathlib import Path
import pytest
import collect_split_v1 as cs

KEY='TESTKEY_0123456789abcdef'

def corpcode_zip(rows):
    xml='<result>'+''.join(f'<list><corp_code>{c}</corp_code><corp_name>{n}</corp_name><stock_code>{s}</stock_code></list>' for c,n,s in rows)+'</result>'
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('CORPCODE.xml',xml)
    return b.getvalue()

def full_rows(t,override=None):
    rows=[]
    for i,c in enumerate(t['cohorts']['p2_process']['companies']):
        rows.append((c['corp_code'] or f'9{i:07d}',c['name'],c['stock_code']))
    rows+=[(c['corp_code'],c['name'],'') for c in t['cohorts']['p1_archive']['companies']]
    return override(rows) if override else rows

def test_targets_pinned_and_split():
    t=cs.load_targets()
    assert t['cohorts']['p2_process']['purpose']=='process_now' and t['cohorts']['p1_archive']['purpose']=='archive_only'
    a={c['corp_code'] for c in t['cohorts']['p2_process']['companies'] if c['corp_code']};b={c['corp_code'] for c in t['cohorts']['p1_archive']['companies']}
    assert len(a)==32 and len(b)==38 and not a&b
    assert {c['name'] for c in t['cohorts']['p2_process']['companies'] if not c['corp_code']}=={'한패스','NHN KCP'}

def test_targets_tamper_blocked(tmp_path,monkeypatch):
    p=tmp_path/'targets_v1.json';shutil.copy(cs.TARGETS,p);shutil.copy(cs.TARGETS.with_name('targets_v1.json.sha256'),tmp_path/'targets_v1.json.sha256')
    d=json.loads(p.read_text());d['cohorts']['p1_archive']['companies'].pop();p.write_text(json.dumps(d,ensure_ascii=False))
    with pytest.raises(cs.CollectionError,match='targets_hash_mismatch'):cs.load_targets(p)

def test_resolve_fills_two_and_checks_agreement():
    t=cs.load_targets();by,all_=cs.parse_corp_codes(corpcode_zip(full_rows(t)))
    r=cs.resolve(t,by,all_);p2=r['cohorts']['p2_process']['companies']
    assert all(c['corp_code'] for c in p2) and len({c['corp_code'] for c in p2})==34
    assert t['cohorts']['p2_process']['companies'][0]['corp_code'] is None  # input not mutated

def test_resolve_rejects_disagreement_ambiguity_missing():
    t=cs.load_targets()
    wrong=lambda rows:[(('99999999' if r[2]=='234340' else r[0]),r[1],r[2]) for r in rows]
    with pytest.raises(cs.CollectionError,match='p2_corp_code_disagrees:234340'):cs.resolve(t,*cs.parse_corp_codes(corpcode_zip(full_rows(t,wrong))))
    dup=lambda rows:rows+[('88888888','가짜','408470')]
    with pytest.raises(cs.CollectionError,match='p2_stock_code_not_unique:408470:2'):cs.resolve(t,*cs.parse_corp_codes(corpcode_zip(full_rows(t,dup))))
    drop=lambda rows:[r for r in rows if r[2]!='060250']
    with pytest.raises(cs.CollectionError,match='p2_stock_code_not_unique:060250:0'):cs.resolve(t,*cs.parse_corp_codes(corpcode_zip(full_rows(t,drop))))
    nop1=lambda rows:[r for r in rows if r[0]!=t['cohorts']['p1_archive']['companies'][0]['corp_code']]
    with pytest.raises(cs.CollectionError,match='p1_corp_code_not_in_corpcode'):cs.resolve(t,*cs.parse_corp_codes(corpcode_zip(full_rows(t,nop1))))

def test_corpcode_error_response_not_zip():
    with pytest.raises(cs.CollectionError,match='corpcode_not_zip'):cs.parse_corp_codes(b'{"status":"010","message":"bad key"}')

def test_dry_run_never_prompts(monkeypatch,capsys):
    monkeypatch.setattr(cs.getpass,'getpass',lambda *a,**k:(_ for _ in ()).throw(AssertionError('prompted')))
    assert cs.main([])==0 and 'p2_corp_code_pending' in capsys.readouterr().out

def test_execute_separates_cohorts_and_never_writes_key(tmp_path,monkeypatch):
    t=cs.load_targets();zipb=corpcode_zip(full_rows(t));seen_urls=[]
    def transport(url):
        seen_urls.append(url)
        if 'corpCode.xml' in url:return zipb
        raise AssertionError('unexpected request')
    calls={}
    def fake_collect(plan,out,client,resume):
        calls[plan['cohort']]=(plan,Path(out));Path(out).mkdir(parents=True);return {'requests':len(plan['requests'])}
    monkeypatch.setattr(cs,'collect',fake_collect)
    monkeypatch.setattr(cs.getpass,'getpass',lambda *a,**k:KEY)
    real=cs.Client;monkeypatch.setattr(cs,'Client',lambda key,m:real(key,m,interval=0,transport=transport))
    assert cs.main(['--execute','--out',str(tmp_path/'raw'),'--as-of','20261026'])==0
    assert set(calls)=={'p2_process','p1_archive'}
    p2,p1=calls['p2_process'][0],calls['p1_archive'][0]
    assert p2['purpose']=='process_now' and p1['purpose']=='archive_only'
    c2={r['params']['corp_code'] for r in p2['requests']};c1={r['params']['corp_code'] for r in p1['requests']}
    assert len(c2)==34 and len(c1)==38 and not c2&c1
    assert calls['p2_process'][1].name=='p2_process' and calls['p1_archive'][1].name=='p1_archive'
    assert any(KEY in u for u in seen_urls)
    for f in (tmp_path/'raw').rglob('*'):
        if f.is_file():assert KEY.encode() not in f.read_bytes(),f

def test_rerun_without_resume_blocked(tmp_path,monkeypatch):
    t=cs.load_targets();zipb=corpcode_zip(full_rows(t))
    monkeypatch.setattr(cs,'collect',lambda plan,out,client,resume:{})
    client=cs.Client(KEY,10,interval=0,transport=lambda u:zipb)
    cs.run(tmp_path,client,False,'20261026')
    with pytest.raises(cs.CollectionError,match='output exists'):cs.run(tmp_path,client,False,'20261026')
    cs.run(tmp_path,client,True,'20261027')
    assert json.loads((tmp_path/'run_meta.json').read_text())['as_of']=='20261026'

# ---- review v1 fixes: real collect() with a fake DART transport ----
import urllib.parse

def fake_dart(t,p1_cls='E',p1_month='03',p2_cls='K',corpzip=None):
    p1={c['corp_code'] for c in t['cohorts']['p1_archive']['companies']}
    zipb=corpzip or corpcode_zip(full_rows(t))
    def transport(url):
        ep=url.split('/api/')[1].split('?')[0];q=dict(urllib.parse.parse_qsl(url.split('?',1)[1]))
        if ep=='corpCode.xml':return zipb
        if ep=='company.json':
            co=q['corp_code'];arch=co in p1
            return json.dumps({'status':'000','corp_code':co,'corp_cls':p1_cls if arch else p2_cls,'acc_mt':p1_month if arch else '12'}).encode()
        return json.dumps({'status':'013','message':'조회된 데이타가 없습니다.'}).encode()
    return transport

def test_real_collect_archives_unlisted_march_companies(tmp_path):
    t=cs.load_targets();client=cs.Client(KEY,4000,interval=0,transport=fake_dart(t))
    res=cs.run(tmp_path,client,False,'20261026')
    assert set(res)=={'p2_process','p1_archive'}
    assert cs.collection_v15.validate_payload is cs._STRICT_VALIDATE
    assert (tmp_path/'p1_archive').is_dir() and (tmp_path/'p2_process').is_dir()
    for f in tmp_path.rglob('*'):
        if f.is_file():assert KEY.encode() not in f.read_bytes(),f

def test_p2_stays_strict_for_unlisted(tmp_path):
    t=cs.load_targets();client=cs.Client(KEY,4000,interval=0,transport=fake_dart(t,p2_cls='E'))
    with pytest.raises(cs.CollectionError,match='outside listed target universe'):cs.run(tmp_path,client,False,'20261026')
    assert cs.collection_v15.validate_payload is cs._STRICT_VALIDATE and not (tmp_path/'p1_archive').exists()

def test_archive_still_rejects_identity_mismatch():
    with pytest.raises(cs.CollectionError,match='Company identity mismatch'):
        cs.archive_validate({'status':'000','corp_code':'00000001','corp_cls':'E','acc_mt':'03'},{'endpoint':'company.json','params':{'corp_code':'00000002'}})
    with pytest.raises(cs.CollectionError,match='status=010'):
        cs.archive_validate({'status':'010'},{'endpoint':'company.json','params':{'corp_code':'00000002'}})

@pytest.mark.parametrize('month,date,ok',[(3,'2025-03-31',True),(3,'2024-03-31',True),(12,'2024-12-31',True),
 (3,'2024-13-45',False),(3,'2025-02-30',False),(12,'2024-12-30',False),(3,'2026-03-31',False),(3,'2023-06-30',True),(12,'2027-12-31',False),(3,'2022-03-31',False)])
def test_archive_employee_date_is_fiscal_month_end(month,date,ok):
    req={'endpoint':'empSttus.json','params':{'corp_code':'00000002','bsns_year':'2024'}}
    row={'corp_code':'00000002','rcept_no':'20250630000368','fo_bbm':'a','sexdstn':'남','stlm_dt':date}
    with cs.validation_for('p1_archive'):
        cs.archive_validate({'status':'000','corp_code':'00000002','corp_cls':'E','acc_mt':f'{month:02d}'},{'endpoint':'company.json','params':{'corp_code':'00000002'}})
        if ok:assert 'archive' in cs.archive_validate({'status':'000','list':[row]},req)
        else:
            with pytest.raises(cs.CollectionError,match='not the fiscal year end'):cs.archive_validate({'status':'000','list':[row]},req)

def test_archive_employee_needs_company_month_first():
    row={'corp_code':'00000003','rcept_no':'20250630000368','fo_bbm':'a','sexdstn':'남','stlm_dt':'2024-12-31'}
    with cs.validation_for('p1_archive'):
        with pytest.raises(cs.CollectionError,match='before company fiscal month'):
            cs.archive_validate({'status':'000','list':[row]},{'endpoint':'empSttus.json','params':{'corp_code':'00000003','bsns_year':'2024'}})

def test_invalid_pk_corpcode_not_cached(tmp_path):
    t=cs.load_targets();good=fake_dart(t);state={'bad':True}
    def transport(url):
        if 'corpCode.xml' in url and state['bad']:return b'PK\x03\x04broken'
        return good(url)
    client=cs.Client(KEY,4000,interval=0,transport=transport)
    with pytest.raises(cs.CollectionError,match='corpcode_not_zip_or_invalid'):cs.run(tmp_path,client,False,'20261026')
    assert not (tmp_path/'corpcode'/'corpCode.zip').exists()
    state['bad']=False;assert set(cs.run(tmp_path,client,True,'20261026'))=={'p2_process','p1_archive'}

def test_corpcode_only_name_must_match():
    t=cs.load_targets()
    rename=lambda rows:[(r[0],'엉뚱한회사' if r[2]=='408470' else r[1],r[2]) for r in rows]
    with pytest.raises(cs.CollectionError,match='p2_corpcode_name_differs:408470'):cs.resolve(t,*cs.parse_corp_codes(corpcode_zip(full_rows(t,rename))))

def test_corpcode_error_not_cached_and_resume_refetches(tmp_path):
    t=cs.load_targets();good=fake_dart(t);state={'bad':True}
    def transport(url):
        if 'corpCode.xml' in url and state['bad']:return b'{"status":"010","message":"bad key"}'
        return good(url)
    client=cs.Client(KEY,4000,interval=0,transport=transport)
    with pytest.raises(cs.CollectionError,match='corpcode_not_zip'):cs.run(tmp_path,client,False,'20261026')
    assert not (tmp_path/'corpcode'/'corpCode.zip').exists() and list((tmp_path/'corpcode').glob('corpCode.failed_*'))
    state['bad']=False;assert set(cs.run(tmp_path,client,True,'20261026'))=={'p2_process','p1_archive'}

def test_resume_blocks_changed_targets(tmp_path,monkeypatch):
    t=cs.load_targets();client=cs.Client(KEY,4000,interval=0,transport=fake_dart(t))
    monkeypatch.setattr(cs,'collect',lambda plan,out,client,resume:{})
    cs.run(tmp_path,client,False,'20261026')
    m=json.loads((tmp_path/'run_meta.json').read_text());m['targets_sha256']='0'*64;(tmp_path/'run_meta.json').write_text(json.dumps(m))
    with pytest.raises(cs.CollectionError,match='targets_changed_since_first_run'):cs.run(tmp_path,client,True,'20261026')

def test_keychain_secret_redacts_and_requires_value():
    class R:
        def __init__(s,rc,out):s.returncode=rc;s.stdout=out
    assert cs.keychain_secret('X',runner=lambda *a,**k:R(0,KEY+'\n'))==KEY
    with pytest.raises(cs.CollectionError,match='missing or empty'):cs.keychain_secret('X',runner=lambda *a,**k:R(44,''))
    def boom(*a,**k):raise OSError('secret '+KEY)
    with pytest.raises(cs.CollectionError) as e:cs.keychain_secret('X',runner=boom)
    assert KEY not in str(e.value) and e.value.__cause__ is None

def test_archive_flags_fiscal_month_change():
    req={'endpoint':'empSttus.json','params':{'corp_code':'00000002','bsns_year':'2024'}}
    row={'corp_code':'00000002','rcept_no':'20250630000368','fo_bbm':'a','sexdstn':'남','stlm_dt':'2024-03-31'}
    with cs.validation_for('p1_archive'):
        cs.archive_validate({'status':'000','corp_code':'00000002','corp_cls':'E','acc_mt':'12'},{'endpoint':'company.json','params':{'corp_code':'00000002'}})
        assert 'flagged' in cs.archive_validate({'status':'000','list':[row]},req)
