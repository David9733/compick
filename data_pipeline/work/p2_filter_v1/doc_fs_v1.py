"""Read the separate financial statements (III-4 재무제표) from a DART annual-report XML.

Returns every table row as (statement, account label, [column values]) with the printed unit.
Only parsing: no matching or promotion here. Values keep sign: '△'/'(…)'/'-' prefix are negative,
a lone '-' is blank (not zero).
"""
import html,re
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent/'core'))
from textdec import dec

SECTION_START=re.compile(r'<TITLE[^>]*>\s*(?:\d+\.\s*)?재무제표\s*</TITLE>')
SECTION_END=re.compile(r'<TITLE[^>]*>\s*(?:\d+\.\s*)?재무제표\s*주석\s*</TITLE>')
UNIT=re.compile(r'단위\s*[:：]\s*(천원|백만원|원)')
SCALE={'원':1,'천원':1_000,'백만원':1_000_000}
STATEMENT_HINTS=(('BS',('재무상태표','대차대조표')),('IS',('포괄손익계산서','손익계산서')),('CF',('현금흐름표',)),('SCE',('자본변동표',)))

def cell_text(c):
    return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>','',c))).strip()

def number(text):
    t=text.replace(',','').replace(' ','')
    if t in ('','-','–','—'):return None
    neg=t.startswith(('△','(','-'))
    t=t.strip('△()-')
    if not re.fullmatch(r'[0-9]+(\.[0-9]+)?',t):return 'NaN'
    v=float(t) if '.' in t else int(t)
    return -v if neg else v

def section(xml_path):
    s=dec(Path(xml_path).read_bytes())
    m=SECTION_START.search(s)
    if not m:raise ValueError('separate_fs_section_not_found')
    e=SECTION_END.search(s,m.end())
    return s[m.end():e.start() if e else len(s)]

def tables(xml_path):
    """Yield dicts: statement, unit, header, rows[(label, raw cells, numbers)]."""
    sec=section(xml_path);out=[];statement=None;unit=None
    for chunk in re.split(r'(<TABLE[^>]*>.*?</TABLE>)',sec,flags=re.S):
        if not chunk.startswith('<TABLE'):
            text=cell_text(chunk)
            for key,hints in STATEMENT_HINTS:
                if any(h in text for h in hints):statement=key
            u=UNIT.search(text)
            if u:unit=u.group(1)
            continue
        text=cell_text(chunk);u=UNIT.search(text)
        if u:unit=u.group(1)
        for key,hints in STATEMENT_HINTS:
            if any(h in text[:80] for h in hints):statement=key
        rows=[]
        for tr in re.findall(r'<TR[^>]*>(.*?)</TR>',chunk,flags=re.S):
            cells=[cell_text(c) for c in re.findall(r'<(?:TD|TE|TU|TH)[^>]*>(.*?)</(?:TD|TE|TU|TH)>',tr,flags=re.S)]
            if cells:rows.append((cells[0],cells[1:],[number(c) for c in cells[1:]]))
        if rows:out.append({'statement':statement,'unit':unit,'rows':rows})
    return out
