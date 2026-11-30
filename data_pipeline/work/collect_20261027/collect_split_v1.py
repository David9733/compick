"""Collect DART raw for two separated cohorts with one hidden key prompt.

p2_process  P2 핀테크·금융IT 34곳: processed right after collection by the general (R6) filter.
p1_archive  P1 캐피탈·카드·저축은행 38곳: raw only, hash-preserved; no filter, formula or DB until P1.

The target set is fixed before collection in targets_v1.json (sha pinned). On collection day the
official corpCode.xml (keyed) binds every P2 stock code to exactly one corp_code; codes found earlier by
public search must agree. The key is read only with a hidden prompt, used in memory, and never written
to arguments, files or messages (collection_v15.Client redacts transport errors).
Dry run is the default; --execute performs network requests.
"""
import argparse
import datetime
import getpass
import hashlib
import io
import json
import re
import sys
import warnings
import zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'r6_v30'/'DART_필터_R6_v30'))
sys.path.insert(0,str(HERE))
import collection_v16 as collection_v15  # noqa: E402  (v16: status 014 documents recorded, not fatal)
from collection_v16 import Client, CollectionError, collect, make_plan  # noqa: E402
import contextlib  # noqa: E402

TARGETS=HERE/'targets_v1.json'
COHORTS={'p2_process':'process_now','p1_archive':'archive_only'}
COUNTS={'p2_process':34,'p1_archive':38}
FISCAL_YEAR=2024
CORPCODE_REQUEST={'endpoint':'corpCode.xml','params':{}}

def sha(b):return hashlib.sha256(b).hexdigest()

def norm_name(s):return re.sub(r'\s|\(주\)|주식회사|㈜','',s or '').upper()

_STRICT_VALIDATE=collection_v15.validate_payload
_ARCHIVE_ACC_MT={}  # corp_code -> fiscal month from that company's company.json (first request per company)

def fiscal_month_ends(year,month):
    """Allowed employee settlement dates for bsns_year=year: the exact month end of the company's fiscal month.
    December -> {year}-12-31. Other months -> that month end in year or year+1, because the DART bsns_year
    convention for non-December filers is not yet confirmed on real data."""
    def end(y,m):return (datetime.date(y+(m==12),m%12+1,1)-datetime.timedelta(days=1)).isoformat()
    return {end(year,12)} if month==12 else {end(year,month),end(year+1,month)}

def archive_validate(payload,request):
    """p1_archive identity check: corp_code and status still bind, but unlisted (corp_cls E) and
    non-December (acc_mt) companies are recorded, not rejected. Every other endpoint keeps the strict check,
    except the employee date, which follows the company's own fiscal month."""
    endpoint=request['endpoint']
    if isinstance(payload,dict) and str(payload.get('status',''))=='000' and endpoint=='company.json':
        if payload.get('corp_code')!=request['params']['corp_code']:raise CollectionError('Company identity mismatch')
        mt=str(payload.get('acc_mt',''))
        if not re.fullmatch(r'0[1-9]|1[0-2]',mt):raise CollectionError('Company fiscal month invalid')
        _ARCHIVE_ACC_MT[request['params']['corp_code']]=int(mt)
        return 'validated_company_identity_archive(corp_cls=%s,acc_mt=%s)'%(re.sub(r'[^A-Z]','',str(payload.get('corp_cls')))[:1],re.sub(r'[^0-9]','',str(payload.get('acc_mt')))[:2])
    if isinstance(payload,dict) and str(payload.get('status',''))=='000' and endpoint=='empSttus.json':
        rows=payload.get('list')
        if not isinstance(rows,list) or not rows or any(not isinstance(r,dict) for r in rows):raise CollectionError('Successful response has no usable object rows')
        if any(r.get('corp_code')!=request['params']['corp_code'] for r in rows):raise CollectionError('Cross-company response')
        if len({str(r.get('rcept_no','')) for r in rows})!=1:raise CollectionError('Mixed receipts in employee response')
        month=_ARCHIVE_ACC_MT.get(request['params']['corp_code'])
        if month is None:raise CollectionError('Employee response before company fiscal month is known')
        year=int(request['params']['bsns_year']);allowed=fiscal_month_ends(year,month)
        dates={str(r.get('stlm_dt','')) for r in rows}
        if len(dates)!=1:raise CollectionError('Mixed employee settlement dates')
        d=next(iter(dates))
        if d not in allowed:
            # Archive only: a real month-end within y-1..y+1 is kept and flagged (e.g. a company that changed
            # its fiscal month, 메이슨캐피탈 2024-03-31 with acc_mt 12). Impossible or non-month-end dates still stop.
            try:dt=datetime.date.fromisoformat(d)
            except ValueError:raise CollectionError('Employee settlement date is not the fiscal year end') from None
            month_end=(dt+datetime.timedelta(days=1)).day==1
            if not month_end or not year-1<=dt.year<=year+1:raise CollectionError('Employee settlement date is not the fiscal year end')
            keys=[(r.get('fo_bbm'),r.get('sexdstn')) for r in rows]
            if len(keys)!=len(set(keys)):raise CollectionError('Duplicate employee segment rows')
            return f'validated_employee_metadata_archive(stlm_dt {d} != fiscal month {month:02d}; flagged)'
        keys=[(r.get('fo_bbm'),r.get('sexdstn')) for r in rows]
        if len(keys)!=len(set(keys)):raise CollectionError('Duplicate employee segment rows')
        return 'validated_employee_metadata_archive(stlm_dt recorded)'
    return _STRICT_VALIDATE(payload,request)

@contextlib.contextmanager
def validation_for(cohort):
    """collect() resolves validate_payload from its module; swap it only while p1_archive runs."""
    if cohort!='p1_archive':
        yield;return
    _ARCHIVE_ACC_MT.clear();collection_v15.validate_payload=archive_validate
    try:yield
    finally:collection_v15.validate_payload=_STRICT_VALIDATE;_ARCHIVE_ACC_MT.clear()

def load_targets(path=TARGETS):
    blob=path.read_bytes();pin=path.with_name(path.name+'.sha256').read_text().split()[0]
    if sha(blob)!=pin:raise CollectionError('targets_hash_mismatch')
    t=json.loads(blob);cohorts=t.get('cohorts',{})
    if set(cohorts)!=set(COHORTS):raise CollectionError('targets_cohorts_changed')
    for name,purpose in COHORTS.items():
        c=cohorts[name]
        if c.get('purpose')!=purpose or len(c.get('companies',[]))!=COUNTS[name]:raise CollectionError('targets_cohort_contract_changed:'+name)
    p2={x['stock_code'] for x in cohorts['p2_process']['companies']}
    if len(p2)!=34 or any(not re.fullmatch(r'[0-9]{6}',s) for s in p2):raise CollectionError('targets_p2_stock_codes_invalid')
    p1=[x['corp_code'] for x in cohorts['p1_archive']['companies']]
    if len(set(p1))!=38 or any(not re.fullmatch(r'[0-9]{8}',c) for c in p1):raise CollectionError('targets_p1_corp_codes_invalid')
    return t

def parse_corp_codes(zip_bytes):
    """corpCode.xml ZIP -> ({stock_code: [(corp_code, name)]}, {all corp_codes})."""
    try:
        z=zipfile.ZipFile(io.BytesIO(zip_bytes));names=z.namelist()
        if len(names)!=1:raise CollectionError('corpcode_zip_layout_changed')
        xml=z.read(names[0]).decode('utf-8')
    except zipfile.BadZipFile:raise CollectionError('corpcode_not_zip (status/error response)') from None
    by_stock={};all_codes=set()
    for item in re.findall(r'<list>(.*?)</list>',xml,re.S):
        field=lambda tag:(re.search(rf'<{tag}>(.*?)</{tag}>',item,re.S) or [None,''])[1].strip()
        code=field('corp_code');stock=field('stock_code');name=field('corp_name')
        if not re.fullmatch(r'[0-9]{8}',code):continue
        all_codes.add(code)
        if stock:by_stock.setdefault(stock,[]).append((code,name))
    if not all_codes:raise CollectionError('corpcode_empty')
    return by_stock,all_codes

def resolve(targets,by_stock,all_codes):
    """Return a new targets dict with every P2 corp_code bound by stock code. Never mutates the input."""
    p2=[]
    for c in targets['cohorts']['p2_process']['companies']:
        hits=by_stock.get(c['stock_code'],[])
        if len(hits)!=1:raise CollectionError(f"p2_stock_code_not_unique:{c['stock_code']}:{len(hits)}")
        code=hits[0][0]
        if c['corp_code'] and c['corp_code']!=code:raise CollectionError(f"p2_corp_code_disagrees:{c['stock_code']}")
        if not c['corp_code'] and norm_name(hits[0][1])!=norm_name(c['name']):
            raise CollectionError(f"p2_corpcode_name_differs:{c['stock_code']}:{c['name']}!={hits[0][1]} (confirm, then pin in targets)")
        p2.append({**c,'corp_code':code,'corp_code_source':'corpCode.xml' if not c['corp_code'] else 'public_dart_search+corpCode.xml','corpcode_name':hits[0][1]})
    missing=[c['corp_code'] for c in targets['cohorts']['p1_archive']['companies'] if c['corp_code'] not in all_codes]
    if missing:raise CollectionError('p1_corp_code_not_in_corpcode:'+','.join(missing))
    if {c['corp_code'] for c in p2}&{c['corp_code'] for c in targets['cohorts']['p1_archive']['companies']}:raise CollectionError('cohort_overlap')
    cohorts={**targets['cohorts'],'p2_process':{**targets['cohorts']['p2_process'],'companies':p2}}
    return {**targets,'cohorts':cohorts,'resolved':True}

def fetch_corpcode(out,client,resume):
    d=out/'corpcode';z=d/'corpCode.zip';meta=d/'corpCode.zip.request.json'
    if z.exists():
        if not resume:raise CollectionError('corpcode exists; use --resume')
        blob=z.read_bytes()
        if json.loads(meta.read_text())['sha256']!=sha(blob):raise CollectionError('corpcode_hash_mismatch')
        return blob
    blob=client.fetch(CORPCODE_REQUEST);d.mkdir(parents=True,exist_ok=True)
    try:parse_corp_codes(blob);valid=True
    except CollectionError:valid=False
    if not valid:
        stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f')
        (d/f'corpCode.failed_{stamp}.bin').write_bytes(blob)
        raise CollectionError('corpcode_not_zip_or_invalid (response kept as failed file; fix and rerun with --resume)')
    z.write_bytes(blob)
    meta.write_text(json.dumps({**CORPCODE_REQUEST,'sha256':sha(blob),'collected_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'credential':'redacted'},ensure_ascii=False))
    return blob

def keychain_secret(service,runner=None):
    """Read a secret from the macOS keychain. The value is never printed; failures are redacted."""
    import subprocess
    run=runner or subprocess.run
    try:r=run(['security','find-generic-password','-s',service,'-w'],capture_output=True,text=True,timeout=20)
    except Exception:raise CollectionError('keychain read failed (details redacted)') from None
    key=(r.stdout or '').strip()
    if r.returncode!=0 or not key:raise CollectionError(f'keychain item {service} missing or empty')
    return key

def plans(targets,as_of,fiscal_year=FISCAL_YEAR):
    out={}
    for name in COHORTS:
        c=targets['cohorts'][name]
        plan=make_plan([x['corp_code'] for x in c['companies']],fiscal_year,['OFS'],as_of,full_history=True)
        out[name]={**plan,'cohort':name,'purpose':c['purpose'],'cohort_rule':c['rule'],'targets_version':targets['version']}
    return out

def run(out,client,resume,as_of,only=None,fiscal_year=FISCAL_YEAR):
    targets=load_targets();out.mkdir(parents=True,exist_ok=True)
    meta=out/'run_meta.json'
    if meta.exists():
        saved=json.loads(meta.read_text())
        if not resume:raise CollectionError('output exists; use --resume')
        if saved.get('targets_sha256')!=sha(TARGETS.read_bytes()):raise CollectionError('targets_changed_since_first_run')
        as_of=saved['as_of']
    else:meta.write_text(json.dumps({'as_of':as_of,'targets_sha256':sha(TARGETS.read_bytes()),'fiscal_year':fiscal_year}))
    by_stock,all_codes=parse_corp_codes(fetch_corpcode(out,client,resume))
    resolved=resolve(targets,by_stock,all_codes)
    (out/'targets_resolved_v1.json').write_text(json.dumps(resolved,ensure_ascii=False,indent=1))
    results={}
    for name,plan in plans(resolved,as_of,fiscal_year).items():
        if only and name!=only:continue
        with validation_for(name):
            results[name]=collect(plan,out/name,client,resume)
    (out/'collection_summary.json').write_text(json.dumps({'as_of':as_of,'requests_used':client.calls,'cohorts':{k:{'purpose':COHORTS[k],'result':v} for k,v in results.items()}},ensure_ascii=False,indent=1,default=str))
    return results

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--out',type=Path,default=HERE/'raw');p.add_argument('--max-requests',type=int,default=4000)
    p.add_argument('--as-of',default=datetime.date.today().strftime('%Y%m%d'));p.add_argument('--only',choices=list(COHORTS))
    p.add_argument('--execute',action='store_true');p.add_argument('--resume',action='store_true')
    p.add_argument('--year',type=int,default=FISCAL_YEAR,help='target fiscal year (reports FY-3..FY)')
    p.add_argument('--keychain',metavar='SERVICE',help='read the key from the macOS keychain item SERVICE (user-approved secret store) instead of the hidden prompt')
    a=p.parse_args(argv)
    try:
        t=load_targets()
        if not a.execute:
            pending=[c['name'] for c in t['cohorts']['p2_process']['companies'] if not c['corp_code']]
            print(json.dumps({name:{'purpose':purpose,'companies':COUNTS[name],'initial_requests_per_company':8} for name,purpose in COHORTS.items()}|{'p2_corp_code_pending':pending,'note':'dry run; add --execute to collect'},ensure_ascii=False,indent=1))
            return 0
        if a.keychain:
            key=keychain_secret(a.keychain)
        else:
            with warnings.catch_warnings():
                warnings.simplefilter('error',getpass.GetPassWarning)
                try:key=getpass.getpass('DART API key (hidden, not saved): ')
                except getpass.GetPassWarning:p.exit(2,'A terminal with hidden password input is required.\n')
        try:
            client=Client(key,a.max_requests)
            run(a.out,client,a.resume,a.as_of,a.only,a.year)
        finally:
            key=None;client=None
        print('collection finished; see',a.out/'collection_summary.json')
        return 0
    except (CollectionError,ValueError,FileExistsError) as e:
        p.exit(2,str(e)+'\n')

if __name__=='__main__':
    main()
