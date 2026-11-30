import copy,json,pathlib,unittest
from unittest.mock import patch
from primary_debt_notes_v18 import scan_notes,load_source,cells
RAW=pathlib.Path(__file__).resolve().parent/'data/sample49_raw'
class NoteTests(unittest.TestCase):
 def test_direct_formula_zero_preserves_observation(self):
  r=scan_notes(RAW,'00125725');p=r['verified_total_proofs'];self.assertEqual(len(p),2);self.assertEqual([x['amount_KRW'] for x in p],[0,0]);self.assertEqual(p[0]['gross_debt_cell']['text'],'-');self.assertEqual(p[0]['source_value_kind'],'identity_derived_total');self.assertTrue(p[0]['archive_verified'])
 def test_explicit_lease_excluded_total(self):
  r=scan_notes(RAW,'00300405');p=r['verified_total_proofs'];self.assertEqual(len(p),1);self.assertEqual(p[0]['amount_KRW'],16800000000);self.assertEqual(p[0]['precision_KRW'],1)
 def altered(self,cc,old,new):
  b=load_source(RAW,cc,2024);b['source']=b['source'].replace(old,new)
  with patch('primary_debt_notes_v18.load_source',return_value=b):return scan_notes(RAW,cc)
 def test_wrong_formula_not_solved(self):
  r=self.altered('00125725','순차입금(D-C)','순차입금(D+C)');self.assertFalse(r['verified_total_proofs'])
 def test_lease_in_gross_definition_rejected(self):
  r=self.altered('00125725','금융부채(차입금+전환사채)(D)','금융부채(차입금+전환사채+리스)(D)');self.assertFalse(r['verified_total_proofs'])
 def test_cash_reference_wrong_not_solved(self):
  r=self.altered('00125725','현금 및 현금성자산(C)','현금 및 현금성자산(E)');self.assertFalse(r['verified_total_proofs'])
 def test_no_forced_zero_if_net_cash_not_equal(self):
  r=self.altered('00125725','(21,734,642,915)','(21,734,642,914)');p=r['verified_total_proofs'];self.assertFalse(any(x['fiscal_year']==2024 for x in p))
 def test_explicit_broad_scope_total_not_used(self):
  r=self.altered('00300405','총차입금(재무상태표의 유동ㆍ비유동차입금 포함)','총차입금(재무상태표의 유동ㆍ비유동차입금 및 리스 포함)');self.assertFalse(r['verified_total_proofs'])
 def test_rounded_note_precision_retained(self):
  r=scan_notes(RAW,'01168383');p=r['category_total_candidates'][0];self.assertEqual(p['precision_KRW'],1000);self.assertEqual(p['amount_KRW'],174413888000);self.assertFalse(p['eligible_for_promotion'])
 def test_nested_note6_does_not_close_OFS_scope(self):
  r=scan_notes(RAW,'01090471');self.assertTrue(r['category_total_candidates']);self.assertEqual(r['category_total_candidates'][0]['amount_KRW'],3120206947)
 def test_derivative_and_lease_excluded(self):
  r=scan_notes(RAW,'01168383');labs=' '.join(x['label'] for x in r['category_total_candidates'][0]['debt_rows']);self.assertNotIn('파생',labs);self.assertNotIn('리스',labs)
 def test_narrative_not_automatically_numeric_zero(self):
  r=scan_notes(RAW,'01414422');self.assertTrue(r['absence_narratives']);self.assertFalse(r['verified_total_proofs']);self.assertTrue(r['absence_narratives'][0]['numeric_total_not_automatically_promoted'])
 def test_group_tag_not_counted_as_table(self):self.assertFalse(cells('<TABLE-GROUP ACLASS="x"></TABLE-GROUP>'))
if __name__=='__main__':unittest.main()
