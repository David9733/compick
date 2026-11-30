"""Read-only primary-source proof for zero residual in explicitly-present debt rows.
Does not replace raw values, write a database, or infer debt absence from tag absence.
"""
import hashlib,json,re,unicodedata,xml.etree.ElementTree as ET,zipfile
from pathlib import Path
PERIODS=('thstrm_amount','frmtrm_amount','bfefrmtrm_amount')
NONNEGATIVE_DEBT_IDS={'dart_BondsIssuedNominalValue','dart_LongTermBorrowingsGross','ifrs-full_ShorttermBorrowings','ifrs-full_Borrowings','dart_CurrentPortionOfConvertibleBonds','dart_ConvertibleBonds','ifrs-full_LongtermBorrowings','ifrs-full_CurrentPortionOfLongtermBorrowings'}
def norm(x):return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(x or '')))
def number(v):
 s=norm(v).replace(',','').replace('−','-')
 if re.fullmatch(r'-?\d+',s):return int(s)
 if re.fullmatch(r'\(\d+\)',s):return -int(s[1:-1])
 return None
def debt_label(s,concept=None):
 n=norm(s)
 return concept in NONNEGATIVE_DEBT_IDS and bool(re.search('차입|사채',n)) and not bool(re.search('리스|보증|권|비용|이자|상환|할인|증금|대여|투자|조정|차금|평가|손익|할증',n))
def verify(rows,document,scope='OFS',*,require_archive=True):
 result={'status':'unverified','reason':'not_established','proofs':[],'archive_verified':False,'eligible_for_promotion':False}
 def fail(reason):return dict(result,reason=reason)
 bs=[r for r in rows if r.get('sj_div')=='BS']
 if not bs or scope not in ('OFS','CFS'):return fail('BS_or_scope_missing')
 meta={}
 for key,pattern in [('corp_code',r'\d{8}'),('bsns_year',r'\d{4}'),('rcept_no',r'\d{14}'),('reprt_code','11011'),('currency','KRW')]:
  vals={str(r.get(key,'')) for r in bs}
  if len(vals)!=1 or not re.fullmatch(pattern,next(iter(vals))):return fail('metadata_'+key)
  meta[key]=next(iter(vals))
 if {r['fs_div'] for r in bs if 'fs_div' in r} not in (set(),{scope}):return fail('metadata_scope')
 p=Path(document)
 if p.stem!=meta['rcept_no'] or p.suffix.lower()!='.xml':return fail('receipt_filename')
 blob=p.read_bytes();s=__import__('textdec').dec(blob)
 if len(blob)>25_000_000:return fail('source_size')
 if not re.search(r'<DOCUMENT-NAME\b[^>]*ACODE="11011"',s):return fail('source_not_annual_report')
 for unit,suffix in [('PERIODFROM','0101'),('PERIODTO','1231')]:
  values=re.findall(r'AUNIT="'+unit+r'"[^>]*AUNITVALUE="(\d{8})"',s)
  if values!=[meta['bsns_year']+suffix]:return fail('source_cover_period_'+unit)
 if require_archive:
  try:
   folder=p.parent.parent;manifest=json.loads((folder/(meta['rcept_no']+'.request.json')).read_text());archive=folder/(meta['rcept_no']+'.zip');payload=archive.read_bytes()
   if manifest['request']['endpoint']!='document.xml' or manifest['request']['params']['rcept_no']!=meta['rcept_no'] or manifest['sha256']!=hashlib.sha256(payload).hexdigest():return fail('archive_request_hash_conflict')
   with zipfile.ZipFile(archive) as zz:
    names=[n for n in zz.namelist() if Path(n).name==p.name]
    if len(names)!=1 or zz.read(names[0])!=blob:return fail('archive_XML_content_conflict')
  except (OSError,KeyError,ValueError,zipfile.BadZipFile):return fail('archive_request_provenance_unavailable')
  result['archive_verified']=True
 company=re.search(r'<COMPANY-NAME\b[^>]*AREGCIK="(\d{8})"',s)
 if not company or company[1]!=meta['corp_code']:return fail('source_company')
 groups=re.findall(r'<TABLE-GROUP\b[^>]*ACLASS="\{XBRL\}BS_'+('S' if scope=='OFS' else 'C')+r'"[^>]*>[\s\S]*?</TABLE-GROUP>',s)
 if len(groups)!=1:return fail('unique_BS_group')
 try:g=ET.fromstring(groups[0])
 except ET.ParseError:return fail('BS_XML')
 units=[norm(''.join(x.itertext())) for x in g.iter() if x.tag in ('P','TE','TU') and re.search(r'단위\s*[:：]',''.join(x.itertext()))]
 if not units or any(not re.fullmatch(r'\(?단위[:：]원\)?',u) for u in units):return fail('unit_not_KRW')
 expectedyears=[int(meta['bsns_year'])-i for i in range(3)];member='SeparateMember' if scope=='OFS' else 'ConsolidatedMember';xr=[]
 for tr in g.iter('TR'):
  cells=list(tr);facts=[c for c in cells if c.get('ACODE') and c.get('ACONTEXT')]
  if not facts:continue
  if len(cells)!=4 or any(c.tag not in ('TD','TE','TU') for c in cells):return fail('three_period_columns')
  label=''.join(cells[0].itertext()).strip('\r\n\t ');indent=len(label)-len(label.lstrip('\u3000'));codes={c.get('ACODE') for c in facts}
  if len(codes)!=1:return fail('concept_conflict')
  vals=[];raw=[]
  for i,c in enumerate(cells[1:]):
   text=''.join(c.itertext()).strip();v=number(text);raw.append(text);vals.append(v)
   if v is None:
    if norm(text) not in ('','-'):return fail('invalid_cell_text')
    if c.get('ACODE') and c.get('ACODE')!=next(iter(codes)):return fail('blank_cell_concept_conflict')
   if v is not None or c.get('ACONTEXT'):
    ctx=c.get('ACONTEXT','');m=re.fullmatch(r'(?:CFY|PFY|BPFY)(\d{4})eFY_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_'+member,ctx)
    if m is None or int(m[1])!=expectedyears[i]:return fail('context_year_scope_dimensions')
    if c.get('ACODE')!=next(iter(codes)) or c.get('ADECIMAL')!='0' or c.get('ANEGATED','N')!='N':return fail('concept_scale_sign')
  xr.append({'code':next(iter(codes)),'name':label,'indent':indent,'values':vals,'raw_values':raw})
 if len(xr)!=len(bs):return fail('whole_BS_row_count')
 bound=[];used=set()
 for x in xr:
  candidates=[r for r in bs if (r.get('account_id')==x['code'] or (norm(r.get('account_nm'))==norm(x['name']) and r.get('account_id')=='-표준계정코드 미사용-' and x['code'].startswith('entity'+meta['corp_code']+'_'))) and all(number(r.get(col))==x['values'][i] for i,col in enumerate(PERIODS))]
  if len(candidates)!=1 or id(candidates[0]) in used:return dict(fail('whole_BS_concept_binding'),detail={'source_code':x['code'],'source_name':x['name'],'candidates':len(candidates)})
  r=candidates[0]
  if any(number(r.get(col))!=x['values'][i] for i,col in enumerate(PERIODS)):return fail('whole_BS_amount_binding')
  used.add(id(r));bound.append((x,r))
 if len({x['code'] for x in xr})!=len(xr):return fail('duplicate_concept')
 bycode={x['code']:x for x in xr}
 for sect in ('ifrs-full_CurrentLiabilities','ifrs-full_NoncurrentLiabilities'):
  starts=[i for i,(x,r) in enumerate(bound) if x['code']==sect]
  if len(starts)!=1:continue
  start=starts[0];head=bound[start][0];end=next((i for i in range(start+1,len(bound)) if bound[i][0]['indent']<=head['indent']),None)
  if end is None:continue
  body=bound[start+1:end]
  if not body or any(x['indent']!=head['indent']+1 for x,r in body):continue
  for i,col in enumerate(PERIODS):
   missing=[(x,r) for x,r in body if x['values'][i] is None]
   if not missing or any(not debt_label(x['name'],x['code']) for x,r in missing):continue
   known=[x['values'][i] for x,r in body if x['values'][i] is not None];total=head['values'][i]
   if total is None or total<0 or any(v<0 for v in known) or total!=sum(known):continue
   # All liability roots must also bind to a balanced source BS for this period.
   needed=('ifrs-full_Assets','ifrs-full_Liabilities','ifrs-full_Equity','ifrs-full_CurrentLiabilities','ifrs-full_NoncurrentLiabilities')
   if any(k not in bycode or bycode[k]['values'][i] is None for k in needed):continue
   val=lambda k:bycode[k]['values'][i]
   if val('ifrs-full_Assets')!=val('ifrs-full_Liabilities')+val('ifrs-full_Equity') or val('ifrs-full_Liabilities')!=val('ifrs-full_CurrentLiabilities')+val('ifrs-full_NoncurrentLiabilities'):continue
   for x,r in missing:
    result['proofs'].append({'method':'whole_BS_bound_flat_nonnegative_debt_zero_residual','corp_code':meta['corp_code'],'reporting_year':int(meta['bsns_year']),'fiscal_year':expectedyears[i],'fs_div':scope,'source_receipt':meta['rcept_no'],'source_sha256':hashlib.sha256(blob).hexdigest(),'currency':'KRW','period_column':col,'account_id':r['account_id'],'source_account_id':x['code'],'account_name':r['account_nm'],'raw_api_value':r.get(col),'raw_document_value':x['raw_values'][i],'derived_value':0,'derivation_kind':'identity_derived_zero_not_explicit_source_zero','section':sect,'section_total':total,'sum_known_siblings':sum(known),'missing_debt_sibling_count':len(missing),'component_codes':[z['code'] for z,rr in body],'component_values':[z['values'][i] for z,rr in body],'all_BS_rows_bound':len(bound),'assumption':'each explicitly present debt liability carrying balance is nonnegative'})
 if result['proofs']:result.update(status='verified',reason='zero_residual_proofs',eligible_for_promotion=result['archive_verified'])
 return result
