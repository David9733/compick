"""Recover R6 inputs from the annual-report body when fnlttSinglAcntAll returns 013.

Values are read from the III-4 separate statements by row label (never typed by hand), then
checked: assets = liabilities + equity for both years. Each statement uses its own printed unit.
Interest paid inside OCF is not recovered here: a missing or sign-ambiguous line stays unconfirmed.
"""
import hashlib,re
from pathlib import Path
import doc_fs_v1 as d

# (financial field base, statement, label pattern)
TARGETS=[('assets','BS',r'^자\s*산\s*총\s*계$'),('liabilities','BS',r'^부\s*채\s*총\s*계$'),('equity','BS',r'^자\s*본\s*총\s*계$'),
         ('current_assets','BS',r'^[ⅠI]\.\s*유동자산$'),('current_liab','BS',r'^[ⅠI]\.\s*유동부채$'),
         ('revenue','IS',r'^[ⅠI]\.\s*(매출액|영업수익)$'),('op_income','IS',r'^[ⅠⅡⅢⅣⅤVI]+\.\s*영업(이익|손실|이익\(손실\))$'),
         ('net_income','IS',r'^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩVIX]+\.\s*당기순(이익|손실|이익\(손실\))$'),('ocf','CF',r'^[ⅠI]\.\s*영업활동(으로\s*인한\s*)?현금흐름$')]

def statements(xml):
    """Assign BS/IS/CF/SCE to the big tables by the title table printed just before them."""
    out={};pending=None
    for t in d.tables(xml):
        text=' '.join(r[0]+' '+' '.join(r[1]) for r in t['rows'])
        if len(t['rows'])<6:
            for key,hints in d.STATEMENT_HINTS:
                if any(h.replace(' ','') in text.replace(' ','') for h in hints):pending=key;break
            else:
                if '현금흐름' not in text and pending is None:pending=None
            continue
        key=t['statement'] or pending
        if key=='CF' or (pending is None and '영업활동' in text):key='CF'
        if key and key not in out:out[key]=t
        pending=None
    return out

def pair(table,label_re):
    header=table['rows'][0][1];drop=1 if header and header[0].replace(' ','')=='주석' else 0
    hits=[]
    for lab,raw,_ in table['rows']:
        if re.match(label_re,lab.replace('　',' ').strip()):
            nums=[d.number(c) for c in raw[drop:]];nums=[n for n in nums if n is not None]
            if any(n=='NaN' for n in nums):raise ValueError('unparsable_number:'+lab)
            if len(nums)<2:raise ValueError('need_current_and_prior:'+lab)
            cur,prior=nums[0],nums[1]
            if '손실' in lab and '이익' not in lab:cur,prior=-abs(cur),-abs(prior)
            hits.append((lab,cur,prior))
    if len(hits)!=1:raise ValueError(f'label_not_unique:{label_re}:{len(hits)}')
    return hits[0]

def recover(xml,year):
    st=statements(xml);need={'BS','IS','CF'}
    if not need<=set(st):raise ValueError('statements_missing:'+','.join(sorted(need-set(st))))
    units={k:st[k]['unit'] for k in need}
    if any(u not in d.SCALE for u in units.values()):raise ValueError('unit_missing:'+str(units))
    unit=units['BS'];vals={};labels={}
    for base,stmt,pat in TARGETS:
        lab,cur,prior=pair(st[stmt],pat);scale=d.SCALE[units[stmt]]
        vals[f'{base}_{year}']=cur*scale;vals[f'{base}_{year-1}']=prior*scale;labels[base]=lab
    for y in (year,year-1):
        if vals[f'assets_{y}']!=vals[f'liabilities_{y}']+vals[f'equity_{y}']:raise ValueError(f'balance_identity_failed_{y}')
    sha=hashlib.sha256(Path(xml).read_bytes()).hexdigest()
    return vals,{'xml':str(xml),'xml_sha256':sha,'unit':unit,'units':units,'labels':labels,'checks':['assets=liabilities+equity both years']}

def apply(records,raw,receipts,year):
    """receipts: {corp_code: rcept_no} or {corp_code: [raw_dir, rcept_no, report_year]} for an older report.
    Fills only cells that are not ready; returns a log."""
    log=[]
    for r in records:
        spec=receipts.get(r['corp_code'])
        if not spec:continue
        if isinstance(spec,str):spec=[raw,spec,year]
        src_raw,rc,ry=spec
        xml=Path(src_raw)/'document'/rc/f'{rc}.xml'
        vals,prov=recover(xml,ry)
        for field,v in vals.items():
            sec='cash' if field.startswith('ocf_') else 'financial'
            cell=r.setdefault(sec,{}).get(field,{})
            if cell.get('status')=='ready':
                if cell.get('value')!=v:log.append({'corp_code':r['corp_code'],'field':field,'conflict':[cell.get('value'),v]})
                continue
            r[sec][field]={'value':v,'status':'ready','reason':'document_recovered_v1','value_kind':'document_body_separate_fs',
                           'provenance':{'rcept_no':rc,**prov,'original':cell}}
            log.append({'corp_code':r['corp_code'],'field':field,'value':v,'rcept_no':rc})
    return log
