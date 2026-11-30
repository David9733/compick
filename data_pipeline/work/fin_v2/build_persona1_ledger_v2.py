"""Pre-collection ledger: every persona-1 DART company x spec key, classified before raw exists."""
import csv,collections,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'filter'))
import fin_missing_filter_v2 as mf
SECTOR={'캐피탈·리스':'캐피탈','자동차금융':'캐피탈','카드':'카드','저축은행':'저축은행'}
spec=mf.load_spec(ROOT/'spec/fin_filter_map_v2.csv');companies=json.load(open(ROOT/'spec/persona1_list.json'))['companies']
rows=[]
for c in companies:
 sec=SECTOR[c['업권']]
 for k in spec:
  x=mf.cell(k,spec,sec,None,source_loaded=False)
  rows.append({'corp_code':c['corp_code'],'name':c['name'],'업권':sec,'key':k,'status':x['status'],'reason':x['reason']})
with open(ROOT/'persona1_ledger_v2.csv','w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
s=mf.summary([{'status':r['status']} for r in rows]);print(len(companies),'companies',s['by_status'])
print(collections.Counter((r['업권'],r['status']) for r in rows))
