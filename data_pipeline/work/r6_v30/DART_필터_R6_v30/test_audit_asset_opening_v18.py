import copy
import json
from pathlib import Path
import tempfile
import unittest

import audit_asset_opening_v18 as m

RAW = Path(__file__).resolve().parent / 'data/sample49_raw'


class OpeningBasisAudit(unittest.TestCase):
    def test_real_okins_observations_are_verified_but_average_is_not_admitted(self):
        r = m.audit(RAW, '00543107')
        self.assertEqual(r['status'], 'hold_matching_closing_is_not_earlier_opening_basis_proof')
        self.assertEqual(r['older_observations']['assets'][2021], 78_832_172_264)
        self.assertEqual(r['latest_observations']['assets'][2022], 84_000_753_224)
        self.assertEqual(r['older_observations']['assets'][2022], 84_000_753_224)
        self.assertEqual(r['continuity_review']['arithmetic_candidate_only_KRW'], 81_416_462_744)
        self.assertIsNone(r['continuity_review']['average_assets_for_admission_KRW'])
        self.assertFalse(r['eligible_for_promotion'])

    def test_sejung_cannot_import_matching_old_consolidated_history(self):
        r = m.audit(RAW, '00264671')
        self.assertEqual(r['status'], 'hold_opposite_scope_history_matches_latest_comparatives')
        self.assertFalse(r['eligible_for_promotion'])
        self.assertIsNone(r['continuity_review']['average_assets_for_admission_KRW'])

    def test_b2en_restatement_reaches_target_closing(self):
        r = m.audit(RAW, '01326792')
        self.assertEqual(r['status'], 'hold_restatement_reaches_target_closing')
        self.assertEqual(r['latest_observations']['assets'][2022], 42_639_158_207)
        self.assertEqual(r['older_observations']['assets'][2022], 39_690_356_202)
        self.assertIsNone(r['continuity_review']['average_assets_for_admission_KRW'])

    def test_all_six_original_reports_have_HTTP_archive_scope_and_precision_binding(self):
        for cc in ['00543107', '00264671', '01326792']:
            for year in [2024, 2023]:
                with self.subTest(corp=cc, year=year):
                    facts, _ = m.load_assets(RAW, cc, year)
                    self.assertTrue(facts['HTTP_scope_request_verified'])
                    self.assertTrue(facts['original_archive_verified'])
                    self.assertEqual(facts['scope'], 'OFS')
                    self.assertEqual(facts['precision_KRW'], 1)
                    self.assertEqual(set(facts['assets']), {year, year-1, year-2})

    def test_unchanged_equity_does_not_prove_unchanged_asset_opening(self):
        # Both openings have equity 40. Asset and liability changes offset.
        old_a, old_l = 100, 60
        restated_a, restated_l = 120, 80
        self.assertEqual(old_a-old_l, restated_a-restated_l)
        self.assertNotEqual((old_a+200)/2, (restated_a+200)/2)
        latest = {'corp_code':'12345678', 'reporting_year':2024, 'scope':'OFS',
                  'assets':{2024:250, 2023:230, 2022:200}}
        older = {'corp_code':'12345678', 'reporting_year':2023, 'scope':'OFS',
                 'assets':{2023:220, 2022:200, 2021:old_a}}
        r = m.decide_continuity(latest, older,
              latest_source='2023년초 자본 수정금액 0. 2023년말 오류를 수정했습니다.')
        self.assertFalse(r['eligible_for_promotion'])
        self.assertIsNone(r['average_assets_for_admission_KRW'])

    def test_matching_closing_and_period_limited_note_are_not_a_2021_asset_bridge(self):
        latest, source = m.load_assets(RAW, '00543107', 2024)
        older, _ = m.load_assets(RAW, '00543107', 2023)
        self.assertIn('전기 재무제표 재작성', source)
        r = m.decide_continuity(latest, older, source)
        self.assertFalse(r['eligible_for_promotion'])

    def _altered_API(self, payload_change=lambda x:None, request_change=lambda x:None, omit_sidecar=False):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root/'fs').mkdir()
            path = root/'fs/00543107_2024_OFS.json'
            original = RAW/'fs/00543107_2024_OFS.json'
            payload = json.loads(original.read_text())
            payload_change(payload)
            path.write_text(json.dumps(payload))
            req = json.loads(original.with_suffix('.request.json').read_text())
            req['sha256'] = m.sha(path.read_bytes())
            request_change(req)
            if not omit_sidecar:
                path.with_suffix('.request.json').write_text(json.dumps(req))
            (root/'document').symlink_to(RAW/'document', target_is_directory=True)
            return m.load_assets(root, '00543107', 2024)

    def test_filename_cannot_substitute_for_HTTP_scope(self):
        with self.assertRaisesRegex(m.SourceError, 'HTTP_scope_request'):
            self._altered_API(request_change=lambda r:r['request']['params'].update(fs_div='CFS'))

    def test_explicit_response_scope_cannot_contradict_HTTP_and_filename(self):
        with self.assertRaisesRegex(m.SourceError, 'financial_API_explicit_scope_mismatch'):
            self._altered_API(payload_change=lambda p:p['list'][0].update(fs_div='CFS'))

    def test_missing_HTTP_request_never_uses_legacy_filename_fallback(self):
        with self.assertRaises(FileNotFoundError):
            self._altered_API(omit_sidecar=True)

    def test_matching_new_API_hash_does_not_hide_a_primary_asset_value_conflict(self):
        def change(payload):
            row = next(r for r in payload['list'] if r['sj_div']=='BS' and r['account_id']=='ifrs-full_Assets')
            row['bfefrmtrm_amount'] = '0'
        with self.assertRaisesRegex(m.SourceError, 'primary_API_asset_values_conflict'):
            self._altered_API(payload_change=change)

    def test_mixed_API_company_metadata_blocks(self):
        with self.assertRaisesRegex(m.SourceError, 'metadata_mismatch_corp_code'):
            self._altered_API(payload_change=lambda p:p['list'][0].update(corp_code='99999999'))

    def test_primary_scope_context_and_unit_are_independently_checked(self):
        _, source = m.load_assets(RAW, '00543107', 2024)
        for changed in [source.replace('SeparateMember','ConsolidatedMember'),
                        source.replace('PFY2023eFY','PFY2021eFY'),
                        source.replace('단위 : 원','단위 : 천원')]:
            with self.subTest(change=changed[:40]):
                self.assertNotEqual(changed, source)
                with self.assertRaises(m.SourceError):
                    m.extract_asset_group(changed, 2024, 'OFS')

    def test_legacy_primary_period_headers_are_required(self):
        _, source = m.load_assets(RAW, '00543107', 2023)
        changed = source.replace('2021.12.31', '2020.12.31')
        self.assertNotEqual(changed, source)
        with self.assertRaisesRegex(m.SourceError, 'legacy_primary_three_period_header_mismatch'):
            m.extract_asset_group(changed, 2023, 'OFS')

    def test_candidate_arithmetic_preserves_precision_above_binary_float_integer_range(self):
        n = 2**60
        latest = {'corp_code':'12345678', 'reporting_year':2024, 'scope':'OFS',
                  'assets':{2024:n+8, 2023:n+6, 2022:n+3}}
        older = {'corp_code':'12345678', 'reporting_year':2023, 'scope':'OFS',
                 'assets':{2023:n+5, 2022:n+3, 2021:n}}
        r = m.decide_continuity(latest, older)
        self.assertEqual(r['arithmetic_candidate_only_KRW'], str(n+1)+'.5')
        self.assertIsNone(r['average_assets_for_admission_KRW'])


if __name__ == '__main__':
    unittest.main()
