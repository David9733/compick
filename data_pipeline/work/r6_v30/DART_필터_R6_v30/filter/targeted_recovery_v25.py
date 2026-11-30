"""Bounded FY2022 revenue and explicit no-borrowing source admission.
All targets require independent source/code review; no database operations.
"""
import copy,hashlib,json,re,sys,importlib.util
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
ROOT=Path(__file__).resolve().parents[1]
VERSION='targeted-source-recovery-v25'
TARGETS=[['01203312','financial','revenue_2022'],['00540571','financial','total_borrowings_2024'],['00540571','financial','total_borrowings_2023']]
DEPENDENCIES=['kbank_revenue_v23.py','primary_debt_notes_v18.py','primary_debt_zero_v18.py','employee_partition_v24.py','employee_header_grid_v19.py','employee_admission_v19.py']
CODE_FILES=['filter/targeted_recovery_v25.py','test_targeted_recovery_v25.py']+['filter/'+n for n in DEPENDENCIES]
sha=lambda b:hashlib.sha256(b).hexdigest()
def digest(v):return sha(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
def require(ok,reason):
 if not ok:raise ValueError('targeted_v25_'+reason)
def read(p):
 x=json.loads(Path(p).read_text());require(isinstance(x,dict),'JSON_object_required');return x
def safe(root,n):
 p=Path(n);require(not p.is_absolute() and '..' not in p.parts,'unsafe_path');q=(root/p).resolve();require(q.is_relative_to(root.resolve()),'path_escape');return q
def modules(root):
 for n in DEPENDENCIES:require(sha((root/'filter'/n).read_bytes())==sha((ROOT/'filter'/n).read_bytes()),'dependency_code_changed:'+n)
 loaded={}
 for name in ['kbank_revenue_v23','primary_debt_zero_v18','primary_debt_notes_v18','employee_partition_v24']:
  p=ROOT/'filter'/f'{name}.py'
  if name in sys.modules:mod=sys.modules[name];require(Path(mod.__file__).resolve()==p.resolve(),'dependency_origin_changed:'+name)
  else:
   spec=importlib.util.spec_from_file_location(name,p);mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod)
  loaded[name]=mod
 return loaded

def missing(record,field):
 c=record['financial'][field];require(isinstance(c,dict) and c.get('value') is None and c.get('status') not in {'ready','conflict','quarantined'},'target_not_missing:'+field);return copy.deepcopy(c)
def change(co,field,value,kind,proof):return {'corp_code':co,'section':'financial','field':field,'value':value,'value_kind':kind,'reason':'independently_reviewed_bounded_source_recovery_v25','provenance':proof}

def kbank_2022(records,root,mods):
 k=mods['kbank_revenue_v23'];r=next(r for r in records if r['corp_code']=='01203312');old=missing(r,'revenue_2022');docs=k.bound_sources(root);proofs=[]
 for d in docs:
  e={key:d[key] for key in ['purpose','filing_family','receipt','document_id','node','file','source_sha256','http_sidecar','request_url']}
  if d['purpose']=='issue_terms_amendment':e['amendment_scope']=k.amendment_scope(d)
  elif d['purpose']=='direct_revenue':
   found=[];rich=[]
   for t in d['tables']:
    for hi,h in enumerate(t['rows'][:3]):
     cols=[i for i,c in enumerate(h) if k.norm(c)=='2022년']
     if not cols:continue
     for row in t['rows'][hi+1:]:
      if not row or k.norm(row[0])!='영업수익':continue
      vs=[k.number(row[i]) for i in cols if i<len(row) and re.fullmatch(r'[\d,]+',k.norm(row[i]))]
      require(len(vs)==1,'kbank_2022_year_amount_ambiguous');require(vs[0]==558167,'kbank_2022_direct_revenue_conflict')
      found.append({'reported_2022':vs[0],'row':row,'table_char_range':[t['start'],t['end']],'unit':k.require_unit(d['masked'],t)})
    if d['receipt']!='20260212001582':continue
    groups={}
    for row in t['rows']:
     if row:groups.setdefault(k.norm(row[0]),[]).append(row)
    if not all(n in groups for n in k.COMPONENTS):continue
    if '최근3년및당해사업연도영업수익현황' not in k.norm(k.visible(d['masked'][max(0,t['start']-600):t['start']])):continue
    require(all(len(groups[n])==1 for n in k.COMPONENTS),'kbank_2022_component_duplicate_conflict')
    cols=[i for i,c in enumerate(t['rows'][0]) if k.norm(c)=='2022년'];require(cols,'kbank_2022_component_period_missing');col=cols[0]
    values={n:k.number(groups[n][0][col]) for n in k.COMPONENTS};require(all(isinstance(v,int) and v>=0 for v in values.values()) and sum(values.values())==558167,'kbank_2022_component_sum_conflict')
    definition='영업수익은이자수익,수수료수익,당기손익-공정가치측정금융자산관련이익,기타영업수익으로구성되어있습니다.'
    require(definition in k.norm(k.visible(d['masked'][t['end']:t['end']+1800])),'kbank_2022_definition_missing')
    rich.append({'components_million_KRW':values,'table_char_range':[t['start'],t['end']]})
   require(found,'kbank_2022_direct_annual_rows_missing');e['all_reported_annual_rows']=found
   if d['receipt']=='20260212001582':require(len(rich)==1,'kbank_2022_unique_defined_total_required');e['four_components']=rich[0]
  else:
   text=k.norm(k.visible(d['masked']))
   require(all(s in text for s in ['연결재무제표증권신고서제출일현재해당사항없습니다.','연결재무제표주석증권신고서제출일현재해당사항없습니다.','주식회사케이뱅크']),'kbank_2022_OFS_issuer_missing')
   checks=[]
   for f,label in {'assets':'자산총계','liabilities':'부채총계','equity':'자본총계','op_income':'영업이익','net_income':'당기순이익'}.items():
    hits=[]
    for t in d['tables']:
     if len(t['rows'])<3:continue
     for col,c in enumerate(t['rows'][0]):
      if k.norm(c) not in {'제7기','제7기말'}:continue
      dates=k.norm(t['rows'][1][col]) if col<len(t['rows'][1]) else '';needed='2022.12.31' if f in {'assets','liabilities','equity'} else '2022.01.01~2022.12.31'
      if (dates.removesuffix('현재') if f in {'assets','liabilities','equity'} else dates)!=needed:continue
      for row in t['rows'][2:]:
       if row and col<len(row) and re.sub(r'^[^가-힣]+','',k.norm(row[0]))==label:k.require_unit(d['masked'],t);hits.append({'nominal_KRW':k.number(row[col])*1000000,'dates':dates,'row':row,'table_char_range':[t['start'],t['end']]})
    cell=r['financial'][f+'_2022'];require(cell.get('status')=='ready' and isinstance(cell.get('value'),(int,float)) and not isinstance(cell.get('value'),bool) and hits and all(h['nominal_KRW']==cell['value'] for h in hits),'kbank_2022_five_value_reconciliation_failed:'+f);checks.append({'field':f,'value':cell['value'],'hits':hits})
   e['annual_OFS_five_value_reconciliation']=checks
  proofs.append(e)
 return change('01203312','revenue_2022',558167000000,'direct_reported_total',{'version':VERSION,'reported_amount':558167,'reported_unit':'백만원','currency':'KRW','scale_to_KRW':1000000,'reported_granularity_KRW':1000000,'unrounded_exact_KRW_claim':False,'period_start':'2022-01-01','period_end':'2022-12-31','fs_div':'OFS','original_missing_cell':old,'source_families':proofs,'source_timing':'subsequent_2026_IPO_FY2022_comparative','original_FY2022_IR_pdf_acquired':False,'original_vs_later_restatement_equality_claim':False})

LDT_NOTE_TABLES={2024: {'287329': '4306ed296a32de6429cf08baf99153cd6fae49140e68793c9c12ce17ba45f8d5', '306325': '89b813bd414b5ad223a015c997732e7512857c072245feffd3b006781099943c', '374321': 'bf9b75b8089d37e4eadd195d26ba884439e352462eb335fd482c049166df3c09', '377762': 'b8f57f72eeebeb55bacb956fc2404ee787b3aec9246d6f59062cb6dd1e257a11'}, 2023: {'226072': '15b724967f9e53c2026221fde3f6fc8c457f16017a2431985bfe227b72e2d87e', '242882': '47c419a3c64696335427c22302ef82307f8ec2cf1258827c6d7f9d5a2375ee29', '305536': '6a39e48e51d1a400f646044d112a51aeb50102252e53b2e0ffee929399bff3f8', '308639': '7bcec8c51bf176d961e556016aa57dd38dbc329a588ddf6b9064f670322122c3'}}
LDT_REVIEWED_NOTES_SHA={2024: '58ecb9c001a619f7084c559b8eeab3e08e56b5d1f431dc448566aab9d221563c', 2023: '043d9ee83eb82092afe94ebb42fef936b26f130c5465ac417300ffa7050c1391'}
LDT_CLAIM_SHA='b065d93d365597cd1a1dbda6a0de9de661cda4e118ad4dc1a7f4651c994f0f9d'

def ldt_proof(raw,year,record,root,mods):
 n=mods['primary_debt_notes_v18'];z=mods['primary_debt_zero_v18'];k=mods['kbank_revenue_v23'];field=f'total_borrowings_{year}';old=missing(record,field)
 api_path=raw/'fs'/f'00540571_{year}_OFS.json';meta=read(api_path.with_suffix('.request.json'));params={'corp_code':'00540571','bsns_year':str(year),'reprt_code':'11011','fs_div':'OFS'}
 require(meta.get('request',{}).get('endpoint')=='fnlttSinglAcntAll.json' and meta['request'].get('params')==params,'ldt_API_request_scope_mismatch')
 require(meta.get('sha256')==sha(api_path.read_bytes()),'ldt_API_response_hash_mismatch');b=n.load_source(raw,'00540571',year);s=k.mask_excluded(b['source']);rcp=b['source_receipt']
 require(rcp=={2024:'20250319000751',2023:'20240319000545'}[year],'ldt_unreviewed_receipt')
 company=read(raw/'company/00540571.json');require(company.get('status')=='000' and company.get('corp_code')=='00540571','ldt_company_metadata_mismatch')
 main=root/'supplemental_v25/ldt'/f'{rcp}.html';side=read(main.with_suffix('.request.json'));blob=main.read_bytes()
 require(side.get('endpoint')=='https://dart.fss.or.kr/dsaf001/main.do' and side.get('params')=={'rcpNo':rcp} and side.get('status')==200 and side.get('sha256')==sha(blob),'ldt_public_main_HTTP_mismatch')
 h=blob.decode();require(re.search(r"openCorpInfoNew\(['\"]00540571['\"]",h),'ldt_public_company_mismatch')
 family=re.search(r'<select[^>]*id="family"[^>]*>(.*?)</select>',h,re.S);require(family is not None,'ldt_public_family_missing');members=re.findall(r'<option[^>]*value="rcpNo=(\d+)"[^>]*>',family[1]);require(members==[rcp],'ldt_new_correction_requires_review')
 bs=re.findall(r'<TABLE-GROUP\b[^>]*ACLASS="\{XBRL\}BS_S"[^>]*>[\s\S]*?</TABLE-GROUP>',s);require(len(bs)==1,'ldt_unique_OFS_BS_required')
 header=n.clean(bs[0][:2000]);require('단위 : 원' in header or '단위: 원' in header,'ldt_BS_unit_not_KRW')
 for y in [year,year-1,year-2]:require(f'{y}.12.31' in header,'ldt_BS_period_header_missing')
 rows=[]
 for row in n.cells(bs[0]):
  if len(row)!=4 or not row[0]['text']:continue
  rows.append({'label':row[0]['text'],'normalized_label':z.norm(row[0]['text']),'raw_values':[c['text'] for c in row[1:]],'values':[z.number(c['text']) for c in row[1:]]})
 api=[a for a in b['api']['list'] if a['sj_div']=='BS'];require(b['api'].get('status')=='000' and len(api)==32,'ldt_BS_API_row_count_changed');used=set();matched=[]
 for a in api:
  vals=[z.number(a.get(t,'')) for t in ['thstrm_amount','frmtrm_amount','bfefrmtrm_amount']];hits=[i for i,r in enumerate(rows) if r['normalized_label']==z.norm(a['account_nm']) and r['values']==vals]
  require(len(hits)==1 and hits[0] not in used,'ldt_whole_BS_API_row_missing_ambiguous_or_value_conflict');used.add(hits[0]);matched.append({'account_id':a['account_id'],'account_name':a['account_nm'],'source_index':hits[0],'values':vals})
 left=[r for i,r in enumerate(rows) if i not in used]
 require(len(left)==4 and {r['normalized_label'] for r in left}=={'자산','부채','자본','기타비유동자산'} and all(all(v is None for v in r['values']) for r in left),'ldt_unmatched_BS_rows_not_empty_titles_or_asset')
 starts=[i for i,r in enumerate(rows) if r['normalized_label']=='부채'];ends=[i for i,r in enumerate(rows) if r['normalized_label']=='자본'];require(len(starts)==len(ends)==1 and starts[0]<ends[0],'ldt_BS_liability_boundary_ambiguous');liab=rows[starts[0]+1:ends[0]]
 labels=['유동부채','매입채무','기타지급채무','리스부채','기타유동부채','비유동부채','기타지급채무','리스부채','기타비유동부채','부채총계']
 require([r['normalized_label'] for r in liab]==labels,'ldt_liability_partition_changed_or_nonlease_debt_present')
 require(all(any(m['source_index']==rows.index(r) for m in matched) for r in liab),'ldt_liability_row_not_API_reconciled')
 # A missing lease cell stays None; known-row arithmetic is diagnostic only.
 # The nonlease-debt zero rests on explicit claim + pinned full scope, not residual.
 for subtotal,children in [(0,[1,2,3,4]),(5,[6,7,8])]:
  vals=[liab[i]['values'][0] for i in children];require(all((isinstance(liab[i]['values'][0],int) and liab[i]['values'][0]>=0) or (liab[i]['values'][0] is None and liab[i]['normalized_label']=='리스부채') for i in children),'ldt_current_liability_component_not_observed');require(sum(v for v in vals if v is not None)==liab[subtotal]['values'][0],'ldt_current_liability_partition_conflict')
 require(liab[0]['values'][0]+liab[5]['values'][0]==liab[9]['values'][0],'ldt_total_liability_partition_conflict')
 claims=[]
 for m in re.finditer(r'<P\b[^>]*>[\s\S]*?</P>',s[b['start']:b['end']]):
  if '회사는보고기간종료일현재차입금이존재하지않으며' in z.norm(n.clean(m[0])):claims.append({'offset':b['start']+m.start(),'text':n.clean(m[0]),'fragment_sha256':sha(m[0].encode())})
 require(len(claims)==1,'ldt_company_wide_current_no_borrowing_claim_missing_or_ambiguous');require(claims[0]['fragment_sha256']==LDT_CLAIM_SHA,'ldt_absence_claim_scope_changed_requires_review')
 witnesses=[]
 for offset,expected in LDT_NOTE_TABLES[year].items():
  i=int(offset);m=re.match(r'<TABLE(?=\s|>)[^>]*>[\s\S]*?</TABLE>',s[i:]);require(m is not None and sha(m[0].encode())==expected,'ldt_financial_category_or_detail_scope_changed_requires_review')
  require(b['start']<i<b['end'],'ldt_note_outside_OFS_scope');witnesses.append({'offset':i,'table_sha256':expected,'text':n.clean(m[0]),'precision':'reported_thousand_KRW_not_exact_residual_zero_proof'})
 require(sha(s[b['start']:b['end']].encode())==LDT_REVIEWED_NOTES_SHA[year],'ldt_unreviewed_OFS_notes_changed_requires_review')
 overlap=None
 if year==2023:
  later=n.load_source(raw,'00540571',2024);groups=re.findall(r'<TABLE-GROUP\b[^>]*ACLASS="\{XBRL\}BS_S"[^>]*>[\s\S]*?</TABLE-GROUP>',k.mask_excluded(later['source']));require(len(groups)==1,'ldt_later_comparative_BS_missing')
  laterrows=[r for r in n.cells(groups[0]) if len(r)==4 and r[0]['text']];a=next(i for i,r in enumerate(laterrows) if z.norm(r[0]['text'])=='부채');bb=next(i for i,r in enumerate(laterrows) if z.norm(r[0]['text'])=='자본');laterliab=laterrows[a+1:bb]
  require(len(laterliab)==10 and all(z.norm(lr[0]['text'])==r['normalized_label'] and z.number(lr[2]['text'])==r['values'][0] for lr,r in zip(laterliab,liab)),'ldt_2023_later_comparative_liability_conflict')
  overlap={'later_receipt':later['source_receipt'],'later_source_sha256':later['source_sha256'],'year':2023,'liability_rows_agree':10,'does_not_extend_to_2022':True}
 proof={'version':VERSION,'corp_code':'00540571','fiscal_year':year,'fs_div':'OFS','receipt':rcp,'source_sha256':b['source_sha256'],'source_XML_path':f'document/{rcp}/{rcp}.xml','API_path':str(api_path.relative_to(raw)),'API_sha256':sha(api_path.read_bytes()),'public_family':{'main_path':str(main.relative_to(root)),'main_sha256':sha(blob),'members':members,'attachments_are_distinct':True},'later_comparative_overlap':overlap,'reviewed_complete_OFS_notes_sha256':LDT_REVIEWED_NOTES_SHA[year],'direct_company_wide_no_borrowing_claim':claims[0],'whole_BS_API_reconciliation':matched,'raw_unmatched_blank_rows_preserved':left,'complete_liability_rows':liab,'financial_categories_and_other_liability_details':witnesses,'value_kind':'explicit_company_wide_absence_corroborated_by_complete_liability_disclosures','lease_liabilities_excluded_from_nonlease_borrowings':True,'undated_security_tables_not_used_as_zero_evidence':True,'no_thousand_KRW_rounding_residual_zero_inference':True,'applies_only_to_current_year_not_prior_comparatives':True,'original_missing_cell':old}
 return change('00540571',field,0,proof['value_kind'],proof)

def panel(root,records,mods):return mods['employee_partition_v24'].panel(root,records)
def propose(raw,records,root=ROOT,targets=None):
 raw=Path(raw).resolve();root=Path(root).resolve();mods=modules(root);panel(root,records,mods);targets=copy.deepcopy(TARGETS if targets is None else targets)
 require(isinstance(targets,list) and targets and all(t in TARGETS for t in targets) and len({tuple(t) for t in targets})==len(targets),'unsupported_or_duplicate_admission_targets')
 changes=[]
 for co,section,field in targets:
  record=next(r for r in records if r['corp_code']==co)
  if co=='01203312':c=kbank_2022(records,root,mods)
  else:c=ldt_proof(raw,int(field[-4:]),record,root,mods)
  changes.append(c)
 return json.loads(json.dumps({'version':VERSION,'promotions':changes,'source_candidate_count':len(changes),'database_created':False},ensure_ascii=False,allow_nan=False))
def slim(changes):return [{k:c[k] for k in ['corp_code','section','field','value','value_kind']} for c in changes]
def source_files(root):
 folders=['supplemental_v23/kbank','supplemental_v25/ldt'];return {str(p.relative_to(root)):sha(p.read_bytes()) for f in folders for p in sorted((root/f).rglob('*')) if p.is_file()}
def normalized_input_records(raw,records):
 """Only guardian evidence paths may relocate; identity and file bytes are checked."""
 out=copy.deepcopy(records)
 for record in out:
  co=record['corp_code'];year=record['fiscal_year'];audit=record.get('filing_revision_audit',{})
  witnesses=[]
  for item in audit.get('listing_evidence',[]):
   name=Path(item.get('path','')).name;require(re.fullmatch(re.escape(co+'_'+str(year))+r'_page\d+\.json',name),'normalized_listing_identity_mismatch');witnesses.append((item,'list/'+name,'sha256'))
  for role,folder,name in [('FS','fs',f'{co}_{year}_OFS.json'),('EMP','emp',f'{co}_{year}.json')]:
   item=audit.get(role,{});require(Path(item.get('path','')).name==name,'normalized_API_identity_mismatch');witnesses.append((item,folder+'/'+name,'sha256'))
  for receipt,item in audit.get('documents',{}).items():
   require(re.fullmatch(r'\d{14}',receipt) and item.get('receipt')==receipt,'normalized_document_receipt_mismatch');witnesses.append((item,f'document/{receipt}/{receipt}.xml','xml_sha256'))
  for item,relative,key in witnesses:
   path=item.get('path');require(isinstance(path,str) and '..' not in Path(path).parts,'normalized_evidence_path_invalid')
   marker='/data/sample49_raw/';current_path=Path(path).is_absolute() and Path(path).resolve()==(Path(raw)/relative).resolve();archival_path=path.count(marker)==1 and path.split(marker,1)[1]==relative;require(current_path or archival_path,'normalized_evidence_path_scope_mismatch')
   q=safe(raw,relative);require(q.is_file() and sha(q.read_bytes())==item.get(key),'normalized_evidence_bytes_mismatch');item['path']='data/sample49_raw/'+relative
 def reject_unhandled(x):
  if isinstance(x,dict):
   for v in x.values():reject_unhandled(v)
  elif isinstance(x,list):
   for v in x:reject_unhandled(v)
  elif isinstance(x,str):require(not x.startswith('/'),'unhandled_absolute_record_path')
 reject_unhandled(out)
 return out

def contract(raw,records,root=ROOT,targets=None):
 root=Path(root).resolve();raw=Path(raw).resolve();mods=modules(root);codes=panel(root,records,mods);fresh=propose(raw,records,root,targets)
 return {'version':25,'scope':{'fiscal_year':2024,'fs_div':'OFS','company_codes':codes,'admission_targets':[[c['corp_code'],c['section'],c['field']] for c in fresh['promotions']]},'original_raw_files_sha256':{str(p.relative_to(raw)):sha(p.read_bytes()) for p in sorted(raw.rglob('*')) if p.is_file()},'original_record_states_sha256':mods['employee_partition_v24'].states_digest(records),'full_input_records_sha256':digest(normalized_input_records(raw,records)),'expected_universe_sha256':sha((root/'expected_universe_v18.json').read_bytes()),'reviewed_code_sha256':{n:sha(safe(root,n).read_bytes()) for n in CODE_FILES},'supplemental_sources_sha256':source_files(root),'upstream_admissions_sha256':{n:sha((root/n).read_bytes()) for n in ['kbank_revenue_manifest_v23.json','employee_partition_manifest_v24.json']},'approved_promotions':slim(fresh['promotions']),'actual_source_proofs_sha256':digest(fresh)}
def apply(raw,records,root=ROOT):
 root=Path(root).resolve();out=copy.deepcopy(records);report={'version':25,'admission_gate':'BLOCK','promotions':[],'integrity_issues':[],'database_created':False}
 try:
  m=read(root/'targeted_recovery_manifest_v25.json');targets=m['scope']['admission_targets'];expected=contract(raw,records,root,targets);scope={k:v for k,v in m.items() if k!='independent_review_artifact'}
  require(scope==expected,'admission_contract_changed:'+','.join(k for k in sorted(set(scope)|set(expected)) if scope.get(k)!=expected.get(k)))
  ref=m['independent_review_artifact'];p=safe(root,ref['path']);require(str(p.relative_to(root)).startswith('verification/independent_reviews/v25/'),'production_review_path_required');blob=p.read_bytes();review=read(p)
  require(sha(blob)==ref['sha256'],'independent_review_artifact_changed');require(review.get('review_type')=='targeted_recovery_production_source_admission_independent_execution' and isinstance(review.get('reviewer'),str) and bool(review['reviewer']) and review.get('passed') is True and review.get('actual_source_reextraction_passed') is True and review.get('counterexamples_passed',0)>=10,'production_independent_execution_not_proven')
  require(review.get('reviewed_code_sha256')==expected['reviewed_code_sha256'] and review.get('contract_scope_sha256')==digest(expected),'independent_review_scope_or_code_changed')
  fresh=propose(raw,records,root,targets);require(slim(fresh['promotions'])==expected['approved_promotions'],'fresh_candidates_changed');by={r['corp_code']:r for r in out}
  for c in fresh['promotions']:
   r=by[c['corp_code']];old=missing(r,c['field']);r['financial'][c['field']]={'value':c['value'],'status':'ready','reason':c['reason'],'value_kind':c['value_kind'],'provenance':{'original_before_targeted_recovery_v25':old,'source_recovery':c['provenance'],'independent_review_sha256':ref['sha256'],'review_scope_sha256':digest(expected)}}
  report.update(admission_gate='PASS',promotions=slim(fresh['promotions']),source_proofs=fresh,contract_scope_sha256=digest(expected),source_evidence_gate='PASS')
 except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError,StopIteration,IndexError) as e:out=copy.deepcopy(records);report['integrity_issues']=[str(e) if isinstance(e,ValueError) else 'targeted_v25_admission_failure:'+type(e).__name__]
 return {'records':out,'report':report}
