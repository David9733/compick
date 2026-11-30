"""Financial-sector missing-value filter (v2): classify every cell, never fill gaps.

Statuses (each cell gets exactly one):
  관측          numeric value present in the source
  명시적0       the source prints an explicit 0
  공란          '-' or empty in the source; NOT zero
  공시면제      the source prints its own omission rule for this cell (e.g. '소액신용대출잔액 10억원 이하로 공시생략')
  면제추정      '-' or empty on an exemptible item with no printed reason; omission may be allowed
                but the condition cannot be verified -> stays a gap
  해당없음      the item does not exist for this 업권 or statement form
  미공시        applicable item, source loaded, but the company disclosed nothing
  충돌          two bound sources disagree for the same company/period/definition
  파싱실패      text present but not a recognizable number
  출처없음      raw source not collected yet (e.g. DART API needing a key)
Values keep the source unit and sign; '△' and parentheses mean negative. '▲' has no recorded
convention in these sources and stays 파싱실패.
No formulas, scores or database operations here.

v2 changes (independent review v1): 면제추정 split from 공시면제 and counted as a gap; '▲' no
longer read as positive.
"""
import csv,hashlib,re
VERSION='fin-missing-filter-v2'
STATUSES=('관측','명시적0','공란','공시면제','면제추정','해당없음','미공시','충돌','파싱실패','출처없음')
SECTORS=('캐피탈','카드','저축은행')
NOT_GAPS=('관측','명시적0','해당없음','공시면제')
sha=lambda b:hashlib.sha256(b).hexdigest()

def require(ok,reason):
 if not ok:raise ValueError('fin_missing_v2_'+reason)

def parse(raw):
 """Return (status, number) for one printed cell. Never turns a blank into 0."""
 if raw is None:return '출처없음',None
 s=str(raw).replace('　',' ').strip()
 if s=='':return '공란',None
 if re.fullmatch(r'[-–—]',s):return '공란',None
 if s.startswith('▲'):return '파싱실패',None
 neg=False
 if s.startswith('△'):neg=True;s=s[1:].strip()
 if re.fullmatch(r'\(.*\)',s):neg=True;s=s[1:-1].strip()
 if s.startswith('-'):neg=True;s=s[1:].strip()
 s=s.replace(',','')
 if not re.fullmatch(r'[0-9]+(\.[0-9]+)?',s):return '파싱실패',None
 v=float(s) if '.' in s else int(s);v=-v if neg else v
 return ('명시적0' if v==0 else '관측'),v

def load_spec(path):
 rows=list(csv.DictReader(open(path,encoding='utf-8-sig')))
 require(rows and {'key','업권'}<=set(rows[0]),'spec_columns')
 return {r['key']:r for r in rows}

def applies(spec_row,sector):
 require(sector in SECTORS,'unknown_sector:'+str(sector))
 scope=spec_row.get('업권','')
 return scope=='공통' or sector in scope.split(';')

def cell(key,spec,sector,raw,*,source_loaded,exempt_reason=None,exemptible_rule=None,provenance=None):
 """Classify one cell. raw=None with source_loaded=True means the item is absent.

 exempt_reason: the source itself printed the omission rule for this cell -> blank is 공시면제.
 exemptible_rule: the item may be omitted under a rule, but nothing was printed -> blank is 면제추정.
 """
 row=spec.get(key);require(row is not None,'unknown_key:'+key)
 out={'key':key,'sector':sector,'raw':raw,'value':None,'provenance':provenance or {}}
 if not applies(row,sector):return {**out,'status':'해당없음','reason':'item_not_in_sector_scope'}
 if not source_loaded:return {**out,'status':'출처없음','reason':'raw_source_not_collected'}
 if raw is None:return {**out,'status':'미공시','reason':'item_absent_in_loaded_source'}
 status,v=parse(raw)
 if status=='공란' and exempt_reason:return {**out,'status':'공시면제','reason':exempt_reason}
 if status=='공란' and exemptible_rule:return {**out,'status':'면제추정','reason':exemptible_rule+' (원문에 면제 사유 미기재, 조건 확인 불가)'}
 return {**out,'status':status,'value':v,'reason':''}

def reconcile(a,b,*,tolerance=0):
 """Two cells for the same company/period/definition. Disagreement is 충돌, never averaged."""
 if a['status']!='관측' and a['status']!='명시적0':return b if b['status'] in ('관측','명시적0') else a
 if b['status'] not in ('관측','명시적0'):return a
 if abs(a['value']-b['value'])<=tolerance:return {**a,'provenance':{'primary':a['provenance'],'agreeing':b['provenance']}}
 return {**a,'status':'충돌','value':None,'reason':'sources_disagree','candidates':[{'value':a['value'],'provenance':a['provenance']},{'value':b['value'],'provenance':b['provenance']}]}

def summary(cells):
 c={s:0 for s in STATUSES}
 for x in cells:require(x['status'] in STATUSES,'bad_status');c[x['status']]+=1
 gaps=[x for x in cells if x['status'] not in NOT_GAPS]
 return {'version':VERSION,'cells':len(cells),'by_status':c,'gap_cells':len(gaps),'not_gaps':list(NOT_GAPS),
  'presumed_exempt_is_gap':True,'blank_is_not_zero':True,'no_imputation':True}
