"""Workforce UI enrichment: H4 reference score where no hold applies, source boundaries kept (2026-11-01).
2026-11-02: 화면은 DB(app_bank_employment 등)를 읽는다. 원본 JSON과 DB가 어긋나면(JSON만 고치고 다시 적재하지 않음) 실패한다."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import employment_reference as er

INPUTS = Path(__file__).resolve().parents[1] / 'report_inputs' / 'employment'


class EmploymentReferenceTests(unittest.TestCase):
    def setUp(self):
        self.rows, self.meta = er.load_db()

    def bundle(self, rows, meta=None):
        return er.build(rows, meta or self.meta)

    def test_all_79_public_records_omit_research_and_exit_numbers(self):
        refs = self.bundle(self.rows)
        self.assertEqual(len(refs), 79)
        self.assertEqual(sum(r['employment_score'] is not None for r in refs.values()), 75)
        for ref in refs.values():
            self.assertIsNone(ref['production_score'])
            self.assertEqual(ref['score_status'], 'reference' if ref['employment_score'] is not None else 'withheld')
            self.assertEqual(ref['current']['period'], '2026-06-30')
            self.assertEqual(ref['previous']['period'], '2025-06-30')
            for forbidden in ['candidate_score', 'conditional_score', 'old_h3_score', 'exit_rate', 'hire_count', 'exit_count', 'formula_score']:
                self.assertNotIn(forbidden, json.dumps(ref))

    def test_ck_counts_ratios_and_same_quarter_change(self):
        ref = er.for_finance_code('0010478')
        self.assertEqual(ref['current']['staff'], 15)
        self.assertEqual(ref['current']['regular'], 10)
        self.assertAlmostEqual(ref['current']['regular_ratio'], 10 / 15)
        self.assertEqual(ref['previous']['staff'], 12)
        self.assertEqual(ref['change']['staff'], 3)
        self.assertAlmostEqual(ref['employment_score'], 69.3995, places=3)
        self.assertEqual(ref['pay']['estimate_manwon'], 4178)
        self.assertEqual(ref['pay']['ref_n'], 79)
        self.assertEqual(ref['source']['sha256'], '5b148ca822ca2e901bd159de136c432e6c287dce4412ab1cd81c35beb92fb7d2')

    def test_shinhan_history_conflict_hides_both_counts_and_change(self):
        ref = er.for_finance_code('0013313')
        self.assertEqual(ref['current']['staff'], 198)
        self.assertEqual(ref['current']['regular'], 164)
        self.assertIsNone(ref['previous']['staff'])
        self.assertIsNone(ref['previous']['regular'])
        self.assertIsNone(ref['previous']['regular_ratio'])
        self.assertIsNone(ref['change'])
        self.assertEqual(ref['history_status'], 'unconfirmed')
        self.assertIsNone(ref['employment_score'])
        self.assertIn('원공시', ref['score_hold_reason'])

    def test_headcount_change_is_not_withheld_because_unrelated_exit_is_zero(self):
        # HB's zero-exit hold must not become a false zero or hide its FISIS counts.
        ref = er.for_finance_code('0010358')
        self.assertEqual(ref['current']['staff'], 74)
        self.assertEqual(ref['change']['staff'], 10)
        self.assertIsNone(ref['production_score'])
        self.assertIsNone(ref['employment_score'])
        self.assertIn('입퇴사 모두 0', ref['score_hold_reason'])

    def test_unknown_code_is_missing_not_zero(self):
        ref = er.for_finance_code('no-such-code')
        self.assertIsNone(ref['current'])
        self.assertIsNone(ref['production_score'])
        self.assertEqual(ref['status'], 'unavailable')

    def test_missing_db_fails_closed(self):
        self.assertEqual(er.for_finance_code('0010478', path='/nonexistent/compick.duckdb')['status'], 'unavailable')

    def test_period_mismatch_does_not_reuse_other_year(self):
        rows = deepcopy(self.rows)
        rows[0]['periods'] = ['2024-06-30', '2026-06-30']
        ref = self.bundle(rows)[rows[0]['finance_cd']]
        self.assertEqual(ref['status'], 'unavailable')
        self.assertIsNone(ref['current'])

    def test_invalid_counts_and_conflicting_regular_ratio_are_not_calculated(self):
        rows = deepcopy(self.rows)
        rows[0]['current_staff'] = 0
        rows[0]['current_regular'] = float('inf')
        ref = self.bundle(rows)[rows[0]['finance_cd']]
        self.assertIsNone(ref['current']['staff'])
        self.assertIsNone(ref['current']['regular'])
        self.assertIsNone(ref['current']['regular_ratio'])
        self.assertIsNone(ref['change'])
        rows[0]['current_staff'], rows[0]['current_regular'] = 2, 3
        ref = self.bundle(rows)[rows[0]['finance_cd']]
        self.assertIsNone(ref['current']['staff'])
        self.assertIsNone(ref['current']['regular'])
        self.assertIsNone(ref['current']['regular_ratio'])
        self.assertIsNone(ref['change'])

    def test_impossible_previous_observation_is_fully_hidden_and_status_matches(self):
        rows = deepcopy(self.rows)
        rows[0]['previous_staff'], rows[0]['previous_regular'] = 5, 10
        ref = self.bundle(rows)[rows[0]['finance_cd']]
        self.assertIsNone(ref['previous']['staff'])
        self.assertIsNone(ref['previous']['regular'])
        self.assertIsNone(ref['previous']['regular_ratio'])
        self.assertEqual(ref['history_status'], 'unconfirmed')
        self.assertIsNone(ref['change'])
        self.assertEqual(ref['current']['status'], 'collected')

    def test_duplicate_identity_rejected(self):
        rows = deepcopy(self.rows)
        rows[1]['finance_cd'] = rows[0]['finance_cd']
        with self.assertRaisesRegex(ValueError, 'identifier mismatch'):
            self.bundle(rows)

    def test_return_value_isolation(self):
        ref = er.for_finance_code('0010478')
        ref['current']['staff'] = 999
        self.assertEqual(er.for_finance_code('0010478')['current']['staff'], 15)

    def test_other_model_withholds_every_bank(self):
        refs = self.bundle(self.rows, dict(self.meta, model_id='OTHER_MODEL'))
        self.assertTrue(all(r['status'] == 'unavailable' and r['employment_score'] is None for r in refs.values()))

    def test_pay_scores_are_midrank_within_79_and_fail_separately(self):
        refs = self.bundle(self.rows)
        pays = [r['pay'] for r in refs.values()]
        self.assertEqual(sum(p is not None for p in pays), 79)
        top = max(pays, key=lambda p: p['estimate_manwon'])
        self.assertAlmostEqual(top['score'], 100 * (78 + 0.5) / 79)
        rows = deepcopy(self.rows)
        ck = next(r for r in rows if r['finance_cd'] == '0010478')
        ck['pay_score'] = ck['est_annual_pay_manwon'] = None
        ref = self.bundle(rows)['0010478']
        self.assertIsNone(ref['pay'])
        self.assertIsNotNone(ref['employment_score'])

    def test_db_still_matches_original_json(self):
        """원본 JSON만 고치고 DB를 다시 적재하지 않으면 여기서 걸린다."""
        source = {r['bank_code']: r for r in json.loads((INPUTS / 'h4_source_20261101.json').read_bytes())}
        pay = {r['bank_code']: r for r in json.loads((INPUTS / 'bank_pay_nps_20261101.json').read_bytes())['rows']}
        self.assertEqual(set(source), {r['finance_cd'] for r in self.rows})
        for row in self.rows:
            src, p = source[row['finance_cd']], pay[row['finance_cd']]
            for key in ['previous_staff', 'current_staff', 'previous_regular', 'current_regular']:
                self.assertEqual(row[key], src[key], (row['finance_cd'], key))
            self.assertEqual(row['periods'], src['source_fisis_period'])
            self.assertEqual(row['est_annual_pay_manwon'], p['est_annual_pay_manwon'])
            if row['employment_score'] is not None:
                self.assertAlmostEqual(row['employment_score'], src['conditional_score'], places=9)
            self.assertAlmostEqual(row['pay_score'], p['pay_score'], places=9)


if __name__ == '__main__':
    unittest.main()
