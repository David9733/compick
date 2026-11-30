"""Build db/compick_finance_fsb_3y.duckdb and its JSON (P1, 저축은행 79곳, FY2023~FY2025 결산, no scores).

Each period file goes through the same fsb_adapter_v2 rules (exemption allowlist, 면제추정, blank != 0).
Missing values are NULL + status. Figures are bank-entered and not verified by FSS/중앙회.
"""
import json,math,sys
from collections import Counter
from pathlib import Path
import duckdb
HERE=Path(__file__).resolve().parent;WORK=HERE.parent
sys.path.insert(0,str(HERE/'filter'))
import fsb_adapter_v2 as adapter  # noqa: E402

DB=WORK/'db'/'compick_finance_fsb_3y.duckdb';JS=WORK/'db'/'compick_fsb_3y_data_v1.json'
FISIS_DB=WORK/'db'/'compick_fsb_fisis_v1.duckdb'  # 저축은행 점수 계산 원자료(읽기만)
SOURCES=[(2025,'data/fsb/fsb_settlement_latest_all_banks.json'),(2024,'data/fsb/history/fsb_settlement_period1_all_banks.json'),
         (2023,'data/fsb/history/fsb_settlement_period2_all_banks.json')]
STATUS_MAP={'관측':'observed','명시적0':'explicit_zero','공시면제':'exempt','면제추정':'presumed_exempt','공란':'not_confirmed',
            '미공시':'not_confirmed','충돌':'not_confirmed','파싱실패':'not_confirmed','출처없음':'not_confirmed'}
VALUE={'observed','explicit_zero'}
META={'source':'저축은행중앙회 경영공시 결산공시 (2023.12, 2024.12, 2025.12)','note':'수치는 각 저축은행이 직접 입력한 값이며 금감원/중앙회가 검증하지 않음',
      'scores':'none','missing_policy':'결측은 NULL + status (0/평균 대입 없음)','persona':'p1','model':'finance','periods':'2023,2024,2025'}

def reason_of(c):
    """적재 규정 R7: a NULL status always carries what was seen in the source."""
    if c.get('reason'):return c['reason']
    raw=str(c.get('raw') if c.get('raw') is not None else '').strip()
    if c['status'] in ('공란','미공시','출처없음'):return '원문 칸이 비어 있음' if not raw else f"원문에 값 대신 표시만 있음: {raw}"
    if c['status']=='파싱실패':return f"원문을 숫자로 읽지 못함: {raw}"
    if c['status']=='충돌':return '원문 값끼리 맞지 않음'
    return ''

def normalize(c,src):
    """Two narrow fixes for ratio cells that fsb_adapter_v2 left as 파싱실패 (small-loan items only get the first one):
    1) unit '%' field printed with a trailing '%' -> strip it; 2) negative printed with an unclosed '(' -> accepted
    only when current - prior == printed change (A - B == ATOB) within 0.011."""
    if c['status']!='파싱실패':return c
    prov=c['provenance'];raw=str(c['raw']).strip()
    # trailing '%' on a '%' field is safe for every ratio, small-loan delinquency included (하나 2023 '24.54%', 승연 2026-10-28)
    if prov['unit']=='%' and raw.endswith('%') and raw.count('%')==1:
        st,v=adapter.mf.parse(raw[:-1])
        if st in ('관측','명시적0'):return {**c,'status':st,'value':v,'reason':'normalized_trailing_percent'}
    if c['key'].startswith('sb_small_loan'):return c
    if raw.startswith('(') and ')' not in raw:
        bank=next(b for b in json.loads((HERE/src).read_text())['banks'] if b['bank_code']==c['bank_code'])
        sec=bank['latest'][prov['section']];pre=prov['field'][:-2]
        def val(x):
            x=str(x or '').strip()
            if x.startswith('(') and ')' not in x:x=x+')'
            st,v=adapter.mf.parse(x);return v if st in ('관측','명시적0') else None
        a,b,d=val(sec.get(pre+'_A')),val(sec.get(pre+'_B')),val(sec.get(pre+'_ATOB'))
        if None not in (a,b,d) and abs((a-b)-d)<=0.011:return {**c,'status':'관측','value':a,'reason':'normalized_unclosed_parenthesis_verified_A-B=ATOB'}
    return c

def cells_for(year,src):
    adapter.SOURCE=src
    out=[]
    for c in adapter.classify(str(HERE)):
        c=normalize(c,src)
        if c['status'] not in STATUS_MAP:raise ValueError('unmapped status '+c['status'])
        out.append((year,c))
    return out

def determined(pairs,what):
    """{key: value} from (key, value) pairs; one key with two values is a normalization violation."""
    out={}
    for k,v in pairs:
        if k in out and out[k]!=v:raise ValueError(f'{what}: {k} has two values ({out[k]!r}, {v!r})')
        out[k]=v
    return out

def write_db(companies,metrics):
    """3NF tables: every non-key fact stored once under the key that determines it.
    companies corp_code->name...; filings (corp_code, fiscal_year)->period_title; sources fiscal_year->file, sha256;
    status_map status_ko->status; metric_defs metric_key->label, unit; metrics keep value, status_ko, status_reason."""
    filings=determined((((m['corp_code'],m['fiscal_year']),m['period_title']) for m in metrics),'period_title')
    sources=determined(((m['fiscal_year'],(m['source_file'],m['source_sha256'])) for m in metrics),'source file')
    status=determined(((m['status_ko'],m['status']) for m in metrics),'status map')
    defs=determined(((m['metric_key'],(m['label'],m['unit'])) for m in metrics),'metric label/unit')
    if DB.exists():DB.unlink()
    con=duckdb.connect(str(DB))
    sys.path.insert(0,str(WORK/'p2_filter_v1'))
    import app_views_v1  # noqa: E402  status_labels is a FK parent, so the code tables come first
    app_views_v1.install_codes_finance(con)
    con.execute('CREATE TABLE meta(key VARCHAR PRIMARY KEY, value VARCHAR)');con.executemany('INSERT INTO meta VALUES (?,?)',list(META.items()))
    con.execute('CREATE TABLE companies(corp_code VARCHAR PRIMARY KEY, name VARCHAR, persona VARCHAR, model VARCHAR, sector VARCHAR)')
    con.executemany('INSERT INTO companies VALUES (?,?,?,?,?)',[(c['corp_code'],c['name'],c['persona'],c['model'],c['sector']) for c in companies.values()])
    con.execute('CREATE TABLE sources(fiscal_year INTEGER PRIMARY KEY, source_file VARCHAR, source_sha256 VARCHAR)')
    con.executemany('INSERT INTO sources VALUES (?,?,?)',[(y,f,h) for y,(f,h) in sorted(sources.items())])
    con.execute('CREATE TABLE filings(corp_code VARCHAR, fiscal_year INTEGER, period_title VARCHAR, PRIMARY KEY(corp_code, fiscal_year), '
                'FOREIGN KEY(corp_code) REFERENCES companies(corp_code), FOREIGN KEY(fiscal_year) REFERENCES sources(fiscal_year))')
    con.executemany('INSERT INTO filings VALUES (?,?,?)',[(c,y,t) for (c,y),t in sorted(filings.items())])
    con.execute('CREATE TABLE status_map(status_ko VARCHAR PRIMARY KEY, status VARCHAR, FOREIGN KEY(status) REFERENCES status_labels(status))')
    con.executemany('INSERT INTO status_map VALUES (?,?)',sorted(status.items()))
    con.execute('CREATE TABLE metric_defs(metric_key VARCHAR PRIMARY KEY, label VARCHAR, unit VARCHAR)')
    con.executemany('INSERT INTO metric_defs VALUES (?,?,?)',[(k,l,u) for k,(l,u) in sorted(defs.items())])
    con.execute('CREATE TABLE metrics(corp_code VARCHAR, fiscal_year INTEGER, metric_key VARCHAR, value DOUBLE, status_ko VARCHAR, status_reason VARCHAR, '
                'PRIMARY KEY(corp_code, fiscal_year, metric_key), FOREIGN KEY(corp_code, fiscal_year) REFERENCES filings(corp_code, fiscal_year), '
                'FOREIGN KEY(metric_key) REFERENCES metric_defs(metric_key), FOREIGN KEY(status_ko) REFERENCES status_map(status_ko))')
    con.executemany('INSERT INTO metrics VALUES (?,?,?,?,?,?)',[(m['corp_code'],m['fiscal_year'],m['metric_key'],m['value'],m['status_ko'],m['status_reason']) for m in metrics])
    con.close()

def build():
    allc=[x for y,s in SOURCES for x in cells_for(y,s)]
    companies={};metrics=[]
    for year,c in allc:
        p=c['provenance'];st=STATUS_MAP[c['status']]
        v=float(c['value']) if st in VALUE and c['value'] is not None else None
        if year==2025:companies[c['bank_code']]={'corp_code':c['bank_code'],'name':c['bank_name'],'persona':'p1','model':'finance','sector':'저축은행','latest_period_title':p['period_title']}
        metrics.append({'corp_code':c['bank_code'],'fiscal_year':year,'metric_key':c['key'],'label':p['label'],'value':v,'unit':p['unit'],'status':st,
                        'status_ko':c['status'],'status_reason':reason_of(c),'source_file':p['source'],'source_sha256':p['source_sha256'],'period_title':p['period_title']})
    # checks
    assert len(companies)==79 and len(metrics)==79*len(adapter.FIELDS)*3
    assert not any(m['value'] is not None and (math.isnan(m['value']) or math.isinf(m['value'])) for m in metrics)
    assert all((m['value'] is None)==(m['status'] not in VALUE) for m in metrics)
    assert len({(m['corp_code'],m['fiscal_year'],m['metric_key']) for m in metrics})==len(metrics)
    write_db(companies,metrics)
    # 저축은행 점수 v0.2 (최종안 2026-10-29): FISIS로 계산하고 중앙회 corp_code로 적재. 매핑이 1:1이 아니면 거부
    import bank_scores_db_v1  # noqa: E402
    score_data=bank_scores_db_v1.rows(FISIS_DB,DB,set(companies))
    con=duckdb.connect(str(DB))
    con.execute('CREATE TABLE flags(corp_code VARCHAR, flag VARCHAR, PRIMARY KEY(corp_code, flag), FOREIGN KEY(corp_code) REFERENCES companies(corp_code))')  # empty: banks have no flags yet
    sys.path.insert(0,str(WORK/'p2_filter_v1'))
    import app_views_v1  # noqa: E402  screen views (app_bank_card, app_bank_metrics)
    bank_scores_db_v1.load(con,score_data)
    app_views_v1.install_finance(con)
    con.close()
    JS.write_text(json.dumps({'meta':{**META,'contract_version':'data-contract-v1','is_fake_sample':False},'companies':list(companies.values()),'metrics':metrics,'flags':[]},
                             ensure_ascii=False,separators=(',',':')))
    return Counter((m['fiscal_year'],m['status_ko']) for m in metrics)

if __name__=='__main__':
    for k,v in sorted(build().items()):print(k,v)
    print('db',DB,'json',JS)
