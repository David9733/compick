import copy,re,unittest,hashlib
from primary_debt_absence_v18 import prove,prove_loaded
from primary_debt_notes_v18 import load_source
from pathlib import Path
RAW=Path(__file__).resolve().parent/'data/sample49_raw'
class AbsenceTests(unittest.TestCase):
 def setUp(self):self.bundle=load_source(RAW,'01414422',2024)
 def result(self):return prove_loaded(self.bundle)
 def replace(self,a,b):
  self.assertTrue(a in self.bundle['source'],'Fixture token absent')
  self.bundle['source']=self.bundle['source'].replace(a,b);self.bundle['source_sha256']=hashlib.sha256(self.bundle['source'].encode()).hexdigest()
 def stock(self,code,text):
  pattern=r'(<TE\b[^>]*ACODE="'+re.escape(code)+r'"[^>]*>)[\s\S]*?(</TE>)';self.bundle['source'],n=re.subn(pattern,lambda m:m[1]+text+m[2],self.bundle['source'],count=1);self.assertEqual(n,1);self.bundle['source_sha256']=hashlib.sha256(self.bundle['source'].encode()).hexdigest()
 def test_actual_company_wide_absence_and_five_security_stocks(self):
  r=self.result();self.assertEqual(r['status'],'verified_explicit_company_wide_absence');self.assertEqual(r['amount_KRW'],0);self.assertEqual(len(r['security_stock_proofs']),5);self.assertTrue(r['raw_API_values_unchanged']);self.assertTrue(r['raw_document_cells_unchanged'])
 def test_no_absent_tag_zero_for_other_company(self):self.assertFalse(prove(RAW,'00364467')['eligible_for_promotion'])
 def test_cannot_replace_company_with_subsidiary_claim(self):
  self.replace('당사는 당기말 현재 차입금은 없으며','연결회사는 당기말 현재 차입금은 없으며');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_long_term_only_statement_insufficient(self):
  self.replace('당사는 당기말 현재 차입금은 없으며','당사는 당기말 현재 장기차입금은 없으며');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_collateral_only_statement_insufficient(self):
  self.replace('당사는 당기말 현재 차입금은 없으며','당사는 당기말 현재 담보제공 차입금은 없으며');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_qualified_absence_rejected(self):
  self.replace('차입금은 없으며, 고정이자율','차입금은 없으며, 다만 일부를 제외하고 고정이자율');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_current_period_not_previous(self):
  self.replace('당사는 당기말 현재 차입금은 없으며','당사는 전기말 현재 차입금은 없으며');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_stock_positive_blocks(self):
  self.stock('BSS_CNC_DATT','1');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_stock_blank_is_not_nil(self):
  self.stock('BSS_CNC_DATT','');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_stock_negative_blocks(self):
  self.stock('BSS_CNC_DATT','-1');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_stock_date_mismatch_blocks(self):
  self.replace('AUNIT="BASE_DT" AUNITVALUE="20241231"','AUNIT="BASE_DT" AUNITVALUE="20231231"');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_rounded_security_stock_not_exact_zero(self):
  self.replace('AUNIT="WON" AUNITVALUE="1"','AUNIT="WON" AUNITVALUE="1000"');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_missing_corporate_stock_group_blocks(self):
  self.replace('ACLASS="SUB_CNC"','ACLASS="MISSING_CNC"');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_missing_total_stock_concept_blocks(self):
  self.replace('ACODE="BSS_CNC_DATT"','ACODE="UNKNOWN"');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_source_positive_API_blank_conflict_blocks(self):
  r=next(r for r in self.bundle['api']['list'] if r.get('account_nm')=='단기리스부채');r['account_nm']='차입금및리스부채';r['thstrm_amount']='';self.replace('단기리스부채','차입금및리스부채');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_combined_loan_lease_nonzero_scope_blocks(self):
  r=next(r for r in self.bundle['api']['list'] if r.get('account_nm')=='단기리스부채');r['account_nm']='차입금및리스부채';self.replace('단기리스부채','차입금및리스부채');self.assertFalse(self.result()['eligible_for_promotion'])
 def test_primary_scope_cannot_be_hidden_by_API_order(self):
  r=next(r for r in self.bundle['api']['list'] if r.get('account_nm')=='단기리스부채');r['account_nm']='차입금및리스부채';r['ord']='-100';self.replace('단기리스부채','차입금및리스부채');x=self.result();self.assertFalse(x['eligible_for_promotion']);self.assertEqual(x['reason'],'nonzero_primary_BS_debt_contradicts_company_absence_claim')
 def test_unauthenticated_source_blocks(self):
  self.bundle['archive_verified']=False;self.assertFalse(self.result()['eligible_for_promotion'])
 def test_source_hash_mismatch_blocks(self):
  self.bundle['source']+=' ';self.assertFalse(self.result()['eligible_for_promotion'])
 def test_nonzero_API_borrowing_blocks(self):
  r=next(r for r in self.bundle['api']['list'] if r.get('account_nm')=='단기리스부채');r['account_nm']='단기차입금';r['account_id']='ifrs-full_ShorttermBorrowings';self.assertFalse(self.result()['eligible_for_promotion'])
 def test_nonzero_negative_API_borrowing_blocks(self):
  r=next(r for r in self.bundle['api']['list'] if r.get('account_nm')=='단기리스부채');r['account_nm']='단기차입금';r['account_id']='ifrs-full_ShorttermBorrowings';r['thstrm_amount']='-1';self.assertFalse(self.result()['eligible_for_promotion'])
if __name__=='__main__':unittest.main()


def test_actual_proof_is_json_stable_for_source_replay():
 import json
 proof=prove(RAW,"01414422",2024)
 assert proof==json.loads(json.dumps(proof,ensure_ascii=False))
