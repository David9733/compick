"""Generic read-only extraction of debt-note table evidence; no company exceptions.
Emits candidates with source precision, cell coordinates and scope. No raw overwrite.
"""
import hashlib,html,json,re,zipfile
from pathlib import Path
from primary_debt_zero_v18 import number,norm

def clean(s):return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]*>',' ',s))).strip()
def cells(table):
 rows=[]
 for ri,tr in enumerate(re.finditer(r'<TR\b[^>]*>([\s\S]*?)</TR>',table)):
  rr=[]
  for ci,m in enumerate(re.finditer(r'<(TD|TE|TU|TH)\b([^>]*)>([\s\S]*?)</\1>',tr[1])):
   rr.append({'text':clean(m[3]),'attrs':dict(re.findall(r'(\w+)="([^"]*)"',m[2])),'row_index':ri,'physical_cell_index':ci})
  if rr:rows.append(rr)
 return rows

def load_source(raw_dir,corp_code,year):
 raw_dir=Path(raw_dir);api=json.loads((raw_dir/'fs'/f'{corp_code}_{year}_OFS.json').read_text());ar=api.get('list',[])
 if not ar:raise ValueError('API missing')
 for key,want in [('corp_code',corp_code),('bsns_year',str(year)),('reprt_code','11011'),('currency','KRW')]:
  if {r.get(key) for r in ar}!={want}:raise ValueError('API metadata '+key)
 receipts={r.get('rcept_no') for r in ar}
 if len(receipts)!=1:raise ValueError('receipt ambiguity')
 receipt=next(iter(receipts));p=raw_dir/'document'/receipt/f'{receipt}.xml';blob=p.read_bytes();s=__import__('textdec').dec(blob)
 if not re.search(r'<COMPANY-NAME\b[^>]*AREGCIK="'+corp_code+'"',s):raise ValueError('source company')
 if not re.search(r'<DOCUMENT-NAME\b[^>]*ACODE="11011"',s):raise ValueError('source report kind')
 for unit,suffix in [('PERIODFROM','0101'),('PERIODTO','1231')]:
  if re.findall(r'AUNIT="'+unit+r'"[^>]*AUNITVALUE="(\d{8})"',s)!=[str(year)+suffix]:raise ValueError('source annual period')
 folder=p.parent.parent;manifest=json.loads((folder/(receipt+'.request.json')).read_text());archive=folder/(receipt+'.zip');payload=archive.read_bytes()
 if manifest['request']['endpoint']!='document.xml' or manifest['request']['params']['rcept_no']!=receipt or manifest['sha256']!=hashlib.sha256(payload).hexdigest():raise ValueError('archive request hash')
 with zipfile.ZipFile(archive) as zz:
  names=[n for n in zz.namelist() if Path(n).name==p.name]
  if len(names)!=1 or zz.read(names[0])!=blob:raise ValueError('archive XML mismatch')
 titles=[(m.start(),clean(m[1])) for m in re.finditer(r'<TITLE\b[^>]*>(.*?)</TITLE>',s,re.S)]
 starts=[pos for pos,t in titles if re.fullmatch(r'5\.\s*재무제표\s*주석',t)]
 if len(starts)!=1:raise ValueError('unique separate notes scope')
 st=starts[0];end=s.find('</SECTION-2>',st)
 if end<0:end=None
 if end is None:raise ValueError('notes closed boundary')
 return {'source':s,'start':st,'end':end,'api':api,'corp_code':corp_code,'reporting_year':year,'source_receipt':receipt,'source_sha256':hashlib.sha256(blob).hexdigest(),'archive_verified':True,'fs_div':'OFS'}

def scan_notes(raw_dir,corp_code,year=2024):
 b=load_source(raw_dir,corp_code,year);s=b.pop('source');st=b.pop('start');end=b.pop('end');api=b.pop('api');out={**b,'direct_total_candidates':[],'debt_detail_tables':[],'absence_narratives':[],'verified_total_proofs':[],'category_total_candidates':[]}
 scoped=s[st:end]
 for match in re.finditer(r'(?:당사|회사)는?\s*당기말\s*현재\s*(?:차입금|차입부채)은?\s*없(?:으며|습니다|음)',clean(scoped)):
  out['absence_narratives'].append({'fiscal_year':year,'exact_quote':match[0],'scope':'same annual OFS notes','numeric_total_not_automatically_promoted':True})
 tables=list(re.finditer(r'<TABLE(?=\s|>)[^>]*>[\s\S]*?</TABLE>',s))
 for ti,m in enumerate(tables):
  if not st<m.start()<end:continue
  rr=cells(m[0]);text=clean(m[0]);previous=clean(s[max(st,m.start()-900):m.start()]);unitmatches=re.findall(r'단위\s*[:：]\s*(천원|백만원|원)',previous[-450:]+' '+text[:150]);unit=unitmatches[-1] if unitmatches else None
  if not unit:continue
  scale={'원':1,'천원':1000,'백만원':1000000}[unit]
  evidence={**b,'table_index':ti,'table_start_offset':m.start(),'table_sha256':hashlib.sha256(m[0].encode()).hexdigest(),'unit':unit,'unit_scale_to_KRW':scale,'precision_KRW':scale,'previous_text':previous[-600:],'table_rows':rr}
  debtrows=[r for r in rr if r and re.search('차입금|사채|차입부채',r[0]['text'])]
  if debtrows:out['debt_detail_tables'].append(evidence)
  # A closed net-debt identity, with gross debt's exact scope printed in label.
  header_end_ok=any(len(r)==3 and ((norm(r[1]['text']),norm(r[2]['text']))==('당기말','전기말') or ((norm(r[1]['text']),norm(r[2]['text']))==('당기','전기') and re.search(r'당기말과전기말현재',norm(previous)))) for r in rr)
  if len(rr)>2 and header_end_ok and scale==1:
   for dr in rr:
    if len(dr)!=3:continue
    dl=norm(dr[0]['text']);vm=re.fullmatch(r'금융부채\(차입금\+전환사채\)\(([A-Z])\)',dl)
    if vm is None:continue
    if sum(len(z)==3 and norm(z[0]['text'])==dl for z in rr)!=1:continue
    variable=vm[1]
    for nr in rr:
     if len(nr)!=3:continue
     formula=re.fullmatch(r'순차입금\('+variable+r'-([A-Z])\)',norm(nr[0]['text']))
     if formula is None:continue
     if sum(len(z)==3 and norm(z[0]['text'])==norm(nr[0]['text']) for z in rr)!=1:continue
     cash=[r for r in rr if len(r)==3 and re.fullmatch(r'현금및현금성자산\('+formula[1]+r'\)',norm(r[0]['text']))]
     if len(cash)!=1:continue
     for lag in (0,1):
      cv=number(cash[0][lag+1]['text']);nv=number(nr[lag+1]['text']);dv=number(dr[lag+1]['text'])
      if cv is None or nv is None or cv<0 or nv+cv<0:continue
      solved=nv+cv
      if dv is not None and dv!=solved:continue
      if dv is None and (norm(dr[lag+1]['text']) not in ('','-') or solved!=0):continue
      out['verified_total_proofs'].append({**evidence,'method':'explicit_net_debt_formula_solved_for_gross_loan_and_bond_balance','fiscal_year':year-lag,'amount_KRW':solved*scale,'gross_debt_cell':dr[lag+1],'cash_cell':cash[0][lag+1],'net_debt_cell':nr[lag+1],'formula':'gross_debt = net_debt + cash','gross_debt_definition':dr[0]['text'],'source_value_kind':'identity_derived_total','raw_gross_debt_cell_preserved':True,'eligible_for_promotion':True})
  # Financial-liability categories: retain explicit debt-component observations.
  # They remain candidates until an independent scope/completeness review.
  if rr and len(rr[0])>=3 and ('금융부채' in norm(rr[0][-1]['text']) or '부채' in norm(rr[0][0]['text']) or ('금융부채' in previous[-450:] and norm(rr[0][-1]['text']) in ('합계','합계금액'))):
   totals=[r for r in rr if r and norm(r[0]['text']) in ('총금융부채','금융부채합계','합계')]
   if len(totals)==1:
    totalrow=totals[0];value_col=1 if header_end_ok else -1;body=[r for r in rr[1:] if r is not totalrow and len(r)==len(totalrow)]
    values=[number(r[value_col]['text']) for r in body];published=number(totalrow[value_col]['text'])
    debts=[r for r in body if re.search('차입|사채',norm(r[0]['text'])) and not re.search('파생|리스|자산|채권|투자|평가|손익|조정|이자|상환|할인',norm(r[0]['text']))]
    if debts and published is not None and all(v is not None and v>=0 for v in values) and sum(values)==published:
     out['category_total_candidates'].append({**evidence,'method':'financial_liability_category_debt_component_sum','amount_KRW':sum(number(r[value_col]['text']) for r in debts)*scale,'debt_rows':[{'label':r[0]['text'],'selected_cell':r[value_col]} for r in debts],'published_financial_liabilities':published,'component_sum':sum(values),'fiscal_year':year if header_end_ok else None,'period_binding':'explicit_current_prior_year_end_headers' if header_end_ok else 'must independently verify current/prior metadata','eligible_for_promotion':False})
  # A plain two-period amount table with explicit current/prior headers.
  headers=[r for r in rr if len(r)==3 and (norm(r[1]['text']),norm(r[2]['text']))==('당기말','전기말')]
  if not headers:continue
  for r in rr:
   if len(r)!=3:continue
   label=norm(r[0]['text']);base=re.sub(r'[()a-zA-Z0-9]','',label)
   if not re.fullmatch(r'총차입금|차입금총계|총차입부채',base):continue
   gross_rows=[z for z in rr if len(z)==3 and re.fullmatch(r'총차입금|차입금총계|총차입부채',re.sub(r'[()a-zA-Z0-9]','',norm(z[0]['text'])))]
   if len(gross_rows)!=1:continue
   total=number(r[1]['text'])
   if total is None or total<0:continue
   definition=previous[-750:]+' '+text
   scope_risk=bool(re.search('리스|파생상품|예수금|매입채무|기타채무|이자부부채',definition))
   record={**evidence,'fiscal_year':year,'amount_KRW':total*scale,'selected_cell':r[1],'original_total_label':r[0]['text'],'lease_or_other_scope_ambiguous':scope_risk,'lease_excluded_definition_explicit':bool(re.search(r'총차입금\s*\(\s*재무상태표의\s*유동[ㆍ·\s]*비유동차입금\s*포함',definition)),'promotion_status':'pending_scope_review'}
   out['direct_total_candidates'].append(record)
   if record['lease_excluded_definition_explicit'] and not re.search(r'총차입금\([^)]*(?:리스|파생|예수금|매입채무)',definition):
    out['verified_total_proofs'].append({**record,'method':'explicit_gross_total_with_lease_excluded_definition','eligible_for_promotion':True,'source_value_kind':'observed_primary_total'})
 return out

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--raw',required=True);p.add_argument('--out',required=True);a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True);status=[]
 for file in sorted((Path(a.raw)/'fs').glob('*_2024_OFS.json')):
  cc=file.stem[:8]
  try:r=scan_notes(a.raw,cc);(out/f'{cc}_note_evidence.json').write_text(json.dumps(r,ensure_ascii=False,indent=2));status.append({'corp_code':cc,'direct_totals':len(r['direct_total_candidates']),'detail_tables':len(r['debt_detail_tables']),'absence_narratives':len(r['absence_narratives'])})
  except Exception as e:status.append({'corp_code':cc,'error':type(e).__name__+':'+str(e)})
 (out/'status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2));print(json.dumps(status,ensure_ascii=False))
