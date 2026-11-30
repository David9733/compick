"""Actual3 v26 source replay, bounded semantics, counterexamples and atomic admission."""
import copy,json,re,shutil
from pathlib import Path
import pytest
from filter import targeted_recovery_v26 as p
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
RECORDS=json.loads((ROOT/'verification/current49_r6_v25/filter_candidates_v25.json').read_text())
PUB=ROOT/p.SUPPLEMENTAL
def write(path,value):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,ensure_ascii=False,indent=2))

@pytest.fixture(scope='module')
def actual():return p.propose(RAW,RECORDS,ROOT)

@pytest.fixture
def sandbox(tmp_path):
 root=tmp_path/'pkg'
 for n in p.CODE_FILES+['filter/targeted_recovery_v25.py','expected_universe_v18.json','kbank_revenue_manifest_v23.json','employee_partition_manifest_v24.json','targeted_recovery_manifest_v25.json']:
  q=root/n;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,q)
 shutil.copytree(PUB,root/p.SUPPLEMENTAL)
 raw=tmp_path/'raw'
 for rel in ['company/00540571.json','company/01414422.json']+[f'fs/{co}_{y}_OFS{s}' for co in ['00540571','01414422'] for y in [2023,2024] for s in ['.json','.request.json']]+['document/20240319000028.zip','document/20240319000028.request.json','document/20240319000028/20240319000028.xml']:
  q=raw/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(RAW/rel,q)
 return root,raw

def stub(root,raw=RAW,records=RECORDS,targets=None):
 c=p.contract(raw,records,root,targets);r={'review_type':'targeted_recovery_production_source_admission_independent_execution','reviewer':'unit-fixture-only-not-production-approval','passed':True,'actual_source_reextraction_passed':True,'counterexamples_passed':10,'reviewed_code_sha256':c['reviewed_code_sha256'],'contract_scope_sha256':p.digest(c)}
 n='verification/independent_reviews/v26/unit_fixture.json';write(root/n,r);c['independent_review_artifact']={'path':n,'sha256':p.sha((root/n).read_bytes())};write(root/'targeted_recovery_manifest_v26.json',c);return c,r

def edit_public(root,rel,fn,refresh_sidecar=True):
 q=root/p.SUPPLEMENTAL/rel;s=q.read_bytes().decode('utf-8');changed=fn(s);assert changed!=s;q.write_bytes(changed.encode('utf-8'))
 if refresh_sidecar:
  meta=q.with_name(q.name+'.request.json');v=json.loads(meta.read_text());v['sha256']=p.sha(q.read_bytes());v['bytes']=len(q.read_bytes());write(meta,v)

def edit_api(raw,co,year,fn):
 q=raw/'fs'/f'{co}_{year}_OFS.json';d=json.loads(q.read_text());fn(d);q.write_text(json.dumps(d,ensure_ascii=False));m=json.loads(q.with_suffix('.request.json').read_text());m['sha256']=p.sha(q.read_bytes());write(q.with_suffix('.request.json'),m)

def one(root,raw,target):return p.propose(raw,RECORDS,root,[target])

def test_actual3_semantics(actual):
 assert [(c['corp_code'],c['field'],c['value']) for c in actual['promotions']]==[('00540571','total_borrowings_2022',0),('01414422','total_borrowings_2022',0),('01414422','total_borrowings_2023',0)]
 ldt,ivk22,ivk23=[c['provenance'] for c in actual['promotions']]
 assert ldt['source_timing']=='original_FY2022_annual_report_filed_2023' and ldt['public_family']['members']==['20230316000883']
 assert [r['values'][0] for r in ldt['complete_liability_rows']]==[1482421278,210106577,383632877,888681824,285843925,270663035,15180890,1768265203]
 rc=ldt['later_API_comparatives']['2023']['reclassified'];assert [(x['original_value'],[y['value'] for y in x['later_rows']]) for x in rc]==[(383632877,[368774796,14858081]),(270663035,[264312620,6350415])]
 assert ldt['later_API_comparatives']['2024']['reclassified']==[] and len(ldt['liability_composition_notes'])==3
 assert [r['label'] for r in ivk22['raw_blank_rows_preserved']]==['장기매입채무 및 기타비유동채무','전환사채'] and all(r['values'][0] is None for r in ivk22['raw_blank_rows_preserved'])
 assert ivk22['securities_section']['only_debt_security_ever_listed'][8]=='전환' and len(ivk22['securities_section']['security_stock_tables'])==5
 assert ivk23['untyped_BS_note'] and len(ivk23['whole_BS_API_reconciliation'])==34 and ivk23['later_comparative_overlap']['liability_rows_agree']==11
 assert [x['exact_KRW'] for x in ivk23['security_stock_corroboration']].count(False)==1 and not any(x['used_as_primary_zero_evidence'] for x in ivk23['security_stock_corroboration'])
 for x in (ldt,ivk22,ivk23):assert x['lease_liabilities_excluded_from_nonlease_borrowings'] and x['no_thousand_KRW_rounding_residual_zero_inference']
 assert actual==json.loads(json.dumps(actual,ensure_ascii=False)) and '/Users/' not in json.dumps(actual)

def test_v25_outputs_and_original_cells_preserved(actual):
 by={r['corp_code']:r for r in RECORDS}
 for c in actual['promotions']:
  old=by[c['corp_code']]['financial'][c['field']];assert old['value'] is None and old['status']=='unmapped' and c['provenance']['original_missing_cell']==old
 assert by['00540571']['financial']['total_borrowings_2024']['status']=='ready'

def test_atomic_apply_roundtrip_unchanged_other_cells_and_raw(sandbox):
 root,_=sandbox;before=copy.deepcopy(RECORDS);rawhash={str(q.relative_to(RAW)):p.sha(q.read_bytes()) for q in RAW.rglob('*') if q.is_file()};stub(root)
 x=p.apply(RAW,RECORDS,root);assert x['report']['admission_gate']=='PASS' and len(x['report']['promotions'])==3 and RECORDS==before
 restore=copy.deepcopy(x['records']);old={r['corp_code']:r for r in before}
 for r in restore:
  for co,section,field in p.TARGETS:
   if r['corp_code']==co:
    cell=r[section][field];assert cell['provenance']['original_before_targeted_recovery_v26']==old[co][section][field] and cell['value']==0 and cell['status']=='ready';r[section][field]=old[co][section][field]
 assert restore==before and rawhash=={str(q.relative_to(RAW)):p.sha(q.read_bytes()) for q in RAW.rglob('*') if q.is_file()}

def test_partial_review_scope_admits_only_named_target(sandbox):
 root,_=sandbox;stub(root,targets=p.TARGETS[:1]);x=p.apply(RAW,RECORDS,root);assert x['report']['admission_gate']=='PASS' and len(x['report']['promotions'])==1
 assert next(r for r in x['records'] if r['corp_code']=='01414422')==next(r for r in RECORDS if r['corp_code']=='01414422')

@pytest.mark.parametrize('target',[['00540571','financial','total_borrowings_2023'],['00540571','financial','total_borrowings_2021'],['00127200','financial','total_borrowings_2022'],['01414422','financial','current_assets_2022']])
def test_unsupported_targets_refused(target):
 with pytest.raises(ValueError,match='unsupported_or_duplicate_admission_targets'):p.propose(RAW,RECORDS,ROOT,[target])

@pytest.mark.parametrize('target',p.TARGETS)
@pytest.mark.parametrize('state',['ready','conflict','quarantined','numeric'])
def test_nonmissing_target_refused(target,state):
 rows=copy.deepcopy(RECORDS);co,section,field=target;c=next(r for r in rows if r['corp_code']==co)[section][field]
 if state=='numeric':c['value']=123
 else:c['status']=state
 with pytest.raises(ValueError,match='target_not_missing'):p.propose(RAW,rows,ROOT,[target])

def test_company_deleted_population_refused():
 with pytest.raises(ValueError,match='fixed49'):p.propose(RAW,RECORDS[:-1],ROOT)

LDT='00540571/20230316000883/';IVK='01414422/20230322000082/'
FS_MUTATIONS=[
 ('ldt_unsidecared_byte_change',LDT+'ele21.html',lambda s:s.replace('210,106,577','210,106,578',1),False,'public_HTTP_sidecar_mismatch'),
 ('ldt_borrowing_row_injected',LDT+'ele21.html',lambda s:s.replace('　　기타유동부채','　　단기차입금',1),True,'liability_partition_changed_or_nonlease_debt_present'),
 ('ldt_liability_amount_changed',LDT+'ele21.html',lambda s:s.replace('210,106,577','210,106,578',1),True,'liability_subtotal_conflict'),
 ('ldt_period_header_shifted',LDT+'ele21.html',lambda s:s.replace('2022.12.31','2021.12.30',1),True,'public_BS_period_header_missing'),
 ('ldt_unit_thousand',LDT+'ele21.html',lambda s:s.replace('(단위 : 원)','(단위 : 천원)',1),True,'public_BS_scope_or_unit'),
 ('ivk_CB_row_nonblank',IVK+'ele21.html',lambda s:re.sub(r"(전환사채</P>\s*</TD>\s*<TD[^>]*>)　(</TD>)",r'\g<1>2,460,000,000\2',s,count=1),True,'debt_or_payable_row_not_blank'),
]
@pytest.mark.parametrize('name,rel,fn,refresh,reason',FS_MUTATIONS,ids=[m[0] for m in FS_MUTATIONS])
def test_public_financial_statement_counterexamples(sandbox,name,rel,fn,refresh,reason):
 root,raw=sandbox;edit_public(root,rel,fn,refresh);target=['00540571','financial','total_borrowings_2022'] if rel.startswith('0054') else ['01414422','financial','total_borrowings_2022']
 with pytest.raises(ValueError,match=reason):one(root,raw,target)

NOTE_MUTATIONS=[
 ('ldt_claim_removed',LDT+'ele22.html',lambda s:s.replace('차입금이 존재하지 않으며','차입금이 존재하며',1),'unreviewed_OFS_notes_changed_requires_review'),
 ('ivk_claim_qualified',IVK+'ele22.html',lambda s:s.replace('당기말 현재 차입금은 없으며','당기말 현재 장기차입금은 없으며',1),'unreviewed_OFS_notes_changed_requires_review'),
]
@pytest.mark.parametrize('name,rel,fn,reason',NOTE_MUTATIONS,ids=[m[0] for m in NOTE_MUTATIONS])
def test_notes_changes_require_new_review(sandbox,name,rel,fn,reason):
 root,raw=sandbox;edit_public(root,rel,fn);target=['00540571','financial','total_borrowings_2022'] if rel.startswith('0054') else ['01414422','financial','total_borrowings_2022']
 with pytest.raises(ValueError,match=reason):one(root,raw,target)

def test_claim_and_witness_checks_are_independent_of_notes_pin(sandbox,monkeypatch):
 root,raw=sandbox;edit_public(root,LDT+'ele22.html',lambda s:s.replace('차입금이 존재하지 않으며','차입금이 존재하며',1))
 spec=copy.deepcopy(p.PUBLIC);spec['00540571']['notes_sha256']=p.sha((root/p.SUPPLEMENTAL/LDT/'ele22.html').read_bytes());monkeypatch.setattr(p,'PUBLIC',spec)
 with pytest.raises(ValueError,match='company_wide_no_borrowing_claim_missing_or_ambiguous'):one(root,raw,['00540571','financial','total_borrowings_2022'])
 edit_public(root,LDT+'ele22.html',lambda s:s.replace('차입금이 존재하며','차입금이 존재하지 않으며',1).replace('장기미지급비용','장기차입금',1))
 spec['00540571']['notes_sha256']=p.sha((root/p.SUPPLEMENTAL/LDT/'ele22.html').read_bytes())
 with pytest.raises(ValueError,match='witness'):one(root,raw,['00540571','financial','total_borrowings_2022'])

def test_qualified_claim_rejected_even_if_pinned(monkeypatch):
 class Z:
  norm=staticmethod(lambda x:re.sub(r'\s+','',x))
 m=re.search(r'.+','<p>당사는 당기말 현재 차입금은 없으며, 다만 일부 차입이 있습니다.</p>')
 with pytest.raises(ValueError,match='claim_qualified'):p.unique_claim([m],'당사는당기말현재차입금은없으며',p.sha(m[0].encode()),'x',Z)

FAMILY_MUTATIONS=[
 ('ldt_correction_added_to_family',LDT+'main.html',lambda s:s.replace('<option value="rcpNo=20230316000883"','<option value="rcpNo=20230401000001">정정</option><option value="rcpNo=20230316000883"',1),'new_correction_or_family_change_requires_review'),
 ('ldt_company_changed',LDT+'main.html',lambda s:s.replace("openCorpInfoNew('00540571'","openCorpInfoNew('00540572'"),'public_company_mismatch'),
 ('ivk_listing_row_marked_correction','01414422/search_A001_2023_202406.html',lambda s:s.replace('(2022.12)','[기재정정] (2022.12)',1),'public_annual_listing_is_correction'),
 ('ivk_listing_extra_FY2022_body','01414422/search_A001_2023_202406.html',lambda s:re.sub(r'(<tr>(?:(?!</tr>).)*?\(2022\.12\)(?:(?!</tr>).)*?</tr>)',lambda m:m[1]+m[1].replace('20230322000082','20230601000001'),s,count=1,flags=re.S),'public_annual_listing_not_unique'),
 ('ldt_attachment_correction',LDT+'main.html',lambda s:s.replace('<option value="null">+첨부선택+</option>','<option value="null">+첨부선택+</option><option value="dcmNo=1">2023.04.01&nbsp; [정정] 감사보고서</option>',1),'attachment_correction_or_addition_requires_review'),
 ('ldt_correction_notice_extra_call',LDT+'main.html',lambda s:re.sub(r'(<head\b[^>]*>)',r'\1<script>alertJungJung("정정신고 있음")</script>',s,count=1,flags=re.I),'public_correction_notice_present_or_format_changed'),
 ('ldt_correction_notice_real_two_arg',LDT+'main.html',lambda s:re.sub(r'alertJungJung\(\s*""',r'alertJungJung("20230401000123"',s,count=1),'public_correction_notice_present_or_format_changed'),
 ('ldt_correction_notice_call_removed',LDT+'main.html',lambda s:re.sub(r'alertJungJung\(\s*""',r'alertJung("',s,count=1),'public_correction_notice_present_or_format_changed'),
 ('ldt_section_request_offset',LDT+'main.html',lambda s:s.replace("node2['offset'] = \"135814\"","node2['offset'] = \"135815\"",1),'public_section_request_mismatch'),
]
@pytest.mark.parametrize('name,rel,fn,reason',FAMILY_MUTATIONS,ids=[m[0] for m in FAMILY_MUTATIONS])
def test_public_identity_family_listing_counterexamples(sandbox,name,rel,fn,reason):
 root,raw=sandbox;edit_public(root,rel,fn);target=['00540571','financial','total_borrowings_2022'] if rel.startswith('0054') else ['01414422','financial','total_borrowings_2022']
 with pytest.raises(ValueError,match=reason):one(root,raw,target)

def test_later_comparative_and_reclassification_counterexamples(sandbox):
 root,raw=sandbox;t=['00540571','financial','total_borrowings_2022']
 def lease(d):next(a for a in d['list'] if a['sj_div']=='BS' and a['account_nm']=='리스부채')['frmtrm_amount']='14858082'
 edit_api(raw,'00540571',2023,lease)
 with pytest.raises(ValueError,match='reclassification_amount_conflict'):one(root,raw,t)
 shutil.copy2(RAW/'fs/00540571_2023_OFS.json',raw/'fs/00540571_2023_OFS.json');shutil.copy2(RAW/'fs/00540571_2023_OFS.request.json',raw/'fs/00540571_2023_OFS.request.json')
 def borrowing(d):d['list'].append({**next(a for a in d['list'] if a['account_nm']=='매입채무'),'account_id':'ifrs-full_ShorttermBorrowings','account_nm':'단기차입금','frmtrm_amount':'5000000','ord':'99'})
 edit_api(raw,'00540571',2023,borrowing)
 with pytest.raises(ValueError,match='later_comparative_has_unexplained_amount'):one(root,raw,t)

def test_api_hash_and_scope_counterexamples(sandbox):
 root,raw=sandbox;t=['01414422','financial','total_borrowings_2022']
 q=raw/'fs/01414422_2023_OFS.json';q.write_text(q.read_text().replace('19296186261','19296186262',1))
 with pytest.raises(ValueError,match='API_request_scope_or_hash_mismatch'):one(root,raw,t)
 shutil.copy2(RAW/'fs/01414422_2023_OFS.json',q);m=json.loads((raw/'fs/01414422_2023_OFS.request.json').read_text());m['request']['params']['fs_div']='CFS';write(raw/'fs/01414422_2023_OFS.request.json',m)
 with pytest.raises(ValueError,match='API_request_scope_or_hash_mismatch'):one(root,raw,t)

def test_ivk_fy2023_counterexamples(sandbox):
 root,raw=sandbox;t=['01414422','financial','total_borrowings_2023']
 def api(d):next(a for a in d['list'] if a['sj_div']=='BS' and a['account_nm']=='기타채무')['thstrm_amount']='5462804687'
 edit_api(raw,'01414422',2023,api)
 with pytest.raises(ValueError,match='whole_BS_API_row_missing_ambiguous_or_value_conflict'):one(root,raw,t)
 shutil.copy2(RAW/'fs/01414422_2023_OFS.json',raw/'fs/01414422_2023_OFS.json');shutil.copy2(RAW/'fs/01414422_2023_OFS.request.json',raw/'fs/01414422_2023_OFS.request.json')
 def later(d):next(a for a in d['list'] if a['sj_div']=='BS' and a['account_id']=='ifrs-full_Liabilities')['frmtrm_amount']='27801684781'
 edit_api(raw,'01414422',2024,later)
 with pytest.raises(ValueError,match='later_comparative_liability_conflict'):one(root,raw,t)
 shutil.copy2(RAW/'fs/01414422_2024_OFS.json',raw/'fs/01414422_2024_OFS.json');shutil.copy2(RAW/'fs/01414422_2024_OFS.request.json',raw/'fs/01414422_2024_OFS.request.json')
 x=raw/'document/20240319000028/20240319000028.xml';x.write_bytes(x.read_bytes().replace('차입금은 없으며'.encode(),'차입금은 있으며'.encode(),1))
 with pytest.raises(ValueError,match='archive XML mismatch'):one(root,raw,t)
 edit_public(root,'01414422/20240319000028/main.html',lambda s:s.replace('<option value="rcpNo=20240319000028"','<option value="rcpNo=20240501000001">정정</option><option value="rcpNo=20240319000028"',1))
 shutil.copy2(RAW/'document/20240319000028/20240319000028.xml',x)
 with pytest.raises(ValueError,match='new_correction_or_family_change_requires_review'):one(root,raw,t)

@pytest.mark.parametrize('fn,reason',[
 (lambda s:s.replace('(2023.12)','[기재정정] (2023.12)',1),'public_annual_listing_is_correction'),
 (lambda s:re.sub(r'(<tr>(?:(?!</tr>).)*?\(2023\.12\)(?:(?!</tr>).)*?</tr>)',lambda m:m[1]+m[1].replace('20240319000028','20240501000001'),s,count=1,flags=re.S),'public_annual_listing_not_unique'),
 (lambda s:s.replace('20240319000028','20240319000029'),'public_annual_listing_not_unique')])
def test_ivk_fy2023_listing_corrections_block(sandbox,fn,reason):
 root,raw=sandbox;edit_public(root,'01414422/search_A001_2023_202406.html',fn)
 with pytest.raises(ValueError,match=reason):one(root,raw,['01414422','financial','total_borrowings_2023'])

def test_ivk_fy2023_real_format_correction_notice_blocks(sandbox):
 root,raw=sandbox;edit_public(root,'01414422/20240319000028/main.html',lambda s:re.sub(r'alertJungJung\(\s*""',r'alertJungJung("20240401000123"',s,count=1))
 with pytest.raises(ValueError,match='public_correction_notice_present_or_format_changed'):one(root,raw,['01414422','financial','total_borrowings_2023'])

def test_ivk_fy2023_attachment_correction_blocks(sandbox):
 root,raw=sandbox;edit_public(root,'01414422/20240319000028/main.html',lambda s:s.replace('<option value="null">+첨부선택+</option>','<option value="null">+첨부선택+</option><option value="dcmNo=1">2024.04.01&nbsp; [첨부추가] 감사보고서</option>',1))
 with pytest.raises(ValueError,match='attachment_correction_or_addition_requires_review'):one(root,raw,['01414422','financial','total_borrowings_2023'])

MANIFEST_MUTATIONS=[
 ('fake_review_not_passed',lambda root,m,r:(r.update(passed=False),'production_independent_execution_not_proven')),
 ('review_counterexamples_too_few',lambda root,m,r:(r.update(counterexamples_passed=9),'production_independent_execution_not_proven')),
 ('review_code_sha_stale',lambda root,m,r:(r['reviewed_code_sha256'].update({'filter/targeted_recovery_v26.py':'0'*64}),'independent_review_scope_or_code_changed')),
 ('approved_value_changed',lambda root,m,r:(m['approved_promotions'][0].update(value=1),'admission_contract_changed')),
 ('target_added',lambda root,m,r:(m['scope']['admission_targets'].append(['00540571','financial','total_borrowings_2023']),'unsupported_or_duplicate_admission_targets')),
 ('raw_hash_changed',lambda root,m,r:(m['original_raw_files_sha256'].update({'company/00540571.json':'0'*64}),'admission_contract_changed')),
 ('review_outside_v26_folder',lambda root,m,r:(m['independent_review_artifact'].update(path='verification/independent_reviews/v25/targeted_recovery_independent_review.json'),'production_review_path_required')),
]
@pytest.mark.parametrize('name,fn',MANIFEST_MUTATIONS,ids=[m[0] for m in MANIFEST_MUTATIONS])
def test_manifest_and_review_tampering_blocks_with_specific_reason(sandbox,name,fn):
 root,_=sandbox;c,r=stub(root);m=json.loads((root/'targeted_recovery_manifest_v26.json').read_text());_,reason=fn(root,m,r)
 rp=root/'verification/independent_reviews/v26/unit_fixture.json';write(rp,r)
 if name not in ('review_outside_v26_folder',):m['independent_review_artifact']['sha256']=p.sha(rp.read_bytes())
 write(root/'targeted_recovery_manifest_v26.json',m)
 x=p.apply(RAW,RECORDS,root);assert x['report']['admission_gate']=='BLOCK' and x['records']==RECORDS
 assert any(reason in i for i in x['report']['integrity_issues']),x['report']['integrity_issues']

def test_missing_manifest_blocks_and_never_mutates():
 import tempfile
 with tempfile.TemporaryDirectory() as d:
  x=p.apply(RAW,RECORDS,Path(d));assert x['report']['admission_gate']=='BLOCK' and x['records']==RECORDS and x['report']['database_created'] is False

def test_shadow_dependency_module_refused(sandbox):
 root,_=sandbox;q=root/'filter/primary_debt_zero_v18.py';q.write_text(q.read_text()+'\n# shadow\n')
 with pytest.raises(ValueError,match='dependency_code_changed'):p.propose(RAW,RECORDS,root)
