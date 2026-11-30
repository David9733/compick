"""Company-wide annual-end no-borrowing claim corroborated by debt-security stock.

This is an explicit absence proof, not an absent-account or rounded-zero rule.
All original document dashes and API blanks are preserved.
"""
import hashlib,json,re,tempfile,xml.etree.ElementTree as ET
from pathlib import Path
from primary_debt_notes_v18 import load_source,cells,clean
from primary_debt_zero_v18 import norm,number,verify as verify_full_BS

GROUPS={
 'SUB_BLC':('기업어음증권미상환잔액',('BL','BC','BLC')),
 'SUB_ELPN':('단기사채미상환잔액',('EL','EP','ELP')),
 'SUB_CNC':('회사채미상환잔액',('CN','CC','CNC')),
 'SUB_NEF':('신종자본증권미상환잔액',('NE','NF','NEF')),
 'SUB_CEF':('조건부자본증권미상환잔액',('CE','CF','CEF')),
}

def prove_loaded(bundle):
 source=bundle['source'];scoped=source[bundle['start']:bundle['end']];base={k:v for k,v in bundle.items() if k not in ('api','source','start','end')};result={**base,'status':'unverified','eligible_for_promotion':False,'proofs':[]}
 def fail(reason):return dict(result,reason=reason)
 claims=[]
 for m in re.finditer(r'<P\b[^>]*>([\s\S]*?)</P>',scoped):
  plain=clean(m[1]);n=norm(plain)
  # No qualifier may occur between the company subject, annual end and debt.
  claim=re.search(r'(?:당사는|(?<![가-힣])회사는)당기말현재차입금은없(?:으며|습니다|음)',n)
  if claim is None:continue
  if re.search(r'다만|예외|제외|일부',n):continue
  claims.append({'paragraph_text':plain,'exact_normalized_claim':claim[0],'source_offset':bundle['start']+m.start(),'paragraph_sha256':hashlib.sha256(m[0].encode()).hexdigest()})
 if len(claims)!=1:return fail('unique_unqualified_company_wide_annual_end_absence_claim_required')
 # load_source already authenticated the source archive. Re-run the frozen
 # complete primary-BS/API binding on these exact in-memory document bytes,
 # including every blank/nonblank amount, before trusting API conflict checks.
 if bundle.get('archive_verified') is not True:return fail('authenticated_archive_required')
 if hashlib.sha256(source.encode()).hexdigest()!=bundle.get('source_sha256'):return fail('source_bytes_hash_mismatch')
 with tempfile.TemporaryDirectory(prefix='debt-absence-bs-') as tmp:
  doc=Path(tmp)/(bundle['source_receipt']+'.xml');doc.write_bytes(source.encode())
  binding=verify_full_BS(bundle['api'].get('list',[]),doc,'OFS',require_archive=False)
 if binding.get('reason') not in ('not_established','zero_residual_proofs'):return fail('complete_primary_BS_API_binding_required:'+binding.get('reason','unknown'))
 result['primary_BS_API_binding']={'status':'verified_complete_binding','method':'frozen_whole_BS_concept_period_amount_unit_scope_binding','source_sha256':bundle['source_sha256'],'binding_reason':binding['reason'],'archive_verified_by_upstream_load_source':True}
 # Independently inspect primary BS hierarchy as well: an erroneous API ord
 # cannot move an observed liability into the asset section and hide a conflict.
 groups=re.findall(r'<TABLE-GROUP\b[^>]*ACLASS="\{XBRL\}BS_S"[^>]*>[\s\S]*?</TABLE-GROUP>',source)
 if len(groups)!=1:return fail('unique_primary_BS_scope_required')
 root=ET.fromstring(groups[0]);primary_inside=False;primary_conflict_checks=[]
 for tr in root.iter('TR'):
  cs=list(tr)
  if len(cs)!=4:continue
  concepts={c.get('ACODE') for c in cs[1:] if c.get('ACODE')}
  if len(concepts)!=1:continue
  aid=next(iter(concepts));name=norm(''.join(cs[0].itertext()))
  if aid in ('ifrs-full_CurrentLiabilities','ifrs-full_NoncurrentLiabilities'):primary_inside=True;continue
  if aid in ('ifrs-full_Liabilities','ifrs-full_Equity','ifrs-full_EquityAndLiabilities'):primary_inside=False;continue
  if primary_inside and re.search('차입|사채',name):
   raw=''.join(cs[1].itertext()).strip();v=number(raw);primary_conflict_checks.append({'source_account_id':aid,'source_name':name,'raw_value':raw,'numeric_value':v})
   if v is not None and v!=0:return fail('nonzero_primary_BS_debt_contradicts_company_absence_claim')
 result['primary_BS_debt_conflict_checks']=primary_conflict_checks
 # Explicit source/API conflicts block the claim, including negative nonzero
 # debt amounts. API blanks remain blanks and are not evidence of absence.
 bs=[r for r in bundle['api'].get('list',[]) if r.get('sj_div')=='BS']
 try:orders=[int(r['ord']) for r in bs]
 except (KeyError,ValueError,TypeError):return fail('ordered_BS_scope_required')
 if len(set(orders))!=len(orders):return fail('duplicate_BS_order')
 inside=False;headers=0;checked=[]
 for r in sorted(bs,key=lambda x:int(x['ord'])):
  aid=r.get('account_id','');name=norm(r.get('account_nm'))
  if aid in ('ifrs-full_CurrentLiabilities','ifrs-full_NoncurrentLiabilities'):inside=True;headers+=1;continue
  if aid in ('ifrs-full_Liabilities','ifrs-full_Equity','ifrs-full_EquityAndLiabilities'):inside=False;continue
  if inside and re.search('차입|사채',name):
   v=number(r.get('thstrm_amount',''));checked.append({'account_id':aid,'account_name':r.get('account_nm'),'raw_value':r.get('thstrm_amount'),'numeric_value':v})
   if v is not None and v!=0:return fail('nonzero_API_debt_contradicts_company_absence_claim')
 if headers!=2:return fail('complete_current_noncurrent_BS_scope_required')
 stocks=[]
 for group,(heading,prefixes) in GROUPS.items():
  matches=list(re.finditer(r'<TABLE-GROUP\b[^>]*ACLASS="'+group+r'"[^>]*>([\s\S]*?)</TABLE-GROUP>',source))
  if len(matches)!=1:return fail('unique_security_stock_group_required_'+group)
  m=matches[0];g=m[1];rr=cells(g)
  titles=re.findall(r'<TITLE\b[^>]*>(.*?)</TITLE>',g,re.S)
  if len(titles)!=1 or norm(clean(titles[0]))!=heading:return fail('security_stock_heading_scope_'+group)
  dates=[c['attrs'].get('AUNITVALUE') for r in rr for c in r if c['attrs'].get('AUNIT')=='BASE_DT']
  units=[c['attrs'].get('AUNITVALUE') for r in rr for c in r if c['attrs'].get('AUNIT')=='WON']
  if dates!=[str(bundle['reporting_year'])+'1231']:return fail('security_stock_not_exact_year_end_'+group)
  if units!=['1']:return fail('security_stock_not_exact_KRW_'+group)
  observed={};details=[]
  for r in rr:
   for c in r:
    code=c['attrs'].get('ACODE','');f=re.fullmatch(r'BSS_([A-Z]+)_(DA(?:\d+|TT))',code)
    if f is None:continue
    if f[1] not in prefixes or code in observed:return fail('ambiguous_security_stock_concept_'+group)
    n=norm(c['text']);v=number(c['text'])
    if n!='-' and v!=0:return fail('security_stock_non_nil_or_missing_'+group)
    observed[code]=c;details.append({'account_code':code,'reported_text':c['text'],'row_index':c['row_index'],'physical_cell_index':c['physical_cell_index']})
  suffixsets=[{code[len('BSS_'+prefix+'_'):] for code in observed if code.startswith('BSS_'+prefix+'_')} for prefix in prefixes]
  if not suffixsets or any('DATT' not in ss or len(ss)<3 for ss in suffixsets) or not all(ss==suffixsets[0] for ss in suffixsets):return fail('complete_public_private_total_stock_grid_required_'+group)
  stocks.append({'group':group,'heading':heading,'base_date':dates[0],'unit':'KRW','unit_multiplier':1,'source_offset':m.start(),'group_sha256':hashlib.sha256(m[0].encode()).hexdigest(),'public_private_total_prefixes':list(prefixes),'raw_stock_cells':details,'meaning':'explicit presented nil outstanding securities, corroborated by company-wide no-borrowing claim; raw dash preserved'})
 result.update(status='verified_explicit_company_wide_absence',eligible_for_promotion=True,fiscal_year=bundle['reporting_year'],amount_KRW=0,precision_KRW=1,source_value_kind='explicit_company_wide_absence_corrob_by_year_end_security_stocks',raw_API_values_unchanged=True,raw_document_cells_unchanged=True,not_derived_from_absent_account_or_rounded_zero=True,company_claim=claims[0],security_stock_proofs=stocks,API_debt_conflict_checks=checked)
 return result

def prove(raw_dir,corp_code,year=2024):return prove_loaded(load_source(raw_dir,corp_code,year))

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--raw',required=True);p.add_argument('--out',required=True);a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True);summary=[]
 for file in sorted((Path(a.raw)/'fs').glob('*_2024_OFS.json')):
  cc=file.stem[:8]
  try:r=prove(a.raw,cc);(out/f'{cc}_absence_proof.json').write_text(json.dumps(r,ensure_ascii=False,indent=2));summary.append({'corp_code':cc,'status':r['status'],'reason':r.get('reason')})
  except Exception as e:summary.append({'corp_code':cc,'error':type(e).__name__+':'+str(e)})
 (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));print(json.dumps(summary,ensure_ascii=False))
