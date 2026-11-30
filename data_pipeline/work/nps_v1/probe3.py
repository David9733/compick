import subprocess,urllib.request,urllib.parse,json
key=subprocess.run(['security','find-generic-password','-s','NPS_API_KEY','-w'],capture_output=True,text=True).stdout.strip()
B='https://apis.data.go.kr/B552015/NpsBplcInfoInqireServiceV2/'
def call(op,**p):
    u=B+op+'?'+urllib.parse.urlencode({'serviceKey':key,'dataType':'json','numOfRows':'50','pageNo':'1',**p})
    return json.loads(urllib.request.urlopen(u,timeout=30).read())
def items(r):
    b=r['response']['body'];it=b.get('items') or {};it=it.get('item',[]) if isinstance(it,dict) else it
    return b.get('totalCount'),(it if isinstance(it,list) else [it])
n,it=items(call('getBassInfoSearchV2',bzowrRgstNo='101816',wkplNm='헥토파이낸셜'));print('count',n)
for x in it[:5]:print(x)
if it:
    seq=it[0].get('seq')
    for op in ['getDetailInfoSearchV2','getPdAcctoSttusInfoSearchV2']:
        try:
            n2,it2=items(call(op,seq=seq));print(op,n2,it2[:3])
        except Exception as e:print(op,'ERR',type(e).__name__,getattr(e,'code',''))
