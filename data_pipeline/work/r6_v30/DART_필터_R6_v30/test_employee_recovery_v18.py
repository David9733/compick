import copy
import json
from pathlib import Path
import unittest
import sys

from employee_recovery_v18 import apply_recovery, recover_document_headcount, explicit_salary_formula

SOURCE = Path(__file__).resolve().parent / "data/employee_before_v18.json"


class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {r['corp_code']: r for r in json.loads(SOURCE.read_text())}

    def test_two_explicit_employee_totals_recovered(self):
        for cc, expected in [('00153861', 1309), ('00359580', 14)]:
            with self.subTest(cc=cc):
                source = self.rows[cc]
                before = copy.deepcopy(source)
                out = apply_recovery(source)
                self.assertIsNone(source['emp_total'])
                self.assertEqual(source, before)
                self.assertEqual(out['emp_total'], expected)
                self.assertEqual(out['emp_total_recovery_v18'], 'direct_primary_company_total_not_imputed')
                self.assertEqual(out['salary_disclosed'], source['salary_disclosed'])

    def test_existing_conflicts_not_resolved_by_assumption(self):
        for cc in ['00763701', '01357765', '01207901', '01494118']:
            source = self.rows[cc]
            out = apply_recovery(source)
            self.assertEqual(out.get('tenure_disclosed'), source.get('tenure_disclosed'))
            self.assertIsNone(out['salary_disclosed']) if cc != '01494118' else None
        hecto = apply_recovery(self.rows['00763701'])
        self.assertIsNone(hecto['emp_total'])
        self.assertEqual(hecto['emp_total_original_v18'], 202)
        self.assertEqual(hecto['원문_직원수'], 201)

    def test_new_synonym_formula_conflict(self):
        source = self.rows['01090471']
        out = apply_recovery(source)
        self.assertEqual(out['salary_formula_validation_v18'], 'conflict')
        self.assertAlmostEqual(out['salary_formula_expected_v18'], 37348668.6159844)
        self.assertEqual(out['salary_disclosed_original_formula_v18'], 33970000)
        self.assertIsNone(out['salary_disclosed'])
        self.assertFalse(out['salary_replacement_performed_v18'])

    def test_complete_disclosed_formulas_rounding_pass(self):
        for cc in ['00152729', '00456218', '00763701']:
            with self.subTest(cc=cc):
                self.assertEqual(explicit_salary_formula(self.rows[cc])['salary_formula_validation_v18'],
                                 'within_display_unit_rounding')

    def test_monthly_sum_and_average_denominator_not_forced_yearend(self):
        for cc in ['00155212', '00432102', '01203312', '01505186']:
            with self.subTest(cc=cc):
                self.assertNotEqual(explicit_salary_formula(self.rows[cc])['salary_formula_validation_v18'], 'conflict')
                self.assertEqual(apply_recovery(self.rows[cc])['salary_disclosed'], self.rows[cc]['salary_disclosed'])

    def test_average_and_quarter_headcount_synonyms_not_yearend(self):
        for denominator in ['월별평균재직인원', '매월평균근무인원', '평균근무인원', '평균직원수', '분기말현재인원', '반기말현재직원수']:
            with self.subTest(denominator=denominator):
                row = dict(self.rows['01090471'])
                row['salary_doc_footnotes_v17'] = f'1인평균급여액은 연간급여총액을 작성기준일 현재의 {denominator}으로 나눈 값입니다.'
                self.assertNotEqual(explicit_salary_formula(row)['salary_formula_validation_v18'], 'conflict')
                self.assertEqual(apply_recovery(row)['salary_disclosed'], 33970000)

    def test_no_unknown_denominator_formula_assertion(self):
        self.assertEqual(explicit_salary_formula(self.rows['00128032'])['salary_formula_validation_v18'],
                         'no_explicit_current_headcount_formula')

    def test_recovery_requires_exact_receipt_and_company_validation(self):
        valid = self.rows['00153861']
        for field, invalid in [('원문_rcept_no_v15', 'wrong'), ('employee_provenance_validation_v15', 'legacy_metadata_unverified'),
                ('employee_provenance_issues_v15', 'company mismatch'), ('employee_doc_company_total_validation_v17', 'conflicting_multiple_totals'),
                ('원문_sha256_v15', ''), ('emp_total_부분합', 1400), ('원문_직원수', 1309.1), ('원문_직원수', None),
                ('salary_doc_corp_code_v17', '99999999'), ('salary_doc_base_date_v17', '2024-03-31'),
                ('salary_doc_receipt_v17', 'wrong'), ('salary_doc_sha256_v17', 'a'*64),
                ('원문_집계대조_v17', 'complete_API_document_total_conflict')]:
            with self.subTest(field=field):
                row = dict(valid); row[field] = invalid
                self.assertIsNone(recover_document_headcount(row)['emp_total'])

    def test_unbound_conflict_does_not_remove_existing_headcount(self):
        for field, bad in [('salary_doc_corp_code_v17', '99999999'), ('salary_doc_base_date_v17', '2024-03-31'),
                           ('salary_doc_receipt_v17', 'wrong'), ('salary_doc_sha256_v17', 'a'*64)]:
            with self.subTest(field=field):
                row = dict(self.rows['00763701']);row[field] = bad
                self.assertEqual(recover_document_headcount(row)['emp_total'], 202)

    def test_all49_companies_retained(self):
        out = [apply_recovery(r) for r in self.rows.values()]
        self.assertEqual(len(out), 49)
        self.assertEqual({r['corp_code'] for r in out}, set(self.rows))
        self.assertEqual(sum(r.get('emp_total') is not None for r in out), 48)
        self.assertEqual(sum(r.get('salary_disclosed') is not None for r in out), 45)
        self.assertEqual(sum(r.get('tenure_disclosed') is not None for r in out), 42)

    def test_formula_never_uses_quarter_or_different_company_receipt(self):
        for field, bad in [('salary_doc_base_date_v17', '2024-03-31'), ('salary_doc_corp_code_v17', '99999999'),
                           ('salary_doc_receipt_v17', '20259999999999'), ('employee_provenance_validation_v15', 'legacy_metadata_unverified')]:
            with self.subTest(field=field):
                row = dict(self.rows['01090471']); row[field] = bad
                self.assertEqual(explicit_salary_formula(row)['salary_formula_validation_v18'],
                                 'source_identity_or_yearend_period_unverified')
                self.assertEqual(apply_recovery(row)['salary_disclosed'], 33970000)

    def test_unrelated_table_note_is_not_bound_to_employee_total(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent / 'filter'))
        import build_nonfin as b
        rows = [['사업부문', '성별', '직원수', '평균근속', '연간급여총액', '1인평균급여'],
                ['합 계', '513', '0', '513', '-', '19,159,867', '33,970']]
        formula = self.rows['01090471']['salary_doc_footnotes_v17']
        sections = [('직원 현황', [('P', '(기준일:2024.12.31)(단위:천원)'), ('TABLE', rows),
                      ('P', '직원은 등기임원을 제외하였습니다.'),
                      ('TABLE', [['다른회사의임원보수', '금액'], ['임원', '1']]), ('P', formula)])]
        parsed = b.doc_employee_total(sections)
        self.assertNotIn('평균 지급액', parsed['급여_인접주석'])
        record = dict(self.rows['01090471']);record['salary_doc_footnotes_v17'] = parsed['급여_인접주석']
        self.assertEqual(explicit_salary_formula(record)['salary_formula_validation_v18'],
                         'no_explicit_current_headcount_formula')


if __name__ == '__main__':
    unittest.main()
