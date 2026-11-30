"""Actual3 source replay, bounded semantics, immutable originals and atomic admission."""
import copy,json,re,shutil
from pathlib import Path
import pytest
from filter import targeted_recovery_v25 as p
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
RECORDS=json.loads((ROOT/'verification/current49_r6_v24/filter_candidates_v24.json').read_text())
def write(path,value):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,ensure_ascii=False,indent=2))
@pytest.fixture(scope='module')
def actual():return p.propose(RAW,RECORDS,ROOT)
@pytest.fixture
def sandbox(tmp_path):
 for n in p.CODE_FILES+['expected_universe_v18.json','kbank_revenue_manifest_v23.json','employee_partition_manifest_v24.json']:
  q=tmp_path/n;q.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/n,q)
 for n in ['supplemental_v23/kbank','supplemental_v25/ldt']:shutil.copytree(ROOT/n,tmp_path/n)
 return tmp_path

def stub(root,records=RECORDS,targets=None):
 c=p.contract(RAW,records,root,targets);r={'review_type':'targeted_recovery_production_source_admission_independent_execution','reviewer':'unit-fixture-only-not-production-approval','passed':True,'actual_source_reextraction_passed':True,'counterexamples_passed':10,'reviewed_code_sha256':c['reviewed_code_sha256'],'contract_scope_sha256':p.digest(c)}
 n='verification/independent_reviews/v25/unit_fixture.json';write(root/n,r);c['independent_review_artifact']={'path':n,'sha256':p.sha((root/n).read_bytes())};write(root/'targeted_recovery_manifest_v25.json',c);return c,r

def mutate_html(root,name,fn):
 q=root/'supplemental_v23/kbank'/name;s=q.read_text();changed=fn(s);assert changed!=s;q.write_text(changed);meta=q.with_suffix(q.suffix+'.http.json');v=json.loads(meta.read_text());v['sha256']=p.sha(q.read_bytes());write(meta,v)

def test_actual3_and_source_definition(actual):
 assert [(c['corp_code'],c['field'],c['value']) for c in actual['promotions']]==[('01203312','revenue_2022',558167000000),('00540571','total_borrowings_2024',0),('00540571','total_borrowings_2023',0)]
 k=actual['promotions'][0]['provenance'];assert not k['unrounded_exact_KRW_claim'] and k['reported_granularity_KRW']==1000000
 docs=k['source_families'];assert sum(len(d.get('all_reported_annual_rows',[])) for d in docs)==8
 rich=next(d['four_components'] for d in docs if 'four_components'in d);assert sum(rich['components_million_KRW'].values())==558167
 assert k['original_FY2022_IR_pdf_acquired'] is False and k['original_vs_later_restatement_equality_claim'] is False
 for c in actual['promotions'][1:]:
  x=c['provenance'];assert len(x['whole_BS_API_reconciliation'])==32 and len(x['complete_liability_rows'])==10 and len(x['financial_categories_and_other_liability_details'])==4
  assert x['undated_security_tables_not_used_as_zero_evidence'] and x['no_thousand_KRW_rounding_residual_zero_inference'] and x['lease_liabilities_excluded_from_nonlease_borrowings']
  assert x['raw_unmatched_blank_rows_preserved'] and all(all(v is None for v in r['values']) for r in x['raw_unmatched_blank_rows_preserved'])
  assert c['field']!='total_borrowings_2022'
 assert actual==json.loads(json.dumps(actual,ensure_ascii=False)) and '/Users/' not in json.dumps(actual)

def test_atomic_apply_json_roundtrip_unchanged_other_cells_and_raw(sandbox,actual):
 before=copy.deepcopy(RECORDS);rawhash={str(q.relative_to(RAW)):p.sha(q.read_bytes()) for q in RAW.rglob('*') if q.is_file()};stub(sandbox)
 x=p.apply(RAW,RECORDS,sandbox);assert x['report']['admission_gate']=='PASS' and len(x['report']['promotions'])==3
 assert json.loads(json.dumps(x,ensure_ascii=False))==x and RECORDS==before
 restore=copy.deepcopy(x['records']);old={r['corp_code']:r for r in before}
 for r in restore:
  for co,section,field in p.TARGETS:
   if r['corp_code']==co:
    cell=r[section][field];assert cell['provenance']['original_before_targeted_recovery_v25']==old[co][section][field];r[section][field]=old[co][section][field]
 assert restore==before and rawhash=={str(q.relative_to(RAW)):p.sha(q.read_bytes()) for q in RAW.rglob('*') if q.is_file()}

def test_separate_review_scope_can_admit_kbank_only_without_silent_LDT(sandbox):
 stub(sandbox,targets=p.TARGETS[:1]);x=p.apply(RAW,RECORDS,sandbox);assert x['report']['admission_gate']=='PASS' and len(x['report']['promotions'])==1
 assert next(r for r in x['records'] if r['corp_code']=='00540571')==next(r for r in RECORDS if r['corp_code']=='00540571')

@pytest.mark.parametrize('target',p.TARGETS)
@pytest.mark.parametrize('state',['ready','conflict','quarantined','numeric'])
def test_any_nonmissing_or_conflict_target_refuses_atomic_proposal(target,state):
 rows=copy.deepcopy(RECORDS);co,section,field=target;c=next(r for r in rows if r['corp_code']==co)[section][field]
 if state=='numeric':c['value']=123
 else:c['status']=state
 with pytest.raises(ValueError,match='target_not_missing'):p.propose(RAW,rows,ROOT)

@pytest.mark.parametrize('mutation,reason',[(lambda x:x.pop(),'fixed49_population_shape'),(lambda x:x[0].update(corp_code=x[1]['corp_code']),'fixed49_population_mismatch'),(lambda x:x[0].update(fs_div='CFS'),'panel_period_or_scope_mismatch'),(lambda x:x[0].update(fiscal_year=2023),'panel_period_or_scope_mismatch')])
def test_fixed_panel(mutation,reason):
 x=copy.deepcopy(RECORDS);mutation(x)
 with pytest.raises(ValueError,match=reason):p.propose(RAW,x,ROOT)

@pytest.mark.parametrize('targets',[[],p.TARGETS+p.TARGETS[:1],[['00540571','financial','total_borrowings_2022']],[['01203312','financial','revenue_2021']]])
def test_only_explicit_supported_targets(targets):
 with pytest.raises(ValueError,match='admission_targets'):p.propose(RAW,RECORDS,ROOT,targets)

@pytest.mark.parametrize('kind',['total','period','unit','definition','component','component_duplicate','correction','script'])
def test_actual_kbank_semantic_mutations_reject_despite_updated_HTTP_SHA(sandbox,kind):
 name='ipo_20260212001582_node14.html'
 if kind=='total':fn=lambda s:s.replace('558,167','558,166')
 elif kind=='period':fn=lambda s:s.replace('2022년','2021년')
 elif kind=='unit':fn=lambda s:s.replace('백만원','천원')
 elif kind=='definition':fn=lambda s:s.replace('영업수익은 이자수익','다른수익은 이자수익')
 elif kind=='component':fn=lambda s:s.replace('521,928','521,927')
 elif kind=='component_duplicate':
  def fn(s):
   m=next(m for m in re.finditer(r'<TR\b[^>]*>.*?</TR>',s,re.S|re.I) if '521,928'in m[0]);return s[:m.start()]+m[0].replace('521,928','521,927')+s[m.start():]
 elif kind=='correction':fn=lambda s:'<CORRECTION>'+s+'</CORRECTION>'
 else:fn=lambda s:'<script>'+s+'</script>'
 mutate_html(sandbox,name,fn)
 with pytest.raises(ValueError):p.propose(RAW,RECORDS,sandbox)

@pytest.mark.parametrize('kind',['scope','annual_date','legal_entity'])
def test_actual_kbank_financial_scope_mutations(sandbox,kind):
 changes={'scope':('연결재무제표','다른재무제표'),'annual_date':('2022.01.01','2022.04.01'),'legal_entity':('주식회사 케이뱅크','주식회사 다른뱅크')};a,b=changes[kind]
 mutate_html(sandbox,'ipo_20260212001582_node34.html',lambda s:s.replace(a,b))
 with pytest.raises(ValueError):p.propose(RAW,RECORDS,sandbox)

@pytest.mark.parametrize('kind',['source_sha','receipt','dcm','length'])
def test_actual_source_transport_metadata(sandbox,kind):
 q=sandbox/'supplemental_v23/kbank/ipo_20260212001582_node14.html.http.json';m=json.loads(q.read_text())
 if kind=='source_sha':m['sha256']='0'*64
 else:
  values={'receipt':('20260212001582','20260212001581'),'dcm':('11022093','11022092'),'length':('681819','681818')};a,b=values[kind];m['request_url']=m['request_url'].replace(a,b)
 write(q,m)
 with pytest.raises(ValueError,match='kbank_'):p.propose(RAW,RECORDS,sandbox)

@pytest.mark.parametrize('kind',['review_false','review_SHA','code_SHA','scope_SHA','list_review','unsafe_path','manifest_list','missing_manifest','raw_population','upstream','record_provenance'])
def test_admission_binding_failclosed_and_atomic(sandbox,kind):
 m,r=stub(sandbox);q=sandbox/'targeted_recovery_manifest_v25.json';review=sandbox/m['independent_review_artifact']['path'];rows=copy.deepcopy(RECORDS)
 if kind=='missing_manifest':q.unlink()
 elif kind=='manifest_list':write(q,[])
 elif kind=='unsafe_path':m['independent_review_artifact']['path']='../outside.json';write(q,m)
 elif kind=='review_SHA':m['independent_review_artifact']['sha256']='0'*64;write(q,m)
 elif kind=='upstream':(sandbox/'employee_partition_manifest_v24.json').write_text('{}')
 elif kind=='raw_population':rows.pop()
 elif kind=='record_provenance':rows[0]['employee_source_record']['v25_injected']='changed'
 else:
  if kind=='review_false':r['passed']=False
  elif kind=='code_SHA':r['reviewed_code_sha256']['filter/targeted_recovery_v25.py']='0'*64
  elif kind=='scope_SHA':r['contract_scope_sha256']='0'*64
  elif kind=='list_review':r=[]
  write(review,r);m['independent_review_artifact']['sha256']=p.sha(review.read_bytes());write(q,m)
 x=p.apply(RAW,rows,sandbox);assert x['report']['admission_gate']=='BLOCK' and x['report']['integrity_issues'] and x['report']['promotions']==[] and x['records']==rows

@pytest.mark.parametrize('kind',['partial_loan','floating_only','prior_year','during_year','consolidated','exception','explicit_bond','claim_deleted','note_table_deleted','note_changed','BS_one_won','API_row_dropped','BS_label','date_quarter'])
def test_actual_ldt_parser_semantic_guards(monkeypatch,kind):
 mods=p.modules(ROOT);n=mods['primary_debt_notes_v18'];original=n.load_source
 def load(raw,co,year):
  b=copy.deepcopy(original(raw,co,year))
  if co!='00540571' or year!=2024:return b
  s=b['source']
  replacements={'partial_loan':('회사는 보고기간종료일 현재 차입금이 존재하지 않으며','회사는 보고기간종료일 현재 장기차입금이 존재하지 않으며'),'floating_only':('회사는 보고기간종료일 현재 차입금이 존재하지 않으며','회사는 보고기간종료일 현재 변동금리차입금이 존재하지 않으며'),'prior_year':('회사는 보고기간종료일 현재','회사는 전기말 현재'),'during_year':('회사는 보고기간종료일 현재','회사는 보고기간중'),'consolidated':('회사는 보고기간종료일 현재','연결회사는 보고기간종료일 현재'),'exception':('차입금이 존재하지 않으며','일부 차입금 외에는 차입금이 존재하지 않으며'),'claim_deleted':('회사는 보고기간종료일 현재 차입금이 존재하지 않으며','관련 항목은 해당사항이 없으며'),'date_quarter':('2024.12.31 현재','2024.09.30 현재')}
  if kind in replacements:
   a,c=replacements[kind];assert a in s;s=s.replace(a,c)
  elif kind=='explicit_bond':s=s[:b['end']]+'<P>회사는 보고기간종료일 현재 사채 1,000,000원을 보유합니다.</P>'+s[b['end']:];b['end']+=len('<P>회사는 보고기간종료일 현재 사채 1,000,000원을 보유합니다.</P>')
  elif kind in {'note_table_deleted','note_changed'}:
   i=int(next(iter(p.LDT_NOTE_TABLES[2024])));m=re.match(r'<TABLE(?=\s|>)[^>]*>[\s\S]*?</TABLE>',s[i:]);replacement=' '*len(m[0]) if kind=='note_table_deleted' else m[0].replace('기타지급채무','차입금채무');s=s[:i]+replacement+s[i+len(m[0]):]
  elif kind=='BS_one_won':assert '190,225,010'in s;s=s.replace('190,225,010','190,225,011')
  elif kind=='API_row_dropped':b['api']['list']=[r for r in b['api']['list'] if r.get('account_nm')!='매입채무']
  elif kind=='BS_label':s=s.replace('기타 유동부채','차입금 및 사채')
  b['source']=s;return b
 monkeypatch.setattr(n,'load_source',load)
 with pytest.raises(ValueError,match='targeted_v25_ldt_'):p.propose(RAW,RECORDS,ROOT)

def test_LDT_2024_lease_blank_and_all_other_raw_blanks_preserved(actual):
 x=actual['promotions'][1]['provenance'];row=next(r for r in x['complete_liability_rows'][6:] if r['normalized_label']=='리스부채');assert row['values'][0] is None
 assert actual['promotions'][2]['provenance']['later_comparative_overlap']['liability_rows_agree']==10

def test_full_input_path_normalization_validates_source_identity_and_bytes():
 normalized=p.normalized_input_records(RAW,RECORDS);moved=copy.deepcopy(RECORDS)
 def move(x):
  if isinstance(x,dict):
   for k,v in x.items():
    if k=='path' and isinstance(v,str) and '/data/sample49_raw/' in v:x[k]='/portable/relocated/package/data/sample49_raw/'+v.split('/data/sample49_raw/',1)[1]
    else:move(v)
  elif isinstance(x,list):
   for v in x:move(v)
 move(moved);assert p.normalized_input_records(RAW,moved)==normalized
 bad=copy.deepcopy(moved);bad[0]['filing_revision_audit']['FS']['path']=bad[1]['filing_revision_audit']['FS']['path']
 with pytest.raises(ValueError,match='normalized_API_identity_mismatch'):p.normalized_input_records(RAW,bad)
 bad=copy.deepcopy(moved);bad[0]['filing_revision_audit']['FS']['sha256']='0'*64
 with pytest.raises(ValueError,match='normalized_evidence_bytes_mismatch'):p.normalized_input_records(RAW,bad)

def test_exact_annual_dates_reject_extra_period_text(sandbox):
 mutate_html(sandbox,'ipo_20260212001582_node34.html',lambda s:s.replace('2022.12.31','2022.12.31(분기기준)'))
 with pytest.raises(ValueError,match='five_value_reconciliation_failed'):p.propose(RAW,RECORDS,sandbox)

def test_custom_raw_folder_name_is_valid_when_exact_current_evidence_path(tmp_path):
 raw=tmp_path/'arbitrary_raw_folder';raw.symlink_to(RAW,target_is_directory=True);moved=copy.deepcopy(RECORDS)
 def move(x):
  if isinstance(x,dict):
   for key,v in x.items():
    if key=='path' and isinstance(v,str) and '/data/sample49_raw/' in v:x[key]=str(raw/v.split('/data/sample49_raw/',1)[1])
    else:move(v)
  elif isinstance(x,list):
   for v in x:move(v)
 move(moved);assert p.normalized_input_records(raw,moved)==p.normalized_input_records(RAW,RECORDS)
