"""Identify actual company-level scope declarations, not menu/table numbering.
This module records evidence only; it never promotes a value or opens a DB.
"""
import hashlib,html,re,unicodedata

def norm(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
def visible(s):return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]+>',' ',s))).strip()
def evidence(source):
    # Preserve positions while excluding examples/templates and correction text.
    masked=source
    for tag in ['script','style','correction']:
        masked=re.sub(r'<'+tag+r'\b[^>]*>[\s\S]*?</'+tag+'>',lambda m:' '*len(m[0]),masked,flags=re.I)
    witnesses=[]
    for m in re.finditer(r'<p\b[^>]*>[\s\S]*?</p>',masked,re.I):
        raw=source[m.start():m.end()]
        # Classify masked current text; preserve only coordinates/hash from raw.
        text=visible(masked[m.start():m.end()]);n=norm(text)
        kind=None
        if re.search(r'비교표시된재무제표는.{0,100}연결재무제표입니다',n):kind='comparative_CFS'
        elif re.search(r'회사의재무제표는.{0,110}제1027호.{0,100}별도재무제표입니다',n):kind='explicit_OFS'
        if kind:witnesses.append({'kind':kind,'raw_char_start':m.start(),'raw_char_end':m.end(),'raw_paragraph_sha256':hashlib.sha256(raw.encode()).hexdigest(),'text':text})
    return witnesses

def review(source,report_year,target_year,expected='OFS'):
    w=evidence(source);kinds={x['kind'] for x in w}
    result={'expected_scope':expected,'report_year':report_year,'target_year':target_year,'witnesses':w,'value_promotion_allowed':False}
    if expected!='OFS':return {**result,'status':'HOLD','reason':'guard_only_reviews_requested_OFS'}
    if target_year<report_year and 'comparative_CFS' in kinds:return {**result,'status':'REJECT','reason':'actual_note_declares_comparative_CFS_not_requested_OFS'}
    if kinds=={'explicit_OFS'}:return {**result,'status':'OFS_SCOPE_WITNESS','reason':'actual_company_statement_declares_IAS27_separate_financial_statements'}
    return {**result,'status':'HOLD','reason':'explicit_period_scope_witness_not_established'}
