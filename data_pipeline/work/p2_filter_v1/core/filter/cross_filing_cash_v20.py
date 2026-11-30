"""Source-only proposal engine. No writes, no ready promotion, no DB operations.

Later annual reports may explicitly disclose a formerly blank comparable cell.
An explicit number is not absence-as-zero. Both observations remain preserved.
This module proposes only when all previously observed CF lines reconcile,
separate BS comparatives agree and the supplemental source/receipt is bound.
Independent admission review remains the caller's responsibility.
"""
from pathlib import Path
import hashlib,html,json,re,unicodedata
from urllib.parse import urlparse,parse_qs

ALIASES={
 '장기금융상품의감소':'장기금융상품의처분',
 '선급금의취득':'투자활동으로분류된선급금의증가',
 '자기주식의취득':'자기주식의취득으로인한현금의유출',
 '현금및현금성자산의순증가(감소)':'환율변동효과반영전현금및현금성자산의순증가(감소)',
}

class ProofError(ValueError):pass
def sha(b):return hashlib.sha256(b).hexdigest()
def text(s):return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]+>',' ',s))).strip()
def norm(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
def number(s):
 s=norm(s).replace(',','').replace('−','-')
 if not s or s in ['-','—','–']:return None
 if s.startswith('(') and s.endswith(')'):s='-'+s[1:-1]
 return int(s) if re.fullmatch(r'-?\d+',s) else None
def table_rows(s):
 result=[]
 for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>',s,re.I|re.S):
  cs=[text(c) for c in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>',tr,re.I|re.S)]
  if cs:result.append(cs)
 return result
def group(label):
 n=re.sub(r'^[ⅠⅡⅢIVX.0-9]+','',norm(label))
 for prefix,g in [('영업','operating'),('투자','investing'),('재무','financing')]:
  if re.match(prefix+r'활동(?:(?:으로인한|으로부터의)?현금흐름)',n):return g
 return None

def bound_file(base,entry,kind,main=None):
 spec=entry[kind];p=(base/spec['file']).resolve()
 if not p.is_relative_to(base.resolve()):raise ProofError('supplement_path_outside_manifest_root')
 blob=p.read_bytes()
 if sha(blob)!=spec['sha256']:raise ProofError('supplement_'+kind+'_hash_mismatch')
 request=json.loads(p.with_suffix('.request.json').read_text())
 if request.get('sha256')!=sha(blob) or request.get('status')!=200:raise ProofError('supplement_'+kind+'_HTTP_response_binding')
 u=request['request']['url'];url=urlparse(u)
 if request['request'].get('method')!='GET' or request.get('final_url')!=u:raise ProofError('supplement_actual_HTTP_method_or_final_origin_mismatch')
 if url.scheme!='https' or url.hostname!='dart.fss.or.kr':raise ProofError('supplement_non_DART_endpoint')
 query={k:v[0] for k,v in parse_qs(url.query).items()}
 if query!=request['request']['params']:raise ProofError('supplement_HTTP_params_not_actual_URL')
 if query.get('rcpNo')!=entry['receipt']:raise ProofError('supplement_receipt_mismatch')
 s=__import__('textdec').dec(blob)
 if kind=='main':
  if url.path!='/dsaf001/main.do' or query!={'rcpNo':entry['receipt']}:raise ProofError('supplement_main_request_mismatch')
  if "openCorpInfoNew('"+entry['corp_code']+"'" not in s:raise ProofError('supplement_main_company_mismatch')
 else:
  if url.path!='/report/viewer.do':raise ProofError('supplement_viewer_endpoint_mismatch')
  n=spec['node'];expected={k:n[k] for k in ['rcpNo','dcmNo','eleId','offset','length','dtd']}
  if query!=expected or n['rcpNo']!=entry['receipt']:raise ProofError('supplement_viewer_exact_node_binding')
  if main is None:raise ProofError('main_required_for_node_binding')
  nodes=[]
  for chunk in re.findall(r"node\d+\['text'\][\s\S]*?node\d+\['dtd'\]\s*=\s*\"[^\"]+\";",main):
   nodes.append(dict(re.findall(r"node\d+\['([^']+)'\]\s*=\s*\"([^\"]*)\"",chunk)))
  if not any(all(v.get(k)==n.get(k) for k in ['text','rcpNo','dcmNo','eleId','offset','length','dtd']) for v in nodes):raise ProofError('supplement_node_not_in_bound_main')
 return s

def family(main,receipt,cutoff):
 visible=re.sub(r'<(script|style)\b[^>]*>[\s\S]*?</\1>','',main,flags=re.I)
 visible=norm(text(visible))
 if any(phrase in visible for phrase in ['본보고서는철회되었습니다','본공시는철회되었습니다','본보고서는철회된보고서입니다']):raise ProofError('supplement_main_explicit_withdrawal_banner')
 m=re.search(r'<select\b[^>]*id="family"[^>]*>(.*?)</select>',main,re.I|re.S)
 if not m:raise ProofError('supplement_family_control_missing')
 bodies=[]
 for value,title in re.findall(r'<option\b[^>]*value="([^"]+)"[^>]*>(.*?)</option>',m[1],re.I|re.S):
  value=html.unescape(value);q=parse_qs(value);r=(q.get('rcpNo') or [None])[0]
  if r and r[:8]<=cutoff:
   if '철회' in text(title):raise ProofError('supplement_family_withdrawal_requires_review')
   bodies.append({'receipt':r,'title':text(title)})
 if not bodies or max(x['receipt'] for x in bodies)!=receipt:raise ProofError('supplement_not_latest_asof_family_body')
 # Attachments are catalogued separately and cannot replace a family body.
 am=re.search(r'<select\b[^>]*id="att"[^>]*>(.*?)</select>',main,re.I|re.S)
 atts=[{'params':html.unescape(v),'title':text(t)} for v,t in re.findall(r'<option\b[^>]*value="([^"]+)"[^>]*>(.*?)</option>',am[1] if am else '',re.I|re.S) if v!='null']
 return {'bodies':bodies,'attachments':atts,'latest_body_verified_asof':cutoff,'attachment_body_equivalence_inferred':False}

def ordered_header(s,year,kind):
 head=norm(text(s)[:900])
 if '연결' in head or re.findall(r'\(단위:([^)]*)\)',head)!=['원']:raise ProofError('supplement_'+kind+'_scope_or_KRW_unit')
 if kind=='CF':periods=re.findall(r'제(\d+)기(20\d{2})\.01\.01부터(20\d{2})\.12\.31까지',head)
 else:periods=[(term,y,y) for term,y in re.findall(r'제(\d+)기(20\d{2})\.12\.31현재',head)]
 if [(int(a),int(b)) for _,a,b in periods]!=[(year,year),(year-1,year-1),(year-2,year-2)]:raise ProofError('supplement_'+kind+'_ordered_annual_header')
 headers=[r for r in table_rows(s) if len(r)==4 and all(re.fullmatch(r'제\d+기',norm(c)) for c in r[1:])]
 if len(headers)!=1 or [norm(c) for c in headers[0][1:]]!=['제'+term+'기' for term,_,_ in periods]:raise ProofError('supplement_'+kind+'_numeric_column_header_order')
 return [int(y) for _,y,_ in periods]

def extract_cf(s,entry):
 title=entry['cf']['node']['text'];y=entry['report_year']
 if not re.fullmatch(r'4-\d+\.\s*현금흐름표',title):raise ProofError('supplement_CF_not_explicit_separate_section')
 ordered_header(s,y,'CF')
 rs=[r for r in table_rows(s) if len(r)==4]
 out=[];state=None
 for r in rs:
  if group(r[0]):state=group(r[0])
  out.append({'label':r[0],'key':norm(r[0]),'activity':state,'texts':r[1:],'values':[number(x) for x in r[1:]]})
 return out

def extract_original(raw,record):
 # Existing audited loader binds original BS/API/document ZIP and HTTP sidecars.
 from audit_asset_opening_v18 import load_assets
 from filter.primary_cash_proof_v18 import rows
 fsfacts,source=load_assets(raw,record['corp_code'],record['fiscal_year'],record['fs_div'])
 groups=re.findall(r'<TABLE-GROUP\b[^>]*ACLASS="\{XBRL\}CF_S"[^>]*>[\s\S]*?</TABLE-GROUP>',source)
 if len(groups)!=1:raise ProofError('original_unique_OFS_CF_group_required')
 rr=rows(groups[0]);out=[];state=None
 for r in rr:
  if len(r)!=4:continue
  aid=r[1]['attrs'].get('ACODE');label=r[0]['text']
  if group(label):state=group(label)
  expected=[]
  for i,cell in enumerate(r[1:]):
   v=number(cell['text']);context=cell['attrs'].get('ACONTEXT')
   if v is not None:
    stamp='eFY' if aid in {'dart_CashAndCashEquivalentsAtBeginningOfPeriodCf','dart_CashAndCashEquivalentsAtEndOfPeriodCf'} else 'dFY'
    want=['C','P','BP'][i]+'FY'+str(record['fiscal_year']-i)+stamp+'_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_SeparateMember'
    if context!=want or cell['attrs'].get('ADECIMAL')!='0':raise ProofError('original_CF_context_or_scale')
   expected.append(v)
  out.append({'label':label,'key':norm(label),'activity':state,'values':expected,'texts':[c['text'] for c in r[1:]],'concept':aid,'contexts':[c['attrs'].get('ACONTEXT') for c in r[1:]]})
 return fsfacts,out

def bs_checks(s,entry,original):
 if not re.fullmatch(r'4-1\.\s*재무상태표',entry['bs']['node']['text']):raise ProofError('supplement_BS_not_explicit_OFS')
 yy=entry['report_year']
 ordered_header(s,yy,'BS')
 found=[r for r in table_rows(s) if len(r)==4 and norm(r[0])=='자산총계']
 if len(found)!=1:raise ProofError('supplement_BS_unique_total')
 vals=dict(zip([yy,yy-1,yy-2],[number(v) for v in found[0][1:]]))
 overlaps=sorted(set(vals)&set(original['assets']))
 if len(overlaps)<2 or any(vals[y]!=original['assets'][y] for y in overlaps):raise ProofError('supplement_BS_comparative_total_conflict')
 return {'new_BS_assets':vals,'verified_overlapping_original_assets':{y:vals[y] for y in overlaps}}

def review_period(old,new,oldyear,newyear,target):
 oi=oldyear-target;ni=newyear-target
 if oi not in range(3) or ni not in range(3):raise ProofError('target_not_in_both_CF_reports')
 matches=[];aliases=[]
 for r in old:
  v=r['values'][oi]
  if v is None:continue
  key=ALIASES.get(r['key'],r['key']);ns=[n for n in new if n['key']==key]
  if len(ns)!=1:raise ProofError('original_observed_CF_row_not_uniquely_reconciled:'+r['key'])
  n=ns[0]
  if r['activity']!=n['activity'] or n['values'][ni]!=v:raise ProofError('original_observed_CF_value_or_activity_changed:'+r['key'])
  ev={'old_label':r['label'],'new_label':n['label'],'concept':r['concept'],'old_literal':r['texts'][oi],'new_literal':n['texts'][ni],'value_KRW':v,'activity':r['activity']}
  matches.append(ev)
  if key!=r['key']:aliases.append(ev)
 original_interest=[r for r in old if r['concept']=='ifrs-full_InterestPaidClassifiedAsOperatingActivities']
 if len(original_interest)!=1 or original_interest[0]['values'][oi] is not None:raise ProofError('original_operating_interest_must_be_explicit_blank')
 candidates=[r for r in new if r['activity']=='operating' and re.fullmatch(r'이자(?:의)?지급(?:\(영업\))?',r['key'])]
 if len(candidates)!=1:raise ProofError('new_unique_explicit_operating_interest_required')
 interest=candidates[0];literal=interest['texts'][ni];paid=interest['values'][ni]
 if paid is None or paid>0:raise ProofError('new_operating_interest_blank_or_wrong_sign')
 op=[i for i,r in enumerate(new) if group(r['label'])=='operating'];inv=[i for i,r in enumerate(new) if group(r['label'])=='investing']
 if len(op)!=1 or len(inv)!=1 or inv[0]<=op[0]:raise ProofError('new_CF_activity_boundaries_ambiguous')
 body=new[op[0]+1:inv[0]]
 allowed=[r for r in body if re.fullmatch(r'영업활동으로부터창출된현금흐름|이자수취|이자지급\(영업\)|배당금수취\(영업\)|법인세납부\(환급\)',r['key'])]
 if len(allowed)!=len(body) or any(r['values'][ni] is None for r in allowed):raise ProofError('new_CF_unproven_components')
 if sum(r['values'][ni] for r in body)!=new[op[0]]['values'][ni]:raise ProofError('new_CF_identity_does_not_reconcile')
 return {'target_year':target,'observed_new_interest_literal':literal,'observed_new_interest_magnitude_KRW':abs(paid),'old_interest_literal':original_interest[0]['texts'][oi],'old_interest_value_preserved':None,'old_interest_context_preserved':original_interest[0]['contexts'][oi],'original_observed_CF_rows_verified':len(matches),'all_existing_CF_values_and_activity_match':True,'matched_rows':matches,'explicit_aliases_review_required':aliases,'new_OCF_KRW':new[op[0]]['values'][ni],'new_components_sum_KRW':sum(r['values'][ni] for r in body),'literal_numeric_fact_not_arithmetic_zero_inference':True}

def propose(raw,records,supplemental_dir):
 raw=Path(raw);base=Path(supplemental_dir);m=json.loads((base/'manifest.json').read_text());by={r['corp_code']:r for r in records};out=[];reviews=[]
 if m.get('purpose')!='cross_filing_literal_cash_observation' or m.get('asof_date')!='20261025':raise ProofError('supplement_manifest_scope_or_cutoff')
 for entry in m['reports']:
  cc=entry['corp_code'];r=by[cc];result={'corp_code':cc,'source_receipt':entry['receipt'],'status':'hold','changes':[]}
  try:
   if entry['receipt'][:8]>m['asof_date'] or entry['report_year']!=r['fiscal_year']+1 or r['fs_div']!='OFS' or entry.get('fs_div')!=r['fs_div']:raise ProofError('supplement_report_year_scope_or_cutoff')
   main=bound_file(base,entry,'main');result['family']=family(main,entry['receipt'],m['asof_date'])
   cf=bound_file(base,entry,'cf',main);new=extract_cf(cf,entry);bs=bound_file(base,entry,'bs',main);notes=bound_file(base,entry,'notes',main)
   if norm(entry['notes']['node']['text'])!='5.재무제표주석':raise ProofError('supplement_notes_not_explicit_OFS')
   notes_plain=norm(text(notes))
   if re.search(r'(?:이자.{0,15}지급|지급.{0,15}이자).{0,100}(?:분류를변경|재분류하|분류변경|회계정책의변경)',notes_plain):raise ProofError('supplement_interest_classification_change_requires_review')
   facts,old=extract_original(raw,r);result['original_binding']=facts;result['BS_comparative_checks']=bs_checks(bs,entry,facts);periods=[]
   for year in [r['fiscal_year'],r['fiscal_year']-1]:
    key=f'operating_interest_adjustment_{year}'
    if r['interest_adjustment'][key]['status']=='ready':continue
    try:
     proof=review_period(old,new,r['fiscal_year'],entry['report_year'],year);proof.update(original_receipt=facts['source_receipt'],supplement_receipt=entry['receipt'],supplement_report_year=entry['report_year'],source_CF_sha256=entry['cf']['sha256'],source_main_sha256=entry['main']['sha256'],source_BS_sha256=entry['bs']['sha256'],source_notes_sha256=entry['notes']['sha256'])
     amount=proof['observed_new_interest_magnitude_KRW'];ocf=r['derived_cash'][f'ocf_{year}_krw'];avg=r['derived_cash'][f'average_assets_{year}_krw']
     if ocf['status']!='ready' or ocf['value']!=proof['new_OCF_KRW']:raise ProofError('canonical_OCF_not_verified_same_period')
     changes=[{'corp_code':cc,'section':'interest_adjustment','field':key,'proposed_value':amount,'value_kind':'observed_in_later_comparative_filing','proof':proof},{'corp_code':cc,'section':'derived_cash','field':f'ocf_preinterest_{year}_krw','proposed_value':ocf['value']+amount,'value_kind':'deterministic_from_verified_OCF_and_supplemental_observation','proof':proof}]
     if avg['status']=='ready' and isinstance(avg['value'],(int,float)) and avg['value']>0:
      fresh_average=(facts['assets'][year]+facts['assets'][year-1])/2
      if avg['value']!=fresh_average:raise ProofError('canonical_mean_assets_not_fresh_original_BS_average')
      proof['fresh_original_average_assets_KRW']=fresh_average
      changes.append({'corp_code':cc,'section':'derived_cash','field':f'ocf_asset_ratio_preinterest_{year}','proposed_value':(ocf['value']+amount)/avg['value'],'value_kind':'deterministic_from_verified_inputs','proof':proof})
     # Proposals are NOT status-ready mutations. The original blank stays blank.
     result['changes']+=changes;out+=changes;periods.append({'year':year,'status':'candidate_requires_independent_admission','proposed_fields':[c['field'] for c in changes]})
    except (ProofError,ValueError,KeyError) as e:periods.append({'year':year,'status':'hold','reason':str(e)})
   result.update(status='candidate_requires_independent_admission' if result['changes'] else 'hold',periods=periods)
  except (ProofError,OSError,ValueError,KeyError) as e:result['reason']=str(e)
  reviews.append(result)
 return {'version':20,'candidate_changes':out,'report_reviews':reviews,'original_records_modified':False,'original_missing_values_preserved':True,'source_readiness_approved':False,'database_creation_allowed':False}
