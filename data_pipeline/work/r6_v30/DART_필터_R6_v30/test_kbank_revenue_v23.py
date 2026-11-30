"""Actual issuer source and adversarial admission regressions; never writes a DB."""
import copy,hashlib,json,shutil
from pathlib import Path
import pytest
from filter import kbank_revenue_v23 as k
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
RECORDS=json.loads((ROOT/'verification/current49_v20/filter_candidates_v18.json').read_text())
def write(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2))
@pytest.fixture
def sandbox(tmp_path):
 for name in k.source_files(ROOT)+k.CODE_FILES+['expected_universe_v18.json']:
  dest=tmp_path/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,dest)
 return tmp_path

def stub_review_manifest(root,records=RECORDS):
 # Test-only approval fixture in isolated tmp_path; not production source review.
 c=k.contract(RAW,records,root);review={'review_type':'production_source_admission_independent_execution','reviewer':'unit-fixture-not-a-production-review','passed':True,'actual_source_reextraction_passed':True,'counterexamples_passed':8,'reviewed_code_sha256':c['reviewed_code_sha256'],'contract_scope_sha256':k.digest(c)}
 path='verification/independent_reviews/v23/unit_fixture_review.json';write(root/path,review)
 c['independent_review_artifact']={'path':path,'sha256':k.sha((root/path).read_bytes())};write(root/'kbank_revenue_manifest_v23.json',c)
 return c,review

def alter_view(root,name,change):
 p=root/'supplemental_v23/kbank'/name;p.write_text(change(p.read_text()));side=p.with_name(p.name+'.http.json');x=k.read(side);x['sha256']=k.sha(p.read_bytes());write(side,x)

def test_actual_original_and_three_revisions_reextract_two_direct_totals():
 before=copy.deepcopy(RECORDS);r=k.propose(RAW,RECORDS,ROOT)
 assert [(x['field'],x['value']) for x in r['promotions']]==[('revenue_2024',1225769000000),('revenue_2023',946548000000)]
 assert RECORDS==before
 for p in r['promotions']:
  v=p['provenance'];assert len(v['source_families']['registration']['source_documents'])==3 and len(v['source_families']['prospectus']['source_documents'])==2 and len(v['same_period_financial_reconciliation'])==10
  assert v['fs_div']=='OFS' and v['reported_unit']=='백만원' and v['reported_granularity_KRW']==1_000_000
  assert v['unrounded_exact_KRW_claim'] is False and not Path(v['source_file']).is_absolute()

def test_atomic_admission_preserves_original_cells_and_other49_data(sandbox):
 stub_review_manifest(sandbox);before=copy.deepcopy(RECORDS);r=k.apply(RAW,RECORDS,sandbox)
 assert r['report']['admission_gate']=='PASS' and len(r['report']['promotions'])==2
 by={r['corp_code']:r for r in r['records']};original={r['corp_code']:r for r in RECORDS}
 for cc,row in by.items():
  if cc!=k.CORP:assert row==original[cc]
 for y,v in k.EXPECTED.items():
  cell=by[k.CORP]['financial'][f'revenue_{y}'];assert cell['value']==v*k.SCALE and cell['status']=='ready'
  assert cell['provenance']['original_before_source_recovery_v23']==original[k.CORP]['financial'][f'revenue_{y}']
 assert RECORDS==before and not r['report']['database_created']

@pytest.mark.parametrize('mutation,reason',[
 (lambda r:r.pop(),'fixed49_population'),
 (lambda r:r.append(copy.deepcopy(r[0])),'fixed49_population'),
 (lambda r:r[0].update(fiscal_year=2023),'record_period_or_scope'),
 (lambda r:r[0].update(fs_div='CFS'),'record_period_or_scope'),
])
def test_actual_record_population_period_scope_mutations(mutation,reason):
 records=copy.deepcopy(RECORDS);mutation(records)
 with pytest.raises(ValueError,match=reason):k.propose(RAW,records,ROOT)

@pytest.mark.parametrize('field',['revenue_2024','revenue_2023'])
def test_one_ready_or_observed_cell_prevents_both_promotions(field,sandbox):
 records=copy.deepcopy(RECORDS);c=next(r for r in records if r['corp_code']==k.CORP);c['financial'][field].update(value=1,status='ready')
 stub_review_manifest(sandbox,records);r=k.apply(RAW,records,sandbox)
 assert r['report']['admission_gate']=='BLOCK' and r['records']==records and r['report']['promotions']==[]
 assert 'cannot_overwrite_ready_or_observed_cell' in r['report']['integrity_issues'][0]

@pytest.mark.parametrize('queryold,querynew',[
 ('rcpNo=20260212001582','rcpNo=20260212001569'),('dcmNo=11022093','dcmNo=11022094'),('eleId=14','eleId=18'),('offset=988922','offset=988923'),('length=681819','length=681818'),('dtd=dart4.xsd','dtd=dart3.xsd')])
def test_sidecar_request_coordinates_are_not_just_file_names(sandbox,queryold,querynew):
 p=sandbox/'supplemental_v23/kbank/ipo_20260212001582_node14.html.http.json';s=k.read(p);s['request_url']=s['request_url'].replace(queryold,querynew);write(p,s)
 with pytest.raises(ValueError,match='viewer_request_binding_mismatch'):k.propose(RAW,RECORDS,sandbox)

def test_matching_sidecar_with_wrong_main_tree_node_rejected(sandbox):
 p=sandbox/'supplemental_v23/kbank/ipo_20260212001582_main.html';s=p.read_text();s=s.replace("node3['offset'] = \"988922\";","node3['offset'] = \"988923\";");p.write_text(s)
 side=p.with_name(p.name+'.http.json');x=k.read(side);x['sha256']=k.sha(p.read_bytes());write(side,x)
 with pytest.raises(ValueError,match='not_bound_to_actual_main_node'):k.propose(RAW,RECORDS,sandbox)

@pytest.mark.parametrize('name', ['ipo_20260113000727_node16.html','ipo_20260129000644_node18.html','ipo_20260204000483_node13.html','ipo_20260212001582_node14.html'])
def test_changed_same_year_revenue_in_any_revision_is_new_conflict(sandbox,name):
 alter_view(sandbox,name,lambda s:s.replace('1,225,769','1,225,768'))
 with pytest.raises(ValueError,match='reported_revenue_or_correction_conflict'):k.propose(RAW,RECORDS,sandbox)

def test_latest_duplicate_table_conflict_is_not_first_value_wins(sandbox):
 name='ipo_20260212001582_node14.html';p=sandbox/'supplemental_v23/kbank'/name;s=p.read_text();start=s.index('1,225,769');second=s.index('1,225,769',start+1)
 alter_view(sandbox,name,lambda s:s[:second]+s[second:].replace('1,225,769','1,225,768',1))
 with pytest.raises(ValueError,match='reported_revenue_or_correction_conflict'):k.propose(RAW,RECORDS,sandbox)

@pytest.mark.parametrize('old,new,reason',[
 ('2024년','2024년 3분기','direct_revenue_row_or_period_missing'),
 ('백만원','원','source_unit_not_million'),
 ('기타영업수익으로 구성되어 있습니다.','기타영업수익이 아닙니다.','four_component_definition_missing'),
 ('61,625','61,624','four_component_sum_mismatch'),
])
def test_period_unit_definition_component_mutations(sandbox,old,new,reason):
 alter_view(sandbox,'ipo_20260212001582_node14.html',lambda s:s.replace(old,new))
 with pytest.raises(ValueError,match=reason):k.propose(RAW,RECORDS,sandbox)

@pytest.mark.parametrize('tag',['script','style','CORRECTION'])
def test_excluded_current_table_cannot_be_rescued_by_its_own_numbers(sandbox,tag):
 def mutate(s):
  masked=k.mask_excluded(s);tables=k.Tables(masked).tables
  wanted=next(t for t in tables if any(row and k.norm(row[0])=='이자수익' for row in t['rows']) and any('1,225,769' in row for row in t['rows']))
  a,b=wanted['start'],wanted['end'];return s[:a]+f'<{tag}><{tag}>'+s[a:b]+f'</{tag}></{tag}>'+s[b:]
 alter_view(sandbox,'ipo_20260212001582_node14.html',mutate)
 with pytest.raises(ValueError,match='unique_defined_revenue_total_required'):k.propose(RAW,RECORDS,sandbox)

@pytest.mark.parametrize('old,new,reason',[
 ('연결재무제표','연결된재무제표','explicit_standalone_issuer_scope_missing'),
 ('31,183,399','31,183,398','same_period_financial_reconciliation_failed'),
 ('2024.01.01','2024.02.01','same_period_financial_reconciliation_failed'),
])
def test_scope_and_ten_value_or_annual_date_mutations(sandbox,old,new,reason):
 alter_view(sandbox,'ipo_20260212001582_node34.html',lambda s:s.replace(old,new))
 with pytest.raises(ValueError,match=reason):k.propose(RAW,RECORDS,sandbox)

def test_original_missing_receipt_cannot_be_relabelled():
 records=copy.deepcopy(RECORDS);c=next(r for r in records if r['corp_code']==k.CORP);c['financial']['revenue_2024']['provenance']['rcept_no']='20260323001560'
 with pytest.raises(ValueError,match='original_annual_receipt_mismatch'):k.propose(RAW,records,ROOT)

@pytest.mark.parametrize('mutation',[
 lambda m:m['approved_promotions'].pop(),
 lambda m:m['approved_promotions'][0].update(value=0),
 lambda m:m['supplemental_files_sha256'].pop(next(iter(m['supplemental_files_sha256']))),
 lambda m:m['original_raw_files_sha256'].pop(next(iter(m['original_raw_files_sha256']))),
 lambda m:m['reviewed_code_sha256'].update({'filter/kbank_revenue_v23.py':'0'*64}),
])
def test_approval_contract_mutation_is_atomic_and_specific(sandbox,mutation):
 m,_=stub_review_manifest(sandbox);mutation(m);write(sandbox/'kbank_revenue_manifest_v23.json',m);r=k.apply(RAW,RECORDS,sandbox)
 assert r['report']['admission_gate']=='BLOCK' and r['records']==RECORDS
 assert 'contract_component_changed:' in r['report']['integrity_issues'][0]

@pytest.mark.parametrize('key,value', [('passed',False),('review_type','research_review_only'),('counterexamples_passed',0),('actual_source_reextraction_passed',False),('contract_scope_sha256','0'*64)])
def test_old_research_or_unproven_review_does_not_admit(sandbox,key,value):
 m,r=stub_review_manifest(sandbox);r[key]=value;p=sandbox/m['independent_review_artifact']['path'];write(p,r);m['independent_review_artifact']['sha256']=k.sha(p.read_bytes());write(sandbox/'kbank_revenue_manifest_v23.json',m);out=k.apply(RAW,RECORDS,sandbox)
 assert out['report']['admission_gate']=='BLOCK' and out['records']==RECORDS
 assert any(x in out['report']['integrity_issues'][0] for x in ['execution_not_proven','review_scope_or_code_changed'])

def test_source_deleted_blocks_without_erasing_originals(sandbox):
 stub_review_manifest(sandbox);(sandbox/'supplemental_v23/kbank/ipo_20260212001582_node14.html').unlink();out=k.apply(RAW,RECORDS,sandbox)
 assert out['report']['admission_gate']=='BLOCK' and out['records']==RECORDS and out['report']['promotions']==[]

@pytest.mark.parametrize('bad',[None,[], 'PASS', 23])
def test_malformed_review_JSON_returns_BLOCK_without_crashing(sandbox,bad):
 m,_=stub_review_manifest(sandbox);p=sandbox/m['independent_review_artifact']['path'];write(p,bad);m['independent_review_artifact']['sha256']=k.sha(p.read_bytes());write(sandbox/'kbank_revenue_manifest_v23.json',m);r=k.apply(RAW,RECORDS,sandbox)
 assert r['report']['admission_gate']=='BLOCK' and r['records']==RECORDS
 assert 'kbank_JSON_object_required' in r['report']['integrity_issues'][0]

@pytest.mark.parametrize('bad',[None,[], 'approved'])
def test_malformed_manifest_JSON_is_a_concrete_block(sandbox,bad):
 write(sandbox/'kbank_revenue_manifest_v23.json',bad);r=k.apply(RAW,RECORDS,sandbox)
 assert r['report']['admission_gate']=='BLOCK' and r['records']==RECORDS
 assert 'kbank_JSON_object_required' in r['report']['integrity_issues'][0]

@pytest.mark.parametrize('filename',['ipo_20260212001582_node14.html.http.json','ipo_20260212001582_main.html.http.json'])
def test_malformed_sidecar_JSON_is_rejected_before_value_interpretation(sandbox,filename):
 write(sandbox/'supplemental_v23/kbank'/filename,[])
 with pytest.raises(ValueError,match='kbank_JSON_object_required'):k.propose(RAW,RECORDS,sandbox)

@pytest.mark.parametrize('mode',['unknown_latest','member_missing','wrong_selected','wrong_document_kind'])
def test_actual_main_family_members_and_selected_identity_are_not_silent(sandbox,mode):
 p=sandbox/'supplemental_v23/kbank/ipo_20260113000727_main.html';s=p.read_text()
 import re
 m=re.search(r'<select[^>]+id="family".*?</select>',s,re.S);old=m.group()
 if mode=='unknown_latest':new=old.replace('</select>','<option value="rcpNo=20260301000001" title="증권신고서(지분증권)">새정정</option></select>');reason='unreviewed_or_missing_filing_family_member'
 elif mode=='member_missing':new=old.replace('value="rcpNo=20260212001569"','value="null"');reason='unreviewed_or_missing_filing_family_member'
 elif mode=='wrong_selected':new=old.replace('value="rcpNo=20260113000727" selected','value="rcpNo=20260113000727"').replace('value="rcpNo=20260212001569"','value="rcpNo=20260212001569" selected');reason='actual_main_selected_family_receipt_mismatch'
 else:new=old.replace('title="증권신고서(지분증권)"','title="감사보고서"');reason='filing_family_document_type_mismatch'
 p.write_text(s[:m.start()]+new+s[m.end():]);side=p.with_name(p.name+'.http.json');x=k.read(side);x['sha256']=k.sha(p.read_bytes());write(side,x)
 with pytest.raises(ValueError,match=reason):k.propose(RAW,RECORDS,sandbox)

def test_latest_registration_is_amendment_only_not_fabricated_revenue_body():
 r=k.propose(RAW,RECORDS,ROOT);families=r['promotions'][0]['provenance']['source_families'];reg=families['registration'];pro=families['prospectus']
 assert reg['latest_receipt']=='20260212001569' and pro['latest_receipt']=='20260212001582'
 amendment=next(x for x in reg['source_documents'] if x['purpose']=='issue_terms_amendment')
 assert 'reported_rows' not in amendment and amendment['amendment_scope']['current_revenue_values_not_inferred_from_absence_alone']
 assert len(amendment['amendment_scope']['change_item_labels'])==26

@pytest.mark.parametrize('change',[lambda s:'<html><body>공모가액 확정</body></html>',lambda s:s.replace('공모가액 확정에 따른 기재사항 정정','영업수익 정정'),lambda s:s[:len(s)//2]])
def test_rehashed_amendment_absence_is_not_approval_of_changed_or_truncated_body(sandbox,change):
 alter_view(sandbox,'ipo_20260212001569_node1.html',change)
 with pytest.raises(ValueError,match='unreviewed_issue_terms_amendment_body_changed'):k.propose(RAW,RECORDS,sandbox)

@pytest.mark.parametrize('conflicting',[False,True])
def test_actual_latest_component_duplicate_cannot_hide_behind_dictionary_last_value(sandbox,conflicting):
 import re
 def mutate(s):
  table=next(t for t in k.Tables(k.mask_excluded(s)).tables if any(r and k.norm(r[0])=='이자수익' for r in t['rows']) and any('1,225,769' in row for row in t['rows']))
  a,b=table['start'],table['end'];chunk=s[a:b]
  row=next(m.group() for m in re.finditer(r'<TR\b[^>]*>.*?</TR>',chunk,re.I|re.S) if '기타영업수익' in k.visible(m.group()))
  fake=row.replace('80,495','80,494') if conflicting else row
  return s[:a]+chunk.replace(row,fake+row,1)+s[b:]
 alter_view(sandbox,'ipo_20260212001582_node14.html',mutate)
 with pytest.raises(ValueError,match='kbank_component_duplicate_conflict'):k.propose(RAW,RECORDS,sandbox)

def test_source_proposals_and_admission_are_JSON_roundtrip_stable(sandbox):
 # Source year-key dictionaries must already be JSON-native before export;
 # weakening the fresh comparison would hide a real release regression.
 proposed=k.propose(RAW,RECORDS,sandbox)
 assert json.loads(json.dumps(proposed,ensure_ascii=False))==proposed
 stub_review_manifest(sandbox);out=k.apply(RAW,RECORDS,sandbox)
 assert out['report']['admission_gate']=='PASS'
 assert json.loads(json.dumps(out,ensure_ascii=False))==out
 for change in proposed['promotions']:
  for family in change['provenance']['source_families'].values():
   for doc in family['source_documents']:
    for row in doc.get('reported_rows',[]):assert all(isinstance(y,str) for y in row['values'])
