"""Orca/Kimi 독립검토의 교차 단위·출처·SCE 반례."""
import re
import tempfile
import unittest
from account_filter import find_rows
import test_audit_regressions as audit
from test_audit_regressions import row

class ExternalMetadata(unittest.TestCase):
    def rejected(self, rows, expected_reason):
        with tempfile.TemporaryDirectory() as tmp:
            proc,base=audit.BuildAudit().build(tmp, {'00000001_2024_OFS.json':rows})
            self.assertNotEqual(proc.returncode,0)
            self.assertIn('메타데이터 불일치',proc.stderr)
            self.assertIn(expected_reason,proc.stderr)
            self.assertNotIn('DB_CREATION_BLOCKED',proc.stderr)
            self.assertFalse((base/'out/fs_long.csv').exists())
    def test_currency_mixture(self):
        self.rejected([row('BS','단기차입금',100,currency='KRW'),row('BS','장기차입금',100,currency='USD')],"currency='USD'")
    def test_all_foreign_currency(self):
        self.rejected([row('IS','매출액',100,currency='USD')],"currency='USD'")
    def test_fs_div_mismatch(self):
        self.rejected([row('IS','매출액',100,fs_div='CFS')],"fs_div='CFS'")
    def test_receipt_mismatch(self):
        self.rejected([row('BS','자산총계',100,rcept_no='A'),row('IS','매출액',100,rcept_no='B')],'접수번호가 여러 개입니다')
    def test_partial_receipt_metadata(self):
        self.rejected([row('BS','자산총계',100,rcept_no='A'),row('IS','매출액',100)],'일부 행의 접수번호가 없습니다')
    def test_quarantine_records_rejection_without_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc,base=audit.BuildAudit().build(tmp,{
                '00000001_2024_OFS.json':[row('IS','매출액',100,currency='USD')],
                '00000002_2024_OFS.json':[row('IS','매출액',200,currency='KRW')]},
                extra=('--quarantine-invalid-reports',))
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual({r['corp_code'] for r in audit.csv_rows(base,'fs_wide')},{'00000002'})
            self.assertEqual({r['corp_code'] for r in audit.csv_rows(base,'fs_long')},{'00000002'})
            rejected=[r for r in audit.csv_rows(base,'fs_report_status') if r['corp_code']=='00000001']
            self.assertEqual(len(rejected),1)
            self.assertEqual(rejected[0]['status'],'metadata_rejected');self.assertIn('USD',rejected[0]['message'])
    def test_sce_total_member_and_component(self):
        m={'표':'SCE','여러줄처리':'first','_ids':set(),'_syn':set(),
           '_pat':re.compile('자본금'),'_exc':None,'_must':None}
        total={'sj_div':'SCE','account_detail':'자본 [member]','account_nm':'자본금','account_id':'','_n':'자본금'}
        component={**total,'account_detail':'보통주자본금 [member]'}
        got,_=find_rows([component,total],m)
        self.assertEqual(got,[total])
    def test_missing_state_keeps_selected_first_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc,base=audit.BuildAudit().build(tmp,{
                '00000001_2023_OFS.json':[row('BS','자산총계',100,rcept_no='20240301000123')],
                '00000001_2024_OFS.json':[row('BS','단기차입금',100,None,rcept_no='20250301000123')]},
                extra=('--value-source','first'))
            self.assertEqual(proc.returncode,0,proc.stderr)
            selected=next(r for r in audit.csv_rows(base,'fs_wide') if r['값연도']=='2023')
            self.assertEqual((selected['total_borrowings'],selected['total_borrowings_상태'],int(selected['total_borrowings_출처보고서']),selected['total_borrowings_출처접수번호']),
                             ('','차입금 줄 없음',2023,'20240301000123'))
