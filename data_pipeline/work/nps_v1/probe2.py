import subprocess,urllib.request,urllib.parse,json
key=subprocess.run(['security','find-generic-password','-s','NPS_API_KEY','-w'],capture_output=True,text=True).stdout.strip()
B='https://apis.data.go.kr/B552015/NpsBplcInfoInqireServiceV2/'
def call(op,**p):
    u=B+op+'?'+urllib.parse.urlencode({'serviceKey':key,'dataType':'json','numOfRows':'20','pageNo':'1',**p})
    return json.loads(urllib.request.urlopen(u,timeout=30).read())
prof=json.load(open('../collect_20261027/raw_fy2025/p2_process/raw/company/00763701.json'))
bz=prof['bizr_no'];print('name',prof['corp_name'],'bizr prefix',bz[:6])
r=call('getBassInfoSearchV2',bzowr_rgst_no=bz[:6]);items=r['response']['body'].get('items') or {}
it=items.get('item',[]) if isinstance(items,dict) else items
it=it if isinstance(it,list) else [it]
print('count',r['response']['body']['totalCount']);
for x in it[:8]:print({k:x.get(k) for k in ('seq','wkplNm','bzowrRgstNo','dataCrtYm','wkplJnngStcd','ldongAddrMgplDgCd')})
