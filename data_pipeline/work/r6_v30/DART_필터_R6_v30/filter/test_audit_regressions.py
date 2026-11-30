"""Partial totals and source selection through the authorized CSV extraction CLI.

DB persistence remains unverified while writes are blocked. Pure schema checks
preserve identifier/numeric typing coverage without opening a database.
"""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from account_filter import filter_statement
from build_nonfin import employee_rows, num
from storage_v16 import schema

ROOT = Path(__file__).resolve().parent


def csv_rows(base, name):
    with (base / 'out' / (name + '.csv')).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def assert_no_database_files(case, base):
    case.assertEqual([p for p in base.rglob('*') if p.suffix.lower() in ('.db', '.sqlite', '.sqlite3', '.duckdb')], [])


def row(sj, name, amount, previous=None, **kw):
    return dict(sj_div=sj, account_nm=name, thstrm_amount=amount,
                frmtrm_amount=previous, ord='1', **kw)


def cur(rows, lag=0):
    out, _ = filter_statement({'status': '000', 'list': rows})
    return {r['key']: r for r in out if r['기간차'] == lag}


class PartialValues(unittest.TestCase):
    def test_debt_one_bucket_blank_does_not_become_total(self):
        data = cur([row('BS', '단기차입금', 100), row('BS', '장기차입금', '-')])
        self.assertIsNone(data['total_borrowings']['값'])
        self.assertEqual(data['total_borrowings']['추출부분합'], 100)
        self.assertIn('미확인', data['total_borrowings']['상태'])

    def test_debt_two_rows_in_one_bucket_blank_is_not_total(self):
        data = cur([row('BS', '단기차입금(A은행)', 100), row('BS', '단기차입금(B은행)', None)])
        self.assertIsNone(data['st_borrowings']['값'])
        self.assertIsNone(data['total_borrowings']['값'])
        self.assertEqual(data['total_borrowings']['추출부분합'], 100)

    def test_explicit_zero_is_confirmed(self):
        data = cur([row('BS', '단기차입금', 0), row('BS', '장기차입금', 0)])
        self.assertEqual(data['total_borrowings']['값'], 0)
        self.assertEqual(data['st_borrowings']['원값'], '0')

    def test_conflicting_debt_subtotal_is_quarantined(self):
        data = cur([row('BS', '차입금', 100), row('BS', '단기차입금', 60)])
        self.assertIsNone(data['total_borrowings']['값'])
        self.assertEqual(data['total_borrowings']['추출부분합'], 160)

    def test_contra_bond_is_not_flagged_as_principal_component(self):
        data = cur([row('BS', '장기차입금(사채포함)총액', 100),
                    row('BS', '교환사채, 총액', 300), row('BS', '교환사채전환권조정', 20)])
        self.assertEqual(data['bonds']['값'], 280)
        self.assertEqual(data['total_borrowings']['값'], 380)

    def test_capital_stock_total_and_details_count_once(self):
        data = cur([row('BS', '자본금', 1000), row('BS', '보통주자본금', 800), row('BS', '우선주자본금', 200)])
        self.assertEqual(data['capital_stock']['값'], 1000)

    def test_receivable_trade_and_other_scopes_are_kept_separate(self):
        data = cur([row('BS', '매출채권및기타채권', 100), row('BS', '매출채권', 70)])
        # v17: combined100 and puretrade70 have different meanings, not an uncertain170 sum.
        self.assertEqual(data['receivables']['값'], 70)
        self.assertEqual(data['trade_and_other_receivables']['값'], 100)

    def test_sga_blank_component_is_not_complete(self):
        data = cur([row('IS', '판매비', 100), row('IS', '관리비', None)])
        self.assertIsNone(data['sga']['값'])
        self.assertEqual(data['sga']['추출부분합'], 100)

    def test_first_account_period_uses_cis_if_is_blank(self):
        rows = [row('IS', '매출액', 100, None), row('CIS', '매출액', 100, 80)]
        self.assertEqual(cur(rows, 1)['revenue']['값'], 80)

    def test_standard_code_blank_can_fallback_to_synonym(self):
        rows = [row('BS', '총자산', None, account_id='ifrs-full_Assets'), row('BS', '자산총계', 100)]
        self.assertEqual(cur(rows)['assets']['값'], 100)

    def test_nonfinite_nonfin_values_are_missing(self):
        for value in ('NaN', 'inf', '-Infinity'):
            self.assertIsNone(num(value))

    def test_employee_partial_sum_is_not_confirmed(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'emp'; folder.mkdir()
            data = {'status': '000', 'list': [dict(fo_bbm='생산', sexdstn='남', sm='50'),
                                             dict(fo_bbm='관리', sexdstn='여', sm='-')]}
            (folder / '00000001_2025.json').write_text(json.dumps(data))
            result = employee_rows(Path(tmp), 2025, {})[0]
            self.assertIsNone(result['emp_total'])
            self.assertEqual(result['emp_total_부분합'], 50)


class BuildAudit(unittest.TestCase):
    def build(self, tmp, rows, extra=()):
        base = Path(tmp); raw = base / 'raw'; raw.mkdir()
        for name, payload in rows.items():
            (raw / name).write_text(json.dumps({'status': '000', 'list': payload}))
        cmd = [sys.executable, str(ROOT / 'build_db.py'), '--raw', str(raw), '--out', str(base / 'out'),
               *extra]
        result = subprocess.run(cmd, capture_output=True, text=True)
        assert_no_database_files(self, base)
        return result, base

    def test_wide_selected_status_and_receipt_match_selected_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, base = self.build(tmp, {
                '00000001_2024_OFS.json': [row('IS', '매출액', 100, rcept_no='20250301000123')],
                '00000001_2025_OFS.json': [row('IS', '매출액', 120, 110, rcept_no='20260301000123')]})
            self.assertEqual(proc.returncode, 0, proc.stderr)
            selected = next(r for r in csv_rows(base, 'fs_wide') if r['값연도'] == '2024')
            self.assertEqual((int(selected['revenue']), selected['revenue_상태'], selected['revenue_출처접수번호']),
                             (110, '확보', '20260301000123'))
            meta = csv_rows(base, 'fs_build_metadata')[0]
            self.assertEqual((meta['value_source'], meta['archive_verified']), ('latest', 'false'))

    def test_first_selects_earliest_nonmissing_and_keeps_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, base = self.build(tmp, {
                '00000001_2024_OFS.json': [row('IS', '매출액', 100, rcept_no='20250301000123')],
                '00000001_2025_OFS.json': [row('IS', '매출액', 120, 110, rcept_no='20260301000123')]}, extra=('--value-source', 'first'))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            selected = next(r for r in csv_rows(base, 'fs_wide') if r['값연도'] == '2024')
            self.assertEqual((int(selected['revenue']), int(selected['revenue_출처보고서']), selected['revenue_출처접수번호']),
                             (100, 2024, '20250301000123'))

    def test_ofs_and_cfs_are_not_mixed(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, base = self.build(tmp, {
                '00000001_2025_OFS.json': [row('IS', '매출액', 100), row('CF', '영업활동현금흐름', 50)],
                '00000001_2025_CFS.json': [row('IS', '매출액', 200)]})
            self.assertEqual(proc.returncode, 0, proc.stderr)
            selected = next(r for r in csv_rows(base, 'fs_wide_pref') if r['값연도'] == '2025')
            self.assertEqual((selected['fs_div_used'], int(selected['revenue']), selected['ocf']), ('CFS', 200, ''))
            scopes = {r['fs_div']: r for r in csv_rows(base, 'fs_wide') if r['값연도'] == '2025'}
            self.assertEqual(set(scopes), {'OFS', 'CFS'})
            self.assertEqual(int(scopes['OFS']['ocf']), 50)
            self.assertEqual(scopes['CFS']['ocf'], '')

    def test_response_year_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, base = self.build(tmp, {'00000001_2025_OFS.json': [row('BS', '자산총계', 100, bsns_year='2024')]})
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('메타데이터 불일치', proc.stderr)
            self.assertIn("bsns_year='2024'", proc.stderr)
            self.assertFalse((base / 'out' / 'fs_long.csv').exists())

    def test_borrow_zero_option_is_explicitly_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, base = self.build(tmp, {'00000001_2025_OFS.json': [row('BS', '단기차입금', 100), row('BS', '장기차입금', None)]}, extra=('--borrow-zero',))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('--borrow-zero is disabled', proc.stderr)
            self.assertFalse((base / 'audit.sqlite').exists())
            self.assertFalse((base / 'out').exists())

    def test_csv_and_schema_preserve_leading_zero_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, base = self.build(tmp, {'00000001_2025_OFS.json': [row('BS', '자산총계', 100, rcept_no='00123456789012')]})
            self.assertEqual(proc.returncode, 0, proc.stderr)
            rows = csv_rows(base, 'fs_long')
            self.assertEqual({(r['corp_code'], r['rcept_no']) for r in rows}, {('00000001', '00123456789012')})
            types = schema(list(rows[0]), rows, numeric_columns={'값'})
            self.assertEqual((types['corp_code'], types['rcept_no'], types['값']), ('VARCHAR', 'VARCHAR', 'BIGINT'))


if __name__ == '__main__':
    unittest.main()
