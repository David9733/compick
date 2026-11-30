"""Read-only, explicit two-receipt prior-note candidate with source comparisons.
No automatic promotion, no output cell replacement, no DB access.
"""
import json,re,hashlib,sys,xml.etree.ElementTree as ET
from pathlib import Path
_MODULE=Path(__file__).resolve()
if (_MODULE.parent/'primary_debt_notes_v18.py').is_file():
 PKG=_MODULE.parent.parent;ROOT=PKG.parents[2]
else:
 ROOT=_MODULE.parents[3];PKG=ROOT/'work/v19/DART_필터_v19'
sys.path.insert(0,str(PKG/'filter'))
from primary_debt_notes_v18 import load_source,scan_notes,clean
from primary_debt_zero_v18 import norm,number

def sha(b):return hashlib.sha256(b).hexdigest()

def label_key(text):
 n=norm(text)
 return re.sub(r'^(?:(?:[IVXLC]+|[0-9]+)\.|\([0-9]+\))+','',n)

def untyped_bs_period(bundle,g,year):
 """Bind every API BS row to one untyped source row, all three periods."""
 if any(x.get('ACODE') or x.get('ACONTEXT') for x in g.iter()):raise ValueError('mixed_typed_untyped_BS_not_supported')
 api=[r for r in bundle['api']['list'] if r.get('sj_div')=='BS']
 columns=('thstrm_amount','frmtrm_amount','bfefrmtrm_amount');names=('thstrm_nm','frmtrm_nm','bfefrmtrm_nm')
 header_periods=[]
 for x in g.iter('P'):
  text=norm(''.join(x.itertext()));m=re.fullmatch(r'(제[0-9]+기)([0-9]{4})\.12\.31현재',text)
  if m:header_periods.append((m[1],int(m[2])))
 expected=[(norm(api[0][names[i]]),bundle['reporting_year']-i) for i in range(3)]
 if header_periods!=expected:raise ValueError('untyped_BS_header_years_and_API_period_names')
 used=set();result={};ignored=[]
 for tr in g.iter('TR'):
  cs=list(tr)
  if len(cs)!=4 or any(x.tag=='TH' for x in cs):continue
  texts=[''.join(c.itertext()).strip() for c in cs];label=label_key(texts[0]);values=[number(v) for v in texts[1:]]
  if any(v is None and norm(raw) not in ('','-') for v,raw in zip(values,texts[1:])):raise ValueError('untyped_BS_invalid_amount')
  matches=[(i,r) for i,r in enumerate(api) if label_key(r['account_nm'])==label and all(number(r.get(k))==v for k,v in zip(columns,values))]
  if not matches and all(v is None for v in values) and label in {'자산','부채','자본','자본과부채','부채와자본'}:ignored.append(label);continue
  if len(matches)!=1 or matches[0][0] in used:raise ValueError('untyped_BS_unique_label_all_periods_binding')
  i,r=matches[0];used.add(i);aid=r['account_id'];key=aid if aid!='-표준계정코드 미사용-' else 'name:'+label_key(r['account_nm'])
  if key in result:raise ValueError('untyped_BS_duplicate_semantics')
  idx=bundle['reporting_year']-year
  result[key]={'concept':aid,'label':texts[0],'raw':texts[idx+1],'value':values[idx],'period':year,'unit':'KRW','context':None,'binding_kind':'exact_API_label_and_all_three_period_values_with_explicit_header_dates','cell_xml_sha256':sha(ET.tostring(cs[idx+1],encoding='utf-8'))}
 if len(used)!=len(api):raise ValueError('untyped_BS_all_API_rows_must_bind')
 return result

def bs_period(bundle,year):
 s=bundle['source'];groups=re.findall(r'<TABLE-GROUP\b[^>]*ACLASS="\{XBRL\}BS_S"[^>]*>[\s\S]*?</TABLE-GROUP>',s)
 if len(groups)!=1:raise ValueError('unique_OFS_BS_required')
 g=ET.fromstring(groups[0]);units=[norm(''.join(x.itertext())) for x in g.iter() if x.tag in ('P','TE','TU') and re.search(r'단위\s*[:：]',''.join(x.itertext()))]
 if not units or any(not re.fullmatch(r'\(?단위[:：]원\)?',u) for u in units):raise ValueError('BS_unit_not_exact_KRW')
 
 if not any(x.get('ACODE') for x in g.iter()):return untyped_bs_period(bundle,g,year)
 result={};wanted=r'(?:CFY|PFY|BPFY)'+str(year)+r'eFY_ifrs-full_ConsolidatedAndSeparateFinancialStatementsAxis_ifrs-full_SeparateMember'
 for tr in g.iter('TR'):
  cs=list(tr)
  if not cs:continue
  label=''.join(cs[0].itertext()).strip();rowcodes={c.get('ACODE') for c in cs[1:] if c.get('ACODE')}
  if not rowcodes:continue
  if len(rowcodes)!=1:raise ValueError('BS_row_concept_conflict')
  code=next(iter(rowcodes))
  if code.endswith('Abstract'):continue
  column=bundle['reporting_year']-year+1
  if column not in (1,2,3) or len(cs)!=4:raise ValueError('BS_period_columns')
  c=cs[column];raw=''.join(c.itertext()).strip();v=number(raw)
  if v is None and norm(raw) not in ('','-'):raise ValueError('BS_non_numeric_period_cell')
  if v is not None or c.get('ACONTEXT'):
   if not re.fullmatch(wanted,c.get('ACONTEXT','')):raise ValueError('BS_period_OFS_extra_dimension_conflict')
   if c.get('ACODE')!=code or c.get('ADECIMAL')!='0' or c.get('ANEGATED','N')!='N':raise ValueError('BS_scale_sign_concept')
  key='name:'+label_key(label) if code.startswith('entity') else code
  if key in result:raise ValueError('BS_duplicate_concept')
  result[key]={'concept':code,'label':label,'raw':raw,'value':v,'period':year,'unit':'KRW','context':c.get('ACONTEXT'),'cell_xml_sha256':sha(ET.tostring(c,encoding='utf-8'))}
 return result

def compare_period(current,prior,year):
 a,b=bs_period(current,year),bs_period(prior,year);common=sorted(a.keys()&b.keys());changes=[{'concept':k,'current':a[k],'prior':b[k]} for k in common if a[k]['value']!=b[k]['value']]
 only_a=[a[k] for k in sorted(a.keys()-b.keys())];only_b=[b[k] for k in sorted(b.keys()-a.keys())]
 roots=['ifrs-full_Assets','ifrs-full_Liabilities','ifrs-full_Equity','ifrs-full_CurrentLiabilities','ifrs-full_NoncurrentLiabilities']
 complete=all(k in a and k in b and a[k]['value'] is not None and b[k]['value'] is not None for k in roots)
 return {'status':'same_numeric_period_scope' if complete and not changes and all(x['value'] is None for x in only_a+only_b) else 'HOLD','current_fact_count':len(a),'prior_fact_count':len(b),'compared_concepts':len(common),'comparisons':[{'concept':k,'current':a[k],'prior':b[k],'equal':a[k]['value']==b[k]['value']} for k in common],'numeric_changes':changes,'current_only_rows':only_a,'prior_only_rows':only_b,'roots_complete':complete,'omitted_blank_rows_are_not_inferred_zero':True}

def family_check(public,corp,receipt):
 p=public/(receipt+'.html');b=p.read_bytes();side=json.loads((public/(receipt+'.request.json')).read_text());s=b.decode('utf-8')
 if side['endpoint']!='https://dart.fss.or.kr/dsaf001/main.do' or side['params']!={'rcpNo':receipt} or side['sha256']!=sha(b):raise ValueError('public_family_request_hash')
 if not re.search(r"openCorpInfoNew\('"+corp+"'",s):raise ValueError('public_family_company')
 notice=norm(clean(s))
 if re.search(r'철회되었습니다|철회된보고서|철회된공시|본보고서(?:는|가)철회되었',notice):raise ValueError('public_explicit_withdrawal_notice')
 sections=re.findall(r'<select\b[^>]*\bid="family"[^>]*>(.*?)</select>',s,re.S)
 if len(sections)!=1:raise ValueError('public_family_unique_selector')
 options=[]
 for attrs,body in re.findall(r'<option\b([^>]*)>(.*?)</option>',sections[0],re.S):
  m=re.search(r'value="rcpNo=(\d{14})"',attrs)
  if m:options.append({'receipt':m[1],'label':clean(body)})
 if not options or options[0]['receipt']!=receipt or any('철회' in x['label'] for x in options):raise ValueError('public_family_not_latest_or_withdrawn')
 return {'receipt':receipt,'latest_listed_body_receipt':options[0]['receipt'],'body_family':options,'raw_sha256':sha(b),'collected_utc':side['collected_utc'],'scope':'public current body-family snapshot only; attachments separate; not historical API reconstruction','explicit_withdrawal_notice_observed':False,'no_authoritative_historical_nonwithdrawal_status_claimed':True}

def request_check(raw,corp,year):
 p=raw/'fs'/f'{corp}_{year}_OFS.json';m=json.loads(p.with_suffix('.request.json').read_text());req=m['request']
 if req['endpoint']!='fnlttSinglAcntAll.json' or req['params']!={'corp_code':corp,'bsns_year':str(year),'reprt_code':'11011','fs_div':'OFS'} or m['sha256']!=sha(p.read_bytes()):raise ValueError('FS_request_scope_or_hash')
 return {'source_file':str(p.relative_to(raw)),'sha256':m['sha256'],'request_sidecar_sha256':sha(p.with_suffix('.request.json').read_bytes())}

def no_restatement_claim(bundle):
 # Historical correction snippets cannot certify the current annual body.
 source=bundle['source'];current=re.sub(r'<CORRECTION\b[^>]*>[\s\S]*?</CORRECTION>',lambda m:' '*len(m[0]),source)
 if re.search(r'재무제표(?:를)?재작성(?:하였|했)|전기오류(?:를)?수정(?:하여|으로)',norm(clean(current))):raise ValueError('conflicting_positive_restatement_disclosure')
 titles=list(re.finditer(r'<TITLE\b[^>]*AASSOCNOTE="D-0-3-8-0"[^>]*>([\s\S]*?)</TITLE>',current))
 if len(titles)!=1 or norm(clean(titles[0][1]))!='8.기타재무에관한사항':raise ValueError('unique_current_financial_matters_section_required')
 title=titles[0];start=current.rfind('<SECTION-2',0,title.start());end=current.find('</SECTION-2>',title.end())
 if start<0 or end<0 or current.rfind('</SECTION-2>',0,title.start())>start:raise ValueError('current_financial_matters_section_boundary')
 end+=len('</SECTION-2>');scoped=current[start:end]
 paragraphs=[(start+m.start(),m[0],clean(m[1])) for m in re.finditer(r'<P\b[^>]*>([\s\S]*?)</P>',scoped)]
 candidates=[]
 for i,(offset,raw,txt) in enumerate(paragraphs):
  if re.fullmatch(r'(?:가\.)?재무제표재작성등유의사항1\.재무제표재작성해당사항없습니다\.',norm(txt)):
   candidates.append({'heading_offset':offset,'claim_offset':offset,'heading_and_claim':txt,'paragraph_sha256':sha(raw.encode())})
   continue

 if len(candidates)!=1:raise ValueError('unique_explicit_no_restatement_claim_required')
 return {**candidates[0],'current_section':'D-0-3-8-0','source_section_offset':start,'source_section_end':end,'section_sha256':sha(source[start:end].encode()),'historical_CORRECTION_fragments_excluded':True,'supported_claim_format':'combined_heading_and_no_restatement_same_current_financial_paragraph; split/other formats HOLD'}

def inspect(raw,public,corp,selected_year=2024,target_year=2022):
 if target_year!=selected_year-2:raise ValueError('target_period_contract')
 current=load_source(raw,corp,selected_year);prior=load_source(raw,corp,selected_year-1)
 result={'corp_code':corp,'target_field':'total_borrowings_'+str(target_year),'value':None,'candidate_status':'HOLD','eligible_for_promotion':False,'database_creation_allowed':False,'original_value_not_overwritten':True,'source_receipts':{'selected_current':current['source_receipt'],'explicit_prior_note':prior['source_receipt']},'source_hashes':{'current':current['source_sha256'],'prior':prior['source_sha256']},'source_requests':[request_check(raw,corp,selected_year),request_check(raw,corp,selected_year-1)]}
 result['body_families']=[family_check(public,corp,current['source_receipt']),family_check(public,corp,prior['source_receipt'])]
 result['period_comparison']=compare_period(current,prior,target_year)
 if result['period_comparison']['status']!='same_numeric_period_scope':return dict(result,reason='full_comparable_BS_period_binding_failed')
 try:result['explicit_no_restatement_claim']=no_restatement_claim(current)
 except ValueError as e:return dict(result,reason=str(e))
 now=scan_notes(raw,corp,selected_year);old=scan_notes(raw,corp,selected_year-1)
 proofs=[p for p in old['verified_total_proofs'] if p['fiscal_year']==target_year and p['method']=='explicit_net_debt_formula_solved_for_gross_loan_and_bond_balance' and p['precision_KRW']==1]
 bridge=[(a,b) for a in now['verified_total_proofs'] for b in old['verified_total_proofs'] if a['fiscal_year']==b['fiscal_year']==selected_year-1 and a['method']==b['method']=='explicit_net_debt_formula_solved_for_gross_loan_and_bond_balance' and a['amount_KRW']==b['amount_KRW'] and norm(a['gross_debt_definition'])==norm(b['gross_debt_definition'])]
 if len(proofs)!=1 or len(bridge)!=1:return dict(result,reason='unique_prior_exact_formula_and_comparative_definition_bridge_required')
 result.update(candidate_status='READY_FOR_INDEPENDENT_CROSS_RECEIPT_REVIEW',value=proofs[0]['amount_KRW'],source_value_kind='identity_derived_total_from_explicit_prior_annual_note',explicit_target_note_proof=proofs[0],overlap_note_bridge={'current':bridge[0][0],'prior':bridge[0][1]},reason='older_explicit_target_period_note_with_full_period_comparison_and_no_restatement_claim; independent_admission_review_required')
 return result

if __name__=='__main__':
 raw=PKG/'data/sample49_raw';out=ROOT/'work/v20/debt';r=inspect(raw,out/'public_dart','00125725');(out/'dim oa_2022_candidate.json'.replace(' ','')).write_text(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in r.items() if k in ['corp_code','target_field','candidate_status','value','reason','eligible_for_promotion']},ensure_ascii=False))

def propose(raw,records,supplemental_dir):
 """Freshly rebuild candidates; caller must independently review before admission.
 supplemental_dir is the key-free public_dart directory, never a cached ready flag.
 """
 raw=Path(raw);public=Path(supplemental_dir);promotions=[];holds=[]
 for record in records:
  field='total_borrowings_2022';cell=record.get('financial',{}).get(field,{})
  if cell.get('status')=='ready':continue
  cc=record['corp_code']
  try:proof=inspect(raw,public,cc)
  except (ValueError,KeyError,OSError) as e:
   holds.append({'corp_code':cc,'field':field,'reason':'guard_failed:'+type(e).__name__+':'+str(e)});continue
  if proof['candidate_status']=='READY_FOR_INDEPENDENT_CROSS_RECEIPT_REVIEW':
   promotions.append({'corp_code':cc,'section':'financial','field':field,'value':proof['value'],'value_kind':'identity_derived_total','reason':'cross_receipt_prior_annual_exact_net_debt_identity_with_full_BS_period_comparison','provenance':{'selected_receipt':proof['source_receipts']['selected_current'],'explicit_value_receipt':proof['source_receipts']['explicit_prior_note'],'fiscal_year':2022,'fs_div':'OFS','currency':'KRW','original_canonical_cell':cell,'cross_receipt_proof':proof},'independent_admission_required':True,'eligible_for_promotion':False})
  else:holds.append({'corp_code':cc,'field':field,'reason':proof['reason']})
 return {'promotions':promotions,'holds':holds,'source_proof_issues':[],'source_value_replacements_applied':0,'database_created':False,'database_gate':'BLOCK','required_unresolved_baseline':166}
