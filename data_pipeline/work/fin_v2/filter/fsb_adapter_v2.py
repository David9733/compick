"""저축은행중앙회 결산공시 adapter (v2): map raw JSON fields to filter keys and classify.

Source: data/fsb/fsb_settlement_latest_all_banks.json (+ .meta.json sha256). Units per the
page header: 영업현황 억원·개·명, 기타 억원·%·%p. Field-to-label mapping was checked against the
public page script busmagesett_0100.js by the independent reviewer (fin_v1 review,
mapping_verification.json); the value column is *_A (당기).
The page states the figures are bank-entered and not verified by FSS/중앙회.

v2 changes (independent review v1):
- 공시면제 only when the bank printed the omission rule: the non-blank A+B+ATOB cells (split or
  repeated sentence) must fully match one allowlisted omission sentence and no cell may be numeric.
  Amounts such as '1,210억', '초과' and negated sentences never match.
- The delinquency row is never exempt when the amount row is numeric.
- '〃' is accepted only on the delinquency row when the amount row above was exempt by printed text.
- '-'/blank small-loan cells without printed reason become 면제추정 (a gap), not 공시면제.
- Printed '공시대상아님' without the 10억 condition becomes 면제추정 with the raw text kept.
- A loaded bank record that lacks a section is 미공시, not 출처없음.
- 총자산 (ASSET_A) added.
"""
import hashlib,json,re
from pathlib import Path
import fin_missing_filter_v2 as mf
SOURCE='data/fsb/fsb_settlement_latest_all_banks.json'
BANK_COUNT=79
SMALL_LOAN_RULE='중앙회 공시 주석: 소액신용대출잔액 10억원 이하면 소액신용대출 취급현황 공시 생략 가능'
MAPPING='verified_against_page_js(fin_v1 independent review)'
# key: (section, field, unit, label)
FIELDS={
 'sb_total_assets':('busi','ASSET_A','억원','총자산'),
 'sb_staff_total':('busi','STAFF_A','명','임직원수'),
 'sb_branches':('busi','STORE_A','개','점포수'),
 'sb_deposits_total':('busi','RECEIVE_A','억원','총수신'),
 'sb_loans_total':('busi','LOAN_A','억원','총여신'),
 'sb_equity':('busi','EQUITY_A','억원','자기자본'),
 'sb_paid_in_capital':('busi','PAID_A','억원','납입자본'),
 'sb_customers':('busi','TRADER_A','명','거래자수'),
 'sb_bis_ratio':('etc','CAPITAL_RATIO_A','%','위험가중자산에 대한 자기자본비율(BIS기준)'),
 'sb_substandard_ratio':('etc','CREDIT_RATIO_A','%','고정이하여신비율'),
 'sb_loan_deposit_ratio':('etc','LOAN_DEPOSIT_RATIO_A','%','예대율'),
 'sb_liquidity_ratio':('etc','LIQUIDITY_RATIO_A','%','유동성비율'),
 'sb_roa':('etc','TOT_ASSETS_GAIN_A','%','총자산이익율'),
 'sb_roe':('etc','OWN_ASSETS_GAIN_A','%','자기자본이익율'),
 'sb_small_loan_amount':('etc','SMALL_LOAN_A','억원','소액신용대출 금액'),
 'sb_small_loan_delinquency':('etc','SMALL_LOAN_OVER_A','%','소액신용대출연체비율'),
}
SPEC={k:{'key':k,'업권':'저축은행'} for k in FIELDS}
SMALL_LOAN_ROWS={'sb_small_loan_amount':'SMALL_LOAN','sb_small_loan_delinquency':'SMALL_LOAN_OVER'}
# Allowlist (fin_v2 review r2): the whole printed row must be one known omission sentence.
# Deny-lists of negation words kept missing forms ('해당하지 아니', '않아', '아닌'), so anything else stays
# 파싱실패/면제추정. Forms seen in the 79-bank data: 상상인, 대원, 라인, 센트럴.
OMISSION_SENTENCE=re.compile(r'(소액신용대출)?(잔액이?)?10억원?이하(로|이므로)?(공시생략|미공시|공시하지(않음|아니함)|생략)\.?'
                             # 2026-10-28 (승연 승인): forms seen in 센트럴 2023-24, 엠에스 2024
                             r'|(잔액)?10억원?이하해당사항없음|해당사항없음\(10억원?이하\)')
# A 당기 cell that by itself names the condition; only this form may stand next to a prior-year number in _B
CURRENT_ONLY=re.compile(r'해당사항없음\(10억원?이하\)')
NOT_SUBJECT=re.compile(r'공시대상아님')
DITTO='〃'

def load(root):
 p=Path(root)/SOURCE;blob=p.read_bytes();meta=json.loads(p.with_name(p.name+'.meta.json').read_text())
 mf.require(meta.get('sha256')==hashlib.sha256(blob).hexdigest(),'fsb_source_hash_mismatch')
 d=json.loads(blob);mf.require(isinstance(d.get('banks'),list) and len(d['banks'])==BANK_COUNT,'fsb_bank_count_changed');return d,meta

def row_texts(section,prefix):
 return [section.get(prefix+s) for s in ('_A','_B','_ATOB')]

def printed_exemption(texts):
 """True only when the row's non-blank cells form one allowlisted omission sentence and no number.

 Banks either split one sentence over A/B/ATOB or repeat the same sentence in every cell.
 """
 if any(isinstance(t,str) and mf.parse(t)[0] in ('관측','명시적0') for t in texts):return False
 parts=[t.replace(' ','').replace('　','') for t in texts if isinstance(t,str) and mf.parse(t)[0]!='공란']
 if not parts:return False
 candidates={''.join(parts)}|({parts[0]} if len(set(parts))==1 else set())
 return any(OMISSION_SENTENCE.fullmatch(c) for c in candidates)

def has_number(texts):
 return any(isinstance(t,str) and mf.parse(t)[0] in ('관측','명시적0') for t in texts)

def blank_or_ditto(texts):
 return all(isinstance(t,str) and (t.strip()==DITTO or mf.parse(t)[0]=='공란') for t in texts)

def current_cell_exemption(section,prefix):
 """The 당기(_A) cell alone is one allowlisted omission sentence. _B is the prior year, so a number there
 (엠에스 2024: _A '해당사항없음(10억이하)', _B '14') does not cancel the current year's printed omission."""
 a=section.get(prefix+'_A')
 return isinstance(a,str) and bool(CURRENT_ONLY.fullmatch(a.replace(' ','').replace('　','')))

def small_loan_decision(section,key):
 """Return (status, reason) override for a small-loan cell, or None to use the generic path."""
 texts=row_texts(section,SMALL_LOAN_ROWS[key])
 if current_cell_exemption(section,SMALL_LOAN_ROWS[key]) and not has_number([section.get('SMALL_LOAN_A')]):
  return '공시면제',SMALL_LOAN_RULE+' (당기 칸에 면제 문구 기재: '+section.get(SMALL_LOAN_ROWS[key]+'_A').strip()+')'
 # A numeric balance means the omission rule does not apply to this bank: no exemption on the
 # delinquency row either; its text then falls through to 파싱실패.
 if key=='sb_small_loan_delinquency' and has_number(row_texts(section,'SMALL_LOAN')):return None
 if printed_exemption(texts):return '공시면제',SMALL_LOAN_RULE+' (원문에 면제 문구 기재: '+' | '.join(t.strip() for t in texts if isinstance(t,str))+')'
 if key=='sb_small_loan_delinquency' and printed_exemption(row_texts(section,'SMALL_LOAN')) and blank_or_ditto(texts):
  return '공시면제',SMALL_LOAN_RULE+' (윗행 소액신용대출 금액에 면제 문구 기재, 이 행은 공란/〃)'
 joined=''.join(t for t in texts if isinstance(t,str)).replace(' ','')
 if NOT_SUBJECT.search(joined) and not any(isinstance(t,str) and mf.parse(t)[0] in ('관측','명시적0') for t in texts):
  return '면제추정','원문 \''+' | '.join(t.strip() for t in texts if isinstance(t,str))+'\' 기재, 10억원 기준 미기재로 조건 확인 불가'
 return None

def classify(root):
 d,meta=load(root);rows=[]
 for bank in d['banks']:
  latest=bank.get('latest');loaded=isinstance(latest,dict)
  latest=latest or {}
  for key,(sec,field,unit,label) in FIELDS.items():
   section=latest.get(sec) if isinstance(latest.get(sec),dict) else {}
   raw=section.get(field)
   prov={'source':SOURCE,'source_sha256':meta['sha256'],'bank_code':bank['bank_code'],'section':sec,'field':field,'unit':unit,'label':label,'mapping':MAPPING,'period_title':latest.get('title')}
   base={'bank_code':bank['bank_code'],'bank_name':bank['bank_name']}
   if key in SMALL_LOAN_ROWS and loaded and raw is not None:
    over=small_loan_decision(section,key)
    if over:
     rows.append({**base,'key':key,'sector':'저축은행','raw':raw,'value':None,'status':over[0],'reason':over[1],'provenance':prov});continue
   c=mf.cell(key,SPEC,'저축은행',raw,source_loaded=loaded,exemptible_rule=SMALL_LOAN_RULE if key in SMALL_LOAN_ROWS else None,provenance=prov)
   rows.append({**base,**c})
 return rows
