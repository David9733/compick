import copy,json,pathlib,tempfile,unittest
from primary_debt_zero_v18 import verify,debt_label
ROOT=pathlib.Path(__file__).resolve().parent/'data/sample49_raw'
class ZeroProofTests(unittest.TestCase):
 def setUp(self):
  self.rows=json.loads((ROOT/'fs/00144252_2024_OFS.json').read_text())['list'];self.rc=self.rows[0]['rcept_no'];self.path=ROOT/'document'/self.rc/f'{self.rc}.xml'
 def test_real_zero_preserves_raw(self):
  before=copy.deepcopy(self.rows);r=verify(self.rows,self.path);self.assertEqual(r['status'],'verified');self.assertEqual(self.rows,before);p=r['proofs'][0];self.assertEqual(p['derived_value'],0);self.assertEqual(p['raw_api_value'],'');self.assertEqual(p['fiscal_year'],2024)
 def test_wrong_scope_rejected(self):self.assertNotEqual(verify(self.rows,self.path,'CFS')['status'],'verified')
 def test_company_mismatch_rejected(self):
  for r in self.rows:r['corp_code']='00139083'
  self.assertEqual(verify(self.rows,self.path)['reason'],'source_company')
 def test_receipt_mismatch_rejected(self):
  for r in self.rows:r['rcept_no']='20250320001553'
  self.assertEqual(verify(self.rows,self.path)['reason'],'receipt_filename')
 def test_report_code_mismatch(self):
  self.rows[0]['reprt_code']='11012';self.assertNotEqual(verify(self.rows,self.path)['status'],'verified')
 def test_whole_bs_amount_mismatch(self):
  next(r for r in self.rows if r.get('account_id')=='ifrs-full_CashAndCashEquivalents')['thstrm_amount']='1'
  self.assertNotEqual(verify(self.rows,self.path)['status'],'verified')
 def test_duplicate_row_rejected(self):
  self.rows.append(copy.deepcopy(next(r for r in self.rows if r['sj_div']=='BS')));self.assertNotEqual(verify(self.rows,self.path)['status'],'verified')
 def with_source(self,text,rows=None):
  with tempfile.TemporaryDirectory() as tmp:
   p=pathlib.Path(tmp)/f'{self.rc}.xml';p.write_text(text);return verify(rows or self.rows,p,require_archive=False)
 def test_unit_mismatch_rejected(self):
  self.assertNotEqual(self.with_source(self.path.read_text().replace('단위 : 원','단위 : 천원'))['status'],'verified')
 def test_unknown_nondebt_zero_not_inferred(self):
  rows=copy.deepcopy(self.rows)
  for r in rows:
   if r.get('account_id')=='dart_LongTermBorrowingsGross':r['account_nm']='기타비유동부채'
  x=self.with_source(self.path.read_text().replace('장기차입금','기타비유동부채'),rows);self.assertNotEqual(x['status'],'verified')
 def test_contra_labels_are_not_nonnegative(self):
  for s in ('사채발행차금','사채전환조정','차입금평가조정','사채할인발행차금'):
   self.assertFalse(debt_label(s,'dart_LongTermBorrowingsGross'))
 def test_custom_contra_id_is_not_nonnegative(self):self.assertFalse(debt_label('장기차입금','entity00144252_Contra'))
 def test_not_annual_source_rejected(self):self.assertEqual(self.with_source(self.path.read_text().replace('<DOCUMENT-NAME ACODE="11011">','<DOCUMENT-NAME ACODE="11012">'))['reason'],'source_not_annual_report')
 def test_cover_period_mismatch_rejected(self):self.assertNotEqual(self.with_source(self.path.read_text().replace('AUNITVALUE="20240101"','AUNITVALUE="20240401"'))['status'],'verified')
 def test_missing_archive_provenance_rejected(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=pathlib.Path(tmp)/f'{self.rc}.xml';p.write_bytes(self.path.read_bytes());self.assertEqual(verify(self.rows,p)['reason'],'archive_request_provenance_unavailable')
 def test_missing_tag_is_not_zero(self):
  rows=[r for r in self.rows if r.get('account_id')!='dart_LongTermBorrowingsGross'];self.assertNotEqual(verify(rows,self.path)['status'],'verified')
if __name__=='__main__':unittest.main()
