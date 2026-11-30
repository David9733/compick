"""Bounded v27 admission: borrowing totals completed or decomposed by same-period OFS notes.

Two reviewed kinds only:
- partial_components: the frozen filter already observed some BS borrowing lines (exact KRW)
  but one or more pinned borrowing lines are blank. Each blank line must be shown nil in a
  same-period note row ('-' or 0) or excluded by a complete same-period total/enumeration.
  The admitted value is the observed exact-KRW sum; blanks stay blank in the raw/API.
- composite_note: borrowings are presented inside a composite BS line (기타금융부채). The
  same-period note decomposes that line; the value is the reported thousand-KRW borrowing
  items, precision 1,000 KRW, and the decomposition must reconcile to the API composite.
Every witness is a byte-pinned table/paragraph inside the authenticated annual OFS notes
scope (document ZIP + request sidecar). Lease, derivatives and guarantees stay excluded.
No database operations.
"""
import copy,hashlib,importlib.util,json,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
VERSION='targeted-source-recovery-v27'
DEPENDENCIES=['primary_debt_notes_v18.py','primary_debt_zero_v18.py','employee_partition_v24.py','employee_header_grid_v19.py','employee_admission_v19.py','targeted_recovery_v26.py','targeted_recovery_v25.py']
CODE_FILES=['filter/targeted_recovery_v27.py','test_targeted_recovery_v27.py']+['filter/'+n for n in DEPENDENCIES]
PARTIAL_KIND='partial_components_completed_by_same_period_note_nil_or_complete_total'
COMPOSITE_KIND='composite_line_decomposed_by_same_period_note_thousand_KRW'
COL={2024:'thstrm_amount',2023:'frmtrm_amount',2022:'bfefrmtrm_amount'}
sha=lambda b:hashlib.sha256(b).hexdigest()
def digest(v):return sha(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
def require(ok,reason):
 if not ok:raise ValueError('targeted_v27_'+reason)
def read(p):
 x=json.loads(Path(p).read_text());require(isinstance(x,dict),'JSON_object_required');return x
def safe(root,n):
 p=Path(n);require(not p.is_absolute() and '..' not in p.parts,'unsafe_path');q=(root/p).resolve();require(q.is_relative_to(root.resolve()),'path_escape');return q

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

def W(year,offset,digest_,must,must_not=(),tag='TABLE',role=''):
 return {'doc_year':year,'offset':offset,'sha256':digest_,'tag':tag,'must':list(must),'must_not':list(must_not),'role':role}
def R(aid,name,value=None):return {'account_id':aid,'account_name':name,'value':value}
STB='ifrs-full_ShorttermBorrowings';LTB='dart_LongTermBorrowingsGross';CCB='dart_CurrentPortionOfConvertibleBonds';NOSTD='-표준계정코드 미사용-'
PARTIAL='부분확보(차입금 미확인)';BLANK='금액 공란(0 가능성)';NOLINE='차입금 줄 없음'
# Pinned reviewed scope. Offsets are relative to the authenticated OFS notes scope of that annual.
SPECS=[
 {'target':['00153861','financial','total_borrowings_2023'],'kind':'partial','value':1391255533083,'reason':PARTIAL,'unresolved_lines':1,
  'observed':[R('ifrs-full_CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings','유동차입금및사채',1391255533083)],'blank':[R('ifrs-full_LongtermBorrowings','비유동차입금및사채')],
  'note_total_thousand':1391255533,
  'witnesses':[W(2023,579097,'23adeea140ba8f09674aa59b8f43561b1ddc9759910878d7c803f6c61ca03167',['1,391,255,533','총비유동차입금의비유동성부분000000000'],role='borrowings_and_bonds_detail_current_all_noncurrent_zero')]},
 {'target':['00264671','financial','total_borrowings_2024'],'kind':'partial','value':0,'reason':BLANK,'unresolved_lines':1,
  'observed':[],'blank':[R(STB,'유동 차입금(사채 포함)')],'note_total_thousand':0,
  'witnesses':[W(2024,149365,'6e448ca667ae0090e44fa949f2f9d4fc67709eb15e2366b81b061b1ca3f7c764',['단기차입금국민은행기업일반시설자금---5,000,000소계-5,000,000'],role='short_term_borrowing_year_end_nil'),
               W(2024,151120,'f0f887638125e37c4f04d1edc9d784873e8796ede520b95e7c6b1cbf541c483e',['보고기간종료일현재장기차입금은없습니다'],tag='P',role='long_term_borrowing_none'),
               W(2024,278773,'75b7a4b4827c6200b74dc6e5d83ec5f72cc3e63be71b90794992c41f801fc0c8',['단기차입금5,000,000(5,000,000)--'],['사채','장기차입금'],role='complete_financing_liability_reconciliation')]},
 {'target':['00410915','financial','total_borrowings_2022'],'kind':'partial','value':56561637755,'reason':PARTIAL,'unresolved_lines':1,
  'observed':[R(NOSTD,'단기차입금',33940000000),R(NOSTD,'유동성장기차입금',1031240000),R(NOSTD,'장기차입금',21590397755)],'blank':[R(NOSTD,'교환사채')],
  'note_total_thousand':33940000+1031240+21590398,
  'witnesses':[W(2023,288613,'f0963f8de0a317b794681b7098d6e62cc14fb71ed9bc88c9df8714bdee1b5226',['단기차입금33,940,000(15,000,000)','유동성장기부채1,031,240(1,031,240)','장기차입금21,590,39817,412,259','교환사채-6,477,945'],role='next_year_reconciliation_opening_equals_target_year_end_bond_nil'),
               W(2023,158472,'b54b222256d642cd7713966e4108ad7565986c9e33694b60fc7c057ca2f6b83e',['교환사채2023-07-052028-07-05','합계7,040,709-'],role='exchangeable_bond_issued_2023_prior_year_end_nil')]},
 {'target':['00456218','financial','total_borrowings_2022'],'kind':'partial','value':6900000000,'reason':PARTIAL,'unresolved_lines':1,
  'observed':[R(STB,'단기차입금',6900000000)],'blank':[R(LTB,'장기차입금')],'note_total_thousand':6900000,
  'witnesses':[W(2023,74401,'23dd0d3a643d9a122cc7eafdc445053570cb21ca51a60dda9e1990dce3a7432f',['기타채무23,158,702','단기차입금6,900,000--6,900,000'],['장기차입','사채'],role='prior_year_complete_financial_liability_category_table'),
               W(2023,71049,'321cfda89826bf82fb8b18d3205278931af3608be2cfc4e8396cf2d6d64d2c85',['현금및현금성자산24,027,274'],role='prior_year_period_binding_by_cash')]},
 {'target':['00456218','financial','total_borrowings_2023'],'kind':'partial','value':0,'reason':BLANK,'unresolved_lines':2,
  'observed':[],'blank':[R(STB,'단기차입금'),R(LTB,'장기차입금')],'note_total_thousand':0,
  'witnesses':[W(2023,244099,'1043815650dee543c2b05d7a178ec0bf59fda4155e47eb02ec4adeb34419a005',['일반자금대출신한은행--6,900,000'],role='short_term_borrowing_year_end_nil'),
               W(2024,256368,'b2c91cc8dc26ebd7846fddc1a6045f27254041bfa328164084ecfbac0a4fbe3c',['일반자금대출신한은행3.06%3,000,000-'],role='long_term_borrowing_prior_year_end_nil'),
               W(2023,68280,'084ca3831408da54569fb9b7a903330e6c6d0dd2c88af78846e352f54b92a4a4',['기타채무58,146,206','합계60,163,82127,127,02387,290,844'],['차입','사채'],role='current_year_complete_financial_liability_category_table')]},
 {'target':['00456218','financial','total_borrowings_2024'],'kind':'partial','value':3000000000,'reason':PARTIAL,'unresolved_lines':1,
  'observed':[R(LTB,'장기차입금',3000000000)],'blank':[R(STB,'단기차입금')],'note_total_thousand':3000000,
  'witnesses':[W(2024,42757,'8283ae3cc65f2264e1b226d606abed77a5f61312c9aa73ec4fc307beb16bb9e5',['장기차입부채--3,091,800-3,091,800','금융부채계'],['단기차입','사채'],role='complete_financial_liability_maturity_table'),
               W(2024,436950,'24cf5dbb85d147e2ea0bf901c699f61912a678f625f8d060b779aa276e3dcf92',['장기차입금-3,000,000---3,000,000'],['단기차입','사채'],role='complete_financing_liability_reconciliation_no_short_term_flow'),
               W(2023,244099,'1043815650dee543c2b05d7a178ec0bf59fda4155e47eb02ec4adeb34419a005',['일반자금대출신한은행--6,900,000'],role='short_term_opening_nil')]},
 {'target':['00492894','financial','total_borrowings_2022'],'kind':'partial','value':6106198434,'reason':PARTIAL,'unresolved_lines':3,
  'observed':[R(CCB,'유동성전환사채',1605198434),R(STB,'유동 차입금(사채 포함)',4501000000)],'blank':[R(NOSTD,'유동 신주인수권부사채'),R(LTB,'장기차입금(사채 포함), 총액'),R(NOSTD,'비유동 신주인수권부사채')],
  'note_total_thousand':4501000+1605198,
  'witnesses':[W(2023,167391,'aa7c702704a4bdebd9ab263fbb11bb6bc4c192e627a9f17efa7903172e630571',['장기차입금(*2)오정신협운전자금2025-03-285.791%1,000-','합계13,491,0004,501,000'],role='borrowing_detail_prior_year_total_long_term_nil'),
               W(2023,33277,'26349700a9162c77139a7382fc154e104133d408e0e637068850587611473df4',['장단기차입금4,501,000','전환사채1,605,198'],['신주인수권'],role='prior_year_complete_financial_liability_category_table'),
               W(2023,173478,'822344838a67a4a8d37b958f9c929edbf13b674554878106faba8ceda0830e33',['전환사채합계-1,605,198'],role='convertible_bond_prior_year_carrying_amount')]},
 {'target':['00492894','financial','total_borrowings_2023'],'kind':'partial','value':13491000000,'reason':PARTIAL,'unresolved_lines':2,
  'observed':[R(STB,'유동 차입금(사채 포함)',13490000000),R(LTB,'장기차입금(사채 포함), 총액',1000000)],'blank':[R(CCB,'유동성전환사채'),R(NOSTD,'유동 신주인수권부사채'),R(NOSTD,'비유동 신주인수권부사채')],
  'note_total_thousand':13491000,
  'witnesses':[W(2023,167391,'aa7c702704a4bdebd9ab263fbb11bb6bc4c192e627a9f17efa7903172e630571',['합계13,491,0004,501,000'],role='borrowing_detail_current_year_total'),
               W(2023,171881,'b72f75e0309fa168b1a218296085bdf83fa503d6480f15179acfb84d6a7d092d',['전환사채--1,605,198-'],role='convertible_bond_year_end_nil'),
               W(2024,191681,'31bf0cc2cde058e03e271cc313dbf2c8f83cf4a2321fd7faa00c5acd8d83904a',['신주인수권부사채13,856,09512,540,813--'],role='bond_with_warrant_prior_year_end_nil')]},
 {'target':['00492894','financial','total_borrowings_2024'],'kind':'partial','value':70627907529,'reason':PARTIAL,'unresolved_lines':1,
  'observed':[R(NOSTD,'유동 신주인수권부사채',13856094874),R(STB,'유동 차입금(사채 포함)',34231000000),R(LTB,'장기차입금(사채 포함), 총액',10000000000),R(NOSTD,'비유동 신주인수권부사채',12540812655)],'blank':[R(CCB,'유동성전환사채')],
  'note_total_thousand':44231000+26396908,
  'witnesses':[W(2024,27541,'b41c929c6d6b6fce15cc647e0b27c8188c428de5e5b1eafa1bb284cfa4c46db3',['장단기차입금44,231,000','신주인수권부사채26,396,908','합계85,241,575'],['전환사채'],role='complete_financial_liability_category_table'),
               W(2024,318241,'b1513f5df9948776d701e437c3ae37ce968e3a544a944c29d9a72bbc70cb735f',['단기차입금13,490,000','신주인수권부사채-35,000,000'],['전환사채'],role='complete_financing_liability_reconciliation'),
               W(2023,171881,'b72f75e0309fa168b1a218296085bdf83fa503d6480f15179acfb84d6a7d092d',['전환사채--1,605,198-'],role='convertible_bond_opening_nil')]},
 {'target':['00763701','financial','total_borrowings_2022'],'kind':'partial','value':0,'reason':BLANK,'unresolved_lines':1,
  'observed':[],'blank':[R('ifrs-full_Borrowings','단기차입금')],'note_total_thousand':0,
  'witnesses':[W(2023,37266,'a0fda3d4bbda5bc5eae631830f9079640c3136ce6ae3000492c44baa353fa422',['구분당기말전기말총차입금--','순부채(133,125,932)(123,810,175)'],role='company_total_borrowings_nil_both_years')]},
 {'target':['01090471','financial','total_borrowings_2023'],'kind':'partial','value':22024592425,'reason':PARTIAL,'unresolved_lines':2,
  'observed':[R('dart_ConvertibleBondsNet','전환사채',17024592425),R('ifrs-full_Borrowings','단기차입금',5000000000)],'blank':[R(LTB,'장기차입금')],
  'note_total_KRW':22024592425,
  'witnesses':[W(2024,773541,'8a20f43ecdbcc0880edef39fff529a3d43761cb3f6ea78cacab3f4b5caf8d4bb',['차입금(사채포함)22,024,592,425'],role='company_total_borrowings_incl_bonds_exact_KRW'),
               W(2023,121341,'3bd5809fcb457783bb1fe04defdd763c0cae7e6da0b45100064bce7d5ecb7f2d',['원화장기차입금산업은행--24,786,000,000','장기차입금-22,032,000,000'],role='long_term_borrowing_year_end_nil')]},
 {'target':['01090471','financial','total_borrowings_2024'],'kind':'partial','value':3120206947,'reason':PARTIAL,'unresolved_lines':3,
  'observed':[R('dart_ConvertibleBondsNet','전환사채',3120206947)],'blank':[R('ifrs-full_Borrowings','단기차입금'),R(LTB,'장기차입금')],
  'note_total_KRW':3120206947,
  'witnesses':[W(2024,769868,'fcbe7ccf30e0e23e5034cc8fbe216cf8de2c42ec81e0e9ec104c15013a9a44fc',['차입금(사채포함)3,120,206,947'],role='company_total_borrowings_incl_bonds_exact_KRW')]},
 {'target':['01326792','financial','total_borrowings_2023'],'kind':'partial','value':6800000000,'reason':PARTIAL,'unresolved_lines':3,
  'observed':[R(STB,'유동 차입금(사채 포함)',6800000000)],'blank':[R(CCB,'유동성전환사채'),R('dart_ConvertibleBonds','전환사채'),R(LTB,'장기차입금(사채 포함)')],
  'note_total_thousand':6800000,
  'witnesses':[W(2023,159920,'e6d80d69c2543f4b1447d996eba1fa12bbd844b4427a57bd7c1355c4176ae3ed',['합계6,800,000-6,925,000-'],role='long_term_borrowing_all_current_noncurrent_nil'),
               W(2024,156354,'105ae14f03807a8f3e2f8a30999a149424635049d30e902b1bbc1672354bc38e',['차입금-6,000,0006,800,000-'],role='borrowing_total_prior_year'),
               W(2024,162701,'37c82e204b92d87b38fff1e15c34cae7caab23da00d55ce58a6aa3face36589f',['장부금액2,051,515-','장부금액1,367,676-'],role='convertible_bonds_prior_year_end_nil')]},
 {'target':['01326792','financial','total_borrowings_2024'],'kind':'partial','value':10843399509,'reason':PARTIAL,'unresolved_lines':2,
  'observed':[R(CCB,'유동성전환사채',4843399509),R(LTB,'장기차입금(사채 포함)',6000000000)],'blank':[R(STB,'유동 차입금(사채 포함)'),R('dart_ConvertibleBonds','전환사채')],
  'note_total_thousand':6000000+4843400,
  'witnesses':[W(2024,156354,'105ae14f03807a8f3e2f8a30999a149424635049d30e902b1bbc1672354bc38e',['차입금-6,000,0006,800,000-','합계-6,000,000'],role='borrowing_current_nil_noncurrent_6000000'),
               W(2024,162701,'37c82e204b92d87b38fff1e15c34cae7caab23da00d55ce58a6aa3face36589f',['장부금액4,843,400-'],role='convertible_bonds_total_equals_current_line')]},
 {'target':['01505186','financial','total_borrowings_2022'],'kind':'partial','value':12900480443,'reason':PARTIAL,'unresolved_lines':1,
  'observed':[R('dart_ConvertibleBonds','전환사채',12900480443)],'blank':[R(CCB,'유동성전환사채')],'note_total_thousand':12900480,
  'witnesses':[W(2023,125483,'fe75acd87d9f8aa5822c806daed1934925000888e8f5673018df9fb90b697397',['합계8,861,40812,900,480'],role='convertible_bond_total_prior_year'),
               W(2023,274031,'fb9f52e7ef6a572fe8bb9e423b14dc60340602278d1ae90fcafc4047c4857613',['단기차입금1,000,000(1,000,000)-----','전환사채-14,000,000-563,6951,032,994(2,696,209)12,900,480'],role='prior_year_reconciliation_short_term_closing_nil')]},
 {'target':['01505186','financial','total_borrowings_2023'],'kind':'partial','value':8861408104,'reason':PARTIAL,'unresolved_lines':1,
  'observed':[R(CCB,'유동성전환사채',8861408104)],'blank':[R('dart_ConvertibleBonds','전환사채')],'note_total_thousand':8861408,
  'witnesses':[W(2023,125483,'fe75acd87d9f8aa5822c806daed1934925000888e8f5673018df9fb90b697397',['합계8,861,40812,900,480','비유동권면금액-1,900,000'],role='convertible_bond_total_current_year'),
               W(2024,40431,'10213bb814b929b4985b5529f7b5d2d9ba18055a2e84e55f824d9186e3908566',['전환사채8,861,4089,500,000','합계10,016,836'],['차입'],role='prior_year_complete_financial_liability_list')]},
]
COMPOSITE=[
 {'target':['01168383','financial','total_borrowings_2022'],'reason':NOLINE,
  'composites':[R('ifrs-full_OtherCurrentFinancialLiabilities','기타유동금융부채',190139769993),R('ifrs-full_OtherNoncurrentFinancialLiabilities','기타비유동금융부채',16000000000)],
  'borrowing_items_thousand':{'단기차입부채':113400000,'유동성장기차입부채':1000000,'전환사채':27343221,'장기차입부채':16000000},
  'composite_items_thousand':[[113400000,1000000,47821314,27343221,575234],[16000000]],'composite_note_totals_thousand':[190139769,16000000],
  'witnesses':[W(2023,149093,'20237892fb1fbd89e6c7921e6c59912b4e63befa3db0e13014493a54006856f0',['단기차입부채138,700,000113,400,000','유동성장기차입부채13,000,0001,000,000','파생금융부채14,259,07547,821,314','전환사채(*1)15,471,86227,343,221','금융보증부채(*2)62,390575,234','소계181,493,327190,139,769','장기차입부채3,000,00016,000,000','비유동전환사채11,825,178-'],role='financial_liability_decomposition_prior_year_column')]},
 {'target':['01168383','financial','total_borrowings_2024'],'reason':NOLINE,
  'composites':[R('ifrs-full_OtherCurrentFinancialLiabilities','기타유동금융부채',148197275543),R('ifrs-full_OtherNoncurrentFinancialLiabilities','기타비유동금융부채',50000000000)],
  'borrowing_items_thousand':{'유동금융기관차입금(사채제외)':89100000,'비유동금융기관차입금의유동성대체부분':3000000,'유동성전환사채':32313888,'비유동성금융기관차입금(사채제외)':50000000},
  'composite_items_thousand':[[89100000,3000000,23742558,32313888,40829],[50000000]],'composite_note_totals_thousand':[148197275,50000000],
  'witnesses':[W(2024,386597,'1e463019a344f5510691f104535d3f705647a072335540cf8d3ecbe5b425c82f',['기타유동금융부채148,197,275','유동금융기관차입금(사채제외)89,100,000','유동성대체부분3,000,000','유동파생상품부채23,742,558','유동성전환사채(*1)32,313,888','유동금융보증부채(*2)40,829','비유동성금융기관차입금(사채제외)50,000,000'],role='composite_decomposition_current_year')]},
]
# Held after independent review: 01168383 FY2023 (same report prints CB 27,297,040 and 27,297,039
# thousand KRW; the 1,000 KRW precision does not determine one value). 01275665 not reconciled.
TARGETS=[s['target'] for s in SPECS]+[s['target'] for s in COMPOSITE]

def missing(record,field,reason):
 c=record['financial'][field];require(isinstance(c,dict) and c.get('value') is None and c.get('status') in {'unmapped','conflict'} and c.get('reason')==reason,'target_not_reviewed_missing_state:'+field);return copy.deepcopy(c)

def api_rows(raw,co,root):
 v26=_v26(root);z=sys.modules['primary_debt_zero_v18']
 bs,meta=v26.api_bs(raw,co,2024,z);return bs,meta

def _v26(root):
 name='filter.targeted_recovery_v26';mod=sys.modules.get(name) or importlib.import_module(name)
 require(Path(mod.__file__).resolve()==(ROOT/'filter/targeted_recovery_v26.py').resolve(),'v26_dependency_origin_changed');return mod

def bind_rows(bs,rows,col,label,expect_blank):
 out=[]
 for r in rows:
  hits=[a for a in bs if a.get('account_id')==r['account_id'] and a.get('account_nm')==r['account_name']];require(len(hits)==1,label+'_API_row_missing_or_ambiguous:'+r['account_name'])
  raw=hits[0].get(col,'')
  if expect_blank:require(raw=='','_'.join([label,'API_blank_line_now_has_amount',r['account_name']]))
  else:require(raw==str(r['value']),label+'_API_observed_amount_changed:'+r['account_name'])
  out.append({'account_id':r['account_id'],'account_name':r['account_name'],'raw_value':raw,'ord':hits[0].get('ord')})
 return out

def _element(notes,w):
 n=notes[w['doc_year']];s=n['source'][n['start']:n['end']]
 m=re.match(r'<'+w['tag']+r'(?=\s|>)[^>]*>[\s\S]*?</'+w['tag']+r'>',s[w['offset']:]);require(m is not None and sha(m[0].encode())==w['sha256'],'element_rebind_failed');return m[0]

def witness(raw,co,w,notes,label):
 n=notes[w['doc_year']];s=n['source'][n['start']:n['end']];tag=w['tag']
 m=re.match(r'<'+tag+r'(?=\s|>)[^>]*>[\s\S]*?</'+tag+r'>',s[w['offset']:]);require(m is not None,label+'_witness_element_missing:'+w['role'])
 require(sha(m[0].encode())==w['sha256'],label+'_witness_scope_changed_requires_review:'+w['role'])
 flat=re.sub(r'\s+','',sys.modules['primary_debt_notes_v18'].clean(m[0]))
 for x in w['must']:require(x in flat,label+'_witness_required_text_missing:'+w['role'])
 for x in w['must_not']:require(x not in flat,label+'_witness_forbidden_component_present:'+w['role'])
 return {'doc_year':w['doc_year'],'receipt':n['source_receipt'],'source_sha256':n['source_sha256'],'offset_in_OFS_notes':w['offset'],'element':tag,'sha256':w['sha256'],'role':w['role'],'required_text':w['must'],'forbidden_text':w['must_not'],'text':flat[:1200]}

def notes_for(raw,co,years,mods):
 n=mods['primary_debt_notes_v18'];out={}
 for y in sorted(set(years)):
  b=n.load_source(raw,co,y);require(b['archive_verified'] is True and b['fs_div']=='OFS','authenticated_OFS_annual_required');out[y]=b
 return out

def partial_proof(raw,root,spec,record,mods):
 co,_,field=spec['target'];year=int(field[-4:]);col=COL[year];label=f'{co}_{year}'
 old=missing(record,field,spec['reason']);prov=old.get('provenance',{})
 require(prov.get('source_file')==f'fs/{co}_2024_OFS.json' and int(prov.get('미확인행수',-1))==spec['unresolved_lines'],label+'_canonical_scope_changed')
 observed_sum=sum(r['value'] for r in spec['observed']);require(observed_sum==spec['value'],label+'_pinned_value_not_observed_sum')
 # Canonical provenance serializes amounts as strings; compare the exact string form.
 if spec['observed']:require(prov.get('추출부분합')==str(observed_sum),label+'_canonical_partial_sum_changed')
 else:require(prov.get('추출부분합') in (None,''),label+'_canonical_partial_sum_changed')
 bs,meta=api_rows(raw,co,root)
 obs=bind_rows(bs,spec['observed'],col,label,False);blank=bind_rows(bs,spec['blank'],col,label,True)
 if 'note_total_KRW' in spec:require(spec['note_total_KRW']==observed_sum,label+'_note_total_conflict')
 else:require(abs(spec['note_total_thousand']*1000-observed_sum)<=500*max(1,len(spec['observed'])),label+'_note_total_conflict')
 notes=notes_for(raw,co,[w['doc_year'] for w in spec['witnesses']],mods)
 wits=[witness(raw,co,w,notes,label) for w in spec['witnesses']]
 proof={'version':VERSION,'corp_code':co,'fiscal_year':year,'fs_div':'OFS','currency':'KRW','canonical_source':meta,'API_column':col,'observed_exact_KRW_lines':obs,'blank_lines_preserved_as_blank':blank,
  'note_total':spec.get('note_total_KRW',spec.get('note_total_thousand')),'note_total_unit':'KRW' if 'note_total_KRW' in spec else 'thousand_KRW','witnesses':wits,'value_kind':PARTIAL_KIND,'precision_KRW':1,
  'lease_derivative_guarantee_excluded':True,'blank_is_not_zero_raw_cells_unchanged':True,'no_rounding_residual_zero_inference':True,'original_missing_cell':old}
 return change(co,field,spec['value'],PARTIAL_KIND,proof)

def composite_proof(raw,root,spec,record,mods):
 co,_,field=spec['target'];year=int(field[-4:]);col=COL[year];label=f'{co}_{year}_composite'
 old=missing(record,field,spec['reason']);bs,meta=api_rows(raw,co,root);comps=bind_rows(bs,spec['composites'],col,label,False)
 for r in bs:
  if r.get('sj_div')=='BS' and re.search('차입|사채',r.get('account_nm','')):require(r.get(col,'')=='','_'.join([label,'separate_borrowing_line_present',r['account_nm']]))
 # Items must sum exactly to the note's printed subtotal; only that one printed subtotal may
 # differ from the exact-KRW API composite, and by less than its own 1,000 KRW rounding unit.
 require(len(spec['composite_items_thousand'])==len(spec['composites'])==len(spec['composite_note_totals_thousand']),label+'_composite_spec_shape')
 for items,total,c in zip(spec['composite_items_thousand'],spec['composite_note_totals_thousand'],spec['composites']):
  require(sum(items)==total and abs(total*1000-c['value'])<1000,label+'_composite_decomposition_conflict:'+c['account_name'])
 notes=notes_for(raw,co,[w['doc_year'] for w in spec['witnesses']],mods);wits=[witness(raw,co,w,notes,label) for w in spec['witnesses']]
 # Every pinned thousand-KRW number must be printed in the pinned primary witness itself.
 printed=re.sub(r'\s+','',sys.modules['primary_debt_notes_v18'].clean(_element(notes,spec['witnesses'][0])))
 for n_ in list(spec['borrowing_items_thousand'].values())+[x for items in spec['composite_items_thousand'] for x in items]+spec['composite_note_totals_thousand']:
  require(f'{n_:,}' in printed,label+'_composite_item_not_printed_in_witness:'+f'{n_:,}')
 require(set(spec['borrowing_items_thousand'].values())<=set(x for items in spec['composite_items_thousand'] for x in items),label+'_borrowing_item_not_in_composite')
 value=sum(spec['borrowing_items_thousand'].values())*1000
 proof={'version':VERSION,'corp_code':co,'fiscal_year':year,'fs_div':'OFS','currency':'KRW','canonical_source':meta,'API_column':col,'composite_lines':comps,'borrowing_items_thousand_KRW':spec['borrowing_items_thousand'],
  'composite_items_thousand_KRW':spec['composite_items_thousand'],'composite_note_totals_thousand_KRW':spec['composite_note_totals_thousand'],'witnesses':wits,'value_kind':COMPOSITE_KIND,'reported_unit':'천원','precision_KRW':1000,'unrounded_exact_KRW_claim':False,
  'lease_derivative_guarantee_excluded':True,'original_missing_cell':old}
 return change(co,field,value,COMPOSITE_KIND,proof)

def change(co,field,value,kind,proof):return {'corp_code':co,'section':'financial','field':field,'value':value,'value_kind':kind,'reason':'independently_reviewed_bounded_source_recovery_v27','provenance':proof}
def panel(root,records,mods):return mods['employee_partition_v24'].panel(root,records)
def propose(raw,records,root=ROOT,targets=None):
 raw=Path(raw).resolve();root=Path(root).resolve();mods=modules(root);panel(root,records,mods);targets=copy.deepcopy(TARGETS if targets is None else targets)
 require(isinstance(targets,list) and targets and all(t in TARGETS for t in targets) and len({tuple(t) for t in targets})==len(targets),'unsupported_or_duplicate_admission_targets')
 by={r['corp_code']:r for r in records};changes=[]
 for t in targets:
  spec=next((s for s in SPECS if s['target']==t),None)
  if spec is not None:changes.append(partial_proof(raw,root,spec,by[t[0]],mods))
  else:changes.append(composite_proof(raw,root,next(s for s in COMPOSITE if s['target']==t),by[t[0]],mods))
 return json.loads(json.dumps({'version':VERSION,'promotions':changes,'source_candidate_count':len(changes),'database_created':False},ensure_ascii=False,allow_nan=False))
def slim(changes):return [{k:c[k] for k in ['corp_code','section','field','value','value_kind']} for c in changes]

def contract(raw,records,root=ROOT,targets=None):
 v25=sys.modules.get('filter.targeted_recovery_v25') or importlib.import_module('filter.targeted_recovery_v25')
 root=Path(root).resolve();raw=Path(raw).resolve();mods=modules(root);codes=panel(root,records,mods);fresh=propose(raw,records,root,targets)
 return {'version':27,'scope':{'fiscal_year':2024,'fs_div':'OFS','company_codes':codes,'admission_targets':[[c['corp_code'],c['section'],c['field']] for c in fresh['promotions']]},
  'original_raw_files_sha256':{str(p.relative_to(raw)):sha(p.read_bytes()) for p in sorted(raw.rglob('*')) if p.is_file()},
  'original_record_states_sha256':mods['employee_partition_v24'].states_digest(records),'full_input_records_sha256':digest(v25.normalized_input_records(raw,records)),
  'expected_universe_sha256':sha((root/'expected_universe_v18.json').read_bytes()),'reviewed_code_sha256':{n:sha(safe(root,n).read_bytes()) for n in CODE_FILES},
  'upstream_admissions_sha256':{n:sha((root/n).read_bytes()) for n in ['kbank_revenue_manifest_v23.json','employee_partition_manifest_v24.json','targeted_recovery_manifest_v25.json','targeted_recovery_manifest_v26.json']},
  'approved_promotions':slim(fresh['promotions']),'actual_source_proofs_sha256':digest(fresh)}

def apply(raw,records,root=ROOT):
 root=Path(root).resolve();out=copy.deepcopy(records);report={'version':27,'admission_gate':'BLOCK','promotions':[],'integrity_issues':[],'database_created':False}
 try:
  m=read(root/'targeted_recovery_manifest_v27.json');targets=m['scope']['admission_targets'];expected=contract(raw,records,root,targets);scope={k:v for k,v in m.items() if k!='independent_review_artifact'}
  require(scope==expected,'admission_contract_changed:'+','.join(k for k in sorted(set(scope)|set(expected)) if scope.get(k)!=expected.get(k)))
  ref=m['independent_review_artifact'];p=safe(root,ref['path']);require(str(p.relative_to(root)).startswith('verification/independent_reviews/v27/'),'production_review_path_required');blob=p.read_bytes();review=read(p)
  require(sha(blob)==ref['sha256'],'independent_review_artifact_changed')
  require(review.get('review_type')=='targeted_recovery_production_source_admission_independent_execution' and isinstance(review.get('reviewer'),str) and bool(review['reviewer']) and review.get('passed') is True and review.get('actual_source_reextraction_passed') is True and review.get('counterexamples_passed',0)>=10,'production_independent_execution_not_proven')
  require(review.get('reviewed_code_sha256')==expected['reviewed_code_sha256'] and review.get('contract_scope_sha256')==digest(expected),'independent_review_scope_or_code_changed')
  fresh=propose(raw,records,root,targets);require(slim(fresh['promotions'])==expected['approved_promotions'],'fresh_candidates_changed');by={r['corp_code']:r for r in out}
  for c in fresh['promotions']:
   r=by[c['corp_code']];old=copy.deepcopy(r['financial'][c['field']]);require(old.get('value') is None,'target_not_missing_at_apply')
   r['financial'][c['field']]={'value':c['value'],'status':'ready','reason':c['reason'],'value_kind':c['value_kind'],'provenance':{'original_before_targeted_recovery_v27':old,'source_recovery':c['provenance'],'independent_review_sha256':ref['sha256'],'review_scope_sha256':digest(expected)}}
  report.update(admission_gate='PASS',promotions=slim(fresh['promotions']),source_proofs=fresh,contract_scope_sha256=digest(expected),source_evidence_gate='PASS')
 except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError,StopIteration,IndexError) as e:out=copy.deepcopy(records);report['integrity_issues']=[str(e) if isinstance(e,ValueError) else 'targeted_v27_admission_failure:'+type(e).__name__]
 return {'records':out,'report':report}
