"""재현한 오류와 과잉 중복제거 방지를 검증. Python 표준 라이브러리만 필요.

출처: Downloads/DART_계정필터_v2 수정본의 test_filter_regressions.py (17건, md5 4a93de2b…)
v4에서 바꾼 곳 (주석 'v4:'로 표시)
  - 장기종업원급여부채는 순확정급여에 넣지 않음 → 기대값 70 → None
  - SQLite가 숫자를 숫자로 저장 → ('120.0','2025','2024') → (120, 2025, 2024)
  - 표준 계정 45개(v3 자본변동표 3개 추가) → 출처보고서 열 42 → 45
  - 사채 차감 계정(전환권조정 등)은 무시하지 않고 사채에서 뺌 → 300/850 → 280/830
아래 KimiCounterexamples는 Kimi 검수(verification/kimi_review.txt) 반례를 옮긴 것. 금액은 모두 가상.
"""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from account_filter import filter_statement, unmatched_candidates

ROOT = Path(__file__).resolve().parent


def row(sj, name, amount, order=1, previous=None):
    return dict(sj_div=sj, account_nm=name, thstrm_amount=amount,
                frmtrm_amount=previous, ord=str(order))


def current(rows, lag=0):
    result, _ = filter_statement({'status': '000', 'list': rows})
    return {r['key']: r for r in result if r['기간차'] == lag}


class FilterRegressions(unittest.TestCase):
    def test_two_line_subtotal_and_mixed_signs(self):
        for parent, child in ((60, 60), (-60, 60), (60, -60), (-60, -60)):
            with self.subTest(parent=parent, child=child):
                data = current([row('CF', '유형자산의 취득', parent), row('CF', '기계장치의 취득', child)])
                self.assertEqual(data['capex']['값'], 60)
                self.assertIn('중복제거', data['capex']['매칭방식'])

    def test_nested_subtotals_independent_of_row_order(self):
        rows = [row('CF', '유형자산의 취득', 100), row('CF', '기계장치의 취득', 60),
                row('CF', '건물의 취득', 40), row('CF', '건물의 취득(국내)', 25), row('CF', '건물의 취득(해외)', 15)]
        self.assertEqual(current(rows)['capex']['값'], 100)
        self.assertEqual(current(list(reversed(rows)))['capex']['값'], 100)

    def test_equal_siblings_are_not_subtotals(self):
        data = current([row('CF', '기계장치의 취득', 60), row('CF', '건물의 취득', 40), row('CF', '토지의 취득', 20)])
        self.assertEqual(data['capex']['값'], 120)

    def test_identical_amounts_in_two_siblings_are_kept(self):
        self.assertEqual(current([row('CF', '건물의 취득', 60), row('CF', '토지의 취득', 60)])['capex']['값'], 120)

    def test_incomplete_or_conflicting_components_are_preserved(self):
        data = current([row('CF', '유형자산의 취득', 100), row('CF', '기계장치의 취득', 60)])
        self.assertIsNone(data['capex']['값'])  # 불확실한 중복합을 확정값으로 사용 금지
        self.assertEqual(data['capex']['추출부분합'], 160)
        self.assertIn('검토필요', data['capex']['매칭방식'])

    def test_zero_total_does_not_erase_nonzero_component(self):
        self.assertEqual(current([row('CF', '유형자산의 취득', 0), row('CF', '건물의 취득', 40)])['capex']['값'], 40)

    def test_missing_total_keeps_component(self):
        data = current([row('CF', '유형자산의 취득', None), row('CF', '건물의 취득', 40)])['capex']
        self.assertIsNone(data['값'])
        self.assertEqual(data['추출부분합'], 40)

    def test_subtotals_checked_for_each_period(self):
        rows = [row('CF', '유형자산의 취득', -60, previous=90),
                row('CF', '건물의 취득', 40, previous=-50), row('CF', '토지의 취득', 20, previous=-40)]
        self.assertEqual(current(rows)['capex']['값'], 60)
        self.assertEqual(current(rows, 1)['capex']['값'], 90)
        self.assertIsNone(current(rows, 2)['capex']['값'])

    def test_cross_bucket_debt_subtotal(self):
        data = current([row('BS', '유동부채', 100, 1),
                        row('BS', '단기차입금 및 유동성장기차입금', 100, 2),
                        row('BS', '단기차입금', 60, 3), row('BS', '유동성장기차입금', 40, 4)])
        self.assertEqual(data['total_borrowings']['값'], 100)
        self.assertEqual(data['st_borrowings']['값'], 60)
        self.assertEqual(data['current_ltd']['값'], 40)

    def test_missing_debt_location_still_preserves_total(self):
        data = current([row('BS', '차입금', 100)])
        self.assertIsNone(data['st_borrowings']['값'])
        self.assertIsNone(data['lt_borrowings']['값'])
        self.assertEqual(data['combined_borrowings']['값'], 100)
        self.assertEqual(data['total_borrowings']['값'], 100)

    def test_named_borrowing_without_section_is_retained(self):
        data = current([row('BS', '장기차입금', 100), row('BS', '단기차입금', 30)])
        self.assertEqual(data['lt_borrowings']['값'], 100)
        self.assertEqual(data['st_borrowings']['값'], 30)
        self.assertEqual(data['total_borrowings']['값'], 130)

    def test_debt_subtotal_does_not_cross_maturity_sections(self):
        data = current([row('BS', '유동부채', 100, 1), row('BS', '차입금', 100, 2),
                        row('BS', '비유동부채', 100, 3), row('BS', '장기차입금', 100, 4)])
        self.assertEqual(data['total_borrowings']['값'], 200)

    def test_miscellaneous_loans_are_not_a_total_of_other_loans(self):
        data = current([row('BS', '기타차입금', 100), row('BS', '단기차입금', 60), row('BS', '장기차입금', 40)])
        self.assertEqual(data['total_borrowings']['값'], 200)

    def test_sga_does_not_sum_is_and_cis(self):
        data = current([row(sj, name, amount) for sj in ('IS', 'CIS') for name, amount in (('판매비', 100), ('관리비', 50))])
        self.assertEqual(data['sga']['값'], 150)
        self.assertEqual(data['sga']['행수'], 2)

    def test_sga_uses_cis_when_is_period_is_blank(self):
        rows = [row('IS', '판매비', 100), row('IS', '관리비', 50),
                row('CIS', '판매비', 100, previous=80), row('CIS', '관리비', 50, previous=40)]
        self.assertEqual(current(rows, 1)['sga']['값'], 120)

    def test_disposal_and_lease_subtotals(self):
        data = current([row('CF', '유형자산의 처분', -60), row('CF', '건물의 처분', 40), row('CF', '토지의 처분', 20),
                        row('BS', '리스부채', 50), row('BS', '유동리스부채', 20), row('BS', '비유동리스부채', 30)])
        self.assertEqual(data['ppe_disposal']['값'], 60)
        self.assertEqual(data['lease_liab']['값'], 50)

    def test_unmatched_synonyms_and_contra_bond_exclusion(self):
        rows = [
            row('BS', '비유동성장기사채', 300),
            row('BS', '교환사채전환권조정', 20),
            row('BS', '비유동차입금의 유동성 대체 부분', 150),
            row('BS', '비유동 금융기관 차입금(사채 제외)', 400),
            row('BS', '장기종업원급여부채', 70),
            row('IS', '판매 및 일반관리비', 90),
            row('CF', '배당금수취(영업)', 10),
        ]
        payload = {'status': '000', 'list': rows}
        out, _ = filter_statement(payload)
        cur = {r['key']: r for r in out if r['기간차'] == 0}
        # v4: 교환사채전환권조정은 사채 차감 계정 → 빼서 장부금액으로 (원본 기대: 무시하고 300 / 850)
        self.assertEqual(cur['bonds']['값'], 280)
        self.assertEqual(cur['current_ltd']['값'], 150)
        self.assertEqual(cur['lt_borrowings']['값'], 400)
        self.assertIsNone(cur['combined_borrowings']['값'])
        self.assertEqual(cur['total_borrowings']['값'], 830)
        # v4: 장기종업원급여부채는 퇴직급여(순확정급여)가 아님 → 넣지 않음 (원본 기대값 70)
        self.assertIsNone(cur['net_db_liab']['값'])
        self.assertEqual(cur['sga']['값'], 90)
        unm = unmatched_candidates(payload, out)
        self.assertEqual(unm, [])


class KimiCounterexamples(unittest.TestCase):
    def test_b2_operating_expense_company_sga_not_applicable(self):
        data = current([row('IS', '매출액', 1000), row('IS', '영업비용', 900)])
        self.assertEqual(data['sga']['상태'], '해당없음(영업비용 방식)')

    def test_b3_bank_breakdown_not_double_counted(self):
        data = current([row('BS', '유동부채', 100, 1), row('BS', '단기차입금', 100, 2),
                        row('BS', '단기차입금(A은행)', 60, 3), row('BS', '단기차입금(B은행)', 40, 4)])
        self.assertEqual(data['total_borrowings']['값'], 100)

    def test_b4_capex_excludes_prepayment(self):
        data = current([row('CF', '유형자산의 취득', 100), row('CF', '유형자산의 취득선급금(증가)', 70)])
        self.assertEqual(data['capex']['값'], 100)

    def test_b5_kgaap_receivable_payable_names(self):
        data = current([row('BS', '외상매출금', 50), row('BS', '외상매입금', 30)])
        self.assertEqual(data['receivables']['값'], 50)
        self.assertEqual(data['payables']['값'], 30)

    def test_b6_unmatched_discontinued_is_not_hidden(self):
        data = current([row('IS', '법인세비용차감전순이익', 100), row('IS', '법인세비용', 20),
                        row('IS', '중단영업으로부터의 손익', 5), row('IS', '당기순이익', 85)])
        self.assertNotEqual(data['discontinued']['상태'], '해당없음(중단영업 없음)')

    def test_b6_no_discontinued_line_is_not_applicable(self):
        data = current([row('IS', '법인세비용차감전순이익', 100), row('IS', '법인세비용', 20), row('IS', '당기순이익', 80)])
        self.assertEqual(data['discontinued']['상태'], '해당없음(중단영업 없음)')


class V4RealCaseRegressions(unittest.TestCase):
    """v4 실데이터 대조에서 찾은 경우 (금액은 실제 공시값을 단순화)"""
    def test_net_db_net_line_with_breakdown_not_doubled(self):
        # 미원화학 2025 별도: 확정급여부채 = 확정급여채무 − 사외적립자산
        data = current([row('BS', '확정급여부채', 9753298184), row('BS', '사외적립자산', 56318666),
                        row('BS', '확정급여채무', 9809616850)])
        self.assertEqual(data['net_db_liab']['값'], 9753298184)

    def test_net_db_breakdown_only_gives_net(self):
        data = current([row('BS', '확정급여채무', 100), row('BS', '사외적립자산', 30)])
        self.assertEqual(data['net_db_liab']['값'], 70)

    def test_sce_company_total_line_preferred(self):
        tot = {'account_detail': '별도재무제표 [member]'}
        data = current([{**row('SCE', '자기주식 거래에 따른 증가(감소) 합계', -672138250543), **tot},
                        {**row('SCE', '자기주식의 취득', 672160023343), **tot},
                        {**row('SCE', '자기주식의 처분 및 발행', 21772800), **tot}])
        self.assertEqual(data['sce_treasury']['값'], -672138250543)

    def test_bond_contra_account_reduces_bonds(self):
        data = current([row('BS', '비유동부채', 0, 1), row('BS', '교환사채, 총액', 1776212240, 2),
                        row('BS', '교환사채전환권조정', 195565173, 3)])
        self.assertEqual(data['bonds']['값'], 1776212240 - 195565173)
        self.assertEqual(data['total_borrowings']['값'], 1776212240 - 195565173)

    def test_blank_discontinued_line_is_number_missing_not_not_found(self):
        data = current([row('IS', '중단영업손실', None), row('IS', '당기순이익', 10)])
        self.assertEqual(data['discontinued']['상태'], '숫자없음')


class V5FreshSampleFindings(unittest.TestCase):
    """v4 새 표본 시험(2024, 처음 보는 49개사)에서 나온 경고 오탐 (금액은 실제 공시값)"""
    def test_current_and_noncurrent_lease_not_flagged(self):
        d = current([row('BS', '유동부채', 0, 1), row('BS', '유동성리스부채', 943971275, 2),
                     row('BS', '비유동부채', 0, 3), row('BS', '리스부채', 1518383718, 4)])
        self.assertEqual(d['lease_liab']['값'], 943971275 + 1518383718)
        self.assertNotIn('검토필요', d['lease_liab']['매칭방식'])

    def test_component_larger_than_total_not_flagged(self):
        d = current([row('CF', '건설중인자산의 취득', 6400829200), row('CF', '유형자산의 취득', 2231253619)])
        self.assertEqual(d['capex']['값'], 6400829200 + 2231253619)
        self.assertNotIn('검토필요', d['capex']['매칭방식'])


class V6NetDbExclusion(unittest.TestCase):
    """유니온 2024 (금액은 실제 공시값): 퇴직급여를 '종업원급여부채'로 적음. 표준코드로 판단"""
    def test_postemployment_code_with_employee_benefit_name(self):
        rows = [dict(row('BS', '종업원급여부채', 17177067969), account_id='dart_PostemploymentBenefitObligations'),
                row('BS', '종업원급여자산', None)]
        data = current(rows)['net_db_liab']
        self.assertIsNone(data['값'])  # 자산 공란을 0으로 가정해 순부채 확정 금지
        self.assertEqual(data['추출부분합'], 17177067969)

    def test_employee_benefit_asset_netted(self):
        # 유니온 2023 연결: 부채 9,965,388,876 − 자산 2,429,450,816
        rows = [dict(row('BS', '종업원급여부채', 9965388876), account_id='dart_PostemploymentBenefitObligations'),
                row('BS', '종업원급여자산', 2429450816)]
        self.assertEqual(current(rows)['net_db_liab']['값'], 9965388876 - 2429450816)

    # v11: 자본금 (부분 자본잠식 판정용, 점수 설계서 v2.1)
    def test_capital_stock_single_line(self):
        rows = [dict(row('BS', '자본금', 28981432000), account_id='ifrs-full_IssuedCapital')]
        self.assertEqual(current(rows)['capital_stock']['값'], 28981432000)

    def test_capital_stock_common_plus_preferred(self):
        rows = [row('BS', '보통주자본금', 1000, order=1), row('BS', '우선주자본금', 200, order=2)]
        self.assertEqual(current(rows)['capital_stock']['값'], 1200)

    def test_capital_stock_ignores_other_capital_items(self):
        rows = [row('BS', '자본잉여금', 5000), row('BS', '기타자본', 300)]
        self.assertIsNone(current(rows)['capital_stock']['값'])

    def test_other_long_term_benefits_still_excluded(self):
        rows = [dict(row('BS', '장기종업원급여부채', 387614667), account_id='ifrs-full_NoncurrentProvisionsForEmployeeBenefits'),
                row('BS', '기타장기종업원급여부채', 761065505)]
        self.assertIsNone(current(rows)['net_db_liab']['값'])


class BuildRegressions(unittest.TestCase):
    def test_latest_nonmissing_value_and_source_survive_csv_extraction(self):
        with tempfile.TemporaryDirectory(prefix='dart-build-test-') as temp:
            base = Path(temp)
            raw = base / 'raw'
            raw.mkdir()
            payloads = {
                '00000001_2024_OFS.json': [row('IS', '매출액', 100), row('CF', '영업활동현금흐름', 70)],
                '00000001_2025_OFS.json': [row('IS', '매출액', 150, previous=120)],
            }
            for filename, rows in payloads.items():
                (raw / filename).write_text(json.dumps({'status': '000', 'list': rows}), encoding='utf-8')
            process = subprocess.run([sys.executable, str(ROOT / 'build_db.py'), '--raw', str(raw),
                                      '--out', str(base / 'out')],
                                     capture_output=True, text=True)
            self.assertEqual(process.returncode, 0, process.stderr)
            with (base / 'out/fs_wide.csv').open(encoding='utf-8-sig') as f:
                rows = list(csv.DictReader(f))
            selected = next(r for r in rows if r['값연도'] == '2024')
            self.assertEqual(float(selected['revenue']), 120)
            self.assertEqual(selected['revenue_출처보고서'], '2025')
            self.assertEqual(float(selected['ocf']), 70)
            self.assertEqual(selected['ocf_출처보고서'], '2024')
            self.assertEqual(len([k for k in selected if k.endswith("_출처보고서")]), 48)  # v17: combined trade/other receivable/payable scopes add two distinct keys
            from storage_v16 import schema
            types = schema(list(selected), [selected], numeric_columns={'revenue', 'ocf'})
            self.assertEqual((types['revenue'], types['revenue_출처보고서'], types['ocf_출처보고서']),
                             ('BIGINT', 'BIGINT', 'BIGINT'))
            self.assertEqual([p for p in base.rglob('*') if p.suffix in ('.sqlite', '.duckdb', '.db')], [])


if __name__ == '__main__':
    unittest.main()
