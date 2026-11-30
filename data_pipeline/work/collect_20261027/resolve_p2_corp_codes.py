"""Public DART (no key): resolve P2 company names to DART corp_code via FY2024 business-report search.
Each raw page is saved with a request sidecar. A name must resolve to exactly one corp_code.
The pinned stock code is re-checked against company.json on collection day (collect_split_v1.py)."""
import datetime,hashlib,html,json,re,sys,time,urllib.parse,urllib.request
from pathlib import Path
HERE=Path(__file__).resolve().parent;RAW=HERE/'raw_public'
URL='https://dart.fss.or.kr/dsab007/detailSearch.ax'
def fetch(name,i):
    data={'currentPage':'1','maxResults':'100','maxLinks':'10','sort':'date','series':'desc','startDate':'20250101','endDate':'20251231','publicType':'A001','textCrpNm':name}
    req=urllib.request.Request(URL,data=urllib.parse.urlencode(data).encode(),headers={'User-Agent':'Mozilla/5.0'})
    b=urllib.request.urlopen(req,timeout=40).read();p=RAW/f'p2_name_{i:02d}.html';p.write_bytes(b)
    p.with_suffix('.request.json').write_text(json.dumps({'url':URL,'params':data,'sha256':hashlib.sha256(b).hexdigest(),'collected_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'credential_used':False},ensure_ascii=False))
    time.sleep(0.6);return b.decode('utf-8','replace')
def norm(s):return re.sub(r'\s|\(주\)|주식회사','',s)
src=json.load(open(sys.argv[1]));out=[]
for i,c in enumerate(src['companies']):
    t=fetch(c['회사명'],i);hits=set()
    for tr in re.findall(r'<tr>(.*?)</tr>',t,re.S):
        cik=re.search(r"openCorpInfoNew\('(\d{8})'",tr)
        if not cik:continue
        a=re.search(r"openCorpInfoNew\('\d{8}'[^>]*>(.*?)</a>",tr,re.S)
        nm=html.unescape(re.sub('<[^>]+>','',a[1])).strip() if a else ''
        if norm(nm)==norm(c['회사명']):hits.add((cik[1],nm))
    out.append({**c,'corp_code_candidates':sorted(hits),'corp_code':next(iter(hits))[0] if len(hits)==1 else None})
json.dump(out,open(HERE/'p2_resolved.json','w'),ensure_ascii=False,indent=1)
print(sum(1 for x in out if x['corp_code']),'/',len(out),'resolved');[print('UNRESOLVED',x['회사명'],x['corp_code_candidates']) for x in out if not x['corp_code']]
