"""저축은행중앙회 결산공시 이전 기수 수집 (no key). One file per period index, same shape as the latest file:
period 1 = previous settlement (FY2024), period 2 = FY2023. Raw bytes are hashed in a .meta.json sidecar."""
import datetime,hashlib,http.cookiejar,json,time,urllib.parse,urllib.request
from pathlib import Path
OUT=Path(__file__).resolve().parent/'data'/'fsb'/'history'
OUT.mkdir(parents=True,exist_ok=True)
cj=http.cookiejar.CookieJar();op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
op.addheaders=[('User-Agent','Mozilla/5.0 (research; student project)')]
op.open('https://www.fsb.or.kr/busmagesett_0100.act').read()

def call(ep,p):
    d=urllib.parse.urlencode({'_JSON_':urllib.parse.quote(json.dumps(p))}).encode()
    for i in range(3):
        try:return json.loads(op.open('https://www.fsb.or.kr/'+ep+'.jct',d,timeout=30).read().decode())
        except Exception:
            if i==2:raise
            time.sleep(2)

banks=call('busmagequar_0100_01',{'AREA':'','BANK_NAME':''})['REC'];print('banks',len(banks),flush=True)
outs={k:{'fetched_at':datetime.datetime.now().astimezone().isoformat(),'source':'https://www.fsb.or.kr/busmagesett_0100.act (G_GUBUN=2 결산공시)','period_index':k,'banks':[]} for k in (1,2)}
for b in banks:
    per=[x for x in call('busmagequar_0100_02',{'BANK_CODE':b['BANK_CODE'],'G_GUBUN':'2','SEQ':''}).get('REC',[]) if x.get('SEQ')]
    for k in (1,2):
        rec={'bank_code':b['BANK_CODE'],'bank_name':b['BANK_NAME'],'area':b.get('AREA')}
        if len(per)>k:
            p={'SEQ':per[k]['SEQ'],'UPDATE_CNT':'','BANK_CODE':b['BANK_CODE'],'G_GUBUN':'2'}
            busi=call('busmagequar_0100_03',p);etc=call('busmagequar_0100_06',p)
            for d in (busi,etc):d.pop('COMMON_HEAD',None)
            rec['latest']={'title':per[k].get('G_TITLE'),'busi':busi,'etc':etc}
        outs[k]['banks'].append(rec)
    time.sleep(0.2)
for k,o in outs.items():
    fn=OUT/f'fsb_settlement_period{k}_all_banks.json';blob=json.dumps(o,ensure_ascii=False,indent=1).encode();fn.write_bytes(blob)
    fn.with_name(fn.name+'.meta.json').write_text(json.dumps({'file':fn.name,'period_index':k,'sha256':hashlib.sha256(blob).hexdigest(),'bytes':len(blob),'fetched_at':o['fetched_at']},ensure_ascii=False,indent=1))
    print('saved',fn,len(o['banks']),flush=True)
