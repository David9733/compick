import subprocess,urllib.request,urllib.parse,re
key=subprocess.run(['security','find-generic-password','-s','NPS_API_KEY','-w'],capture_output=True,text=True).stdout.strip()
base='https://apis.data.go.kr/B552015/NpsBplcInfoInqireServiceV2/'
for op,params in [('getBassInfoSearchV2',{'wkpl_nm':'헥토파이낸셜','numOfRows':'5','pageNo':'1','dataType':'json'}),
                  ('getBassInfoSearch',{'wkpl_nm':'헥토파이낸셜','numOfRows':'5','pageNo':'1'})]:
    for b in [base,'https://apis.data.go.kr/B552015/NpsBplcInfoInqireService/']:
        url=b+op+'?'+urllib.parse.urlencode({'serviceKey':key,**params})
        try:
            r=urllib.request.urlopen(url,timeout=20).read().decode('utf-8','replace')
            print(b.split('/')[-2],op,'->',re.sub(r'\s+',' ',r)[:300].replace(key,'<KEY>'))
        except Exception as e:print(b.split('/')[-2],op,'ERR',type(e).__name__,str(getattr(e,'code','')))
