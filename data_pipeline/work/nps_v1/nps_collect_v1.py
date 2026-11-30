"""NPS (국민연금 가입 사업장 내역 V2) collection for the P2 companies: last 12 monthly records.

Matching (윤호 nps_map 2026-10-26): normalized full company name == normalized workplace name AND the first
6 digits of the business number agree. Anything else is not matched and stays '확인 안 됨'.
nps_loss is NOT a resignation count (payment exemptions included, one-month lag): never call it 퇴사율.
The key comes from the macOS keychain item NPS_API_KEY and is never written to files.
"""
import datetime,hashlib,json,re,subprocess,sys,time,urllib.parse,urllib.request
from pathlib import Path
B='https://apis.data.go.kr/B552015/NpsBplcInfoInqireServiceV2/'
MONTHS=12

def key():
    r=subprocess.run(['security','find-generic-password','-s','NPS_API_KEY','-w'],capture_output=True,text=True,timeout=20)
    k=r.stdout.strip()
    if r.returncode or not k:raise SystemExit('keychain item NPS_API_KEY missing')
    return k

# DART name -> NPS registered name, only when the business-number prefix also matches (checked at match time).
ALIASES={'00363769':('나이스인프라 주식회사','DART NICE인프라(주) = NPS 나이스인프라 주식회사 (영문 NICE의 한글 표기), 사업자번호 앞 6자리 214864 일치')}
# NPS registers the workplace under a business number other than DART's: accepted only when the normalized name is
# identical AND the NPS road address is a prefix of the DART address (checked at match time).  (윤호 2026-10-27 확인 요청)
OTHER_NUMBER={'00357740':('엔에이치엔케이씨피(주)','113852','NPS 사업장 엔에이치엔케이씨피(주)는 사업자번호 앞자리 113852로 DART(105816)와 다르지만 회사명과 도로명주소(구로구 디지털로26길)가 같음')}
# renamed companies: months of the former workplace (same business-number prefix, same address) are joined when they
# do not overlap with the current name's months.  (윤호 2026-10-27: KG모빌리언스 -> KG파이낸셜)
PREDECESSORS={'00405278':[('(주)케이지모빌리언스','케이지모빌리언스','사명 변경: (주)케이지모빌리언스(~2026-02) -> 주식회사 케이지파이낸셜(2026-03~), 사업자번호 앞 6자리 220818과 주소(중구 통일로) 동일')]}

def norm(s):
    s=(s or '').replace('（','(').replace('）',')')
    return re.sub(r'\s|\(주\)|㈜|주식회사|\(유\)|유한회사','',s).upper()

class Client:
    def __init__(self,k,raw):self.k=k;self.raw=Path(raw);self.calls=0
    def call(self,op,name,**p):
        path=self.raw/op/f'{name}.json'
        if path.exists():return json.loads(path.read_text())
        params={'dataType':'json','numOfRows':'100','pageNo':'1',**p}
        url=B+op+'?'+urllib.parse.urlencode({'serviceKey':self.k,**params})
        for attempt in range(3):
            try:blob=urllib.request.urlopen(url,timeout=40).read();break
            except Exception:
                if attempt==2:raise RuntimeError(f'NPS request failed {op} (details redacted)') from None
                time.sleep(2)
        self.calls+=1;time.sleep(0.05)
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(blob)
        path.with_suffix('.request.json').write_text(json.dumps({'endpoint':B+op,'params':params,'sha256':hashlib.sha256(blob).hexdigest(),
            'collected_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'credential':'redacted'},ensure_ascii=False))
        return json.loads(blob)

def items(r):
    b=r['response']['body'];it=b.get('items') or {};it=it.get('item',[]) if isinstance(it,dict) else it
    return it if isinstance(it,list) else [it]

def collect_company(c,cc,name,bizr,address=''):
    alias=ALIASES.get(cc);other=OTHER_NUMBER.get(cc);reason=alias[1] if alias else None
    if alias:name=alias[0]
    if other:name,bizr,reason=other[0],other[1],other[2]
    query=re.sub(r'\(주\)|㈜|주식회사','',name).strip()
    tag=f'{cc}_search_other_number' if other else (f'{cc}_search_alias' if alias else f'{cc}_search')
    found=items(c.call('getBassInfoSearchV2',tag,bzowrRgstNo=bizr[:6],wkplNm=query))
    exact=[x for x in found if norm(x.get('wkplNm'))==norm(name) and str(x.get('bzowrRgstNo','')).startswith(bizr[:6])]
    if other:
        addr=re.sub(r'\s','',address)
        exact=[x for x in exact if x.get('wkplRoadNmDtlAddr') and addr.startswith(re.sub(r'\s','',x['wkplRoadNmDtlAddr']))]
    if not exact:
        return {'corp_code':cc,'nps_match_status':'not_found' if not found else 'name_or_number_mismatch','candidates':[x.get('wkplNm') for x in found][:10],'months':[]}
    former=[]
    for old_name,old_query,why in PREDECESSORS.get(cc,[]):
        olds=[x for x in items(c.call('getBassInfoSearchV2',f'{cc}_search_predecessor_{old_query}',bzowrRgstNo=bizr[:6],wkplNm=old_query))
              if norm(x.get('wkplNm'))==norm(old_name) and str(x.get('bzowrRgstNo','')).startswith(bizr[:6])]
        if {x['dataCrtYm'] for x in olds}&{x['dataCrtYm'] for x in exact}:
            return {'corp_code':cc,'nps_match_status':'predecessor_overlap','candidates':[old_name],'months':[]}
        if olds:exact=exact+olds;former.append(old_name);reason='; '.join(filter(None,[reason,why]))
    by_month={}
    for x in exact:by_month.setdefault(x['dataCrtYm'],[]).append(x)
    if any(len(v)>1 for v in by_month.values()):
        return {'corp_code':cc,'nps_match_status':'multiple_same_name_workplaces','candidates':[x.get('wkplRoadNmDtlAddr') for x in exact][:10],'months':[]}
    months=[]
    for ym in sorted(by_month,reverse=True)[:MONTHS]:
        seq=by_month[ym][0]['seq']
        d=items(c.call('getDetailInfoSearchV2',f'{cc}_{ym}_detail',seq=seq))
        s=items(c.call('getPdAcctoSttusInfoSearchV2',f'{cc}_{ym}_status',seq=seq))
        months.append({'nps_ym':ym,'seq':seq,'nps_members':d[0].get('jnngpCnt') if d else None,
                       'nps_new':s[0].get('nwAcqzrCnt') if s else None,'nps_loss':s[0].get('lssJnngpCnt') if s else None})
    full=len(months)==MONTHS and all(m['nps_members'] is not None and m['nps_loss'] is not None and m['nps_new'] is not None for m in months)
    current=[x for x in exact if norm(x.get('wkplNm'))==norm(name)]
    out={'corp_code':cc,'nps_match_status':'matched','wkpl_nm':current[0]['wkplNm'],'former_wkpl_nm':former or None,'alias_reason':reason,'months':months,'complete_12m':full}
    if full:
        avg=sum(m['nps_members'] for m in months)/MONTHS;L=sum(m['nps_loss'] for m in months);N=sum(m['nps_new'] for m in months)
        out.update({'avg_members_12m':avg,'loss_rate_12m':L/avg if avg>0 else None,'new_rate_12m':N/avg if avg>0 else None,'net_growth_12m':(N-L)/avg if avg>0 else None,
                    'latest_ym':months[0]['nps_ym'],'oldest_ym':months[-1]['nps_ym']})
    return out

def main(company_dir,out_dir):
    c=Client(key(),Path(out_dir)/'raw');rows=[]
    for f in sorted(Path(company_dir).glob('*.json')):
        if f.name.endswith('.request.json'):continue
        prof=json.loads(f.read_text());cc=prof['corp_code']
        rows.append(collect_company(c,cc,prof['corp_name'],re.sub(r'[^0-9]','',prof.get('bizr_no','')),prof.get('adres','')))
        r=rows[-1];print(cc,prof['corp_name'],r['nps_match_status'],round(r.get('loss_rate_12m') or -1,3),flush=True)
    Path(out_dir,'nps_p2_v1.json').write_text(json.dumps(rows,ensure_ascii=False,indent=1))
    print('calls',c.calls,'matched',sum(r['nps_match_status']=='matched' for r in rows),'complete',sum(bool(r.get('complete_12m')) for r in rows))

if __name__=='__main__':main(sys.argv[1],sys.argv[2])
