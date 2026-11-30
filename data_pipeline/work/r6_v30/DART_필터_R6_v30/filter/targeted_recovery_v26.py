"""Bounded v26 admission: explicit company-wide no-borrowing for three annual-end cells.

Sources: original FY2022 annual reports (filed 2023, credential-free public DART viewer,
byte-pinned with HTTP sidecars) and the already-collected FY2023 annual XML whose BS is an
untyped table. Every proof binds company, receipt, single public body family, OFS scope,
KRW unit, three period headers, the complete liability partition, liability-composition
notes and later-API comparatives. Raw blanks stay blank; no residual/rounding zero; lease
liabilities stay outside the non-lease borrowing definition. No database operations.
"""
import copy,hashlib,html,importlib.util,json,re,sys
from pathlib import Path
from urllib.parse import parse_qsl,urlsplit
ROOT=Path(__file__).resolve().parents[1]
VERSION='targeted-source-recovery-v26'
TARGETS=[['00540571','financial','total_borrowings_2022'],['01414422','financial','total_borrowings_2022'],['01414422','financial','total_borrowings_2023']]
DEPENDENCIES=['primary_debt_notes_v18.py','primary_debt_zero_v18.py','employee_partition_v24.py','employee_header_grid_v19.py','employee_admission_v19.py']
CODE_FILES=['filter/targeted_recovery_v26.py','test_targeted_recovery_v26.py']+['filter/'+n for n in DEPENDENCIES]
SUPPLEMENTAL='supplemental_v26/public'
VALUE_KIND='explicit_company_wide_absence_corroborated_by_complete_liability_disclosures'
sha=lambda b:hashlib.sha256(b).hexdigest()
def digest(v):return sha(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
def require(ok,reason):
 if not ok:raise ValueError('targeted_v26_'+reason)
def read(p):
 x=json.loads(Path(p).read_text());require(isinstance(x,dict),'JSON_object_required');return x
def safe(root,n):
 p=Path(n);require(not p.is_absolute() and '..' not in p.parts,'unsafe_path');q=(root/p).resolve();require(q.is_relative_to(root.resolve()),'path_escape');return q
def text(s):return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]*>',' ',s))).strip()

def modules(root):
 for n in DEPENDENCIES:require(sha((root/'filter'/n).read_bytes())==sha((ROOT/'filter'/n).read_bytes()),'dependency_code_changed:'+n)
 loaded={}
 for name in ['primary_debt_zero_v18','primary_debt_notes_v18','employee_partition_v24']:
  p=ROOT/'filter'/f'{name}.py'
  if name in sys.modules:mod=sys.modules[name];require(Path(mod.__file__).resolve()==p.resolve(),'dependency_origin_changed:'+name)
  else:
   spec=importlib.util.spec_from_file_location(name,p);mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod)
  loaded[name]=mod
 return loaded

# ---- pinned reviewed scope (any byte change in these sources requires a new review) ----
PUBLIC={
 '00540571':{'receipt':'20230316000883','dcmNo':'9064780','fs_ele':'21','notes_ele':'22','securities_ele':'24','company_name':'엘디티',
  'notes_sha256':'21ecc7f1746916e51b4c2a52d16de12c21228f6b0e7872213986adf5fefbb441','claim':'회사는보고기간종료일현재차입금이존재하지않으며','claim_sha256':'4f53eac2eed3bb332ee1df070cdf458afeb0e7f625a6e21f048f9eb70bb08b7f',
  'liability_labels':['유동부채','매입채무','기타지급채무','기타유동부채','비유동부채','기타지급채무','기타비유동부채','부채총계'],
  'current_children':[1,2,3],'noncurrent_children':[5,6],'blank_liability_labels':[],
  'witnesses':{'payables_and_other_payables_note17':(['매입채무','미지급금','미지급비용','리스부채','임대보증금','장기미지급비용'],'8afbe1716eb7044cebd4c2b3fbe3835e7dba01a6537b3cb58a4372ad80a71973'),
               'other_liabilities_note18':(['예수금','계약부채','장기예수금'],'16473ec64a0b96155a0691def46b1529130b069252dd725492cc35b11f907d23'),
               'lease_liabilities_note15':(['유동리스부채','비유동리스부채'],'8c2a4781214dc153d5b045f6f6e4207a00847adde56e2b97fba03fd0e200d1bf')}},
 '01414422':{'receipt':'20230322000082','dcmNo':'9086703','fs_ele':'21','notes_ele':'22','securities_ele':'24','company_name':'아이비김영',
  'notes_sha256':'513761debaf59ce3c073aafc49b196dfdcf9ae09d666d8053e35ebde5867d16f','claim':'당사는당기말현재차입금은없으며','claim_sha256':'bc10b8c6c67de8835ece3eeb6aec38216f17007d48a150e2226a278249967445',
  'liability_labels':['유동부채','매입채무','기타채무','당기법인세부채','단기리스부채','기타유동부채','충당부채','비유동부채','장기매입채무및기타비유동채무','전환사채','장기리스부채','순확정급여부채','부채총계'],
  'current_children':[1,2,3,4,5,6],'noncurrent_children':[10,11],'blank_liability_labels':['장기매입채무및기타비유동채무','전환사채'],
  'witnesses':{'payables_other_payables_lease_note13':(['매입채무','미지급비용','미지급금','금융보증부채','리스부채'],'53720c4441187c06341f6d617b83fcf1dac6326ef77c4bf24cfa3f3a25d7eedd'),
               'other_current_liabilities_note14':(['선수수익','계약부채'],'9864c72bcc313b97cd99f08594de957ea27a6b476af4ef1e34c7683d7584eb3a'),
               'interest_expense_note22':(['복구충당부채','전환사채','리스부채'],'1ffe36c5c69a33e54e31aef4d9102fc1cca5f763f719fbba5caaac1efa351a61')}},
}
# Later annual API comparatives of the FY2022 original BS (frmtrm of FY2023 API, bfefrmtrm of FY2024 API).
COMPARATIVES={
 '00540571':{2023:{'aliases':{'재고자산':'유동재고자산'},'reclass':{'기타지급채무':'리스부채'},'zero_api_leftovers':[],'blank_api_leftovers':[]},
             2024:{'aliases':{'재고자산':'유동재고자산'},'reclass':{},'zero_api_leftovers':[],'blank_api_leftovers':['리스부채','리스부채']}},
 '01414422':{2023:{'aliases':{'종속기업에대한투자자산':'종속기업투자','이익잉여금':'이익잉여금(결손금)'},'reclass':{},'zero_api_leftovers':[],'blank_api_leftovers':[]},
             2024:{'aliases':{'이익잉여금':'이익잉여금(결손금)'},'reclass':{},
                   'zero_api_leftovers':['투자부동산','관계기업에대한투자자산','장기기타채무'],'blank_api_leftovers':[],
                   'subtotal_api_leftovers':{'종속기업,공동기업과관계기업에대한투자자산':['종속기업에대한투자자산','관계기업에대한투자자산']}}},
}
ORIGINAL_ZERO_LEFTOVERS={'00540571':[],'01414422':['당기법인세자산']}
FY2023={'receipt':'20240319000028','claim_sha256':'bebdd37860246379d96efd81cb74475d10235f2e208946708b4a28d7a0110c4e','notes_sha256':'1a20c482c9b6d39a6e66df473310064a3360c67851250b90f8355fc3dbc10e41',
 'liability_labels':['유동부채','매입채무','기타채무','당기법인세부채','단기리스부채','기타유동부채','충당부채','비유동부채','장기리스부채','순확정급여부채','부채총계'],
 'current_children':[1,2,3,4,5,6],'noncurrent_children':[8,9],
 'witnesses':{'payables_other_payables_lease_note13':(['매입채무','미지급비용','미지급금','예수보증금','금융보증부채','리스부채'],'192e7083bf0113f582721b4378e76b6dac80334b01b0282e6ad639fb07f7ecb0'),
              'other_current_liabilities_note14':(['선수수익','계약부채'],'2e467663810262eba43a3b13bba4a605ba13df5bf29c2737d1764483aee2663b')}}
SECURITY_GROUPS=['기업어음증권미상환잔액','단기사채미상환잔액','회사채미상환잔액','신종자본증권미상환잔액','조건부자본증권미상환잔액']

# ---- public viewer binding ----
def sidecar(path,url_prefix):
 blob=path.read_bytes();meta=read(path.with_name(path.name+'.request.json'))
 require(meta.get('status')==200 and meta.get('sha256')==sha(blob) and meta.get('bytes')==len(blob) and meta.get('credential_used') is False,'public_HTTP_sidecar_mismatch:'+path.name)
 require(isinstance(meta.get('url'),str) and meta['url'].startswith(url_prefix),'public_HTTP_endpoint_mismatch:'+path.name)
 return blob.decode('utf-8'),meta

def toc(main):
 nodes=[]
 for block in re.findall(r"node\d\s*=\s*\{\};(.*?)(?=node\d\s*=\s*\{\};|$)",main,re.S):
  fields=dict(re.findall(r"node\d\['(\w+)'\]\s*=\s*\"([^\"]*)\";",block))
  if 'eleId' in fields:nodes.append(fields)
 return nodes

def public_family(root,co,rcp):
 base=safe(root,f'{SUPPLEMENTAL}/{co}/{rcp}');main,meta=sidecar(base/'main.html','https://dart.fss.or.kr/dsaf001/main.do')
 require(dict(parse_qsl(urlsplit(meta['url']).query))=={'rcpNo':rcp},'public_main_receipt_mismatch')
 require(re.search(r"openCorpInfoNew\(['\"]"+co+"['\"]",main) is not None,'public_company_mismatch')
 family=re.findall(r'<select[^>]*id="family"[^>]*>(.*?)</select>',main,re.S);require(len(family)==1,'public_family_missing')
 members=re.findall(r'<option[^>]*value="rcpNo=(\d+)"[^>]*>',family[0]);require(members==[rcp],'new_correction_or_family_change_requires_review')
 # Attachment corrections (첨부정정/첨부추가) are separate filings; any such option blocks review.
 att=re.findall(r'<select[^>]*id="att"[^>]*>(.*?)</select>',main,re.S);require(len(att)==1,'public_attachment_selector_missing')
 attachments=[text(o) for o in re.findall(r'<option\b[^>]*>.*?</option>',att[0],re.S)][1:]
 require(attachments and not any(re.search(r'정정|추가|철회|\[',a) for a in attachments),'attachment_correction_or_addition_requires_review')
 notices=re.findall(r'alertJungJung\(\s*"([^"]*)"',main);require(len(notices)==1 and notices[0]=='','public_correction_notice_present_or_format_changed')
 return main,{'main_path':str((base/'main.html').relative_to(root)),'main_sha256':meta['sha256'],'members':members,'attachments':attachments,'attachments_are_distinct':True}

def public_listing(root,co,rcp,period='(2022.12)'):
 page,meta=sidecar(safe(root,f'{SUPPLEMENTAL}/{co}/search_A001_2023_202406.html'),'https://dart.fss.or.kr/dsab007/detailSearch.ax')
 p=meta.get('params',{});require(meta.get('method')=='POST' and p.get('textCrpCik')==co and p.get('publicType')=='A001' and p.get('startDate')=='20230101' and p.get('endDate')=='20240630','public_listing_scope_mismatch')
 rows=[]
 for tr in re.findall(r'<tr>(.*?)</tr>',page,re.S):
  m=re.search(r"openReportViewer\('(\d{14})'",tr)
  if m:rows.append((m[1],text(tr)))
 fy=[(r,t) for r,t in rows if period in t];require(len(fy)==1 and fy[0][0]==rcp,'public_annual_listing_not_unique:'+period)
 require('정정' not in fy[0][1] and '[' not in fy[0][1],'public_annual_listing_is_correction:'+period)
 return {'listing_path':f'{SUPPLEMENTAL}/{co}/search_A001_2023_202406.html','listing_sha256':meta['sha256'],'annual_rows':[t for _,t in rows],'period':period,'receipt':rcp}

def public_section(root,co,rcp,nodes,ele,title_suffix):
 found=[n for n in nodes if n.get('eleId')==ele];require(len(found)==1,'public_section_node_missing:'+ele);n=found[0]
 require(re.fullmatch(r'\d+\.\s*'+title_suffix,n.get('text','')) is not None and n.get('rcpNo')==rcp,'public_section_title_scope_mismatch:'+ele)
 page,meta=sidecar(safe(root,f'{SUPPLEMENTAL}/{co}/{rcp}/ele{ele}.html'),'https://dart.fss.or.kr/report/viewer.do?')
 params=dict(parse_qsl(urlsplit(meta['url']).query));require(params=={k:n.get(k,'') for k in ['rcpNo','dcmNo','eleId','offset','length','dtd']},'public_section_request_mismatch:'+ele)
 return page,{'title':n['text'],'path':f'{SUPPLEMENTAL}/{co}/{rcp}/ele{ele}.html','sha256':meta['sha256'],'request':params}

def html_tables(page):
 out=[]
 for m in re.finditer(r'<table\b.*?</table>',page,re.S|re.I):
  rows=[[text(c) for c in re.findall(r'<t[dh]\b.*?</t[dh]>',tr,re.S|re.I)] for tr in re.findall(r'<tr\b.*?</tr>',m[0],re.S|re.I)]
  out.append({'offset':m.start(),'html':m[0],'rows':rows,'text':text(m[0])})
 return out

def witness_tables(tables_or_xml,spec,label):
 out={}
 for name,(tokens,pin) in spec.items():
  hits=[t for t in tables_or_xml if all(tok in re.sub(r'\s+','',t['text']) for tok in tokens)]
  require(len(hits)>=1,label+'_witness_missing:'+name);exact=[t for t in hits if sha(t['html'].encode())==pin]
  require(len(exact)==1,label+'_witness_scope_changed_requires_review:'+name)
  out[name]={'offset':exact[0]['offset'],'table_sha256':pin,'text':exact[0]['text'],'precision':'reported_unit_as_printed_not_residual_zero_proof'}
 return out

def unique_claim(paragraph_html,needle,pin,label,z):
 claims=[]
 for m in paragraph_html:
  n=z.norm(text(m[0]))
  if needle in n:claims.append({'offset':m.start(),'text':text(m[0]),'fragment_sha256':sha(m[0].encode())})
 require(len(claims)==1,label+'_company_wide_no_borrowing_claim_missing_or_ambiguous')
 require(not re.search(r'다만|예외|제외|일부|변동금리|장기차입금',z.norm(claims[0]['text'])),label+'_claim_qualified')
 require(claims[0]['fragment_sha256']==pin,label+'_absence_claim_scope_changed_requires_review')
 return claims[0]

def liability_partition(rows,spec,z,label):
 starts=[i for i,r in enumerate(rows) if r['normalized_label']=='부채'];ends=[i for i,r in enumerate(rows) if r['normalized_label']=='자본']
 require(len(starts)==len(ends)==1 and starts[0]<ends[0],label+'_BS_liability_boundary_ambiguous');liab=rows[starts[0]+1:ends[0]]
 require([r['normalized_label'] for r in liab]==spec['liability_labels'],label+'_liability_partition_changed_or_nonlease_debt_present')
 blank=set(spec.get('blank_liability_labels',[]))
 for r in liab:
  v=r['values'][0]
  if r['normalized_label'] in blank:require(v is None,label+'_debt_or_payable_row_not_blank_requires_review')
  else:require(isinstance(v,int) and v>=0,label+'_current_liability_component_not_observed')
 for subtotal,children in [(0,spec['current_children']),(spec['liability_labels'].index('비유동부채'),spec['noncurrent_children'])]:
  require(sum(liab[i]['values'][0] for i in children)==liab[subtotal]['values'][0],label+'_liability_subtotal_conflict')
 nc=spec['liability_labels'].index('비유동부채');require(liab[0]['values'][0]+liab[nc]['values'][0]==liab[-1]['values'][0],label+'_total_liability_conflict')
 for r in liab:
  if re.search('차입|사채',r['normalized_label']):require(r['normalized_label'] in blank and r['values'][0] is None,label+'_explicit_debt_row_contradicts_claim')
 return liab

def api_bs(raw,co,year,z):
 p=raw/'fs'/f'{co}_{year}_OFS.json';meta=read(p.with_suffix('.request.json'));params={'corp_code':co,'bsns_year':str(year),'reprt_code':'11011','fs_div':'OFS'}
 require(meta.get('request',{}).get('endpoint')=='fnlttSinglAcntAll.json' and meta['request'].get('params')==params and meta.get('sha256')==sha(p.read_bytes()),'API_request_scope_or_hash_mismatch:'+p.name)
 d=read(p);require(d.get('status')=='000','API_status')
 bs=[a for a in d['list'] if a.get('sj_div')=='BS'];require(bs and {a.get('corp_code') for a in bs}=={co} and {a.get('currency') for a in bs}=={'KRW'} and len({a.get('rcept_no') for a in bs})==1,'API_identity_mismatch:'+p.name)
 return bs,{'path':str(p.relative_to(raw)),'sha256':meta['sha256'],'receipt':bs[0]['rcept_no']}

def compare_comparative(rows,api,col,spec,original_zero,z,label):
 """Every observed original FY2022 BS amount must equal a later-API comparative cell.
 Allowed differences are pinned: title rows, explicit-zero rows absent from API, blank rows,
 label aliases and an exact lease-carve-out reclassification within the same section."""
 used=set();left=[];pairs=[]
 for i,r in enumerate(rows):
  v=r['values'][0];want=spec['aliases'].get(r['normalized_label'],r['normalized_label'])
  hits=[j for j,a in enumerate(api) if j not in used and z.norm(a['account_nm'])==want and z.number(a.get(col,''))==v]
  if len(hits)==1:used.add(hits[0]);pairs.append({'original':r['label'],'api_account_id':api[hits[0]]['account_id'],'api_account_name':api[hits[0]]['account_nm'],'value':v})
  else:left.append(i)
 reclassified=[]
 for i in list(left):
  r=rows[i]
  if r['normalized_label'] in spec['reclass'] and isinstance(r['values'][0],int):
   section=sum(1 for x in rows[:i] if x['normalized_label']=='비유동부채')
   order=sorted(api,key=lambda a:int(a['ord']))
   bounds=[k for k,a in enumerate(order) if a['account_id'] in ('ifrs-full_CurrentLiabilities','ifrs-full_NoncurrentLiabilities','ifrs-full_Liabilities')]
   require(len(bounds)==3,label+'_API_liability_sections_ambiguous')
   window=order[bounds[0]+1:bounds[1]] if section==0 else [a for a in order[bounds[1]+1:] if a['account_id']!='ifrs-full_Liabilities']
   same=[a for a in window if id(a) not in {id(api[j]) for j in used} and z.norm(a['account_nm'])==r['normalized_label']]
   carve=[a for a in window if id(a) not in {id(api[j]) for j in used} and z.norm(a['account_nm'])==spec['reclass'][r['normalized_label']]]
   require(len(same)==1 and len(carve)==1,label+'_reclassification_rows_ambiguous')
   a,b=z.number(same[0].get(col,'')),z.number(carve[0].get(col,''))
   require(isinstance(a,int) and isinstance(b,int) and b>0 and a+b==r['values'][0],label+'_reclassification_amount_conflict')
   for x in (same[0],carve[0]):used.add(api.index(x))
   left.remove(i);reclassified.append({'original_label':r['label'],'original_value':r['values'][0],'later_rows':[{'name':same[0]['account_nm'],'value':a},{'name':carve[0]['account_nm'],'value':b}],'section':'current' if section==0 else 'noncurrent'})
 for i in left:
  r=rows[i];v=r['values'][0]
  if r['normalized_label'] in ('자산','부채','자본'):require(all(x is None for x in r['values']),label+'_title_row_not_blank')
  elif r['normalized_label'] in original_zero:require(v==0,label+'_original_zero_row_changed')
  else:require(v is None,label+'_original_amount_not_in_later_comparative:'+r['label'])
 rest=[a for j,a in enumerate(api) if j not in used]
 zero=list(spec['zero_api_leftovers']);blank=list(spec['blank_api_leftovers']);subtotals=dict(spec.get('subtotal_api_leftovers',{}))
 byname={}
 for a in api:byname.setdefault(z.norm(a['account_nm']),[]).append(a)
 for a in rest:
  n=z.norm(a['account_nm']);v=z.number(a.get(col,''))
  if n in subtotals:
   parts=[byname.get(x,[]) for x in subtotals[n]];require(all(len(q)==1 for q in parts),label+'_API_subtotal_components_ambiguous')
   require(isinstance(v,int) and v==sum(z.number(q[0].get(col,'')) or 0 for q in parts),label+'_API_subtotal_conflict:'+a['account_nm']);del subtotals[n]
  elif n in zero and v==0:zero.remove(n)
  elif n in blank and v is None and z.norm(a.get(col,''))=='':blank.remove(n)
  else:require(False,label+'_later_comparative_has_unexplained_amount:'+a['account_nm'])
 require(not zero and not blank and not subtotals,label+'_pinned_comparative_leftovers_changed')
 return {'matched':len(pairs),'reclassified':reclassified,'pairs':pairs}

def public_bs(page,year,z,label):
 tabs=html_tables(page);heads=[k for k,t in enumerate(tabs) if t['rows'] and t['rows'][0]==['재무상태표']];require(len(heads)==1,label+'_unique_public_BS_required')
 head=tabs[heads[0]];body=tabs[heads[0]+1];htext=' '.join(c for r in head['rows'] for c in r)
 require('연결' not in htext and ('(단위 : 원)' in htext or '(단위: 원)' in htext),label+'_public_BS_scope_or_unit')
 for k,y in enumerate([year,year-1,year-2]):require(re.search(r'제\s*\d+\s*기\s*'+str(y)+r'\.12\.31\s*현재',head['rows'][k+1][0]) is not None,label+'_public_BS_period_header_missing')
 require(len(body['rows'][0])==4 and body['rows'][0][0]=='','public_BS_columns')
 rows=[]
 for r in body['rows'][1:]:
  require(len(r)==4,label+'_public_BS_row_width')
  vals=[]
  for c in r[1:]:
   v=z.number(c);require(v is not None or z.norm(c)=='',label+'_public_BS_cell_unparsed');vals.append(v)
  rows.append({'label':r[0],'normalized_label':z.norm(r[0]),'raw_values':r[1:],'values':vals})
 return rows,{'table_offset':body['offset'],'table_sha256':sha(body['html'].encode())}

def securities_fy2022(page,year,z):
 tabs=html_tables(page);flat=re.sub(r'\s+','',text(page));proofs=[]
 for title in SECURITY_GROUPS:
  m=re.search(re.escape(title)+r'\(기준일:'+str(year)+r'년12월31일\)\(단위:원\)',flat);require(m is not None,'IVK_FY2022_security_stock_not_exact_year_end_KRW:'+title)
  proofs.append({'group':title,'base_date':f'{year}1231','unit':'KRW'})
 for t in tabs:
  if not t['rows'] or t['rows'][0][:1]!=['잔여만기']:continue
  for r in t['rows'][1:]:
   for c in r:
    if c in ('공모','사모','합계','미상환 잔액'):continue
    require(z.norm(c)=='-','IVK_FY2022_security_stock_non_nil')
 require(sum(1 for t in tabs if t['rows'] and t['rows'][0][:1]==['잔여만기'])==5,'IVK_FY2022_security_stock_table_count')
 issue=[t for t in tabs if t['rows'] and '증권종류' in t['rows'][0]];require(len(issue)==1,'IVK_FY2022_debt_issue_table_missing')
 body=[r for r in issue[0]['rows'][1:] if r and r[0]!='합 계']
 require(len(body)==1 and body[0][1]=='회사채' and body[0][8]=='전환' and z.number(body[0][4])==2460000000,'IVK_FY2022_only_issued_bond_not_converted')
 return {'security_stock_tables':proofs,'nil_cells_only':True,'only_debt_security_ever_listed':body[0],'conversion_meaning':'2019 private convertible bond 2,460,000,000 KRW fully converted; not used alone as zero proof'}

def fy2022_public_proof(raw,root,co,record,z):
 spec=PUBLIC[co];rcp=spec['receipt'];label={'00540571':'ldt_FY2022','01414422':'IVK_FY2022'}[co];old=missing(record,'total_borrowings_2022')
 company=read(raw/'company'/f'{co}.json');require(company.get('status')=='000' and company.get('corp_code')==co,label+'_company_metadata_mismatch')
 listing=public_listing(root,co,rcp);main,family=public_family(root,co,rcp);nodes=toc(main)
 require(all(n.get('dcmNo')==spec['dcmNo'] for n in nodes if n.get('rcpNo')==rcp),label+'_public_document_id_mismatch')
 fs,fsmeta=public_section(root,co,rcp,nodes,spec['fs_ele'],'재무제표');notes,notesmeta=public_section(root,co,rcp,nodes,spec['notes_ele'],'재무제표 주석')
 require(sha(notes.encode())==spec['notes_sha256'],label+'_unreviewed_OFS_notes_changed_requires_review')
 rows,bsmeta=public_bs(fs,2022,z,label);liab=liability_partition(rows,spec,z,label)
 claim=unique_claim(list(re.finditer(r'<p\b[^>]*>[\s\S]*?</p>',notes,re.I)),spec['claim'],spec['claim_sha256'],label,z)
 witnesses=witness_tables(html_tables(notes),spec['witnesses'],label)
 comparatives={}
 for later,col in [(2023,'frmtrm_amount'),(2024,'bfefrmtrm_amount')]:
  api,apimeta=api_bs(raw,co,later,z);comparatives[str(later)]={**apimeta,'column':col,**compare_comparative(rows,api,col,COMPARATIVES[co][later],ORIGINAL_ZERO_LEFTOVERS[co],z,label+f'_vs_{later}')}
 securities=None
 if co=='01414422':
  sec,secmeta=public_section(root,co,rcp,nodes,spec['securities_ele'],'증권의 발행을 통한 자금조달에 관한 사항');securities={**secmeta,**securities_fy2022(sec,2022,z)}
 proof={'version':VERSION,'corp_code':co,'fiscal_year':2022,'fs_div':'OFS','currency':'KRW','receipt':rcp,'source_timing':'original_FY2022_annual_report_filed_2023',
  'public_listing':listing,'public_family':family,'financial_statements_section':fsmeta,'notes_section':notesmeta,'reviewed_complete_OFS_notes_sha256':spec['notes_sha256'],
  'public_BS_table':bsmeta,'complete_liability_rows':liab,'direct_company_wide_no_borrowing_claim':claim,'liability_composition_notes':witnesses,
  'later_API_comparatives':comparatives,'securities_section':securities,'value_kind':VALUE_KIND,
  'lease_liabilities_excluded_from_nonlease_borrowings':True,'undated_security_tables_not_used_as_zero_evidence':True,'no_thousand_KRW_rounding_residual_zero_inference':True,
  'raw_blank_rows_preserved':[r for r in liab if r['values'][0] is None],'applies_only_to_FY2022_year_end':True,'original_missing_cell':old}
 return change(co,'total_borrowings_2022',proof)

def ivk_fy2023_proof(raw,root,record,mods):
 n=mods['primary_debt_notes_v18'];z=mods['primary_debt_zero_v18'];spec=FY2023;label='IVK_FY2023';old=missing(record,'total_borrowings_2023')
 b=n.load_source(raw,'01414422',2023);rcp=b['source_receipt'];require(rcp==spec['receipt'],label+'_unreviewed_receipt');s=b['source']
 api,apimeta=api_bs(raw,'01414422',2023,z);require(apimeta['receipt']==rcp,label+'_API_receipt_mismatch')
 _,family=public_family(root,'01414422',rcp);listing=public_listing(root,'01414422',rcp,'(2023.12)')
 groups=re.findall(r'<TABLE-GROUP\b[^>]*ACLASS="\{XBRL\}BS_S"[^>]*>[\s\S]*?</TABLE-GROUP>',s);require(len(groups)==1,label+'_unique_OFS_BS_required')
 header=n.clean(groups[0][:2000]);require('단위 : 원' in header or '단위: 원' in header,label+'_BS_unit_not_KRW')
 for y in [2023,2022,2021]:require(f'{y}.12.31' in header,label+'_BS_period_header_missing')
 rows=[]
 for r in n.cells(groups[0]):
  if len(r)!=4 or not r[0]['text']:continue
  rows.append({'label':r[0]['text'],'normalized_label':z.norm(r[0]['text']),'raw_values':[c['text'] for c in r[1:]],'values':[z.number(c['text']) for c in r[1:]]})
 require(len(api)==34,label+'_BS_API_row_count_changed');used=set();matched=[]
 for a in api:
  vals=[z.number(a.get(t,'')) for t in ['thstrm_amount','frmtrm_amount','bfefrmtrm_amount']];hits=[i for i,r in enumerate(rows) if r['normalized_label']==z.norm(a['account_nm']) and r['values']==vals]
  require(len(hits)==1 and hits[0] not in used,label+'_whole_BS_API_row_missing_ambiguous_or_value_conflict');used.add(hits[0]);matched.append({'account_id':a['account_id'],'account_name':a['account_nm'],'source_index':hits[0],'values':vals})
 left=[r for i,r in enumerate(rows) if i not in used]
 require(len(left)==3 and {r['normalized_label'] for r in left}=={'자산','부채','자본'} and all(all(v is None for v in r['values']) for r in left),label+'_unmatched_BS_rows_not_blank_titles')
 liab=liability_partition(rows,spec,z,label)
 require(sha(s[b['start']:b['end']].encode())==spec['notes_sha256'],label+'_unreviewed_OFS_notes_changed_requires_review')
 claim=unique_claim([m for m in re.finditer(r'<P\b[^>]*>[\s\S]*?</P>',s[b['start']:b['end']])],'당사는당기말현재차입금은없으며',spec['claim_sha256'],label,z)
 claim={**claim,'offset':b['start']+claim['offset']}
 tables=[{'offset':b['start']+m.start(),'html':m[0],'text':n.clean(m[0])} for m in re.finditer(r'<TABLE(?=\s|>)[^>]*>[\s\S]*?</TABLE>',s[b['start']:b['end']])]
 witnesses=witness_tables(tables,spec['witnesses'],label)
 later,latermeta=api_bs(raw,'01414422',2024,z);byid={a['account_id']:a for a in later}
 overlap=[]
 for a in api:
  if a['account_id'] in ('ifrs-full_CurrentLiabilities','ifrs-full_NoncurrentLiabilities','ifrs-full_Liabilities') or int(a['ord'])>=32:
   l=byid.get(a['account_id']);require(l is not None and z.number(l.get('frmtrm_amount',''))==z.number(a.get('thstrm_amount','')),label+'_later_comparative_liability_conflict:'+a['account_nm'])
   overlap.append({'account_id':a['account_id'],'value':z.number(a['thstrm_amount'])})
 stocks=[]
 for g in re.finditer(r'<TABLE-GROUP\b[^>]*ACLASS="(SUB_[A-Z]+)"[^>]*>([\s\S]*?)</TABLE-GROUP>',s):
  t=z.norm(n.clean(g[2]))
  for title in SECURITY_GROUPS:
   if t.startswith(title):
    rr=n.cells(g[2]);dates=[c['attrs'].get('AUNITVALUE') for r in rr for c in r if c['attrs'].get('AUNIT')=='BASE_DT'];units=[c['attrs'].get('AUNITVALUE') for r in rr for c in r if c['attrs'].get('AUNIT')=='WON']
    amounts=[c['text'] for r in rr for c in r if re.fullmatch(r'BSS_[A-Z]+_DA(?:\d+|TT)',c['attrs'].get('ACODE',''))]
    stocks.append({'group':title,'base_date':dates,'unit_multiplier_code':units,'all_presented_nil':bool(amounts) and all(z.norm(x)=='-' for x in amounts),'exact_KRW':units==['1'],'used_as_primary_zero_evidence':False})
 require(sorted(x['group'] for x in stocks)==sorted(SECURITY_GROUPS) and all(x['base_date']==['20231231'] and x['all_presented_nil'] for x in stocks),label+'_security_stock_corroboration_changed')
 proof={'version':VERSION,'corp_code':'01414422','fiscal_year':2023,'fs_div':'OFS','currency':'KRW','receipt':rcp,'source_sha256':b['source_sha256'],'source_XML_path':f'document/{rcp}/{rcp}.xml',
  'API':apimeta,'public_family':family,'public_listing':listing,'untyped_BS_note':'original FY2023 BS has no ACODE/ACONTEXT; bound by exact label and all three period amounts',
  'whole_BS_API_reconciliation':matched,'raw_unmatched_blank_rows_preserved':left,'complete_liability_rows':liab,'reviewed_complete_OFS_notes_sha256':spec['notes_sha256'],
  'direct_company_wide_no_borrowing_claim':claim,'liability_composition_notes':witnesses,'later_comparative_overlap':{**latermeta,'liability_rows_agree':len(overlap),'rows':overlap},
  'security_stock_corroboration':stocks,'conditional_capital_table_is_million_KRW_not_exact_zero_proof':True,'value_kind':VALUE_KIND,
  'lease_liabilities_excluded_from_nonlease_borrowings':True,'no_thousand_KRW_rounding_residual_zero_inference':True,'applies_only_to_current_year_not_prior_comparatives':True,'original_missing_cell':old}
 return change('01414422','total_borrowings_2023',proof)

def missing(record,field):
 c=record['financial'][field];require(isinstance(c,dict) and c.get('value') is None and c.get('status') not in {'ready','conflict','quarantined'},'target_not_missing:'+field);return copy.deepcopy(c)
def change(co,field,proof):return {'corp_code':co,'section':'financial','field':field,'value':0,'value_kind':VALUE_KIND,'reason':'independently_reviewed_bounded_source_recovery_v26','provenance':proof}

def panel(root,records,mods):return mods['employee_partition_v24'].panel(root,records)
def propose(raw,records,root=ROOT,targets=None):
 raw=Path(raw).resolve();root=Path(root).resolve();mods=modules(root);panel(root,records,mods);targets=copy.deepcopy(TARGETS if targets is None else targets)
 require(isinstance(targets,list) and targets and all(t in TARGETS for t in targets) and len({tuple(t) for t in targets})==len(targets),'unsupported_or_duplicate_admission_targets')
 changes=[]
 for co,section,field in targets:
  record=next(r for r in records if r['corp_code']==co)
  if field=='total_borrowings_2022':changes.append(fy2022_public_proof(raw,root,co,record,mods['primary_debt_zero_v18']))
  else:changes.append(ivk_fy2023_proof(raw,root,record,mods))
 return json.loads(json.dumps({'version':VERSION,'promotions':changes,'source_candidate_count':len(changes),'database_created':False},ensure_ascii=False,allow_nan=False))
def slim(changes):return [{k:c[k] for k in ['corp_code','section','field','value','value_kind']} for c in changes]
def source_files(root):return {str(p.relative_to(root)):sha(p.read_bytes()) for p in sorted((root/SUPPLEMENTAL).rglob('*')) if p.is_file()}

def contract(raw,records,root=ROOT,targets=None):
 v25=sys.modules.get('filter.targeted_recovery_v25') or importlib.import_module('filter.targeted_recovery_v25')
 root=Path(root).resolve();raw=Path(raw).resolve();mods=modules(root);codes=panel(root,records,mods);fresh=propose(raw,records,root,targets)
 return {'version':26,'scope':{'fiscal_year':2024,'fs_div':'OFS','company_codes':codes,'admission_targets':[[c['corp_code'],c['section'],c['field']] for c in fresh['promotions']]},
  'original_raw_files_sha256':{str(p.relative_to(raw)):sha(p.read_bytes()) for p in sorted(raw.rglob('*')) if p.is_file()},
  'original_record_states_sha256':mods['employee_partition_v24'].states_digest(records),'full_input_records_sha256':digest(v25.normalized_input_records(raw,records)),
  'expected_universe_sha256':sha((root/'expected_universe_v18.json').read_bytes()),'reviewed_code_sha256':{n:sha(safe(root,n).read_bytes()) for n in CODE_FILES},
  'supplemental_sources_sha256':source_files(root),'upstream_admissions_sha256':{n:sha((root/n).read_bytes()) for n in ['kbank_revenue_manifest_v23.json','employee_partition_manifest_v24.json','targeted_recovery_manifest_v25.json']},
  'approved_promotions':slim(fresh['promotions']),'actual_source_proofs_sha256':digest(fresh)}

def apply(raw,records,root=ROOT):
 root=Path(root).resolve();out=copy.deepcopy(records);report={'version':26,'admission_gate':'BLOCK','promotions':[],'integrity_issues':[],'database_created':False}
 try:
  m=read(root/'targeted_recovery_manifest_v26.json');targets=m['scope']['admission_targets'];expected=contract(raw,records,root,targets);scope={k:v for k,v in m.items() if k!='independent_review_artifact'}
  require(scope==expected,'admission_contract_changed:'+','.join(k for k in sorted(set(scope)|set(expected)) if scope.get(k)!=expected.get(k)))
  ref=m['independent_review_artifact'];p=safe(root,ref['path']);require(str(p.relative_to(root)).startswith('verification/independent_reviews/v26/'),'production_review_path_required');blob=p.read_bytes();review=read(p)
  require(sha(blob)==ref['sha256'],'independent_review_artifact_changed')
  require(review.get('review_type')=='targeted_recovery_production_source_admission_independent_execution' and isinstance(review.get('reviewer'),str) and bool(review['reviewer']) and review.get('passed') is True and review.get('actual_source_reextraction_passed') is True and review.get('counterexamples_passed',0)>=10,'production_independent_execution_not_proven')
  require(review.get('reviewed_code_sha256')==expected['reviewed_code_sha256'] and review.get('contract_scope_sha256')==digest(expected),'independent_review_scope_or_code_changed')
  fresh=propose(raw,records,root,targets);require(slim(fresh['promotions'])==expected['approved_promotions'],'fresh_candidates_changed');by={r['corp_code']:r for r in out}
  for c in fresh['promotions']:
   r=by[c['corp_code']];old=missing(r,c['field']);r['financial'][c['field']]={'value':c['value'],'status':'ready','reason':c['reason'],'value_kind':c['value_kind'],'provenance':{'original_before_targeted_recovery_v26':old,'source_recovery':c['provenance'],'independent_review_sha256':ref['sha256'],'review_scope_sha256':digest(expected)}}
  report.update(admission_gate='PASS',promotions=slim(fresh['promotions']),source_proofs=fresh,contract_scope_sha256=digest(expected),source_evidence_gate='PASS')
 except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError,StopIteration,IndexError) as e:out=copy.deepcopy(records);report['integrity_issues']=[str(e) if isinstance(e,ValueError) else 'targeted_v26_admission_failure:'+type(e).__name__]
 return {'records':out,'report':report}
