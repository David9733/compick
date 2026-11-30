"""Actual10 bounded source partition and adversarial guards; no database writes."""
import copy,json,shutil
from pathlib import Path
import pytest
from filter import employee_partition_v24 as p
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
RECORDS=json.loads((ROOT/'verification/current49_r6_v23/filter_candidates_v23.json').read_text())
EXPECTED={'00125725':0,'00158963':0,'00264671':0,'00365758':0,'00407285':0,'00447487':0,'00492894':27,'00540571':0,'00543107':0,'01505186':0}
def write(path,x):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(x,ensure_ascii=False,indent=2))
@pytest.fixture(scope='module')
def actual():return p.propose(RAW,RECORDS,ROOT)
@pytest.fixture
def sandbox(tmp_path):
 for n in p.CODE_FILES+['expected_universe_v18.json']:
  dest=tmp_path/n;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,dest)
 return tmp_path

def stub(root,records=RECORDS):
 c=p.contract(RAW,records,root);r={'review_type':'employee_partition_production_source_admission_independent_execution','reviewer':'unit-fixture-not-production-review','passed':True,'actual_source_reextraction_passed':True,'counterexamples_passed':10,'reviewed_code_sha256':c['reviewed_code_sha256'],'contract_scope_sha256':p.digest(c)}
 path='verification/independent_reviews/v24/unit_review_fixture.json';write(root/path,r);c['independent_review_artifact']={'path':path,'sha256':p.sha((root/path).read_bytes())};write(root/'employee_partition_manifest_v24.json',c);return c,r

def table_inputs(cc='00492894'):
 old,_=p.dependencies(ROOT);r=copy.deepcopy(next(x for x in RECORDS if x['corp_code']==cc));text,api,_=old.source_binding(RAW,r);group=old.employee_group(text);table=old.inspect_table(text,group,api);return r,text,group,table,old

def test_actual10_derive_nine_zeros_and_one27_from_complete_partition(actual):
 assert {x['corp_code']:x['value'] for x in actual['promotions']}==EXPECTED
 for change in actual['promotions']:
  proof=change['provenance'];math=proof['partition_identity'];assert proof['same_snapshot_population_verified'] and proof['source_binding']['employee_base_date']=='2024-12-31'
  assert change['value_kind']=='derived_partition_sum' and math['company_contract_raw_blank']['value'] is None
  assert math['value']==math['total_direct_value']-math['indefinite_term_direct_value']==math['complete_detail_residual_sum']
  assert math['complete_detail_regular_sum']==math['indefinite_term_direct_value'] and math['complete_detail_total_sum']==math['total_direct_value']
  assert all(row['reported_contract_value'] is None for row in math['details'])

def test_short_time_ten_is_already_in_regular172_and_two_in_regular69(actual):
 c=next(x for x in actual['promotions'] if x['corp_code']=='00492894');math=c['provenance']['partition_identity']
 assert math['value']==27 and math['indefinite_term_direct_value']==172
 assert [row['identity_residual_diagnostic_only'] for row in math['details']]==[24,3]
 assert math['regular_short_is_included_subset_not_added']
 assert next(x for x in actual['promotions'] if x['corp_code']=='01505186')['value']==0

def test_existing_three_conflicts_are_never_promoted(actual):
 by={x['corp_code']:x for x in actual['proofs']}
 for cc in ['00763701','01275665','01494118']:assert not by[cc]['eligible'] and by[cc]['holds']==['employee_partition_existing_conflict_preserved']

def test_proposal_and_apply_JSON_roundtrip_and_immutable_originals(sandbox,actual):
 assert json.loads(json.dumps(actual,ensure_ascii=False))==actual
 before=copy.deepcopy(RECORDS);stub(sandbox);out=p.apply(RAW,RECORDS,sandbox)
 assert out['report']['admission_gate']=='PASS' and len(out['report']['promotions'])==10 and RECORDS==before
 assert json.loads(json.dumps(out,ensure_ascii=False))==out
 for row,old in zip(out['records'],before):
  if row['corp_code'] not in EXPECTED:assert row==old;continue
  cell=row['employee']['emp_contract'];assert cell['value']==EXPECTED[row['corp_code']] and cell['status']=='ready' and cell['value_kind']=='derived_partition_sum'
  assert cell['provenance']['original_before_employee_partition_v24']==old['employee']['emp_contract']
  check=copy.deepcopy(row);check['employee']['emp_contract']=old['employee']['emp_contract'];assert check==old
 assert '/Users/' not in json.dumps(actual)

@pytest.mark.parametrize('mutate,reason',[(lambda x:x.pop(),'fixed49_population_shape'),(lambda x:x.append(copy.deepcopy(x[0])),'fixed49_population_shape'),(lambda x:x[0].update(corp_code=x[1]['corp_code']),'fixed49_population_mismatch'),(lambda x:x[0].update(fiscal_year=2023),'panel_period_or_scope_mismatch'),(lambda x:x[0].update(fs_div='CFS'),'panel_period_or_scope_mismatch')])
def test_fixed_panel_mutations(mutate,reason):
 x=copy.deepcopy(RECORDS);mutate(x)
 with pytest.raises(ValueError,match=reason):p.propose(RAW,x,ROOT)

@pytest.mark.parametrize('field,status',[('emp_contract','ready'),('emp_contract','conflict'),('emp_contract','quarantined'),('emp_regular','unmapped'),('emp_total','conflict')])
def test_original_ready_or_conflict_and_missing_inputs_are_not_replaced(field,status):
 r=copy.deepcopy(next(r for r in RECORDS if r['corp_code']=='00492894'));r['employee'][field]['status']=status
 if field=='emp_contract' and status=='ready':r['employee'][field]['value']=27
 x=p.prove_record(RAW,r,ROOT);assert not x['eligible'] and x['candidate'] is None

@pytest.mark.parametrize('field',['emp_regular','emp_total'])
def test_ready_string_with_wrong_value_does_not_replace_actual_source(field):
 r=copy.deepcopy(next(r for r in RECORDS if r['corp_code']=='00492894'));r['employee'][field]['value']+=1
 x=p.prove_record(RAW,r,ROOT);assert not x['eligible']

@pytest.mark.parametrize('what',['negative','wrong_date','short_company','short_detail','known_detail_conflict','unknown_detail','source_summary_missing','extra_category'])
def test_new_partition_semantic_guards_on_actual_grid(what):
 r,text,group,t,old=table_inputs();grid=t['grid'];first=grid.header_rows
 if what=='negative':t['total']['emp_total']['value']=171;r['employee']['emp_total']['value']=171;reason='negative_contract_residual'
 elif what=='wrong_date':t['base_date_typed']='20240331';reason='snapshot_date_mismatch'
 elif what=='short_company':t['total']['contract_short']['value']=28;reason='company_contract_short_exceeds_residual'
 elif what=='short_detail':grid.grid[first,t['columns']['contract_short']]['raw_text']='25';reason='detail_contract_short_exceeds_residual'
 elif what=='known_detail_conflict':grid.grid[first,t['columns']['emp_contract']]['raw_text']='25';reason='known_detail_contract_conflict'
 elif what=='unknown_detail':grid.grid[first,t['columns']['emp_regular']]['raw_text']='-';reason='incomplete_detail_total_or_regular'
 elif what=='source_summary_missing':t['total']['emp_regular']['value']=None;reason='direct_total_or_regular_disagrees_with_ready'
 else:
  original=grid.header_path;grid.header_path=lambda c:['직원','직원수','기타근로자','전체'] if c==grid.width-1 else original(c);reason='not_exhaustive_two_way_count_headers'
 with pytest.raises(ValueError,match=reason):p.derive_table(r,text,group,t,old)

def test_known_detail_fixed_term_counts_can_only_corrobate_exact_27():
 r,text,group,t,old=table_inputs();grid=t['grid'];a=grid.header_rows;grid.grid[a,t['columns']['emp_contract']]['raw_text']='24';grid.grid[a+1,t['columns']['emp_contract']]['raw_text']='3'
 x=p.derive_table(r,text,group,t,old);assert x['value']==27 and x['known_detail_contract_sum']==27 and x['all_detail_contract_values_directly_known']

@pytest.mark.parametrize('notes,reason',[
 ('상기사항은 등기임원1명을 포함하고 파견근로자는 제외한 수치임.','outside_or_registered'),
 ('상기사항은 소속외근로자2명을 포함하고 도급근로자는 제외한 수치임.','outside_or_registered'),
 ('기간의 정함이 없는 근로자 전체는 단시간근로자를 제외한 인원입니다.','short_time_entire'),
 ('상기사항은 연평균 인원으로 작성하였습니다.','count_entity_period'),
 ('상기사항은 연구부문 인원만 표시하였습니다.','count_entity_period'),
 ('상기사항은 연결 기준으로 작성하였습니다.','count_entity_period'),
 ('상기사항은 FTE 환산 인원입니다.','count_entity_period'),
 ('합계에는 미등기임원 2명을 별도로 포함합니다.','count_population_not_uniform|field_specific_population'),
 ('기간제근로자에는 해외법인 직원을 제외합니다.','count_entity_period|field_specific_population'),
])
def test_count_population_note_actual_counterexamples(notes,reason):
 with pytest.raises(ValueError,match=reason):p.partition_note_scope([notes])

@pytest.mark.parametrize('notes',[
 '※상기사항은 미등기임원을 포함한 수치임.',
 '직원수는2024년12월31일현재재직인원기준이며미등기임원을포함하여작성하였습니다.',
 '연간급여총액에는 등기임원 급여가 포함되어 있습니다.',
 '1인평균급여액은 월평균 급여액으로 작성하였습니다.',
 '상기사항은 등기임원을 제외한 인원입니다.',
])
def test_uniform_nonregistered_and_salary_only_notes_controls(notes):assert p.partition_note_scope([notes])

@pytest.mark.parametrize('field',['api_rcept_no_v15','원문_rcept_no_v15','salary_doc_receipt_v17'])
def test_actual_receipt_binding_is_not_a_ready_value(field):
 r=copy.deepcopy(next(r for r in RECORDS if r['corp_code']=='00492894'));r['employee_source_record'][field]='20250331000930';x=p.prove_record(RAW,r,ROOT)
 assert not x['eligible'] and 'legacy_source_conditions_not_passed' in x['holds'][0]

@pytest.mark.parametrize('key',['original_raw_files_sha256','original_record_states_sha256','reviewed_code_sha256','approved_promotions','actual_source_proofs_sha256'])
def test_modified_approval_contract_blocks_all_without_partial_writes(sandbox,key):
 m,_=stub(sandbox);m[key]=None;write(sandbox/'employee_partition_manifest_v24.json',m);r=p.apply(RAW,RECORDS,sandbox)
 assert r['report']['admission_gate']=='BLOCK' and r['records']==RECORDS and r['report']['promotions']==[]
 assert 'admission_contract_changed:'+key in r['report']['integrity_issues'][0]

@pytest.mark.parametrize('key,value',[('review_type','research_only'),('passed',False),('counterexamples_passed',0),('actual_source_reextraction_passed',False),('contract_scope_sha256','0'*64)])
def test_research_or_unproven_independent_review_cannot_approve(sandbox,key,value):
 m,r=stub(sandbox);r[key]=value;path=sandbox/m['independent_review_artifact']['path'];write(path,r);m['independent_review_artifact']['sha256']=p.sha(path.read_bytes());write(sandbox/'employee_partition_manifest_v24.json',m);x=p.apply(RAW,RECORDS,sandbox)
 assert x['report']['admission_gate']=='BLOCK' and x['records']==RECORDS

@pytest.mark.parametrize('bad',[None,[],23])
def test_malformed_manifest_returns_BLOCK(sandbox,bad):
 write(sandbox/'employee_partition_manifest_v24.json',bad);x=p.apply(RAW,RECORDS,sandbox);assert x['report']['admission_gate']=='BLOCK' and x['records']==RECORDS
