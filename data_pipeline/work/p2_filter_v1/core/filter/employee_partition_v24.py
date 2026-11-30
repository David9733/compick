"""Strict typed employee partition identity. Not dash-to-zero or imputation.

Both direct R/T totals and every department/sex R/T pair are required. The source
has exactly R-entire/R-short/C-entire/C-short/T count leaves; short counts are
subsets. Source blanks and old cells remain in provenance. No DB operations.
"""
import copy,hashlib,importlib.util,json,math,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OLD_SHAS={'employee_header_grid_v19.py':'8c421111fd43f577c40db33857d074a7fba5bd68f27455ab13f07601f0b1c0c9','employee_admission_v19.py':'c11d3c634c7326b787942308a05e5b190731a90e73a5d3c9e711490fb501c76f'}
CODE_FILES=['filter/employee_partition_v24.py','test_employee_partition_v24.py']+['filter/'+n for n in OLD_SHAS]
VERSION='strict-employee-partition-identity-v24'
sha=lambda b:hashlib.sha256(b).hexdigest()
def digest(v):return sha(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
def require(ok,reason):
 if not ok:raise ValueError(reason)
def read(p):
 x=json.loads(Path(p).read_text());require(isinstance(x,dict),'employee_partition_JSON_object_required');return x
def safe(root,n):
 p=Path(n);require(not p.is_absolute() and '..' not in p.parts,'employee_partition_unsafe_path');q=(root/p).resolve();require(q.is_relative_to(root.resolve()),'employee_partition_path_escape');return q
def dependencies(root):
 loaded={}
 for name,expected in OLD_SHAS.items():
  require(sha((root/'filter'/name).read_bytes())==expected,'employee_partition_dependency_code_changed:'+name)
  actual=ROOT/'filter'/name;require(sha(actual.read_bytes())==expected,'employee_partition_runtime_dependency_bytes_changed:'+name)
  key=Path(name).stem
  if key in sys.modules:
   mod=sys.modules[key];require(getattr(mod,'__file__',None) is not None and Path(mod.__file__).resolve()==actual.resolve(),'employee_partition_runtime_dependency_origin_mismatch:'+name)
  else:
   spec=importlib.util.spec_from_file_location(key,actual);mod=importlib.util.module_from_spec(spec);sys.modules[key]=mod;spec.loader.exec_module(mod)
  loaded[key]=mod
 require(loaded['employee_admission_v19'].producer is loaded['employee_header_grid_v19'],'employee_partition_quality_dependency_shadowed')
 return loaded['employee_header_grid_v19'],loaded['employee_admission_v19']
def exact_count(v):return isinstance(v,int) and not isinstance(v,bool) and v>=0

def partition_note_scope(notes):
 """Uniform inclusion of nonregistered executives is supported; field-only
 population changes or outsiders/registered executives are not silently allowed.
 Salary population clauses remain separate from snapshot count clauses.
 """
 subjects=re.compile(r'(?P<salary>연간급여총액|급여총액|1인평균급여액|1인당평균급여액|평균급여액|보수총액)|(?P<subtype>기간의정함이없는근로자|기간제근로자|정규근로자|정규직|계약직)|(?P<total>합계|총원|전체인원)|(?P<all>직원수|직원현황|상기사항|상기현황|상기표|본표|위표)')
 people=r'미등기임원|(?<!미)등기임원|임원|소속외|파견|도급|해외법인|계열사|퇴직자|퇴사자|입사자'
 for paragraph in notes:
  text=re.sub(r'\s+','',paragraph);text=re.sub(r'제외하지않(?:는|은|음|습니다)?','포함',text)
  topics=list(subjects.finditer(text));segments=[]
  if not topics:segments=[('all',text)]
  else:
   if topics[0].start():segments.append(('all',text[:topics[0].start()]))
   for i,m in enumerate(topics):segments.append((m.lastgroup,text[m.start():topics[i+1].start() if i+1<len(topics) else len(text)]))
  # A child-only total statement is not a uniform count population declaration.
  if re.search(r'(?:합계|총원|기간제근로자|기간의정함이없는근로자).{0,25}(?:에만|만포함|별도포함|추가포함)',text):raise ValueError('employee_partition_count_population_not_uniform')
  for kind,segment in segments:
   if kind=='salary':continue
   require(not re.search(r'연결|종속회사|관계회사|계열사|해외법인|FTE|상근환산|시간제환산|연평균|월평균|기중평균|기간평균|월별평균|평균인원|일부사업|일부부문|특정부문|부문만|사업부만|본부만|인원만표시|(?:부문|사업부|본부).{0,12}(?:인원만|만표시|만기재|에한정)',segment,re.I),'employee_partition_count_entity_period_or_population_exception')
   short=re.search(r'단시간근로자',segment)
   if short:
    first=re.search(r'미포함|포함하지않|포함되지않|제외|포함',segment[short.end():])
    require(first is None or first[0] not in {'미포함','포함하지않','포함되지않','제외'},'employee_partition_short_time_entire_definition_conflict')
   if kind in {'subtype','total'} and re.search(people,segment) and re.search(r'포함|제외|추가|별도|합산',segment):raise ValueError('employee_partition_field_specific_population_exception')
   if kind=='all':
    # Explicit non-inclusion/exclusion of outsiders does not widen the population.
    for m in re.finditer(r'(?<!미)등기임원|소속외근로자|파견근로자|도급근로자|해외법인직원|계열사직원',segment):
     clause=segment[m.end():m.end()+100]
     first=re.search(r'미포함|불포함|비포함|포함하지않|포함되지않|제외|포함|추가|합산',clause)
     if first is not None and first[0] in {'미포함','불포함','비포함','포함하지않','포함되지않','제외'}:continue
     require(first is None or first[0] not in {'포함','추가','합산'},'employee_partition_outside_or_registered_executive_population_included')
 return True

def derive_table(record,text,group,table,source):
 grid=table['grid'];columns=table['columns'];totalrow=table['total_row'];obs=table['total']
 allowed=list(source.COUNT_PATHS.values());actual=[grid.header_path(c) for c in range(grid.width) if grid.header_path(c)[:2]==['직원','직원수']]
 require(len(actual)==len(allowed) and sorted(actual)==sorted(allowed),'employee_partition_not_exhaustive_two_way_count_headers')
 require(table['base_date_typed']=='20241231','employee_partition_snapshot_date_mismatch')
 old=record['employee'];previous=old['emp_contract']
 require(previous.get('value') is None and previous.get('status') not in {'ready','conflict','quarantined'},'employee_partition_cannot_overwrite_observed_ready_or_conflict')
 require(obs['emp_contract']['kind']=='literal_blank' and obs['emp_contract']['value'] is None,'employee_partition_direct_contract_value_requires_direct_path')
 for field in ['emp_regular','emp_total']:
  cell=old[field];require(cell.get('status')=='ready' and exact_count(cell.get('value')),'employee_partition_required_direct_count_not_ready')
  require(obs[field]['value'] is not None and obs[field]['value']==cell['value'],'employee_partition_direct_total_or_regular_disagrees_with_ready')
 R,T=obs['emp_regular']['value'],obs['emp_total']['value'];C=T-R
 require(C>=0,'employee_partition_negative_contract_residual')
 summary_short=obs['contract_short']['value'];require(summary_short is None or summary_short<=C,'employee_partition_company_contract_short_exceeds_residual')
 details=[];regular_sum=0;total_sum=0;derived_sum=0;known_contract_sum=0;known_short_sum=0;all_contract_known=True
 dept=grid.unique_column(['직원','사업부문']);sex=grid.unique_column(['직원','성별'])
 for r in range(grid.header_rows,totalrow):
  parsed={k:source.count_cell(grid.grid[r,c]['raw_text']) for k,c in columns.items()};rv=parsed['emp_regular']['value'];tv=parsed['emp_total']['value'];cv=parsed['emp_contract']['value'];cs=parsed['contract_short']['value']
  require(rv is not None and tv is not None,'employee_partition_incomplete_detail_total_or_regular')
  residual=tv-rv;require(residual>=0,'employee_partition_negative_detail_contract_residual')
  require(cv is None or cv==residual,'employee_partition_known_detail_contract_conflict')
  require(cs is None or cs<=residual,'employee_partition_detail_contract_short_exceeds_residual')
  if cv is None:all_contract_known=False
  else:known_contract_sum+=cv
  if cs is not None:known_short_sum+=cs
  regular_sum+=rv;total_sum+=tv;derived_sum+=residual
  details.append({'department':grid.grid[r,dept]['raw_text'],'gender':grid.grid[r,sex]['raw_text'],'reported_regular':rv,'reported_total':tv,'reported_contract_raw':parsed['emp_contract']['raw'],'reported_contract_value':cv,'reported_contract_short_value':cs,'identity_residual_diagnostic_only':residual,'source_cells':{key:source.cell_proof(grid.grid[r,columns[key]],table['table_start'],text) for key in ['emp_regular','emp_total','emp_contract']}})
 require(regular_sum==R and total_sum==T,'employee_partition_detail_company_population_sum_conflict')
 require(derived_sum==C,'employee_partition_company_and_detail_identity_disagree')
 require(known_contract_sum<=C and (not all_contract_known or known_contract_sum==C),'employee_partition_known_detail_sum_exceeds_or_disagrees_residual')
 require(known_short_sum<=C,'employee_partition_known_contract_short_sum_exceeds_residual')
 return {'value':C,'value_kind':'derived_partition_sum','semantic_metric':'fixed_term_employee_count_not_all_nonregular_workers','identity':'company_employee_total = indefinite_term_entire + fixed_term_entire; fixed_term_entire = total - indefinite_term_entire','total_direct_value':T,'indefinite_term_direct_value':R,'derived_fixed_term_value':C,'count_unit':'persons','regular_short_is_included_subset_not_added':True,'contract_short_is_included_subset_not_added':True,'company_contract_raw_blank':copy.deepcopy(obs['emp_contract']),'typed_headers':actual,'details':details,'known_detail_contract_sum':known_contract_sum,'known_detail_contract_short_sum':known_short_sum,'complete_detail_regular_sum':regular_sum,'complete_detail_total_sum':total_sum,'complete_detail_residual_sum':derived_sum,'all_detail_contract_values_directly_known':all_contract_known,'company_source_cells':{key:source.cell_proof(grid.grid[totalrow,columns[key]],table['table_start'],text) for key in ['emp_regular','emp_total','emp_contract']},'raw_blank_preserved':True,'detail_diagnostic_residuals_not_written_as_observations':True}

def prove_record(raw,record,root):
 out={'corp_code':record.get('corp_code'),'eligible':False,'candidate':None,'holds':[]}
 try:
  source,quality=dependencies(root);old=record.get('employee',{}).get('emp_contract',{})
  if old.get('status')=='ready' or old.get('value') is not None:out['holds']=['employee_partition_existing_value_preserved'];return out
  require(old.get('status') not in {'conflict','quarantined'},'employee_partition_existing_conflict_preserved')
  for f in ['emp_regular','emp_total']:require(record['employee'][f].get('status')=='ready','employee_partition_missing_ready_partition_input')
  originalproof=source.prove(raw,record);require(originalproof.get('source_conditions_passed') is True,'employee_partition_legacy_source_conditions_not_passed:'+originalproof.get('reason','unknown'))
  q=quality.classify_quality(raw,record,originalproof);require(q.get('classification_derivatives_allowed') is True and not q.get('holds') and not q.get('unsupported'),'employee_partition_count_quality_or_population_held')
  partition_note_scope(q['notes'])
  text,api,binding=source.source_binding(raw,record);group=source.employee_group(text);table=source.inspect_table(text,group,api);mathproof=derive_table(record,text,group,table,source)
  require(record['fiscal_year']==2024 and record['fs_div']=='OFS','employee_partition_period_or_scope_not_supported')
  proof={'version':VERSION,'source_binding':binding,'old_direct_parser_proof_sha256':digest(originalproof),'old_count_quality_proof_sha256':digest(q),'same_snapshot_population_verified':True,'employee_notes':q['notes'],'note_scope_gate':'PASS_uniform_population','employee_source_table':originalproof['source_table'],'partition_identity':mathproof,'original_before_identity_recovery':copy.deepcopy(old),'reported_blank_is_not_relabelled_observed_zero':True}
  value=mathproof['value'];out.update(eligible=True,candidate={'corp_code':record['corp_code'],'section':'employee','field':'emp_contract','value':value,'value_kind':'derived_partition_sum','reason':'strict_same_snapshot_complete_employee_term_partition_identity','provenance':proof},proof=proof)
 except (OSError,ValueError,KeyError,TypeError,AttributeError,StopIteration) as e:out['holds']=[str(e) if isinstance(e,ValueError) else 'employee_partition_source_failure:'+type(e).__name__]
 return out

def panel(root,records):
 require(isinstance(records,list) and len(records)==49 and all(isinstance(r,dict) for r in records),'employee_partition_fixed49_population_shape')
 source,_=dependencies(root);u=read(root/'expected_universe_v18.json');codes=next(p['company_codes'] for p in u['panels'] if p['fiscal_year']==2024 and p['scope']=='OFS')
 require(sha((root/'expected_universe_v18.json').read_bytes())==source.EXPECTED_UNIVERSE_SHA256,'employee_partition_expected_universe_changed')
 require(len({r.get('corp_code') for r in records})==49 and {r.get('corp_code') for r in records}==set(codes),'employee_partition_fixed49_population_mismatch')
 require(all(r.get('fiscal_year')==2024 and r.get('fs_div')=='OFS' for r in records),'employee_partition_panel_period_or_scope_mismatch')
 return sorted(codes)
def propose(raw,records,root=ROOT):
 raw=Path(raw).resolve();root=Path(root).resolve();panel(root,records);proofs=[prove_record(raw,r,root) for r in records];changes=[p['candidate'] for p in proofs if p['eligible']]
 require(len({p['corp_code'] for p in changes})==len(changes),'employee_partition_duplicate_candidate_company')
 result={'version':VERSION,'promotions':changes,'proofs':proofs,'source_candidate_count':len(changes),'database_created':False,'old_cells_modified':False}
 return json.loads(json.dumps(result,ensure_ascii=False))
def states_digest(records):
 rows=[]
 for r in records:
  cells=[]
  for section,values in r.items():
   if isinstance(values,dict):
    for name,c in values.items():
     if isinstance(c,dict) and 'value' in c and 'status' in c:cells.append([section,name,c.get('value'),c.get('status'),c.get('reason'),c.get('value_kind')])
  rows.append([r.get('corp_code'),r.get('fiscal_year'),r.get('fs_div'),sorted(cells)])
 return digest(sorted(rows))
def slim(changes):return [{k:p[k] for k in ['corp_code','section','field','value','value_kind']} for p in changes]
def contract(raw,records,root=ROOT):
 raw=Path(raw).resolve();root=Path(root).resolve();codes=panel(root,records);result=propose(raw,records,root)
 return {'version':24,'scope':{'fiscal_year':2024,'fs_div':'OFS','company_codes':codes},'original_raw_files_sha256':{str(p.relative_to(raw)):sha(p.read_bytes()) for p in sorted(raw.rglob('*')) if p.is_file()},'original_record_states_sha256':states_digest(records),'expected_universe_sha256':sha((root/'expected_universe_v18.json').read_bytes()),'reviewed_code_sha256':{n:sha(safe(root,n).read_bytes()) for n in CODE_FILES},'approved_promotions':slim(result['promotions']),'actual_source_proofs_sha256':digest(result['proofs'])}
def apply(raw,records,root=ROOT):
 root=Path(root).resolve();out=copy.deepcopy(records);report={'version':24,'admission_gate':'BLOCK','promotions':[],'integrity_issues':[],'database_created':False}
 try:
  m=read(root/'employee_partition_manifest_v24.json');expected=contract(raw,records,root);scope={k:v for k,v in m.items() if k!='independent_review_artifact'}
  if scope!=expected:
   different=[k for k in sorted(set(scope)|set(expected)) if scope.get(k)!=expected.get(k)];raise ValueError('employee_partition_admission_contract_changed:'+','.join(different))
  ref=m['independent_review_artifact'];p=safe(root,ref['path']);require(str(p.relative_to(root)).startswith('verification/independent_reviews/v24/'),'employee_partition_production_review_path_required');blob=p.read_bytes();review=read(p)
  require(sha(blob)==ref['sha256'],'employee_partition_independent_review_artifact_changed')
  require(review.get('review_type')=='employee_partition_production_source_admission_independent_execution' and isinstance(review.get('reviewer'),str) and bool(review['reviewer']) and review.get('passed') is True and review.get('actual_source_reextraction_passed') is True and review.get('counterexamples_passed',0)>=10,'employee_partition_production_independent_execution_not_proven')
  require(review.get('reviewed_code_sha256')==expected['reviewed_code_sha256'] and review.get('contract_scope_sha256')==digest(expected),'employee_partition_independent_review_scope_or_code_changed')
  fresh=propose(raw,records,root);require(slim(fresh['promotions'])==expected['approved_promotions'],'employee_partition_fresh_candidates_changed')
  by={r['corp_code']:r for r in out}
  for change in fresh['promotions']:
   r=by[change['corp_code']];old=copy.deepcopy(r['employee']['emp_contract']);require(old.get('value') is None and old.get('status') not in {'ready','conflict','quarantined'},'employee_partition_original_cell_no_longer_missing')
   r['employee']['emp_contract']={'value':change['value'],'status':'ready','reason':change['reason'],'value_kind':change['value_kind'],'provenance':{'original_before_employee_partition_v24':old,'source_recovery':change['provenance'],'independent_review_sha256':ref['sha256'],'review_scope_sha256':digest(expected)}}
  report.update(admission_gate='PASS',promotions=slim(fresh['promotions']),source_proofs=fresh['proofs'],contract_scope_sha256=digest(expected),source_evidence_gate='PASS')
 except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError,StopIteration) as e:out=copy.deepcopy(records);report['integrity_issues']=[str(e) if isinstance(e,ValueError) else 'employee_partition_admission_failure:'+type(e).__name__]
 return {'records':out,'report':report}
