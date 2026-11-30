"""v16 (collect_20261027): copy of collection_v15 that records DART status 014 documents and continues.
COMPICK score-v14 collection plan, controlled OpenDART fetch, cached CF audit.
No network without `collect --execute`. DART_API_KEY is read only from environment.
Every response is saved before semantic processing. No silent CFS/OFS fallback.
"""
import argparse
import csv
import hashlib
import io
import zipfile
import json
import os
import re
import time
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from cash_fields_v15 import extract_cash_fields, PERIODS
from filing_revision_v18 import classify_title

BASE='https://opendart.fss.or.kr/api/'
ROOT=Path(__file__).resolve().parent
REGISTRY=ROOT/'requirements_registry_v15.json'

class CollectionError(RuntimeError): pass


def _json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False,indent=2)


def make_plan(corp_codes,year,scopes=('OFS',),as_of=None,full_history=True):
    if not isinstance(year,int) or not 2018<=year<=date.today().year:raise ValueError('Annual year outside supported plan range')
    as_of=as_of or date.today().strftime('%Y%m%d')
    if not re.fullmatch(r'[0-9]{8}',as_of):raise ValueError('as_of must be YYYYMMDD')
    try:cutoff=datetime.strptime(as_of,'%Y%m%d').date()
    except ValueError:raise ValueError('as_of must be YYYYMMDD') from None
    if cutoff>date.today() or cutoff.year<=year:raise ValueError('as_of must be a nonfuture date after the fiscal year')
    corps=sorted(set(corp_codes))
    if not corps or any(not re.fullmatch(r'[0-9]{8}',str(c)) for c in corps):raise ValueError('Use exact eight-digit DART corp codes')
    if not scopes or any(x not in ('OFS','CFS') for x in scopes):raise ValueError('Scope must be OFS or CFS')
    requests=[]
    def add(endpoint,params,path,purpose):requests.append({'endpoint':endpoint,'params':params,'raw_path':path,'purpose':purpose})
    years=[year,year-1,year-2,year-3] if full_history else [year]
    for co in corps:
        add('company.json',{'corp_code':co},f'company/{co}.json','Current company identity/listing/fiscal-month gate; not historical listing evidence')
        add('list.json',{'corp_code':co,'bgn_de':f'{year+1}0101','end_de':as_of,'pblntf_ty':'A','pblntf_detail_ty':'A001','last_reprt_at':'N','page_no':1,'page_count':100},f'list/{co}_{year}_page1.json','Annual filing/revision receipt discovery; auto-paginate within hard request budget')
        for y in years:
            for scope in dict.fromkeys(scopes):add('fnlttSinglAcntAll.json',{'corp_code':co,'bsns_year':str(y),'reprt_code':'11011','fs_div':scope},f'fs/{co}_{y}_{scope}.json','Full BS/IS/CIS/CF/SCE raw rows; never fetch only major accounts')
        for y in [year,year-1]:add('empSttus.json',{'corp_code':co,'bsns_year':str(y),'reprt_code':'11011'},f'emp/{co}_{y}.json','Mean wage scored; count/tenure/employment composition context, subject to employee validator')
    return {'filter_version':15,'score_version':14,'fetch_documents':True,'target_fiscal_year':year,'as_of':as_of,'full_history':full_history,'scope_policy':'OFS parent-employer baseline; requested CFS separately, never fallback or merge','requests':requests,'initial_requests':len(requests),'dynamic_requests':'Matched FS/employee receipt document.xml archives, list pagination and retries also count against --max-requests','history_policy':'Default fetches four annual reports including oldest opening BS. Each receipt stays separate; never silently mix changed comparatives. --latest-report-only explicitly limits collection and cannot supply oldest opening BS.','point_in_time_policy':'API returns current response at collection, not an as_of historical reconstruction. as_of filters list only. Raw receipt dates are recorded and later receipts must be excluded separately for historical experiments.','non_api_fields':['desired task share','learning support','personal offer','contract type/duration/conversion','commute','onsite days','weekly working hours','complete CF absence adjudication']}


def validate_payload(payload,request):
    if not isinstance(payload,dict):raise CollectionError('Invalid top-level JSON')
    status=str(payload.get('status',''))
    if status=='020':raise CollectionError('API quota exceeded (020); stop and resume later')
    if status not in ('000','013'):raise CollectionError('API rejected response; status='+re.sub(r'[^0-9]','',status)[:3])
    if status=='013':
        if request['endpoint']=='company.json':raise CollectionError('Company identity unavailable; stop before collection universe gate')
        return 'confirmed_no_api_data'
    params=request['params'];endpoint=request['endpoint'];co=params['corp_code']
    if endpoint=='company.json':
        if payload.get('corp_code')!=co:raise CollectionError('Company identity mismatch')
        if payload.get('corp_cls') not in ('Y','K','N'):raise CollectionError('Current company is outside listed target universe')
        if payload.get('acc_mt')!='12':raise CollectionError('Non-December fiscal year needs aligned annual policy')
        return 'validated_company_identity'
    rows=payload.get('list')
    if not isinstance(rows,list) or not rows or any(not isinstance(r,dict) for r in rows):raise CollectionError('Successful response has no usable object rows')
    if any(r.get('corp_code')!=co for r in rows):raise CollectionError('Cross-company response')
    receipts={str(r.get('rcept_no','')) for r in rows}
    if any(not re.fullmatch(r'\d{14}',r) for r in receipts):raise CollectionError('Invalid receipt number')
    if endpoint=='fnlttSinglAcntAll.json':
        if len(receipts)!=1:raise CollectionError('Mixed receipts in financial response')
        if any(r.get('bsns_year')!=params['bsns_year'] or r.get('reprt_code')!='11011' or r.get('currency')!='KRW' for r in rows):raise CollectionError('Financial year/report/currency mismatch')
        if any(r.get('fs_div') and r['fs_div']!=params['fs_div'] for r in rows):raise CollectionError('Financial scope mismatch')
        # This endpoint does not normally echo fs_div. The immutable request sidecar binds scope.
        return 'validated_fs_scope_bound_by_request_manifest'
    if endpoint=='empSttus.json':
        if len(receipts)!=1:raise CollectionError('Mixed receipts in employee response')
        if any(r.get('stlm_dt')!=params['bsns_year']+'-12-31' for r in rows):raise CollectionError('Employee annual date mismatch')
        keys=[(r.get('fo_bbm'),r.get('sexdstn')) for r in rows]
        if len(keys)!=len(set(keys)):raise CollectionError('Duplicate employee segment rows')
        return 'validated_employee_metadata_requires_value_checks'
    if endpoint=='list.json':
        if any(not params['bgn_de']<=str(r.get('rcept_dt',''))<=params['end_de'] for r in rows):raise CollectionError('Filing date outside requested range')
        keys=[r['rcept_no'] for r in rows]
        if len(keys)!=len(set(keys)):raise CollectionError('Duplicate filing receipts')
        try:page=int(payload['page_no']);total=int(payload['total_page'])
        except (ValueError,KeyError,TypeError):raise CollectionError('Invalid filing pagination') from None
        if page!=int(params['page_no']) or total<page:raise CollectionError('Filing pagination mismatch')
        return 'validated_filing_list'
    raise CollectionError('Unsupported endpoint')


class Client:
    def __init__(self,key,max_requests=50,interval=.25,retries=2,transport=None,sleeper=time.sleep):
        if not key:raise CollectionError('Set DART_API_KEY in environment')
        if max_requests<1 or interval<0 or retries<0:raise ValueError('Invalid client limits')
        self.key=key;self.max_requests=max_requests;self.interval=interval;self.retries=retries;self.calls=0;self.transport=transport or self._transport;self.sleeper=sleeper
    @staticmethod
    def _transport(url):
        with urllib.request.urlopen(url,timeout=45) as r:return r.read()
    def fetch(self,request):
        query=urllib.parse.urlencode({'crtfc_key':self.key,**request['params']})
        url=BASE+request['endpoint']+'?'+query
        for attempt in range(self.retries+1):
            if self.calls>=self.max_requests:raise CollectionError('Hard request budget exhausted; raw cache retained')
            self.calls+=1
            if self.interval:self.sleeper(self.interval)
            try:return self.transport(url)
            except urllib.error.HTTPError as exc:
                retryable=exc.code==429 or 500<=exc.code<=599
                if not retryable or attempt==self.retries:raise CollectionError('HTTP request failed (details redacted)') from None
            except (urllib.error.URLError,TimeoutError,OSError):
                if attempt==self.retries:raise CollectionError('Network request failed (details redacted)') from None
            except Exception:
                raise CollectionError('Transport failed (details redacted)') from None
            self.sleeper(min(2**attempt,8))
        raise CollectionError('Request failed')


def collect(plan,out,client,resume=False):
    out=Path(out)
    if out.exists() and not resume:raise CollectionError('Output exists; use a new directory or explicit --resume')
    out.mkdir(parents=True,exist_ok=True)
    plan_path=out/'collection_plan.json'
    if plan_path.exists():
        if json.loads(plan_path.read_text())!=plan:raise CollectionError('Resume plan differs; use a new directory')
    else:_json(plan_path,plan)
    queue=[dict(r) for r in plan['requests']];done=[];seen_receipts={};scheduled_documents={r['params']['rcept_no'] for r in queue if r['endpoint']=='document.xml'};filing_pages={}
    while queue:
        req=queue.pop(0);p=out/'raw'/req['raw_path'];meta=p.with_suffix('.request.json')
        if p.exists() and resume and meta.exists():
            previous=p.read_bytes()
            try:
                prior=json.loads(previous) if req['endpoint']!='document.xml' else None
                retry_cached=(prior is not None and prior.get('status') not in ('000','013')) or (req['endpoint']=='document.xml' and not previous.startswith(b'PK') and b'<status>014</status>' not in previous)
            except (ValueError,AttributeError):retry_cached=True
            if retry_cached:
                # Keep failed raw bytes and request proof, but let a later-day resume
                # retry quota/maintenance/auth responses rather than cache them forever.
                suffix=f'.failed_{time.time_ns()}'
                p.rename(p.with_name(p.name+suffix));meta.rename(meta.with_name(meta.name+suffix))
        if p.exists():
            if not resume or not meta.exists():raise CollectionError('Cached raw has no matching immutable request manifest')
            record=json.loads(meta.read_text())
            if record.get('request')!=req or record.get('sha256')!=hashlib.sha256(p.read_bytes()).hexdigest():raise CollectionError('Cached raw provenance mismatch')
            blob=p.read_bytes()
        else:
            blob=client.fetch(req);p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('xb') as f:f.write(blob)
            record={'request':req,'sha256':hashlib.sha256(blob).hexdigest(),'collected_utc':datetime.now(timezone.utc).isoformat(),'scope_binding':'Request manifest; API does not normally echo fs_div','bytes':len(blob)}
            _json(meta,record)
        if req['endpoint']=='document.xml':
            try:
                archive=zipfile.ZipFile(io.BytesIO(blob));members=archive.infolist()
                if not members or sum(m.file_size for m in members)>200_000_000:raise CollectionError('Document ZIP empty or exceeds size limit')
                for member in members:
                    rel=Path(member.filename)
                    if rel.is_absolute() or '..' in rel.parts or '\\' in member.filename or ((member.external_attr>>16)&0o170000)==0o120000:raise CollectionError('Unsafe document archive path')
                    if member.compress_size and member.file_size/member.compress_size>1000:raise CollectionError('Document ZIP compression limit')
                names=[m.filename for m in members if not m.is_dir()]
                if len(names)!=len(set(names)):raise CollectionError('Duplicate document archive paths')
                target=p.parent/req['params']['rcept_no']
                complete=target.is_dir() and all((target/m.filename).is_file() and hashlib.sha256((target/m.filename).read_bytes()).digest()==hashlib.sha256(archive.read(m)).digest() for m in members if not m.is_dir())
                if not complete:
                    # Extraction is committed as a directory only after every CRC read
                    # succeeds; interrupted/partial old extractions remain auditable.
                    if target.exists():target.rename(target.with_name(target.name+f'.partial_{time.time_ns()}'))
                    with tempfile.TemporaryDirectory(prefix='.extract_',dir=p.parent) as temp:
                        stage=Path(temp)/'complete';stage.mkdir()
                        for member in members:
                            if member.is_dir():continue
                            dest=stage/member.filename;dest.parent.mkdir(parents=True,exist_ok=True)
                            with dest.open('xb') as f:f.write(archive.read(member))
                        stage.rename(target)
                done.append({'raw_path':req['raw_path'],'sha256':record['sha256'],'validation':'zip_preserved_and_safe_paths_extracted_receipt_bound_by_request','api_status':'binary_zip'})
                continue
            except zipfile.BadZipFile:
                code=re.search(rb'<status>([0-9]{3})</status>',blob)
                if code and code.group(1)==b'020':raise CollectionError('API quota exceeded (020); raw XML saved') from None
                if code and code.group(1)==b'014':
                    # v16: DART says the document file does not exist. Permanent; keep the raw XML and
                    # request proof, record it, and continue instead of stopping the whole collection.
                    done.append({'raw_path':req['raw_path'],'sha256':record['sha256'],'validation':'document_unavailable_014_raw_xml_preserved','api_status':'014'})
                    continue
                raise CollectionError('Document request returned no valid ZIP; raw response saved') from None
        try:payload=json.loads(blob)
        except (ValueError,UnicodeError):raise CollectionError('Invalid JSON response; saved raw for audit') from None
        validation=validate_payload(payload,req)
        done.append({'raw_path':req['raw_path'],'sha256':record['sha256'],'validation':validation,'api_status':payload['status']})
        if plan.get('fetch_documents',True) and req['endpoint'] in ('fnlttSinglAcntAll.json','empSttus.json') and payload['status']=='000':
            receipt=payload['list'][0]['rcept_no']
            if receipt not in scheduled_documents:
                scheduled_documents.add(receipt)
                queue.append({'endpoint':'document.xml','params':{'rcept_no':receipt},'raw_path':f'document/{receipt}.zip','purpose':'Matched financial/employee source receipt; company mean wage/tenure, benefits and note evidence. Preserve original ZIP before parsing.'})
        if req['endpoint']=='list.json' and payload['status']=='000':
            if plan.get('fetch_documents',True):
                target_year=plan['target_fiscal_year']
                for filing in payload['list']:
                    if classify_title(filing.get('report_nm',''),target_year) is None:continue
                    receipt=filing['rcept_no']
                    if receipt not in scheduled_documents:
                        scheduled_documents.add(receipt)
                        queue.append({'endpoint':'document.xml','params':{'rcept_no':receipt},'raw_path':f'document/{receipt}.zip','purpose':'Original or amended target annual-report chain archive; preserve exact receipt and do not mix revisions.'})
            filing_pages.setdefault(req['params']['corp_code'],[]).append((req,payload,record))
            key=req['params']['corp_code'];seen=seen_receipts.setdefault(key,set());receipts={r['rcept_no'] for r in payload['list']}
            if seen&receipts:raise CollectionError('Repeated filing receipts across pages')
            seen.update(receipts)
            page=int(payload['page_no']);total=int(payload['total_page'])
            if page<total:
                nxt={'endpoint':req['endpoint'],'params':{**req['params'],'page_no':page+1},'raw_path':re.sub(r'_page\d+\.json$',f'_page{page+1}.json',req['raw_path']),'purpose':req['purpose']}
                queue.insert(0,nxt)
    # Compatibility view for the retained build_nonfin.py parser. Individual raw
    # HTTP pages + request sidecars remain untouched and independently hashed.
    for co,pages in filing_pages.items():
        combined=[]
        for req,payload,record in pages:combined.extend(payload['list'])
        dest=out/'raw/list'/f"{co}_{plan['target_fiscal_year']}.json"
        view={'status':'000','message':'DERIVED validated paginated list compatibility view; see .derived.json','list':combined}
        proof={'kind':'derived_not_http_response','source_pages':[{'raw_path':r['raw_path'],'sha256':m['sha256']} for r,p,m in pages]}
        if dest.exists():
            if json.loads(dest.read_text())!=view:raise CollectionError('Existing compatibility filing view differs')
        else:_json(dest,view);_json(dest.with_suffix('.derived.json'),proof)
    summary={'completed_raw_responses':len(done),'network_requests_in_this_run':client.calls,'responses':done,'warning':'Raw collection is not scoring admission. Run account/employee validators; reconcile financial and employee receipts; inspect unmapped and quarantined cells.'}
    # New summary path on resume avoids overwriting earlier audit records.
    dest=out/'collection_summary.json'
    if dest.exists():dest=out/f'collection_summary_{time.time_ns()}.json'
    _json(dest,summary)
    return summary


def _csv(path,rows):
    if not rows:return
    keys=list(dict.fromkeys(k for row in rows for k in row))
    with path.open('x',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)


def audit_cache(raw,out,year=2024,scope='OFS'):
    raw=Path(raw);out=Path(out)
    if out.exists():raise CollectionError('Audit output exists; use a new directory')
    out.mkdir(parents=True)
    files=sorted((raw/'fs').glob(f'*_{year}_{scope}.json'))
    if not files:raise CollectionError('No matching cached annual financial responses')
    cells=[];unmapped=[];companies=[];rejects=[];legacy_counts={};canonical_counts={}
    for p in files:
        co=p.stem.split('_')[0];blob=p.read_bytes();sha=hashlib.sha256(blob).hexdigest()
        req={'endpoint':'fnlttSinglAcntAll.json','params':{'corp_code':co,'bsns_year':str(year),'reprt_code':'11011','fs_div':scope}}
        try:
            j=json.loads(blob);status=validate_payload(j,req)
            sidecar=p.with_suffix('.request.json');binding='legacy filename scope; request-sidecar unavailable in old cache'
            if sidecar.exists():
                proof=json.loads(sidecar.read_text());saved=proof.get('request',{})
                if proof.get('sha256')!=sha or saved.get('endpoint')!=req['endpoint'] or saved.get('params')!=req['params']:raise CollectionError('Financial request-sidecar hash/metadata mismatch')
                binding='verified immutable request-sidecar scope and raw SHA256'
            if j['status']!='000':raise CollectionError('No financial API data')
            cp=raw/'company'/f'{co}.json'
            if not cp.exists():raise CollectionError('Company metadata missing')
            validate_payload(json.loads(cp.read_bytes()),{'endpoint':'company.json','params':{'corp_code':co}})
        except (ValueError,CollectionError) as exc:
            rejects.append({'corp_code':co,'raw_file':str(p),'reason':str(exc),'sha256':sha});continue
        firm={'corp_code':co,'fs_div':scope,'financial_receipt':j['list'][0]['rcept_no'],'raw_sha256':sha,'source_url':'https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+j['list'][0]['rcept_no']}
        matched_indices=set()
        for offset,col in enumerate(PERIODS):
            extracted=extract_cash_fields(j['list'],col)
            for key,fact in extracted.items():
                base={'corp_code':co,'fiscal_year':year-offset,'fs_div':scope,'metric':key,'value':fact['value'],'status':fact['status'],'classification':fact['classification'],'transform':fact['transform'],'period_column':col,'raw_file':str(p),'raw_sha256':sha,'receipt':firm['financial_receipt'],'source_url':firm['source_url'],'source_rows_json':json.dumps(fact['source_rows'],ensure_ascii=False),'source_basis':'one latest annual report; comparative, not historical point-in-time snapshot','scope_binding':binding}
                cells.append(base);firm[f'{key}_{year-offset}']=fact['value'];firm[f'{key}_{year-offset}_status']=fact['status']
                if fact['value'] is not None:canonical_counts[f'{key}_{year-offset}']=canonical_counts.get(f'{key}_{year-offset}',0)+1
                ids=__import__('cash_fields_v15').FIELDS[key]['ids']
                old=[r for r in j['list'] if r.get('sj_div') in (('IS','CIS') if key=='interest_expense_pnl' else ('CF',)) and r.get('account_id') in ids]
                from cash_fields_v15 import number
                nums=[number(r.get(col)) for r in old];nums=[x for x in nums if x is not None]
                if nums and len(set(nums))==1:legacy_counts[f'{key}_{year-offset}']=legacy_counts.get(f'{key}_{year-offset}',0)+1
                if offset==0:
                    for r in fact['source_rows']:matched_indices.add((r['account_id'],r['account_nm'],r['ord']))
            ocf=extracted['ocf']['value'];paid=extracted['interest_paid_operating']['value']
            verified=ocf is not None and paid is not None
            firm[f'preinterest_verified_{year-offset}']=verified
            firm[f'ocf_preinterest_{year-offset}']=ocf+paid if verified else None
        firm['all_three_year_operating_interest_basis_verified']=all(firm[f'preinterest_verified_{year-i}'] for i in range(3))
        companies.append(firm)
        for r in j['list']:
            if r.get('sj_div')=='CF' and (r.get('account_id'),r.get('account_nm'),r.get('ord')) not in matched_indices and any(s in r.get('account_nm','') for s in ['이자','배당','영업활동']):
                unmapped.append({'corp_code':co,'raw_file':str(p),'raw_sha256':sha,'receipt':firm['financial_receipt'],'account_id':r.get('account_id'),'account_nm':r.get('account_nm'),'ord':r.get('ord'),'raw_amount':r.get('thstrm_amount'),'status':'review_queue_not_automatically_scored'})
    _csv(out/'canonical_cash_cells_v15.csv',cells);_csv(out/'canonical_cash_company_v15.csv',companies);_csv(out/'unmapped_cash_review_v15.csv',unmapped)
    _json(out/'rejected_cache_v15.json',rejects)
    summary={'input_companies':len(files),'validated_companies':len(companies),'rejected_companies':len(rejects),'canonical_cells':len(cells),'canonical_nonmissing_counts':canonical_counts,'legacy_exact_id_nonmissing_counts':legacy_counts,'basis_all_three_year_verified_api_only':sum(r['all_three_year_operating_interest_basis_verified'] for r in companies),'unmapped_review_rows':len(unmapped),'missing_policy':'No imputation. Optional full-primary-CF adjudications in v13 remain separately verified and are not inferred here.','scope_provenance_limit':'Existing cache uses filename scope; new collection has immutable request sidecars. No claim of independently reconstructed old HTTP request.','current_score_policy':'Extraction only; score-v14 weights unchanged. Interest/dividend receipt classifications remain optional sensitivity, not default harmonization.'}
    _json(out/'cash_coverage_v15.json',summary)
    return summary


def main():
    ap=argparse.ArgumentParser(description=__doc__);sp=ap.add_subparsers(dest='command',required=True)
    for name in ('plan','collect'):
        p=sp.add_parser(name);p.add_argument('--corp',nargs='+',required=True);p.add_argument('--year',type=int,required=True);p.add_argument('--scope',nargs='+',choices=['OFS','CFS'],default=['OFS']);p.add_argument('--as-of');p.add_argument('--full-history',dest='full_history',action='store_true',default=True);p.add_argument('--latest-report-only',dest='full_history',action='store_false');p.add_argument('--out',type=Path,required=True)
        if name=='collect':p.add_argument('--execute',action='store_true');p.add_argument('--resume',action='store_true');p.add_argument('--max-requests',type=int,default=50);p.add_argument('--interval',type=float,default=.25)
    p=sp.add_parser('audit');p.add_argument('--raw',type=Path,default=ROOT/'data/sample49_raw');p.add_argument('--year',type=int,default=2024);p.add_argument('--scope',choices=['OFS','CFS'],default='OFS');p.add_argument('--out',type=Path,required=True)
    a=ap.parse_args()
    try:
        if a.command=='audit':result=audit_cache(a.raw,a.out,a.year,a.scope)
        else:
            plan=make_plan(a.corp,a.year,a.scope,a.as_of,a.full_history)
            if a.command=='plan':
                a.out.mkdir(parents=True,exist_ok=False);_json(a.out/'collection_plan.json',plan);result={'initial_requests':plan['initial_requests'],'plan':str(a.out/'collection_plan.json'),'network_requests':0}
            else:
                if not a.execute:raise CollectionError('Network disabled; use plan, or explicitly add --execute')
                client=Client(os.environ.get('DART_API_KEY'),a.max_requests,a.interval)
                result=collect(plan,a.out,client,a.resume)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (CollectionError,ValueError,FileExistsError) as exc:ap.exit(2,str(exc)+'\n')

if __name__=='__main__':main()
