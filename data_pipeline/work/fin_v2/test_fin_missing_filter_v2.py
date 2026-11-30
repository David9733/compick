import hashlib,json,shutil,sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parent/'filter'))
import fin_missing_filter_v2 as mf, fsb_adapter_v2 as fa
ROOT=Path(__file__).resolve().parent
SPEC=mf.load_spec(ROOT/'spec/fin_filter_map_v2.csv')

def mutated(tmp_path,edit):
 """Copy the bound source, apply edit(banks) and re-pin the sidecar hash."""
 shutil.copytree(ROOT/'data',tmp_path/'data');p=tmp_path/fa.SOURCE;d=json.loads(p.read_text());edit(d['banks'])
 p.write_text(json.dumps(d,ensure_ascii=False));mp=p.with_name(p.name+'.meta.json');m=json.loads(mp.read_text())
 m['sha256']=hashlib.sha256(p.read_bytes()).hexdigest();mp.write_text(json.dumps(m));return tmp_path

def small_loan(amount,over=('-','-','-')):
 def edit(banks):
  e=banks[0]['latest']['etc']
  for suf,a,o in zip(('_A','_B','_ATOB'),amount,over):e['SMALL_LOAN'+suf]=a;e['SMALL_LOAN_OVER'+suf]=o
 return edit

def cells_of_first_bank(root):
 rows=fa.classify(root);code=rows[0]['bank_code'];return {r['key']:r for r in rows if r['bank_code']==code}

@pytest.mark.parametrize('raw,status,value',[('1,247','관측',1247),('△1,247','관측',-1247),('(3,000)','관측',-3000),('-12.5','관측',-12.5),('0','명시적0',0),('0.00','명시적0',0),
 ('-','공란',None),('','공란',None),('  ','공란',None),('　','공란',None),('—','공란',None),('N/A','파싱실패',None),('12.3%','파싱실패',None),(None,'출처없음',None),
 ('▲1,247','파싱실패',None),('1,210억','파싱실패',None),('１２','파싱실패',None)])
def test_parse_never_turns_blank_into_zero(raw,status,value):
 assert mf.parse(raw)==(status,value)

def test_sector_scope_gives_not_applicable():
 k=next(k for k,r in SPEC.items() if r['업권']=='저축은행')
 c=mf.cell(k,SPEC,'캐피탈','100',source_loaded=True)
 assert c['status']=='해당없음' and c['value'] is None

@pytest.mark.parametrize('key,sector',[('bonds','저축은행'),('borrowings','저축은행'),('installment_assets','카드'),('lease_receivables','카드'),
 ('krw_liquidity_ratio','캐피탈'),('allowance_to_required','캐피탈'),('large_shareholder_credit','캐피탈'),('disclosed_profitability','캐피탈')])
def test_widened_scope_absent_line_is_undisclosed_not_na(key,sector):
 assert mf.cell(key,SPEC,sector,None,source_loaded=True)['status']=='미공시'
 assert mf.cell(key,SPEC,sector,'1,000',source_loaded=True)['value']==1000

def test_absent_vs_not_collected():
 k=next(k for k,r in SPEC.items() if r['업권']=='공통')
 assert mf.cell(k,SPEC,'카드',None,source_loaded=True)['status']=='미공시'
 assert mf.cell(k,SPEC,'카드',None,source_loaded=False)['status']=='출처없음'

def test_printed_vs_presumed_exemption():
 k=next(k for k,r in SPEC.items() if r['업권']=='공통')
 assert mf.cell(k,SPEC,'저축은행','-',source_loaded=True)['status']=='공란'
 assert mf.cell(k,SPEC,'저축은행','-',source_loaded=True,exempt_reason='rule')['status']=='공시면제'
 assert mf.cell(k,SPEC,'저축은행','-',source_loaded=True,exemptible_rule='rule')['status']=='면제추정'
 assert mf.cell(k,SPEC,'저축은행','0',source_loaded=True,exemptible_rule='rule')['status']=='명시적0'

def test_presumed_exemption_is_a_gap():
 s=mf.summary([{'status':'면제추정'},{'status':'공시면제'},{'status':'관측'}])
 assert s['gap_cells']==1 and '면제추정' not in s['not_gaps']

def test_unknown_key_and_sector_rejected():
 with pytest.raises(ValueError,match='unknown_key'):mf.cell('nope',SPEC,'카드','1',source_loaded=True)
 with pytest.raises(ValueError,match='unknown_sector'):mf.cell(next(iter(SPEC)),SPEC,'은행','1',source_loaded=True)

def test_conflict_not_averaged():
 a={'status':'관측','value':959,'provenance':{'s':'fsb'}};b={'status':'관측','value':953,'provenance':{'s':'fisis'}}
 r=mf.reconcile(a,b);assert r['status']=='충돌' and r['value'] is None and len(r['candidates'])==2
 assert mf.reconcile(a,dict(b,value=959))['status']=='관측'
 assert mf.reconcile({'status':'공란','value':None,'provenance':{}},a)['value']==959

def test_fsb_actual_79():
 rows=fa.classify(ROOT);s=mf.summary(rows)
 assert len({r['bank_code'] for r in rows})==79 and s['cells']==79*len(fa.FIELDS)==1264
 assert s['by_status']=={'관측':1182,'명시적0':11,'공란':1,'공시면제':8,'면제추정':62,'해당없음':0,'미공시':0,'충돌':0,'파싱실패':0,'출처없음':0}
 assert s['gap_cells']==63
 assert all(r['status'] in ('관측','명시적0') for r in rows if r['key'] in ('sb_staff_total','sb_bis_ratio','sb_total_assets'))
 ex={(r['bank_name'],r['key']) for r in rows if r['status']=='공시면제'}
 assert {b for b,_ in ex}=={'상상인','대원','라인','센트럴'} and len(ex)==8
 assert all(r['key'].startswith('sb_small_loan') and r['value'] is None for r in rows if r['status'] in ('공시면제','면제추정'))
 yj={r['key']:r for r in rows if r['bank_name']=='영진' and r['key'].startswith('sb_small')}
 assert all(r['status']=='면제추정' and '공시 | 대상 | 아님' in r['reason'] for r in yj.values())
 daol={r['key']:r['value'] for r in rows if r['bank_name']=='다올'}
 assert daol['sb_staff_total']==299 and daol['sb_total_assets']==44158
 blank=next(r for r in rows if r['status']=='공란');assert (blank['bank_name'],blank['key'])==('대원','sb_loans_total')

def test_fsb_hash_and_count_bound(tmp_path):
 shutil.copytree(ROOT/'data',tmp_path/'data');p=tmp_path/fa.SOURCE;d=json.loads(p.read_text());d['banks']=d['banks'][:-1];p.write_text(json.dumps(d,ensure_ascii=False))
 with pytest.raises(ValueError,match='fsb_source_hash_mismatch'):fa.classify(tmp_path)
 m=json.loads(p.with_name(p.name+'.meta.json').read_text());m['sha256']=hashlib.sha256(p.read_bytes()).hexdigest();p.with_name(p.name+'.meta.json').write_text(json.dumps(m))
 with pytest.raises(ValueError,match='fsb_bank_count_changed'):fa.classify(tmp_path)

def test_non_exemptible_text_stays_parse_failure(tmp_path):
 def edit(banks):banks[0]['latest']['etc']['CAPITAL_RATIO_A']='10억이하 공시생략'
 assert cells_of_first_bank(mutated(tmp_path,edit))['sb_bis_ratio']['status']=='파싱실패'

@pytest.mark.parametrize('amount,expect',[
 (('1,210억','1,100억','110억'),'파싱실패'),                         # amount with unit is not an exemption
 (('10억원 초과','공시생략','-'),'파싱실패'),                          # above the threshold
 (('잔액 10억원','이하로 공시','생략'),'공시면제'),                   # sentence split over three cells
 (('소액신용대출잔액이','10억원 이하로','공시하지 않음'),'공시면제'),
 (('공시','-','-'),'파싱실패'),                                        # bare fragment, no condition
 (('110억이하 공시생략','-','-'),'파싱실패'),                          # 110억 is not 10억
 (('10억이하 공시생략','5','-'),'파싱실패'),                           # numeric cell in the row
 (('10억원이하 아님','생략 불가','-'),'파싱실패'),                     # negated sentence (fin_v2 review)
 (('10억원 이하로','공시하지 아니함','-'),'공시면제'),                 # normal legal omission phrase
 (('10억원 이하에 해당하지 아니하므로','공시생략하지 않음','-'),'파싱실패'),  # fin_v2 review r2 negations
 (('해당되지 않아','생략하지 않음','-'),'파싱실패'),
 (('이하가 아닌 관계로','공시생략 사유 없음','-'),'파싱실패'),
 (('10억이하 공시생략','10억이하 공시생략','10억이하 공시생략'),'공시면제'),  # repeated sentence (대원 form)
 (('소액신용대출잔액이','10억원 이하로','공시하지 않음.'),'공시면제'),       # trailing period (라인 2023)
 (('잔액10억 이하','해당사항 없음','  '),'공시면제'),                       # 센트럴 2023-24
 (('해당사항없음(10억이하)','14','  '),'공시면제'),                        # 엠에스 2024: _B is the prior year
 (('해당사항없음(10억초과)','14','  '),'파싱실패'),                        # other condition is not the omission rule
 (('해당사항없음','14','  '),'파싱실패'),                                  # no condition printed
 (('-','-','-'),'면제추정'),
 (('  ','  ','  '),'면제추정'),
])
def test_small_loan_amount_exemption_rule(tmp_path,amount,expect):
 assert cells_of_first_bank(mutated(tmp_path,small_loan(amount)))['sb_small_loan_amount']['status']==expect

def test_ditto_only_under_printed_exemption(tmp_path):
 ok=cells_of_first_bank(mutated(tmp_path/'a',small_loan(('잔액 10억원','이하로 공시','생략'),('〃','〃','〃'))))
 assert ok['sb_small_loan_delinquency']['status']=='공시면제'
 bad=cells_of_first_bank(mutated(tmp_path/'b',small_loan(('120','110','10'),('〃','〃','〃'))))
 assert bad['sb_small_loan_amount']['value']==120 and bad['sb_small_loan_delinquency']['status']=='파싱실패'

def test_numeric_delinquency_under_exempt_amount_kept(tmp_path):
 c=cells_of_first_bank(mutated(tmp_path,small_loan(('10억이하 공시생략','-','-'),('3.1','2.0','1.1'))))
 assert c['sb_small_loan_amount']['status']=='공시면제' and c['sb_small_loan_delinquency']['value']==3.1

def test_delinquency_exemption_rejected_when_amount_numeric(tmp_path):
 # fin_v2 review HIGH: balance 904억 (>10억) with an exemption phrase only on the delinquency row
 c=cells_of_first_bank(mutated(tmp_path,small_loan(('904','880','24'),('10억이하 공시생략','-','-'))))
 assert c['sb_small_loan_amount']['value']==904 and c['sb_small_loan_delinquency']['status']=='파싱실패'

@pytest.mark.parametrize('key,sector',[('asset_classification','저축은행'),('asset_classification','카드'),
 ('debt_issuance','저축은행'),('bond_outstanding','저축은행'),('borrowings_note','저축은행')])
def test_review2_widened_scope(key,sector):
 assert mf.cell(key,SPEC,sector,None,source_loaded=True)['status']=='미공시'

def test_missing_section_in_loaded_record_is_undisclosed(tmp_path):
 def edit(banks):del banks[0]['latest']['etc']
 c=cells_of_first_bank(mutated(tmp_path,edit))
 assert c['sb_bis_ratio']['status']=='미공시' and c['sb_small_loan_amount']['status']=='미공시' and c['sb_staff_total']['status']=='관측'

def test_missing_latest_record_is_not_collected(tmp_path):
 def edit(banks):banks[0]['latest']=None
 assert cells_of_first_bank(mutated(tmp_path,edit))['sb_staff_total']['status']=='출처없음'

def test_ledger_has_no_presumed_values():
 import csv
 rows=list(csv.DictReader(open(ROOT/'persona1_ledger_v2.csv',encoding='utf-8-sig')))
 assert len(rows)==38*101 and {r['status'] for r in rows}=={'출처없음','해당없음'}
 sb=[r for r in rows if r['업권']=='저축은행' and r['key'] in ('bonds','borrowings')];assert sb and all(r['status']=='출처없음' for r in sb)
