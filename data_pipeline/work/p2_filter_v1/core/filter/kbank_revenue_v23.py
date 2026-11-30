"""Bounded, independently reviewed admission of Kbank's directly reported revenue.
The old raw, every old cell and the legacy162 ledger remain untouched.
"""
import copy,hashlib,json,math,re
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit,parse_qs

CORP='01203312';SCALE=1_000_000
SPECS=[
 ('20260113000727','10965710','16','645570','226705','ipo_20260113000727_node16.html','ipo_20260113000727_main.html.http.json'),
 ('20260129000644','10986384','18','1373899','249301','ipo_20260129000644_node18.html','ipo_20260129000644_main.http.json'),
 ('20260212001569','11022054','1','653','506602','ipo_20260212001569_node1.html','ipo_20260212001569_main.html.http.json'),
 ('20260204000483','10998652','13','404663','680958','ipo_20260204000483_node13.html','ipo_20260204000483_main.html.http.json'),
 ('20260212001582','11022093','14','988922','681819','ipo_20260212001582_node14.html','ipo_20260212001582_main.html.http.json'),
 ('20260212001582','11022093','34','2474574','600134','ipo_20260212001582_node34.html','ipo_20260212001582_main.html.http.json'),
]
REGISTRATION_MEMBERS={'20260113000727','20260129000644','20260212001569'}
PROSPECTUS_MEMBERS={'20260204000483','20260212001582'}
AMENDMENT_CONTENT_SHA='b859c25810f6b58ea10aa8fb5f6cd1164229d146776f766c8f5b031ef28d25bc'
AMENDMENT_ITEMS_SHA='c0c297a5079eed5eef0951ebf194a75fff5507e05fe5fa433d0fab96ba1bded1'
CODE_FILES=['filter/kbank_revenue_v23.py','test_kbank_revenue_v23.py']
EXPECTED={2024:1225769,2023:946548}
COMPONENTS=['이자수익','수수료수익','당기손익-공정가치측정금융자산관련이익','기타영업수익']
sha=lambda b:hashlib.sha256(b).hexdigest()
def digest(v):return sha(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
def read(p):
 value=json.loads(Path(p).read_text())
 if not isinstance(value,dict):raise ValueError('kbank_JSON_object_required:'+Path(p).name)
 return value
def safe(root,name):
 p=Path(name)
 if p.is_absolute() or '..' in p.parts:raise ValueError('kbank_unsafe_relative_path')
 q=(root/p).resolve()
 if not q.is_relative_to(root.resolve()):raise ValueError('kbank_source_path_escape')
 return q

def mask_excluded(source):
 # Preserve offsets. A nested correction may not contribute semantic witnesses.
 source=re.sub(r'<(script|style)\b[^>]*>.*?</\1\s*>',lambda m:' '*len(m.group()),source,flags=re.I|re.S)
 parts=list(source);depth=0;begin=None
 for m in re.finditer(r'<(/?)correction\b[^>]*>',source,re.I):
  if not m.group(1):
   if depth==0:begin=m.start()
   depth+=1
  elif depth:
   depth-=1
   if depth==0:parts[begin:m.end()]=' '*(m.end()-begin)
 if depth:parts[begin:]=' '*(len(source)-begin)
 return ''.join(parts)
def visible(s):return ' '.join(unescape(re.sub('<[^>]*>',' ',s)).split())
def norm(s):return re.sub(r'\s+','',s)
def number(s):
 s=norm(s).replace(',','')
 if not re.fullmatch(r'\d+',s):raise ValueError('kbank_invalid_reported_integer')
 return int(s)

class Tables(HTMLParser):
 def __init__(self,source):
  super().__init__(convert_charrefs=True);self.source=source;self.lines=[0];self.stack=[];self.tables=[]
  for m in re.finditer('\n',source):self.lines.append(m.end())
  self.feed(source)
 def pos(self):a,b=self.getpos();return self.lines[a-1]+b
 def handle_starttag(self,t,attrs):
  if t=='table':self.stack.append({'start':self.pos(),'raw_rows':[],'row':None,'cell':None})
  elif self.stack:
   table=self.stack[-1]
   if t=='tr':table['row']=[]
   elif t in {'th','td'}:
    a=dict(attrs);c=int(a.get('colspan','1'));r=int(a.get('rowspan','1'))
    if not 1<=c<=100 or not 1<=r<=1000:raise ValueError('kbank_invalid_table_span')
    table['cell']={'parts':[],'c':c,'r':r}
 def handle_data(self,d):
  if self.stack and self.stack[-1]['cell'] is not None:self.stack[-1]['cell']['parts'].append(d)
 def handle_endtag(self,t):
  if not self.stack:return
  table=self.stack[-1]
  if t in {'td','th'} and table['cell'] is not None:
   cell=table['cell'];cell['text']=' '.join(''.join(cell.pop('parts')).split())
   if table['row'] is not None:table['row'].append(cell)
   table['cell']=None
  elif t=='tr' and table['row'] is not None:table['raw_rows'].append(table['row']);table['row']=None
  elif t=='table':
   table=self.stack.pop();table['end']=self.pos()+8;table['rows']=self.expand(table['raw_rows']);self.tables.append(table)
 @staticmethod
 def expand(rows):
  result=[];pending={}
  for cells in rows:
   row={i:v for i,(v,remaining) in pending.items()};pending={i:(v,n-1) for i,(v,n) in pending.items() if n>1};col=0
   for cell in cells:
    while col in row:col+=1
    for i in range(col,col+cell['c']):
     if i in row:raise ValueError('kbank_overlapping_table_cells')
     row[i]=cell['text']
     if cell['r']>1:pending[i]=(cell['text'],cell['r']-1)
    col+=cell['c']
   result.append([row.get(i,'') for i in range(max(row,default=-1)+1)])
  return result

def require_unit(masked,table):
 prefix=visible(masked[max(0,table['start']-1300):table['start']])
 units=re.findall(r'단위\s*:\s*([^)]*)',prefix)
 if not units or norm(units[-1])!='백만원':raise ValueError('kbank_source_unit_not_million_KRW')
 return {'reported_unit':'백만원','currency':'KRW','scale_to_KRW':SCALE,'reported_granularity_KRW':SCALE,'unrounded_exact_KRW_claim':False}

class FamilyOptions(HTMLParser):
 def __init__(self,source):
  super().__init__(convert_charrefs=True);self.inside=False;self.options=[];self.feed(mask_excluded(source))
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='select':self.inside=a.get('id')=='family'
  elif tag=='option' and self.inside:
   value=a.get('value','')
   if value.startswith('rcpNo='):self.options.append({'receipt':value[6:],'selected':'selected' in a,'title':a.get('title','')})
 def handle_endtag(self,tag):
  if tag=='select':self.inside=False

def family_binding(main,receipt):
 p=FamilyOptions(main);known=REGISTRATION_MEMBERS if receipt in REGISTRATION_MEMBERS else PROSPECTUS_MEMBERS
 kind='registration' if receipt in REGISTRATION_MEMBERS else 'prospectus';title='증권신고서' if kind=='registration' else '투자설명서'
 members=[x['receipt'] for x in p.options]
 if len(members)!=len(set(members)) or set(members)!=known:raise ValueError('kbank_unreviewed_or_missing_filing_family_member')
 if [x['receipt'] for x in p.options if x['selected']]!=[receipt]:raise ValueError('kbank_actual_main_selected_family_receipt_mismatch')
 if any(title not in x['title'] for x in p.options):raise ValueError('kbank_filing_family_document_type_mismatch')
 return {'kind':kind,'observed_member_receipts':sorted(members),'latest_observed_family_receipt':max(members),'current_selected_receipt':receipt,'related_and_attachment_selectors_not_used_as_family':True}

def source_files(root):
 files=set()
 for receipt,dcm,node,off,length,name,mside in SPECS:
  files.update([name,name+'.http.json',f'ipo_{receipt}_main.html',mside])
 return ['supplemental_v23/kbank/'+n for n in sorted(files)]

def bound_sources(root):
 base=root/'supplemental_v23/kbank';out=[]
 for receipt,dcm,node,offset,length,name,mside in SPECS:
  main_name=f'ipo_{receipt}_main.html';main=(base/main_name).read_bytes();mh=read(base/mside)
  expected_main={'rcpNo':[receipt]}
  u=urlsplit(mh['request_url'])
  if u.scheme!='https' or u.hostname!='dart.fss.or.kr' or u.path!='/dsaf001/main.do' or parse_qs(u.query)!=expected_main:raise ValueError('kbank_main_request_binding_mismatch')
  if mh.get('status')!=200 or mh.get('sha256')!=sha(main):raise ValueError('kbank_main_response_hash_or_status_mismatch')
  if mh.get('response_url',mh['request_url'])!=mh['request_url']:raise ValueError('kbank_main_response_redirect_mismatch')
  main=main.decode('utf-8');mt=re.search(r'<title>(.*?)</title>',main,re.I|re.S)
  if not mt or '케이뱅크' not in mt.group(1) or ('증권신고서' not in mt.group(1) and '투자설명서' not in mt.group(1)):raise ValueError('kbank_main_issuer_report_identity_mismatch')
  if not re.search(r"openCorpInfoNew\(['\"]01203312['\"]",main):raise ValueError('kbank_main_corp_identity_mismatch')
  family=family_binding(main,receipt)
  data=(base/name).read_bytes();side=read(base/(name+'.http.json'));q={'rcpNo':[receipt],'dcmNo':[dcm],'eleId':[node],'offset':[offset],'length':[length],'dtd':['dart4.xsd']};url=urlsplit(side['request_url'])
  if url.scheme!='https' or url.hostname!='dart.fss.or.kr' or url.path!='/report/viewer.do' or parse_qs(url.query)!=q:raise ValueError('kbank_viewer_request_binding_mismatch')
  if side.get('status')!=200 or side.get('sha256')!=sha(data):raise ValueError('kbank_viewer_response_hash_or_status_mismatch')
  if side.get('response_url',side['request_url'])!=side['request_url']:raise ValueError('kbank_viewer_response_redirect_mismatch')
  blocks=re.findall(r'var\s+(node\d+)\s*=\s*\{\};(.*?)(?=var\s+node\d+\s*=\s*\{\};|$)',main,re.S)
  found=[]
  for var,block in blocks:
   values={k:v for k,v in re.findall(re.escape(var)+r"\[['\"]([^'\"]+)['\"]\]\s*=\s*['\"]([^'\"]*)['\"]",block)}
   if all(values.get(k)==v[0] for k,v in q.items()):found.append(values)
  if len(found)!=1:raise ValueError('kbank_viewer_not_bound_to_actual_main_node')
  if '재무' not in found[0].get('text','') and node=='34':raise ValueError('kbank_financial_section_title_mismatch')
  if side.get('node'):
   if not isinstance(side['node'],dict):raise ValueError('kbank_viewer_sidecar_node_shape_invalid')
   for k,v in q.items():
    if side['node'].get(k)!=v[0]:raise ValueError('kbank_viewer_sidecar_node_mismatch')
  source=data.decode('utf-8');masked=mask_excluded(source)
  out.append({'purpose':'financial_scope' if node=='34' else 'issue_terms_amendment' if receipt=='20260212001569' else 'direct_revenue','filing_family':family,'receipt':receipt,'document_id':dcm,'node':node,'file':'supplemental_v23/kbank/'+name,'source_sha256':sha(data),'http_sidecar':'supplemental_v23/kbank/'+name+'.http.json','request_url':side['request_url'],'source':source,'masked':masked,'tables':Tables(masked).tables})
 return out

def revenue_rows(doc,latest=False):
 found=[]
 for t in doc['tables']:
  for hi,header in enumerate(t['rows'][:3]):
   cols={y:[i for i,c in enumerate(header) if norm(c)==f'{y}년'] for y in EXPECTED}
   if not all(cols.values()):continue
   totals=[r for r in t['rows'][hi+1:] if r and norm(r[0])=='영업수익']
   for row in totals:
    vals={}
    for y,indices in cols.items():
     # colspan repeats the year for the percentage column; keep the amount column.
     candidates=[number(row[i]) for i in indices if i<len(row) and re.fullmatch(r'[\d,]+',norm(row[i]))]
     if len(candidates)!=1:raise ValueError('kbank_ambiguous_year_amount_column')
     vals[y]=candidates[0]
    unit=require_unit(doc['masked'],t)
    found.append({'values':vals,'table_char_range':[t['start'],t['end']],'row':row,'unit':unit,'table':t})
 if not found:raise ValueError('kbank_direct_revenue_row_or_period_missing')
 if any(r['values']!=EXPECTED for r in found):raise ValueError('kbank_reported_revenue_or_correction_conflict')
 if latest:
  rich=[]
  for f in found:
   groups={}
   for row in f['table']['rows']:
    if row:groups.setdefault(norm(row[0]),[]).append(row)
   if not all(n in groups for n in COMPONENTS):continue
   if any(len(groups[n])!=1 for n in COMPONENTS):raise ValueError('kbank_component_duplicate_conflict')
   names={n:groups[n][0] for n in COMPONENTS}
   prefix=visible(doc['masked'][max(0,f['table_char_range'][0]-600):f['table_char_range'][0]])
   if '최근3년및당해사업연도영업수익현황' not in norm(prefix):continue
   after=norm(visible(doc['masked'][f['table_char_range'][1]:f['table_char_range'][1]+1800]))
   definition='영업수익은이자수익,수수료수익,당기손익-공정가치측정금융자산관련이익,기타영업수익으로구성되어있습니다.'
   if definition not in after:raise ValueError('kbank_four_component_definition_missing')
   header=f['table']['rows'][0];comp={}
   for y in EXPECTED:
    col=next(i for i,c in enumerate(header) if norm(c)==f'{y}년');vs=[number(names[n][col]) for n in COMPONENTS]
    if sum(vs)!=f['values'][y]:raise ValueError('kbank_four_component_sum_mismatch')
    comp[y]=vs
   rich.append({k:v for k,v in f.items() if k!='table'}|{'components':comp})
  if len(rich)!=1:raise ValueError('kbank_unique_defined_revenue_total_required')
  return rich[0]
 return [{'values':x['values'],'table_char_range':x['table_char_range'],'unit':x['unit']} for x in found]

def amendment_scope(doc):
 # This bounded negative inference is pinned to the full independently reviewed
 # amendment, not merely to absence of a revenue word in arbitrary HTML.
 if doc['source_sha256']!=AMENDMENT_CONTENT_SHA:raise ValueError('kbank_unreviewed_issue_terms_amendment_body_changed')
 text=norm(visible(doc['masked']))
 for witness in ['증권발행조건확정','회사명:주식회사케이뱅크','정정대상신고서의최초제출일:2026년01월13일','정정사유:공모가액확정에따른기재사항정정']:
  if witness not in text:raise ValueError('kbank_issue_terms_amendment_scope_witness_missing')
 tables=[t for t in doc['tables'] if t['rows'] and [norm(c) for c in t['rows'][0]]==['항목','정정전','정정후']]
 if len(tables)!=1:raise ValueError('kbank_issue_terms_amendment_unique_change_table_required')
 items=[norm(r[0]) for r in tables[0]['rows'][1:] if r]
 if digest(items)!=AMENDMENT_ITEMS_SHA:raise ValueError('kbank_issue_terms_amendment_change_scope_changed')
 if any(v in text for v in ['영업수익','매출액','1,225,769','946,548']):raise ValueError('kbank_issue_terms_amendment_revenue_change_requires_new_review')
 return {'scope':'independently_reviewed_full_issue_terms_change_only','source_file':doc['file'],'source_sha256':doc['source_sha256'],'original_filing_receipt':'20260113000727','latest_preceding_full_registration_receipt':'20260129000644','latest_amendment_receipt':doc['receipt'],'amendment_reason':'공모가액 확정에 따른 기재사항 정정','change_item_labels':items,'change_item_labels_sha256':digest(items),'current_revenue_values_not_inferred_from_absence_alone':True,'related_issuance_results_not_used':True}

def financial_scope(doc,company):
 text=norm(visible(doc['masked']))
 for s in ['연결재무제표증권신고서제출일현재해당사항없습니다.','연결재무제표주석증권신고서제출일현재해당사항없습니다.','주식회사케이뱅크']:
  if s not in text:raise ValueError('kbank_explicit_standalone_issuer_scope_missing')
 checks=[]
 fields={'assets':'자산총계','liabilities':'부채총계','equity':'자본총계','op_income':'영업이익','net_income':'당기순이익'}
 for field,label in fields.items():
  for year,fy in [(2024,'제9기'),(2023,'제8기')]:
   hits=[]
   for t in doc['tables']:
    if len(t['rows'])<3:continue
    header=t['rows'][0];cols=[i for i,c in enumerate(header) if norm(c) in {fy,fy+'말'}]
    for col in cols:
     dates=norm(t['rows'][1][col]) if len(t['rows'][1])>col else ''
     if field in {'assets','liabilities','equity'}:
      if f'{year}.12.31' not in dates:continue
     elif f'{year}.01.01~{year}.12.31' not in dates:continue
     for row in t['rows'][2:]:
      if not row or col>=len(row):continue
      rowname=re.sub(r'^[^가-힣]+','',norm(row[0]))
      if rowname==label:
       require_unit(doc['masked'],t);hits.append(number(row[col])*SCALE)
   cell=company['financial'][f'{field}_{year}']
   if not isinstance(cell,dict):raise ValueError('kbank_original_financial_cell_shape_invalid')
   value=cell.get('value')
   if cell.get('status')!='ready' or isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError('kbank_original_reconciliation_value_not_ready')
   if not hits or any(v!=value for v in hits):raise ValueError('kbank_same_period_financial_reconciliation_failed')
   checks.append({'field':field,'year':year,'original_value_KRW':value,'reported_nominal_KRW':hits[0]})
 return checks

def states_digest(records):
 data=[]
 for r in records:
  cells=[]
  for section,values in r.items():
   if isinstance(values,dict):
    for field,cell in values.items():
     if isinstance(cell,dict) and 'status' in cell and 'value' in cell:cells.append([section,field,cell.get('status'),cell.get('value'),cell.get('value_kind'),cell.get('reason')])
  data.append([r.get('corp_code'),r.get('fiscal_year'),r.get('fs_div'),sorted(cells)])
 return digest(sorted(data))
def population(root,records):
 u=read(root/'expected_universe_v18.json');codes=next(p['company_codes'] for p in u['panels'] if p['fiscal_year']==2024 and p['scope']=='OFS')
 if not isinstance(records,list) or any(not isinstance(r,dict) for r in records):raise ValueError('kbank_record_population_shape_invalid')
 if len(records)!=49 or len({r.get('corp_code') for r in records})!=49 or {r.get('corp_code') for r in records}!=set(codes):raise ValueError('kbank_fixed49_population_mismatch')
 if any(r.get('fiscal_year')!=2024 or r.get('fs_div')!='OFS' for r in records):raise ValueError('kbank_record_period_or_scope_mismatch')
 return sorted(codes)
def propose(raw,records,root):
 raw=Path(raw).resolve();root=Path(root).resolve();population(root,records);company=next(r for r in records if r['corp_code']==CORP)
 profile=read(raw/'company'/f'{CORP}.json')
 if norm(profile.get('corp_name','')) not in {'주식회사케이뱅크','케이뱅크'}:raise ValueError('kbank_original_company_identity_mismatch')
 docs=bound_sources(root);latest_doc=next(d for d in docs if d['receipt']=='20260212001582' and d['purpose']=='direct_revenue');financial_doc=next(d for d in docs if d['purpose']=='financial_scope')
 family=[{'receipt':d['receipt'],'source_file':d['file'],'source_sha256':d['source_sha256'],'filing_family':d['filing_family'],'purpose':d['purpose'],**({'reported_rows':json.loads(json.dumps(revenue_rows(d),ensure_ascii=False))} if d['purpose']=='direct_revenue' else {'amendment_scope':amendment_scope(d)})} for d in docs if d['purpose']!='financial_scope']
 if {x['receipt'] for x in family}!=REGISTRATION_MEMBERS|PROSPECTUS_MEMBERS:raise ValueError('kbank_all_observed_filing_family_bodies_required')
 source_families={kind:{'latest_receipt':max(members),'members':sorted(members),'source_documents':[x for x in family if x['receipt'] in members]} for kind,members in [('registration',REGISTRATION_MEMBERS),('prospectus',PROSPECTUS_MEMBERS)]}
 latest=revenue_rows(latest_doc,True);reconciliation=financial_scope(financial_doc,company)
 changes=[]
 for y in sorted(EXPECTED,reverse=True):
  field=f'revenue_{y}';cell=company['financial'][field]
  if not isinstance(cell,dict) or not isinstance(cell.get('provenance',{}),dict):raise ValueError('kbank_original_revenue_cell_shape_invalid')
  if cell.get('status')=='ready' or cell.get('value') is not None:raise ValueError('kbank_cannot_overwrite_ready_or_observed_cell')
  if cell.get('provenance',{}).get('rcept_no')!='20250331000930':raise ValueError('kbank_original_annual_receipt_mismatch')
  changes.append({'corp_code':CORP,'section':'financial','field':field,'value':latest['values'][y]*SCALE,'value_kind':'direct_reported_total','reason':'source_verified_issuer_IPO_revenue_total_same_OFS_annual_period','provenance':{'corp_code':CORP,'period_start':f'{y}-01-01','period_end':f'{y}-12-31','fs_div':'OFS','currency':'KRW','reported_value':latest['values'][y],'reported_unit':'백만원','scale_to_KRW':SCALE,'reported_granularity_KRW':SCALE,'unrounded_exact_KRW_claim':False,'rcept_no':latest_doc['receipt'],'dcm_no':latest_doc['document_id'],'source_file':latest_doc['file'],'source_sha256':latest_doc['source_sha256'],'request_url':latest_doc['request_url'],'source_table_char_range':latest['table_char_range'],'components_reported_million_KRW':latest['components'][y],'source_families':source_families,'standalone_scope_source':{'file':financial_doc['file'],'receipt':financial_doc['receipt'],'sha256':financial_doc['source_sha256']},'same_period_financial_reconciliation':reconciliation,'older_regulatory_partial_sum_retained_as_separate_definition':True}})
 return {'promotions':changes,'source_evidence_gate':'PASS','original_raw_modified':False,'database_created':False}
def contract(raw,records,root):
 raw=Path(raw).resolve();root=Path(root).resolve();codes=population(root,records)
 return {'version':23,'scope':{'fiscal_year':2024,'fs_div':'OFS','company_codes':codes},'original_raw_files_sha256':{str(p.relative_to(raw)):sha(p.read_bytes()) for p in sorted(raw.rglob('*')) if p.is_file()},'original_record_states_sha256':states_digest(records),'expected_universe_sha256':sha((root/'expected_universe_v18.json').read_bytes()),'reviewed_code_sha256':{n:sha(safe(root,n).read_bytes()) for n in CODE_FILES},'supplemental_files_sha256':{n:sha(safe(root,n).read_bytes()) for n in source_files(root)},'approved_promotions':[{'corp_code':CORP,'section':'financial','field':f'revenue_{y}','value':v*SCALE,'value_kind':'direct_reported_total'} for y,v in EXPECTED.items()]}
def apply(raw,records,root):
 root=Path(root).resolve();result=copy.deepcopy(records);report={'version':23,'admission_gate':'BLOCK','promotions':[],'integrity_issues':[],'database_created':False}
 try:
  manifest=read(root/'kbank_revenue_manifest_v23.json');expected=contract(raw,records,root);actualscope={k:v for k,v in manifest.items() if k!='independent_review_artifact'}
  if actualscope!=expected:
   changed=[k for k in sorted(set(actualscope)|set(expected)) if actualscope.get(k)!=expected.get(k)]
   raise ValueError('kbank_admission_contract_component_changed:'+','.join(changed))
  ref=manifest['independent_review_artifact'];rp=safe(root,ref['path'])
  if not str(rp.relative_to(root)).startswith('verification/independent_reviews/v23/'):raise ValueError('kbank_production_review_path_required')
  blob=rp.read_bytes();review=read(rp)
  if sha(blob)!=ref['sha256']:raise ValueError('kbank_independent_review_artifact_changed')
  if review.get('review_type')!='production_source_admission_independent_execution' or not isinstance(review.get('reviewer'),str) or not review.get('reviewer') or review.get('passed') is not True or review.get('actual_source_reextraction_passed') is not True or review.get('counterexamples_passed',0)<8:raise ValueError('kbank_production_independent_execution_not_proven')
  if review.get('reviewed_code_sha256')!=expected['reviewed_code_sha256'] or review.get('contract_scope_sha256')!=digest(expected):raise ValueError('kbank_independent_review_scope_or_code_changed')
  proposal=propose(raw,records,root);changes=proposal['promotions'];slim=[{k:p[k] for k in ['corp_code','section','field','value','value_kind']} for p in changes]
  if slim!=expected['approved_promotions']:raise ValueError('kbank_actual_source_promotions_differ_from_approved')
  company=next(r for r in result if r['corp_code']==CORP)
  for p in changes:
   section,field=p['section'],p['field'];old=copy.deepcopy(company[section][field]);company[section][field]={'value':p['value'],'status':'ready','reason':p['reason'],'value_kind':p['value_kind'],'provenance':{'original_before_source_recovery_v23':old,'source_recovery':p['provenance'],'independent_review_sha256':ref['sha256'],'review_scope_sha256':digest(expected)}}
  report.update(admission_gate='PASS',promotions=slim,contract_scope_sha256=digest(expected),source_evidence_gate='PASS')
 except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError,StopIteration) as e:
  result=copy.deepcopy(records)
  report['integrity_issues']=[str(e) if isinstance(e,ValueError) else 'kbank_source_admission_failure:'+type(e).__name__]
 return {'records':result,'report':report}
