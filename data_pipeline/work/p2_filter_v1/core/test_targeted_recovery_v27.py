"""Actual19 v27 source replay, bounded semantics, counterexamples and atomic admission."""
import copy,json,shutil,tempfile
from pathlib import Path
import pytest
from filter import targeted_recovery_v27 as p
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
RECORDS=json.loads((ROOT/'verification/current49_r6_v26/filter_candidates_v26.json').read_text())
EXPECTED={('00153861','total_borrowings_2023'):1391255533083,('00264671','total_borrowings_2024'):0,('00410915','total_borrowings_2022'):56561637755,
 ('00456218','total_borrowings_2022'):6900000000,('00456218','total_borrowings_2023'):0,('00456218','total_borrowings_2024'):3000000000,
 ('00492894','total_borrowings_2022'):6106198434,('00492894','total_borrowings_2023'):13491000000,('00492894','total_borrowings_2024'):70627907529,
 ('00763701','total_borrowings_2022'):0,('01090471','total_borrowings_2023'):22024592425,('01090471','total_borrowings_2024'):3120206947,
 ('01326792','total_borrowings_2023'):6800000000,('01326792','total_borrowings_2024'):10843399509,('01505186','total_borrowings_2022'):12900480443,
 ('01505186','total_borrowings_2023'):8861408104,('01168383','total_borrowings_2022'):157743221000,('01168383','total_borrowings_2024'):174413888000}
def write(path,value):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,ensure_ascii=False,indent=2))

@pytest.fixture(scope='module')
def actual():return p.propose(RAW,RECORDS,ROOT)

def receipts(co):
 out=set()
 for y in (2023,2024):
  d=json.loads((RAW/'fs'/f'{co}_{y}_OFS.json').read_text());out.add(d['list'][0]['rcept_no'])
 return out

@pytest.fixture
def sandbox(tmp_path):
 root=tmp_path/'pkg'
 for n in p.CODE_FILES+['expected_universe_v18.json','kbank_revenue_manifest_v23.json','employee_partition_manifest_v24.json','targeted_recovery_manifest_v25.json','targeted_recovery_manifest_v26.json']:
  q=root/n;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,q)
 raw=tmp_path/'raw';cos=sorted({t[0] for t in p.TARGETS})
 for co in cos:
  for rel in [f'company/{co}.json']+[f'fs/{co}_{y}_OFS{s}' for y in (2023,2024) for s in ('.json','.request.json')]:
   q=raw/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(RAW/rel,q)
  for r in receipts(co):
   for rel in [f'document/{r}.zip',f'document/{r}.request.json',f'document/{r}/{r}.xml']:
    q=raw/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(RAW/rel,q)
 return root,raw

def stub(root,raw=RAW,records=RECORDS,targets=None):
 c=p.contract(raw,records,root,targets);r={'review_type':'targeted_recovery_production_source_admission_independent_execution','reviewer':'unit-fixture-only-not-production-approval','passed':True,'actual_source_reextraction_passed':True,'counterexamples_passed':10,'reviewed_code_sha256':c['reviewed_code_sha256'],'contract_scope_sha256':p.digest(c)}
 n='verification/independent_reviews/v27/unit_fixture.json';write(root/n,r);c['independent_review_artifact']={'path':n,'sha256':p.sha((root/n).read_bytes())};write(root/'targeted_recovery_manifest_v27.json',c);return c,r

def edit_api(raw,co,fn):
 q=raw/'fs'/f'{co}_2024_OFS.json';d=json.loads(q.read_text());fn(d);q.write_text(json.dumps(d,ensure_ascii=False));m=json.loads(q.with_suffix('.request.json').read_text());m['sha256']=p.sha(q.read_bytes());write(q.with_suffix('.request.json'),m)
def row(d,name):return next(a for a in d['list'] if a['sj_div']=='BS' and a['account_nm']==name)
def one(root,raw,co,field):return p.propose(raw,RECORDS,root,[[co,'financial',field]])

def test_actual19_values_and_semantics(actual):
 got={(c['corp_code'],c['field']):c['value'] for c in actual['promotions']};assert got==EXPECTED
 for c in actual['promotions']:
  x=c['provenance'];assert x['lease_derivative_guarantee_excluded'] and x['original_missing_cell']['value'] is None and x['witnesses']
  if c['value_kind']==p.PARTIAL_KIND:
   assert x['precision_KRW']==1 and all(b['raw_value']=='' for b in x['blank_lines_preserved_as_blank']) and sum(int(o['raw_value']) for o in x['observed_exact_KRW_lines'])==c['value']
  else:
   assert c['corp_code']=='01168383' and x['precision_KRW']==1000 and x['unrounded_exact_KRW_claim'] is False and c['value']%1000==0
 assert actual==json.loads(json.dumps(actual,ensure_ascii=False)) and '/Users/' not in json.dumps(actual)

def test_v26_state_and_original_cells_preserved(actual):
 by={r['corp_code']:r for r in RECORDS}
 for c in actual['promotions']:
  old=by[c['corp_code']]['financial'][c['field']];assert old['value'] is None and old['status'] in ('unmapped','conflict') and c['provenance']['original_missing_cell']==old

def test_atomic_apply_roundtrip_unchanged_other_cells_and_raw(sandbox):
 root,_=sandbox;before=copy.deepcopy(RECORDS);stub(root)
 x=p.apply(RAW,RECORDS,root);assert x['report']['admission_gate']=='PASS' and len(x['report']['promotions'])==18 and RECORDS==before
 restore=copy.deepcopy(x['records']);old={r['corp_code']:r for r in before}
 for r in restore:
  for co,section,field in p.TARGETS:
   if r['corp_code']==co:
    cell=r[section][field];assert cell['provenance']['original_before_targeted_recovery_v27']==old[co][section][field] and cell['status']=='ready';r[section][field]=old[co][section][field]
 assert restore==before

def test_partial_review_scope_admits_only_named_target(sandbox):
 root,_=sandbox;stub(root,targets=p.TARGETS[:1]);x=p.apply(RAW,RECORDS,root);assert x['report']['admission_gate']=='PASS' and len(x['report']['promotions'])==1
 assert next(r for r in x['records'] if r['corp_code']=='01168383')==next(r for r in RECORDS if r['corp_code']=='01168383')

@pytest.mark.parametrize('target',[['01275665','financial','total_borrowings_2023'],['01168383','financial','total_borrowings_2023'],['00127200','financial','total_borrowings_2024'],['00153861','financial','total_borrowings_2024'],['01168383','financial','current_assets_2024']])
def test_unsupported_or_held_targets_refused(target):
 with pytest.raises(ValueError,match='unsupported_or_duplicate_admission_targets'):p.propose(RAW,RECORDS,ROOT,[target])

@pytest.mark.parametrize('target',[p.TARGETS[0],p.TARGETS[1],p.TARGETS[-1]])
@pytest.mark.parametrize('state',['ready','quarantined','numeric','reason'])
def test_target_state_change_refused(target,state):
 rows=copy.deepcopy(RECORDS);co,section,field=target;c=next(r for r in rows if r['corp_code']==co)[section][field]
 if state=='numeric':c['value']=123
 elif state=='reason':c['reason']='검토필요(차입금 합산 불확실)'
 else:c['status']=state
 with pytest.raises(ValueError,match='target_not_reviewed_missing_state'):p.propose(RAW,rows,ROOT,[target])

def test_canonical_partial_sum_change_refused():
 rows=copy.deepcopy(RECORDS);c=next(r for r in rows if r['corp_code']=='00410915')['financial']['total_borrowings_2022'];c['provenance']['추출부분합']='56561637756'
 with pytest.raises(ValueError,match='canonical_partial_sum_changed'):p.propose(RAW,rows,ROOT,[['00410915','financial','total_borrowings_2022']])

def test_company_deleted_population_refused():
 with pytest.raises(ValueError,match='fixed49'):p.propose(RAW,RECORDS[:-1],ROOT)

def test_blank_line_now_has_amount_blocks(sandbox):
 root,raw=sandbox;edit_api(raw,'00410915',lambda d:row(d,'교환사채').update(bfefrmtrm_amount='1'))
 with pytest.raises(ValueError,match='API_blank_line_now_has_amount'):one(root,raw,'00410915','total_borrowings_2022')

def test_blank_written_as_zero_also_blocks(sandbox):
 root,raw=sandbox;edit_api(raw,'00153861',lambda d:row(d,'비유동차입금및사채').update(frmtrm_amount='0'))
 with pytest.raises(ValueError,match='API_blank_line_now_has_amount'):one(root,raw,'00153861','total_borrowings_2023')

def test_observed_amount_change_blocks(sandbox):
 root,raw=sandbox;edit_api(raw,'00492894',lambda d:row(d,'유동 차입금(사채 포함)').update(thstrm_amount='34231000001'))
 with pytest.raises(ValueError,match='API_observed_amount_changed'):one(root,raw,'00492894','total_borrowings_2024')

def test_unsidecared_API_change_blocks(sandbox):
 root,raw=sandbox;q=raw/'fs/01090471_2024_OFS.json';q.write_text(q.read_text().replace('3120206947','3120206948',1))
 with pytest.raises(ValueError,match='API_request_scope_or_hash_mismatch'):one(root,raw,'01090471','total_borrowings_2024')

def test_composite_separate_borrowing_line_blocks(sandbox):
 root,raw=sandbox
 def add(d):d['list'].append({**row(d,'기타유동금융부채'),'account_id':'ifrs-full_ShorttermBorrowings','account_nm':'단기차입금','thstrm_amount':'1000','ord':'999'})
 edit_api(raw,'01168383',add)
 with pytest.raises(ValueError,match='separate_borrowing_line_present'):one(root,raw,'01168383','total_borrowings_2024')

def test_composite_amount_change_blocks(sandbox):
 root,raw=sandbox;edit_api(raw,'01168383',lambda d:row(d,'기타유동금융부채').update(bfefrmtrm_amount='190139770993'))
 with pytest.raises(ValueError,match='API_observed_amount_changed'):one(root,raw,'01168383','total_borrowings_2022')

@pytest.mark.parametrize('mutate',[lambda s:s['composite_items_thousand'][0].__setitem__(2,s['composite_items_thousand'][0][2]+3),
 lambda s:s['composite_note_totals_thousand'].__setitem__(0,s['composite_note_totals_thousand'][0]+1),
 lambda s:(s['composite_items_thousand'][0].__setitem__(2,s['composite_items_thousand'][0][2]+1),s['composite_note_totals_thousand'].__setitem__(0,s['composite_note_totals_thousand'][0]+1))],ids=['item_plus_3_thousand','subtotal_plus_1_thousand','item_and_subtotal_shifted'])
def test_composite_decomposition_conflict_blocks(monkeypatch,mutate):
 specs=copy.deepcopy(p.COMPOSITE);mutate(specs[1]);monkeypatch.setattr(p,'COMPOSITE',specs)
 with pytest.raises(ValueError,match='composite_decomposition_conflict|composite_item_not_printed_in_witness'):p.propose(RAW,RECORDS,ROOT,[['01168383','financial','total_borrowings_2024']])

def test_composite_borrowing_item_must_be_printed(monkeypatch):
 specs=copy.deepcopy(p.COMPOSITE);specs[1]['borrowing_items_thousand']['유동성전환사채']+=1;specs[1]['composite_items_thousand'][0][3]+=1;specs[1]['composite_note_totals_thousand'][0]+=1;monkeypatch.setattr(p,'COMPOSITE',specs)
 with pytest.raises(ValueError,match='composite_item_not_printed_in_witness'):p.propose(RAW,RECORDS,ROOT,[['01168383','financial','total_borrowings_2024']])

def test_note_total_conflict_blocks(monkeypatch):
 specs=copy.deepcopy(p.SPECS);s=next(x for x in specs if x['target'][0]=='00410915');s['note_total_thousand']+=2;monkeypatch.setattr(p,'SPECS',specs)
 with pytest.raises(ValueError,match='note_total_conflict'):p.propose(RAW,RECORDS,ROOT,[['00410915','financial','total_borrowings_2022']])

def test_exact_KRW_note_total_conflict_blocks(monkeypatch):
 specs=copy.deepcopy(p.SPECS);s=next(x for x in specs if x['target']==['01090471','financial','total_borrowings_2024']);s['note_total_KRW']+=1;monkeypatch.setattr(p,'SPECS',specs)
 with pytest.raises(ValueError,match='note_total_conflict'):p.propose(RAW,RECORDS,ROOT,[s['target']])

def test_document_XML_change_blocks_by_archive(sandbox):
 root,raw=sandbox;r=sorted(receipts('00456218'))[0];x=raw/f'document/{r}/{r}.xml';x.write_bytes(x.read_bytes().replace('단기차입금'.encode(),'단기차입금 '.encode(),1))
 with pytest.raises(ValueError,match='archive XML mismatch'):one(root,raw,'00456218','total_borrowings_2023')

@pytest.mark.parametrize('field,change,reason',[
 ('sha256','0'*64,'witness_scope_changed_requires_review'),
 ('offset',1,'witness_element_missing'),
 ('must',['존재하지않는문구'],'witness_required_text_missing'),
 ('must_not',['단기차입금'],'witness_forbidden_component_present')])
def test_witness_pins_are_enforced(monkeypatch,field,change,reason):
 specs=copy.deepcopy(p.SPECS);s=next(x for x in specs if x['target']==['00264671','financial','total_borrowings_2024']);s['witnesses'][0][field]=change;monkeypatch.setattr(p,'SPECS',specs)
 with pytest.raises(ValueError,match=reason):p.propose(RAW,RECORDS,ROOT,[s['target']])

def test_pinned_value_must_equal_observed_sum(monkeypatch):
 specs=copy.deepcopy(p.SPECS);s=next(x for x in specs if x['target'][0]=='00153861');s['value']+=1;monkeypatch.setattr(p,'SPECS',specs)
 with pytest.raises(ValueError,match='pinned_value_not_observed_sum'):p.propose(RAW,RECORDS,ROOT,[s['target']])

MANIFEST_MUTATIONS=[
 ('fake_review_not_passed',lambda m,r:(r.update(passed=False),'production_independent_execution_not_proven')),
 ('review_counterexamples_too_few',lambda m,r:(r.update(counterexamples_passed=9),'production_independent_execution_not_proven')),
 ('review_code_sha_stale',lambda m,r:(r['reviewed_code_sha256'].update({'filter/targeted_recovery_v27.py':'0'*64}),'independent_review_scope_or_code_changed')),
 ('approved_value_changed',lambda m,r:(m['approved_promotions'][0].update(value=1),'admission_contract_changed')),
 ('target_added',lambda m,r:(m['scope']['admission_targets'].append(['01275665','financial','total_borrowings_2024']),'unsupported_or_duplicate_admission_targets')),
 ('upstream_manifest_hash_changed',lambda m,r:(m['upstream_admissions_sha256'].update({'targeted_recovery_manifest_v26.json':'0'*64}),'admission_contract_changed')),
 ('review_outside_v27_folder',lambda m,r:(m['independent_review_artifact'].update(path='verification/independent_reviews/v26/targeted_recovery_independent_review_r3.json'),'production_review_path_required')),
]
@pytest.mark.parametrize('name,fn',MANIFEST_MUTATIONS,ids=[m[0] for m in MANIFEST_MUTATIONS])
def test_manifest_and_review_tampering_blocks_with_specific_reason(sandbox,name,fn):
 root,_=sandbox;c,r=stub(root,targets=p.TARGETS[:2]);m=json.loads((root/'targeted_recovery_manifest_v27.json').read_text());_,reason=fn(m,r)
 rp=root/'verification/independent_reviews/v27/unit_fixture.json';write(rp,r)
 if name!='review_outside_v27_folder':m['independent_review_artifact']['sha256']=p.sha(rp.read_bytes())
 write(root/'targeted_recovery_manifest_v27.json',m)
 x=p.apply(RAW,RECORDS,root);assert x['report']['admission_gate']=='BLOCK' and x['records']==RECORDS
 assert any(reason in i for i in x['report']['integrity_issues']),x['report']['integrity_issues']

def test_missing_manifest_blocks_and_never_mutates():
 with tempfile.TemporaryDirectory() as d:
  x=p.apply(RAW,RECORDS,Path(d));assert x['report']['admission_gate']=='BLOCK' and x['records']==RECORDS and x['report']['database_created'] is False

def test_shadow_dependency_module_refused(sandbox):
 root,_=sandbox;q=root/'filter/primary_debt_zero_v18.py';q.write_text(q.read_text()+'\n# shadow\n')
 with pytest.raises(ValueError,match='dependency_code_changed'):p.propose(RAW,RECORDS,root)
